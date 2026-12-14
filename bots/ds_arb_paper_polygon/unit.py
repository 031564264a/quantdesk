"""ds_arb_paper_polygon（runner の単位）: Polygon の V2 型 DEX 2 社のあいだの往復を、実見積もりで測る。

直した点（判定役の指示 2）:
- 第1脚 getAmountsOut の出力量（実測）をそのまま第2脚の入力にする。第2脚も実見積もり。
- 純益 = (往復後の USDC 実額 - 開始 USDC) × USDC 実価格 - 実測ガス価格×ガス。DEX の手数料は
  getAmountsOut の出力量に既に織り込まれているので、手数料を二重に引かない。
- 0.5 USDC（確認用）と 100 USDC（推定用）を別々に測り、混ぜない。
- 同一の往復取引を送らない eth_call（原子性の確認）は用意できないので verified=false と明記する。
- 買う DEX と売る DEX の順序を両方回す（往復の両方向を別々に測る）。

まねる相手（0→1 はしない）: notes/earners/polygon-0xafd2e429.md（呼び出し先
0x25a4b842cb200e9148ff5a11babf80488c8d8b07、selector 0xd9f0f7f5）と
notes/earners/polygon-0xb747a8d8.md（呼び出し先 0xcea0bb7dc9c3ec45036642153360cf179702019c、
selector 0x2f139e4f）。scout の自動記録（未確認）で、関数名は u_earner_verify / Opus が確かめる。
送信・署名・鍵・ファイル操作はしない。読み取りは中継の paper レーンだけ。
"""
import time

import requests
from eth_abi import decode, encode

INTERVAL_SEC = 300
ENABLED = True

RELAY = "http://127.0.0.1:8545"
LANE = "paper"
CHAIN = "polygon"
CALLER = "ds_arb_paper_polygon"

USDC = "0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359"
USDC_E = "0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174"
WMATIC = "0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270"
WETH = "0x7ceB23fD6bC0adD59E62ac25578270cFf1b9f619"

# V2 型（getAmountsOut(uint256,address[]) = 0xd06ca61f）のルーターだけを使う。
ROUTERS = [
    ("quickswap_v2", "0xa5E0829CaCEd8FfDD4De3c43696c57F7D7A678ff"),
    ("sushiswap_v2", "0x1b02dA8Cb0d097eB8D57A175b88c7D8b47997506"),
]
MIDS = [("WMATIC", WMATIC), ("WETH", WETH), ("USDC.e", USDC_E)]
SIZES = [("verify_0p5", 500_000), ("est_100", 100_000_000)]  # USDC は 6 桁

GAS_UNITS = 300_000  # 2 回の swap の想定（実測できないので仮定。出力に明記する）
SEL_GET_AMOUNTS_OUT = "0xd06ca61f"
MAX_ROUTES_OUT = 12


def rpc(method, params, timeout=15):
    r = requests.post(
        f"{RELAY}/{LANE}/{CHAIN}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER, "Content-Type": "application/json"},
        timeout=timeout,
    )
    j = r.json()
    if "result" not in j:
        raise RuntimeError(str(j.get("error"))[:160])
    return j["result"]


def prices():
    """実価格（llama）。USDC とガス用の POL を取る。取れなければ None。"""
    ids = [f"polygon:{USDC}", f"polygon:{USDC_E}", f"polygon:{WMATIC}", f"polygon:{WETH}"]
    out, err = {}, 0
    try:
        j = requests.get("https://coins.llama.fi/prices/current/" + ",".join(ids), timeout=20).json()
        for k, v in (j.get("coins") or {}).items():
            addr = k.split(":")[-1].lower()
            p = v.get("price")
            if isinstance(p, (int, float)) and p > 0:
                out[addr] = float(p)
    except Exception:  # noqa: BLE001
        err += 1
    return out, err


def get_amounts_out(router, amount_in, path):
    """getAmountsOut の実見積もり（最後の要素が実出力）。"""
    data = SEL_GET_AMOUNTS_OUT + encode(["uint256", "address[]"], [int(amount_in), path]).hex()
    raw = rpc("eth_call", [{"to": router, "data": data}, "latest"])
    if not isinstance(raw, str) or not raw.startswith("0x") or len(raw) < 130:
        raise ValueError("empty_getAmountsOut")
    vals = decode(["uint256[]"], bytes.fromhex(raw[2:]))[0]
    if not vals or vals[-1] <= 0:
        raise ValueError("zero_out")
    return list(vals)


def round_trip(buy_router, sell_router, mid, amount_in):
    """第1脚の実出力を、そのまま第2脚の入力にする。"""
    a1 = get_amounts_out(buy_router, amount_in, [USDC, mid])
    mid_out = a1[-1]
    a2 = get_amounts_out(sell_router, mid_out, [mid, USDC])
    return mid_out, a2[-1]


def step(state):
    errors = 0
    st = state.setdefault("cum", {"runs": 0, "quotes_ok": 0, "quotes_fail": 0, "priced_routes": 0})
    st["runs"] += 1

    try:
        blk = int(rpc("eth_blockNumber", []), 16)
        gas_price = int(rpc("eth_gasPrice", []), 16)
    except Exception as e:  # noqa: BLE001
        st["quotes_fail"] += 1
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "block": None, "race": "unknown", "detect_block": None, "winner_block": None,
                "reason": f"head_or_gas_failed: {str(e)[:120]}", "cum": st}

    px, perr = prices()
    errors += perr
    usdc_usd = px.get(USDC.lower()) or px.get(USDC_E.lower()) or 1.0
    pol_usd = px.get(WMATIC.lower())
    gas_usd = (GAS_UNITS * gas_price / 1e18) * pol_usd if pol_usd else None

    routes, opps, positive, est_net = [], 0, 0, 0.0
    for i in range(len(ROUTERS)):
        for j in range(len(ROUTERS)):
            if i == j:
                continue
            bname, baddr = ROUTERS[i]
            sname, saddr = ROUTERS[j]
            for mname, maddr in MIDS:
                nets, outs, fail = {}, {}, []
                for size_name, amt in SIZES:
                    try:
                        mid_out, fin = round_trip(baddr, saddr, maddr, amt)
                    except Exception:  # noqa: BLE001
                        errors += 1
                        st["quotes_fail"] += 1
                        fail.append(size_name)
                        continue
                    st["quotes_ok"] += 2
                    outs[size_name] = [str(mid_out), str(fin)]
                    nets[size_name] = None if gas_usd is None else round(
                        (fin - amt) / 1e6 * usdc_usd - gas_usd, 6)

                if "est_100" not in nets:
                    if nets or fail:
                        routes.append({"buy": bname, "sell": sname, "mid": mname,
                                       "net_usd_100": None, "net_usd_0p5": nets.get("verify_0p5"),
                                       "failed_sizes": fail, "reason": "size_100_unavailable",
                                       "race": "unknown", "detect_block": blk, "winner_block": None})
                    continue
                if nets["est_100"] is None:
                    routes.append({"buy": bname, "sell": sname, "mid": mname,
                                   "net_usd_100": None, "net_usd_0p5": nets.get("verify_0p5"),
                                   "reason": "gas_unpriced", "race": "unknown",
                                   "detect_block": blk, "winner_block": None})
                    continue

                opps += 1
                st["priced_routes"] += 1
                if nets["est_100"] > 0:
                    positive += 1
                    est_net += nets["est_100"]
                routes.append({
                    "buy": bname, "sell": sname, "mid": mname,
                    "net_usd_100": nets["est_100"], "net_usd_0p5": nets.get("verify_0p5"),
                    "out_100_raw": outs.get("est_100", [None, None])[1],
                    "mid_out_100_raw": outs.get("est_100", [None, None])[0],
                    "race": "unknown", "detect_block": blk, "winner_block": None,
                })

    routes.sort(key=lambda r: (r.get("net_usd_100") is None, -(r.get("net_usd_100") or -1e9)))
    top = routes[:MAX_ROUTES_OUT]
    best = top[0] if top else None

    state["last"] = {"block": blk, "gas_price_gwei": round(gas_price / 1e9, 4),
                     "pol_usd": pol_usd, "usdc_usd": usdc_usd, "best": best,
                     "baseline_recorded_usd": 15.284118}

    return {
        "errors": errors,
        "opportunities": opps,
        "est_net_usd": round(est_net, 6),
        "positive": positive,
        "block": blk,
        "detect_block": blk,
        "race": "unknown",
        "winner_block": None,
        "winner_tx_index": None,
        "gas_price_gwei": round(gas_price / 1e9, 4),
        "gas_usd_2swaps": None if gas_usd is None else round(gas_usd, 6),
        "gas_units_assumed": GAS_UNITS,
        "usdc_usd": usdc_usd,
        "pol_usd": pol_usd,
        "priced_routes": opps,
        "sizes_usdc": [0.5, 100.0],
        "verified": False,
        "verified_reason": "leg_quotes_only_no_atomic_roundtrip_eth_call",
        "baseline_recorded_usd": 15.284118,
        "best_net_usd_100": None if best is None else best.get("net_usd_100"),
        "routes_top": top,
        "cum": st,
        "note": "est_net_usd は 100 USDC の往復（第1脚の実出力を第2脚の入力にした実見積もり）だけを合計。"
                "0.5 USDC の確認は別枠。ガスは実測 gasPrice×仮定 300000 units。原子性の確認は無い（verified=false）。",
    }
