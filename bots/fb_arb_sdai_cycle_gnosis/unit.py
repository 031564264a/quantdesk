"""fb_arb_sdai_cycle_gnosis：Gnosis の一周の裁定 WXDAI -> sDAI -> wstETH -> GNO -> WXDAI（と逆回り）を、
毎ブロックの終わりの状態で試算して「先に出せていたか」を測る paper の単位。

作り手：builder-pc（Opus 5.5、2026-12-21 01:20 JST）。実資金なし・送信なし・鍵なし。
まねた相手（notes/earners/2026-12-21-gnosis-sdai-cycle.md・notes/ledger/gnosis-0x46e03db2.md）：
  送り主 0x6668a96e8da2ef7696bea7972329410942cf1336（EOA）→ 契約 0x46e03db2fe0cd09b71cc209f0e88f6c854b53e98、関数 0x7a2e2a25。
  証拠の取引（受領書は答え scout-20261221-0035-research34-gnosis、サーバーの中継の research レーン）：
    0x22b16f09c5efa9507ac743df9a592076515a3034f8080eb26843abd01b82d90b（ブロック 49888144、契約の WXDAI +6.0845、ガス 0.8858 xDAI）
    0xc81839a02e74f92571813b1c4f88ab215e7e66327898509e8dcf412e70bd889e（ブロック 49888152、+3.9099、ガス 0.3515）
    0x752bb8eb9f428cd762984192adb28488198018f1a117fe4feef3d8bf2fdcf16b（ブロック 49888159、+4.1647、ガス 0.4791）
  経路（受領書の ERC20 の出入りから読んだもの）：
    輪 A：WXDAI を sDAI 0xaf204776 に預ける（ERC4626 の deposit）→ プール 0x67209925 で sDAI -> wstETH
          → プール 0x38954fab で wstETH -> GNO → プール 0x0f9d54d9 で GNO -> WXDAI
    輪 B：プール 0x891f88fa で WXDAI -> sDAI → プール 0xb3341ca6 で sDAI -> wstETH → 以下同じ
  相手はガス代を 1,000〜2,000 gwei 払って順番を争っている（limits.yaml の Gnosis の上限は 5 gwei）。
やること（30 秒ごと）：
  1. 5 つのプールの Sync のログ（Uniswap v2 型）を前の回の続きから読み、各ブロックの終わりの準備金を復元する
     （最初の回だけ getReserves を eth_call で読む。型が v2 でないプールがあれば unsupported_pool に数えて輪から外す）。
  2. 動きのあったブロックと最新のブロックごとに、4 つの輪（A・B とその逆回り）の最適な投入額と利益を、
     v2 の式（getAmountOut と同じ整数計算）と sDAI の previewDeposit / previewRedeem の比で出す。
  3. 利益は WXDAI（Gnosis のラップした native、1 xDAI ≒ 1 ドル）で数え、ガス代（相手と同じ 40 万ガス × gasPrice、
     上限は limits.yaml と同じ 5 gwei）を引く。プラスなら機会。
  4. 速さ：機会が最初に見えたブロック（detect）と、それが消えたブロック（taker、プールを動かした取引）を比べ、
     こちらが見た時点（この回の最新ブロック）でまだ開いていれば won_race、それより前に消えていれば lost_race、
     分からなければ unknown。消した取引の受け手（Swap の to）が相手の契約かも数える（他人の利益は自分の数に入れない）。
割り込み（サンドイッチ・フロントラン）はしない。読むのは確定したブロックのログと状態だけ。未確定の取引は見ない。
本番用の契約は無い（この PC に solc が無い。相手は自己資金で回している見込み。フラッシュで借りる形にするのは次の段）。
自己完結（他の bot や quantdesk を import しない）。
"""
import time

import requests

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_arb_sdai_cycle_gnosis"
RELAY = "http://127.0.0.1:8545/paper/gnosis"

EARNER = "0x46e03db2fe0cd09b71cc209f0e88f6c854b53e98"
EARNER_EOA = "0x6668a96e8da2ef7696bea7972329410942cf1336"

WXDAI = "0xe91d153e0b41518a2ce8dd3d7944fa863463a97d"
SDAI = "0xaf204776c7245bf4147c2612bf6e5972ee483701"
WSTETH = "0x6c76971f98945ae98dd7d4dfca8711ebea946ea6"
GNO = "0x9c58bacc331c9aa871afd802db6379a98e80cedb"

# プール：番地 → 手数料（1 万分の何）。v2 型の 0.3% を既定にし、Swapr の swapFee() が読めればそれを使う。
POOLS = {
    "0x0f9d54d9ee044220a3925f9b97509811924fd269": 30,   # GNO/WXDAI
    "0x38954fab337e695737a305331d81494bed5f87ea": 30,   # wstETH/GNO
    "0x672099254bbbc741893bee2d556ed75ba8b71a37": 30,   # sDAI/wstETH
    "0x891f88fa18cc9c1e37aebdcf3a77eedf724d048b": 30,   # WXDAI/sDAI
    "0xb3341ca63b6cecf1e1a0d1a99bf0587f4c305652": 30,   # sDAI/wstETH（輪 B）
}
P_GNO_WX, P_WST_GNO, P_SDAI_WST_A, P_WX_SDAI, P_SDAI_WST_B = list(POOLS)

# 輪：段の並び。("vault_in") = WXDAI を sDAI に預ける、("vault_out") = sDAI を引き出す、(プール, 入れる通貨)
CYCLES = {
    "A": [("vault_in", WXDAI), (P_SDAI_WST_A, SDAI), (P_WST_GNO, WSTETH), (P_GNO_WX, GNO)],
    "A_rev": [(P_GNO_WX, WXDAI), (P_WST_GNO, GNO), (P_SDAI_WST_A, WSTETH), ("vault_out", SDAI)],
    "B": [(P_WX_SDAI, WXDAI), (P_SDAI_WST_B, SDAI), (P_WST_GNO, WSTETH), (P_GNO_WX, GNO)],
    "B_rev": [(P_GNO_WX, WXDAI), (P_WST_GNO, GNO), (P_SDAI_WST_B, WSTETH), (P_WX_SDAI, SDAI)],
}

SYNC_TOPIC = "0x1c411e9a96e071241c2f21f7726b17ae89e3cab4c78be50e062b03a9fffbbad1"
SWAP_TOPIC = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
SEL_RESERVES = "0x0902f1ac"
SEL_TOKEN0 = "0x0dfe1681"
SEL_TOKEN1 = "0xd21220a7"
SEL_SWAPFEE = "0x54cf2aeb"          # Swapr の swapFee()
SEL_PREVIEW_DEPOSIT = "0xef8b30f7"
SEL_PREVIEW_REDEEM = "0x4cdad506"

GAS_UNITS = 400_000                  # 相手の gas_used 325k〜426k
GAS_GWEI_CAP = 5.0                   # live/limits.yaml の max_gas_gwei（gnosis: 5）と同じ
SIM_GAS = hex(3_000_000)             # eth_call に付けるガス上限
MIN_NET = 0.05                       # WXDAI。これ未満は機会に数えない
MAX_IN = 5_000 * 10 ** 18            # 投入額の上限（相手は 210〜260 WXDAI）
MAX_BLOCKS_BACK = 360                # 最初の回・途切れたときにさかのぼる幅（5 秒 × 360 = 30 分）
MAX_EVAL_BLOCKS = 40                 # 1 回に評価するブロックの数
EPISODE_KEEP = 200

SESSION = requests.Session()


class RpcError(Exception):
    pass


def rpc(method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.exceptions.ConnectionError:
        # 中継の接続切れは 1 回だけ新しい接続でやり直す（fb_liq_moonwell_base と同じ）
        time.sleep(0.2)
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(str(j["error"])[:200])
    return j["result"]


def eth_call(to, data, block="latest"):
    return rpc("eth_call", [{"to": to, "data": data, "gas": SIM_GAS}, block])


def words(hexstr):
    b = hexstr[2:] if hexstr.startswith("0x") else hexstr
    return [int(b[i:i + 64], 16) for i in range(0, len(b) - len(b) % 64, 64)]


def addr_of(hexstr):
    return "0x" + hexstr[-40:].lower()


# ---------- 計算（オフラインで試せる純粋な関数） ----------
def v2_out(amount_in, r_in, r_out, fee_bps):
    """Uniswap v2 の getAmountOut と同じ整数計算。"""
    if amount_in <= 0 or r_in <= 0 or r_out <= 0:
        return 0
    a = amount_in * (10_000 - fee_bps)
    return a * r_out // (r_in * 10_000 + a)


def leg_out(amount, leg, pools, rate):
    """1 段の出力。pools: {番地: {"t0","t1","r0","r1","fee"}}、rate: (previewDeposit(1e18), previewRedeem(1e18))。"""
    where, tok_in = leg
    if where == "vault_in":
        return amount * rate[0] // 10 ** 18
    if where == "vault_out":
        return amount * rate[1] // 10 ** 18
    p = pools.get(where)
    if not p:
        return 0
    if tok_in == p["t0"]:
        return v2_out(amount, p["r0"], p["r1"], p["fee"])
    if tok_in == p["t1"]:
        return v2_out(amount, p["r1"], p["r0"], p["fee"])
    return 0


def cycle_out(amount, legs, pools, rate):
    x = amount
    for leg in legs:
        x = leg_out(x, leg, pools, rate)
        if x <= 0:
            return 0
    return x


def best_size(legs, pools, rate, max_in=MAX_IN):
    """利益 = 出力 - 投入 を最大にする投入額（凹なので三分探索）。戻り値 (投入, 利益 wei)。"""
    lo, hi = 10 ** 15, max_in
    if cycle_out(lo, legs, pools, rate) <= lo:
        return 0, 0
    for _ in range(120):
        if hi - lo < 10 ** 15:
            break
        m1 = lo + (hi - lo) // 3
        m2 = hi - (hi - lo) // 3
        if cycle_out(m1, legs, pools, rate) - m1 < cycle_out(m2, legs, pools, rate) - m2:
            lo = m1
        else:
            hi = m2
    x = (lo + hi) // 2
    return x, cycle_out(x, legs, pools, rate) - x


def gas_cost_xdai(gas_price_wei):
    gp = min(gas_price_wei, int(GAS_GWEI_CAP * 1e9))
    return GAS_UNITS * gp / 1e18


def evaluate(pools, rate, gas_price_wei, cycles=CYCLES):
    """全部の輪を試算し、一番良いもの (名前, 投入 WXDAI, 粗利 WXDAI, 純益 WXDAI) を返す。"""
    gas = gas_cost_xdai(gas_price_wei)
    best = (None, 0.0, 0.0, -gas)
    for name, legs in cycles.items():
        if any(leg[0] not in ("vault_in", "vault_out") and leg[0] not in pools for leg in legs):
            continue
        amt, prof = best_size(legs, pools, rate)
        if amt <= 0:
            continue
        gross = prof / 1e18
        net = gross - gas
        if net > best[3]:
            best = (name, amt / 1e18, gross, net)
    return best


def apply_syncs(pools, logs):
    """Sync のログを準備金に当てる。戻り値：{ブロック: {プール: (r0, r1)}}（そのブロックの最後の値）。"""
    per_block = {}
    for lg in sorted(logs, key=lambda x: (int(x["blockNumber"], 16), int(x.get("logIndex", "0x0"), 16))):
        a = lg["address"].lower()
        if a not in pools or not lg.get("topics") or lg["topics"][0].lower() != SYNC_TOPIC:
            continue
        w = words(lg["data"])
        if len(w) < 2:
            continue
        per_block.setdefault(int(lg["blockNumber"], 16), {})[a] = (w[0], w[1])
    return per_block


def race_verdict(detect_block, taker_block, seen_block):
    """機会が detect_block の終わりに開き、taker_block に消えた。こちらが見たのは seen_block の後。"""
    if taker_block is None:
        return "won_race" if seen_block is not None and seen_block >= detect_block else "unknown"
    if seen_block is not None and seen_block < taker_block:
        return "won_race"
    if seen_block is not None and seen_block >= taker_block:
        return "lost_race"
    return "unknown"


# ---------- サーバーで動く部分 ----------
def load_pools(state, res):
    pools = state.get("pools")
    if pools:
        return pools
    pools = {}
    for a, fee in POOLS.items():
        try:
            t0 = addr_of(eth_call(a, SEL_TOKEN0))
            t1 = addr_of(eth_call(a, SEL_TOKEN1))
            r = words(eth_call(a, SEL_RESERVES))
            if len(r) < 2:
                raise RpcError("no reserves")
        except Exception as e:  # noqa: BLE001
            res["unsupported_pool"][a] = str(e)[:80]
            continue
        f = fee
        try:
            sf = words(eth_call(a, SEL_SWAPFEE))
            if sf and 0 < sf[0] < 1000:
                f = int(sf[0])
        except Exception:  # noqa: BLE001
            pass
        pools[a] = {"t0": t0, "t1": t1, "r0": r[0], "r1": r[1], "fee": f}
    state["pools"] = pools
    state["pools_block"] = int(rpc("eth_blockNumber", []), 16)
    return pools


def read_rate():
    one = hex(10 ** 18)[2:].rjust(64, "0")
    dep = words(eth_call(SDAI, SEL_PREVIEW_DEPOSIT + one))[0]
    red = words(eth_call(SDAI, SEL_PREVIEW_REDEEM + one))[0]
    return dep, red


def _step(state, res):
    pools = load_pools(state, res)
    if len(pools) < 3:
        res["fail_kind"]["pools_missing"] = res["fail_kind"].get("pools_missing", 0) + 1
        return
    head = int(rpc("eth_blockNumber", []), 16)
    start = max(state.get("last_block", state["pools_block"]) + 1, head - MAX_BLOCKS_BACK)
    if start > head:
        return
    logs = rpc("eth_getLogs", [{"address": list(pools), "fromBlock": hex(start), "toBlock": hex(head),
                                "topics": [[SYNC_TOPIC, SWAP_TOPIC]]}])
    per_block = apply_syncs(pools, logs)
    swaps = {}
    for lg in logs:
        if lg["topics"][0].lower() == SWAP_TOPIC and len(lg["topics"]) >= 3:
            swaps.setdefault(int(lg["blockNumber"], 16), []).append(
                {"tx": lg["transactionHash"], "pool": lg["address"].lower(), "to": addr_of(lg["topics"][2])})
    rate = read_rate()
    gp = int(rpc("eth_gasPrice", []), 16)
    res["gas_gwei"] = round(gp / 1e9, 3)
    res["sdai_rate"] = [rate[0], rate[1]]

    blocks = sorted(per_block)
    if len(blocks) > MAX_EVAL_BLOCKS:
        # 古い分は準備金だけ当てて評価しない
        for b in blocks[:-MAX_EVAL_BLOCKS]:
            for a, (r0, r1) in per_block[b].items():
                pools[a]["r0"], pools[a]["r1"] = r0, r1
        res["skipped_blocks"] = len(blocks) - MAX_EVAL_BLOCKS
        blocks = blocks[-MAX_EVAL_BLOCKS:]
    open_ep = state.get("open_ep")   # まだ開いている機会 {"detect","cycle","net","first_seen"}
    races = []
    best_seen = None
    for b in blocks:
        for a, (r0, r1) in per_block[b].items():
            pools[a]["r0"], pools[a]["r1"] = r0, r1
        name, amt, gross, net = evaluate(pools, rate, gp)
        if best_seen is None or net > best_seen["net"]:
            best_seen = {"block": b, "cycle": name, "in": round(amt, 3), "gross": round(gross, 5), "net": round(net, 5)}
        if net >= MIN_NET:
            if not open_ep:
                open_ep = {"detect": b, "cycle": name, "net": net, "in": amt, "first_seen": None}
            elif net > open_ep["net"]:
                open_ep.update(net=net, cycle=name, **{"in": amt})
        elif open_ep:
            takers = swaps.get(b, [])
            v = race_verdict(open_ep["detect"], b, open_ep.get("first_seen") or head)
            races.append({"detect_block": open_ep["detect"], "taker_block": b, "race": v, "cycle": open_ep["cycle"],
                          "net_wxdai": round(open_ep["net"], 5), "in_wxdai": round(open_ep["in"], 2),
                          "taker_tx": takers[0]["tx"] if takers else None,
                          "taker_is_earner": any(t["to"] == EARNER for t in takers)})
            open_ep = None
    # 最新の状態でもう一度（ログの無いブロックでも機会は残る）
    name, amt, gross, net = evaluate(pools, rate, gp)
    res["latest"] = {"block": head, "cycle": name, "in": round(amt, 3), "gross": round(gross, 5), "net": round(net, 5)}
    if net >= MIN_NET:
        if not open_ep:
            open_ep = {"detect": head, "cycle": name, "net": net, "in": amt, "first_seen": head}
        elif open_ep.get("first_seen") is None:
            open_ep["first_seen"] = head
    elif open_ep:
        open_ep = None
    state["open_ep"] = open_ep
    state["last_block"] = head
    res["best_in_window"] = best_seen
    res["blocks_with_sync"] = len(per_block)
    res["races"] = races
    rc = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0, "taker_is_earner": 0})
    for r in races:
        rc[r["race"]] += 1
        rc["taker_is_earner"] += 1 if r["taker_is_earner"] else 0
        res["opportunities"] += 1
        if r["race"] == "won_race":
            # 先に見えていた機会だけ自分の見込みに数える（相手の受領書の利益は数えない）
            res["positive"] += 1
            res["est_net_usd"] += r["net_wxdai"]
    res["race_cum"] = dict(rc)
    if open_ep and open_ep.get("first_seen") is not None:
        res["open_opportunity"] = {k: (round(v, 5) if isinstance(v, float) else v) for k, v in open_ep.items()}
    res["est_net_usd"] = round(res["est_net_usd"], 5)


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "fail_kind": {}, "unsupported_pool": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res
