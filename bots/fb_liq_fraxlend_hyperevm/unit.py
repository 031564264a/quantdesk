"""fb_liq_fraxlend_hyperevm：HyperEVM の HyperLend の Fraxlend 型の貸し借り（担保 WHLP・借入 USD₮0）で、利息だけで割れる清算を取る単位。paper。

作り手：builder-pc（Claude Opus 5.6、2026-12-23）。鍵なし・送信なし。送るのは live/ai_live.py だけ。
根拠：notes/earners/2026-12-23-hyperevm-whlp-fraxlend-interest.md。貸し借りの契約は 0x06fd9d03b3d0f18e4919919b72d30c582f0a97e5。
まねた相手（どちらも元手なし：Morpho で USD₮0 を借りる → liquidate(持ち分, 期限, 借り手) → WHLP を DEX で売る → 返す）：
  0xefd516e9653bc000aeee3ba1cce06ad388ff7340 → 0x0cc2694008f3a9034138d195a0588fe6b028e835
    0xf1fb0dd74661d78d01bc0cd4644ee46ba4c7c2eb57979a42570d0bad2a14522e（ブロック 54608830、+45.63 USD₮0、Curve に 3 回に分けて売った）
  0x7740e8519184a498c9fc930841f8bfd07d5376cf → 0xded53f82652fced332a252932f3918c7a9cabf87
    0xe0fcb628d0fc0154584ac2c2fa4f05fb5dc7f737b6fb516ba2526c00765fcde7（ブロック 53444513、+1.26 USD₮0、v3 型のプールに売った）
しくみ：利率が年 8 割前後なので、値段が動かなくても借金の割合が 83% に届く。契約は割合を 10 万分の 1 で切り捨てて比べるので、0.83001 に届くまで割れない。
  割れる時刻は、借金・担保・利率から前もって計算できる（eta）。割れたかは計算で決めず、liquidate(0, 期限, 借り手) が通るかで決める。
やること：借り手を記録（BorrowAsset・AddCollateral）から集める → 借り手ごとの eta → 近い人がいる間だけ 1 回の中で新しいブロックを見続ける
  → 割れたら、売り場（Curve の USD₮0・Curve の USDHL → USD₮0・v3 型）の深さから返す量と分け方を決める → 本番と同じ calldata を eth_call → ガスを引いてプラスなら依頼を出す。
  取られた清算は 1 つ前のブロックの状態で再現し（replay）、先に見えていたか（race）を記録する。
弱い所：相手は 2 件とも、割れた最初か次のブロックで取っている。30 秒おきの単位と送る係では、同時の取り合いに負ける見込みが高い（race_cum で測る）。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_fraxlend_hyperevm"
CHAIN = "hyperevm"
RELAY = "http://127.0.0.1:8545/paper/hyperevm"

PAIR = "0x06fd9d03b3d0f18e4919919b72d30c582f0a97e5"
LENDER = "0x68e37de8d93d3496ae143f2e900490f6280c57cd"        # Morpho Blue（12-23 に USD₮0 約 136 万。手数料 0）
WHLP = "0x1359b05241ca5076c9f59605214f4f84114c0de8"          # 担保（6 桁）
USDT0 = "0xb8ce59fc3717ada4c02eadf9682a9e934f625ebb"         # 借入（6 桁）
USDHL = "0xb50a96253abdf803d85efcdce07ad8becbc52bd5"         # 途中の通貨（6 桁）
USDC = "0xb88339cb7199b77e23db6e890353e22632ba630f"          # 利益の通貨（6 桁）
CASH = {USDC: 6}
CURVE = "0xb0bf227bb447512ddbb45c28ccbe644bb15a4d83"         # Curve（0 WHLP・1 USD₮0・2 USDHL）
V3 = "0xf0a655ec6d78c8744f381b145a2a96a7d0f5f303"            # WHLP/USD₮0 の v3 型（0.05%）。WHLP が token0
HL_POOL = "0xfcbed58ed3eb9aa1072d4190c0bfb05c7410975c"       # USDHL/USD₮0 の v3 型（0.01%）。USDHL が token0
OUT_POOL = "0x94291bea4c3ac9dbe81615083bb9a028722eebec"      # USD₮0/USDC の v3 型（0.01%）
HYPE_POOL = "0xbd19e19e4b70eb7f248695a42208bc1edbbfb57d"     # WHYPE/USD₮0 の v3 型（0.05%）。WHYPE が token0。ガス代をドルに直すため
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
SEEDS = ()                                                   # 前もって分かっている借り手

DRY_ADDR = "0x00000000000000000000000000000000000fb1ca"      # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"
E18, Q96 = 10 ** 18, 2 ** 96
LTV_ONE, LIQ_ONE = 100_000, 100_000
MIN_NET_USD = 0.05
MIN_DEBT = 10 ** 6                                           # 1 USD₮0 より小さい借金は見ない
GAS_FALLBACK, SIM_GAS = 1_300_000, 2_900_000                 # 相手の受領書は 49 万・83 万ガス。1 ブロックの上限が 300 万
NEAR_PCT = 0.0003                                            # 割れる手前のこの幅から liquidate(0) で聞く
HOT_SEC = 75                                                 # 割れる見込みがこの秒数の中なら、1 回の中で新しいブロックを見続ける
WATCH_SEC = 22
RESEND_BLOCKS = 30                                           # 約 30 秒（1 ブロック 約 1 秒）
LOG_CHUNK, MIN_CHUNK = 5000, 500
BACK_SEC, BACK_CALLS, COVER_OK = 8, 20, 0.995                # さかのぼりは 1 回にこれだけ。借金の持ち分の 99.5% の持ち主が分かったら止める
SEEK_LOGS, SEEK_MIN = 1000, 100                              # 変わり目をこの幅まで絞ったら記録を読む。続けて断られたら SEEK_MIN まで狭める（12-27）
ZERO_WAIT = 600                                              # 残高が空だった所（契約ができる前か、読めなかっただけ）を聞き直すまでの秒数（12-27）
SLICES, MAX_SELL = 60, 4_000 * 10 ** 6                       # 分け方を決める刻み。売り場の残りは合わせて約 2,700 ドルなので、4,000 WHLP より先は見ない
SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


STEP = "(address,bool,int128,int128,address)"
JOB = f"(address,address,uint128,uint256,(uint256,{STEP}[])[],{STEP})"
S_TAKE = sel(f"take({JOB},uint256)")
S_AGG = sel("aggregate3((address,bool,bytes)[])")
S_LIQ = sel("liquidate(uint128,uint256,address)")
S_SHARES, S_COLL = sel("userBorrowShares(address)"), sel("userCollateralBalance(address)")
T_LIQ = "0x" + kec(b"Liquidate(address,uint256,uint256,uint256,uint256,uint256,uint256)").hex()
T_BORROW = "0x" + kec(b"BorrowAsset(address,address,uint256,uint256)").hex()
T_ADDCOL = "0x" + kec(b"AddCollateral(address,address,uint256)").hex()


class RpcError(RuntimeError):
    def __init__(self, err):
        super().__init__(json.dumps(err)[:300])
        self.err = err if isinstance(err, dict) else {}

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
           sel("Leftover(address,uint256)"): "sim_revert_route", sel("BadRoute()"): "sim_revert_route", sel("BorrowerSolvent()"): "same_state"}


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
    """[(番地, bytes)] → [(成否, 戻り値)]。"""
    data = S_AGG + encode(["(address,bool,bytes)[]"], [[(a, True, bytes(d)) for a, d in calls]])
    raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex(), "gas": hex(SIM_GAS)}, tag(block)], 30)
    if raw == "0x":                                     # まとめ読みの契約ができる前のブロック
        return [(False, b"")] * len(calls)
    return [(ok, bytes(b)) for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]


def people(state, block="latest"):
    """市場と借り手の今 → (市場, [[番地, 持ち分, 借金, 担保, 割合（10 万分の 1）, 割れるまでの秒]])。割れるまでが短い順。"""
    who = state["who"]
    head = multi([(PAIR, sel("updateExchangeRate()")), (PAIR, sel("previewAddInterest()")), (PAIR, sel("maxLTV()"))], block)
    if not all(ok for ok, _ in head) or len(head[1][1]) < 12 * 32:
        raise RuntimeError("貸し借りの契約が読めない")
    v = head[1][1]
    mk = {"ex": num(head[0][1], 2), "rate": num(v, 6), "tb": num(v, 10), "ts": num(v, 11), "max": num(head[2][1])}
    rows = []
    for k in range(0, len(who), 100):
        part = who[k:k + 100]
        r = multi([(PAIR, S_SHARES + pad(a)) for a in part] + [(PAIR, S_COLL + pad(a)) for a in part], block)
        if not all(ok for ok, _ in r):
            raise RuntimeError("借り手が読めない")
        for a, (_, s), (_, c) in zip(part, r, r[len(part):]):
            rows.append(standing(mk, a, num(s), num(c)))
    return mk, sorted(rows, key=lambda x: x[5])


def owed(mk, shares):
    """持ち分 → 借金（切り上げ。契約と同じ）。"""
    return -(-shares * mk["tb"] // mk["ts"]) if mk["ts"] else 0


def standing(mk, who, shares, coll):
    debt = owed(mk, shares)
    if debt < MIN_DEBT:
        return [who, shares, debt, coll, 0, 10 ** 12]
    if not coll:
        return [who, shares, debt, coll, 10 ** 9, 10 ** 12]       # 担保が無い不良債権。取れるものは無い
    ltv = debt * mk["ex"] // E18 * LTV_ONE // coll
    # 割合が「上限 + 1」に届く借金の額まで、利息（1 秒ごとの単利）で何秒か
    need = (mk["max"] + 1) * coll * E18 // (LTV_ONE * mk["ex"]) + 1
    eta = 0 if ltv > mk["max"] else 10 ** 12 if not mk["rate"] else max(1, (need - debt) * E18 // (debt * mk["rate"]))
    return [who, shares, debt, coll, ltv, int(eta)]


def liquidatable(addrs, block="latest"):
    """liquidate(0, 期限, 借り手) が通る人。持ち分 0 なので、お金も承認も要らない。"""
    if not addrs:
        return []
    out = []
    for k in range(0, len(addrs), 8):
        part = addrs[k:k + 8]
        r = multi([(PAIR, S_LIQ + word(0) + word(2 ** 64) + pad(a)) for a in part], block)
        out += [a for a, (ok, b) in zip(part, r) if ok and len(b) >= 32]
    return out


# ---------- 売り場 ----------

def venues(block="latest"):
    calls = [(CURVE, sel("balances(uint256)") + word(i)) for i in range(3)] + \
            [(CURVE, sel(s)) for s in ("stored_rates()", "A_precise()", "fee()", "offpeg_fee_multiplier()", "admin_fee()")] + \
            [(V3, sel("slot0()")), (V3, sel("liquidity()")), (HL_POOL, sel("slot0()")), (HYPE_POOL, sel("slot0()")), (USDT0, sel("balanceOf(address)") + pad(V3)),
             (PAIR, sel("dirtyLiquidationFee()")), (PAIR, sel("cleanLiquidationFee()")), (PAIR, sel("protocolLiquidationFee()"))]
    r = multi(calls, block)
    if not all(ok for ok, _ in r):
        raise RuntimeError("売り場が読めない")
    b = [x for _, x in r]
    rates = [num(b[3], 2 + i) for i in range(num(b[3], 1))]
    hype = (num(b[11]) / Q96) ** 2 * 1e12
    if len(rates) != 3 or not 1 < hype < 10_000:
        raise RuntimeError("値段が読めない")
    return {"bal": [num(x) for x in b[:3]], "rates": rates, "amp": num(b[4]), "fee": num(b[5]), "offpeg": num(b[6]), "admin": num(b[7]),
            "sqrt": num(b[8]), "liq": num(b[9]), "hl": (num(b[10]) / Q96) ** 2 * 0.9999, "hype_usd": hype, "v3_out": num(b[12]),
            "dirty": num(b[13]), "clean": num(b[14]), "proto": num(b[15])}


def curve_d(xp, amp):
    s = sum(xp)
    d, ann, n = s, amp * len(xp), len(xp)
    for _ in range(255):
        dp = d
        for x in xp:
            dp = dp * d // x
        dp //= n ** n
        prev = d
        d = (ann * s // 100 + dp * n) * d // ((ann - 100) * d // 100 + (n + 1) * dp)
        if abs(d - prev) <= 1:
            break
    return d


def curve_y(i, j, x, xp, amp, d):
    n = len(xp)
    c, s, ann = d, 0, amp * n
    for k in range(n):
        if k == j:
            continue
        v = x if k == i else xp[k]
        s += v
        c = c * d // (v * n)
    c = c * d * 100 // (ann * n)
    b = s + d * 100 // ann
    y = d
    for _ in range(255):
        prev = y
        y = (y * y + c) // (2 * y + b - d)
        if abs(y - prev) <= 1:
            break
    return y


def curve_sell(m, bal, j, dx):
    """WHLP を dx 売って通貨 j を受け取る量と、その後の残り（Curve の StableSwap-NG の get_dy と同じ式）。"""
    if dx <= 0:
        return 0, bal
    xp = [b * r // E18 for b, r in zip(bal, m["rates"])]
    x = xp[0] + dx * m["rates"][0] // E18
    y = curve_y(0, j, x, xp, m["amp"], curve_d(xp, m["amp"]))
    gross = xp[j] - y - 1
    xi, xj = (xp[0] + x) // 2, (xp[j] + y) // 2
    fee = m["fee"] if m["offpeg"] <= 10 ** 10 else m["offpeg"] * m["fee"] // ((m["offpeg"] - 10 ** 10) * 4 * xi * xj // (xi + xj) ** 2 + 10 ** 10)
    cut = gross * fee // 10 ** 10
    out = (gross - cut) * E18 // m["rates"][j]
    after = list(bal)
    after[0] += dx
    after[j] -= out + cut * m["admin"] // 10 ** 10 * E18 // m["rates"][j]
    return out, after


def v3_sell(m, dx):
    """v3 型で WHLP を dx 売って受け取る USD₮0（いまの流動性がずっと続くとみなす目安）。残りを超えたら 0。"""
    if not m["liq"] or dx <= 0:
        return 0
    s = m["sqrt"] / Q96
    after = 1 / (1 / s + dx * 0.9995 / m["liq"])
    out = int(m["liq"] * (s - after))
    return out if out < m["v3_out"] * 0.9 else 0


def split(m, total):
    """担保を刻んで、1 刻みごとにいちばん高く売れる道へ足す → [(売った量の合計, 受け取る USD₮0, (Curve→USD₮0, Curve→USDHL→USD₮0, v3 型))]。"""
    unit = max(1, min(total, MAX_SELL) // SLICES)
    bal, sold, got, v3_got, out = m["bal"], [0, 0, 0], 0.0, 0, []
    for _ in range(SLICES):
        a, ba = curve_sell(m, bal, 1, unit)
        h, bh = curve_sell(m, bal, 2, unit)
        v = v3_sell(m, sold[2] + unit)
        gain = (a, h * m["hl"], v - v3_got)
        k = max(range(3), key=lambda i: gain[i])
        if gain[k] <= 0:
            break
        sold[k] += unit
        got += gain[k]
        if k == 2:
            v3_got = v
        else:
            bal = ba if k == 0 else bh
        out.append((sum(sold), got, tuple(sold)))
    return out


# ---------- 案 ----------

def seized(mk, m, debt, coll):
    """借金 debt を返して受け取る担保（貸し手側の取り分を引いた後）。"""
    base = debt * mk["ex"] // E18
    want = base * (LIQ_ONE + m["clean"]) // LIQ_ONE
    if want < coll:
        want = base * (LIQ_ONE + m["dirty"]) // LIQ_ONE
    want = min(want, coll)
    return want - want * m["proto"] // LIQ_ONE


def plans(mk, m, row):
    """借り手 1 人 → [(見込みの利益, 返す持ち分, 返す額, 道ごとの量)]。いちばん良い大きさと、それより小さい控え。"""
    _, shares, debt, coll = row[:4]
    if not debt or not coll:
        return []
    full = seized(mk, m, debt, coll)
    cand = []
    for got, usd, legs in split(m, full):
        part = min(shares, shares * got // full + 1) if got < full * 0.999 else shares
        pay = owed(mk, part)
        cand.append((usd - pay, part, pay, legs))
    if not cand:
        return []
    best = max(range(len(cand)), key=lambda i: cand[i][0])
    return [cand[i] for i in dict.fromkeys([best, best * 3 // 5, best // 4])]


def step_of(pool, curve, j, out):
    return (pool, curve, 0, j, out)


LEGS = ((step_of(CURVE, True, 1, USDT0),), (step_of(CURVE, True, 2, USDHL), step_of(HL_POOL, False, 0, USDT0)), (step_of(V3, False, 0, USDT0),))


def take_data(who, plan, min_profit):
    """本番で送るのと同じ calldata。最後の道は残り全部を売るので、量のいちばん多い道を最後に置く。"""
    _, part, pay, amounts = plan
    legs = sorted((a, LEGS[k]) for k, a in enumerate(amounts) if a)
    return S_TAKE + encode([JOB, "uint256"], [(PAIR, who, part, pay * 1001 // 1000 + 1000, [(a, list(s)) for a, s in legs], step_of(OUT_POOL, False, 0, USDC)),
                                              min_profit])


def dry_override():
    """未デプロイの契約を仮の番地に置く（owner・lender・payoutToken は slot 0〜2）。"""
    w = lambda x: "0x" + (x if isinstance(x, str) else hex(x))[2:].rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {w(0): w(DRY_OWNER), w(1): w(LENDER), w(2): w(USDC)}}}


def simulate(who, plan, hype_usd, gas_price, block="latest"):
    """案 1 つを本番と同じ形で動かす → 記録の行。取り消しは例外のまま。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + take_data(who, plan, 0).hex(), "gas": hex(SIM_GAS)}
    profit = int(rpc("eth_call", [tx, tag(block), dry_override()], 30), 16)
    row = {"who": who, "repay": round(plan[2] / 1e6, 2), "profit_raw": profit, "profit_usd": round(profit / 1e6, 4)}
    try:
        gas = int(rpc("eth_estimateGas", [tx, tag(block), dry_override()], 30), 16)
    except Exception:  # noqa: BLE001
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    cost = gas * gas_price / E18 * hype_usd
    row.update({"gas": gas, "cost_raw": int(cost * 1e6), "gas_usd": round(cost, 5), "net_usd": round(profit / 1e6 - cost, 4)})
    return row


def best_of(mk, m, row, gas_price, block="latest"):
    """大きい案から順に試し、最初に通ったもの → (行, 案)。全部だめなら (None, 最後の理由)。"""
    why = "no_route"
    for p in plans(mk, m, row):
        if p[0] <= 0:
            why = "sim_negative"
            continue
        try:
            return simulate(row[0], p, m["hype_usd"], gas_price, block), p
        except RpcError as e:
            why = classify(e)
            if why == "same_state":
                break
    return None, why


def min_profit_for(row):
    """契約に渡す最低利益（USDC）：見込みの半分と、ガス代の 1.5 倍の大きい方（見込みは超えない）。"""
    return min(max(row["profit_raw"] // 2, row["cost_raw"] * 3 // 2), row["profit_raw"])


# ---------- 記録から借り手と、取られた清算を読む ----------

def read_logs(state, res, frm, to):
    """借りた人・担保を足した人を一覧に足し、清算の記録を返す。断られたら None（幅を半分にする）。"""
    try:
        logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": PAIR, "topics": [[T_BORROW, T_ADDCOL, T_LIQ]]}], 30) or []
    except Exception as e:  # noqa: BLE001
        kind = rpc_kind(e)
        fail(res, kind, "logs:" + str(e)[:120])
        state["chunk"] = max(MIN_CHUNK, state.get("chunk", LOG_CHUNK) // 2)
        return None
    if "chunk" in state:
        state["chunk"] = min(LOG_CHUNK, state["chunk"] + MIN_CHUNK)      # 一度断られて狭めた幅は、通るたびに戻す
    known, liqs = set(state["who"]), []
    for lg in logs:
        t = lg["topics"]
        a = "0x" + (t[2] if t[0] == T_ADDCOL else t[1])[-40:].lower()      # AddCollateral は (送り主, 借り手)、ほかは 1 番目が借り手
        if a not in known:
            known.add(a)
            state["who"].append(a)
        if t[0] == T_LIQ:
            liqs.append(lg)
    return liqs


def book(block):
    """そのブロックの（借金の持ち分の合計, 担保の合計）。だれかが借りる・返す・担保を動かすと変わる。契約ができる前（どちらも空）は (0, 0)。"""
    r = multi([(PAIR, sel("totalBorrow()")), (PAIR, sel("totalCollateral()"))], block)
    if len(r[0][1]) >= 64 and len(r[1][1]) >= 32:
        return [num(r[0][1], 1), num(r[1][1])]
    if r[0][1] or r[1][1]:                                  # 12-27：片方だけ・途中までの答えは 0 とみなさない
        raise RuntimeError("過去の残高が読めない")
    return [0, 0]


def look_back(state, res, tip):
    """新しい方からさかのぼって借り手を集める。持ち分の合計が、契約の合計の 99.5% に届いたら止める。
    記録を端から全部読むと約 4,400 万ブロックあって終わらない（12-23 のサーバーで 14 回に 3.2 万ブロック）。
    合計が変わった所だけを二分して探し、その狭い範囲の記録だけを読む。state["seek"] = {hi, sig, lo, step}：hi より上は調べ終わり。lo があれば (lo, hi] の中で変わっている。"""
    t0 = time.time()
    sk = state.setdefault("seek", {"hi": tip, "sig": None, "lo": None, "step": 50_000})
    for _ in range(BACK_CALLS):
        if state.get("cover", 0) >= COVER_OK or time.time() - t0 > BACK_SEC or sk["hi"] <= 0:
            return
        if sk["sig"] == [0, 0]:                             # 契約ができる前まで来た。12-27：読めなかっただけのこともあるので、終わりと決めずに間をおいて同じ所を聞き直す
            if t0 - sk.get("zero_t", 0) < ZERO_WAIT:
                return
            sk["sig"] = None
        try:
            if sk["sig"] is None:
                sk["sig"], sk["zero_t"] = book(sk["hi"]), t0
            elif sk["lo"] is None:                          # 変わっていない間は、幅を倍にして下る
                b = max(0, sk["hi"] - sk["step"])
                s = book(b)
                if s == sk["sig"]:
                    sk.update({"hi": b, "step": min(sk["step"] * 2, 4_000_000)})
                else:
                    sk["lo"] = b
            elif sk["hi"] - sk["lo"] > sk.get("span", SEEK_LOGS):      # 新しい方の変わり目へ寄せる
                b = (sk["hi"] + sk["lo"]) // 2
                s = book(b)
                sk["hi" if s == sk["sig"] else "lo"] = b
            else:
                if read_logs(state, res, sk["lo"] + 1, sk["hi"]) is None:
                    if sk.get("refused"):                   # 12-27：同じ幅が続けて断られたら半分にして、もう一度寄せる（前は 1000 のまま同じ所を聞き続けた）
                        sk["span"] = max(SEEK_MIN, (sk["hi"] - sk["lo"]) // 2)
                    sk["refused"] = 1
                    return
                state["found"] = state.get("found", 0) + 1
                sk.update({"hi": sk["lo"], "sig": None, "lo": None, "step": 4 * SEEK_LOGS, "refused": 0})
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "seek:" + str(e)[:120])
            return


def study(state, res, head):
    """新しい記録：借り手を足し、取られた清算を 1 つ前のブロックの状態で再現して、先に見えていたかを残す。"""
    tip = head - 1
    state.setdefault("fwd", max(0, tip - 900))
    frm, to = state["fwd"], min(tip, state["fwd"] + state.get("chunk", LOG_CHUNK) - 1)
    if frm > to:
        return
    logs = read_logs(state, res, frm, to)
    if logs is None:
        return
    state["fwd"] = to + 1
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    rep = state.setdefault("replay_cum", {})
    for lg in logs:
        who, blk, d = "0x" + lg["topics"][1][-40:].lower(), int(lg["blockNumber"], 16), bytes.fromhex(lg["data"][2:])
        row = {"block": blk, "tx": lg["transactionHash"], "who": who, "repay": round(num(d, 2) / 1e6, 2), "index": int(lg.get("transactionIndex", "0x0"), 16)}
        seen = [e for e in state.get("episodes", []) if e["who"] == who and e["block"] < blk <= e.get("gone_block", blk) + 1]
        race = "won_race" if seen else "lost_race" if state.get("first_block", head) < blk else "unknown"
        if num(d, 2) < MIN_DEBT:
            row["result"] = "dust"             # 塵は競争に数えない
        else:
            cum[race] += 1
            row["race"] = race
            if race == "lost_race":
                fail(res, "race_lost")
            try:
                if not liquidatable([who], blk - 1):
                    row["result"] = "same_block"        # 1 つ前のブロックではまだ清算できなかった
                else:
                    mk, rows = people({"who": [who]}, blk - 1)
                    base = int(rpc("eth_getBlockByNumber", [hex(blk), False])["baseFeePerGas"], 16)
                    r, why = best_of(mk, venues(blk - 1), rows[0], base, blk - 1)
                    row["result"] = ("positive" if r["net_usd"] > 0 else "negative") if r else why
                    if r:
                        row["net_usd"] = r["net_usd"]
            except Exception as e:  # noqa: BLE001
                row["result"] = rpc_kind(e)
        rep[row["result"]] = rep.get(row["result"], 0) + 1
        state["takes"] = (state.get("takes") or [])[-19:] + [row]


# ---------- 1 回 ----------

def once(state, res, head):
    """1 ブロック分を見る。割れる見込みがいちばん近い人までの秒数を返す。"""
    t0 = time.time()
    mk, rows = people(state)
    live = [r for r in rows if r[2] >= MIN_DEBT]
    state["cover"] = round(sum(r[1] for r in rows) / mk["ts"], 5) if mk["ts"] else 1.0
    state["who"] = [r[0] for r in live] + [r[0] for r in rows if r[2] < MIN_DEBT][:200]      # 借金の無い人は 200 人まで覚えておく（また借りれば記録で戻る）
    ask = [r for r in live if r[3] and r[4] >= mk["max"] * (1 - NEAR_PCT)]
    ok = set(liquidatable([r[0] for r in ask]))
    opens = sorted([r for r in ask if r[0] in ok], key=lambda r: -r[2])
    eps = state.setdefault("episodes", [])
    for e in eps:
        if "gone_block" not in e and e["who"] not in ok:
            e["gone_block"] = head
    res.update({"head": head, "debtors": len(live), "debt_usdt0": round(mk["tb"] / 1e6, 1), "cover": state["cover"], "apr": round(mk["rate"] * 31_536_000 / E18, 4),
                "open_now": len(opens), "near": [[r[0], round(r[2] / 1e6, 2), r[4], r[5]] for r in live[:5]]})
    positive = 0
    if opens:
        m = venues()
        gas_price = int(rpc("eth_gasPrice", []), 16)
        res["hype_usd"] = round(m["hype_usd"], 2)
    for r in opens[:4]:
        res["opportunities"] += 1
        row, p = best_of(mk, m, r, gas_price)
        if row is None:
            fail(res, p)
            continue
        if not res.get("candidate") or row["net_usd"] > res["candidate"]["net_usd"]:
            res["candidate"] = row
        if row["net_usd"] < MIN_NET_USD:
            fail(res, "sim_negative" if row["net_usd"] <= 0 else "dust_skipped")
            continue
        positive += 1
        ep = next((e for e in eps if e["who"] == r[0] and "gone_block" not in e), None)
        # 同じ機会は、利益が 1 割以上増えるか RESEND_BLOCKS たつまで出し直さない（重なるとリバートのガス代になる）
        if ep is None or row["net_usd"] > 1.1 * ep["sent_net"] or head - ep["sent_block"] >= RESEND_BLOCKS:
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"HyperLend の Fraxlend 型の清算 {r[0][:10]} 返済 {row['repay']} 純益 {row['net_usd']:.2f} ドル",
                                                  "data": "0x" + take_data(r[0], p, min_profit_for(row)).hex()})
            if ep:
                ep.update({"sent_net": row["net_usd"], "sent_block": head})
        if ep is None:                         # 続いている同じ機会は 1 回だけ数える
            eps.append({"who": r[0], "block": head, "net_usd": row["net_usd"], "sent_net": row["net_usd"], "sent_block": head})
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + row["net_usd"], 4)
    if not opens:
        fail(res, "no_opportunity")
    state["episodes"] = [e for e in eps if "gone_block" not in e or head - e["gone_block"] < 5000][-60:]
    res.update({"sim_positive_now": positive, "decide_sec": round(time.time() - t0, 2)})
    return min([r[5] for r in live if r[3]], default=10 ** 12)


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    state.setdefault("first_block", head)
    state["who"] = list(dict.fromkeys(state.get("who", []) + [a.lower() for a in SEEDS]))
    res["looks"] = 0
    while True:
        eta = once(state, res, head)
        res["looks"] += 1
        if res.get("intents") or eta > HOT_SEC:
            break                              # 依頼が出たらすぐ渡す。近い人がいない静かな時は 1 回だけ見る
        new = head
        while time.time() - t0 < WATCH_SEC and new == head:
            time.sleep(0.4)
            new = int(rpc("eth_blockNumber", []), 16)
        if new == head:
            break
        head = new
    if not res.get("intents"):
        study(state, res, head)
        if eta > HOT_SEC:
            look_back(state, res, state["first_block"])
    res.update({"known": len(state["who"]), "seek": state.get("seek"), "found": state.get("found", 0), "race_cum": state.get("race_cum"), "replay_cum": state.get("replay_cum"),
                "last_takes": (state.get("takes") or [])[-5:], "last_episodes": state.get("episodes", [])[-3:], "sec": round(time.time() - t0, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# FraxlendLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b506004361061007a575f3560e01c80637a4e4ecf116100585780637a4e4ecf146100e45780638da5cb5b146100f7578063bcead63e14610109578063fa461e331461011c575f80fd5b806331f570721461007e5780634efa82b614610093578063579588ae146100c3575b5f80fd5b61009161008c366004610fd2565b61012f565b005b6002546100a6906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100d66100d1366004611019565b610442565b6040519081526020016100ba565b6100916100f2366004611076565b61089f565b5f546100a6906001600160a01b031681565b6001546100a6906001600160a01b031681565b61009161012a366004611092565b6108e4565b6001546001600160a01b03163314158061014c5750600354600114155b1561016a57604051630d84beff60e31b815260040160405180910390fd5b5f61017782840184611383565b90505f815f01516001600160a01b03166338d52e0f6040518163ffffffff1660e01b8152600401602060405180830381865afa1580156101b9573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906101dd919061143e565b90505f825f01516001600160a01b031663c6e1c7c96040518163ffffffff1660e01b8152600401602060405180830381865afa15801561021f573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610243919061143e565b90505f61024f8261096f565b905061025f83855f0151896109dd565b83516040808601516020870151915163721b0a4760e01b81526001600160801b0390911660048201524260248201526001600160a01b03918216604482015291169063721b0a47906064016020604051808303815f875af11580156102c6573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102ea9190611460565b506102f983855f01515f6109dd565b5f816103048461096f565b61030e919061148b565b6080860151519091505f8190036103385760405163c4c321d160e01b815260040160405180910390fd5b5f5b818110156103e1575f8261034f83600161149e565b1461037a578760800151828151811061036a5761036a6114b1565b60200260200101515f015161037c565b835b90508381111561039f5760405163c4c321d160e01b815260040160405180910390fd5b6103a9818561148b565b93506103d8886080015183815181106103c4576103c46114b1565b602002602001015160200151878984610acb565b5060010161033a565b505f6103ec8661096f565b90508981101561041e5760405163ba0e3cc360e01b815260048101829052602481018b90526044015b60405180910390fd5b6001546104369087906001600160a01b03168c6109dd565b50505050505050505050565b5f80546001600160a01b0316331461046d576040516330cd747160e01b815260040160405180910390fd5b6003541561048e57604051633ef3337560e01b815260040160405180910390fd5b60016003556002546001600160a01b03165f6104ad60208601866114c5565b6001600160a01b03166338d52e0f6040518163ffffffff1660e01b8152600401602060405180830381865afa1580156104e8573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061050c919061143e565b90505f61051c60208701876114c5565b6001600160a01b031663c6e1c7c96040518163ffffffff1660e01b8152600401602060405180830381865afa158015610557573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061057b919061143e565b9050826001600160a01b0316826001600160a01b031614806105ae5750826001600160a01b0316816001600160a01b0316145b806105ca5750816001600160a01b0316816001600160a01b0316145b156105e85760405163c4c321d160e01b815260040160405180910390fd5b5f6105f28461096f565b90505f6105fe8461096f565b90505f61060a8461096f565b6001546040519192506001600160a01b03169063e0232b4290879060608d013590610639908e9060200161163d565b6040516020818303038152906040526040518463ffffffff1660e01b81526004016106669392919061172a565b5f604051808303815f87803b15801561067d575f80fd5b505af115801561068f573d5f803e3d5ffd5b50506001546106ab92508791506001600160a01b03165f6109dd565b5f6106b58661096f565b90508281116106e15760405163ba0e3cc360e01b81526004810182905260248101849052604401610415565b6001600160a01b0387166106fd6101408c016101208d016114c5565b6001600160a01b0316146107245760405163c4c321d160e01b815260040160405180910390fd5b610749610739368c90038c0160a08d01611772565b87610744868561148b565b610b60565b505f6107548861096f565b9050848111610763575f61076d565b61076d858261148b565b98508989108061077b575088155b156107a35760405163c7cdcdad60e01b8152600481018a9052602481018b9052604401610415565b836107ad8861096f565b11156107f25786846107be8961096f565b6107c8919061148b565b604051634f6f40a360e01b81526001600160a01b0390921660048301526024820152604401610415565b826107fc8761096f565b111561080d5785836107be8861096f565b5f6003819055546108299089906001600160a01b031683610f5f565b61083960408c0160208d016114c5565b6001600160a01b031661084f60208d018d6114c5565b6001600160a01b03167f36636ee55a9e76f93536d68c7939ad1dc5a84829326cb0218d13631041f511a88b60405161088991815260200190565b60405180910390a3505050505050505092915050565b5f546001600160a01b031633146108c9576040516330cd747160e01b815260040160405180910390fd5b5f546108e09083906001600160a01b031683610f5f565b5050565b600354600114158061090157506004546001600160a01b03163314155b1561091f57604051630d84beff60e31b815260040160405180910390fd5b5f80851361092d578361092f565b845b90505f811361095157604051630d84beff60e31b815260040160405180910390fd5b600554610968906001600160a01b03163383610f5f565b5050505050565b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa1580156109b3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109d79190611460565b92915050565b6040516001600160a01b038381166024830152604482018390525f91829186169063095ea7b3906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b038381831617835250505050604051610a41919061178c565b5f604051808303815f865af19150503d805f8114610a7a576040519150601f19603f3d011682016040523d82523d5f602084013e610a7f565b606091505b5091509150811580610aad5750805115801590610aad575080806020019051810190610aab91906117a7565b155b1561096857604051631fa04fcd60e11b815260040160405180910390fd5b5f5b8451811015610b2757610afa858281518110610aeb57610aeb6114b1565b60200260200101518584610b60565b9150848181518110610b0e57610b0e6114b1565b6020908102919091010151608001519350600101610acd565b50816001600160a01b0316836001600160a01b031614610b5a5760405163c4c321d160e01b815260040160405180910390fd5b50505050565b5f811580610b835750826001600160a01b031684608001516001600160a01b0316145b15610ba15760405163c4c321d160e01b815260040160405180910390fd5b5f610bab8461096f565b90505f610bbb866080015161096f565b9050856020015115610c7657610bd585875f0151866109dd565b855160408088015160608901519151630f7c084960e21b8152600f91820b600482015291900b6024820152604481018690525f60648201526001600160a01b0390911690633df02124906084016020604051808303815f875af1158015610c3e573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c629190611460565b50610c7185875f01515f6109dd565b610efe565b5f856001600160a01b0316875f01516001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610cc0573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ce4919061143e565b6001600160a01b031614905086608001516001600160a01b031681610d6b57875f01516001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d42573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d66919061143e565b610dce565b875f01516001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610daa573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dce919061143e565b6001600160a01b031614610df55760405163c4c321d160e01b815260040160405180910390fd5b8651600580546001600160a01b03808a166001600160a01b03199283161790925560048054929093169116811790915563128acb0830838881610e4c5773fffd8963efd1fc6a506488495d951d5263988d25610e53565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610eba573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ede91906117c2565b5050600580546001600160a01b0319908116909155600480549091169055505b5f610f088661096f565b610f12908461148b565b9050848114610f3c5785858211610f3257610f2d828761148b565b6107c8565b6107c8868361148b565b81610f4a886080015161096f565b610f54919061148b565b979650505050505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063a9059cbb90606401610a08565b5f8083601f840112610f9e575f80fd5b5081356001600160401b03811115610fb4575f80fd5b602083019150836020828501011115610fcb575f80fd5b9250929050565b5f805f60408486031215610fe4575f80fd5b8335925060208401356001600160401b03811115611000575f80fd5b61100c86828701610f8e565b9497909650939450505050565b5f806040838503121561102a575f80fd5b82356001600160401b0381111561103f575f80fd5b83016101408186031215611051575f80fd5b946020939093013593505050565b6001600160a01b0381168114611073575f80fd5b50565b5f8060408385031215611087575f80fd5b82356110518161105f565b5f805f80606085870312156110a5575f80fd5b843593506020850135925060408501356001600160401b038111156110c8575f80fd5b6110d487828801610f8e565b95989497509550505050565b634e487b7160e01b5f52604160045260245ffd5b604080519081016001600160401b0381118282101715611116576111166110e0565b60405290565b60405160c081016001600160401b0381118282101715611116576111166110e0565b604051601f8201601f191681016001600160401b0381118282101715611166576111666110e0565b604052919050565b80356001600160801b0381168114611184575f80fd5b919050565b5f6001600160401b038211156111a1576111a16110e0565b5060051b60200190565b8015158114611073575f80fd5b8035600f81900b8114611184575f80fd5b5f60a082840312156111d9575f80fd5b60405160a081018181106001600160401b03821117156111fb576111fb6110e0565b604052905080823561120c8161105f565b8152602083013561121c816111ab565b602082015261122d604084016111b8565b604082015261123e606084016111b8565b606082015260808301356112518161105f565b6080919091015292915050565b5f82601f83011261126d575f80fd5b8135602061128261127d83611189565b61113e565b82815260059290921b840181019181810190868411156112a0575f80fd5b8286015b848110156113785780356001600160401b03808211156112c2575f80fd5b908801906040828b03601f19018113156112da575f80fd5b6112e26110f4565b87840135815281840135838111156112f8575f80fd5b8085019450508b603f85011261130c575f80fd5b87840135925061131e61127d84611189565b83815260a0938402850183019389820191908e86111561133c575f80fd5b958401955b85871015611362576113538f886111c9565b835295860195918a0191611341565b50828a01525086525050509183019183016112a4565b509695505050505050565b5f60208284031215611393575f80fd5b81356001600160401b03808211156113a9575f80fd5b9083019061014082860312156113bd575f80fd5b6113c561111c565b82356113d08161105f565b815260208301356113e08161105f565b60208201526113f16040840161116e565b604082015260608301356060820152608083013582811115611411575f80fd5b61141d8782860161125e565b6080830152506114308660a085016111c9565b60a082015295945050505050565b5f6020828403121561144e575f80fd5b81516114598161105f565b9392505050565b5f60208284031215611470575f80fd5b5051919050565b634e487b7160e01b5f52601160045260245ffd5b818103818111156109d7576109d7611477565b808201808211156109d7576109d7611477565b634e487b7160e01b5f52603260045260245ffd5b5f602082840312156114d5575f80fd5b81356114598161105f565b80356114eb8161105f565b6001600160a01b039081168352602082013590611507826111ab565b811515602085015261151b604084016111b8565b600f0b604085015261152f606084016111b8565b600f0b6060850152608083013591506115478261105f565b808216608085015250505050565b5f8383855260208086019550808560051b830101845f5b8781101561163057848303601f19018952813536889003603e19018112611591575f80fd5b87018035845260408481018683013536849003601e190181126115b2575f80fd5b9092018681019290356001600160401b038111156115ce575f80fd5b60a080820236038513156115e0575f80fd5b878901939093529081905260608601915f91905b8183101561161a5761160684866114e0565b9384019392830192600192909201916115f4565b505050998501999350509083019060010161156c565b5090979650505050505050565b602081525f823561164d8161105f565b6001600160a01b039081166020848101919091528401359061166e8261105f565b808216604085015250506001600160801b0361168c6040850161116e565b166060830152606083013560808301526080830135601e198436030181126116b2575f80fd5b83016020810190356001600160401b038111156116cd575f80fd5b8060051b36038213156116de575f80fd5b61014060a08501526116f561016085018284611555565b91505061145960c0840160a086016114e0565b5f5b8381101561172257818101518382015260200161170a565b50505f910152565b60018060a01b0384168152826020820152606060408201525f825180606084015261175c816080850160208701611708565b601f01601f191691909101608001949350505050565b5f60a08284031215611782575f80fd5b61145983836111c9565b5f825161179d818460208701611708565b9190910192915050565b5f602082840312156117b7575f80fd5b8151611459816111ab565b5f80604083850312156117d3575f80fd5b50508051602090910151909290915056fea264697066735822122048e854cfa3478a344ba2ca614ee1356e07343173470a19070278ee51ff9e2bf064736f6c63430008180033"
