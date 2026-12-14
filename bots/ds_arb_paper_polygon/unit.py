"""ds_arb_paper_polygon（fix）：Polygon の Uniswap V2 互換ルーター間の裁定を paper で測る。

判定役（notes/judge/latest.md 12:20）の指示に対応し、利益が出なかった候補でも
gross_usd / fees_usd / gas_usd / net_usd を opps に必ず残す（runs 16・機会 0 の原因を見るため）。
価格は router.getAmountsOut（AMM 手数料込みの実見積もり）で取り、USDC→X（安い方）→X→USDC（高い方）
の往復で実現する USDC 純増を出す。ガスは中継の eth_gasPrice × 概算ガス単価 × POL 実価格（api.llama.fi）。
自己完結。送信・署名・鍵・ファイル操作は一切しない。
"""

import requests
from eth_abi import encode, decode

INTERVAL_SEC = 600
ENABLED = True

RELAY = "http://127.0.0.1:8545"
NAME = "ds_arb_paper_polygon"
CHAIN = "polygon"
TRADE_USD = 0.5
ROUND_TRIP_GAS = 400000  # V2 ルーター往復（2 swap）の概算ガス

USDC = "0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174"  # USDC.e（6 桁）

TOKENS = {
    "WETH": "0x7ceB23fD6bC0adD59E62ac25578270cFf1b9f619",
    "WPOL": "0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270",
    "USDT": "0xc2132D05D31c914a87C6611C10748AEb04B58e8F",
}

ROUTERS = {
    "quickswap": "0xa5E0829CaCEd8fFDD4De3c43696c57F7D7A678ff",
    "sushi": "0x1b02dA8Cb0d097eB8D57A175b88c7D8b47997506",
}

WPOL = "0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270"
SEL_GET_AMOUNTS_OUT = "d06ca61f"  # getAmountsOut(uint256,address[])


def rpc(method, params):
    r = requests.post(
        f"{RELAY}/paper/{CHAIN}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": NAME},
        timeout=20,
    ).json()
    if "result" not in r:
        raise ValueError(r.get("error"))
    return r["result"]


def get_amounts_out(router, amount_in, path):
    """router.getAmountsOut(amount_in, path) の実見積もり（AMM 手数料込み）。最終出力量を返す。"""
    data = "0x" + SEL_GET_AMOUNTS_OUT + encode(["uint256", "address[]"], [int(amount_in), path]).hex()
    res = rpc("eth_call", [{"to": router, "data": data}, "latest"])
    if not res or res == "0x":
        return None
    try:
        return int(decode(["uint256[]"], bytes.fromhex(res[2:]))[0][-1])
    except Exception:  # noqa: BLE001
        return None


def pol_usd_price():
    coin = f"polygon:{WPOL}"
    try:
        j = requests.get(f"https://coins.llama.fi/prices/current/{coin}", timeout=15).json()
        return float(j["coins"][coin]["price"])
    except Exception:  # noqa: BLE001
        return 0.4


def step(state):
    errors = 0
    opps = []
    opportunities = 0
    positive = 0
    est_net = 0.0

    try:
        gas_gwei = int(rpc("eth_gasPrice", []), 16) / 1e9
    except Exception:  # noqa: BLE001
        gas_gwei = 30.0
        errors += 1
    pol_usd = pol_usd_price()
    gas_usd = gas_gwei * 1e-9 * ROUND_TRIP_GAS * pol_usd

    amount_in = int(TRADE_USD * 1_000_000)  # USDC 6 桁 = 0.5 ドル
    best_gap = None

    for name, tok in TOKENS.items():
        try:
            a = get_amounts_out(ROUTERS["quickswap"], amount_in, [USDC, tok])
            b = get_amounts_out(ROUTERS["sushi"], amount_in, [USDC, tok])
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        if a is None or b is None:
            errors += 1
            continue
        # X がより多く出る方で買い、もう一方で売り戻す
        if a >= b:
            buy, sell = "quickswap", "sushi"
            x_out = a
            back = get_amounts_out(ROUTERS["sushi"], x_out, [tok, USDC])
        else:
            buy, sell = "sushi", "quickswap"
            x_out = b
            back = get_amounts_out(ROUTERS["quickswap"], x_out, [tok, USDC])
        if back is None:
            errors += 1
            continue
        gross_usd = (back - amount_in) / 1e6  # USDC 建て。AMM 手数料は見積もりに込み
        net_usd = gross_usd - gas_usd
        gap_pct = round(gross_usd / TRADE_USD * 100, 4)
        cand = {
            "pair": f"USDC/{name}",
            "buy_dex": buy,
            "sell_dex": sell,
            "gap_pct": gap_pct,
            "gross_usd": round(gross_usd, 6),
            "fees_usd": 0.0,  # getAmountsOut に AMM 手数料が含まれる
            "gas_usd": round(gas_usd, 6),
            "net_usd": round(net_usd, 6),
        }
        opps.append(cand)
        if best_gap is None or gap_pct > best_gap:
            best_gap = gap_pct
        if gross_usd > 1e-9:
            opportunities += 1
            est_net += net_usd
            if net_usd > 0:
                positive += 1

    opps.sort(key=lambda c: c["net_usd"], reverse=True)
    return {
        "errors": errors,
        "opportunities": opportunities,
        "est_net_usd": round(est_net, 6),
        "positive": positive,
        "best_gap_pct": best_gap,
        "gas_usd_per_arb": round(gas_usd, 6),
        "gas_gwei": round(gas_gwei, 4),
        "pol_usd": round(pol_usd, 4),
        "trade_usd": TRADE_USD,
        "opps": opps[:6],
    }
