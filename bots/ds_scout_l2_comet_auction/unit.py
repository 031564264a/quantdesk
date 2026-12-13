"""ds_scout_l2_comet_auction（scout）：Base と Arbitrum の Compound v3 Comet の AbsorbDebt と BuyCollateral を
research レーンで読み、担保の割引販売（storeFront の割引）から繰り返し利益を出しているアドレスを探す。
送信・署名・ファイル操作はしない。自己完結（外部 import は time・requests・Crypto.Hash のみ）。
"""
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True
NAME = "ds_scout_l2_comet_auction"
RELAY = "http://127.0.0.1:8545"
KEEP_SEC = 24 * 3600

CHAINS = ["base", "arbitrum"]
CHUNK = {"base": 900, "arbitrum": 240}

# Comet（base トークンで利益を USD 換算）。アドレスは起動時に baseToken() で確認し、違えば静かに飛ばす。
COMETS = {
    "base": [
        {"addr": "0xb125E6687d4313864e53df431d5425969c15Eb2F", "base": "USDC", "dec": 6},
        {"addr": "0x46e6b214b524310239732D51387075E0e70970bf", "base": "WETH", "dec": 18},
    ],
    "arbitrum": [
        {"addr": "0x9c4ec768c28520B50860ea7a15bd7213a9fF58bf", "base": "USDC", "dec": 6},
        {"addr": "0x6f7D514bbD4aFf3BcD1140B7344b32f063dEe486", "base": "WETH", "dec": 18},
    ],
}


def _k(sig):
    h = keccak.new(digest_bits=256)
    h.update(sig.encode())
    return h.hexdigest()


T_BUY = "0x" + _k("BuyCollateral(address,address,uint256,uint256)")
T_ABSORB = "0x" + _k("AbsorbDebt(address,address,uint256,uint256)")
SEL_BASETOKEN = "0x" + _k("baseToken()")[:8]
SEL_FACTOR = "0x" + _k("storeFrontPriceFactor()")[:8]


def rpc(chain, method, params, timeout=25):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    r = requests.post(f"{RELAY}/research/{chain}", json=body,
                      headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:180])
    return j.get("result")


def eth_call(chain, to, data):
    return rpc(chain, "eth_call", [{"to": to, "data": data}, "latest"])


def is_comet(chain, addr):
    try:
        r = eth_call(chain, addr, SEL_BASETOKEN)
        return isinstance(r, str) and len(r) >= 66
    except Exception:  # noqa: BLE001
        return False


def store_front_factor(chain, addr):
    try:
        v = int(eth_call(chain, addr, SEL_FACTOR), 16)
        f = v / 1e18
        return f if 0 < f < 1 else 0.95
    except Exception:  # noqa: BLE001
        return 0.95


def gas_gwei(chain):
    try:
        return int(rpc(chain, "eth_gasPrice", []), 16) / 1e9
    except Exception:  # noqa: BLE001
        return 0.0


def eth_price():
    try:
        j = requests.get(
            "https://api.dexscreener.com/latest/dex/tokens/0x4200000000000000000000000000000000000006",
            timeout=15).json()
        best, px = 0.0, 0.0
        for p in j.get("pairs") or []:
            liq = (p.get("liquidity") or {}).get("usd") or 0
            if liq > best and p.get("priceUsd"):
                best, px = liq, float(p["priceUsd"])
        return px
    except Exception:  # noqa: BLE001
        return 0.0


def get_logs(chain, addr, topics, frm, to):
    return rpc(chain, "eth_getLogs",
               [{"address": addr, "topics": topics, "fromBlock": hex(frm), "toBlock": hex(to)}])


def step(state):
    now = time.time()
    errors = 0
    new_events = []
    events = state.get("events") or []
    last_block = state.get("last_block") or {}
    comet_cache = state.get("comet") or {}

    epx = eth_price()

    for chain in CHAINS:
        try:
            head = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        gp = gas_gwei(chain)
        frm = last_block.get(chain, head - CHUNK[chain])
        to = min(head, frm + CHUNK[chain] - 1)
        if to >= frm:
            for comet in COMETS[chain]:
                addr = comet["addr"]
                ck = chain + ":" + addr
                c = comet_cache.get(ck)
                if c is None:
                    ok = is_comet(chain, addr)
                    c = {"ok": ok, "factor": store_front_factor(chain, addr) if ok else 0.95}
                    comet_cache[ck] = c
                if not c["ok"]:
                    continue
                f = c["factor"] or 0.95
                # buyCollateral（利益が出るのはここ）
                try:
                    logs = get_logs(chain, addr, [T_BUY], frm, to) or []
                except Exception:  # noqa: BLE001
                    errors += 1
                    logs = []
                for lg in logs:
                    try:
                        buyer = "0x" + lg["topics"][1][-40:]
                        base_amt = int(lg["data"][2:66], 16)
                        usd = base_amt / (10 ** comet["dec"]) * (1.0 if comet["base"] == "USDC" else epx)
                        profit = usd * (1.0 / f - 1.0)
                        gas_usd = gp * 180000 * 1e-9 * epx
                        ev = {"chain": chain, "addr": buyer, "comet": addr, "kind": "buy",
                              "usd": usd, "profit": profit, "gas_usd": gas_usd, "ts": now,
                              "block": int(lg["blockNumber"], 16), "tx": lg["transactionHash"]}
                        events.append(ev)
                        new_events.append(ev)
                    except Exception:  # noqa: BLE001
                        errors += 1
                # absorb（誰でも呼べるが直接の利益は無い。監視用に誰が呼んだかだけ残す）
                try:
                    alogs = get_logs(chain, addr, [T_ABSORB], frm, to) or []
                except Exception:  # noqa: BLE001
                    errors += 1
                    alogs = []
                for lg in alogs:
                    try:
                        ab = "0x" + lg["topics"][1][-40:]
                        gas_usd = gp * 400000 * 1e-9 * epx
                        ev = {"chain": chain, "addr": ab, "comet": addr, "kind": "absorb",
                              "usd": 0.0, "profit": 0.0, "gas_usd": gas_usd, "ts": now,
                              "block": int(lg["blockNumber"], 16), "tx": lg["transactionHash"]}
                        events.append(ev)
                        new_events.append(ev)
                    except Exception:  # noqa: BLE001
                        errors += 1
        last_block[chain] = to + 1

    events = [e for e in events if now - e["ts"] < KEEP_SEC]
    state["events"] = events[-20000:]
    state["last_block"] = last_block
    state["comet"] = comet_cache

    # 同じブロックで別の買い手が買ったか（買い手どうしの競合）
    block_buyers = {}
    for e in events:
        if e["kind"] == "buy":
            block_buyers.setdefault((e["chain"], e["comet"], e["block"]), set()).add(e["addr"])

    by = {}
    for e in events:
        if e["kind"] == "buy":
            by.setdefault((e["chain"], e["addr"]), []).append(e)

    earners = []
    for (chain, addr), buys in by.items():
        profit = sum(x["profit"] - x["gas_usd"] for x in buys)
        gas_avg = sum(x["gas_usd"] for x in buys) / len(buys)
        raced = any(len(block_buyers.get((x["chain"], x["comet"], x["block"]), set())) > 1 for x in buys)
        earners.append({
            "chain": chain, "address": addr, "contract": buys[0]["comet"],
            "method": "Comet.buyCollateral (storeFront の割引で担保を買う)",
            "count_24h": len(buys),
            "est_profit_usd_24h": round(profit, 2),
            "gas_usd_avg": round(gas_avg, 4),
            "speed_race": "yes" if raced else "unknown",
            "evidence_tx": [x["tx"] for x in buys[-3:]][::-1],
        })
    earners.sort(key=lambda x: -x["est_profit_usd_24h"])
    earners = earners[:10]

    new_buys = [e for e in new_events if e["kind"] == "buy"]
    net = sum(e["profit"] - e["gas_usd"] for e in new_buys)
    pos = sum(1 for e in new_buys if (e["profit"] - e["gas_usd"]) > 0)

    return {
        "opportunities": len(new_buys),
        "est_net_usd": round(net, 4),
        "positive": pos,
        "errors": errors,
        "earners": earners,
        "new_events": len(new_events),
        "eth_usd": round(epx, 2),
        "last_blocks": last_block,
        "note": "est_profit_usd_24h は buyCollateral の baseAmount×(1/storeFrontPriceFactor−1) の積み上げ。base=USDC は 1:1、WETH は dexscreener の ETH 価格。ガスは実測の gasPrice×推定 gasUsed×ETH価格。count_24h は scout が観測した24h（読めていない区間は含まない＝下限）。",
    }
