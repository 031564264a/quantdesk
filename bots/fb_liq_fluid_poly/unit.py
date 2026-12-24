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
見ていないもの：TYPE() を持つ 9 個の金庫（配合の持ち分）。12-05 の 0xf2c8f544…（31 件以上）はこの型。売り場は Uniswap v3 と Fluid DEX だけ（QuickSwap v3・DODO は契約の呼び戻しの形が違う）。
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
MIDS = (USDC, USDT, WETH, ETH, WBTC)                       # 2 段の道の中継
VENUES = {"uni": (100, 500, 3000)}                         # 売り場 → 手数料（契約の kind 0 で売れる）
DEX_FACTORY = "0x91716c4eda1fb55e84bf8b4c7085f84285c19085" # Fluid DEX の工場。交換所は kind 2、1 段の道だけに使う
ETH_USD = {"v": 0.0}                                       # eth_price() が POL の値段と一緒に読む
EVIDENCE = ("0xf71cfd56a76c5244d82ba32ea51360e6778188e1e5b445419dfd165811eb78b1", 98486275)

DRY_ADDR = "0x00000000000000000000000000000000000fb1c7"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"
E18 = 10 ** 18
MIN_NET_USD = 0.05
MIN_DEBT_USD = 5.0                                         # これより小さい残りは試算しない
SHARES = (1.0, 0.5, 0.25, 0.1, 0.03, 0.01)                 # 取れる額のうち返す割合。売り場が浅いと小さい方が儲かる
GAS_FALLBACK, SIM_GAS = 900_000, 12_000_000
LIST_EVERY_SEC = 6 * 3600                                  # 金庫の一覧の読み直し
RESEND_BLOCKS = 20                                         # 約 30 秒（Polygon は 1 ブロック 約 1.5 秒）
WATCH_SEC = 18                                             # 1 回の中で、新しいブロックを見続ける秒数
LOG_CHUNK, MIN_CHUNK = 1000, 100                          # 30 秒で約 20 ブロック進む
TIP_WEI = 30 * 10 ** 9                                     # 再現のガス価格に足すチップ（Polygon の普通の下限 約 30 gwei）
LOG_LAG, LOG_TIMEOUT = 5, 12                                # ログは最新の 5 ブロック手前まで（遅れているノードが断る）。12-24 13:03：30 秒待ちで 1 回が 48 秒になっていた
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
JOB = f"(address,address,address,address,uint256,uint256,bool,{HOP}[],{HOP}[])"
S_TAKE = sel(f"take({JOB},uint256)")
S_LIQ = sel("liquidate(uint256,uint256,address,bool)")
S_AGG = sel("aggregate3((address,bool,bytes)[])")
S_DEXIN = sel("swapIn(bool,uint256,uint256,address)")
S_QUOTE = sel("quoteExactInput(bytes,uint256)")
RESULT = sel("FluidLiquidateResult(uint256,uint256)")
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
    """T1 型の金庫の一覧 [番地, 担保, 返す通貨, 担保の桁, 返す通貨の桁]。TYPE() を持つものは別の型（配合の持ち分を扱う）なので外す。"""
    n = int(rpc("eth_call", [{"to": FACTORY, "data": "0x" + sel("totalVaults()").hex()}, "latest"]), 16)
    r = multi([(FACTORY, sel("getVaultAddress(uint256)") + i.to_bytes(32, "big")) for i in range(1, n + 1)])
    al = ["0x" + b[-20:].hex() for ok, b in r if ok]
    types = multi([(a, sel("TYPE()")) for a in al])
    t1 = [a for a, (ok, b) in zip(al, types) if not (ok and len(b) >= 32)]
    out = []
    for a, (ok, b) in zip(t1, multi([(a, sel("constantsView()")) for a in t1])):
        if ok and len(b) >= 8 * 32:
            out.append([a, "0x" + b[4 * 32 + 12:5 * 32].hex(), "0x" + b[5 * 32 + 12:6 * 32].hex(), b[7 * 32 - 1], b[8 * 32 - 1]])
    return out, n


def ask(debt, absorb=True):
    return S_LIQ + encode(["uint256", "uint256", "address", "bool"], [debt, 0, DEAD, absorb])


def answer(b):
    """0x…dEaD あての試算の取り消し → (担保, 返す額)。取れるものが無いときは None。"""
    return decode(["uint256", "uint256"], b[4:68]) if b[:4] == RESULT and len(b) >= 68 else None


def look(vaults, block="latest"):
    """全部の金庫で、いま取れる (金庫の行, 担保, 返す額)。"""
    out = []
    for v, (_, b) in zip(vaults, multi([(v[0], ask(10 ** 30)) for v in vaults], block)):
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


def load_pools(vaults):
    """使いそうな組のプールを 1 回で全部聞く → {"売り場-手数料-小さい番地-大きい番地": プール}。"""
    toks = sorted({erc(t) for v in vaults for t in v[1:3]} | set(MIDS))
    keys = [(n, f, a, b) for i, a in enumerate(toks) for b in toks[i + 1:] if {a, b} & set(MIDS) for n, fs in VENUES.items() for f in fs]
    out = {}
    for k in range(0, len(keys), 200):
        part = keys[k:k + 200]
        r = multi([(V3_FACTORY, sel("getPool(address,address,uint24)") + pad(a) + pad(b) + f.to_bytes(32, "big")) for n, f, a, b in part])
        for (n, f, a, b), (ok, d) in zip(part, r):
            if ok and int.from_bytes(d[-20:], "big"):
                out[f"{n}-{f}-{a}-{b}"] = "0x" + d[-20:].hex()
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
    return amt / 10 ** v[4] * {WETH: eth_usd, ETH: ETH_USD["v"], WBTC: 30 * ETH_USD["v"]}.get(erc(v[2]), 1.0)


def plan(state, v, avail, eth_usd, block="latest"):
    """大きさごとの案 → [(見込みの利益ドル, 借りる通貨, 借りる額, 入りの段, 出の段)]。良い順。"""
    debt, col, pools = erc(v[2]), erc(v[1]), state["pools"]
    sizes = [int(avail * s) for s in SHARES]
    r = multi([(v[0], ask(x)) for x in sizes], block)
    got = [answer(b) for _, b in r]
    rows = [(x, g[0]) for x, g in zip(sizes, got) if g and g[1] and g[0]]
    if not rows:
        return []
    out = []
    for fl in ([debt] if debt in CASH else [USDC, USDT, WETH]):
        sell = ROUTE_POOL.submit(quote_best, pools, col, fl, [c for _, c in rows], block)
        # 返す通貨を買う道は、逆向き（返す通貨 → 借りる通貨）の見積もりで選ぶ。手数料の分だけ少なく買うので、足りなくなることはない
        buy = None if fl == debt else ROUTE_POOL.submit(quote_best, pools, debt, fl, [x for x, _ in rows], block)
        out.append((fl, sell, buy))
    plans = []
    for fl, sell, buy in out:
        for k, ((x, _), b) in enumerate(zip(rows, sell.result())):
            if not b:
                continue
            cost, rin = x, []
            if buy:
                q = buy.result()[k]
                if not q:
                    continue
                rev = list(q[1])               # 返す通貨 → 借りる通貨 の道を逆にたどる
                toks = [debt] + [t for _, _, t in rev]
                back_path = [(rev[j][0], rev[j][1], toks[j]) for j in range(len(rev) - 1, -1, -1)]
                cost, rin = q[0] * 9990 // 10000, hops(fl, back_path, pools)
            if cost > 0:
                plans.append((usd(fl, b[0] - cost, eth_usd), fl, cost, rin, hops(col, b[1], pools)))
    return sorted(plans, key=lambda o: -o[0])


def take_data(v, fl, amt, rin, rout, min_profit):
    """本番で送るのと同じ calldata。"""
    return S_TAKE + encode([JOB, "uint256"], [(v[0], v[2], v[1], fl, amt, 0, True, rin, rout), min_profit])


def dry_override():
    """未デプロイの契約を仮の番地に置く（owner・morpho・weth は slot 0〜2）。"""
    w = lambda x: "0x" + (x if isinstance(x, str) else hex(x))[2:].rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {w(0): w(DRY_OWNER), w(1): w(MORPHO), w(2): w(WETH)}}}


def simulate(v, p, eth_usd, gas_price, block="latest"):
    """案 1 つを本番と同じ形で動かす → 記録の行。取り消しは例外のまま。"""
    _, fl, amt, rin, rout = p
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + take_data(v, fl, amt, rin, rout, 0).hex()}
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
    state.setdefault("fwd", max(0, tip - 100))
    frm, to = state["fwd"], min(tip, state["fwd"] + state.get("chunk", LOG_CHUNK) - 1)
    if frm > to:
        return
    try:
        logs = rpc("eth_getLogs", [{"address": [v[0] for v in state["vaults"]], "fromBlock": hex(frm), "toBlock": hex(to), "topics": [T_LIQ]}], LOG_TIMEOUT) or []
    except Exception as e:  # noqa: BLE001
        k = rpc_kind(e)
        fail(res, k, "logs:" + str(e)[:120])
        if k == "rpc_range":
            state["chunk"] = max(MIN_CHUNK, state.get("chunk", LOG_CHUNK) // 2)
        return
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
    opens = look(state["vaults"])
    eps = state.setdefault("episodes", [])
    now = {v[0] for v, _, _ in opens}
    for e in eps:
        if "gone_block" not in e and e["vault"] not in now:
            e["gone_block"] = head
    eth_usd = res.get("eth_usd") or eth_price()
    res["eth_usd"] = round(eth_usd, 2)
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
        _, fl, amt, rin, rout = p
        floor = max(row["profit_raw"] // 2, int(1.5 * row["gas_usd"] / max(row["profit_usd"], 1e-9) * row["profit_raw"]))
        ep = next((e for e in eps if e["vault"] == v[0] and "gone_block" not in e), None)
        # 同じ機会は、利益が 1 割以上増えるか RESEND_BLOCKS たつまで出し直さない（重なるとリバートのガス代になる）
        if ep is None or row["net_usd"] > 1.1 * ep["sent_net"] or head - ep["sent_block"] >= RESEND_BLOCKS:
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Fluid の清算 {v[0][:10]} 純益 {row['net_usd']:.2f} ドル",
                                                  "data": "0x" + take_data(v, fl, amt, rin, rout, min(floor, row["profit_raw"])).hex()})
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
    if "vaults" not in state or t0 - state.get("list_t", 0) > LIST_EVERY_SEC:
        state["vaults"], state["n_all"] = list_vaults()
        state["pools"] = load_pools(state["vaults"])
        state["list_t"] = t0
    res.update({"vaults": len(state["vaults"]), "vaults_all": state["n_all"], "looks": 0})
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
    res.update({"race_cum": state.get("race_cum"), "replay_cum": state.get("replay_cum"), "last_takes": (state.get("takes") or [])[-5:],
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
RUNTIME = "0x608060405260043610610071575f3560e01c80637a4e4ecf1161004c5780637a4e4ecf146101065780638da5cb5b14610125578063d8fbc83314610143578063fa461e3314610162575f80fd5b806331f570721461007c5780633fc8cef31461009d5780636ef270ae146100d9575f80fd5b3661007857005b5f80fd5b348015610087575f80fd5b5061009b610096366004611063565b610181565b005b3480156100a8575f80fd5b506002546100bc906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b3480156100e4575f80fd5b506100f86100f33660046110ab565b6104af565b6040519081526020016100d0565b348015610111575f80fd5b5061009b61012036600461110d565b61083b565b348015610130575f80fd5b505f546100bc906001600160a01b031681565b34801561014e575f80fd5b506001546100bc906001600160a01b031681565b34801561016d575f80fd5b5061009b61017c366004611127565b610880565b6001546001600160a01b03163314158061019e5750600354600114155b156101bc57604051630d84beff60e31b815260040160405180910390fd5b5f6101c982840184611313565b90505f6101df8260e001518360600151876108f9565b90505f73eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee6001600160a01b031683602001516001600160a01b03160361027457600254604051632e1a7d4d60e01b8152600481018490526001600160a01b0390911690632e1a7d4d906024015f604051808303815f87803b158015610256575f80fd5b505af1158015610268573d5f803e3d5ffd5b50505050819050610286565b6102868360200151845f01518461095f565b825160a084015160c0850151604051634219f51160e11b8152600481018690526024810192909252306044830152151560648201525f916001600160a01b031690638433ea22908490608401604080518083038185885af11580156102ed573d5f803e3d5ffd5b50505050506040513d601f19601f82011682018060405250810190610312919061140c565b91505073eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee6001600160a01b031684602001516001600160a01b0316146103c1576103588460200151855f01515f61095f565b5f6103668560200151610b39565b905084606001516001600160a01b031685602001516001600160a01b03161415801561039157505f81115b80156103a957506103a5620f42408561142e565b8111155b156103bf576103bf856020015161dead83610ba7565b505b471561042c5760025f9054906101000a90046001600160a01b03166001600160a01b031663d0e30db0476040518263ffffffff1660e01b81526004015f604051808303818588803b158015610414575f80fd5b505af1158015610426573d5f803e3d5ffd5b50505050505b6104488461010001516104428660400151610c6c565b836108f9565b505f6104578560600151610b39565b9050878110156104895760405163ba0e3cc360e01b815260048101829052602481018990526044015b60405180910390fd5b60608501516001546104a591906001600160a01b03168a61095f565b5050505050505050565b5f80546001600160a01b031633146104da576040516330cd747160e01b815260040160405180910390fd5b600354156104fb57604051633ef3337560e01b815260040160405180910390fd5b5f61051461050f604086016020870161144d565b610c6c565b90505f61052a61050f606087016040880161144d565b9050806001600160a01b0316826001600160a01b03160361055e5760405163c4c321d160e01b815260040160405180910390fd5b61058461056e60e087018761146d565b61057e6080890160608a0161144d565b85610ca8565b6105ab61059561010087018761146d565b836105a660808a0160608b0161144d565b610ca8565b60016003555f6105c96105c4608088016060890161144d565b610b39565b90505f6105d584610b39565b90505f6105e184610b39565b6001549091506001600160a01b031663e0232b4261060560808b0160608c0161144d565b8a608001358b60405160200161061b9190611593565b6040516020818303038152906040526040518463ffffffff1660e01b8152600401610648939291906116ae565b5f604051808303815f87803b15801561065f575f80fd5b505af1158015610671573d5f803e3d5ffd5b505050505f61068c8960600160208101906105c4919061144d565b905083811161069b575f6106a5565b6106a584826116f6565b9650878710806106b3575086155b156106db5760405163c7cdcdad60e01b81526004810188905260248101899052604401610480565b6106eb60808a0160608b0161144d565b6001600160a01b0316866001600160a01b03161415801561071357508261071187610b39565b115b1561075757858361072388610b39565b61072d91906116f6565b604051634f6f40a360e01b81526001600160a01b0390921660048301526024820152604401610480565b61076760808a0160608b0161144d565b6001600160a01b0316856001600160a01b03161415801561078f57508161078d86610b39565b115b1561079f57848261072387610b39565b5f6003556107c76107b660808b0160608c0161144d565b5f546001600160a01b031683610ba7565b6107d460208a018a61144d565b6001600160a01b03167f36636ee55a9e76f93536d68c7939ad1dc5a84829326cb0218d13631041f511a861080e60808c0160608d0161144d565b604080516001600160a01b039092168252602082018b90520160405180910390a250505050505092915050565b5f546001600160a01b03163314610865576040516330cd747160e01b815260040160405180910390fd5b5f5461087c9083906001600160a01b031683610ba7565b5050565b6004546001600160a01b0316331415806108a357506004546001600160a01b0316155b806108b15750600354600114155b156108cf57604051630d84beff60e31b815260040160405180910390fd5b6005546108f3906001600160a01b0316335f87136108ed5785610ba7565b86610ba7565b50505050565b5f805b84518110156109565761092985828151811061091a5761091a611715565b60200260200101518585610d3b565b925084818151811061093d5761093d611715565b60209081029190910101516080015193506001016108fc565b50909392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b17905292518392918716916109b891611729565b5f604051808303815f865af19150503d805f81146109f1576040519150601f19603f3d011682016040523d82523d5f602084013e6109f6565b606091505b5091509150811580610a245750805115801590610a24575080806020019051810190610a229190611744565b155b15610a4257604051631fa04fcd60e11b815260040160405180910390fd5b825f03610a50575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610aa79190611729565b5f604051808303815f865af19150503d805f8114610ae0576040519150601f19603f3d011682016040523d82523d5f602084013e610ae5565b606091505b509092509050811580610b145750805115801590610b14575080806020019051810190610b129190611744565b155b15610b3257604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610b7d573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ba1919061175f565b92915050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610c029190611729565b5f604051808303815f865af19150503d805f8114610c3b576040519150601f19603f3d011682016040523d82523d5f602084013e610c40565b606091505b5091509150811580610b145750805115801590610b14575080806020019051810190610b129190611744565b5f6001600160a01b03821673eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee14610c975781610ba1565b50506002546001600160a01b031690565b6003831180610d1d57508215610d06576001600160a01b0381168484610ccf6001826116f6565b818110610cde57610cde611715565b905060a002016080016020810190610cf6919061144d565b6001600160a01b03161415610d1d565b806001600160a01b0316826001600160a01b031614155b156108f35760405163c4c321d160e01b815260040160405180910390fd5b5f811580610d5e5750826001600160a01b031684608001516001600160a01b0316145b15610d7c5760405163c4c321d160e01b815260040160405180910390fd5b5f610d8a8560800151610b39565b9050846020015160ff165f03610eb25760808501518551600480546001600160a01b03199081166001600160a01b039384169081179092556005805489851692168217905591909216119063128acb0830838781610dfc5773fffd8963efd1fc6a506488495d951d5263988d25610e03565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610e6a573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e8e919061140c565b5050600480546001600160a01b031990811690915560058054909116905550610ffd565b846020015160ff16600103610f7957610ecf84865f01518561095f565b845160408087015160608801519151630f7c084960e21b815260ff918216600f90810b600483015291909216900b6024820152604481018590525f60648201526001600160a01b0390911690633df02124906084015b6020604051808303815f875af1158015610f41573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f65919061175f565b50610f7484865f01515f61095f565b610ffd565b846020015160ff16600203610fe457610f9684865f01518561095f565b845160408087015190516313346fd560e11b815260ff9091166001146004820152602481018590525f60448201523060648201526001600160a01b0390911690632668dfaa90608401610f25565b60405163c4c321d160e01b815260040160405180910390fd5b8061100b8660800151610b39565b61101591906116f6565b95945050505050565b5f8083601f84011261102e575f80fd5b50813567ffffffffffffffff811115611045575f80fd5b60208301915083602082850101111561105c575f80fd5b9250929050565b5f805f60408486031215611075575f80fd5b83359250602084013567ffffffffffffffff811115611092575f80fd5b61109e8682870161101e565b9497909650939450505050565b5f80604083850312156110bc575f80fd5b823567ffffffffffffffff8111156110d2575f80fd5b830161012081860312156110e4575f80fd5b946020939093013593505050565b80356001600160a01b0381168114611108575f80fd5b919050565b5f806040838503121561111e575f80fd5b6110e4836110f2565b5f805f806060858703121561113a575f80fd5b8435935060208501359250604085013567ffffffffffffffff81111561115e575f80fd5b61116a8782880161101e565b95989497509550505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a0810167ffffffffffffffff811182821017156111ad576111ad611176565b60405290565b604051610120810167ffffffffffffffff811182821017156111ad576111ad611176565b604051601f8201601f1916810167ffffffffffffffff8111828210171561120057611200611176565b604052919050565b8015158114611215575f80fd5b50565b803561110881611208565b803560ff81168114611108575f80fd5b5f82601f830112611242575f80fd5b8135602067ffffffffffffffff82111561125e5761125e611176565b61126c818360051b016111d7565b82815260a0928302850182019282820191908785111561128a575f80fd5b8387015b858110156113065781818a0312156112a4575f80fd5b6112ac61118a565b6112b5826110f2565b81526112c2868301611223565b8682015260406112d3818401611223565b9082015260606112e4838201611223565b9082015260806112f58382016110f2565b90820152845292840192810161128e565b5090979650505050505050565b5f60208284031215611323575f80fd5b813567ffffffffffffffff8082111561133a575f80fd5b90830190610120828603121561134e575f80fd5b6113566111b3565b61135f836110f2565b815261136d602084016110f2565b602082015261137e604084016110f2565b604082015261138f606084016110f2565b60608201526080830135608082015260a083013560a08201526113b460c08401611218565b60c082015260e0830135828111156113ca575f80fd5b6113d687828601611233565b60e08301525061010080840135838111156113ef575f80fd5b6113fb88828701611233565b918301919091525095945050505050565b5f806040838503121561141d575f80fd5b505080516020909101519092909150565b5f8261144857634e487b7160e01b5f52601260045260245ffd5b500490565b5f6020828403121561145d575f80fd5b611466826110f2565b9392505050565b5f808335601e19843603018112611482575f80fd5b83018035915067ffffffffffffffff82111561149c575f80fd5b602001915060a08102360382131561105c575f80fd5b5f808335601e198436030181126114c7575f80fd5b830160208101925035905067ffffffffffffffff8111156114e6575f80fd5b60a08102360382131561105c575f80fd5b8183525f60208085019450825f5b85811015611588576001600160a01b038061151f846110f2565b16885261152d848401611223565b60ff9081168986015260409080611545868401611223565b16828b0152606091508061155a838701611223565b16828b0152505060808161156f8286016110f2565b16908901525060a0968701969190910190600101611505565b509495945050505050565b602081526115b4602082016115a7846110f2565b6001600160a01b03169052565b5f6115c1602084016110f2565b6001600160a01b0381166040840152506115dd604084016110f2565b6001600160a01b0381166060840152506115f9606084016110f2565b6001600160a01b038116608084015250608083013560a083015260a083013560c083015261162960c08401611218565b80151560e08401525061163f60e08401846114b2565b6101206101008181870152611659610140870184866114f7565b9350611667818801886114b2565b878603601f190184890152935090506116818484836114f7565b979650505050505050565b5f5b838110156116a657818101518382015260200161168e565b50505f910152565b60018060a01b0384168152826020820152606060408201525f82518060608401526116e081608085016020870161168c565b601f01601f191691909101608001949350505050565b81810381811115610ba157634e487b7160e01b5f52601160045260245ffd5b634e487b7160e01b5f52603260045260245ffd5b5f825161173a81846020870161168c565b9190910192915050565b5f60208284031215611754575f80fd5b815161146681611208565b5f6020828403121561176f575f80fd5b505191905056fea264697066735822122026836ebb4d2f35fe2a35a5db5065827d8022d8f0079d5c3beffa6e7ce3a1651f64736f6c63430008180033"
