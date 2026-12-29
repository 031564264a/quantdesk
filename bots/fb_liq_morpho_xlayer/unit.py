"""fb_liq_morpho_xlayer：X Layer（中継名 okb）の Morpho（0xeb00c490…1ab5）の清算を、元手なし・同じ取引の中で担保（xBTC・株のトークン）を売って返す形で試算する paper の単位。

純益は paper（試算）だけ。作り手：稼ぎ手 earner-pc（2026-12-23）。この単位は鍵を持たず送信もしない。土台は bots/fb_liq_morpho_arc（写し。import はしない）。
市場（12-23 22:00 に公開ノードで読んだ。借入は全部 USDC）：wSPYx 206 万・xBTC 108 万・wQQQx 92 万・wNVDAx 45 万・wGOOGLx 18 万・wTSLAx 6.5 万ドルほか。約 50 日前から使われ始めた市場で、主な 6 市場の借入の合計は 24 日前 約 315 万 → 8 日前 約 559 万 → いま 約 477 万ドル。
まねた相手（公開ノードの受領書）：
  契約 0x5d3b35ac70a7019e7ea26871cc7365b740803363（関数 0xa3fe257f、送り主 0x641de505fa21b4e987301fd0a90cc74b32b5c826）：
    0x332039a7ec61f2c6bd848b48c3c3efd1f25aa425ca26a03282f5b8cd759d0eac（ブロック 79,155,948）：14.639851 USDC を返済 → wNVDAx 0.11626 → USDG（プール 0x2a2b1173…）→ USDC（0xbb9a35f7…）。残り +1.047968 USDC。**この単位の道と同じ。**
  契約 0x0fde709e5cf24b03dabbf8f1639ef4ca3e728457（送り主 0xfd434e185d597570703eb9dee476bddd59df9701）：
    0xca3a2de74150cb144a52b946d28511d78205fa2b0aadb248f43363c7b22ccc63（77,656,707）：0.901212 USDC を返済 → xBTC → USDG（0x520f8c07…）→ USDC（Uniswap v4）。残り +0.076076 USDC。
速さ：どちらも割れた次のブロック（約 1 秒後）までに取られている＝速さの勝負。見つけた 3 件の返済は 0.9〜14.6 ドルで、大口の実例はまだ無い。
この単位の道：担保 → USDC の直のプールか、USDG・USD₮0・WOKB を挟む 2 段（USDG → USDC は Uniswap v3 型の手数料 0.01% のプール 0xbb9a35f7…。相手は同じ区間を v4 で売っている）。
見ない市場：spUSDC・PT-USDat・mGLO の担保は、上の工場に売り場が無い（道が無ければ no_route と数えるだけ）。
割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import math
import re
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_morpho_xlayer"
CHAIN = "okb"
RELAY = "http://127.0.0.1:8545/paper/okb"

MORPHO = "0xeb00c490e888286357dc5b0a35d37d9260d11ab5"
USDC = "0xb6ceceab302e2e4948951ee7843fc24e92933061"        # 6 桁（symbol()・decimals() で確かめた）
USDG = "0x4ae46a509f6b1d9056937ba4500cb143933d2dc8"
USDT0 = "0x779ded0c9e1022225f8e0630b35a9b54be713736"
WOKB = "0xe538905cf8410324e03a5a23c1c177a474d59b2b"        # ラップしたガスの通貨（18 桁）
MIDS = (USDG, USDT0, WOKB)                                 # 2 段で売るときに挟む通貨
DECIMALS = {USDC: 6}                                       # 利益（借入の通貨）を残してよい通貨。12-23 に見た 12 市場は全部 USDC 借入
FACTORY = "0x4b2ab38dbf28d31d467aa8993f6c2585981d6804"     # 相手が売ったプール 0x520f8c07… の工場（Uniswap v3 型）
FEES = (100, 500, 3000, 10000)
PRICE_POOL = "0x9f73888fb725a3409548bc8d2e42365ac063e148"  # USDC/WOKB 0.05%（ガス代のドル換算に使う）
GAS_USD_FALLBACK = 200.0                                   # 値段が読めないときの OKB 1 枚のドル（高めに置く＝純益を大きく見せない）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
# 12-23 の標本（直近 約 6.5 万ブロックのうち 3,400 ブロックの Borrow）と、清算された 2 人。市場は借入の多い 12 と、標本で見つけた 1 つ。残りの借り手は scan_back がさかのぼって覚える
SEEDS = {
    "0x098d6d36afa41af228719f57ae4a0c91b29ba24f188c5bf072fb6c074d580a5b": (),
    "0x0c19a193032b01e2ecee6a0a35e9be9a905a78c52f24a56c6a2f64bd2e0b5601": ("0x44ab5d5107758bf9d7f9f1f922d3850cbf0adee1",),
    "0x0c852bb690ec939c27ca6771de584d47e97b47a4a988526a739821fc529da9c2": (),
    "0x22cc0f265a4a093b5c128dce91f5e339f4492740fde9ba8883998a6307b729ac": ("0x7beb0db9569d9a183f73d7d4ad2bce8e6070c9a6",),
    "0x25e03f1449f9a292c3269babf069982ab9b334d287966f760fbff627020ea2d8": (),
    "0x4c9f59cd117fa58cc1e708deee2dd9ef08bdb537f870b1e61e5cfa2419a11445": (),
    "0x4fe466ca8f5224ff9d9d67165c08754edfad9e2f5a55c20196cf47f47467f256": ("0xe3322c79ebc96bb4d91a10af9ab9298b739e33c7",),
    "0x6380de218a9339634fbc85cd1b6d78ab08f5419188f41d5fc4a1974d4c8abd65": ("0xf828ac38fe634a246d5c2652cb526dfcc8f5b992",),
    "0x97ea32e1a52fc99d2a6beb5659ffccb38f5cfc14286de3ca90f09cdfb3814ccf": (),
    "0xcb1b79c79585050c0bec1b084f755d27dbe70dc7015a6f9b41191519f8026c61": (),
    "0xdfd1a7454eb7ae5dbbd4399f35e0207255ab479b3ceaf42cd6ec5cf2cbb8ddcc": ("0x2c2d713fe4b5d577c09f7cf7a54dfdcf50cec11a",),
    "0xe84aeeff81816c52935ccd94da8b4c9b517fda33862d41e39a8180ee21f68cf8": ("0x95293975f62eba19ce873bcde0f21de2cc32f16a",),
    "0xeb1d5993406983798777f691ad975422e9ada82f85cc13a1c3d6584416933b5d": (),
}
SEEDED_TO = 79_261_000         # ここから先を新しい側として読む。ここより前は scan_back が読む

DRY_ADDR = "0x00000000000000000000000000000000000fb0e2"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40
E18, E36 = 10 ** 18, 10 ** 36
MIN_NET_USD = 0.05
MIN_DEBT_USD = 5.0             # これより小さい借金は見張らない（塵）
NEAR_HF = 1.003                # これ未満の借り手が居る間は、1 回の中で 1 秒ごとに読み直す
NEAR_SEC, NEAR_GAP = 24, 0.5        # 1 ブロック 1 秒
HOT_HF, FULL_EVERY_SEC = 1.1, 300      # 健全度がこれ未満の人だけ毎回読む。全員は 5 分に 1 回
SIM_GAS, GAS_FALLBACK = 6_000_000, 700_000
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS = 4_000, 100, 3, 8
SCAN_EVERY_SEC, POOL_TTL = 60, 6 * 3600
BACK_CHUNK, BACK_MIN, BACK_FLOOR = 4_000, 100, 74_361_000     # 古い側のさかのぼり。X Layer のノードは 100 ブロックずつで、中継の上限は 40 区切り。74,361,000 では主な 6 市場の借入がまだ 0（公開ノードで確かめた）
MC_CHUNK = 200
LADDER_USD = (100, 500, 2500, 10_000, 40_000, 120_000)   # 1 回の返済の大きさ。小さい方から試し、利益が増えなくなったら止める
MAX_CANDIDATES = 4
RESEND_SEC = 300               # 同じ借り手・同じ状況の依頼は、この秒数は出し直さない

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
S_POOL, S_BAL = sel("getPool(address,address,uint24)"), sel("balanceOf(address)")
# Borrow(id, caller, onBehalf, receiver, …) は id・onBehalf・receiver が indexed、Liquidate(id, caller, borrower, …) は id・caller・borrower が indexed（12-23 に公開ノードのログで確かめた）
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


# 担保が ERC-4626 の金庫の株（値段が利息で伸びる）の市場。割れる時刻の見込みに担保の伸びを入れるのはここだけ（ほかの担保は値段が上下するので、伸びを先へ延ばさない）。
# spUSDC（0xf90e6307…）・spUSDG（0x79fa5824…）。bots/fb_liq_morpho_sp_xlayer と同じ 2 市場（12-24 に公開ノードで asset()・price() を読んだ）
GROW_MARKETS = ("0xcae5fa2ca2120afae0d7c509932289b2f7cee74d5f5ff038e5774a2fe23d2727", "0x723cf10b2c942b1ec28a15d7d706c0caf4edb3a8e7f6d3e85c5ec99ce13ba7f9")
GROW_MIN_SEC, GROW_MAX_SEC = 6 * 3600, 7 * 86400


def price_growth(state, m, ts, price):
    """担保（金庫の株）の値段の伸び（1 秒あたりの割合）。6 時間ぶんの記録がたまるまでは None。
    12-24：値段は動かないと置いた見込みは 599 万ドルの借り手が「約 21 日で割れる」だったが、過去 14 日は株 +0.143%・借金 +0.127% で、健全度は下がっていなかった
    （notes/proposals/2026-12-24-xlayer-sp-timed）。bots/fb_liq_morpho_sp_xlayer と同じ式の写し（import はしない）。"""
    a = state.setdefault("px_anchor", {}).setdefault(m, {"t0": ts, "p0": price})
    if ts - a["t0"] >= GROW_MAX_SEC // 2 and "t1" not in a:
        a["t1"], a["p1"] = ts, price                         # 古い方を捨てるときの次の起点
    if ts - a["t0"] >= GROW_MAX_SEC and "t1" in a:
        a["t0"], a["p0"] = a.pop("t1"), a.pop("p1")
    if ts - a["t0"] < GROW_MIN_SEC or not a["p0"]:
        return None
    return max(0.0, (price / a["p0"] - 1) / (ts - a["t0"]))  # 株の値段が下がって見えたときは、伸び 0（値段固定と同じ）に置く


def cross_in(p, ts, horizon=90 * 86400):
    """あと何秒で利息だけで割れるか。割れていれば 0、horizon までに割れなければ None。
    担保の値段の伸び p["grow"]（1 秒あたり。金庫の株の市場だけ）があれば上限も同じ速さで伸ばす。無ければ値段は動かないと置く（割れる時刻は早めに出る）。"""
    g = p.get("grow") or 0.0

    def over(t):
        return debt_of(p["shares"], with_interest(p["tba"], p["rate"], ts + t - p["last"]), p["tbs"]) > p["limit"] * math.exp(g * t)   # 借金は複利で増えるので、担保も複利で伸ばす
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


def ladder(p):
    """試す大きさ（seizedAssets, repaidShares）を小さい順に。刻み（LADDER_USD）→ 借金を全部 → 担保を全部（担保が足りない人）。"""
    unit = 10 ** DECIMALS[p["mp"][0]]
    out = [(0, p["shares"] * t * unit // p["debt"]) for t in LADDER_USD if t * unit * 10 < p["debt"] * 9]
    return [s for s in out if s[1]] + [(0, p["shares"]), (p["coll"], 0)]


# ---------- 読む ----------

def seed_id():
    """名簿の中身の印。12-30：文字数で見分けると、同じ長さのまま中身だけ直した時に、動いている状態へ入らない。"""
    return kec(json.dumps({m: sorted(xs) for m, xs in sorted(SEEDS.items())}).encode()).hex()[:16]


def known(state):
    n = seed_id()
    if state.get("seed_n") != n:                            # 種を足した版が動き始めたら、前から覚えている人に足す
        us = state.setdefault("users", {})
        for m, xs in SEEDS.items():
            us[m] = sorted(set(us.get(m, ())) | set(xs))
        state["seed_n"] = n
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


def usd(token, amount):
    return amount / 10 ** DECIMALS[token]


def pairs_of(state, ps, hot_only):
    """読む相手。hot_only なら、前に読んだ健全度が HOT_HF 未満の人と、まだ読んだことの無い人だけ。"""
    hf = state.setdefault("hf", {})
    return [(m, x) for m in known(state) if m in ps and ps[m][0] in DECIMALS for x in known(state)[m] if not hot_only or hf.get(x + m, 0) < HOT_HF]


def read(state, ps, pairs):
    """pairs の借り手を読む。→ (ブロックの時刻, [{key, market, user, debt, limit, hf, …}])"""
    ms = sorted({m for m, _ in pairs})
    r = multicall([(MULTICALL3, S_TS)] + [(MORPHO, S_MKT + bytes.fromhex(m[2:])) for m in ms] + [(ps[m][2], S_PRICE) for m in ms]
                  + [(MORPHO, S_POS + bytes.fromhex(m[2:]) + pad(x)) for m, x in pairs])
    ts, n = word(r[0]) if r[0] else int(time.time()), len(ms)
    mk = {m: decode(["uint256"] * 6, b[:192]) for m, b in zip(ms, r[1:1 + n]) if b and len(b) >= 192}
    px = {m: word(b) for m, b in zip(ms, r[1 + n:1 + 2 * n]) if b}
    live = [m for m in mk if mk[m][2] and ps[m][3] != ZERO]
    rate = {m: word(b) for m, b in zip(live, multicall([(ps[m][3], S_RATE + encode([MP, MK], [tuple(ps[m]), tuple(mk[m])])) for m in live]) if live else []) if b}
    kept = state.setdefault("rate", {})                      # 12-27：金利が読めない回は 0 でなく前に読めた値を使う（0 だと、利息で割れた人を見落とす）
    kept.update(rate)
    grow = {m: price_growth(state, m, ts, px[m]) for m in ms if m in GROW_MARKETS and px.get(m)}
    out, hf = [], state.setdefault("hf", {})
    for (m, x), b in zip(pairs, r[1 + 2 * n:]):
        if not b or len(b) < 96 or m not in mk or not px.get(m):
            continue
        shares, coll = word(b, 1), word(b, 2)
        if not shares or not coll:
            hf[x + m] = 99.0                                  # 借金なし（次に全員を読むときまで外す）
            continue
        p = {"key": x + m, "market": m, "user": x, "mp": ps[m], "shares": shares, "coll": coll, "tba": mk[m][2], "tbs": mk[m][3], "last": mk[m][4],
             "rate": kept.get(m, 0), "limit": limit_of(coll, px[m], ps[m][4]), "grow": grow.get(m)}
        p["debt"] = debt_of(shares, with_interest(p["tba"], p["rate"], ts - p["last"]), p["tbs"])
        p["raw_debt"] = debt_of(shares, p["tba"], p["tbs"])
        p["hf"] = p["limit"] / max(p["debt"], 1)
        hf[p["key"]] = round(min(p["hf"], 99.0), 4)
        out.append(p)
    return ts, out


def routes(state, now, coll, loan):
    """担保 → 借入の通貨の道（最大 2 段）。工場が返すプールだけ、区間ごとに受け取る側の残高がいちばん多いプール。直の道と、MIDS を挟む道（相手は USDG を挟む）。"""
    memo = state.setdefault("routes", {})
    c = memo.get(coll + loan)
    if c and now - c["t"] < POOL_TTL:
        return c["r"]
    paths = [[coll, loan]] + [[coll, x, loan] for x in MIDS]
    paths = [p for i, p in enumerate(paths) if len(set(p)) == len(p) and p not in paths[:i]]
    legs = sorted({(a, b) for p in paths for a, b in zip(p, p[1:])})
    q = [(a, b, f) for a, b in legs for f in FEES]
    raw = multicall([(FACTORY, S_POOL + encode(["address", "address", "uint24"], [a, b, f])) for a, b, f in q])
    got = [("0x" + x[12:32].hex()) if x else ZERO for x in raw]
    real = [(a, b, p) for (a, b, _), p in zip(q, got) if p != ZERO]
    bals = multicall([(b, S_BAL + pad(p)) for _, b, p in real]) if real else []
    bal = [word(b) if b else 0 for b in bals]
    best = {leg: [p for _, p in sorted(((v, p) for (a, b, p), v in zip(real, bal) if (a, b) == leg and v), reverse=True)] for leg in legs}
    rs = [[[best[leg][0], 0, leg[1]] for leg in zip(p, p[1:])] for p in paths if all(best[leg] for leg in zip(p, p[1:]))]
    rs += [[[x, 0, loan]] for x in best[(coll, loan)][1:2]]     # 直の道だけ 2 番目のプールも
    short = None in raw or None in bals                     # 12-27：読めなかったプールがある回の道は不完全。前の道があればそれを使い、6 時間でなく 1 分だけ覚える
    if short and c and c["r"]:
        rs = c["r"]
    memo[coll + loan] = {"t": now - POOL_TTL + 60 if short else now, "r": rs}
    return rs


def okb_usd(state, now):
    """OKB 1 枚のドル（USDC/WOKB のプールの slot0）。10 分に 1 回読む。読めない・おかしい値なら高めの値。"""
    c = state.get("okb")
    if c and now - c["t"] < 600:
        return c["v"]
    try:
        x = int(rpc("eth_call", [{"to": PRICE_POOL, "data": "0x" + sel("slot0()").hex()}, "latest"])[2:66], 16)
        raw = (x / 2 ** 96) ** 2                            # token1 / token0（最小単位）
        v = raw ** (-1 if USDC < WOKB else 1) * 10 ** 12
        if not 5 < v < 2000:
            raise ValueError(v)
    except Exception:  # noqa: BLE001
        return GAS_USD_FALLBACK
    state["okb"] = {"t": now, "v": v}
    return v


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


def try_sim(p, seized, shares, route, kinds):
    """→ 利益。契約の取り消しは None（理由を kinds に数える）。中継の失敗はそのまま上げる。"""
    try:
        return simulate(p, seized, shares, route)
    except RpcError as e:
        if not (e.data or "revert" in str(e).lower()):
            raise
        k = REVERTS.get(e.data[:10], "sim_revert_protocol")
        kinds[k] = kinds.get(k, 0) + 1
        return None


def best_size(p, rs, kinds):
    """返済を小さい方から刻んで試す。→ (利益, seized, shares, 道, 試した回数) か None。
    いちばん小さい大きさで道を選び、その道で大きくしていく。利益が増えなくなるか取り消されたら止める（プールの深さで頭打ちになる）。最後にほかの道も同じ大きさで比べる。
    12-27：最小の大きさから増えなければ 2 番目の道で、比べて別の道が勝てばその道で、続きを大きくする（前は、浅い道が最小の大きさで首位だと、深い道を大きくせずに終わった）。"""
    sizes, best, n, first = ladder(p), None, 0, []
    seized, shares = sizes[0]
    for r in rs:
        n += 1
        profit = try_sim(p, seized, shares, r, kinds)
        first.append((profit, r))
        if profit is not None and (best is None or profit > best[0]):
            best = (profit, seized, shares, r)
    if best is None:
        # 刻みで売れないとき：担保が足りない人（借金を返す形は Morpho が断る）だけ、担保を全部取る形を試す
        for r in rs[:2]:
            n += 1
            profit = try_sim(p, p["coll"], 0, r, kinds)
            if profit is not None and (best is None or profit > best[0]):
                best = (profit, p["coll"], 0, r)
        return best + (n,) if best else None
    route = best[3]

    def grow(r, last, rest):
        nonlocal best, n
        for seized, shares in rest:
            n += 1
            profit = try_sim(p, seized, shares, r, kinds)
            if profit is None or profit <= last:
                break
            last = profit
            if profit > best[0]:
                best = (profit, seized, shares, r)
    grow(route, best[0], sizes[1:-1])
    if (best[1], best[2]) == sizes[0]:
        for profit, r in sorted((x for x in first if x[0] is not None and x[1] is not route), key=lambda x: -x[0])[:1]:
            grow(r, profit, sizes[1:-1])
        return best + (n,)
    for r in rs:
        if r is not route:
            n += 1
            profit = try_sim(p, best[1], best[2], r, kinds)
            if profit is not None and profit > best[0]:
                best = (profit, best[1], best[2], r)
    if best[3] is not route:
        grow(best[3], best[0], sizes[sizes.index((best[1], best[2])) + 1:-1])
    return best + (n,)


def evaluate(state, res, p, head, now):
    loan, coll = p["mp"][0], p["mp"][1]
    row = {"user": p["user"], "market": p["market"][:10], "hf": round(p["hf"], 6), "debt_usd": round(usd(loan, p["debt"]), 2), "by_interest": int(p["raw_debt"] <= p["limit"])}
    res["candidates"].append(row)
    res["opportunities"] += 1
    rs = routes(state, now, coll, loan)
    if not rs:
        row["result"] = "no_route"
        return fail(res, "no_route")
    kinds = {}
    best = best_size(p, rs, kinds)
    if not best:
        k = max(kinds, key=kinds.get) if kinds else "sim_revert_protocol"
        row["result"] = k
        return fail(res, k)
    profit, seized, shares, r, row["sims"] = best
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(p, seized, shares, r, 1).hex()}
    try:
        gas = int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16)
    except Exception:  # noqa: BLE001
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    cost = gas * int(rpc("eth_gasPrice", []), 16) / E18 * okb_usd(state, now)
    net = usd(loan, profit) - cost
    row.update({"result": "sim_ok", "profit": profit, "in": loan[:8], "hops": len(r), "gas": gas, "gas_usd": round(cost, 5), "net_usd": round(net, 5),
                "part": round(shares / p["shares"], 3) if shares else 0})
    if net < MIN_NET_USD:
        return fail(res, "sim_negative" if net <= 0 else "dust_skipped")
    res["sim_positive_now"] += 1
    # 同じ借り手・同じ状況（持分・担保・利益がほぼ同じ）の依頼は RESEND_SEC の間は出し直さない
    sent, last = state.setdefault("sent", {}), state.setdefault("sent", {}).get(p["key"])
    same = last and last["shares"] == p["shares"] and last["coll"] == p["coll"] and abs(profit - last["profit"]) * 5 <= last["profit"] and now - last["t"] < RESEND_SEC
    if not same:
        units = int(cost * 10 ** DECIMALS[loan])
        sent[p["key"]] = {"shares": p["shares"], "coll": p["coll"], "profit": profit, "t": now}
        res.setdefault("intents", []).append({"chain": CHAIN, "why": f"X Layer の Morpho の清算 {p['user'][:10]} 純益 {net:.3f} ドル",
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


BACK_LIMIT_RE = re.compile(r"more than (\d+) chunks of (\d+)")
BACK_NO_ARCHIVE = ("Archive requests", "missing trie node", "pruned")
BACK_PAUSE_SEC = 1800
BACK_STEPS, BACK_SEC = 12, 8     # 1 回のログ読みで続けてさかのぼる区間の数と、その上限の秒（借金の約 8 割の借り手をまだ知らないので、早く終わらせる）


def scan_back(state, res):
    """古い側の Borrow を 1 区間だけさかのぼって、借り手を覚える（SEEDS は標本から作ったので、借金の約 2 割の人しか入っていない）。断られたら幅を 4 分の 1 にして次の回に。"""
    top = state.setdefault("back", SEEDED_TO - 1)
    if top < BACK_FLOOR:
        return
    if time.time() < state.get("back_pause_until", 0):       # 提供元に古いログが無い間は、さかのぼりだけ休む（エラーに数えない）
        return
    cap = min(BACK_CHUNK, state.get("back_cap") or BACK_CHUNK)   # 中継が教えた 1 回の幅の上限（12-23：Katana は 100×40、Unichain は 1000×40）
    chunk = max(BACK_MIN, min(cap, state.get("back_chunk", cap)))
    frm = max(BACK_FLOOR, top - chunk + 1)
    try:
        logs = rpc("eth_getLogs", [{"address": MORPHO, "fromBlock": hex(frm), "toBlock": hex(top), "topics": [T_BORROW]}], 40) or []
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        lim = BACK_LIMIT_RE.search(msg)
        if lim:                                              # 「needs more than 40 chunks of 100」＝上限は 40×100。次からその幅で読む（広げて断られるのを繰り返さない）
            state["back_cap"] = state["back_chunk"] = max(BACK_MIN, int(lim.group(1)) * int(lim.group(2)))
            res["back_cap"] = state["back_cap"]
            return
        if any(k in msg for k in BACK_NO_ARCHIVE):           # 古いログを持たない提供元。30 分休む
            state["back_pause_until"] = time.time() + BACK_PAUSE_SEC
            res["back_paused"] = msg[:80]
            return
        kind = rpc_kind(e)
        fail(res, kind, "back:" + msg[:110])
        if kind == "rpc_range" and chunk > BACK_MIN:         # 数字の無い「広すぎる」：断られた幅の半分を上限として覚える（12-23：Arc は倍に広げては断られ、成功 2 回に 1 回が無駄だった）
            state["back_cap"] = res["back_cap"] = max(BACK_MIN, chunk // 2)
        state["back_chunk"] = max(BACK_MIN, chunk // 4)
        return
    users = known(state)
    for lg in logs:
        m, who = lg["topics"][1].lower(), "0x" + lg["topics"][2][-40:].lower()
        if who not in users.setdefault(m, []):
            users[m].append(who)
    state["back"], state["back_chunk"] = frm - 1, min(cap, chunk * 2)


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
        state.get("sent", {}).pop(key, None)                # 状況が変わった：次に黒字なら依頼を出し直してよい
        state["takes"] = (state.get("takes") or [])[-14:] + [{"block": b, "tx": tx, "by": by, "user": key[:42], "race": r, "ours": e}]


def worth_usd(p):
    """清算で動かせる額（ドル）＝借金と担保の値段の小さい方。担保の値段は、借りてよい上限（limit）を lltv で割り戻す。
    担保がほぼ 0 の貸し倒れは、借金が大きくても取るものが無い（12-23 paper-judge。Katana で 4 人が試算の枠を毎回ふさぎ、割れる寸前の 1 秒ごとの読み直しも止めていた）。"""
    return usd(p["mp"][0], min(p["debt"], p["limit"] * E18 // max(p["mp"][4], 1)))


def _step(state, res):
    now = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    res.update({"head": head, "sim_positive_now": 0, "candidates": []})
    state.setdefault("first_block", head)
    if now - state.get("scan_t", 0) >= SCAN_EVERY_SEC:
        state["scan_t"] = now
        judge(state, scan(state, head, res), res)
        for _ in range(BACK_STEPS):
            at = state.get("back")
            scan_back(state, res)
            if state.get("back") == at or time.time() - now > BACK_SEC:      # 進まなかった（断られた・休み・終わり）か、時間切れ
                break
    ps = load_markets(state, now)
    full = now - state.get("full_t", 0) >= FULL_EVERY_SEC
    looks, n_read = 0, 0
    while True:
        pairs = pairs_of(state, ps, not full or looks > 0)
        ts, rows = read(state, ps, pairs) if pairs else (int(now), [])
        looks += 1
        n_read = n_read or len(pairs)
        rows = [p for p in rows if worth_usd(p) >= MIN_DEBT_USD]
        if full and looks == 1:
            state["full_t"], state["watched"] = now, [p["key"] for p in rows]
        bad = sorted((p for p in rows if p["debt"] > p["limit"]), key=lambda p: -worth_usd(p))
        near = min((p["hf"] for p in rows), default=9.0)
        # 割れる寸前の人が居る間は、次の回を待たずに 1 秒ごとに読み直す
        if bad or near >= NEAR_HF or time.time() - now > NEAR_SEC:
            break
        time.sleep(NEAR_GAP)
    if looks > 1 or bad:                                     # 12-27：割れた人が居る回は試算の直前に読む（ログを読む間に進んだ分だけ、黒字を見つけた高さが早く記録されていた）
        head = res["head"] = int(rpc("eth_blockNumber", []), 16)
    for p in bad[:MAX_CANDIDATES]:
        try:
            evaluate(state, res, p, head, now)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:110])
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
    for k in [k for k, v in state.get("sent", {}).items() if now - v["t"] > 6 * RESEND_SEC]:
        del state["sent"][k]
    close = sorted(rows, key=lambda p: p["hf"])[:5]
    res.update({"watching": len(state.get("watched", [])), "read": n_read, "full": int(full), "liquidatable": len(bad), "looks": looks,
                "race_cum": state.get("race_cum"), "last_takes": (state.get("takes") or [])[-5:], "episodes": dict(list(eps.items())[-5:]),
                "n_known": sum(len(x) for x in known(state).values()), "n_markets": len([m for m in known(state) if m in ps and ps[m][0] in DECIMALS]),
                "nearest": [{"user": p["user"], "market": p["market"][:10], "hf": round(p["hf"], 5), "debt_usd": round(usd(p["mp"][0], p["debt"]), 2),
                             "next_cross_sec": cross_in(p, ts), "cross_basis": "price_fixed" if p.get("grow") is None else "price_growth",
                             "coll_growth_apr": None if p.get("grow") is None else round(p["grow"] * 365 * 86400, 5)} for p in close],
                "scan": {"fwd": state.get("fwd"), "chunk": state.get("chunk"), "back": state.get("back"), "back_chunk": state.get("back_chunk")}, "sec": round(time.time() - now, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e)[:160])[:200]
    return res


# live/Contract.sol の実行後のコード（solc 0.8.24・optimizer 200。テストがソースと一致することを確かめる）
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610060575f3560e01c80637a4e4ecf146100645780638da5cb5b14610079578063b8dde51b146100a8578063cf7ea196146100c9578063d8fbc833146100dc578063fa461e33146100ef575b5f80fd5b610077610072366004610eda565b610102565b005b5f5461008b906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100bb6100b6366004610f04565b610147565b60405190815260200161009f565b6100776100d7366004611000565b6104f8565b60015461008b906001600160a01b031681565b6100776100fd366004611048565b6106c8565b5f546001600160a01b0316331461012c576040516330cd747160e01b815260040160405180910390fd5b5f546101439083906001600160a01b031683610748565b5050565b5f80546001600160a01b03163314610172576040516330cd747160e01b815260040160405180910390fd5b6002541561019357604051633ef3337560e01b815260040160405180910390fd5b60038311156101b55760405163c4c321d160e01b815260040160405180910390fd5b8215610215576101c86020890189611097565b6001600160a01b031684846101de6001826110cd565b8181106101ed576101ed6110e6565b90506060020160400160208101906102059190611097565b6001600160a01b03161415610247565b6102226020890189611097565b6001600160a01b031661023b60408a0160208b01611097565b6001600160a01b031614155b156102655760405163c4c321d160e01b815260040160405180910390fd5b60016002555f61027860208a018a611097565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa1580156102bc573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102e091906110fa565b6001549091506001600160a01b031663d8eabcb88a8a8a8a6103086040850160208601611097565b8b8b60405160200161031c93929190611126565b6040516020818303038152906040526040518663ffffffff1660e01b815260040161034b9594939291906111f7565b60408051808303815f875af1158015610366573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061038a919061129a565b505f905061039b60208b018b611097565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa1580156103df573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061040391906110fa565b9050818111610412575f61041c565b61041c82826110cd565b92508383101561044e5760405163c7cdcdad60e01b815260048101849052602481018590526044015b60405180910390fd5b5f60025580156104795761047961046860208c018c611097565b5f546001600160a01b031683610748565b6001600160a01b0389167fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b36104b160208d018d611097565b6104c160408e0160208f01611097565b604080516001600160a01b039384168152929091166020830152810186905260600160405180910390a25050979650505050505050565b6001546001600160a01b0316331415806105155750600254600114155b1561053357604051630d84beff60e31b815260040160405180910390fd5b5f806105418385018561132a565b6040516370a0823160e01b815230600482015291935091505f906001600160a01b038416906370a0823190602401602060405180830381865afa15801561058a573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105ae91906110fa565b9050825f5b8351811015610610576105e08482815181106105d1576105d16110e6565b6020026020010151868561082d565b92508381815181106105f4576105f46110e6565b60209081029190910101516040015194508491506001016105b3565b506040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610655573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061067991906110fa565b9050878110156106a65760405163ba0e3cc360e01b81526004810182905260248101899052604401610445565b6001546106be9083906001600160a01b03168a610d10565b5050505050505050565b6003546001600160a01b0316331415806106eb57506003546001600160a01b0316155b806106f95750600254600114155b1561071757604051630d84beff60e31b815260040160405180910390fd5b5f8085136107255783610727565b845b600454909150610741906001600160a01b03163383610748565b5050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f928392908716916107a39190611425565b5f604051808303815f865af19150503d805f81146107dc576040519150601f19603f3d011682016040523d82523d5f602084013e6107e1565b606091505b509150915081158061080f575080511580159061080f57508080602001905181019061080d9190611440565b155b1561074157604051631fa04fcd60e11b815260040160405180910390fd5b5f8115806108505750826001600160a01b031684604001516001600160a01b0316145b1561086e5760405163c4c321d160e01b815260040160405180910390fd5b60408085015190516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156108b6573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108da91906110fa565b90505f85604001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03610a16578551600380546001600160a01b039283166001600160a01b0319918216811790925560048054938916939091169290921790915563128acb08308387816109615773fffd8963efd1fc6a506488495d951d5263988d25610968565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af11580156109cf573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109f3919061129a565b5050600380546001600160a01b0319908116909155600480549091169055610c90565b856020015160ff16600103610a9f5785516040516378a051ad60e11b8152600481018690526001600160a01b0387811660248301529091169063f140a35a906044015b602060405180830381865afa158015610a74573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a9891906110fa565b9250610bf8565b856020015160ff16600203610ae6578551604051630ea099c160e01b8152600481018690526001600160a01b03878116602483015290911690630ea099c190604401610a59565b856020015160ff16600303610bdf575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610b36573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b5a9190611475565b50915091505f8084610b7f57826001600160701b0316846001600160701b0316610b94565b836001600160701b0316836001600160701b03165b90925090505f610ba6896103e56114c1565b905080610bb5846103e86114c1565b610bbf91906114d8565b610bc983836114c1565b610bd391906114eb565b97505050505050610bf8565b60405163c4c321d160e01b815260040160405180910390fd5b610c0685875f015186610748565b5f8082610c1457845f610c17565b5f855b895160405163022c0d9f60e01b81526004810184905260248101839052306044820152608060648201525f60848201529294509092506001600160a01b03169063022c0d9f9060a4015f604051808303815f87803b158015610c77575f80fd5b505af1158015610c89573d5f803e3d5ffd5b5050505050505b60408087015190516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015610cd8573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cfc91906110fa565b610d0691906110cd565b9695505050505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610d6991611425565b5f604051808303815f865af19150503d805f8114610da2576040519150601f19603f3d011682016040523d82523d5f602084013e610da7565b606091505b5091509150811580610dd55750805115801590610dd5575080806020019051810190610dd39190611440565b155b15610df357604051631fa04fcd60e11b815260040160405180910390fd5b825f03610e01575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610e589190611425565b5f604051808303815f865af19150503d805f8114610e91576040519150601f19603f3d011682016040523d82523d5f602084013e610e96565b606091505b50909250905081158061080f575080511580159061080f57508080602001905181019061080d9190611440565b6001600160a01b0381168114610ed7575f80fd5b50565b5f8060408385031215610eeb575f80fd5b8235610ef681610ec3565b946020939093013593505050565b5f805f805f805f878903610140811215610f1c575f80fd5b60a0811215610f29575f80fd5b5087965060a0880135610f3b81610ec3565b955060c0880135945060e0880135935061010088013567ffffffffffffffff80821115610f66575f80fd5b818a0191508a601f830112610f79575f80fd5b813581811115610f87575f80fd5b8b6020606083028501011115610f9b575f80fd5b602083019550809450505050610120880135905092959891949750929550565b5f8083601f840112610fcb575f80fd5b50813567ffffffffffffffff811115610fe2575f80fd5b602083019150836020828501011115610ff9575f80fd5b9250929050565b5f805f60408486031215611012575f80fd5b83359250602084013567ffffffffffffffff81111561102f575f80fd5b61103b86828701610fbb565b9497909650939450505050565b5f805f806060858703121561105b575f80fd5b8435935060208501359250604085013567ffffffffffffffff81111561107f575f80fd5b61108b87828801610fbb565b95989497509550505050565b5f602082840312156110a7575f80fd5b81356110b281610ec3565b9392505050565b634e487b7160e01b5f52601160045260245ffd5b818103818111156110e0576110e06110b9565b92915050565b634e487b7160e01b5f52603260045260245ffd5b5f6020828403121561110a575f80fd5b5051919050565b803560ff81168114611121575f80fd5b919050565b6001600160a01b038481168252604060208084018290528382018590525f9260609182860188865b8981101561119a57813561116181610ec3565b8516835260ff611172838601611111565b16848401528682013561118481610ec3565b851683880152918501919085019060010161114e565b50909a9950505050505050505050565b5f5b838110156111c45781810151838201526020016111ac565b50505f910152565b5f81518084526111e38160208601602086016111aa565b601f01601f19169290920160200192915050565b5f610120873561120681610ec3565b6001600160a01b03908116845260208901359061122282610ec3565b908116602085015260408901359061123982610ec3565b908116604085015260608901359061125082610ec3565b166060840152608088810135908401526001600160a01b03871660a08401528560c08401528460e08401528061010084015261128e818401856111cc565b98975050505050505050565b5f80604083850312156112ab575f80fd5b505080516020909101519092909150565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff811182821017156112f3576112f36112bc565b60405290565b604051601f8201601f1916810167ffffffffffffffff81118282101715611322576113226112bc565b604052919050565b5f80604080848603121561133c575f80fd5b833561134781610ec3565b925060208481013567ffffffffffffffff80821115611364575f80fd5b818701915087601f830112611377575f80fd5b813581811115611389576113896112bc565b611397848260051b016112f9565b8181528481019250606091820284018501918a8311156113b5575f80fd5b938501935b828510156114145780858c0312156113d0575f80fd5b6113d86112d0565b85356113e381610ec3565b81526113f0868801611111565b878201528786013561140181610ec3565b81890152845293840193928501926113ba565b508096505050505050509250929050565b5f82516114368184602087016111aa565b9190910192915050565b5f60208284031215611450575f80fd5b815180151581146110b2575f80fd5b80516001600160701b0381168114611121575f80fd5b5f805f60608486031215611487575f80fd5b6114908461145f565b925061149e6020850161145f565b9150604084015163ffffffff811681146114b6575f80fd5b809150509250925092565b80820281158282048414176110e0576110e06110b9565b808201808211156110e0576110e06110b9565b5f8261150557634e487b7160e01b5f52601260045260245ffd5b50049056fea2646970667358221220900aea9ad1a7b686b2de1b7bf6e9dcf2c67f5b38680bb0adda9f65a1a2b0b9ac64736f6c63430008180033"
