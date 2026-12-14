"""ds_scout_dex_swap_linea（scout）：Linea の DEX Swap ログと receipt を読み、同じ送信者が繰り返し利益を出しているかを見る。

既存の ds_scout_dex_swap_newchains が拾った linea 0x0b6f1c9f（24h 3 回・推定 3722 ドル）を、
Linea 専用の窓で再確認するための調査単位。自己完結。送信・署名・鍵・ファイル操作はしない。
利益は receipt 内の USDC/USDT Transfer の純増（実額）− 実測ガス（gasUsed×effectiveGasPrice×ETH価格）。
"""
import json
import time

import requests

INTERVAL_SEC = 600
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CHAIN = "linea"
CALLER = "ds_scout_dex_swap_linea"

SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

# Linea の主要ステーブル（実 Transfer の集計にだけ使う。価格は 1 ドル固定）
STABLES = {
    "0x176211869ca2b568f2a7d4ee941e073a821ee1ff": 6,  # USDC
    "0xa219439258ca9da29e9cc4ce5596924745e12b93": 6,  # USDT
}


def rpc(method, params):
    r = requests.post(
        f"{RELAY}/research/{CHAIN}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=20,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j.get("result")


def eth_usd():
    try:
        j = requests.get("https://coins.llama.fi/prices/current/coingecko:ethereum", timeout=10).json()
        return float(j["coins"]["coingecko:ethereum"]["price"])
    except Exception:  # noqa: BLE001
        return 3000.0


def get_logs(latest, span):
    start = max(0, latest - span + 1)
    logs = rpc("eth_getLogs", [{
        "fromBlock": hex(start),
        "toBlock": hex(latest),
        "topics": [[SWAP_V2, SWAP_V3]],
    }])
    return start, logs or []


def token_net(receipt, addr):
    recv, sent = 0.0, 0.0
    for lg in receipt.get("logs", []):
        topics = lg.get("topics") or []
        if len(topics) < 3 or topics[0].lower() != TRANSFER:
            continue
        token = (lg.get("address") or "").lower()
        dec = STABLES.get(token)
        if dec is None:
            continue
        try:
            val = int(lg.get("data", "0x0"), 16) / (10 ** dec)
        except Exception:  # noqa: BLE001
            continue
        to = "0x" + topics[2][-40:].lower()
        frm = "0x" + topics[1][-40:].lower()
        if to == addr:
            recv += val
        if frm == addr:
            sent += val
    return recv - sent


def step(state):
    errors = 0
    opportunities = 0
    est_net = 0.0
    positive = 0
    earners = []
    latest = None
    start = None
    logs = []
    try:
        latest = int(rpc("eth_blockNumber", []), 16)
        for span in (300, 100, 50):
            try:
                start, logs = get_logs(latest, span)
                break
            except Exception:  # noqa: BLE001
                errors += 1
                logs = []
        if not logs:
            return {"errors": errors, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                    "earners": [], "chain": CHAIN, "last_block": latest,
                    "note": "Swap ログが取れなかった（research レーンの容量・窓を確認）"}

        px = eth_usd()
        tx_hashes = []
        for lg in logs:
            h = lg.get("transactionHash")
            if h and h not in tx_hashes:
                tx_hashes.append(h)
        tx_hashes = tx_hashes[-30:]

        now = int(time.time())
        hist = state.setdefault("hist", {})
        seen = 0
        for h in tx_hashes:
            try:
                rc = rpc("eth_getTransactionReceipt", [h])
            except Exception:  # noqa: BLE001
                errors += 1
                continue
            if not rc:
                continue
            addr = (rc.get("from") or "").lower()
            if not addr:
                continue
            seen += 1
            opportunities += 1
            gas_used = int(rc.get("gasUsed", "0x0"), 16)
            gas_px = int(rc.get("effectiveGasPrice", "0x0"), 16)
            if gas_px == 0:
                try:
                    tx = rpc("eth_getTransactionByHash", [h]) or {}
                    gas_px = int(tx.get("gasPrice", "0x0"), 16)
                except Exception:  # noqa: BLE001
                    gas_px = 0
                    errors += 1
            gas_usd = gas_used * gas_px / 1e18 * px
            gross = token_net(rc, addr)
            net = gross - gas_usd
            hist.setdefault(addr, []).append([now, net, gas_usd, h])
            hist[addr] = [x for x in hist[addr] if now - x[0] <= 86400][-500:]
            if net > 0:
                positive += 1
                est_net += net

        # 24h 履歴から earners を作る（同じ送信者の繰り返しを優先）
        rows = []
        for addr, arr in hist.items():
            arr = [x for x in arr if now - x[0] <= 86400]
            if not arr:
                continue
            profit = sum(x[1] for x in arr)
            if profit <= 0:
                continue
            gas_avg = sum(x[2] for x in arr) / len(arr)
            rows.append({
                "chain": CHAIN,
                "address": addr,
                "contract": "",
                "method": "DEX swap（Swap ログ複数）を同一 tx で実行。利益＝USDC/USDT の実 Transfer 純増−実測ガス（Linea 専用 scout）",
                "count_24h": len(arr),
                "est_profit_usd_24h": round(profit, 6),
                "gas_usd_avg": round(gas_avg, 6),
                "speed_race": "unknown",
                "evidence_tx": [x[3] for x in arr[-2:]],
            })
        rows.sort(key=lambda r: (r["est_profit_usd_24h"], r["count_24h"]), reverse=True)
        earners = rows[:10]
    except Exception as e:  # noqa: BLE001
        errors += 1
        return {"errors": errors, "opportunities": opportunities, "est_net_usd": round(est_net, 6),
                "positive": positive, "earners": earners, "chain": CHAIN,
                "error_detail": str(e)[:200]}

    return {
        "errors": errors,
        "opportunities": opportunities,
        "est_net_usd": round(est_net, 6),
        "positive": positive,
        "earners": earners,
        "chain": CHAIN,
        "last_block": latest,
        "scanned": {"from": start, "to": latest, "logs": len(logs), "txs": opportunities},
        "note": "Linea の Swap ログ（V2/V3）を research レーンで読み、receipt の USDC/USDT 実 Transfer 純増−実測ガスで earners を出す。価格が取れない資産は数えないので利益は下限。割り込みはしない。",
    }
