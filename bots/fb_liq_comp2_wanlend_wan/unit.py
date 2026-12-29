"""fb_liq_comp2_wanlend_wan：Wanchain の WanLend（新しい方の Comptroller）（Compound v2 型の貸し借り）の清算を、元手なしの 1 取引で取る単位。paper。

作り手：earner（Claude Opus 5.6、2026-12-24〜25、型 × チェーンの表の番号 4）。鍵なし・送信なし。live/ は付けていない：送る係の換金できるお金の表（CASH）にこのチェーンが無いのと、池の呼び返しの名前や native の市場が今の共有の契約に無いため。
試算は contracts/PaperExecutor.sol（共有の契約の写し＋足りない呼び返し）を state override で置いて行う。
まねた相手：元の勝者（同じ型・別のチェーン）：Base の 0x6039b010413ee82c3a7d012e93f57604247e7403（元の単位 bots/fb_liq_comp2_base_fd68、取引 0x80b5e8fa… の清算。元手なし）、
  zkSync の Venus の 0xec06c27b382807acfbfe58652eadb74008c15169（元の単位 bots/fb_liq_venus_zksync、取引 0xbb434cc2ecf0576233b0b90f9fb1053aabbb6019237825f3c6be01c5b2a8033c）。
  このチェーンでの過去の勝者：主な 7 市場の全期間のログ（借入 19,887 件）に清算は 0 件＝まだ誰も取っていない。
市場：現金 約 1,505 万 WAN・借金 約 249 万 WAN（1 WAN ≒ 0.0068 ドル、12-24）。closeFactor 0.5・報奨 1.08。割れている 34 人は合計 12 WAN 分で、担保の空な残りだけ。12-24 の値段の係は 1 ドル 146.8 WAN、池は 約 119.6 WAN で、WAN だけ 約 2 割ずれている（儲けは池で本当に売れた額で数える）。
期待値：返済 100 ドルにつき 約 6 ドル（計算。未実現）。割れる人が出た時に数ドル〜数十ドル。
うまくいっている印：shortfall_accounts が増えた回に opportunities と sim_positive_step が出る。candidates の net_usd がプラス。
だめな印：割れている 34 人が dust_skipped のまま増えない（借り手に値動きで割れる人がいない）。errors が毎回。
待っている出来事：WAN・BTC・XRP の値下がり。清算は過去 0 件なので、最後に起きた時刻は無い。最後の借入は 2026-10-26 21:44 UTC（ブロック 46994844）。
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
NAME = "fb_liq_comp2_wanlend_wan"
CHAIN = "wan"
RELAY = "http://127.0.0.1:8545/paper/wan"
# 無いチェーンは None（仮の置き場所の契約でまとめて読む）
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
# Comptroller（市場の一覧・値段の係・上限・報奨はここから読む）
COMPTROLLERS = ("0xd6980c52c20fb106e54cc6c8ae04c089c3f6b9d6",)
# 同じ取引で現金に戻せない担保（LP・GM）の市場
SKIP_MARKETS = ()
# ラップした native
WNATIVE = "0xdabd997ae5e4799be47d6e69d9431615cba28f48"
# 利益を残してよいお金 → (桁, 1 ドルなら 1・値段の係で読むなら 0)
CASH = {
    "0xdabd997ae5e4799be47d6e69d9431615cba28f48": (18, 0),
    "0x11e77e27af5539872efed10abaa0b408cfd9fbbd": (6, 1),
    "0x52a9cea01c4cbdd669883e41758b8eb8e8e2b34b": (6, 1),
}
# 値段の係がドル建てでない時、ドルに直すために使うドルの市場と桁
USD_REF = ("0x53c8882b2ce3fe05b871392faacf32ec051dffec", 6)
NATIVE_USD = 0
# 道の途中にはさむ通貨
MIDS = ("0xdabd997ae5e4799be47d6e69d9431615cba28f48", "0x11e77e27af5539872efed10abaa0b408cfd9fbbd")
# 池の工場（12-24 に getPool・getPair で実際の池と残高を確かめた）
FACTORIES = (
    ("v2", "0x1125c5f53c72efd175753d427aa116b972aa5537", 30, ()),
    ("v2", "0xcc2f30462ed1c47dd7fb75c81c7f4cd721eb2a66", 30, ()),
    ("v3", "0xeb3e557f6fdcaba8dc98bda833e017866fc168cb", "uint24", (500, 3000, 10_000)),
)
# 貸し手（型・番地・手数料 bps・通貨ごとの置き場）。無ければ池の flash を使う
FLASH = ()
# True＝PaperExecutor（paper の試算だけ）、False＝共有の実行契約そのもの
EXT = True
# 依頼（intents）を出すか
LIVE = False
# L1 に載せる分の見積もり
L1_USD = 0.0
LOG_CHUNK = 1_000_000
FWD_CHUNKS = 2
BACK_CHUNKS = 4
# 借り手をさかのぼって集める下限のブロック
BACK_FLOOR = 16_000_000
# 余りがこれ未満の口座は毎回見る（値段の係の単位）
HOT_LIQ = 2000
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


# contracts/PaperExecutor.sol の実行後バイトコード（solc 0.8.24・optimizer 200, evm-version paris。owner は DRY_OWNER）。
# tests/test_fb_liq_comp2_tbc4.py が、今コンパイルした結果と一致することを確かめる。
RUNTIME = "0x60806040526004361061012e5760003560e01c8063920f5c84116100ab578063bce38bd71161006f578063bce38bd7146103c8578063cf7ea196146102bc578063e9cbafb01461024e578063f04f2707146103f5578063f614934a14610415578063fa461e331461026e57610135565b8063920f5c84146103685780639a3adb8614610388578063a1d483361461024e578063a224ef831461026e578063b9a690a5146103a857610135565b80632c8958f6116100f25780632c8958f61461026e57806331f57072146102bc57806370c8309e146102dc578063839006f2146102fc5780638da5cb5b1461031c57610135565b806310d1e85c146101f75780631b11d0ff146102195780632005a6ff1461024e57806323a69e751461026e57806323e30c8b1461028e57610135565b3661013557005b34801561014157600080fd5b506000805436906060906001600160a01b031633146101735760405163379aa0fb60e11b815260040160405180910390fd5b6000806101838460048188611946565b8101906101909190611a70565b935050509150306001600160a01b0316826001600160a01b0316146101c85760405163379aa0fb60e11b815260040160405180910390fd5b6101e4818060200190518101906101df9190611b19565b610435565b5050604080516020810190915260009052005b34801561020357600080fd5b50610217610212366004611ccb565b61071d565b005b34801561022557600080fd5b50610239610234366004611d34565b610774565b60405190151581526020015b60405180910390f35b34801561025a57600080fd5b50610217610269366004611daf565b6107e6565b34801561027a57600080fd5b50610217610289366004611daf565b610823565b34801561029a57600080fd5b506102ae6102a9366004611e01565b61085a565b604051908152602001610245565b3480156102c857600080fd5b506102176102d7366004611e5e565b6108e6565b3480156102e857600080fd5b506102176102f7366004611ea9565b610938565b34801561030857600080fd5b50610217610317366004611ea9565b610a0a565b34801561032857600080fd5b506103507f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610245565b34801561037457600080fd5b50610239610383366004611f11565b610aec565b34801561039457600080fd5b506102176103a3366004611feb565b610bc8565b3480156103b457600080fd5b506102176103c3366004612066565b610eb6565b3480156103d457600080fd5b506103e86103e33660046120dc565b61106a565b604051610245919061214f565b34801561040157600080fd5b506102176104103660046121c7565b6111eb565b34801561042157600080fd5b5061021761043036600461228a565b61129f565b60005b8151811015610719576000828281518110610455576104556122cb565b602002602001015160800151905060006001600160a01b0316838381518110610480576104806122cb565b6020026020010151604001516001600160a01b0316146105df5760008383815181106104ae576104ae6122cb565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610503573d6000803e3d6000fd5b505050506040513d601f19601f8201168201806040525081019061052791906122e1565b9050600084848151811061053d5761053d6122cb565b6020026020010151606001519050825181602061055a9190612310565b1115610579576040516312acd44f60e31b815260040160405180910390fd5b60005b60208110156105db5761059081601f612329565b61059b90600861233c565b83901c60f81b846105ac8385612310565b815181106105bc576105bc6122cb565b60200101906001600160f81b031916908160001a90535060010161057c565b5050505b60006001600160a01b03168383815181106105fc576105fc6122cb565b6020026020010151602001516001600160a01b03161461063957828281518110610628576106286122cb565b60200260200101516020015161063c565b60015b6000806101000a8154816001600160a01b0302191690836001600160a01b03160217905550600080848481518110610676576106766122cb565b6020026020010151600001516001600160a01b0316836040516106999190612353565b6000604051808303816000865af19150503d80600081146106d6576040519150601f19603f3d011682016040523d82523d6000602084013e6106db565b606091505b50915091508161070b578381604051636f43605f60e01b815260040161070292919061236f565b60405180910390fd5b505050806001019050610438565b5050565b6000546001600160a01b03163314158061074057506001600160a01b0385163014155b1561075e5760405163379aa0fb60e11b815260040160405180910390fd5b61076d6101df82840184612499565b5050505050565b600080546001600160a01b03163314158061079857506001600160a01b0384163014155b156107b65760405163379aa0fb60e11b815260040160405180910390fd5b6107c56101df83850185612499565b6107d987336107d4888a612310565b6115e6565b5060019695505050505050565b6000546001600160a01b031633146108115760405163379aa0fb60e11b815260040160405180910390fd5b61081d848484846116da565b50505050565b6000546001600160a01b0316331461084e5760405163379aa0fb60e11b815260040160405180910390fd5b61081d848484846117f0565b600080546001600160a01b03163314158061087e57506001600160a01b0387163014155b1561089c5760405163379aa0fb60e11b815260040160405180910390fd5b6108ab6101df83850185612499565b6108ba86336107d48789612310565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b6000546001600160a01b031633146109115760405163379aa0fb60e11b815260040160405180910390fd5b600080610920838501856124cd565b9150915061092d81610435565b61076d8233876115e6565b3330146109585760405163379aa0fb60e11b815260040160405180910390fd5b60408051600481526024810182526020810180516001600160e01b0316630d0e30db60e41b17905290516000916001600160a01b03841691479161099b91612353565b60006040518083038185875af1925050503d80600081146109d8576040519150601f19603f3d011682016040523d82523d6000602084013e6109dd565b606091505b505090508061071957604051631134d22160e31b81526001600160a01b0383166004820152602401610702565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610a53576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b8152306004820152610ae99082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a08231906024015b602060405180830381865afa158015610ac0573d6000803e3d6000fd5b505050506040513d601f19601f82011682018060405250810190610ae491906122e1565b6118ec565b50565b600080546001600160a01b031633141580610b1057506001600160a01b0384163014155b15610b2e5760405163379aa0fb60e11b815260040160405180910390fd5b610b3d6101df83850185612499565b60005b89811015610bb757610baf8b8b83818110610b5d57610b5d6122cb565b9050602002016020810190610b729190611ea9565b33898985818110610b8557610b856122cb565b905060200201358c8c86818110610b9e57610b9e6122cb565b905060200201356107d49190612310565b600101610b40565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610c11576040516330cd747160e01b815260040160405180910390fd5b82600003610c3c576040516331708d5960e01b81526000600482015260016024820152604401610702565b6040516370a0823160e01b81523060048201526000906001600160a01b038616906370a0823190602401602060405180830381865afa158015610c83573d6000803e3d6000fd5b505050506040513d601f19601f82011682018060405250810190610ca791906122e1565b9050610cb66101df878961251c565b600080546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa158015610d0d573d6000803e3d6000fd5b505050506040513d601f19601f82011682018060405250810190610d3191906122e1565b9050610d3d8583612310565b811015610d8057818111610d52576000610d5c565b610d5c8282612329565b6040516331708d5960e01b8152600481019190915260248101869052604401610702565b610dab867f00000000000000000000000000000000000000000000000000000000000fb0e4836118ec565b60005b83811015610eab576000858583818110610dca57610dca6122cb565b9050602002016020810190610ddf9190611ea9565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610e25573d6000803e3d6000fd5b505050506040513d601f19601f82011682018060405250810190610e4991906122e1565b90508015610ea257610ea2868684818110610e6657610e666122cb565b9050602002016020810190610e7b9190611ea9565b7f00000000000000000000000000000000000000000000000000000000000fb0e4836118ec565b50600101610dae565b505050505050505050565b333014610ed65760405163379aa0fb60e11b815260040160405180910390fd5b6000816001600160a01b031684604051602401610ef591815260200190565b60408051601f198184030181529181526020820180516001600160e01b0316632e1a7d4d60e01b17905251610f2a9190612353565b6000604051808303816000865af19150503d8060008114610f67576040519150601f19603f3d011682016040523d82523d6000602084013e610f6c565b606091505b5050905080610f9957604051631134d22160e31b81526001600160a01b0383166004820152602401610702565b6040516001600160a01b0386811660248301528481166044830152871690859060640160408051601f198184030181529181526020820180516001600160e01b0316635572051560e11b17905251610ff19190612353565b60006040518083038185875af1925050503d806000811461102e576040519150601f19603f3d011682016040523d82523d6000602084013e611033565b606091505b5050809150508061106257604051631134d22160e31b81526001600160a01b0387166004820152602401610702565b505050505050565b6060816001600160401b0381111561108457611084611985565b6040519080825280602002602001820160405280156110ca57816020015b6040805180820190915260008152606060208201528152602001906001900390816110a25790505b50905060005b828110156111e3578383828181106110ea576110ea6122cb565b90506020028101906110fc9190612529565b61110a906020810190611ea9565b6001600160a01b0316848483818110611125576111256122cb565b90506020028101906111379190612529565b61114590602081019061253f565b604051611153929190612585565b6000604051808303816000865af19150503d8060008114611190576040519150601f19603f3d011682016040523d82523d6000602084013e611195565b606091505b508383815181106111a8576111a86122cb565b60200260200101516000018484815181106111c5576111c56122cb565b602090810291909101810151019190915290151590526001016110d0565b509392505050565b6000546001600160a01b031633146112165760405163379aa0fb60e11b815260040160405180910390fd5b6112256101df82840184612499565b60005b87811015610eab57611297898983818110611245576112456122cb565b905060200201602081019061125a9190611ea9565b3387878581811061126d5761126d6122cb565b905060200201358a8a86818110611286576112866122cb565b90506020020135610ae49190612310565b600101611228565b3330146112bf5760405163379aa0fb60e11b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526112f390839085906001600160a01b038316906370a0823190602401610aa3565b60408051600481526024810182526020810180516001600160e01b0316630240bc6b60e21b17905290516000916001600160a01b038616916113359190612353565b600060405180830381855afa9150503d8060008114611370576040519150601f19603f3d011682016040523d82523d6000602084013e611375565b606091505b50915050600080828060200190518101906113909190612595565b915091506000856001600160a01b0316876001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa1580156113de573d6000803e3d6000fd5b505050506040513d601f19601f8201168201806040525081019061140291906125b9565b6001600160a01b03161490506000808261141d578385611420565b84845b9092509050600061143388612710612329565b6040516370a0823160e01b81526001600160a01b038c811660048301528591908c16906370a0823190602401602060405180830381865afa15801561147c573d6000803e3d6000fd5b505050506040513d601f19601f820116820180604052508101906114a091906122e1565b6114aa9190612329565b6114b4919061233c565b90506000816114c58561271061233c565b6114cf9190612310565b6114d9848461233c565b6114e391906125d6565b905060008b6001600160a01b0316866114fc57826114ff565b60005b8761150b57600061150d565b835b6040516024810192909252604482015230606482015260806084820152600060a482015260c40160408051601f198184030181529181526020820180516001600160e01b031663022c0d9f60e01b179052516115699190612353565b6000604051808303816000865af19150503d80600081146115a6576040519150601f19603f3d011682016040523d82523d6000602084013e6115ab565b606091505b50509050806115d857604051631134d22160e31b81526001600160a01b038d166004820152602401610702565b505050505050505050505050565b6040516001600160a01b03838116602483015260448201839052600091829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b179052516116409190612353565b6000604051808303816000865af19150503d806000811461167d576040519150601f19603f3d011682016040523d82523d6000602084013e611682565b606091505b50915091508115806116b15750600081511180156116b15750808060200190518101906116af91906125f8565b155b1561076d57604051631134d22160e31b81526001600160a01b0386166004820152602401610702565b33600080806116eb85870187612615565b9250925092506116fa81610435565b821561177057611770846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015611741573d6000803e3d6000fd5b505050506040513d601f19601f8201168201806040525081019061176591906125b9565b85610ae48b87612310565b81156117e6576117e6846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa1580156117b7573d6000803e3d6000fd5b505050506040513d601f19601f820116820180604052508101906117db91906125b9565b85610ae48a86612310565b5050505050505050565b338115611806576118066101df83850185612499565b600085131561187b5761187b816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015611850573d6000803e3d6000fd5b505050506040513d601f19601f8201168201806040525081019061187491906125b9565b82876118ec565b600084131561076d5761076d816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa1580156118c5573d6000803e3d6000fd5b505050506040513d601f19601f820116820180604052508101906118e991906125b9565b82865b6040516001600160a01b03838116602483015260448201839052600091829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b179052516116409190612353565b6000808585111561195657600080fd5b8386111561196357600080fd5b5050820193919092039150565b6001600160a01b0381168114610ae957600080fd5b634e487b7160e01b600052604160045260246000fd5b60405160a081016001600160401b03811182821017156119bd576119bd611985565b60405290565b604051601f8201601f191681016001600160401b03811182821017156119eb576119eb611985565b604052919050565b60006001600160401b03821115611a0c57611a0c611985565b50601f01601f191660200190565b600082601f830112611a2b57600080fd5b8135611a3e611a39826119f3565b6119c3565b818152846020838601011115611a5357600080fd5b816020850160208301376000918101602001919091529392505050565b60008060008060808587031215611a8657600080fd5b8435611a9181611970565b9350602085013592506040850135915060608501356001600160401b03811115611aba57600080fd5b611ac687828801611a1a565b91505092959194509250565b60006001600160401b03821115611aeb57611aeb611985565b5060051b60200190565b60005b83811015611b10578181015183820152602001611af8565b50506000910152565b60006020808385031215611b2c57600080fd5b82516001600160401b0380821115611b4357600080fd5b818501915085601f830112611b5757600080fd5b8151611b65611a3982611ad2565b81815260059190911b83018401908481019088831115611b8457600080fd5b8585015b83811015611c7657805185811115611ba05760008081fd5b860160a0818c03601f1901811315611bb85760008081fd5b611bc061199b565b89830151611bcd81611970565b8152604083810151611bde81611970565b828c0152606084810151611bf181611970565b838301526080858101518285015293850151938a851115611c1457600091508182fd5b84860195508f603f870112611c2b57600094508485fd5b8c8601519450611c3d611a39866119f3565b91508482528f83868801011115611c545760008081fd5b611c63858e8401858901611af5565b8301525085525050918601918601611b88565b5098975050505050505050565b60008083601f840112611c9557600080fd5b5081356001600160401b03811115611cac57600080fd5b602083019150836020828501011115611cc457600080fd5b9250929050565b600080600080600060808688031215611ce357600080fd5b8535611cee81611970565b9450602086013593506040860135925060608601356001600160401b03811115611d1757600080fd5b611d2388828901611c83565b969995985093965092949392505050565b60008060008060008060a08789031215611d4d57600080fd5b8635611d5881611970565b955060208701359450604087013593506060870135611d7681611970565b925060808701356001600160401b03811115611d9157600080fd5b611d9d89828a01611c83565b979a9699509497509295939492505050565b60008060008060608587031215611dc557600080fd5b843593506020850135925060408501356001600160401b03811115611de957600080fd5b611df587828801611c83565b95989497509550505050565b60008060008060008060a08789031215611e1a57600080fd5b8635611e2581611970565b95506020870135611e3581611970565b9450604087013593506060870135925060808701356001600160401b03811115611d9157600080fd5b600080600060408486031215611e7357600080fd5b8335925060208401356001600160401b03811115611e9057600080fd5b611e9c86828701611c83565b9497909650939450505050565b600060208284031215611ebb57600080fd5b8135611ec681611970565b9392505050565b60008083601f840112611edf57600080fd5b5081356001600160401b03811115611ef657600080fd5b6020830191508360208260051b8501011115611cc457600080fd5b600080600080600080600080600060a08a8c031215611f2f57600080fd5b89356001600160401b0380821115611f4657600080fd5b611f528d838e01611ecd565b909b50995060208c0135915080821115611f6b57600080fd5b611f778d838e01611ecd565b909950975060408c0135915080821115611f9057600080fd5b611f9c8d838e01611ecd565b909750955060608c01359150611fb182611970565b90935060808b01359080821115611fc757600080fd5b50611fd48c828d01611c83565b915080935050809150509295985092959850929598565b6000806000806000806080878903121561200457600080fd5b86356001600160401b038082111561201b57600080fd5b6120278a838b01611ecd565b90985096506020890135915061203c82611970565b909450604088013593506060880135908082111561205957600080fd5b50611d9d89828a01611ecd565b600080600080600060a0868803121561207e57600080fd5b853561208981611970565b9450602086013561209981611970565b93506040860135925060608601356120b081611970565b915060808601356120c081611970565b809150509295509295909350565b8015158114610ae957600080fd5b6000806000604084860312156120f157600080fd5b83356120fc816120ce565b925060208401356001600160401b0381111561211757600080fd5b611e9c86828701611ecd565b6000815180845261213b816020860160208601611af5565b601f01601f19169290920160200192915050565b600060208083018184528085518083526040925060408601915060408160051b87010184880160005b838110156121b957888303603f1901855281518051151584528701518784018790526121a687850182612123565b9588019593505090860190600101612178565b509098975050505050505050565b6000806000806000806000806080898b0312156121e357600080fd5b88356001600160401b03808211156121fa57600080fd5b6122068c838d01611ecd565b909a50985060208b013591508082111561221f57600080fd5b61222b8c838d01611ecd565b909850965060408b013591508082111561224457600080fd5b6122508c838d01611ecd565b909650945060608b013591508082111561226957600080fd5b506122768b828c01611c83565b999c989b5096995094979396929594505050565b60008060006060848603121561229f57600080fd5b83356122aa81611970565b925060208401356122ba81611970565b929592945050506040919091013590565b634e487b7160e01b600052603260045260246000fd5b6000602082840312156122f357600080fd5b5051919050565b634e487b7160e01b600052601160045260246000fd5b80820180821115612323576123236122fa565b92915050565b81810381811115612323576123236122fa565b8082028115828204841417612323576123236122fa565b60008251612365818460208701611af5565b9190910192915050565b8281526040602082015260006123886040830184612123565b949350505050565b600061239e611a3984611ad2565b8381529050602080820190600585901b8401868111156123bd57600080fd5b845b8181101561246e5780356001600160401b03808211156123df5760008081fd5b9087019060a0828b0312156123f45760008081fd5b6123fc61199b565b823561240781611970565b81528286013561241681611970565b8187015260408381013561242981611970565b90820152606083810135908201526080808401358381111561244b5760008081fd5b6124578d828701611a1a565b9183019190915250865250509282019282016123bf565b505050509392505050565b600082601f83011261248a57600080fd5b611ec683833560208501612390565b6000602082840312156124ab57600080fd5b81356001600160401b038111156124c157600080fd5b61238884828501612479565b600080604083850312156124e057600080fd5b82356124eb81611970565b915060208301356001600160401b0381111561250657600080fd5b61251285828601612479565b9150509250929050565b6000611ec6368484612390565b60008235603e1983360301811261236557600080fd5b6000808335601e1984360301811261255657600080fd5b8301803591506001600160401b0382111561257057600080fd5b602001915036819003821315611cc457600080fd5b8183823760009101908152919050565b600080604083850312156125a857600080fd5b505080516020909101519092909150565b6000602082840312156125cb57600080fd5b8151611ec681611970565b6000826125f357634e487b7160e01b600052601260045260246000fd5b500490565b60006020828403121561260a57600080fd5b8151611ec6816120ce565b60008060006060848603121561262a57600080fd5b833592506020840135915060408401356001600160401b0381111561264e57600080fd5b61265a86828701612479565b915050925092509256fea2646970667358221220eeb05c43e0213970950739e3a599709fc4cc0539bea478be688841500bd73d8b64736f6c63430008180033"
