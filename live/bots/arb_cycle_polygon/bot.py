"""arb_cycle_polygon：Polygon の循環裁定（Uniswap v3 と V2 型 DEX のあいだ）を 1 取引で行う本番用 bot（MODE=dryrun／send）。

なぜ（オーナー指示 12-15 22:40「paper で利益が出る可能性のあるやつは全部デプロイする」）：
  bots/ds_arb_paper_polygon（paper）が、100 USDC の往復の実見積もり（第 1 脚の実出力を第 2 脚に入れる）で
  推定純益プラスを 20 回（合計 153.8 ドル、最大 1 回 15.0 ドル：USDC→WPOL を Uniswap v3 0.05%、WPOL→USDC を V2 型）出した。
  失敗しても損はガス代だけの手口なので、live-release の 1A（推定で 1 回プラス → 候補、送る直前に毎回試算）で出す。
まねた相手：bots/ds_arb_paper_polygon の根拠の稼ぎ手（notes/earners/polygon-0xb747a8d8.md、V2 型 DEX の往復）。
  署名・上限の確認は live/bots/liq_morpho_base を写した（import はしない。bot は自己完結）。
仕組み：
  1. 起動時に USDC と WPOL・WETH のプールを集める（Uniswap v3 の 4 つの手数料、QuickSwap v2・SushiSwap v2。V2 の工場はルーターの factory() で読む）。
  2. 新しいブロックごとに、全部の「USDC → X（プール A）→ USDC（プール B）」を 4 つの額で、Multicall3 に 1 回でまとめて試算する
     （契約の owner を Multicall3 に置いた仮の契約を state override で置く。送らない）。
  3. 利益（USDC）− ガス代 が 0.01 ドルを超えたら、send は本物の契約に、同じ取引をもう一度 eth_call で確かめてから KMS で署名して送る。
最大損失の保証（guarantor: flashloan_revert）：Aave v3 のフラッシュローンを返せなければ全体がリバート、
  利益が minProfit 未満でもリバート。失うのはガス代だけ。送る前に停止スイッチ・1 回と 1 日の損失上限・ガス価格の上限を確かめる。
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
NAME = "arb_cycle_polygon"
MODE = os.environ.get("MODE", "dryrun")
LANE = "live" if MODE == "send" else "paper"
CHAIN = "polygon"
CHAIN_ID = 137
RELAY = f"http://127.0.0.1:8545/{LANE}/{CHAIN}"
HDR = {"X-QD-Caller": NAME, "X-QD-Fresh": "1"}
KILL = Path("/etc/quantdesk/KILL")
AAVE_POOL = "0x794a61358D6845594F94dc1DB02A252b5b4814aD"     # Aave v3 Pool（Polygon。live/bots/liq_flash_l2 と同じ）
USDC = "0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359"          # bots/ds_arb_paper_polygon と同じ
WPOL = "0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270"
WETH = "0x7ceB23fD6bC0adD59E62ac25578270cFf1b9f619"
UNI_V3_FACTORY = "0x1F98431c8aD98523631AE4a59f267346ea31F984"  # Uniswap v3（bots/atomic_arb_arb1 と同じ正規のアドレス）
V2_ROUTERS = {"quickswap_v2": "0xa5E0829CaCEd8FfDD4De3c43696c57F7D7A678ff",   # bots/ds_arb_paper_polygon と同じ
              "sushiswap_v2": "0x1b02dA8Cb0d097eB8D57A175b88c7D8b47997506"}
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
OWNER = os.environ.get("KMS_ADDRESS", "0x721c2C3c94f6A5ad72673aefd150A405Ce79a1D3")
DRY_ADDR = "0x00000000000000000000000000000000000f1a56"
ART = json.loads((HERE / "CycleArb.json").read_text())
RUNTIME = ART["deployedBytecode"]
CONTRACT = os.environ.get("CONTRACT_POLYGON", "") if MODE == "send" else DRY_ADDR

TOKENS = {"WPOL": WPOL, "WETH": WETH}
UNI_FEES = (100, 500, 3000, 10000)
SIZES_USDC = (5, 25, 100, 400)
USDC_DEC = 6
HEAD_POLL_SEC = 0.5
CHUNK = 20                  # 1 回の eth_call にまとめる試算の数（1 つ 30 万ガスほど）。12-16 00:20 Opus（P53）：60 では公開ノードの eth_call ガス上限に当たり out of gas（errors 737／1,536 ブロック）
GAS_EST = 350_000           # 試算の段階のガスの見込み（送るときは eth_estimateGas×1.3）
GAS_LIMIT_MAX = 1_500_000
SAFETY_USD = 0.01
L1_FEE_USD = 0.0
POOLS_REFRESH_SEC = 3600
TRY_ROUTES = 3              # 1 ブロックで、利益の大きい順に確かめ直す道の数（1 本目が通らなければ次の道）
# 12-24 オーナー決定（案 C）：同じアドレスから送るプログラムは、最後に出した番号と時刻をチェーンごとのファイル（live/nonce/polygon.json）で見せ合う。
# 形は live/bots/liq_flash_l2/bot.py と同じ（bot は自己完結なので写し）
NONCE_KEEP_SEC, NONCE_CHAIN = 10, "polygon"
# 断りの文でも、取引はもう届いている・届いたか分からない（no_answer は中継が「どの提供元からも返事が無い」と返す印）
SENT_ANYWAY = ("already known", "known transaction", "alreadyknown", "no_answer")


def kec(b):
    k = keccak.new(digest_bits=256)
    k.update(b if isinstance(b, bytes) else b.encode())
    return k.digest()


def sel(sig):
    return kec(sig)[:4]


S_EXEC = sel("execute(address,uint256,(address,uint8,address)[],uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_V3POOL = sel("getPool(address,address,uint24)")
S_PAIR = sel("getPair(address,address)")
S_FACTORY = sel("factory()")
S_LIQ = sel("liquidity()")
SESSION = requests.Session()
ZERO = "0x" + "0" * 40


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


# ---------- 損失の帳簿（日ごと、UTC） ----------
# 12-27（レビューの直し）：帳簿は live/bots/liq_morpho_base/bot.py と同じ形にした（bot は自己完結なので写し）。前は、あるのに読めない帳簿を
# 空とみなして今日の損を 0 に戻し、書く途中で止まると帳簿が壊れ、結果を待つ間の最悪の額を 1 日の上限に数えていなかった。
class Ledger:
    def __init__(self, path):
        self.path = Path(path)
        try:
            self.d = json.loads(self.path.read_text())
        except FileNotFoundError:
            self.d = {}          # あるのに読めないときは例外（12-23 meta、P150：前は空とみなし、今日の損を 0 に戻していた）
        self.held, self.lock = 0.0, threading.RLock()
        self.held_path = None    # recover() を呼んだ本番だけ、押さえた額をファイルにも残す

    @staticmethod
    def _write(path, d):
        """別のファイルに書いて入れ替える（途中で止まっても、前の中身か新しい中身のどちらかが残る）。"""
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(d, indent=1))
        os.replace(tmp, path)

    def recover(self):
        """本番の起動時に 1 度：前の回が結果を待つ間に止まっていたら、押さえていた最悪の額をその日の損に数える（P150）。
        以後は、押さえた額を送る前にファイルへ残す。戻り値は数えた額。"""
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
                self._write(self.path, self.d)
                self._write(p, {"day": h["day"], "usd": 0.0})      # 損に数えた後で消す（間で止まれば 2 重に数える＝安全な側）
            self.held_path = p
            return usd

    def today(self):
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def hold(self, usd, day_cap):
        """送る直前に最悪の額を押さえる。1 日の上限を超えるなら押さえず False（確かめと押さえを同時にして、並んだ送信が一緒に超えないように）。"""
        with self.lock:
            if self.loss_today() + usd > day_cap:
                return False
            if self.held_path:        # 送る前に残す。書けなければ例外（送らない）
                self._write(self.held_path, {"day": self.today(), "usd": self.held + usd})
            self.held += usd
            if self.held_path and self.loss_today() > day_cap:      # 12-27：書いた後でもう一度。別のプログラムと同時に押さえても、必ずどちらかが相手の分を見て引く
                self.release(usd)
                return False
            return True

    def release(self, usd):
        with self.lock:
            self.held = max(0.0, self.held - usd)
            if self.held < 1e-9:
                self.held = 0.0
            if self.held_path:
                try:
                    self._write(self.held_path, {"day": self.today(), "usd": self.held})
                except OSError as e:      # 消せなければ、次の起動で損に数える（多めに数える側）。後始末は続ける
                    print("ledger_held", str(e)[:120], flush=True)

    others = ()          # ほかの本番 bot の帳簿。1 日の上限は全部の bot の合計で数える（12-23 オーナー指示「1 日の上限 20 ドル」。前は bot ごとに別々だった）

    def own_today(self):
        return self.d.get(self.today(), {}).get("loss_usd", 0.0)

    def loss_today(self):
        """今日の損＋結果を待っている取引の最悪の額（12-23：結果を待たずに次を送るので、待っている分も上限に数える）＋ほかの bot の損。"""
        n = self.own_today() + self.held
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
        """ほかの bot が結果を待っている送信の、最悪の額（12-27。前は終わった分だけを数え、待っている間は互いに見えなかった）。"""
        ai = Path(p).name == "ai_ledger.json"      # 送る係（live/ai_live.py）は取引ごとに残す
        try:
            h = json.loads(Path(p).with_name("ai_pending.json" if ai else "ledger_held.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            return 0.0
        if ai:
            return sum(float(j.get("cost") or 0.0) for j in (h.get("jobs") or {}).values())
        return max(0.0, float(h.get("usd") or 0.0)) if h.get("day") == self.today() else 0.0

    def add(self, loss_usd=0.0, profit_usd=0.0):
        with self.lock:
            day = self.d.setdefault(self.today(), {"loss_usd": 0.0, "profit_usd": 0.0, "sent": 0})
            day["loss_usd"] = round(day["loss_usd"] + loss_usd, 6)
            day["profit_usd"] = round(day["profit_usd"] + profit_usd, 6)
            day["sent"] += 1
            self._write(self.path, self.d)


def preflight(cost_cap_usd, limits, ledger, chain, max_fee_wei, base_fee_wei):
    """送ってよいかの最終確認。理由（文字列）を返す。None なら送ってよい。"""
    if KILL.exists():
        return "kill_switch"
    if cost_cap_usd > limits.get("x_per_tx_usd", 0):
        return "gas_cost_over_per_tx_limit"
    if ledger.loss_today() + cost_cap_usd > limits.get("n_daily_loss_usd", 0):
        return "daily_loss_limit"
    cap_gwei = limits.get("max_gas_gwei", {}).get(chain, 0)
    if cap_gwei <= 0:
        return "chain_not_allowed"
    if max_fee_wei > cap_gwei * 1e9 or base_fee_wei > cap_gwei * 1e9:
        return "gas_price_over_cap"
    return None


# ---------- 署名（EIP-1559、KMS） ----------
SECP_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141


def der_to_rs(der):
    """KMS が返す DER の ECDSA 署名を (r, s) にする。s は小さい側にそろえる（EIP-2）。"""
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
    """秘密鍵は KMS の外に出ない。サーバーの EC2 ロールでだけ署名できる。"""

    def __init__(self, key_id, address):
        import boto3
        self.kms = boto3.client("kms", region_name=os.environ.get("AWS_REGION", "us-east-1"))
        self.key_id, self.address = key_id, address

    def sign_digest(self, digest):
        der = self.kms.sign(KeyId=self.key_id, Message=digest, MessageType="DIGEST",
                            SigningAlgorithm="ECDSA_SHA_256")["Signature"]
        r, s = der_to_rs(der)
        return recover_v(digest, r, s, self.address), r, s


def _addr(a):
    return bytes.fromhex(a[2:]) if a else b""


def tx_fields(tx):  # noqa: D103
    return [tx["chainId"], tx["nonce"], tx["maxPriorityFeePerGas"], tx["maxFeePerGas"], tx["gas"],
            _addr(tx["to"]), tx["value"], bytes.fromhex(tx["data"][2:]), []]


def sign_tx(tx, signer):
    """EIP-1559 のトランザクションに署名し、eth_sendRawTransaction に渡す 16 進を返す。"""
    import rlp  # 送信のときだけ使う（試し打ちでは不要）
    digest = kec(b"\x02" + rlp.encode(tx_fields(tx)))
    v, r, s = signer.sign_digest(digest)
    return "0x" + (b"\x02" + rlp.encode(tx_fields(tx) + [v, r, s])).hex()


# ---------- RPC ----------
def rpc(method, params, timeout=10):
    j = SESSION.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, headers=HDR,
                     timeout=timeout).json()
    if "error" in j:
        raise RuntimeError(json.dumps(j["error"])[:300])
    return j["result"]


def call(to, data, frm=None, override=None, timeout=15):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    return bytes.fromhex(rpc("eth_call", [tx, "latest"] + ([override] if override else []), timeout)[2:])


CHUNK_STATS = {"chunks": 0, "chunk_errors": 0}


def multicall(calls, override=None):
    # 12-16 01:20 Opus（P53 の 2 回目）：CHUNK 60→20 でも周の失敗は 48%→56%（00:20 以降 484/858 ブロック）。
    # 1 つのまとまりが out of gas になると、その周の残り全部を捨てていた。失敗したまとまりだけ (False, b"") にして続ける。
    out = []
    for i in range(0, len(calls), CHUNK):
        part = calls[i:i + CHUNK]
        CHUNK_STATS["chunks"] += 1
        try:
            ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]), override=override,
                       timeout=20)
            out += decode(["(bool,bytes)[]"], ret)[0]
        except Exception as e:  # noqa: BLE001
            CHUNK_STATS["chunk_errors"] += 1
            CHUNK_STATS["chunk_last_error"] = str(e)[:120]
            out += [(False, b"chunk_error")] * len(part)
    return out


def sim_override(owner):
    """仮の契約を DRY_ADDR に置く。owner を Multicall3 にすると、全部の試算を 1 回の eth_call にまとめられる。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(owner), slot(1): word(AAVE_POOL)}}}


def exec_data(amount, route, min_profit):
    return S_EXEC + encode(["address", "uint256", "(address,uint8,address)[]", "uint256"],
                           [USDC, amount, [tuple(h) for h in route], min_profit])


def find_pools(x):
    """USDC と x のプール [(pool, kind, 名前)]。kind 0 = Uniswap v3、3 = V2 型。"""
    calls, names = [], []
    ab = encode(["address", "address"], [USDC, x])
    for f in UNI_FEES:
        calls.append((UNI_V3_FACTORY, S_V3POOL + ab + encode(["uint24"], [f])))
        names.append((0, f"uni_v3_{f}"))
    facs = multicall([(r, S_FACTORY) for r in V2_ROUTERS.values()])
    for (name, _), (ok, ret) in zip(V2_ROUTERS.items(), facs):
        if ok and len(ret) >= 32:
            calls.append(("0x" + ret[12:32].hex(), S_PAIR + ab))
            names.append((3, name))
    out = []
    for (kind, name), (ok, ret) in zip(names, multicall(calls)):
        if ok and len(ret) >= 32 and "0x" + ret[12:32].hex() != ZERO:
            out.append(("0x" + ret[12:32].hex(), kind, name))
    return out


def build_routes(pools_by_token):
    """USDC → X（A）→ USDC（B）、A と B は別のプール。"""
    routes = []
    for sym, pools in pools_by_token.items():
        x = TOKENS[sym]
        for a in pools:
            for b in pools:
                if a[0] != b[0]:
                    routes.append({"name": f"{sym}:{a[2]}>{b[2]}", "hops": [(a[0], a[1], x), (b[0], b[1], USDC)]})
    return routes


def nonce_dir():
    return Path(os.environ.get("QD_NONCE_DIR") or HERE.parents[1] / "nonce")


def nonce_shared(now=None):
    """ほかのプログラムも含めて、このアドレスが Polygon で最後に出した番号。無い・古い・読めない・別のアドレスのものは -1。"""
    try:
        j = json.loads((nonce_dir() / f"{NONCE_CHAIN}.json").read_text(encoding="utf-8"))
        if str(j.get("owner", "")).lower() == OWNER.lower() and 0 <= (time.time() if now is None else now) - float(j["t"]) < NONCE_KEEP_SEC:
            return int(j["nonce"])
    except Exception:  # noqa: BLE001
        pass
    return -1


def nonce_share(nonce):
    """送った番号を書く。もっと先の番号がもう書いてあれば書かない。失敗しても何も起こさない。"""
    try:
        if nonce_shared() > nonce:
            return False
        d = nonce_dir()
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / f".{NONCE_CHAIN}.{os.getpid()}.{threading.get_ident()}.tmp"
        tmp.write_text(json.dumps({"nonce": int(nonce), "t": time.time(), "owner": OWNER.lower(), "by": NAME}), encoding="utf-8")
        os.replace(tmp, d / f"{NONCE_CHAIN}.json")
        return True
    except Exception:  # noqa: BLE001
        return False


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


class Bot:
    def __init__(self, limits, ledger, signer):
        self.limits, self.ledger, self.signer = limits, ledger, signer
        try:
            self.s = json.loads((HERE / f"stats_{MODE}.json").read_text())
        except Exception:  # noqa: BLE001
            self.s = {}
        for k in ("blocks", "sims", "sim_ok", "sim_positive", "skipped", "sent", "landed", "reverted", "errors"):
            self.s.setdefault(k, 0)
        self.s.setdefault("sim_best_net_usd", None)
        self.s.setdefault("positive_by_route", {})
        self.routes, self.routes_t = [], 0
        self.pol_usd = None
        self.last_head = None
        self.outdated = False
        self.checked = MODE != "send"      # send で、契約の版を確かめ終わったか。終わるまで試算も送信もしない（12-27）
        self.last_nonce = -1

    def refresh(self):
        pools = {sym: find_pools(x) for sym, x in TOKENS.items()}
        self.routes = build_routes(pools)
        self.routes_t = time.time()
        self.s["pools"] = {sym: [p[2] for p in v] for sym, v in pools.items()}
        self.s["routes"] = len(self.routes)
        try:
            j = requests.get("https://coins.llama.fi/prices/current/coingecko:matic-network,coingecko:polygon-ecosystem-token",
                             timeout=10).json()["coins"]
            self.pol_usd = float((j.get("coingecko:polygon-ecosystem-token") or j.get("coingecko:matic-network"))["price"])
        except Exception:  # noqa: BLE001
            pass

    def gas_quote(self):
        blk = rpc("eth_getBlockByNumber", ["latest", False])
        base = int(blk["baseFeePerGas"], 16)
        try:
            tip = int(rpc("eth_maxPriorityFeePerGas", []), 16)
        except RuntimeError:
            tip = 30 * 10 ** 9
        return base, base * 2 + tip, tip

    def scan(self, head):
        jobs = [(r, size) for r in self.routes for size in SIZES_USDC]
        calls = [(DRY_ADDR, exec_data(size * 10 ** USDC_DEC, r["hops"], 0)) for r, size in jobs]
        res = multicall(calls, override=sim_override(MULTICALL3))
        self.s["sims"] += len(calls)
        wins = []
        for (r, size), (ok, ret) in zip(jobs, res):
            if not ok or len(ret) < 32:
                # 12-16 Opus（P53）：失敗の理由（先頭 4 バイト）を数える。損の出る一周（利益不足）と壊れた試算を分ける
                rk = self.s.setdefault("fail_by_kind", {})
                k = "chunk_error" if ret == b"chunk_error" else (ret[:4].hex() if ret else "empty")
                rk[k] = rk.get(k, 0) + 1
                continue
            self.s["sim_ok"] += 1
            profit = decode(["uint256"], ret[:32])[0]
            wins.append({"route": r, "size": size, "profit": profit, "profit_usd": profit / 10 ** USDC_DEC})
        if not wins:
            return
        base, max_fee, tip = self.gas_quote()
        cost = GAS_EST * max_fee / 1e18 * (self.pol_usd or 0.25) + L1_FEE_USD
        # 12-27：道ごとにいちばん良い額を 1 つずつ、利益の大きい順に。前は全体で 1 本だけを選び、それが確かめ直しやガス代で落ちると、次の道を試さなかった
        best = {}
        for w in sorted(wins, key=lambda w: -w["profit_usd"]):
            if w["profit_usd"] - cost > SAFETY_USD:
                best.setdefault(w["route"]["name"], w)
        if not best:
            return
        top = next(iter(best.values()))
        net = top["profit_usd"] - cost
        self.s["sim_positive"] += 1
        self.s["sim_best_net_usd"] = max(self.s["sim_best_net_usd"] or net, net)
        pr = self.s["positive_by_route"]
        pr[top["route"]["name"]] = pr.get(top["route"]["name"], 0) + 1

        def event(w):
            return {"block": head, "t": time.time(), "mode": MODE, "route": w["route"]["name"], "size_usdc": w["size"],
                    "profit_usd": round(w["profit_usd"], 6), "gas_cost_usd": round(cost, 6), "net_usd": round(w["profit_usd"] - cost, 6)}
        if MODE != "send" or self.outdated:
            log_event({"event": "dryrun" if not self.outdated else "outdated_sim", **event(top)})
            return
        if not self.pol_usd:      # 12-27：POL の値段を読めていないのに 0.25 ドルと仮定して送っていた。ガス代を数えられないので送らない
            self.s["skipped"] += 1
            log_event({"event": "skip_no_price", **event(top)})
            return
        for w in list(best.values())[:TRY_ROUTES]:
            if self.send(w, event(w), base, max_fee, tip):
                return

    def send(self, best, ev, base, max_fee, tip):
        """確かめ直して送る。→ True：送った・上限などで止めた（次の道も試さない）、False：この道はだめ（次の道へ）。"""
        amount = best["size"] * 10 ** USDC_DEC
        data0 = exec_data(amount, best["route"]["hops"], 0)
        try:   # 本物の契約で、同じ取引をもう一度試算（ここでリバートすれば送らない）
            ret = call(CONTRACT, data0, frm=OWNER)
            profit = decode(["uint256"], ret[:32])[0]
            est = int(rpc("eth_estimateGas", [{"from": OWNER, "to": CONTRACT, "data": "0x" + data0.hex()}]), 16)
        except RuntimeError as e:
            self.s["skipped"] += 1
            log_event({"event": "skip_recheck_revert", **ev, "err": str(e)[:120]})
            return False
        if est > GAS_LIMIT_MAX:      # 12-27：前は上限で切って送っていた。足りないガスで送れば必ず取り消しになり、ガス代だけを失う
            self.s["skipped"] += 1
            log_event({"event": "skip_gas_over", **ev, "est": est})
            return False
        gas = min(int(est * 1.3), GAS_LIMIT_MAX)
        pol = self.pol_usd
        cost = gas * max_fee / 1e18 * pol + L1_FEE_USD
        net = profit / 10 ** USDC_DEC - cost
        ev = {**ev, "gas": gas, "gas_cost_cap_usd": round(cost, 6), "net_usd": round(net, 6)}
        if net < SAFETY_USD:
            self.s["skipped"] += 1
            log_event({"event": "skip_unprofitable", **ev})
            return False
        why = preflight(cost, self.limits, self.ledger, CHAIN, max_fee, base)
        if why:
            self.s["skipped"] += 1
            log_event({"event": "skip_" + why, **ev})
            return True
        need = int((cost + SAFETY_USD) * 10 ** USDC_DEC) + 1
        min_profit = min(profit, max(profit * 8 // 10, need))      # 端数の切り上げで、試算の利益を 1 単位超えることがある（必ず取り消しになる）
        nonce = max(int(rpc("eth_getTransactionCount", [OWNER, "pending"]), 16), nonce_shared() + 1, self.last_nonce + 1)
        tx = {"chainId": CHAIN_ID, "nonce": nonce, "maxPriorityFeePerGas": tip, "maxFeePerGas": max_fee, "gas": gas,
              "to": CONTRACT, "value": 0, "data": "0x" + exec_data(amount, best["route"]["hops"], min_profit).hex()}
        raw = sign_tx(tx, self.signer)
        if not self.ledger.hold(cost, self.limits.get("n_daily_loss_usd", 0)):      # 最悪の額を先に押さえる（途中で止まっても、次の起動で損に数える）
            self.s["skipped"] += 1
            log_event({"event": "skip_daily_loss_limit", **ev})
            return True
        try:
            h = rpc("eth_sendRawTransaction", [raw])
        except Exception as e:  # noqa: BLE001
            if isinstance(e, RuntimeError) and not any(x in str(e).lower() for x in SENT_ANYWAY):
                self.ledger.release(cost)        # 断られた：出ていない
                raise
            # 返事が来ない・「もう受け取っている」：届いたかもしれないので、損の枠を押さえたまま、ハッシュで結果を見る
            self.s["send_unknown"] = self.s.get("send_unknown", 0) + 1
            h = "0x" + kec(bytes.fromhex(raw.removeprefix("0x"))).hex()
        self.last_nonce = nonce
        nonce_share(nonce)
        self.s["sent"] += 1
        self._finish(h, ev, profit / 10 ** USDC_DEC, cost, max_fee, pol, min_profit)
        return True

    def _finish(self, h, ev, est_usd, cost, max_fee, pol, min_profit):
        """受領書を待ち、損益を帳簿に書き、押さえた枠を返す。何が起きても枠は戻す（12-27：前は、記録や読み取りの失敗で損を書かずに終わることがあった）。"""
        booked = False
        try:
            log_event({"event": "sent", **ev, "tx": h, "min_profit": min_profit})
            rec = None
            for _ in range(60):
                time.sleep(1)
                try:
                    rec = rpc("eth_getTransactionReceipt", [h])
                except Exception:  # noqa: BLE001
                    rec = None
                if rec:
                    break
            if not rec:
                booked = True
                self.ledger.add(loss_usd=cost)      # 届いたか分からない：最悪の額を損に数える
                log_event({"event": "no_receipt", "tx": h, "loss_assumed_usd": cost})
                return
            fee_usd = int(rec["gasUsed"], 16) * int(rec.get("effectiveGasPrice") or hex(max_fee), 16) / 1e18 * pol
            if rec["status"] == "0x1":
                got = received(rec, USDC, OWNER)      # 12-27：受領書の実際の受け取り（前は送る前の試算の額）
                usd = None if got is None else got / 10 ** USDC_DEC
                booked = True
                self.s["landed"] += 1
                if usd is None:      # 受け取った額が読めない：見込みを利益に足さない（件数と見込みを別に残す）
                    self.s["unpriced"] = self.s.get("unpriced", 0) + 1
                    self.s["profit_est_usd"] = round(self.s.get("profit_est_usd", 0.0) + est_usd - fee_usd, 6)
                net = (usd or 0.0) - fee_usd
                self.ledger.add(loss_usd=max(-net, 0.0), profit_usd=max(net, 0.0))
                log_event({"event": "landed", "tx": h, "fee_usd": fee_usd, "profit_usd_est": est_usd, "received_usd": usd})
            else:
                booked = True
                self.s["reverted"] += 1
                self.ledger.add(loss_usd=fee_usd)
                log_event({"event": "reverted", "tx": h, "fee_usd": fee_usd})
        except Exception as e:  # noqa: BLE001
            self.s["errors"] += 1
            self.s["last_error"], self.s["last_error_at"] = "finish: " + str(e)[:180], int(time.time())
            if not booked:
                self.ledger.add(loss_usd=cost)
        finally:
            self.ledger.release(cost)

    def check_contract(self):
        if MODE != "send":
            return
        try:
            code = rpc("eth_getCode", [CONTRACT, "latest"]).lower()
            if len(code) <= 2:      # 遅れている提供元は空を返すことがある：読めるまで確かめ直す
                raise RuntimeError("empty code")
            self.outdated = code != "0x" + RUNTIME.lower().removeprefix("0x")
            self.s["contract_outdated"], self.checked = self.outdated, True
            self.s.pop("contract_check_error", None)
        except Exception as e:  # noqa: BLE001
            self.s["contract_check_error"] = str(e)[:120] or type(e).__name__

    def save(self):
        self.s["updated"] = int(time.time())
        self.s["mode"] = MODE
        self.s["loss_today_usd"] = self.ledger.own_today()
        self.s.update(CHUNK_STATS)  # P53：まとまりごとの失敗（chunk_errors／chunks）
        (HERE / f"stats_{MODE}.json").write_text(json.dumps(self.s, indent=1))

    def run(self):
        self.check_contract()
        last_save = 0
        while True:
            now = time.time()
            try:
                if not self.checked:      # 12-27：前は、起動のときに契約を読めないと、確かめないまま動き続けた
                    self.check_contract()
                    if not self.checked:
                        raise RuntimeError("contract not checked: " + self.s["contract_check_error"])
                if now - self.routes_t > POOLS_REFRESH_SEC or not self.routes:
                    self.refresh()
                head = int(rpc("eth_blockNumber", []), 16)
                if self.last_head is None or head > self.last_head:
                    self.last_head = head
                    self.s["blocks"] += 1
                    self.scan(head)
            except Exception as e:  # noqa: BLE001
                self.s["errors"] += 1
                self.s["last_error"] = str(e)[:200]
                self.s["last_error_at"] = int(time.time())
                time.sleep(2)
            if now - last_save > 30:
                self.save()
                last_save = now
            time.sleep(HEAD_POLL_SEC)


def log_event(ev):
    with open(HERE / f"{MODE}.jsonl", "a") as f:
        f.write(json.dumps(ev) + "\n")


def main():
    limits = load_limits()
    ledger = Ledger(HERE / "ledger.json")
    ledger.others = [HERE.parents[1] / "ai_ledger.json", HERE.parent / "liq_flash_l2" / "ledger.json", HERE.parent / "liq_morpho_base" / "ledger.json", HERE.parent / "morpho_hold_base" / "ledger.json"]
    signer = None
    if MODE == "send":
        lost = ledger.recover()       # 前の回が結果を待つ間に止まっていたら、押さえていた額を損に数える
        if lost:
            log_event({"event": "held_lost", "usd": lost})
        if not CONTRACT:
            raise SystemExit("CONTRACT_POLYGON が無い（オーナーがデプロイして環境ファイルに書く）")
        signer = KmsSigner(os.environ["KMS_KEY_ID"], OWNER)
    Bot(limits, ledger, signer).run()


if __name__ == "__main__":
    main()
