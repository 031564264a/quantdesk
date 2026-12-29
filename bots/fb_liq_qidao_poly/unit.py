"""fb_liq_qidao_poly：QiDao（MAI の借金）の清算を、元手なしの 1 取引で取る単位（Polygon）。paper。

作り手：builder（Claude Opus 5.6、2026-12-23）。鍵なし・送信なし。送るのは live/ai_live.py だけ。形は fb_liq_qidao_op、分けて売る所は fb_liq_qidao_base を写した。
根拠：notes/earners/2026-12-23-optimism-qidao-liquidation.md の Polygon の行と、12-23 に読んだ受領書。
まねた相手（12-05、どれも借りる → MAI を買う → 清算 → 担保を USDC.e に売る）：
  契約 0x8e57ba2cbe972b8cc34e6f43b4689aaa216a5629：0x3956f413e17daf0848db1e09fe9240e251227e34138c182ca8db37a553c268c0（98472918、WBTC の 34 番、798 MAI、+62.51 USDC.e）
  契約 0x57126e563ba2c7a8a20f31c938ae211a0776ada4：0x320e11dab08fd99e588e20ac7c7bc4d1950a244595a9d9c941c2407c7fcf7c10（98486816、WBTC の 70 番、3,063 MAI、+170.96 USDC.e。利益は送った口座へ）
  契約 0x86981797ee7cf6d12a22448c0f13865cad946176：0x089261ffcdb48539bb2d1530682f7bb4ef7e18ad4744abeb5a3ebc4058af9639（98481112、wstETH の 240 番、360 MAI、+2.02 USDC.e）
  同じ日の残り 6 件も受領書で読んだ（98479241 の 56・55 番、98479281 の 57 番、98480091 の 95 番、98480092 の 87 番、98481436 の 146 番）。9 件の再現は notes/fb/2026-12-23-1148-fb_liq_qidao_poly.md。
しくみ：担保率が下限を割れた金庫は、だれでも借金の半分の MAI（約 1 ドル）を払って、その 110% ぶんの担保を受け取れる。取り分は上乗せ 1 割から売りの滑りを引いたもの。
  checkCost(id) は健全なら 0、清算できるなら要る MAI。checkExtract(id) は受け取る担保（wstETH の金庫は、包みをほどくと約 1.2% 減る）。
やること：借金のある番号を毎回 checkCost で見る → 割れていたら担保を最大 4 か所に分ける配り方と回数を選ぶ → 本番と同じ calldata を eth_call（契約が無い間は state override）→ ガスを引いてプラスなら依頼を出す。
  取られた清算は、1 つ前のブロックの状態で再現し（replay）、先に見えていたか（race）を記録する。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_qidao_poly"
CHAIN = "polygon"
RELAY = "http://127.0.0.1:8545/paper/polygon"

BALANCER = "0xba12222222228d8ba445958a75a0704d566bf2c8"      # フラッシュローン（手数料 0）
USDCE = "0x2791bca1f2de4661ed88a30c99a7a9449aa84174"
USDC = "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359"
WETH = "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619"
WBTC = "0x1bfd67037b42cf73acf2047067bd4f2c47d9bfd6"
WSTETH = "0x03b54a6e9a984069379fae1a4fc4dbae93b3bccd"
MAI = "0xa3fa99a148fa48d14ed51d610c367c61876997f1"
MAI_POOL = "0x160532d2536175d65c03b97b0630a9802c274dad"      # v2 型の USDC.e/MAI（手数料 0.3%、token0 = USDC.e）
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
V3_FACTORY = "0x1f98431c8ad98523631ae4a59f267346ea31f984"
QUOTER = "0x61ffe014ba17989e743c5f6cb21bf9697530b21e"        # Uniswap v3 の QuoterV2
ALG_FACTORY = "0x411b0facc3489691f28ad58c47006af5e3ab3a28"   # QuickSwap v3（Algebra）
ALG_QUOTER = "0xa15f0d7377b2a0c0c10db057f641bed21028fc89"
POL_POOL = "0xa374094527e1673a86de625aa59517c5de346d32"      # Uniswap v3 の WPOL/USDC.e 0.05%（token0 = WPOL。ガス代の換算だけ）
CASH = {USDCE: 6}                                            # 利益の通貨
VAULTS = {"0x169d47043cc0c94c39fa327941c56cb0344dc508": WBTC, "0x3bcbac61456c9c9582132d1493a00e318ea9c122": WSTETH}  # 金庫 → ほどいた後の通貨
KEEP = {WSTETH: 0.988}                                       # 包みをほどいて残る割合（98481112 の受領書：0.23229 → 0.22955。WBTC は 0.01819609 のまま）
VENUES = {"uni": (100, 500, 3000), "alg": (0,)}              # 売り場 → 手数料
MIDS = (WETH, USDC)                                          # 途中の通貨
EVIDENCE = ("0x3956f413e17daf0848db1e09fe9240e251227e34138c182ca8db37a553c268c0", 98472918)

DRY_ADDR = "0x00000000000000000000000000000000000fb1c9"      # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e5"
E18 = 10 ** 18
MIN_NET_USD = 0.05
MIN_DEBT = 10 ** 18                                          # 借金が 1 MAI より小さい番号は見ない
MIN_COST = 10 ** 18                                          # 払う MAI がこれより小さい（上乗せが約 0.1 ドル）ものは試算しない
# 続けて取れる回数 → {取る回数: 担保を割る数}。1 回ごとに半分なので、割る数は 1・1.5・1.75 倍の比
GRIDS = {1: {1: 14}, 2: {1: 8, 2: 12}, 3: {1: 8, 2: 12, 3: 14}}
SPLIT_K, QUOTE_MAX = 4, 10                                   # 分けて売る売り場の数の上限、1 回の eth_call にまとめる見積もりの数
GAS_FALLBACK, SIM_GAS = 1_300_000, 12_000_000
LIST_EVERY_SEC = 6 * 3600                                    # 借金のある番号の読み直し
NEAR_EVERY_SEC = 300                                         # 担保率の読み直し（近い順の表示と、見る頻度を決めるため）
NEAR = 1.05                                                  # 担保率 ÷ 下限 がこれより小さい金庫があれば、1 回の中で新しいブロックを見続ける
WATCH_SEC = 18
# 1 回の multicall に入れる番号の数。fb_liq_qidao_op は 1,000 個で要求が約 51 万文字になり、payload_too_large で 49 回中 49 回失敗した（12-23 11:00 paper-judge）
CHUNK = 200
LIST_SEC = 15                                                # 番号の一覧を読むのに 1 回で使う秒数。残りは次の回に続きから読む
RESEND_BLOCKS = 20                                           # 約 30 秒（12-05 の 1 ブロックは平均 1.5 秒）
MAX_TRY = 6                                                  # 1 ブロックで試算する金庫の数（払う MAI の多い順）
LOG_CHUNK, MIN_CHUNK = 1000, 100
SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


JOB = "(address,uint256,address,uint256,uint256,(uint256,(address,address)[])[])"
S_TAKE = sel(f"take({JOB},uint256)")
S_AGG = sel("aggregate3((address,bool,bytes)[])")
S_QUOTE = sel("quoteExactInput(bytes,uint256)")
S_COST, S_EXT, S_PCT, S_DEBT = sel("checkCost(uint256)"), sel("checkExtract(uint256)"), sel("checkCollateralPercentage(uint256)"), sel("vaultDebt(uint256)")
S_MIN = sel("_minimumCollateralPercentage()")
T_LIQ = "0x" + kec(b"LiquidateVault(uint256,address,address,uint256,uint256,uint256)").hex()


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
           sel("Leftover(address,uint256)"): "sim_revert_route", sel("BadRoute()"): "sim_revert_route", sel("NotLiquidatable()"): "same_state"}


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

def tag(b):
    return b if isinstance(b, str) else hex(b)


def word(i):
    return i.to_bytes(32, "big")


def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


def num(b, k=0):
    return int.from_bytes(b[32 * k:32 * k + 32], "big")


def multi(calls, block="latest"):
    """[(番地, bytes)] → [戻り値。取り消しは b""]。"""
    data = S_AGG + encode(["(address,bool,bytes)[]"], [[(a, True, bytes(d)) for a, d in calls]])
    raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, tag(block)], 30)
    return [bytes(b) if ok else b"" for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]


def in_parts(calls, block="latest"):
    out = []
    for k in range(0, len(calls), CHUNK):
        out += multi(calls[k:k + CHUNK], block)
    return out


def load(state):
    """借金のある番号 [[金庫, id], …]・担保率の下限・売り場のプール。LIST_SEC で切り、続きは次の回。読み終えたら True。"""
    t0, vs, scan = time.time(), list(VAULTS), state.get("scan")
    if not scan:
        r = multi([(v, sel(s)) for s in ("vaultCount()", "_minimumCollateralPercentage()") for v in vs])
        if any(len(x) < 32 for x in r):
            raise RuntimeError("金庫が読めない")
        scan = state["scan"] = {"counts": [num(x) + 1 for x in r[:len(vs)]], "min_pct": {v: num(x) for v, x in zip(vs, r[len(vs):])},
                                "pos": 0, "ids": [], "debt": 0}
    keys = [(v, i) for v, c in zip(vs, scan["counts"]) for i in range(c)]
    while scan["pos"] < len(keys):
        if time.time() - t0 > LIST_SEC:
            return False
        part = keys[scan["pos"]:scan["pos"] + CHUNK]
        for (v, i), b in zip(part, multi([(v, S_DEBT + word(i)) for v, i in part])):      # 存在しない番号は空（取り消し）か 0
            if len(b) >= 32:
                scan["debt"] += num(b)
                if num(b) >= MIN_DEBT:
                    scan["ids"].append([v, i])
        scan["pos"] += len(part)
    state.update({"pools": load_pools(), "ids": scan["ids"], "min_pct": scan["min_pct"], "debt_mai": round(scan["debt"] / E18, 1), "ids_all": len(keys),
                  "list_t": time.time()})
    del state["scan"]
    return True


def nearest(state):
    """下限にいちばん近い金庫（担保率 ÷ 下限）。"""
    ids = state["ids"]
    r = in_parts([(k, S_PCT + word(i)) for k, i in ids])
    rows = sorted([round(num(b) / state["min_pct"][k], 3), k[:10], i] for (k, i), b in zip(ids, r) if len(b) >= 32 and num(b))
    state.update({"near": rows[:5], "near_t": time.time()})


def rounds_for(cost, debt, pct, floor):
    """続けて何回取れるか。1 回で借金は半分、担保は払った額の 110% 減るので、担保率 p は 2p − 110 になる（p が 110 より下なら下がる一方）。"""
    n = 1
    while n < max(GRIDS) and cost < debt and 2 * pct - 110 < floor:
        n, pct, debt, cost = n + 1, 2 * pct - 110, debt - cost, (debt - cost) // 2
    return n


def look(ids, block="latest", unread=None):
    """いま清算できる [(金庫, id, 要る MAI, 受け取る担保, 続けて取れる回数)]。多い順。unread（集合）を渡すと、答えが無かった金庫を入れる。"""
    unread = set() if unread is None else unread
    r = in_parts([(k, S_COST + word(i)) for k, i in ids], block)
    unread.update((k, i) for (k, i), b in zip(ids, r) if len(b) < 32)
    hit = [(k, i, num(b)) for (k, i), b in zip(ids, r) if len(b) >= 32 and num(b)]
    more = in_parts([(k, d) for k, i, _ in hit for d in (S_EXT + word(i), S_DEBT + word(i), S_PCT + word(i), S_MIN)], block) if hit else []
    out = []
    for j, (k, i, cost) in enumerate(hit):
        part = more[4 * j:4 * j + 4]
        if any(len(b) < 32 for b in part):
            unread.add((k, i))
        elif num(part[0]):
            ext, debt, pct, floor = (num(b) for b in part)
            out.append((k, i, cost, ext, rounds_for(cost, debt, pct, floor)))
    return sorted(out, key=lambda x: -x[2])


def market(block="latest"):
    """(POL のドル, (USDC.e の残り, MAI の残り))。"""
    a, b = multi([(POL_POOL, sel("slot0()")), (MAI_POOL, sel("getReserves()"))], block)
    if len(a) < 32 or len(b) < 64:
        raise RuntimeError("プールが読めない")
    return (num(a) / 2 ** 96) ** 2 * 1e12, (num(b), num(b, 1))


# ---------- 案 ----------

def load_pools():
    """使いそうな組のプール → {"売り場-手数料-小さい番地-大きい番地": プール}。"""
    pairs = [(t, o) for t in dict.fromkeys(VAULTS.values()) for o in (USDCE, *MIDS)] + [(m, USDCE) for m in MIDS]
    keys = [(n, f, *sorted(p)) for p in pairs for n, fs in VENUES.items() for f in fs]
    r = multi([(V3_FACTORY, sel("getPool(address,address,uint24)") + pad(a) + pad(b) + word(f)) if n == "uni"
               else (ALG_FACTORY, sel("poolByPair(address,address)") + pad(a) + pad(b)) for n, f, a, b in keys])
    return {f"{n}-{f}-{a}-{b}": "0x" + d[12:32].hex() for (n, f, a, b), d in zip(keys, r) if len(d) >= 32 and any(d[12:32])}


def pool_of(pools, n, f, a, b):
    return pools.get(f"{n}-{f}-{min(a, b)}-{max(a, b)}")


def ask(n, f, a, b, x):
    """1 つのプールの見積もりの呼び出し。Algebra の道には手数料を書かない。"""
    path = bytes.fromhex(a[2:]) + (f.to_bytes(3, "big") if n == "uni" else b"") + bytes.fromhex(b[2:])
    return (QUOTER if n == "uni" else ALG_QUOTER, S_QUOTE + encode(["bytes", "uint256"], [path, x]))


def quotes(calls, block):
    """見積もり。薄いプールに大きい額を聞くとガスを使い切り、まとめた全部が "out of gas" で断られる（12-23、70 番と 240 番の再現で出た）。
    そのときは半分に割って聞き直し、1 つでもだめなプールは 0（使わない）とする。"""
    out = []
    for k in range(0, len(calls), QUOTE_MAX):
        out += quote_part(calls[k:k + QUOTE_MAX], block)
    return out


def quote_part(calls, block):
    try:
        return [num(b) if len(b) >= 32 else 0 for b in multi(calls, block)]
    except RpcError as e:
        if "out of gas" not in str(e).lower():
            raise
        if len(calls) == 1:
            return [0]
        h = len(calls) // 2
        return quote_part(calls[:h], block) + quote_part(calls[h:], block)


def split_legs(pools, tok, extract, most, block="latest", spread=SPLIT_K):
    """担保を何か所かに分けて売る配り方を、回数の案ごとに選ぶ → {回数: (受け取る見込み, [(割合 bps, [(プール, 出てくる通貨)])])}。
    1 回分を 8 か 14 に割って見積もる。途中の通貨（WETH・USDC）→ USDC.e は深いので、いちばん良い 1 か所にまとめる。"""
    grid = GRIDS[most]
    unit, top = extract // grid[1], max(grid.values())
    first = [(n, f, o) for o in (USDCE, *MIDS) for n, fs in VENUES.items() for f in fs if pool_of(pools, n, f, tok, o)]
    if not unit or not first:
        return {}
    probe = quotes([ask(n, f, tok, o, unit) for n, f, o in first], block)
    tail = {USDCE: (1.0, None)}                            # 途中の通貨 → (USDC.e への値段, 売り場)
    for m in MIDS:
        amt = max([x * top for x, w in zip(probe, first) if w[2] == m] or [0])
        ends = [(n, f) for n, fs in VENUES.items() for f in fs if pool_of(pools, n, f, m, USDCE)]
        if amt and ends:
            got, end = max(zip(quotes([ask(n, f, m, USDCE, amt) for n, f in ends], block), ends))
            tail[m] = (got / amt, end)
    val = lambda x, o: x * tail.get(o, (0, None))[0]  # noqa: E731
    best = [w for v, w in sorted(((val(x, w[2]), w) for x, w in zip(probe, first)), reverse=True)[:spread] if v > 0]
    asks = [(w, k) for w in best for k in range(1, top + 1)]
    q = [val(x, w[2]) for x, (w, _) in zip(quotes([ask(n, f, tok, o, unit * k) for (n, f, o), k in asks], block), asks)]
    dp = {0: (0, [])}                                      # 配った数 → (受け取る額, 配り方)
    for j, w in enumerate(best):
        new = dict(dp)
        for used, (got, how) in dp.items():
            for k in range(1, top + 1 - used):
                x = q[j * top + k - 1]
                if x and got + x > new.get(used + k, (0, None))[0]:
                    new[used + k] = (got + x, how + [(w, k)])
        dp = new
    out = {}
    for n, g in grid.items():
        if g in dp:
            got, how = dp[g]
            out[n] = (int(got), [(k * 10000 // g, [(pool_of(pools, v, f, tok, o), o)] + ([(pool_of(pools, *tail[o][1], o, USDCE), USDCE)] if o != USDCE else []))
                                 for (v, f, o), k in how])
    return out


def pay_for(out, r_in, r_out):
    """MAI を out 買うのに払う USDC.e（契約の _buyMai と同じ式）。足りなければ None。"""
    return None if out >= r_out else r_in * out * 1000 // ((r_out - out) * 997) + 1


def plans(state, k, cost, extract, most, reserves, block="latest"):
    """案 [(見込みの利益, 回数, 借りる額, 売り道)]。良い順。回数は、続けて取れる回数 most まで（12-23：3 回と決めつけると売り道の配り方がずれ、240 番で相手より少なかった）。1 回ごとに借金が半分になるので、n 回分の MAI は cost × (1 + 1/2 + …) まで。"""
    out = []
    for n, (got, legs) in split_legs(state["pools"], VAULTS[k], int(extract * KEEP.get(VAULTS[k], 1)), most, block).items():
        pay = pay_for(cost * (2 ** n - 1) // 2 ** (n - 1), *reserves)
        if pay is not None:
            out.append((got - pay, n, pay * 101 // 100 + 1, legs))      # 借りすぎた分はそのまま返す
    return sorted(out, key=lambda p: -p[0])


def take_data(k, i, plan, min_profit):
    """本番で送るのと同じ calldata。"""
    _, n, flash, legs = plan
    return S_TAKE + encode([JOB, "uint256"], [(k, i, VAULTS[k], flash, n, legs), min_profit])


def dry_override():
    """未デプロイの契約を仮の番地に置く（owner・balancer・cash・mai・maiPool は slot 0〜4）。"""
    w = lambda x: "0x" + (x if isinstance(x, str) else hex(x))[2:].rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {w(j): w(a) for j, a in enumerate((DRY_OWNER, BALANCER, USDCE, MAI, MAI_POOL))}}}


def simulate(k, i, plan, pol_usd, gas_price, block="latest"):
    """案 1 つを本番と同じ形で動かす → 記録の行。取り消しは例外のまま。"""
    data = take_data(k, i, plan, 0)
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + data.hex()}
    profit = int(rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), tag(block), dry_override()], 30), 16)
    row = {"vault": k, "id": i, "rounds": plan[1], "legs": len(plan[3]), "profit_raw": profit, "profit_usd": round(profit / 1e6, 4)}
    try:
        gas = int(rpc("eth_estimateGas", [tx, tag(block), dry_override()], 30), 16)
    except Exception:  # noqa: BLE001
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    cost = gas * gas_price / E18 * pol_usd
    row.update({"gas": gas, "cost_raw": int(cost * 1e6) + 1, "gas_usd": round(cost, 5), "net_usd": round(profit / 1e6 - cost, 4)})
    return row


def best_of(state, k, i, cost, extract, most, pol_usd, reserves, gas_price, block="latest"):
    """見込みの良い案から 2 つ試し、純益の大きいもの → (行, 案)。全部だめなら (None, 最後の理由)。"""
    if not (0.005 < pol_usd < 50 and gas_price > 0):      # 12-27：0 のまま通すとガス代が 0 になり、粗利益だけで依頼を出してしまう
        return None, "price_unreliable"
    why, best = "no_route", None
    for p in plans(state, k, cost, extract, most, reserves, block)[:2]:
        if best and p[0] / 1e6 <= best[0]["net_usd"]:
            break                              # 良い順なので、次の案の見込み（ガスを引く前）がもう出た純益に届かなければ試さない（呼び出しを減らす。12-27：前は 0.01 ドルの黒字でも打ち切っていた）
        try:
            row = simulate(k, i, p, pol_usd, gas_price, block)
        except RpcError as e:
            why = classify(e)
            continue
        if best is None or row["net_usd"] > best[0]["net_usd"]:
            best = (row, p)
    return best or (None, why)


def min_profit_for(row):
    """契約に渡す最低利益：見込みの半分と、ガス代の 1.5 倍の大きい方（見込みは超えない）。"""
    return min(max(row["profit_raw"] // 2, row["cost_raw"] * 3 // 2), row["profit_raw"])


# ---------- 相手と見比べる ----------

def study(state, res, head):
    """取られた清算を読む。1 つ前のブロックの状態で再現し、先に見えていたかを残す。"""
    tip = head - 1
    state.setdefault("fwd", max(0, tip - 900))
    frm, to = state["fwd"], min(tip, state["fwd"] + state.get("chunk", LOG_CHUNK) - 1)
    if frm > to:
        return
    try:
        logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": list(VAULTS), "topics": [T_LIQ]}], 30) or []
    except Exception as e:  # noqa: BLE001
        kind = rpc_kind(e)
        fail(res, kind, "logs:" + str(e)[:120])
        if kind == "rpc_range":
            state["chunk"] = max(MIN_CHUNK, state.get("chunk", LOG_CHUNK) // 2)
        return
    state["fwd"] = to + 1
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    rep = state.setdefault("replay_cum", {})
    for lg in logs:
        k, blk, d = lg["address"].lower(), int(lg["blockNumber"], 16), bytes.fromhex(lg["data"][2:])
        i = num(d)
        row = {"block": blk, "tx": lg["transactionHash"], "vault": k[:10], "id": i, "by": "0x" + d[76:96].hex(), "mai": round(num(d, 3) / E18, 4)}
        seen = [e for e in state.get("episodes", []) if e["vault"] == k and e["id"] == i and e["block"] < blk <= e.get("gone_block", blk) + 1]
        race = "won_race" if seen else "lost_race" if state.get("first_block", head) < blk else "unknown"
        if num(d, 3) < MIN_COST:
            row["result"] = "dust"             # 塵は競争に数えない
        else:
            cum[race] += 1
            row["race"] = race
            if race == "lost_race":
                fail(res, "race_lost")
            try:
                op = look([[k, i]], blk - 1)
                if not op:
                    row["result"] = "same_block"        # 1 つ前のブロックではまだ清算できなかった
                else:
                    pol_usd, reserves = market(blk - 1)
                    base = int(rpc("eth_getBlockByNumber", [hex(blk), False])["baseFeePerGas"], 16)
                    r, why = best_of(state, *op[0], pol_usd, reserves, base, blk - 1)
                    row["result"] = ("positive" if r["net_usd"] > 0 else "negative") if r else why
                    if r:
                        row["net_usd"] = r["net_usd"]
            except Exception as e:  # noqa: BLE001
                row["result"] = rpc_kind(e)
        rep[row["result"]] = rep.get(row["result"], 0) + 1
        state["takes"] = (state.get("takes") or [])[-19:] + [row]


# ---------- 1 回 ----------

def once(state, res, head):
    """1 ブロック分を見る。"""
    t0 = time.time()
    unread = set()
    opens = look(state["ids"], unread=unread)
    eps = state.setdefault("episodes", [])
    now = {(o[0], o[1]) for o in opens} | unread      # 12-27：読めなかった金庫は終わりにしない（次に読めたとき、同じ機会を新しく数えて依頼も出し直していた）
    for e in eps:
        if "gone_block" not in e and (e["vault"], e["id"]) not in now:
            e["gone_block"] = head
    big = [o for o in opens if o[2] >= MIN_COST]
    res.update({"head": head, "open_now": len(opens), "big_now": len(big)})
    positive = 0
    if big:
        pol_usd, reserves = market()
        gas_price = int(rpc("eth_gasPrice", []), 16)
        res["pol_usd"] = round(pol_usd, 4)
    for k, i, cost, extract, most in big[:MAX_TRY]:
        res["opportunities"] += 1
        row, p = best_of(state, k, i, cost, extract, most, pol_usd, reserves, gas_price)
        if row is None:
            fail(res, p)
            continue
        if not res.get("candidate") or row["net_usd"] > res["candidate"]["net_usd"]:
            res["candidate"] = row
        if row["net_usd"] < MIN_NET_USD:
            fail(res, "sim_negative" if row["net_usd"] <= 0 else "dust_skipped")
            continue
        positive += 1
        ep = next((e for e in eps if e["vault"] == k and e["id"] == i and "gone_block" not in e), None)
        # 同じ機会は、利益が 1 割以上増えるか RESEND_BLOCKS たつまで出し直さない（重なるとリバートのガス代になる）
        if ep is None or row["net_usd"] > 1.1 * ep["sent_net"] or head - ep["sent_block"] >= RESEND_BLOCKS:
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"QiDao の清算 {k[:10]} の {i} 番 純益 {row['net_usd']:.2f} ドル",
                                                  "data": "0x" + take_data(k, i, p, min_profit_for(row)).hex()})
            if ep:
                ep.update({"sent_net": row["net_usd"], "sent_block": head})
        if ep is None:                         # 続いている同じ機会は 1 回だけ数える
            eps.append({"vault": k, "id": i, "block": head, "net_usd": row["net_usd"], "sent_net": row["net_usd"], "sent_block": head})
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + row["net_usd"], 4)
    if not big:
        fail(res, "no_opportunity")
    state["episodes"] = [e for e in eps if "gone_block" not in e or head - e["gone_block"] < 5000][-60:]
    res.update({"sim_positive_now": positive, "decide_sec": round(time.time() - t0, 2)})


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    state.setdefault("first_block", head)
    if "ids" not in state or t0 - state.get("list_t", 0) > LIST_EVERY_SEC:
        done = load(state)
        res["ids_read"] = state["ids_all"] if done else state["scan"]["pos"]
        if "ids" not in state:                 # 初めての一覧がまだ途中。読み直しの途中なら、前の一覧で見続ける
            res.update({"head": head, "listing": 1, "sec": round(time.time() - t0, 2)})
            return
    if t0 - state.get("near_t", 0) > NEAR_EVERY_SEC:
        nearest(state)
    res.update({"debtors": len(state["ids"]), "debt_mai": state["debt_mai"], "near": state["near"], "looks": 0})
    while True:
        once(state, res, head)
        res["looks"] += 1
        if res.get("intents") or not (res["big_now"] or (state["near"] and state["near"][0][0] < NEAR)):
            break                              # 依頼が出たらすぐ渡す。割れそうな金庫が無い静かな時は 1 回だけ見る
        new = head
        while time.time() - t0 < WATCH_SEC and new == head:
            time.sleep(0.5)
            new = int(rpc("eth_blockNumber", []), 16)
        if new == head:
            break
        head = new
    if not res.get("intents"):
        study(state, res, head)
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


# QiDaoLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b506004361061009b575f3560e01c8063961be39111610063578063961be3911461012a578063e563037e1461013d578063e56d6dab14610150578063f04f270714610163578063fa461e331461009f575f80fd5b80632c8958f61461009f578063570b2b84146100b45780636199d35e146100e45780637a4e4ecf146101055780638da5cb5b14610118575b5f80fd5b6100b26100ad3660046111fa565b610176565b005b6003546100c7906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100f76100f2366004611248565b6101f0565b6040519081526020016100db565b6100b26101133660046112a4565b610777565b5f546100c7906001600160a01b031681565b6002546100c7906001600160a01b031681565b6001546100c7906001600160a01b031681565b6004546100c7906001600160a01b031681565b6100b2610171366004611300565b6107bc565b6006546001600160a01b03163314158061019957506006546001600160a01b0316155b806101a75750600554600114155b156101c557604051630d84beff60e31b815260040160405180910390fd5b6007546101ea906001600160a01b0316335f87136101e35785610ab8565b865b610ab8565b50505050565b5f80546001600160a01b0316331461021b576040516330cd747160e01b815260040160405180910390fd5b6005541561023c57604051633ef3337560e01b815260040160405180910390fd5b61024960a08401846113ba565b159050806102655750600561026160a08501856113ba565b9050115b8061029257506002546001600160a01b031661028760608501604086016113ff565b6001600160a01b0316145b806102bf57506003546001600160a01b03166102b460608501604086016113ff565b6001600160a01b0316145b156102dd5760405163c4c321d160e01b815260040160405180910390fd5b5f5b6102ec60a08501856113ba565b90508110156103f7575f61030360a08601866113ba565b8381811061031357610313611421565b90506020028101906103259190611435565b610333906020810190611453565b9150508015806103435750600381115b806103d057506002546001600160a01b031661036260a08701876113ba565b8481811061037257610372611421565b90506020028101906103849190611435565b610392906020810190611453565b61039d6001856114ac565b8181106103ac576103ac611421565b90506040020160200160208101906103c491906113ff565b6001600160a01b031614155b156103ee5760405163c4c321d160e01b815260040160405180910390fd5b506001016102df565b5060016005555f61040b60208501856113ff565b6001600160a01b031663d8dfeb456040518163ffffffff1660e01b8152600401602060405180830381865afa158015610446573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061046a91906114bf565b60408051608081019091526002549192505f918190610491906001600160a01b0316610bad565b81526003546020909101906104ae906001600160a01b0316610bad565b81526020016104bc84610bad565b81526020016104d96104d46060890160408a016113ff565b610bad565b90526040805160018082528183019092529192505f91906020808301908036833750506040805160018082528183019092529293505f92915060208083019080368337505060025484519293506001600160a01b03169160608a0135915084905f9061054757610547611421565b60200260200101835f8151811061056057610560611421565b6020908102919091018101929092526001600160a01b039283169052600154604051921691635c38449e9130918691869161059f918e918c91016115f1565b6040516020818303038152906040526040518563ffffffff1660e01b81526004016105cd9493929190611708565b5f604051808303815f87803b1580156105e4575f80fd5b505af11580156105f6573d5f803e3d5ffd5b50506002545f925061061191506001600160a01b0316610bad565b84519091508111610622575f61062e565b835161062e90826114ac565b95508686108061063c575085155b156106695760405163c7cdcdad60e01b815260048101879052602481018890526044015b60405180910390fd5b6020840151600354610683906001600160a01b0316610bad565b11156106da5760035460208501516001600160a01b03909116906106a682610bad565b6106b091906114ac565b604051634f6f40a360e01b81526001600160a01b0390921660048301526024820152604401610660565b60408401516106e886610bad565b11156106fe57604084015185906106a682610bad565b83600360200201516107196104d460608b0160408c016113ff565b111561074a5761072f6060890160408a016113ff565b84600360200201516106a66104d460608c0160408d016113ff565b5f6005819055600254905461076c916001600160a01b03908116911683610ab8565b505050505092915050565b5f546001600160a01b031633146107a1576040516330cd747160e01b815260040160405180910390fd5b5f546107b89083906001600160a01b031683610ab8565b5050565b6001546001600160a01b0316331415806107d95750600554600114155b156107f757604051630d84beff60e31b815260040160405180910390fd5b5f8061080583850185611859565b915091505f61081382610bad565b90505f61081f84610c1b565b90505f8261082c85610bad565b61083691906114ac565b905084604001516001600160a01b0316846001600160a01b0316146108d7575f6108638660400151610bad565b6040516367dfd4c960e01b8152600481018490529091506001600160a01b038616906367dfd4c9906024015f604051808303815f87803b1580156108a5575f80fd5b505af11580156108b7573d5f803e3d5ffd5b50505050806108c98760400151610bad565b6108d391906114ac565b9150505b805f5b8660a00151518110156109a75760a0870151515f906108fa836001611a8b565b1461093d576127108860a00151838151811061091857610918611421565b60200260200101515f01518561092e9190611a9e565b6109389190611ab5565b61093f565b825b9050828111156109625760405163c4c321d160e01b815260040160405180910390fd5b61096c81846114ac565b925061099e8860a00151838151811061098757610987611421565b602002602001015160200151896040015183610dca565b506001016108da565b506002545f906109bf906001600160a01b0316610bad565b90505f8b8b5f8181106109d4576109d4611421565b905060200201358e8e5f8181106109ed576109ed611421565b905060200201356109fe9190611a8b565b905080821015610a2b5760405163ba0e3cc360e01b81526004810183905260248101829052604401610660565b600254600154610a48916001600160a01b03908116911683610ab8565b875f01516001600160a01b03167f844e178db599da092cfec2da2397c4fe01d854c530b34468715e9cd9afeedf698960200151878486610a8891906114ac565b6040805193845260208401929092529082015260600160405180910390a250505050505050505050505050505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063a9059cbb906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b038381831617835250505050604051610b1c9190611ad4565b5f604051808303815f865af19150503d805f8114610b55576040519150601f19603f3d011682016040523d82523d5f602084013e610b5a565b606091505b5091509150811580610b885750805115801590610b88575080806020019051810190610b869190611ae5565b155b15610ba657604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610bf1573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c159190611b04565b92915050565b80516003545f91906001600160a01b03165b8360800151831015610d555760208401516040516308da541960e11b81525f916001600160a01b038516916311b4a83291610c6e9160040190815260200190565b602060405180830381865afa158015610c89573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cad9190611b04565b9050805f03610cbc5750610d55565b610cc581610fc7565b610cd382865f015183611187565b6020850151604051634a96643560e11b815260048101919091525f60248201526001600160a01b0384169063952cc86a906044015f604051808303815f87803b158015610d1e575f80fd5b505af1158015610d30573d5f803e3d5ffd5b50505050610d4282865f01515f611187565b83610d4c81611b1b565b94505050610c2d565b825f03610d7557604051636ef5bcdd60e11b815260040160405180910390fd5b816001600160a01b031663cf41d6f86040518163ffffffff1660e01b81526004015f604051808303815f87803b158015610dad575f80fd5b505af1158015610dbf573d5f803e3d5ffd5b505050505050919050565b5f5b83518110156101ea575f848281518110610de857610de8611421565b6020026020010151602001519050825f1480610e155750836001600160a01b0316816001600160a01b0316145b15610e335760405163c4c321d160e01b815260040160405180910390fd5b5f610e3d82610bad565b90505f826001600160a01b0316866001600160a01b0316109050868481518110610e6957610e69611421565b602090810291909101015151600680546001600160a01b03199081166001600160a01b0393841617909155600780549091169188169190911790558651879085908110610eb857610eb8611421565b60200260200101515f01516001600160a01b031663128acb0830838885610ef35773fffd8963efd1fc6a506488495d951d5263988d25610efa565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610f61573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f859190611b33565b5050600680546001600160a01b031990811690915560078054909116905581610fad84610bad565b610fb791906114ac565b9295509193505050600101610dcc565b6004805460035460025460408051630240bc6b60e21b815290516001600160a01b03948516959385169290941691909110925f9283928692630902f1ac928281019260609291908290030181865afa158015611025573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906110499190611b6b565b506001600160701b031691506001600160701b031691505f808461106e578284611071565b83835b9150915080871061109f5760405163ba0e3cc360e01b81526004810182905260248101889052604401610660565b6002546110f1906001600160a01b0316876110ba8a856114ac565b6110c6906103e5611a9e565b6110d08b87611a9e565b6110dc906103e8611a9e565b6110e69190611ab5565b6101e5906001611a8b565b856001600160a01b031663022c0d9f8661110b578861110d565b5f5b87611118575f61111a565b895b6040516001600160e01b031960e085901b16815260048101929092526024820152306044820152608060648201525f608482015260a4015f604051808303815f87803b158015611168575f80fd5b505af115801561117a573d5f803e3d5ffd5b5050505050505050505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063095ea7b390606401610ae3565b5f8083601f8401126111c6575f80fd5b5081356001600160401b038111156111dc575f80fd5b6020830191508360208285010111156111f3575f80fd5b9250929050565b5f805f806060858703121561120d575f80fd5b843593506020850135925060408501356001600160401b03811115611230575f80fd5b61123c878288016111b6565b95989497509550505050565b5f8060408385031215611259575f80fd5b82356001600160401b0381111561126e575f80fd5b830160c0818603121561127f575f80fd5b946020939093013593505050565b6001600160a01b03811681146112a1575f80fd5b50565b5f80604083850312156112b5575f80fd5b823561127f8161128d565b5f8083601f8401126112d0575f80fd5b5081356001600160401b038111156112e6575f80fd5b6020830191508360208260051b85010111156111f3575f80fd5b5f805f805f805f806080898b031215611317575f80fd5b88356001600160401b038082111561132d575f80fd5b6113398c838d016112c0565b909a50985060208b0135915080821115611351575f80fd5b61135d8c838d016112c0565b909850965060408b0135915080821115611375575f80fd5b6113818c838d016112c0565b909650945060608b0135915080821115611399575f80fd5b506113a68b828c016111b6565b999c989b5096995094979396929594505050565b5f808335601e198436030181126113cf575f80fd5b8301803591506001600160401b038211156113e8575f80fd5b6020019150600581901b36038213156111f3575f80fd5b5f6020828403121561140f575f80fd5b813561141a8161128d565b9392505050565b634e487b7160e01b5f52603260045260245ffd5b5f8235603e19833603018112611449575f80fd5b9190910192915050565b5f808335601e19843603018112611468575f80fd5b8301803591506001600160401b03821115611481575f80fd5b6020019150600681901b36038213156111f3575f80fd5b634e487b7160e01b5f52601160045260245ffd5b81810381811115610c1557610c15611498565b5f602082840312156114cf575f80fd5b815161141a8161128d565b634e487b7160e01b5f52604160045260245ffd5b5f8383855260208086019550808560051b830101845f5b878110156115e457848303601f19018952813536889003603e1901811261152a575f80fd5b87018035845260408481018683013536849003601e1901811261154b575f80fd5b9092018681019290356001600160401b03811115611567575f80fd5b8060061b3603841315611578575f80fd5b868801839052908190525f90606087015b818310156115ce57843561159c8161128d565b6001600160a01b039081168252858a0135906115b78261128d565b16818a015293830193600192909201918301611589565b9c88019c96505050928501925050600101611505565b5090979650505050505050565b604081525f83356116018161128d565b6001600160a01b03908116604084810191909152602086013560608501528501359061162c8261128d565b80821660808501525050606084013560a0830152608084013560c083015260a0840135601e19853603018112611660575f80fd5b84016020810190356001600160401b0381111561167b575f80fd5b8060051b360382131561168c575f80fd5b60c060e08501526116a2610100850182846114ee565b9250505061141a60208301846001600160a01b03169052565b5f5b838110156116d55781810151838201526020016116bd565b50505f910152565b5f81518084526116f48160208601602086016116bb565b601f01601f19169290920160200192915050565b6001600160a01b0385811682526080602080840182905286519184018290525f928782019290919060a0860190855b81811015611755578551851683529483019491830191600101611737565b505085810360408701528751808252908201935091508087015f5b8381101561178c57815185529382019390820190600101611770565b5050505082810360608401526117a281856116dd565b979650505050505050565b60405160c081016001600160401b03811182821017156117cf576117cf6114da565b60405290565b604080519081016001600160401b03811182821017156117cf576117cf6114da565b604051601f8201601f191681016001600160401b038111828210171561181f5761181f6114da565b604052919050565b5f6001600160401b0382111561183f5761183f6114da565b5060051b60200190565b80356118548161128d565b919050565b5f806040838503121561186a575f80fd5b6001600160401b038335111561187e575f80fd5b8235830160c08186031215611891575f80fd5b6118996117ad565b6118a3823561128d565b81358152602082013560208201526118be604083013561128d565b6040820135604082015260608201356060820152608082013560808201526001600160401b0360a083013511156118f3575f80fd5b60a08201358201915085601f83011261190a575f80fd5b61191c6119178335611827565b6117f7565b82358082526020808301929160051b850101881015611939575f80fd5b602084015b6020853560051b860101811015611a6b576001600160401b0381351115611963575f80fd5b6040813586018a03601f19011215611979575f80fd5b6119816117d5565b81358601602081013582526001600160401b0360409091013511156119a4575f80fd5b81358601604081013501603f81018b136119bc575f80fd5b6119cc6119176020830135611827565b602082810135808352908201919060061b83016040018d10156119ed575f80fd5b604083015b6040602085013560061b850101811015611a52576040818f031215611a15575f80fd5b611a1d6117d5565b611a27823561128d565b81358152611a38602083013561128d565b6020828101358282015290845292909201916040016119f2565b506020848101919091529286525050928301920161193e565b5060a0830152509250611a82905060208401611849565b90509250929050565b80820180821115610c1557610c15611498565b8082028115828204841417610c1557610c15611498565b5f82611acf57634e487b7160e01b5f52601260045260245ffd5b500490565b5f82516114498184602087016116bb565b5f60208284031215611af5575f80fd5b8151801515811461141a575f80fd5b5f60208284031215611b14575f80fd5b5051919050565b5f60018201611b2c57611b2c611498565b5060010190565b5f8060408385031215611b44575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114611854575f80fd5b5f805f60608486031215611b7d575f80fd5b611b8684611b55565b9250611b9460208501611b55565b9150604084015163ffffffff81168114611bac575f80fd5b80915050925092509256fea26469706673582212201d67e05e51fd58205a5b1952f46d14960c217f552cf8a67b4196c39de5e5687d64736f6c63430008180033"
