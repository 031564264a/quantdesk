#!/usr/bin/env python3
"""morpho_hold_base：Base の Morpho Blue で「自己資金（WETH）で返済して、担保をそのまま持つ」清算を送る本番 bot。

なぜ：2026-12-17 14:51 オーナー指示「ある程度なら減ってもいいから増やせるようにして」→ 14:55 の回答「損失は合計 10 ドルまで」
  「自己資金型の本番 bot を作る」。調査（notes/2026-12-17-1405-aikawa-research.md）で、遅れて取っても稼いでいる上位は全員
  フラッシュも売却も使わず自己資金で清算して担保を持っていた。liq_morpho_base（借りて売って返す型）は売ると足りない清算
  （SwapShort）を見送っている。その分を取る。
まねた相手：Base の EOA 0xb0a7dec8513a8025a16bb7fd529c6208b07a01f9（証拠 0x6ea275f0…5464、+68.47 ドル）・
  0xbfd2b1f2c0d46f1057b0089fafd37a1f40e9fa34（証拠 0x42ced998…f55c、300 秒より後）。Morpho Blue の liquidate を直接呼ぶ（0xd8eabcb8）。
  試算の作りは bots/fb_morpho_hold_base（Fable、12-17）を写した（import はしない）。

1 回の最大損失の保証（guarantor: fixed_size_cap）：
  - 返済は 1 回 MAX_REPAY_USD（3 ドル）まで。担保の値下がりを DRAWDOWN（15%）と見て、返済 × 15% ＋ ガス代 ≤ x_per_tx_usd（0.5 ドル）。
  - 持っている担保の元値の合計＋これまでの損失 ≤ X_total_at_risk_usd（10 ドル）。超える清算は送らない。
  - ガス代の日ごとの合計 ≤ n_daily_loss_usd。maxFeePerGas ≤ max_gas_gwei.base。停止スイッチ /etc/quantdesk/KILL を送るたびに確認。
  - 送る直前に、同じ取引を本物の残高で eth_call して、担保をオラクル価格で数えた差額 − ガス代 ≥ MIN_NET_USD のときだけ送る。
  - 12-27：いま送るのは売れ残りの売り直しだけ。承認と売却のどちらも、送る前に risk_check（1 回・1 日・全体の合計・ガス価格・停止スイッチ）を通り、
    最悪の額を先に押さえ、署名の後にもう一度停止スイッチを見る（前はこの道に確かめが無かった）。
12-17 15:50：今 Uniswap v3 で売っても返済の 9 割以上になる担保だけ取る（SELL_MIN_RATIO）。
12-18 04:00（オーナー指示「評価額が実は違って損した、が絶対に無いように」）：送るかは今 Uniswap v3 で売った額で決め、清算の直後に元値（返済＋ガス代）以上で売る。元値未満では売らずに持ち、売れるようになったら売る。
以前の限界：利益は「担保を Morpho のオラクル価格で数えた評価益」だった。担保を売ると評価より安いことがある（売れないから残っている清算もある）。
  担保は KMS のアドレスに残り、自動では売らない（stats の held に一覧。売るかはオーナーが決める）。
割り込み（サンドイッチ・フロントラン）はしない。誰でも呼べる清算の関数を、清算できる状態の借り手に対して呼ぶだけ。
本番用（実資金）。AI は起動・有効化しない。オーナーが live/requests/morpho_hold_base.md の手順で起動する。
"""
import json
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

HERE = Path(__file__).resolve().parent
LIVE = HERE.parent.parent
NAME = "morpho_hold_base"
MODE = os.environ.get("MODE", "dryrun")
LANE = "live" if MODE == "send" else "paper"
CHAIN, CHAIN_ID = "base", 8453
RELAY = f"http://127.0.0.1:8545/{LANE}/{CHAIN}"
HDR = {"X-QD-Caller": NAME, "X-QD-Fresh": "1"}
KILL = Path("/etc/quantdesk/KILL")
API = "https://api.morpho.org/graphql"
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"
WETH = "0x4200000000000000000000000000000000000006"
USDC = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
V3_FACTORY = "0x33128a8fC17869897dcE68Ed026d694621f6FDfD"
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
OWNER = os.environ.get("KMS_ADDRESS", "0x721c2C3c94f6A5ad72673aefd150A405Ce79a1D3")
DRY = "0x00000000000000000000000000000000000fb0e2"   # 試し打ちの仮の送り主

LOOP_SEC = 10
WATCH_SEC = 60
WATCH_HF = 1.02
MAX_REPAY_USD = 3.0        # 1 回の返済の上限（自己資金）
DRAWDOWN = 0.15            # 持った担保の値下がりの見込み（1 回の最大損失の計算に使う）
MIN_NET_USD = 0.03         # 評価益 − ガス代がこれ以上のときだけ送る
GAS_MAX = 600_000
L1_FEE_USD = 0.02
APPROVE_GAS, SELL_GAS_MAX = 80_000, 400_000      # 売り直しの承認と売却に渡すガスの上限
# 断りの文でも、取引はもう届いている・届いたか分からない（no_answer は中継が「どの提供元からも返事が無い」と返す印）
SENT_ANYWAY = ("already known", "known transaction", "alreadyknown", "no_answer")
SELL_WAIT_SEC = 600        # 結果の分からない売りを、もう一度出すまで待つ時間
MAX_CANDIDATES = 6
# 12-18 17:30 オーナー指示「本番を修正してデプロイして」（16:55「sUSDX のように閉じ込められることは絶対ないように」）：
# この bot は清算と売却が別の取引なので、担保が売れずに残る恐れを 0 にできない。新しい清算は送らない（False のまま）。
# 同じ手口は、同じ取引の中で全部売って届かなければ取り消す liq_morpho_base が受け持つ。手元の売れ残りの売り直し（元値以上のときだけ）は続ける。
NEW_POSITIONS = False
SELL_MIN_RATIO = 0.90      # 12-17 15:50：今売っても返済の 9 割以上になる担保だけ取る（1 件目が Uniswap に売り先の無い sUSDX だった）
QUOTER_V2 = "0x3d4e44Eb1374240CE5F1B871ab261CD16335B76a"   # Uniswap v3 の QuoterV2（Base）
SKIP_SEC = 900
MC_CHUNK = 150
BIG = 10 ** 30
SLOTS = tuple(range(0, 13)) + (51, 52, 101, 102)


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


MP = "(address,address,address,address,uint256)"
S_LIQUIDATE = sel("liquidate(" + MP + ",address,uint256,uint256,bytes)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_PARAMS = sel("idToMarketParams(bytes32)")
S_POS, S_MKT, S_PRICE = sel("position(bytes32,address)"), sel("market(bytes32)"), sel("price()")
S_BALANCE, S_ALLOWANCE = sel("balanceOf(address)"), sel("allowance(address,address)")
S_APPROVE, S_DEPOSIT = sel("approve(address,uint256)"), sel("deposit()")
S_V3POOL, S_SLOT0 = sel("getPool(address,address,uint24)"), sel("slot0()")
S_QUOTE = sel("quoteExactInputSingle((address,address,uint256,uint24,uint160))")
S_EXACT_IN = sel("exactInputSingle((address,address,uint24,address,uint256,uint256,uint160))")   # SwapRouter02
ROUTER02 = "0x2626664c2603336E57B271c5C0b26F421741e481"   # Uniswap v3 の SwapRouter02（Base）
ZERO = "0x" + "0" * 40
SESSION = requests.Session()

Q = """query($c:[Int!]){ marketPositions(first:1000, orderBy: BorrowShares, orderDirection: Desc,
  where:{healthFactor_lte:%s, chainId_in:$c}) { items { healthFactor user{address}
  market{marketId lltv loanAsset{address decimals} collateralAsset{address decimals}}
  state{borrowAssets borrowAssetsUsd collateralUsd} } } }""" % WATCH_HF


class RpcError(RuntimeError):
    def __init__(self, err):
        self.err = err if isinstance(err, dict) else {"message": str(err)}
        super().__init__(json.dumps(self.err)[:300])


def rpc(method, params, timeout=10):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        j = SESSION.post(RELAY, json=body, headers=HDR, timeout=timeout).json()
    except requests.exceptions.ConnectionError:      # 中継の接続切れは 1 回だけやり直す（送信も同じ署名済みの取引で二重にならない）
        time.sleep(0.2)
        j = requests.post(RELAY, json=body, headers=HDR, timeout=timeout).json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def call(to, data, frm=None, override=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    return bytes.fromhex(rpc("eth_call", [tx, "latest"] + ([override] if override else []), 15)[2:])


def multicall(calls):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        part = [(c[0], bytes(c[1])) for c in calls[i:i + MC_CHUNK]]
        out += decode(["(bool,bytes)[]"], call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part])))[0]
    return out


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def addr_word(a):
    return encode(["address"], [a])


# ---------- 上限 ----------
def load_limits(path=LIVE / "limits.yaml"):
    out = {}
    for line in Path(path).read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        v = v.strip()
        if v.startswith("{"):
            out[k.strip()] = {a.strip(): float(b) for a, b in (p.split(":") for p in v.strip("{}").split(",") if ":" in p)}
        elif v:
            try:
                out[k.strip()] = float(v)
            except ValueError:
                out[k.strip()] = v
    return out


class NotSent(RuntimeError):
    """上限か停止スイッチで送らなかった。お金は動いていない。"""


class Unsettled(RuntimeError):
    """送ったが、結果がまだ分からない。"""

    def __init__(self, tx):
        super().__init__("no receipt: " + tx)
        self.tx = tx


class Ledger:
    """日ごとの損益（UTC）と、持っている担保の一覧（held）。"""

    others = ()              # ほかの本番 bot の帳簿。1 日の上限は全部の bot の合計でも数える（liq_morpho_base と同じ形の写し）

    def __init__(self, path):
        self.path = Path(path)
        try:
            self.d = json.loads(self.path.read_text())
        except FileNotFoundError:
            self.d = {}      # あるのに読めないときは例外（12-27：前は空とみなし、次の書き込みで、持っている担保の一覧と損の記録を消していた）
        self.d.setdefault("held", [])
        self.wait, self.lock = 0.0, threading.RLock()      # wait：結果を待っている送信の最悪の額（held は持っている担保の一覧なので別の名前）
        self.held_path = None    # recover() を呼んだ本番だけ、押さえた額をファイルにも残す

    @staticmethod
    def _write(path, d):
        """別のファイルに書いて入れ替える（途中で止まっても、前の中身か新しい中身のどちらかが残る）。"""
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(d, indent=1))
        os.replace(tmp, path)

    def save(self):
        with self.lock:
            self._write(self.path, self.d)

    def recover(self):
        """本番の起動時に 1 度：前の回が結果を待つ間に止まっていたら、押さえていた最悪の額をその日の損に数える。戻り値は数えた額。"""
        with self.lock:
            p = self.path.with_name("ledger_held.json")
            try:
                h = json.loads(p.read_text())
            except FileNotFoundError:
                h = {}
            usd = float(h.get("usd") or 0.0)
            if usd > 0:
                day = self.d.setdefault(h["day"], {"loss_usd": 0.0, "profit_usd": 0.0, "sent": 0})
                day["loss_usd"] = round(day["loss_usd"] + usd, 6)
                day["held_lost_usd"] = round(day.get("held_lost_usd", 0.0) + usd, 6)
                self.save()
                self._write(p, {"day": h["day"], "usd": 0.0})      # 損に数えた後で消す（間で止まれば 2 重に数える＝安全な側）
            self.held_path = p
            return usd

    def today(self):
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def day(self):
        return self.d.setdefault(self.today(), {"loss_usd": 0.0, "profit_usd": 0.0, "sent": 0})

    def loss_total(self):
        return sum(v.get("loss_usd", 0) for k, v in self.d.items() if isinstance(v, dict) and len(k) == 10)

    def held_cost(self):
        return sum(h.get("cost_usd", 0) for h in self.d["held"])

    def hold(self, usd, day_cap):
        """送る直前に最悪の額を押さえる。全部の bot の合計が 1 日の上限を超えるなら押さえず False。"""
        with self.lock:
            if self.loss_today() + usd > day_cap:
                return False
            if self.held_path:        # 送る前に残す。書けなければ例外（送らない）
                self._write(self.held_path, {"day": self.today(), "usd": self.wait + usd})
            self.wait += usd
            if self.held_path and self.loss_today() > day_cap:      # 書いた後でもう一度。別のプログラムと同時に押さえても、必ずどちらかが相手の分を見て引く
                self.release(usd)
                return False
            return True

    def release(self, usd):
        with self.lock:
            self.wait = max(0.0, self.wait - usd)
            if self.wait < 1e-9:
                self.wait = 0.0
            if self.held_path:
                try:
                    self._write(self.held_path, {"day": self.today(), "usd": self.wait})
                except OSError as e:      # 消せなければ、次の起動で損に数える（多めに数える側）。後始末は続ける
                    print("ledger_held", str(e)[:120], flush=True)

    def loss_today(self):
        """今日の損＋結果を待っている送信の最悪の額＋ほかの bot の損と結果待ち。"""
        n = self.day()["loss_usd"] + self.wait
        for p in self.others:
            for _ in range(3):
                try:
                    n += self._other_held(p) + self._other_loss(p)      # 結果待ちを先に読む（逆だと、帳簿に移る途中の額を両方で見落とす）
                    break
                except Exception:  # noqa: BLE001
                    time.sleep(0.02)          # 書いている途中。読み直す
            else:
                return float("inf")           # あるのに読めない：数えられないので送らない
        return n

    def _other_loss(self, p):
        """ほかの bot が今日失った額。帳簿がまだ無ければ 0。"""
        try:
            d = json.loads(Path(p).read_text(encoding="utf-8")).get(self.today()) or {}
        except FileNotFoundError:
            return 0.0
        return max(0.0, d.get("loss_usd", 0.0) - d.get("deploy_usd", 0.0))      # デプロイ費は 1 日の上限に数えない（今までどおり）

    def _other_held(self, p):
        """ほかの bot が結果を待っている送信の、最悪の額。"""
        ai = Path(p).name == "ai_ledger.json"      # 送る係（live/ai_live.py）は取引ごとに残す
        try:
            h = json.loads(Path(p).with_name("ai_pending.json" if ai else "ledger_held.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            return 0.0
        if ai:
            return sum(float(j.get("cost") or 0.0) for j in (h.get("jobs") or {}).values())
        return max(0.0, float(h.get("usd") or 0.0)) if h.get("day") == self.today() else 0.0

    def add(self, loss_usd=0.0, profit_usd=0.0, sent=1, held=None):
        with self.lock:
            day = self.day()
            day["loss_usd"] = round(day["loss_usd"] + loss_usd, 6)
            day["profit_usd"] = round(day["profit_usd"] + profit_usd, 6)
            day["sent"] += sent
            if held:
                self.d["held"].append(held)
            self.save()


def risk_check(limits, ledger, repay_usd, gas_cap_usd, max_fee_wei, base_fee_wei, sell=False):
    """送ってよいか。理由（文字列）を返す。None なら送ってよい。
    sell=True（手元の担保を売る）：持っている担保の元値は合計に数えない。売れば減る側なのに、持ちすぎのせいで売れなくなるため（使うガス代と損の合計は同じ上限で見る）。"""
    if KILL.exists():
        return "kill_switch"
    if repay_usd > MAX_REPAY_USD + 1e-9:
        return "repay_over_cap"
    if repay_usd * DRAWDOWN + gas_cap_usd > min(limits.get("x_per_tx_usd", 0), 2):      # 全体の 1 回の上限を 5 ドルに上げても、この bot は前の 2 ドルのまま
        return "per_tx_limit"
    # 12-23：全体の上限が 150 ドル・1 日が 20 ドルに上がっても、担保を持ち続けるこの bot は始めの約束（合計 10 ドル・1 日 2 ドル）のまま
    if ledger.day()["loss_usd"] + gas_cap_usd > min(limits.get("n_daily_loss_usd", 0), 2):
        return "daily_loss_limit"
    if ledger.loss_today() + gas_cap_usd > limits.get("n_daily_loss_usd", 0):      # 12-27：ほかの bot の損と結果待ちも合わせた、全体の 1 日の上限
        return "daily_loss_limit"
    if (0.0 if sell else ledger.held_cost()) + ledger.loss_total() + repay_usd + gas_cap_usd > min(limits.get("X_total_at_risk_usd", 0), 10):
        return "total_at_risk_limit"
    cap = limits.get("max_gas_gwei", {}).get(CHAIN, 0)
    if cap <= 0:
        return "chain_not_allowed"
    if max_fee_wei > cap * 1e9 or base_fee_wei > cap * 1e9:
        return "gas_price_over_cap"
    return None


# ---------- Morpho の計算（fb_morpho_hold_base から写した） ----------
def to_assets_up(shares, total_assets, total_shares):
    return (shares * (total_assets + 1) + (total_shares + 10 ** 6) - 1) // (total_shares + 10 ** 6)


def lif_of(lltv):
    return min(1.15, 1 / (0.3 * lltv / 1e18 + 0.7))


def liquidatable(borrowed, collateral, price, lltv):
    return borrowed > collateral * price // 10 ** 36 * lltv // 10 ** 18


def seize_for(cap_loan, collateral, price, lltv):
    """返済が cap_loan（WETH の最小単位）を超えない、取る担保の量。"""
    return min(collateral, int(cap_loan * lif_of(lltv) * 10 ** 36 / max(price, 1)))


def liq_data(mp, borrower, seized):
    return S_LIQUIDATE + encode([MP, "address", "uint256", "uint256", "bytes"], [tuple(mp), borrower, seized, 0, b""])


def funds_override(holder):
    diff, big = {}, "0x" + BIG.to_bytes(32, "big").hex()
    for i in SLOTS:
        inner = kec(encode(["address", "uint256"], [holder, i]))
        diff["0x" + inner.hex()] = big
        diff["0x" + kec(encode(["address", "bytes32"], [MORPHO, inner])).hex()] = big
    return {WETH: {"stateDiff": diff}}


# ---------- 署名（KMS。liq_morpho_base と同じ作り） ----------
SECP_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141


def der_to_rs(der):
    assert der[0] == 0x30
    i = 2 if der[1] < 0x80 else 2 + (der[1] & 0x7F)
    assert der[i] == 0x02
    lr = der[i + 1]
    r = int.from_bytes(der[i + 2:i + 2 + lr], "big")
    j = i + 2 + lr
    assert der[j] == 0x02
    ls = der[j + 1]
    s = int.from_bytes(der[j + 2:j + 2 + ls], "big")
    if s > SECP_N // 2:
        s = SECP_N - s
    return r, s


def recover_v(digest, r, s, address):
    from eth_keys import keys
    for v in (0, 1):
        try:
            pub = keys.Signature(vrs=(v, r, s)).recover_public_key_from_msg_hash(digest)
        except Exception:  # noqa: BLE001
            continue
        if pub.to_checksum_address().lower() == address.lower():
            return v
    raise ValueError("signature does not match the KMS address")


class KmsSigner:
    def __init__(self, key_id, address):
        import boto3
        self.kms = boto3.client("kms", region_name=os.environ.get("AWS_REGION", "us-east-1"))
        self.key_id, self.address = key_id, address

    def sign_digest(self, digest):
        der = self.kms.sign(KeyId=self.key_id, Message=digest, MessageType="DIGEST", SigningAlgorithm="ECDSA_SHA_256")["Signature"]
        r, s = der_to_rs(der)
        return recover_v(digest, r, s, self.address), r, s


def tx_fields(tx):
    return [tx["chainId"], tx["nonce"], tx["maxPriorityFeePerGas"], tx["maxFeePerGas"], tx["gas"],
            bytes.fromhex(tx["to"][2:]), tx["value"], bytes.fromhex(tx["data"][2:]), []]


def sign_tx(tx, signer):
    import rlp
    digest = kec(b"\x02" + rlp.encode(tx_fields(tx)))
    v, r, s = signer.sign_digest(digest)
    return "0x" + (b"\x02" + rlp.encode(tx_fields(tx) + [v, r, s])).hex()


T_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


def received(rec, token, who):
    """受領書のログから、who が受け取った token の量（出た分を引く）。token の移動が 1 つも無ければ None（読めない）。"""
    n, seen, who = 0, False, who.lower()
    for lg in rec.get("logs") or []:
        t = lg.get("topics") or []
        if str(lg.get("address", "")).lower() != token.lower() or len(t) != 3 or t[0].lower() != T_TRANSFER:
            continue
        v = int(lg["data"][:66], 16)
        for a, sign in ((t[1], -1), (t[2], 1)):
            if "0x" + a[-40:].lower() == who:
                n, seen = n + sign * v, True
    return n if seen else None


def fee_usd_of(rec, max_fee, eth):
    """受領書から、実際に払ったガス代（USD）。L1 に書き込む分は、受領書にあればその値、無ければ決めておいた額。"""
    l1 = rec.get("l1Fee")
    return int(rec["gasUsed"], 16) * int(rec.get("effectiveGasPrice") or hex(max_fee), 16) / 1e18 * eth + (int(l1, 16) / 1e18 * eth if l1 else L1_FEE_USD)


class Bot:
    def __init__(self, limits, ledger, signer):
        self.limits, self.ledger, self.signer = limits, ledger, signer
        self.frm = OWNER if MODE == "send" else DRY
        self.watch, self.params, self.skip = {}, {}, {}
        self.t_watch = 0
        self.eth = (0.0, 0)
        try:
            self.s = json.loads((HERE / f"stats_{MODE}.json").read_text())
        except Exception:  # noqa: BLE001
            self.s = {}
        for k in ("blocks", "candidates", "sim_ok", "sim_positive", "sent", "landed", "reverted", "skipped", "errors", "setup_txs"):
            self.s.setdefault(k, 0)
        self.s.setdefault("skip_reasons", {})

    # --- 価格・見張り ---
    def eth_usd(self):
        p, t = self.eth
        if time.time() - t < 120 and p:
            return p
        pool = "0x" + call(V3_FACTORY, S_V3POOL + encode(["address", "address", "uint24"], [WETH, USDC, 500]))[12:32].hex()
        sq = word_int(call(pool, S_SLOT0))
        raw = (sq / 2 ** 96) ** 2
        p = raw * 1e12 if WETH < USDC else 1e12 / raw
        if not 100 < p < 100000:
            raise RuntimeError("eth price unreliable")
        self.eth = (p, time.time())
        return p

    def refresh_watch(self):
        j = SESSION.post(API, json={"query": Q, "variables": {"c": [CHAIN_ID]}}, timeout=30).json()
        mp = (j.get("data") or {}).get("marketPositions")
        if j.get("errors") or mp is None:      # 12-27：前は 0 人として、一覧を空にしていた
            raise RuntimeError("morpho api: " + str(j.get("errors") or "no data")[:120])
        items = mp.get("items") or []
        w = {}
        for it in items:
            m = it.get("market") or {}
            if (m.get("loanAsset") or {}).get("address", "").lower() != WETH or not m.get("marketId"):
                continue        # 返済に使えるのは WETH だけ（手元の ETH を包む）
            user, mid = it["user"]["address"].lower(), m["marketId"].lower()
            w[user + ":" + mid] = {"market": mid, "user": user}
        self.watch, self.t_watch = w, time.time()
        self.s["watching"] = len(w)

    def positions(self):
        need = sorted({w["market"] for w in self.watch.values()} - set(self.params))
        if need:
            for m, (ok, b) in zip(need, multicall([(MORPHO, S_PARAMS + bytes.fromhex(m[2:])) for m in need])):
                if ok and len(b) >= 160:
                    self.params[m] = [x.lower() if isinstance(x, str) else x for x in
                                      decode(["address", "address", "address", "address", "uint256"], b[:160])]
        keys = [k for k, w in self.watch.items() if w["market"] in self.params]
        mids = sorted({self.watch[k]["market"] for k in keys})
        oracles = sorted({self.params[m][2] for m in mids})
        res = multicall([(MORPHO, S_MKT + bytes.fromhex(m[2:])) for m in mids] + [(o, S_PRICE) for o in oracles]
                        + [(MORPHO, S_POS + bytes.fromhex(self.watch[k]["market"][2:]) + addr_word(self.watch[k]["user"])) for k in keys])
        mkt = {m: r for m, (ok, r) in zip(mids, res[:len(mids)]) if ok and len(r) >= 128}
        px = {o: word_int(r) for o, (ok, r) in zip(oracles, res[len(mids):len(mids) + len(oracles)]) if ok and len(r) >= 32}
        out = []
        for k, (ok, r) in zip(keys, res[len(mids) + len(oracles):]):
            w = self.watch[k]
            mp = self.params[w["market"]]
            if not ok or len(r) < 96 or w["market"] not in mkt or not px.get(mp[2]):
                continue
            shares, collateral = word_int(r, 1), word_int(r, 2)
            borrowed = to_assets_up(shares, word_int(mkt[w["market"]], 2), word_int(mkt[w["market"]], 3))
            if shares > 0 and collateral > 0 and liquidatable(borrowed, collateral, px[mp[2]], mp[4]):
                out.append({"key": k, "user": w["user"], "mp": mp, "borrowed": borrowed, "collateral": collateral, "price": px[mp[2]]})
        out.sort(key=lambda p: -p["borrowed"])
        return out

    # --- 試算 ---
    def simulate(self, mp, user, seized, real):
        """real=True は本物の残高で（送る直前）。→ (取った担保, 払った返済, calldata)"""
        data = liq_data(mp, user, seized)
        ov = None if real else funds_override(self.frm)
        ret = call(MORPHO, data, frm=self.frm, override=ov)
        s, r = decode(["uint256", "uint256"], ret[:64])
        return s, r, data

    def sell_weth(self, token, amount):
        """担保 amount を今 Uniswap v3 で WETH に売るといくらか（手数料 4 段の一番良いもの）。売り先が無ければ 0。"""
        if token == WETH:
            return amount, 0
        best, best_fee = 0, 0
        for fee in (100, 500, 3000, 10000):
            try:
                ret = call(QUOTER_V2, S_QUOTE + encode(["(address,address,uint256,uint24,uint160)"], [(token, WETH, amount, fee, 0)]))
                if word_int(ret) > best:
                    best, best_fee = word_int(ret), fee
            except Exception as e:  # noqa: BLE001
                if "revert" not in str(e).lower():      # 売り先が無い（取り消し）のではなく、読めなかった
                    self.s["quote_unread"] = self.s.get("quote_unread", 0) + 1
                continue
        return best, best_fee

    def sell_now(self, token, amount, fee, min_out, eth_usd, quote=None):
        """12-18 04:00 オーナー指示「評価額は実は違って損した、が絶対に無いように」：受け取った担保をすぐ Uniswap v3 で WETH に売る。
        受け取りが min_out（返済＋ガス代＝元値）＋この売りにかかる費用に届かなければ、承認も送らない・送ってもリバートする（損をして売らない）。
        → (成功, 受け取った WETH)。送ったのに結果が分からないときは Unsettled。"""
        if token == WETH:
            return True, amount
        if word_int(call(token, S_BALANCE + addr_word(OWNER))) < amount:      # もう手元に無い（人が動かした・前の売りが後から入った）
            self.s["sell_no_balance"] = self.s.get("sell_no_balance", 0) + 1
            return False, 0
        # 12-27：許可額が足りていれば承認しない。前は売れる見込みが立つたびに承認を送り、後の見積もりが落ちると承認の費用だけが増えた
        approve = word_int(call(token, S_ALLOWANCE + addr_word(OWNER) + addr_word(ROUTER02))) < amount
        _, max_fee, _ = self.fees()
        cost = lambda gas: int(gas * max_fee + L1_FEE_USD / eth_usd * 1e18)  # noqa: E731
        floor = min_out + cost(SELL_GAS_MAX) + (cost(APPROVE_GAS) if approve else 0)
        if quote is not None and quote < floor:
            self.s["sell_below_cost"] = self.s.get("sell_below_cost", 0) + 1
            return False, 0
        if approve and not self.send(token, S_APPROVE + encode(["address", "uint256"], [ROUTER02, amount]), APPROVE_GAS)[1]:
            return False, 0
        data = S_EXACT_IN + encode(["(address,address,uint24,address,uint256,uint256,uint160)"],
                                   [(token, WETH, fee, OWNER, amount, floor, 0)])
        try:
            est = int(rpc("eth_estimateGas", [{"from": OWNER, "to": ROUTER02, "data": "0x" + data.hex()}]), 16)
        except RpcError:
            return False, 0        # 今の値段では元値に届かない → 売らずに次の回に試す
        if est > SELL_GAS_MAX:     # 足りないガスで送れば必ず取り消しになり、ガス代だけを失う
            self.s["sell_gas_over"] = self.s.get("sell_gas_over", 0) + 1
            return False, 0
        h, ok, rec = self.send(ROUTER02, data, min(SELL_GAS_MAX, int(est * 1.3)))
        got = self.sold_amount(rec, floor) if ok else 0
        self.s["last_sell"] = {"tx": h, "ok": ok, "got_weth": got, "min_out": floor, "at": int(time.time())}
        if rec is None:
            raise Unsettled(h)
        return ok, got

    @staticmethod
    def sold_amount(rec, floor):
        """売りの受領書から、届いた WETH の量。12-27：前は財布の残高の差で、同じ財布の別の取引が混ざった。ログに無ければ、契約が守る最低額だけを数える。"""
        got = received(rec, WETH, OWNER)
        return floor if got is None else got

    def retry_unsold(self, eth_usd):
        """売れ残り（pending_sell）を、元値以上で売れるようになったら売る。元値未満では売らない。"""
        for hd in list(self.ledger.d.get("held", [])):
            if hd.get("sold_weth"):
                continue
            # 12-19：1 件目（sUSDX、12-17）は pending_sell・cost_weth の無い古い形で、売り直しの対象から漏れていた。元値は返済額で代用する
            amt, cost = int(hd["collateral_amount"]), int(hd.get("cost_weth") or hd.get("repaid_weth") or 0)
            if not cost:
                continue
            self.s["retry_checked"] = self.s.get("retry_checked", 0) + 1
            if hd.get("sell_tx"):      # 前に送った売りの結果がまだ分からない：先にそれを見る（二重に売らない）
                rec = rpc("eth_getTransactionReceipt", [hd["sell_tx"]])
                if rec and rec["status"] == "0x1":
                    self.settle_sale(hd, self.sold_amount(rec, cost), eth_usd)
                    continue
                if not rec and time.time() - hd.get("sell_at", 0) < SELL_WAIT_SEC:
                    continue
                hd.pop("sell_tx"), hd.pop("sell_at", None)
                self.ledger.save()
            q, fee = self.sell_weth(hd["collateral_token"], amt)
            if q >= cost and fee:
                try:
                    ok, got = self.sell_now(hd["collateral_token"], amt, fee, cost, eth_usd, q)
                except Unsettled as e:
                    hd["sell_tx"], hd["sell_at"] = e.tx, int(time.time())
                    self.ledger.save()
                    raise
                if ok and got >= cost:
                    self.settle_sale(hd, got, eth_usd)

    def settle_sale(self, hd, got, eth_usd):
        """売れた担保を一覧から外し、利益を帳簿に書く（1 件ごとに残す。前は最後にまとめてで、途中で落ちると一覧が古いままだった）。"""
        hd["pending_sell"], hd["sold_weth"] = False, str(got)
        self.ledger.d["held"] = [h for h in self.ledger.d["held"] if not h.get("sold_weth")]
        self.ledger.add(profit_usd=max(0, got - int(hd["repaid_weth"])) / 1e18 * eth_usd, sent=0)

    # --- 送信 ---
    def fees(self):
        base = int(rpc("eth_getBlockByNumber", ["latest", False])["baseFeePerGas"], 16)
        tip = max(int(rpc("eth_maxPriorityFeePerGas", []), 16), 10 ** 6)
        return base, base * 2 + tip, tip

    def send(self, to, data, gas):
        """1 件送り、結果を待つ。→ (ハッシュ, 成功したか, 受領書)。上限・停止スイッチを確かめ、最悪の額を押さえてから送り、使ったガス代を帳簿に書く。
        送らなかったときは NotSent。12-27：前は確かめが無く、受領書の読み取りが 1 回失敗すると、使ったガス代が帳簿に残らなかった。"""
        base, max_fee, tip = self.fees()
        eth = self.eth_usd()
        cost = gas * max_fee / 1e18 * eth + L1_FEE_USD
        why = risk_check(self.limits, self.ledger, 0.0, cost, max_fee, base, sell=True)
        if why:
            self.skip_reason(why)
            raise NotSent(why)
        nonce = int(rpc("eth_getTransactionCount", [OWNER, "pending"]), 16)
        raw = sign_tx({"chainId": CHAIN_ID, "nonce": nonce, "maxPriorityFeePerGas": tip, "maxFeePerGas": max_fee, "gas": gas,
                       "to": to, "value": 0, "data": "0x" + data.hex()}, self.signer)
        if not self.ledger.hold(cost, self.limits.get("n_daily_loss_usd", 0)):
            self.skip_reason("daily_loss_limit")
            raise NotSent("daily_loss_limit")
        booked = False
        try:
            if KILL.exists():      # 署名の間に停止スイッチが入った
                booked = True
                self.skip_reason("kill_switch")
                raise NotSent("kill_switch")
            try:
                h = rpc("eth_sendRawTransaction", [raw])
            except Exception as e:  # noqa: BLE001
                if isinstance(e, RuntimeError) and not any(x in str(e).lower() for x in SENT_ANYWAY):
                    booked = True          # 断られた：出ていない
                    raise
                h = "0x" + kec(bytes.fromhex(raw[2:])).hex()      # 届いたかもしれない：ハッシュで結果を見る
                self.s["send_unknown"] = self.s.get("send_unknown", 0) + 1
            self.s["sell_txs"] = self.s.get("sell_txs", 0) + 1
            rec = None
            for _ in range(60):
                time.sleep(1)
                try:
                    rec = rpc("eth_getTransactionReceipt", [h])
                except Exception:  # noqa: BLE001
                    rec = None
                if rec:
                    break
            booked = True
            self.ledger.add(loss_usd=fee_usd_of(rec, max_fee, eth) if rec else cost, sent=0)      # 分からなければ最悪の額
            return h, bool(rec) and rec["status"] == "0x1", rec
        finally:
            if not booked:
                self.ledger.add(loss_usd=cost, sent=0)
            self.ledger.release(cost)

    def skip_reason(self, why):
        self.s["skipped"] += 1
        self.s["skip_reasons"][why] = self.s["skip_reasons"].get(why, 0) + 1

    def note_error(self, e):
        self.s["errors"] = self.s.get("errors", 0) + 1
        self.s["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
        self.s["last_error_at"] = int(time.time())

    def step(self):
        self.s["blocks"] += 1
        # 12-19 オーナー指示「閉じ込めなどが起こらないように修正して」：新しい清算を送る部分はコードごと取り除いた（旗を戻しても送れない）。
        # 清算と売却が別の取引である限り、担保が売れずに残る恐れを 0 にできないため。同じ手口は、1 つの取引の中で全部売り、
        # 届かなければ取引ごと取り消す liq_morpho_base だけが受け持つ。この bot は手元の売れ残りの売り直し専用。
        # 売り直しは、清算できる借り手がいない回も毎回試す（前は候補がいる回だけだった）。
        # 12-27：一覧の更新より先に、別々に行う（前は、一覧を配る API が落ちている間、売り直しが 1 回も呼ばれなかった）。
        if MODE == "send" and self.ledger.d.get("held"):
            try:
                self.retry_unsold(self.eth_usd())
            except NotSent:
                pass               # 理由は skip_reasons に数えてある
            except Exception as e:  # noqa: BLE001
                self.note_error(e)
        if time.time() - self.t_watch > WATCH_SEC:
            self.refresh_watch()
        cands = self.positions()
        self.s["liquidatable_now"] = len(cands)
        if cands:
            self.s["skip_reasons"]["no_new_positions"] = self.s["skip_reasons"].get("no_new_positions", 0) + len(cands)

    def write_stats(self):
        self.s.update({"updated": time.time(), "mode": MODE, "held": self.ledger.d.get("held", [])[-10:],
                       "held_cost_usd": round(self.ledger.held_cost(), 4), "loss_total_usd": round(self.ledger.loss_total(), 4)})
        (HERE / f"stats_{MODE}.json").write_text(json.dumps(self.s, indent=1))

    def run(self):
        last = 0
        while True:
            if KILL.exists():
                time.sleep(30)
                continue
            try:
                self.step()
            except Exception as e:  # noqa: BLE001
                self.note_error(e)
            if time.time() - last > 30:
                self.write_stats()
                last = time.time()
            time.sleep(LOOP_SEC)


def main():
    limits = load_limits()
    ledger = Ledger(HERE / ("ledger.json" if MODE == "send" else "ledger_dryrun.json"))
    ledger.others = [LIVE / "ai_ledger.json"] + [HERE.parent / b / "ledger.json" for b in ("liq_flash_l2", "liq_morpho_base", "arb_cycle_polygon")]
    if MODE == "send":
        ledger.recover()       # 前の回が結果を待つ間に止まっていたら、押さえていた額を損に数える
    signer = KmsSigner(os.environ["KMS_KEY_ID"], OWNER) if MODE == "send" else None
    Bot(limits, ledger, signer).run()


if __name__ == "__main__":
    main()
