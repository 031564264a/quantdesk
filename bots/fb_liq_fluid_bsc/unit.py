"""fb_liq_fluid_bsc：BSC の Fluid（Venus Flux。同じ金庫の工場 0x324c5dc1…）の金庫（T1 型）の清算を、元手なしの 1 取引で取る単位。paper。

作り手：earner（Claude Opus 5.6、2026-12-23）。鍵なし・送信なし。送るのは live/ai_live.py だけ。形は fb_liq_fluid_base を写した。
市場は調査役（scout-pc）が見つけた。12-23 23:17 に読んだ大きさ：T1 型の金庫 22、借金の合計 約 43 万ドル（BTCB・ETH・BNB 担保 → USDT・USDC が大半）。
まねた相手（12-23 に公開 RPC の受領書で確かめた）：0xa8fcef0f8959befccd10060df57e51fad3fb44cc（送り主 0xe15aa18e…）。
  12-05 の値下がりの日の、読めた 1 万ブロック（約 75 分。137,442,041〜137,462,040 の半分）に清算が 17 件あり、12 件をこの相手が取った。
  0x39088191b78d10e1bcbee488e1d1eddedcdc3c0967adc9539036a90a6df0a4b7（ブロック 137443286、BTCB/USDC、178.14 USDC を返し、残り +4.80921 USDC・ガス 0.000071 BNB）
  0x8cb0945eccb01e7ea14ec25412302fbf0c03fcae3ec1f88ab3bd233d5e5a00cf（137443206、BNB/USDC、8.27 USDC を返し、+0.24407 USDC・ガス 0.000043 BNB）
  0xd2238b12f465e890fa73580a9f201a65c0988b31e50ea6eed264bfb545e264e5（137443206、BNB/USDT、15.75 USDT を返し、+0.48792 USDT・ガス 0.000034 BNB）
  ガスの値段は 0.06〜0.1 gwei（17 件中 16 件）で、値段の競りはほとんど無い。
  12-24 に過去の状態で確かめた：3 件とも 1 つ前のブロックで、この契約の試算が黒字（ガスを引いて +5.53・+0.23・+0.47 ドル）。3 ブロック前にはどれもまだ無い（速さ勝負）。
  値下がりの日の 33 件の抜き出しでは、8 ブロック（3.6 秒）前から開いていたのは 6 件。値動きの無い約 16 日間（12-24 まで）は清算の跡が 0。notes/fb/2026-12-24-0205-fluid-bsc-replay.md
fb_liq_fluid_base との違い：売り場は PancakeSwap v3 と Uniswap v3。借りる先は 0x8f73b65b…（Morpho Blue の写し）。通貨は全部 18 桁。
しくみ：vault.liquidate(debt, colPerDebt, to, absorb) は誰でも呼べる。to に 0x…dEaD を渡すと「取れる担保・返す額」を書いた取り消しになるので、
  全部の金庫を 1 回の eth_call で見られる。absorb = true は、金庫がすでに肩代わりした借金の分も含む。
落とし穴：試算で額が出ても、金庫の借金の合計（slot 0 の 146〜209 ビット）が返す額より小さいと、桁あふれで断られる（blocked に残す）。自分で借りて合計を増やすことはしない。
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
NAME = "fb_liq_fluid_bsc"
CHAIN = "bsc"
RELAY = "http://127.0.0.1:8545/paper/bsc"

FACTORY = "0x324c5dc1fc42c7a4d43d92df1eba58a54d13bf2d"
MORPHO = "0x8f73b65b4caaf64fba2af91cc5d4a2a1318e5d8c"      # 手数料なしで貸す所（Morpho Blue の写し）。12-23 の残高：USDT 148 万・USDC 60 万・WBNB 16.8 万
QUOTER = "0x78d78e420da98ad378d7799be8f4af69033eb077"      # Uniswap v3 の QuoterV2（factory() が下の工場と同じことを確かめた）
V3_FACTORY = "0xdb1d10011ad0ff90774d0c6bb92e5c5c8b4461f7"
PCS_QUOTER = "0xb048bbc1ee6b733fffcfb9e9cef7375518e25997"  # PancakeSwap v3 の QuoterV2（同上）
PCS_FACTORY = "0x0bfbcf9fa4f9c56b0f40a671ad40e0805a091865"
PRICE_POOL = "0x172fcd41e0913e95784454622d1c3724f546f849"  # PancakeSwap v3 USDT/WBNB（ドルへの換算だけ。token0 = USDT）
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
DEAD = "0x000000000000000000000000000000000000dead"
NATIVE = "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"
WETH = "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c"        # ラップした native（BSC では WBNB。名前は写し元のまま）
USDT = "0x55d398326f99059ff775485246999027b3197955"
USDC = "0x8ac76a51cc950d9822d68b83fe1ad97b32cd580d"
BTCB = "0x7130d2a12b9bcbfae4f2634d864a1ee1ce3ead9c"
ETH = "0x2170ed0880ac9a755fd29b2688956bd959f933f8"
CASH = {USDT: 18, USDC: 18, WETH: 18}                      # 借りる通貨＝利益の通貨。live/ai_live.py の換金できるお金に入っているものだけ
MIDS = (USDT, WETH, BTCB, USDC)                            # 2 段の道の中継
VENUES = {"pcs": (100, 500, 2500), "uni": (100, 500, 3000)}   # 売り場 → 手数料。どちらもプールの作りは同じで、契約の kind 0 で売れる
EVIDENCE = ("0x39088191b78d10e1bcbee488e1d1eddedcdc3c0967adc9539036a90a6df0a4b7", 137443286)

DRY_ADDR = "0x00000000000000000000000000000000000fb1c6"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"
E18 = 10 ** 18
MIN_NET_USD = 0.05
MIN_DEBT_USD = 5.0                                         # これより小さい残りは試算しない
SHARES = (1.0, 0.5, 0.25, 0.1, 0.03, 0.01)                 # 取れる額のうち返す割合。売り場が浅いと小さい方が儲かる
GAS_FALLBACK, SIM_GAS = 900_000, 12_000_000
LIST_EVERY_SEC = 6 * 3600                                  # 金庫の一覧の読み直し
RESEND_BLOCKS = 67                                         # 約 30 秒（BSC は 1 ブロック 0.45 秒。12-23 に 100 万ブロックの時刻で確かめた）
WATCH_SEC = 18                                             # 1 回の中で、新しいブロックを見続ける秒数
LOG_CHUNK, MIN_CHUNK = 1000, 100                          # 30 秒で約 67 ブロック進む
LOG_RESUME, LOG_STUCK = 200, 3                             # 12-27：遅れた範囲をこの回数続けて断られたら、最新の近くへ跳ぶ（跳んだ数は log.skipped に残す）。「最新の 250 ブロックだけ」の提供元しか無いと、長く止まった後に戻れなかった
MIN_GAS_WEI = 5 * 10 ** 7                                  # 再現のガス価格の下限（BSC の基本料金は 0。相手は 0.06〜0.1 gwei を払っている）
POLL_SEC = 1.0                                             # 次のブロックを見に行く間隔（中継の枠を使いすぎないよう、約 2 ブロックに 1 回）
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
S_QUOTE = sel("quoteExactInput(bytes,uint256)")
RESULT = sel("FluidLiquidateResult(uint256,uint256)")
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


def look(vaults, block="latest", unread=None):
    """全部の金庫で、いま取れる (金庫の行, 担保, 返す額)。読めなかった金庫の番地は unread に足す（取れるものが無いときも理由が返るので、答えが空なら読めていない）。"""
    out = []
    for v, (_, b) in zip(vaults, multi([(v[0], ask(10 ** 30)) for v in vaults], block)):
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
    """BNB のドル。プールの値段は「USDT 1 枚あたりの WBNB」なので逆数にする（どちらも 18 桁）。"""
    raw = rpc("eth_call", [{"to": PRICE_POOL, "data": "0x" + sel("slot0()").hex()}, tag(block)])
    return 1 / (int(raw[2:66], 16) / 2 ** 96) ** 2


# ---------- 大きさと売り道 ----------

def erc(t):
    return WETH if t == NATIVE else t


def factory(venue):
    return V3_FACTORY if venue == "uni" else PCS_FACTORY


def load_pools(vaults):
    """使いそうな組のプールを 1 回で全部聞く → {"売り場-手数料-小さい番地-大きい番地": プール}。"""
    toks = sorted({erc(t) for v in vaults for t in v[1:3]} | set(MIDS))
    keys = [(n, f, a, b) for i, a in enumerate(toks) for b in toks[i + 1:] if {a, b} & set(MIDS) for n, fs in VENUES.items() for f in fs]
    out = {}
    for k in range(0, len(keys), 200):
        part = keys[k:k + 200]
        r = multi([(factory(n), sel("getPool(address,address,uint24)") + pad(a) + pad(b) + f.to_bytes(32, "big")) for n, f, a, b in part])
        for (n, f, a, b), (ok, d) in zip(part, r):
            if ok and int.from_bytes(d[-20:], "big"):
                out[f"{n}-{f}-{a}-{b}"] = "0x" + d[-20:].hex()
    return out


def pool_of(pools, n, f, a, b):
    return pools.get(f"{n}-{f}-{min(a, b)}-{max(a, b)}")


def paths(a, b, pools):
    """a → b の候補（プールがあるものだけ）。[(売り場, 手数料, 次の通貨), …] の並び。1 つの道は 1 つの売り場で通す（見積もりの契約が売り場ごとなので）。"""
    if a == b:
        return [()]
    out = []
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


def quote_best(pools, a, b, amounts, block="latest"):
    """額ごとに、いちばん多く受け取れる道 → [(受け取り, 道) か None]。"""
    if a == b:
        return [(x, ()) for x in amounts]
    ps = paths(a, b, pools)
    if not ps:
        return [None] * len(amounts)

    def ask_all(pairs):
        r = multi([(QUOTER if p[0][0] == "uni" else PCS_QUOTER, S_QUOTE + encode(["bytes", "uint256"], [packed(a, p), x])) for x, p in pairs], block)
        got = {}
        for (x, p), (ok, d) in zip(pairs, r):
            if ok and len(d) >= 32:
                got.setdefault(x, []).append((int.from_bytes(d[:32], "big"), p))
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
        out.append((pool_of(pools, n, f, a, t), 0, 0, 0, t))
        a = t
    return out


def usd(tok, amt, eth_usd):
    return amt / 10 ** CASH[tok] * (eth_usd if tok == WETH else 1.0)


def debt_usd(v, amt, eth_usd):
    """返す額のだいたいのドル。小さい残りを外す目安だけ。分からない通貨は大きめに見て外さない。"""
    x = amt / 10 ** v[4]
    return x * {WETH: eth_usd, BTCB: 100 * eth_usd, ETH: 3 * eth_usd}.get(erc(v[2]), 1.0)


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
    for fl in ([debt] if debt in CASH else [USDT, WETH]):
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
    tip = head - 1
    state.setdefault("fwd", max(0, tip - LOG_RESUME))      # 12-24：900 だと「最新の 250 ブロックだけ」の提供元に当たり、起動のたびに 1 回エラーになった
    if state.get("log_bad", 0) >= LOG_STUCK and tip - state["fwd"] > LOG_RESUME:
        state["log_skipped"] = state.get("log_skipped", 0) + tip - LOG_RESUME - state["fwd"]
        state["fwd"], state["log_bad"] = tip - LOG_RESUME, 0
    res["log"] = {"lag": tip - state["fwd"], "skipped": state.get("log_skipped", 0)}
    frm, to = state["fwd"], min(tip, state["fwd"] + state.get("chunk", LOG_CHUNK) - 1)
    if frm > to:
        return
    try:
        logs = rpc("eth_getLogs", [{"address": [v[0] for v in state["vaults"]], "fromBlock": hex(frm), "toBlock": hex(to), "topics": [T_LIQ]}], 30) or []
    except Exception as e:  # noqa: BLE001
        k = rpc_kind(e)
        fail(res, k, "logs:" + str(e)[:120])
        if k == "rpc_range" and state.get("chunk", LOG_CHUNK) > MIN_CHUNK:
            state["chunk"] = max(MIN_CHUNK, state.get("chunk", LOG_CHUNK) // 2)
        elif isinstance(e, RpcError) and not any(x in str(e).lower() for x in ("rate limit", "too many requests", "no capacity")):      # 接続切れ・混雑は、待てば同じ範囲を読める
            state["log_bad"] = state.get("log_bad", 0) + 1
        return
    state["fwd"], state["log_bad"] = to + 1, 0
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
                    base = max(MIN_GAS_WEI, int(rpc("eth_getBlockByNumber", [hex(blk), False]).get("baseFeePerGas") or "0x0", 16))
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


# FluidLiquidator の実行後バイトコード（contracts/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405260043610610087575f3560e01c80636ef270ae116100575780636ef270ae1461010e5780637a4e4ecf1461013b5780638da5cb5b1461015a578063d8fbc83314610178578063fa461e33146100b3575f80fd5b806313a1a5621461009257806323a69e75146100b357806331f57072146100925780633fc8cef3146100d2575f80fd5b3661008e57005b5f80fd5b34801561009d575f80fd5b506100b16100ac366004611023565b610197565b005b3480156100be575f80fd5b506100b16100cd36600461106b565b6101e2565b3480156100dd575f80fd5b506002546100f1906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b348015610119575f80fd5b5061012d6101283660046110ba565b610241565b604051908152602001610105565b348015610146575f80fd5b506100b161015536600461111c565b6105d2565b348015610165575f80fd5b505f546100f1906001600160a01b031681565b348015610183575f80fd5b506001546100f1906001600160a01b031681565b6001546001600160a01b0316331415806101b45750600354600114155b156101d257604051630d84beff60e31b815260040160405180910390fd5b6101dd838383610617565b505050565b6004546001600160a01b03163314158061020557506004546001600160a01b0316155b806102135750600354600114155b1561023157604051630d84beff60e31b815260040160405180910390fd5b61023b8484610905565b50505050565b5f80546001600160a01b0316331461026c576040516330cd747160e01b815260040160405180910390fd5b6003541561028d57604051633ef3337560e01b815260040160405180910390fd5b5f6102a66102a16040860160208701611136565b610929565b90505f6102bc6102a16060870160408801611136565b9050806001600160a01b0316826001600160a01b0316036102f05760405163c4c321d160e01b815260040160405180910390fd5b61031661030060e0870187611156565b6103106080890160608a01611136565b85610967565b61033d610327610100870187611156565b8361033860808a0160608b01611136565b610967565b60016003555f61035b6103566080880160608901611136565b6109fa565b90505f610367846109fa565b90505f610373846109fa565b6001549091506001600160a01b031663e0232b4261039760808b0160608c01611136565b8a608001358b6040516020016103ad91906112a7565b6040516020818303038152906040526040518463ffffffff1660e01b81526004016103da939291906113c2565b5f604051808303815f87803b1580156103f1575f80fd5b505af1158015610403573d5f803e3d5ffd5b505050505f61041e8960600160208101906103569190611136565b905083811161042d575f610437565b610437848261140a565b965087871080610445575086155b156104725760405163c7cdcdad60e01b815260048101889052602481018990526044015b60405180910390fd5b61048260808a0160608b01611136565b6001600160a01b0316866001600160a01b0316141580156104aa5750826104a8876109fa565b115b156104ee5785836104ba886109fa565b6104c4919061140a565b604051634f6f40a360e01b81526001600160a01b0390921660048301526024820152604401610469565b6104fe60808a0160608b01611136565b6001600160a01b0316856001600160a01b031614158015610526575081610524866109fa565b115b156105365784826104ba876109fa565b5f60035561055e61054d60808b0160608c01611136565b5f546001600160a01b031683610a62565b61056b60208a018a611136565b6001600160a01b03167f36636ee55a9e76f93536d68c7939ad1dc5a84829326cb0218d13631041f511a86105a560808c0160608d01611136565b604080516001600160a01b039092168252602082018b90520160405180910390a250505050505092915050565b5f546001600160a01b031633146105fc576040516330cd747160e01b815260040160405180910390fd5b5f546106139083906001600160a01b031683610a62565b5050565b5f6106248284018461159b565b90505f61063a8260e00151836060015187610b4e565b90505f73eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee6001600160a01b031683602001516001600160a01b0316036106cf57600254604051632e1a7d4d60e01b8152600481018490526001600160a01b0390911690632e1a7d4d906024015f604051808303815f87803b1580156106b1575f80fd5b505af11580156106c3573d5f803e3d5ffd5b505050508190506106e1565b6106e18360200151845f015184610bb4565b825160a084015160c0850151604051634219f51160e11b8152600481018690526024810192909252306044830152151560648201525f916001600160a01b031690638433ea22908490608401604080518083038185885af1158015610748573d5f803e3d5ffd5b50505050506040513d601f19601f8201168201806040525081019061076d9190611694565b91505073eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee6001600160a01b031684602001516001600160a01b03161461081c576107b38460200151855f01515f610bb4565b5f6107c185602001516109fa565b905084606001516001600160a01b031685602001516001600160a01b0316141580156107ec57505f81115b80156108045750610800620f4240856116b6565b8111155b1561081a5761081a856020015161dead83610a62565b505b47156108875760025f9054906101000a90046001600160a01b03166001600160a01b031663d0e30db0476040518263ffffffff1660e01b81526004015f604051808303818588803b15801561086f575f80fd5b505af1158015610881573d5f803e3d5ffd5b50505050505b6108a384610100015161089d8660400151610929565b83610b4e565b505f6108b285606001516109fa565b9050878110156108df5760405163ba0e3cc360e01b81526004810182905260248101899052604401610469565b60608501516001546108fb91906001600160a01b03168a610bb4565b5050505050505050565b600554610613906001600160a01b0316335f85136109235783610a62565b84610a62565b5f6001600160a01b03821673eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee146109545781610961565b6002546001600160a01b03165b92915050565b60038311806109dc575082156109c5576001600160a01b038116848461098e60018261140a565b81811061099d5761099d6116d5565b905060a0020160800160208101906109b59190611136565b6001600160a01b031614156109dc565b806001600160a01b0316826001600160a01b031614155b1561023b5760405163c4c321d160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610a3e573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061096191906116e9565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610abd9190611700565b5f604051808303815f865af19150503d805f8114610af6576040519150601f19603f3d011682016040523d82523d5f602084013e610afb565b606091505b5091509150811580610b295750805115801590610b29575080806020019051810190610b27919061171b565b155b15610b4757604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b5f805b8451811015610bab57610b7e858281518110610b6f57610b6f6116d5565b60200260200101518585610d67565b9250848181518110610b9257610b926116d5565b6020908102919091010151608001519350600101610b51565b50909392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610c0d91611700565b5f604051808303815f865af19150503d805f8114610c46576040519150601f19603f3d011682016040523d82523d5f602084013e610c4b565b606091505b5091509150811580610c795750805115801590610c79575080806020019051810190610c77919061171b565b155b15610c9757604051631fa04fcd60e11b815260040160405180910390fd5b825f03610ca5575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610cfc9190611700565b5f604051808303815f865af19150503d805f8114610d35576040519150601f19603f3d011682016040523d82523d5f602084013e610d3a565b606091505b509092509050811580610b295750805115801590610b29575080806020019051810190610b27919061171b565b5f811580610d8a5750826001600160a01b031684608001516001600160a01b0316145b15610da85760405163c4c321d160e01b815260040160405180910390fd5b5f610db685608001516109fa565b9050846020015160ff165f03610ede5760808501518551600480546001600160a01b03199081166001600160a01b039384169081179092556005805489851692168217905591909216119063128acb0830838781610e285773fffd8963efd1fc6a506488495d951d5263988d25610e2f565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610e96573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610eba9190611694565b5050600480546001600160a01b031990811690915560058054909116905550610fbd565b846020015160ff16600103610fa457610efb84865f015185610bb4565b845160408087015160608801519151630f7c084960e21b815260ff918216600f90810b600483015291909216900b6024820152604481018590525f60648201526001600160a01b0390911690633df02124906084016020604051808303815f875af1158015610f6c573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f9091906116e9565b50610f9f84865f01515f610bb4565b610fbd565b60405163c4c321d160e01b815260040160405180910390fd5b80610fcb86608001516109fa565b610fd5919061140a565b95945050505050565b5f8083601f840112610fee575f80fd5b50813567ffffffffffffffff811115611005575f80fd5b60208301915083602082850101111561101c575f80fd5b9250929050565b5f805f60408486031215611035575f80fd5b83359250602084013567ffffffffffffffff811115611052575f80fd5b61105e86828701610fde565b9497909650939450505050565b5f805f806060858703121561107e575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156110a2575f80fd5b6110ae87828801610fde565b95989497509550505050565b5f80604083850312156110cb575f80fd5b823567ffffffffffffffff8111156110e1575f80fd5b830161012081860312156110f3575f80fd5b946020939093013593505050565b80356001600160a01b0381168114611117575f80fd5b919050565b5f806040838503121561112d575f80fd5b6110f383611101565b5f60208284031215611146575f80fd5b61114f82611101565b9392505050565b5f808335601e1984360301811261116b575f80fd5b83018035915067ffffffffffffffff821115611185575f80fd5b602001915060a08102360382131561101c575f80fd5b80151581146111a8575f80fd5b50565b80356111178161119b565b5f808335601e198436030181126111cb575f80fd5b830160208101925035905067ffffffffffffffff8111156111ea575f80fd5b60a08102360382131561101c575f80fd5b803560ff81168114611117575f80fd5b8183525f60208085019450825f5b8581101561129c576001600160a01b038061123384611101565b1688526112418484016111fb565b60ff90811689860152604090806112598684016111fb565b16828b0152606091508061126e8387016111fb565b16828b01525050608081611283828601611101565b16908901525060a0968701969190910190600101611219565b509495945050505050565b602081526112c8602082016112bb84611101565b6001600160a01b03169052565b5f6112d560208401611101565b6001600160a01b0381166040840152506112f160408401611101565b6001600160a01b03811660608401525061130d60608401611101565b6001600160a01b038116608084015250608083013560a083015260a083013560c083015261133d60c084016111ab565b80151560e08401525061135360e08401846111b6565b610120610100818187015261136d6101408701848661120b565b935061137b818801886111b6565b878603601f1901848901529350905061139584848361120b565b979650505050505050565b5f5b838110156113ba5781810151838201526020016113a2565b50505f910152565b60018060a01b0384168152826020820152606060408201525f82518060608401526113f48160808501602087016113a0565b601f01601f191691909101608001949350505050565b8181038181111561096157634e487b7160e01b5f52601160045260245ffd5b634e487b7160e01b5f52604160045260245ffd5b60405160a0810167ffffffffffffffff8111828210171561146057611460611429565b60405290565b604051610120810167ffffffffffffffff8111828210171561146057611460611429565b604051601f8201601f1916810167ffffffffffffffff811182821017156114b3576114b3611429565b604052919050565b5f82601f8301126114ca575f80fd5b8135602067ffffffffffffffff8211156114e6576114e6611429565b6114f4818360051b0161148a565b82815260a09283028501820192828201919087851115611512575f80fd5b8387015b8581101561158e5781818a03121561152c575f80fd5b61153461143d565b61153d82611101565b815261154a8683016111fb565b86820152604061155b8184016111fb565b90820152606061156c8382016111fb565b90820152608061157d838201611101565b908201528452928401928101611516565b5090979650505050505050565b5f602082840312156115ab575f80fd5b813567ffffffffffffffff808211156115c2575f80fd5b9083019061012082860312156115d6575f80fd5b6115de611466565b6115e783611101565b81526115f560208401611101565b602082015261160660408401611101565b604082015261161760608401611101565b60608201526080830135608082015260a083013560a082015261163c60c084016111ab565b60c082015260e083013582811115611652575f80fd5b61165e878286016114bb565b60e0830152506101008084013583811115611677575f80fd5b611683888287016114bb565b918301919091525095945050505050565b5f80604083850312156116a5575f80fd5b505080516020909101519092909150565b5f826116d057634e487b7160e01b5f52601260045260245ffd5b500490565b634e487b7160e01b5f52603260045260245ffd5b5f602082840312156116f9575f80fd5b5051919050565b5f82516117118184602087016113a0565b9190910192915050565b5f6020828403121561172b575f80fd5b815161114f8161119b56fea264697066735822122039f52d01a596a737940d2f79f04c729a1ccbf745f656d70cc59d7e038ed2f18864736f6c63430008180033"
