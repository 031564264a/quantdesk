"""fb_arb_sdai_cycle_gnosis：Gnosis の一周の裁定 WXDAI -> sDAI -> wstETH -> GNO -> WXDAI（と逆回り）を、
ブロックの終わりの状態で試算して「先に出せていたか」を測る paper の単位。

作り手：builder-pc（Opus 5.5、2026-12-21 01:20 JST、01:40 にプールの型の答えで直した）。実資金なし・送信なし・鍵なし。
まねた相手（notes/earners/2026-12-21-gnosis-sdai-cycle.md・notes/ledger/gnosis-0x46e03db2.md）：
  送り主 0x6668a96e8da2ef7696bea7972329410942cf1336（EOA）→ 契約 0x46e03db2fe0cd09b71cc209f0e88f6c854b53e98、関数 0x7a2e2a25。
  証拠の取引（受領書は答え scout-20261221-0035-research34-gnosis・scout-20261221-0110-gnosis-sdai-cycle、中継の research レーン）：
    0x22b16f09c5efa9507ac743df9a592076515a3034f8080eb26843abd01b82d90b（ブロック 49888144・位置 3、契約の WXDAI +6.0845、ガス 0.8858 xDAI）
    0xc81839a02e74f92571813b1c4f88ab215e7e66327898509e8dcf412e70bd889e（ブロック 49888152、+3.9099、ガス 0.3515）
    0x752bb8eb9f428cd762984192adb28488198018f1a117fe4feef3d8bf2fdcf16b（ブロック 49888159・位置 3、+4.1647、ガス 0.4791。
      Balancer V2 の vault 0xba12…の FlashLoan のログ 0x0d7d75e0 あり ＝ WXDAI を借りて回している）
  プールの型（答え scout-20261221-0110-gnosis-sdai-cycle の token0/token1/fee/getCode）：
    0x0f9d54d9 GNO/WXDAI ＝ Uniswap v2 型（fee() なし、Sync・Swap のログ）
    0x38954fab wstETH/GNO ＝ Uniswap v3（fee 3000、コードに工場 0xe32f7dd7…89b1）
    0x67209925 wstETH/sDAI ＝ Uniswap v3（fee 3000）
    0x891f88fa sDAI/WXDAI ＝ v3 型だが工場 0xf78031cb（Uniswap の工場ではない）→ Uniswap の QuoterV2 では読めないので外した
    0xb3341ca6 wstETH/sDAI ＝ Curve の crypto 型（coins(0) = wstETH、工場 0x98ee851a、ログ 0x143f1f8e = TokenExchange）→ get_dy で読む
    （工場・coins は答え fb-20261221-0120-gnosis-cycle-pools、01:30 JST。0x0f9d54d9 の工場は 0xc35dadb6 = SushiSwap v2 ＝ 手数料 0.3%）
  輪（相手と同じ段）：
    A    ：WXDAI を sDAI 0xaf204776 に預ける（ERC4626）→ v3 sDAI->wstETH → v3 wstETH->GNO → v2 GNO->WXDAI（0x752bb8eb と同じ）
    A_rev：v2 WXDAI->GNO → v3 GNO->wstETH → v3 wstETH->sDAI → sDAI を引き出す
    D    ：WXDAI を sDAI に預ける → Curve sDAI->wstETH（0xb3341ca6、相手の 0x22b16f09 の 2 段目）→ v3 wstETH->GNO → v2 GNO->WXDAI
    D_rev：その逆
  相手はガス代を 1,000〜2,000 gwei 払って順番を争っている（limits.yaml の Gnosis の上限は 5 gwei）。
やること（30 秒ごと）：
  1. 4 つのプールのログ（v2 の Sync・Swap、v3 の Swap）を前の回の続きから読み、動きのあったブロックを並べる。
     v2 の準備金は Sync から復元する（最初の回だけ getReserves を eth_call）。
  2. 動きのあったブロック（新しい方から MAX_EVAL_BLOCKS）と最新のブロックで、輪ごとに小さな額で試し、プラスの輪だけ額を振って
     最適な投入額と利益を出す。v3 の段は Uniswap の QuoterV2 の quoteExactInput を、そのブロックの状態で eth_call（ガス上限 SIM_GAS）。
     Curve の段は get_dy の eth_call。v2 の段は getAmountOut と同じ整数計算、sDAI は previewDeposit / previewRedeem の eth_call。
  3. 利益は WXDAI（Gnosis のラップした native ≒ 1 ドル）で数え、ガス代（相手と同じ 40 万ガス × min(gasPrice, 5 gwei)）を引く。
  4. 速さ：機会が開いたブロック（detect）と消えたブロック（taker）と、こちらが見た時点（その回の最新ブロック）を比べて
     won_race / lost_race / unknown。消した取引の受け手が相手の契約かも数える。自分の est_net_usd には won_race の分だけ入れる。
割り込み（サンドイッチ・フロントラン）はしない。読むのは確定したブロックのログと状態だけ。未確定の取引は見ない。
本番用の契約は無い（この PC に solc が無い。作るなら Balancer V2 の vault で借りる → 輪 → 返す → 届かなければ取り消す）。
自己完結（他の bot や quantdesk を import しない）。
"""
import time

import requests

INTERVAL_SEC = 30
ENABLED = False   # 02:00 QuoterV2 0x7e9cb349 は Gnosis にコード無し（答え fb-20261221-0145-gnosis-quoter）。番地が分かるまで止める
NAME = "fb_arb_sdai_cycle_gnosis"
RELAY = "http://127.0.0.1:8545/paper/gnosis"

EARNER = "0x46e03db2fe0cd09b71cc209f0e88f6c854b53e98"

WXDAI = "0xe91d153e0b41518a2ce8dd3d7944fa863463a97d"
SDAI = "0xaf204776c7245bf4147c2612bf6e5972ee483701"
WSTETH = "0x6c76971f98945ae98dd7d4dfca8711ebea946ea6"
GNO = "0x9c58bacc331c9aa871afd802db6379a98e80cedb"

V2_GNO_WX = "0x0f9d54d9ee044220a3925f9b97509811924fd269"
V3_WST_GNO = "0x38954fab337e695737a305331d81494bed5f87ea"
V3_WST_SDAI = "0x672099254bbbc741893bee2d556ed75ba8b71a37"
CURVE_WST_SDAI = "0xb3341ca63b6cecf1e1a0d1a99bf0587f4c305652"
POOLS = (V2_GNO_WX, V3_WST_GNO, V3_WST_SDAI, CURVE_WST_SDAI)
V2_FEE_BPS = 30                      # SushiSwap v2（工場 0xc35dadb6、答え fb-20261221-0120-gnosis-cycle-pools）の 0.3%
QUOTER = "0x7e9cb3499a6cee3babe5c8a3d328ec4a7a9c5dbd"   # Uniswap QuoterV2（Gnosis。工場 0xe32f7dd7 と同じ一式。起動時に getCode で確かめる）

# 段：("vault_in",) / ("vault_out",) / ("v2", 入れる通貨) / ("v3", [通貨, 手数料, 通貨, 手数料, 通貨 ...]) / ("curve", 入れる通貨, 出る通貨)
CYCLES = {
    "A": [("vault_in",), ("v3", [SDAI, 3000, WSTETH, 3000, GNO]), ("v2", GNO)],
    "A_rev": [("v2", WXDAI), ("v3", [GNO, 3000, WSTETH, 3000, SDAI]), ("vault_out",)],
    "D": [("vault_in",), ("curve", SDAI, WSTETH), ("v3", [WSTETH, 3000, GNO]), ("v2", GNO)],
    "D_rev": [("v2", WXDAI), ("v3", [GNO, 3000, WSTETH]), ("curve", WSTETH, SDAI), ("vault_out",)],
}

SYNC_TOPIC = "0x1c411e9a96e071241c2f21f7726b17ae89e3cab4c78be50e062b03a9fffbbad1"
V2_SWAP_TOPIC = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
V3_SWAP_TOPIC = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
SEL_RESERVES = "0x0902f1ac"
SEL_TOKEN0 = "0x0dfe1681"
SEL_QUOTE_IN = "0xcdca1753"          # quoteExactInput(bytes,uint256)
SEL_COINS = "0xc6610657"             # Curve の coins(uint256)
SEL_GET_DY = "0x556d6e9f"            # Curve の get_dy(uint256,uint256,uint256)
SEL_PREVIEW_DEPOSIT = "0xef8b30f7"
SEL_PREVIEW_REDEEM = "0x4cdad506"

GAS_UNITS = 400_000                  # 相手の gas_used 325k〜426k
GAS_GWEI_CAP = 5.0                   # live/limits.yaml の max_gas_gwei（gnosis: 5）と同じ
SIM_GAS = hex(3_000_000)             # eth_call に付けるガス上限
MIN_NET = 0.05                       # WXDAI。これ未満は機会に数えない
PROBE = 20 * 10 ** 18                # 試しの額（WXDAI）
SIZES = (50, 120, 250, 500, 1000, 2000)   # 振る額（WXDAI）。相手は 210〜260
MAX_BLOCKS_BACK = 360                # 最初の回・途切れたときにさかのぼる幅（5 秒 × 360 = 30 分）
MAX_EVAL_BLOCKS = 6                  # 1 回に評価する過去のブロックの数（新しい方から）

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


def tag(block):
    return block if isinstance(block, str) else hex(block)


# ---------- 計算（オフラインで試せる純粋な関数） ----------
def v2_out(amount_in, r_in, r_out, fee_bps=V2_FEE_BPS):
    """Uniswap v2 の getAmountOut と同じ整数計算。"""
    if amount_in <= 0 or r_in <= 0 or r_out <= 0:
        return 0
    a = amount_in * (10_000 - fee_bps)
    return a * r_out // (r_in * 10_000 + a)


def encode_path(items):
    """[通貨, 手数料, 通貨, ...] → Uniswap v3 の path（20 + 3 + 20 ...）。"""
    out = ""
    for i, x in enumerate(items):
        out += x[2:].lower() if i % 2 == 0 else hex(x)[2:].rjust(6, "0")
    return out


def quote_calldata(items, amount):
    path = encode_path(items)
    n = len(path) // 2
    padded = path + "0" * ((64 - len(path) % 64) % 64)
    return (SEL_QUOTE_IN + hex(0x40)[2:].rjust(64, "0") + hex(amount)[2:].rjust(64, "0")
            + hex(n)[2:].rjust(64, "0") + padded)


def gas_cost_xdai(gas_price_wei):
    gp = min(gas_price_wei, int(GAS_GWEI_CAP * 1e9))
    return GAS_UNITS * gp / 1e18


def race_verdict(detect_block, taker_block, seen_block):
    """機会が detect_block の終わりに開き、taker_block に消えた。こちらが見たのは seen_block。"""
    if taker_block is None:
        return "won_race" if seen_block is not None and seen_block >= detect_block else "unknown"
    if seen_block is not None and seen_block < taker_block:
        return "won_race"
    if seen_block is not None and seen_block >= taker_block:
        return "lost_race"
    return "unknown"


def apply_syncs(logs):
    """v2 の Sync → {ブロック: (r0, r1)}（そのブロックの最後の値）。"""
    out = {}
    for lg in sorted(logs, key=lambda x: (int(x["blockNumber"], 16), int(x.get("logIndex", "0x0"), 16))):
        if lg["address"].lower() != V2_GNO_WX or not lg.get("topics") or lg["topics"][0].lower() != SYNC_TOPIC:
            continue
        w = words(lg["data"])
        if len(w) >= 2:
            out[int(lg["blockNumber"], 16)] = (w[0], w[1])
    return out


class Market:
    """1 つのブロックの終わりの状態で輪を回す。v3 と sDAI は eth_call、v2 は手元の計算。"""

    def __init__(self, block, v2, gno_is_t0, rate, call=None, curve_idx=None):
        self.block = block
        self.curve_idx = curve_idx or {}   # {通貨: Curve の番号}
        self.v2 = v2              # (r0, r1)
        self.gno_is_t0 = gno_is_t0
        self.rate = rate          # (previewDeposit(1e18), previewRedeem(1e18))
        self.call = call or eth_call
        self.n_calls = 0

    def leg(self, amount, leg):
        kind = leg[0]
        if kind == "vault_in":
            return amount * self.rate[0] // 10 ** 18
        if kind == "vault_out":
            return amount * self.rate[1] // 10 ** 18
        if kind == "v2":
            r0, r1 = self.v2
            r_gno, r_wx = (r0, r1) if self.gno_is_t0 else (r1, r0)
            return v2_out(amount, r_gno, r_wx) if leg[1] == GNO else v2_out(amount, r_wx, r_gno)
        if kind == "curve":
            if leg[1] not in self.curve_idx or leg[2] not in self.curve_idx:
                return 0
            self.n_calls += 1
            data = (SEL_GET_DY + hex(self.curve_idx[leg[1]])[2:].rjust(64, "0")
                    + hex(self.curve_idx[leg[2]])[2:].rjust(64, "0") + hex(amount)[2:].rjust(64, "0"))
            try:
                w = words(self.call(CURVE_WST_SDAI, data, tag(self.block)))
            except RpcError as e:
                if "revert" in str(e).lower():
                    return 0
                raise
            return w[0] if w else 0
        if kind == "v3":
            self.n_calls += 1
            try:
                ret = self.call(QUOTER, quote_calldata(leg[1], amount), tag(self.block))
            except RpcError as e:
                if "revert" in str(e).lower():
                    return 0      # 流動性が足りない・値の幅を超えた（quoter のリバート）
                raise             # 古いブロックの状態が無いなど（rpc_old_state に数える）
            w = words(ret)
            return w[0] if w else 0
        return 0

    def run(self, amount, legs):
        x = amount
        for lg in legs:
            x = self.leg(x, lg)
            if x <= 0:
                return 0
        return x

    def best(self, legs):
        """試しの額でプラスなら額を振る。戻り値 (投入 wei, 利益 wei)。"""
        if self.run(PROBE, legs) <= PROBE:
            return 0, 0
        best = (PROBE, self.run(PROBE, legs) - PROBE)
        for s in SIZES:
            amt = s * 10 ** 18
            p = self.run(amt, legs) - amt
            if p > best[1]:
                best = (amt, p)
            elif p < best[1]:
                break
        return best


def evaluate(market, gas_price_wei, cycles=CYCLES):
    """全部の輪を試算し、一番良いもの (名前, 投入 WXDAI, 粗利 WXDAI, 純益 WXDAI) を返す。"""
    gas = gas_cost_xdai(gas_price_wei)
    best = (None, 0.0, 0.0, -gas)
    for name, legs in cycles.items():
        amt, prof = market.best(legs)
        if amt <= 0:
            continue
        gross = prof / 1e18
        net = gross - gas
        if net > best[3]:
            best = (name, amt / 1e18, gross, net)
    return best


# ---------- サーバーで動く部分 ----------
def setup(state, res):
    if state.get("ready"):
        return True
    code = rpc("eth_getCode", [QUOTER, "latest"])
    if not code or len(code) < 100:
        res["fail_kind"]["quoter_missing"] = 1
        return False
    t0 = addr_of(eth_call(V2_GNO_WX, SEL_TOKEN0))
    r = words(eth_call(V2_GNO_WX, SEL_RESERVES))
    state["gno_is_t0"] = (t0 == GNO)
    idx = {}
    for i in (0, 1):
        try:
            idx[addr_of(eth_call(CURVE_WST_SDAI, SEL_COINS + hex(i)[2:].rjust(64, "0")))] = i
        except RpcError:
            pass
    if not (WSTETH in idx and SDAI in idx):
        res["fail_kind"]["curve_coins_mismatch"] = 1   # 輪 D は回らない（0 を返す）
    state["curve_idx"] = idx
    state["v2"] = [r[0], r[1]]
    state["last_block"] = int(rpc("eth_blockNumber", []), 16)
    state["ready"] = True
    return True


def read_rate(block):
    one = hex(10 ** 18)[2:].rjust(64, "0")
    dep = words(eth_call(SDAI, SEL_PREVIEW_DEPOSIT + one, tag(block)))[0]
    red = words(eth_call(SDAI, SEL_PREVIEW_REDEEM + one, tag(block)))[0]
    return dep, red


def _step(state, res):
    if not setup(state, res):
        return
    head = int(rpc("eth_blockNumber", []), 16)
    start = max(state["last_block"] + 1, head - MAX_BLOCKS_BACK)
    if start > head:
        return
    logs = rpc("eth_getLogs", [{"address": list(POOLS), "fromBlock": hex(start), "toBlock": hex(head),
                                "topics": [[SYNC_TOPIC, V2_SWAP_TOPIC, V3_SWAP_TOPIC]]}])
    syncs = apply_syncs(logs)
    swaps = {}
    for lg in logs:
        t0 = lg["topics"][0].lower()
        if t0 in (V2_SWAP_TOPIC, V3_SWAP_TOPIC) and len(lg["topics"]) >= 3:
            swaps.setdefault(int(lg["blockNumber"], 16), []).append(
                {"tx": lg["transactionHash"], "pool": lg["address"].lower(), "to": addr_of(lg["topics"][2])})
    gp = int(rpc("eth_gasPrice", []), 16)
    res["gas_gwei"] = round(gp / 1e9, 3)
    rate = read_rate(head)
    res["sdai_rate"] = [rate[0], rate[1]]

    active = sorted(set(swaps) | set(syncs))
    eval_blocks = active[-MAX_EVAL_BLOCKS:]
    res["active_blocks"] = len(active)
    res["skipped_blocks"] = len(active) - len(eval_blocks)
    v2 = list(state["v2"])
    open_ep = state.get("open_ep")
    races = []
    best_seen = None
    n_calls = 0
    for b in active:
        if b in syncs:
            v2 = list(syncs[b])
        if b not in eval_blocks:
            continue
        m = Market(b, tuple(v2), state["gno_is_t0"], rate, curve_idx=state.get("curve_idx"))
        try:
            name, amt, gross, net = evaluate(m, gp)
        except RpcError as e:
            res["fail_kind"]["rpc_old_state"] = res["fail_kind"].get("rpc_old_state", 0) + 1
            res["last_rpc_error"] = str(e)[:120]
            continue
        n_calls += m.n_calls
        if best_seen is None or net > best_seen["net"]:
            best_seen = {"block": b, "cycle": name, "in": round(amt, 2), "gross": round(gross, 5), "net": round(net, 5)}
        if net >= MIN_NET:
            if not open_ep:
                open_ep = {"detect": b, "cycle": name, "net": net, "in": amt, "first_seen": None}
            elif net > open_ep["net"]:
                open_ep.update({"net": net, "cycle": name, "in": amt})
        elif open_ep:
            takers = swaps.get(b, [])
            v = race_verdict(open_ep["detect"], b, open_ep.get("first_seen") or head)
            races.append({"detect_block": open_ep["detect"], "taker_block": b, "race": v, "cycle": open_ep["cycle"],
                          "net_wxdai": round(open_ep["net"], 5), "in_wxdai": round(open_ep["in"], 2),
                          "taker_tx": takers[0]["tx"] if takers else None,
                          "taker_is_earner": any(t["to"] == EARNER for t in takers)})
            open_ep = None
    state["v2"] = v2
    # 最新のブロックでもう一度（ログの無いブロックでも機会は残る）
    m = Market(head, tuple(v2), state["gno_is_t0"], rate, curve_idx=state.get("curve_idx"))
    name, amt, gross, net = evaluate(m, gp)
    n_calls += m.n_calls
    res["latest"] = {"block": head, "cycle": name, "in": round(amt, 2), "gross": round(gross, 5), "net": round(net, 5)}
    if net >= MIN_NET:
        if not open_ep:
            open_ep = {"detect": head, "cycle": name, "net": net, "in": amt, "first_seen": head}
        elif open_ep.get("first_seen") is None:
            open_ep["first_seen"] = head
    elif open_ep:
        open_ep = None      # 動きのログが無いまま消えた（sDAI の比の変化など）
    state["open_ep"] = open_ep
    state["last_block"] = head
    res["quote_calls"] = n_calls
    res["best_in_window"] = best_seen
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
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res
