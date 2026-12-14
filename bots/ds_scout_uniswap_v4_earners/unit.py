"""ds_scout_uniswap_v4_earners（scout）：Uniswap V4 PoolManager の Swap ログを起点に、
送信者（EOA）ごとに receipt の ERC20 two-sided 純増×llama 実価格−実測ガスを集計し、
20 件以上の累積で利益を出している相手を earners に出す。自己完結（research レーン）。
"""
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545"
LANE = "research"
CALLER = "ds_scout_uniswap_v4_earners"

POOL_MANAGER = "0x000000000004444c5dc75cb358380d2e3de08a90"
CHAINS = ["ethereum", "base", "arbitrum"]
WINDOWS = {"ethereum": 300, "base": 4000, "arbitrum": 5000}
CHUNKS = {"ethereum": 100, "base": 1500, "arbitrum": 1500}
MAX_TX_PER_CHAIN = 6
MAX_LOGS = 200
MIN_TX_FOR_EARNER = 20

TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


def _topic(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()


SWAP_TOPIC = _topic("Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)")


def rpc(chain, method, params, timeout=20):
    r = requests.post(
        f"{RELAY}/{LANE}/{chain}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:120])
    return j.get("result")


def llama_prices(keys):
    if not keys:
        return {}
    out = {}
    url = "https://coins.llama.fi/prices/current/" + ",".join(sorted(keys)[:60])
    try:
        r = requests.get(url, timeout=15)
        coins = (r.json() or {}).get("coins") or {}
        for k, v in coins.items():
            p = v.get("price") if isinstance(v, dict) else None
            if isinstance(p, (int, float)) and p > 0:
                out[k.lower()] = float(p)
    except Exception:  # noqa: BLE001
        return out
    return out


def eth_price():
    p = llama_prices(["coingecko:ethereum"])
    return float(p.get("coingecko:ethereum") or 0.0)


def token_decimals(chain, tok, state):
    key = f"{chain}:{tok}".lower()
    cache = state.setdefault("dec", {})
    if key in cache:
        try:
            return int(cache[key])
        except Exception:  # noqa: BLE001
            return 18
    v = 18
    try:
        res = rpc(chain, "eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"], timeout=10)
        if res and res != "0x":
            n = int(res, 16)
            if 0 <= n <= 36:
                v = n
    except Exception:  # noqa: BLE001
        v = 18
    cache[key] = v
    if len(cache) > 800:
        state["dec"] = dict(list(cache.items())[-400:])
    return v


def _pick(seq, k):
    n = len(seq)
    if n <= k:
        return list(seq)
    return [seq[(i * n) // k] for i in range(k)]


def step(state):
    errors = 0
    senders = state.setdefault("senders", {})
    now = time.time()
    ep = eth_price()

    swaps_seen = 0
    chains_ok = 0
    records = []

    for chain in CHAINS:
        try:
            latest = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        lo = max(0, latest - WINDOWS[chain])
        logs = []
        start = lo
        while start <= latest and len(logs) < MAX_LOGS:
            end = min(start + CHUNKS[chain] - 1, latest)
            try:
                res = rpc(chain, "eth_getLogs", [{
                    "address": POOL_MANAGER,
                    "topics": [SWAP_TOPIC],
                    "fromBlock": hex(start),
                    "toBlock": hex(end),
                }])
                logs.extend(res or [])
            except Exception:  # noqa: BLE001
                errors += 1
                break
            start = end + 1
        chains_ok += 1
        swaps_seen += len(logs)
        hashes = list(dict.fromkeys(
            l.get("transactionHash") for l in logs if l.get("transactionHash")
        ))
        for h in _pick(hashes, MAX_TX_PER_CHAIN):
            try:
                tx = rpc(chain, "eth_getTransactionByHash", [h])
                rc = rpc(chain, "eth_getTransactionReceipt", [h])
            except Exception:  # noqa: BLE001
                errors += 1
                continue
            if not tx or not rc:
                continue
            sender = (tx.get("from") or "").lower()
            if not sender:
                continue

            net = {}
            for lg in rc.get("logs") or []:
                tp = lg.get("topics") or []
                if len(tp) < 3 or tp[0].lower() != TRANSFER_TOPIC:
                    continue
                data = lg.get("data") or "0x"
                try:
                    val = int(data, 16) if data not in ("0x", "") else 0
                except Exception:  # noqa: BLE001
                    continue
                if val == 0:
                    continue
                tok = (lg.get("address") or "").lower()
                if not tok:
                    continue
                frm = "0x" + tp[1][-40:].lower()
                to = "0x" + tp[2][-40:].lower()
                if frm == sender:
                    net[tok] = net.get(tok, 0) - val
                if to == sender:
                    net[tok] = net.get(tok, 0) + val

            gas_used = int(rc.get("gasUsed") or "0x0", 16)
            gp = rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0"
            try:
                gas_wei = gas_used * int(gp, 16)
            except Exception:  # noqa: BLE001
                gas_wei = 0
            l1 = 0
            if rc.get("l1Fee"):
                try:
                    l1 = int(rc["l1Fee"], 16)
                except Exception:  # noqa: BLE001
                    l1 = 0
            gas_usd = ((gas_wei + l1) / 1e18) * ep
            records.append({"chain": chain, "sender": sender, "hash": h, "net": net, "gas_usd": gas_usd})

    all_keys = set()
    for rec in records:
        for tok in rec["net"]:
            all_keys.add(f"{rec['chain']}:{tok}".lower())
    prices = llama_prices(all_keys)

    evaluated = 0
    positives = 0
    total_net = 0.0
    two_sided = 0
    one_sided = 0
    dust = 0

    for rec in records:
        chain = rec["chain"]
        sender = rec["sender"]
        h = rec["hash"]
        net = rec["net"]
        if not net:
            one_sided += 1
            continue
        gain = 0.0
        spend = 0.0
        npos = 0
        nneg = 0
        for tok, delta in net.items():
            if delta == 0:
                continue
            p = prices.get(f"{chain}:{tok}".lower())
            if not p or p <= 0:
                continue
            d = token_decimals(chain, tok, state)
            usd = delta * p / (10 ** d)
            if usd > 0:
                npos += 1
                gain += usd
            elif usd < 0:
                nneg += 1
                spend += -usd
        if npos == 0 or nneg == 0:
            one_sided += 1
            continue
        if gain + spend < 0.05:
            dust += 1
            continue
        net_usd = gain - spend - rec["gas_usd"]
        evaluated += 1
        two_sided += 1
        if net_usd > 0:
            positives += 1
        total_net += net_usd

        key = chain + ":" + sender
        s = senders.get(key)
        if s is None:
            s = {"chain": chain, "address": sender, "n": 0, "n_pos": 0, "sum_usd": 0.0,
                 "gas_sum": 0.0, "first_ts": now, "txs": []}
            senders[key] = s
        s["n"] = int(s.get("n", 0)) + 1
        if net_usd > 0:
            s["n_pos"] = int(s.get("n_pos", 0)) + 1
        s["sum_usd"] = float(s.get("sum_usd", 0.0)) + net_usd
        s["gas_sum"] = float(s.get("gas_sum", 0.0)) + rec["gas_usd"]
        txs = s.get("txs") or []
        if h not in txs:
            txs.append(h)
        s["txs"] = txs[-5:]

    if len(senders) > 300:
        items = sorted(
            senders.items(),
            key=lambda kv: (int(kv[1].get("n", 0)), float(kv[1].get("sum_usd", 0.0))),
            reverse=True,
        )
        state["senders"] = dict(items[:200])
        senders = state["senders"]

    cands = [s for s in senders.values() if int(s.get("n", 0)) >= MIN_TX_FOR_EARNER]
    cands.sort(key=lambda s: float(s.get("sum_usd", 0.0)), reverse=True)
    earners = []
    for s in cands[:10]:
        n = max(1, int(s.get("n", 0)))
        elapsed = max(60.0, now - float(s.get("first_ts", now)))
        scale = min(6.0, 86400.0 / elapsed)
        earners.append({
            "chain": s.get("chain", ""),
            "address": s.get("address", ""),
            "contract": POOL_MANAGER,
            "method": "Uniswap V4 PoolManager の Swap。receipt の ERC20 two-sided 純増×llama 実価格−実測ガス（20 件以上の累積でプラス率）",
            "count_24h": n,
            "est_profit_usd_24h": round(float(s.get("sum_usd", 0.0)) * scale, 4),
            "gas_usd_avg": round(float(s.get("gas_sum", 0.0)) / n, 6),
            "speed_race": "unknown",
            "positive_share": round(int(s.get("n_pos", 0)) / n, 3),
            "evidence_tx": list(s.get("txs") or [])[:3],
        })

    return {
        "errors": errors,
        "opportunities": evaluated,
        "est_net_usd": round(total_net, 4),
        "positive": positives,
        "two_sided": two_sided,
        "one_sided": one_sided,
        "dust": dust,
        "swaps_seen": swaps_seen,
        "chains_ok": chains_ok,
        "earners_count": len(earners),
        "earners": earners,
    }
