"""fb_liq_qidao_base：QiDao（MAI の借金）の金庫の清算を、元手なしの 1 取引で取る単位（Base）。paper。

作り手：earner（Claude Opus 5.6、2026-12-23）。鍵なし・送信なし。送るのは live/ai_live.py だけ。形は fb_liq_fluid_base を写した。
まねた相手（notes/earners/2026-12-23-base-qidao-liquidation.md。受領書で確かめた）：
  0x4568677288355fe7d1c2b48f935aa733f5327b17（契約 0x97fa3620e4521102ff1578e705051d0b70dd0f25）：
    0x5f8523afbbccaf0a392d864160a5d03b3f99a0787873d2ff0f9f513ef76f952e（ブロック 66176508、cbETH の金庫の 751 番、337.25 MAI を返し +46.30 USDC）
  0xe416749acb0b1f33d5d11ad9f4d1f07cb41a5b37（契約 0xb5466933d39295f3b5a164bb7b4cd2a350315876）：
    0xd43c226f6d98a2c6c487fd02fcccfaf73e8ae53188de13df7559c605f67dff61（66170861、WETH の金庫の 60 番、+2.35 USDC）
しくみ：担保率が下限を割れた金庫は、だれでも liquidateVault(番号, 0) で借金の半分の MAI を払い、その 110% ぶんの担保を受け取れる（getPaid で引き出す）。
  担保は最大 4 か所に分けて売る：751 番の 2 回目は、1 か所で売ると取られる 0.8 秒前まで赤字、分けて売ると約 150 秒前から黒字だった（12-23 に見積もりの契約で確かめた）。
  checkLiquidation・checkCost・checkExtract が、いま取れるか・払う額・受け取る額をそのまま返す（751 番で実際の額と 1 桁まで一致）。
  1 回で借金の半分なので、清算の後も下限を割れたままなら同じ取引の中で続けて取る（times）。
やること：借金のある番号を覚える → 新しいブロックごとに下限に近い番号を見る → 取れれば借りる額・回数・売り道を選ぶ → 本番と同じ calldata を eth_call
  （契約が無い間は state override）→ ガスを引いてプラスなら数える。取られた清算は 1 つ前のブロックで再現し、先に見えていたか（race）を記録する。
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
NAME = "fb_liq_qidao_base"
CHAIN = "base"
RELAY = "http://127.0.0.1:8545/paper/base"

MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"
MAI = "0xbf1aea8670d2528e08334083616dd9c5f3b087ae"
MAI_POOL = "0x2a1463cebe85315224c536afd389b381b43f3206"    # Aerodrome の安定プール USDC/MAI（手数料 0.3%）
QUOTER = "0x3d4e44eb1374240ce5f1b871ab261cd16335b76a"      # Uniswap v3 の QuoterV2
V3_FACTORY = "0x33128a8fc17869897dce68ed026d694621f6fdfd"
SLIP_QUOTER = "0x254cf9e1e6e233aa1ac962cb9b05b2cfeaae15b0"  # Aerodrome Slipstream の QuoterV2
SLIP_FACTORY = "0x5e7bb104d84c7cb9b682aac2f3d509f5f406809a"
PRICE_POOL = "0xd0b53d9277642d899df5c87a3966a349a798f224"  # Uniswap v3 WETH/USDC 0.05%（ドルへの換算だけ）
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
WETH = "0x4200000000000000000000000000000000000006"
USDC = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
CBETH = "0x2ae3f1ec7f1f5012cfeab0185bfc7aa3cf0dec22"
WSTETH = "0xc1cba3fcea344f92d9239c08c0568f6f2f0ee452"
CBBTC = "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf"
# 金庫 → ほどいた後の通貨。cbETH と wstETH の担保は包まれた持ち分で、契約が leave() でほどく
VAULTS = {"0x654a31ba7d714cfcab19b17d0066171c1a292349": WSTETH, "0x7333fd58d8d73a8e5fc1a16c8037ada4f580fa2b": CBETH,
          "0x8d6cebd76f18e1558d4db88138e2defb3909fad6": WETH, "0x806c0287f0e7124567c35d9a2a20b79c94179313": CBBTC}
VENUES = {"uni": (100, 500, 3000), "slip": (1, 50, 100)}   # 売り場 → 手数料（slip は tickSpacing）。どちらもプールの作りは同じ
EVIDENCE = ("0x5f8523afbbccaf0a392d864160a5d03b3f99a0787873d2ff0f9f513ef76f952e", 66176508)

DRY_ADDR = "0x00000000000000000000000000000000000fb1d1"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0d0"
E18 = 10 ** 18
MIN_NET_USD = 0.05
MIN_COST_MAI = 2 * E18                                     # 1 回に返す額がこれより小さい番号は見ない（上乗せ 1 割でもガスに届かない）
GRID = {1: 8, 2: 12, 3: 14}                                 # 回数 → 担保を割る数（1 回ごとに半分なので 1・1.5・1.75 倍）
SPLIT_K, QUOTE_MAX = 4, 30                                 # 分けて売る売り場の数の上限、1 回の eth_call にまとめる見積もりの数
ROUNDS = (1, 2, 3)                                         # 同じ取引の中で清算をくり返す回数の案
NEAR_PCT = 30                                              # 担保率が下限＋これ以内の番号だけ、ブロックごとに見る
GAS_FALLBACK, SIM_GAS = 1_200_000, 12_000_000
LIST_EVERY_SEC = 1800                                      # 借金のある番号の読み直し
RESEND_BLOCKS = 150                                        # 約 30 秒（Base は 1 ブロック 0.2 秒）
WATCH_SEC = 18
LOG_CHUNK, MIN_CHUNK = 1000, 100
MULTI_MAX = 400                                            # 1 回の eth_call にまとめる数
SESSION = requests.Session()
POOL = ThreadPoolExecutor(max_workers=6)                   # 互いに待たなくてよい読み取りを同時に聞く
GAS_POOL = ThreadPoolExecutor(max_workers=3)
LIST_POOL = ThreadPoolExecutor(max_workers=3)              # multi の中だけで使う（POOL の中から呼ばれても詰まらない）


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
S_OPEN, S_COST, S_EXTRACT = sel("checkLiquidation(uint256)"), sel("checkCost(uint256)"), sel("checkExtract(uint256)")
S_PCT, S_DEBT = sel("checkCollateralPercentage(uint256)"), sel("vaultDebt(uint256)")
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

def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


def tag(b):
    return b if isinstance(b, str) else hex(b)


def multi(calls, block="latest"):
    """[(番地, bytes)] → [(通ったか, 戻り値)]。多いときは分けて同時に聞く。"""
    def one(part):
        data = S_AGG + encode(["(address,bool,bytes)[]"], [[(a, True, bytes(d)) for a, d in part]])
        raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, tag(block)], 30)
        return [(ok, bytes(b)) for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]
    parts = [calls[i:i + MULTI_MAX] for i in range(0, len(calls), MULTI_MAX)]
    if len(parts) == 1:
        return one(parts[0])
    return [x for r in LIST_POOL.map(one, parts) for x in r]


def num(r):
    """1 語の答え → 数。読めなければ None。"""
    ok, b = r
    return int.from_bytes(b[:32], "big") if ok and len(b) >= 32 else None


def u256(n):
    return int(n).to_bytes(32, "big")


def list_debts():
    """借金のある番号 [金庫, 番号, 下限の率, 借金]。読めない番号は数えて返す。"""
    vs = list(VAULTS)
    r = multi([(v, sel(s)) for v in vs for s in ("vaultCount()", "_minimumCollateralPercentage()")])
    info = [(v, num(r[2 * i]), num(r[2 * i + 1])) for i, v in enumerate(vs)]
    if any(n is None or m is None for _, n, m in info):
        raise RuntimeError("金庫の番号の数か下限が読めない")
    ids = [(v, i, m) for v, n, m in info for i in range(n)]
    out, bad = [], 0
    for (v, i, m), d in zip(ids, map(num, multi([(v, S_DEBT + u256(i)) for v, i, _ in ids]))):
        if d is None:
            bad += 1                           # 消された番号
        elif d >= MIN_COST_MAI:
            out.append([v, i, m, d])
    return out, len(ids), bad


def near_rows(rows, block="latest", before=()):
    """担保率が下限に近い番号だけ → [(行, いまの率)]。率の低い順。before（前の回の答え）にある番号は、読めなくても前の率のまま残す（12-27）。"""
    old = {(r[0], r[1]): p for r, p in before}
    r = [num(x) for x in multi([(v, S_PCT + u256(i)) for v, i, _, _ in rows], block)] if rows else []
    r = [old.get((row[0], row[1])) if p is None else p for row, p in zip(rows, r)]
    return sorted(((row, p) for row, p in zip(rows, r) if p is not None and p <= row[2] + NEAR_PCT), key=lambda x: x[1] - x[0][2])


def look(rows, block="latest", unread=None):
    """いま清算できる番号 → [(行, 返す MAI, 受け取る担保)]。unread（集合）を渡すと、答えが無かった番号を入れる。"""
    if not rows:
        return []
    r = multi([(v, s + u256(i)) for v, i, _, _ in rows for s in (S_OPEN, S_COST, S_EXTRACT)], block)
    out = []
    for k, row in enumerate(rows):
        a, c, x = (num(y) for y in r[3 * k:3 * k + 3])
        if a and c and x:
            out.append((row, c, x))
        elif unread is not None and (a is None or a and None in (c, x)):
            unread.add(f"{row[0]}:{row[1]}")
    return out


def eth_price(block="latest"):
    raw = rpc("eth_call", [{"to": PRICE_POOL, "data": "0x" + sel("slot0()").hex()}, tag(block)])
    return (int(raw[2:66], 16) / 2 ** 96) ** 2 * 1e12


# ---------- 大きさと売り道 ----------

def factory(venue):
    return V3_FACTORY if venue == "uni" else SLIP_FACTORY


def load_pools():
    """使いそうな組のプールを 1 回で全部聞く → {"売り場-手数料-小さい番地-大きい番地": プール}。"""
    toks = sorted(set(VAULTS.values()) | {WETH, USDC})
    keys = [(n, f, a, b) for i, a in enumerate(toks) for b in toks[i + 1:] if {a, b} & {WETH, USDC} for n, fs in VENUES.items() for f in fs]
    r = multi([(factory(n), sel("getPool(address,address,uint24)" if n == "uni" else "getPool(address,address,int24)")
                + pad(a) + pad(b) + u256(f)) for n, f, a, b in keys])
    return {f"{n}-{f}-{a}-{b}": "0x" + d[12:32].hex() for (n, f, a, b), (ok, d) in zip(keys, r) if ok and len(d) >= 32 and any(d[12:32])}


def pool_of(pools, n, f, a, b):
    return pools.get(f"{n}-{f}-{min(a, b)}-{max(a, b)}")


def packed(a, path):
    out = bytes.fromhex(a[2:])
    for _, f, t in path:
        out += f.to_bytes(3, "big") + bytes.fromhex(t[2:])
    return out


def split_legs(pools, tok, extract, block="latest"):
    """担保を何か所かに分けて売る配り方を、回数の案ごとに選ぶ → {回数: (受け取る見込みの USDC, [(割合 bps, 道)])}。
    1 回分を 8 つに割り、14 個分（3 回分 = 1.75 倍）まで見積もる。2 回分は 12 個。WETH → USDC は深いので、いちばん良い 1 か所にまとめる。"""
    unit = extract // GRID[1]
    if unit == 0:
        return {}
    first = [(n, f, o) for o in ((USDC,) if tok == WETH else (WETH, USDC)) for n, fs in VENUES.items() for f in fs if pool_of(pools, n, f, tok, o)]
    ask = lambda n, a, p, x: (QUOTER if n == "uni" else SLIP_QUOTER, S_QUOTE + encode(["bytes", "uint256"], [packed(a, p), x]))  # noqa: E731
    out_of = lambda r: num(r) or 0  # noqa: E731
    top = GRID[max(ROUNDS)]
    probe = [out_of(r) for r in multi([ask(n, tok, ((n, f, o),), unit) for n, f, o in first], block)] if first else []
    tail, rate = None, 0.0
    if tok != WETH:
        weth_in = max([x * top for x, (_, _, o) in zip(probe, first) if o == WETH] or [0])
        ends = [(n, f) for n, fs in VENUES.items() for f in fs if pool_of(pools, n, f, WETH, USDC)]
        if weth_in and ends:
            got, tail = max(zip((out_of(r) for r in multi([ask(n, WETH, ((n, f, USDC),), weth_in) for n, f in ends], block)), ends))
            rate = got / weth_in
    val = lambda x, o: x * rate if o == WETH else x  # noqa: E731
    best = [w for v, w in sorted(((val(x, w[2]), w) for x, w in zip(probe, first)), reverse=True)[:SPLIT_K] if v > 0]
    if not best:
        return {}
    asks = [(w, k) for w in best for k in range(1, top + 1)]
    parts = [asks[i:i + QUOTE_MAX] for i in range(0, len(asks), QUOTE_MAX)]
    raw = [r for p in LIST_POOL.map(lambda p: multi([ask(n, tok, ((n, f, o),), unit * k) for (n, f, o), k in p], block), parts) for r in p]
    q = [val(out_of(r), w[2]) for r, (w, _) in zip(raw, asks)]
    dp = {0: (0, [])}                                      # 配った数 → (受け取る額, 配り方)
    for j, w in enumerate(best):
        new = dict(dp)
        for used, (got, plan_) in dp.items():
            for k in range(1, top + 1 - used):
                x = q[j * top + k - 1]
                if x and got + x > new.get(used + k, (0, None))[0]:
                    new[used + k] = (got + x, plan_ + [(w, k)])
        dp = new
    out = {}
    for n in ROUNDS:
        if GRID[n] in dp:
            got, how = dp[GRID[n]]
            out[n] = (int(got), [(k * 10000 // GRID[n], ((v, f, o),) + (((*tail, USDC),) if o == WETH else ())) for (v, f, o), k in how])
    return out


def hops(a, path, pools):
    out = []
    for n, f, t in path:
        out.append((pool_of(pools, n, f, a, t), t))
        a = t
    return out


def flash_sizes(cost, block="latest"):
    """回数ごとの借りる USDC。1 回ごとに借金が半分になるので、n 回分の MAI は cost × (1 + 1/2 + 1/4 …) まで。
    余った MAI は契約が売り戻すので、少し多めに買う（相手も 0.25% 多く買っていた）。"""
    need = [cost * (2 ** n - 1) // 2 ** (n - 1) for n in ROUNDS]
    guess = [x // 10 ** 12 + 1 for x in need]
    r = multi([(MAI_POOL, sel("getAmountOut(uint256,address)") + u256(g) + pad(USDC)) for g in guess], block)
    out = []
    for n, x, g, got in zip(ROUNDS, need, guess, map(num, r)):
        if got:
            out.append((n, g * x // got * 10030 // 10000 + 1))
    return out


def plan(state, row, cost, extract, block="latest"):
    """案 [(回数, 借りる額, [(割合, 段)])]。"""
    tok = VAULTS[row[0]]
    q = POOL.submit(split_legs, state["pools"], tok, extract, block)
    sizes = flash_sizes(cost, block)
    legs = q.result()
    return [(n, f, [(b, hops(tok, p, state["pools"])) for b, p in legs[n][1]]) for n, f in sizes if n in legs]


def take_data(row, rounds, flash, legs, min_profit):
    """本番で送るのと同じ calldata。"""
    return S_TAKE + encode([JOB, "uint256"], [(row[0], row[1], VAULTS[row[0]], flash, rounds, legs), min_profit])


def dry_override():
    """未デプロイの契約を仮の番地に置く（owner・morpho・usdc・mai・maiPool は slot 0〜4）。"""
    w = lambda x: "0x" + (x if isinstance(x, str) else hex(x))[2:].rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {w(i): w(a) for i, a in enumerate((DRY_OWNER, MORPHO, USDC, MAI, MAI_POOL))}}}


def simulate(row, p, eth_usd, gas_price, block="latest"):
    """案 1 つを本番と同じ形で動かす → 記録の行。取り消しは例外のまま。"""
    n, flash, legs = p
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + take_data(row, n, flash, legs, 0).hex()}
    est = GAS_POOL.submit(rpc, "eth_estimateGas", [tx, tag(block), dry_override()], 30)
    profit = int(rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), tag(block), dry_override()], 30), 16)
    out = {"vault": row[0], "id": row[1], "rounds": n, "amount": flash, "legs": len(legs), "profit_raw": profit, "profit_usd": round(profit / 1e6, 4)}
    try:
        gas = int(est.result(), 16)
    except Exception:  # noqa: BLE001
        gas, out["gas_guess"] = GAS_FALLBACK, 1
    cost = gas * gas_price / E18 * eth_usd
    out.update({"gas": gas, "gas_usd": round(cost, 4), "net_usd": round(out["profit_usd"] - cost, 4)})
    return out


def best_of(state, row, cost, extract, eth_usd, gas_price, block="latest"):
    """案を全部動かし、純益がいちばん大きいもの → (行, 案)。全部だめなら (None, 最後の理由)。"""
    if not (100 < eth_usd < 100_000 and gas_price > 0):      # 12-27：0 のまま通すとガス代が 0 になり、粗利益だけで依頼を出してしまう
        return None, "price_unreliable"
    why, best = "no_route", None
    for p, f in [(p, POOL.submit(simulate, row, p, eth_usd, gas_price, block)) for p in plan(state, row, cost, extract, block)]:
        try:
            r = f.result()
        except RpcError as e:
            why = classify(e)
            continue
        if best is None or r["net_usd"] > best[0]["net_usd"]:
            best = (r, p)
    return best or (None, why)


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
        k = rpc_kind(e)
        fail(res, k, "logs:" + str(e)[:120])
        if k == "rpc_range":
            state["chunk"] = max(MIN_CHUNK, state.get("chunk", LOG_CHUNK) // 2)
        return
    state["fwd"] = to + 1
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    rep = state.setdefault("replay_cum", {})
    for lg in logs:
        a, blk, d = lg["address"].lower(), int(lg["blockNumber"], 16), lg["data"][2:]
        vid = int(d[:64], 16)
        row = {"block": blk, "tx": lg["transactionHash"], "vault": a[:10], "id": vid, "by": "0x" + d[152:192], "mai": round(int(d[192:256], 16) / 1e18, 2)}
        seen = [e for e in state.get("episodes", []) if e["key"] == f"{a}:{vid}" and e["block"] < blk <= e.get("gone_block", blk) + 1]
        k = "won_race" if seen else "lost_race" if state.get("first_block", head) < blk else "unknown"
        cum[k] += 1
        row["race"] = k
        if k == "lost_race":
            fail(res, "race_lost")
        try:
            op = look([[a, vid, 0, 0]], blk - 1)
            if not op:
                row["result"] = "same_block"        # 1 つ前のブロックではまだ取れなかった
            else:
                base = int(rpc("eth_getBlockByNumber", [hex(blk), False])["baseFeePerGas"], 16)
                r, why = best_of(state, *op[0], eth_price(blk - 1), base, blk - 1)      # 12-27：ガス代はそのときの ETH の値段で数える（前は今の値段）
                row["result"] = ("positive" if r["net_usd"] > 0 else "negative") if r else why
                if r:
                    row.update({"net_usd": r["net_usd"], "gas": r["gas"], "rounds": r["rounds"]})
        except Exception as e:  # noqa: BLE001
            row["result"] = rpc_kind(e)
        rep[row["result"]] = rep.get(row["result"], 0) + 1
        state["takes"] = (state.get("takes") or [])[-19:] + [row]


# ---------- 1 回 ----------

def once(state, res, head):
    """1 ブロック分を見る。"""
    t0 = time.time()
    unread = set()
    opens = look([r for r, _ in state["near"]], unread=unread)
    eps = state.setdefault("episodes", [])
    now = {f"{r[0]}:{r[1]}" for r, _, _ in opens} | unread      # 12-27：読めなかった番号は終わりにしない（次に読めたとき、同じ機会を新しく数えて依頼も出し直していた）
    for e in eps:
        if "gone_block" not in e and e["key"] not in now:
            e["gone_block"] = head
    res.update({"head": head, "open_now": len(opens)})
    big, positive, gas_price = [o for o in opens if o[1] >= MIN_COST_MAI], 0, None
    for row, cost, extract in sorted(big, key=lambda o: -o[1])[:5]:
        gas_price = gas_price or int(rpc("eth_gasPrice", []), 16)
        res["opportunities"] += 1
        r, p = best_of(state, row, cost, extract, res["eth_usd"], gas_price)
        if r is None:
            fail(res, p)
            continue
        res["candidate"] = r
        if r["net_usd"] < MIN_NET_USD:
            fail(res, "sim_negative" if r["net_usd"] <= 0 else "dust_skipped")
            continue
        positive += 1
        floor = max(r["profit_raw"] // 2, int(1.5 * r["gas_usd"] * 1e6))
        key = f"{row[0]}:{row[1]}"
        ep = next((e for e in eps if e["key"] == key and "gone_block" not in e), None)
        # 同じ機会は、利益が 1 割以上増えるか RESEND_BLOCKS たつまで出し直さない（重なるとリバートのガス代になる）
        if ep is None or r["net_usd"] > 1.1 * ep["sent_net"] or head - ep["sent_block"] >= RESEND_BLOCKS:
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"QiDao の清算 {row[0][:10]} の {row[1]} 番 純益 {r['net_usd']:.2f} ドル",
                                                  "data": "0x" + take_data(row, *p, min(floor, r["profit_raw"])).hex()})
            if ep:
                ep.update({"sent_net": r["net_usd"], "sent_block": head})
        if ep is None:                         # 続いている同じ機会は 1 回だけ数える
            eps.append({"key": key, "block": head, "net_usd": r["net_usd"], "sent_net": r["net_usd"], "sent_block": head})
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + r["net_usd"], 4)
    if not big:
        fail(res, "no_opportunity")
    state["episodes"] = eps[-40:]
    res.update({"sim_positive_now": positive, "decide_sec": round(time.time() - t0, 2)})


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    state.setdefault("first_block", head)
    if "rows" not in state or t0 - state.get("list_t", 0) > LIST_EVERY_SEC:
        state["rows"], state["n_all"], state["n_bad"] = list_debts()
        state["pools"] = load_pools()
        state["list_t"] = t0
    price = POOL.submit(eth_price)
    state["near"] = near_rows(state["rows"], before=state.get("near", ()))
    res["eth_usd"] = round(price.result(), 2)
    res.update({"debts": len(state["rows"]), "ids_all": state["n_all"], "ids_unread": state["n_bad"], "near": len(state["near"]),
                "debt_mai": round(sum(r[3] for r in state["rows"]) / 1e18), "looks": 0,
                "nearest": [{"vault": r[0][:10], "id": r[1], "pct": p, "min": r[2], "debt_mai": round(r[3] / 1e18, 1)} for r, p in state["near"][:5]]})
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


# FluidLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。


# live/Contract.sol の QiDaoLiquidator（solc 0.8.24、optimize 200）。テストがソースと同じことを確かめる
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610090575f3560e01c80637a4e4ecf116100635780637a4e4ecf1461010d5780638da5cb5b14610120578063d8fbc83314610132578063e56d6dab14610145578063fa461e3314610158575f80fd5b806331f57072146100945780633e413bee146100a9578063570b2b84146100d95780636199d35e146100ec575b5f80fd5b6100a76100a23660046111fc565b61016b565b005b6002546100bc906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6003546100bc906001600160a01b031681565b6100ff6100fa366004611243565b6106f5565b6040519081526020016100d0565b6100a761011b36600461129f565b610bb0565b5f546100bc906001600160a01b031681565b6001546100bc906001600160a01b031681565b6004546100bc906001600160a01b031681565b6100a76101663660046112bb565b610bf5565b6001546001600160a01b0316331415806101885750600554600114155b156101a657604051630d84beff60e31b815260040160405180910390fd5b5f806101b4838501856113c9565b915091505f6101c282610c6e565b6002549091505f906101dd906001600160a01b031688610cdc565b60035485519192506101fb916001600160a01b039091169083610e97565b5f5b84608001518110801561028057508451602086015160405163b86f6aef60e01b81526001600160a01b039092169163b86f6aef916102419160040190815260200190565b602060405180830381865afa15801561025c573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061028091906115fb565b156103ca57845160208601516040516308da541960e11b815260048101919091525f916001600160a01b0316906311b4a83290602401602060405180830381865afa1580156102d1573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102f59190611621565b905080158061030357508281115b1561030e57506103ca565b6003545f90610325906001600160a01b0316610c6e565b87516020890151604051634a96643560e11b815260048101919091525f60248201529192506001600160a01b03169063952cc86a906044015f604051808303815f87803b158015610374575f80fd5b505af1158015610386573d5f803e3d5ffd5b50506003546103a092506001600160a01b03169050610c6e565b6103aa908261164c565b6103b4908561164c565b9350826103c08161165f565b93505050506101fd565b805f036103ea57604051636ef5bcdd60e11b815260040160405180910390fd5b6003548551610403916001600160a01b0316905f610e97565b845f01516001600160a01b031663cf41d6f86040518163ffffffff1660e01b81526004015f604051808303815f87803b15801561043e575f80fd5b505af1158015610450573d5f803e3d5ffd5b505050505f8361045f86610c6e565b610469919061164c565b905085604001516001600160a01b0316856001600160a01b03161461050a575f6104968760400151610c6e565b6040516367dfd4c960e01b8152600481018490529091506001600160a01b038716906367dfd4c9906024015f604051808303815f87803b1580156104d8575f80fd5b505af11580156104ea573d5f803e3d5ffd5b50505050806104fc8860400151610c6e565b610506919061164c565b9150505b805f5b8760a00151518110156105da5760a0880151515f9061052d836001611677565b14610570576127108960a00151838151811061054b5761054b61168a565b60200260200101515f015185610561919061169e565b61056b91906116b5565b610572565b825b9050828111156105955760405163c4c321d160e01b815260040160405180910390fd5b61059f818461164c565b92506105d18960a0015183815181106105ba576105ba61168a565b6020026020010151602001518a6040015183610f8c565b5060010161050d565b50655af3107a4000841115610605576003546105ff906001600160a01b031685610cdc565b50610624565b831561062457600354610624906001600160a01b031661dead86611189565b6002545f9061063b906001600160a01b0316610c6e565b90508a81101561066d5760405163ba0e3cc360e01b815260048101829052602481018c90526044015b60405180910390fd5b60025460015461068a916001600160a01b0390811691168d610e97565b875f01516001600160a01b03167f844e178db599da092cfec2da2397c4fe01d854c530b34468715e9cd9afeedf698960200151868e856106ca919061164c565b6040805193845260208401929092529082015260600160405180910390a25050505050505050505050565b5f80546001600160a01b03163314610720576040516330cd747160e01b815260040160405180910390fd5b6005541561074157604051633ef3337560e01b815260040160405180910390fd5b61074e60a08401846116d4565b1590508061076a5750600561076660a08501856116d4565b9050115b8061079757506002546001600160a01b031661078c6060850160408601611719565b6001600160a01b0316145b806107c457506003546001600160a01b03166107b96060850160408601611719565b6001600160a01b0316145b156107e25760405163c4c321d160e01b815260040160405180910390fd5b5f5b6107f160a08501856116d4565b90508110156108fc575f61080860a08601866116d4565b838181106108185761081861168a565b905060200281019061082a9190611734565b610838906020810190611752565b9150508015806108485750600381115b806108d557506002546001600160a01b031661086760a08701876116d4565b848181106108775761087761168a565b90506020028101906108899190611734565b610897906020810190611752565b6108a260018561164c565b8181106108b1576108b161168a565b90506040020160200160208101906108c99190611719565b6001600160a01b031614155b156108f35760405163c4c321d160e01b815260040160405180910390fd5b506001016107e4565b5060016005555f6109106020850185611719565b6001600160a01b031663d8dfeb456040518163ffffffff1660e01b8152600401602060405180830381865afa15801561094b573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061096f9190611797565b6002549091505f90610989906001600160a01b0316610c6e565b6003549091505f906109a3906001600160a01b0316610c6e565b90505f6109af84610c6e565b90505f6109ca6109c560608a0160408b01611719565b610c6e565b6001546002546040519293506001600160a01b039182169263e0232b42929091169060608c013590610a02908d908b906020016118b5565b6040516020818303038152906040526040518463ffffffff1660e01b8152600401610a2f939291906119a1565b5f604051808303815f87803b158015610a46575f80fd5b505af1158015610a58573d5f803e3d5ffd5b50506002545f9250610a7391506001600160a01b0316610c6e565b9050848111610a82575f610a8c565b610a8c858261164c565b965087871080610a9a575086155b15610ac25760405163c7cdcdad60e01b81526004810188905260248101899052604401610664565b6003548490610ad9906001600160a01b0316610c6e565b1115610b29576003546001600160a01b031684610af582610c6e565b610aff919061164c565b604051634f6f40a360e01b81526001600160a01b0390921660048301526024820152604401610664565b82610b3387610c6e565b1115610b44578583610af588610c6e565b81610b586109c560608c0160408d01611719565b1115610b8257610b6e60608a0160408b01611719565b82610af56109c560608d0160408e01611719565b5f60058190556002549054610ba4916001600160a01b03908116911683611189565b50505050505092915050565b5f546001600160a01b03163314610bda576040516330cd747160e01b815260040160405180910390fd5b5f54610bf19083906001600160a01b031683611189565b5050565b6006546001600160a01b031633141580610c1857506006546001600160a01b0316155b80610c265750600554600114155b15610c4457604051630d84beff60e31b815260040160405180910390fd5b600754610c68906001600160a01b0316335f8713610c625785611189565b86611189565b50505050565b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610cb2573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cd69190611621565b92915050565b6002545f9081906001600160a01b03858116911614610d06576002546001600160a01b0316610d13565b6003546001600160a01b03165b600480546040516378a051ad60e11b81529182018690526001600160a01b0387811660248401529293505f92169063f140a35a90604401602060405180830381865afa158015610d65573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d899190611621565b9050805f03610db45760405163ba0e3cc360e01b81525f600482015260016024820152604401610664565b5f610dbe83610c6e565b600454909150610dd99087906001600160a01b031687611189565b5f80846001600160a01b0316886001600160a01b031610610dfb57835f610dfe565b5f845b6004805460405163022c0d9f60e01b815291820184905260248201839052306044830152608060648301525f60848301529294509092506001600160a01b039091169063022c0d9f9060a4015f604051808303815f87803b158015610e61575f80fd5b505af1158015610e73573d5f803e3d5ffd5b5050505082610e8186610c6e565b610e8b919061164c565b98975050505050505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063095ea7b3906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b038381831617835250505050604051610efb91906119e9565b5f604051808303815f865af19150503d805f8114610f34576040519150601f19603f3d011682016040523d82523d5f602084013e610f39565b606091505b5091509150811580610f675750805115801590610f67575080806020019051810190610f6591906115fb565b155b15610f8557604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b5f5b8351811015610c68575f848281518110610faa57610faa61168a565b6020026020010151602001519050825f1480610fd75750836001600160a01b0316816001600160a01b0316145b15610ff55760405163c4c321d160e01b815260040160405180910390fd5b5f610fff82610c6e565b90505f826001600160a01b0316866001600160a01b031610905086848151811061102b5761102b61168a565b602090810291909101015151600680546001600160a01b03199081166001600160a01b039384161790915560078054909116918816919091179055865187908590811061107a5761107a61168a565b60200260200101515f01516001600160a01b031663128acb08308388856110b55773fffd8963efd1fc6a506488495d951d5263988d256110bc565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015611123573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061114791906119fa565b5050600680546001600160a01b03199081169091556007805490911690558161116f84610c6e565b611179919061164c565b9295509193505050600101610f8e565b6040516001600160a01b038381166024830152604482018390525f91829186169063a9059cbb90606401610ec2565b5f8083601f8401126111c8575f80fd5b5081356001600160401b038111156111de575f80fd5b6020830191508360208285010111156111f5575f80fd5b9250929050565b5f805f6040848603121561120e575f80fd5b8335925060208401356001600160401b0381111561122a575f80fd5b611236868287016111b8565b9497909650939450505050565b5f8060408385031215611254575f80fd5b82356001600160401b03811115611269575f80fd5b830160c0818603121561127a575f80fd5b946020939093013593505050565b6001600160a01b038116811461129c575f80fd5b50565b5f80604083850312156112b0575f80fd5b823561127a81611288565b5f805f80606085870312156112ce575f80fd5b843593506020850135925060408501356001600160401b038111156112f1575f80fd5b6112fd878288016111b8565b95989497509550505050565b634e487b7160e01b5f52604160045260245ffd5b60405160c081016001600160401b038111828210171561133f5761133f611309565b60405290565b604080519081016001600160401b038111828210171561133f5761133f611309565b604051601f8201601f191681016001600160401b038111828210171561138f5761138f611309565b604052919050565b5f6001600160401b038211156113af576113af611309565b5060051b60200190565b80356113c481611288565b919050565b5f80604083850312156113da575f80fd5b6001600160401b03833511156113ee575f80fd5b8235830160c08186031215611401575f80fd5b61140961131d565b6114138235611288565b813581526020820135602082015261142e6040830135611288565b6040820135604082015260608201356060820152608082013560808201526001600160401b0360a08301351115611463575f80fd5b60a08201358201915085601f83011261147a575f80fd5b61148c6114878335611397565b611367565b82358082526020808301929160051b8501018810156114a9575f80fd5b602084015b6020853560051b8601018110156115db576001600160401b03813511156114d3575f80fd5b6040813586018a03601f190112156114e9575f80fd5b6114f1611345565b81358601602081013582526001600160401b036040909101351115611514575f80fd5b81358601604081013501603f81018b1361152c575f80fd5b61153c6114876020830135611397565b602082810135808352908201919060061b83016040018d101561155d575f80fd5b604083015b6040602085013560061b8501018110156115c2576040818f031215611585575f80fd5b61158d611345565b6115978235611288565b813581526115a86020830135611288565b602082810135828201529084529290920191604001611562565b50602084810191909152928652505092830192016114ae565b5060a08301525092506115f29050602084016113b9565b90509250929050565b5f6020828403121561160b575f80fd5b8151801515811461161a575f80fd5b9392505050565b5f60208284031215611631575f80fd5b5051919050565b634e487b7160e01b5f52601160045260245ffd5b81810381811115610cd657610cd6611638565b5f6001820161167057611670611638565b5060010190565b80820180821115610cd657610cd6611638565b634e487b7160e01b5f52603260045260245ffd5b8082028115828204841417610cd657610cd6611638565b5f826116cf57634e487b7160e01b5f52601260045260245ffd5b500490565b5f808335601e198436030181126116e9575f80fd5b8301803591506001600160401b03821115611702575f80fd5b6020019150600581901b36038213156111f5575f80fd5b5f60208284031215611729575f80fd5b813561161a81611288565b5f8235603e19833603018112611748575f80fd5b9190910192915050565b5f808335601e19843603018112611767575f80fd5b8301803591506001600160401b03821115611780575f80fd5b6020019150600681901b36038213156111f5575f80fd5b5f602082840312156117a7575f80fd5b815161161a81611288565b5f8383855260208086019550808560051b830101845f5b878110156118a857848303601f19018952813536889003603e190181126117ee575f80fd5b87018035845260408481018683013536849003601e1901811261180f575f80fd5b9092018681019290356001600160401b0381111561182b575f80fd5b8060061b360384131561183c575f80fd5b868801839052908190525f90606087015b8183101561189257843561186081611288565b6001600160a01b039081168252858a01359061187b82611288565b16818a01529383019360019290920191830161184d565b9c88019c965050509285019250506001016117c9565b5090979650505050505050565b604081525f83356118c581611288565b6001600160a01b0390811660408481019190915260208601356060850152850135906118f082611288565b80821660808501525050606084013560a0830152608084013560c083015260a0840135601e19853603018112611924575f80fd5b84016020810190356001600160401b0381111561193f575f80fd5b8060051b3603821315611950575f80fd5b60c060e0850152611966610100850182846117b2565b9250505061161a60208301846001600160a01b03169052565b5f5b83811015611999578181015183820152602001611981565b50505f910152565b60018060a01b0384168152826020820152606060408201525f82518060608401526119d381608085016020870161197f565b601f01601f191691909101608001949350505050565b5f825161174881846020870161197f565b5f8060408385031215611a0b575f80fd5b50508051602090910151909290915056fea2646970667358221220e25cd82c9e169098c61f1832a18555adb50d54ac60ed6a6c9e9d7d345bcc3c2664736f6c63430008180033"
