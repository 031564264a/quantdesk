"""fb_liq_morpho_unichain：Unichain の Morpho Blue（0x8f5ae9cd…140a）の清算を、元手なし・同じ取引の中で担保を Uniswap v4 の PoolManager で 1〜3 段に売って返す形で試算する paper の単位。

本番の送信はまだ 1 回も無い。作り手：builder-fable-pc（2026-12-23）。この単位は鍵を持たず送信もしない。
まねた相手（稼ぎ手 earner-fable-pc と作り手が 12-23 に公開ノードの受領書・入力で確認）：
  契約 0xa8fcef0f8959befccd10060df57e51fad3fb44cc（送り主 0xe15aa18ec20a2bd677e3dae67256f5cbe2c6f16a、関数 0x9c41f288。12-05 の値下がりの 9 件のうち 6 件）：
    0x7c0b5014b8fa08044a62244415d2891c248888b426da556ae9751c9ea0605434（ブロック 65,675,670。返済 1,020.637274 USDC・担保 0.02251966 WBTC
      → native ETH（fee 500・tickSpacing 10・hooks なし）→ USDC（500・10）を v4 の PoolManager 0x1f984000…0004 で売り 1,051.209771 USDC、残り +30.572497 USDC。ガス 453,193・0.000154 ETH）
    0x4c5b9ed7f3e56995b007b58273d1d2009c6a1de0dbbac72c2642663c13342d44（65,676,005。返済 394.714864 USDC、残り +10.603704 USDC）
    0x2a2067d8831dd60baf4b01a3c822d453258067c1ebec7888a3145297c4f49f2b（weETH → ETH（100・1）→ USDC（3000・60）。塵）
  契約 0x27c52abeea146737c72e699d0dacdc1cb9e29cec：0x32ed948a645cfa4f5133a5b8ddd9e9946583d7a7324fc5bf60166f8c65e71dca（wstETH → USDC を v4 の fee 2700 のプールで直に。塵。この fee の道は下の道に無い）
  ほかの呼び手：0xa71af9c8c247ebea08b28fdbc5adf83efce85686（1 件）
再現（12-23、公開ノード onfinality・drpc、この契約のコードを仮の番地に置いた eth_call、相手と同じ持分・同じ道）：
  0x7c0b5014… の 1 つ前のブロック 65,675,669 → +30.483846 USDC（相手 +30.572497。差は 1 ブロックの利息と値段）。0x4c5b9ed7… の 1 つ前 65,676,004 → +10.603704 USDC（相手と同じ）。
  どちらも 10〜14 ブロック前は「position is healthy」＝相手は割れてから 9 ブロック以内（約 9 秒）に取った。速さを競う相手。この単位は 30 秒おき＋割れる寸前は 1 秒おきなので、負ける回が多い見込み。
  直の道（WBTC → USDC 500・10）は BadRoute（プールが無いか売り切れない）、（3000・60）は SwapShort（645 ＜ 返済 1,020）。ETH を挟む 2 段だけが黒字。
市場は小さい（12-23：WBTC/USDC の借入 17.6 千ドル・WETH/USDC 10.3 千ドル・ほかは 50 ドル未満）。値下がりの日だけの相手で、1 件の残りは 10〜30 ドル。
健全度だけで「取れる」と数えない：本番と同じ calldata の eth_call（state override）で、売った後の残りからガス代を引いてプラスのときだけ機会に数える。
健全度は、市場の前の更新からの利息を足して見る。借り手は健全度 1.1 未満だけ毎回、残りは 5 分に 1 回読む。
割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import re
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_morpho_unichain"
CHAIN = "unichain"
RELAY = "http://127.0.0.1:8545/paper/unichain"

MORPHO = "0x8f5ae9cddb9f68de460c77730b018ae7e04a140a"      # getCode 15,583 バイト（ほかのチェーンと同じ Morpho Blue）
MANAGER = "0x1f98400000000000000000000000000000000004"     # Uniswap v4 の PoolManager（相手の受領書の Swap の印の番地）
WETH = "0x4200000000000000000000000000000000000006"
USDC = "0x078d782b760474a361dda0af3839290b0ef57ad6"
USDT0 = "0x9151434b16b9763660705744891fa906f660ecc5"
DECIMALS = {USDC: 6, USDT0: 6}                             # 利益（借入の通貨）を残してよい通貨。どちらも 1 ドルとして数える
PRICE_ORACLE = "0xf30bbfdab26b15285a303048b97a7910fa252db5"  # WETH/USDC の市場（0x24ad6142…）の Morpho のオラクル。price() / 1e24 = 1 ETH のドル。ガス代の換算に使う
UNWRAP = 0xFFFFFF                                          # 道の 1 段目に置くと「WETH を native にほどく」（live/Contract.sol）
FEE_TS = ((500, 10), (3000, 60), (100, 1))                 # 相手が使った (fee, tickSpacing)。hooks なしのプールだけ
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
# 12-05 に清算のあった 5 市場と、そのとき清算された借り手（rpc_answers/earner-20261223-2040-morpho-crash-unichain の Liquidate 9 件）。
# 全期間の Borrow はまだ読めていない（公開ノードは eth_getLogs を断る）。単位が中継で、新しい側（scan）と古い側（scan_back）の Borrow から借り手を覚える。
SEEDS = {
    "0x2b3053ca9550fec1ebfe153c6ad0c16b0736c641d777f3f628c60014046f202e": (   # USDC / WBTC 0x927b51f2…（lltv 0.86）
        "0x58df7970864ef6cce2c0a22d68f50120be618032", "0xaa7b75d1cb91b1f261eaae69edc8899da7cc373d", "0xfdf3b3b1cfe5f4967daba1719693d589ba790c1c"),
    "0xcafaa993ba9267ad9d0b3fdbb106b8f40bf00f155234f67888370b9b997fabe6": ("0xb47f11484e19f1914d32fd393b17671221c10f1f",),   # USDC / wstETH 0xc02fe731…
    "0x4fe5a41adcbce8d133823402ead5dafe92e9b5df9086918afe8291e9828f2181": ("0x730515ec27ab0750502abb63753621fbec564103",),   # USDC / weETH 0x7dcc39b4…
    "0x24ad6142b5d61d37d046aaa7f27694e50f6420162ecef1d31e4cc150a506cbaf": ("0xb47f11484e19f1914d32fd393b17671221c10f1f",),   # USDC / WETH
    "0xae4c2c8f12e170497b7282c0c257636546c7dadb56122d18cfae50defb2d6777": (   # USD₮0 / wstETH
        "0x58df7970864ef6cce2c0a22d68f50120be618032", "0xe27ef6e6d8151cc400baf432e929607b80b8a5cf"),
}
SEEDED_TO = 67_279_453         # 12-23 の先頭。単位はここから先の Borrow・Liquidate を読み、古い側は scan_back がさかのぼる

DRY_ADDR = "0x00000000000000000000000000000000000fb0e2"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40
E18, E36 = 10 ** 18, 10 ** 36
MIN_NET_USD = 0.05
MIN_DEBT_USD = 5.0             # これより小さい借金は見張らない（塵）
NEAR_HF = 1.003                # これ未満の借り手が居る間は、1 回の中で 1 秒ごとに読み直す
NEAR_SEC, NEAR_GAP = 24, 1.0
HOT_HF, FULL_EVERY_SEC = 1.1, 300      # 健全度がこれ未満の人だけ毎回読む。全員は 5 分に 1 回
SIM_GAS, GAS_FALLBACK = 3_000_000, 700_000
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS = 10_000, 100, 3, 8
SCAN_EVERY_SEC = 60
BACK_CHUNK, BACK_MIN, BACK_FLOOR = 500_000, 1_000, 1     # 古い側の Borrow のさかのぼり（中継の先のノードが断れば幅を 4 分の 1 にする）。1 回の読みで 1 区間
MC_CHUNK = 200
LADDER_USD = (50, 150, 400, 1000, 2500, 6000)   # 1 回の返済の大きさ（相手は 395〜1,021 ドル）。小さい方から試し、利益が増えなくなったら止める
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
HOP = "(address,uint24,int24)"
S_RUN = sel("liquidate(" + MP + ",address,uint256,uint256," + HOP + "[],uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_PARAMS, S_MKT, S_POS = sel("idToMarketParams(bytes32)"), sel("market(bytes32)"), sel("position(bytes32,address)")
S_PRICE, S_RATE, S_TS = sel("price()"), sel("borrowRateView(" + MP + "," + MK + ")"), sel("getCurrentBlockTimestamp()")
# Borrow(id, caller, onBehalf, receiver, …) は id・onBehalf・receiver が indexed、Liquidate(id, caller, borrower, …) は id・caller・borrower が indexed（12-23 に公開ノードのログで確かめた）
T_BORROW = "0x" + kec(b"Borrow(bytes32,address,address,address,uint256,uint256)").hex()
T_LIQ = "0x" + kec(b"Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)").hex()
REVERTS = {"0x" + sel(s).hex(): k for s, k in (("SwapShort(uint256,uint256)", "sim_revert_swap"), ("NotEnoughProfit(uint256,uint256)", "sim_negative"),
                                               ("BadRoute()", "sim_revert_swap"), ("TokenCallFailed()", "sim_revert_swap"),
                                               ("PoolNotInitialized()", "sim_no_pool"))}      # v4 の PoolManager：その (fee, tickSpacing) のプールが無い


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


def ladder(p):
    """試す大きさ（seizedAssets, repaidShares）を小さい順に。刻み（LADDER_USD）→ 借金を全部 → 担保を全部（担保が足りない人）。"""
    unit = 10 ** DECIMALS[p["mp"][0]]
    out = [(0, p["shares"] * t * unit // p["debt"]) for t in LADDER_USD if t * unit * 10 < p["debt"] * 9]
    return [s for s in out if s[1]] + [(0, p["shares"]), (p["coll"], 0)]


# ---------- 読む ----------

def known(state):
    if "users" not in state:
        state["users"] = {m: sorted(us) for m, us in SEEDS.items()}
    return state["users"]


API, API_CHAIN_ID, API_EVERY_SEC, API_RETRY_SEC, API_PAGES, API_HF = "https://api.morpho.org/graphql", 130, 600, 1800, 3, 1.25
API_Q = """query($c:[Int!],$s:Int){ marketPositions(first:1000, skip:$s, orderBy: BorrowShares, orderDirection: Desc,
  where:{healthFactor_lte:%s, chainId_in:$c}) { items { user{address} market{marketId} } } }""" % API_HF


def refresh_api(state, now, res):
    """古い借り手を Morpho の公開 API からも覚える（bots/fb_liq_morpho_op と同じ問い合わせ。足すだけで、消さない）。
    なぜ：中継の Unichain の提供元は古いログを持たず（12-23 の答え：Archive requests require a personal token）、Borrow のさかのぼりでは古い借り手が見えない。
    API が Unichain を返さない・落ちているときは、エラーに数えず 30 分後にもう一度聞く（見張りは SEEDS と新しい Borrow の分で続ける）。"""
    if now < state.get("api_next", 0):
        return
    try:
        users, n = known(state), 0
        for page in range(API_PAGES):
            j = SESSION.post(API, json={"query": API_Q, "variables": {"c": [API_CHAIN_ID], "s": page * 1000}}, timeout=20).json()
            if j.get("errors") or not j.get("data"):
                raise ValueError(json.dumps(j.get("errors"))[:100])
            items = j["data"]["marketPositions"]["items"]
            for it in items:
                m, who = it["market"]["marketId"].lower(), it["user"]["address"].lower()
                if not (re.fullmatch("0x[0-9a-f]{64}", m) and re.fullmatch("0x[0-9a-f]{40}", who)):
                    continue                                # 12-27：形の違う番地は覚えない（1 つ残ると、次の回から load_markets が毎回例外になる）
                if who not in users.setdefault(m, []):
                    users[m].append(who)
                    n += 1
            if len(items) < 1000:
                break
        state["api_next"], state["api_ok_t"] = now + API_EVERY_SEC, now
        state["api_added"] = state.get("api_added", 0) + n
    except Exception as e:  # noqa: BLE001
        state["api_next"] = now + API_RETRY_SEC
        res["api_note"] = "api:" + str(e)[:100]


def load_markets(state, now):
    """市場の中身（変わらない）を、知らない市場の分だけ読む。"""
    ps = state.setdefault("params", {})
    need = [m for m in known(state) if m not in ps]
    for m, b in zip(need, multicall([(MORPHO, S_PARAMS + bytes.fromhex(m[2:])) for m in need]) if need else []):
        if b and len(b) >= 160:
            v = decode(["address", "address", "address", "address", "uint256"], b[:160])
            ps[m] = [v[0].lower(), v[1].lower(), v[2].lower(), v[3].lower(), v[4]]
    return ps


def eth_usd(state, now):
    c = state.get("eth")
    if c and now - c["t"] < 60:
        return c["p"]
    b = multicall([(PRICE_ORACLE, S_PRICE)])[0]
    p = word(b) / 1e24 if b else 0.0                        # Morpho のオラクルの値段は 1e36 × 10^(6 − 18) 倍
    p = p if 100 < p < 100_000 else 0.0
    if p:
        state["eth"] = {"t": now, "p": p}
    return p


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
    out, hf = [], state.setdefault("hf", {})
    for (m, x), b in zip(pairs, r[1 + 2 * n:]):
        if not b or len(b) < 96 or m not in mk or not px.get(m):
            continue
        shares, coll = word(b, 1), word(b, 2)
        if not shares or not coll:
            hf[x + m] = 99.0                                  # 借金なし（次に全員を読むときまで外す）
            continue
        p = {"key": x + m, "market": m, "user": x, "mp": ps[m], "shares": shares, "coll": coll, "tba": mk[m][2], "tbs": mk[m][3], "last": mk[m][4],
             "rate": kept.get(m, 0), "limit": limit_of(coll, px[m], ps[m][4])}
        p["debt"] = debt_of(shares, with_interest(p["tba"], p["rate"], ts - p["last"]), p["tbs"])
        p["raw_debt"] = debt_of(shares, p["tba"], p["tbs"])
        p["hf"] = p["limit"] / max(p["debt"], 1)
        hf[p["key"]] = round(min(p["hf"], 99.0), 4)
        out.append(p)
    return ts, out


def routes(state, now, coll, loan):
    """担保 → 借入の通貨の道（v4・hooks なし）。1 段は [受け取る通貨, fee, tickSpacing]。native ETH（番地 0）を挟む 2 段（相手の形）が先、直の道が後。
    担保が WETH のときは、まず native にほどいてから売る（v4 の ETH のプールは native）。プールが無い道は試算が BadRoute で落ちるだけ。"""
    if coll == WETH:
        rs = [[[ZERO, UNWRAP, 0], [loan, f, t]] for f, t in FEE_TS]
    else:
        rs = [[[ZERO, f1, t1], [loan, f2, t2]] for f2, t2 in FEE_TS[:2] for f1, t1 in FEE_TS]
    return rs + [[[loan, f, t]] for f, t in FEE_TS[:2]]


# ---------- 試算 ----------

def liq_data(p, seized, shares, route, min_profit):
    """本番で送るのと同じ calldata（live/Contract.sol の liquidate）。"""
    return S_RUN + encode([MP, "address", "uint256", "uint256", HOP + "[]", "uint256"],
                          [tuple(p["mp"]), p["user"], seized, shares, [tuple(h) for h in route], min_profit])


def dry_override():
    """仮のアドレスに本番用の契約のコードを置く。slot 0 = owner、1 = Morpho、2 = PoolManager、3 = WETH。"""
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(i): "0x" + pad(a).hex() for i, a in enumerate((DRY_OWNER, MORPHO, MANAGER, WETH))}}}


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


def evaluate(state, res, p, head, now, eth):
    loan, coll = p["mp"][0], p["mp"][1]
    row = {"user": p["user"], "market": p["market"][:10], "hf": round(p["hf"], 6), "debt_usd": round(usd(loan, p["debt"]), 2), "by_interest": int(p["raw_debt"] <= p["limit"])}
    res["candidates"].append(row)
    res["opportunities"] += 1
    if not eth:                                             # ガス代をドルに直せない回は、費用 0 の黒字にしない
        row["result"] = "price_unreliable"
        return fail(res, "price_unreliable")
    rs = routes(state, now, coll, loan)
    if not rs:
        row["result"] = "no_route"
        return fail(res, "no_route")
    kinds = {}
    best = best_size(p, rs, kinds)
    if not best:
        # プールが無い道は数に入れない（道の半分はプールが無い）。売り場まで行って落ちた理由を先に取る
        k = next((x for x in ("sim_revert_swap", "sim_negative", "sim_revert_protocol") if x in kinds), "no_route")
        row["result"] = k
        return fail(res, k)
    profit, seized, shares, r, row["sims"] = best
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(p, seized, shares, r, 1).hex()}
    try:
        gas = int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16)
    except Exception:  # noqa: BLE001
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    cost = gas * int(rpc("eth_gasPrice", []), 16) / E18 * eth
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
        res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Unichain の Morpho の清算 {p['user'][:10]} 純益 {net:.3f} ドル",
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


def scan_back(state, res):
    """古い側の Borrow を 1 区間だけさかのぼって、借り手を覚える（SEEDED_TO より前の Borrow は読んでいない）。断られたら幅を 4 分の 1 にして次の回に。"""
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
        fail(res, rpc_kind(e), "back:" + msg[:110])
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
        scan_back(state, res)
    ps = load_markets(state, now)
    eth = eth_usd(state, now)                                # 12-27：読めない（0）回も健全度の見張りは続け、黒字の判定だけ止める（evaluate）。前はここで回ごと終わっていた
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
            evaluate(state, res, p, head, now, eth)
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
    refresh_api(state, now, res)                             # 12-27：API（1 ページ 20 秒まで待つ）は試算の後に引く。前は先に引いていて、遅い回は割れた人の試算もその分遅れた
    close = sorted(rows, key=lambda p: p["hf"])[:5]
    res.update({"watching": len(state.get("watched", [])), "read": n_read, "full": int(full), "liquidatable": len(bad), "looks": looks, "eth_usd": round(eth, 2),
                "race_cum": state.get("race_cum"), "last_takes": (state.get("takes") or [])[-5:], "episodes": dict(list(eps.items())[-5:]),
                "n_known": sum(len(x) for x in known(state).values()), "api_added": state.get("api_added", 0), "api_ok_t": state.get("api_ok_t"), "n_markets": len([m for m in known(state) if m in ps and ps[m][0] in DECIMALS]),
                "nearest": [{"user": p["user"], "market": p["market"][:10], "hf": round(p["hf"], 5), "debt_usd": round(usd(p["mp"][0], p["debt"]), 2),
                             "next_cross_sec": cross_in(p, ts)} for p in close],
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
RUNTIME = "0x60806040526004361061007c575f3560e01c806391dd73461161004c57806391dd734614610121578063cf7ea1961461014d578063d8fbc8331461016c578063f00dcc761461018b575f80fd5b80633fc8cef314610087578063481c6a75146100c35780637a4e4ecf146100e25780638da5cb5b14610103575f80fd5b3661008357005b5f80fd5b348015610092575f80fd5b506003546100a6906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b3480156100ce575f80fd5b506002546100a6906001600160a01b031681565b3480156100ed575f80fd5b506101016100fc36600461105a565b6101b8565b005b34801561010e575f80fd5b505f546100a6906001600160a01b031681565b34801561012c575f80fd5b5061014061013b3660046110c9565b610281565b6040516100ba9190611155565b348015610158575f80fd5b5061010161016736600461116e565b6106cd565b348015610177575f80fd5b506001546100a6906001600160a01b031681565b348015610196575f80fd5b506101aa6101a53660046111b6565b610a13565b6040519081526020016100ba565b5f546001600160a01b031633146101e2576040516330cd747160e01b815260040160405180910390fd5b6001600160a01b038216610266575f80546040516001600160a01b039091169083908381818185875af1925050503d805f811461023a576040519150601f19603f3d011682016040523d82523d5f602084013e61023f565b606091505b505090508061026157604051631fa04fcd60e11b815260040160405180910390fd5b505050565b5f5461027d9083906001600160a01b031683610da4565b5050565b6002546060906001600160a01b0316331415806102a15750600454600214155b156102bf57604051630d84beff60e31b815260040160405180910390fd5b5f8080806102cf868801886113c3565b929650909450925090508383835b8351811015610514575f8482815181106102f9576102f9611422565b6020026020010151905062ffffff8016816020015162ffffff1614806103335750836001600160a01b0316815f01516001600160a01b0316145b156103515760405163c4c321d160e01b815260040160405180910390fd5b5f815f01516001600160a01b0316856001600160a01b03161090505f336001600160a01b031663f3cd914c6040518060a0016040528085610393578651610395565b895b6001600160a01b03168152602001856103ae57896103b1565b86515b6001600160a01b0316815260208781015162ffffff168183015260408089015160020b818401525f60609384015280519283019052861515825281016103f68a61144a565b81526020018661041a5773fffd8963efd1fc6a506488495d951d5263988d25610421565b6401000276a45b6001600160a01b03168152506040518363ffffffff1660e01b815260040161044a929190611464565b6020604051808303815f875af1158015610466573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061048a91906114e8565b90505f808361049e5782608084901d6104a5565b608083901d835b915091505f82600f0b1215806104cc5750866104c0836114ff565b6001600160801b031614155b806104da57505f81600f0b13155b156104f85760405163c4c321d160e01b815260040160405180910390fd5b93519650506001600160801b03909216935050506001016102dd565b506001600160a01b03861661058c57336001600160a01b03166311da60b4866040518263ffffffff1660e01b815260040160206040518083038185885af1158015610561573d5f803e3d5ffd5b50505050506040513d601f19601f8201168201806040525081019061058691906114e8565b5061064e565b604051632961046560e21b81526001600160a01b0387166004820152339063a5841194906024015f604051808303815f87803b1580156105ca575f80fd5b505af11580156105dc573d5f803e3d5ffd5b505050506105eb863387610da4565b336001600160a01b03166311da60b46040518163ffffffff1660e01b81526004016020604051808303815f875af1158015610628573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061064c91906114e8565b505b604051630b0d9c0960e01b81526001600160a01b0383166004820152306024820152604481018290523390630b0d9c09906064015f604051808303815f87803b158015610699575f80fd5b505af11580156106ab573d5f803e3d5ffd5b5050505060405180602001604052805f81525096505050505050505b92915050565b6001546001600160a01b0316331415806106ea5750600454600114155b1561070857604051630d84beff60e31b815260040160405180910390fd5b5f80806107178486018661152c565b6040516370a0823160e01b815230600482015292955090935091505f906001600160a01b038516906370a0823190602401602060405180830381865afa158015610763573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061078791906114e8565b90505f62ffffff8016835f815181106107a2576107a2611422565b60200260200101516020015162ffffff160361088e576003546001600160a01b03868116911614158061080357505f6001600160a01b0316835f815181106107ec576107ec611422565b60200260200101515f01516001600160a01b031614155b8061080f575060028351105b1561082d5760405163c4c321d160e01b815260040160405180910390fd5b600354604051632e1a7d4d60e01b8152600481018490526001600160a01b0390911690632e1a7d4d906024015f604051808303815f87803b158015610870575f80fd5b505af1158015610882573d5f803e3d5ffd5b505050505f9450600190505b815f036108ae5760405163c4c321d160e01b815260040160405180910390fd5b60026004819055546040516001600160a01b03909116906348c89491906108df90889086908690899060200161158a565b6040516020818303038152906040526040518263ffffffff1660e01b815260040161090a9190611155565b5f604051808303815f875af1158015610925573d5f803e3d5ffd5b505050506040513d5f823e601f3d908101601f1916820160405261094c9190810190611611565b50600160049081556040516370a0823160e01b815230918101919091525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561099a573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109be91906114e8565b9050888110156109f05760405163ba0e3cc360e01b815260048101829052602481018a90526044015b60405180910390fd5b600154610a089086906001600160a01b03168b610e90565b505050505050505050565b5f80546001600160a01b03163314610a3e576040516330cd747160e01b815260040160405180910390fd5b60045415610a5f57604051633ef3337560e01b815260040160405180910390fd5b821580610a6c5750600383115b80610ac65750610a7f60208901896116a0565b6001600160a01b03168484610a956001826116bb565b818110610aa457610aa4611422565b610aba92602060609092020190810191506116a0565b6001600160a01b031614155b80610ae557505f610ada60208a018a6116a0565b6001600160a01b0316145b15610b035760405163c4c321d160e01b815260040160405180910390fd5b60016004555f610b1660208a018a6116a0565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610b5a573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b7e91906114e8565b6001549091506001600160a01b031663d8eabcb88a8a8a8a610ba660408501602086016116a0565b8f5f016020810190610bb891906116a0565b8c8c604051602001610bcd94939291906116ce565b6040516020818303038152906040526040518663ffffffff1660e01b8152600401610bfc95949392919061175f565b60408051808303815f875af1158015610c17573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c3b9190611802565b505f9050610c4c60208b018b6116a0565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610c90573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cb491906114e8565b9050818111610cc3575f610ccd565b610ccd82826116bb565b925083831015610cfa5760405163c7cdcdad60e01b815260048101849052602481018590526044016109e7565b5f6004558015610d2557610d25610d1460208c018c6116a0565b5f546001600160a01b031683610da4565b6001600160a01b0389167fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b3610d5d60208d018d6116a0565b610d6d60408e0160208f016116a0565b604080516001600160a01b039384168152929091166020830152810186905260600160405180910390a25050979650505050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610dff9190611824565b5f604051808303815f865af19150503d805f8114610e38576040519150601f19603f3d011682016040523d82523d5f602084013e610e3d565b606091505b5091509150811580610e6b5750805115801590610e6b575080806020019051810190610e69919061183f565b155b15610e8957604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610ee991611824565b5f604051808303815f865af19150503d805f8114610f22576040519150601f19603f3d011682016040523d82523d5f602084013e610f27565b606091505b5091509150811580610f555750805115801590610f55575080806020019051810190610f53919061183f565b155b15610f7357604051631fa04fcd60e11b815260040160405180910390fd5b825f03610f81575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610fd89190611824565b5f604051808303815f865af19150503d805f8114611011576040519150601f19603f3d011682016040523d82523d5f602084013e611016565b606091505b509092509050811580610e6b5750805115801590610e6b575080806020019051810190610e69919061183f565b6001600160a01b0381168114611057575f80fd5b50565b5f806040838503121561106b575f80fd5b823561107681611043565b946020939093013593505050565b5f8083601f840112611094575f80fd5b50813567ffffffffffffffff8111156110ab575f80fd5b6020830191508360208285010111156110c2575f80fd5b9250929050565b5f80602083850312156110da575f80fd5b823567ffffffffffffffff8111156110f0575f80fd5b6110fc85828601611084565b90969095509350505050565b5f5b8381101561112257818101518382015260200161110a565b50505f910152565b5f8151808452611141816020860160208601611108565b601f01601f19169290920160200192915050565b602081525f611167602083018461112a565b9392505050565b5f805f60408486031215611180575f80fd5b83359250602084013567ffffffffffffffff81111561119d575f80fd5b6111a986828701611084565b9497909650939450505050565b5f805f805f805f8789036101408112156111ce575f80fd5b60a08112156111db575f80fd5b5087965060a08801356111ed81611043565b955060c0880135945060e0880135935061010088013567ffffffffffffffff80821115611218575f80fd5b818a0191508a601f83011261122b575f80fd5b813581811115611239575f80fd5b8b602060608302850101111561124d575f80fd5b602083019550809450505050610120880135905092959891949750929550565b634e487b7160e01b5f52604160045260245ffd5b6040516060810167ffffffffffffffff811182821017156112a4576112a461126d565b60405290565b604051601f8201601f1916810167ffffffffffffffff811182821017156112d3576112d361126d565b604052919050565b803562ffffff811681146112ed575f80fd5b919050565b8035600281900b81146112ed575f80fd5b5f82601f830112611312575f80fd5b8135602067ffffffffffffffff82111561132e5761132e61126d565b61133c818360051b016112aa565b8281526060928302850182019282820191908785111561135a575f80fd5b8387015b858110156113b65781818a031215611374575f80fd5b61137c611281565b813561138781611043565b81526113948287016112db565b8682015260406113a58184016112f2565b90820152845292840192810161135e565b5090979650505050505050565b5f805f80608085870312156113d6575f80fd5b84356113e181611043565b93506020850135925060408501359150606085013567ffffffffffffffff81111561140a575f80fd5b61141687828801611303565b91505092959194509250565b634e487b7160e01b5f52603260045260245ffd5b634e487b7160e01b5f52601160045260245ffd5b5f600160ff1b820161145e5761145e611436565b505f0390565b5f61012060018060a01b0380865116845280602087015116602085015262ffffff6040870151166040850152606086015160020b60608501528060808701511660808501528451151560a0850152602085015160c08501528060408601511660e085015250806101008401526114df8184015f815260200190565b95945050505050565b5f602082840312156114f8575f80fd5b5051919050565b5f81600f0b6f7fffffffffffffffffffffffffffffff19810361152457611524611436565b5f0392915050565b5f805f6060848603121561153e575f80fd5b833561154981611043565b9250602084013561155981611043565b9150604084013567ffffffffffffffff811115611574575f80fd5b61158086828701611303565b9150509250925092565b5f6080820160018060a01b0380881684526020876020860152604087604087015260606080606088015284885180875260a08901915060208a0196505f5b818110156115ff5787518051881684528681015162ffffff168785015285015160020b8584015296850196918301916001016115c8565b50909c9b505050505050505050505050565b5f60208284031215611621575f80fd5b815167ffffffffffffffff80821115611638575f80fd5b818401915084601f83011261164b575f80fd5b81518181111561165d5761165d61126d565b611670601f8201601f19166020016112aa565b9150808252856020828501011115611686575f80fd5b611697816020840160208601611108565b50949350505050565b5f602082840312156116b0575f80fd5b813561116781611043565b818103818111156106c7576106c7611436565b5f606080830160018060a01b03808916855260208189166020870152604060606040880152838885526080880190508994505f5b8981101561174f57853561171581611043565b8516825262ffffff6117288786016112db565b16848301526117388387016112f2565b60020b828401529486019490860190600101611702565b509b9a5050505050505050505050565b5f610120873561176e81611043565b6001600160a01b03908116845260208901359061178a82611043565b90811660208501526040890135906117a182611043565b90811660408501526060890135906117b882611043565b166060840152608088810135908401526001600160a01b03871660a08401528560c08401528460e0840152806101008401526117f68184018561112a565b98975050505050505050565b5f8060408385031215611813575f80fd5b505080516020909101519092909150565b5f8251611835818460208701611108565b9190910192915050565b5f6020828403121561184f575f80fd5b81518015158114611167575f80fdfea2646970667358221220eec74dcbfe081e8ac0211a3eed81ab87e474b6622e389842fe205b867025e93664736f6c63430008180033"
