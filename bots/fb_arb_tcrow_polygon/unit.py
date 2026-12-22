"""fb_arb_tcrow_polygon：Polygon の CROWD の 2 つのプールの値段の差（ゆっくり開いて、1 時間以上残る）を 1 取引で取る。paper。

作り手：稼ぎ手（earner-pc、2026-12-22）。実資金なし・送信なし・鍵なし。
まねた相手（12-22 22:11〜22:22 に公開 RPC の受領書と実行の記録で確かめた）：0xef787a3483e5db8e00c7d59cc7de8541a727dd45（Polygon で 372 取引）
  0xef22ce795e7ff13697550c3b07cc38021cd73e88dbb839a6c3befc4efaa4a2a8（ブロック 99,464,896・位置 12）：Morpho から 142.1 WPOL を借り、
    公開の窓口 0x5ebd2ccf…524a（関数 0xf334ebdb、手数料 1%）で CROWD を買い、QuickSwap v2 で USDT に、Uniswap v3 で WPOL に戻す。+1.0874 WPOL、ガス 0.5528 POL（取引ごとに契約を置くので 194 万ガス）＝ 手取り +0.535 POL。
  0xcff760b22c88e717dd7523e9a738bd5948ba14b2d83fb0859b73c4a7e66d168d（ブロック 99,442,247・位置 70）：同じ形で +1.1657 WPOL、ガス 0.6251 POL ＝ 手取り +0.541 POL。
速さを競わない根拠：この単位と同じ取引を過去のブロックで試算すると、相手が取る 2,000 ブロック（1 時間以上）前にもう +0.64 WPOL だった。
  POL の値段が動いても CROWD の 2 つのプールは誰かが売買するまで動かないので、差がゆっくり開く。
CROWD/WPOL のペアは運営が「確認済みの呼び手」だけに絞っている（直接の swap は caller is not verified）。これは避けず、相手と同じ公開の窓口を通す。
やること（1 回 = 60 秒ごと）：
  1. 2 つのペアの残高と v3 の値段を 1 回の eth_call で読み、利益がいちばん大きい量を式で選ぶ。マイナスならそこで終わる（差だけ記録）。
  2. プラスなら、本番で送るのと同じ取引（PoolGapArb.take、live/Contract.sol、未デプロイ）を state override で eth_call する。
  3. ガス後の純益が MIN_NET_USD 以上なら positive に数え（同じ機会は 1 回だけ）、本番の依頼（intents）を出す。
     相手は約 1.1 WPOL まで待つので、その手前で取る。小さすぎる差は取らない（差が開くほど利益は 2 乗で増える）。
  4. ペア B の交換を読み、2 つのペアを同じ取引で通ったもの（だれでも）について、こちらが先に見ていたか（won_race / lost_race / unknown）を記録する。
利益は WPOL そのもので数える。割り込み（サンドイッチ・フロントラン）はしない。未確定の取引は見ない。自己完結（ほかの bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_arb_tcrow_polygon"
CHAIN = "polygon"
RELAY = "http://127.0.0.1:8545/paper/polygon"

WNATIVE = "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270"
TOKEN = "0x483dd3425278c1f79f377f1034d9d2cae55648b6"      # CROWD（18 桁。symbol() で確認。単位の名前の tcrow は最初の読み違いで、成績を続けるため変えない）
USDT = "0xc2132d05d31c914a87c6611c10748aeb04b58e8f"       # 6 桁
GATE = "0x5ebd2ccfec1a7133cbe45de4d9e0a0ec3917524a"       # 公開の窓口（手数料 1%。買った CROWD の 0.1% も引く）
PAIR_A = "0xfe3a75416a889449f89f74ad7181892867a062fb"     # WPOL/CROWD（token0 = WPOL。ペア自身の手数料は 0）。窓口の先
PAIR_B = "0xc34f686947df1e91e9709777cb70bc8a5584ce92"     # CROWD/USDT（QuickSwap v2、token0 = CROWD、0.3%）
POOL_V = "0x9b08288c3be4f62bbf8d1c20ac9c5e6f9467d8b7"     # Uniswap v3 WPOL/USDT 0.05%（token0 = WPOL）
MORPHO = "0x1bf0c2541f820e775182832f06c0b7fc27a25f67"     # Morpho Blue（Polygon）。flashLoan は手数料なし
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
EARNER = "0xef787a3483e5db8e00c7d59cc7de8541a727dd45"
GATE_FEE_BPS, PAIR_B_FEE_BPS, V3_FEE_PPM, TOKEN_CUT_BPS = 100, 30, 500, 10

DRY_ADDR = "0x00000000000000000000000000000000000fb1a2"   # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"  # 仮の owner（eth_call の from に使うだけ）

E18 = 10 ** 18
MIN_IN, MAX_IN = E18, 2000 * E18
MIN_NET_USD = 0.02        # 依頼を出す純益の下限（相手の 1 回はガス後 約 0.03 ドル）
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS = 2000, 100, 3, 3
FWD_START = 20_000
MAX_RECEIPTS = 6
STUDY_EVERY_SEC = 600
EPISODE_GAP_SEC = 600
GAS_FALLBACK = 900_000
SIM_GAS = 3_000_000

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_TRANSFER = "0x" + kec(b"Transfer(address,address,uint256)").hex()
T_SWAP = "0x" + kec(b"Swap(address,uint256,uint256,uint256,uint256,address)").hex()
HOP = "(address,uint8,uint16,address)"
S_TAKE = sel("take(uint256," + HOP + "[],uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_RESERVES, S_SLOT0 = sel("getReserves()"), sel("slot0()")
REVERT_KIND = {
    "0x" + sel("RepayShort(uint256,uint256)").hex(): ("sim_revert_swap", "RepayShort"),
    "0x" + sel("GateFailed(bytes)").hex(): ("sim_revert_swap", "GateFailed"),
    "0x" + sel("BadRoute()").hex(): ("sim_revert_route", "BadRoute"),
    "0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): ("sim_negative", "NotEnoughProfit"),
    "0x" + sel("TokenCallFailed()").hex(): ("sim_revert_protocol", "TokenCallFailed"),
}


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


def aggregate_data(calls):
    return S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls]])


def read_many(calls):
    """まとめて読む。→ [bytes か None]"""
    raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + aggregate_data(calls).hex()}, "latest"])
    return [bytes(r) if ok and len(r) >= 32 else None for ok, r in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]


def word_int(b, i=0):
    return int.from_bytes(bytes(b)[32 * i:32 * i + 32], "big")


def word_addr(b):
    return "0x" + bytes(b)[12:32].hex()


def rpc_kind(e):
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "limit" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def classify_revert(e):
    """試算のリバート → (理由コード, 細かい名前)。プロトコルの require の文はそのまま。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    if d[:10] == "0x08c379a0":
        try:
            return "sim_revert_protocol", "req:" + decode(["string"], bytes.fromhex(d[10:]))[0][:60]
        except Exception:  # noqa: BLE001
            return "sim_revert_protocol", "req:?"
    if "revert" in str(e).lower() or d:
        return "sim_revert_protocol", d[:10] if len(d) >= 10 else "revert_no_data"
    return rpc_kind(e), "rpc"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 計算（通信なし） ----------

STATE_CALLS = [(PAIR_A, S_RESERVES), (PAIR_B, S_RESERVES), (POOL_V, S_SLOT0)]


def parse_state(r):
    """STATE_CALLS の答え → 状態。どれか読めなければ None。usdt_per_native は 1 WPOL の USDT（6 桁の生の値を 1e18 で割る前の比）。"""
    if any(x is None for x in r):
        return None
    s = {"a_w": word_int(r[0], 0), "a_t": word_int(r[0], 1), "b_t": word_int(r[1], 0), "b_u": word_int(r[1], 1), "sqrt": word_int(r[2])}
    return s if all(v > 0 for v in s.values()) else None


def native_usd(s):
    """1 WPOL のドル（v3 のプールの値段。USDT を 1 ドルとみなす。ガス代と比べるためだけ）。"""
    return (s["sqrt"] / 2 ** 96) ** 2 * 1e12


def est_out(x, s):
    """WPOL を x 入れて 1 周した WPOL の見込み。v3 の段は、量が小さいので値段が動かないとみなす。"""
    a = x - x * GATE_FEE_BPS // 10000
    t = a * s["a_t"] // (s["a_w"] + a)                       # ペア A の手数料は 0
    t -= t * TOKEN_CUT_BPS // 10000                          # 窓口が引く 0.1%
    y = t * (10000 - PAIR_B_FEE_BPS)
    usdt = y * s["b_u"] // (s["b_t"] * 10000 + y)
    usdt -= usdt * V3_FEE_PPM // 1_000_000
    return usdt * 2 ** 192 // (s["sqrt"] * s["sqrt"])


def est_profit(x, s):
    return est_out(x, s) - x


def best_amount(s):
    """利益がいちばん大きい量（山が 1 つの形なので 3 分探索）。→ (量, 利益の見込み)"""
    lo, hi = MIN_IN, MAX_IN
    while hi - lo > E18 // 10:
        a, b = lo + (hi - lo) // 3, hi - (hi - lo) // 3
        if est_profit(a, s) < est_profit(b, s):
            lo = a
        else:
            hi = b
    x = (lo + hi) // 2
    return x, est_profit(x, s)


def edge_bps(s):
    """1 WPOL だけ回したときの利ざや（bps）。プラスなら差が開いている。"""
    return round(est_profit(E18, s) * 10000 / E18, 1)


def route():
    return [(GATE, 5, GATE_FEE_BPS, TOKEN), (PAIR_B, 3, PAIR_B_FEE_BPS, USDT), (POOL_V, 0, 0, WNATIVE)]


def take_data(amount, min_profit=1):
    """本番で送るのと同じ calldata。"""
    return S_TAKE + encode(["uint256", HOP + "[]", "uint256"], [amount, route(), min_profit])


def dry_override(owner=DRY_OWNER):
    """未デプロイの契約を仮のアドレスに置く state override（owner・morpho・weth は slot 0・1・2）。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): word(owner), slot(1): word(MORPHO), slot(2): word(WNATIVE)}}}


def min_profit_for(profit, cost_native):
    """本番の minProfit：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    return max(1, min(profit, max(profit // 2, cost_native * 3 // 2)))


# ---------- 相手と見比べる ----------

def scan(state, head, res):
    """ペア B の交換を新しい側へ読む。だれの取引でも拾う（12-22：知っている 1 人だけを見て、別の相手 0xde0a99fb に負けたのを数えていなかった）。→ [(ブロック, 取引)]"""
    tip = max(0, head - LOG_LAG)
    state.setdefault("fwd", max(0, tip - FWD_START))
    chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
    got = []
    for _ in range(FWD_CHUNKS):
        frm, to = state["fwd"], min(state["fwd"] + chunk - 1, tip)
        if frm > to:
            break
        try:
            logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": PAIR_B, "topics": [T_SWAP]}], 30) or []
        except Exception as e:  # noqa: BLE001
            k = rpc_kind(e)
            fail(res, k, "logs:" + str(e)[:120])
            if k == "rpc_range":
                state["chunk"] = max(MIN_CHUNK, chunk // 2)
            break
        got += [[int(lg["blockNumber"], 16), lg["transactionHash"]] for lg in logs]
        state["fwd"] = to + 1
    return got


def study(state, head, res):
    """2 つのペアを同じ取引で通った（＝差を取った）取引だけを見比べる。取り手ごとの回数も残す。先に依頼を出せる純益を見ていた → won、見張っていたのに見ていなかった → lost、見張る前 → unknown。"""
    q = state.setdefault("queue", [])
    q += scan(state, head, res)
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    todo, state["queue"] = q[:MAX_RECEIPTS], q[MAX_RECEIPTS:][-100:]
    for blk, tx, *_ in todo:
        try:
            rc = rpc("eth_getTransactionReceipt", [tx])
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "receipt:" + str(e)[:120])
            state["queue"].append([blk, tx])
            continue
        logs = (rc or {}).get("logs") or []
        who = ((rc or {}).get("from") or "").lower()
        got = 0
        for lg in logs:                                     # 送り主と、送り主が呼んだ契約に残った WPOL
            if lg["address"].lower() == WNATIVE and lg["topics"][0] == T_TRANSFER:
                me = {who, (rc.get("to") or "").lower()}
                a, b = ("0x" + x[-40:].lower() for x in lg["topics"][1:3])
                got += (int(lg["data"], 16) if b in me else 0) - (int(lg["data"], 16) if a in me else 0)
        if not {PAIR_A, PAIR_B} <= {lg["address"].lower() for lg in logs} or got <= 0:
            state["earner_other"] = state.get("earner_other", 0) + 1
            continue
        gas = int(rc["gasUsed"], 16) * int(rc.get("effectiveGasPrice") or "0x0", 16)
        state["earner_net_native"] = round(state.get("earner_net_native", 0.0) + (got - gas) / E18, 6)
        state["earner_n"] = state.get("earner_n", 0) + 1
        t = state.setdefault("takers", {})
        t[who] = t.get(who, 0) + 1
        eps = [e for e in state.get("episodes", []) if e["block"] < blk <= e.get("gone_block", blk)]
        if eps:
            k = "won_race"
            state["won"] = (state.get("won") or [])[-9:] + [{"our_block": eps[-1]["block"], "their_block": blk, "their_tx": tx, "our_net_usd": eps[-1]["net_usd"]}]
        elif 0 < state.get("first_block", 0) < blk:
            k = "lost_race"
            fail(res, "race_lost")
        else:
            k = "unknown"
        cum[k] += 1


# ---------- 1 回 ----------

def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    res.update({"head": head, "sim_positive_now": 0})
    state.setdefault("first_block", head)
    if t0 - state.get("study_t", 0) >= STUDY_EVERY_SEC:
        state["study_t"] = t0
        study(state, head, res)
    res.update({"race_cum": state.get("race_cum"), "won_examples": (state.get("won") or [])[-3:],
                "earner_stats": {"n": state.get("earner_n", 0), "net_native": state.get("earner_net_native", 0.0), "other_txs": state.get("earner_other", 0)},
                "takers": state.get("takers", {})})
    s = parse_state(read_many(STATE_CALLS))
    if s is None:
        fail(res, "no_opportunity", "プールが読めない")
        return
    amount, est = best_amount(s)
    edge = edge_bps(s)
    state["best_edge_bps"] = max(edge, state.get("best_edge_bps", edge))
    res.update({"edge_bps": edge, "best_edge_bps": state["best_edge_bps"], "native_usd": round(native_usd(s), 5)})
    live = False
    if edge <= 0 or est <= 0:
        fail(res, "no_opportunity")
    else:
        live = attempt(state, res, s, head, t0, amount, est)
    eps = state.setdefault("episodes", [])
    if eps and not live:
        eps[-1].setdefault("gone_block", head)
    state["episodes"] = eps[-20:]
    res["last_episodes"] = state["episodes"][-3:]
    res["sec"] = round(time.time() - t0, 2)


def attempt(state, res, s, head, t0, amount, est):
    """差が開いているとき：本番と同じ取引を試算する。ガス後の純益が MIN_NET_USD 以上なら True。"""
    res["opportunities"] += 1
    row = {"amount": round(amount / E18, 2), "est_native": round(est / E18, 5)}
    res["candidate"] = row
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + take_data(amount).hex()}
    try:
        profit = int(rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), "latest", dry_override()]), 16)
    except Exception as e:  # noqa: BLE001
        kind, name = classify_revert(e)
        row["result"] = name
        fail(res, kind, name)
        return False
    try:
        gas = int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16)
    except Exception:  # noqa: BLE001
        gas = GAS_FALLBACK
    cost, usd = gas * int(rpc("eth_gasPrice", []), 16), native_usd(s) / E18
    net = (profit - cost) * usd
    row.update({"result": "sim_ok", "profit_native": round(profit / E18, 5), "gas": gas, "gas_native": round(cost / E18, 5), "net_usd": round(net, 6)})
    if net < MIN_NET_USD:
        fail(res, "sim_negative" if net <= 0 else "dust_skipped")
        return False
    res["sim_positive_now"] = 1
    # 本番の依頼。送り先は送る係（固定のプログラム）がデプロイした契約に決まる。minProfit に届かなければ契約が取り消す
    res.setdefault("intents", []).append({"chain": CHAIN, "why": f"CROWD の差 {row['amount']:.1f} WPOL 純益 {net:.4f} ドル",
                                          "data": "0x" + take_data(amount, min_profit_for(profit, cost)).hex()})
    eps = state.setdefault("episodes", [])
    if eps and "gone_block" in eps[-1] and t0 - eps[-1]["t"] <= EPISODE_GAP_SEC:
        eps[-1].pop("gone_block")            # 少し消えて戻っただけ：同じ機会
    if not eps or "gone_block" in eps[-1]:   # 同じ機会は 1 回だけ数える
        eps.append({"block": head, "t": int(t0), "net_usd": round(net, 6)})
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
    return True


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# PoolGapArb の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b506004361061007a575f3560e01c80637b1a483c116100585780637b1a483c146100d65780638da5cb5b146100f7578063d8fbc83314610109578063fa461e331461011c575f80fd5b806331f570721461007e5780633fc8cef3146100935780637a4e4ecf146100c3575b5f80fd5b61009161008c366004610ec8565b61012f565b005b6002546100a6906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100916100d1366004610f2b565b6102b8565b6100e96100e4366004610f53565b6102fd565b6040519081526020016100ba565b5f546100a6906001600160a01b031681565b6001546100a6906001600160a01b031681565b61009161012a366004610fd1565b6105e9565b6001546001600160a01b03163314158061014c5750600354600114155b1561016a57604051630d84beff60e31b815260040160405180910390fd5b5f80610178838501856110af565b60025491935091506001600160a01b031680865f5b84518110156101e7576101ba8582815181106101ab576101ab6111b2565b60200260200101518484610662565b91508481815181106101ce576101ce6111b2565b602090810291909101015160600151925060010161018d565b506040516370a0823160e01b81523060048201525f906001600160a01b038516906370a0823190602401602060405180830381865afa15801561022c573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061025091906111c6565b905061025c89876111f1565b811015610295578061026e8a886111f1565b60405163641518db60e11b8152600481019290925260248201526044015b60405180910390fd5b6001546102ad9085906001600160a01b03168b610d5f565b505050505050505050565b5f546001600160a01b031633146102e2576040516330cd747160e01b815260040160405180910390fd5b5f546102f99083906001600160a01b031683610e54565b5050565b5f80546001600160a01b03163314610328576040516330cd747160e01b815260040160405180910390fd5b6003541561034957604051633ef3337560e01b815260040160405180910390fd5b6002546001600160a01b03168515806103625750600284105b8061036d5750600484115b806103bd57506001600160a01b038116858561038a60018261120a565b818110610399576103996111b2565b90506080020160600160208101906103b1919061121d565b6001600160a01b031614155b156103db5760405163c4c321d160e01b815260040160405180910390fd5b60016003556040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa158015610424573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061044891906111c6565b6001546040519192506001600160a01b03169063e0232b429084908a906104779086908c908c9060200161123d565b6040516020818303038152906040526040518463ffffffff1660e01b81526004016104a49392919061131f565b5f604051808303815f87803b1580156104bb575f80fd5b505af11580156104cd573d5f803e3d5ffd5b50505f60038190556040516370a0823160e01b81523060048201529092506001600160a01b03851691506370a0823190602401602060405180830381865afa15801561051b573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061053f91906111c6565b905081811161054e575f610558565b610558828261120a565b935083158061056657508484105b1561058e5760405163c7cdcdad60e01b8152600481018590526024810186905260440161028c565b5f546105a59084906001600160a01b031683610e54565b60408051898152602081018690527fc802f2dd471e234efc794a43c063c472bfe362f5119a3861752d259ee0f4cf65910160405180910390a1505050949350505050565b6004546001600160a01b03163314158061060c57506004546001600160a01b0316155b8061061a5750600354600114155b1561063857604051630d84beff60e31b815260040160405180910390fd5b60055461065c906001600160a01b0316335f87136106565785610e54565b86610e54565b50505050565b5f8115806106855750826001600160a01b031684606001516001600160a01b0316145b8061069a5750612710846040015161ffff1610155b156106b85760405163c4c321d160e01b815260040160405180910390fd5b60608401516040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610700573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061072491906111c6565b90505f85606001516001600160a01b0316856001600160a01b0316109050856020015160ff165f03610860578551600480546001600160a01b039283166001600160a01b0319918216811790925560058054938916939091169290921790915563128acb08308387816107ab5773fffd8963efd1fc6a506488495d951d5263988d256107b2565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610819573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061083d919061134e565b5050600480546001600160a01b0319908116909155600580549091169055610cdf565b856020015160ff16600303610a85575f80875f01516001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa1580156108b0573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108d49190611386565b50915091505f80846108f957826001600160701b0316846001600160701b031661090e565b836001600160701b0316836001600160701b03165b91509150610920898b5f01518a610e54565b5f8a6040015161271061093391906113d2565b8b516040516370a0823160e01b81526001600160a01b03918216600482015261ffff929092169185918d16906370a0823190602401602060405180830381865afa158015610983573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109a791906111c6565b6109b1919061120a565b6109bb91906113f4565b90505f816109cb856127106113f4565b6109d591906111f1565b6109df84846113f4565b6109e9919061140b565b8c519091506001600160a01b031663022c0d9f88610a075782610a09565b5f5b89610a14575f610a16565b835b6040516001600160e01b031960e085901b16815260048101929092526024820152306044820152608060648201525f608482015260a4015f604051808303815f87803b158015610a64575f80fd5b505af1158015610a76573d5f803e3d5ffd5b50505050505050505050610cdf565b856020015160ff16600503610cc6576040805160028082526060820183525f92602083019080368337019050509050858760600151825f81518110610acc57610acc6111b2565b6020026020010183600181518110610ae657610ae66111b2565b6001600160a01b0393841660209182029290920101529116905260408701515f9061271090610b199061ffff16886113f4565b610b23919061140b565b610b2d908761120a565b90505f6338ed1739825f858c5f015142604051602401610b5195949392919061142a565b6040516020818303038152906040529060e01b6020820180516001600160e01b0383818316178352505050509050610b8d888a5f015189610d5f565b5f808a5f01516001600160a01b031663f334ebdb6040518061012001604052808d6001600160a01b031681526020018e606001516001600160a01b03168152602001306001600160a01b031681526020018c8152602001602781526020018681526020015f81526020015f81526020016001815250604051602401610c12919061149b565b6040516020818303038152906040529060e01b6020820180516001600160e01b038381831617835250505050604051610c4b9190611542565b5f604051808303815f865af19150503d805f8114610c84576040519150601f19603f3d011682016040523d82523d5f602084013e610c89565b606091505b509150915081610cae5780604051634f9c9aad60e01b815260040161028c919061155d565b610cbc8a8c5f01515f610d5f565b5050505050610cdf565b60405163c4c321d160e01b815260040160405180910390fd5b60608601516040516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015610d27573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d4b91906111c6565b610d55919061120a565b9695505050505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063095ea7b3906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b038381831617835250505050604051610dc39190611542565b5f604051808303815f865af19150503d805f8114610dfc576040519150601f19603f3d011682016040523d82523d5f602084013e610e01565b606091505b5091509150811580610e2f5750805115801590610e2f575080806020019051810190610e2d919061156f565b155b15610e4d57604051631fa04fcd60e11b815260040160405180910390fd5b5050505050565b6040516001600160a01b038381166024830152604482018390525f91829186169063a9059cbb90606401610d8a565b5f8083601f840112610e93575f80fd5b50813567ffffffffffffffff811115610eaa575f80fd5b602083019150836020828501011115610ec1575f80fd5b9250929050565b5f805f60408486031215610eda575f80fd5b83359250602084013567ffffffffffffffff811115610ef7575f80fd5b610f0386828701610e83565b9497909650939450505050565b80356001600160a01b0381168114610f26575f80fd5b919050565b5f8060408385031215610f3c575f80fd5b610f4583610f10565b946020939093013593505050565b5f805f8060608587031215610f66575f80fd5b84359350602085013567ffffffffffffffff80821115610f84575f80fd5b818701915087601f830112610f97575f80fd5b813581811115610fa5575f80fd5b8860208260071b8501011115610fb9575f80fd5b95986020929092019750949560400135945092505050565b5f805f8060608587031215610fe4575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115611008575f80fd5b61101487828801610e83565b95989497509550505050565b634e487b7160e01b5f52604160045260245ffd5b6040516080810167ffffffffffffffff8111828210171561105757611057611020565b60405290565b604051601f8201601f1916810167ffffffffffffffff8111828210171561108657611086611020565b604052919050565b803560ff81168114610f26575f80fd5b803561ffff81168114610f26575f80fd5b5f8060408084860312156110c1575f80fd5b8335925060208085013567ffffffffffffffff808211156110e0575f80fd5b818701915087601f8301126110f3575f80fd5b81358181111561110557611105611020565b611113848260051b0161105d565b818152848101925060079190911b830184019089821115611132575f80fd5b928401925b818410156111a2576080848b03121561114e575f80fd5b611156611034565b61115f85610f10565b815261116c86860161108e565b8682015261117b87860161109e565b87820152606061118c818701610f10565b9082015283526080939093019291840191611137565b8096505050505050509250929050565b634e487b7160e01b5f52603260045260245ffd5b5f602082840312156111d6575f80fd5b5051919050565b634e487b7160e01b5f52601160045260245ffd5b80820180821115611204576112046111dd565b92915050565b81810381811115611204576112046111dd565b5f6020828403121561122d575f80fd5b61123682610f10565b9392505050565b838152604060208083018290528282018490525f919060609081850187855b888110156112c3576001600160a01b038061127684610f10565b16845260ff61128686850161108e565b168585015261ffff61129988850161109e565b1687850152806112aa878501610f10565b168487015250608092830192919091019060010161125c565b50909998505050505050505050565b5f5b838110156112ec5781810151838201526020016112d4565b50505f910152565b5f815180845261130b8160208601602086016112d2565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f61134560608301846112f4565b95945050505050565b5f806040838503121561135f575f80fd5b505080516020909101519092909150565b80516001600160701b0381168114610f26575f80fd5b5f805f60608486031215611398575f80fd5b6113a184611370565b92506113af60208501611370565b9150604084015163ffffffff811681146113c7575f80fd5b809150509250925092565b61ffff8281168282160390808211156113ed576113ed6111dd565b5092915050565b8082028115828204841417611204576112046111dd565b5f8261142557634e487b7160e01b5f52601260045260245ffd5b500490565b5f60a08201878352602087602085015260a0604085015281875180845260c0860191506020890193505f5b8181101561147a5784516001600160a01b031683529383019391830191600101611455565b50506001600160a01b03969096166060850152505050608001529392505050565b602081526114b56020820183516001600160a01b03169052565b5f60208301516114d060408401826001600160a01b03169052565b5060408301516001600160a01b03811660608401525060608301516080830152608083015160a083015260a08301516101208060c08501526115166101408501836112f4565b60c086015160e08681019190915286015161010080870191909152909501519301929092525090919050565b5f82516115538184602087016112d2565b9190910192915050565b602081525f61123660208301846112f4565b5f6020828403121561157f575f80fd5b81518015158114611236575f80fdfea264697066735822122053a10fe31be7d4bc45ffe948cfdd6045011d3731aa99b07c3add86b6e6b7389f64736f6c63430008180033"
