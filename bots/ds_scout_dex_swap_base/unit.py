"""ds_scout_dex_swap_base（scout）：Base の Uniswap v3 型 Swap を research レーンで読み、
1 tx で3回以上スワップする送信者の tx 前後で WETH+USDC の純増（実測ガス差引後）を測り、
繰り返し稼いでいるアドレスを earners として返す。自己完結・送信なし・鍵なし。
"""
import time
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 300
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_dex_swap_base"
LANE = "research"
CHAIN = "base"


def _topic(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode("utf-8"))
    return "0x" + k.hexdigest()


SWAP = _topic("Swap(address,address,int256,int256,uint160,uint128,int24)")
TRANSFER = _topic("Transfer(address,address,uint256)")

# token -> (decimals, price_kind)
TOKENS = {
    "0x4200000000000000000000000000000000000006": (18, "eth"),  # WETH
    "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913": (6, "usd"),   # USDC
    "0xd9aaec86b65d86f6a7b5b1b0c42ffa531710b6ca": (6, "usd"),    # USDbC
}
WINDOW = 25
MAX_STRONG = 25


def _rpc(i, method, params, timeout=20):
    r = requests.post(
        "%s/%s/%s" % (RELAY, LANE, CHAIN),
        json={"jsonrpc": "2.0", "id": i, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j.get("result")


def _int(v):
    if isinstance(v, int):
        return v
    return int(v, 16)


def _addr(topic):
    return "0x" + topic[-40:]


def _eth_usd(state):
    try:
        j = requests.get("https://coins.llama.fi/prices/current/coingecko:ethereum", timeout=15).json()
        p = float(j["coins"]["coingecko:ethereum"]["price"])
        if p > 0:
            state["eth_usd"] = p
            return p
    except Exception:  # noqa: BLE001
        pass
    return float(state.get("eth_usd") or 0.0)


def step(state):
    errors = 0
    eth = _eth_usd(state)
    try:
        head = _int(_rpc(1, "eth_blockNumber", []))
    except Exception:  # noqa: BLE001
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "earners": [], "note": "eth_blockNumber 失敗"}
    frm = max(0, head - WINDOW + 1)
    try:
        logs = _rpc(2, "eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(head), "topics": [SWAP]}])
    except Exception:  # noqa: BLE001
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "earners": [], "scanned": {"from": frm, "to": head}, "note": "getLogs 失敗"}

    swaps_by_tx = {}
    block_by_tx = {}
    for lg in logs or []:
        try:
            h = lg["transactionHash"]
            swaps_by_tx[h] = swaps_by_tx.get(h, 0) + 1
            block_by_tx[h] = _int(lg["blockNumber"])
        except Exception:  # noqa: BLE001
            errors += 1

    strong = [h for h, c in swaps_by_tx.items() if c >= 3]
    strong.sort(key=lambda h: block_by_tx.get(h, 0))
    strong = strong[:MAX_STRONG]

    per_block = {}
    txs_info = []
    for idx, h in enumerate(strong):
        try:
            tx = _rpc(100 + idx, "eth_getTransactionByHash", [h])
            if not tx:
                continue
            rc = _rpc(200 + idx, "eth_getTransactionReceipt", [h])
            if not rc:
                continue
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        f = (tx.get("from") or "").lower()
        if not f:
            continue
        try:
            blk = _int(tx.get("blockNumber") or "0x0")
        except Exception:  # noqa: BLE001
            blk = block_by_tx.get(h, 0)
        per_block.setdefault(blk, set()).add(f)
        try:
            gas_used = _int(rc.get("gasUsed") or "0x0")
            gp = rc.get("effectiveGasPrice") or rc.get("gasPrice") or "0x0"
            gas_usd = gas_used * _int(gp) / 1e18 * eth
        except Exception:  # noqa: BLE001
            gas_usd = 0.0
            errors += 1
        net_val = 0.0
        for lg in rc.get("logs") or []:
            try:
                topics = lg.get("topics") or []
                if len(topics) < 3 or topics[0].lower() != TRANSFER:
                    continue
                a = (lg.get("address") or "").lower()
                tok = TOKENS.get(a)
                if not tok:
                    continue
                dec, kind = tok
                price = eth if kind == "eth" else 1.0
                amt = _int(lg["data"]) / (10 ** dec) * price
                ft = _addr(topics[1]).lower()
                to = _addr(topics[2]).lower()
                if to == f:
                    net_val += amt
                if ft == f:
                    net_val -= amt
            except Exception:  # noqa: BLE001
                errors += 1
        profit = net_val - gas_usd
        txs_info.append((h, f, blk, profit, gas_usd))

    addr_events = state.setdefault("addr_events", {})
    now = time.time()
    cutoff = now - 86400
    for h, f, blk, profit, gas_usd in txs_info:
        arr = addr_events.setdefault(f, [])
        arr.append([now, profit, gas_usd, blk, h])
    for f in list(addr_events.keys()):
        arr = [e for e in addr_events[f] if e[0] >= cutoff]
        if arr:
            addr_events[f] = arr[-500:]
        else:
            del addr_events[f]

    earners = []
    for f, arr in addr_events.items():
        cnt = len(arr)
        net = sum(e[1] for e in arr)
        if net <= 0:
            continue
        gas_avg = sum(e[2] for e in arr) / cnt if cnt else 0.0
        last_blk = arr[-1][3]
        comp = len(per_block.get(last_blk, set()))
        race = "yes" if comp > 1 else ("no" if comp == 1 else "unknown")
        ev = [e[4] for e in arr[-3:]]
        earners.append({
            "chain": CHAIN,
            "address": f,
            "contract": None,
            "method": "Uniswap v3 型のスワップ循環。同一 tx で3回以上スワップし、tx 前後の WETH+USDC 純増（実測ガス差引後）がプラスの送信者（アトミック裁定/MEV）",
            "count_24h": cnt,
            "est_profit_usd_24h": round(net, 2),
            "gas_usd_avg": round(gas_avg, 4),
            "speed_race": race,
            "evidence_tx": ev,
        })
    earners.sort(key=lambda x: x["est_profit_usd_24h"], reverse=True)
    earners = earners[:10]

    step_pos = sum(1 for _, _, _, p, _ in txs_info if p > 0)
    step_net = sum(p for _, _, _, p, _ in txs_info if p > 0)
    return {
        "errors": errors,
        "opportunities": len(strong),
        "est_net_usd": round(step_net, 4),
        "positive": step_pos,
        "earners": earners,
        "scanned": {"from": frm, "to": head, "logs": len(logs or []),
                    "strong_txs": len(strong), "analyzed": len(txs_info)},
        "eth_usd": eth,
        "note": "est_profit_usd_24h はその送信者の裁定 tx 前後の WETH+USDC(USDbC) 純増（実 Transfer を集計）−実測ガス（gasUsed×effectiveGasPrice×ETH価格, DefiLlama）の24h合計。プラスのみ earners。speed_race=yes は同じ block に他の強い裁定送信者がいた場合。",
    }
