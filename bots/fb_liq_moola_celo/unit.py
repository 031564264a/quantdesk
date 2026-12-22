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
SEED_USERS = ("0xaec49b06a2819dfad65175106702e522fe97a228", "0x516227eb4defa9219fa5b5bcb1f16e89575c2ec6")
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

DRY_ADDR = "0x00000000000000000000000000000000000fb2ce"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）

MARKET_TTL = 6 * 3600
ROUTES_TTL = 6 * 3600
VENUES_TTL = 24 * 3600
MIN_CHUNK = 125
LOG_LAG = 2               # ログは最新から 2 ブロック手前まで（提供元の遅れで「範囲が先頭を超える」と断られるのを避ける）
FWD_CHUNKS = 3            # 60 秒で約 60 ブロック進む（1 ブロック 1 秒）。1 回に最大 6,000 ブロックまで追いつく
BACK_CHUNKS = 4           # 古い側：1 回に 8,000 ブロックずつ
FWD_START = 2000
MAX_BORROWERS = 3000      # getUserAccountData を毎回全員に読む（Multicall 150 人ずつ）
MC_CHUNK = 150
MAX_CANDIDATES = 4        # 1 回に試算する借り手の数
MAX_ROUTES = 6
SIZES = ((1, 1), (1, 2), (1, 10))   # 返済額：借入の全部（上限を超えた分はプールが切り詰める）・半分・1 割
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
S_LIQUIDATE = sel("liquidate(uint8,address,address,address,uint256," + HOP + ",uint256)")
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


def call(to, data, frm=None, override=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    return bytes.fromhex(rpc("eth_call", [tx, "latest"] + ([override] if override else []))[2:])


def multicall(calls):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        part = [(c[0], bytes(c[1])) for c in calls[i:i + MC_CHUNK]]
        ret = call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]))
        out += decode(["(bool,bytes)[]"], ret)[0]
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

def liq_data(src, coll, debt, user, amount, route, min_profit=0):
    """本番で送るのと同じ calldata。route は [(pool, kind, tokenOut), ...]（担保の資産 → 借入の資産）。"""
    return S_LIQUIDATE + encode(["uint8", "address", "address", "address", "uint256", HOP, "uint256"],
                                [src, coll, debt, user, amount, [tuple(h) for h in route], min_profit])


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
    res = multicall([(state["oracle"], S_PRICE + addr_word(a)) for a in assets + extra])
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
    if len(known) > MAX_BORROWERS:
        state["borrowers"] = dict(sorted(known.items(), key=lambda kv: -kv[1])[:MAX_BORROWERS])
    return fresh


def unhealthy(state):
    """getUserAccountData で healthFactor < 1 の借り手 [(addr, 借入の合計（基準通貨）, hf)]（借入が大きい順）。"""
    bs = list(state.get("borrowers", {}))
    out = []
    res = multicall([(POOL, S_ACCOUNT + addr_word(b)) for b in bs])
    for b, (ok, ret) in zip(bs, res):
        if ok and len(ret) >= 192:
            debt, hf = word_int(ret, 1), word_int(ret, 5)
            if debt > 0 and 0 < hf < 10 ** 18:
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
    best = None
    override = dry_override()
    for src in SRCS:
        for route in routes:
            for num, den in SIZES:
                if time.time() > deadline:
                    return best
                amount = pair["amount"] * num // den
                if amount <= 0:
                    continue
                data = liq_data(src, pair["coll"], pair["debt"], user, amount, route)
                try:
                    profit = decode(["uint256"], call(DRY_ADDR, data, frm=DRY_OWNER, override=override))[0]
                except Exception as e:  # noqa: BLE001
                    reverts.append(classify_revert(e))
                    continue
                if best is None or profit > best["profit"]:
                    best = {"src": src, "route": route, "amount": amount, "profit": profit, "data": data}
        if best is not None:
            break
    return best


def gas_of(data):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + data.hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16), "estimate"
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
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100a6575f3560e01c80638da5cb5b1161006e5780638da5cb5b14610138578063c5f40d4d1461014a578063d8fbc8331461016b578063f04f27071461017e578063fa461e3314610191578063fbfa77cf146101a4575f80fd5b806316f0115b146100aa5780631b11d0ff146100da57806331f57072146100fd5780637a4e4ecf14610112578063819faf7b14610125575b5f80fd5b6001546100bd906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100ed6100e8366004611584565b6101b7565b60405190151581526020016100d1565b61011061010b3660046115fb565b6102bf565b005b610110610120366004611643565b61035c565b6007546100bd906001600160a01b031681565b5f546100bd906001600160a01b031681565b61015d61015836600461167b565b6103a1565b6040519081526020016100d1565b6002546100bd906001600160a01b031681565b61011061018c3660046118ae565b6108fc565b61011061019f3660046119b0565b610a17565b6003546100bd906001600160a01b031681565b6001545f906001600160a01b031633148015906101df57506007546001600160a01b03163314155b806101f357506001600160a01b0384163014155b806102015750600454600114155b1561021f57604051630d84beff60e31b815260040160405180910390fd5b5f6102698761022e8882611a13565b86868080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610a9792505050565b9050876001600160a01b0316816001600160a01b03161461029d57604051630d84beff60e31b815260040160405180910390fd5b6102b188336102ac898b611a13565b610cd3565b506001979650505050505050565b6002546001600160a01b0316331415806102dc5750600454600114155b156102fa57604051630d84beff60e31b815260040160405180910390fd5b5f61033b848585858080601f0160208091040260200160405190810160405280939291908181526020018383808284375f92019190915250610a9792505050565b6002549091506103569082906001600160a01b031686610cd3565b50505050565b5f546001600160a01b03163314610386576040516330cd747160e01b815260040160405180910390fd5b5f5461039d9083906001600160a01b031683610ea6565b5050565b5f80546001600160a01b031633146103cc576040516330cd747160e01b815260040160405180910390fd5b600454156103ed57604051633ef3337560e01b815260040160405180910390fd5b600383111561040f5760405163c4c321d160e01b815260040160405180910390fd5b8215610463576001600160a01b038716848461042c600182611a2c565b81811061043b5761043b611a3f565b90506060020160400160208101906104539190611a53565b6001600160a01b0316141561047a565b866001600160a01b0316886001600160a01b031614155b156104985760405163c4c321d160e01b815260040160405180910390fd5b600160049081556040516370a0823160e01b815230918101919091525f906001600160a01b038916906370a0823190602401602060405180830381865afa1580156104e5573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105099190611a75565b90505f8989898888604051602001610525959493929190611a8c565b60405160208183030381529060405290508a60ff165f036105cf576002546001600160a01b031661056957604051637bbdd1c960e01b815260040160405180910390fd5b60025460405163701195a160e11b81526001600160a01b039091169063e0232b429061059d908c908b908690600401611b75565b5f604051808303815f87803b1580156105b4575f80fd5b505af11580156105c6573d5f803e3d5ffd5b505050506107c9565b8a60ff16600103610701576003546001600160a01b031661060357604051637bbdd1c960e01b815260040160405180910390fd5b6040805160018082528183019092525f916020808301908036833750506040805160018082528183019092529293505f929150602080830190803683370190505090508a825f8151811061065957610659611a3f565b60200260200101906001600160a01b031690816001600160a01b03168152505088815f8151811061068c5761068c611a3f565b6020908102919091010152600354604051632e1c224f60e11b81526001600160a01b0390911690635c38449e906106cd903090869086908990600401611ba4565b5f604051808303815f87803b1580156106e4575f80fd5b505af11580156106f6573d5f803e3d5ffd5b5050505050506107c9565b8a60ff16600203610744576001546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c9061059d9030908d908c9087905f90600401611c49565b8a60ff166003036107b0576007546001600160a01b031661077857604051637bbdd1c960e01b815260040160405180910390fd5b6007546040516310ac2ddf60e21b81526001600160a01b03909116906342b0b77c9061059d9030908d908c9087905f90600401611c49565b604051637bbdd1c960e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038b16906370a0823190602401602060405180830381865afa15801561080d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108319190611a75565b9050828111610840575f61084a565b61084a8382611a2c565b93508484101561087c5760405163c7cdcdad60e01b815260048101859052602481018690526044015b60405180910390fd5b5f600455801561089d575f5461089d908b906001600160a01b031683610ea6565b604080516001600160a01b038d811682528c81166020830152918101869052908a16907fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b39060600160405180910390a250505098975050505050505050565b6003546001600160a01b0316331415806109195750600454600114155b8061092657508351600114155b1561094457604051630d84beff60e31b815260040160405180910390fd5b5f825f8151811061095757610957611a3f565b6020026020010151845f8151811061097157610971611a3f565b60200260200101516109839190611a13565b90505f6109aa855f8151811061099b5761099b611a3f565b60200260200101518385610a97565b9050855f815181106109be576109be611a3f565b60200260200101516001600160a01b0316816001600160a01b0316146109f757604051630d84beff60e31b815260040160405180910390fd5b600354610a0f9082906001600160a01b031684610ea6565b505050505050565b6005546001600160a01b031633141580610a3a57506005546001600160a01b0316155b80610a485750600454600114155b15610a6657604051630d84beff60e31b815260040160405180910390fd5b5f808513610a745783610a76565b845b600654909150610a90906001600160a01b03163383610ea6565b5050505050565b5f805f606084806020019051810190610ab09190611c91565b6001549297509295509350909150610ad39085906001600160a01b031689610cd3565b60015460405162a718a960e01b81526001600160a01b03858116600483015286811660248301528481166044830152606482018a90525f60848301529091169062a718a99060a4015f604051808303815f87803b158015610b32575f80fd5b505af1158015610b44573d5f803e3d5ffd5b5050600154610b6092508691506001600160a01b03165f610cd3565b805115610c33576040516370a0823160e01b815230600482015283905f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610bad573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610bd19190611a75565b90505f5b8351811015610c2f57610c02848281518110610bf357610bf3611a3f565b60200260200101518484610f6b565b9150838181518110610c1657610c16611a3f565b6020908102919091010151604001519250600101610bd5565b5050505b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa158015610c77573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c9b9190611a75565b905086811015610cc85760405163ba0e3cc360e01b81526004810182905260248101889052604401610873565b505050509392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610d2c91611da0565b5f604051808303815f865af19150503d805f8114610d65576040519150601f19603f3d011682016040523d82523d5f602084013e610d6a565b606091505b5091509150811580610d985750805115801590610d98575080806020019051810190610d969190611dbb565b155b15610db657604051631fa04fcd60e11b815260040160405180910390fd5b825f03610dc4575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610e1b9190611da0565b5f604051808303815f865af19150503d805f8114610e54576040519150601f19603f3d011682016040523d82523d5f602084013e610e59565b606091505b509092509050811580610e885750805115801590610e88575080806020019051810190610e869190611dbb565b155b15610a9057604051631fa04fcd60e11b815260040160405180910390fd5b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610f019190611da0565b5f604051808303815f865af19150503d805f8114610f3a576040519150601f19603f3d011682016040523d82523d5f602084013e610f3f565b606091505b5091509150811580610e885750805115801590610e88575080806020019051810190610e869190611dbb565b5f811580610f8e5750826001600160a01b031684604001516001600160a01b0316145b15610fac5760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610ff4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906110189190611a75565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03611154578551600580546001600160a01b039283166001600160a01b0319918216811790925560068054938916939091169290921790915563128acb083083878161109f5773fffd8963efd1fc6a506488495d951d5263988d256110a6565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af115801561110d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111319190611dda565b5050600580546001600160a01b03199081169091556006805490911690556113b7565b856020015160ff166003036112e4575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa1580156111a4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906111c89190611e17565b50915091505f80846111ed57826001600160701b0316846001600160701b0316611202565b836001600160701b0316836001600160701b03165b90925090505f611214896103e5611e63565b905080611223846103e8611e63565b61122d9190611a13565b6112378383611e63565b6112419190611e7a565b97506112518a8c5f01518b610ea6565b5f808761125f57895f611262565b5f8a5b8e5160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b1580156112c2575f80fd5b505af11580156112d4573d5f803e3d5ffd5b50505050505050505050506113b7565b856020015160ff1660050361139e575f80611307885f0151888a60400151611437565b9150915061131987895f015188610cd3565b8751604051630f7c084960e21b8152600f84810b600483015283900b6024820152604481018890525f60648201526001600160a01b0390911690633df02124906084015f604051808303815f87803b158015611373575f80fd5b505af1158015611385573d5f803e3d5ffd5b5050505061139787895f01515f610cd3565b50506113b7565b60405163c4c321d160e01b815260040160405180910390fd5b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa1580156113ff573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906114239190611a75565b61142d9190611a2c565b9695505050505050565b5f19805f5b60048110156114ee5760405163c661065760e01b8152600481018290526001600160a01b0387169063c661065790602401602060405180830381865afa9250505080156114a6575060408051601f3d908101601f191682019092526114a391810190611e99565b60015b156114ee57856001600160a01b0316816001600160a01b0316036114c8578193505b846001600160a01b0316816001600160a01b0316036114e5578192505b5060010161143c565b505f82600f0b128061150257505f81600f0b125b156115205760405163c4c321d160e01b815260040160405180910390fd5b935093915050565b6001600160a01b038116811461153c575f80fd5b50565b5f8083601f84011261154f575f80fd5b50813567ffffffffffffffff811115611566575f80fd5b60208301915083602082850101111561157d575f80fd5b9250929050565b5f805f805f8060a08789031215611599575f80fd5b86356115a481611528565b9550602087013594506040870135935060608701356115c281611528565b9250608087013567ffffffffffffffff8111156115dd575f80fd5b6115e989828a0161153f565b979a9699509497509295939492505050565b5f805f6040848603121561160d575f80fd5b83359250602084013567ffffffffffffffff81111561162a575f80fd5b6116368682870161153f565b9497909650939450505050565b5f8060408385031215611654575f80fd5b823561165f81611528565b946020939093013593505050565b60ff8116811461153c575f80fd5b5f805f805f805f8060e0898b031215611692575f80fd5b883561169d8161166d565b975060208901356116ad81611528565b965060408901356116bd81611528565b955060608901356116cd81611528565b94506080890135935060a089013567ffffffffffffffff808211156116f0575f80fd5b818b0191508b601f830112611703575f80fd5b813581811115611711575f80fd5b8c6020606083028501011115611725575f80fd5b60208301955080945050505060c089013590509295985092959890939650565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff8111828210171561177c5761177c611745565b60405290565b604051601f8201601f1916810167ffffffffffffffff811182821017156117ab576117ab611745565b604052919050565b5f67ffffffffffffffff8211156117cc576117cc611745565b5060051b60200190565b5f82601f8301126117e5575f80fd5b813560206117fa6117f5836117b3565b611782565b8083825260208201915060208460051b87010193508684111561181b575f80fd5b602086015b848110156118375780358352918301918301611820565b509695505050505050565b5f82601f830112611851575f80fd5b813567ffffffffffffffff81111561186b5761186b611745565b61187e601f8201601f1916602001611782565b818152846020838601011115611892575f80fd5b816020850160208301375f918101602001919091529392505050565b5f805f80608085870312156118c1575f80fd5b843567ffffffffffffffff808211156118d8575f80fd5b818701915087601f8301126118eb575f80fd5b813560206118fb6117f5836117b3565b82815260059290921b8401810191818101908b841115611919575f80fd5b948201945b8386101561194057853561193181611528565b8252948201949082019061191e565b98505088013592505080821115611955575f80fd5b611961888389016117d6565b94506040870135915080821115611976575f80fd5b611982888389016117d6565b93506060870135915080821115611997575f80fd5b506119a487828801611842565b91505092959194509250565b5f805f80606085870312156119c3575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156119e7575f80fd5b6119f38782880161153f565b95989497509550505050565b634e487b7160e01b5f52601160045260245ffd5b80820180821115611a2657611a266119ff565b92915050565b81810381811115611a2657611a266119ff565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611a63575f80fd5b8135611a6e81611528565b9392505050565b5f60208284031215611a85575f80fd5b5051919050565b5f6080820160018060a01b03808916845260208189166020860152604082891660408701526060608060608801528488865260a0880190508995505f5b89811015611b17578635611adc81611528565b8616825286850135611aed8161166d565b60ff168286015286840135611b0181611528565b8616828501529582019590820190600101611ac9565b509c9b505050505050505050505050565b5f5b83811015611b42578181015183820152602001611b2a565b50505f910152565b5f8151808452611b61816020860160208601611b28565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f611b9b6060830184611b4a565b95945050505050565b6001600160a01b0385811682526080602080840182905286519184018290525f928782019290919060a0860190855b81811015611bf1578551851683529483019491830191600101611bd3565b505085810360408701528751808252908201935091508087015f5b83811015611c2857815185529382019390820190600101611c0c565b505050508281036060840152611c3e8185611b4a565b979650505050505050565b6001600160a01b038681168252851660208201526040810184905260a0606082018190525f90611c7b90830185611b4a565b905061ffff831660808301529695505050505050565b5f805f8060808587031215611ca4575f80fd5b8451611caf81611528565b80945050602080860151611cc281611528565b80945050604080870151611cd581611528565b8094505060608088015167ffffffffffffffff811115611cf3575f80fd5b8801601f81018a13611d03575f80fd5b8051611d116117f5826117b3565b81815260609091028201850190858101908c831115611d2e575f80fd5b928601925b82841015611d8f5784848e031215611d49575f80fd5b611d51611759565b8451611d5c81611528565b815284880151611d6b8161166d565b8189015284870151611d7c81611528565b8188015282529284019290860190611d33565b999c989b5096995050505050505050565b5f8251611db1818460208701611b28565b9190910192915050565b5f60208284031215611dcb575f80fd5b81518015158114611a6e575f80fd5b5f8060408385031215611deb575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114611e12575f80fd5b919050565b5f805f60608486031215611e29575f80fd5b611e3284611dfc565b9250611e4060208501611dfc565b9150604084015163ffffffff81168114611e58575f80fd5b809150509250925092565b8082028115828204841417611a2657611a266119ff565b5f82611e9457634e487b7160e01b5f52601260045260245ffd5b500490565b5f60208284031215611ea9575f80fd5b8151611a6e8161152856fea2646970667358221220626fa1a147d14c9e519a2d7718c9af6911aef2646a4cc66e3353ebfbdd8897b064736f6c63430008180033"
