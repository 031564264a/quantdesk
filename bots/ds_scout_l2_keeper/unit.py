"""ds_scout_l2_keeper（scout）：L2 で DEX swap でも清算でもない「複雑な関数呼び出し」から、実際に繰り返し利益を出している主体（keeper 報酬・請求・リバランス・決済など）を見つける。

- 対象：arbitrum / base / optimism（ネイティブ ETH）。
- 直近ブロックの関数呼び出し tx を少数サンプルし、receipt を読む。
- receipt に Swap / LiquidationCall を含む tx は他の scout の担当なので除外（重ねない）。
- tx.from の全 ERC20 Transfer 純増（全トークンを llama 価格で評価）＋ネイティブ残高増分（gas 込み）
  がプラスの tx を「稼いだ呼び出し」とみなし、送信者ごとに 24h 集計して earners に返す。
自己完結。署名・送信なし。中継（research レーン）経由のみ。
"""
import json
import time

import requests

INTERVAL_SEC = 3600
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_l2_keeper"
CHAINS = ["arbitrum", "base", "optimism"]
LLAMA_CHAIN = {"arbitrum": "arbitrum", "base": "base", "optimism": "optimism"}

TOPIC_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
TOPIC_SWAP = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"          # 他の scout の担当
TOPIC_LIQ_AAVE = "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"      # 他の scout の担当

MAX_PER_CHAIN = 4
MAX_TOTAL = 10
DUST_USD = 0.01


def _rpc(lane, chain, method, params):
    r = requests.post(f"{RELAY}/{lane}/{chain}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=25)
    return r.json()


def _hex(n):
    return hex(n)


def _price_eth():
    try:
        j = requests.get("https://coins.llama.fi/prices/current/coingecko:ethereum", timeout=20).json()
        return float(j["coins"]["coingecko:ethereum"]["price"])
    except Exception:  # noqa: BLE001
        return 0.0


def _prices(chain, addrs):
    """{addr_lower: usd}。llama で取れたものだけ。"""
    out = {}
    uniq = list({a.lower() for a in addrs if a})
    for i in range(0, len(uniq), 50):
        keys = ",".join(f"{LLAMA_CHAIN[chain]}:{a}" for a in uniq[i:i + 50])
        try:
            j = requests.get(f"https://coins.llama.fi/prices/current/{keys}", timeout=20).json()
            for k, v in j.get("coins", {}).items():
                out[k.split(":")[-1].lower()] = float(v["price"])
        except Exception:  # noqa: BLE001
            pass
    return out


def _decimals(chain, token, cache):
    t = token.lower()
    if t in cache:
        return cache[t]
    try:
        j = _rpc("research", chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
        res = j.get("result")
        d = int(res, 16) if res and res != "0x" else 18
    except Exception:  # noqa: BLE001
        d = 18
    cache[t] = d
    return d


def _analyze(chain, tx, block_hex, dec_cache, eth_usd):
    """1 tx の tx.from 純益 USD（gas 込み）。除外は {'skip':..}。"""
    try:
        rec = _rpc("research", chain, "eth_getTransactionReceipt", [tx["hash"]]).get("result")
    except Exception:  # noqa: BLE001
        return None
    if not rec or rec.get("status") != "0x1":
        return None
    logs = rec.get("logs", [])
    t0s = [l["topics"][0] for l in logs if l.get("topics")]
    if TOPIC_SWAP in t0s or TOPIC_LIQ_AAVE in t0s:
        return {"skip": "covered"}
    if len(logs) < 3:
        return {"skip": "simple"}
    sender = tx["from"].lower()
    delta = {}
    for l in logs:
        tp = l.get("topics") or []
        if len(tp) < 3 or tp[0] != TOPIC_TRANSFER:
            continue
        try:
            frm = "0x" + tp[1][-40:]
            to = "0x" + tp[2][-40:]
            val = int(l["data"], 16) if l.get("data") and l["data"] != "0x" else 0
        except Exception:  # noqa: BLE001
            continue
        token = l["address"]
        if frm.lower() == sender:
            delta[token] = delta.get(token, 0) - val
        if to.lower() == sender:
            delta[token] = delta.get(token, 0) + val
    prices = _prices(chain, list(delta.keys()))
    erc20_usd = 0.0
    unvalued = []
    for token, dv in delta.items():
        if dv == 0:
            continue
        p = prices.get(token.lower())
        if p is None:
            unvalued.append(token)
            continue
        d = _decimals(chain, token, dec_cache)
        erc20_usd += (dv / (10 ** d)) * p
    try:
        bn = int(block_hex, 16)
        before = int(_rpc("research", chain, "eth_getBalance", [tx["from"], _hex(bn - 1)]).get("result", "0x0"), 16)
        after = int(_rpc("research", chain, "eth_getBalance", [tx["from"], block_hex]).get("result", "0x0"), 16)
        native_delta = (after - before) / 1e18          # gas と送出/受取を全部含む
    except Exception:  # noqa: BLE001
        native_delta = 0.0
    net_usd = erc20_usd + native_delta * eth_usd
    try:
        gas_usd = int(rec["gasUsed"], 16) * int(rec.get("effectiveGasPrice", "0x0"), 16) / 1e18 * eth_usd
    except Exception:  # noqa: BLE001
        gas_usd = 0.0
    return {"sender": sender, "net_usd": net_usd, "gas_usd": gas_usd,
            "block": int(block_hex, 16), "tx": tx["hash"],
            "to": (tx.get("to") or "").lower(), "unvalued": unvalued}


def step(state):
    eth_usd = _price_eth()
    errors = 0
    dec_cache = state.setdefault("decimals", {})
    hist = state.setdefault("hist", {})      # "chain|addr" -> [[ts, net, gas, block, tx], ...]
    found, analyzed = [], 0
    now = int(time.time())
    blocks = {}

    for chain in CHAINS:
        if analyzed >= MAX_TOTAL:
            break
        try:
            bn = int(_rpc("research", chain, "eth_blockNumber", []).get("result", "0x0"), 16)
            blk = _rpc("research", chain, "eth_getBlockByNumber", [_hex(bn), True]).get("result")
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        if not blk:
            errors += 1
            continue
        blocks[chain] = bn
        cand = [tx for tx in blk.get("transactions", [])
                if isinstance(tx, dict) and tx.get("to") and len(tx.get("input", "0x")) > 10]
        for tx in cand[-MAX_PER_CHAIN:]:
            if analyzed >= MAX_TOTAL:
                break
            analyzed += 1
            r = _analyze(chain, tx, _hex(bn), dec_cache, eth_usd)
            if r is None:
                errors += 1
                continue
            if "skip" in r:
                continue
            if r["net_usd"] > DUST_USD:
                found.append((chain, r))

    for chain, r in found:
        hist.setdefault(f"{chain}|{r['sender']}", []).append(
            [now, round(r["net_usd"], 6), round(r["gas_usd"], 6), r["block"], r["tx"]])

    # 24h 窓に整理
    cut = now - 86400
    for key in list(hist.keys()):
        hist[key] = [x for x in hist[key] if x[0] >= cut]
        if not hist[key]:
            del hist[key]
    block_addrs = {}
    for key, rows in hist.items():
        chain, addr = key.split("|", 1)
        for x in rows:
            block_addrs.setdefault((chain, x[3]), set()).add(addr)

    earners = []
    for key, rows in hist.items():
        chain, addr = key.split("|", 1)
        speed = "no"
        for x in rows:
            if len(block_addrs.get((chain, x[3]), ())) > 1:
                speed = "yes"
                break
        profit = sum(x[1] for x in rows)
        gas_avg = sum(x[2] for x in rows) / len(rows)
        earners.append({
            "chain": chain, "address": addr, "contract": None,
            "method": "DEX swap でも清算でもない複雑な関数呼び出し（keeper 報酬・請求・リバランス・決済の疑い）。利益＝tx.from の全 ERC20 Transfer 純増×価格＋ネイティブ残高増分（gas 込み）",
            "count_24h": len(rows),
            "est_profit_usd_24h": round(profit, 6),
            "gas_usd_avg": round(gas_avg, 6),
            "speed_race": speed,
            "evidence_tx": [x[4] for x in rows[:3]],
        })
    earners.sort(key=lambda e: e["est_profit_usd_24h"], reverse=True)

    return {
        "errors": errors,
        "opportunities": len(found),
        "est_net_usd": round(sum(r["net_usd"] for _, r in found), 6),
        "positive": len(found),
        "earners": earners[:10],
        "scanned": {"blocks": blocks, "analyzed": analyzed},
        "eth_usd": eth_usd,
        "note": "L2 の DEX swap（Swap ログ）と清算（LiquidationCall）は他の scout の担当なので除外。それ以外の複雑な関数呼び出しから tx.from の全トークン純増（全 ERC20 を llama 価格で評価、価格の取れないトークンは除外＝下限）＋ネイティブ残高増分（gas 込み）がプラスの主体を earners に。count_24h/est_profit_usd_24h は state.hist の 24h 実測（初回は 24h 未満＝下限）。速さ勝負は同ブロックに他の稼ぎ手がいたら yes。割り込み（サンドイッチ・フロントラン）はしない。",
    }
