"""ds_scout_legacy_stable_lag（scout）：旧版（ブリッジ）ステーブルと native ステーブルのプールで
同じアドレスが繰り返し価格差を取っているかを探す。型：bridged-asset-lag（notes/sources/nomipoyo.md）。

1. 各チェーンで GeckoTerminal から legacy トークン（USDC.e / USDbC）と native USDC のペアを探す。
2. そのプールの直近 120 ブロックの Swap ログ（V2/V3）と Curve TokenExchange を読む。
3. 送信者 / buyer ごとに、receipt の Transfer から legacy・native のトークン純増減を $1 で評価し、
   送付ネイティブと実測ガスを引いた推定純益を集計する。
4. 上位 10 件を earners[] に出す。当方の収益 est_net_usd には計上しない。
自分の資金・署名・送信は行わない。読むのは中継の research レーンと公開 API だけ。
"""
import time

import requests

INTERVAL_SEC = 600
ENABLED = True
RELAY = "http://127.0.0.1:8545/research"
CALLER = "ds_scout_legacy_stable_lag"
WINDOW_BLOCKS = 120
BLOCK_SEC = 2.0
MAX_TX_PER_CHAIN = 10

SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TOKEN_EXCHANGE1 = "0x8b3e96f2b889fa771c53c981b40daf005f63f637f1869f707052d15a3dd97140"
TOKEN_EXCHANGE2 = "0xd013ca23e77a65003c2c659c5442c00c805371b7fc1ebd4c206c41d1536bd90b"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

CHAINS = {
    "polygon": {
        "net": "polygon_pos", "llama": "polygon",
        "legacy": "0x2791bca1f2de4661ed88a30c99a7a9449aa84174",
        "native": "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359",
        "weth": "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270",
    },
    "base": {
        "net": "base", "llama": "base",
        "legacy": "0xd9aaec86b65d86f6a7b5b1b0c42ffa531710b6ca",
        "native": "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913",
        "weth": "0x4200000000000000000000000000000000000006",
    },
    "optimism": {
        "net": "optimism", "llama": "optimism",
        "legacy": "0x7f5c764cbc14f9669b88837ca1490cca17c31607",
        "native": "0x0b2c639c533813f4aa9d7837caf62653d097ff85",
        "weth": "0x4200000000000000000000000000000000000006",
    },
}

HDR = {"X-QD-Caller": CALLER}


def rpc(chain, method, params, timeout=20):
    r = requests.post(f"{RELAY}/{chain}", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, headers=HDR, timeout=timeout)
    j = r.json()
    if j.get("error"):
        raise RuntimeError(str(j["error"])[:200])
    return j.get("result")


def llama_price(cfg, token):
    try:
        j = requests.get(f"https://coins.llama.fi/prices/current/{cfg['llama']}:{token}", timeout=15).json()
        for v in (j.get("coins") or {}).values():
            p = float(v.get("price") or 0.0)
            if p > 0:
                return p
    except Exception:
        pass
    return 0.0


def find_pools(cfg):
    url = f"https://api.geckoterminal.com/api/v2/networks/{cfg['net']}/tokens/{cfg['legacy']}/pools?page=1"
    r = requests.get(url, headers={"Accept": "application/json;version=20230302"}, timeout=15)
    j = r.json()
    legacy, native = cfg["legacy"], cfg["native"]
    out = []
    for d in j.get("data", []):
        rel = d.get("relationships") or {}
        b_id = (((rel.get("base_token") or {}).get("data") or {}).get("id") or "")
        q_id = (((rel.get("quote_token") or {}).get("data") or {}).get("id") or "")
        b = b_id.split("_")[-1].lower()
        q = q_id.split("_")[-1].lower()
        if {b, q} == {legacy, native}:
            addr = ((d.get("attributes") or {}).get("address") or "").lower()
            if addr and addr not in out:
                out.append(addr)
    return out[:2]


def get_logs(chain, pool, topic, frm, to):
    params = [{"address": pool, "fromBlock": hex(frm), "toBlock": hex(to), "topics": [topic]}]
    return rpc(chain, "eth_getLogs", params) or []


def curve_coins(chain, pool):
    for sel in ("0xc6610657", "0x23746eb8"):
        try:
            out = []
            for i in (0, 1):
                data = sel + hex(i)[2:].rjust(64, "0")
                r = rpc(chain, "eth_call", [{"to": pool, "data": data}, "latest"])
                if not r or r == "0x":
                    raise RuntimeError("empty")
                out.append("0x" + r[-40:].lower())
            if all(len(x) == 42 for x in out):
                return out
        except Exception:
            continue
    return []


def acc(agg, chain, addr, contract_addr, txh, profit, gas_usd):
    if not addr:
        return
    d = agg.setdefault((chain, addr), {"count": 0, "profit": 0.0, "gas_sum": 0.0, "gas_n": 0,
                                        "contract": contract_addr or "", "ev": []})
    d["count"] += 1
    d["profit"] += profit
    d["gas_sum"] += gas_usd
    d["gas_n"] += 1
    if len(d["ev"]) < 3 and txh not in d["ev"]:
        d["ev"].append(txh)
    if contract_addr and not d["contract"]:
        d["contract"] = contract_addr


def step(state):
    t0 = time.time()
    errors = 0
    agg = {}
    meta = {}
    for chain, cfg in CHAINS.items():
        try:
            pools = find_pools(cfg)
        except Exception:
            errors += 1
            meta[chain] = {"pools": 0, "error": "gecko"}
            continue
        if not pools:
            meta[chain] = {"pools": 0}
            continue
        np_ = llama_price(cfg, cfg["weth"])
        try:
            head = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception:
            errors += 1
            meta[chain] = {"pools": len(pools), "error": "head"}
            continue
        frm = max(0, head - WINDOW_BLOCKS)
        tx_cache = {}
        n_tx = 0
        n_swap_logs = 0
        for pool in pools:
            logs = []
            for topic in (SWAP_V2, SWAP_V3):
                try:
                    logs.extend(get_logs(chain, pool, topic, frm, head))
                except Exception:
                    errors += 1
            n_swap_logs += len(logs)
            for lg in logs:
                if n_tx >= MAX_TX_PER_CHAIN:
                    break
                txh = (lg.get("transactionHash") or "").lower()
                if not txh or txh in tx_cache:
                    continue
                n_tx += 1
                try:
                    tx = rpc(chain, "eth_getTransactionByHash", [txh])
                    rc = rpc(chain, "eth_getTransactionReceipt", [txh])
                except Exception:
                    errors += 1
                    tx_cache[txh] = None
                    continue
                tx_cache[txh] = (tx, rc)
                if not tx or not rc:
                    continue
                sender = (tx.get("from") or "").lower()
                to_addr = (tx.get("to") or "").lower()
                if not sender:
                    continue
                value = int(tx.get("value") or "0x0", 16)
                gas_used = int(rc.get("gasUsed") or "0x0", 16)
                gas_price = int(rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0", 16)
                gas_usd = gas_used * gas_price * np_ / 1e18
                cost = value * np_ / 1e18 + gas_usd
                net = 0.0
                for rl in (rc.get("logs") or []):
                    a = (rl.get("address") or "").lower()
                    if a not in (cfg["legacy"], cfg["native"]):
                        continue
                    tps = rl.get("topics") or []
                    if len(tps) < 3 or (tps[0] or "").lower() != TRANSFER:
                        continue
                    f = "0x" + tps[1][-40:].lower()
                    t = "0x" + tps[2][-40:].lower()
                    data = rl.get("data") or "0x0"
                    if data in ("0x", ""):
                        continue
                    amt = int(data, 16) / 1e6
                    if t == sender:
                        net += amt
                    if f == sender:
                        net -= amt
                acc(agg, chain, sender, to_addr, txh, net - cost, gas_usd)
            ce = []
            for topic in (TOKEN_EXCHANGE1, TOKEN_EXCHANGE2):
                try:
                    ce.extend(get_logs(chain, pool, topic, frm, head))
                except Exception:
                    errors += 1
            if ce:
                coins = curve_coins(chain, pool)
                if len(coins) >= 2:
                    for lg in ce[:MAX_TX_PER_CHAIN]:
                        txh = (lg.get("transactionHash") or "").lower()
                        tps = lg.get("topics") or []
                        if not txh or len(tps) < 2:
                            continue
                        buyer = "0x" + tps[1][-40:].lower()
                        data = (lg.get("data") or "0x")[2:]
                        if len(data) < 256:
                            continue
                        try:
                            sold_id = int(data[0:64], 16)
                            sold = int(data[64:128], 16)
                            bought_id = int(data[128:192], 16)
                            bought = int(data[192:256], 16)
                        except Exception:
                            continue
                        if sold_id not in (0, 1) or bought_id not in (0, 1):
                            continue
                        net = 0.0
                        if coins[bought_id] in (cfg["legacy"], cfg["native"]):
                            net += bought / 1e6
                        if coins[sold_id] in (cfg["legacy"], cfg["native"]):
                            net -= sold / 1e6
                        if txh in tx_cache:
                            cached = tx_cache[txh]
                        else:
                            try:
                                cached = (rpc(chain, "eth_getTransactionByHash", [txh]),
                                          rpc(chain, "eth_getTransactionReceipt", [txh]))
                            except Exception:
                                errors += 1
                                cached = None
                            tx_cache[txh] = cached
                        cost = 0.0
                        gas_usd = 0.0
                        to_addr = ""
                        if cached:
                            tx, rc = cached
                            if tx and rc:
                                to_addr = (tx.get("to") or "").lower()
                                value = int(tx.get("value") or "0x0", 16)
                                gas_used = int(rc.get("gasUsed") or "0x0", 16)
                                gp = rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0"
                                gas_price = int(gp, 16)
                                gas_usd = gas_used * gas_price * np_ / 1e18
                                cost = value * np_ / 1e18 + gas_usd
                        acc(agg, chain, buyer, to_addr, txh, net - cost, gas_usd)
        meta[chain] = {"pools": len(pools), "head_block": head, "from_block": frm,
                       "swap_logs": n_swap_logs, "tx_processed": n_tx,
                       "scale_to_24h": round(86400.0 / (WINDOW_BLOCKS * BLOCK_SEC), 1)}
    scale = 86400.0 / (WINDOW_BLOCKS * BLOCK_SEC)
    rows = []
    for (chain, addr), d in agg.items():
        rows.append({
            "chain": chain,
            "address": addr,
            "contract": d["contract"],
            "method": "legacy-stable lag: 旧版ステーブル（USDC.e/USDbC）と native USDC のプールで、送信者/buyer のトークン純増減×$1 − 送付ネイティブ − 実測ガス",
            "count_24h": round(d["count"] * scale, 1),
            "est_profit_usd_24h": round(d["profit"] * scale, 4),
            "gas_usd_avg": round(d["gas_sum"] / max(1, d["gas_n"]), 6),
            "speed_race": "unknown",
            "evidence_tx": d["ev"],
        })
    rows.sort(key=lambda x: -x["est_profit_usd_24h"])
    rows = rows[:10]
    return {
        "errors": errors,
        "opportunities": len(rows),
        "est_net_usd": 0.0,
        "positive": 0,
        "est_net_usd_scope": "0（earners の推定利益は earners[] のみ。当方の収益として計上しない）",
        "earners": rows,
        "chains": meta,
        "elapsed_sec": round(time.time() - t0, 2),
    }
