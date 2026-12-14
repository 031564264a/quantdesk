"""ds_arb_paper_polygon（修正）：Polygon の Uniswap v3 循環裁定をまねる。

まねる相手：notes/earners/polygon-0x36025e75（plausible・receipt +200.14ドル、Uniswap v3 型の循環裁定）。
同一ペアの複数手数料プール間を 0.5 USDC で周回し、QuoterV2.quoteExactInput の eth_call で
実額の amountOut を出し、gas を引いた net を測る。プールが無い route は revert を skipped として扱う。
送信・署名はしない。race は paper なので unknown（detect_block のみ記録）。自己完結。
"""
import json
import time

import requests

INTERVAL_SEC = 300
ENABLED = True
RELAY = "http://127.0.0.1:8545/paper/polygon"
CALLER = "ds_arb_paper_polygon"

QUOTER = "0x61ffe014ba17989e743c5f6cb21bf9697530b21e"  # Uniswap V3 QuoterV2（決定的デプロイ）
USDCE = "0x2791bca1f2de4661ed88a30c99a7a9449aa84174"   # bridged USDC (6)
USDC = "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359"    # native USDC (6)
WETH = "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619"    # 18
USDT = "0xc2132d05d31c914a87c6611c10748aeb04b58e8f"    # 6

SIZE_USD = 0.5
SIZE_IN = int(SIZE_USD * 1e6)  # 出発が USDC/USDCe(6) なので 6 桁

# 循環経路：(トークン並び, 手数料並び)。すべて USDC/USDCe 発着。
ROUTES = [
    ([USDCE, WETH, USDCE], [500, 3000]),      # 0.05% / 0.3%
    ([USDCE, WETH, USDCE], [3000, 500]),
    ([USDC, WETH, USDC], [500, 3000]),
    ([USDC, WETH, USDC], [3000, 500]),
    ([USDC, WETH, USDC], [500, 100]),         # 0.05% / 0.01%（無ければ skip）
    ([USDC, WETH, USDT, USDC], [500, 500, 100]),
]


def _rpc(method, params):
    try:
        r = requests.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                          headers={"X-QD-Caller": CALLER}, timeout=20)
        j = r.json()
    except Exception as e:  # noqa: BLE001
        raise ConnectionError(str(e)[:120])
    if "result" not in j:
        raise ValueError(str(j.get("error"))[:120])  # revert 等の JSON-RPC エラー
    return j["result"]


def _abi_uint(n):
    return f"{int(n) & ((1 << 256) - 1):064x}"


def _abi_bytes(hexstr):
    b = hexstr[2:]
    length = len(b) // 2
    padded = b + "0" * ((64 - (len(b) % 64)) % 64)
    return _abi_uint(32) + _abi_uint(length) + padded


def _encode_path(tokens, fees):
    out = "0x"
    for i, t in enumerate(tokens):
        out += t[2:]
        if i < len(fees):
            out += f"{fees[i]:06x}"
    return out


def _quote(path, amount_in):
    # QuoterV2.quoteExactInput(bytes,uint256) selector 0xcdca1753。先頭ワードが amountOut。
    data = "0xcdca1753" + _abi_bytes(path) + _abi_uint(amount_in)
    res = _rpc("eth_call", [{"to": QUOTER, "data": data}, "latest"])
    return int(res[2:2 + 64], 16)


def step(state):
    errors, skipped = 0, 0
    opps, pos, est_net = 0, 0, 0.0
    recs = []

    try:
        gwei = int(_rpc("eth_gasPrice", []), 16) / 1e9
    except Exception:  # noqa: BLE001
        gwei = 40.0
        errors += 1
    try:
        block = int(_rpc("eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        block = 0
        errors += 1
    matic_usd = 0.45  # 保守的な目安（Polygon の gas は数セント）

    for tokens, fees in ROUTES:
        gas_units = 300000 if len(fees) <= 2 else 450000
        gas_usd = gas_units * gwei * 1e-9 * matic_usd
        try:
            out = _quote(_encode_path(tokens, fees), SIZE_IN)
        except ConnectionError:
            errors += 1
            continue
        except ValueError:
            skipped += 1  # プール無し/流動性不足の revert → 対象外（error ではない）
            continue
        out_usd = out / 1e6  # 戻りは USDC(6)
        gross = out_usd - SIZE_USD
        net = gross - gas_usd
        if gross <= 0:
            continue  # 乖離なし
        opps += 1
        est_net += net  # 負けも含めて合計（前回の −0.0131 と同じ意味）
        if net > 0:
            pos += 1
        rate = gross / SIZE_USD if SIZE_USD else 0.0
        min_size = round(gas_usd / rate, 2) if rate > 0 else None
        recs.append({
            "route": "->".join(t[:6] for t in tokens),
            "fees": fees,
            "out_usd": round(out_usd, 6),
            "gross_usd": round(gross, 6),
            "gas_usd": round(gas_usd, 6),
            "net_usd": round(net, 6),
            "min_size_usd_for_gas": min_size,
            "detect_block": block,
            "race": "unknown",
            "winner_block": None,
            "winner_tx_index": None,
        })

    recs.sort(key=lambda x: x["net_usd"], reverse=True)
    hist = state.setdefault("hist", [])
    hist.append({"ts": int(time.time()), "block": block, "gwei": round(gwei, 3),
                 "opps": opps, "top_net": recs[0]["net_usd"] if recs else None})
    state["hist"] = hist[-96:]
    return {
        "opportunities": opps,
        "est_net_usd": round(est_net, 6),
        "positive": pos,
        "errors": errors,
        "skipped_routes": skipped,
        "block": block,
        "gwei": round(gwei, 3),
        "top": recs[:4],
    }
