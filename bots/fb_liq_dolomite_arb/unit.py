"""fb_liq_dolomite_arb：Dolomite（Arbitrum）の清算を、元手なしの 1 取引で取る単位。paper。

作り手：earner（Claude Opus 5.6、2026-12-23）。鍵なし・送信なし。送るのは live/ai_live.py だけ。
まねた相手（12-23 に公開ノードのログと依頼の中身で確かめた）：
  0xd8f3307ed6c18af8fd8d9312de552afd630729c1（普通の口座）：0xfb6750c39b3b67e3ae7c2d28bf948e9506dd07a608c47c083dad9754cfd22efd（ブロック 530248680、PENDLE 39,824 ドル分）、
    0xdcbf7f32c52f6506884feeaab7057b1be893f9fa39778cc42726fbbefedbe57a（530249032、WBTC）
  0xc12583e7d4874a4d111ec952b5e594531a5d4585：0xd67c3405a7628b56967dad2804d40b96405a13c63731db82da6730bce89d1f0b（530249112、PENDLE 3,411 ドル分）
  12-05 の 1 日で 64 件・19 者。ノートの「清算者は許可制」は、別の代行 0x8564f36e…（部分清算）の話で、この 3 者が使う代行 0xcc24caa6… は誰でも使える
  （無関係の番地に替えた同じ依頼が、1 つ前のブロックの eth_call で 3 件とも通った）。
残っていた長さ（この単位の契約と売り方で再現、ガスの前）：3,411 ドルの件は 40 ブロック（10 秒）前でも +186 USDC、直前で +215 USDC。WBTC の件は 4 ブロック前で +471 USDC。
しくみ：代行が割れた口座の借金を引き受け、担保を 5〜9% 引きで受け取り、渡した売り方（パラスワップの Uniswap v3 直通）で借金の通貨に替えて自分の口座へ入れる。
  残りを同じ取引で owner へ引き出す。担保が足りないときは、代行が担保の分だけの借金を引き受ける。
見つけ方：空の売り方で代行を呼ぶと、清算できる口座は「insufficient output amount」、できない口座は「Unliquidatable account」で断られる。
  口座ごとに要る担保の割合が違うので、割合を自分で計算せず、この断り文句で決める。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_dolomite_arb"
CHAIN = "arbitrum"
RELAY = "http://127.0.0.1:8545/paper/arbitrum"

MARGIN = "0x6bd780e7fdf01d77e4d475c821f1e7ae05409072"      # DolomiteMargin
PROXY = "0xcc24caa605375c011a4f7e6be7f6c2a3e377f368"       # 誰でも使える清算の代行
QUOTER = "0x61ffe014ba17989e743c5f6cb21bf9697530b21e"      # Uniswap v3 の QuoterV2
V3_ROUTER = "0xe592427a0aece92de3edee1f18e0157c05861564"   # パラスワップの v3 直通が使う出口（証拠の取引と同じ）
# 大口を分けて売るときの部品。相手の取引 0xfb6750c3… も、代行 → パラスワップの simpleSwap → 外の売り場、の順で複数の売り場に分けていた
AUGUSTUS = "0xdef171fe48cf0115b1d80b88dc8eab59176fee57"    # パラスワップ v5（代行が売りを頼む先。証拠の取引と同じ）
UROUTER = "0xa51afafe0263b40edaef0df8781ea9aa03e381a3"     # Uniswap の Universal Router（証拠の取引の v4 の売りの呼び手と同じ）
V2_ROUTER = "0x4752ba5dbc23f44d87826276bf6fd6b1c372ad24"   # Uniswap v2（見積もりだけ）
V4_QUOTER = "0x3972c00f7ed4885e145823eb7c655375d275a1c5"   # Uniswap v4（見積もりだけ）
PRICE_POOL = "0xc6962004f452be9203591991d15f6b388e09e8d0"  # Uniswap v3 WETH/USDC 0.05%（ガス代の換算だけ）
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
WETH = "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"
USDC = "0xaf88d065e77c8cc2239327c5edb3a432268e5831"
USDCE = "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8"
USDT = "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9"
DAI = "0xda10009cbd5d07dd0cecc66161fc93d7c9000da1"
CASH = {WETH, USDC, USDCE, USDT, DAI}                      # 利益になる借金の通貨。live/ai_live.py の換金できるお金と同じ
EVIDENCE = ("0xfb6750c39b3b67e3ae7c2d28bf948e9506dd07a608c47c083dad9754cfd22efd", 530248680)
ZERO = "0x" + "0" * 40

DRY_ADDR = "0x00000000000000000000000000000000000fb1c5"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"
E18, E36 = 10 ** 18, 10 ** 36
MIN_NET_USD = 0.05
MIN_DEBT_USD = 5.0
MIN_HELD_USD = 1.0                                          # 受け取る担保がこれより小さければ試さない（割引 5〜9% では MIN_NET_USD に届くかどうか）
HOT_RATIO, WARM_SEC, HOT_MAX = 1.5, 120, 150               # 担保 ÷ 借金（市場ごとの割引の後）がこれより低い口座をブロックごとに試す。残りは WARM_SEC おき
# 借金の無い口座（約 21.6 万）の念のための読み直しは、番地の先頭 2 桁の 256 組に分けて、WARM_SEC ごとに 1 組ずつ（1 周 約 8.5 時間）。新しく借りた口座は、ログですぐ見つかる。
# 前は 6 時間ごとに全部を一度に読み、その 15 分だけ Arbitrum の読み取りの平均が 約 70 → 184〜347 ミリ秒になっていた（同じチェーンの割引買いが遅れる。2027-01-01）
COLD_SETS = 256
# 12-24 meta（P209。1 分 約 270 回で unit の arbitrum の約 4 割）：毎ブロック試すのはこの比より低い口座だけ。上の口座は 1 回の最初のブロックで必ず試す。
# Berachain の fb_liq_dolomite_bera と同じ値（割れるのは約 1.15 から。向こうの getMarginRatio は 0.15。Arbitrum の値は依頼 meta-20261224-1815-dolomite-arb-margin の答え待ち）
EACH_RATIO = 1.25
# 12-25 meta（P226 と同じ直し。Arbitrum の unit の列で呼び出しがいちばん多い単位だった）：同じ回の 2 ブロック目からは、近い口座の市場の値段（代行と同じ DolomiteMargin の getMarketPrice）が
# 前に全部試した時からこの割合より動いていなければ、いま割れている口座だけを試す。割れるのは値段が動いた時か利息の分だけで、利息は毎回（約 20 秒）の最初のブロックで見る
PX_MOVE = 2e-4
SPLIT_USD, SPLIT_N, SPLIT_K = 1000.0, 10, 5                # 担保がこの額以上なら、売る量を 10 等分して、最大 5 つの売り場に配る案も試す
GAS_FALLBACK, SIM_GAS = 2_500_000, 15_000_000
WATCH_SEC = 18                                             # 1 回の中で、新しいブロックを見続ける秒数
FWD_CHUNK, BACK_CHUNK, MIN_CHUNK, BACK_PER_RUN = 10_000, 100_000, 500, 8
BACK_MAX = 100_000                                         # 中継は 1 回 100,000 ブロックまで（12-23 サーバーの断り）
FIRST_BLOCK = 28_000_000                                   # ここより前は読まない（Arbitrum の DolomiteMargin のデプロイより前）
SESSION = requests.Session()
POOL = ThreadPoolExecutor(max_workers=8)                    # 互いに待たなくてよい読み取りを同時に聞く
GAS_POOL = ThreadPoolExecutor(max_workers=3)
SIM_POOL, POOL_TOP2 = ThreadPoolExecutor(max_workers=8), ThreadPoolExecutor(max_workers=4)   # 中で別の枠を待つものは、枠を分ける（待ち合いで止まらないように）


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


ACC = "(address,uint256)"
WEI = "((bool,uint256),(bool,uint128))"
S_TAKE = sel(f"liquidate({ACC},uint256,uint256,bytes,uint256)")
S_PROXY = bytes.fromhex("596e0346")                        # 代行の関数（名前は公開されていない。並びは証拠の取引から読んだ）
S_AGG = sel("aggregate3((address,bool,bytes)[])")
S_QUOTE = sel("quoteExactInput(bytes,uint256)")
S_VALUES, S_BALS = sel(f"getAdjustedAccountValues({ACC})"), sel(f"getAccountBalances({ACC})")
S_PRICE, S_SPREAD = sel("getMarketPrice(uint256)"), sel("getLiquidationSpreadForPair(uint256,uint256)")
DIRECT = "(address,address,address,uint256,uint256,uint256,uint256,uint256,address,bool,address,bytes,bytes,bytes16)"
S_DIRECT = sel(f"directUniV3Swap({DIRECT})")
SIMPLE = "(address,address,uint256,uint256,uint256,address[],bytes,uint256[],uint256[],address,address,uint256,bytes,uint256,bytes16)"
S_SIMPLE = sel(f"simpleSwap({SIMPLE})")
S_V2Q = sel("getAmountsOut(uint256,address[])")
V4_KEY = "(address,uint24,int24,address,bytes)"            # 次の通貨・手数料・刻み・フック・フックへの中身
V4_QP = f"(address,{V4_KEY}[],uint128)"
S_V4Q = sel(f"quoteExactInput({V4_QP})")
S_EXEC = sel("execute(bytes,bytes[],uint256)")
V4_IN = f"(address,{V4_KEY}[],uint128,uint128)"
ERR = bytes.fromhex("08c379a0")
T_WITHDRAW = "0x" + kec(f"LogWithdraw(address,uint256,uint256,{WEI},address)".encode()).hex()
T_TRANSFER = "0x" + kec(f"LogTransfer(address,uint256,address,uint256,uint256,{WEI},{WEI})".encode()).hex()
T_LIQ = "0x1b9e65b359b871d74b1af1fc8b13b11635bfb097c4631b091eb762fda7e67dc7"   # LogLiquidate（12-05 の 64 件で確かめた）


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
    if "range" in m or "too many results" in m or "limit" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def reason(b):
    """取り消しの中身 → 読める文。"""
    if b[:4] == ERR:
        try:
            return decode(["string"], b[4:])[0]
        except Exception:  # noqa: BLE001
            return "?"
    return "0x" + b[:4].hex() if b else ""


def classify(e):
    """試算の取り消し → 理由コード。"""
    d = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
    m = reason(d) + str(e)
    if "insufficient output" in m:
        return "sim_revert_swap"                           # 売っても借金に足りない
    if d[:4] == sel("NotEnoughProfit(uint256,uint256)"):
        return "sim_negative"
    return "sim_revert_protocol" if d or "revert" in str(e).lower() else rpc_kind(e)


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 読む ----------

def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


def tag(b):
    return b if isinstance(b, str) else hex(b)


def multi(calls, block="latest"):
    """[(番地, bytes)] → [(通ったか, 戻り値)]。取り消しの中身も読める。"""
    data = S_AGG + encode(["(address,bool,bytes)[]"], [[(a, True, bytes(d)) for a, d in calls]])
    raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, tag(block)], 30)
    return [(ok, bytes(b)) for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]


def words(b, k=1):
    return [int.from_bytes(b[32 * i:32 * i + 32], "big") for i in range(k)] if len(b) >= 32 * k else None


def multi_split(calls, block="latest"):
    """multi と同じ。中継の先のガスの上限を超えたら、半分ずつに分けて聞き直す（12-23：重い口座が混ざると、小さく分けても超えた）。"""
    try:
        return multi(calls, block)
    except RpcError as e:
        if "out of gas" not in str(e).lower():
            raise
        if len(calls) == 1:
            return [(False, b"")]                          # 1 つでも超える口座は、読めないものとして飛ばす
        k = len(calls) // 2
        return multi_split(calls[:k], block) + multi_split(calls[k:], block)


def spread_calls(calls, size, block="latest"):
    """重い読み取りを分けて同時に聞く。"""
    parts = list(POOL.map(lambda i: multi_split(calls[i:i + size], block), range(0, len(calls), size)))
    return [r for p in parts for r in p]


def acc(a):
    return encode([ACC], [(a[0], int(a[1]))])


def values(accts, block="latest"):
    """口座ごとの (割引の後の担保ドル, 借金ドル)。読めなければ None。"""
    out = []
    for ok, b in spread_calls([(MARGIN, S_VALUES + acc(a)) for a in accts], 25, block):        # 60 では中継の先で out of gas（12-23）
        w = words(b, 2) if ok else None
        out.append((w[0] / E36, w[1] / E36) if w else None)
    return out


def positions(accts, block="latest"):
    """口座ごとの [(市場, 通貨, 正か, 量)]。"""
    out = []
    for ok, b in spread_calls([(MARGIN, S_BALS + acc(a)) for a in accts], 20, block):
        if not ok or not b:
            out.append([])
            continue
        ms, toks, _, weis = decode(["uint256[]", "address[]", "(bool,uint128)[]", "(bool,uint256)[]"], b)
        out.append([(m, t.lower(), s, v) for m, t, (s, v) in zip(ms, toks, weis) if v])
    return out


def pick_pairs(pos, px):
    """いちばん大きい借金と担保の組（換金できる借金を先に）→ [(借金の市場, 担保の市場)]。"""
    owed = sorted((x for x in pos if not x[2]), key=lambda x: (x[1] not in CASH, -x[3] * px.get(x[0], 0)))
    held = sorted((x for x in pos if x[2]), key=lambda x: -x[3] * px.get(x[0], 0))
    return [(o[0], h[0]) for o in owed[:1] if o[1] in CASH for h in held[:2]]


def prices(markets, block="latest"):
    ms = sorted(set(markets))
    return {m: (words(b) or [0])[0] for m, (ok, b) in zip(ms, multi([(MARGIN, S_PRICE + encode(["uint256"], [m])) for m in ms], block)) if ok} if ms else {}


def probe(items, block="latest"):
    """[(口座, 借金の市場, 担保の市場)] のうち、いま清算できるもの。代行に空の売り方を渡し、断り文句で決める。"""
    me = (MULTICALL3, 0)                                   # この読み取りの中の呼び手
    calls = [(PROXY, S_PROXY + encode([ACC, ACC, "uint256", "uint256", "uint256", "bytes"], [me, (a[0], int(a[1])), o, h, 0, b""])) for a, o, h in items]
    return [it for it, (ok, b) in zip(items, spread_calls(calls, 12, block)) if ok or "insufficient output" in reason(b)]


def eth_price(block="latest"):
    raw = rpc("eth_call", [{"to": PRICE_POOL, "data": "0x" + sel("slot0()").hex()}, tag(block)])
    return (int(raw[2:66], 16) / 2 ** 96) ** 2 * 1e12


# ---------- 売り方 ----------

def paths(a, b):
    """a → b の v3 の道（詰めた形）。"""
    out = [(a, f, b) for f in (100, 500, 3000, 10000)]
    for m in (WETH, USDC, USDT):
        if m not in (a, b):
            out += [(a, f, m, g, b) for f in (100, 500, 3000, 10000) for g in (100, 500, 3000)]
    return [b"".join(x.to_bytes(3, "big") if isinstance(x, int) else bytes.fromhex(x[2:]) for x in p) for p in out]


def sell_data(a, b, amount, path):
    """パラスワップの v3 直通の依頼（署名も外の見積もりも要らない）。下限は 1：足りなければ代行と契約が取り消す。"""
    return S_DIRECT + encode([DIRECT], [(a, b, V3_ROUTER, amount, 1, 2 ** 256 - 1, 0, 2 ** 40, ZERO, False, ZERO, path, b"", bytes(16))])


def routes(a, b):
    """売り場の候補 → [(種類, 最初のプールの印, 道)]。最初のプールが同じ道は、分けても別の売り場にならない。"""
    adr = lambda x: bytes.fromhex(x[2:])  # noqa: E731
    out = [("v3", p[20:43], p) for p in paths(a, b)]
    for m in (None, WETH, USDC):
        if m not in (a, b):
            out.append(("v2", adr(m or b), [a, m, b] if m else [a, b]))
    if WETH not in (a, b):                                 # v2 で WETH にして、深い v3 で仕上げる（v2 の WETH/USDC は浅い）
        out.append(("v2w", adr(WETH), [a, WETH]))
    if a != WETH:                                          # v4 は native の ETH を使う。WETH を売るときは v3 が深いので使わない
        hop = lambda t, f: (t, f, {100: 1, 500: 10, 3000: 60, 10000: 200}[f], ZERO, b"")  # noqa: E731  フックの無い標準のプールだけ
        for f in (100, 500, 3000, 10000):
            if b == WETH:
                out.append(("v4", f.to_bytes(3, "big") + adr(ZERO), [hop(ZERO, f)]))
            else:
                out.append(("v4", f.to_bytes(3, "big") + adr(b), [hop(b, f)]))
                out += [("v4", f.to_bytes(3, "big") + adr(ZERO), [hop(ZERO, f), hop(b, g)]) for g in (500, 3000)]
    return out


def quote_call(a, r, x):
    if r[0] == "v3":
        return QUOTER, S_QUOTE + encode(["bytes", "uint256"], [r[2], x])
    if r[0] in ("v2", "v2w"):
        return V2_ROUTER, S_V2Q + encode(["uint256", "address[]"], [x, r[2]])
    return V4_QUOTER, S_V4Q + encode([V4_QP], [(a, r[2], x)])


def quote_out(r, ok, b, rate=0):
    """見積もりの戻り値 → 受け取る量（読めなければ 0）。rate は 1 WETH で受け取る量（v2w の仕上げの概算。決めるのは試しの実行）。"""
    if not ok or len(b) < 32:
        return 0
    if r[0] == "v2w":
        return decode(["uint256[]"], b)[0][-1] * rate // E18
    return decode(["uint256[]"], b)[0][-1] if r[0] == "v2" else int.from_bytes(b[:32], "big")


def split_plan(a, b, amount, block="latest"):
    """売る量を SPLIT_N 等分し、いちばん多く受け取れる配り方を探す → ([(道, 量)], 受け取る見込み)。"""
    rs, part = routes(a, b), amount // SPLIT_N
    ends = [bytes.fromhex(WETH[2:]) + f.to_bytes(3, "big") + bytes.fromhex(b[2:]) for f in (100, 500, 3000)] if any(r[0] == "v2w" for r in rs) else []
    raw = spread_calls([(QUOTER, S_QUOTE + encode(["bytes", "uint256"], [p, E18])) for p in ends] + [quote_call(a, r, part) for r in rs], 12, block)
    rate, end = max([(int.from_bytes(d[:32], "big"), p) for p, (ok, d) in zip(ends, raw) if ok and len(d) >= 32] or [(0, b"")])
    first = {}
    for r, (ok, d) in zip(rs, raw[len(ends):]):
        out, k = quote_out(r, ok, d, rate), (r[0][:2], r[1])
        if r[0] == "v2w":
            r = (r[0], r[1], r[2], end)
        if out > first.get(k, (0, None))[0]:               # 最初のプールが同じ道は、良い方だけ
            first[k] = (out, r)
    best = [r for _, r in sorted(first.values(), key=lambda x: -x[0])[:SPLIT_K]]
    if not best:
        return [], 0
    size = lambda i: amount - part * (SPLIT_N - i)         # 割り切れない端数は最初の道に足す  # noqa: E731
    asks = [(r, i) for r in best for i in range(1, SPLIT_N + 1)]
    q = [quote_out(r, ok, d, rate) for (r, _), (ok, d) in zip(asks, spread_calls([quote_call(a, r, part * i) for r, i in asks], 12, block))]
    dp = {0: (0, [])}                                      # 配った数 → (受け取る量, 配り方)
    for j, r in enumerate(best):
        new = dict(dp)
        for used, (got, plan) in dp.items():
            for i in range(1, SPLIT_N + 1 - used):
                x = q[j * SPLIT_N + i - 1]
                if x and got + x > new.get(used + i, (0, None))[0]:
                    new[used + i] = (got + x, plan + [(r, i)])
        dp = new
    if SPLIT_N not in dp:
        return [], 0
    got, plan = dp[SPLIT_N]
    return [(r, part * i if n else size(i)) for n, (r, i) in enumerate(plan)], got


def split_data(a, b, amount, plan):
    """パラスワップの simpleSwap：担保を Universal Router に渡し、1 回の execute で全部の売り場に売る。受け取りはパラスワップ → 代行。"""
    cmds, inputs = b"", []
    for r, x in plan:
        kind, p = r[0], r[2]
        if kind == "v3":
            cmds += b"\x00"
            inputs.append(encode(["address", "uint256", "uint256", "bytes", "bool"], [AUGUSTUS, x, 0, p, False]))
        elif kind == "v2":
            cmds += b"\x08"
            inputs.append(encode(["address", "uint256", "uint256", "address[]", "bool"], [AUGUSTUS, x, 0, p, False]))
        elif kind == "v2w":
            cmds += b"\x08\x00"
            inputs += [encode(["address", "uint256", "uint256", "address[]", "bool"], ["0x" + "0" * 39 + "2", x, 0, p, False]),
                       encode(["address", "uint256", "uint256", "bytes", "bool"], [AUGUSTUS, 2 ** 255, 0, r[3], False])]      # 2^255 ＝ 手元の WETH を全部
        else:
            end = p[-1][0]                                 # native で受け取るときは、包んでから渡す
            to = "0x" + "0" * 39 + "2" if end == ZERO else AUGUSTUS
            cmds += b"\x10"
            inputs.append(encode(["bytes", "bytes[]"], [bytes([0x0b, 0x07, 0x0e]), [     # 払う・売る・受け取る
                encode(["address", "uint256", "bool"], [a, x, False]), encode([V4_IN], [(a, p, x, 0)]), encode(["address", "address", "uint256"], [end, to, 0])]]))
            if end == ZERO:
                cmds += b"\x0b"
                inputs.append(encode(["address", "uint256"], [AUGUSTUS, 2 ** 255]))
    give = sel("transfer(address,uint256)") + encode(["address", "uint256"], [UROUTER, amount])
    run = S_EXEC + encode(["bytes", "bytes[]", "uint256"], [cmds, inputs, 2 ** 40])
    return S_SIMPLE + encode([SIMPLE], [(a, b, amount, 1, 2 ** 256 - 1, [a, UROUTER], give + run, [0, len(give), len(give) + len(run)], [0, 0], ZERO, ZERO, 0, b"",
                                         2 ** 40, bytes(16))])


def take_data(a, owed, held, data, min_profit):
    """本番で送るのと同じ calldata。"""
    return S_TAKE + encode([ACC, "uint256", "uint256", "bytes", "uint256"], [(a[0], int(a[1])), owed, held, data, min_profit])


def dry_override():
    """未デプロイの契約を仮の番地に置く（owner・margin・proxy は slot 0〜2）。"""
    w = lambda x: "0x" + (x if isinstance(x, str) else hex(x))[2:].rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {w(0): w(DRY_OWNER), w(1): w(MARGIN), w(2): w(PROXY)}}}


def attempt(a, owed, held, eth_usd, gas_price, block="latest"):
    """清算 1 つを本番と同じ形で動かす → 記録の行（calldata の材料つき）。取り消しは例外のまま。"""
    two = POOL.submit(prices, [owed, held], block)
    spr = POOL.submit(multi, [(MARGIN, S_SPREAD + encode(["uint256", "uint256"], [held, owed]))], block)
    pos = {m: (t, v) for m, t, _, v in positions([a], block)[0]}
    px, (ok, b) = two.result(), spr.result()[0]
    spread = (words(b) or [0])[0] if ok else 0             # 12-27：取り消しの断り文句を数字として読まない
    if not spread:                                         # 0 とみなすと売る量を少なく見積もり、取れるものを赤字と数える
        raise RpcError({"message": "割引率が読めない"})
    if owed not in pos or held not in pos or not px.get(held):
        raise RpcError({"message": "execution reverted: 残高が変わった"})
    (tow, vow), (thd, vhd) = pos[owed], pos[held]
    amount = min(vhd, vow * (px[owed] * (E18 + spread) // E18) // px[held])       # 受け取る担保の量（証拠の取引と 1 単位まで一致）
    ps = paths(thd, tow)
    row = {"account": a[0], "number": str(a[1]), "owed": owed, "held": held, "held_usd": round(amount * px[held] / E36, 2)}
    if row["held_usd"] < MIN_HELD_USD:
        return dict(row, why="dust_skipped")               # 12-23：塵の担保 2 つを毎ブロック試し、62 回で 215 回失敗していた
    many = POOL_TOP2.submit(split_plan, thd, tow, amount, block) if row["held_usd"] >= SPLIT_USD else None
    q = multi([(QUOTER, S_QUOTE + encode(["bytes", "uint256"], [p, amount])) for p in ps], block)
    got = [(int.from_bytes(b[:32], "big"), p) for (ok, b), p in zip(q, ps) if ok and len(b) >= 32]
    ways = [("single", sell_data(thd, tow, amount, max(got)[1]))] if got else []
    if many:
        try:
            plan, _ = many.result()
            if plan:
                ways.append(("split", split_data(thd, tow, amount, plan)))
                row["legs"] = [[r[0], round(x / amount, 2)] for r, x in plan]
        except Exception as e:  # noqa: BLE001  分ける案が作れなくても、1 本の道は試す
            row["split_err"] = str(e)[:120]
    if not ways:
        return dict(row, why="no_route")
    runs = [(n, d, SIM_POOL.submit(simulate, a, owed, held, d, px[owed], eth_usd, gas_price, block)) for n, d in ways]
    good, err = [], None
    for n, d, f in runs:
        try:
            good.append((dict(f.result(), way=n), d))
        except RpcError as e:
            err = err or e
            row[n + "_err"] = classify(e)
    if not good:
        raise err
    top, data = max(good, key=lambda x: x[0]["net_usd"])
    row["net_by_way"] = {r["way"]: r["net_usd"] for r, _ in good}
    return dict(row, **top, data=data)


def simulate(a, owed, held, data, px_owed, eth_usd, gas_price, block):
    """本番と同じ形で 1 回動かし、ガスの後の純益を出す。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + take_data(a, owed, held, data, 0).hex()}
    est = GAS_POOL.submit(rpc, "eth_estimateGas", [tx, tag(block), dry_override()], 30)
    profit = int(rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), tag(block), dry_override()], 30), 16)
    out = {}
    try:
        gas = int(est.result(), 16)
    except Exception:  # noqa: BLE001
        gas, out["gas_guess"] = GAS_FALLBACK, 1
    usd, cost = profit * px_owed / E36, gas * gas_price / E18 * eth_usd
    return dict(out, profit_raw=profit, profit_usd=round(usd, 4), gas=gas, gas_usd=round(cost, 4), net_usd=round(usd - cost, 4))


# ---------- 口座の一覧 ----------

KEPT = {"tag": None, "accts": None}      # 前の回の口座の一覧（このプロセスの中だけ）。tag が状態と同じときだけ使う


def open_accts(state):
    """口座の一覧を状態から取り出す。12-25 meta（P232）：一覧は 1 本の文字列（accts_pack）で持つ。
    前は辞書のまま毎回 JSON で読み書きし、その間は同じプロセスの本番の単位が全部止まっていた。"""
    kept, KEPT["tag"] = dict(KEPT), None               # 途中で落ちたら、次は状態から読み直す
    if "accts" in state or "accts_pack" not in state:  # 前の版の状態・初めての回
        state["accts"] = {k: int(t) for k, t in state.get("accts", {a + ":" + n: 0 for a, n in SEED}).items()}
        state["accts_new"] = 1
    elif kept["tag"] is not None and kept["tag"] == state.get("accts_tag"):
        state["accts"] = kept["accts"]
    else:
        state["accts"] = {k: int(t) for k, t in (x.split(" ") for x in state["accts_pack"].split("\n") if x)}


def close_accts(state):
    """一覧が変わった回だけ文字列を作り直す（accts_new の印）。"""
    accts = state.pop("accts")
    if state.pop("accts_new", None) or "accts_pack" not in state:
        state["accts_pack"], state["accts_tag"] = "\n".join(f"{k} {int(t)}" for k, t in accts.items()), f"{time.time_ns()}-{time.perf_counter_ns()}"
    KEPT.update({"tag": state["accts_tag"], "accts": accts})


def absorb_logs(state, logs, fresh=False):
    """引き出し・振替に出た口座を足す。口座の番号は 256 ビットなので文字列で持つ。
    fresh（新しい側のログ）は、知っている口座もすぐ読み直す。12-25 meta（P232）：前は、借金が無いと分かった口座がその後に借りても、最長 6 時間読まなかった。"""
    known, woken = state["accts"], 0
    for lg in logs:
        d = lg["data"][2:]
        keys = ["0x" + lg["topics"][1][-40:].lower() + ":" + str(int(d[:64], 16))]
        if lg["topics"][0].lower() == T_TRANSFER:
            keys.append("0x" + lg["topics"][2][-40:].lower() + ":" + str(int(d[64:128], 16)))
        for k in keys:
            if k not in known or (fresh and known[k]):
                woken += k in known
                known[k], state["accts_new"] = 0, 1
    return woken


def get_logs(frm, to, topics):
    return rpc("eth_getLogs", [{"address": MARGIN, "fromBlock": hex(frm), "toBlock": hex(to), "topics": topics}], 40) or []


def scan(state, res, head):
    """新しい側と、さかのぼる側を読む。断られたら幅を半分にする。"""
    acts = [[T_WITHDRAW, T_TRANSFER]]
    state.setdefault("fwd", SEED_HEAD + 1)
    for _ in range(3):
        frm, to = state["fwd"], min(head, state["fwd"] + state.get("fchunk", FWD_CHUNK) - 1)
        if frm > to:
            break
        try:
            res["woken"] = res.get("woken", 0) + absorb_logs(state, get_logs(frm, to, acts), fresh=True)
            state["fwd"] = to + 1
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs:" + str(e)[:120])
            state["fchunk"] = max(MIN_CHUNK, state.get("fchunk", FWD_CHUNK) // 2)
            break
    state.setdefault("back", SEED_FROM - 1)
    for _ in range(BACK_PER_RUN):
        to, frm = state["back"], max(FIRST_BLOCK, state["back"] - state.get("bchunk", BACK_CHUNK) + 1)
        if to <= FIRST_BLOCK:
            break
        try:
            absorb_logs(state, get_logs(frm, to, acts))
            state["back"] = frm - 1
            state["bchunk"] = min(BACK_MAX, state.get("bchunk", BACK_CHUNK) * 2)   # 通るうちは広げる
        except Exception as e:  # noqa: BLE001
            fail(res, "rpc_back", None)
            state["bchunk"] = max(MIN_CHUNK, state.get("bchunk", BACK_CHUNK) // 2)
            state["back_err"] = str(e)[:120]
            break


def split(k):
    a, n = k.split(":")
    return a, n


def warm(state, res):
    """借金のある口座（印 0）を全部と、借金の無い口座（印 1）の 1 組を読み直し、近いもの（hot）と、その借金・担保の組を選ぶ。"""
    now, accts = time.time(), state["accts"]
    turn, last = int(now // WARM_SEC), state.get("cold_turn")
    if last is None:                                       # 前の版の状態：印は「次に読む時刻」。過ぎているものは借金があるかもしれないので、1 回だけ全部読む
        late = [k for k, t in accts.items() if 0 < t <= now]
        accts.update(dict.fromkeys(late, 0))
        state["accts_new"], last = 1, turn - 1
    want = {f"{i % COLD_SETS:02x}" for i in range(max(last + 1, turn - 3), turn + 1)}      # 間が空いたら、4 組まで追いつく
    state["cold_turn"] = turn
    keys = [k for k, t in accts.items() if not t or k[2:4] in want]
    lows, total = [], 0.0
    for k, v in zip(keys, values([split(k) for k in keys])):
        if v is None:
            continue
        if (v[1] < MIN_DEBT_USD) != bool(accts[k]):        # 借金の有り無しが変わった口座だけ、印を書き直す（一覧の文字列を作り直すのは、その時だけ）
            accts[k], state["accts_new"] = int(v[1] < MIN_DEBT_USD), 1
        if v[1] < MIN_DEBT_USD:
            continue
        total += v[1]
        if v[0] / v[1] < HOT_RATIO:
            lows.append((v[0] / v[1], k, v[1]))
    lows.sort()
    picked = [split(k) for _, k, _ in lows[:HOT_MAX]]
    pos = positions(picked)
    px = prices([m for p in pos for m, *_ in p])
    pairs = [(a, o, h, next(v for m, _, s, v in p if m == h and s) * px.get(h, 0) / E36) for a, p in zip(picked, pos) for o, h in pick_pairs(p, px)]
    # 12-23 meta（P172）：担保の全部でも MIN_HELD_USD に届かない組は、清算できても必ず dust_skipped になるので毎ブロック聞かない
    # （値段が読めない組は残す。0.9 は次の読み直しまでの値上がりの分）
    ratio = {k: round(r, 4) for r, k, _ in lows[:HOT_MAX]}
    state["hot"] = [[list(a), o, h, ratio[a[0] + ":" + a[1]]] for a, o, h, usd in pairs if usd >= 0.9 * MIN_HELD_USD or not px.get(h)]
    res["hot_dust"] = len(pairs) - len(state["hot"])
    state["warm_t"] = now
    res.update({"debt_usd": round(total), "borrowers": sum(1 for t in accts.values() if not t), "low": len(lows),
                "nearest": [{"account": k[:10], "ratio": round(r, 4), "debt_usd": round(d, 1)} for r, k, d in lows[:4]]})


# ---------- 相手と見比べる ----------

def study(state, res, head, eth_usd):
    """取られた清算を読む。1・20 ブロック前の状態で再現し、先に見えていたかを残す。"""
    state.setdefault("sfwd", max(0, head - 5000))
    frm, to = state["sfwd"], min(head - 1, state["sfwd"] + 4999)
    if frm > to:
        return
    try:
        logs = get_logs(frm, to, [T_LIQ])
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e), "liqs:" + str(e)[:120])
        return
    state["sfwd"] = to + 1
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    rep = state.setdefault("replay_cum", {})
    for n, lg in enumerate(logs):                          # 12-27：勝ち負けは全部数える（前は 7 件目から記録ごと消えた）。重い再現だけ 6 件まで
        d, blk = lg["data"][2:], int(lg["blockNumber"], 16)
        a = ("0x" + lg["topics"][2][-40:].lower(), str(int(d[64:128], 16)))
        held, owed = int(d[128:192], 16), int(d[192:256], 16)
        key = a[0] + ":" + a[1]
        seen = [e for e in state.get("episodes", []) if e["key"] == key and e["block"] < blk <= e.get("gone_block", blk) + 4]
        k = "won_race" if seen else "lost_race" if state.get("first_block", head) < blk else "unknown"
        cum[k] += 1
        if k == "lost_race":
            fail(res, "race_lost")
        row = {"block": blk, "tx": lg["transactionHash"], "account": a[0][:10], "by": "0x" + lg["topics"][1][-40:][:8], "race": k, "known": key in state["accts"]}
        for back in (1, 20) if n < 6 else ():
            try:
                base = int(rpc("eth_getBlockByNumber", [hex(blk), False])["baseFeePerGas"], 16)
                r = attempt(a, owed, held, eth_usd, base, blk - back)
                got = r.get("why") or ("positive" if r["net_usd"] > 0 else "negative")
                row[f"net_back{back}"] = r.get("net_usd")
            except RpcError as e:
                got = classify(e)
            except Exception as e:  # noqa: BLE001
                got = rpc_kind(e)
            row[f"back{back}"] = got
            rep[f"{got}_back{back}"] = rep.get(f"{got}_back{back}", 0) + 1
        state["takes"] = (state.get("takes") or [])[-19:] + [row]


# ---------- 1 回 ----------

def due_now(hot, live, full):
    """このブロックで試す組。full（回の最初のブロック）は全部、ほかは割れそうな口座と、いま割れている口座（live）だけ。"""
    return [(tuple(r[0]), r[1], r[2]) for r in hot
            if full or len(r) < 4 or r[3] < EACH_RATIO or r[0][0] + ":" + r[0][1] in live]


def moved(state, hot):
    """近い口座の市場の値段が、前に全部試した時から動いたか。値段は試す前に読む（読んだ後に動いた分は次のブロックで必ず気づく）。
    読めない市場があれば「動いた」として試す。前の値は、試すと決めた時だけ置き換える（少しずつのずれも積もれば気づく）。"""
    ms = {m for r in hot for m in (r[1], r[2])}
    try:
        px = prices(ms)
    except Exception:  # noqa: BLE001  読めなければ、前と同じように全部試す
        px = {}
    old = state.get("px") or {}
    if all(px.get(m) and old.get(str(m)) and abs(px[m] / int(old[str(m)]) - 1) <= PX_MOVE for m in ms):
        return False
    state["px"] = {str(m): str(p) for m, p in px.items()}
    return True


def once(state, res, head, full=True):
    """1 ブロック分：近い口座を試し、清算できるものを本番と同じ形で動かす。"""
    t0 = time.time()
    live = {e["key"] for e in state.get("episodes", []) if "gone_block" not in e} | set(state.get("open_keys", []))
    hot = due_now(state.get("hot", []), live, full)
    if hot and not moved(state, hot) and not full:
        hot = [r for r in hot if r[0][0] + ":" + r[0][1] in live]
        res["px_still"] = res.get("px_still", 0) + 1
    ask_gas = GAS_POOL.submit(rpc, "eth_gasPrice", []) if hot else None
    opens = probe(hot) if hot else []
    eps = state.setdefault("episodes", [])
    now = {a[0] + ":" + a[1] for a, _, _ in opens}
    state["open_keys"] = sorted(now)
    for e in eps:
        if "gone_block" not in e and e["key"] not in now:
            e["gone_block"] = head
    res.update({"head": head, "hot": len(hot), "open_now": len(now), "sim_positive_now": 0})
    gas_price, best = int(ask_gas.result(), 16) if ask_gas else 0, {}
    runs = [(it, POOL_TOP.submit(attempt, it[0], it[1], it[2], res["eth_usd"], gas_price)) for it in opens[:8]]
    for (a, o, h), f in runs:
        try:
            row = f.result()
        except RpcError as e:
            res["opportunities"] += 1
            fail(res, classify(e), str(e)[:120])
            continue
        res["opportunities"] += row.get("why") != "dust_skipped"      # 12-23 paper-judge：1 ドル未満の同じ口座を毎ブロック数え、1 時間で 2,368 増えていた
        if "why" in row:
            fail(res, row["why"])
            continue
        key = a[0] + ":" + a[1]
        if key not in best or row["net_usd"] > best[key]["net_usd"]:             # 同じ口座の担保違いは、良い方だけ
            best[key] = row
    for key, row in best.items():
        data = row.pop("data")
        res["candidate"] = row
        if row["net_usd"] < MIN_NET_USD:
            fail(res, "sim_negative" if row["net_usd"] <= 0 else "dust_skipped")
            continue
        res["sim_positive_now"] += 1
        floor = min(row["profit_raw"], max(row["profit_raw"] // 2, int(1.2 * row["gas_usd"] / row["profit_usd"] * row["profit_raw"])))
        res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Dolomite の清算 {key[:10]} 担保 {row['held_usd']:.0f} ドル 純益 {row['net_usd']:.2f} ドル",
                                              "data": "0x" + take_data(split(key), row["owed"], row["held"], data, floor).hex()})
        if not any(e["key"] == key and "gone_block" not in e for e in eps):      # 続いている同じ機会は 1 回だけ数える
            eps.append({"key": key, "block": head, "net_usd": row["net_usd"]})
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + row["net_usd"], 4)
    if not opens:
        fail(res, "no_opportunity")
    state["episodes"] = eps[-40:]
    res["decide_sec"] = round(time.time() - t0, 2)


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    state.setdefault("first_block", head)
    res.update({"eth_usd": round(eth_price(), 2), "looks": 0})
    if t0 - state.get("warm_t", 0) > WARM_SEC:
        warm(state, res)
        state["last_warm"] = {k: res[k] for k in ("debt_usd", "borrowers", "low", "nearest", "hot_dust")}
    # 12-26 meta（P238。P237 と同じ形）：runner が「6〜12 秒おきでよい」と決めたら、1 回の中でも見始めから gap 秒は次を見ない（0 なら前と同じ）
    gap = (globals().get("RUNNER_CTX") or {}).get("gap") or 0
    while True:
        look_t = time.time()
        once(state, res, head, full=res["looks"] == 0)
        res["probed"] = res.get("probed", 0) + res["hot"]        # この回で試した組の数（前は hot × looks）
        res["looks"] += 1
        if res.get("intents"):
            break                                          # 依頼が出たら、すぐ送る係に渡す
        if gap:
            time.sleep(max(0.0, min(look_t + gap, t0 + WATCH_SEC) - time.time()))
        new = head
        while time.time() - t0 < WATCH_SEC and new == head:
            time.sleep(0.5)
            new = int(rpc("eth_blockNumber", []), 16)
        if new == head:
            break
        head = new
    if not res.get("intents"):
        scan(state, res, head)
        study(state, res, head, res["eth_usd"])
    res.update(state.get("last_warm") or {})
    res.update({"accounts": len(state["accts"]), "scan": {"fwd": state.get("fwd"), "back": state.get("back"), "back_err": state.get("back_err")},
                "race_cum": state.get("race_cum"), "replay_cum": state.get("replay_cum"), "last_takes": (state.get("takes") or [])[-5:],
                "last_episodes": state.get("episodes", [])[-3:], "sec": round(time.time() - t0, 2)})


POOL_TOP = ThreadPoolExecutor(max_workers=4)                # 外側（清算 1 つずつ）。中の読み取りとは別の枠にして、待ち合いで止まらないようにする


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    open_accts(state)
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    close_accts(state)
    return res


# 12-23 に公開ノードで集めた、借金が 5 ドル以上の口座（SEED_FROM〜SEED_HEAD の引き出し・振替から）。残りは scan がさかのぼって足す
SEED_FROM, SEED_HEAD = 535810946, 535810945
SEED = (
    ("0x00a843ce761447c7e85529e0b7b1ed678fdc8c6f", "94110012670491625107941505952668934579890784621489655641120870630188471246305"),
    ("0x00a843ce761447c7e85529e0b7b1ed678fdc8c6f", "94110158313388426640553463504831821480759690332852155413199767913363981934220"),
    ("0x00a843ce761447c7e85529e0b7b1ed678fdc8c6f", "94110353798651079034031755957480935674244174028838796963041548409517886428528"),
    ("0x00a843ce761447c7e85529e0b7b1ed678fdc8c6f", "94110937775521520416182419713772286692306856875442140185735526661766189663846"),
    ("0x00a843ce761447c7e85529e0b7b1ed678fdc8c6f", "94111064113383134611214181190361143032686982321823308220976122969396262683067"),
    ("0x0168ecde600824c6fc9ce8e183c70c331c64e9a6", "94110851512704919177144169273890703729580425757597718003206618047033714294629"),
    ("0x019aec2d60d725132113bc87cd2c7b56f3614457", "5326487882977087730832211463994290730801629698513761909397429258539730588022"),
    ("0x0210c5484cf317df7e3752b3fc7bb10e72a2ca3b", "19455260002660790024332356551272282328004444621725099165902162022738118008481"),
    ("0x04583a93de3817c757a8bb1a7ae388581a9ecfff", "94110896175450404751569669198855627170057213722637970809487945902662281542595"),
    ("0x05e3a0f43e0f16a894965e3294459ef3d50f0098", "53264749272896136108320659220481975337056497319988388544725947332039604882531"),
    ("0x06a05d6d264b716562573a03f6e2a79ea725197a", "94109936675423500320785869086572191838417486748084496086418014020771084433457"),
    ("0x0721a49b1951c0f46714e262056b0714e8b883d4", "94109945846593837831410187038834469693030957584380962817154525029002533415435"),
    ("0x09284d75b224a7a055284c778df2126e2e59a6df", "28284214398413558857704796952948663237302362217486632489787303531508743078563"),
    ("0x0a7fcb938b2c9ab0449b567bb689ad054fe269f3", "103264338631257734089493156414953847694825379874057450737070672942770291530759"),
    ("0x0b35a69f40b5e84d7bb66300aa574a4880c1deed", "53264287244622595129874304368971890003625216582855439377831415779649868248374"),
    ("0x0b35a69f40b5e84d7bb66300aa574a4880c1deed", "94109569865378769279767128392639000493258970115470737260959622257226215797087"),
    ("0x0e80e7f0540e63efc7dd3fadf9a95a62d0eb50b6", "94109576042722311385023879945264906775450457272895425693188997624181139677419"),
    ("0x1285398f84f6a250cd0b1f70f181fbc1d0fef0ee", "94110667043017616285818001344130384915833466459446796845163879972122016145761"),
    ("0x1568a8220fa03225bc799d9e2735394f750a2b2c", "94109464892495269622396523358340768079445198179333480245265335631858574644596"),
    ("0x19a79bdfd53a9cb9f626c40c9d500d6ad5523f24", "68417320843749426121853785927890279336683399056934976274137844059783516819726"),
    ("0x1a03daba5c50ac8552a4ca542d16a8cb9709e3a7", "107223405238487037603524213023319745695161044159018194842634315558553722774239"),
    ("0x1b5bd4ed671c2e0ae70d3971b5a73dc51bdddb0b", "53264208246867696580695877959419411658511379984104333425603008227377289561481"),
    ("0x1b7d82e73f720e63a1f48499d8f8e2ff64f85433", "94110838726333238630149783897390015104824869244019807522844256089460086808640"),
    ("0x1dd5f0134117424b7b72dfdbf14558a2a42044a1", "94111108206194127116861245565557480220092818661074798435551055529622619448068"),
    ("0x2437558eddd4521b669da669dd8aeddc1d89d4dc", "109387727007141836751258773829118059114706027085132515922627675542664864779720"),
    ("0x257faaf8ced1461e1f132fb97787e6b9679a26c3", "113037561453205480272767439293797627836995423181410365594247299728194438454969"),
    ("0x259a373e58b07e785f0b4dc7b17df18c70ae595f", "97265262861133867682523274731761002679959949501374912062910715043210198223031"),
    ("0x26cbce16454744fa552e7135d0bfad3090563c92", "94110631870627926786527945591907070041260932854912189529607526231057902229234"),
    ("0x2f92cb207320af99100afab5a961ece195f818be", "94109356411311398464191684362010761597135618497770493858474641761948665443498"),
    ("0x31b95cf225989ef66e3a7a5bfe68968e65a5eb94", "94111056473969783467972837618071951801241835239608440711729498651197261085774"),
    ("0x347e71a57f72d0fc886e2545a56b2439e448ac85", "94110540240724568424371098546549910925588147425444807720513004817713312857216"),
    ("0x372556a3fdfc59af3c4cd0d075a521c0cb1a9fa6", "22334036510872784241918908973720289838617321536089161122556375916270912158428"),
    ("0x3ae833e8810a5928cef5a6a314c343fc1b405712", "94110338335586540845381459756503686166327671044643551712985206174920739380826"),
    ("0x3aef0c311f68fc7f332cd0d52863d89dc2139408", "53264235420438219964129895920173954196255008507081788042892410698912334156790"),
    ("0x3e8c91472fc50a8528e448ff501af9bf8c00cceb", "94110392708450001673210938756547319785174572567396248113154539555291023420896"),
    ("0x3f2489706588da1bbd8e8294562f67e1cfc444b5", "94109707954811917311448952358098033816820939816826440311380529732606631714595"),
    ("0x3f32f1b562b6da4841dfad3a993e133fad427fb0", "24392901415356502838976262269210794951273669282829843254708130226799488511096"),
    ("0x41f2c9d5a7fa941008001e1b5f9b10eaa118eec6", "53264275450683881236153333748841277858396243102680848634390756204537775541648"),
    ("0x4230f2b5ac4da469ff80154379a7ab1169f96753", "1000230000010300"),
    ("0x42e717cc89f95f7cb28fc2619b1714580fd024ea", "1000200000460200"),
    ("0x43a436518bbfa6e94cf533c4d0f888bfdb574ed5", "1000150000360200"),
    ("0x44cc8f4417c5353686d93000431b240e9d187923", "1"),
    ("0x453df11890357fb7e77e1ddffbd4ff6cbb02a523", "67896023708933344138026823396223373967225599768726743580104601019002203178979"),
    ("0x4594de64d7ffcabf324d6420f186b6325bce5c64", "91778812105780893216772713559149513755622794101390163855125781677279664178359"),
    ("0x466cb4739dac3174178eecd4a1c3cdc3453cbbcb", "1000130000080400"),
    ("0x466cb4739dac3174178eecd4a1c3cdc3453cbbcb", "94110379570628433966724333529238038245817147243165163416410943693790283451892"),
    ("0x4695adf9b8b10c38a640a783d152ca9db979df4b", "94110138525163537603916021660863510654733642814670366081989512814257923112213"),
    ("0x49f55fe94a1501efb8c98c9c16ace78670426eb6", "96485254980927263994934143109187271310942523726697121578587298545406222361276"),
    ("0x4b003868bbd5add0d1251553b829e58ba3cdcd3c", "94110434642525077247829865402387297263835406274549433909296066088689687874359"),
    ("0x4b003868bbd5add0d1251553b829e58ba3cdcd3c", "94110560569981912171508660266737974155056452819838102667598196439635184559442"),
    ("0x4b1f0d892d12040e7b45af2682b9a85c134f8241", "26267434023224649596842852987042169562526986393334973189296264934778427800296"),
    ("0x4cbb08320d4a8e882d447f9905dcfa41aeff634d", "20720412545343812709753401837756357842757622682599193770915790644406941436839"),
    ("0x4e52c8671e4f642b56a0a29b1f3f1d49a0e00214", "64688290331342064266931658492321634700830747009038805711658268879968557566998"),
    ("0x50ba55bf41580f0ba7df31d9d20b129e6d2df6ae", "100491711523260318222972751862234838958705433995266657496512159535525485142751"),
    ("0x51574c15423c3174f68ac2cca783952f0c698b92", "53264522000363670397859667334089663404836019041549838939846013177491551861575"),
    ("0x53250e530b96fb997896f5843318751014f33710", "1000240000000300"),
    ("0x5486a3cbb9a5b2342ca9d2e742742d0ece346233", "74753717455318847505948831629077765339716785819866586613193060704012113605838"),
    ("0x5547b895911cf61984ae632f77723cfde1495096", "271888736165702909850267819649333495977359418389004304411336391209772922685"),
    ("0x555b15942c57fa3b887b80bbb1116aaeab4dbb19", "20425419027479831360851333854891235043188253339770794461260363339068532840192"),
    ("0x56a407de963b4074d351f4ad550aa78f4ab3a119", "41077178418427899735556623943158982944472594414586765881083155985067440964648"),
    ("0x5f12c7dd3057eeeeffb4d28ed88fe77da1610e86", "94109967707782410460711921986730443496902372445404394331370509077313509473954"),
    ("0x624fc0a7b29002d7e06d35b9d7e0fc690a4febb6", "94110875303835859839408905574379913657419173631886844942877598861172090067528"),
    ("0x6290c4d5124876774f6aa1339f08952d91330f3b", "53264879669873813750367750289298242210464934519910598549105547097835081753768"),
    ("0x63aa067ac990ee5f7f71a8cbf6cc8684f2346217", "1000240000020300"),
    ("0x64ba8f1385f738273af963d695753f743e5a2d54", "94109526358657425142449923270635613864774770517675955371017555828502854857642"),
    ("0x655386a6453ff644dd162a79afcf31ce81f1a94e", "94110937456603617977703756196546955682314721977348505065062822901576324559722"),
    ("0x6631f2186228fa3a77a338c7950390084eefdf73", "100146440932559728478860558856707686302582213250711441186067505905240033623708"),
    ("0x667b1056c14f5b6a5adcb16121fffcc32ad34be6", "36015107728584683912710669236268456377689766593604987988458094150498605858674"),
    ("0x66940f6a7b11877be15e3153d046a8d6fe80724a", "94110288699717548357803181023081419435143626435556985950382413897142662448217"),
    ("0x685536c8764091272036277436aab7b1f2778a76", "94109814864764471725669437290381704969468459867594815470679271361767991581771"),
    ("0x6ccd88f0f9f3aa33d820ac65d63158540e260ad0", "1000130000160500"),
    ("0x6d3e8657fd8480d26cc87e7afc0865b4c8f7796e", "113398424828287504637687580573188925259556703781186653944746431459723893542470"),
    ("0x6d3e8657fd8480d26cc87e7afc0865b4c8f7796e", "69717180901889708525175943984961119621828461796079545236833506019329207917233"),
    ("0x6db0acdf2cf693b82a6170f9cc0aa5c2efbaeccd", "94110528186107390950275019921003961020009714794846824867841832217222403938945"),
    ("0x7033b1ca491ab7073e7fdf1dc3a0a6ec3773dbed", "53264367802329142638364174587689038855304633896396980825702143609044629703462"),
    ("0x71f33d41271cea19d64928aaa39b85828f568a8e", "94110709200974370559338729847931250889278396945090585987469704290048893589187"),
    ("0x731b4316949b369d1251dd7203a8b30a84106a37", "94110798139458910834690530191851452127635890239098173852797522508231803791649"),
    ("0x747001dd373e164f9327d8e218f22c38a5f33a9b", "53264859679302449844577169563933574263820267289013295775702654287390406349604"),
    ("0x77a21fe1b0a8e4315c2750326cf30117105b7fe1", "94109630114058512249789919646640079992332755040486673859566181149033417637265"),
    ("0x7c3ad821eab5b8a4588f8787df2dad63cfb8383e", "53264637074432010645165375204511622933887078893159123981814804897633047738083"),
    ("0x7cb4092e3df0f7501d40e02d393305da40c4203b", "53264639639322887567743504713587759150277367397556227583540105823164168565609"),
    ("0x82357fffadf6eeb2b0585b204a1e09ee5f73c640", "53264441562300574017000468848923640983048152052158597022003391973718259411370"),
    ("0x8256ecdb94e0452c28fdf12f46e6fa08791cccc4", "94110414839491286354198940737967578609947059920723000464503179841054703680058"),
    ("0x832f09273de1e731c575ad78e4ee06139a5269e3", "94109744372286984142736395486565955872207483689652112038675077558359916614197"),
    ("0x85ea64fdaa7f93f6be7a20c2001d1fa5f160f084", "94110873232116698811343265495642362989262042451650759051214477250611039498498"),
    ("0x88341a3e2cea38d37276c61a9e6c0db4d02bd465", "94110461614548965949088047049595570257383750409681830110584296381864069832898"),
    ("0x8ad727cabba3ef393aa3ab6f00e6e02f7386e14a", "80561397900665692396416095340860056688963374288368671439156738714831094651163"),
    ("0x8ad727cabba3ef393aa3ab6f00e6e02f7386e14a", "94110091585253450136769943691181695562646378429483836620790003137721330834281"),
    ("0x8c1a7688475f859fc6812e72c3368e2f5a45e07b", "97379974019645032711327385583341587640634733558991606708884854042442820208986"),
    ("0x8c2aaf878412bb216101d9716f62e7891a924af4", "94109783679706359541658796262035936721291481488409691494438390355723768454881"),
    ("0x8c8b134a68967c6faaa7bb0b9ea15ea06fc83b98", "94111094916405562891801445357219904767840780568092249015639810992530099549646"),
    ("0x8d8d2fd9d616fb1f879f31cc73bf269bae63f8dd", "53264282123485221730077333690906307930917866879320044578479265521499645552615"),
    ("0x8da74ed78cb35a02bd34475a24285f59709b4f76", "1000240000040300"),
    ("0x8e10df5ccb396d411d5ddb2e2f2678f6ce0bf5ae", "94110491667668977448342679675605077635596358614385463079947940522087683871942"),
    ("0x8ed7c8465a009ba15f751ee53682257f263a6c80", "114105558472817657056686036404679436067818956005200763475417807973484574550835"),
    ("0x8fa97dd3524a9662cbe2df35623fbfdba3f3904d", "94109626533554041633920897336852877084781364651320554520960524848379466506653"),
    ("0x92516c19f792185857a1a380d784211557ef963f", "94110566229258748015776983306607508179466775616770880852607766966138309403821"),
    ("0x93eaa8b9074273e77cad3ecb4f9d6e72bc688ac8", "94110751719750968288032682431225667413939123326114278423931590629410269344678"),
    ("0x977f139bbab6c0c4d6f504088e3f2c2d6c5c845d", "1000130000000400"),
    ("0x9803f6a74deb44d2fb2c2e2b5b3204d7663aa1bd", "52276130530074442003341175517955201323392210906319253997824142631960160856597"),
    ("0x98cee7a91d11f2ff4544b9765b6fdb62e2b59e3e", "0"),
    ("0x9e4115166d127636d62399d7cd22361674e1a564", "94110575014979939742190169147828433335916263782003338077292380377705588790700"),
    ("0x9fa4f24bbf548307463b519baecdae6cf4a8cb16", "1001150000430300"),
    ("0x9fa4f24bbf548307463b519baecdae6cf4a8cb16", "1001150000440300"),
    ("0x9fa4f24bbf548307463b519baecdae6cf4a8cb16", "1001150000450200"),
    ("0xa65b1b09a6786a47a79b05274e43ec9f27be460c", "94110265225384077479641144678364283866614961986327959077668788180518556552076"),
    ("0xa98f7492ba7f5cf700d024d943bb34b454633492", "53264235422152068782779759641729456742179825222445322576518259530686748437045"),
    ("0xad23cd9aa3cd8963ce25b52fdb0e9e91b3a453d4", "94111058544058559715914267952858038453456255640581827842249257206821395306396"),
    ("0xaef2fd27c7be2141295cfb2d9e6f480dee3fa7c0", "94109529223248367862152354356032714203106390593922858316999201582419896859556"),
    ("0xaf34be853b0c967744af42f3d63926624fbf58c1", "53264636180692745825532916281831463168076306121065666443961824502406724102717"),
    ("0xaf3f781390bf5aea3c11bf806c01eca629a0bb81", "1000230000000300"),
    ("0xb041b3d1b076e73d5853273479b041278ec11a16", "1000140000000200"),
    ("0xb12448284274e97d081854134cc0db74c488ca4e", "34344491525399370397739940526926740887956447834047528928045699303785218011696"),
    ("0xb20aab4cd244cf2645df2cdfbcd98ba7e2395927", "58715174034549754452813802657602789414089170543239965410892686005604054661905"),
    ("0xb3506b4ac1175c38c63f33bea9d62fcfeff0d36c", "94110385848928185888731657979545715066276436516708993165114987073778325847771"),
    ("0xb71307c9118a9f95975434e9988ccc4043a95d11", "94110533183103858353578167129022641587628909734097411770605536325799965976316"),
    ("0xb753294f8ba94d75fc8bcaccfcd63fca0b101135", "94110660702607999495131697177896452805303527282169415295717461758310063867340"),
    ("0xbc1044984582e9836b0b311880dd8908202a48b8", "53264025326014599123752546622933235212205593731924845841360771975882891884136"),
    ("0xbc3993c85b9a80887a07ff2812a949e27a500f11", "91387530171182811383344953352703522734391146144187446094766289814727368505260"),
    ("0xbd3df1969b930ac3521552af2947cef0c1638107", "24379486655103147780811938287324764740695641191042647915593974756392289419582"),
    ("0xbd493e5635db1adedcbaeccb3cbe9cfd0c86c5b8", "94110161807595817637046501423310993576578185721785331844121804845241519009469"),
    ("0xbd784bef1684cfd76b17ede51ef188d9a4ccce32", "36010128710236313439913743493727149745028685009897730986219095084935483377792"),
    ("0xbf495fdfd3e2d29cc23923baa4b6bf1780227e65", "8420200142604589568423837851153737758011903794240652126258517253115979720470"),
    ("0xc161c9a2d8767d2b3626c5f76a484d41b19f0cff", "1000130000020300"),
    ("0xc363b4ffa46ad78a46eea028a01c500badc6a1c6", "0"),
    ("0xc4e0907ea76453ae056bc9a39dddc50dbb19a6ea", "94109861495921784462167735763550282399673561810421875714011504321204804380088"),
    ("0xc653ca7d4a0eb9931dd9bb817257dee801ec7c3c", "115121928676673978438415874790022966831932542976961509713576824156841044413460"),
    ("0xc6ecc3477d51e0477cb31612446b9f34f6ac0b88", "53264553033743860964007021016944281613324002471847425335294177092354384956768"),
    ("0xc8842a6ae1fdeab2213821b5267d072547aa7a1f", "107976618384387101429062238734278101111483690131300418598836168341898994749858"),
    ("0xc9923a4bcc53147c52a713f6a23fe850f8dbe52f", "94110546578561864231961551836963394497929685370221674166859523381914399738141"),
    ("0xcecad2ee78235fdea0d80a8f1e57c8cec7745fd2", "53264114661053201253243332053303801094095109888433314197822743349266425261362"),
    ("0xd31f16dc5b18f78ef0af54bcc702ad4d23955728", "94110708835602724334096967398305477340117206278579977318720666825293716004688"),
    ("0xd47248d5cc7bd078d111b9bae350587621a5aab6", "66646412567889040399672594762351164634643281975217160627867489299143817854733"),
    ("0xd5466a1b5165137eb239e6e1470c3a816d333dc9", "75090580614815999389723443891085664554471112921851617161990934001417593463250"),
    ("0xd5466a1b5165137eb239e6e1470c3a816d333dc9", "94110427187918514240023388661597229117195966441723179441528256883363283434574"),
    ("0xd83b74ee95bdb3cf3d3dce53c41b933279cd73dd", "11648045660800637181896651607845559417988114151917541455331268970094485999888"),
    ("0xd9fe277aecc6eb676c4721386e3682cb3714d287", "100"),
    ("0xdac2c5d760ff866bc796ddb88dffec3d9a90b7e5", "94110373644216461563761851893393738794831164688706674390495007968834031199863"),
    ("0xdeade7d3368ddf060153fc014871e00c782d7ccc", "36235813533616721719093714981759029308756842312193207982933085905506791857386"),
    ("0xe1615c0e105816c011921d54539111c567fa2c66", "53264074651788404538953168181571001365368527094221410694002389163082944250867"),
    ("0xe1bb8492e6479ee6a5c7fd96e5c00eb2c5fc7e95", "94109434954840537260864030943121961052187760576198086123967222278386342888868"),
    ("0xe334931c4e8b2a314bac3304d466e3f800cb5c49", "94109560334959165686153677731766761210261447037421145549108975314275368560019"),
    ("0xe334931c4e8b2a314bac3304d466e3f800cb5c49", "94110879220743362074521044041204766788142101911179073107564227072397910165487"),
    ("0xe44b88dadbac54ba75beaa07aae99b243b0b9f87", "93796478687201591426236379993302403823969890508578878580947729005395250476821"),
    ("0xe4c49f90eec3304e033808355350c60daa0bfff0", "1000140000020200"),
    ("0xe5b13d7f6cb25af898e8bf7b001cadd698a3f679", "1000230000010300"),
    ("0xe75e31b2e55acad7d99993ec6ae1f6ecec49ef78", "53264819583483921526923869623142127011295488024679717030867226019008352421964"),
    ("0xe7c17eeddafee591bad24840e5912eeb8bdf1ede", "5326420695846633318864944243666727417432134059620524556098504599306874529524"),
    ("0xea97305fcf4a90de6a66953b4f94c21d5265a85b", "43779726135826759811497453586442593065100887788617682464404653412510795421921"),
    ("0xed521d16fb291e1e3525bf07df6dd01eeea34c2e", "94111096741110184263660536418779549936721311270558637991015230153485594163398"),
    ("0xee4292aaa49252775c335ac1b3eb464a46b35803", "103794994939953849005472156364996305569024581901876266648045559588216388974954"),
    ("0xee851afcbf60d569642c26b0ec03729ccd244a47", "53264050473077538310484178895011534881562124762048844579075337887794623678118"),
    ("0xeee7f2bab35edb494cc9ba5469890324e916587d", "1000150000040200"),
    ("0xeee7f2bab35edb494cc9ba5469890324e916587d", "1000150000050200"),
    ("0xf0accde95009b679bc68c3a9ca7c0018c66504a0", "53264904024772688106779814030789600901379107849119205363190137605596439555100"),
    ("0xfa386988ba971c4a4c0fa0e62fe8279b3c6cfb9b", "94109536487658796803231662631154023302312406146487044404649492648517698879577"),
    ("0xfb860e764c0f3a81e68493e58e9cb0e8e5340666", "25366500823670818919714323778488462656354361875671945170197578931915042814945"),
)

# DolomiteLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610055575f3560e01c80637a4e4ecf146100595780638da5cb5b1461006e5780638f76691a1461009d578063ec556889146100b0578063eeeef0f9146100c3575b5f80fd5b61006c61006736600461089e565b6100e4565b005b5f54610080906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b600154610080906001600160a01b031681565b600254610080906001600160a01b031681565b6100d66100d13660046108c8565b6101f8565b604051908152602001610094565b5f546001600160a01b0316331461010e576040516330cd747160e01b815260040160405180910390fd5b5f8054604080516001600160a01b039283166024820152604480820186905282518083039091018152606490910182526020810180516001600160e01b031663a9059cbb60e01b1790529051839286169161016891610988565b5f604051808303815f865af19150503d805f81146101a1576040519150601f19603f3d011682016040523d82523d5f602084013e6101a6565b606091505b50915091508115806101d457508051158015906101d45750808060200190518101906101d291906109b7565b155b156101f257604051631fa04fcd60e11b815260040160405180910390fd5b50505050565b5f80546001600160a01b03163314610223576040516330cd747160e01b815260040160405180910390fd5b6040805180820182523081525f6020820181905260025492519192909182916001600160a01b03169063596e03469061026c9086908e908e908e9088908f908f906024016109d7565b6040516020818303038152906040529060e01b6020820180516001600160e01b0383818316178352505050506040516102a59190610988565b5f604051808303815f865af19150503d805f81146102de576040519150601f19603f3d011682016040523d82523d5f602084013e6102e3565b606091505b5091509150816102f557805160208201fd5b60015460405163306430bb60e21b815284516001600160a01b03908116600483015260208601516024830152604482018b90525f92169063c190c2ec906064016040805180830381865afa15801561034f573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103739190610a60565b905080602001515f146103b557805160208201516040516305b1b04d60e01b8152600481018c9052911515602483015260448201526064015b60405180910390fd5b60015460405163306430bb60e21b815285516001600160a01b03908116600483015260208701516024830152604482018d90525f92169063c190c2ec906064016040805180830381865afa15801561040f573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104339190610a60565b805190915015806104475750868160200151105b8061045457506020810151155b1561048f578051610465575f61046b565b80602001515b60405163c7cdcdad60e01b81526004810191909152602481018890526044016103ac565b610499858c610530565b9550868610156104c65760405163c7cdcdad60e01b815260048101879052602481018890526044016103ac565b6104d360208d018d610ac1565b604080518d8152602081018d90529081018890526001600160a01b0391909116907f5b139eba78ea635d9730fabca1ca3904a0984d47bc5a7dd5366083847d0875ef9060600160405180910390a250505050509695505050505050565b60015460405163062bd3e960e01b8152600481018390525f9182916001600160a01b039091169063062bd3e990602401602060405180830381865afa15801561057b573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061059f9190610adc565b5f80546040516370a0823160e01b81526001600160a01b0391821660048201529293509091908316906370a0823190602401602060405180830381865afa1580156105ec573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106109190610af7565b6040805160018082528183019092529192505f9190816020015b604080518082019091525f808252602082015281526020019060019003908161062a57905050905085815f8151811061066557610665610b0e565b60209081029190910101526040805160018082528183019092525f91816020015b60408051610100810182525f8082526020808301829052835160808082018652838252918101839052808501839052606080820184905294840152838301829052820181905260a0820181905260c082015260e08101919091528152602001906001900390816106865790505090506001815f8151811061070957610709610b0e565b60200260200101515f019060ff16908160ff16815250506001815f8151811061073457610734610b0e565b6020026020010151604001516040019060ff16908160ff168152505085815f8151811061076357610763610b0e565b6020908102919091010151606001525f805482516001600160a01b0390911691839161079157610791610b0e565b60209081029190910101516001600160a01b0391821660a09091015260015460405163a67a6a4560e01b815291169063a67a6a45906107d69085908590600401610b4d565b5f604051808303815f87803b1580156107ed575f80fd5b505af11580156107ff573d5f803e3d5ffd5b50505f546040516370a0823160e01b81526001600160a01b03918216600482015286935090871691506370a0823190602401602060405180830381865afa15801561084c573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108709190610af7565b61087a9190610ca0565b9450505050505b92915050565b6001600160a01b038116811461089b575f80fd5b50565b5f80604083850312156108af575f80fd5b82356108ba81610887565b946020939093013593505050565b5f805f805f8086880360c08112156108de575f80fd5b60408112156108eb575f80fd5b508695506040870135945060608701359350608087013567ffffffffffffffff80821115610917575f80fd5b818901915089601f83011261092a575f80fd5b813581811115610938575f80fd5b8a6020828501011115610949575f80fd5b60208301955080945050505060a087013590509295509295509295565b5f5b83811015610980578181015183820152602001610968565b50505f910152565b5f8251610999818460208701610966565b9190910192915050565b805180151581146109b2575f80fd5b919050565b5f602082840312156109c7575f80fd5b6109d0826109a3565b9392505050565b87516001600160a01b03168152602080890151908201525f61010088356109fd81610887565b6001600160a01b03166040840152602089013560608401526080830188905260a0830187905260c0830186905260e0830181905282018390526101208385828501375f838501820152601f909301601f1916909101909101979650505050505050565b5f60408284031215610a70575f80fd5b6040516040810181811067ffffffffffffffff82111715610a9f57634e487b7160e01b5f52604160045260245ffd5b604052610aab836109a3565b8152602083015160208201528091505092915050565b5f60208284031215610ad1575f80fd5b81356109d081610887565b5f60208284031215610aec575f80fd5b81516109d081610887565b5f60208284031215610b07575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f8151808452610b39816020860160208601610966565b601f01601f19169290920160200192915050565b604080825283518282018190525f9190606090818501906020808901865b83811015610ba157610b9185835180516001600160a01b03168252602090810151910152565b9386019390820190600101610b6b565b50508683038188015287518084528184019250600581901b840182018983015f5b83811015610c8f57601f19878403018652815161016060ff825116855286820151878601528a820151610c208c87018280511515825260ff602082015116602083015260ff6040820151166040830152606081015160608301525050565b508982015160c081818801526080840151915060e0828189015260a08501519250610c576101008901846001600160a01b03169052565b908401516101208801529092015161014086018290529150610c7b81860183610b22565b978701979450505090840190600101610bc2565b50909b9a5050505050505050505050565b8181038181111561088157634e487b7160e01b5f52601160045260245ffdfea2646970667358221220a0b44afa98adab82e2cfd9350d6e05365e42c01b3d57c9abb6bdc01bedfa8aad64736f6c63430008180033"
