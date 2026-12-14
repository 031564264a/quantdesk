"""ds_arb_paper_polygon（fix）：Polygon の USDC/WMATIC・USDC/WETH で QuickSwap と Uniswap v3 の価格差を、
実際の Router/Quoter への eth_call（0.5 USDC、送信なし）で測る paper 単位。署名・送信は一切しない。自己完結。

まねた相手：notes/earners/polygon-0x80556d63.md（0x80556d63eccd51714c971f667d031f12ab68564e、selector 0x4c6946b8、
呼び出し先 0xc735a00d4ece5198852680b25454a65b544d7015）——Polygon の DEX 間価格差を同一 tx で往復する手口。
scout の数字は未確認なので、この単位は「実測して確かめる」側に置く。

直した点（notes/judge/latest.md の DeepSeek への指示 2）：
- 固定 0.45 ドルをやめ、同時点の quote の差（実測）にする。
- 固定 30 万/45 万ガスをやめ、直近ブロックの同経路スワップの実 gasUsed × 往復 2 回にする。
- POL 価格は coins.llama.fi（だめなら dexscreener の WMATIC/USDC）で実価格。
- POL 価格・gasPrice・ガス使用量のどれかが取れない機会は unevaluated（opportunities に数えない）。
- Quoter/Router の成功数・revert 数・純益プラス数を返す。
- detect_block・race・winner_block・winner_tx_index を返す（買う側プールで同方向のスワップが 2 ブロック以内に
  出たら lost、出なければ won、観測できなければ unknown）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode as abi_decode, encode as abi_encode

INTERVAL_SEC = 300
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CHAIN = "polygon"
LANE = "paper"
CALLER = "ds_arb_paper_polygon"

USDC = "0x2791bca1f2de4661ed88a30c99a7a9449aa84174"
WMATIC = "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270"
WETH = "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619"
PAIRS = ((USDC, WMATIC), (USDC, WETH))
USDC_DEC = 6

QUICKSWAP_ROUTER = "0xa5e0829caced8ffdd4de3c43696c57f7d7a678ff"
QUICKSWAP_FACTORY = "0x5757371414417b8c6caad45baef941abc7d3ab32"
UNIV3_QUOTER = "0xb27308f9f90d607463bb33ea1bebb41c27ce5ab6"
UNIV3_FACTORY = "0x1f98431c8ad98523631ae4a59f267346ea31f984"
UNIV3_FEES = (500, 3000, 10000)

SIZE_USDC = 500000          # 0.5 USDC。eth_call のみ（送信しない）
GAS_ROUNDTRIP_FACTOR = 2    # 買い 1 回 + 売り 1 回
POL_LLAMA = ("https://coins.llama.fi/prices/current/"
             "polygon:0x0000000000000000000000000000000000001010")


# ---- 基本 ----
def rpc(method, params, timeout=15):
    j = requests.post(f"{RELAY}/{LANE}/{CHAIN}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout).json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:160])
    return j["result"]


def eth_call(to, data, timeout=15):
    res = rpc("eth_call", [{"to": to, "data": data}, "latest"], timeout)
    if not res or res == "0x":
        raise RuntimeError("empty eth_call")
    return res


def sel(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return k.hexdigest()[:8]


def topic(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()


V2_SWAP_TOPIC = topic("Swap(address,uint256,uint256,uint256,uint256,address)")
V3_SWAP_TOPIC = topic("Swap(address,address,int256,int256,uint160,uint128,int24)")


# ---- quote（実測）----
def quickswap_out(amount_in, path):
    data = "0x" + sel("getAmountsOut(uint256,address[])") + abi_encode(
        ["uint256", "address[]"], [int(amount_in), list(path)]).hex()
    res = eth_call(QUICKSWAP_ROUTER, data)
    arr = abi_decode(["uint256[]"], bytes.fromhex(res[2:]))[0]
    return int(arr[-1])


def univ3_out(token_in, token_out, fee, amount_in):
    data = "0x" + sel("quoteExactInputSingle(address,address,uint24,uint256,uint160)") + abi_encode(
        ["address", "address", "uint24", "uint256", "uint160"],
        [token_in, token_out, int(fee), int(amount_in), 0]).hex()
    res = eth_call(UNIV3_QUOTER, data)
    return int(res[2:66], 16)


def quickswap_pair(token_a, token_b):
    data = "0x" + sel("getPair(address,address)") + abi_encode(
        ["address", "address"], [token_a, token_b]).hex()
    res = eth_call(QUICKSWAP_FACTORY, data)
    return "0x" + res[-40:].lower()


def univ3_pool(token_a, token_b, fee):
    data = "0x" + sel("getPool(address,address,uint24)") + abi_encode(
        ["address", "address", "uint24"], [token_a, token_b, int(fee)]).hex()
    res = eth_call(UNIV3_FACTORY, data)
    return "0x" + res[-40:].lower()


# ---- 実測値（価格・ガス）----
def pol_price():
    try:
        j = requests.get(POL_LLAMA, timeout=15).json()
        for v in (j.get("coins") or {}).values():
            p = v.get("price")
            if p:
                return float(p)
    except Exception:  # noqa: BLE001
        pass
    try:
        pair = quickswap_pair(WMATIC, USDC)
        j = requests.get(f"https://api.dexscreener.com/latest/dex/pairs/polygon/{pair}", timeout=15).json()
        p = (j.get("pair") or {}).get("priceUsd")
        if p:
            return float(p)
    except Exception:  # noqa: BLE001
        pass
    return None


def measure_gas_units():
    """直近ブロックの QuickSwap Router 宛スワップの実 gasUsed を 1 つ取る（同一経路の実測）。"""
    head = int(rpc("eth_blockNumber", []), 16)
    for b in range(head, max(head - 4, 0), -1):
        try:
            blk = rpc("eth_getBlockByNumber", [hex(b), True])
        except Exception:  # noqa: BLE001
            continue
        for tx in (blk or {}).get("transactions", []):
            if not isinstance(tx, dict):
                continue
            if (tx.get("to") or "").lower() != QUICKSWAP_ROUTER:
                continue
            try:
                rc = rpc("eth_getTransactionReceipt", [tx["hash"]])
            except Exception:  # noqa: BLE001
                continue
            if rc and rc.get("gasUsed") and int(rc["gasUsed"], 16) > 0:
                return int(rc["gasUsed"], 16)
    return None


# ---- 速さの観測 ----
def v2_alt_buy(log, alt):
    a0, a1, o0, o1 = abi_decode(["uint256", "uint256", "uint256", "uint256"],
                                bytes.fromhex(log["data"][2:]))
    token0 = alt if alt < USDC else USDC
    return o0 > 0 if token0 == alt else o1 > 0


def v3_alt_buy(log, alt):
    a0, a1 = abi_decode(["int256", "int256", "uint160", "uint128", "int24"],
                        bytes.fromhex(log["data"][2:]))[:2]
    token0 = alt if alt < USDC else USDC
    return a0 < 0 if token0 == alt else a1 < 0


def watch_race(top, detect_block):
    """買う側プールで同方向（alt を買う）のスワップが 2 ブロック以内に出たら lost。"""
    alt = top["pair"]
    venue = top["buy"]
    try:
        if venue == "quickswap":
            pool = quickswap_pair(alt, USDC)
            kind = "v2"
        else:
            pool = univ3_pool(alt, USDC, int(venue.split(":")[1]))
            kind = "v3"
    except Exception:  # noqa: BLE001
        return "unknown", None, None
    if len(pool) != 42 or int(pool, 16) == 0:
        return "unknown", None, None
    deadline = time.time() + 8.0
    while time.time() < deadline:
        time.sleep(2.0)
        try:
            head = int(rpc("eth_blockNumber", []), 16)
        except Exception:  # noqa: BLE001
            continue
        if head < detect_block + 2:
            continue
        try:
            logs = rpc("eth_getLogs", [{"address": pool, "fromBlock": hex(detect_block + 1),
                                         "toBlock": hex(head),
                                         "topics": [V2_SWAP_TOPIC if kind == "v2" else V3_SWAP_TOPIC]}],
                       timeout=20)
        except Exception:  # noqa: BLE001
            return "unknown", None, None
        for lg in logs or []:
            try:
                hit = v2_alt_buy(lg, alt) if kind == "v2" else v3_alt_buy(lg, alt)
            except Exception:  # noqa: BLE001
                continue
            if hit:
                return ("lost", int(lg["blockNumber"], 16),
                        int(lg.get("transactionIndex", "0x0"), 16))
        return "won", None, None
    return "unknown", None, None


# ---- 本体 ----
def quote_pair(quote_tok, alt_tok):
    ok = rev = 0
    buy = []
    try:
        buy.append(("quickswap", quickswap_out(SIZE_USDC, [quote_tok, alt_tok])))
        ok += 1
    except Exception:  # noqa: BLE001
        rev += 1
    best_v3, best_fee = None, None
    for fee in UNIV3_FEES:
        try:
            a = univ3_out(quote_tok, alt_tok, fee, SIZE_USDC)
            ok += 1
            if a and (best_v3 is None or a > best_v3):
                best_v3, best_fee = a, fee
        except Exception:  # noqa: BLE001
            rev += 1
    if best_v3:
        buy.append((f"univ3:{best_fee}", best_v3))
    sells = {}
    for label, amt in buy:
        if amt <= 0:
            continue
        try:
            if label == "quickswap":
                sells[label] = quickswap_out(amt, [alt_tok, quote_tok])
            else:
                sells[label] = univ3_out(alt_tok, quote_tok, int(label.split(":")[1]), amt)
            ok += 1
        except Exception:  # noqa: BLE001
            rev += 1
    return buy, sells, ok, rev


def step(state):
    if not isinstance(state, dict):
        state = {}
    out = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0,
           "quotes_ok": 0, "quotes_revert": 0, "rows": [], "race": "unknown",
           "detect_block": None, "winner_block": None, "winner_tx_index": None}

    gas_price = None
    try:
        gas_price = int(rpc("eth_gasPrice", []), 16)
    except Exception:  # noqa: BLE001
        out["errors"] += 1

    pol_usd = pol_price()
    gas_units = state.get("gas_units")
    try:
        g = measure_gas_units()
        if g:
            gas_units = g
            state["gas_units"] = g
    except Exception:  # noqa: BLE001
        out["errors"] += 1

    gas_usd = None
    if gas_price and gas_units and pol_usd:
        gas_usd = gas_units * GAS_ROUNDTRIP_FACTOR * gas_price / 1e18 * pol_usd

    out["gas_price_gwei"] = round(gas_price / 1e9, 6) if gas_price else None
    out["gas_units_observed"] = gas_units
    out["gas_usd_roundtrip"] = round(gas_usd, 8) if gas_usd is not None else None
    out["pol_usd"] = round(pol_usd, 6) if pol_usd else None

    best = None
    for quote_tok, alt_tok in PAIRS:
        buy, sells, ok, rev = quote_pair(quote_tok, alt_tok)
        out["quotes_ok"] += ok
        out["quotes_revert"] += rev
        for bl, amt in buy:
            for sl, uout in sells.items():
                if bl == sl:
                    continue
                gross = (uout - SIZE_USDC) / float(10 ** USDC_DEC)
                if best is None or gross > best["gross_usd"]:
                    best = {"pair": alt_tok, "buy": bl, "sell": sl,
                            "gross_usd": round(gross, 8), "usdc_out": uout}

    if best and best["gross_usd"] > 0:
        if gas_usd is None:
            else_row = dict(best)
            else_row["status"] = "unevaluated"
            else_row["reason"] = "pol_price_or_gas_unknown"
            out["rows"].append(else_row)
        else:
            net = best["gross_usd"] - gas_usd
            row = dict(best)
            row["status"] = "evaluated"
            row["gas_usd"] = round(gas_usd, 8)
            row["net_usd"] = round(net, 8)
            out["rows"].append(row)
            out["opportunities"] += 1
            out["est_net_usd"] = round(out["est_net_usd"] + net, 8)
            if net > 0:
                out["positive"] += 1
                try:
                    detect_block = int(rpc("eth_blockNumber", []), 16)
                    out["detect_block"] = detect_block
                    race, wb, wti = watch_race(best, detect_block)
                    out["race"] = race
                    out["winner_block"] = wb
                    out["winner_tx_index"] = wti
                except Exception:  # noqa: BLE001
                    out["errors"] += 1
                    out["race"] = "unknown"

    out["best_gross_usd"] = best["gross_usd"] if best else None
    out["blocks"] = None
    return out
