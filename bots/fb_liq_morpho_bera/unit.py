"""fb_liq_morpho_bera：Berachain の Morpho（0x24147243…17d0）の清算を、元手なし・同じ取引の中で担保を売って返す形で試算する paper の単位。

作り手：稼ぎ手（2026-12-23、earner-pc）。この単位は鍵を持たず送信もしない。bots/fb_liq_morpho_op を写した。
まねた相手（どれも WBTC の担保を受け取り、同じ取引の中で売って HONEY で返す。公開 RPC の受領書で確認）：
  0x110219e1b4ff5b42aae19aa32f1740720ca333837848ccfb5c69e0081be4a064（清算者 0x2caf2403…、返済 2,607.57、残り +70.05 HONEY。3 本の道に分けて売った）
  0x44803e438ec838429d79a47f44588f02b85f1eb79c1376ce3e8b4de0cb0a4389（清算者 0xe9c252cf…、返済 1,616.16、残り +9.59 HONEY）
  0x7d6832132c31f607a1554c6f0755490de50949eb62d072b1a318c9ad05c25fca（清算者 0x32892919…、返済 1,687.82、残り +1.99 HONEY）
速さを競わない見込みの理由：12-05 は同じ 2 人の借り手が、約 125 ブロック（約 4 分）にわたり 50 回近くに分けて清算された。売り場が浅く、一度に全部は売れないため。
  再現の数字は notes/fb/2026-12-23-0150-fb_liq_morpho_bera.md。
HONEY（0xfcbd14dc…）の symbol() は 2026-12-23 に "BUSD" と返る（18 桁）。中身は同じ住所。
借り手は Morpho のログの Borrow から集める（API は使わない）。持ち高・市場・値段・利率はチェーンで読み、健全度は前の更新からの利息を足して見る。
割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_morpho_bera"
CHAIN = "berachain"
RELAY = "http://127.0.0.1:8545/paper/berachain"

MORPHO = "0x24147243f9c08d835c218cda1e135f8dfd0517d0"
HONEY = "0xfcbd14dc51f0a4d49d5e53c2e0950e0bc26d0dce"       # ドル建て・18 桁
USDCE = "0x549943e04f40284185054145c6e4e9568c1d3241"
USDT0 = "0x779ded0c9e1022225f8e0630b35a9b54be713736"
WETH = "0x2f6f07cdcf3588944bf4c42ac74ff24bf56e7590"
WBERA = "0x6969696969696969696969696969696969696969"
DECIMALS = {HONEY: 18, USDCE: 6, WBERA: 18}                # 扱う借入の通貨
# 利益を残す通貨。HONEY は live/ai_live.py の CASH（換金できるお金）に無いので、同じ取引の最後に USDC.e へ替える（Kodiak v3 の 0.01% のプール）
EXIT = {HONEY: ["0xb16ffd445d3c785476f87017b79423ec9057406b", 0, USDCE]}
NO_EXIT = ["0x" + "0" * 40, 0, "0x" + "0" * 40]
SEED = {"0x950962c1cf2591f15806e938bfde9b5f9fbbfcc5fb640030952c08b536f1f167":      # 証拠の市場（WBTC 担保・HONEY 借入、86%）と、12-05 に清算された人
        ["0xe80859feb98a1c6b8e1cd20960c347ed1e514816", "0xb885b96425dc8440e0bd17cbf62a446eeb0b9dbc"],
        "0x147b032db82d765b9d971eac37c8176260dde0fe91f6a542f20cdd9ede1054df": ["0x96695defbf363b65456e7c30d8fa1cbd742a3352"]}
FACTORIES = {"0xd84cbf0b02636e7f53db9e5e45a616e05d710990": ("uint24", (100, 500, 3000, 10000))}      # Kodiak v3（証拠のプールの factory()）。uniswapV3SwapCallback で払いを求める
MIDS = (WETH, USDCE, USDT0, WBERA)
PRICE_POOL = "0x1127f801cb3ab7bdf8923272949aa7dba94b5805"  # WBERA/HONEY 0.3%（token0 = WBERA、どちらも 18 桁）。ガス代の通貨 BERA のドル換算
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
WATCH_HF = 1.10

DRY_ADDR = "0x00000000000000000000000000000000000fb0f4"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0f3"   # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40
E18, E36 = 10 ** 18, 10 ** 36
MIN_NET_USD = 0.05
MIN_DEBT_USD = 10.0            # これより小さい借金は見張らない（塵）
NEAR_HF = 1.02                 # これ未満の借り手が居る間は、1 回の中で 1 秒おきに読み直す（1 ブロック 2 秒）
NEAR_SEC, NEAR_GAP = 24, 1.0
SIM_GAS, GAS_FALLBACK = 5_000_000, 900_000
NEAR_DEBT_USD = 50.0           # 寸前の見張り直しは、借入がドル建てで、この額以上の借り手だけ（wstETH/WETH のような組は値段がほとんど動かない）
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS = 10_000, 100, 40, 8
SCAN_EVERY_SEC, POOL_TTL = 60, 6 * 3600
BACK_BLOCKS, BACK_CHUNKS = 16_000_000, 4   # 借り手を探しに昔のログも読む（1 ブロック 2 秒で約 1 年、1 回に 4 つずつ）
FULL_EVERY_SEC = 600           # ログで見つけた借り手の全員を読み直す間隔
MC_CHUNK = 200
COARSE = (1, 4, 16, 64, 256, 1024)   # まず全部の道を、借金の 1/これ の大きさで試す
FINE = 3                       # 次に良かった道を、いちばん良い大きさの 1/8〜8 倍まで 2 倍きざみで試す
LAST = ((5, 4), (3, 2), (7, 4), (5, 8), (3, 4), (7, 8))   # 最後に、いちばん良い大きさのこの倍率も試す
ONE = 65_536                    # 割合の単位（1 = 全部）
BATCH, BATCH_GAS = 8, 20_000_000   # 1 回の eth_call で試す数（contracts/Prober.sol。1 つ 220 万ガスまで）
MAX_DIRECT, MAX_MID_LEG, TOP_ROUTES = 3, 1, 4
REISSUE_BLOCKS, REISSUE_UP = 30, 1.2   # 同じ持ち高のままなら、30 ブロック（約 60 秒）か利益が 2 割増えるまで依頼を出し直さない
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
S_RUN = sel("liquidate(" + MP + ",address,uint256,uint256," + HOP + "[]," + HOP + ",uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_PARAMS, S_MKT, S_POS = sel("idToMarketParams(bytes32)"), sel("market(bytes32)"), sel("position(bytes32,address)")
S_PRICE, S_RATE, S_TS = sel("price()"), sel("borrowRateView(" + MP + "," + MK + ")"), sel("getCurrentBlockTimestamp()")
S_SLOT0, S_BAL = sel("slot0()"), sel("balanceOf(address)")
S_MANY = sel("many(address,bytes[])")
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

def known(state, every=True):
    """見張る借り手 {市場: [借り手]}。証拠の市場の人と、ログの Borrow で見つけた人。
    ログの人は多いので、ふだんは前に健全度 WATCH_HF 以下だった人だけ、FULL_EVERY_SEC ごとに全員を読む。"""
    out = {}
    more = state.setdefault("seen", {m: list(us) for m, us in SEED.items()}) if every else state.get("hot", {})
    for m, us in more.items():
        out.setdefault(m, set()).update(us)
    return {m: sorted(us) for m, us in out.items()}


def load_markets(state, now):
    """市場の中身（変わらない）を、知らない市場の分だけ読む。"""
    ps = state.setdefault("params", {})
    need = [m for m in known(state) if m not in ps]
    for m, b in zip(need, multicall([(MORPHO, S_PARAMS + bytes.fromhex(m[2:])) for m in need]) if need else []):
        if b and len(b) >= 160:
            v = decode(["address", "address", "address", "address", "uint256"], b[:160])
            ps[m] = [v[0].lower(), v[1].lower(), v[2].lower(), v[3].lower(), v[4]]
    return ps


def gas_usd(state, now):
    """BERA のドル値段（プールの値段。1 HONEY = 1 ドルとみなす）。おかしければ 0。"""
    c = state.get("eth")
    if c and now - c["t"] < 60:
        return c["p"]
    b = multicall([(PRICE_POOL, S_SLOT0)])[0]
    p = (word(b) / 2 ** 96) ** 2 if b and word(b) else 0.0
    p = p if 0.001 < p < 1000 else 0.0
    if p:
        state["eth"] = {"t": now, "p": p}
    return p


def usd(token, amount, eth):
    return amount / 10 ** DECIMALS[token] * (eth if token == WBERA else 1.0)


def read(state, ps, every=True):
    """見張りの借り手を読む。→ (ブロックの時刻, [{key, market, user, debt, limit, hf, …}])"""
    users = known(state, every)
    ms = [m for m in users if m in ps and ps[m][0] in DECIMALS]
    pairs = [(m, x) for m in ms for x in users[m]]
    r = multicall([(MULTICALL3, S_TS)] + [(MORPHO, S_MKT + bytes.fromhex(m[2:])) for m in ms] + [(ps[m][2], S_PRICE) for m in ms]
                  + [(MORPHO, S_POS + bytes.fromhex(m[2:]) + pad(x)) for m, x in pairs])
    ts, n = word(r[0]) if r[0] else int(time.time()), len(ms)
    mk = {m: decode(["uint256"] * 6, b[:192]) for m, b in zip(ms, r[1:1 + n]) if b and len(b) >= 192}
    px = {m: word(b) for m, b in zip(ms, r[1 + n:1 + 2 * n]) if b}
    live = [m for m in mk if mk[m][2] and ps[m][3] != ZERO]
    rate = {m: word(b) for m, b in zip(live, multicall([(ps[m][3], S_RATE + encode([MP, MK], [tuple(ps[m]), tuple(mk[m])])) for m in live]) if live else []) if b}
    out, lost = [], set()
    for (m, x), b in zip(pairs, r[1 + 2 * n:]):
        if not b or len(b) < 96 or m not in mk or not px.get(m):
            lost.add((m, x))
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
    if every:
        hot = {}
        for m, us in state.get("hot", {}).items():                # 読めなかった人は健全とみなさず、前の一覧に居たなら残す（最大 10 分見落としていた、12-27）
            for x in us:
                if (m, x) in lost:
                    hot.setdefault(m, []).append(x)
        for p in out:
            if p["hf"] < WATCH_HF:
                hot.setdefault(p["market"], []).append(p["user"])
        state["hot"] = hot
    return ts, out


def pool_call(factory, kind, a, b, x):
    return factory, sel(f"getPool(address,address,{kind})") + encode(["address", "address", kind], [a, b, x])


def routes(state, now, coll, loan):
    """担保 → 借入の通貨の道。工場が返すプールだけ、受け取る側の残高が多い順。直の道と、間に 1 つか 2 つの通貨を挟む道（相手は WBTC → WETH → USDC.e → HONEY）。"""
    memo = state.setdefault("routes", {})
    c = memo.get(coll + loan)
    if c and now - c["t"] < POOL_TTL:
        return c["r"]
    mids = [m for m in MIDS if m not in (coll, loan)]
    legs = [(coll, loan)] + [(coll, m) for m in mids] + [(m, loan) for m in mids] + [(m, x) for m in mids for x in mids if m != x]
    q = [(a, b, x, kind, v) for a, b in legs for x, (kind, vs) in FACTORIES.items() for v in vs]
    raw = multicall([pool_call(x, kind, a, b, v) for a, b, x, kind, v in q])
    got = [("0x" + x[12:32].hex()) if x else ZERO for x in raw]
    real = [(a, b, p) for (a, b, *_), p in zip(q, got) if p != ZERO]
    held = multicall([(b, S_BAL + pad(p)) for _, b, p in real]) if real else []
    bal = [word(b) if b else 0 for b in held]
    best = {leg: [p for _, p in sorted(((v, p) for (a, b, p), v in zip(real, bal) if (a, b) == leg and v), reverse=True)] for leg in legs}
    rs = [[[p, 0, loan]] for p in best[legs[0]][:MAX_DIRECT]]
    for m in mids:
        rs += [[[p, 0, m], [x, 0, loan]] for p in best[(coll, m)][:MAX_MID_LEG] for x in best[(m, loan)][:MAX_MID_LEG]]
        rs += [[[p, 0, m], [y, 0, x], [z, 0, loan]] for x in mids if x != m for p in best[(coll, m)][:1] for y in best[(m, x)][:1] for z in best[(x, loan)][:1]]
    if None in raw + held:                                       # 応答が欠けた：空や途中までの一覧を 6 時間使わない。前の一覧があればそれ、無ければ読めた分を今回だけ（12-27）
        return (c or {}).get("r") or rs
    if rs:
        memo[coll + loan] = {"t": now, "r": rs}
    return rs


# ---------- 試算 ----------

def liq_data(p, seized, shares, route, min_profit):
    """本番で送るのと同じ calldata（live/Contract.sol の liquidate）。"""
    return S_RUN + encode([MP, "address", "uint256", "uint256", HOP + "[]", HOP, "uint256"],
                          [tuple(p["mp"]), p["user"], seized, shares, [tuple(h) for h in route], tuple(EXIT.get(p["mp"][0], NO_EXIT)), min_profit])


def dry_override():
    """仮のアドレスに本番用の契約のコードを置く。slot 0 = owner、slot 1 = Morpho。"""
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): "0x" + pad(DRY_OWNER).hex(), slot(1): "0x" + pad(MORPHO).hex()}}}


def simulate(p, seized, shares, route):
    """→ 利益（EXIT があれば、その通貨で数える）。取り消しは RpcError。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(p, seized, shares, route, 1).hex(), "gas": hex(SIM_GAS)}
    return int(rpc("eth_call", [tx, "latest", dry_override()]), 16)


def sizes_of(p, f):
    """借金の f/ONE を返す形（Morpho は持分か担保のどちらかで数える）。担保が足りない人は担保の側で数える。全部のときは両方を試す。"""
    lltv = p["mp"][4]
    lif = min(1.15, 1 / (1 - 0.3 * (1 - lltv / E18)))
    by_debt, by_coll = (0, p["shares"] * f // ONE), (p["coll"] * f // ONE, 0)
    short = p["limit"] * E18 / lltv < p["debt"] * lif            # 担保の値打ち < 借金と割引
    if f == ONE:
        return [by_debt, by_coll]
    return [by_coll if short else by_debt]


def probe(p, asks, kinds):
    """asks [(担保の量, 持分, 道)] を同じ状態からそれぞれ試す。→ [利益 か None]"""
    out, over = [], dry_override()
    over[DRY_OWNER] = {"code": PROBER}
    for i in range(0, len(asks), BATCH):
        cs = [liq_data(p, s, sh, r, 1) for s, sh, r in asks[i:i + BATCH]]
        data = S_MANY + encode(["address", "bytes[]"], [DRY_ADDR, cs])
        raw = rpc("eth_call", [{"from": DRY_OWNER, "to": DRY_OWNER, "data": "0x" + data.hex(), "gas": hex(BATCH_GAS)}, "latest", over])
        for ok, v in zip(*decode(["uint256[]", "uint256[]"], bytes.fromhex(raw[2:]))):
            if ok:
                out.append(v)
                continue
            k = REVERTS.get("0x" + (v >> 224).to_bytes(4, "big").hex(), "sim_revert_protocol")
            kinds[k] = kinds.get(k, 0) + 1
            out.append(None)
    return out


def best_size(p, rs, kinds, spare=None):
    """道と大きさを選ぶ。売り場が浅いと全部は売れないので、利益がいちばん大きい割合を探す。→ (利益, 担保の量, 持分, 道, 割合) か None。
    spare には、選んだ案だけが落ちたときに試す案（別の道のいちばんと、同じ道の半分以下の大きさ）を足す。"""
    memo = {}

    def look(pairs):
        """pairs [(道の番号, 割合)] のうち、まだ試していないものを試す。"""
        todo = [(i, f, s, sh) for i, f in dict.fromkeys(pairs) if (i, f) not in memo for s, sh in sizes_of(p, f) if s or sh]
        for (i, f, s, sh), v in zip(todo, probe(p, [(s, sh, rs[i]) for i, _, s, sh in todo], kinds)):
            if (i, f) not in memo or (v is not None and v > (memo[(i, f)] or (-1,))[0]):
                memo[(i, f)] = None if v is None else (v, s, sh, rs[i], f / ONE)
        return sorted((k for k, v in memo.items() if v), key=lambda k: -memo[k][0])

    good = look([(i, ONE // d) for d in COARSE for i in range(len(rs))])
    if not good:
        return None
    tops = {}
    for i, f in good:                                            # 道ごとのいちばん良い大きさ（良い順）
        tops.setdefault(i, f)
    good = look([(i, f * 2 ** (h + FINE) // 2 ** FINE) for i, f in list(tops.items())[:TOP_ROUTES] for h in range(-FINE, FINE + 1) if f * 2 ** (h + FINE) // 2 ** FINE <= ONE])
    i, f = good[0]
    good = look([(i, f * a // b) for a, b in LAST if f * a // b < ONE])
    if spare is not None:
        i, f = good[0]
        spare += [memo[k] for k in (next((k for k in good if k[0] != i), None), next((k for k in good if k[0] == i and k[1] * 2 <= f), None)) if k]
    return memo[good[0]]


def ask(state, p, profit, head):
    """依頼を出してよいか。同じ持ち高のままなら、しばらく（または利益が増えるまで）出し直さない。"""
    asked = state.setdefault("asked", {})
    for k in [k for k, v in asked.items() if head - v["block"] > 5000]:
        del asked[k]
    a = asked.get(p["key"])
    if a and a["shares"] == p["shares"] and head - a["block"] < REISSUE_BLOCKS and profit < a["profit"] * REISSUE_UP:
        return 0
    asked[p["key"]] = {"shares": p["shares"], "block": head, "profit": profit}
    return 1


def evaluate(state, res, p, head, now, eth):
    loan, coll = p["mp"][0], p["mp"][1]
    row = {"user": p["user"], "market": p["market"][:10], "hf": round(p["hf"], 6), "debt_usd": round(usd(loan, p["debt"], eth), 2), "by_interest": int(p["raw_debt"] <= p["limit"])}
    res["candidates"].append(row)
    res["opportunities"] += 1
    rs = routes(state, now, coll, loan)
    if not rs:
        row["result"] = "no_route"
        return fail(res, "no_route")
    kinds, spare = {}, []
    best = best_size(p, rs, kinds, spare)
    if not best:
        # 大きすぎる形は Morpho の計算で落ちる。1 つでも売値の不足で落ちていれば、理由は売り場
        k = next((x for x in ("sim_negative", "sim_revert_swap") if x in kinds), "sim_revert_protocol")
        row["result"] = k
        return fail(res, k)
    for _, seized, shares, r, part in [best] + spare:            # 選んだ 1 つを、本番と同じ取引の形でもう一度。取り消しなら次の案（通信の失敗はそのまま外へ、12-27）
        try:
            profit = simulate(p, seized, shares, r)
            break
        except RpcError as e:
            if not (e.data or "revert" in str(e).lower()):
                raise
            k = REVERTS.get(e.data[:10], "sim_revert_protocol")
    else:
        row["result"] = k
        return fail(res, k)
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(p, seized, shares, r, 1).hex()}
    try:
        gas = int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16)
    except Exception:  # noqa: BLE001
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    gp = int(rpc("eth_gasPrice", []), 16)
    if not gp:                                                   # ガス単価が分からないのに費用 0 の黒字にしない（12-27）
        return fail(res, "price_unreliable")
    cost = gas * gp / E18 * eth
    paid = EXIT.get(loan, [0, 0, loan])[2]                      # 利益の通貨
    net = usd(paid, profit, eth) - cost
    row.update({"result": "sim_ok", "profit": profit, "in": paid[:8], "sells": coll[:10], "route": [h[0][:10] for h in r], "gas": gas, "gas_usd": round(cost, 5), "net_usd": round(net, 5), "part": round(part, 5)})
    if net < MIN_NET_USD:
        return fail(res, "sim_negative" if net <= 0 else "dust_skipped")
    res["sim_positive_now"] += 1
    row["sent_like"] = ask(state, p, profit, head)
    units = int(cost / usd(paid, 10 ** DECIMALS[paid], eth) * 10 ** DECIMALS[paid])
    if row["sent_like"]:
        res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Berachain の Morpho の清算 {p['user'][:10]} 純益 {net:.3f} ドル",
                                              "data": "0x" + liq_data(p, seized, shares, r, min_profit_for(profit, units)).hex()})
    eps = state.setdefault("episodes", {})
    if p["key"] not in eps:                                 # 同じ機会は 1 回だけ数える
        eps[p["key"]] = {"block": head, "net_usd": round(net, 5)}
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 6)


# ---------- 他人の清算 ----------

def fetch(state, frm, to, res, back=False):
    """Morpho のログを読む。topics では絞らず手元で選ぶ（中継の paper レーンは topics の入れ子で空を返したことがある）。読めなければ None。"""
    try:
        logs = rpc("eth_getLogs", [{"address": MORPHO, "fromBlock": hex(frm), "toBlock": hex(to)}]) or []
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "logs:" + str(e)[:110])
        state["chunk"] = max(MIN_CHUNK, (to - frm + 1) // 4)
        return None
    state["chunk"] = min(LOG_CHUNK, max(state.get("chunk", LOG_CHUNK), to - frm + 1) * 2)
    seen = {m: set(us) for m, us in state.setdefault("seen", {m: list(us) for m, us in SEED.items()}).items()}
    hot = state.setdefault("hot", {})
    for lg in logs:
        if lg["topics"][0] == T_BORROW:                          # Borrow(id, onBehalf, receiver が indexed)
            m, x = lg["topics"][1].lower(), "0x" + lg["topics"][2][-40:].lower()
            seen.setdefault(m, set()).add(x)
            if not back and x not in hot.setdefault(m, []):      # 借りたばかりの人は、全員の読み直し（最大 10 分後）を待たずに次から見る（12-27）
                hot[m].append(x)
    state["seen"] = {m: sorted(us) for m, us in seen.items()}
    return [lg for lg in logs if lg["topics"][0] == T_LIQ]


def scan(state, head, res):
    """新しい側のログを読み、残りで昔の側の借り手を集める。→ 他人の清算 [(ブロック, 取引, 清算者, 借り手 + 市場)]"""
    tip, liqs = head - LOG_LAG, []
    state.setdefault("fwd", max(0, tip - 1000))
    state.setdefault("back", state["fwd"] - 1)
    state.setdefault("floor", max(0, tip - BACK_BLOCKS))
    for _ in range(FWD_CHUNKS):
        frm, to = state["fwd"], min(state["fwd"] + max(MIN_CHUNK, state.get("chunk", LOG_CHUNK)) - 1, tip)
        if frm > to:
            break
        logs = fetch(state, frm, to, res)
        if logs is None:
            return liqs
        for lg in logs:
            t = lg["topics"]
            liqs.append((int(lg["blockNumber"], 16), lg["transactionHash"], "0x" + t[2][-40:].lower(), "0x" + t[3][-40:].lower() + t[1].lower()))
        state["fwd"] = to + 1
    for _ in range(BACK_CHUNKS):
        to = state["back"]
        frm = max(state["floor"], to - max(MIN_CHUNK, state.get("chunk", LOG_CHUNK)) + 1)
        if to < state["floor"] or fetch(state, frm, to, res, True) is None:
            break
        state["back"] = frm - 1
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
    eth = gas_usd(state, now)
    if not eth:
        return fail(res, "price_unreliable")
    looks, stuck = 0, list(state.get("stuck") or [])            # 試して利益が出なかった人（古く試した順）
    while True:
        every = now - state.get("full_t", 0) >= FULL_EVERY_SEC and not looks
        ts, rows = read(state, ps, every)
        if every:
            state["full_t"] = now
        looks += 1
        rows = [p for p in rows if usd(p["mp"][0], p["debt"], eth) >= MIN_DEBT_USD]
        bad = sorted((p for p in rows if p["debt"] > p["limit"]), key=lambda p: -usd(p["mp"][0], p["debt"], eth))
        near = min((p["hf"] for p in rows if p["mp"][0] != WBERA and p["debt"] <= p["limit"] and usd(p["mp"][0], p["debt"], eth) >= NEAR_DEBT_USD), default=9.0)
        # 割れる寸前の人が居る間は、次の回を待たずに読み直す
        # 前の回に試して売れなかった人（焦げ付きなど）が残っていても、見張りは続ける
        if any(p["key"] not in stuck for p in bad) or near >= NEAR_HF or time.time() - now > NEAR_SEC:
            break
        time.sleep(NEAR_GAP)
    if looks > 1:
        head = res["head"] = int(rpc("eth_blockNumber", []), 16)
    state["watched"] = sorted({p["key"] for p in rows})
    # 新しく割れた人が先、次に前に試したのが古い人（9 人目からは一度も試されなかった）。売れない人・赤字の人は割れている間ずっと覚え、寸前の見張りを止めさせない（12-27）
    turn = {k: i for i, k in enumerate(stuck)}
    picks = sorted(bad, key=lambda p: turn.get(p["key"], -1))[:MAX_CANDIDATES]
    state["stuck"] = [k for k in stuck if k in {p["key"] for p in bad} - {p["key"] for p in picks}]
    for p in picks:
        try:
            evaluate(state, res, p, head, now, eth)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:110])
        row = (res["candidates"] or [{}])[-1]
        if row.get("result") and "sent_like" not in row:         # 通信の失敗は、試したことにしない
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
    res.update({"watching": len(rows), "liquidatable": len(bad), "looks": looks, "bera_usd": round(eth, 6), "race_cum": state.get("race_cum"),
                "last_takes": (state.get("takes") or [])[-5:], "episodes": dict(list(eps.items())[-5:]), "n_known": sum(len(x) for x in known(state).values()),
                "nearest": [{"user": p["user"], "market": p["market"][:10], "hf": round(p["hf"], 5), "debt_usd": round(usd(p["mp"][0], p["debt"], eth), 2),
                             "next_cross_sec": cross_in(p, ts)} for p in close],
                "n_seen": sum(len(x) for x in state.get("seen", {}).values()), "scan": {k: state.get(k) for k in ("fwd", "back", "floor", "chunk")}, "sec": round(time.time() - now, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# live/Contract.sol の実行後のコード（solc 0.8.24・optimizer 200。テストがソースと一致することを確かめる）
RUNTIME = "0x608060405234801561000f575f80fd5b506004361061007a575f3560e01c80638da5cb5b116100585780638da5cb5b146100cc578063cf7ea196146100f6578063d8fbc83314610109578063fa461e331461007e575f80fd5b806323a69e751461007e5780632e3efdcf146100935780637a4e4ecf146100b9575b5f80fd5b61009161008c366004611028565b61011c565b005b6100a66100a13660046110a4565b61019c565b6040519081526020015b60405180910390f35b6100916100c736600461116d565b6104d2565b5f546100de906001600160a01b031681565b6040516001600160a01b0390911681526020016100b0565b610091610104366004611197565b610517565b6001546100de906001600160a01b031681565b6003546001600160a01b03163314158061013f57506003546001600160a01b0316155b8061014d5750600254600114155b1561016b57604051630d84beff60e31b815260040160405180910390fd5b5f808513610179578361017b565b845b600454909150610195906001600160a01b031633836106e7565b5050505050565b5f80546001600160a01b031633146101c7576040516330cd747160e01b815260040160405180910390fd5b600254156101e857604051633ef3337560e01b815260040160405180910390fd5b600384111561020a5760405163c4c321d160e01b815260040160405180910390fd5b831561026a5761021d60208a018a6111df565b6001600160a01b03168585610233600182611215565b8181106102425761024261122e565b905060600201604001602081019061025a91906111df565b6001600160a01b0316141561029c565b61027760208a018a6111df565b6001600160a01b031661029060408b0160208c016111df565b6001600160a01b031614155b156102ba5760405163c4c321d160e01b815260040160405180910390fd5b60016002555f6102cd60208b018b6111df565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610311573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103359190611242565b6001549091506001600160a01b031663d8eabcb88b8b8b8b61035d60408501602086016111df565b8c8c6040516020016103719392919061126e565b6040516020818303038152906040526040518663ffffffff1660e01b81526004016103a095949392919061133f565b60408051808303815f875af11580156103bb573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103df91906113e2565b505f90506103fa6103f360208d018d6111df565b83876107cc565b935090508383101561042e5760405163c7cdcdad60e01b815260048101849052602481018590526044015b60405180910390fd5b5f600255821561044f575f5461044f9082906001600160a01b0316856106e7565b6001600160a01b038a167fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b361048760208e018e6111df565b8d602001602081019061049a91906111df565b604080516001600160a01b039384168152929091166020830152810186905260600160405180910390a2505098975050505050505050565b5f546001600160a01b031633146104fc576040516330cd747160e01b815260040160405180910390fd5b5f546105139083906001600160a01b0316836106e7565b5050565b6001546001600160a01b0316331415806105345750600254600114155b1561055257604051630d84beff60e31b815260040160405180910390fd5b5f80610560838501856114bb565b6040516370a0823160e01b815230600482015291935091505f906001600160a01b038416906370a0823190602401602060405180830381865afa1580156105a9573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105cd9190611242565b9050825f5b835181101561062f576105ff8482815181106105f0576105f061122e565b6020026020010151868561094d565b92508381815181106106135761061361122e565b60209081029190910101516040015194508491506001016105d2565b506040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610674573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106989190611242565b9050878110156106c55760405163ba0e3cc360e01b81526004810182905260248101899052604401610425565b6001546106dd9083906001600160a01b03168a610e30565b5050505050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610742919061157b565b5f604051808303815f865af19150503d805f811461077b576040519150601f19603f3d011682016040523d82523d5f602084013e610780565b606091505b50915091508115806107ae57508051158015906107ae5750808060200190518101906107ac9190611596565b155b1561019557604051631fa04fcd60e11b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f90819081906001600160a01b038716906370a0823190602401602060405180830381865afa158015610814573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108389190611242565b9050848111610847575f610851565b6108518582611215565b86935091505f61086460208601866111df565b6001600160a01b03161415801561087a57505f82115b1561094457610898610891368690038601866115b5565b878461094d565b91506108aa60608501604086016111df565b6040516370a0823160e01b81523060048201529093505f906001600160a01b038816906370a0823190602401602060405180830381865afa1580156108f1573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109159190611242565b9050858111156109425760405163ba0e3cc360e01b81526004810182905260248101879052604401610425565b505b50935093915050565b5f8115806109705750826001600160a01b031684604001516001600160a01b0316145b1561098e5760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156109d6573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109fa9190611242565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03610b36578551600380546001600160a01b039283166001600160a01b0319918216811790925560048054938916939091169290921790915563128acb0830838781610a815773fffd8963efd1fc6a506488495d951d5263988d25610a88565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610aef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b1391906113e2565b5050600380546001600160a01b0319908116909155600480549091169055610db0565b856020015160ff16600103610bbf5785516040516378a051ad60e11b8152600481018690526001600160a01b0387811660248301529091169063f140a35a906044015b602060405180830381865afa158015610b94573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610bb89190611242565b9250610d18565b856020015160ff16600203610c06578551604051630ea099c160e01b8152600481018690526001600160a01b03878116602483015290911690630ea099c190604401610b79565b856020015160ff16600303610cff575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610c56573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c7a91906115e5565b50915091505f8084610c9f57826001600160701b0316846001600160701b0316610cb4565b836001600160701b0316836001600160701b03165b90925090505f610cc6896103e5611631565b905080610cd5846103e8611631565b610cdf9190611648565b610ce98383611631565b610cf3919061165b565b97505050505050610d18565b60405163c4c321d160e01b815260040160405180910390fd5b610d2685875f0151866106e7565b5f8082610d3457845f610d37565b5f855b895160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015610d97575f80fd5b505af1158015610da9573d5f803e3d5ffd5b5050505050505b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015610df8573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e1c9190611242565b610e269190611215565b9695505050505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610e899161157b565b5f604051808303815f865af19150503d805f8114610ec2576040519150601f19603f3d011682016040523d82523d5f602084013e610ec7565b606091505b5091509150811580610ef55750805115801590610ef5575080806020019051810190610ef39190611596565b155b15610f1357604051631fa04fcd60e11b815260040160405180910390fd5b825f03610f21575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610f78919061157b565b5f604051808303815f865af19150503d805f8114610fb1576040519150601f19603f3d011682016040523d82523d5f602084013e610fb6565b606091505b5090925090508115806107ae57508051158015906107ae5750808060200190518101906107ac9190611596565b5f8083601f840112610ff3575f80fd5b50813567ffffffffffffffff81111561100a575f80fd5b602083019150836020828501011115611021575f80fd5b9250929050565b5f805f806060858703121561103b575f80fd5b8435935060208501359250604085013567ffffffffffffffff81111561105f575f80fd5b61106b87828801610fe3565b95989497509550505050565b6001600160a01b038116811461108b575f80fd5b50565b5f6060828403121561109e575f80fd5b50919050565b5f805f805f805f80888a036101a08112156110bd575f80fd5b60a08112156110ca575f80fd5b5088975060a08901356110dc81611077565b965060c0890135955060e0890135945061010089013567ffffffffffffffff80821115611107575f80fd5b818b0191508b601f83011261111a575f80fd5b813581811115611128575f80fd5b8c602060608302850101111561113c575f80fd5b6020830196508095505050506111568a6101208b0161108e565b915061018089013590509295985092959890939650565b5f806040838503121561117e575f80fd5b823561118981611077565b946020939093013593505050565b5f805f604084860312156111a9575f80fd5b83359250602084013567ffffffffffffffff8111156111c6575f80fd5b6111d286828701610fe3565b9497909650939450505050565b5f602082840312156111ef575f80fd5b81356111fa81611077565b9392505050565b634e487b7160e01b5f52601160045260245ffd5b8181038181111561122857611228611201565b92915050565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611252575f80fd5b5051919050565b803560ff81168114611269575f80fd5b919050565b6001600160a01b038481168252604060208084018290528382018590525f9260609182860188865b898110156112e25781356112a981611077565b8516835260ff6112ba838601611259565b1684840152868201356112cc81611077565b8516838801529185019190850190600101611296565b50909a9950505050505050505050565b5f5b8381101561130c5781810151838201526020016112f4565b50505f910152565b5f815180845261132b8160208601602086016112f2565b601f01601f19169290920160200192915050565b5f610120873561134e81611077565b6001600160a01b03908116845260208901359061136a82611077565b908116602085015260408901359061138182611077565b908116604085015260608901359061139882611077565b166060840152608088810135908401526001600160a01b03871660a08401528560c08401528460e0840152806101008401526113d681840185611314565b98975050505050505050565b5f80604083850312156113f3575f80fd5b505080516020909101519092909150565b634e487b7160e01b5f52604160045260245ffd5b604051601f8201601f1916810167ffffffffffffffff8111828210171561144157611441611404565b604052919050565b5f60608284031215611459575f80fd5b6040516060810181811067ffffffffffffffff8211171561147c5761147c611404565b604052905080823561148d81611077565b815261149b60208401611259565b602082015260408301356114ae81611077565b6040919091015292915050565b5f80604083850312156114cc575f80fd5b82356114d781611077565b915060208381013567ffffffffffffffff808211156114f4575f80fd5b818601915086601f830112611507575f80fd5b81358181111561151957611519611404565b611527848260051b01611418565b81815284810192506060918202840185019189831115611545575f80fd5b938501935b8285101561156b5761155c8a86611449565b8452938401939285019261154a565b5080955050505050509250929050565b5f825161158c8184602087016112f2565b9190910192915050565b5f602082840312156115a6575f80fd5b815180151581146111fa575f80fd5b5f606082840312156115c5575f80fd5b6111fa8383611449565b80516001600160701b0381168114611269575f80fd5b5f805f606084860312156115f7575f80fd5b611600846115cf565b925061160e602085016115cf565b9150604084015163ffffffff81168114611626575f80fd5b809150509250925092565b808202811582820484141761122857611228611201565b8082018082111561122857611228611201565b5f8261167557634e487b7160e01b5f52601260045260245ffd5b50049056fea2646970667358221220d92eff856705c8f9769e40416385e91918e3aff886fbaad3c0f9c76278523b2464736f6c63430008180033"

# contracts/Prober.sol の実行後のコード（同じ条件でコンパイル）
PROBER = "0x608060405234801561000f575f80fd5b5060043610610034575f3560e01c80632621b175146100385780634472f21d14610062575b5f80fd5b61004b6100463660046102fc565b610077565b6040516100599291906103b5565b60405180910390f35b6100756100703660046103e2565b61021d565b005b6060808267ffffffffffffffff8111156100935761009361044b565b6040519080825280602002602001820160405280156100bc578160200160208202803683370190505b5091508267ffffffffffffffff8111156100d8576100d861044b565b604051908082528060200260200182016040528015610101578160200160208202803683370190505b5090505f5b838110156102145730634472f21d878787858181106101275761012761045f565b90506020028101906101399190610473565b6040518463ffffffff1660e01b8152600401610157939291906104bd565b5f604051808303815f87803b15801561016e575f80fd5b505af192505050801561017f575060015b61020c573d8080156101ac576040519150601f19603f3d011682016040523d82523d5f602084013e6101b1565b606091505b50805160400361020a57808060200190518101906101cf91906104fc565b8584815181106101e1576101e161045f565b602002602001018585815181106101fa576101fa61045f565b6020908102919091010191909152525b505b600101610106565b50935093915050565b33301461025e5760405162461bcd60e51b81526004016102559060208082526004908201526339b2b63360e11b604082015260600190565b60405180910390fd5b5f80846001600160a01b0316622191c0858560405161027e92919061051e565b5f604051808303815f8787f1925050503d805f81146102b8576040519150601f19603f3d011682016040523d82523d5f602084013e6102bd565b606091505b5091509150815f525f6020526003815111156102dc5760208101516020525b60405ffd5b80356001600160a01b03811681146102f7575f80fd5b919050565b5f805f6040848603121561030e575f80fd5b610317846102e1565b9250602084013567ffffffffffffffff80821115610333575f80fd5b818601915086601f830112610346575f80fd5b813581811115610354575f80fd5b8760208260051b8501011115610368575f80fd5b6020830194508093505050509250925092565b5f815180845260208085019450602084015f5b838110156103aa5781518752958201959082019060010161038e565b509495945050505050565b604081525f6103c7604083018561037b565b82810360208401526103d9818561037b565b95945050505050565b5f805f604084860312156103f4575f80fd5b6103fd846102e1565b9250602084013567ffffffffffffffff80821115610419575f80fd5b818601915086601f83011261042c575f80fd5b81358181111561043a575f80fd5b876020828501011115610368575f80fd5b634e487b7160e01b5f52604160045260245ffd5b634e487b7160e01b5f52603260045260245ffd5b5f808335601e19843603018112610488575f80fd5b83018035915067ffffffffffffffff8211156104a2575f80fd5b6020019150368190038213156104b6575f80fd5b9250929050565b6001600160a01b03841681526040602082018190528101829052818360608301375f818301606090810191909152601f909201601f1916010192915050565b5f806040838503121561050d575f80fd5b505080516020909101519092909150565b818382375f910190815291905056fea2646970667358221220e1a5d2605cf2802f96554eb05cabd70f2bd6bf54d178c75bb355e1ca438090ca64736f6c63430008180033"
