"""fb_liq_moola_celo：Celo の Moola（Aave v2 型、プール 0x970b1252…f670）の清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

オーナー依頼（2026-12-22「Celo の清算 bot を、まず paper で作って試して」）。実資金なし・送信なし・鍵なし。契約は未デプロイで、live/ は置いていない。
まねた相手：
  1. 契約 0xd66b0b8eb56d7cdd7a87adf218bb690e01b2c413（送信者 0xc2c0cd05ae69984740daa4917da64aecb338262a、関数 0x4634fded）。
     担保 CELO・借入 USDm。CELO を集中流動性のプール（USDT 行きと WETH 経由）に分けて売り、Curve 型のプールで USDm にする。残った額 172.3 USDm。
     証拠の取引 0x2ce406fd7207ac903e0eea73441dfa9c65c83a6e067e7d167699af09a3ed37cb（ブロック 86022434、値段の更新と同じブロック）。
  2. 契約 0xa42ad273e41b82cf0a5d7296b994e0ace182ad8c（担保 EURm・借入 USDm、直のプール 1 段）。
作る前の測定（2026-12-22、12 日・52 件）：返済 5,500〜6,850 ドルの大口 4 件はすべて同じブロックで取られ、1 ブロック前は健全（最新の値段で数えた HF は 1.002〜1.009。notes/2026-12-22-2235-celo-same-block.md）。
  60 秒おきのこの単位が取れるのは、急がなくてよい小口だけの見込み。大口は race の lost_race として数字に残す。
違い：fb_liq_aave2_avax を写し、貸し手を Aave v3（Celo）だけ、換金に Curve 型（種類 5）を足した。相手のように 2 本に分けて売ることはしない。
値段：Moola のオラクルは CELO 建て（18 桁）。USDm の値段から CELO のドルを出す（1 USDm = 1 ドルとみなす）。
12-22 23:00（オーナー承認「はい」）：値段の更新のすぐ後ろに並ぶ形を足した。まねた相手は大口の勝者 4 人（notes/2026-12-22-2235-celo-same-block.md）。
  - Moola の CELO の値段は、誰でも呼べる relay() を呼んだときだけ動く。試算はどれも「relay() → 清算 → 換金」の 1 取引で行う。
  - Chainlink の更新 1 回ごとに：前の更新から 270 秒±2 秒で来たか（timing_hit）、10 ブロック前に危ない口座として準備できていたか（armed）、
    更新の 1 ブロック前の状態に新しい値段を置いた試算でいくら残るか、同じブロックで他人が取ったか（contested）を数える（timing）。
  - 他人が同じブロックで取った分は、勝てたか分からないので利益（est_net_usd）に入れない。timing.contested_usd に分けて出す。
自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_liq_moola_celo"
CHAIN = "celo"
RELAY = "http://127.0.0.1:8545/paper/celo"

# ---------- 市場の設定（2026-12-22 に Celo の公開ノードで読んで確かめた） ----------
POOL = "0x970b12522ca9b4054807a2c5b736149a5be6f670"       # Moola の LendingPool（Aave v2 型）
EARNER = "0xd66b0b8eb56d7cdd7a87adf218bb690e01b2c413"     # 相手 1（大口）
EARNER_SENDER = "0xc2c0cd05ae69984740daa4917da64aecb338262a"
EARNER2 = "0xa42ad273e41b82cf0a5d7296b994e0ace182ad8c"    # 相手 2（小口）
EARNERS = (EARNER, EARNER2)
EVIDENCE_TX = "0x2ce406fd7207ac903e0eea73441dfa9c65c83a6e067e7d167699af09a3ed37cb"
WNATIVE = "0x471ece3750da237f93b8e339c536989b8978a438"    # CELO（ネイティブと同じ通貨の ERC20 の口）
USDM = "0x765de816845861e75a25fca122bb6898b8b1282a"       # USDm（前の名前は cUSD）
EURM = "0xd8763cba276a3738e6de85b4b3bf5fded6d6ca73"
USDT = "0x48065fbbe25f71c9282ddf5e1cd6d6a887483d5e"
USDC = "0xceba9300f2b948710d2653dd7b07f33a8b32118c"
WETH = "0xd221812de1bd094f35587ee8e174b07b6167d9af"
EVIDENCE_ASSETS = (WNATIVE, USDM, EURM)
SEED_USERS = ("0xf67973e1ed409b4f31d42244bc7ad973f701fd7e", "0xaec49b06a2819dfad65175106702e522fe97a228", "0x516227eb4defa9219fa5b5bcb1f16e89575c2ec6")
AAVE = "0x3e59a31363e2ad014dcbc521c4a0d5757d9f3402"       # Aave v3（Celo）の Pool。手数料 0.05%。CELO・USDm・EURm の残高がある
SRCS = (3,)
# 相手が換金に使った集中流動性のプール（種類 0）。工場・通貨・手数料はここから読む
EVIDENCE_POOLS = ("0x6cde5f5a192fbf3fd84df983aa6dc30dbd9f8fac", "0x0d76866f78fcbca2730e60c5997d59d6ba585613",
                  "0xf55791afbb35ad42984f18d6fe3e1ff73d81900c", "0x1f18cd7d1c7ba0dbe3d9abe0d3ec84ce1ad10066")
EVIDENCE_V2_POOLS = ()
CURVE_POOLS = {"0x28f209844029755fc563c1bd4fd21f42dc7ce0e4": (USDM, USDC, USDT)}      # Curve 型（種類 5）。coins(0..2) を読んで確かめた
ALL_EVIDENCE_POOLS = EVIDENCE_POOLS + EVIDENCE_V2_POOLS + tuple(CURVE_POOLS)
ZERO = "0x" + "0" * 40
MORPHO = ZERO
VAULT = ZERO
STABLES = (USDM,)
MIDS = (USDT, USDC, WETH, USDM, WNATIVE)                  # 2 段のルートの中継に使う通貨
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FACTORIES = ()                                         # 起動時に相手のプールの factory() から引く（state["venues"]）
V3_FEES = (100, 500, 2500, 3000, 10000)                   # これに相手のプールの fee() を足す
V2_FACTORIES = ()
MAX_FACTORIES = 4
NATIVE_USD_FALLBACK = 0.0    # オラクルにネイティブの価格が無いときの値（0 = 価格なしとして数えない）
NATIVE_MIN_USD = 0.005       # CELO の価格（12-22 は約 0.045 ドル）がこれ以下なら読み違いとして数えない
L1_FEE_USD = 0.0             # Celo の L1 分は受領書の合計に入っていて、1 件 0.02 ドル未満
LOG_CHUNK = 2000             # 1 回の eth_getLogs の幅（断られたら半分にする）
BACK_MAX = 8_000_000         # さかのぼる上限（1 ブロック 1 秒で約 92 日）

RELAYER = "0xf2de36f13159b24f71b017ffdbbe2707e9276eec"    # Mento の中継。relay() で Chainlink の CELO/USD を Moola の値段に写す
FEED = "0x0568fd19986748ceff3301e55c0eb1e729e0ab7e"       # RELAYER の getAggregators() が返す Chainlink の口
FEED_AGG = "0x5fb8bfaebe2dd6db2af308d293ea25e607d3a922"   # FEED の中身。AnswerUpdated をここから読む
HEARTBEAT = 270           # 更新の間隔（12.2 日・3,981 回の 95% が 270±1 秒。1 ブロック 1 秒）
HIT_WIN = 2               # 予想の時刻から何ブロック以内なら当たりとするか
ARM_BLOCKS = 10           # 何ブロック前に準備できていたかを見るか
ARM_HF = 1.01             # relay() した場合の HF がこれ未満の口座があれば、次の更新で送る（準備）
SPRAY_GAS = 4 * 43_000 + 3 * 274_000   # 1 回の更新で外れる取引のガス（相手の実測：更新前 4.3 万、負けた後 27.4 万）
FEED_MAX_LAG = 100        # これより古い更新は、過去の状態を読めないことがあるので試算しない
FEED_STALE = 1500         # 更新がこのブロック数見えなければ、読み先が変わった疑い
MAX_UPDATES = 3           # 1 回に試算する更新の数

DRY_ADDR = "0x00000000000000000000000000000000000fb2ce"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
VENUES_TTL = 24 * 3600
MIN_CHUNK = 125
CHUNK_UP_OK = 40          # 12-23 paper-judge（P139）：続けて 40 回読めたら幅を倍に戻す（前は一度縮むと最小のまま戻らなかった。bsc_cb06 の P136 と同じ）
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで（提供元の遅れで「範囲が先頭を超える」と断られるのを避ける）
FWD_CHUNKS = 3            # 60 秒で約 60 ブロック進む（1 ブロック 1 秒）。1 回に最大 6,000 ブロックまで追いつく
BACK_CHUNKS = 4           # 古い側：1 回に 8,000 ブロックずつ
FWD_START = 2000
MAX_BORROWERS = 3000      # getUserAccountData を毎回全員に読む（Multicall 150 人ずつ）
MC_CHUNK = 150
MAX_CANDIDATES = 4        # 1 回に試算する借り手の数
MAX_ROUTES = 6
SIZES = ((1, 12), (1, 8), (1, 20), (1, 5), (1, 2), (1, 1))   # 返済額の試し方（全部のときは、上限を超えた分をプールが切り詰める）
PROBE_USD = 500           # 道を選ぶときの返済額の目安
MIN_DEBT_USD = 0.5        # これ未満の借入は塵として試算しない（1 件の利益が数セントに届かない）
STEP_BUDGET_SEC = 22
SKIP_DUST_SEC = 6 * 3600
SKIP_FAIL_SEC = 1800
GAS_FALLBACK = 1_200_000

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_LIQ = "0x" + kec(b"LiquidationCall(address,address,address,uint256,uint256,address,bool)").hex()
T_BORROW_V3 = "0x" + kec(b"Borrow(address,address,address,uint256,uint8,uint256,uint16)").hex()
T_BORROW_V2 = "0x" + kec(b"Borrow(address,address,address,uint256,uint256,uint256,uint16)").hex()
T_REPAY_V2 = "0x" + kec(b"Repay(address,address,address,uint256)").hex()          # topics[2] = 借り手
T_REPAY_V3 = "0x" + kec(b"Repay(address,address,address,uint256,bool)").hex()     # topics[2] = 借り手
USER_TOPICS = (T_BORROW_V3, T_BORROW_V2, T_REPAY_V2, T_REPAY_V3)                   # どれも topics[2] が借り手
LOG_TOPICS = list(USER_TOPICS) + [T_LIQ]
HOP = "(address,uint8,address)[]"
S_AFTER_RELAY = sel("liquidateAfterRelay((address,uint256,address),uint8,address,address,address,uint256," + HOP + ",uint256)")
S_RELAY = sel("relay()")
T_ANSWER = "0x" + kec(b"AnswerUpdated(int256,uint256,uint256)").hex()
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_RESERVES = sel("getReservesList()")
S_PROVIDER_V3 = sel("ADDRESSES_PROVIDER()")
S_PROVIDER_V2 = sel("getAddressesProvider()")
S_ORACLE = sel("getPriceOracle()")
S_UNIT = sel("BASE_CURRENCY_UNIT()")
S_RDATA = sel("getReserveData(address)")
S_ACCOUNT = sel("getUserAccountData(address)")
S_PRICE = sel("getAssetPrice(address)")
S_DECIMALS = sel("decimals()")
S_BALANCE = sel("balanceOf(address)")
S_V3POOL = sel("getPool(address,address,uint24)")
S_PAIR = sel("getPair(address,address)")
S_FACTORY, S_TOKEN0, S_TOKEN1, S_FEE = sel("factory()"), sel("token0()"), sel("token1()"), sel("fee()")
# 契約のエラー → 理由コード（agents/failure_codes.md）
REVERT_KIND = {
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_revert_swap", "SwapShort"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
    "0x" + sel("BadSource()").hex(): ("sim_revert_protocol", "BadSource"),
    "0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): ("sim_negative", "NotEnoughProfit"),
    "0x" + sel("NotUpdatedYet()").hex(): ("no_opportunity", "NotUpdatedYet"),
    "0x" + sel("TokenCallFailed()").hex(): ("sim_revert_protocol", "TokenCallFailed"),
}


class RpcError(RuntimeError):
    def __init__(self, err):
        self.err = err if isinstance(err, dict) else {"message": str(err)}
        super().__init__(json.dumps(self.err)[:300])

    @property
    def data(self):
        d = self.err.get("data")
        if isinstance(d, dict):
            d = d.get("data")
        return d if isinstance(d, str) and d.startswith("0x") else ""


def rpc(method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)          # 12-20：中継の接続切れは 1 回だけ新しい接続でやり直す（fb_liq_aave2_poly_3f4a と同じ）
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


AT = {"block": "latest", "ov": {}}      # 読む時点と、そこに置く仮の状態。at() の中だけ変わる


class at:
    def __init__(self, block, ov=None):
        self.new = {"block": hex(block), "ov": ov or {}}

    def __enter__(self):
        self.old = dict(AT)
        AT.update(self.new)

    def __exit__(self, *_):
        AT.update(self.old)


def call(to, data, frm=None, override=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    ov = {**AT["ov"], **(override or {})}
    return bytes.fromhex(rpc("eth_call", [tx, AT["block"]] + ([ov] if ov else []))[2:])


def multicall(calls):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        part = [(c[0], bytes(c[1])) for c in calls[i:i + MC_CHUNK]]
        ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]))
        out += decode(["(bool,bytes)[]"], ret)[0]
    return out


def refreshed(calls):
    """relay() を先に呼んでから読む（同じ eth_call の中なので、読む値は更新後のもの）。relay() の失敗（もう新しい）は無視。"""
    out, n = [], MC_CHUNK - 1
    for i in range(0, len(calls), n):
        out += multicall([(RELAYER, S_RELAY)] + calls[i:i + n])[1:]
    return out


def addr_word(a):
    return encode(["address"], [a])


def word_addr(b):
    return "0x" + bytes(b)[12:32].hex()


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def rpc_kind(e):
    """RPC の失敗 → 理由コード。"""
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "response size" in m or ("exceed" in m and "log" in m) or "limit" in m:
        return "rpc_range"
    if "beyond" in m or "above the latest" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def classify_revert(e):
    """試算のリバート → (理由コード, 細かい名前)。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    m = str(e).lower()
    if "revert" in m or d:
        return "sim_revert_protocol", (d[:10] or "revert_no_data")
    return rpc_kind(e), "rpc"


# ---------- 試算する取引 ----------

def dry_override():
    """未デプロイの契約を仮のアドレスに置く state override（owner・pool・morpho・vault は slot 0〜3、aave は slot 7）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(DRY_OWNER), slot(1): word(POOL),
                                                      slot(2): word(MORPHO), slot(3): word(VAULT),
                                                      slot(7): word(AAVE)}}}



def min_profit_floor(profit, p_usd, cost_usd):
    """本番の minProfit（借りた通貨の量）。12-18 P69（オーナー指示「P69 を直す」）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。
    試算の利益は超えない。前は半分だけで、通っても半分がガス代より少なければガス後マイナスになりえた。"""
    if p_usd <= 0:
        return max(1, profit)
    floor = int(profit * min(1.0, 1.5 * cost_usd / p_usd)) + 1
    return max(1, min(profit, max(profit // 2, floor)))

def liq_data(src, coll, debt, user, amount, route, min_profit=0, min_updated=0):
    """本番で送るのと同じ calldata。route は [(pool, kind, tokenOut), ...]（担保の資産 → 借入の資産）。"""
    return S_AFTER_RELAY + encode(["(address,uint256,address)", "uint8", "address", "address", "address", "uint256", HOP, "uint256"],
                                  [(FEED, min_updated, RELAYER), src, coll, debt, user, amount, [tuple(h) for h in route], min_profit])


def feed_stub(answer, updated_at):
    """Chainlink の口の中身を「更新後の値段」に置き換えるコード。どの関数にも（8, 値段, 時刻, 時刻, 8）を返す（decimals() も 8 になる）。"""
    c = b"".join(b"\x7f" + int(v).to_bytes(32, "big") + b"\x60" + bytes([32 * i]) + b"\x52"
                 for i, v in enumerate((8, answer, updated_at, updated_at, 8)))
    return {FEED_AGG: {"code": "0x" + (c + b"\x60\xa0\x60\x00\xf3").hex()}}


def value_usd(amount, decimals, price, unit, base_usd):
    """オラクル価格（unit で割ると基準通貨）でドルにする。"""
    return amount / 10 ** decimals * price / unit * base_usd


def net_usd(profit_usd, gas, gas_price_wei, native_usd):
    """(ガス代のドル, 純益)。"""
    cost = gas * gas_price_wei / 1e18 * native_usd + L1_FEE_USD
    return cost, profit_usd - cost


def pick_pair(positions, prices, unit, base_usd):
    """借り手の建玉から（担保の資産, 借入の資産, 借入の量）を選ぶ。借入はドルで最大、担保はドルで最大。
    positions：[{"asset", "dec", "coll", "debt"}]"""
    val = lambda p, k: value_usd(p[k], p["dec"], prices.get(p["asset"], 0), unit, base_usd)  # noqa: E731
    debts = [p for p in positions if p["debt"] > 0 and prices.get(p["asset"], 0) > 0]
    colls = [p for p in positions if p["coll"] > 0 and prices.get(p["asset"], 0) > 0]
    if not debts or not colls:
        return None
    d = max(debts, key=lambda p: val(p, "debt"))
    c = max(colls, key=lambda p: val(p, "coll"))
    return {"coll": c["asset"], "debt": d["asset"], "amount": d["debt"], "debt_dec": d["dec"],
            "debt_usd": round(val(d, "debt"), 6), "coll_usd": round(val(c, "coll"), 6)}


def base_and_native(prices, unit):
    """(基準通貨のドル, ネイティブのドル)。基準がドルかネイティブかは、ステーブルの価格で見分ける。分からなければ 0。"""
    base = 0.0
    for s in STABLES:
        p = prices.get(s.lower(), 0) / unit
        if p > 0:
            base = 1.0 if 0.9 < p < 1.1 else 1.0 / p
            break
    if base == 0.0 and unit == 10 ** 8:
        base = 1.0           # Aave v3 型の既定（ドル建て・8 桁）
    native = prices.get(WNATIVE.lower(), 0) / unit * base
    if native <= 0:
        native = NATIVE_USD_FALLBACK
    if not (NATIVE_MIN_USD < native < 100000):
        native = 0.0
    if not (0 < base < 100000):
        base = 0.0
    return base, native


# ---------- プール探し ----------

def load_venues(state, now):
    """相手が換金に使ったプールから、工場（取引所）・通貨の組・手数料を読む。
    → {"factories"（集中流動性）, "factories_v2"（v2 型）, "fees", "pools": {"a|b": [[pool, 種類]]}}
    読めなかったプールは飛ばす（何も読めなければルートは見つからず sim_revert_route になる）。"""
    v = state.get("venues")
    if v and now - v.get("t", 0) < VENUES_TTL:
        return v
    known = [(p, 0) for p in EVIDENCE_POOLS] + [(p, 3) for p in EVIDENCE_V2_POOLS]
    calls = []
    for p, _ in known:
        calls += [(p, S_FACTORY), (p, S_TOKEN0), (p, S_TOKEN1), (p, S_FEE)]
    res = multicall(calls)
    facs, facs2, fees, pools = [], [], list(V3_FEES), {}
    for i, (p, kind) in enumerate(known):
        (okf, rf), (ok0, r0), (ok1, r1), (oke, re_) = res[4 * i:4 * i + 4]
        if not (ok0 and ok1 and len(r0) >= 32 and len(r1) >= 32):
            continue
        t0, t1 = word_addr(r0[:32]), word_addr(r1[:32])
        if t0 == ZERO or t1 == ZERO or t0 == t1:
            continue
        pools.setdefault(pair_key(t0, t1), []).append([p, kind])
        fac = word_addr(rf[:32]) if okf and len(rf) >= 32 else ZERO
        bucket = facs if kind == 0 else facs2
        if fac != ZERO and fac not in bucket:
            bucket.append(fac)
        if kind == 0 and oke and len(re_) >= 32 and 0 < word_int(re_) < 1_000_000 and word_int(re_) not in fees:
            fees.append(word_int(re_))
    for p, coins in CURVE_POOLS.items():
        for x in range(len(coins)):
            for y in range(x + 1, len(coins)):
                pools.setdefault(pair_key(coins[x], coins[y]), []).append([p, 5])
    v = {"t": now, "factories": facs[:MAX_FACTORIES], "factories_v2": facs2[:MAX_FACTORIES], "fees": fees[:8], "pools": pools}
    if pools:                 # 何も読めなかったときは覚えない（次の回に読み直す）
        state["venues"] = v
    return v


def pair_key(a, b):
    return "|".join(sorted((a.lower(), b.lower())))


def pool_queries(a, b, venues=None):
    out = []
    ab = encode(["address", "address"], [a, b])
    for fac in tuple(V3_FACTORIES) + tuple((venues or {}).get("factories", ())):
        for f in (venues or {}).get("fees", V3_FEES):
            out.append((fac, S_V3POOL + ab + encode(["uint24"], [f]), 0))
    for fac in tuple(V2_FACTORIES) + tuple((venues or {}).get("factories_v2", ())):
        out.append((fac, S_PAIR + ab, 3))
    return out


def direct_pools(a, b, venues=None):
    """a と b の直のプール [(pool, kind)]。b の残高が多い順（深いプールから試す）。相手が使ったプールは必ず候補に入れる。"""
    seen, out = set(), []
    for p, kind in (venues or {}).get("pools", {}).get(pair_key(a, b), []):
        seen.add(p)
        out.append((p, kind))
    qs = pool_queries(a, b, venues)
    res = multicall([(f, d) for f, d, _ in qs]) if qs else []
    for (_, _, kind), (ok, ret) in zip(qs, res):
        if not ok or len(ret) < 32:
            continue
        p = word_addr(ret[:32])
        if p == ZERO or p in seen:
            continue
        seen.add(p)
        out.append((p, kind))
    if len(out) > 1:
        bal = multicall([(b, S_BALANCE + addr_word(p)) for p, _ in out])
        depth = [word_int(r) if ok and len(r) >= 32 else 0 for ok, r in bal]
        out = [pk for _, pk in sorted(zip(depth, out), key=lambda x: -x[0])]
    return out


def find_routes(coll, debt, venues=None):
    """担保の資産 → 借入の資産のルート候補。直のプール、そのあと中継の通貨 経由の 2 段。"""
    if coll.lower() == debt.lower():
        return [[]]
    routes = [[[p, k, debt]] for p, k in direct_pools(coll, debt, venues)][:4]
    for mid in (m.lower() for m in MIDS):
        if mid in (coll.lower(), debt.lower()):
            continue
        first = direct_pools(coll, mid, venues)
        second = direct_pools(mid, debt, venues) if first else []
        if first and second:
            routes.append([[first[0][0], first[0][1], mid], [second[0][0], second[0][1], debt]])
    return routes[:MAX_ROUTES]


def routes_for(state, coll, debt, now):
    key = coll.lower() + "|" + debt.lower()
    c = state.setdefault("routes", {}).get(key)
    if c and now - c["t"] < ROUTES_TTL:
        return c["r"]
    same = coll.lower() == debt.lower()      # 同じ資産なら換金なし（プールを読まない）
    r = find_routes(coll, debt, None if same else load_venues(state, now))
    state["routes"][key] = {"t": now, "r": r}
    return r


# ---------- 市場・借り手 ----------

def reserve_tokens(ret):
    """getReserveData の戻り値 → (aToken, stableDebt, variableDebt)。v3 は 8 番目の語が id（小さい数）、v2 は aToken。"""
    if len(ret) < 32 * 11:
        return None
    i = 8 if word_int(ret, 7) < 2 ** 16 else 7
    return word_addr(ret[32 * i:32 * i + 32]), word_addr(ret[32 * (i + 1):32 * (i + 2)]), word_addr(ret[32 * (i + 2):32 * (i + 3)])


def load_market(state, now):
    """プールから資産・オラクル・aToken／借入トークンを読む。読めなければ ValueError("market_config_bad")。"""
    if state.get("reserves") and now - state.get("market_t", 0) < MARKET_TTL:
        return
    try:
        assets = [a.lower() for a in decode(["address[]"], call(POOL, S_RESERVES))[0]]
    except Exception:  # noqa: BLE001
        raise ValueError("market_config_bad") from None
    head = multicall([(POOL, S_PROVIDER_V3), (POOL, S_PROVIDER_V2)])
    prov = next((word_addr(r[:32]) for ok, r in head if ok and len(r) >= 32 and word_addr(r[:32]) != ZERO), None)
    if not assets or not prov:
        raise ValueError("market_config_bad")
    try:
        oracle = word_addr(call(prov, S_ORACLE)[:32])
    except Exception:  # noqa: BLE001
        raise ValueError("market_config_bad") from None
    res = multicall([(oracle, S_UNIT)] + [(POOL, S_RDATA + addr_word(a)) for a in assets] + [(a, S_DECIMALS) for a in assets])
    unit_ok = res[0][0] and len(res[0][1]) >= 32 and word_int(res[0][1]) > 0
    unit = word_int(res[0][1]) if unit_ok else 10 ** 18
    n = len(assets)
    reserves = {}
    for i, a in enumerate(assets):
        okr, rr = res[1 + i]
        okd, rd = res[1 + n + i]
        toks = reserve_tokens(rr) if okr else None
        if not toks or not okd or len(rd) < 32 or toks[0] == ZERO:
            continue
        reserves[a] = {"a": toks[0], "s": toks[1], "v": toks[2], "dec": word_int(rd)}
    if not reserves or oracle == ZERO or unit <= 0:
        raise ValueError("market_config_bad")
    state.update({"reserves": reserves, "oracle": oracle, "unit": unit, "unit_src": "oracle" if unit_ok else "default", "market_t": now})


def fix_unit(state, prices):
    """オラクルに BASE_CURRENCY_UNIT() が無く（目盛りを 18 桁と仮に置いた）、ステーブルの価格が 8 桁の 1 ドル前後なら、
    目盛りを 8 桁（ドル建て）に直す。ネイティブ建て（18 桁）なら、ステーブルの価格は 1e8 よりずっと大きいので当たらない。"""
    if state.get("unit_src") != "default":
        return
    for s in STABLES:
        if 5 * 10 ** 7 < prices.get(s.lower(), 0) < 2 * 10 ** 8:
            state["unit"], state["unit_src"] = 10 ** 8, "guess_usd8"
            return


def read_prices(state):
    assets = list(state["reserves"])
    extra = [x.lower() for x in (WNATIVE,) + STABLES if x.lower() not in state["reserves"]]
    res = refreshed([(state["oracle"], S_PRICE + addr_word(a)) for a in assets + extra])
    return {a: (word_int(r) if ok and len(r) >= 32 else 0) for a, (ok, r) in zip(assets + extra, res)}


def get_logs(frm, to):
    return rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": POOL,
                                "topics": [LOG_TOPICS]}], 30) or []


def parse_logs(logs):
    """→ (借り手 {addr: block}, 清算 [{block, tx, liquidator, user, coll, debt, amount}])"""
    borrowers, liqs = {}, []
    for lg in logs:
        t = lg.get("topics") or [""]
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        blk = int(lg["blockNumber"], 16)
        if t[0] in USER_TOPICS and len(t) >= 3:
            b = "0x" + t[2][-40:].lower()
            borrowers[b] = max(borrowers.get(b, 0), blk)
        elif t[0] == T_LIQ and len(t) >= 4 and len(d) >= 96:
            b = "0x" + t[3][-40:].lower()
            borrowers[b] = max(borrowers.get(b, 0), blk)
            liqs.append({"block": blk, "tx": lg.get("transactionHash"), "liquidator": word_addr(d[64:96]), "user": b,
                         "coll": "0x" + t[1][-40:].lower(), "debt": "0x" + t[2][-40:].lower(), "amount": word_int(d)})
    return borrowers, liqs


def scan(state, head, res):
    """ログを読む：新しい側（清算の見比べに使う）と、古い側（借り手を増やす）。→ 新しい側の清算の一覧"""
    known = state.setdefault("borrowers", {})
    for u in SEED_USERS:
        known.setdefault(u.lower(), 0)
    tip = max(0, head - LOG_LAG)
    if "fwd" not in state:
        state["fwd"] = max(0, tip - FWD_START)
        state["back"] = state["fwd"]
        state["back_floor"] = max(0, tip - BACK_MAX)
    chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
    fresh = []

    def shrink(e, where):
        k = rpc_kind(e)
        fail(res, k, where + ":" + str(e)[:120])
        if k == "rpc_range":
            state["chunk"] = max(MIN_CHUNK, chunk // 2)
            state["chunk_ok"] = 0

    def grow():
        state["chunk_ok"] = state.get("chunk_ok", 0) + 1
        if state["chunk_ok"] >= CHUNK_UP_OK:      # 次の回から効く
            state["chunk"], state["chunk_ok"] = min(LOG_CHUNK, chunk * 2), 0

    for _ in range(FWD_CHUNKS):
        frm = state["fwd"]
        to = min(frm + chunk - 1, tip)
        if frm > to:
            break
        try:
            b, liqs = parse_logs(get_logs(frm, to))
        except Exception as e:  # noqa: BLE001
            shrink(e, "logs_fwd")
            break
        known.update({k: max(v, known.get(k, 0)) for k, v in b.items()})
        fresh += liqs
        state["fwd"] = to + 1
    for _ in range(BACK_CHUNKS):
        to = state["back"] - 1
        frm = max(state["back_floor"], to - chunk + 1)
        if to < frm:
            break
        try:
            b, _liqs = parse_logs(get_logs(frm, to))
        except Exception as e:  # noqa: BLE001
            shrink(e, "logs_back")
            break
        for k, v in b.items():
            known.setdefault(k, v)
        state["back"] = frm
        grow()
    if len(known) > MAX_BORROWERS:
        state["borrowers"] = dict(sorted(known.items(), key=lambda kv: -kv[1])[:MAX_BORROWERS])
    return fresh


def unhealthy(state, limit=1.0):
    """relay() した後の getUserAccountData で healthFactor < limit の借り手 [(addr, 借入の合計（基準通貨）, hf)]（借入が大きい順）。"""
    bs = list(state.get("borrowers", {}))
    out = []
    res = refreshed([(POOL, S_ACCOUNT + addr_word(b)) for b in bs])
    for b, (ok, ret) in zip(bs, res):
        if ok and len(ret) >= 192:
            debt, hf = word_int(ret, 1), word_int(ret, 5)
            if debt > 0 and 0 < hf < int(limit * 10 ** 18):
                out.append((b, debt, hf))
    return sorted(out, key=lambda x: -x[1])


def positions_of(state, user):
    rs = state["reserves"]
    calls, idx = [], []
    for a, r in rs.items():
        for k in ("a", "v", "s"):
            if r[k] != ZERO:
                calls.append((r[k], S_BALANCE + addr_word(user)))
                idx.append((a, k))
    res = multicall(calls)
    pos = {}
    for (a, k), (ok, ret) in zip(idx, res):
        v = word_int(ret) if ok and len(ret) >= 32 else 0
        p = pos.setdefault(a, {"asset": a, "dec": rs[a]["dec"], "coll": 0, "debt": 0})
        p["coll" if k == "a" else "debt"] += v
    return [p for p in pos.values() if p["coll"] or p["debt"]]


def simulate(state, user, pair, now, deadline, reverts):
    """本番と同じ取引を eth_call。→ 最良の {src, route, amount, profit, data}（全部リバートなら None）"""
    routes = routes_for(state, pair["coll"], pair["debt"], now)
    if not routes:
        reverts.append(("sim_revert_route", "no_pool"))
        return None
    override = dry_override()

    def one(src, route, amount):
        data = liq_data(src, pair["coll"], pair["debt"], user, amount, route)
        try:
            profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=override))[0]
        except Exception as e:  # noqa: BLE001
            reverts.append(classify_revert(e))
            return None
        return {"src": src, "route": route, "amount": amount, "profit": profit, "data": data}

    # 先に小さい量（PROBE_USD まで）で道を 1 本選び、その道だけで量を変える（大口は CELO の板が薄く、全部・半分では必ず足りない）
    best = None
    first = max(1, pair["amount"] // max(1, int(pair["debt_usd"] / PROBE_USD)))
    tries = [(src, r, first) for src in SRCS for r in routes]
    for src, route, amount in tries:
        if time.time() > deadline:
            return best
        c = one(src, route, amount)
        if c and (best is None or c["profit"] > best["profit"]):
            best = c
    if best is None:
        return None
    src, route = best["src"], best["route"]
    for num, den in SIZES:
        amount = pair["amount"] * num // den
        if time.time() > deadline:
            break
        if amount <= first:
            continue
        c = one(src, route, amount)
        if c and c["profit"] > best["profit"]:
            best = c
    return best


def gas_of(data):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + data.hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, AT["block"], {**AT["ov"], **dry_override()}]), 16), "estimate"
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK, "fallback"


def fail(res, kind, detail=None):
    fk = res["fail_kind"]
    fk[kind] = fk.get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res.setdefault("error_detail", []).append(detail[:160])
        res["error_detail"] = res["error_detail"][-6:]


def judge_races(state, fresh, known_before, res):
    """他人の清算と見比べる：先にガス後プラスの試算ができていた → won_race、借り手は知っていたが試算できていなかった → lost_race。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0}
    eps = state.setdefault("episodes", {})
    by = state.setdefault("liquidators", {})
    for lq in fresh:
        by[lq["liquidator"]] = by.get(lq["liquidator"], 0) + 1
        ep = eps.get(lq["user"])
        if ep and lq["block"] > ep["block"]:
            race["won_race"] += 1
            state.setdefault("won", []).append({"user": lq["user"], "our_block": ep["block"], "their_block": lq["block"],
                                               "their_tx": lq["tx"], "liquidator": lq["liquidator"], "our_net_usd": ep["net_usd"]})
            state["won"] = state["won"][-10:]
            eps.pop(lq["user"], None)
        elif lq["user"] in known_before:
            race["lost_race"] += 1
            fail(res, "race_lost")
        else:
            race["unknown"] += 1
    if len(by) > 200:
        state["liquidators"] = dict(sorted(by.items(), key=lambda kv: -kv[1])[:100])
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for k, v in race.items():
        cum[k] = cum.get(k, 0) + v
    return race


def feed_updates(state, res):
    """前の回から後の Chainlink の更新 [(ブロック, 値段, 時刻)]（古い順）。清算のログを読み終えたブロックまで。"""
    hi = state.get("fwd", 0) - 1
    lo = max(state.get("feed_fwd", hi - 600), hi - LOG_CHUNK + 1)
    if hi < lo:
        return []
    logs = rpc("eth_getLogs", [{"fromBlock": hex(lo), "toBlock": hex(hi), "address": FEED_AGG, "topics": [T_ANSWER]}], 30) or []
    state["feed_fwd"] = hi + 1
    ups = sorted((int(x["blockNumber"], 16), int(x["topics"][1], 16), int(x["data"], 16)) for x in logs)
    if not ups and hi - state.get("feed_last", hi) > FEED_STALE:
        fail(res, "market_config_bad", "Chainlink の更新が見えない（読み先が変わった疑い）")
    return ups


def at_update(state, block, answer, updated_at, t0, deadline):
    """更新 1 回の試算：1 ブロック前の状態に新しい値段を置き、relay() → 清算 → 換金を試す。→ 清算できた口座の一覧"""
    out = []
    ts = int(rpc("eth_getBlockByNumber", [hex(block - 1), False])["timestamp"], 16)
    with at(block - 1, feed_stub(answer, min(updated_at, ts))):
        bad = unhealthy(state)
        if not bad:
            return out
        prices = read_prices(state)
        base_usd, native_usd = base_and_native(prices, state["unit"])
        gas_price = int(rpc("eth_gasPrice", []), 16)
        for user, _d, hf in bad[:MAX_CANDIDATES]:
            pair = pick_pair(positions_of(state, user), prices, state["unit"], base_usd)
            if not pair or pair["debt_usd"] < MIN_DEBT_USD or native_usd <= 0:
                continue
            reverts = []
            best = simulate(state, user, pair, t0, deadline, reverts)
            c = {"user": user, "block": block, "hf": round(hf / 1e18, 5), "debt_usd": pair["debt_usd"], "net_usd": 0.0}
            if best:
                gas, _src = gas_of(best["data"])
                p_usd = value_usd(best["profit"], pair["debt_dec"], prices.get(pair["debt"], 0), state["unit"], base_usd)
                c["net_usd"] = round(net_usd(p_usd, gas, gas_price, native_usd)[1], 6)
            else:
                c["reverts"] = [n for _k, n in reverts][:4]
            out.append(c)
        state["spray_usd_1"] = SPRAY_GAS * gas_price / 1e18 * native_usd
    return out


def timing(state, fresh, head, t0, res):
    """値段の更新ごとに、時刻を当てられたか・準備できていたか・清算できたか・他人が取ったかを数える。"""
    cum = state.setdefault("timing", {"updates": 0, "timing_hit": 0, "armed": 0, "armed_hit": 0, "liquidatable": 0, "ready": 0,
                                      "contested": 0, "contested_usd": 0.0, "free": 0, "free_usd": 0.0, "spray_usd": 0.0, "skipped": 0})
    taken = {(x["block"], x["user"]) for x in fresh}
    seen = state.setdefault("feed_seen", [])
    ups = feed_updates(state, res)
    for n, (block, answer, updated_at) in enumerate(ups):
        gap = block - state["feed_last"] if state.get("feed_last") else None
        state["feed_last"] = block
        if gap is None:
            continue                 # 1 回目は前の更新が分からない
        if head - block > FEED_MAX_LAG or n < len(ups) - MAX_UPDATES:
            cum["skipped"] += 1
            continue
        hit = abs(gap - HEARTBEAT) <= HIT_WIN
        try:
            with at(block - ARM_BLOCKS):
                armed = {u for u, _d, _h in unhealthy(state, ARM_HF)}
            got = at_update(state, block, answer, updated_at, t0, time.time() + 12)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "timing:" + str(e)[:120])
            cum["skipped"] += 1
            continue
        cum["updates"] += 1
        cum["timing_hit"] += hit
        cum["armed"] += bool(armed)
        cum["armed_hit"] += bool(armed) and hit
        if armed:
            cum["spray_usd"] = round(cum["spray_usd"] + state.get("spray_usd_1", SPRAY_GAS * 200e9 / 1e18 * 0.045), 6)
        for c in got:
            ready = hit and c["user"] in armed
            other = (block, c["user"]) in taken
            c.update({"gap": gap, "ready": ready, "contested": other})
            cum["liquidatable"] += 1
            if c["net_usd"] > 0 and ready:
                cum["ready"] += 1
                k = "contested" if other else "free"
                cum[k] += 1
                cum[k + "_usd"] = round(cum[k + "_usd"] + c["net_usd"], 6)
                eps = state.setdefault("episodes", {})
                if not other and c["user"] not in eps:       # 誰も取らなかった分だけを利益に数える
                    eps[c["user"]] = {"block": block, "t": int(t0), "net_usd": c["net_usd"]}
                    res["opportunities"] += 1
                    res["sim_positive_step"] += 1
                    res["positive"] += 1
                    res["est_net_usd"] = round(res["est_net_usd"] + c["net_usd"], 6)
            seen.append(c)
    state["feed_seen"] = seen[-10:]
    res.update({"timing": dict(cum), "timing_examples": state["feed_seen"][-4:], "feed_last": state.get("feed_last")})


def _step(state, res):
    t0 = time.time()
    deadline = t0 + STEP_BUDGET_SEC
    head = int(rpc("eth_blockNumber", []), 16)
    try:
        load_market(state, t0)
    except ValueError:
        fail(res, "market_config_bad", "プールの資産・オラクルが読めない")
        res["errors"] += 1
        return
    known_before = set(state.get("borrowers", {}))
    fresh = scan(state, head, res)
    race = judge_races(state, fresh, known_before, res)
    try:
        timing(state, fresh, head, t0, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "timing:" + str(e)[:120])
    bad = unhealthy(state)
    eps = state.setdefault("episodes", {})
    bad_set = {b for b, _, _ in bad}
    for b in [b for b in eps if b not in bad_set]:
        eps.pop(b)          # 清算できる状態でなくなった → 次に戻ってきたら新しい機会として数える
    prices, base_usd, native_usd, gas_price = {}, 0.0, 0.0, 0
    if bad:
        prices = read_prices(state)
        fix_unit(state, prices)
        base_usd, native_usd = base_and_native(prices, state["unit"])
        gas_price = int(rpc("eth_gasPrice", []), 16)
    cands, revert_detail, positive_now = [], {}, 0
    skip = {b: u for b, u in state.get("skip", {}).items() if u > t0 and b in bad_set}
    state["skip"] = skip
    todo = [x for x in bad if x[0] not in skip][:MAX_CANDIDATES]
    # 12-19 23:00：試算の持ち時間は読み終わってから数える（読みが STEP_BUDGET_SEC を超えた回に、試算の前で時間切れになっていた。
    # fb_liq_aave2_poly_3f4a は 307 回で機会 0 だった。notes/fb/2026-12-19-2300-fix-sim-starved-by-reading.md）
    deadline = max(deadline, time.time() + 14)
    for user, _debt_base, hf in todo:
        if time.time() > deadline:
            res["budget_cut"] = 1
            break
        if base_usd <= 0 or native_usd <= 0:
            fail(res, "price_unreliable", "基準通貨かネイティブの価格が取れない")
            continue
        try:
            pair = pick_pair(positions_of(state, user), prices, state["unit"], base_usd)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "positions:" + str(e)[:120])
            continue
        if pair is None or pair["amount"] <= 0:
            fail(res, "price_unreliable")
            skip[user] = t0 + SKIP_DUST_SEC
            continue
        if pair["debt_usd"] < MIN_DEBT_USD:
            fail(res, "dust_skipped")
            skip[user] = t0 + SKIP_DUST_SEC
            continue
        res["opportunities"] += 1
        reverts = []
        try:
            best = simulate(state, user, pair, t0, deadline, reverts)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            continue
        for _k, name in reverts:
            revert_detail[name] = revert_detail.get(name, 0) + 1
        c = {"user": user, "hf": round(hf / 1e18, 5), "coll": pair["coll"], "debt": pair["debt"],
             "debt_usd": pair["debt_usd"], "coll_usd": pair["coll_usd"], "block": head}
        if best is None:
            kinds = [k for k, _ in reverts] or ["sim_revert_protocol"]
            top = max(set(kinds), key=kinds.count)
            fail(res, top)
            c["result"] = top
            cands.append(c)
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        gas, gas_src = gas_of(best["data"])
        p_usd = value_usd(best["profit"], pair["debt_dec"], prices.get(pair["debt"], 0), state["unit"], base_usd)
        cost, net = net_usd(p_usd, gas, gas_price, native_usd)
        c.update({"result": "sim_ok", "src": best["src"], "hops": len(best["route"]), "profit_usd": round(p_usd, 6),
                  "gas": gas, "gas_src": gas_src, "gas_usd": round(cost, 6), "net_usd": round(net, 6)})
        cands.append(c)
        if net <= 0:
            fail(res, "sim_negative")
            skip[user] = t0 + SKIP_FAIL_SEC
            continue
        positive_now += 1
        # 本番の依頼。送り先は送る係（live の固定のプログラム）がデプロイした契約に決まる。
        # minProfit は試算の利益の半分とガス代の 1.5 倍の大きい方（それ未満なら契約が取り消す。12-18 P69）
        res.setdefault("intents", []).append({
            "chain": CHAIN, "why": f"{user[:10]} 純益 {net:.4f} ドル",
            "data": "0x" + liq_data(best["src"], pair["coll"], pair["debt"], user, best["amount"], best["route"],
                                    min_profit_floor(best["profit"], p_usd, cost)).hex()})
        if user not in eps:      # 同じ借り手の同じ機会は 1 回だけ数える
            eps[user] = {"block": head, "t": int(t0), "net_usd": round(net, 6)}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    if not todo:
        fail(res, "no_opportunity")
    by = state.get("liquidators", {})
    found = {h[0].lower() for c in state.get("routes", {}).values() for r in c["r"] for h in r}
    res.update({
        "head": head, "reserves": len(state["reserves"]), "base_unit": str(state["unit"]), "unit_src": state.get("unit_src"),
        "borrowers": len(state.get("borrowers", {})), "unhealthy_accounts": len(bad), "skipped_accounts": len(bad) - len(todo),
        "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_floor": state.get("back_floor"),
                 "chunk": state.get("chunk", LOG_CHUNK)},
        "third_party_liqs": len(fresh), "race": race, "race_cum": state.get("race_cum"),
        "won_examples": state.get("won", [])[-3:],
        "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5],
        "earner_seen": sum(by.get(e, 0) for e in EARNERS),
        "evidence_assets_listed": [a for a in EVIDENCE_ASSETS if a in state["reserves"]],
        "evidence_pools_found": [p for p in ALL_EVIDENCE_POOLS if p in found],
        "venue_factories": (state.get("venues") or {}).get("factories", []) + (state.get("venues") or {}).get("factories_v2", []),
        "sim_positive_now": positive_now, "open_episodes": len(eps),
        "candidates": cands[:5], "revert_detail": revert_detail,
        "native_usd": round(native_usd, 4), "gas_price_gwei": round(gas_price / 1e9, 6), "sec": round(time.time() - t0, 2),
    })


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        k = rpc_kind(e)
        res["fail_kind"][k] = res["fail_kind"].get(k, 0) + 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# AaveForkLiquidator の実行後バイトコード（contracts/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100b1575f3560e01c80638da5cb5b1161006e5780638da5cb5b14610164578063c5f40d4d14610176578063d8fbc83314610189578063f04f27071461019c578063fa461e33146101af578063fbfa77cf146101c2575f80fd5b806316f0115b146100b55780631b11d0ff146100e557806331f570721461010857806350d073d21461011d5780637a4e4ecf1461013e578063819faf7b14610151575b5f80fd5b6001546100c8906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100f86100f336600461171b565b6101d5565b60405190151581526020016100dc565b61011b610116366004611791565b6102dd565b005b61013061012b366004611826565b61037a565b6040519081526020016100dc565b61011b61014c3660046118d8565b6104d6565b6007546100c8906001600160a01b031681565b5f546100c8906001600160a01b031681565b610130610184366004611902565b61051b565b6002546100c8906001600160a01b031681565b61011b6101aa366004611aff565b610584565b61011b6101bd366004611c00565b61069f565b6003546100c8906001600160a01b031681565b6001545f906001600160a01b031633148015906101fd57506007546001600160a01b03163314155b8061021157506001600160a01b0384163014155b8061021f5750600454600114155b1561023d57604051630d84beff60e31b815260040160405180910390fd5b5f6102878761024c8882611c62565b86868080601f0160208091040260200160405190810160405280939291908181526020018383808284375f9201919091525061071f92505050565b9050876001600160a01b0316816001600160a01b0316146102bb57604051630d84beff60e31b815260040160405180910390fd5b6102cf88336102ca898b611c62565b610960565b506001979650505050505050565b6002546001600160a01b0316331415806102fa5750600454600114155b1561031857604051630d84beff60e31b815260040160405180910390fd5b5f610359848585858080601f0160208091040260200160405190810160405280939291908181526020018383808284375f9201919091525061071f92505050565b6002549091506103749082906001600160a01b031686610960565b50505050565b5f80546001600160a01b031633146103a5576040516330cd747160e01b815260040160405180910390fd5b600454156103c657604051633ef3337560e01b815260040160405180910390fd5b5f6103d460208c018c611c7b565b6001600160a01b031663feaf968c6040518163ffffffff1660e01b815260040160a060405180830381865afa15801561040f573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104339190611cbb565b5093505050508a6020013581101561045e576040516351c0c40960e01b815260040160405180910390fd5b61046e60608c0160408d01611c7b565b6001600160a01b031663b59589d16040518163ffffffff1660e01b81526004015f604051808303815f87803b1580156104a5575f80fd5b505af19250505080156104b6575060015b506104c78a8a8a8a8a8a8a8a610b33565b9b9a5050505050505050505050565b5f546001600160a01b03163314610500576040516330cd747160e01b815260040160405180910390fd5b5f546105179083906001600160a01b03168361103e565b5050565b5f80546001600160a01b03163314610546576040516330cd747160e01b815260040160405180910390fd5b6004541561056757604051633ef3337560e01b815260040160405180910390fd5b6105778989898989898989610b33565b9998505050505050505050565b6003546001600160a01b0316331415806105a15750600454600114155b806105ae57508351600114155b156105cc57604051630d84beff60e31b815260040160405180910390fd5b5f825f815181106105df576105df611d07565b6020026020010151845f815181106105f9576105f9611d07565b602002602001015161060b9190611c62565b90505f610632855f8151811061062357610623611d07565b6020026020010151838561071f565b9050855f8151811061064657610646611d07565b60200260200101516001600160a01b0316816001600160a01b03161461067f57604051630d84beff60e31b815260040160405180910390fd5b6003546106979082906001600160a01b03168461103e565b505050505050565b6005546001600160a01b0316331415806106c257506005546001600160a01b0316155b806106d05750600454600114155b156106ee57604051630d84beff60e31b815260040160405180910390fd5b5f8085136106fc57836106fe565b845b600654909150610718906001600160a01b0316338361103e565b5050505050565b5f805f6060848060200190518101906107389190611d1b565b600154929750929550935090915061075b9085906001600160a01b031689610960565b60015460405162a718a960e01b81526001600160a01b03858116600483015286811660248301528481166044830152606482018a90525f60848301529091169062a718a99060a4015f604051808303815f87803b1580156107ba575f80fd5b505af11580156107cc573d5f803e3d5ffd5b50506001546107e892508691506001600160a01b03165f610960565b8051156108bb576040516370a0823160e01b815230600482015283905f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610835573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108599190611e29565b90505f5b83518110156108b75761088a84828151811061087b5761087b611d07565b60200260200101518484611103565b915083818151811061089e5761089e611d07565b602090810291909101015160400151925060010161085d565b5050505b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa1580156108ff573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109239190611e29565b9050868110156109555760405163ba0e3cc360e01b815260048101829052602481018890526044015b60405180910390fd5b505050509392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b17905292518392918716916109b991611e62565b5f604051808303815f865af19150503d805f81146109f2576040519150601f19603f3d011682016040523d82523d5f602084013e6109f7565b606091505b5091509150811580610a255750805115801590610a25575080806020019051810190610a239190611e7d565b155b15610a4357604051631fa04fcd60e11b815260040160405180910390fd5b825f03610a51575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610aa89190611e62565b5f604051808303815f865af19150503d805f8114610ae1576040519150601f19603f3d011682016040523d82523d5f602084013e610ae6565b606091505b509092509050811580610b155750805115801590610b15575080806020019051810190610b139190611e7d565b155b1561071857604051631fa04fcd60e11b815260040160405180910390fd5b5f6003831115610b565760405163c4c321d160e01b815260040160405180910390fd5b8215610baa576001600160a01b0387168484610b73600182611e9c565b818110610b8257610b82611d07565b9050606002016040016020810190610b9a9190611c7b565b6001600160a01b03161415610bc1565b866001600160a01b0316886001600160a01b031614155b15610bdf5760405163c4c321d160e01b815260040160405180910390fd5b600160049081556040516370a0823160e01b815230918101919091525f906001600160a01b038916906370a0823190602401602060405180830381865afa158015610c2c573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c509190611e29565b90505f8989898888604051602001610c6c959493929190611eaf565b60405160208183030381529060405290508a60ff165f03610d16576002546001600160a01b0316610cb057604051637bbdd1c960e01b815260040160405180910390fd5b60025460405163701195a160e11b81526001600160a01b039091169063e0232b4290610ce4908c908b908690600401611f76565b5f604051808303815f87803b158015610cfb575f80fd5b505af1158015610d0d573d5f803e3d5ffd5b50505050610f10565b8a60ff16600103610e48576003546001600160a01b0316610d4a57604051637bbdd1c960e01b815260040160405180910390fd5b6040805160018082528183019092525f916020808301908036833750506040805160018082528183019092529293505f929150602080830190803683370190505090508a825f81518110610da057610da0611d07565b60200260200101906001600160a01b031690816001600160a01b03168152505088815f81518110610dd357610dd3611d07565b6020908102919091010152600354604051632e1c224f60e11b81526001600160a01b0390911690635c38449e90610e14903090869086908990600401611fa5565b5f604051808303815f87803b158015610e2b575f80fd5b505af1158015610e3d573d5f803e3d5ffd5b505050505050610f10565b8a60ff16600203610e8b576001546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c90610ce49030908d908c9087905f9060040161204a565b8a60ff16600303610ef7576007546001600160a01b0316610ebf57604051637bbdd1c960e01b815260040160405180910390fd5b6007546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c90610ce49030908d908c9087905f9060040161204a565b604051637bbdd1c960e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038b16906370a0823190602401602060405180830381865afa158015610f54573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f789190611e29565b9050828111610f87575f610f91565b610f918382611e9c565b935084841015610fbe5760405163c7cdcdad60e01b8152600481018590526024810186905260440161094c565b5f6004558015610fdf575f54610fdf908b906001600160a01b03168361103e565b604080516001600160a01b038d811682528c81166020830152918101869052908a16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a250505098975050505050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f928392908716916110999190611e62565b5f604051808303815f865af19150503d805f81146110d2576040519150601f19603f3d011682016040523d82523d5f602084013e6110d7565b606091505b5091509150811580610b155750805115801590610b15575080806020019051810190610b139190611e7d565b5f8115806111265750826001600160a01b031684604001516001600160a01b0316145b156111445760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa15801561118c573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111b09190611e29565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f036112ec578551600580546001600160a01b039283166001600160a01b0319918216811790925560068054938916939091169290921790915563128acb08308387816112375773fffd8963efd1fc6a506488495d951d5263988d2561123e565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af11580156112a5573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906112c99190612092565b5050600580546001600160a01b031990811690915560068054909116905561154f565b856020015160ff1660030361147c575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa15801561133c573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061136091906120ca565b50915091505f808461138557826001600160701b0316846001600160701b031661139a565b836001600160701b0316836001600160701b03165b90925090505f6113ac896103e5612116565b9050806113bb846103e8612116565b6113c59190611c62565b6113cf8383612116565b6113d9919061212d565b97506113e98a8c5f01518b61103e565b5f80876113f757895f6113fa565b5f8a5b8e5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b15801561145a575f80fd5b505af115801561146c573d5f803e3d5ffd5b505050505050505050505061154f565b856020015160ff16600503611536575f8061149f885f0151888a604001516115cf565b915091506114b187895f015188610960565b8751604051630f7c084960e21b8152600f84810b600483015283900b6024820152604481018890525f60648201526001600160a01b0390911690633df02124906084015f604051808303815f87803b15801561150b575f80fd5b505af115801561151d573d5f803e3d5ffd5b5050505061152f87895f01515f610960565b505061154f565b60405163c4c321d160e01b815260040160405180910390fd5b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015611597573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906115bb9190611e29565b6115c59190611e9c565b9695505050505050565b5f19805f5b60048110156116865760405163c661065760e01b8152600481018290526001600160a01b0387169063c661065790602401602060405180830381865afa92505050801561163e575060408051601f3d908101601f1916820190925261163b9181019061214c565b60015b1561168657856001600160a01b0316816001600160a01b031603611660578193505b846001600160a01b0316816001600160a01b03160361167d578192505b506001016115d4565b505f82600f0b128061169a57505f81600f0b125b156116b85760405163c4c321d160e01b815260040160405180910390fd5b935093915050565b6001600160a01b03811681146116d4575f80fd5b50565b5f8083601f8401126116e7575f80fd5b5081356001600160401b038111156116fd575f80fd5b602083019150836020828501011115611714575f80fd5b9250929050565b5f805f805f8060a08789031215611730575f80fd5b863561173b816116c0565b955060208701359450604087013593506060870135611759816116c0565b925060808701356001600160401b03811115611773575f80fd5b61177f89828a016116d7565b979a9699509497509295939492505050565b5f805f604084860312156117a3575f80fd5b8335925060208401356001600160401b038111156117bf575f80fd5b6117cb868287016116d7565b9497909650939450505050565b60ff811681146116d4575f80fd5b5f8083601f8401126117f6575f80fd5b5081356001600160401b0381111561180c575f80fd5b602083019150836020606083028501011115611714575f80fd5b5f805f805f805f805f898b03610140811215611840575f80fd5b606081121561184d575f80fd5b5089985060608a013561185f816117d8565b975060808a013561186f816116c0565b965060a08a013561187f816116c0565b955060c08a013561188f816116c0565b945060e08a013593506101008a01356001600160401b038111156118b1575f80fd5b6118bd8c828d016117e6565b9a9d999c50979a969995989497966101200135949350505050565b5f80604083850312156118e9575f80fd5b82356118f4816116c0565b946020939093013593505050565b5f805f805f805f8060e0898b031215611919575f80fd5b8835611924816117d8565b97506020890135611934816116c0565b96506040890135611944816116c0565b95506060890135611954816116c0565b94506080890135935060a08901356001600160401b03811115611975575f80fd5b6119818b828c016117e6565b999c989b50969995989497949560c00135949350505050565b634e487b7160e01b5f52604160045260245ffd5b604051606081016001600160401b03811182821017156119d0576119d061199a565b60405290565b604051601f8201601f191681016001600160401b03811182821017156119fe576119fe61199a565b604052919050565b5f6001600160401b03821115611a1e57611a1e61199a565b5060051b60200190565b5f82601f830112611a37575f80fd5b81356020611a4c611a4783611a06565b6119d6565b8083825260208201915060208460051b870101935086841115611a6d575f80fd5b602086015b84811015611a895780358352918301918301611a72565b509695505050505050565b5f82601f830112611aa3575f80fd5b81356001600160401b03811115611abc57611abc61199a565b611acf601f8201601f19166020016119d6565b818152846020838601011115611ae3575f80fd5b816020850160208301375f918101602001919091529392505050565b5f805f8060808587031215611b12575f80fd5b84356001600160401b0380821115611b28575f80fd5b818701915087601f830112611b3b575f80fd5b81356020611b4b611a4783611a06565b82815260059290921b8401810191818101908b841115611b69575f80fd5b948201945b83861015611b90578535611b81816116c0565b82529482019490820190611b6e565b98505088013592505080821115611ba5575f80fd5b611bb188838901611a28565b94506040870135915080821115611bc6575f80fd5b611bd288838901611a28565b93506060870135915080821115611be7575f80fd5b50611bf487828801611a94565b91505092959194509250565b5f805f8060608587031215611c13575f80fd5b843593506020850135925060408501356001600160401b03811115611c36575f80fd5b611c42878288016116d7565b95989497509550505050565b634e487b7160e01b5f52601160045260245ffd5b80820180821115611c7557611c75611c4e565b92915050565b5f60208284031215611c8b575f80fd5b8135611c96816116c0565b9392505050565b805169ffffffffffffffffffff81168114611cb6575f80fd5b919050565b5f805f805f60a08688031215611ccf575f80fd5b611cd886611c9d565b9450602086015193506040860151925060608601519150611cfb60808701611c9d565b90509295509295909350565b634e487b7160e01b5f52603260045260245ffd5b5f805f8060808587031215611d2e575f80fd5b8451611d39816116c0565b80945050602080860151611d4c816116c0565b80945050604080870151611d5f816116c0565b809450506060808801516001600160401b03811115611d7c575f80fd5b8801601f81018a13611d8c575f80fd5b8051611d9a611a4782611a06565b81815260609091028201850190858101908c831115611db7575f80fd5b928601925b82841015611e185784848e031215611dd2575f80fd5b611dda6119ae565b8451611de5816116c0565b815284880151611df4816117d8565b8189015284870151611e05816116c0565b8188015282529284019290860190611dbc565b999c989b5096995050505050505050565b5f60208284031215611e39575f80fd5b5051919050565b5f5b83811015611e5a578181015183820152602001611e42565b50505f910152565b5f8251611e73818460208701611e40565b9190910192915050565b5f60208284031215611e8d575f80fd5b81518015158114611c96575f80fd5b81810381811115611c7557611c75611c4e565b5f6080820160018060a01b03808916845260208189166020860152604082891660408701526060608060608801528488865260a0880190508995505f5b89811015611f3a578635611eff816116c0565b8616825286850135611f10816117d8565b60ff168286015286840135611f24816116c0565b8616828501529582019590820190600101611eec565b509c9b505050505050505050505050565b5f8151808452611f62816020860160208601611e40565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f611f9c6060830184611f4b565b95945050505050565b6001600160a01b0385811682526080602080840182905286519184018290525f928782019290919060a0860190855b81811015611ff2578551851683529483019491830191600101611fd4565b505085810360408701528751808252908201935091508087015f5b838110156120295781518552938201939082019060010161200d565b50505050828103606084015261203f8185611f4b565b979650505050505050565b6001600160a01b038681168252851660208201526040810184905260a0606082018190525f9061207c90830185611f4b565b905061ffff831660808301529695505050505050565b5f80604083850312156120a3575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114611cb6575f80fd5b5f805f606084860312156120dc575f80fd5b6120e5846120b4565b92506120f3602085016120b4565b9150604084015163ffffffff8116811461210b575f80fd5b809150509250925092565b8082028115828204841417611c7557611c75611c4e565b5f8261214757634e487b7160e01b5f52601260045260245ffd5b500490565b5f6020828403121561215c575f80fd5b8151611c96816116c056fea2646970667358221220db35e9debe592ec02bf374d22af4ee88096227af87fbdc50f3462e0fa5405a0964736f6c63430008180033"
