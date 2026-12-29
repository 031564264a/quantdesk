"""fb_liq_comp2_small_arb：Arbitrum の古い Compound v2 型 3 つ（Hundred・WePiggy・CREAM）（Compound v2 型の貸し借り）の清算を、元手なしの 1 取引で取る単位。paper。

作り手：earner（Claude Opus 5.6、2026-12-24〜25、型 × チェーンの表の番号 4）。鍵なし・送信なし。送るのは live/ai_live.py だけ（共有の実行契約 live/shared/Executor.sol に手順を渡す）。
まねた相手：元の勝者（同じ型・別のチェーン）：Base の 0x6039b010413ee82c3a7d012e93f57604247e7403（元の単位 bots/fb_liq_comp2_base_fd68、取引 0x80b5e8fa… の清算。元手なし）、
  zkSync の Venus の 0xec06c27b382807acfbfe58652eadb74008c15169（元の単位 bots/fb_liq_venus_zksync、取引 0xbb434cc2ecf0576233b0b90f9fb1053aabbb6019237825f3c6be01c5b2a8033c）。
  このチェーンでの過去の勝者は未確認（ログの広い読みは単位の中でさかのぼる）。
市場：借金は Hundred 約 3.4 万・WePiggy 約 0.78 万・CREAM 約 0.14 万ドル（12-24）。hWBTC の借金 2.1 万ドルは現金 0 の市場。ETH そのものの市場（hETH・pETH）は共有の契約が ETH を受け取れないので外した（markets_skipped）。
期待値：返済 100 ドルにつき 約 7 ドル（報奨 8% から手数料を引いた計算。未実現）。1 件は数ドル〜数百ドルの返済。
うまくいっている印：shortfall_accounts が増えた回に opportunities と sim_positive_step が出る。candidates の net_usd がプラス。
だめな印：shortfall_accounts が多いのに dust_skipped・sim_revert だけ（担保の空な不良債権）。errors が毎回。
待っている出来事：値下がりと、利息が積もって割れる時。最後に起きた清算の日時は未確認（単位が動くと last_takes に出る）。
一度きり：いいえ（借金がある限り、値動きと利息で割れる）。
しくみ：借りた額が担保 × 担保率を超えた口座は、だれでも借金の closeFactor まで返して、返した額 × 報奨の担保を受け取れる。
  1 取引：借りたい通貨を借りる（貸し手か、道に使わない池の flash）→ liquidateBorrow → 受け取った cToken を redeem → 担保を池で売る → 返す → 残りは換金できるお金。
  古い型は失敗しても番号を返すだけなので、次の redeem・売り・返済が成り立たずに全部取り消しになる。
やること：借入・清算のログで借り手を集める → getAccountLiquidity で割れた人 → 借金 × 担保 × 額 × 道を、本番と同じ calldata の eth_call で比べる → ガスの後プラスを数える。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_comp2_small_arb"
CHAIN = "arbitrum"
RELAY = "http://127.0.0.1:8545/paper/arbitrum"
# 無いチェーンは None（仮の置き場所の契約でまとめて読む）
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
# Comptroller（市場の一覧・値段の係・上限・報奨はここから読む）
COMPTROLLERS = ("0x0f390559f258eb8591c8e31cf0905e97cf36ace2", "0xaa87715e858b482931eb2f6f92e504571588390b", "0xbadac56c9aca307079e8b8fc699987aac89813ee")
# 同じ取引で現金に戻せない担保（LP・GM）の市場
SKIP_MARKETS = ()
# ラップした native
WNATIVE = "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"
# 利益を残してよいお金 → (桁, 1 ドルなら 1・値段の係で読むなら 0)
CASH = {
    "0xaf88d065e77c8cc2239327c5edb3a432268e5831": (6, 1),
    "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9": (6, 1),
    "0x82af49447d8a07e3bd95bd0d56f35241523fbab1": (18, 0),
    "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8": (6, 1),
    "0xda10009cbd5d07dd0cecc66161fc93d7c9000da1": (18, 1),
}
# 値段の係がドル建てでない時、ドルに直すために使うドルの市場と桁
USD_REF = None
NATIVE_USD = 0
# 道の途中にはさむ通貨
MIDS = ("0x82af49447d8a07e3bd95bd0d56f35241523fbab1", "0xaf88d065e77c8cc2239327c5edb3a432268e5831", "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9")
# 池の工場（12-24 に getPool・getPair で実際の池と残高を確かめた）
FACTORIES = (
    ("v3", "0x1f98431c8ad98523631ae4a59f267346ea31f984", "uint24", (100, 500, 3000)),
    ("v3", "0x0bfbcf9fa4f9c56b0f40a671ad40e0805a091865", "uint24", (100, 500, 2500)),
)
# 貸し手（型・番地・手数料 bps・通貨ごとの置き場）。無ければ池の flash を使う
FLASH = (
    ("morpho", "0x6c247b1f6182318877311737bac0844baa518f5e", 0, None),
    ("aave", "0x794a61358d6845594f94dc1db02a252b5b4814ad", 5, {"0x82af49447d8a07e3bd95bd0d56f35241523fbab1": "0xe50fa9b3c56ffb159cb0fca61f5c9d750e8128c8", "0xaf88d065e77c8cc2239327c5edb3a432268e5831": "0x724dc807b04555b71ed48a6896b6f41593b8c637", "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9": "0x6ab707aca953edaefbc4fd23ba73294241490620", "0x2f2a2543b76a4166549f7aab2e75bef0aefc5b0f": "0x078f358208685046a11c85e8ad32895ded33a249", "0x912ce59144191c1204e64559fe8253a0e49e6548": "0x6533afac2e7bccb20dca161449a13a32d391fb00", "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8": "0x625e7708f30ca75bfd92586e17077590c60eb4cd", "0xda10009cbd5d07dd0cecc66161fc93d7c9000da1": "0x82e64f49ed5ec1bc6e43dad4fc8af9bb3a2312ee"}),
)
# True＝PaperExecutor（paper の試算だけ）、False＝共有の実行契約そのもの
EXT = False
# 依頼（intents）を出すか
LIVE = True
# L1 に載せる分の見積もり
L1_USD = 0.0
LOG_CHUNK = 1_000_000
FWD_CHUNKS = 3
BACK_CHUNKS = 4
# 借り手をさかのぼって集める下限のブロック
BACK_FLOOR = 3_000_000
# 余りがこれ未満の口座は毎回見る（値段の係の単位）
HOT_LIQ = 30
# 最初から見る借り手（12-24 に読んだもの）
SEEDS = ()
CHUNK = 100

DRY_ADDR = "0x00000000000000000000000000000000000fb1e4"      # 仮の置き場所（実行契約が未デプロイでも試せる）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"
ZERO = "0x" + "0" * 40
E18, MAX = 10 ** 18, 2 ** 256 - 1
MIN_NET_USD = 0.05
MIN_REPAY_USD = 0.5                                          # これ未満の返済は見ない（取り分が数セント）
GAS_FALLBACK, SIM_GAS = 1_300_000, 8_000_000
SIZES = (100, 50, 20, 5)                                     # 返済額：上限に対する %。薄い池では小口だけが黒字になる
MAX_USERS, MAX_TRY, MAX_ROUTES, STEP_BUDGET_SEC = 6, 24, 5, 100
MARKETS_TTL, ROUTES_TTL, FULL_EVERY_SEC = 6 * 3600, 3 * 3600, 600
SKIP_DUST_SEC, SKIP_FAIL_SEC, RESEND_SEC = 6 * 3600, 900, 30
MAX_BORROWERS, MIN_CHUNK, ADDR_PER_CALL = 4000, 50, 10
UNREAD_SEC, NEW_N = 60, 25                                    # 12-27：値段か建玉が読めなかっただけの人の休み（続くたびに倍）と、ログで見つけたばかりの人を 1 回に読む人数
SLOW_N, SLOW_MIN = 3, 5_000                                   # ログの時間切れがこの回数続いたら幅を半分に。時間切れでは SLOW_MIN より狭めない
ACC_CHUNK, CHUNK_UP_OK = 25, 20                               # 口座の健全度は 1 人が重いので少しずつ。ログの幅は、続けて読めた回数がこれに届いたら倍に戻す
SQRT_MIN, SQRT_MAX = 4295128740, 1461446703485210103287273052203988822378723970341
SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


STEP = "(address,address,address,uint256,bytes)"
S_RUN = sel(f"run({STEP}[],address,uint256,address[])")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
T_BORROW = "0x" + kec(b"Borrow(address,uint256,uint256,uint256)").hex()
T_LIQ = "0x" + kec(b"LiquidateBorrow(address,address,uint256,address,uint256)").hex()
E_NOPROFIT, E_STEP, E_TOKEN = sel("NoProfit(uint256,uint256)"), sel("StepFailed(uint256,bytes)"), sel("TokenFailed(address)")
E_TEXT, WHY = sel("Error(string)"), {}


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
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m or "capacity" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "too large" in m or "limit" in m or "distance" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 読む ----------

def num(b, k=0):
    return int.from_bytes(b[32 * k:32 * k + 32], "big")


def wa(b):
    return "0x" + bytes(b)[12:32].hex()


def enc(sig, *args):
    """関数の書き方と引数 → calldata。"""
    types, depth, cur = [], 0, ""
    for ch in sig[sig.index("(") + 1:-1]:
        depth += (ch == "(") - (ch == ")")
        if ch == "," and not depth:
            types, cur = types + [cur], ""
        else:
            cur += ch
    return sel(sig) + encode(types + ([cur] if cur else []), list(args))


def over():
    return {DRY_ADDR: {"code": RUNTIME}}


def multi(calls, size=0):
    """[(番地, bytes)] → [戻り値。取り消しは b""]。Multicall3 の無いチェーンでは、仮の置き場所に置いた実行契約の同じ関数で読む。
    ノードの 1 回のガスの上限（BOB は 1,000 万）を超えたら、半分ずつに分けて読み直す。"""
    out, size = [], size or CHUNK
    to = MULTICALL3 or DRY_ADDR
    for k in range(0, len(calls), size):
        part = calls[k:k + size]
        data = enc("tryAggregate(bool,(address,bytes)[])", False, [(a, bytes(d)) for a, d in part])
        try:
            raw = rpc("eth_call", [{"to": to, "data": "0x" + data.hex()}, "latest"] + ([] if MULTICALL3 else [over()]), 30)
        except RpcError as e:
            if "out of gas" not in str(e).lower() or len(part) < 2:
                raise
            out += multi(part, (len(part) + 1) // 2)
            continue
        out += [bytes(b) if ok else b"" for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]
    return out


def load_markets(state, now):
    """Comptroller ごとの市場・値段の係・上限・報奨。underlying() の無い市場（native そのもの）は、EXT の契約でだけ扱う。"""
    if state.get("comps") and now - state.get("markets_t", 0) < MARKETS_TTL:
        return
    comps, skipped, native = {}, 0, 0
    head = multi([(c, sel(f)) for c in COMPTROLLERS for f in ("getAllMarkets()", "oracle()", "closeFactorMantissa()", "liquidationIncentiveMantissa()")])
    for i, c in enumerate(COMPTROLLERS):
        h = head[4 * i:4 * i + 4]
        if len(h[0]) < 64 or any(len(x) < 32 for x in h[1:]):
            continue
        ms = [m.lower() for m in decode(["address[]"], h[0])[0]]
        r = multi([(m, sel(f)) for m in ms for f in ("comptroller()", "underlying()")])
        mk = {}
        for j, m in enumerate(ms):
            co, un = r[2 * j], r[2 * j + 1]
            if len(co) < 32 or wa(co) != c or m in SKIP_MARKETS:
                skipped += 1
                continue
            u = wa(un) if len(un) >= 32 else ZERO
            nat = u in (ZERO, "0x" + "e" * 40)
            native += nat
            if nat and not EXT:
                skipped += 1
                continue
            mk[m] = [WNATIVE if nat else u, int(nat)]
        comps[c] = {"m": mk, "oracle": wa(h[1]), "cf": num(h[2]), "inc": num(h[3])}
    if not any(c["m"] for c in comps.values()):
        raise ValueError("market_config_bad")
    state.update({"comps": comps, "markets_t": now, "markets_skipped": skipped, "native_markets": native})


def prices(state):
    """{市場: 値段（1 単位 → ドル × 1e36 の目盛り）}。値段の係がドル建てでないチェーンでは、USD_REF の市場（ドルの通貨）で割ってドルに直す。"""
    ask = [(c["oracle"], enc("getUnderlyingPrice(address)", m), m) for c in state["comps"].values() for m in c["m"]]
    raw = {m: num(b) if len(b) >= 32 else 0 for (_, _, m), b in zip(ask, multi([a[:2] for a in ask]))}
    k = 1.0
    if USD_REF:
        ref = raw.get(USD_REF[0], 0)
        if not ref:
            return {}
        k = 10 ** (36 - USD_REF[1]) / ref
    return {m: int(p * k) for m, p in raw.items() if p}


def price_of(token, state, px):
    """CASH の通貨 1 単位 → ドル。ドルの通貨は 1、ほかは値段の係（同じ通貨の市場）。"""
    dec, usd = CASH[token]
    if usd:
        return usd / 10 ** dec
    return next((px[m] / 1e36 for c in state["comps"].values() for m, (u, _) in c["m"].items() if u == token and px.get(m)), 0)


def native_usd(state, px):
    p = price_of(WNATIVE, state, px) if WNATIVE in CASH else 0
    return p * 1e18 or NATIVE_USD


# ---------- 池と道 ----------

def pools_of(state, a, b, now):
    """2 つの通貨の池 [[番地, 型, 手数料 bps, a の残高, b の残高]]（b の多い順）。"""
    x, y = sorted((a, b))
    key = x + "|" + y
    c = state.setdefault("pools", {}).get(key)
    if not c or now - c["t"] > ROUTES_TTL:
        ask = []
        for kind, fac, how, args in FACTORIES:
            if kind == "v2":
                ask.append((fac, enc("getPair(address,address)", x, y), kind, how))
            else:
                ask += [(fac, enc(f"getPool(address,address,{how})", x, y, v), kind, 0) for v in args]
        got = {}
        for (_, _, kind, fee), r in zip(ask, multi([z[:2] for z in ask])):
            if len(r) >= 32 and num(r):
                got.setdefault(wa(r), [kind, fee])
        bal = multi([(t, enc("balanceOf(address)", p)) for p in got for t in (x, y)])
        rows = [[p, k, f] + [num(z) if len(z) >= 32 else 0 for z in bal[2 * i:2 * i + 2]] for i, (p, (k, f)) in enumerate(got.items())]
        c = state["pools"][key] = {"t": now, "r": [r for r in rows if r[3] and r[4]]}
    rows = c["r"] if (a, b) == (x, y) else [r[:3] + [r[4], r[3]] for r in c["r"]]
    return sorted(rows, key=lambda r: -r[4])


def routes(state, a, b, now):
    """a → b の道 [[(池, 型, 手数料, 入る通貨, 出る通貨), …]]。直の池と、MIDS を 1 つはさむ道。"""
    if a == b:
        return [[]]
    out = [[(p[0], p[1], p[2], a, b)] for p in pools_of(state, a, b, now)[:3]]
    for mid in MIDS:
        if mid in (a, b):
            continue
        one, two = pools_of(state, a, mid, now)[:1], pools_of(state, mid, b, now)[:1]
        out += [[(p[0], p[1], p[2], a, mid), (r[0], r[1], r[2], mid, b)] for p in one for r in two]
    return out[:MAX_ROUTES]


def lenders(state, token, amount, used, now):
    """借り先 [(型, 番地, 手数料 bps, 相手の通貨)]。決まった貸し手 → 通貨を持つ池の順。道に使う池は、鍵がかかるので借り先にできない。"""
    fixed = [((k, a, f, ZERO), hold.get(token) if hold else a) for k, a, f, hold in FLASH]      # Aave は通貨ごとの置き場（aToken）の残高を見る
    fixed = [x for x in fixed if x[1]]
    out = [x[0] for x, b in zip(fixed, multi([(token, enc("balanceOf(address)", h)) for _, h in fixed])) if len(b) >= 32 and num(b) > amount]
    if out:
        return out[:1]                   # 残高は見てある。返す額が足りない時の取り消しも「断られた」と同じ形なので、2 つ目は試さない
    rows = []
    for o in MIDS + tuple(CASH):
        if o != token:
            rows += [(k, p, f, o, have) for p, k, f, _, have in pools_of(state, o, token, now) if p not in used and have > amount * 101 // 100]
    rows.sort(key=lambda r: -r[4])
    seen = set()
    for r in rows:
        if r[1] not in seen:
            seen.add(r[1])
            out.append(r[:4])
    return out[:2]


# ---------- 手順 ----------

def sell(route, me):
    st = []
    for p, kind, fee, a, b in route:
        if kind == "v3":         # 払うのは呼び返しの中（空の data）。額は持っている分の全部
            st.append((p, p, a, 68, enc("swap(address,bool,int256,uint160,bytes)", me, a < b, 0, SQRT_MIN if a < b else SQRT_MAX, b"")))
        else:
            st.append((me, ZERO, ZERO, 0, enc("swapV2(address,address,uint256)", p, a, fee)))
    return st


def run_data(state, comp, debt, coll, user, repay, lender, route, last, cash, min_profit, me=DRY_ADDR):
    """実行契約の run(...) の calldata。本番で送るのと同じ形。me＝実行契約の番地。
    借りる → 返済 → 担保を引き出す → 売る → 返す →（借りた通貨が換金できるお金でなければ）最後に替える。"""
    mk = state["comps"][comp]["m"]
    (d, dn), (c, cn) = mk[debt], mk[coll]
    plain = lambda to, data: (to, ZERO, ZERO, 0, data)  # noqa: E731
    st = []
    if dn:
        st.append(plain(me, enc("liquidateNative(address,address,uint256,address,address)", debt, user, repay, coll, WNATIVE)))
    else:
        st += [plain(d, enc("approve(address,uint256)", debt, repay)), plain(debt, enc("liquidateBorrow(address,uint256,address)", user, repay, coll))]
    st.append((coll, ZERO, coll, 4, enc("redeem(uint256)", 0)))
    if cn or (EXT and c == WNATIVE):      # 中身がラップした native でも、ほどいて渡す市場がある（Bitlayer の ENZO の eBTC）
        st.append(plain(me, enc("wrapAll(address)", WNATIVE)))
    st += sell(route, me)
    kind, a, fee, other = lender
    if kind == "morpho":
        out = (a, a, ZERO, 0, enc("flashLoan(address,uint256,bytes)", d, repay, encode(["address", STEP + "[]"], [d, st])))
    elif kind == "aave":
        out = (a, a, ZERO, 0, enc("flashLoanSimple(address,address,uint256,bytes,uint16)", me, d, repay, encode([STEP + "[]"], [st]), 0))
    else:
        amt = (repay, 0) if d < other else (0, repay)
        if kind == "v3":
            out = (a, a, ZERO, 0, enc("flash(address,uint256,uint256,bytes)", me, *amt, encode(["uint256", "uint256", STEP + "[]"], [*amt, st])))
        else:
            st.append(plain(d, enc("transfer(address,uint256)", a, repay * 10000 // (10000 - fee) + 1)))
            out = (a, a, ZERO, 0, enc("swap(uint256,uint256,address,bytes)", *amt, me, encode([STEP + "[]"], [st])))
    sweep = sorted({c, d} | {h[4] for h in route + last})
    return S_RUN + encode([STEP + "[]", "address", "uint256", "address[]"], [[out] + sell(last, me), cash, min_profit, [x for x in sweep if x != cash]])


def why_of(e):
    """試算の取り消し → (理由コード, 儲け。NoProfit なら額, 借り先そのものが断ったか)。"""
    d = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
    if d[:4] == E_NOPROFIT:
        return "profit", num(d[4:]), False
    where = ""
    while d[:4] == E_STEP:       # どの手順で止まったか（外から順に）と、いちばん中の理由
        i, d = decode(["uint256", "bytes"], d[4:])
        where += f"{i}."
    if where:
        WHY[where + d[:4].hex() + (":" + d[68:100].split(b"\0")[0].decode("latin1") if d[:4] == E_TEXT else "")] = 1
    shut = where == "0." and d[:4] != E_TOKEN      # 12-27：清算の中ではなく、借りる所で止まった（流動性 0・鍵など。TokenFailed は返す額の不足）
    return ("sim_revert_protocol" if d or where or "revert" in str(e).lower() else rpc_kind(e)), None, shut


def simulate(state, args):
    """本番と同じ形で動かす → (儲け, 理由, 借り先そのものが断ったか)。最低利益を大きくして呼び、NoProfit に出る額を儲けとして読む。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(state, *args, 2 ** 200).hex(), "gas": hex(SIM_GAS)}
    try:
        rpc("eth_call", [tx, "latest", over()], 30)
        return None, "sim_revert_protocol", False
    except RpcError as e:
        kind, got, shut = why_of(e)
        return (got, None, False) if kind == "profit" else (None, kind, shut)


def gas_of(state, args):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(state, *args, 1).hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", over()], 30), 16), 0
    except Exception:  # noqa: BLE001 - state override つきの見積もりを持たないノードがある
        return GAS_FALLBACK, 1


def positions(state, comp, user, px):
    """借り手の建玉 → (借金 [(ドル, 市場, 額)], 担保 [(ドル, 市場, 引き出せるドル)], 建玉か値段の読めない市場の数)。大きい順。担保に入れていない預けも清算では取れるので全部見る。"""
    ms = list(state["comps"][comp]["m"])
    r = multi([x for m in ms for x in ((m, enc("getAccountSnapshot(address)", user)), (m, sel("getCash()")))])
    de, co, lack = [], [], 0
    for j, m in enumerate(ms):
        s, cash = r[2 * j], r[2 * j + 1]
        bad = len(s) < 128 or num(s) or len(cash) < 32
        if bad or not px.get(m):         # 12-27：建玉があるのに値段の無い市場は「読めない」に数える（前は黙って外し、塵と同じ扱いになっていた）
            lack += bool(bad or num(s, 1) or num(s, 2))
            continue
        p = px[m] / 1e36
        if num(s, 2):
            de.append((num(s, 2) * p, m, num(s, 2)))
        if num(s, 1):
            co.append((num(s, 1) * num(s, 3) / 1e18 * p, m, num(cash) * p))
    return sorted(de, reverse=True), sorted(co, reverse=True), lack


def pairs_of(state, comp, de, co, px):
    """(借金の市場, 担保の市場, 返す上限, そのドル)。返す額は closeFactor・担保（報奨込み）・担保の市場の現金の 3 つで頭を切る。"""
    c, out = state["comps"][comp], []
    inc = max(c["inc"], E18) / 1e18
    for du, dm, amt in de[:2]:
        for cu, cm, cash in co[:3]:
            top = min(du * min(c["cf"], E18) / 1e18, cu * 0.98 / inc, cash * 0.98 / inc)
            if top >= MIN_REPAY_USD:
                out.append((top, dm, cm, min(amt * min(c["cf"], E18) // E18, int(top * 1e36 / px[dm])) * 999 // 1000))
    return sorted(out, reverse=True)


def best_of(state, comp, user, pairs, px, gas_price, now, deadline):
    """いちばん残る案。→ (行, 引数, 理由)"""
    best, args_best, why, tries = None, None, "sim_revert_route", 0
    for usd, dm, cm, cap in pairs[:3]:
        d, c = state["comps"][comp]["m"][dm][0], state["comps"][comp]["m"][cm][0]
        ends = [(d, [])] if d in CASH else [(x, r) for x in CASH for r in routes(state, d, x, now)[:1]][:2]
        for route in routes(state, c, d, now):
            for pct in SIZES:
                repay = cap * pct // 100
                if usd * pct / 100 < MIN_REPAY_USD or tries >= MAX_TRY or time.time() > deadline:
                    break
                for lender in lenders(state, d, repay, {h[0] for h in route}, now):
                    shut = False
                    for cash, last in ends:
                        tries += 1
                        args = (comp, dm, cm, user, repay, lender, route, last, cash)
                        got, w, shut = simulate(state, args)
                        why = w or why
                        if got is None:
                            continue
                        p = got * price_of(cash, state, px)
                        if best is None or p > best["profit_usd"]:
                            best = {"user": user, "debt": dm, "coll": cm, "repay_usd": round(usd * pct / 100, 4), "lender": lender[:2],
                                    "hops": [h[0] for h in route], "cash": cash, "profit_raw": got, "profit_usd": p}
                            args_best = args
                    if not shut:         # 12-27：次の借り先を試すのは、1 つ目が貸さなかった時だけ
                        break
    if best:
        gas, guess = gas_of(state, args_best) if best["profit_raw"] else (GAS_FALLBACK, 1)
        cost = gas * gas_price / 1e18 * native_usd(state, px) + L1_USD
        best.update({"gas": gas, "gas_guess": guess, "gas_usd": round(cost, 6), "net_usd": round(best["profit_usd"] - cost, 6), "profit_usd": round(best["profit_usd"], 6)})
    return best, args_best, why


def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


def min_profit_for(row, unit_usd):
    """契約に渡す最低利益：見込みの半分と、ガス代の 1.5 倍の大きい方（見込みは超えない）。"""
    floor = int(row["gas_usd"] * 1.5 / unit_usd) + 1 if unit_usd else row["profit_raw"]
    return max(1, min(max(row["profit_raw"] // 2, floor), row["profit_raw"]))


# ---------- 借り手を足す・相手と見比べる ----------

def parse_logs(logs):
    """→ (借り手の集まり, 清算)。番地が topics に入る版（Venus の一部）と data に入る版の両方を読む。"""
    users, liqs = set(), []
    for lg in logs:
        w = [bytes.fromhex(t[2:]) for t in lg["topics"][1:]]
        d = bytes.fromhex((lg.get("data") or "0x")[2:])
        w += [d[k:k + 32] for k in range(0, len(d) - 31, 32)]
        if lg["topics"][0] == T_BORROW and w:
            users.add(wa(w[0]))
        elif lg["topics"][0] == T_LIQ and len(w) >= 5:
            users.add(wa(w[1]))
            nums = w[2:] if len(lg["topics"]) < 4 else w[3:]
            liqs.append({"block": int(lg["blockNumber"], 16), "tx": lg.get("transactionHash"), "by": wa(w[0]), "user": wa(w[1]),
                         "m_debt": lg["address"].lower(), "repay": num(nums[0])})
    return users, liqs


def get_logs(state, frm, to):
    ms, out = sorted(m for c in state["comps"].values() for m in c["m"]), []
    for i in range(0, len(ms), ADDR_PER_CALL):
        out += rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": ms[i:i + ADDR_PER_CALL], "topics": [[T_BORROW, T_LIQ]]}], 30) or []
    return out


def follow(state, res, head):
    """新しい側（清算の見比べ）と古い側（借り手を増やす）のログを、1 回に数区切りずつ読む。"""
    known = state["users"]
    state.setdefault("fwd", max(0, head - 3000))
    state.setdefault("back", state["fwd"])
    fresh, bad = [], False
    for side, n in (("fwd", FWD_CHUNKS), ("back", BACK_CHUNKS)):
        for _ in range(n):
            w = state.get("chunk", LOG_CHUNK)
            frm = state["fwd"] if side == "fwd" else max(BACK_FLOOR, state["back"] - w)
            to = min(head - 1, frm + w - 1) if side == "fwd" else state["back"] - 1
            if frm > to or bad:
                break
            try:
                us, liqs = parse_logs(get_logs(state, frm, to))
            except Exception as e:  # noqa: BLE001
                bad = True
                fail(res, rpc_kind(e), f"logs_{side}:" + str(e)[:110])
                state["chunk_ok"] = 0
                state["slow"] = state.get("slow", 0) + 1 if "timed out" in str(e).lower() else 0
                if rpc_kind(e) == "rpc_range":
                    state["chunk"] = max(MIN_CHUNK, w // 2)
                elif state["slow"] >= SLOW_N:      # 時間切れは中継の混雑でも出る。続いた時だけ、幅を半分にする（底は SLOW_MIN）
                    state["chunk"], state["slow"] = min(w, max(SLOW_MIN, w // 2)), 0
                break
            found = sorted(us - set(known))
            if side == "fwd":                      # 12-27：名簿は動いた順（後ろほど最近）。上限を超えたら先頭＝いちばん古い人から外す
                known[:] = [u for u in known if u not in us] + sorted(us)
            else:
                known[:0] = found
            state["new"] = (found + state.get("new", []) if side == "fwd" else state.get("new", []) + found)[:MAX_BORROWERS]
            fresh += liqs if side == "fwd" else []
            state[side] = to + 1 if side == "fwd" else frm
            state["chunk_ok"], state["slow"] = state.get("chunk_ok", 0) + 1, 0
            if state["chunk_ok"] >= CHUNK_UP_OK and w < LOG_CHUNK:
                state["chunk"], state["chunk_ok"] = min(LOG_CHUNK, w * 2), 0
    if len(known) > MAX_BORROWERS:
        res["borrowers_cut"] = len(known) - MAX_BORROWERS
        del known[:-MAX_BORROWERS]
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    own = {m: c for c, v in state["comps"].items() for m in v["m"]}
    for q in fresh:              # 先にガスの後プラスの試算ができていた → won、できていない → lost、動き始める前 → unknown
        c = own.get(q["m_debt"])               # 12-27：同じ Comptroller の、始まってから終わるまでの間の清算だけを見比べる（治った後の別の清算を勝ちにしない）
        ep = next((e for e in state["episodes"] if e["user"] == q["user"] and e.get("comp", c) == c and e["block"] < q["block"] <= e.get("gone", q["block"] if e["open"] else 0)), None)
        q["race"] = "won_race" if ep else "lost_race" if state["first_block"] < q["block"] else "unknown"
        cum[q["race"]] += 1
        if q["race"] == "lost_race":
            fail(res, "race_lost")
        state["takes"] = (state.get("takes") or [])[-19:] + [q]
    res["third_party_liqs"] = len(fresh)
    res["scan"] = {"fwd": state["fwd"], "back": state["back"], "floor": BACK_FLOOR, "chunk": state.get("chunk", LOG_CHUNK)}


# ---------- 1 回 ----------

def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    state.setdefault("first_block", head)
    eps = state.setdefault("episodes", [])
    users = state.setdefault("users", list(SEEDS))
    load_markets(state, t0)
    full = t0 - state.get("full_t", 0) > FULL_EVERY_SEC
    was, new = set(state.get("hot", [])), state.get("new", [])
    near = was | set(new[:NEW_N])                # 12-27：ログで見つけたばかりの人は、全員を読む回（10 分ごと）を待たずに次の回で読む
    watch = users if full else [u for u in users if u in near]
    ask = [(c, u) for c in state["comps"] for u in watch]
    short, hot, well = [], set(), set()
    for (c, u), b in zip(ask, multi([(c, enc("getAccountLiquidity(address)", u)) for c, u in ask], ACC_CHUNK)):
        if len(b) < 96 or num(b):
            if u in was:                         # 12-27：読めなかった人を健全とみなさない（毎回見る方に残す）
                hot.add(u)
            continue
        if num(b, 2):
            short.append((num(b, 2), c, u))
            hot.add(u)
            continue
        well.add((c, u))
        if 0 < num(b, 1) / 1e18 < HOT_LIQ:      # 余りが小さい口座は、全員を読む回を待たずに毎回見る
            hot.add(u)
    state["new"] = [] if full else new[NEW_N:]
    state["hot"] = sorted(hot if full else was | hot)
    if full:
        state["full_t"] = t0
    # 割れでなくなった機会は閉じる。また割れたら新しい機会として数える（閉じた分は相手との見比べに残す）。12-27：健全と読めた人だけ（読めなかった・読んでいない、は続き）
    ends = [e for e in eps if e["open"] and any((c, e["user"]) in well for c in state["comps"] if e.get("comp", c) == c)]
    end = int(rpc("eth_blockNumber", []), 16) if ends else head      # 読んだ後の高さ（読む間に入った清算を「治った後」にしない）
    for e in ends:
        e.update({"open": 0, "gone": end})
    skip = state["skip"] = {k: t for k, t in state.get("skip", {}).items() if t > t0}      # 12-27：鍵は「Comptroller|人」（前は人だけで、1 つの Comptroller の塵がほかの 2 つまで止めていた）
    todo = [x for x in sorted(short, reverse=True) if x[1] + "|" + x[2] not in skip][:MAX_USERS]
    now_short = {c + "|" + u for _, c, u in short}
    lost = state["unread"] = {k: n for k, n in state.get("unread", {}).items() if k in now_short}
    cands, pos = [], 0
    if todo:
        px, gas_price = prices(state), int(rpc("eth_gasPrice", []), 16)
        res["gas_price_gwei"], res["native_usd"] = round(gas_price / 1e9, 6), round(native_usd(state, px), 6)
        if gas_price <= 0 or native_usd(state, px) <= 0:      # 12-27：ガス代をドルで数えられない回は、黒字の記録も依頼も出さない。人は休ませず、次の回に見直す
            fail(res, "price_unreliable", "ガスの通貨の値段かガス単価が読めない")
            todo = []
    else:
        fail(res, "no_opportunity")
    for _, comp, user in todo:
        if time.time() - t0 > STEP_BUDGET_SEC:
            res["budget_cut"] = 1
            break
        key = comp + "|" + user
        de, co, lack = positions(state, comp, user, px)
        pairs, n = pairs_of(state, comp, de, co, px), lost.pop(key, 0)
        if not pairs:
            fail(res, "dust_skipped" if de and co and not lack else "price_unreliable")
            skip[key] = t0 + SKIP_DUST_SEC
            if lack:                             # 12-27：値段か建玉が読めないだけの人は塵と分け、続くたびに 1・2・4… 分だけ休ませる
                lost[key], skip[key] = n + 1, t0 + min(SKIP_DUST_SEC, UNREAD_SEC * 2 ** n)
            continue
        res["opportunities"] += 1
        WHY.clear()
        row, args, why = best_of(state, comp, user, pairs, px, gas_price, t0, t0 + STEP_BUDGET_SEC)
        if row is None or row["net_usd"] < MIN_NET_USD:
            kind = why if row is None else "sim_negative"
            fail(res, kind)
            cands.append({"user": user, "result": kind, "repay_usd": round(pairs[0][0], 3), "debt": pairs[0][1], "coll": pairs[0][2], "reverts": list(WHY)[:4], **(row or {})})
            if not kind.startswith("rpc_"):
                skip[key] = t0 + SKIP_FAIL_SEC
            continue
        pos += 1
        cands.append(row)
        ep = next((e for e in eps if e["user"] == user and e.get("comp", comp) == comp and e["open"]), None)
        me = LIVE and executor()               # 番地が分からない間（共有の契約がまだ無い）は、プラスを数えるだけで依頼は出さない（12-27：出した時刻も残さない。番地が来た回にすぐ出す）
        if me and (ep is None or row["net_usd"] > 1.1 * ep["sent_net"] or t0 - ep["sent_ts"] >= RESEND_SEC):
            data = run_data(state, *args, min_profit_for(row, price_of(row["cash"], state, px)), me)
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"清算 {user[:10]} 純益 {row['net_usd']:.2f} ドル", "data": "0x" + data.hex()})
            if ep:
                ep.update({"sent_net": row["net_usd"], "sent_ts": t0})
        if ep is None:                         # 続いている同じ機会は 1 回だけ数える
            eps.append({"comp": comp, "user": user, "block": head, "net_usd": row["net_usd"], "sent_net": row["net_usd"], "sent_ts": t0 if me else 0, "open": 1})
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + row["net_usd"], 4)
    if not res.get("intents"):
        follow(state, res, head)
    del eps[:-60]
    res.update({"head": head, "borrowers": len(users), "hot": len(state.get("hot", [])), "shortfall_accounts": len(short), "sim_positive_now": pos,
                "markets": sum(len(c["m"]) for c in state["comps"].values()), "markets_skipped": state["markets_skipped"], "native_markets": state["native_markets"],
                "candidates": cands[:5], "race_cum": state.get("race_cum"), "last_takes": (state.get("takes") or [])[-5:], "sec": round(time.time() - t0, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except ValueError as e:
        fail(res, "market_config_bad", e)
        res["errors"] += 1
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。
# tests/test_fb_liq_comp2_tbc4.py が、今コンパイルした結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea2646970667358221220397233541ee774a73ac8b2e453c1083b02ba0fb3e65e45751e2af7b30b9b53b864736f6c63430008180033"
