"""fb_auction_teller_multi：Teller v2（期限つきの貸し付け。ethereum・base・arbitrum）で、期限を過ぎた貸し付けの担保を、時間で下がる値段の競りで引き取って売る差を、本番と同じ取引の eth_call で試算する paper の単位。

作り手：earner-pc（Claude Opus 5.6、2026-12-25）。鍵なし・送信なし。送るのは live/ai_live.py だけ。
まねた相手（受領書を読んだ。notes/earners/2026-12-25-teller-default-auction.md）：
  0x492d255234c83f2ddc5aa904d8a9db6743e9f046 の 0xe8c2f58e28cfe1df1064be546e2450d8284f8313d74d4d681e5f2c5ab43c1f90（ethereum 25653468、貸し付け 4840 番）：担保を 609.14 USDC で売り、546.12 USDC 払って 残り +63.02 USDC（ガス 0.001077 ETH）。
  0xeeaa2562f89bd75d920d785aacd0c401a0105597 の 0x0f18ff221d378d8ab24122eab90d468a8aadd45bbccc570f68d46ca173fae8d9（ethereum 25794030、4846 番）：残り +0.0208 WETH（ガス 0.000041 ETH）。
しくみ：貸し手がプールのとき、期限を過ぎると、だれでも liquidateDefaultedLoanWithIncentive(番号, 上乗せ) で「元本 ＋ 上乗せ」を払って担保を全部受け取れる（プロトコルが用意した競り）。
  上乗せの下限は、期限切れの直後が元本の +7.64 倍で、1 時間に 0.36 倍ずつまっすぐ下がり、24 時間後に −1 倍（払いが 0）になる。だから黒字になる時刻が前もって計算できる。
  1 取引の中で、担保を売る池から代金を先に受け取り → 元本の通貨に替え → 払って担保を受け取り → 池に担保を渡す。元手なし。最低利益に届かなければ全部取り消し。

期待値：いまは 0（取れる期限切れは 0。ethereum に残るのは合計 0.05 ドル未満の塵、base はプロトコルが清算を止めている）。相手の実績は 1 回 約 47 ドルと 約 63 ドル（どちらもガスの前。2026-07〜08）。
  回数は少ない：プールの貸し付けで清算・終了まで行ったものは ethereum 42・base 271・arbitrum 47（始めから 12-25 まで。貸し手自身が引き取った分も含む）。直近 14 日の勝者は未確認で、作る前のふるいの (a)(c) は満たさない（名指しできる出来事を待つ単位）。
うまくいっている印：nearest に opens_at（黒字になる見込みの時刻）が出て、その時刻の前後に candidates が sim_ok になる。rehearsal の value が 0 でない。
だめな印：期限切れが出たのに sim_revert_route が続く（売る道が無い）。paused が続く。race_cum が lost_race だけ。
待っている出来事：貸し付けが返されずに期限を過ぎること。最後に見た落札は 4846 番（ethereum ブロック 25794030）。次に来うるのは 4919 番（ethereum、299 USDC、12-25 21:40 から 約 10.6 日後）、
  4464・4465 番（base、12,460・20,592 USDC、約 3.3・4.2 日後。担保は TIBBIR 50 万・80.7 万枚。ただし base は 12-25 の時点で「Liquidations paused」で、止まっている間は取れない）。返されれば何も起きない。
一度きり：いいえ
正直な限界：返す人がほとんど（全部の貸し付けの 8 割以上は返済済み）。売る道は Uniswap v2・v3 と Aerodrome の集中流動性だけで、Uniswap v4 だけにある担保は売れない。NFT の担保は見ない。プールでない貸し手の分（liquidateLoanFull）は見ない。
割り込みはしない。未確定の取引は見ない。値段に触らない。自己完結（ほかの bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_auction_teller_multi"
RELAY = "http://127.0.0.1:8545/paper/"
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
MODELS = ("0x492d255234c83f2ddc5aa904d8a9db6743e9f046", "0xeeaa2562f89bd75d920d785aacd0c401a0105597")
ZERO = "0x" + "0" * 40
DRY_ADDR = "0x00000000000000000000000000000000000fb1e4"   # 仮の置き場所（試算はいつもここ。本番の番地は依頼を作る時だけ使う）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"  # 仮の owner（eth_call の from に使うだけ。鍵は無い）

UNI3 = "getPool(address,address,uint24)"
CL = "getPool(address,address,int24)"
# teller・cm は 12-25 に bidId()・collateralManager() を読んで確かめた。cash は利益を数える通貨（[0] は native の包み）。hubs は間に挟む通貨
CHAINS = {
    "ethereum": {"teller": "0x00182fdb0b880ee24d428e3cc39383717677c37e", "cm": "0x2551a099129ad9b0b1fec16f34d9cb73c237be8b",
                 "weth": "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2",
                 "usd": {"0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48": 6, "0xdac17f958d2ee523a2206206994597c13d831ec7": 6, "0x6b175474e89094c44da98b954eedeac495271d0f": 18}, "hubs": (),
                 "v2": "0x5c69bee701ef814a2b6a3edd4b1652cb9cc5aa6f", "v3": (("0x1f98431c8ad98523631ae4a59f267346ea31f984", UNI3, (100, 500, 3000, 10000)),),
                 "eth_pool": "0xe0554a476a092703abdb3ef35c80e0d76d32939f", "min_usd": 1.0, "l1_usd": 0.0},
    "base": {"teller": "0x5cfd3aed08a444be32839bd911ebecd688861164", "cm": "0x71b04a8569914bcb99d5f95644cf6b089c826024",
             "weth": "0x4200000000000000000000000000000000000006",
             "usd": {"0x833589fcd6edb6e08f4c7c32d4f71b54bda02913": 6}, "hubs": ("0x0b3e328455c4059eeb9e3f84b5543f74e24e7e1b",),      # VIRTUAL（TIBBIR の深い池の相手）
             "v2": "0x8909dc15e40173ff4699343b6eb8132c65e18ec6",
             "v3": (("0x33128a8fc17869897dce68ed026d694621f6fdfd", UNI3, (100, 500, 3000, 10000)), ("0x5e7bb104d84c7cb9b682aac2f3d509f5f406809a", CL, (1, 50, 100, 200)),
                    ("0x9cb220581b91b0c83223012fe69688b92ad07a76", CL, (1, 50, 100, 200))),
             "eth_pool": "0xd0b53d9277642d899df5c87a3966a349a798f224", "min_usd": 0.1, "l1_usd": 0.001},
    "arbitrum": {"teller": "0x5cfd3aed08a444be32839bd911ebecd688861164", "cm": "0x71b04a8569914bcb99d5f95644cf6b089c826024",
                 "weth": "0x82af49447d8a07e3bd95bd0d56f35241523fbab1",
                 "usd": {"0xaf88d065e77c8cc2239327c5edb3a432268e5831": 6, "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8": 6, "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9": 6}, "hubs": (),
                 "v2": "0xf1d7cc64fb4452f05c498126312ebe29f30fbcf9", "v3": (("0x1f98431c8ad98523631ae4a59f267346ea31f984", UNI3, (100, 500, 3000, 10000)),),
                 "eth_pool": "0xc6962004f452be9203591991d15f6b388e09e8d0", "min_usd": 0.1, "l1_usd": 0.01},
}
DAY = 86_400
NEW_PER_RUN = 300          # 1 回に読む貸し付けの数（新しい方から古い方へ。始めの 20 回ほどで全部読む）
POOLS_TTL = 3600           # 売る池の一覧の読み直し
KEEP_POOLS, KEEP_MID = 3, 2   # 組ごとに試す池の数（深い順）。間に挟む所は 2 つ
MAX_ROUTES = 8             # 1 件で試す道の数（担保の在庫の多い池から）
WAIT_SEC = 600             # 止まっている・登録が無くて残りも出ないものを、次に見るまでの間
MAX_LOOK = 6               # 1 回・1 チェーンで試算する貸し付けの数
REHEARSE_EVERY_SEC = 3600
DUST_USD, PARK_SEC = 1.0, 6 * 3600    # 担保の売値がこれ未満なら塵として、この間は見ない
WANT_SHARE = 0.01          # 依頼を出す純益の下限：元本の 1%（と min_usd）の大きい方。1% は 約 100 秒待つ分。相手は 1 割以上になってから取っていた
INTENT_AGAIN_SEC = 90
GAS_FALLBACK = 900_000     # 相手の取引は 619,148・784,037
SIM_GAS = 8_000_000
MIN_SQRT, MAX_SQRT = 4295128740, 1461446703485210103287273052203988822378723970341
ACCEPTED, PAID = 3, 4      # 貸し付けの状態（5 ＝ 清算、6 ＝ 終了）

SESSION = requests.Session()
_SEL = {}


def sel(sig):
    if sig not in _SEL:
        _SEL[sig] = keccak.new(digest_bits=256, data=sig.encode()).digest()[:4]
    return _SEL[sig]


def cd(sig, *a):
    t = sig[sig.index("(") + 1:-1]
    return sel(sig) + (encode(t.split(","), list(a)) if t else b"")


STEPS = "(address,address,address,uint256,bytes)[]"
S_RUN = sel("run((address,address,address,uint256,bytes)[],address,uint256,address[])")
RUN_TYPES = [STEPS, "address", "uint256", "address[]"]
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
E_NOPROFIT, E_STEP, E_STR = sel("NoProfit(uint256,uint256)"), sel("StepFailed(uint256,bytes)"), bytes.fromhex("08c379a0")
SWAP3 = "swap(address,bool,int256,uint160,bytes)"
SWAP2 = "swap(uint256,uint256,address,bytes)"
LIQ = "liquidateDefaultedLoanWithIncentive(uint256,int256)"
MIN_DIFF = "getMinimumAmountDifferenceToCloseDefaultedLoan(uint256,uint256)"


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


def rpc(chain, method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY + chain, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)          # 中継の接続切れは 1 回だけやり直す
        r = requests.post(RELAY + chain, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def read_many(chain, calls, chunk=150):
    """まとめて読む。→ [bytes か None]"""
    out = []
    for i in range(0, len(calls), chunk):
        data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls[i:i + chunk]]])
        raw = rpc(chain, "eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex(), "gas": hex(30_000_000)}, "latest"])
        out += [bytes(r) if ok and len(r) >= 32 else None for ok, r in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]
    return out


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def addr(b, i=0):
    return "0x" + bytes(b)[32 * i + 12:32 * i + 32].hex()


def rpc_kind(e):
    m = str(e).lower()
    return "rpc_lag" if "beyond" in m or "not found" in m or "requested block" in m else "rpc_denied"


def revert_reason(d):
    """取り消しの中身を、入れ子の StepFailed をほどいて読む。→ (手順の番号の並び, 文字)"""
    path = []
    while d[:4] == E_STEP:
        try:
            i, d = decode(["uint256", "bytes"], d[4:])
        except Exception:  # noqa: BLE001
            return path, "?"
        path.append(i)
    if d[:4] == E_STR:
        try:
            return path, decode(["string"], d[4:])[0][:60]
        except Exception:  # noqa: BLE001
            return path, "?"
    return path, "0x" + d[:4].hex()


def classify_revert(e):
    d = e.data if isinstance(e, RpcError) else ""
    if not d and "revert" not in str(e).lower():
        return rpc_kind(e), "rpc"
    path, why = revert_reason(bytes.fromhex(d[2:]) if len(d) > 2 else b"")
    if why == "P" or "paused" in why.lower():
        return "paused", why
    if "not registered" in why.lower():          # プロトコルの見張り役（登録簿）が、登録の無い契約からの呼び出しを断った
        return "caller_not_registered", why
    if why == "TAD":
        return "sim_revert_protocol", why
    return "sim_revert_route", ".".join(map(str, path)) + ":" + why


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 計算（通信なし） ----------

def diff_at(principal, sec):
    """期限切れから sec 秒後の上乗せの下限。プールの式の写し（12-25 に 0.1〜24 時間の 13 点と一致）。24 時間より後は −元本。"""
    return principal * max(0, DAY - sec) // 10_000 - principal


def opens_after(principal, value, want=0):
    """担保の売値が value（元本の通貨）のとき、期限切れの何秒後に「売値 − 払い ≥ want」になるか。24 時間後でもならなければ None。"""
    if not principal or value <= want:
        return None
    return max(0, DAY - (value - want) * 10_000 // principal)


def v2_out(amount, r_in, r_out):
    a = amount * 997
    return a * r_out // (r_in * 1000 + a) if r_in and r_out else 0


def v2_in(out, r_in, r_out):
    return r_in * out * 1000 // ((r_out - out) * 997) + 1 if 0 < out < r_out else 0


def v3_swap(pool, t_in, t_out, amount, me, inner=(), inject=False):
    """Uniswap v3 型の交換。amount が負なら受け取る額の指定。inner は代金を受け取った後・支払いの前に動かす手順。"""
    z = int(t_in, 16) < int(t_out, 16)
    data = encode([STEPS], [list(inner)]) if inner else b""
    return (pool, pool, t_in if inject else ZERO, 68 if inject else 0, cd(SWAP3, me, z, 0 if inject else amount, MIN_SQRT if z else MAX_SQRT - 2, data))


def v2_swap(pair, t_in, t_out, out, pay, me, inner):
    """Uniswap v2 の先渡し：out を先に受け取り、inner を動かし、最後に pay を組へ渡す。"""
    z = int(t_in, 16) < int(t_out, 16)
    steps = list(inner) + [(t_in, ZERO, ZERO, 0, cd("transfer(address,uint256)", pair, pay))]
    return (pair, pair, ZERO, 0, cd(SWAP2, 0 if z else out, out if z else 0, me, encode([STEPS], [steps])))


def take(loan, pay, diff):
    """払って担保を受け取る 2 つの手順。"""
    s = [(loan["pt"], ZERO, ZERO, 0, cd("approve(address,uint256)", loan["pool"], pay))] if pay else []
    return s + [(loan["pool"], ZERO, ZERO, 0, cd(LIQ, loan["id"], diff))]


def is_cash(chain, t):
    c = CHAINS[chain]
    return t == c["weth"] or t in c["usd"]


def routes(chain, loan, pools, pay, diff, me):
    """手順の候補。→ [(名前, 手順, 利益の通貨, 残りうるトークン)]
    pools[(売る物, 受け取る物)] = [{"a": 番地, "k": "v2"|"v3", "rin": 売る物の在庫, "rout": 受け取る物の在庫}]（深い順）"""
    pt, ct, amt, out = loan["pt"], loan["ct"], loan["ca"], []
    if pay == 0 and is_cash(chain, ct):
        return [("free", take(loan, 0, diff), ct, [])]
    if is_cash(chain, pt):
        # 担保を売る池から先に受け取る。直接か、間に 1 つ挟む
        for (a, b), ps in pools.items():
            if a != ct or b == ct:
                continue
            for p in ps:
                got = v2_out(amt, p["rin"], p["rout"]) if p["k"] == "v2" else 0
                if p["k"] == "v2" and not got:
                    continue
                mids = [("", [])]
                if b != pt:
                    nxt = [x for x in pools.get((b, pt), []) if x["k"] == "v3"]
                    mids = [(">" + x["a"][:8], [v3_swap(x["a"], b, pt, 0, me, inject=True)]) for x in nxt[:KEEP_MID]]
                    if got > 1 and len(nxt) > 1:        # 大きい額は 2 つの池に半分ずつ
                        mids.append((">半分ずつ", [v3_swap(nxt[0]["a"], b, pt, got // 2, me), v3_swap(nxt[1]["a"], b, pt, 0, me, inject=True)]))
                for nm, mid in mids:
                    inner = mid + take(loan, pay, diff)
                    st = v2_swap(p["a"], ct, b, got, amt, me, inner) if p["k"] == "v2" else v3_swap(p["a"], ct, b, amt, me, inner)
                    out.append((f"{p['k']}:{p['a'][:8]}{nm}", [st], pt, [x for x in (b, ct) if x != pt], p["rin"]))
    elif pay:
        # 元本が換金できない通貨：それを先に受け取り、担保（か、担保を売った代金）で払う
        for (a, b), ps in pools.items():
            if b != pt or not is_cash(chain, a):
                continue
            sells = [("", [])] if a == ct else [(">" + x["a"][:8], [v3_swap(x["a"], ct, a, 0, me, inject=True)]) for x in pools.get((ct, a), [])[:KEEP_MID] if x["k"] == "v3"]
            for p in ps:
                need = v2_in(pay, p["rin"], p["rout"]) if p["k"] == "v2" else 0
                if p["k"] == "v2" and not need:
                    continue
                for nm, sell in sells:
                    inner = take(loan, pay, diff) + sell
                    st = v2_swap(p["a"], a, pt, pay, need, me, inner) if p["k"] == "v2" else v3_swap(p["a"], a, pt, -pay, me, inner)
                    out.append((f"{p['k']}:{p['a'][:8]}{nm}", [st], a, [x for x in (pt, ct) if x != a], p["rout"]))
    return [x[:4] for x in sorted(out, key=lambda x: -x[4])[:MAX_ROUTES]]


def run_data(steps, profit, min_profit, sweep):
    """本番で送るのと同じ calldata（共有の実行契約の run）。"""
    return S_RUN + encode(RUN_TYPES, [steps, profit, min_profit, sorted(set(sweep))])


def min_profit_for(profit, cost):
    """本番の minProfit（利益の通貨）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。届かなければ None（依頼を出さない）。"""
    low = cost * 3 // 2 + 1
    return None if profit < low else max(profit // 2, low)


def executor(chain):
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(chain)
    return a.lower() if a else None


# ---------- 読む ----------

def scan_loans(chain, st):
    """貸し付けの一覧を足す：新しい番号と、まだ読んでいない古い番号。プールが貸した・コイン 1 種の担保のものだけ残す。"""
    c = CHAINS[chain]
    r = read_many(chain, [(c["teller"], cd("bidId()"))])[0]
    if r is None:
        raise RpcError({"message": "bidId が読めない"})
    top = word_int(r)
    hi = st.setdefault("hi", top)
    lo = st.setdefault("lo", top)
    ids = list(range(hi, min(top, hi + NEW_PER_RUN)))
    ids += list(range(max(0, lo - (NEW_PER_RUN - len(ids))), lo))
    ids += [i for i in st.get("pending", []) if i not in ids]
    if not ids:
        return
    got = read_many(chain, [(c["teller"], cd("getLoanSummary(uint256)", i)) for i in ids])
    live, pend = [], []
    for i, x in zip(ids, got):
        if x is None or len(x) < 256:
            continue
        s = word_int(x, 7)
        if s == 1 and i >= top - 500:
            pend.append(i)                     # まだ貸し手がいない申し込み。後で貸し付けになる
        elif s == ACCEPTED:
            live.append((i, addr(x, 3), word_int(x, 4), addr(x, 1)))
    q = read_many(chain, [y for i, _, _, _ in live for y in ((c["teller"], cd("getLoanLender(uint256)", i)), (c["cm"], cd("getCollateralInfo(uint256)", i)))])
    cand = []
    for j, (i, pt, p, lender) in enumerate(live):
        a, b = q[2 * j], q[2 * j + 1]
        pool = addr(a) if a and word_int(a) else lender
        try:
            col = decode(["(uint8,uint256,uint256,address)[]"], b)[0]
        except Exception:  # noqa: BLE001
            continue
        if len(col) == 1 and col[0][0] == 0 and col[0][1] and p:
            cand.append({"id": i, "pool": pool, "pt": pt, "p": p, "ct": col[0][3].lower(), "ca": col[0][1]})
    ok = read_many(chain, [(x["pool"], cd(MIN_DIFF, 10 ** 6, 1)) for x in cand])
    loans = st.setdefault("loans", {})
    for x, y in zip(cand, ok):
        if y is not None and len(y) == 32 and x["pt"] != x["ct"]:     # 競りの口を持つ貸し手 ＝ プール
            loans[str(x["id"])] = x
    st["pending"] = pend[-200:]
    st["hi"], st["lo"] = max(hi, min(top, hi + NEW_PER_RUN)), max(0, lo - NEW_PER_RUN)


def refresh(chain, st, head, res):
    """見ている貸し付けの状態と期限を読み直す。終わったものは外して、先に見つけていたかを残す。"""
    c, loans = CHAINS[chain], st.get("loans", {})
    ks = list(loans)
    q = read_many(chain, [y for k in ks for y in ((c["teller"], cd("getLoanSummary(uint256)", int(k))), (c["teller"], cd("getLoanDefaultTimestamp(uint256)", int(k))))])
    cum = st.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for j, k in enumerate(ks):
        a, b, x = q[2 * j], q[2 * j + 1], loans[k]
        if a is None or len(a) < 256:
            continue
        s = word_int(a, 7)
        if s != ACCEPTED:
            if s != PAID and x.get("seen_default") and not x.get("dust"):
                kind = "won_race" if x.get("positive_block") else ("lost_race" if x.get("seen_value") else "unknown")
                cum[kind] += 1
                if kind == "lost_race":
                    fail(res, "race_lost")
                st["gone"] = (st.get("gone") or [])[-9:] + [{"id": x["id"], "state": s, "kind": kind, "block": head, "positive_block": x.get("positive_block")}]
            loans.pop(k)
            continue
        if b is not None:
            x["due"] = word_int(b)


def find_pools(chain, st, loan, now):
    """この貸し付けに要る組の池を、工場に聞いて深い順に並べる。1 時間ごとに読み直す（在庫は毎回読む）。"""
    c = CHAINS[chain]
    cash = [c["weth"]] + list(c["usd"])
    hubs = cash + list(c["hubs"])
    pt, ct = loan["pt"], loan["ct"]
    if is_cash(chain, pt):
        pairs = [(ct, h) for h in hubs if h != ct] + [(h, pt) for h in hubs if h not in (pt, ct)]
    else:
        pairs = [(h, pt) for h in cash if h != pt] + [(ct, h) for h in cash if h != ct]
    pairs = list(dict.fromkeys(pairs))
    memo = st.setdefault("pools", {})
    miss = [p for p in pairs if now - memo.get("|".join(p), {}).get("t", 0) >= POOLS_TTL]
    asks = [(p, "v2", c["v2"], cd("getPair(address,address)", *p)) for p in miss]
    asks += [(p, "v3", f, cd(sig, p[0], p[1], x)) for p in miss for f, sig, xs in c["v3"] for x in xs]
    if asks:
        found = {p: [] for p in miss}
        for (p, k, _, _), r in zip(asks, read_many(chain, [(f, d) for _, _, f, d in asks])):
            if r is not None and word_int(r):
                found[p].append([addr(r), k])
        for p in miss:
            memo["|".join(p)] = {"t": int(now), "l": found[p]}
    flat = [(p, a, k) for p in pairs for a, k in memo["|".join(p)]["l"]]
    bal = read_many(chain, [y for p, a, _ in flat for y in ((p[0], cd("balanceOf(address)", a)), (p[1], cd("balanceOf(address)", a)))])
    out = {}
    for j, (p, a, k) in enumerate(flat):
        i, o = bal[2 * j], bal[2 * j + 1]
        if i is not None and o is not None and word_int(o):
            out.setdefault(p, []).append({"a": a, "k": k, "rin": word_int(i), "rout": word_int(o)})
    # v2 は残高でなく帳簿の値で計算する
    twos = [(p, x) for p, xs in out.items() for x in xs if x["k"] == "v2"]
    for (p, x), r in zip(twos, read_many(chain, [(x["a"], cd("getReserves()")) for _, x in twos])):
        if r is None or len(r) < 64:
            x["rin"] = x["rout"] = 0
            continue
        r0, r1 = word_int(r, 0), word_int(r, 1)
        x["rin"], x["rout"] = (r0, r1) if int(p[0], 16) < int(p[1], 16) else (r1, r0)
    return {p: sorted(xs, key=lambda x: -x["rout"])[:KEEP_POOLS] for p, xs in out.items()}


def direct_code():
    """計算用：契約の owner を契約自身にしたもの。勝者と同じ「自分の口座から直接」の形をまねて、登録の確認に当たらない時の額を読むためだけに使う（本番の取引ではない）。"""
    return RUNTIME.replace(DRY_OWNER[2:], DRY_ADDR[2:])


def call_run(chain, data, at=None, direct=False):
    """direct=False が本番と同じ形（共有の契約から呼ぶ）。direct=True は登録があった場合の計算だけに使う。"""
    p = [{"from": DRY_ADDR if direct else DRY_OWNER, "to": DRY_ADDR, "data": "0x" + data.hex(), "gas": hex(SIM_GAS)}, "latest",
         {DRY_ADDR: {"code": direct_code() if direct else RUNTIME}}]
    return rpc(chain, "eth_call", p + ([{"time": hex(int(at))}] if at else []))


def simulate(chain, loan, pools, pay, diff, at=None, direct=False):
    """全部の道を本番と同じ手順で流し、いちばん残るものを返す。最低利益を大きくして呼び、NoProfit に出る額を利益として読む。→ (利益, 道) 。どれも通らなければ例外。"""
    best, err = None, None
    for r in routes(chain, loan, pools, pay, diff, DRY_ADDR):
        try:
            call_run(chain, run_data(r[1], r[2], 2 ** 200, r[3]), at, direct)
            err = err or RpcError({"message": "execution reverted", "data": "0x"})       # 通るはずが無い（最低利益が大きすぎる）
        except RpcError as e:
            d = e.data
            if d[:10] == "0x" + E_NOPROFIT.hex():
                got = int(d[10:74], 16)
                if best is None or usd_of(chain, r[2], got, 1.0, 1000.0) > usd_of(chain, best[1][2], best[0], 1.0, 1000.0):
                    best = (got, r)
            else:
                kind, _ = classify_revert(e)
                if kind in ("paused", "caller_not_registered"):
                    raise
                err = err or e
    if best is None:
        raise err or RpcError({"message": "execution reverted: no route", "data": "0x"})
    return best


def usd_of(chain, tok, amount, one=1.0, eth=0.0):
    c = CHAINS[chain]
    return amount / 1e18 * eth if tok == c["weth"] else amount / 10 ** c["usd"][tok] * one


def eth_usd(chain):
    """ETH のドルの値段（Uniswap v3 の WETH/USDC）。取れなければ 0。"""
    c = CHAINS[chain]
    r = read_many(chain, [(c["eth_pool"], cd("slot0()"))])[0]
    s = word_int(r) if r else 0
    if not s:
        return 0.0
    x = (s / 2 ** 96) ** 2 * 1e12                 # token0 が WETH（18 桁）・token1 が USDC（6 桁）の時の値段
    usdc = next(iter(c["usd"]))
    p = x if int(c["weth"], 16) < int(usdc, 16) else 1e24 / x
    return p if 1 < p < 1e6 else 0.0


def rehearse(chain, st, loan, now):
    """期限の前の予行：時刻だけを「期限の 24 時間と 1 分後」（払いが 0 になる時）に進めて、担保の売値を読む。黒字になる時刻を計算する。依頼は出さない・成績に数えない。"""
    row = {"t": int(now), "id": loan["id"]}
    try:
        pools = find_pools(chain, st, loan, now)
        v, r = simulate(chain, loan, pools, 0, -loan["p"], at=max(now, loan["due"] + DAY + 60), direct=True)
        row.update({"result": "sim_ok", "value": v, "in": r[2], "route": r[0]})
        if r[2] == loan["pt"]:
            o = opens_after(loan["p"], v)
            row["opens_at"] = loan["due"] + o if o is not None else None
    except Exception as e:  # noqa: BLE001
        kind, name = classify_revert(e)
        row.update({"result": name, "kind": kind})
    loan["reh"] = row
    st["rehearsal"] = row


def not_registered(chain, loan, pools, pay, diff, row, res, info):
    """共有の契約が登録されていないので取れない。プラスにも機会にも数えず、依頼も出さない。登録があれば残った額だけを別の欄に書く（計算）。"""
    info["not_registered"] = info.get("not_registered", 0) + 1
    try:
        profit, rt = simulate(chain, loan, pools, pay, diff, direct=True)
        eth = info.get("eth_usd") or eth_usd(chain)
        info["eth_usd"] = round(eth, 2)
        row.update({"if_registered_raw": profit, "in": rt[2], "route": rt[0], "if_registered_usd": round(usd_of(chain, rt[2], profit, 1.0, eth), 4)})
        if pay == 0 and eth and row["if_registered_usd"] < DUST_USD:
            loan.update({"park": int(time.time()) + PARK_SEC, "dust": 1})
            row["result"] = "塵"
            return fail(res, "dust_skipped")
        if not profit:
            loan["park"] = int(time.time()) + WAIT_SEC if pay == 0 else 0
        else:
            loan["seen_value"] = 1
            loan["if_registered_max"] = max(loan.get("if_registered_max", 0), row["if_registered_usd"])
    except Exception as e:  # noqa: BLE001
        kind, row["if_registered"] = classify_revert(e)
        if not kind.startswith("rpc_"):
            loan["park"] = int(time.time()) + WAIT_SEC
    fail(res, "caller_not_registered")


def look(chain, st, loan, now, head, res, info):
    """期限を過ぎた 1 件を、いまの払いで試算する。"""
    row = {"chain": chain, "id": loan["id"], "hours": round((now - loan["due"]) / 3600, 2)}
    info.setdefault("candidates", []).append(row)
    r = read_many(chain, [(loan["pool"], cd(MIN_DIFF, loan["p"], loan["due"]))])[0]
    if r is None:
        row["result"] = "競りの値段が読めない"
        return fail(res, "sim_revert_protocol", row["result"])
    diff = int.from_bytes(r[:32], "big", signed=True)
    diff = max(diff, -loan["p"])
    pay = loan["p"] + diff
    row["pay"] = pay
    try:
        pools = find_pools(chain, st, loan, now)
        profit, rt = simulate(chain, loan, pools, pay, diff)
    except Exception as e:  # noqa: BLE001
        kind, name = classify_revert(e)
        row.update({"result": name, "kind": kind})
        if kind == "paused":
            info["paused"] = info.get("paused", 0) + 1
            loan["park"] = int(now) + WAIT_SEC
        if kind == "caller_not_registered":
            return not_registered(chain, loan, pools, pay, diff, row, res, info)
        return fail(res, "protocol_paused" if kind == "paused" else kind, None if kind == "paused" else name)
    eth = info.get("eth_usd") or eth_usd(chain)
    info["eth_usd"] = round(eth, 2)
    if not eth:
        return fail(res, "price_unreliable")
    gross = usd_of(chain, rt[2], profit, 1.0, eth)
    if pay == 0 and gross < DUST_USD:                # 払いが 0 でも 1 ドルに届かない ＝ 塵。機会に数えない
        loan.update({"park": int(now) + PARK_SEC, "dust": 1})
        row["result"] = "塵"
        return fail(res, "dust_skipped")
    loan["seen_value"] = 1
    row.update({"route": rt[0], "profit_raw": profit, "in": rt[2], "gross_usd": round(gross, 4)})
    if profit == 0:
        row["result"] = "まだ高い"
        return fail(res, "sim_negative")
    try:
        tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(rt[1], rt[2], 1, rt[3]).hex(), "gas": hex(SIM_GAS)}
        gas = int(rpc(chain, "eth_estimateGas", [tx, "latest", {DRY_ADDR: {"code": RUNTIME}}]), 16)
    except Exception:  # noqa: BLE001
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    cost_usd = gas * int(rpc(chain, "eth_gasPrice", []), 16) / 1e18 * eth + CHAINS[chain]["l1_usd"]
    net = gross - cost_usd
    want = max(CHAINS[chain]["min_usd"], WANT_SHARE * (usd_of(chain, rt[2], loan["p"], 1.0, eth) if rt[2] == loan["pt"] else gross))
    row.update({"result": "sim_ok", "gas": gas, "net_usd": round(net, 4), "want_usd": round(want, 4)})
    if net < want:
        return fail(res, "sim_negative" if net <= 0 else "dust_skipped")
    info["sim_positive_now"] = info.get("sim_positive_now", 0) + 1
    # 本番の依頼。共有の契約がまだ無い間は、プラスを数えるだけで出さない。minProfit に届かなければ契約が取り消す
    me, unit = executor(chain), usd_of(chain, rt[2], 10 ** 18, 1.0, eth) / 1e18
    mp = min_profit_for(profit, int(cost_usd / unit))
    if me and mp and now - loan.get("intent_t", 0) >= INTENT_AGAIN_SEC:
        mine = next((x for x in routes(chain, loan, pools, pay, diff, me) if x[0] == rt[0]), None)
        if mine:
            loan["intent_t"] = int(now)
            res.setdefault("intents", []).append({"chain": chain, "why": f"Teller の期限切れの担保 {loan['id']} 番 純益 {net:.2f} ドル",
                                                  "data": "0x" + run_data(mine[1], mine[2], mp, mine[3]).hex()})
    if not loan.get("positive_block"):              # 同じ貸し付けは 1 回だけ数える
        loan["positive_block"] = head
        res["opportunities"] += 1
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 6)


def one_chain(chain, st, now, res):
    info = {}
    head = int(rpc(chain, "eth_blockNumber", []), 16)
    scan_loans(chain, st)
    refresh(chain, st, head, res)
    loans = list(st.get("loans", {}).values())
    late = [x for x in loans if x.get("due") and now > x["due"]]
    for x in late:
        x["seen_default"] = 1
    todo = sorted((x for x in late if now >= x.get("park", 0)), key=lambda x: x.get("looked", 0))
    for x in todo[:MAX_LOOK]:
        x["looked"] = int(now)
        look(chain, st, x, now, head, res, info)
    soon = sorted((x for x in loans if x.get("due") and now <= x["due"]), key=lambda x: x["due"])
    old = [x for x in soon if now - (x.get("reh") or {}).get("t", 0) >= REHEARSE_EVERY_SEC]
    if old and not todo[MAX_LOOK:]:
        rehearse(chain, st, old[0], now)
    info.update({"head": head, "read_down_to": st.get("lo"), "loans": len(loans), "late": len(late), "parked": len(late) - len(todo), "race_cum": st.get("race_cum"),
                 "gone": (st.get("gone") or [])[-3:],
                 "nearest": [{"id": x["id"], "days": round((x["due"] - now) / DAY, 2), "principal": x["p"], **{k: v for k, v in (x.get("reh") or {}).items() if k in ("result", "value", "opens_at", "route")}}
                             for x in soon[:5]]})
    return info


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}, "chains": {}}
    t0 = time.time()
    for chain in CHAINS:
        try:
            res["chains"][chain] = one_chain(chain, state.setdefault(chain, {}), time.time(), res)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e))
            res["chains"][chain] = {"err": (type(e).__name__ + ": " + str(e))[:160]}
            res["last_error"] = chain + ": " + (type(e).__name__ + ": " + str(e))[:180]
    if not res["fail_kind"] and not res["positive"]:
        fail(res, "no_opportunity")
    res["sim_positive_now"] = sum(c.get("sim_positive_now", 0) for c in res["chains"].values())
    res["sec"] = round(time.time() - t0, 2)
    return res


# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"
