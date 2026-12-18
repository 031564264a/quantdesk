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
  - 返済に使うのは WETH だけ（ETH を包む。ガス代のために GAS_RESERVE_ETH は ETH のまま残す）。
12-17 15:50：今 Uniswap v3 で売っても返済の 9 割以上になる担保だけ取る（SELL_MIN_RATIO）。
12-18 04:00（オーナー指示「評価額が実は違って損した、が絶対に無いように」）：送るかは今 Uniswap v3 で売った額で決め、清算の直後に元値（返済＋ガス代）以上で売る。元値未満では売らずに持ち、売れるようになったら売る。
以前の限界：利益は「担保を Morpho のオラクル価格で数えた評価益」だった。担保を売ると評価より安いことがある（売れないから残っている清算もある）。
  担保は KMS のアドレスに残り、自動では売らない（stats の held に一覧。売るかはオーナーが決める）。
割り込み（サンドイッチ・フロントラン）はしない。誰でも呼べる清算の関数を、清算できる状態の借り手に対して呼ぶだけ。
本番用（実資金）。AI は起動・有効化しない。オーナーが live/requests/morpho_hold_base.md の手順で起動する。
"""
import json
import os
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
WRAP_USD = 3.5             # WETH が足りないとき、ETH から包む量
GAS_RESERVE_ETH = 0.0015   # ガス代のために ETH のまま残す量（約 2 ドル）
APPROVE_WETH = 10 ** 16    # Morpho への承認（0.01 WETH ≈ 13 ドル。必要なときだけ）
GAS_MAX = 600_000
L1_FEE_USD = 0.02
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


class Ledger:
    """日ごとの損益（UTC）と、持っている担保の一覧（held）。"""

    def __init__(self, path):
        self.path = Path(path)
        try:
            self.d = json.loads(self.path.read_text())
        except Exception:  # noqa: BLE001
            self.d = {}
        self.d.setdefault("held", [])

    def today(self):
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def day(self):
        return self.d.setdefault(self.today(), {"loss_usd": 0.0, "profit_usd": 0.0, "sent": 0})

    def loss_total(self):
        return sum(v.get("loss_usd", 0) for k, v in self.d.items() if isinstance(v, dict) and len(k) == 10)

    def held_cost(self):
        return sum(h.get("cost_usd", 0) for h in self.d["held"])

    def add(self, loss_usd=0.0, profit_usd=0.0, sent=1, held=None):
        day = self.day()
        day["loss_usd"] = round(day["loss_usd"] + loss_usd, 6)
        day["profit_usd"] = round(day["profit_usd"] + profit_usd, 6)
        day["sent"] += sent
        if held:
            self.d["held"].append(held)
        self.path.write_text(json.dumps(self.d, indent=1))


def risk_check(limits, ledger, repay_usd, gas_cap_usd, max_fee_wei, base_fee_wei):
    """送ってよいか。理由（文字列）を返す。None なら送ってよい。"""
    if KILL.exists():
        return "kill_switch"
    if repay_usd > MAX_REPAY_USD + 1e-9:
        return "repay_over_cap"
    if repay_usd * DRAWDOWN + gas_cap_usd > limits.get("x_per_tx_usd", 0):
        return "per_tx_limit"
    if ledger.day()["loss_usd"] + gas_cap_usd > limits.get("n_daily_loss_usd", 0):
        return "daily_loss_limit"
    if ledger.held_cost() + ledger.loss_total() + repay_usd + gas_cap_usd > limits.get("X_total_at_risk_usd", 0):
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
        items = (SESSION.post(API, json={"query": Q, "variables": {"c": [CHAIN_ID]}}, timeout=30).json().get("data") or {})
        items = (items.get("marketPositions") or {}).get("items", [])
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
            except Exception:  # noqa: BLE001
                continue
        return best, best_fee

    def sell_now(self, token, amount, fee, min_out, eth_usd):
        """12-18 04:00 オーナー指示「評価額は実は違って損した、が絶対に無いように」：受け取った担保をすぐ Uniswap v3 で WETH に売る。
        受け取りが min_out（返済＋ガス代＝元値）未満ならリバートする（損をして売らない）。→ (成功, 受け取った WETH)"""
        if token == WETH:
            return True, amount
        h, ok, used = self.send(token, S_APPROVE + encode(["address", "uint256"], [ROUTER02, amount]), 80_000)
        self.ledger.add(loss_usd=used / 1e18 * eth_usd, sent=0)
        if not ok:
            return False, 0
        before = word_int(call(WETH, S_BALANCE + addr_word(OWNER)))
        data = S_EXACT_IN + encode(["(address,address,uint24,address,uint256,uint256,uint160)"],
                                   [(token, WETH, fee, OWNER, amount, min_out, 0)])
        try:
            gas = min(400_000, int(int(rpc("eth_estimateGas", [{"from": OWNER, "to": ROUTER02, "data": "0x" + data.hex()}]), 16) * 1.3))
        except RpcError:
            return False, 0        # 今の値段では元値に届かない → 売らずに次の回に試す
        h, ok, used = self.send(ROUTER02, data, gas)
        self.ledger.add(loss_usd=used / 1e18 * eth_usd, sent=0)
        got = word_int(call(WETH, S_BALANCE + addr_word(OWNER))) - before
        self.s["last_sell"] = {"tx": h, "ok": ok, "got_weth": got, "min_out": min_out, "at": int(time.time())}
        return ok, got

    def retry_unsold(self, eth_usd):
        """売れ残り（pending_sell）を、元値以上で売れるようになったら売る。元値未満では売らない。"""
        changed = False
        for hd in self.ledger.d.get("held", []):
            if not hd.get("pending_sell"):
                continue
            amt, cost = int(hd["collateral_amount"]), int(hd["cost_weth"])
            q, fee = self.sell_weth(hd["collateral_token"], amt)
            if q >= cost and fee:
                ok, got = self.sell_now(hd["collateral_token"], amt, fee, cost, eth_usd)
                if ok and got >= cost:
                    hd["pending_sell"], hd["sold_weth"] = False, str(got)
                    self.ledger.add(profit_usd=(got - int(hd["repaid_weth"])) / 1e18 * eth_usd, sent=0)
                    changed = True
        if changed:
            self.ledger.d["held"] = [h for h in self.ledger.d["held"] if not h.get("sold_weth")]
            self.ledger.path.write_text(json.dumps(self.ledger.d, indent=1))

    # --- 送信 ---
    def fees(self):
        base = int(rpc("eth_getBlockByNumber", ["latest", False])["baseFeePerGas"], 16)
        tip = max(int(rpc("eth_maxPriorityFeePerGas", []), 16), 10 ** 6)
        return base, base * 2 + tip, tip

    def send(self, to, data, gas, value=0):
        base, max_fee, tip = self.fees()
        nonce = int(rpc("eth_getTransactionCount", [OWNER, "pending"]), 16)
        tx = {"chainId": CHAIN_ID, "nonce": nonce, "maxPriorityFeePerGas": tip, "maxFeePerGas": max_fee, "gas": gas,
              "to": to, "value": value, "data": "0x" + data.hex()}
        h = rpc("eth_sendRawTransaction", [sign_tx(tx, self.signer)])
        for _ in range(60):
            time.sleep(1)
            rec = rpc("eth_getTransactionReceipt", [h])
            if rec:
                used = int(rec["gasUsed"], 16) * int(rec.get("effectiveGasPrice", hex(max_fee)), 16)
                return h, rec["status"] == "0x1", used
        return h, False, gas * max_fee

    def ensure_weth(self, need_wei, eth_usd):
        """返済に足りる WETH と Morpho への承認を用意する（足りなければ ETH を包む・承認する）。→ 理由 or None"""
        bal = word_int(call(WETH, S_BALANCE + addr_word(OWNER)))
        if bal < need_wei:
            wrap = int(WRAP_USD / eth_usd * 1e18)
            eth = int(rpc("eth_getBalance", [OWNER, "latest"]), 16)
            if eth - wrap < int(GAS_RESERVE_ETH * 1e18):
                return "not_enough_eth"
            h, ok, used = self.send(WETH, S_DEPOSIT, 80_000, value=wrap)
            self.s["setup_txs"] += 1
            self.ledger.add(loss_usd=used / 1e18 * eth_usd, sent=0)
            if not ok:
                return "wrap_failed"
        alw = word_int(call(WETH, S_ALLOWANCE + addr_word(OWNER) + addr_word(MORPHO)))
        if alw < need_wei:
            h, ok, used = self.send(WETH, S_APPROVE + encode(["address", "uint256"], [MORPHO, APPROVE_WETH]), 80_000)
            self.s["setup_txs"] += 1
            self.ledger.add(loss_usd=used / 1e18 * eth_usd, sent=0)
            if not ok:
                return "approve_failed"
        return None

    def skip_reason(self, why):
        self.s["skipped"] += 1
        self.s["skip_reasons"][why] = self.s["skip_reasons"].get(why, 0) + 1

    def step(self):
        if time.time() - self.t_watch > WATCH_SEC:
            self.refresh_watch()
        self.s["blocks"] += 1
        cands = self.positions()
        self.s["liquidatable_now"] = len(cands)
        if not cands:
            return
        eth_usd = self.eth_usd()
        if MODE == "send":
            self.retry_unsold(eth_usd)
        if not NEW_POSITIONS:
            self.s["skip_reasons"]["no_new_positions"] = self.s["skip_reasons"].get("no_new_positions", 0) + len(cands)
            return
        gas_price = int(rpc("eth_gasPrice", []), 16)
        now = time.time()
        for p in [c for c in cands if self.skip.get(c["key"], 0) < now][:MAX_CANDIDATES]:
            self.s["candidates"] += 1
            mp, user = p["mp"], p["user"]
            seized = seize_for(int(MAX_REPAY_USD / eth_usd * 1e18), p["collateral"], p["price"], mp[4])
            if seized <= 0:
                continue
            try:
                s, r, data = self.simulate(mp, user, seized, real=False)
            except RpcError as e:
                self.skip[p["key"]] = now + SKIP_SEC
                self.skip_reason("sim_revert:" + str(e.err.get("message", ""))[:30])
                continue
            self.s["sim_ok"] += 1
            # 12-18 04:00：利益はオラクルの評価ではなく「今 Uniswap v3 で売った額」で数える。清算・承認・売却の 3 回分のガス代を引く。
            sell, sell_fee = self.sell_weth(mp[1], s)
            gas_usd = (GAS_MAX // 2 + 80_000 + 200_000) * gas_price / 1e18 * eth_usd + 3 * L1_FEE_USD
            net = (sell - r) / 1e18 * eth_usd - gas_usd
            repay_usd = r / 1e18 * eth_usd
            self.s["sim_best_net_usd"] = round(max(self.s.get("sim_best_net_usd", -1e9), net), 4)
            if not sell or (mp[1] != WETH and not sell_fee):
                self.skip[p["key"]] = now + SKIP_SEC
                self.skip_reason("not_sellable")       # 売り先が無い担保は取らない
                continue
            if net < MIN_NET_USD:
                self.skip[p["key"]] = now + 60
                self.skip_reason("net_below_min_after_sale")
                continue
            self.s["sim_positive"] += 1
            self.s["last_positive"] = {"user": user, "market": p["key"].split(":")[1][:18], "repay_usd": round(repay_usd, 4),
                                       "net_usd": round(net, 4), "at": int(now)}
            if MODE != "send":
                self.skip[p["key"]] = now + SKIP_SEC
                continue
            base, max_fee, _ = self.fees()
            why = risk_check(self.limits, self.ledger, repay_usd, GAS_MAX * max_fee / 1e18 * eth_usd + L1_FEE_USD, max_fee, base)
            if why:
                self.skip_reason(why)
                self.skip[p["key"]] = now + SKIP_SEC
                continue
            why = self.ensure_weth(r, eth_usd)
            if why:
                self.skip_reason(why)
                self.skip[p["key"]] = now + SKIP_SEC
                continue
            try:     # 本物の残高で同じ取引を確かめ直す（承認・残高・清算できる状態）
                s, r, data = self.simulate(mp, user, seized, real=True)
                gas = min(GAS_MAX, int(int(rpc("eth_estimateGas", [{"from": OWNER, "to": MORPHO, "data": "0x" + data.hex()}]), 16) * 1.3))
            except RpcError as e:
                self.skip[p["key"]] = now + SKIP_SEC
                self.skip_reason("real_sim_revert:" + str(e.err.get("message", ""))[:30])
                continue
            h, ok, used = self.send(MORPHO, data, gas)
            self.s["sent"] += 1
            gas_paid = used / 1e18 * eth_usd
            if ok:
                self.s["landed"] += 1
                self.ledger.add(loss_usd=gas_paid)
                cost_weth = r + int(gas_paid / eth_usd * 1e18)          # 元値＝返済＋このガス代
                min_out = max(cost_weth, int(sell * 0.99))                 # 見積もりから 1% 以上悪ければ売らない
                okc, got = self.sell_now(mp[1], s, sell_fee, min_out, eth_usd)
                if okc and got >= cost_weth:
                    self.ledger.add(profit_usd=(got - r) / 1e18 * eth_usd, sent=0)
                else:   # すぐ売れなかった：元値以上で売れるまで持ち、毎回試す（元値未満では売らない）
                    self.ledger.add(sent=0, held={
                        "tx": h, "at": int(time.time()), "market": p["key"].split(":")[1], "collateral_token": mp[1],
                        "collateral_amount": str(s), "repaid_weth": str(r), "cost_weth": str(cost_weth),
                        "cost_usd": round(r / 1e18 * eth_usd, 4), "pending_sell": True,
                        "mark_usd_at_entry": round(s * p["price"] // 10 ** 36 / 1e18 * eth_usd, 4)})
            else:
                self.s["reverted"] += 1
                self.ledger.add(loss_usd=gas_paid)
            self.s["last_tx"] = {"tx": h, "ok": ok, "gas_usd": round(gas_paid, 5), "at": int(time.time())}
            self.skip[p["key"]] = now + SKIP_SEC
            break       # 1 回に 1 件だけ送る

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
                self.s["errors"] += 1
                self.s["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
            if time.time() - last > 30:
                self.write_stats()
                last = time.time()
            time.sleep(LOOP_SEC)


def main():
    limits = load_limits()
    ledger = Ledger(HERE / ("ledger.json" if MODE == "send" else "ledger_dryrun.json"))
    signer = KmsSigner(os.environ["KMS_KEY_ID"], OWNER) if MODE == "send" else None
    Bot(limits, ledger, signer).run()


if __name__ == "__main__":
    main()
