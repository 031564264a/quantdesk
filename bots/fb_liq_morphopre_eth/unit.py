"""fb_liq_morphopre_eth：Morpho Blue の「早期清算」（PreLiquidation）を、元手なし・同じ取引の中で担保を売って返す形で試算する paper の単位（Ethereum、USDC・USDT・WETH 借入の 7 市場）。

作り手：earner（Claude Opus 5.6、2026-12-23）。実資金なし・送信なし・鍵なし。
しくみ：ふつうの清算の線（LLTV 86%）の手前（83.26%）で、本人が前もって許した契約だけが、借金の一部（0.2% 〜 24.5%。割れが深いほど多い）を
  清算できる。おまけは 4.38%（ふつうの清算と同じ）。印は Morpho の Liquidate ではなく PreLiquidate なので、流し見にも台帳にも出ていなかった。
まねた相手（12-05 の値下がり。公開 RPC の PreLiquidate のログ）：
  0x75984cc09f1afcdd8afcc83911b6b132d7a66976 が 0x17880b70a6253592a6a9fc8bafaf6f570188c42eaf577c26312f2748545df28b（返済 230,345.65 USDC、cbBTC 担保）
  0xa0000470c3e42e9ecc0ddf083cdce04c6c344457 が 0x3a5118064fb950dd6935259a21b8839be47f06c9adffa3702892dc530cfc57f5（返済 28,677.19 USDC、cbBTC 担保）
  1.2 万ブロックで 244 件。取り手は 20 者以上。ほかに静かな日も pufETH / WETH の小口が 2.5 日に 30 件以上。
確かめたこと（この単位の契約を state override で過去のブロックに置いた試算。全部の道のうち最良、ガスと作り手への支払いの前。未実現）：
  返済の大きい 13 人のうち、1 ブロック前（12 秒）は 8 人が黒字・合計 +1,548.62 ドル（最大 +784.55）。5 ブロック前（1 分）は 3 人・+136.56、25 ブロック前は 0。
  Ethereum は利益のほとんどがブロックの作り手への支払いに消えることが多い（notes/profit/latest.md）。勝者の手取りは未確認。
正直な見通し：「割れていた」時間は長いが、黒字なのは最後の 1 ブロックほど＝速さの取り合い。静かな日の機会はほぼ 0。
  くわしくは notes/fb/2026-12-23-1720-fb_liq_morphopre.md。
借り手は Morpho の API（市場ごと、健全度 HF_MAX 以下）から取り、許しの有無（isAuthorized）・持ち高・値段はチェーンで読む。
割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_morphopre_eth"
CHAIN = "ethereum"
CHAIN_ID = 1
RELAY = "http://127.0.0.1:8545/paper/ethereum"
API = "https://api.morpho.org/graphql"

# ---------- チェーンごとの設定（ここだけが 2 つの単位で違う） ----------
FACTORY = "0x6ff33615e792e35ed1026ea7caccf42d9bf83476"     # PreLiquidationFactory（isPreLiquidation で下の全部を確かめた。pufETH の 1 つを除く）
WETH, USDC = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2", "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
USDT = "0xdac17f958d2ee523a2206206994597c13d831ec7"
USD6 = (USDC, USDT)
PRES = ("0xbfa7f9c1983ae40738ea0f128e58aa704461aa3a",     # cbBTC / USDC
        "0xd212297ea3e344f1a4f33b34163d11aa324806ce",     # cbBTC / USDC（75% から始まる、おまけ 1〜3%）
        "0xa28ee7ec4756b4c3340c30a8c8cb8bd708e1dcdc",     # WBTC / USDC
        "0x0e09ce5c48b48bf72bb667715cbe6977489042cb",     # WBTC / USDT
        "0x11b0f28028e3659c1ae18e153625c4f1c95698c8",     # wstETH / USDC
        "0x7e2c2561a6b6cbede449fb41adfdf4d7ccfd20fe",     # OETH / USDC
        "0x474e4c83c0ef760493d4dde881bde07906e48c19")     # pufETH / WETH（静かな日の小口）
SLOW = ("0x474e4c83c0ef760493d4dde881bde07906e48c19",)     # 利息で毎日少しずつ割れ、黒字が 5〜100 ブロック続く。30 秒に 1 回で足りる
# 入れていない：借入が EURC（0x1ac73015）・eUSD（0xd2c334ea）・USUAL（0x1095bfe9）・USDe（0x860ce7e3）。利益が live/ai_live.py の CASH に無い通貨で残る
EARNERS = ("0x75984cc09f1afcdd8afcc83911b6b132d7a66976", "0xa0000470c3e42e9ecc0ddf083cdce04c6c344457")
WBTC = "0x2260fac5e5542a773aa44fbcfedf7c193bc2c599"
MIDS = (WETH, USDC, USDT, WBTC)
WRAP = WBTC               # cbBTC は WBTC に替えてから WETH か USDT をはさんで売る 3 段がいちばん深い（fb_liq_morpho_eth で確かめた）
FACTORIES = (("0x1f98431c8ad98523631ae4a59f267346ea31f984", "uint24", (100, 500, 3000, 10000)),)      # Uniswap v3
ETH_POOL = "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640"     # WETH/USDC 0.05%
# ---------- ここから下は 2 つの単位で同じ ----------
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ。鍵は無い）
DRY_ADDR = "0x00000000000000000000000000000000000fb1c7"    # 仮の契約の置き場所（state override）
ZERO = "0x" + "0" * 40

HF_MAX = 1.40             # ふつうの清算の線での健全度。早期清算の線は 1.033 なので、約 26% の値下がりまでの人を先に集めておく
# 12-23 17:00：1.12 → 1.40。サーバーの最初の 4 回は、Base で 133 人を聞いて許しのある人が 0 人（12-05 に清算された人たちは、いま 1.18 より上にいる）
API_TTL = 600             # 12-23 17:05：120 → 600。Base で 1 回 33 秒かかり（4,439 人の許しを 2 分ごとに聞く）、中継の枠も使っていた
NOAUTH_TTL = 3600         # 許していない人を聞き直すまで。許している人は毎回聞く（取り消していることがある）
PAGES = 3                 # 市場ごとに読むページ（1,000 人ずつ、借金の大きい順）
NEAR_MIN_USD = 100.0      # これより小さい借金の人だけなら、くり返さない
NEAR = 0.985              # 借入の割合 ÷ 早期清算の線。これ以上の人がいるあいだは、1 回の中で読み直し続ける
LOOP_SEC, LOOP_GAP = 20, 1.0
READ_MAX = 600            # くり返しの中で読む人数（線に近い順）
MIN_POTENTIAL_USD = 0.05
MAX_CANDIDATES = 4
MAX_ROUTES = 24
DIVS = (1, 4)             # 返す額：上限の全部と 1/4
ROUTE_TTL = 3600
MC_CHUNK = 150
PROBE_CHUNK, PROBE_GAS, SIM_GAS = 6, 30_000_000, 3_000_000
GAS_FALLBACK = 700_000
RETRY_SEC = 8             # 赤字・売り切れないとき、同じ人を次に試すまで（値下がりの最中は数秒で黒字に変わる）
LOG_CHUNK, LOG_CHUNK_MIN, FWD_CHUNKS, FWD_START = 2000, 100, 5, 60
NO_PROFIT = 2 ** 255      # 届かない最低利益。実際の利益を取り消しの中身で受け取る

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


MP = "(address,address,address,address,uint256)"
MK = "(uint128,uint128,uint128,uint128,uint128,uint128)"
HOP = "(address,uint8,address)"
T_PRE = "0x" + kec(b"PreLiquidate(bytes32,address,address,uint256,uint256,uint256)").hex()
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_MP, S_PP = sel("marketParams()"), sel("preLiquidationParams()")
S_POS, S_MKT, S_PRICE = sel("position(bytes32,address)"), sel("market(bytes32)"), sel("price()")
S_AUTH = sel("isAuthorized(address,address)")
S_RATE, S_TS = sel("borrowRateView(" + MP + "," + MK + ")"), sel("getCurrentBlockTimestamp()")
S_BALANCE, S_SLOT0 = sel("balanceOf(address)"), sel("slot0()")
S_RUN = sel("liquidate(address,address,uint256," + HOP + "[],uint256)")
S_NEP = sel("NotEnoughProfit(uint256,uint256)")
REVERTS = {S_NEP: "sim_negative", sel("SwapShort(uint256,uint256)"): "sim_revert_swap", sel("BadRoute()"): "sim_revert_swap",
           sel("TokenCallFailed()"): "sim_revert_swap", sel("NothingToDo()"): "healthy_now", sel("BadTarget()"): "bad_target"}


class RpcError(RuntimeError):
    def __init__(self, err):
        self.err = err if isinstance(err, dict) else {"message": str(err)}
        super().__init__(json.dumps(self.err)[:300])


def rpc(method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.ConnectionError:      # 中継の接続切れは 1 回だけやり直す
        time.sleep(0.2)
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def api(query, variables):
    r = SESSION.post(API, json={"query": query, "variables": variables}, timeout=30).json()
    if r.get("errors"):
        raise RuntimeError("api: " + json.dumps(r["errors"])[:200])
    return r.get("data") or {}


def call(to, data, frm=None, override=None, gas=None):
    tx = {"to": to, "data": "0x" + data.hex()}
    if frm:
        tx["from"] = frm
    if gas:
        tx["gas"] = hex(gas)
    return bytes.fromhex(rpc("eth_call", [tx, "latest"] + ([override] if override else []))[2:])


def multicall(calls, override=None, gas=None):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        part = [(c[0], bytes(c[1])) for c in calls[i:i + MC_CHUNK]]
        out += decode(["(bool,bytes)[]"], call(MULTICALL3, S_TRY + encode(["bool", "(address,bytes)[]"], [False, part]), override=override, gas=gas))[0]
    return out


def addr_word(a):
    return encode(["address"], [a])


def word_addr(b):
    return "0x" + bytes(b)[12:32].hex()


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def rpc_kind(e):
    m = str(e).lower()
    if "range" in m or "too many results" in m or "response size" in m or ("exceed" in m and "log" in m):
        return "rpc_range"
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail", []) + [detail[:160]])[-6:]


# ---------- 早期清算の計算（Morpho の PreLiquidation と同じ式・同じ丸め） ----------

def with_interest(total, rate, dt):
    """前の更新から dt 秒たった今の借入の合計（Morpho の _accrueInterest と同じ）。"""
    if rate <= 0 or dt <= 0:
        return total
    a = rate * dt
    b = a * a // (2 * 10 ** 18)
    return total + total * (a + b + b * a // (3 * 10 ** 18)) // 10 ** 18


def debt_of(shares, assets, total_shares):
    return (shares * (assets + 1) + total_shares + 10 ** 6 - 1) // (total_shares + 10 ** 6)


def repayable(p, shares, debt, coll, price, lltv):
    """→ (返してよい shares, おまけの倍率 − 1, 借入の割合 ÷ 早期清算の線)。清算できなければ shares は 0。p = [preLltv, LCF1, LCF2, LIF1, LIF2]"""
    quoted = coll * price // 10 ** 36
    if quoted == 0 or shares == 0:
        return 0, 0.0, 0.0
    near = debt / quoted / (p[0] / 1e18)
    if debt > quoted * lltv // 10 ** 18 or debt <= quoted * p[0] // 10 ** 18:
        return 0, 0.0, near
    ltv = (debt * 10 ** 18 + quoted - 1) // quoted
    q = (ltv - p[0]) * 10 ** 18 // (lltv - p[0])
    return shares * (q * (p[2] - p[1]) // 10 ** 18 + p[1]) // 10 ** 18, (q * (p[4] - p[3]) // 10 ** 18 + p[3]) / 1e18 - 1, near


def min_profit_for(profit, cost_units):
    """本番の minProfit：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    return max(1, min(profit, max(profit // 2, int(cost_units * 1.5))))


# ---------- 市場・借り手 ----------

def load_markets(state):
    """契約ごとの市場の中身（変わらない値）。→ {pre: {mp, p, id, oracle}}"""
    m = state.setdefault("markets", {})
    need = [x for x in PRES if x not in m]
    if need:
        r = multicall([(x, s) for x in need for s in (S_MP, S_PP)])
        for i, x in enumerate(need):
            (ok1, a), (ok2, b) = r[2 * i], r[2 * i + 1]
            if ok1 and ok2 and len(a) >= 160 and len(b) >= 192:
                mp = list(decode([MP], a)[0])
                m[x] = {"mp": mp, "id": kec(encode([MP], [tuple(mp)])).hex(), "p": [word_int(b, k) for k in range(5)], "oracle": word_addr(b[160:192])}
    return m


Q = """query($c:[Int!], $m:[String!]){ marketPositions(first:1000, skip:%d, orderBy: BorrowShares, orderDirection: Desc,
  where:{healthFactor_lte:%s, chainId_in:$c, marketUniqueKey_in:$m}) { items { user{address} } } }"""


def refresh_users(state, now, res):
    """市場ごとの、線に近い借り手のうち、早期清算を許している人。"""
    if now - state.get("users_t", 0) < API_TTL:
        return
    users, seen = {}, {}
    for pre, m in state["markets"].items():
        try:
            key = "0x" + m["id"]
            if key not in seen:
                xs = []
                for page in range(PAGES):
                    got = (api(Q % (1000 * page, HF_MAX), {"c": [CHAIN_ID], "m": [key]}).get("marketPositions") or {}).get("items", [])
                    xs += [x["user"]["address"].lower() for x in got]
                    if len(got) < 1000:
                        break
                seen[key] = list(dict.fromkeys(xs))
            no = {x: t for x, t in state.setdefault("noauth", {}).get(pre, {}).items() if now - t < NOAUTH_TTL}
            ask = [x for x in seen[key] if x not in no]
            r = multicall([(MORPHO, S_AUTH + addr_word(x) + addr_word(pre)) for x in ask])
            users[pre] = [x for x, (ok, b) in zip(ask, r) if ok and len(b) >= 32 and word_int(b)]
            no.update({x: now for x, (ok, b) in zip(ask, r) if ok and len(b) >= 32 and not word_int(b)})
            state["noauth"][pre] = no
        except Exception as e:  # noqa: BLE001
            fail(res, "rpc_denied", "users:" + str(e)[:120])
            users[pre] = state.get("users", {}).get(pre, [])
    # 相手が清算した人は、API に遅れがあっても見る
    for pre, xs in state.get("seen_users", {}).items():
        if pre in users:
            users[pre] += [x for x in xs if x not in users[pre]]
    state["users"], state["users_t"] = users, now
    state["asked"] = sum(len(x) for x in seen.values())


def read_rows(state, only=None):
    """→ [{pre, user, shares, debt, coll, max, bonus, near}]（借入の割合が高い順）"""
    ms = state["markets"]
    pairs = only if only is not None else [(p, x) for p, xs in state.get("users", {}).items() for x in xs]
    pres = sorted({p for p, _ in pairs})
    if not pres:
        return []
    ids = {p: bytes.fromhex(ms[p]["id"]) for p in pres}
    r = multicall([(MULTICALL3, S_TS)] + [(MORPHO, S_MKT + ids[p]) for p in pres] + [(ms[p]["oracle"], S_PRICE) for p in pres]
                  + [(MORPHO, S_POS + ids[p] + addr_word(x)) for p, x in pairs])
    ts, n = word_int(r[0][1]), len(pres)
    mk = {p: [word_int(b, k) for k in range(6)] for p, (ok, b) in zip(pres, r[1:1 + n]) if ok and len(b) >= 192}
    px = {p: word_int(b) for p, (ok, b) in zip(pres, r[1 + n:1 + 2 * n]) if ok and len(b) >= 32}
    live = [p for p in pres if p in mk and p in px and int(ms[p]["mp"][3], 16)]
    rr = multicall([(ms[p]["mp"][3], S_RATE + encode([MP, MK], [tuple(ms[p]["mp"]), tuple(mk[p])])) for p in live]) if live else []
    rate = {p: word_int(b) for p, (ok, b) in zip(live, rr) if ok and len(b) >= 32}
    out = []
    for (p, x), (ok, b) in zip(pairs, r[1 + 2 * n:]):
        if not ok or len(b) < 96 or p not in mk or p not in px:
            continue
        shares, coll = word_int(b, 1), word_int(b, 2)
        debt = debt_of(shares, with_interest(mk[p][2], rate.get(p, 0), ts - mk[p][4]), mk[p][3])
        mx, bonus, near = repayable(ms[p]["p"], shares, debt, coll, px[p], ms[p]["mp"][4])
        out.append({"pre": p, "user": x, "shares": shares, "debt": debt, "coll": coll, "max": mx, "bonus": bonus, "near": near})
    return sorted(out, key=lambda x: -x["near"])


# ---------- 売り道 ----------

def find_routes(state, coll, loan, now):
    """担保 → 借入の通貨の道 [[(pool, 0, tokenOut), ...], ...]（直・1 つ挟む・WRAP を通す 3 段）。どれも集中流動性。残高の多い順。1 時間覚える。"""
    coll, loan = coll.lower(), loan.lower()
    memo = state.setdefault("routes", {})
    c = memo.get(coll + ":" + loan)
    if c and now - c["t"] < ROUTE_TTL:
        return c["r"]
    mids = [m for m in MIDS if m not in (coll, loan)]
    legs = [(coll, loan)] + [x for m in mids for x in ((coll, m), (m, loan))]
    via = [m for m in mids if m != WRAP] if WRAP and WRAP not in (coll, loan) else []
    legs += [(WRAP, v) for v in via]
    legs = list(dict.fromkeys(legs))
    qs = [(leg, (f, sel("getPool(address,address,%s)" % ty) + encode(["address", "address", ty], [*leg, k]))) for leg in legs for f, ty, ks in FACTORIES for k in ks]
    flat = [(leg, word_addr(b[:32])) for (leg, _), (ok, b) in zip(qs, multicall([x for _, x in qs])) if ok and len(b) >= 32 and word_int(b)]
    bal = multicall([(leg[1], S_BALANCE + addr_word(p)) for leg, p in flat]) if flat else []
    best = {leg: [] for leg in legs}
    for (leg, p), (ok, b) in zip(flat, bal):
        if ok and len(b) >= 32 and word_int(b) and p not in [y for _, y in best[leg]]:
            best[leg].append((word_int(b), p))
    top = {leg: [p for _, p in sorted(v, reverse=True)] for leg, v in best.items()}
    routes = [[(p, 0, loan)] for p in top[(coll, loan)][:4]]
    two = [[[(a, 0, m), (b, 0, loan)] for a in top[(coll, m)][:2] for b in top[(m, loan)][:2]] for m in mids]
    three = [[(top[(coll, WRAP)][0], 0, WRAP), (a, 0, v), (b, 0, loan)] for v in via if top.get((coll, WRAP)) for a in top[(WRAP, v)][:2] for b in top[(v, loan)][:2]]
    routes = (routes + [x for t in two for x in t[:1]] + three + [x for t in two for x in t[1:]])[:MAX_ROUTES]
    if routes:
        memo[coll + ":" + loan] = {"t": now, "r": routes}
    return routes


def native_price(state, now):
    """ETH のドル価格（Uniswap v3 の WETH/USDC の slot0）。ガス代の換算にだけ使う。取れなければ 0。"""
    c = state.get("native")
    if c and now - c["t"] < 300:
        return c["p"]
    try:
        raw = (word_int(call(ETH_POOL, S_SLOT0)) / 2 ** 96) ** 2
        p = raw * 1e12 if WETH < USDC else 1e12 / raw
    except Exception:  # noqa: BLE001
        p = 0.0
    p = p if 100 < p < 100000 else 0.0
    if p:
        state["native"] = {"t": now, "p": p}
    return p


# ---------- 試算 ----------

def run_data(pre, user, shares, route, need):
    """本番で送るのと同じ calldata（契約 PreLiquidator.liquidate）。"""
    return S_RUN + encode(["address", "address", "uint256", HOP + "[]", "uint256"], [pre, user, shares, [tuple(h) for h in route], need])


def override(owner=DRY_OWNER):
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(owner), slot(1): word(MORPHO), slot(2): word(FACTORY)}}}


def probe(row, trials):
    """[(道, shares)] をまとめて試す → ({番号: 利益}, 取り消しの理由の数)。"""
    calls = [(DRY_ADDR, run_data(row["pre"], row["user"], s, r, NO_PROFIT)) for r, s in trials]
    got, kinds, ov = {}, {}, override(MULTICALL3)

    def ask(lo, hi):
        try:
            return [(lo + i, bytes(d)) for i, (_, d) in enumerate(multicall(calls[lo:hi], ov, PROBE_GAS))]
        except RpcError as e:
            if "gas" not in str(e).lower():
                raise
            mid = (lo + hi) // 2
            return [] if hi - lo == 1 else ask(lo, mid) + ask(mid, hi)

    for lo in range(0, len(calls), PROBE_CHUNK):
        for i, d in ask(lo, min(lo + PROBE_CHUNK, len(calls))):
            if d[:4] == S_NEP and len(d) >= 36 and word_int(d[4:]) > 0:
                got[i] = word_int(d[4:])
            else:
                k = REVERTS.get(d[:4], "sim_revert_protocol")
                kinds[k] = kinds.get(k, 0) + 1
    return got, kinds


def best_sim(row, routes):
    """→ ({profit, route, shares, gas} か None, 理由の数)。上限の全部（契約がその場で切り下げる）と 1/4 で全部の道。"""
    trials = [(r, row["shares"] if d == 1 else row["max"] // d) for d in DIVS for r in routes if row["max"] // d]
    got, kinds = probe(row, trials)
    for i in sorted(got, key=lambda i: -got[i])[:2]:
        route, shares = trials[i]
        data = run_data(row["pre"], row["user"], shares, route, 1)
        try:
            profit = word_int(call(DRY_ADDR, data, frm=DRY_OWNER, override=override(), gas=SIM_GAS))      # 本番と同じ呼び方で確かめる
        except RpcError as e:
            if "revert" not in str(e).lower():
                raise
            continue
        try:
            gas = int(rpc("eth_estimateGas", [{"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + data.hex()}, "latest", override()]), 16)
        except Exception:  # noqa: BLE001
            gas = GAS_FALLBACK
        return {"profit": profit, "route": route, "shares": shares, "gas": gas}, kinds
    return None, kinds


def unit_usd(loan, native):
    """借入の通貨 1 最小単位のドル。ドル建て（USDC・USDT、6 桁）か WETH だけ。"""
    return native / 1e18 if loan.lower() == WETH else 1e-6 if loan.lower() in USD6 else 0.0


# ---------- 相手 ----------

def scan(state, head, res):
    """相手の早期清算（PreLiquidate）のログ。→ [{block, tx, pre, liquidator, user, repaid}]"""
    state.setdefault("fwd", max(0, head - FWD_START))
    chunk = state.get("log_chunk", LOG_CHUNK)
    if head - state["fwd"] > chunk * FWD_CHUNKS * 4:
        state["log_skipped"] = state.get("log_skipped", 0) + head - chunk * FWD_CHUNKS - state["fwd"]
        state["fwd"] = head - chunk * FWD_CHUNKS
    out = []
    for _ in range(FWD_CHUNKS):
        frm, to = state["fwd"], min(state["fwd"] + chunk - 1, head)
        if frm > to:
            break
        try:
            logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": list(PRES), "topics": [T_PRE]}], 30) or []
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs:" + str(e)[:120])
            if rpc_kind(e) == "rpc_range":
                state["log_chunk"] = max(LOG_CHUNK_MIN, chunk // 4)
            break
        for lg in logs:
            t = lg["topics"]
            out.append({"block": int(lg["blockNumber"], 16), "tx": lg["transactionHash"], "pre": lg["address"].lower(), "liquidator": "0x" + t[2][-40:],
                        "user": "0x" + t[3][-40:], "repaid": word_int(bytes.fromhex(lg["data"][2:]))})
        state["fwd"] = to + 1
    return out


def judge(state, takes, watched, res):
    """相手の清算と見比べる：先にプラスの試算が出ていた → won_race、見張っていたが出ていなかった → lost_race。"""
    race = {"won_race": 0, "lost_race": 0, "unknown": 0}
    eps, by = state.setdefault("episodes", {}), state.setdefault("liquidators", {})
    for x in takes:
        by[x["liquidator"]] = by.get(x["liquidator"], 0) + 1
        k = x["pre"] + ":" + x["user"]
        ep = eps.pop(k, None)
        if ep and ep["block"] < x["block"]:
            race["won_race"] += 1
            state["won"] = (state.get("won", []) + [{"user": x["user"], "our_block": ep["block"], "their_block": x["block"], "their_tx": x["tx"], "our_net_usd": ep["net_usd"]}])[-10:]
        else:
            race["lost_race" if k in watched else "unknown"] += 1
        xs = state.setdefault("seen_users", {}).setdefault(x["pre"], [])
        if x["user"] not in xs:
            xs.append(x["user"])
            del xs[:-100]
        state["last_takes"] = (state.get("last_takes", []) + [x])[-5:]
    cum = state.setdefault("race_cum", dict.fromkeys(race, 0))
    for k, v in race.items():
        cum[k] += v
    state["liquidators"] = dict(sorted(by.items(), key=lambda kv: -kv[1])[:50])
    return race


# ---------- 1 回 ----------

def try_rows(state, rows, head, native, res):
    """清算できる人を試算する。プラスがあれば依頼を出して True。"""
    skip, now = state.setdefault("skip", {}), time.time()
    eps = state.setdefault("episodes", {})
    todo = [r for r in rows if r["max"] and skip.get(r["pre"] + ":" + r["user"], 0) <= now]
    for r in todo:
        loan = state["markets"][r["pre"]]["mp"][0]
        r["usd"] = r["max"] / r["shares"] * r["debt"] * r["bonus"] * unit_usd(loan, native)      # おまけの見込み
    for r in sorted(todo, key=lambda r: -r["usd"])[:MAX_CANDIDATES]:
        key, m = r["pre"] + ":" + r["user"], state["markets"][r["pre"]]["mp"]
        px = unit_usd(m[0], native)
        if not px or not native:      # 12-27：ETH の値段が読めないとガス代を引けない。試算も依頼もせず、短い間隔で見直す
            fail(res, "price_unreliable")
            skip[key] = now + RETRY_SEC
            continue
        if r["usd"] < MIN_POTENTIAL_USD:
            fail(res, "dust_skipped")
            skip[key] = now + 600
            continue
        c = {"user": r["user"], "pre": r["pre"][:10], "block": head, "debt_usd": round(r["debt"] * px, 2), "potential_usd": round(r["usd"], 3), "near": round(r["near"], 5)}
        try:
            routes = find_routes(state, m[1], m[0], now)
            if not routes:
                fail(res, "no_route")
                skip[key] = now + ROUTE_TTL
                continue
            res["opportunities"] += 1
            best, kinds = best_sim(r, routes)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:120])
            continue
        detail = res.setdefault("revert_detail", {})
        for k, n in kinds.items():      # 12-27：今回出た理由だけを足す（前は、今回出なかった理由の数が倍になっていた）
            detail[k] = detail.get(k, 0) + n
        if not best:
            top = max(kinds, key=kinds.get) if kinds else "sim_revert_protocol"
            fail(res, top)
            c["result"] = top
            skip[key] = now + RETRY_SEC
        else:
            cost = best["gas"] * int(rpc("eth_gasPrice", []), 16) / 1e18 * native
            net = best["profit"] * px - cost
            c.update({"result": "sim_ok", "profit_usd": round(best["profit"] * px, 4), "gas": best["gas"], "gas_usd": round(cost, 4), "net_usd": round(net, 4), "hops": len(best["route"])})
            if net <= 0 or not cost:      # 12-27：ガス単価が 0 と返ったときも、費用 0 の黒字にしない
                fail(res, "sim_negative" if cost else "price_unreliable")
                skip[key] = now + RETRY_SEC
            else:
                data = run_data(r["pre"], r["user"], best["shares"], best["route"], min_profit_for(best["profit"], cost / px))
                res["intents"] = [{"chain": CHAIN, "data": "0x" + data.hex(), "why": "%s 純益 %.4f ドル" % (r["user"][:10], net)}]
                res["sim_positive_now"] = 1
                skip[key] = now + RETRY_SEC
                if key not in eps:      # 同じ人の同じ機会は 1 回だけ数える
                    eps[key] = {"block": head, "net_usd": round(net, 4)}
                    res["sim_positive_step"] += 1
                    res["positive"] += 1
                    res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
        res["candidates"] = (res.get("candidates", []) + [c])[-5:]
        if res.get("intents"):
            return True
    return False


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    load_markets(state)
    watched = {p + ":" + x for p, xs in state.get("users", {}).items() for x in xs}
    takes = scan(state, head, res)
    race = judge(state, takes, watched, res)
    refresh_users(state, t0, res)
    native = native_price(state, t0)
    rows = read_rows(state)
    res["read_sec"] = round(time.time() - t0, 2)
    looks = 1
    alive = {r["pre"] + ":" + r["user"] for r in rows if r["max"]}
    for k in [k for k in state.get("episodes", {}) if k not in alive]:
        state["episodes"].pop(k)          # 清算できなくなった → 次は新しい機会として数える
    state["skip"] = {k: v for k, v in state.get("skip", {}).items() if v > t0}
    done = try_rows(state, rows, head, native, res)
    # ふつうの清算の線の先（早期清算はもうできない）・小さすぎる借金・急がない市場（SLOW）の人のためには、くり返さない
    near = [(r["pre"], r["user"]) for r in rows if NEAR <= r["near"] and r["pre"] not in SLOW and (r["max"] or r["near"] <= 1)
            and r["debt"] * unit_usd(state["markets"][r["pre"]]["mp"][0], native) >= NEAR_MIN_USD][:READ_MAX]
    while near and not done and time.time() - t0 < LOOP_SEC:
        time.sleep(LOOP_GAP)
        head = int(rpc("eth_blockNumber", []), 16)
        looks += 1
        native = native or native_price(state, time.time())      # 12-27：最初に読めなかった ETH の値段は、ここで読み直す
        done = try_rows(state, read_rows(state, near), head, native, res)
    by = state.get("liquidators", {})
    res.update({"head": head, "asked": state.get("asked", 0), "watching": sum(map(len, state.get("users", {}).values())), "near_n": len(near), "looks": looks,
                "open_now": len(alive), "nearest": [[round(r["near"], 4), r["pre"][:10], r["user"], round(r["debt"] * unit_usd(state["markets"][r["pre"]]["mp"][0], native), 2)] for r in rows[:5]],
                "debt_usd": round(sum(r["debt"] * unit_usd(state["markets"][r["pre"]]["mp"][0], native) for r in rows)),
                "race": race, "race_cum": state.get("race_cum"), "won_examples": state.get("won", [])[-3:], "last_takes": state.get("last_takes", []),
                "top_liquidators": sorted(by.items(), key=lambda kv: -kv[1])[:5], "earner_seen": sum(by.get(e, 0) for e in EARNERS),
                "log_skipped": state.get("log_skipped", 0), "native_usd": round(native, 2), "open_episodes": len(state.get("episodes", {})),
                "mark": "本番と同じ契約・同じ calldata の eth_call（元手なし。利益は借入の通貨の増分）", "sec": round(time.time() - t0, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "sim_positive_now": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# live/Contract.sol の PreLiquidator の実行後のコード（solc 0.8.24、--optimize --optimize-runs 200）
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610085575f3560e01c8063c45a015511610058578063c45a015514610101578063d8fbc83314610114578063f4b9e17b14610127578063fa461e331461013a575f80fd5b806323778613146100895780637a4e4ecf146100af5780638da5cb5b146100c45780638e8beec4146100ee575b5f80fd5b61009c610097366004611407565b61014d565b6040519081526020015b60405180910390f35b6100c26100bd36600461143e565b6105c0565b005b5f546100d6906001600160a01b031681565b6040516001600160a01b0390911681526020016100a6565b6100c26100fc3660046114ad565b610605565b6002546100d6906001600160a01b031681565b6001546100d6906001600160a01b031681565b61009c6101353660046114f5565b6107d3565b6100c261014836600461159a565b610c98565b5f80836001600160a01b0316637b9e68f26040518163ffffffff1660e01b815260040160a060405180830381865afa15801561018b573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906101af9190611657565b90505f846001600160a01b0316631d553cee6040518163ffffffff1660e01b815260040160c060405180830381865afa1580156101ee573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061021291906116e6565b90505f826040516020016102269190611764565b60408051808303601f190181529082905280516020909101206001546349e2903160e11b8352600483018290526001600160a01b0388811660248501529193505f928392909116906393c5206290604401606060405180830381865afa158015610292573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102b691906117c6565b600154604051632e3071cd60e11b8152600481018890529295509093505f925082916001600160a01b0390911690635c60e39a9060240160c060405180830381865afa158015610308573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061032c91906117ff565b50509350935050505f6ec097ce7bc90715b34b9f10000000008760a001516001600160a01b031663a035b1fe6040518163ffffffff1660e01b8152600401602060405180830381865afa158015610385573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103a9919061186f565b6103bc906001600160801b03871661189a565b6103c691906118b1565b90508015806103dc57506001600160801b038516155b156103f1575f985050505050505050506105ba565b5f6104086001600160801b038416620f42406118d0565b6001846001600160801b0316866001600160801b0316600161042a91906118d0565b61043d906001600160801b038b1661189a565b61044791906118d0565b61045490620f42406118d0565b61045e91906118e3565b61046891906118b1565b9050670de0b6b3a7640000896080015183610483919061189a565b61048d91906118b1565b8111806104b957508751670de0b6b3a7640000906104ab908461189a565b6104b591906118b1565b8111155b156104cf575f99505050505050505050506105ba565b5f826001816104e6670de0b6b3a76400008661189a565b6104f091906118d0565b6104fa91906118e3565b61050491906118b1565b90505f895f01518b6080015161051a91906118e3565b8a51670de0b6b3a76400009061053090856118e3565b61053a919061189a565b61054491906118b1565b9050670de0b6b3a76400008a60200151670de0b6b3a76400008c602001518d6040015161057191906118e3565b61057b908561189a565b61058591906118b1565b61058f91906118d0565b6105a2906001600160801b038b1661189a565b6105ac91906118b1565b9b5050505050505050505050505b92915050565b5f546001600160a01b031633146105ea576040516330cd747160e01b815260040160405180910390fd5b5f546106019083906001600160a01b031683610d17565b5050565b6003546001600160a01b03163314158061062857506003546001600160a01b0316155b1561064657604051630d84beff60e31b815260040160405180910390fd5b5f808061065584860186611906565b6040516370a0823160e01b815230600482015292955090935091505f906001600160a01b038516906370a0823190602401602060405180830381865afa1580156106a1573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106c5919061186f565b90505f5b8251811015610723576106f68382815181106106e7576106e7611a13565b60200260200101518684610e0c565b915082818151811061070a5761070a611a13565b60209081029190910101516040015194506001016106c9565b506040516370a0823160e01b81523060048201525f906001600160a01b038516906370a0823190602401602060405180830381865afa158015610768573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061078c919061186f565b9050878110156107be5760405163ba0e3cc360e01b815260048101829052602481018990526044015b60405180910390fd5b6107c984338a6113c1565b5050505050505050565b5f80546001600160a01b031633146107fe576040516330cd747160e01b815260040160405180910390fd5b6003546001600160a01b03161561082857604051633ef3337560e01b815260040160405180910390fd5b600254604051631ea3672560e01b81526001600160a01b03898116600483015290911690631ea3672590602401602060405180830381865afa158015610870573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108949190611a27565b6108b1576040516309a4b7ed60e11b815260040160405180910390fd5b5f876001600160a01b0316637b9e68f26040518163ffffffff1660e01b815260040160a060405180830381865afa1580156108ee573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109129190611657565b90508315806109215750600384115b80610972575080516001600160a01b0316858561093f6001826118e3565b81811061094e5761094e611a13565b90506060020160400160208101906109669190611a4d565b6001600160a01b031614155b156109905760405163c4c321d160e01b815260040160405180910390fd5b600154604051630a8e0d6f60e11b81526001600160a01b039091169063151c1ade906109c0908490600401611764565b5f604051808303815f87803b1580156109d7575f80fd5b505af11580156109e9573d5f803e3d5ffd5b505050505f6109f8898961014d565b905086811115610a055750855b805f03610a2557604051630b8a550d60e31b815260040160405180910390fd5b600380546001600160a01b0319166001600160a01b038b81169190911790915582516040516370a0823160e01b81523060048201525f9291909116906370a0823190602401602060405180830381865afa158015610a85573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610aa9919061186f565b9050896001600160a01b0316633078f50a8a5f858760200151885f01518d8d604051602001610adb9493929190611a68565b6040516020818303038152906040526040518563ffffffff1660e01b8152600401610b099493929190611b1a565b60408051808303815f875af1158015610b24573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b489190611b69565b5050600380546001600160a01b031916905582516040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610b9f573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610bc3919061186f565b9050818111610bd2575f610bdc565b610bdc82826118e3565b945085851015610c095760405163c7cdcdad60e01b815260048101869052602481018790526044016107b5565b8351610c16908c5f6113c1565b8015610c345783515f54610c3491906001600160a01b031683610d17565b896001600160a01b03168b6001600160a01b03167f1f0c6615429d1cdae0dfa233abf91d3b31cdbdd82c8081389832a61e1072f1ea8588604051610c82929190918252602082015260400190565b60405180910390a3505050509695505050505050565b6004546001600160a01b031633141580610cbb57506004546001600160a01b0316155b80610ccf57506003546001600160a01b0316155b15610ced57604051630d84beff60e31b815260040160405180910390fd5b600554610d11906001600160a01b0316335f8713610d0b5785610d17565b86610d17565b50505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063a9059cbb906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b038381831617835250505050604051610d7b9190611b8b565b5f604051808303815f865af19150503d805f8114610db4576040519150601f19603f3d011682016040523d82523d5f602084013e610db9565b606091505b5091509150811580610de75750805115801590610de7575080806020019051810190610de59190611a27565b155b15610e0557604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b5f811580610e2f5750826001600160a01b031684604001516001600160a01b0316145b15610e4d5760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610e95573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610eb9919061186f565b6040516370a0823160e01b81523060048201529091505f906001600160a01b038616906370a0823190602401602060405180830381865afa158015610f00573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f24919061186f565b90505f86604001516001600160a01b0316866001600160a01b0316109050866020015160ff165f03611060578651600480546001600160a01b039283166001600160a01b0319918216811790925560058054938a16939091169290921790915563128acb0830838881610fab5773fffd8963efd1fc6a506488495d951d5263988d25610fb2565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015611019573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061103d9190611b69565b5050600480546001600160a01b03199081169091556005805490911690556112a1565b5f876020015160ff166001036110e95787516040516378a051ad60e11b8152600481018890526001600160a01b0389811660248301529091169063f140a35a90604401602060405180830381865afa1580156110be573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906110e2919061186f565b9050611203565b876020015160ff166003036111ea575f80895f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015611139573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061115d9190611bbc565b50915091505f808561118257826001600160701b0316846001600160701b0316611197565b836001600160701b0316836001600160701b03165b90925090506111a88a6103e561189a565b6111b4836103e861189a565b6111be91906118d0565b816111cb8c6103e561189a565b6111d5919061189a565b6111df91906118b1565b945050505050611203565b60405163c4c321d160e01b815260040160405180910390fd5b61121187895f015188610d17565b87516001600160a01b031663022c0d9f8361122c578261122e565b5f5b84611239575f61123b565b835b6040516001600160e01b031960e085901b16815260048101929092526024820152306044820152608060648201525f608482015260a4015f604051808303815f87803b158015611289575f80fd5b505af115801561129b573d5f803e3d5ffd5b50505050505b6040516370a0823160e01b81523060048201525f906001600160a01b038816906370a0823190602401602060405180830381865afa1580156112e5573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190611309919061186f565b61131390846118e3565b905085811461133f5760405163ba0e3cc360e01b815260048101829052602481018790526044016107b5565b60408089015190516370a0823160e01b815230600482015285916001600160a01b0316906370a0823190602401602060405180830381865afa158015611387573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906113ab919061186f565b6113b591906118e3565b98975050505050505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063095ea7b390606401610d42565b6001600160a01b0381168114611404575f80fd5b50565b5f8060408385031215611418575f80fd5b8235611423816113f0565b91506020830135611433816113f0565b809150509250929050565b5f806040838503121561144f575f80fd5b823561145a816113f0565b946020939093013593505050565b5f8083601f840112611478575f80fd5b50813567ffffffffffffffff81111561148f575f80fd5b6020830191508360208285010111156114a6575f80fd5b9250929050565b5f805f604084860312156114bf575f80fd5b83359250602084013567ffffffffffffffff8111156114dc575f80fd5b6114e886828701611468565b9497909650939450505050565b5f805f805f8060a0878903121561150a575f80fd5b8635611515816113f0565b95506020870135611525816113f0565b945060408701359350606087013567ffffffffffffffff80821115611548575f80fd5b818901915089601f83011261155b575f80fd5b813581811115611569575f80fd5b8a602060608302850101111561157d575f80fd5b602083019550809450505050608087013590509295509295509295565b5f805f80606085870312156115ad575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156115d1575f80fd5b6115dd87828801611468565b95989497509550505050565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff81118282101715611620576116206115e9565b60405290565b604051601f8201601f1916810167ffffffffffffffff8111828210171561164f5761164f6115e9565b604052919050565b5f60a08284031215611667575f80fd5b60405160a0810181811067ffffffffffffffff8211171561168a5761168a6115e9565b6040528251611698816113f0565b815260208301516116a8816113f0565b602082015260408301516116bb816113f0565b604082015260608301516116ce816113f0565b60608201526080928301519281019290925250919050565b5f60c082840312156116f6575f80fd5b60405160c0810181811067ffffffffffffffff82111715611719576117196115e9565b8060405250825181526020830151602082015260408301516040820152606083015160608201526080830151608082015260a0830151611758816113f0565b60a08201529392505050565b81516001600160a01b039081168252602080840151821690830152604080840151821690830152606080840151909116908201526080918201519181019190915260a00190565b80516001600160801b03811681146117c1575f80fd5b919050565b5f805f606084860312156117d8575f80fd5b835192506117e8602085016117ab565b91506117f6604085016117ab565b90509250925092565b5f805f805f8060c08789031215611814575f80fd5b61181d876117ab565b955061182b602088016117ab565b9450611839604088016117ab565b9350611847606088016117ab565b9250611855608088016117ab565b915061186360a088016117ab565b90509295509295509295565b5f6020828403121561187f575f80fd5b5051919050565b634e487b7160e01b5f52601160045260245ffd5b80820281158282048414176105ba576105ba611886565b5f826118cb57634e487b7160e01b5f52601260045260245ffd5b500490565b808201808211156105ba576105ba611886565b818103818111156105ba576105ba611886565b803560ff811681146117c1575f80fd5b5f805f6060808587031215611919575f80fd5b8435611924816113f0565b9350602085810135611935816113f0565b935060408681013567ffffffffffffffff80821115611952575f80fd5b818901915089601f830112611965575f80fd5b813581811115611977576119776115e9565b611985858260051b01611626565b8181528581019250606090910283018501908b8211156119a3575f80fd5b928501925b81841015611a025786848d0312156119be575f80fd5b6119c66115fd565b84356119d1816113f0565b81526119de8588016118f6565b87820152858501356119ef816113f0565b81870152835292860192918501916119a8565b809750505050505050509250925092565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611a37575f80fd5b81518015158114611a46575f80fd5b9392505050565b5f60208284031215611a5d575f80fd5b8135611a46816113f0565b5f606080830160018060a01b03808916855260208189166020870152604060606040880152838885526080880190508994505f5b89811015611ae8578535611aaf816113f0565b8516825260ff611ac08786016118f6565b168483015282860135611ad2816113f0565b8516828401529486019490860190600101611a9c565b509b9a5050505050505050505050565b5f5b83811015611b12578181015183820152602001611afa565b50505f910152565b60018060a01b0385168152836020820152826040820152608060608201525f8251806080840152611b528160a0850160208701611af8565b601f01601f19169190910160a00195945050505050565b5f8060408385031215611b7a575f80fd5b505080516020909101519092909150565b5f8251611b9c818460208701611af8565b9190910192915050565b80516001600160701b03811681146117c1575f80fd5b5f805f60608486031215611bce575f80fd5b611bd784611ba6565b9250611be560208501611ba6565b9150604084015163ffffffff81168114611bfd575f80fd5b80915050925092509256fea2646970667358221220af916e0a77765f40f4faab1ca81e23cdf1ea0a0a49869cd66ebc544c8668b64964736f6c63430008180033"
