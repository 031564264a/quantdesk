"""fb_liq_fluid_poly：Polygon の Fluid（Instadapp。同じ金庫の工場 0x324c5dc1…）の金庫（T1 型）の清算を、元手なしの 1 取引で取る単位。paper。

作り手：earner（Claude Opus 5.6、2026-12-24）。鍵なし・送信なし。送るのは live/ai_live.py だけ。形は fb_liq_fluid_bsc・fb_liq_fluid_base を写した。契約は Base のものに、Fluid DEX で交換する段を足した。
なぜ：Fluid は 6 チェーンにあり、単位は Arbitrum・Base・BSC・Ethereum だけだった。Polygon の 12-05 の値下がりの日、公開ノードで読めた 6 万ブロック（98440000〜98519999 の 4 分の 3）に清算が 195 件・金庫 13 個・取り手 10 者以上。
まねた相手（12-24 に公開 RPC の受領書で確かめた。残り＝担保を売った額 − 返した額。ガス代は 0.3〜0.8 POL ＝ 約 0.02〜0.06 ドル）：
  0xa0000470c3e42e9ecc0ddf083cdce04c6c344457：0xf71cfd56a76c5244d82ba32ea51360e6778188e1e5b445419dfd165811eb78b1（ブロック 98486275、WETH/USDC、1,813.32 USDC を返し +65.08 USDC）、
    0x1ae9e233ee062022b8d67cc7a0ac61454ab0e37f3af895ec864b0afa53b2950c（98486805、859.41 を返し +24.55）、0x323869eb3d4a9c469f9e0b27fc9233b427de95c556809468f65bc990109ae0bb（98486892、+18.82）
  0xa8fcef0f8959befccd10060df57e51fad3fb44cc：0x8a8d932659b5ddb027f5208bc6be97182eac078d95c9e73ff93fda21ca2649a1（98470098、WBTC/USDT、204.89 USDT を返し +12.14 USDT）、
    0x31cb2766d7953fb3cd615d1c4dd2ee379ba8b8a60dd2ffc2c72bbe0db86353aa（98443489、+2.92 USDT）
しくみ：vault.liquidate(debt, colPerDebt, to, absorb) は誰でも呼べる。to に 0x…dEaD を渡すと「取れる担保・返す額」を書いた取り消しになるので、
  全部の金庫を 1 回の eth_call で見られる。absorb = true は、金庫がすでに肩代わりした借金の分も含む。
落とし穴：試算で額が出ても、金庫の借金の合計（slot 0 の 146〜209 ビット）が返す額より小さいと、桁あふれで断られる（blocked に残す）。自分で借りて合計を増やすことはしない。
借金が 2 通貨（USDC・USDT）の配合の金庫 3 個（TYPE() = 30000、12-24 13:36 に足した。12-05 の件数の 17%）：返す額は Fluid DEX の持ち分で数え、2 通貨を交換所の比で返す（片方だけで返すと 51043 で断られた）。
  まねた相手（受領書の差し引き、ガス 0.28〜0.52 POL の前）：0x7064819610786391fbe527b5b736616cdd69e042 の 0x044b36a8b5fc9b4a855767c8d3f7ad31640ebc6fe51adabaf5f64f1b1fd70583（98513205、+4.73 USDC）、
  0xd1df62213069081dbad7d22a6315084b8615aed6 の 0xd044b85cf2b4cdf8764c2ea86e55ef0db3d45471b6c58d10cb7761d00f87ade4（98486805、+3.12）・0xf92f0b203219354fbc0532ff70049a107eb16ccee9f74ce6457d90ca910fd37a（98513179、+2.43）
見ていないもの：担保が配合の金庫 6 個（TYPE() = 20000・40000）。売り場は Uniswap v3 と Fluid DEX だけ（QuickSwap v3・DODO は契約の呼び戻しの形が違う）。
Fluid DEX は AUSD を買うために要る：AUSD で返す金庫 3 個は 12-05 の件数の約 4 分の 1 で、Uniswap v3 に売り場が無い。
  まねた相手：0x7064819610786391fbe527b5b736616cdd69e042 の 0xd87ba9c0c566dc1429af583f87fc460b0df3c2bccbd49b0282b49429b970cf1d（98513195、USDC → AUSD を 0xde632c3a… で交換）
やること：新しいブロックごとに全部の金庫を見る → 取れる額があれば大きさと売り道を選ぶ → 本番と同じ calldata を eth_call（契約が無い間は state override）→ ガスを引いてプラスなら数える。
  取られた清算は、1 つ前のブロックの状態で再現し（replay）、先に見えていたか（race）を記録する。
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
NAME = "fb_liq_fluid_poly"
CHAIN = "polygon"
RELAY = "http://127.0.0.1:8545/paper/polygon"

FACTORY = "0x324c5dc1fc42c7a4d43d92df1eba58a54d13bf2d"
MORPHO = "0x1bf0c2541f820e775182832f06c0b7fc27a25f67"      # Morpho Blue（手数料なし）。12-24 の残高：USDC 19.1 万・USDT 11.9 万・WETH 126・WPOL 111 万
QUOTER = "0x61ffe014ba17989e743c5f6cb21bf9697530b21e"      # Uniswap v3 の QuoterV2（factory() が下の工場と同じことを確かめた）
V3_FACTORY = "0x1f98431c8ad98523631ae4a59f267346ea31f984"
PRICE_POOL = "0xb6e57ed85c4c9dbfef2a68711e9d6f36c56e0fcb"  # Uniswap v3 WPOL/USDC 0.05%（ドルへの換算だけ。token0 = WPOL）
ETH_POOL = "0xa4d8c89f0c20efbe54cba9e7e7a7e509056228d9"    # Uniswap v3 USDC/WETH 0.05%（同上。token0 = USDC）
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
DEAD = "0x000000000000000000000000000000000000dead"
NATIVE = "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"
WETH = "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270"        # ラップした native（Polygon では WPOL。名前は写し元のまま）
USDC = "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359"
USDT = "0xc2132d05d31c914a87c6611c10748aeb04b58e8f"
WBTC = "0x1bfd67037b42cf73acf2047067bd4f2c47d9bfd6"
ETH = "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619"
CASH = {USDC: 6, USDT: 6, WETH: 18, ETH: 18}               # 借りる通貨＝利益の通貨。live/ai_live.py の換金できるお金に入っているものだけ
USDCE = "0x2791bca1f2de4661ed88a30c99a7a9449aa84174"       # 橋の USDC。ETH・WBTC の深いプールがこちら側にある（通り道にだけ使う）
MIDS = (USDC, USDT, WETH, ETH, WBTC, USDCE)                       # 2 段の道の中継
VENUES = {"uni": (100, 500, 3000)}                         # 売り場 → 手数料（契約の kind 0 で売れる）
DEX_FACTORY = "0x91716c4eda1fb55e84bf8b4c7085f84285c19085" # Fluid DEX の工場。交換所は kind 2、1 段の道だけに使う
ETH_USD = {"v": 0.0}                                       # eth_price() が POL の値段と一緒に読む
EVIDENCE = ("0xf71cfd56a76c5244d82ba32ea51360e6778188e1e5b445419dfd165811eb78b1", 98486275)

DRY_ADDR = "0x00000000000000000000000000000000000fb1c7"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"
E18 = 10 ** 18
MIN_NET_USD = 0.05
MIN_POOL_USD = 1000.0                                     # これより中身の少ないプールは売り場にしない
MIN_DEBT_USD = 5.0                                         # これより小さい残りは試算しない
MIN_BUY2 = 1000                                            # 12-27：配合の金庫で 2 番目の通貨が要らないときに買う量（0.001 ドル）。契約は 1 段の購入を必ず通し、余りは同じプールで戻す
SHARES = (1.0, 0.5, 0.25, 0.1, 0.03, 0.01)                 # 取れる額のうち返す割合。売り場が浅いと小さい方が儲かる
GAS_FALLBACK, SIM_GAS = 900_000, 12_000_000
T3, SHARE_USD_E6 = 30000, 2_060_000                       # 借金が 2 通貨の配合の型・1 持ち分のだいたいの値段（12-05 の実測 194.91 ドル = 94.62 持ち分）
LIST_FORM = 4                                              # 一覧の形の版。変わったら 6 時間を待たずに読み直す
LIST_EVERY_SEC = 6 * 3600                                  # 金庫の一覧の読み直し
RELIST_SEC = 600                                           # 12-27：残高が読めないプールがあったときは、この秒数で読み直す
RESEND_BLOCKS = 20                                         # 約 30 秒（Polygon は 1 ブロック 約 1.5 秒）
WATCH_SEC = 18                                             # 1 回の中で、新しいブロックを見続ける秒数
LOG_CHUNK, MIN_CHUNK = 1000, 100                          # 30 秒で約 20 ブロック進む
TIP_WEI = 30 * 10 ** 9                                     # 再現のガス価格に足すチップ（Polygon の普通の下限 約 30 gwei）
LOG_REST_SEC = 150                                         # ログの読みを断られたら休む（相手の記録より、金庫の見張りに枠を回す。取りこぼしはせず、後で続きから読む）
LOG_LAG, LOG_TIMEOUT = 5, 12                                # ログは最新の 5 ブロック手前まで（遅れているノードが断る）。12-24 13:03：30 秒待ちで 1 回が 48 秒になっていた
LOG_ADDRS = 10                                              # 12-24 paper-judge：Polygon の一番大きい公開ノードは 1 回 10 番地まで（23 個を一度に聞くと断られ、71 回で errors 45・読めたログ 0 だった）
LOG_MAX_LAG, LOG_RESUME = 2000, 100                         # 12-24 17:00 paper-judge：読みがこれ以上遅れたら、最新の近くへ跳ぶ（跳んだ数は log.skipped に残す）。公開の口は古い範囲を断るので、一度遅れると戻れない
POLL_SEC = 1.0                                             # 次のブロックを見に行く間隔
SESSION = requests.Session()
POOL = ThreadPoolExecutor(max_workers=8)                    # 互いに待たなくてよい読み取りを同時に聞く（この中から POOL には出さない）
GAS_POOL = ThreadPoolExecutor(max_workers=3)
ROUTE_POOL = ThreadPoolExecutor(max_workers=4)


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


HOP = "(address,uint8,uint8,uint8,address)"
JOB = f"(address,address,address,address,uint256,uint256,bool,uint256,address,uint256,{HOP}[],{HOP}[])"
S_TAKE = sel(f"take({JOB},uint256)")
S_LIQ = sel("liquidate(uint256,uint256,address,bool)")
S_PERFECT = sel("liquidatePerfect(uint256,uint256,uint256,uint256,address,bool)")   # T3 型の見積もり（持ち分で聞く）
S_PAYBACK = sel("paybackPerfect(uint256,uint256,uint256,bool)")   # Fluid DEX：持ち分を返すのに要る 2 通貨の量（最後の引数 true で、取り消しの中身で答える）
S_AGG = sel("aggregate3((address,bool,bytes)[])")
S_DEXIN = sel("swapIn(bool,uint256,uint256,address)")
S_QUOTE = sel("quoteExactInput(bytes,uint256)")
S_QUOTE_OUT = sel("quoteExactOutput(bytes,uint256)")      # 届く量を決めて、渡す量を聞く。道は届く通貨から書く
RESULT = sel("FluidLiquidateResult(uint256,uint256)")
PAIR_RESULT = sel("FluidDexPerfectLiquidityOutput(uint256,uint256)")
DEX_RESULT = sel("FluidDexSwapResult(uint256)")            # 0x…dEaD あての swapIn の取り消し＝見積もり
PANIC = bytes.fromhex("4e487b71")
T_LIQ = "0x" + kec(b"LogLiquidate(address,uint256,uint256,address)").hex()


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


REVERTS = {sel("SwapShort(uint256,uint256)"): "sim_revert_swap", sel("NotEnoughProfit(uint256,uint256)"): "sim_negative",
           sel("Leftover(address,uint256)"): "sim_revert_route", sel("BadRoute()"): "sim_revert_route", PANIC: "sim_revert_protocol"}


def classify(e):
    """試算の取り消し → 理由コード。"""
    d = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
    if d[:4] in REVERTS:
        return REVERTS[d[:4]]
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


def multi_split(calls, block="latest"):
    """multi と同じ。中継の先のガスの上限を超えたら、半分ずつに分けて聞き直す（12-24：見積もりのまとめ読みが公開ノードで out of gas になった）。"""
    try:
        return multi(calls, block)
    except RpcError as e:
        if "out of gas" not in str(e).lower() or len(calls) == 1:
            if len(calls) == 1 and "out of gas" in str(e).lower():
                return [(False, b"")]
            raise
        k = len(calls) // 2
        return multi_split(calls[:k], block) + multi_split(calls[k:], block)


def list_vaults():
    """金庫の一覧 [番地, 担保, 返す通貨, 担保の桁, 返す通貨の桁]。T3 型（借金が 2 通貨の配合）は後ろに [2 番目の通貨, 交換所] が付く。担保が配合の型は外す。"""
    n = int(rpc("eth_call", [{"to": FACTORY, "data": "0x" + sel("totalVaults()").hex()}, "latest"]), 16)
    r = multi([(FACTORY, sel("getVaultAddress(uint256)") + i.to_bytes(32, "big")) for i in range(1, n + 1)])
    al = ["0x" + b[-20:].hex() for ok, b in r if ok]
    types = multi([(a, sel("TYPE()")) for a in al])
    t1 = [a for a, (ok, b) in zip(al, types) if not (ok and len(b) >= 32)]
    out = []
    for a, (ok, b) in zip(t1, multi([(a, sel("constantsView()")) for a in t1])):
        if ok and len(b) >= 8 * 32:
            out.append([a, "0x" + b[4 * 32 + 12:5 * 32].hex(), "0x" + b[5 * 32 + 12:6 * 32].hex(), b[7 * 32 - 1], b[8 * 32 - 1]])
    t3 = [a for a, (ok, b) in zip(al, types) if ok and int.from_bytes(b[:32], "big") == T3]
    for a, (ok, b) in zip(t3, multi([(a, sel("constantsView()")) for a in t3]) if t3 else []):
        if ok and len(b) >= 18 * 32:
            w = ["0x" + b[32 * i + 12:32 * i + 32].hex() for i in range(18)]
            if {w[10], w[11]} <= {USDC, USDT}:   # 8 番 = 担保、10・11 番 = 借金の 2 通貨、7 番 = 借金の側の交換所。借金の桁は持ち分の 18
                out.append([a, w[8], w[10], 0, 18, w[11], w[7]])
    return out, n


def smart(v):
    """借金が 2 通貨の配合の金庫か。"""
    return len(v) > 5


def ask(v, debt, absorb=True):
    if smart(v):                               # 持ち分 debt を返す見積もり。通貨の上限（1, 1）は 0x…dEaD あてでは使われない
        return S_PERFECT + encode(["uint256"] * 4 + ["address", "bool"], [debt, 1, 1, 0, DEAD, absorb])
    return S_LIQ + encode(["uint256", "uint256", "address", "bool"], [debt, 0, DEAD, absorb])


def share_costs(v, shares, block="latest"):
    """配合の金庫：持ち分の数ごとに、返すのに要る 2 通貨の量 → [(1 番目, 2 番目) か None]。"""
    r = multi([(v[6], S_PAYBACK + encode(["uint256"] * 3 + ["bool"], [x, 10 ** 30, 10 ** 30, True])) for x in shares], block)
    return [tuple(decode(["uint256", "uint256"], b[4:68])) if b[:4] == PAIR_RESULT and len(b) >= 68 else None for _, b in r]


def buy_exact(direct, fl, two, wants, block="latest"):
    """2 番目の通貨を wants だけ買うのに渡す量 → [(量, 手数料) か None]。1 段のプールに、届く量を決めて聞き、安い方を選ぶ
    （12-27：前は逆向きの売りの見積もりに往復の手数料を足していて、薄いプールでは 0.2% の余裕を超えて足りず、試算が落ちた。答えが 1 つも無いときだけ前の出し方を使う）。"""
    asks = [(x, int(k.split("-")[1])) for x in dict.fromkeys(wants) for k in direct]
    got = {}
    for (x, f), (ok, d) in zip(asks, multi_split([(QUOTER, S_QUOTE_OUT + encode(["bytes", "uint256"], [packed(two, (("uni", f, fl),)), x])) for x, f in asks], block) if asks else []):
        if ok and len(d) >= 32:
            got[x] = min(got.get(x, (1 << 256, 0)), (int.from_bytes(d[:32], "big"), f))
    if not got:
        for x, q in zip(wants, quote_best(direct, two, fl, wants, block)):
            if q:
                f = q[1][0][1]
                got[x] = (q[0] * (10 ** 6 + 2 * f) // 10 ** 6 + 1, f)
    return [got.get(x) for x in wants]


def smart_plans(state, v, rows, eth_usd, block="latest"):
    """配合の金庫の案。1 番目の通貨（USDC）を借り、2 番目の分だけ v3 の 1 段で買う。次のブロックで比がずれてもよいように 0.2% 多めに持ち、余りは契約が戻す。"""
    fl, two, pools = v[2], v[5], state["pools"]
    rows = [(x, y, c) for (x, y), c in zip(rows, share_costs(v, [x for x, _ in rows], block)) if c]
    if not rows:
        return []
    direct = {k: p for k, p in pools.items() if k.startswith("uni-") and k.endswith(f"-{min(fl, two)}-{max(fl, two)}")}
    back = buy_exact(direct, fl, two, [max(c[1], MIN_BUY2) for _, _, c in rows], block)
    sell = quote_best(pools, erc(v[1]), fl, [y for _, y, _ in rows], block)
    plans = []
    for (x, _, c), q, b in zip(rows, back, sell):
        if not (q and b):
            continue
        need, fee = q
        pay2 = need * 1002 // 1000 + 10
        amt = c[0] * 1002 // 1000 + 10 + pay2
        plans.append((usd(fl, b[0] - c[0] - need, eth_usd), fl, amt, hops(fl, [("uni", fee, two)], pools), hops(erc(v[1]), b[1], pools), (x, pay2)))
    return sorted(plans, key=lambda o: -o[0])


def answer(b):
    """0x…dEaD あての試算の取り消し → (担保, 返す額)。取れるものが無いときは None。"""
    return decode(["uint256", "uint256"], b[4:68]) if b[:4] == RESULT and len(b) >= 68 else None


def look(vaults, block="latest", unread=None):
    """全部の金庫で、いま取れる (金庫の行, 担保, 返す額)。読めなかった金庫の番地は unread に足す（取れるものが無いときも理由が返るので、答えが空なら読めていない）。"""
    out = []
    for v, (_, b) in zip(vaults, multi([(v[0], ask(v, 10 ** 30)) for v in vaults], block)):
        if not b and unread is not None:
            unread.add(v[0])
        got = answer(b)
        if got and got[1]:
            out.append((v, got[0], got[1]))
    return out


def total_borrow(vault, block="latest"):
    """金庫の借金の合計（利息の倍率を掛ける前の数。返す額と比べるときは少し小さめに出る）。"""
    x = int(rpc("eth_getStorageAt", [vault, "0x0", tag(block)]), 16) >> 146 & (1 << 64) - 1
    return (x >> 8) << (x & 255)


def eth_price(block="latest"):
    """POL のドル（名前は写し元のまま）。ETH のドルも一緒に読んで ETH_USD に置く。"""
    (ok, a), (ok2, b) = multi([(PRICE_POOL, sel("slot0()")), (ETH_POOL, sel("slot0()"))], block)
    if not (ok and ok2):
        raise RpcError({"message": "値段のプールが読めない"})
    ETH_USD["v"] = 1e12 / (int.from_bytes(b[:32], "big") / 2 ** 96) ** 2
    return (int.from_bytes(a[:32], "big") / 2 ** 96) ** 2 * 1e12


# ---------- 大きさと売り道 ----------

def erc(t):
    return WETH if t == NATIVE else t


def thick(pools, eth_usd, unread=None):
    """中身の薄いプールを外す（残高が読めなかったプールは残し、unread に足す）。薄いプールに大きい額の見積もりを聞くと、まとめ読みの全部が out of gas で落ちて、分けて聞き直すうちに数秒かかる（12-24）。"""
    ks = [k for k in pools if k.startswith("uni-")]
    asks = [(t, pools[k]) for k in ks for t in k.split("-")[2:]]
    bal = {}
    for i in range(0, len(asks), 200):
        part = asks[i:i + 200]
        for a, (ok, b) in zip(part, multi([(t, sel("balanceOf(address)") + pad(p)) for t, p in part])):
            bal[a] = int.from_bytes(b[:32], "big") if ok and len(b) >= 32 else None
    lost = {p for (_, p), x in bal.items() if x is None}   # 12-27：読めなかっただけのプールを残高 0 と見て、6 時間外していた
    if unread is not None:
        unread += sorted(lost)
    unit = {USDC: 1e-6, USDT: 1e-6, USDCE: 1e-6, WETH: eth_usd / E18, ETH: ETH_USD["v"] / E18, WBTC: 30 * ETH_USD["v"] / 1e8}
    # 値段の分かる側が両方とも（片方しか分からなければその側が）MIN_POOL_USD 以上
    return {k: p for k, p in pools.items() if k not in ks or p in lost or all(bal[(t, p)] * unit[t] >= MIN_POOL_USD for t in k.split("-")[2:] if t in unit)}


def load_pools(vaults, eth_usd, unread=None):
    """使いそうな組のプールを 1 回で全部聞く → {"売り場-手数料-小さい番地-大きい番地": プール}。"""
    toks = sorted({erc(t) for v in vaults for t in v[1:3] + v[5:6]} | set(MIDS))
    keys = [(n, f, a, b) for i, a in enumerate(toks) for b in toks[i + 1:] if {a, b} & set(MIDS) for n, fs in VENUES.items() for f in fs]
    out = {}
    for k in range(0, len(keys), 200):
        part = keys[k:k + 200]
        r = multi([(V3_FACTORY, sel("getPool(address,address,uint24)") + pad(a) + pad(b) + f.to_bytes(32, "big")) for n, f, a, b in part])
        for (n, f, a, b), (ok, d) in zip(part, r):
            if ok and int.from_bytes(d[-20:], "big"):
                out[f"{n}-{f}-{a}-{b}"] = "0x" + d[-20:].hex()
    out = thick(out, eth_usd, unread)
    out.update(load_dexes(set(toks)))
    return out


def load_dexes(toks):
    """Fluid DEX の交換所のうち、両方の通貨を使うもの（ETH そのものを扱うものは外す）。"""
    n = int(rpc("eth_call", [{"to": DEX_FACTORY, "data": "0x" + sel("totalDexes()").hex()}, "latest"]), 16)
    ds = ["0x" + b[-20:].hex() for ok, b in multi([(DEX_FACTORY, sel("getDexAddress(uint256)") + i.to_bytes(32, "big")) for i in range(1, n + 1)]) if ok]
    out = {}
    for d, (ok, b) in zip(ds, multi([(d, sel("constantsView()")) for d in ds])):
        if ok and len(b) >= 11 * 32:
            t0, t1 = "0x" + b[9 * 32 + 12:10 * 32].hex(), "0x" + b[10 * 32 + 12:11 * 32].hex()
            if t0 in toks and t1 in toks and t0 < t1:
                out[f"fdex-0-{t0}-{t1}"] = d
    return out


def pool_of(pools, n, f, a, b):
    return pools.get(f"{n}-{f}-{min(a, b)}-{max(a, b)}")


def paths(a, b, pools):
    """a → b の候補（プールがあるものだけ）。[(売り場, 手数料, 次の通貨), …] の並び。1 つの道は 1 つの売り場で通す（見積もりの契約が売り場ごとなので）。"""
    if a == b:
        return [()]
    out = [(("fdex", 0, b),)] if pool_of(pools, "fdex", 0, a, b) else []
    for n, fs in VENUES.items():
        out += [((n, f, b),) for f in fs if pool_of(pools, n, f, a, b)]
        out += [((n, f, m), (n, g, b)) for m in MIDS if m not in (a, b)
                for f in fs if pool_of(pools, n, f, a, m) for g in fs if pool_of(pools, n, g, m, b)]
        # 3 段は「… → USDC.e → USDC」で終わるものだけ（98395641 の勝者が使った深い道）
        out += [((n, f, m), (n, g, USDCE), (n, h, b)) for m in (ETH, WETH) if b == USDC and a not in (m, USDCE)
                for f in fs if pool_of(pools, n, f, a, m) for g in fs if pool_of(pools, n, g, m, USDCE) for h in fs if pool_of(pools, n, h, USDCE, b)]
    return out


def packed(a, path):
    out = bytes.fromhex(a[2:])
    for _, f, t in path:
        out += f.to_bytes(3, "big") + bytes.fromhex(t[2:])
    return out


def quote_call(pools, a, path, x):
    if path[0][0] == "fdex":
        t = path[0][2]
        return pool_of(pools, "fdex", 0, a, t), S_DEXIN + encode(["bool", "uint256", "uint256", "address"], [a < t, x, 0, DEAD])
    return QUOTER, S_QUOTE + encode(["bytes", "uint256"], [packed(a, path), x])


def quote_read(path, ok, d):
    """見積もりの答え → 受け取る量（読めなければ 0）。Fluid DEX は取り消しの中身で答える。"""
    if path[0][0] == "fdex":
        return int.from_bytes(d[4:36], "big") if d[:4] == DEX_RESULT and len(d) >= 36 else 0
    return int.from_bytes(d[:32], "big") if ok and len(d) >= 32 else 0


def quote_best(pools, a, b, amounts, block="latest"):
    """額ごとに、いちばん多く受け取れる道 → [(受け取り, 道) か None]。"""
    if a == b:
        return [(x, ()) for x in amounts]
    ps = paths(a, b, pools)
    if not ps:
        return [None] * len(amounts)

    def ask_all(pairs):
        r = multi_split([quote_call(pools, a, p, x) for x, p in pairs], block)
        got = {}
        for (x, p), (ok, d) in zip(pairs, r):
            if quote_read(p, ok, d):
                got.setdefault(x, []).append((quote_read(p, ok, d), p))
        return {x: sorted(g, reverse=True) for x, g in got.items()}

    # いちばん大きい額と小さい額だけ全部の道を聞き、間の額はその上位の道だけにする（呼び出しを 6 回 → 3 回）
    best, ends = {}, sorted({amounts[0], amounts[-1]})
    for got in POOL.map(lambda x: ask_all([(x, p) for p in ps]), ends):
        best.update(got)
    top = list(dict.fromkeys(p for x in ends for _, p in best.get(x, [])[:4])) or ps[:4]
    mid = [x for x in dict.fromkeys(amounts) if x not in ends]
    if mid:
        best.update(ask_all([(x, p) for x in mid for p in top]))
    return [best[x][0] if best.get(x) else None for x in amounts]


def quote_buy(pools, fl, debt, wants, block="latest"):
    """返す通貨を wants ずつ買う案 → [(渡す額, 届く額, 道) か None]。渡す額は逆向きの見積もりで決め、道と届く額は買う向きの見積もりで出す
    （12-27：逆向きだけで選ぶと、買いたい通貨がほとんど無いプールに当たり、上位 3 案が全部取り消しになりうる。fb_liq_fluid_base と同じ直し）。"""
    back = quote_best(pools, debt, fl, wants, block)
    costs = [q[0] if q else 0 for q in back]
    if not any(costs):
        return [None] * len(wants)
    out = []
    for x, c, q in zip(wants, costs, quote_best(pools, fl, debt, [c or 1 for c in costs], block)):
        if not c or not q or not q[0]:
            out.append(None)
            continue
        part = min(1.0, x / q[0]) * 0.999      # 要る額より少しだけ少なく買う。余らせない
        out.append((int(c * part), int(q[0] * part), q[1]))
    return out


def hops(a, path, pools):
    """売り道を契約の形に。"""
    out = []
    for n, f, t in path:
        out.append((pool_of(pools, n, f, a, t), 2, int(a < t), 0, t) if n == "fdex" else (pool_of(pools, n, f, a, t), 0, 0, 0, t))
        a = t
    return out


def usd(tok, amt, eth_usd):
    return amt / 10 ** CASH[tok] * {WETH: eth_usd, ETH: ETH_USD["v"]}.get(tok, 1.0)


def debt_usd(v, amt, eth_usd):
    """返す額のだいたいのドル。小さい残りを外す目安だけ。"""
    if smart(v):
        return amt / E18 * SHARE_USD_E6 / 1e6
    return amt / 10 ** v[4] * {WETH: eth_usd, ETH: ETH_USD["v"], WBTC: 30 * ETH_USD["v"]}.get(erc(v[2]), 1.0)


def plan(state, v, avail, eth_usd, block="latest"):
    """大きさごとの案 → [(見込みの利益ドル, 借りる通貨, 借りる額, 入りの段, 出の段)]（配合の金庫は 1 つ多い）。良い順。"""
    debt, col, pools = erc(v[2]), erc(v[1]), state["pools"]
    sizes = [int(avail * s) for s in SHARES]
    r = multi([(v[0], ask(v, x)) for x in sizes], block)
    got = [answer(b) for _, b in r]
    rows = [(x, g[0]) for x, g in zip(sizes, got) if g and g[1] and g[0]]
    if not rows:
        return []
    if smart(v):
        return smart_plans(state, v, rows, eth_usd, block)
    out = []
    for fl in ([debt] if debt in CASH else [USDC, USDT, WETH]):
        sell = ROUTE_POOL.submit(quote_best, pools, col, fl, [c for _, c in rows], block)
        buy = None if fl == debt else ROUTE_POOL.submit(quote_buy, pools, fl, debt, [x for x, _ in rows], block)
        out.append((fl, sell, buy))
    plans = []
    for fl, sell, buy in out:
        for k, ((x, _), b) in enumerate(zip(rows, sell.result())):
            if not b:
                continue
            cost, share, rin = x, 1.0, []
            if buy:
                if not buy.result()[k]:
                    continue
                cost, bought, path = buy.result()[k]
                share, rin = min(1.0, bought / x), hops(fl, path, pools)      # 買えた分だけ返せて、担保もその割合で届く
            if cost > 0:
                plans.append((usd(fl, int(b[0] * share) - cost, eth_usd), fl, cost, rin, hops(col, b[1], pools)))
    return sorted(plans, key=lambda o: -o[0])


def take_data(v, p, min_profit):
    """本番で送るのと同じ calldata。p は plan() の案。配合の金庫の案だけ、最後に（持ち分, 2 番目の通貨を買う量）が付く。"""
    _, fl, amt, rin, rout = p[:5]
    shares, pay2 = p[5] if len(p) > 5 else (0, 0)
    return S_TAKE + encode([JOB, "uint256"], [(v[0], v[2], v[1], fl, amt, 0, True, shares, v[5] if shares else "0x" + "00" * 20, pay2, rin, rout), min_profit])


def dry_override():
    """未デプロイの契約を仮の番地に置く（owner・morpho・weth は slot 0〜2）。"""
    w = lambda x: "0x" + (x if isinstance(x, str) else hex(x))[2:].rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {w(0): w(DRY_OWNER), w(1): w(MORPHO), w(2): w(WETH)}}}


def simulate(v, p, eth_usd, gas_price, block="latest"):
    """案 1 つを本番と同じ形で動かす → 記録の行。取り消しは例外のまま。"""
    fl, amt = p[1:3]
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + take_data(v, p, 0).hex()}
    est = GAS_POOL.submit(rpc, "eth_estimateGas", [tx, tag(block), dry_override()], 30)
    profit = int(rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), tag(block), dry_override()], 30), 16)
    row = {"vault": v[0], "flash": fl, "amount": amt, "profit_raw": profit, "profit_usd": round(usd(fl, profit, eth_usd), 4)}
    try:
        gas = int(est.result(), 16)
    except Exception:  # noqa: BLE001
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    cost = gas * gas_price / E18 * eth_usd
    row.update({"gas": gas, "gas_usd": round(cost, 4), "net_usd": round(row["profit_usd"] - cost, 4)})
    return row


def best_of(state, res, v, avail, eth_usd, gas_price, block="latest"):
    """案を良い順に 3 つまで動かし、純益がいちばん大きいもの → (行, 案)。全部だめなら (None, 最後の理由)。"""
    why, best = "no_route", None
    runs = [(p, POOL.submit(simulate, v, p, eth_usd, gas_price, block)) for p in plan(state, v, avail, eth_usd, block)[:3]]
    for p, f in runs:
        try:
            row = f.result()
        except RpcError as e:
            why = classify(e)
            continue
        if best is None or row["net_usd"] > best[0]["net_usd"]:
            best = (row, p)
    return best or (None, why)


# ---------- 相手と見比べる ----------

def study(state, res, head, eth_usd):
    """取られた清算を読む。1 つ前のブロックの状態で再現し、先に見えていたかを残す。"""
    tip = head - LOG_LAG
    state.setdefault("fwd", max(0, tip - LOG_RESUME))
    if tip - state["fwd"] > LOG_MAX_LAG:       # 古い範囲は断られ続け、1 つ前のブロックの再現もできない。飛ばした分は「見ていない」と数える
        state["log_skipped"] = state.get("log_skipped", 0) + tip - LOG_RESUME - state["fwd"]
        state["fwd"] = tip - LOG_RESUME
        state.pop("log_part", None)
    res["log"] = {"lag": tip - state["fwd"], "skipped": state.get("log_skipped", 0)}
    part = state.get("log_part")               # 前の回に読めた番地の分。続きから読む
    frm, to = state["fwd"], part["to"] if part else min(tip, state["fwd"] + state.get("chunk", LOG_CHUNK) - 1)
    if frm > to or time.time() < state.get("log_rest", 0):
        return
    try:
        addrs = [v[0] for v in state["vaults"]]
        if not part or part["addrs"] != addrs:
            part = {"to": to, "i": 0, "logs": [], "addrs": addrs}
        for i in range(part["i"], len(addrs), LOG_ADDRS):      # 途中で断られたら、この範囲の残りの番地だけを次の回に読む（取りこぼさない）
            part["logs"] += rpc("eth_getLogs", [{"address": addrs[i:i + LOG_ADDRS], "fromBlock": hex(frm), "toBlock": hex(to), "topics": [T_LIQ]}], LOG_TIMEOUT) or []
            part["i"] = i + LOG_ADDRS
    except Exception as e:  # noqa: BLE001
        k = rpc_kind(e)
        fail(res, k, "logs:" + str(e)[:120])
        state["log_rest"] = time.time() + LOG_REST_SEC
        state["log_part"] = part
        if k == "rpc_range":
            state.pop("log_part", None)
            state["chunk"] = max(MIN_CHUNK, state.get("chunk", LOG_CHUNK) // 2)
        return
    state.pop("log_part", None)
    logs = sorted(part["logs"], key=lambda x: int(x["blockNumber"], 16))
    state["fwd"] = to + 1
    known = {v[0]: v for v in state["vaults"]}
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    rep = state.setdefault("replay_cum", {})
    for lg in logs:
        a, blk = lg["address"].lower(), int(lg["blockNumber"], 16)
        d = lg["data"][2:]
        row = {"block": blk, "tx": lg["transactionHash"], "vault": a[:10], "by": "0x" + d[24:32], "debt_raw": int(d[128:192], 16)}
        if a not in known:
            row["result"] = "other_type"       # 配合の持ち分を扱う型。この契約では取れない
        else:
            seen = [e for e in state.get("episodes", []) if e["vault"] == a and e["block"] < blk <= e.get("gone_block", blk) + 1]
            k = "won_race" if seen else "lost_race" if state.get("first_block", head) < blk else "unknown"
            cum[k] += 1
            row["race"] = k
            if k == "lost_race":
                fail(res, "race_lost")
            try:
                op = [o for o in look([known[a]], blk - 1)]
                if not op:
                    row["result"] = "same_block"        # 1 つ前のブロックではまだ取れなかった
                else:
                    base = TIP_WEI + int(rpc("eth_getBlockByNumber", [hex(blk), False]).get("baseFeePerGas") or "0x0", 16)
                    r, why = best_of(state, res, known[a], op[0][2], eth_usd, base, blk - 1)
                    row["result"] = ("positive" if r["net_usd"] > 0 else "negative") if r else why
                    if r:
                        row.update({"net_usd": r["net_usd"], "gas": r["gas"]})
            except Exception as e:  # noqa: BLE001
                row["result"] = rpc_kind(e)
        rep[row["result"]] = rep.get(row["result"], 0) + 1
        state["takes"] = (state.get("takes") or [])[-19:] + [row]


# ---------- 1 回 ----------

def once(state, res, head):
    """1 ブロック分を見る。"""
    t0 = time.time()
    unread = set()
    opens = look(state["vaults"], unread=unread)
    eps = state.setdefault("episodes", [])
    now = {v[0] for v, _, _ in opens} | unread             # 12-27：読めなかっただけの金庫は「終わった」にしない（次に読めたとき、同じ機会の依頼とプラスがもう 1 回出ていた）
    for e in eps:
        if "gone_block" not in e and e["vault"] not in now:
            e["gone_block"] = head
    eth_usd = res.get("eth_usd") or eth_price()
    res["eth_usd"] = eth_usd                   # 12-27：丸めるのは最後の表示だけ（0.1 ドルの POL を 2 桁に丸めた値を、次のブロックと再現のガス代に使っていた）
    big = [(v, c, d) for v, c, d in opens if debt_usd(v, d, eth_usd) >= MIN_DEBT_USD]
    res.update({"head": head, "open_now": len(opens), "big_now": len(big)})
    blocked, positive = [], 0
    gas_price = None
    for v, _, d in big:
        ask_gas = None if gas_price else POOL.submit(rpc, "eth_gasPrice", [])
        tot = total_borrow(v[0])
        room = min(d, tot * 98 // 100)         # 合計を超えて返そうとすると金庫が断る
        if debt_usd(v, room, eth_usd) < MIN_DEBT_USD:
            blocked.append({"vault": v[0], "debt_raw": str(d), "total_borrow_raw": str(tot)})
            continue
        gas_price = gas_price or int(ask_gas.result(), 16)
        res["opportunities"] += 1
        row, p = best_of(state, res, v, room, eth_usd, gas_price)
        if row is None:
            fail(res, p)
            continue
        res["candidate"] = row
        if row["net_usd"] < MIN_NET_USD:
            fail(res, "sim_negative" if row["net_usd"] <= 0 else "dust_skipped")
            continue
        positive += 1
        floor = max(row["profit_raw"] // 2, int(1.5 * row["gas_usd"] / max(row["profit_usd"], 1e-9) * row["profit_raw"]))
        ep = next((e for e in eps if e["vault"] == v[0] and "gone_block" not in e), None)
        # 同じ機会は、利益が 1 割以上増えるか RESEND_BLOCKS たつまで出し直さない（重なるとリバートのガス代になる）
        if ep is None or row["net_usd"] > 1.1 * ep["sent_net"] or head - ep["sent_block"] >= RESEND_BLOCKS:
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Fluid の清算 {v[0][:10]} 純益 {row['net_usd']:.2f} ドル",
                                                  "data": "0x" + take_data(v, p, min(floor, row["profit_raw"])).hex()})
            if ep:
                ep.update({"sent_net": row["net_usd"], "sent_block": head})
        if ep is None:                         # 続いている同じ機会は 1 回だけ数える
            eps.append({"vault": v[0], "block": head, "net_usd": row["net_usd"], "sent_net": row["net_usd"], "sent_block": head})
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + row["net_usd"], 4)
    if not big:
        fail(res, "no_opportunity")
    elif len(blocked) == len(big):
        fail(res, "same_state")
    state["episodes"] = eps[-40:]
    res.update({"blocked": blocked[:5], "sim_positive_now": positive, "decide_sec": round(time.time() - t0, 2)})


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    state.setdefault("first_block", head)
    if state.get("list_form") != LIST_FORM or t0 - state.get("list_t", 0) > LIST_EVERY_SEC:
        state["vaults"], state["n_all"] = list_vaults()
        res["eth_usd"] = eth_price()
        unread = []
        state["pools"] = load_pools(state["vaults"], res["eth_usd"], unread)
        state["list_t"], state["list_form"] = t0 - (LIST_EVERY_SEC - RELIST_SEC if unread else 0), LIST_FORM
    res.update({"vaults": len(state["vaults"]), "vaults_all": state["n_all"], "vaults_smart": sum(map(smart, state["vaults"])), "pools": len(state["pools"]), "looks": 0})
    while True:
        once(state, res, head)
        res["looks"] += 1
        if res.get("intents"):
            break                              # 依頼が出たら、すぐ送る係に渡す
        new = head
        while time.time() - t0 < WATCH_SEC and new == head:
            time.sleep(POLL_SEC)
            new = int(rpc("eth_blockNumber", []), 16)
        if new == head:
            break
        head = new
    if not res.get("intents"):
        study(state, res, head, res["eth_usd"])
    res.update({"eth_usd": round(res["eth_usd"], 6), "race_cum": state.get("race_cum"), "replay_cum": state.get("replay_cum"), "last_takes": (state.get("takes") or [])[-5:],
                "last_episodes": state.get("episodes", [])[-3:], "sec": round(time.time() - t0, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# FluidLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405260043610610071575f3560e01c80638da5cb5b1161004c5780638da5cb5b146100f8578063d8fbc83314610116578063ea02ee2c14610135578063fa461e3314610162575f80fd5b806331f570721461007c5780633fc8cef31461009d5780637a4e4ecf146100d9575f80fd5b3661007857005b5f80fd5b348015610087575f80fd5b5061009b610096366004611498565b610181565b005b3480156100a8575f80fd5b506002546100bc906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b3480156100e4575f80fd5b5061009b6100f33660046114fb565b610273565b348015610103575f80fd5b505f546100bc906001600160a01b031681565b348015610121575f80fd5b506001546100bc906001600160a01b031681565b348015610140575f80fd5b5061015461014f366004611523565b6102b8565b6040519081526020016100d0565b34801561016d575f80fd5b5061009b61017c36600461155c565b610813565b6001546001600160a01b03163314158061019e5750600354600114155b156101bc57604051630d84beff60e31b815260040160405180910390fd5b5f6101c982840184611748565b90505f8160e001515f146101e6576101e1828661088c565b6101f0565b6101f08286610ad0565b905061020e8261016001516102088460400151610d34565b83610d70565b505f61021d8360600151610dd6565b90508581101561024f5760405163ba0e3cc360e01b815260048101829052602481018790526044015b60405180910390fd5b606083015160015461026b91906001600160a01b031688610e3e565b505050505050565b5f546001600160a01b0316331461029d576040516330cd747160e01b815260040160405180910390fd5b5f546102b49083906001600160a01b031683611018565b5050565b5f80546001600160a01b031633146102e3576040516330cd747160e01b815260040160405180910390fd5b6003541561030457604051633ef3337560e01b815260040160405180910390fd5b5f61031d610318604086016020870161186a565b610d34565b90505f610333610318606087016040880161186a565b9050806001600160a01b0316826001600160a01b0316036103675760405163c4c321d160e01b815260040160405180910390fd5b8460e001355f0361039e5761039961038361014087018761188a565b6103936080890160608a0161186a565b856110dd565b6104e4565b6103ae608086016060870161186a565b6001600160a01b0316826001600160a01b03161415806103f057506001600160a01b0382166103e56101208701610100880161186a565b6001600160a01b0316145b8061041d57506001600160a01b0381166104126101208701610100880161186a565b6001600160a01b0316145b80610438575061043161014086018661188a565b9050600114155b8061047a575061044c61014086018661188a565b5f81811061045c5761045c6118cf565b905060a00201602001602081019061047491906118e3565b60ff1615155b8061048e5750846080013585610120013510155b156104ac5760405163c4c321d160e01b815260040160405180910390fd5b6104e46104bd61014087018761188a565b6104cd6080890160608a0161186a565b6104df6101208a016101008b0161186a565b6110dd565b6105066104f561016087018761188a565b836104df60808a0160608b0161186a565b60016003555f61052461051f608088016060890161186a565b610dd6565b90505f61053084610dd6565b90505f61053c84610dd6565b90505f60e0890135156105635761055e61051f6101208b016101008c0161186a565b610565565b5f5b6001549091506001600160a01b031663e0232b4261058960808c0160608d0161186a565b8b608001358c60405160200161059f91906119dd565b6040516020818303038152906040526040518463ffffffff1660e01b81526004016105cc93929190611b37565b5f604051808303815f87803b1580156105e3575f80fd5b505af11580156105f5573d5f803e3d5ffd5b505050505f6106108a606001602081019061051f919061186a565b905084811161061f575f610629565b6106298582611b7f565b975088881080610637575087155b1561065f5760405163c7cdcdad60e01b815260048101899052602481018a9052604401610246565b61066f60808b0160608c0161186a565b6001600160a01b0316876001600160a01b03161415801561069757508361069588610dd6565b115b156106db5786846106a789610dd6565b6106b19190611b7f565b604051634f6f40a360e01b81526001600160a01b0390921660048301526024820152604401610246565b6106eb60808b0160608c0161186a565b6001600160a01b0316866001600160a01b03161415801561071357508261071187610dd6565b115b156107235785836106a788610dd6565b60e08a01351580159061074957508161074761051f6101208d016101008e0161186a565b115b15610776576107606101208b016101008c0161186a565b826106a761051f6101208e016101008f0161186a565b5f60035561079e61078d60808c0160608d0161186a565b5f546001600160a01b031683611018565b6107ab60208b018b61186a565b6001600160a01b03167f36636ee55a9e76f93536d68c7939ad1dc5a84829326cb0218d13631041f511a86107e560808d0160608e0161186a565b604080516001600160a01b039092168252602082018c90520160405180910390a25050505050505092915050565b6004546001600160a01b03163314158061083657506004546001600160a01b0316155b806108445750600354600114155b1561086257604051630d84beff60e31b815260040160405180910390fd5b600554610886906001600160a01b0316335f87136108805785611018565b86611018565b50505050565b5f808361014001515f815181106108a5576108a56118cf565b602002602001015190505f6108bd8560400151610d34565b90505f6108c982610dd6565b90505f6108da876101000151610dd6565b90505f6108f18589606001518a6101200151611170565b602089015189516101208b01519293506109149261090f908b611b7f565b610e3e565b610927886101000151895f015183610e3e565b875160e089015160a08a015160c08b015160405163f4e7bfd160e01b815260048101939093526c0c9f2c9cd04674edea400000006024840181905260448401526064830191909152306084830152151560a48201526001600160a01b039091169063f4e7bfd19060c4016080604051808303815f875af11580156109ad573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109d19190611b9e565b505050602089015189516109e692505f610e3e565b6109f9886101000151895f01515f610e3e565b5f82610a098a6101000151610dd6565b610a139190611b7f565b90508015610a425760608901516001600160a01b03166080870152610100890151610a4090879083611170565b505b4715610aad5760025f9054906101000a90046001600160a01b03166001600160a01b031663d0e30db0476040518263ffffffff1660e01b81526004015f604051808303818588803b158015610a95575f80fd5b505af1158015610aa7573d5f803e3d5ffd5b50505050505b83610ab786610dd6565b610ac19190611b7f565b96505050505050505b92915050565b5f80610ae6846101400151856060015185610d70565b90505f73eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee6001600160a01b031685602001516001600160a01b031603610b7b57600254604051632e1a7d4d60e01b8152600481018490526001600160a01b0390911690632e1a7d4d906024015f604051808303815f87803b158015610b5d575f80fd5b505af1158015610b6f573d5f803e3d5ffd5b50505050819050610b8d565b610b8d8560200151865f015184610e3e565b845160a086015160c0870151604051634219f51160e11b8152600481018690526024810192909252306044830152151560648201526001600160a01b0390911690638433ea22908390608401604080518083038185885af1158015610bf4573d5f803e3d5ffd5b50505050506040513d601f19601f82011682018060405250810190610c199190611bd1565b60208701519094506001600160a01b031673eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee149050610cc157610c588560200151865f01515f610e3e565b5f610c668660200151610dd6565b905085606001516001600160a01b031686602001516001600160a01b031614158015610c9157505f81115b8015610ca95750610ca5620f424084611bf3565b8111155b15610cbf57610cbf866020015161dead83611018565b505b4715610d2c5760025f9054906101000a90046001600160a01b03166001600160a01b031663d0e30db0476040518263ffffffff1660e01b81526004015f604051808303818588803b158015610d14575f80fd5b505af1158015610d26573d5f803e3d5ffd5b50505050505b505092915050565b5f6001600160a01b03821673eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee14610d5f5781610aca565b50506002546001600160a01b031690565b5f805b8451811015610dcd57610da0858281518110610d9157610d916118cf565b60200260200101518585611170565b9250848181518110610db457610db46118cf565b6020908102919091010151608001519350600101610d73565b50909392505050565b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610e1a573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610aca9190611c12565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610e9791611c29565b5f604051808303815f865af19150503d805f8114610ed0576040519150601f19603f3d011682016040523d82523d5f602084013e610ed5565b606091505b5091509150811580610f035750805115801590610f03575080806020019051810190610f019190611c44565b155b15610f2157604051631fa04fcd60e11b815260040160405180910390fd5b825f03610f2f575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610f869190611c29565b5f604051808303815f865af19150503d805f8114610fbf576040519150601f19603f3d011682016040523d82523d5f602084013e610fc4565b606091505b509092509050811580610ff35750805115801590610ff3575080806020019051810190610ff19190611c44565b155b1561101157604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f928392908716916110739190611c29565b5f604051808303815f865af19150503d805f81146110ac576040519150601f19603f3d011682016040523d82523d5f602084013e6110b1565b606091505b5091509150811580610ff35750805115801590610ff3575080806020019051810190610ff19190611c44565b60038311806111525750821561113b576001600160a01b0381168484611104600182611b7f565b818110611113576111136118cf565b905060a00201608001602081019061112b919061186a565b6001600160a01b03161415611152565b806001600160a01b0316826001600160a01b031614155b156108865760405163c4c321d160e01b815260040160405180910390fd5b5f8115806111935750826001600160a01b031684608001516001600160a01b0316145b156111b15760405163c4c321d160e01b815260040160405180910390fd5b5f6111bf8560800151610dd6565b9050846020015160ff165f036112e75760808501518551600480546001600160a01b03199081166001600160a01b039384169081179092556005805489851692168217905591909216119063128acb08308387816112315773fffd8963efd1fc6a506488495d951d5263988d25611238565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af115801561129f573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906112c39190611bd1565b5050600480546001600160a01b031990811690915560058054909116905550611432565b846020015160ff166001036113ae5761130484865f015185610e3e565b845160408087015160608801519151630f7c084960e21b815260ff918216600f90810b600483015291909216900b6024820152604481018590525f60648201526001600160a01b0390911690633df02124906084015b6020604051808303815f875af1158015611376573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061139a9190611c12565b506113a984865f01515f610e3e565b611432565b846020015160ff16600203611419576113cb84865f015185610e3e565b845160408087015190516313346fd560e11b815260ff9091166001146004820152602481018590525f60448201523060648201526001600160a01b0390911690632668dfaa9060840161135a565b60405163c4c321d160e01b815260040160405180910390fd5b806114408660800151610dd6565b61144a9190611b7f565b95945050505050565b5f8083601f840112611463575f80fd5b50813567ffffffffffffffff81111561147a575f80fd5b602083019150836020828501011115611491575f80fd5b9250929050565b5f805f604084860312156114aa575f80fd5b83359250602084013567ffffffffffffffff8111156114c7575f80fd5b6114d386828701611453565b9497909650939450505050565b80356001600160a01b03811681146114f6575f80fd5b919050565b5f806040838503121561150c575f80fd5b611515836114e0565b946020939093013593505050565b5f8060408385031215611534575f80fd5b823567ffffffffffffffff81111561154a575f80fd5b83016101808186031215611515575f80fd5b5f805f806060858703121561156f575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115611593575f80fd5b61159f87828801611453565b95989497509550505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a0810167ffffffffffffffff811182821017156115e2576115e26115ab565b60405290565b604051610180810167ffffffffffffffff811182821017156115e2576115e26115ab565b604051601f8201601f1916810167ffffffffffffffff81118282101715611635576116356115ab565b604052919050565b801515811461164a575f80fd5b50565b80356114f68161163d565b803560ff811681146114f6575f80fd5b5f82601f830112611677575f80fd5b8135602067ffffffffffffffff821115611693576116936115ab565b6116a1818360051b0161160c565b82815260a092830285018201928282019190878511156116bf575f80fd5b8387015b8581101561173b5781818a0312156116d9575f80fd5b6116e16115bf565b6116ea826114e0565b81526116f7868301611658565b868201526040611708818401611658565b908201526060611719838201611658565b90820152608061172a8382016114e0565b9082015284529284019281016116c3565b5090979650505050505050565b5f60208284031215611758575f80fd5b813567ffffffffffffffff8082111561176f575f80fd5b908301906101808286031215611783575f80fd5b61178b6115e8565b611794836114e0565b81526117a2602084016114e0565b60208201526117b3604084016114e0565b60408201526117c4606084016114e0565b60608201526080830135608082015260a083013560a08201526117e960c0840161164d565b60c082015260e083013560e08201526101006118068185016114e0565b9082015261012083810135908201526101408084013583811115611828575f80fd5b61183488828701611668565b828401525050610160808401358381111561184d575f80fd5b61185988828701611668565b918301919091525095945050505050565b5f6020828403121561187a575f80fd5b611883826114e0565b9392505050565b5f808335601e1984360301811261189f575f80fd5b83018035915067ffffffffffffffff8211156118b9575f80fd5b602001915060a081023603821315611491575f80fd5b634e487b7160e01b5f52603260045260245ffd5b5f602082840312156118f3575f80fd5b61188382611658565b5f808335601e19843603018112611911575f80fd5b830160208101925035905067ffffffffffffffff811115611930575f80fd5b60a081023603821315611491575f80fd5b8183525f60208085019450825f5b858110156119d2576001600160a01b0380611969846114e0565b168852611977848401611658565b60ff908116898601526040908061198f868401611658565b16828b015260609150806119a4838701611658565b16828b015250506080816119b98286016114e0565b16908901525060a096870196919091019060010161194f565b509495945050505050565b602081526119fe602082016119f1846114e0565b6001600160a01b03169052565b5f611a0b602084016114e0565b6001600160a01b038116604084015250611a27604084016114e0565b6001600160a01b038116606084015250611a43606084016114e0565b6001600160a01b038116608084015250608083013560a083015260a083013560c0830152611a7360c0840161164d565b80151560e08401525061010060e084013581840152611a938185016114e0565b9050610120611aac818501836001600160a01b03169052565b6101409150808501358285015250611ac6818501856118fc565b91506101806101608181870152611ae26101a087018585611941565b9350611af0818801886118fc565b878603601f19018489015293509050611b0a848483611941565b979650505050505050565b5f5b83811015611b2f578181015183820152602001611b17565b50505f910152565b60018060a01b0384168152826020820152606060408201525f8251806060840152611b69816080850160208701611b15565b601f01601f191691909101608001949350505050565b81810381811115610aca57634e487b7160e01b5f52601160045260245ffd5b5f805f8060808587031215611bb1575f80fd5b505082516020840151604085015160609095015191969095509092509050565b5f8060408385031215611be2575f80fd5b505080516020909101519092909150565b5f82611c0d57634e487b7160e01b5f52601260045260245ffd5b500490565b5f60208284031215611c22575f80fd5b5051919050565b5f8251611c3a818460208701611b15565b9190910192915050565b5f60208284031215611c54575f80fd5b81516118838161163d56fea2646970667358221220929c452d88d5b622c2d739ca22291cf670f85c61404706c6b9dc43fd6081b28e64736f6c63430008180033"
