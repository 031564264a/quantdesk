"""fb_liq_qidao_base：QiDao（MAI の借金）の金庫の清算を、元手なしの 1 取引で取る単位（Base）。paper。

作り手：earner（Claude Opus 5.6、2026-12-23）。鍵なし・送信なし。送るのは live/ai_live.py だけ。形は fb_liq_fluid_base を写した。
まねた相手（notes/earners/2026-12-23-base-qidao-liquidation.md。受領書で確かめた）：
  0x4568677288355fe7d1c2b48f935aa733f5327b17（契約 0x97fa3620e4521102ff1578e705051d0b70dd0f25）：
    0x5f8523afbbccaf0a392d864160a5d03b3f99a0787873d2ff0f9f513ef76f952e（ブロック 66176508、cbETH の金庫の 751 番、337.25 MAI を返し +46.30 USDC）
  0xe416749acb0b1f33d5d11ad9f4d1f07cb41a5b37（契約 0xb5466933d39295f3b5a164bb7b4cd2a350315876）：
    0xd43c226f6d98a2c6c487fd02fcccfaf73e8ae53188de13df7559c605f67dff61（66170861、WETH の金庫の 60 番、+2.35 USDC）
しくみ：担保率が下限を割れた金庫は、だれでも liquidateVault(番号, 0) で借金の半分の MAI を払い、その 110% ぶんの担保を受け取れる（getPaid で引き出す）。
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


JOB = "(address,uint256,address,uint256,uint256,(address,address)[])"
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


def near_rows(rows, block="latest"):
    """担保率が下限に近い番号だけ → [(行, いまの率)]。率の低い順。"""
    r = [num(x) for x in multi([(v, S_PCT + u256(i)) for v, i, _, _ in rows], block)] if rows else []
    return sorted(((row, p) for row, p in zip(rows, r) if p is not None and p <= row[2] + NEAR_PCT), key=lambda x: x[1] - x[0][2])


def look(rows, block="latest"):
    """いま清算できる番号 → [(行, 返す MAI, 受け取る担保)]。"""
    if not rows:
        return []
    r = multi([(v, s + u256(i)) for v, i, _, _ in rows for s in (S_OPEN, S_COST, S_EXTRACT)], block)
    out = []
    for k, row in enumerate(rows):
        a, c, x = (num(y) for y in r[3 * k:3 * k + 3])
        if a and c and x:
            out.append((row, c, x))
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


def paths(a, pools):
    """a → USDC の候補（プールがあるものだけ）。直接か、WETH を通る 2 段。1 つの道は 1 つの売り場で通す（見積もりの契約が売り場ごとなので）。"""
    out = []
    for n, fs in VENUES.items():
        out += [((n, f, USDC),) for f in fs if pool_of(pools, n, f, a, USDC)]
        if a != WETH:
            out += [((n, f, WETH), (n, g, USDC)) for f in fs if pool_of(pools, n, f, a, WETH) for g in fs if pool_of(pools, n, g, WETH, USDC)]
    return out


def packed(a, path):
    out = bytes.fromhex(a[2:])
    for _, f, t in path:
        out += f.to_bytes(3, "big") + bytes.fromhex(t[2:])
    return out


def sell_quotes(pools, tok, amt, block="latest"):
    """売り道 → [(受け取る USDC, 道)]。多い順。"""
    ps = paths(tok, pools)
    r = multi([(QUOTER if p[0][0] == "uni" else SLIP_QUOTER, S_QUOTE + encode(["bytes", "uint256"], [packed(tok, p), amt])) for p in ps], block) if ps else []
    return sorted(((int.from_bytes(d[:32], "big"), p) for p, (ok, d) in zip(ps, r) if ok and len(d) >= 32), reverse=True)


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
    """案 [(回数, 借りる額, 道)]。売り道は 1 回分の担保の見積もりで上位 2 つ。"""
    tok = VAULTS[row[0]]
    q = POOL.submit(sell_quotes, state["pools"], tok, extract, block)
    sizes = flash_sizes(cost, block)
    return [(n, f, hops(tok, p, state["pools"])) for _, p in q.result()[:2] for n, f in sizes]


def take_data(row, rounds, flash, route, min_profit):
    """本番で送るのと同じ calldata。"""
    return S_TAKE + encode([JOB, "uint256"], [(row[0], row[1], VAULTS[row[0]], flash, rounds, route), min_profit])


def dry_override():
    """未デプロイの契約を仮の番地に置く（owner・morpho・usdc・mai・maiPool は slot 0〜4）。"""
    w = lambda x: "0x" + (x if isinstance(x, str) else hex(x))[2:].rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {w(i): w(a) for i, a in enumerate((DRY_OWNER, MORPHO, USDC, MAI, MAI_POOL))}}}


def simulate(row, p, eth_usd, gas_price, block="latest"):
    """案 1 つを本番と同じ形で動かす → 記録の行。取り消しは例外のまま。"""
    n, flash, route = p
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + take_data(row, n, flash, route, 0).hex()}
    est = GAS_POOL.submit(rpc, "eth_estimateGas", [tx, tag(block), dry_override()], 30)
    profit = int(rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), tag(block), dry_override()], 30), 16)
    out = {"vault": row[0], "id": row[1], "rounds": n, "amount": flash, "profit_raw": profit, "profit_usd": round(profit / 1e6, 4)}
    try:
        gas = int(est.result(), 16)
    except Exception:  # noqa: BLE001
        gas, out["gas_guess"] = GAS_FALLBACK, 1
    cost = gas * gas_price / E18 * eth_usd
    out.update({"gas": gas, "gas_usd": round(cost, 4), "net_usd": round(out["profit_usd"] - cost, 4)})
    return out


def best_of(state, row, cost, extract, eth_usd, gas_price, block="latest"):
    """案を全部動かし、純益がいちばん大きいもの → (行, 案)。全部だめなら (None, 最後の理由)。"""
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

def study(state, res, head, eth_usd):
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
                r, why = best_of(state, *op[0], eth_usd, base, blk - 1)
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
    opens = look([r for r, _ in state["near"]])
    eps = state.setdefault("episodes", [])
    now = {f"{r[0]}:{r[1]}" for r, _, _ in opens}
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
    state["near"] = near_rows(state["rows"])
    res["eth_usd"] = round(price.result(), 2)
    res.update({"debts": len(state["rows"]), "ids_all": state["n_all"], "ids_unread": state["n_bad"], "near": len(state["near"]),
                "debt_mai": round(sum(r[3] for r in state["rows"]) / 1e18), "looks": 0,
                "nearest": [{"vault": r[0][:10], "id": r[1], "pct": p, "min": r[2], "debt_mai": round(r[3] / 1e18, 1)} for r, p in state["near"][:5]]})
    while True:
        once(state, res, head)
        res["looks"] += 1
        if res.get("intents"):
            break                              # 依頼が出たら、すぐ送る係に渡す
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


# live/Contract.sol の QiDaoLiquidator（solc 0.8.24、optimize 200）。テストがソースと同じことを確かめる
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610090575f3560e01c80638da5cb5b116100635780638da5cb5b146100ff578063d8fbc83314610111578063e17b6cfb14610124578063e56d6dab14610145578063fa461e3314610158575f80fd5b806331f57072146100945780633e413bee146100a9578063570b2b84146100d95780637a4e4ecf146100ec575b5f80fd5b6100a76100a2366004611076565b61016b565b005b6002546100bc906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6003546100bc906001600160a01b031681565b6100a76100fa3660046110d5565b610636565b5f546100bc906001600160a01b031681565b6001546100bc906001600160a01b031681565b6101376101323660046110ff565b61067b565b6040519081526020016100d0565b6004546100bc906001600160a01b031681565b6100a7610166366004611137565b610a6e565b6001546001600160a01b0316331415806101885750600554600114155b156101a657604051630d84beff60e31b815260040160405180910390fd5b5f806101b483850185611227565b915091505f6101c282610ae7565b6002549091505f906101dd906001600160a01b031688610b55565b60035485519192506101fb916001600160a01b039091169083610d10565b5f5b84608001518110801561028057508451602086015160405163b86f6aef60e01b81526001600160a01b039092169163b86f6aef916102419160040190815260200190565b602060405180830381865afa15801561025c573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102809190611383565b156103ca57845160208601516040516308da541960e11b815260048101919091525f916001600160a01b0316906311b4a83290602401602060405180830381865afa1580156102d1573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102f591906113a9565b905080158061030357508281115b1561030e57506103ca565b6003545f90610325906001600160a01b0316610ae7565b87516020890151604051634a96643560e11b815260048101919091525f60248201529192506001600160a01b03169063952cc86a906044015f604051808303815f87803b158015610374575f80fd5b505af1158015610386573d5f803e3d5ffd5b50506003546103a092506001600160a01b03169050610ae7565b6103aa90826113d4565b6103b490856113d4565b9350826103c0816113e7565b93505050506101fd565b805f036103ea57604051636ef5bcdd60e11b815260040160405180910390fd5b6003548551610403916001600160a01b0316905f610d10565b845f01516001600160a01b031663cf41d6f86040518163ffffffff1660e01b81526004015f604051808303815f87803b15801561043e575f80fd5b505af1158015610450573d5f803e3d5ffd5b505050505f8361045f86610ae7565b61046991906113d4565b905085604001516001600160a01b0316856001600160a01b03161461050a575f6104968760400151610ae7565b6040516367dfd4c960e01b8152600481018490529091506001600160a01b038716906367dfd4c9906024015f604051808303815f87803b1580156104d8575f80fd5b505af11580156104ea573d5f803e3d5ffd5b50505050806104fc8860400151610ae7565b61050691906113d4565b9150505b61051d8660a00151876040015183610e05565b655af3107a400083111561054757600354610541906001600160a01b031684610b55565b50610566565b821561056657600354610566906001600160a01b031661dead85611002565b6002545f9061057d906001600160a01b0316610ae7565b9050898110156105af5760405163ba0e3cc360e01b815260048101829052602481018b90526044015b60405180910390fd5b6002546001546105cc916001600160a01b0390811691168c610d10565b865f01516001600160a01b03167f844e178db599da092cfec2da2397c4fe01d854c530b34468715e9cd9afeedf698860200151858d8561060c91906113d4565b6040805193845260208401929092529082015260600160405180910390a250505050505050505050565b5f546001600160a01b03163314610660576040516330cd747160e01b815260040160405180910390fd5b5f546106779083906001600160a01b031683611002565b5050565b5f80546001600160a01b031633146106a6576040516330cd747160e01b815260040160405180910390fd5b600554156106c757604051633ef3337560e01b815260040160405180910390fd5b5f6106d560a08501856113ff565b9150508015806106e55750600381115b8061074257506002546001600160a01b031661070460a08601866113ff565b61070f6001856113d4565b81811061071e5761071e611445565b90506040020160200160208101906107369190611459565b6001600160a01b031614155b8061076f57506002546001600160a01b03166107646060860160408701611459565b6001600160a01b0316145b8061079c57506003546001600160a01b03166107916060860160408701611459565b6001600160a01b0316145b156107ba5760405163c4c321d160e01b815260040160405180910390fd5b60016005555f6107cd6020860186611459565b6001600160a01b031663d8dfeb456040518163ffffffff1660e01b8152600401602060405180830381865afa158015610808573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082c9190611474565b6002549091505f90610846906001600160a01b0316610ae7565b6003549091505f90610860906001600160a01b0316610ae7565b90505f61086c84610ae7565b90505f61088761088260608b0160408c01611459565b610ae7565b6001546002546040519293506001600160a01b039182169263e0232b42929091169060608d0135906108bf908e908b906020016114ee565b6040516020818303038152906040526040518463ffffffff1660e01b81526004016108ec939291906115db565b5f604051808303815f87803b158015610903575f80fd5b505af1158015610915573d5f803e3d5ffd5b50506002545f925061093091506001600160a01b0316610ae7565b905084811161093f575f610949565b61094985826113d4565b975088881080610957575087155b1561097f5760405163c7cdcdad60e01b815260048101899052602481018a90526044016105a6565b6003548490610996906001600160a01b0316610ae7565b11156109e6576003546001600160a01b0316846109b282610ae7565b6109bc91906113d4565b604051634f6f40a360e01b81526001600160a01b03909216600483015260248201526044016105a6565b826109f087610ae7565b1115610a015785836109b288610ae7565b81610a1561088260608d0160408e01611459565b1115610a3f57610a2b60608b0160408c01611459565b826109b261088260608e0160408f01611459565b5f60058190556002549054610a61916001600160a01b03908116911683611002565b5050505050505092915050565b6006546001600160a01b031633141580610a9157506006546001600160a01b0316155b80610a9f5750600554600114155b15610abd57604051630d84beff60e31b815260040160405180910390fd5b600754610ae1906001600160a01b0316335f8713610adb5785611002565b86611002565b50505050565b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610b2b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b4f91906113a9565b92915050565b6002545f9081906001600160a01b03858116911614610b7f576002546001600160a01b0316610b8c565b6003546001600160a01b03165b600480546040516378a051ad60e11b81529182018690526001600160a01b0387811660248401529293505f92169063f140a35a90604401602060405180830381865afa158015610bde573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c0291906113a9565b9050805f03610c2d5760405163ba0e3cc360e01b81525f6004820152600160248201526044016105a6565b5f610c3783610ae7565b600454909150610c529087906001600160a01b031687611002565b5f80846001600160a01b0316886001600160a01b031610610c7457835f610c77565b5f845b6004805460405163022c0d9f60e01b815291820184905260248201839052306044830152608060648301525f60848301529294509092506001600160a01b039091169063022c0d9f9060a4015f604051808303815f87803b158015610cda575f80fd5b505af1158015610cec573d5f803e3d5ffd5b5050505082610cfa86610ae7565b610d0491906113d4565b98975050505050505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063095ea7b3906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b038381831617835250505050604051610d749190611623565b5f604051808303815f865af19150503d805f8114610dad576040519150601f19603f3d011682016040523d82523d5f602084013e610db2565b606091505b5091509150811580610de05750805115801590610de0575080806020019051810190610dde9190611383565b155b15610dfe57604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b5f5b8351811015610ae1575f848281518110610e2357610e23611445565b6020026020010151602001519050825f1480610e505750836001600160a01b0316816001600160a01b0316145b15610e6e5760405163c4c321d160e01b815260040160405180910390fd5b5f610e7882610ae7565b90505f826001600160a01b0316866001600160a01b0316109050868481518110610ea457610ea4611445565b602090810291909101015151600680546001600160a01b03199081166001600160a01b0393841617909155600780549091169188169190911790558651879085908110610ef357610ef3611445565b60200260200101515f01516001600160a01b031663128acb0830838885610f2e5773fffd8963efd1fc6a506488495d951d5263988d25610f35565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610f9c573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610fc0919061163e565b5050600680546001600160a01b031990811690915560078054909116905581610fe884610ae7565b610ff291906113d4565b9295509193505050600101610e07565b6040516001600160a01b038381166024830152604482018390525f91829186169063a9059cbb90606401610d3b565b5f8083601f840112611041575f80fd5b50813567ffffffffffffffff811115611058575f80fd5b60208301915083602082850101111561106f575f80fd5b9250929050565b5f805f60408486031215611088575f80fd5b83359250602084013567ffffffffffffffff8111156110a5575f80fd5b6110b186828701611031565b9497909650939450505050565b6001600160a01b03811681146110d2575f80fd5b50565b5f80604083850312156110e6575f80fd5b82356110f1816110be565b946020939093013593505050565b5f8060408385031215611110575f80fd5b823567ffffffffffffffff811115611126575f80fd5b830160c081860312156110f1575f80fd5b5f805f806060858703121561114a575f80fd5b8435935060208501359250604085013567ffffffffffffffff81111561116e575f80fd5b61117a87828801611031565b95989497509550505050565b634e487b7160e01b5f52604160045260245ffd5b60405160c0810167ffffffffffffffff811182821017156111bd576111bd611186565b60405290565b6040805190810167ffffffffffffffff811182821017156111bd576111bd611186565b604051601f8201601f1916810167ffffffffffffffff8111828210171561120f5761120f611186565b604052919050565b8035611222816110be565b919050565b5f806040808486031215611239575f80fd5b833567ffffffffffffffff80821115611250575f80fd5b9085019060c08288031215611263575f80fd5b61126b61119a565b8235611276816110be565b8152602083810135818301526040840135611290816110be565b80604084015250606084013560608301526080840135608083015260a0840135838111156112bc575f80fd5b80850194505088601f8501126112d0575f80fd5b8335838111156112e2576112e2611186565b6112f0828260051b016111e6565b818152828101945060069190911b85018201908a82111561130f575f80fd5b948201945b8186101561135f5786868c03121561132a575f80fd5b6113326111c3565b863561133d816110be565b81528684013561134c816110be565b8185015285529486019493820193611314565b8060a08501525050819650611375818901611217565b955050505050509250929050565b5f60208284031215611393575f80fd5b815180151581146113a2575f80fd5b9392505050565b5f602082840312156113b9575f80fd5b5051919050565b634e487b7160e01b5f52601160045260245ffd5b81810381811115610b4f57610b4f6113c0565b5f600182016113f8576113f86113c0565b5060010190565b5f808335601e19843603018112611414575f80fd5b83018035915067ffffffffffffffff82111561142e575f80fd5b6020019150600681901b360382131561106f575f80fd5b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611469575f80fd5b81356113a2816110be565b5f60208284031215611484575f80fd5b81516113a2816110be565b8183525f60208085019450825f5b858110156114e35781356114b0816110be565b6001600160a01b03908116885282840135906114cb826110be565b1687840152604096870196919091019060010161149d565b509495945050505050565b604081525f83356114fe816110be565b6001600160a01b039081166040848101919091526020860135606085015285013590611529826110be565b80821660808501525050606084013560a0830152608084013560c083015260a0840135601e1985360301811261155d575f80fd5b840160208101903567ffffffffffffffff811115611579575f80fd5b8060061b360382131561158a575f80fd5b60c060e08501526115a06101008501828461148f565b925050506113a260208301846001600160a01b03169052565b5f5b838110156115d35781810151838201526020016115bb565b50505f910152565b60018060a01b0384168152826020820152606060408201525f825180606084015261160d8160808501602087016115b9565b601f01601f191691909101608001949350505050565b5f82516116348184602087016115b9565b9190910192915050565b5f806040838503121561164f575f80fd5b50508051602090910151909290915056fea2646970667358221220a1d3f0dd5b1c994cb7b39a73a11edecb6cdda5988b0952d18c03eeca6d18ba9164736f6c63430008180033"
