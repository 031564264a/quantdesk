"""fb_redeem_yamato_eth：Ethereum の Yamato（0x02fe72b2…f257。ETH を担保に円の CJPY を借りる）の「償還の裁定」。paper。

作り手：builder-pc（2026-12-23）。実資金なし・送信なし・鍵なし。
まねた相手（どちらも Yamato.redeem(uint256,bool) を呼び、CJPY を Curve で買って ETH に替えた。notes/earners/2026-12-23-ethereum-yamato-cjpy-redemption.md）：
  0xa0f1c3ad83e07d97b5e7030e177718be175275ea の 0x1e2d08fa1857c91bf2135acccba7ea7a5e179a7c43e7b620cf91ace6a22beacd（ブロック 26559893）：
    8.4529 WETH → 11.2721 ETH。手元に残ったのは +2.5372 ETH
  0x559cedf006cd7753bdc6fcc674611c458c92ce4a の 0x58e19cccdb06369432b2628bc46153a6af7afe35cb090962f6a44a05da9c3dfe（ブロック 26559984）：
    3.3300 WETH → 4.3729 ETH。手元に残ったのは +0.1834 ETH
なぜ残るか：担保率 130% を割った借り手がいる間だけ、だれでも CJPY 1 枚 = 1 円で ETH に替えられ、さらに 1% が付く。CJPY は市場で円より 2〜3 割安い。
12-05 の大きい分は、12 ブロック前（144 秒前）から黒字だった（notes/fb/2026-12-23-1820-fb_redeem_yamato_eth.md）。
いまの借り手の並びでは、契約の値段が約 3 割下がるまで大きくは開かない。だから静かなときは軽く見る。
やること（1 回 = 30 秒ごと）：
  1. eth_call 1 本で、償還できる量（getRedeemablesCap）・契約の値段・Curve の値段を読む。0 ならそこで終わる（10 分に 1 回だけ、本当に閉じているかを小さい償還で確かめる）。
     getRedeemablesCap は「開いているか」の合図にだけ使う。量としては小さすぎる（26559892 では 6,756 と答えたが、次のブロックの相手は 243.9 万枚を償還した）。
  2. 開いていれば、いくつかの大きさで、本番で送るのと同じ取引（YamatoRedeemArb.arb、live/Contract.sol、未デプロイ）を state override で試算し、いちばん残る大きさを選ぶ。
     Curve の 2 つの経路への分け方は、プールの見積もりで先に決める。
  3. ガス後プラスなら positive に数え（同じ機会は 1 回だけ）、本番の依頼（intents）を出す。
  4. 償還のログを読み、相手が取ったとき、こちらが先に見ていたか（won_race / lost_race / unknown）を記録する。
利益は WETH そのもので数える。ドルにするのはガス代と比べて表に出すためだけ。割り込みはしない。未確定の取引は見ない。値段を動かして差を作ることもしない。
自己完結（ほかの bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_redeem_yamato_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

YAMATO = "0x02fe72b2e9ff717ebf3049333b184e9cd984f257"
REGISTRY = "0x0c9bdf09de9eacbe692db2c17a75bfdb5ff4190b"      # Yamato.priorityRegistry()
FEED = "0x3f4e4dad0ac01da50a774f3389b70506c96fff2f"          # currencyOS().priceFeed()。1 ETH の円
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
CJPY = "0x1cfa5641c01406ab8ac350ded7d735ec41298372"
POOL_DIRECT = "0x592878b920101946fb5915ab97961bc546f211cc"   # Curve WETH(0) / CJPY(1)
POOL_CRV = "0x656341ef90b622c6634e0573772ffb7f3669b9f3"      # Curve crvUSD(0) / WETH(1)
POOL_JPY = "0xca546ae6c3b2bb9fba2b6e5eeb0881097cece5b0"      # Curve crvUSD(0) / CJPY(1)
ETH_USD = "0x5f4ec3df9cbd43714fe2740f5e3616155c5b8419"       # Chainlink ETH/USD（8 桁。ドルの表示にだけ使う）
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
DRY_ADDR = "0x00000000000000000000000000000000000fb2a1"      # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb2e1"     # 仮の owner（eth_call の from に使うだけ）

E18 = 10 ** 18
LADDER = [E18 // 100, E18 // 20, E18 // 5, E18 // 2, 12 * E18 // 10, 25 * E18 // 10, 45 * E18 // 10, 8 * E18, 14 * E18]   # 借りる WETH の候補
FINE = (70, 85, 118, 140)      # いちばん良かった大きさのまわり（%）
SHARES = 8                     # 2 つの経路への分け方の刻み
VIA_CRV = 20 * E18             # crvUSD 経由の値段を見る小さい量（12-27）
PROBE_EVERY_SEC = 600          # 0 と答えているときに、本当に閉じているかを確かめる間隔
STUDY_EVERY_SEC = 600          # 相手の償還のログを読む間隔
RESEARCH_SEC = 300             # 状態が同じでも大きさを選び直す間隔
EPISODE_GAP_SEC = 600
INTENT_AGAIN_SEC = 120         # 同じ機会の依頼を出し直すまでの間
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS, FWD_START = 1_000, 100, 2, 3, 1_000
GAS_FALLBACK = 2_200_000
SIM_GAS = 8_000_000

SESSION = requests.Session()


def kec(b):
    return keccak.new(digest_bits=256, data=b).digest()


def sel(sig):
    return kec(sig.encode())[:4]


T_REDEEMED = "0x2988bbcf721e128e6bc3256b6079c68bf477f96a6592e2b85862c08cc7f8ef5c"     # Yamato の償還（引数は全部 data。26559619 のログで確かめた）
S_ARB = sel("arb(uint256,uint256,uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_DY = sel("get_dy(uint256,uint256,uint256)")
S_BLOCK, S_CAP, S_PRICE, S_USD = sel("getBlockNumber()"), sel("getRedeemablesCap()"), sel("getPrice()"), sel("latestAnswer()")
REVERT_KIND = {
    "0x" + sel("RepayShort(uint256,uint256)").hex(): ("sim_negative", "RepayShort"),
    "0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): ("sim_negative", "NotEnoughProfit"),
    "0x" + sel("Leftover(uint256)").hex(): ("sim_revert_swap", "Leftover"),
    "0x" + sel("CallFailed()").hex(): ("sim_revert_protocol", "CallFailed"),
}
CLOSED = "req:No pledges are redeemed."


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


def read_many(calls):
    """まとめて読む（eth_call 1 本）。→ [整数 か None]"""
    data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls]])
    raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, "latest"])
    return [int.from_bytes(r[:32], "big") if ok and len(r) >= 32 else None for ok, r in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]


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

def edge_pct(price, dy):
    """1 WETH で買える CJPY（dy）を契約の値段で ETH に替え、1% の上乗せを足したときの利ざや（%）。"""
    return round((dy * 101 / 100 / price - 1) * 100, 2)


def min_profit_for(profit, cost):
    """本番の minProfit：試算の半分と、ガス代の 1.5 倍の大きい方。ガス代の 1.5 倍に届かなければ頼まない（None）。"""
    need = max(profit // 2, cost * 3 // 2, 1)
    return need if need <= profit else None


def arb_data(direct, via_crv, min_profit=0):
    """本番で送るのと同じ calldata。"""
    return "0x" + (S_ARB + encode(["uint256"] * 3, [direct, via_crv, min_profit])).hex()


def dry_override():
    """未デプロイの契約を仮のアドレスに置く state override（owner は slot 0）。"""
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {"0x" + "0" * 64: "0x" + DRY_OWNER[2:].rjust(64, "0")}}}


# ---------- 読む・試す ----------

def dy_call(pool, i, j, dx):
    return pool, S_DY + encode(["uint256"] * 3, [i, j, dx])


def split(totals):
    """借りる WETH ごとに、CJPY がいちばん多く買える 2 経路の分け方。→ [(直接, crvUSD 経由)]（eth_call 2 本）"""
    parts = [(t * k // SHARES, t - t * k // SHARES) for t in totals for k in range(SHARES + 1)]
    r = read_many([dy_call(POOL_DIRECT, 0, 1, a) for a, _ in parts] + [dy_call(POOL_CRV, 1, 0, b) for _, b in parts])
    n = len(parts)
    mid = [r[n + i] or 0 for i in range(n)]
    jpy = read_many([dy_call(POOL_JPY, 0, 1, m) for m in mid])
    out = []
    for i in range(0, n, SHARES + 1):
        rows = []
        for k in range(i, i + SHARES + 1):
            a, b = parts[k]
            if (a and not r[k]) or (b and not jpy[k]):
                continue                       # 読めない経路は使わない
            rows.append(((r[k] if a else 0) + (jpy[k] if b else 0), parts[k]))
        out.append(max(rows)[1] if rows else None)
    return out


def simulate(plan):
    """本番と同じ取引を試算。→ (WETH の利益, 売り戻した CJPY)。取り消しは RpcError。"""
    raw = rpc("eth_call", [{"from": DRY_OWNER, "to": DRY_ADDR, "data": arb_data(*plan), "gas": hex(SIM_GAS)}, "latest", dry_override()])
    return decode(["uint256", "uint256"], bytes.fromhex(raw[2:]))


def search(res):
    """大きさを選ぶ。→ (利益, 計画, 売り戻し) か None。通らなかった理由は sims に残す。"""
    seen, best = {}, None

    def go(totals):
        nonlocal best
        for t, p in zip(totals, split(totals)):
            if p is None:
                continue
            try:
                got, back = simulate(p)
                seen[t] = round(got / E18, 5)
                if best is None or got > best[0]:
                    best = (got, p, back)
            except RpcError as e:
                kind, name = classify_revert(e)
                seen[t] = name
                if kind.startswith("rpc_"):
                    raise
    go(LADDER)
    if best:
        go([sum(best[1]) * f // 100 for f in FINE])
    res["sims"] = {str(round(k / E18, 3)): v for k, v in sorted(seen.items())}
    return best


def scan(state, head, res):
    """Yamato の償還のログを新しい側へ読む。→ [(ブロック, 取引)]"""
    tip = max(0, head - LOG_LAG)
    state.setdefault("fwd", max(0, tip - FWD_START))
    chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
    got = {}
    for _ in range(FWD_CHUNKS):
        frm, to = state["fwd"], min(state["fwd"] + chunk - 1, tip)
        if frm > to:
            break
        try:
            logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": YAMATO, "topics": [T_REDEEMED]}], 10) or []
        except Exception as e:  # noqa: BLE001
            k = rpc_kind(e)
            fail(res, k, "logs:" + str(e)[:120])
            if k == "rpc_range" or "timed out" in str(e).lower():
                state["chunk"] = max(MIN_CHUNK, chunk // 2)
            break
        for lg in logs:
            got[lg["transactionHash"]] = int(lg["blockNumber"], 16)
        state["fwd"] = to + 1
    state["seen_n"] = state.get("seen_n", 0) + len(got)
    return sorted((b, h) for h, b in got.items())


def judge_races(state, events, res):
    """相手の償還と見比べる。先にガス後プラスを見ていた → won、見張っていたのに見ていなかった → lost、見張る前 → unknown。
    lost には、ガス代に届かない端数の償還も混ざる。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for blk, tx in events:
        eps = [e for e in state.get("episodes", []) if e["block"] < blk <= e.get("gone_block", blk)]
        if eps:
            k = "won_race"
            state["won"] = (state.get("won") or [])[-9:] + [{"our_block": eps[-1]["block"], "their_block": blk, "their_tx": tx, "our_net_eth": eps[-1]["net_eth"]}]
        elif 0 < state.get("first_block", 0) < blk:
            k = "lost_race"
            fail(res, "race_lost")
        else:
            k = "unknown"
        cum[k] += 1


def _step(state, res):
    t0 = time.time()
    head, cap, price, direct, usd, *via = read_many([(MULTICALL3, S_BLOCK), (REGISTRY, S_CAP), (FEED, S_PRICE), dy_call(POOL_DIRECT, 0, 1, E18 // 100), (ETH_USD, S_USD),
                                                     dy_call(POOL_CRV, 1, 0, E18 // 100), dy_call(POOL_JPY, 0, 1, VIA_CRV)])
    # 12-27：crvUSD 経由の値段も同じ 1 本で読み、多く買えるほうで見る（前は直接のプールだけ。そこが高いと、経由でなら黒字の時も試算に進まなかった）
    via = via[0] * via[1] // VIA_CRV if len(via) == 2 and all(via) else 0
    dy = max(direct or 0, via)
    if not head or cap is None or not price or not dy or not usd:
        fail(res, "no_opportunity", f"読めない値がある：{[head, cap, price, dy, usd]}")
        return
    edge = edge_pct(price, dy * 100)
    res.update({"head": head, "cap_cjpy": round(cap / E18, 1), "price_jpy": round(price / E18), "market_cjpy": round(dy * 100 / E18), "edge_pct": edge,
                "eth_usd": round(usd / 1e8, 2), "sim_positive_now": 0})
    state.setdefault("first_block", head)
    state["low_jpy"] = res["low_jpy"] = min(state.get("low_jpy") or res["price_jpy"], res["price_jpy"])
    live, opened = False, False
    if cap == 0 and t0 - state.get("probe_t", 0) >= PROBE_EVERY_SEC:
        try:
            simulate((0, LADDER[0]) if via > (direct or 0) else (LADDER[0], 0))
            # 合図は 0 なのに償還が通った。12-27：前は数えるだけで「機会なし」にしていた。大きさを選ぶ所へ進み、開いている間は毎回確かめる（probe_t を進めない）
            state["cap_missed"], opened = state.get("cap_missed", 0) + 1, True
        except RpcError as e:
            kind, name = classify_revert(e)
            state["probe"] = name
            if name != CLOSED:
                fail(res, kind, "probe:" + name)
            if kind.startswith("rpc_"):
                live = None                  # 読めなかっただけ：閉じたとは決めず、次の回に確かめ直す
            else:
                state["probe_t"] = t0
    res.update({"probe": state.get("probe"), "cap_missed": state.get("cap_missed", 0)})
    if not opened and (cap == 0 or edge <= 0):
        fail(res, "no_opportunity")
    else:
        live = attempt(state, res, (cap, price), head, usd, t0)
    eps = state.setdefault("episodes", [])
    if eps and live is False:                # 12-27：None（読めなかった）では、消えたと決めない
        eps[-1].setdefault("gone_block", head)
    state["episodes"] = eps[-20:]
    if t0 - state.get("study_t", 0) >= STUDY_EVERY_SEC:
        state["study_t"] = t0
        judge_races(state, scan(state, head, res), res)
    res.update({"redemptions_seen": state.get("seen_n", 0), "race_cum": state.get("race_cum"), "won_examples": (state.get("won") or [])[-3:],
                "last_episodes": state["episodes"][-3:], "sec": round(time.time() - t0, 2)})


def attempt(state, res, key, head, usd, t0):
    """開いているとき：大きさを選び、本番と同じ取引を試算する。ガス後プラスなら True、違えば False、読めなくて分からないときは None。"""
    res["opportunities"] += 1
    old, key = state.get("pick") or {}, [str(x) for x in key]
    best = None
    if old.get("key") == key and t0 - old["t"] < RESEARCH_SEC:
        if not old.get("plan"):
            fail(res, "sim_negative")        # 状態が変わっていないので、選び直さない
            return False
        try:
            got, back = simulate(old["plan"])
            best = (got, tuple(old["plan"]), back) if got >= old["got"] * 9 // 10 else None
        except RpcError as e:
            if classify_revert(e)[0].startswith("rpc_"):
                raise
    if best is None:
        best = search(res)
        state["pick"] = {"key": key, "t": t0, "plan": None, "got": 0}
    if best is None:
        fail(res, "sim_negative", json.dumps(res.get("sims")))
        return False
    got, plan, back = best
    try:
        gas = int(rpc("eth_estimateGas", [{"from": DRY_OWNER, "to": DRY_ADDR, "data": arb_data(*plan), "gas": hex(SIM_GAS)}, "latest", dry_override()]), 16)
    except Exception:  # noqa: BLE001
        gas = GAS_FALLBACK
    gas_price = int(rpc("eth_gasPrice", []), 16)
    if gas_price <= 0:                       # 12-27：0 は読めなかった値。ガス代 0 の黒字として数えない・依頼を出さない
        fail(res, "price_unreliable", "ガス単価が 0")
        return None
    cost = gas * gas_price
    net = got - cost
    net_usd = round(net / E18 * usd / 1e8, 4)
    res["candidate"] = {"direct": round(plan[0] / E18, 5), "via_crv": round(plan[1] / E18, 5), "profit_eth": round(got / E18, 6), "sold_back_cjpy": round(back / E18),
                        "gas": gas, "gwei": round(gas_price / 1e9, 3), "gas_eth": round(cost / E18, 6), "net_eth": round(net / E18, 6), "net_usd": net_usd}
    if net <= 0:
        fail(res, "sim_negative")
        return False
    state["pick"].update({"plan": list(plan), "got": got})
    res["sim_positive_now"] = 1
    # 本番の依頼。同じ機会は間を空ける（利益が 1 割より大きく変われば出し直す）。minProfit に届かなければ契約が取り消す
    asked, mp = state.get("intent") or {"t": 0, "got": 0}, min_profit_for(got, cost)
    if mp and (t0 - asked["t"] >= INTENT_AGAIN_SEC or abs(got - asked["got"]) > asked["got"] // 10):
        state["intent"] = {"t": t0, "got": got}
        res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Yamato の償還 {sum(plan) / E18:.3f} WETH 純益 {net / E18:.5f} ETH", "data": arb_data(*plan, mp)})
    eps = state.setdefault("episodes", [])
    # 12-27：間は、最後にプラスを見た時から測る（前は始まりから測り、10 分より長く続いた機会が 1 回欠けただけで、新しい機会として二重に数えた）
    if eps and "gone_block" in eps[-1] and t0 - eps[-1].get("last", eps[-1]["t"]) <= EPISODE_GAP_SEC:
        eps[-1].pop("gone_block")            # 少し消えて戻っただけ：同じ機会
    row = {"net_eth": round(net / E18, 6), "net_usd": net_usd}
    if not eps or "gone_block" in eps[-1]:   # 同じ機会は 1 回だけ数える
        eps.append({"block": head, "t": int(t0), **row})
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net_usd, 6)
    elif net_usd > eps[-1].get("best_usd", eps[-1]["net_usd"]):
        eps[-1]["best_usd"] = net_usd        # 開いた後に大きくなった分は、記録だけ（二重に数えない）
    eps[-1]["last"] = int(t0)
    return True


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# YamatoRedeemArb の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405260043610610041575f3560e01c806331f570721461004c5780637a4e4ecf1461006d5780638da5cb5b1461008c57806398404cf0146100c7575f80fd5b3661004857005b5f80fd5b348015610057575f80fd5b5061006b610066366004610ccd565b6100fb565b005b348015610078575f80fd5b5061006b610087366004610d42565b61067e565b348015610097575f80fd5b505f546100aa906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b3480156100d2575f80fd5b506100e66100e1366004610d77565b61073c565b604080519283526020830191909152016100be565b3373bbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb1415806101215750600154600114155b1561013f57604051630d84beff60e31b815260040160405180910390fd5b5f80808061014f85870187610da0565b93509350935093505f8411156101955761019573592878b920101946fb5915ab97961bc546f211cc73c02aaa39b223fe8d0a0e5c4f27ead9083c756cc25f600188610bbc565b82156102eb576040516370a0823160e01b81523060048201525f9073f939e0a03fb07f59a73314e73794be0e57ac1b4e906370a0823190602401602060405180830381865afa1580156101ea573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061020e9190610dcf565b905061024673656341ef90b622c6634e0573772ffb7f3669b9f373c02aaa39b223fe8d0a0e5c4f27ead9083c756cc260015f88610bbc565b6040516370a0823160e01b81523060048201526102e99073ca546ae6c3b2bb9fba2b6e5eeb0881097cece5b09073f939e0a03fb07f59a73314e73794be0e57ac1b4e905f90600190869084906370a0823190602401602060405180830381865afa1580156102b6573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102da9190610dcf565b6102e49190610dfa565b610bbc565b505b6040516370a0823160e01b81523060048201527302fe72b2e9ff717ebf3049333b184e9cd984f2579063d65a06b0908390731cfa5641c01406ab8ac350ded7d735ec41298372906370a0823190602401602060405180830381865afa158015610356573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061037a9190610dcf565b6103849190610dfa565b6040516001600160e01b031960e084901b16815260048101919091525f60248201526044015f604051808303815f87803b1580156103c0575f80fd5b505af11580156103d2573d5f803e3d5ffd5b5047925050811590506104445773c02aaa39b223fe8d0a0e5c4f27ead9083c756cc26001600160a01b031663d0e30db0826040518263ffffffff1660e01b81526004015f604051808303818588803b15801561042c575f80fd5b505af115801561043e573d5f803e3d5ffd5b50505050505b6040516370a0823160e01b81523060048201525f908390731cfa5641c01406ab8ac350ded7d735ec41298372906370a0823190602401602060405180830381865afa158015610495573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104b99190610dcf565b6104c39190610dfa565b905080156105105761050173592878b920101946fb5915ab97961bc546f211cc731cfa5641c01406ab8ac350ded7d735ec4129837260015f85610bbc565b61050c816001610e13565b6001555b6040516370a0823160e01b81523060048201525f9073c02aaa39b223fe8d0a0e5c4f27ead9083c756cc2906370a0823190602401602060405180830381865afa15801561055f573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105839190610dcf565b905061058f8a86610e13565b8110156105c857806105a18b87610e13565b60405163641518db60e11b8152600481019290925260248201526044015b60405180910390fd5b60405163095ea7b360e01b815273bbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb6004820152602481018b905273c02aaa39b223fe8d0a0e5c4f27ead9083c756cc29063095ea7b3906044016020604051808303815f875af1158015610631573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106559190610e26565b61067257604051633204506f60e01b815260040160405180910390fd5b50505050505050505050565b5f546001600160a01b031633146106a8576040516330cd747160e01b815260040160405180910390fd5b5f5460405163a9059cbb60e01b81526001600160a01b039182166004820152602481018390529083169063a9059cbb906044016020604051808303815f875af11580156106f7573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061071b9190610e26565b61073857604051633204506f60e01b815260040160405180910390fd5b5050565b5f805481906001600160a01b03163314610769576040516330cd747160e01b815260040160405180910390fd5b6001541561078a57604051633ef3337560e01b815260040160405180910390fd5b5f6107958587610e13565b9050805f036107b757604051636cd3dc2560e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f9073c02aaa39b223fe8d0a0e5c4f27ead9083c756cc2906370a0823190602401602060405180830381865afa158015610806573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082a9190610dcf565b6040516370a0823160e01b81523060048201529091505f90731cfa5641c01406ab8ac350ded7d735ec41298372906370a0823190602401602060405180830381865afa15801561087c573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108a09190610dcf565b6001805560408051602081018b90528082018a90526060810185905260808082018490528251808303909101815260a082019283905263701195a160e11b90925291925073bbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb9163e0232b42916109249173c02aaa39b223fe8d0a0e5c4f27ead9083c756cc291889160a401610e4c565b5f604051808303815f87803b15801561093b575f80fd5b505af115801561094d573d5f803e3d5ffd5b505050506001805461095f9190610dfa565b5f60018190556040516370a0823160e01b815230600482015291955090731cfa5641c01406ab8ac350ded7d735ec41298372906370a0823190602401602060405180830381865afa1580156109b6573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109da9190610dcf565b905081811115610a0a576109ee8282610dfa565b6040516302c8148960e21b81526004016105bf91815260200190565b6040516370a0823160e01b81523060048201525f9073c02aaa39b223fe8d0a0e5c4f27ead9083c756cc2906370a0823190602401602060405180830381865afa158015610a59573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a7d9190610dcf565b9050838111610a8c575f610a96565b610a968482610dfa565b9650861580610aa457508787105b15610acc5760405163c7cdcdad60e01b815260048101889052602481018990526044016105bf565b5f5460405163a9059cbb60e01b81526001600160a01b0390911660048201526024810182905273c02aaa39b223fe8d0a0e5c4f27ead9083c756cc29063a9059cbb906044016020604051808303815f875af1158015610b2d573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b519190610e26565b610b6e57604051633204506f60e01b815260040160405180910390fd5b60408051868152602081018890529081018890527f87efe79f362036cc4820341f6a35939a512b18c3432c5e367a6cfd09d41d74839060600160405180910390a15050505050935093915050565b60405163095ea7b360e01b81526001600160a01b0386811660048301526024820183905285169063095ea7b3906044016020604051808303815f875af1158015610c08573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c2c9190610e26565b610c4957604051633204506f60e01b815260040160405180910390fd5b604051630b68372160e31b81526004810184905260248101839052604481018290525f60648201526001600160a01b03861690635b41b908906084016020604051808303815f875af1158015610ca1573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cc59190610dcf565b505050505050565b5f805f60408486031215610cdf575f80fd5b83359250602084013567ffffffffffffffff80821115610cfd575f80fd5b818601915086601f830112610d10575f80fd5b813581811115610d1e575f80fd5b876020828501011115610d2f575f80fd5b6020830194508093505050509250925092565b5f8060408385031215610d53575f80fd5b82356001600160a01b0381168114610d69575f80fd5b946020939093013593505050565b5f805f60608486031215610d89575f80fd5b505081359360208301359350604090920135919050565b5f805f8060808587031215610db3575f80fd5b5050823594602084013594506040840135936060013592509050565b5f60208284031215610ddf575f80fd5b5051919050565b634e487b7160e01b5f52601160045260245ffd5b81810381811115610e0d57610e0d610de6565b92915050565b80820180821115610e0d57610e0d610de6565b5f60208284031215610e36575f80fd5b81518015158114610e45575f80fd5b9392505050565b60018060a01b03841681525f60208460208401526060604084015283518060608501525f5b81811015610e8d57858101830151858201608001528201610e71565b505f608082860101526080601f19601f8301168501019250505094935050505056fea26469706673582212208fd1d085fe74653862ac86e5571657fec0bdaccacd8a03b8e1cfc500230c754c64736f6c63430008180033"
