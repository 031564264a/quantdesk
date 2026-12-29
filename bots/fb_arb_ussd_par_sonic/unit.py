"""fb_arb_ussd_par_sonic：Sonic の USSD を、1:1 の窓口（焼く・作る）と DEX の値段の差で回す一周の裁定。元手なしの 1 取引。paper。

作り手：サブエージェントの作り手（2026-12-29）。実資金なし・送信なし・鍵なし。共有の実行契約（live/shared/Executor.sol）を使う（Sonic にはまだ置かれていない。置く費用は 約 0.002 ドル）。
まねた相手（調べたノート：notes/fb/2026-12-29-2230-fb_arb_ussd_par_sonic.md。受領書を公開 RPC で読んだ）：
  0x31e0046437692d710be0bbfb163a8702e7646db3（関数 0x88195f2d）：焼く向き
    0x3ed0f3f7b5c2bb6e5d0613ecf1efa0c35da9ad2e8478101ab9e8e321aedb4e11（ブロック 83587104、12-05）：池で USSD 73.5 を安く買い、窓口で焼いて frxUSD 73.5 に戻す。+66.14 wS（約 1.56 ドル）
  0x8e42603a1c4fefca474f6294bec796a89e880678：作る向き
    0x4ed59196fe5e9af8f092ab74a923dab6ff4f0971a27d3ec56bdd90f9dd4e22d4（ブロック 83601539、12-05）：窓口で USSD 54.86 を作り、WETH の池で高く売る。+2.10 USDC
仕組み：窓口 0x54e14489… は USSD と frxUSD を 1:1・手数料 0 で替える（だれでも呼べる）。池の USSD が 1 ドルから離れた分が利益になる。
  焼く（burn）：USDC →（WETH・wS）→ 池で USSD を買う → 窓口で焼いて frxUSD → scUSD → USDC
  作る（mint）：USDC → scUSD → frxUSD → 窓口で USSD を作る → 池で売る →（WETH・wS）→ USDC
  元手は借りない：最初の v3 型の交換が「先に渡して、後で払わせる」ので、その呼び返しの中で残りを全部回して払う。
やること（1 回）：
  1. 小さい量（5 ドル）を、区間（買う・売る・焼く・作る）ごとに 1 回の eth_call でまとめて試す。掛け合わせれば全部の道の差が分かる。約 5 秒おきに LOOP_SEC 秒まで見続ける。
  2. 差が下限に届きうる向きだけ、本番と同じ取引で量（20〜600 USDC）を振る。
  3. いちばん良い量で、残るトークン・残る承認が 0 であることまで確かめ、ガス後の純益が下限（0.02 ドルとガス代の 3 倍の大きい方）以上なら依頼（intents）を出して回を終える。
  4. 5 分に 1 回、窓口のログを読み、ほかの人が取った分より先に見ていたか（won_race / lost_race / unknown）を残す。
期待値：調査の最初の見込み（28 日で 13.4〜24.2 ドル）は、4 ブロック前を約 7 秒前と数えた誤りで甘い（混む時は約 2 秒前）。
  この単位で測り直すと、取られる 2 秒前から開いていた分は 12.7 ドル、5 秒前からは 10.4 ドル（12-05 を除くと 2.4・1.4 ドル）。**ふだんの日はほぼ 0、値動きの大きい日だけの単位**。
うまくいっている印：値動きの日に sim_positive_step が増え、race_cum の won_race が lost_race より多い。
だめな印：last_takes に lost_race が並ぶのに opportunities が 0。gaps_usd が空（窓口か池が止まった）。
割り込みはしない：見るのはブロックに入った後の状態だけで、待っている取引は読まない。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_arb_ussd_par_sonic"
CHAIN = "sonic"
RELAY = "http://127.0.0.1:8545/paper/sonic"

# 番地は全部固定（12-29 に公開 RPC で symbol・decimals・token0/1・asset・coins を読んで確かめた。ノートの表）
USDC = "0x29219dd400f2bf60e5a23d13be72b486d4038894"
USSD = "0x000000000eccff26b795f73fb0a70d48da657fef"
FRX = "0x80eede496655fb9047dd39d9f418d5483ed600df"         # frxUSD
SC = "0xd3dce716f3ef535c5ff8d041c1a41c3bd89b97ae"          # scUSD（6 桁）
WS = "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38"
WETH = "0x50c42deacd8fc9773493ed674b675be577f2634b"
WIN = "0x54e14489646fd9693ea5071cb5dfeb1f5afa8f03"         # USSD の窓口（ERC4626 の形。asset = frxUSD、mintFee・redeemFee = 0）
CRV = "0xf1232a1ab5661abdd6e02c6d8ac9940a23bb0b84"         # frxUSD/scUSD：Curve の池（0 = scUSD、1 = frxUSD）
FS = "0x63a66dd60b0f2812249802477ada8a890a030eca"          # frxUSD/scUSD：v3 型の池（薄い。12-07 はこちらが得な時があった）
# USSD の売り場：名前 → (型, 池, 相手の通貨, 相手の通貨と USDC の v3 型の池)。lb = Trader Joe の LB（先に送ってから swap(bool,address)）
VENUES = {
    "USDC": ("lb", "0x12f1cacda05242ccfe4c7139a46b8545bd2b2537", USDC, ()),
    "USDC3": ("v3", "0x092c0b146201bb16d9a37cfc0a7310b05fc8799b", USDC, ()),
    "WETH": ("lb", "0x1f65bee036bc4ea2610bd7c05603d7dc20be8fba", WETH, ("0xcfd41df89d060b72ebdd50d65f9021e4457c477e", "0x6fb30f3fcb864d49cdff15061ed5c6adfee40b40")),
    "wS": ("lb", "0x361f55337074ae43957204cb30ffbabbce4fb837", WS, ("0xb1bc4b830fcba2184b92e15b9133c41160518038", "0x5c4b7d607aaf7b5cde9f09b5f03cf3b5c923aeea")),
}
SC_POOLS = ("0x2c13383855377faf5a562f1aef47e4be7a0f12ac", "0xdd35c88b1754879ef86bbf3a24f81fcca5eb6b5d")      # scUSD/USDC（v3 型）
WAYS = [(v, f) for v, (_, _, _, fs) in VENUES.items() for f in (fs or (None,))]      # USSD の側の道：(売り場, USDC と相手の通貨の池)
EXITS = [(x, h) for x in SC_POOLS for h in (CRV, FS)]                               # frxUSD の側の道：(scUSD/USDC の池, frxUSD/scUSD の池)
LB_X = {"0x12f1cacda05242ccfe4c7139a46b8545bd2b2537": USSD, "0x1f65bee036bc4ea2610bd7c05603d7dc20be8fba": WETH, "0x361f55337074ae43957204cb30ffbabbce4fb837": WS}      # LB の getTokenX
DOLLAR = {USDC: 6, USSD: 18, FRX: 18, SC: 6}                 # ドルの通貨 → 桁
SWEEP = [USSD, FRX, SC, WS, WETH]
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
DRY_ADDR = "0x00000000000000000000000000000000000fb1e8"      # 仮の置き場所（共有の契約が未デプロイでも試せる）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"
Z = "0x" + "0" * 40

SMALL = 5                                     # 見つけるための小さい一周（ドル）
SIZES = (20, 50, 100, 150, 300, 600)          # USDC
MIN_NET_USD, GAS_MULT = 0.02, 3               # 依頼を出す純益の下限：0.02 ドルとガス代の 3 倍の大きい方
LOOP_SEC, LOOK_GAP = 24, 4.8                  # 1 回の中で見続ける秒数と間隔。機会の無い日が続くと、本番の runner が間隔を 6・12 秒に延ばす（RUNNER_CTX の gap）
MAX_PLANS = 6
PLAN_CHUNK, PLAN_GAS, SIM_GAS = 18, 45_000_000, 8_000_000      # 1 回の eth_call に 18 通りずつ（1 通り 約 100 万ガス）
GAS_FALLBACK = 1_200_000                      # 一周のガス（過去のブロックの見積もりで 95 万〜101 万）
RESEND_SEC, RESEND_MAX = 10, 30               # 同じ機会が開いたままの時に依頼を出し直す間隔と回数の上限
LAND_SEC = 1.5                                 # 依頼ができてから届くまでの見込み（ほかの単位の過去の実送信 3 件は 1.2〜1.7 秒）。勝ち負けを数える時だけに使う
DULL_SEC = 60                                 # 量を振って下限に届かなかった差は、この秒数か 1.2 倍に広がるまで振り直さない
TAKE_EVERY, TAKE_BACK, TAKE_MAX = 300, 300, 8      # 窓口のログを読む間隔（秒）・初回にさかのぼるブロック・1 回に読む受領書の数
SQRT_MIN, SQRT_MAX = 4295128740, 1461446703485210103287273052203988822378723970341
HUGE = 2 ** 200
E18, E6 = 10 ** 18, 10 ** 6
STEP = "(address,address,address,uint256,bytes)"
SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


def call(sig, *args):
    ts = sig[sig.index("(") + 1:-1]
    return sel(sig) + (encode(ts.split(","), list(args)) if ts else b"")


S_RUN = sel(f"run({STEP}[],address,uint256,address[])")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
E_NOPROFIT = sel("NoProfit(uint256,uint256)")
T_TRANSFER = "0x" + kec(b"Transfer(address,address,uint256)").hex()
T_KIND = {"0x" + kec(b"Withdraw(address,address,address,uint256,uint256)").hex(): "burn", "0x" + kec(b"Deposit(address,address,uint256,uint256)").hex(): "mint"}      # 窓口のログ


def slot(who, base):
    """mapping(address => uint256) の枠。"""
    return "0x" + kec(encode(["address", "uint256"], [who, base])).hex()


USDC_SLOT, USSD_SLOT = 9, 0x52C63247E1F47DB19D5CE0460030C497F067CA4CEBF71BA98EEADABE20BACE00      # 残高の枠（見つける試算だけに使う仮の残高。本番の確認では使わない）


class RpcError(RuntimeError):
    def __init__(self, err):
        self.err = err if isinstance(err, dict) else {"message": str(err)}
        super().__init__(json.dumps(self.err)[:300])


def rpc(method, params, timeout=20):
    """中継の接続切れだけ 1 回やり直す。"""
    for i in range(2):
        try:
            r = SESSION.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, headers={"X-QD-Caller": NAME}, timeout=timeout)
            j = r.json()
            break
        except requests.ConnectionError:
            if i:
                raise
            time.sleep(0.2)
    if j.get("error"):
        raise RpcError(j["error"])
    return j.get("result")


def read(res, method, params, timeout=20):
    res["reads"] = res.get("reads", 0) + 1
    return rpc(method, params, timeout)


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-4:] + [str(detail)[:160]]


def is_revert(e):
    err = e.err if isinstance(e, RpcError) else {}
    return err.get("code") == 3 or "revert" in str(err.get("message", "")).lower()


def rpc_kind(e):
    m = str(e).lower()
    return "rpc_range" if any(x in m for x in ("range", "too many blocks", "limit exceeded")) else "rpc_lag" if "not found" in m or "header" in m else "rpc_denied"


# ---------- 手順 ----------

def st(to, sig, *args, bal=Z, pos=0):
    """1 つの手順。bal があれば、data の pos バイト目からの額は、実行の時に「今持っている全部」に書き換わる。"""
    return (to, Z, bal, pos, call(sig, *args))


def price_limit(tin, tout):
    """交換を止める値段。ドルの通貨どうしは 1 対 1 から 3 割で止める（薄い池を端まで歩いて、試算のガスを使い切らないため）。"""
    if tin not in DOLLAR or tout not in DOLLAR:
        return SQRT_MIN if tin < tout else SQRT_MAX
    par = 2 ** 96 * 10 ** ((DOLLAR[max(tin, tout)] - DOLLAR[min(tin, tout)] + 24) // 2) // 10 ** 12
    return par * 837 // 1000 if tin < tout else par * 1140 // 1000


def v3(pool, tin, tout, amount, me, inner=None, everything=False):
    """v3 型の交換。amount > 0 は払う額、< 0 は受け取る額を決める。inner は、受け取った後・払う前にする手順。呼び返してよいのはこの池だけ。"""
    z = tin < tout
    data = sel("swap(address,bool,int256,uint160,bytes)") + encode(["address", "bool", "int256", "uint160", "bytes"],
                                                                  [me, z, amount, price_limit(tin, tout), encode([STEP + "[]"], [inner]) if inner else b""])
    return (pool, pool, tin if everything else Z, 68 if everything else 0, data)


def venue_steps(v, tin, tout, me):
    """USSD の売り場で、持っている tin を全部 tout に替える。"""
    kind, pool = VENUES[v][:2]
    if kind == "v3":
        return [v3(pool, tin, tout, 0, me, everything=True)]
    return [st(tin, "transfer(address,uint256)", pool, 0, bal=tin, pos=36), st(pool, "swap(bool,address)", tin == LB_X[pool], me)]


def buy(v, me):
    """USDC を払う側の後：相手の通貨 → USSD。"""
    return venue_steps(v, VENUES[v][2], USSD, me)


def sell(v, f, me):
    """USSD → 相手の通貨 → USDC。"""
    mid = VENUES[v][2]
    return venue_steps(v, USSD, mid, me) + ([v3(f, mid, USDC, 0, me, everything=True)] if f else [])


def swap_frx(h, tin, me):
    """frxUSD と scUSD を、持っている全部だけ替える。Curve への承認は使う額ちょうど（使い終われば 0）。"""
    if h == FS:
        return [v3(FS, tin, SC if tin == FRX else FRX, 0, me, everything=True)]
    i, j = (1, 0) if tin == FRX else (0, 1)
    return [st(tin, "approve(address,uint256)", CRV, 0, bal=tin, pos=36), st(CRV, "exchange(int128,int128,uint256,uint256)", i, j, 0, 0, bal=tin, pos=68)]


def redeem(h, me):
    """USSD を全部、窓口で焼いて frxUSD に戻し、scUSD に。"""
    return [st(USSD, "approve(address,uint256)", WIN, 0, bal=USSD, pos=36), st(WIN, "redeem(uint256,address,address)", 0, me, me, bal=USSD, pos=4)] + swap_frx(h, FRX, me)


def deposit(h, me):
    """scUSD を全部 frxUSD にし、窓口で USSD を作る。"""
    return swap_frx(h, SC, me) + [st(FRX, "approve(address,uint256)", WIN, 0, bal=FRX, pos=36), st(WIN, "deposit(uint256,address)", 0, me, bal=FRX, pos=4)]


def cycle(plan, usdc, me):
    """本番の一周。plan = (burn・mint, 売り場 v, USDC と相手の通貨の池 f（USDC の売り場は None）, scUSD/USDC の池 x, frxUSD/scUSD の池 h, USDC の売り場で焼く時に残りを売る池 y)。"""
    kind, v, f, x, h, y = plan
    amt = int(usdc * E6)
    if kind == "mint":
        return [v3(x, USDC, SC, amt, me, deposit(h, me) + sell(v, f, me))]
    if f:
        return [v3(f, USDC, VENUES[v][2], amt, me, buy(v, me) + redeem(h, me) + [v3(x, SC, USDC, 0, me, everything=True)])]
    return [v3(x, SC, USDC, -amt, me, buy(v, me) + redeem(h, me)), v3(y, SC, USDC, 0, me, everything=True)]      # 先に USDC を受け取り、scUSD で払う。残りの scUSD を USDC に


def run_data(steps, min_profit, out=None):
    """共有の実行契約の run(...) の calldata。"""
    return S_RUN + encode([STEP + "[]", "address", "uint256", "address[]"], [steps, out or USDC, min_profit, SWEEP])


# ---------- 試算 ----------

def override(owner, cash=False):
    """共有の契約を仮の場所に置く。cash のときは、区間ごとの試算のために仮の USDC・USSD を 5 ドル分だけ持たせる。"""
    o = {DRY_ADDR: {"code": RUNTIME.replace(DRY_OWNER[2:], owner[2:])}}
    if cash:
        o[USDC] = {"stateDiff": {slot(DRY_ADDR, USDC_SLOT): "0x" + (SMALL * E6).to_bytes(32, "big").hex()}}
        o[USSD] = {"stateDiff": {slot(DRY_ADDR, USSD_SLOT): "0x" + (SMALL * E18).to_bytes(32, "big").hex()}}
    return o


def aggregate(res, calls, over):
    """→ (ブロック, [(成功, bytes)])。1 回の eth_call。"""
    arg = [(MULTICALL3, sel("getBlockNumber()"))] + [(a, bytes(d)) for a, d in calls]
    raw = read(res, "eth_call", [{"to": MULTICALL3, "data": "0x" + (S_TRY + encode(["bool", "(address,bytes)[]"], [False, arg])).hex(), "gas": hex(PLAN_GAS)}, "latest", over], 30)
    r = decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]
    return int.from_bytes(r[0][1], "big"), [(ok, bytes(b)) for ok, b in r[1:]]


def gains(res, runs, cash=False):
    """[(手順, 増えたかを見る通貨)] をまとめて試す → (ブロック, [増えた額か None])。最低利益を届かない大きさにして必ず取り消させ、NoProfit に出る額を読む。
    理由の無い失敗はガス切れなので、半分ずつに分けて聞き直す（「差が無い」と数えない）。"""
    out, head, n, i = [], 0, PLAN_CHUNK if not cash else len(runs), 0
    while i < len(runs):
        part = runs[i:i + n]
        try:
            head, got = aggregate(res, [(DRY_ADDR, run_data(s, HUGE, t)) for s, t in part], override(MULTICALL3, cash))
        except RpcError as e:
            if not (is_revert(e) or any(x in str(e).lower() for x in ("gas", "unsuccessful"))):      # Sonic のノードは、全体のガス切れを "execution unsuccessful" と答える
                raise
            got = [(False, b"")] * len(part)
        if any(not ok and not b for ok, b in got) and len(part) > 1:
            n = (len(part) + 1) // 2
            continue
        out += [int.from_bytes(b[4:36], "big") if not ok and b[:4] == E_NOPROFIT else None for ok, b in got]
        i += n
    return head, out


def probe(res):
    """5 ドルの区間を全部まとめて試す → (ブロック, {burn・mint: [(差の割合, 売り場, f, x)] 良い順}, wS のドル)。"""
    me, n, m = DRY_ADDR, len(WAYS), len(EXITS)
    runs = [(([v3(f, USDC, VENUES[v][2], SMALL * E6, me)] if f else []) + buy(v, me), USSD) for v, f in WAYS]
    runs += [(sell(v, f, me), USDC) for v, f in WAYS]
    runs += [(redeem(h, me) + [v3(x, SC, USDC, 0, me, everything=True)], USDC) for x, h in EXITS]
    runs += [([v3(x, USDC, SC, SMALL * E6, me)] + deposit(h, me), USSD) for x, h in EXITS]
    runs += [([v3(f, USDC, WS, SMALL * E6, me)], WS) for f in VENUES["wS"][3]]
    head, g = gains(res, runs, True)
    b, s, o, d, w = g[:n], g[n:2 * n], g[2 * n:2 * n + m], g[2 * n + m:2 * n + 2 * m], [x for x in g[2 * n + 2 * m:] if x]
    if not any(b) or not any(s):
        fail(res, "sim_revert_route", "USSD の池が 1 つも通らない")
    if not any(o) or not any(d):
        fail(res, "sim_revert_protocol", "窓口か換金の池が通らない：" + ("焼けない " if not any(o) else "") + ("作れない" if not any(d) else ""))

    def rows(p, q):
        return sorted(((p[i] * q[j] / (SMALL * E18) / (SMALL * E6) - 1, *WAYS[i], *EXITS[j]) for i in range(n) for j in range(m) if p[i] and q[j]), key=lambda t: -t[0])
    return head, {"burn": rows(b, o), "mint": rows(s, d)}, SMALL * E18 / max(w) if w else None


def plans_of(kind, rows):
    """差の大きい順の道から、量を振る道を MAX_PLANS まで：USSD の側の良い 3 つに、それぞれいちばん良い換金の道。いちばん良いものには 2 番目の換金の池も。"""
    best, out = {}, []
    for r in rows:                             # USSD の側の道 → 換金の池ごとにいちばん良い (x, h)
        best.setdefault(r[1:3], {}).setdefault(r[3], r[4])
    for i, ((v, f), ex) in enumerate(list(best.items())[:3]):
        for x, h in list(ex.items())[:2 if i == 0 or not f else 1]:
            out.append((kind, v, f, x, h, next(p for p in SC_POOLS if p != x)))
    return out[:MAX_PLANS]


def size_up(res, plans):
    """本番と同じ一周（元手なし）を、道ごとに量を振って試す → [(増えた USDC（6 桁）, 道, 量, 山の頂の見積もり)] 道ごとに 1 つ、良い順。"""
    _, g = gains(res, [(cycle(p, a, DRY_ADDR), USDC) for p in plans for a in SIZES])
    out = []
    for i, p in enumerate(plans):
        y = [0] + [x or 0 for x in g[i * len(SIZES):(i + 1) * len(SIZES)]]
        k = max(range(1, len(y)), key=lambda j: y[j])
        out.append((y[k], p, SIZES[k - 1], peak((0,) + SIZES, y, k)))
    return sorted(out, key=lambda t: -t[0])


def peak(x, y, k):
    """いちばん良い量と両隣の 3 点を通る放物線の頂（粗い量の間の、もう少し良い量）。取れなければ粗い量のまま。"""
    if k + 1 >= len(x) or not y[k + 1]:
        return x[k]
    p, q = (x[k] - x[k - 1]) * (y[k] - y[k + 1]), (x[k] - x[k + 1]) * (y[k] - y[k - 1])
    top = x[k] - ((x[k] - x[k - 1]) * p - (x[k] - x[k + 1]) * q) / (2 * (p - q)) if p != q else x[k]
    return int(min(max(top, (x[k] + x[k - 1]) / 2), (x[k] + x[k + 1]) / 2))


def confirm(res, plan, usdc):
    """本番と同じ手順を最後まで通す（取り消させない）→ (増えた USDC、残った通貨と承認の一覧)。通らなければ None。
    owner を Multicall3 に見立て、その前後の残高を比べる。"""
    owner = [(t, call("balanceOf(address)", MULTICALL3)) for t in [USDC] + SWEEP]
    after = [(t, call("balanceOf(address)", DRY_ADDR)) for t in [USDC] + SWEEP] + [(t, call("allowance(address,address)", DRY_ADDR, w)) for t, w in ((USSD, WIN), (FRX, WIN), (FRX, CRV), (SC, CRV))]
    names = ["USDC", "USSD", "frxUSD", "scUSD", "wS", "WETH"]
    names = [f"{x}（契約）" for x in names] + ["承認 USSD→窓口", "承認 frxUSD→窓口", "承認 frxUSD→Curve", "承認 scUSD→Curve"] + [f"{x}（owner）" for x in names[1:]]
    _, r = aggregate(res, owner + [(DRY_ADDR, run_data(cycle(plan, usdc, DRY_ADDR), 1))] + owner + after, override(MULTICALL3))
    n = len(owner)
    ok, r = r[n][0], r[:n] + r[n + 1:]
    if not ok or any(not x or len(b) < 32 for x, b in r):
        return None
    w = [int.from_bytes(b[:32], "big") for _, b in r]
    stay = w[2 * n:] + [w[n + i] - w[i] for i in range(1, n)]
    return w[n] - w[0], [x for x, v in zip(names, stay) if v]


def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


def min_profit_for(profit, cost):
    """本番の minProfit：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    return max(1, min(profit, max(profit // 2, int(cost * 1.5) + 1)))


# ---------- 1 回 ----------

def look(state, res):
    """最新のブロックを 1 回見る。差が無ければ読み取りは 1 本だけ。"""
    head, rows, px = probe(res)
    now = time.time()
    if now - state.get("look_t", 0) > 60:
        state["since"] = head                      # ここから続けて見ている（この前に取られた分は unknown）
    state["look_t"] = now
    if head < state.get("head", 0) - 10:           # 遅れた提供元の答えで決めない
        fail(res, "rpc_lag", f"{head} < {state['head']}")
        return
    state["head"] = head
    res.update({"head": head, "native_usd": px and round(px, 6), "sim_positive_now": 0, "best_bps": {k: round(rs[0][0] * 1e4, 2) for k, rs in rows.items() if rs},
                "gaps_usd": {f"{k}/{v}": round(max(r[0] for r in rs if r[1] == v) * SMALL, 5) for k, rs in rows.items() for v in VENUES if any(r[1] == v for r in rs)}})
    dull, found = state.setdefault("dull", {}), False
    for kind, rs in rows.items():
        edge, d = rs[0][0] if rs else -1, dull.get(kind)
        # いちばん大きい量でも下限に届かない差と、さっき量を振って届かなかった差は、読み取りを増やさない
        small = edge * SIZES[-1] < MIN_NET_USD or (d and now - d["t"] < DULL_SEC and edge < d["edge"] * 1.2)
        found |= not small
        if small or not work(state, res, kind, rs, head, now, px):
            state.setdefault("open", {}).pop(kind, None)
    if not found:
        fail(res, "no_opportunity")


def work(state, res, kind, rs, head, now, px):
    """差のある向き 1 つ：量を振る → 本番と同じ取引で確かめる → 依頼。→ ガス後の純益が下限以上で開いているか。"""
    profit, plan, usdc, top = size_up(res, plans_of(kind, rs))[0]
    gas_price = int(read(res, "eth_gasPrice", []), 16)
    if gas_price <= 0 or not px:                   # 値段の欠けを、ガス代 0 の黒字と数えない
        fail(res, "price_unreliable", "ガス単価か wS の値段が読めない")
        return False

    def judge(p, gas):
        """→ (純益, ガス代, 下限以上か)。ドル。"""
        cost = gas * gas_price / E18 * px
        return p / E6 - cost, cost, p / E6 - cost >= max(MIN_NET_USD, GAS_MULT * cost)

    res["gaps_usd"][f"{kind}/{plan[1]}"] = round(profit / E6, 5)      # 量を振った池は、いちばん良い量での増えた額（ガス代の前）
    net, _, ok = judge(profit, GAS_FALLBACK)
    if not ok:
        fail(res, "sim_negative" if net <= 0 else "no_opportunity")
        state["dull"][kind] = {"t": now, "edge": rs[0][0]}
        return False
    res["opportunities"] += 1
    got = confirm(res, plan, top)
    if top != usdc and (got is None or got[1] or got[0] < profit * 0.98):      # 頂の見積もりが外れた：試した量に戻す
        top, got = usdc, confirm(res, plan, usdc)
    if got is None or got[1]:                      # 通らない・換金できないものか承認が残る：出さない
        fail(res, "sim_revert_swap", f"{kind}/{plan[1]}/{usdc}：" + ("通らない" if got is None else "残る " + "・".join(got[1])))
        return False
    profit, usdc = got[0], top
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(cycle(plan, usdc, DRY_ADDR), max(1, profit // 2)).hex(), "gas": hex(SIM_GAS)}
    try:
        gas = int(read(res, "eth_estimateGas", [tx, "latest", override(DRY_OWNER)]), 16)
    except RpcError as e:
        if is_revert(e):                           # 確かめている間に閉じた
            fail(res, "race_lost", f"{kind}/{plan[1]}/{usdc}：見積もりで取り消し")
            return False
        gas = GAS_FALLBACK                         # 見積もりだけ断られた：本番と同じ取引は通っているので、多めの既定値で数える
    net, cost, ok = judge(profit, gas)
    if not ok:
        fail(res, "sim_negative" if net <= 0 else "no_opportunity")
        return False
    res["sim_positive_now"] += 1
    ep = state.setdefault("open", {}).get(kind)
    if ep is None:                                 # 続いている同じ機会は 1 回だけ数える
        ep = state["open"][kind] = {"block": head, "sent_ts": 0, "n": 0, "ready": round(time.time(), 2)}
        res["positive"] += 1
        res["sim_positive_step"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    state["seen"] = [s for s in state.get("seen", []) if (s["kind"], s["block"]) != (kind, ep["block"])][-19:] + [{"kind": kind, "block": ep["block"], "last": head, "net": round(net, 4), "ready": ep.get("ready")}]
    res["best"] = {"kind": kind, "venue": plan[1], "usdc": usdc, "profit_usd": round(profit / E6, 5), "gas": gas, "gas_usd": round(cost, 5), "net_usd": round(net, 5), "block": head}
    me = executor()
    if me and now - ep["sent_ts"] >= RESEND_SEC and ep["n"] < RESEND_MAX:      # 番地が分からない間（共有の契約がまだ無い）は、数えるだけで依頼は出さない
        res.setdefault("intents", []).append({"chain": CHAIN, "why": f"USSD {'焼く' if kind == 'burn' else '作る'}・{plan[1]} の池・{usdc} USDC 純益 {net:.3f} ドル",
                                              "data": "0x" + run_data(cycle(plan, usdc, me), min_profit_for(profit, cost * E6)).hex(), "net": net})
        ep.update({"sent_ts": now, "n": ep["n"] + 1})
    return True


def judge_take(ready, block_ts):
    """勝ち負け。12-29 オーナー指摘：「見たブロックが先」を勝ちに数えると、計算と送信の時間の分だけ勝率が多めに出る。
    ready＝依頼ができた時刻、block_ts＝相手のブロックの時刻（秒に切り捨て＝本当は +0〜1 秒）。届く時刻が相手より前と言い切れる時だけ勝ち。"""
    if not ready:
        return "unknown"
    return "won_race" if block_ts > ready + LAND_SEC else "lost_race" if block_ts + 1 <= ready else "unknown"


def takes(state, res):
    """窓口のログから、ほかの人が利益を取った取引を拾い、こちらが先に見ていたかを残す。"""
    head = state.get("head")
    if not head or time.time() - state.get("take_t", 0) < TAKE_EVERY:
        return
    state["take_t"] = time.time()
    frm = max(state["take_next"], head - 5000) if state.get("take_next") else head - TAKE_BACK
    logs = read(res, "eth_getLogs", [{"address": WIN, "topics": [list(T_KIND)], "fromBlock": hex(frm), "toBlock": hex(head)}], 30) or []
    state["take_next"] = head + 1
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    txs = {lg["transactionHash"]: (T_KIND[lg["topics"][0]], int(lg["blockNumber"], 16)) for lg in logs}
    state["takes_skipped"] = state.get("takes_skipped", 0) + max(0, len(txs) - TAKE_MAX)
    for h, (kind, b) in list(txs.items())[-TAKE_MAX:]:
        rc = read(res, "eth_getTransactionReceipt", [h])
        own, net = {(rc.get("from") or "").lower(), (rc.get("to") or "").lower()}, {}
        for lg in rc.get("logs") or []:
            tp = lg["topics"]
            if len(tp) == 3 and tp[0] == T_TRANSFER and len(lg["data"]) >= 66:
                a, v = lg["address"].lower(), int(lg["data"][:66], 16)
                net[a] = net.get(a, 0) + v * (("0x" + tp[2][-40:]) in own) - v * (("0x" + tp[1][-40:]) in own)
        usd = net.get(USDC, 0) / E6 + net.get(WS, 0) / E18 * (res.get("native_usd") or 0)
        if any(v < 0 for v in net.values()) or usd < MIN_NET_USD:      # 利用者の両替・小さい取り分は数えない（WETH で残す人も数えない）
            continue
        mine = next((s for s in state.get("seen", []) if s["kind"] == kind and s["block"] < b <= s["last"] + 12), None)
        if mine and mine.get("judged"):            # 同じ機会は 1 回だけ数える（1 人目に取られた後の人を「勝ち」に足さない）
            continue
        if mine:
            r = judge_take(mine.get("ready"), int(read(res, "eth_getBlockByNumber", [hex(b), False])["timestamp"], 16))
            mine["judged"] = True
        else:
            r = "unknown" if b <= state.get("since", b) else "lost_race"
        cum[r] += 1
        state["last_takes"] = (state.get("last_takes") or [])[-9:] + [{"kind": kind, "block": b, "tx": h, "usd": round(usd, 4), "race": r, "ours": mine and mine["block"]}]


def _step(state, res):
    t0 = time.time()
    time.sleep(max(0.0, min(LOOK_GAP, state.get("look_t", 0) + LOOK_GAP - t0)))      # 前の回の最後に見てから、間を空ける
    gap = max(LOOK_GAP, (globals().get("RUNNER_CTX") or {}).get("gap") or 0)
    while True:
        t = time.time()
        look(state, res)
        res["looks"] = res.get("looks", 0) + 1
        if res.get("intents") or t + gap >= t0 + LOOP_SEC:      # 依頼が出たら早く終えて、送る係に渡す
            break
        time.sleep(max(0.0, t + gap - time.time()))
    if not res.get("intents"):
        takes(state, res)


def step(state: dict) -> dict:
    t0 = time.time()
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "sim_positive_now": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        fail(res, "sim_revert_protocol" if is_revert(e) else rpc_kind(e), f"{type(e).__name__}:{e}")
        res["last_error"] = f"{type(e).__name__}: {e}"[:200]
    if res.get("intents"):                         # 大きい順に、決まりの欄だけを渡す
        res["intents"] = [{k: v for k, v in it.items() if k != "net"} for it in sorted(res["intents"], key=lambda i: -i["net"])]
    res.update({"sec": round(time.time() - t0, 2), "open": state.get("open"), "race_cum": state.get("race_cum"), "last_takes": (state.get("last_takes") or [])[-3:]})
    return res


# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"
