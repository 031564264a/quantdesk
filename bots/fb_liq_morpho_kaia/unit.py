"""fb_liq_morpho_kaia：Kaia の Morpho（0xa8beebdc…4cd2）の清算を、元手なし・同じ取引の中で担保を売って返す形で試算する paper の単位。

作り手：稼ぎ手（2026-12-22、earner-pc）。この単位は鍵を持たず送信もしない。
まねた相手（公開 RPC の受領書で確認。どれも借入を全部返し、担保をプールで売り、残りを受け取り口へ送る）：
  契約 0x0c68333ead4150f9…（送り主 0x96c212a4…）：0x2734e804a4cfbf015473c7c9b2acab389073fe34639c1d84dc42a4b16b3387d2（+328.35 USDT）、
    0xc1840bd035c9f141aa3b3585c8af5787d50eef5f42fdc9f5eaf26ffd0a5c0e7b（+277.63 USDT）
  契約 0x429b6057c76da68c7d6e6143dad7fb1dfa992ec9：0xe0f889341e338a4056854f3652467d3579460da0445f8a93e57e967c3ac6c81b（+301.79 USDT）、
    0x93104f23609df6e8eb1cc64d41d11a6252b1580b1fcbe6fc6b602247f4a558fa（+106.11 USDT）
  契約 0xd4224a8f6a1ece3654e326b7314b5fc6ff406d2f：0x5ee149822274ad24dd9af74aa60bae56c3c2d40d6ad1ad48d2682aed85223e1d（+556.07 WKAIA。利息だけで割れた）
再現（2026-12-22）：この契約のコードを清算の 1 つ前のブロックに置いた eth_call で、328.354987・106.107133・301.793426 USDT＝相手の残りと同じ額が出た。
2 種類の割れ方：
  WKAIA 担保・USDT 借入：値段で割れる。割れてから 2〜5 秒以上残っていた（1 ブロック 1 秒）。
  stKAIA 担保・WKAIA 借入：値段はほとんど動かず利息で割れる。割れる時刻を前もって計算できる（next_cross）。
健全度は、市場の前の更新からの利息を足して見る（market() の合計は更新の時の値のまま。notes/fb/2026-12-22-2345-morpho-interest.md）。
割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_morpho_kaia"
CHAIN = "kaia-mainnet"
RELAY = "http://127.0.0.1:8545/paper/kaia-mainnet"

MORPHO = "0xa8beebdca34d83c697c302a0594f3c41f3994cd2"
USDT = "0xd077a400968890eacc75cdc901f0356c943e4fdb"
WKAIA = "0x19aac5f612f524b754ca7e7c41cbfa2e981a4432"
DECIMALS = {USDT: 6, WKAIA: 18}                            # 利益（借入の通貨）を残してよい通貨。live/ai_live.py の CASH と同じ
FACTORY = "0x7431a23897eca6913d5c81666345d39f27d946a4"     # 相手が売ったプールの工場（PancakeSwap v3 型）
FEES = (100, 500, 1000, 3000, 10000)
PRICE_POOL = "0x938779a1989e7635fdac1e040631255c3555708e"  # WKAIA/USDT 0.1%（token0 = WKAIA）。相手が売ったプール。ドル換算にも使う
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
SEEDS = {
    "0xcaf8d6bc25291e082e7ac2ba7381076078f582a70076ec3a8434e7c3efcb67e5": (
        "0x01b0d1dd8302374403b5f6697bb4f5992f1c75a3",
        "0x0c01f8dcf5192d0407bfbee6d01028dce936abc4",
        "0x1301f705034a6c931a215f164872aa23d1d9e1f7",
        "0x1c9085349d59e28342b752b53e889ff4cb7f9643",
        "0x20b758419b9fd7e6547f3512cbb01d0cadd6a3b6",
        "0x220af7bcaea939b6fcf7e89746f982a39c21c4ee",
        "0x256735208ab0b2c37873fe463268472127e10ac3",
        "0x263bb1a4eb07381383deea40a54b5927bb4f9a76",
        "0x315c4333aaa7f95c414d71a3da3eac790fa7f8bc",
        "0x348104b0a583d3e1c35a555ee9dae4a18a84ae28",
        "0x37887c5b3c9c9d8cd2113aba6078f125cfa135a9",
        "0x439f30c4881f13b5ed47839940ca78a500b742ec",
        "0x454be57bcfb64857869755a28000dcb8bead7002",
        "0x4852d44098abd265ad382f93ef2122ecd59aa179",
        "0x4c9abfe68a896750f5c6cd7129cc0f803528db27",
        "0x5ed7960454cd0ab504521b5bb5ed0457610e24b0",
        "0x701130ebb065e3dc8d563e880032da7b2197335a",
        "0xa9bd0a01f397ccdebf4c562debd390a990a7fa47",
        "0xc64ff4394e11782e1040afd26cedb4b7f2ea595d",
        "0xdc4bcac8c06b55f12ec5ad32b33c307de8a4ef16",
        "0xdf17ed1328c45dd438373b51756c068a114f64df",
        "0xe2573947931057b6bda4f4e3c8d3f8af192135f5",
        "0xedd9e35725e0c290f85b58a59604e27a607f29d3",
        "0xf64035744710daca733750f2b14233b256214504",
    ),
    "0x73655e3d88eaff364d9f9bcd8353de50ce34debf5d6e6c310d275c0371681534": (
        "0x1301f705034a6c931a215f164872aa23d1d9e1f7",
        "0x263bb1a4eb07381383deea40a54b5927bb4f9a76",
        "0x2eaf26affebbba1e259b73ce0d45eb4e978016ad",
        "0x439f30c4881f13b5ed47839940ca78a500b742ec",
        "0x5b98a458f65458038e66c2c5d047b613aee0e259",
        "0x5ed7960454cd0ab504521b5bb5ed0457610e24b0",
        "0x87c6fb8bf92e5acb0329ae16a8f5750b1dc3126f",
        "0x8cd0b1e0f3cd257c135f879795a7a4573f9c74f2",
        "0xa58c29a3a0699373b56d94efadff7458cf751353",
    ),
    "0xf17088556d2679eb2754d83e23f9a12ea3022cb114a206b71288399ad69cee4c": (
        "0x43292dc62b8cd0a247962a96b94e7a2aba20fbd3",
        "0xbd23165227c813565ae7431bf73c18345e2c8910",
    ),
    "0x255e544dc637371c33040e51ead702dbefb14e5ed09b9ab2e022ce14a1be4bfb": (
        "0x1301f705034a6c931a215f164872aa23d1d9e1f7",
    ),
    "0xaec6e2834f69f9694ea9932e790c08b92c8dc08932fbb458877f7395c51b9f2c": (
        "0x4c9abfe68a896750f5c6cd7129cc0f803528db27",
    ),
    "0x74875da5e2e4c26105d9244c3572193bcc95f653049201e2aed97145e04d2b40": (
        "0x5ab04f8d75c4c6451fafc0bc9e86e78e7d75d56d",
        "0xf1050f19e529db6e4b4138499bcefdbb70804a8c",
    ),
    "0xcacc30cbb847240094e274410a1ba35a99e0e6e63a1fa97feb3e5f6403c2762b": (
        "0x1301f705034a6c931a215f164872aa23d1d9e1f7",
    ),
    "0x915b5408fb825ea3f90387254dd11cc4b451d35563a728098987840fd0b5dbfd": (
        "0x1301f705034a6c931a215f164872aa23d1d9e1f7",
    ),
    "0xcf533b23f2ebd07ccc80a61b0cc96ef2e8fed244001f465db3d03b5d4dab7bb1": (
        "0x1301f705034a6c931a215f164872aa23d1d9e1f7",
    ),
}
SEEDED_TO = 235_743_983        # ここまでの Borrow・Liquidate は全部読んである（公開 RPC、過去の全期間）。単位はここから先を読む

DRY_ADDR = "0x00000000000000000000000000000000000fb0e2"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40
E18, E36 = 10 ** 18, 10 ** 36
MIN_NET_USD = 0.05
MIN_DEBT_USD = 1.0             # これより小さい借金は見張らない（塵）
NEAR_HF = 1.003                # これ未満の借り手が居る間は、1 回の中で 1 秒ごとに読み直す
NEAR_SEC, NEAR_GAP = 24, 1.0
SIM_GAS, GAS_FALLBACK = 3_000_000, 700_000
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS = 10_000, 100, 3, 8
SCAN_EVERY_SEC, POOL_TTL = 60, 6 * 3600
MC_CHUNK = 200
SIZE_DIVS = (2, 4, 10)         # 全部では売り切れないとき、借金のこの分の 1 だけ返す形も試す
MAX_CANDIDATES = 4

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
S_RUN = sel("liquidate(" + MP + ",address,uint256,uint256," + HOP + "[],uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_PARAMS, S_MKT, S_POS = sel("idToMarketParams(bytes32)"), sel("market(bytes32)"), sel("position(bytes32,address)")
S_PRICE, S_RATE, S_TS = sel("price()"), sel("borrowRateView(" + MP + "," + MK + ")"), sel("getCurrentBlockTimestamp()")
S_POOL, S_SLOT0, S_BAL = sel("getPool(address,address,uint24)"), sel("slot0()"), sel("balanceOf(address)")
T_BORROW = "0x" + kec(b"Borrow(bytes32,address,address,address,uint256,uint256)").hex()
T_LIQ = "0x" + kec(b"Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)").hex()
REVERTS = {"0x" + sel(s).hex(): k for s, k in (("SwapShort(uint256,uint256)", "sim_revert_swap"), ("NotEnoughProfit(uint256,uint256)", "sim_negative"),
                                               ("BadRoute()", "sim_revert_swap"), ("TokenCallFailed()", "sim_revert_swap"))}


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
        time.sleep(0.2)          # 中継の接続切れは 1 回だけやり直す
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def rpc_kind(e):
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "limit" in m or "too complex" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "does not exist" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


def multicall(calls):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls[i:i + MC_CHUNK]]])
        raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, "latest"])
        out += [bytes(b) if ok and len(b) >= 32 else None for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]
    return out


def word(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big")


def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


# ---------- Morpho の計算 ----------

def with_interest(total, rate, dt):
    """前の更新から dt 秒たった今の借入の合計（Morpho の _accrueInterest・wTaylorCompounded と同じ）。"""
    if rate <= 0 or dt <= 0:
        return total
    a = rate * dt
    b = a * a // (2 * E18)
    return total + total * (a + b + b * a // (3 * E18)) // E18


def debt_of(shares, total, total_shares):
    """Morpho の toAssetsUp。"""
    return (shares * (total + 1) + total_shares + 10 ** 6 - 1) // (total_shares + 10 ** 6)


def limit_of(coll, price, lltv):
    """借りてよい上限（借入の通貨）。借金がこれを超えると清算できる。"""
    return coll * price // E36 * lltv // E18


def cross_in(p, ts, horizon=90 * 86400):
    """値段が動かないとき、あと何秒で利息だけで割れるか。割れていれば 0、horizon までに割れなければ None。"""
    def over(t):
        return debt_of(p["shares"], with_interest(p["tba"], p["rate"], ts + t - p["last"]), p["tbs"]) > p["limit"]
    if over(0):
        return 0
    if not over(horizon):
        return None
    lo, hi = 0, horizon
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if over(mid) else (mid, hi)
    return hi


def min_profit_for(profit, cost_units):
    """本番の minProfit：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    return max(1, min(profit, max(profit // 2, cost_units * 3 // 2)))


# ---------- 読む ----------

def known(state):
    if "users" not in state:
        state["users"] = {m: sorted(us) for m, us in SEEDS.items()}
    return state["users"]


def load_markets(state, now):
    """市場の中身（変わらない）を、知らない市場の分だけ読む。"""
    ps = state.setdefault("params", {})
    need = [m for m in known(state) if m not in ps]
    for m, b in zip(need, multicall([(MORPHO, S_PARAMS + bytes.fromhex(m[2:])) for m in need]) if need else []):
        if b and len(b) >= 160:
            v = decode(["address", "address", "address", "address", "uint256"], b[:160])
            ps[m] = [v[0].lower(), v[1].lower(), v[2].lower(), v[3].lower(), v[4]]
    return ps


def kaia_usd(state, now):
    c = state.get("kaia")
    if c and now - c["t"] < 60:
        return c["p"]
    b = multicall([(PRICE_POOL, S_SLOT0)])[0]
    p = (word(b) / 2 ** 96) ** 2 * 1e12 if b else 0.0
    p = p if 0.001 < p < 10 else 0.0
    if p:
        state["kaia"] = {"t": now, "p": p}
    return p


def usd(token, amount, kaia):
    return amount / 10 ** DECIMALS[token] * (kaia if token == WKAIA else 1.0)


def read(state, ps):
    """見張りの借り手を全部読む。→ (ブロックの時刻, [{key, market, user, debt, limit, hf, …}])"""
    ms = [m for m in known(state) if m in ps and ps[m][0] in DECIMALS]
    pairs = [(m, x) for m in ms for x in known(state)[m]]
    r = multicall([(MULTICALL3, S_TS)] + [(MORPHO, S_MKT + bytes.fromhex(m[2:])) for m in ms] + [(ps[m][2], S_PRICE) for m in ms]
                  + [(MORPHO, S_POS + bytes.fromhex(m[2:]) + pad(x)) for m, x in pairs])
    ts, n = word(r[0]) if r[0] else int(time.time()), len(ms)
    mk = {m: decode(["uint256"] * 6, b[:192]) for m, b in zip(ms, r[1:1 + n]) if b and len(b) >= 192}
    px = {m: word(b) for m, b in zip(ms, r[1 + n:1 + 2 * n]) if b}
    live = [m for m in mk if mk[m][2] and ps[m][3] != ZERO]
    rate = {m: word(b) for m, b in zip(live, multicall([(ps[m][3], S_RATE + encode([MP, MK], [tuple(ps[m]), tuple(mk[m])])) for m in live]) if live else []) if b}
    out = []
    for (m, x), b in zip(pairs, r[1 + 2 * n:]):
        if not b or len(b) < 96 or m not in mk or not px.get(m):
            continue
        shares, coll = word(b, 1), word(b, 2)
        if not shares or not coll:
            continue
        p = {"key": x + m, "market": m, "user": x, "mp": ps[m], "shares": shares, "coll": coll, "tba": mk[m][2], "tbs": mk[m][3], "last": mk[m][4],
             "rate": rate.get(m, 0), "limit": limit_of(coll, px[m], ps[m][4])}
        p["debt"] = debt_of(shares, with_interest(p["tba"], p["rate"], ts - p["last"]), p["tbs"])
        p["raw_debt"] = debt_of(shares, p["tba"], p["tbs"])
        p["hf"] = p["limit"] / max(p["debt"], 1)
        out.append(p)
    return ts, out


def routes(state, now, coll, loan):
    """担保 → 借入の通貨の道。工場が返すプールだけ、受け取る側の残高が多い順。直の道と、WKAIA を挟む道。"""
    memo = state.setdefault("routes", {})
    c = memo.get(coll + loan)
    if c and now - c["t"] < POOL_TTL:
        return c["r"]
    legs = [(coll, loan)] + ([(coll, WKAIA), (WKAIA, loan)] if WKAIA not in (coll, loan) else [])
    q = [(a, b, f) for a, b in legs for f in FEES]
    raw = multicall([(FACTORY, S_POOL + encode(["address", "address", "uint24"], [a, b, f])) for a, b, f in q])
    got = [("0x" + x[12:32].hex()) if x else ZERO for x in raw]
    real = [(a, b, p) for (a, b, _), p in zip(q, got) if p != ZERO]
    held = multicall([(b, S_BAL + pad(p)) for _, b, p in real]) if real else []
    bal = [word(b) if b else 0 for b in held]
    best = {leg: [p for _, p in sorted(((v, p) for (a, b, p), v in zip(real, bal) if (a, b) == leg and v), reverse=True)] for leg in legs}
    rs = [[[p, 0, loan]] for p in best[legs[0]][:3]]
    if len(legs) == 3 and best[legs[1]] and best[legs[2]]:
        rs.append([[best[legs[1]][0], 0, WKAIA], [best[legs[2]][0], 0, loan]])
    if None in raw + held:                                       # 応答が欠けた：空や途中までの一覧を 6 時間使わない。前の一覧があればそれ、無ければ読めた分を今回だけ（12-27）
        return (c or {}).get("r") or rs
    memo[coll + loan] = {"t": now, "r": rs}
    return rs


# ---------- 試算 ----------

def liq_data(p, seized, shares, route, min_profit):
    """本番で送るのと同じ calldata（live/Contract.sol の liquidate）。"""
    return S_RUN + encode([MP, "address", "uint256", "uint256", HOP + "[]", "uint256"],
                          [tuple(p["mp"]), p["user"], seized, shares, [tuple(h) for h in route], min_profit])


def dry_override():
    """仮のアドレスに本番用の契約のコードを置く。slot 0 = owner、slot 1 = Morpho。"""
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): "0x" + pad(DRY_OWNER).hex(), slot(1): "0x" + pad(MORPHO).hex()}}}


def simulate(p, seized, shares, route):
    """→ 利益（借入の通貨）。取り消しは RpcError。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(p, seized, shares, route, 1).hex(), "gas": hex(SIM_GAS)}
    return int(rpc("eth_call", [tx, "latest", dry_override()]), 16)


def evaluate(state, res, p, head, now, kaia):
    loan, coll = p["mp"][0], p["mp"][1]
    row = {"user": p["user"], "market": p["market"][:10], "hf": round(p["hf"], 6), "debt_usd": round(usd(loan, p["debt"], kaia), 2), "by_interest": int(p["raw_debt"] <= p["limit"])}
    res["candidates"].append(row)
    res["opportunities"] += 1
    rs = routes(state, now, coll, loan)
    if not rs:
        row["result"] = "no_route"
        return fail(res, "no_route")
    best, kinds = None, {}
    # 借金を全部返す形が基本（担保が足りなければ担保を全部取る）。売り切れないときだけ小さく分ける
    for sizes in ([(0, p["shares"]), (p["coll"], 0)], [(0, p["shares"] // d) for d in SIZE_DIVS]):
        for seized, shares in sizes:
            for r in rs:
                if not seized and not shares:
                    continue
                try:
                    profit = simulate(p, seized, shares, r)
                except RpcError as e:
                    if not (e.data or "revert" in str(e).lower()):
                        raise
                    k = REVERTS.get(e.data[:10], "sim_revert_protocol")
                    kinds[k] = kinds.get(k, 0) + 1
                    continue
                if best is None or profit > best[0]:
                    best = (profit, seized, shares, r)
        if best:
            break
    if not best:
        k = max(kinds, key=kinds.get) if kinds else "sim_revert_protocol"
        row["result"] = k
        return fail(res, k)
    profit, seized, shares, r = best
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(p, seized, shares, r, 1).hex()}
    try:
        gas = int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16)
    except Exception:  # noqa: BLE001
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    gp = int(rpc("eth_gasPrice", []), 16)
    if not gp:                                                   # ガス単価が分からないのに費用 0 の黒字にしない（12-27）
        return fail(res, "price_unreliable")
    cost = gas * gp / E18 * kaia
    net = usd(loan, profit, kaia) - cost
    row.update({"result": "sim_ok", "profit": profit, "in": loan[:8], "gas": gas, "gas_usd": round(cost, 5), "net_usd": round(net, 5), "part": round(shares / p["shares"], 3) if shares else 0})
    if net < MIN_NET_USD:
        return fail(res, "sim_negative" if net <= 0 else "dust_skipped")
    res["sim_positive_now"] += 1
    units = int(cost / usd(loan, 10 ** DECIMALS[loan], kaia) * 10 ** DECIMALS[loan])
    res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Kaia の Morpho の清算 {p['user'][:10]} 純益 {net:.3f} ドル",
                                          "data": "0x" + liq_data(p, seized, shares, r, min_profit_for(profit, units)).hex()})
    eps = state.setdefault("episodes", {})
    if p["key"] not in eps:                                 # 同じ機会は 1 回だけ数える
        eps[p["key"]] = {"block": head, "net_usd": round(net, 5)}
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 6)


# ---------- 他人の清算と新しい借り手 ----------

def scan(state, head, res):
    """新しい側の Borrow・Liquidate を読む。→ 他人の清算 [(ブロック, 取引, 清算者, 借り手 + 市場)]"""
    users, tip, liqs = known(state), head - LOG_LAG, []
    state.setdefault("fwd", SEEDED_TO)
    for _ in range(FWD_CHUNKS):
        chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
        frm, to = state["fwd"], min(state["fwd"] + chunk - 1, tip)
        if frm > to:
            break
        try:
            logs = rpc("eth_getLogs", [{"address": MORPHO, "fromBlock": hex(frm), "toBlock": hex(to), "topics": [[T_BORROW, T_LIQ]]}]) or []
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs:" + str(e)[:110])
            state["chunk"] = max(MIN_CHUNK, chunk // 4)
            break
        state["chunk"] = min(LOG_CHUNK, chunk * 2)
        for lg in logs:
            t, m = lg["topics"], lg["topics"][1].lower()
            who = "0x" + (t[2] if t[0] == T_BORROW else t[3])[-40:].lower()
            if who not in users.setdefault(m, []):
                users[m].append(who)
            if t[0] == T_LIQ:
                liqs.append((int(lg["blockNumber"], 16), lg["transactionHash"], "0x" + t[2][-40:].lower(), who + m))
        state["fwd"] = to + 1
    return liqs


def judge(state, liqs, res):
    """先に依頼を出せる試算をしていた → won、見張っていたのに出せていなかった → lost、見張りの外 → unknown。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    eps = state.setdefault("episodes", {})
    for b, tx, by, key in liqs:
        e = eps.get(key)
        if e and e["block"] < b:
            r = "won_race"
        elif key in state.get("watched", []) and b > state.get("first_block", b):
            r = "lost_race"
            fail(res, "race_lost")
        else:
            r = "unknown"
        cum[r] += 1
        eps.pop(key, None)
        state["takes"] = (state.get("takes") or [])[-14:] + [{"block": b, "tx": tx, "by": by, "user": key[:42], "race": r, "ours": e}]


def _step(state, res):
    now = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    res.update({"head": head, "sim_positive_now": 0, "candidates": []})
    state.setdefault("first_block", head)
    if now - state.get("scan_t", 0) >= SCAN_EVERY_SEC:
        state["scan_t"] = now
        judge(state, scan(state, head, res), res)
    ps = load_markets(state, now)
    kaia = kaia_usd(state, now)
    if not kaia:
        return fail(res, "price_unreliable")
    looks, stuck = 0, list(state.get("stuck") or [])            # 試して利益が出なかった人（古く試した順）
    while True:
        ts, rows = read(state, ps)
        looks += 1
        rows = [p for p in rows if usd(p["mp"][0], p["debt"], kaia) >= MIN_DEBT_USD]
        bad = sorted((p for p in rows if p["debt"] > p["limit"]), key=lambda p: -usd(p["mp"][0], p["debt"], kaia))
        near = min((p["hf"] for p in rows if p["debt"] <= p["limit"]), default=9.0)
        # 割れる寸前の人が居る間は、次の回を待たずに 1 秒ごとに読み直す。前の回に試して売れなかった人（焦げ付きなど）が残っていても、見張りは続ける（12-27）
        if any(p["key"] not in stuck for p in bad) or near >= NEAR_HF or time.time() - now > NEAR_SEC:
            break
        time.sleep(NEAR_GAP)
    if looks > 1:
        head = res["head"] = int(rpc("eth_blockNumber", []), 16)
    state["watched"] = [p["key"] for p in rows]
    # 新しく割れた人が先、次に前に試したのが古い人（借金の多い 4 人が売れないままだと、5 人目からは一度も試されなかった、12-27）
    turn = {k: i for i, k in enumerate(stuck)}
    picks = sorted(bad, key=lambda p: turn.get(p["key"], -1))[:MAX_CANDIDATES]
    state["stuck"] = [k for k in stuck if k in {p["key"] for p in bad} - {p["key"] for p in picks}]
    for p in picks:
        n = res["sim_positive_now"]
        try:
            evaluate(state, res, p, head, now, kaia)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:110])
        if (res["candidates"] or [{}])[-1].get("result") and res["sim_positive_now"] == n:      # 通信の失敗は、試したことにしない
            state["stuck"].append(p["key"])
    if not bad:
        fail(res, "no_opportunity")
    eps, keys = state.setdefault("episodes", {}), {p["key"] for p in bad}
    for k in list(eps):
        if k in keys:
            eps[k].pop("gone_block", None)
        elif "gone_block" not in eps[k]:
            eps[k]["gone_block"] = head                     # 健全に戻った・取られた（取られた分は次のログ読みで数える）
        elif head - eps[k]["gone_block"] > 5000:
            del eps[k]
    close = sorted(rows, key=lambda p: p["hf"])[:5]
    res.update({"watching": len(rows), "liquidatable": len(bad), "looks": looks, "kaia_usd": round(kaia, 6), "race_cum": state.get("race_cum"),
                "last_takes": (state.get("takes") or [])[-5:], "episodes": dict(list(eps.items())[-5:]), "n_known": sum(len(x) for x in known(state).values()),
                "nearest": [{"user": p["user"], "market": p["market"][:10], "hf": round(p["hf"], 5), "debt_usd": round(usd(p["mp"][0], p["debt"], kaia), 2),
                             "next_cross_sec": cross_in(p, ts)} for p in close],
                "scan": {"fwd": state.get("fwd"), "chunk": state.get("chunk")}, "sec": round(time.time() - now, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# live/Contract.sol の実行後のコード（solc 0.8.24・optimizer 200。テストがソースと一致することを確かめる）
RUNTIME = "0x608060405234801561000f575f80fd5b506004361061007a575f3560e01c8063b8dde51b11610058578063b8dde51b146100d5578063cf7ea196146100f6578063d8fbc83314610109578063fa461e331461007e575f80fd5b806323a69e751461007e5780637a4e4ecf146100935780638da5cb5b146100a6575b5f80fd5b61009161008c366004610f22565b61011c565b005b6100916100a1366004610f88565b61019c565b5f546100b8906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100e86100e3366004610fb2565b6101e1565b6040519081526020016100cc565b610091610104366004611069565b610592565b6001546100b8906001600160a01b031681565b6003546001600160a01b03163314158061013f57506003546001600160a01b0316155b8061014d5750600254600114155b1561016b57604051630d84beff60e31b815260040160405180910390fd5b5f808513610179578361017b565b845b600454909150610195906001600160a01b03163383610762565b5050505050565b5f546001600160a01b031633146101c6576040516330cd747160e01b815260040160405180910390fd5b5f546101dd9083906001600160a01b031683610762565b5050565b5f80546001600160a01b0316331461020c576040516330cd747160e01b815260040160405180910390fd5b6002541561022d57604051633ef3337560e01b815260040160405180910390fd5b600383111561024f5760405163c4c321d160e01b815260040160405180910390fd5b82156102af5761026260208901896110b1565b6001600160a01b031684846102786001826110e7565b81811061028757610287611100565b905060600201604001602081019061029f91906110b1565b6001600160a01b031614156102e1565b6102bc60208901896110b1565b6001600160a01b03166102d560408a0160208b016110b1565b6001600160a01b031614155b156102ff5760405163c4c321d160e01b815260040160405180910390fd5b60016002555f61031260208a018a6110b1565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610356573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061037a9190611114565b6001549091506001600160a01b031663d8eabcb88a8a8a8a6103a260408501602086016110b1565b8b8b6040516020016103b693929190611140565b6040516020818303038152906040526040518663ffffffff1660e01b81526004016103e5959493929190611211565b60408051808303815f875af1158015610400573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061042491906112b4565b505f905061043560208b018b6110b1565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610479573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061049d9190611114565b90508181116104ac575f6104b6565b6104b682826110e7565b9250838310156104e85760405163c7cdcdad60e01b815260048101849052602481018590526044015b60405180910390fd5b5f60025580156105135761051361050260208c018c6110b1565b5f546001600160a01b031683610762565b6001600160a01b0389167fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b361054b60208d018d6110b1565b61055b60408e0160208f016110b1565b604080516001600160a01b039384168152929091166020830152810186905260600160405180910390a25050979650505050505050565b6001546001600160a01b0316331415806105af5750600254600114155b156105cd57604051630d84beff60e31b815260040160405180910390fd5b5f806105db83850185611344565b6040516370a0823160e01b815230600482015291935091505f906001600160a01b038416906370a0823190602401602060405180830381865afa158015610624573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106489190611114565b9050825f5b83518110156106aa5761067a84828151811061066b5761066b611100565b60200260200101518685610847565b925083818151811061068e5761068e611100565b602090810291909101015160400151945084915060010161064d565b506040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa1580156106ef573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107139190611114565b9050878110156107405760405163ba0e3cc360e01b815260048101829052602481018990526044016104df565b6001546107589083906001600160a01b03168a610d2a565b5050505050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f928392908716916107bd919061143f565b5f604051808303815f865af19150503d805f81146107f6576040519150601f19603f3d011682016040523d82523d5f602084013e6107fb565b606091505b50915091508115806108295750805115801590610829575080806020019051810190610827919061145a565b155b1561019557604051631fa04fcd60e11b815260040160405180910390fd5b5f81158061086a5750826001600160a01b031684604001516001600160a01b0316145b156108885760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156108d0573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108f49190611114565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03610a30578551600380546001600160a01b039283166001600160a01b0319918216811790925560048054938916939091169290921790915563128acb083083878161097b5773fffd8963efd1fc6a506488495d951d5263988d25610982565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af11580156109e9573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a0d91906112b4565b5050600380546001600160a01b0319908116909155600480549091169055610caa565b856020015160ff16600103610ab95785516040516378a051ad60e11b8152600481018690526001600160a01b0387811660248301529091169063f140a35a906044015b602060405180830381865afa158015610a8e573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ab29190611114565b9250610c12565b856020015160ff16600203610b00578551604051630ea099c160e01b8152600481018690526001600160a01b03878116602483015290911690630ea099c190604401610a73565b856020015160ff16600303610bf9575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610b50573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b74919061148f565b50915091505f8084610b9957826001600160701b0316846001600160701b0316610bae565b836001600160701b0316836001600160701b03165b90925090505f610bc0896103e56114db565b905080610bcf846103e86114db565b610bd991906114f2565b610be383836114db565b610bed9190611505565b97505050505050610c12565b60405163c4c321d160e01b815260040160405180910390fd5b610c2085875f015186610762565b5f8082610c2e57845f610c31565b5f855b895160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015610c91575f80fd5b505af1158015610ca3573d5f803e3d5ffd5b5050505050505b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015610cf2573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d169190611114565b610d2091906110e7565b9695505050505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610d839161143f565b5f604051808303815f865af19150503d805f8114610dbc576040519150601f19603f3d011682016040523d82523d5f602084013e610dc1565b606091505b5091509150811580610def5750805115801590610def575080806020019051810190610ded919061145a565b155b15610e0d57604051631fa04fcd60e11b815260040160405180910390fd5b825f03610e1b575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610e72919061143f565b5f604051808303815f865af19150503d805f8114610eab576040519150601f19603f3d011682016040523d82523d5f602084013e610eb0565b606091505b5090925090508115806108295750805115801590610829575080806020019051810190610827919061145a565b5f8083601f840112610eed575f80fd5b50813567ffffffffffffffff811115610f04575f80fd5b602083019150836020828501011115610f1b575f80fd5b9250929050565b5f805f8060608587031215610f35575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115610f59575f80fd5b610f6587828801610edd565b95989497509550505050565b6001600160a01b0381168114610f85575f80fd5b50565b5f8060408385031215610f99575f80fd5b8235610fa481610f71565b946020939093013593505050565b5f805f805f805f878903610140811215610fca575f80fd5b60a0811215610fd7575f80fd5b5087965060a0880135610fe981610f71565b955060c0880135945060e0880135935061010088013567ffffffffffffffff80821115611014575f80fd5b818a0191508a601f830112611027575f80fd5b813581811115611035575f80fd5b8b6020606083028501011115611049575f80fd5b602083019550809450505050610120880135905092959891949750929550565b5f805f6040848603121561107b575f80fd5b83359250602084013567ffffffffffffffff811115611098575f80fd5b6110a486828701610edd565b9497909650939450505050565b5f602082840312156110c1575f80fd5b81356110cc81610f71565b9392505050565b634e487b7160e01b5f52601160045260245ffd5b818103818111156110fa576110fa6110d3565b92915050565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611124575f80fd5b5051919050565b803560ff8116811461113b575f80fd5b919050565b6001600160a01b038481168252604060208084018290528382018590525f9260609182860188865b898110156111b457813561117b81610f71565b8516835260ff61118c83860161112b565b16848401528682013561119e81610f71565b8516838801529185019190850190600101611168565b50909a9950505050505050505050565b5f5b838110156111de5781810151838201526020016111c6565b50505f910152565b5f81518084526111fd8160208601602086016111c4565b601f01601f19169290920160200192915050565b5f610120873561122081610f71565b6001600160a01b03908116845260208901359061123c82610f71565b908116602085015260408901359061125382610f71565b908116604085015260608901359061126a82610f71565b166060840152608088810135908401526001600160a01b03871660a08401528560c08401528460e0840152806101008401526112a8818401856111e6565b98975050505050505050565b5f80604083850312156112c5575f80fd5b505080516020909101519092909150565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff8111828210171561130d5761130d6112d6565b60405290565b604051601f8201601f1916810167ffffffffffffffff8111828210171561133c5761133c6112d6565b604052919050565b5f806040808486031215611356575f80fd5b833561136181610f71565b925060208481013567ffffffffffffffff8082111561137e575f80fd5b818701915087601f830112611391575f80fd5b8135818111156113a3576113a36112d6565b6113b1848260051b01611313565b8181528481019250606091820284018501918a8311156113cf575f80fd5b938501935b8285101561142e5780858c0312156113ea575f80fd5b6113f26112ea565b85356113fd81610f71565b815261140a86880161112b565b878201528786013561141b81610f71565b81890152845293840193928501926113d4565b508096505050505050509250929050565b5f82516114508184602087016111c4565b9190910192915050565b5f6020828403121561146a575f80fd5b815180151581146110cc575f80fd5b80516001600160701b038116811461113b575f80fd5b5f805f606084860312156114a1575f80fd5b6114aa84611479565b92506114b860208501611479565b9150604084015163ffffffff811681146114d0575f80fd5b809150509250925092565b80820281158282048414176110fa576110fa6110d3565b808201808211156110fa576110fa6110d3565b5f8261151f57634e487b7160e01b5f52601260045260245ffd5b50049056fea2646970667358221220129fc189b67de9988026fa6ff2bce1e2e38f1834d3cdb578970c0dd4321ef08564736f6c63430008180033"
