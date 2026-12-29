"""fb_liq_fluid_arb：Fluid（Instadapp）の金庫（T1 型）の清算を、元手なしの 1 取引で取る単位（Arbitrum）。paper。

作り手：earner（Claude Opus 5.6、2026-12-23）。鍵なし・送信なし。送るのは live/ai_live.py だけ。
まねた相手（12-23 に公開ノードのログで確かめた。受領書は読んでいないので、相手の手取りは未確認）：
  12-05 の Arbitrum の 12 時間に、清算（LogLiquidate）が 441 件以上・取り手 6 者以上。T1 型は 349 件、返した額は合計 約 96.5 万ドル。
  契約 0xaddd8ece…：0x14e6dee1a379be6ee5a51c647f9a7b061a1f37bb69cf12caf76bfba40a84a62c（ブロック 530248392、ETH/USDC の金庫 0xeabbfca7…、35,332 USDC）
  契約 0x4a4e0d76…：0xdcdc8bbed77348642ff8ab2343e2115e10daf61d1eda81a26995cb6891664b23（530248706、同じ金庫、26,693 USDC）
しくみ：vault.liquidate(debt, colPerDebt, to, absorb) は誰でも呼べる。to に 0x…dEaD を渡すと「取れる担保・返す額」を書いた取り消しになるので、
  全部の金庫を 1 回の eth_call で見られる。absorb = true は、金庫がすでに肩代わりした借金の分も含む。
落とし穴（12-23 に Ethereum の 2 つの金庫で確かめた）：試算で額が出ても取れないことがある。金庫の借金の合計（slot 0 の 146〜209 ビット）が
  返す額より小さいと、引き算の桁あふれで断られる。誰かが新しく借りて合計が増えれば取れるので blocked に残す。自分で借りて合計を増やすことはしない。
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
NAME = "fb_liq_fluid_arb"
CHAIN = "arbitrum"
RELAY = "http://127.0.0.1:8545/paper/arbitrum"

FACTORY = "0x324c5dc1fc42c7a4d43d92df1eba58a54d13bf2d"
MORPHO = "0x6c247b1f6182318877311737bac0844baa518f5e"
QUOTER = "0x61ffe014ba17989e743c5f6cb21bf9697530b21e"      # Uniswap v3 の QuoterV2
V3_FACTORY = "0x1f98431c8ad98523631ae4a59f267346ea31f984"
PRICE_POOL = "0xc6962004f452be9203591991d15f6b388e09e8d0"  # Uniswap v3 USDC/WETH 0.05%（ドルへの換算だけ）
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
DEAD = "0x000000000000000000000000000000000000dead"
NATIVE = "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"
WETH = "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"
USDC = "0xaf88d065e77c8cc2239327c5edb3a432268e5831"
USDT = "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9"
WBTC = "0x2f2a2543b76a4166549f7aab2e75bef0aefc5b0f"
CASH = {USDC: 6, USDT: 6, WETH: 18}                        # 借りる通貨＝利益の通貨。live/ai_live.py の換金できるお金に入っているものだけ
CURVE = {}                                                 # (渡す, 受け取る) → (Curve のプール, i, j)。使う通貨が出たら足す
EVIDENCE = ("0x14e6dee1a379be6ee5a51c647f9a7b061a1f37bb69cf12caf76bfba40a84a62c", 530248392)

DRY_ADDR = "0x00000000000000000000000000000000000fb1c4"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"
E18 = 10 ** 18
MIN_NET_USD = 0.05
MIN_POOL_USD = 1000.0                                     # これより中身の少ないプールは売り場にしない
MIN_DEBT_USD = 5.0                                         # これより小さい残りは試算しない
SHARES = (1.0, 0.5, 0.25, 0.1, 0.03, 0.01)                 # 取れる額のうち返す割合。売り場が浅いと小さい方が儲かる
GAS_FALLBACK, SIM_GAS = 900_000, 12_000_000
MIDS, FEES = (WETH, WBTC, USDC, USDT), (100, 500, 3000)    # 2 段の道の中継・手数料
THIN = {"v": frozenset()}                                  # 使わないプール（無い・薄い）。_step が state から入れる
LIST_EVERY_SEC = 6 * 3600                                  # 金庫の一覧の読み直し
WATCH_SEC = 18                                             # 1 回の中で、新しいブロックを見続ける秒数
LOG_CHUNK, MIN_CHUNK = 5000, 100                          # 1 ブロック 0.25 秒。30 秒で約 120 ブロック進む
SESSION = requests.Session()
GAS_POOL = ThreadPoolExecutor(max_workers=3)
POOL = ThreadPoolExecutor(max_workers=8)                    # 互いに待たなくてよい読み取りを同時に聞く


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


def multi_split(calls, block="latest"):
    """multi と同じ。中継の先のガスの上限を超えたら、半分ずつに分けて聞き直す（薄いプールの見積もり 1 つで、まとめ読みの全部が落ちる）。"""
    try:
        return multi(calls, block)
    except RpcError as e:
        if "out of gas" not in str(e).lower():
            raise
        if len(calls) == 1:
            return [(False, b"")]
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
    raw = rpc("eth_call", [{"to": PRICE_POOL, "data": "0x" + sel("slot0()").hex()}, tag(block)])
    return (int(raw[2:66], 16) / 2 ** 96) ** 2 * 1e12


# ---------- 大きさと売り道 ----------

def erc(t):
    return WETH if t == NATIVE else t


def paths(a, b):
    """a → b の候補。[(手数料, 次の通貨), …] の並び。"""
    if a == b:
        return [()]
    use = lambda x, y, f: pool_key(x, y, f) not in THIN["v"]  # noqa: E731
    one = [((f, b),) for f in FEES if use(a, b, f)]
    return one + [((f, m), (g, b)) for m in MIDS if m not in (a, b) for f in FEES if use(a, m, f) for g in FEES if use(m, b, g)]


def pool_key(a, b, f):
    return f"{min(a, b)}-{max(a, b)}-{f}"


def thin_pools(vaults, eth_usd):
    """使いそうな組のうち、プールが無いか、値段の分かる側の中身が MIN_POOL_USD に届かないもの。
    薄いプールに大きい額の見積もりを聞くと out of gas になり、同じまとめ読みの良い道まで全部落ちる（12-24：5 万ドル分で読めた 7 組中 3 組）。"""
    toks = sorted({erc(t) for v in vaults for t in v[1:3]} | set(MIDS))
    keys = [(a, b, f) for i, a in enumerate(toks) for b in toks[i + 1:] if {a, b} & set(MIDS) for f in FEES]
    unit = {USDC: 1e-6, USDT: 1e-6, WETH: eth_usd / E18, WBTC: 30 * eth_usd / 1e8}

    def many(calls):
        return [x for i in range(0, len(calls), 200) for x in multi(calls[i:i + 200])]
    pools = ["0x" + d[-20:].hex() if ok and len(d) >= 32 else "0x" + "00" * 20
             for ok, d in many([(V3_FACTORY, sel("getPool(address,address,uint24)") + pad(a) + pad(b) + f.to_bytes(32, "big")) for a, b, f in keys])]
    asks = [(k, t, p) for k, p in zip(keys, pools) if int(p, 16) for t in k[:2] if t in unit]
    ok_keys = {k for k, p in zip(keys, pools) if int(p, 16)}
    for (k, t, _), (ok, d) in zip(asks, many([(t, sel("balanceOf(address)") + pad(p)) for _, t, p in asks]) if asks else []):
        if not ok or int.from_bytes(d[:32], "big") * unit[t] < MIN_POOL_USD:
            ok_keys.discard(k)
    return sorted(pool_key(*k) for k in keys if k not in ok_keys)


def packed(a, path):
    out = bytes.fromhex(a[2:])
    for f, t in path:
        out += f.to_bytes(3, "big") + bytes.fromhex(t[2:])
    return out


def quote_best(a, b, amounts, block="latest"):
    """額ごとに、いちばん多く受け取れる道 → [(受け取り, 道) か None]。"""
    if a == b:
        return [(x, ()) for x in amounts]
    ps = paths(a, b)
    if not ps:
        return [None] * len(amounts)

    def one(x):                    # 1 回の eth_call が重くなりすぎないよう、額ごとに分けて同時に聞く
        r = multi_split([(QUOTER, S_QUOTE + encode(["bytes", "uint256"], [packed(a, p), x])) for p in ps], block)
        got = [(int.from_bytes(d[:32], "big"), p) for (ok, d), p in zip(r, ps) if ok and len(d) >= 32]
        return max(got) if got and max(got)[0] else None
    return list(POOL.map(one, amounts))


def quote_buy(fl, debt, wants, block="latest"):
    """返す通貨を wants ずつ買う案 → [(渡す額, 届く額, 道) か None]。渡す額は逆向きの見積もりで決め、道と届く額は買う向きの見積もりで出す
    （12-27：逆向きだけで選ぶと、買いたい通貨がほとんど無いプールに当たり、上位 3 案が全部取り消しになりうる。fb_liq_fluid_eth の 12-25 の直しと同じ）。"""
    back = quote_best(debt, fl, wants, block)
    costs = [q[0] if q else 0 for q in back]
    if not any(costs):
        return [None] * len(wants)
    out = []
    for x, c, q in zip(wants, costs, quote_best(fl, debt, [c or 1 for c in costs], block)):
        if not c or not q or not q[0]:
            out.append(None)
            continue
        part = min(1.0, x / q[0]) * 0.999      # 要る額より少しだけ少なく買う。余らせない
        out.append((int(c * part), int(q[0] * part), q[1]))
    return out


def hops(a, path, state):
    """売り道を契約の形に。プールの番地は 1 度だけ聞いて覚える。"""
    known = state.setdefault("pools", {})
    out = []
    for f, t in path:
        k = f"{a}-{t}-{f}"
        if k not in known:
            data = sel("getPool(address,address,uint24)") + pad(a) + pad(t) + f.to_bytes(32, "big")
            known[k] = "0x" + rpc("eth_call", [{"to": V3_FACTORY, "data": "0x" + data.hex()}, "latest"])[-40:]
        out.append((known[k], 0, 0, 0, t))
        a = t
    return out


def usd(tok, amt, eth_usd):
    return amt / 10 ** CASH[tok] * (eth_usd if tok == WETH else 1.0)


def debt_usd(v, amt, eth_usd):
    """返す額のだいたいのドル。小さい残りを外す目安だけ。分からない通貨は大きめに見て外さない。"""
    d = erc(v[2])
    x = amt / 10 ** v[4]
    if v[4] == 8:                              # WBTC・cbBTC など
        return x * eth_usd * 30
    return x * eth_usd if d == WETH or (x < 1 and d not in CASH) else x


def plan(state, v, avail, eth_usd, block="latest"):
    """大きさごとの案 → [(見込みの利益ドル, 借りる通貨, 借りる額, 入りの段, 出の段)]。良い順。"""
    debt, col = erc(v[2]), erc(v[1])
    sizes = [int(avail * s) for s in SHARES]
    r = multi([(v[0], ask(x)) for x in sizes], block)
    got = [answer(b) for _, b in r]
    rows = [(x, g[0]) for x, g in zip(sizes, got) if g and g[1] and g[0]]
    out = []
    flashes = [debt] if debt in CASH else [USDC] if (USDC, debt) in CURVE else [WETH, USDC]
    for fl in flashes:
        if fl == col:
            back = [(c, ()) for _, c in rows]
        else:
            back = quote_best(col, fl, [c for _, c in rows], block)
        buy = None if fl == debt or (fl, debt) in CURVE or not rows else quote_buy(fl, debt, [x for x, _ in rows], block)
        for k, ((x, _), b) in enumerate(zip(rows, back)):
            if not b:
                continue
            share = 1.0
            if fl == debt:
                cost, rin = x, []
            elif (fl, debt) in CURVE:          # 1:1 に近い安定通貨。余らないよう、返す額をぴったりにせず少し少なく買う
                pool, i, j = CURVE[(fl, debt)]
                cost, rin = x * 10 ** CASH[fl] // 10 ** v[4] * 9990 // 10000, [(pool, 1, i, j, debt)]
            else:
                if not buy[k]:
                    continue
                cost, bought, path = buy[k]
                share, rin = min(1.0, bought / x), hops(fl, path, state)      # 買えた分だけ返せて、担保もその割合で届く
            if cost > 0:
                out.append((usd(fl, int(b[0] * share) - cost, eth_usd), fl, cost, rin, hops(col, b[1], state)))
    return sorted(out, key=lambda o: -o[0])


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
    state.setdefault("fwd", max(0, tip - 4000))
    frm, to = state["fwd"], min(tip, state["fwd"] + state.get("chunk", LOG_CHUNK) - 1)
    if frm > to:
        return
    try:
        logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "topics": [T_LIQ]}], 30) or []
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
        if len(d) < 256:                       # 12-27：出来事の名前だけで集めるので、知らない契約の短いログも混ざる（前はここで落ち、この範囲の残りの清算が記録から消えた）
            rep["bad_log"] = rep.get("bad_log", 0) + 1
            continue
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
                    base = int(rpc("eth_getBlockByNumber", [hex(blk), False])["baseFeePerGas"], 16)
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
        floor = max(row["profit_raw"] // 2, int(1.2 * row["gas_usd"] / max(row["profit_usd"], 1e-9) * row["profit_raw"]))
        res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Fluid の清算 {v[0][:10]} 純益 {row['net_usd']:.2f} ドル",
                                              "data": "0x" + take_data(v, fl, amt, rin, rout, min(floor, row["profit_raw"])).hex()})
        if not any(e["vault"] == v[0] and "gone_block" not in e for e in eps):    # 続いている同じ機会は 1 回だけ数える
            eps.append({"vault": v[0], "block": head, "net_usd": row["net_usd"]})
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
        state["list_t"] = t0
        state.pop("thin", None)
    if "thin" not in state:
        res["eth_usd"] = eth_price()
        state["thin"] = thin_pools(state["vaults"], res["eth_usd"])
    THIN["v"] = frozenset(state["thin"])
    res.update({"vaults": len(state["vaults"]), "vaults_all": state["n_all"], "pools_skipped": len(state["thin"]), "looks": 0})
    # 12-25 meta（P237）：runner が「6〜12 秒おきでよい」と決めた単位も、1 回（約 20 秒）の中では毎ブロック見ていて、間隔が空いていなかった。この回の間は、見始めから gap 秒は次を見ない（0 なら前と同じ）
    gap = (globals().get("RUNNER_CTX") or {}).get("gap") or 0
    while True:
        look_t = time.time()
        once(state, res, head)
        res["looks"] += 1
        if res.get("intents"):
            break                              # 依頼が出たら、すぐ送る係に渡す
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
RUNTIME = "0x608060405260043610610071575f3560e01c80637a4e4ecf1161004c5780637a4e4ecf146101065780638da5cb5b14610125578063d8fbc83314610143578063fa461e3314610162575f80fd5b806331f570721461007c5780633fc8cef31461009d5780636ef270ae146100d9575f80fd5b3661007857005b5f80fd5b348015610087575f80fd5b5061009b610096366004610ff7565b610181565b005b3480156100a8575f80fd5b506002546100bc906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b3480156100e4575f80fd5b506100f86100f336600461103f565b6104af565b6040519081526020016100d0565b348015610111575f80fd5b5061009b6101203660046110a1565b61083b565b348015610130575f80fd5b505f546100bc906001600160a01b031681565b34801561014e575f80fd5b506001546100bc906001600160a01b031681565b34801561016d575f80fd5b5061009b61017c3660046110bb565b610880565b6001546001600160a01b03163314158061019e5750600354600114155b156101bc57604051630d84beff60e31b815260040160405180910390fd5b5f6101c9828401846112a7565b90505f6101df8260e001518360600151876108f9565b90505f73eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee6001600160a01b031683602001516001600160a01b03160361027457600254604051632e1a7d4d60e01b8152600481018490526001600160a01b0390911690632e1a7d4d906024015f604051808303815f87803b158015610256575f80fd5b505af1158015610268573d5f803e3d5ffd5b50505050819050610286565b6102868360200151845f01518461095f565b825160a084015160c0850151604051634219f51160e11b8152600481018690526024810192909252306044830152151560648201525f916001600160a01b031690638433ea22908490608401604080518083038185885af11580156102ed573d5f803e3d5ffd5b50505050506040513d601f19601f8201168201806040525081019061031291906113a0565b91505073eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee6001600160a01b031684602001516001600160a01b0316146103c1576103588460200151855f01515f61095f565b5f6103668560200151610b39565b905084606001516001600160a01b031685602001516001600160a01b03161415801561039157505f81115b80156103a957506103a5620f4240856113c2565b8111155b156103bf576103bf856020015161dead83610ba7565b505b471561042c5760025f9054906101000a90046001600160a01b03166001600160a01b031663d0e30db0476040518263ffffffff1660e01b81526004015f604051808303818588803b158015610414575f80fd5b505af1158015610426573d5f803e3d5ffd5b50505050505b6104488461010001516104428660400151610c6c565b836108f9565b505f6104578560600151610b39565b9050878110156104895760405163ba0e3cc360e01b815260048101829052602481018990526044015b60405180910390fd5b60608501516001546104a591906001600160a01b03168a61095f565b5050505050505050565b5f80546001600160a01b031633146104da576040516330cd747160e01b815260040160405180910390fd5b600354156104fb57604051633ef3337560e01b815260040160405180910390fd5b5f61051461050f60408601602087016113e1565b610c6c565b90505f61052a61050f60608701604088016113e1565b9050806001600160a01b0316826001600160a01b03160361055e5760405163c4c321d160e01b815260040160405180910390fd5b61058461056e60e0870187611401565b61057e6080890160608a016113e1565b85610ca8565b6105ab610595610100870187611401565b836105a660808a0160608b016113e1565b610ca8565b60016003555f6105c96105c460808801606089016113e1565b610b39565b90505f6105d584610b39565b90505f6105e184610b39565b6001549091506001600160a01b031663e0232b4261060560808b0160608c016113e1565b8a608001358b60405160200161061b9190611527565b6040516020818303038152906040526040518463ffffffff1660e01b815260040161064893929190611642565b5f604051808303815f87803b15801561065f575f80fd5b505af1158015610671573d5f803e3d5ffd5b505050505f61068c8960600160208101906105c491906113e1565b905083811161069b575f6106a5565b6106a5848261168a565b9650878710806106b3575086155b156106db5760405163c7cdcdad60e01b81526004810188905260248101899052604401610480565b6106eb60808a0160608b016113e1565b6001600160a01b0316866001600160a01b03161415801561071357508261071187610b39565b115b1561075757858361072388610b39565b61072d919061168a565b604051634f6f40a360e01b81526001600160a01b0390921660048301526024820152604401610480565b61076760808a0160608b016113e1565b6001600160a01b0316856001600160a01b03161415801561078f57508161078d86610b39565b115b1561079f57848261072387610b39565b5f6003556107c76107b660808b0160608c016113e1565b5f546001600160a01b031683610ba7565b6107d460208a018a6113e1565b6001600160a01b03167f36636ee55a9e76f93536d68c7939ad1dc5a84829326cb0218d13631041f511a861080e60808c0160608d016113e1565b604080516001600160a01b039092168252602082018b90520160405180910390a250505050505092915050565b5f546001600160a01b03163314610865576040516330cd747160e01b815260040160405180910390fd5b5f5461087c9083906001600160a01b031683610ba7565b5050565b6004546001600160a01b0316331415806108a357506004546001600160a01b0316155b806108b15750600354600114155b156108cf57604051630d84beff60e31b815260040160405180910390fd5b6005546108f3906001600160a01b0316335f87136108ed5785610ba7565b86610ba7565b50505050565b5f805b84518110156109565761092985828151811061091a5761091a6116a9565b60200260200101518585610d3b565b925084818151811061093d5761093d6116a9565b60209081029190910101516080015193506001016108fc565b50909392505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b17905292518392918716916109b8916116bd565b5f604051808303815f865af19150503d805f81146109f1576040519150601f19603f3d011682016040523d82523d5f602084013e6109f6565b606091505b5091509150811580610a245750805115801590610a24575080806020019051810190610a2291906116d8565b155b15610a4257604051631fa04fcd60e11b815260040160405180910390fd5b825f03610a50575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610aa791906116bd565b5f604051808303815f865af19150503d805f8114610ae0576040519150601f19603f3d011682016040523d82523d5f602084013e610ae5565b606091505b509092509050811580610b145750805115801590610b14575080806020019051810190610b1291906116d8565b155b15610b3257604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610b7d573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ba191906116f3565b92915050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f92839290871691610c0291906116bd565b5f604051808303815f865af19150503d805f8114610c3b576040519150601f19603f3d011682016040523d82523d5f602084013e610c40565b606091505b5091509150811580610b145750805115801590610b14575080806020019051810190610b1291906116d8565b5f6001600160a01b03821673eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee14610c975781610ba1565b50506002546001600160a01b031690565b6003831180610d1d57508215610d06576001600160a01b0381168484610ccf60018261168a565b818110610cde57610cde6116a9565b905060a002016080016020810190610cf691906113e1565b6001600160a01b03161415610d1d565b806001600160a01b0316826001600160a01b031614155b156108f35760405163c4c321d160e01b815260040160405180910390fd5b5f811580610d5e5750826001600160a01b031684608001516001600160a01b0316145b15610d7c5760405163c4c321d160e01b815260040160405180910390fd5b5f610d8a8560800151610b39565b9050846020015160ff165f03610eb25760808501518551600480546001600160a01b03199081166001600160a01b039384169081179092556005805489851692168217905591909216119063128acb0830838781610dfc5773fffd8963efd1fc6a506488495d951d5263988d25610e03565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610e6a573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e8e91906113a0565b5050600480546001600160a01b031990811690915560058054909116905550610f91565b846020015160ff16600103610f7857610ecf84865f01518561095f565b845160408087015160608801519151630f7c084960e21b815260ff918216600f90810b600483015291909216900b6024820152604481018590525f60648201526001600160a01b0390911690633df02124906084016020604051808303815f875af1158015610f40573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f6491906116f3565b50610f7384865f01515f61095f565b610f91565b60405163c4c321d160e01b815260040160405180910390fd5b80610f9f8660800151610b39565b610fa9919061168a565b95945050505050565b5f8083601f840112610fc2575f80fd5b50813567ffffffffffffffff811115610fd9575f80fd5b602083019150836020828501011115610ff0575f80fd5b9250929050565b5f805f60408486031215611009575f80fd5b83359250602084013567ffffffffffffffff811115611026575f80fd5b61103286828701610fb2565b9497909650939450505050565b5f8060408385031215611050575f80fd5b823567ffffffffffffffff811115611066575f80fd5b83016101208186031215611078575f80fd5b946020939093013593505050565b80356001600160a01b038116811461109c575f80fd5b919050565b5f80604083850312156110b2575f80fd5b61107883611086565b5f805f80606085870312156110ce575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156110f2575f80fd5b6110fe87828801610fb2565b95989497509550505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a0810167ffffffffffffffff811182821017156111415761114161110a565b60405290565b604051610120810167ffffffffffffffff811182821017156111415761114161110a565b604051601f8201601f1916810167ffffffffffffffff811182821017156111945761119461110a565b604052919050565b80151581146111a9575f80fd5b50565b803561109c8161119c565b803560ff8116811461109c575f80fd5b5f82601f8301126111d6575f80fd5b8135602067ffffffffffffffff8211156111f2576111f261110a565b611200818360051b0161116b565b82815260a0928302850182019282820191908785111561121e575f80fd5b8387015b8581101561129a5781818a031215611238575f80fd5b61124061111e565b61124982611086565b81526112568683016111b7565b8682015260406112678184016111b7565b9082015260606112788382016111b7565b908201526080611289838201611086565b908201528452928401928101611222565b5090979650505050505050565b5f602082840312156112b7575f80fd5b813567ffffffffffffffff808211156112ce575f80fd5b9083019061012082860312156112e2575f80fd5b6112ea611147565b6112f383611086565b815261130160208401611086565b602082015261131260408401611086565b604082015261132360608401611086565b60608201526080830135608082015260a083013560a082015261134860c084016111ac565b60c082015260e08301358281111561135e575f80fd5b61136a878286016111c7565b60e0830152506101008084013583811115611383575f80fd5b61138f888287016111c7565b918301919091525095945050505050565b5f80604083850312156113b1575f80fd5b505080516020909101519092909150565b5f826113dc57634e487b7160e01b5f52601260045260245ffd5b500490565b5f602082840312156113f1575f80fd5b6113fa82611086565b9392505050565b5f808335601e19843603018112611416575f80fd5b83018035915067ffffffffffffffff821115611430575f80fd5b602001915060a081023603821315610ff0575f80fd5b5f808335601e1984360301811261145b575f80fd5b830160208101925035905067ffffffffffffffff81111561147a575f80fd5b60a081023603821315610ff0575f80fd5b8183525f60208085019450825f5b8581101561151c576001600160a01b03806114b384611086565b1688526114c18484016111b7565b60ff90811689860152604090806114d98684016111b7565b16828b015260609150806114ee8387016111b7565b16828b01525050608081611503828601611086565b16908901525060a0968701969190910190600101611499565b509495945050505050565b602081526115486020820161153b84611086565b6001600160a01b03169052565b5f61155560208401611086565b6001600160a01b03811660408401525061157160408401611086565b6001600160a01b03811660608401525061158d60608401611086565b6001600160a01b038116608084015250608083013560a083015260a083013560c08301526115bd60c084016111ac565b80151560e0840152506115d360e0840184611446565b61012061010081818701526115ed6101408701848661148b565b93506115fb81880188611446565b878603601f1901848901529350905061161584848361148b565b979650505050505050565b5f5b8381101561163a578181015183820152602001611622565b50505f910152565b60018060a01b0384168152826020820152606060408201525f8251806060840152611674816080850160208701611620565b601f01601f191691909101608001949350505050565b81810381811115610ba157634e487b7160e01b5f52601160045260245ffd5b634e487b7160e01b5f52603260045260245ffd5b5f82516116ce818460208701611620565b9190910192915050565b5f602082840312156116e8575f80fd5b81516113fa8161119c565b5f60208284031215611703575f80fd5b505191905056fea2646970667358221220bc191b420df7647cb186afce1bc8c39b9de4a650aa39101461f726371bd1206b64736f6c63430008180033"
