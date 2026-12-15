"""ds_xvenue_dex_dex_bsc（fix_unit、template: cross-venue-split）：BSC の V2 系 DEX 間で
同じトークンペアの価格割れを、DefiLlama の実価格・直近 Swap の実測ガス（receipt.gasUsed）・
V2 の定積式（プール別手数料と価格影響込み）で往復計算する。

2026-12-15 修正（notes/judge/latest.md 12-15 11:20 item 4）：
- ネイティブ（WBNB）価格が取れない回は 0 ドルのガスで gaps を出さず model_only として数える。
- 同じブロックで同じ投入額（$500）の往復を、安い側で買って高い側で売る向きに計算。
- ガスは固定値ではなく、対象プールの直近 Swap 取引の gasUsed を実測して 2 ホップ分。
- opportunities / est_net_usd / positive は実測できた回だけ。model_only は混ぜない。
自己完結（他の bot や quantdesk を import しない）。
"""
import time

import requests

INTERVAL_SEC = 300
ENABLED = True

RELAY = "http://127.0.0.1:8545"
LANE = "paper"
CHAIN = "bsc"
CALLER = "ds_xvenue_dex_dex_bsc"

# BSC のトークン（すべて 18 桁）
TOKENS = {
    "WBNB": "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c",
    "USDT": "0x55d398326f99059ff775485246999027b3197955",
    "USDC": "0x8ac76a51cc950d9822d68b83fe1ad97b32cd580d",
    "ETH": "0x2170ed0880ac9a755fd29b2688956bd959f933f8",
}
PAIRS = [("WBNB", "USDT"), ("WBNB", "USDC"), ("USDT", "USDC")]

# V2 系 DEX（factory と手数料 bps）
VENUES = [
    {"name": "pancake_v2", "factory": "0xca143ce32fe78f1f7019d7d551a6402fc5350c73", "fee_bps": 25},
    {"name": "biswap", "factory": "0x858e3312ed3a876947ea49d572a7c42de08af7ee", "fee_bps": 10},
    {"name": "apeswap", "factory": "0x0841bd0b734e4f5853f0dd8d7ea041c241fb0da6", "fee_bps": 20},
]

NOTIONAL_USD = 500.0
MIN_RESERVE_USD = 5000.0
MIN_EDGE_BPS = 1.0
SWAP_TOPIC = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"

_S = requests.Session()


def _rpc(method, params):
    r = _S.post(
        f"{RELAY}/{LANE}/{CHAIN}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=15,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:120])
    return j["result"]


def _eth_call(to, data):
    out = _rpc("eth_call", [{"to": to, "data": data}, "latest"])
    return out if out and out != "0x" else None


def _addr_word(a):
    return a.lower().replace("0x", "").rjust(64, "0")


def _get_pair(factory, token0_addr, token1_addr):
    # Uniswap V2 系の getPair は token0 < token1 の並びでしか値が入らない
    out = _eth_call(factory, "0xe6a43905" + _addr_word(token0_addr) + _addr_word(token1_addr))
    if not out or len(out) < 66:
        return None
    addr = "0x" + out[-40:].lower()
    return None if int(addr, 16) == 0 else addr


def _get_reserves(pair):
    out = _eth_call(pair, "0x0902f1ac")
    if not out or len(out) < 2 + 64 * 3:
        return None
    r0 = int(out[2:66], 16)
    r1 = int(out[66:130], 16)
    if r0 <= 0 or r1 <= 0:
        return None
    return r0 / 1e18, r1 / 1e18


def _prices():
    coins = ",".join(f"{CHAIN}:{a}" for a in TOKENS.values())
    j = _S.get(f"https://coins.llama.fi/prices/current/{coins}", timeout=20).json()
    got = {}
    for name, addr in TOKENS.items():
        v = (j.get("coins") or {}).get(f"{CHAIN}:{addr}") or {}
        p = v.get("price")
        if isinstance(p, (int, float)) and p > 0:
            got[name] = float(p)
    return got


def _recent_swap_gas(pool, head):
    """対象プールの直近の Swap 取引の receipt.gasUsed（実測）。取れなければ None。"""
    for span in (10, 60, 240):
        try:
            logs = _rpc("eth_getLogs", [{
                "address": pool,
                "topics": [SWAP_TOPIC],
                "fromBlock": hex(max(0, head - span)),
                "toBlock": hex(head),
            }])
        except Exception:  # noqa: BLE001
            logs = None
        if logs:
            txh = logs[-1].get("transactionHash")
            if txh:
                try:
                    rc = _rpc("eth_getTransactionReceipt", [txh])
                    gu = int(rc.get("gasUsed", "0x0"), 16)
                    if gu > 21000:
                        return gu
                except Exception:  # noqa: BLE001
                    pass
        if logs is None:
            break
    return None


def _v2_out(amt_in, res_in, res_out, fee_bps):
    a = amt_in * (10000 - fee_bps) / 10000.0
    return (a * res_out) / (res_in + a)


def step(state):
    t0 = time.time()
    state.setdefault("since", time.time())
    res = {"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
           "since": state["since"]}
    errors = 0
    try:
        head = int(_rpc("eth_blockNumber", []), 16)
        gas_wei = int(_rpc("eth_gasPrice", []), 16)
    except Exception:  # noqa: BLE001
        res["errors"] = 1
        return res
    res["block"] = head
    res["gas_gwei"] = round(gas_wei / 1e9, 6)

    try:
        prices = _prices()
    except Exception:  # noqa: BLE001
        prices = {}
        errors += 1
    res["tokens_seen"] = len(prices)
    native_usd = prices.get("WBNB", 0.0) or 0.0
    res["native_usd"] = round(native_usd, 4)

    pairs_seen = 0
    pools_found = 0
    pools_missing = 0
    candidates_price_missing = 0
    gas_unmeasured = 0
    model_only = 0
    gaps = []
    opportunities = 0
    positive = 0
    net_sum = 0.0
    gas_units_cache = {}
    chain_gas_ref = None

    for (ta, tb) in PAIRS:
        aa, ab = TOKENS[ta], TOKENS[tb]
        a_is_token0 = int(aa, 16) < int(ab, 16)
        t0addr, t1addr = (aa, ab) if a_is_token0 else (ab, aa)
        venues = []
        for v in VENUES:
            try:
                pool = _get_pair(v["factory"], t0addr, t1addr)
            except Exception:  # noqa: BLE001
                errors += 1
                pool = None
            if not pool:
                pools_missing += 1
                continue
            pools_found += 1
            try:
                r = _get_reserves(pool)
            except Exception:  # noqa: BLE001
                errors += 1
                r = None
            if not r:
                pools_missing += 1
                continue
            r0, r1 = r
            resA, resB = (r0, r1) if a_is_token0 else (r1, r0)
            venues.append({"name": v["name"], "fee_bps": v["fee_bps"], "pool": pool,
                           "resA": resA, "resB": resB})

        pa, pb = prices.get(ta), prices.get(tb)
        for i in range(len(venues)):
            for j in range(len(venues)):
                if i == j:
                    continue
                pairs_seen += 1
                vb, vs = venues[i], venues[j]  # vb で A→B を買い、vs で B→A を売る
                if not pa or not pb:
                    candidates_price_missing += 1
                    model_only += 1
                    continue
                if (vb["resA"] * pa < MIN_RESERVE_USD or vb["resB"] * pb < MIN_RESERVE_USD
                        or vs["resA"] * pa < MIN_RESERVE_USD or vs["resB"] * pb < MIN_RESERVE_USD):
                    continue  # ダストの偽の割れを除く
                a_in = NOTIONAL_USD / pa
                b_out = _v2_out(a_in, vb["resA"], vb["resB"], vb["fee_bps"])
                a_out = _v2_out(b_out, vs["resB"], vs["resA"], vs["fee_bps"])
                gross_edge_bps = (a_out / a_in - 1.0) * 10000.0
                if gross_edge_bps <= MIN_EDGE_BPS:
                    continue
                if not native_usd:
                    candidates_price_missing += 1
                    model_only += 1
                    continue
                if time.time() - t0 > 42.0:
                    gas_unmeasured += 1
                    model_only += 1
                    continue
                gas_units = 0
                ok_gas = True
                mixed = False
                for pool in (vb["pool"], vs["pool"]):
                    if pool not in gas_units_cache:
                        try:
                            gas_units_cache[pool] = _recent_swap_gas(pool, head)
                        except Exception:  # noqa: BLE001
                            gas_units_cache[pool] = None
                    g = gas_units_cache[pool]
                    if g:
                        gas_units += g
                        if chain_gas_ref is None:
                            chain_gas_ref = g
                    elif chain_gas_ref:
                        gas_units += chain_gas_ref
                        mixed = True
                    else:
                        ok_gas = False
                if not ok_gas:
                    gas_unmeasured += 1
                    model_only += 1
                    continue
                gas_usd = gas_units * gas_wei * native_usd / 1e18
                net_usd = (a_out - a_in) * pa - gas_usd
                opportunities += 1
                net_sum += net_usd
                if net_usd > 0:
                    positive += 1
                gaps.append({
                    "pair": f"{ta}/{tb}",
                    "buy_venue": vb["name"],
                    "sell_venue": vs["name"],
                    "buy_pool": vb["pool"],
                    "sell_pool": vs["pool"],
                    "notional_usd": NOTIONAL_USD,
                    "gross_edge_bps": round(gross_edge_bps, 3),
                    "gas_units": gas_units,
                    "gas_ref_mixed": mixed,
                    "gas_usd": round(gas_usd, 6),
                    "net_usd": round(net_usd, 6),
                    "block": head,
                })

    gaps.sort(key=lambda g: g["net_usd"], reverse=True)
    res.update({
        "errors": errors,
        "opportunities": opportunities,
        "est_net_usd": round(net_sum, 6),
        "positive": positive,
        "pairs_seen": pairs_seen,
        "pools_found": pools_found,
        "pools_missing": pools_missing,
        "candidates_price_missing": candidates_price_missing,
        "gas_unmeasured": gas_unmeasured,
        "model_only": model_only,
        "gaps": gaps[:10],
    })
    return res
