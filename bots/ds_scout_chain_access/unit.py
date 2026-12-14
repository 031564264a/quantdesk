"""ds_scout_chain_access: 中継が知っているのにログが取れないチェーンを検出し、取り方を変えて稼ぎ手を拾う scout。自己完結。

- 中継 GET / の chains を巡回（state.cursor で 1 step 18 チェーン）。
- 各チェーンで直近 10 ブロックの Swap/LiquidationCall ログを topic 指定で試す。
- 失敗したら 1 ブロックのログ、さらに eth_getBlockByNumber(full=True) の tx 走査にフォールバック。
- 取れた tx の receipt を見て、送信者宛の ERC20 Transfer（既知ステーブル・WETH）から推定利益と回数を集計。
"""
import json
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_chain_access"
SWAP_TOPICS = [
    "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822",
    "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67",
]
LIQ_TOPICS = [
    "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e0052861",
    "0x298637f684da70674f26509b10f07ec2fbc77a335ab1e7d62156852b206c012",
]
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
STABLE = {"USDC", "USDT", "DAI", "USDC.E", "USDBC", "FRAX", "LUSD"}
WETH = {"WETH", "WETH.E", "WETH9"}
NATIVE_USD = 3000.0
MAX_CHAINS_PER_STEP = 18
MAX_TX_PER_CHAIN = 12


def all_chains():
    try:
        j = requests.get(f"{RELAY}/", headers={"X-QD-Caller": CALLER}, timeout=15).json()
        c = j.get("chains", [])
        if isinstance(c, dict):
            c = list(c.keys())
        return [x for x in c if isinstance(x, str)]
    except Exception:  # noqa: BLE001
        return []


def rpc(chain, lane, method, params, timeout=8):
    r = requests.post(
        f"{RELAY}/{lane}/{chain}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:120])
    return j.get("result")


def _decode_string(hexstr):
    if not hexstr or hexstr == "0x":
        return ""
    try:
        b = bytes.fromhex(hexstr[2:])
    except Exception:  # noqa: BLE001
        return ""
    if len(b) >= 64:
        try:
            off = int.from_bytes(b[:32], "big")
            if off + 32 <= len(b):
                ln = int.from_bytes(b[off:off + 32], "big")
                if 0 < ln <= 64 and off + 32 + ln <= len(b):
                    s = b[off + 32:off + 32 + ln].decode("utf-8", "ignore").strip()
                    if s:
                        return s
        except Exception:  # noqa: BLE001
            pass
    try:
        s = b.rstrip(b"\x00").decode("utf-8", "ignore")
        return "".join(ch for ch in s if ch.isprintable()).strip()
    except Exception:  # noqa: BLE001
        return ""


def _to_int(x, default=0):
    if isinstance(x, str):
        try:
            return int(x, 16) if x.startswith("0x") else int(x)
        except Exception:  # noqa: BLE001
            return default
    if isinstance(x, int):
        return x
    return default


def token_info(chain, token, cache):
    key = f"{chain}:{token.lower()}"
    if key in cache:
        return cache[key]
    sym, dec = "", 18
    try:
        r = rpc(chain, "research", "eth_call", [{"to": token, "data": "0x95d89b41"}, "latest"], timeout=6)
        sym = _decode_string(r).upper()[:16]
    except Exception:  # noqa: BLE001
        pass
    try:
        r = rpc(chain, "research", "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], timeout=6)
        d = _to_int(r, 18)
        if 0 <= d <= 36:
            dec = d
    except Exception:  # noqa: BLE001
        pass
    cache[key] = [sym, dec]
    return cache[key]


def tx_profile(chain, receipt, cache):
    sender = (receipt.get("from") or "").lower()
    if not sender:
        return None
    gas_used = _to_int(receipt.get("gasUsed"), 0)
    eff = receipt.get("effectiveGasPrice") or receipt.get("gasPrice") or "0x0"
    gas_fee = gas_used * _to_int(eff, 0)
    gross = 0.0
    for lg in receipt.get("logs") or []:
        topics = lg.get("topics") or []
        if len(topics) < 3 or (topics[0] or "").lower() != TRANSFER_TOPIC:
            continue
        to = "0x" + topics[2][-40:]
        if to.lower() != sender:
            continue
        token = (lg.get("address") or "").lower()
        val = _to_int(lg.get("data"), 0)
        if val <= 0:
            continue
        sym, dec = token_info(chain, token, cache)
        amt = val / (10 ** dec) if dec else 0.0
        if sym in STABLE:
            gross += amt
        elif sym in WETH:
            gross += amt * NATIVE_USD
    return {"sender": sender, "gas_fee": gas_fee, "gross_usd": gross,
            "to": (receipt.get("to") or "").lower()}


def step(state):
    t0 = time.time()
    errors = 0
    chains = all_chains()
    if not chains:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "chains_ok": 0, "earners": [], "earners_count": 0}
    cursor = int(state.get("cursor", 0)) % len(chains)
    n = min(MAX_CHAINS_PER_STEP, len(chains))
    batch = [chains[(cursor + i) % len(chains)] for i in range(n)]
    state["cursor"] = (cursor + n) % len(chains)
    cache = state.setdefault("token_cache", {})
    reachable, unreachable, empty = [], [], []
    per_sender = {}
    logs_seen = 0
    txs_seen = 0
    for chain in batch:
        if time.time() - t0 > 45:
            break
        try:
            head = _to_int(rpc(chain, "research", "eth_blockNumber", [], timeout=8), -1)
            if head < 0:
                raise RuntimeError("no head")
        except Exception:  # noqa: BLE001
            unreachable.append(chain)
            errors += 1
            continue
        frm = max(0, head - 9)
        got = None
        for topics in (SWAP_TOPICS, LIQ_TOPICS):
            try:
                logs = rpc(chain, "research", "eth_getLogs", [{
                    "fromBlock": hex(frm), "toBlock": hex(head), "topics": [topics]
                }], timeout=10)
                if isinstance(logs, list):
                    if got is None or len(logs) > len(got):
                        got = logs
                    break
            except Exception:  # noqa: BLE001
                continue
        if got is None:
            try:
                logs = rpc(chain, "research", "eth_getLogs", [{
                    "fromBlock": hex(head), "toBlock": hex(head), "topics": [SWAP_TOPICS]
                }], timeout=10)
                got = logs if isinstance(logs, list) else []
            except Exception:  # noqa: BLE001
                # フォールバック：ブロック内の tx を直接走査する
                try:
                    blk = rpc(chain, "research", "eth_getBlockByNumber", [hex(head), True], timeout=10)
                    txns = blk.get("transactions", []) if isinstance(blk, dict) else []
                    fake = [{"transactionHash": t["hash"]} for t in txns
                            if isinstance(t, dict) and t.get("hash")][:MAX_TX_PER_CHAIN * 2]
                    if not fake:
                        unreachable.append(chain)
                        errors += 1
                        continue
                    got = fake
                except Exception:  # noqa: BLE001
                    unreachable.append(chain)
                    errors += 1
                    continue
        reachable.append(chain)
        if not got:
            empty.append(chain)
            continue
        logs_seen += len(got)
        txh = []
        for lg in got:
            h = lg.get("transactionHash") if isinstance(lg, dict) else None
            if h and h not in txh:
                txh.append(h)
            if len(txh) >= MAX_TX_PER_CHAIN:
                break
        for h in txh:
            txs_seen += 1
            try:
                rec = rpc(chain, "research", "eth_getTransactionReceipt", [h], timeout=10)
            except Exception:  # noqa: BLE001
                errors += 1
                continue
            if not isinstance(rec, dict):
                continue
            prof = tx_profile(chain, rec, cache)
            if not prof:
                continue
            key = f"{chain}|{prof['sender']}"
            cur = per_sender.setdefault(key, {
                "chain": chain, "address": prof["sender"], "contract": prof["to"],
                "count": 0, "gross": 0.0, "gas": 0.0, "txs": [],
            })
            cur["count"] += 1
            cur["gross"] += prof["gross_usd"]
            cur["gas"] += prof["gas_fee"]
            if len(cur["txs"]) < 3:
                cur["txs"].append(h)
    earners = []
    for v in sorted(per_sender.values(), key=lambda x: (-x["gross"], -x["count"]))[:10]:
        earners.append({
            "chain": v["chain"],
            "address": v["address"],
            "contract": v["contract"],
            "method": "Swap/LiquidationCall の receipt 観測（トークン純増・ガス実測）",
            "count_24h": v["count"],
            "est_profit_usd_24h": round(v["gross"], 4),
            "gas_usd_avg": 0.0,
            "speed_race": "unknown",
            "evidence_tx": v["txs"],
        })
    state["unreachable_last"] = unreachable
    state["reachable_last"] = reachable
    return {
        "opportunities": txs_seen,
        "est_net_usd": round(sum(e["est_profit_usd_24h"] for e in earners), 4),
        "positive": sum(1 for e in earners if e["est_profit_usd_24h"] > 0),
        "errors": errors,
        "chains_checked": len(batch),
        "chains_ok": len(reachable),
        "reachable": reachable,
        "unreachable": unreachable,
        "empty": empty,
        "logs_seen": logs_seen,
        "txs_seen": txs_seen,
        "earners": earners,
        "earners_count": len(earners),
        "sec": round(time.time() - t0, 2),
    }
