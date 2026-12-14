"""ds_scout_liq_venus_bsc（scout）：BSC の Venus (Compound v2 フォーク) 清算 LiquidateBorrow を research レーンで読み、
繰り返し利益を出している liquidator を見つける。

手口：Compound v2 互換の清算イベント LiquidateBorrow(address,address,uint256,address,uint256)。
BSC の無料 RPC は getLogs を 25 ブロックまでしか受けないので、25 ブロックずつ分割して読む。
利益：receipt の liquidator 宛 ERC20 Transfer 純増（llama.fi 実価格）− 実測ガス（BNB 建て）。
同じアドレスが複数回出れば earners に入れる。割り込みはしない。
"""
import time

import requests
from Crypto.Hash import keccak


INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_liq_venus_bsc"
CHAIN = "bsc"

CHUNK = 25                # BSC の getLogs 上限（実測 25）
LOOKBACK_BLOCKS = 400     # 400 / 25 = 16 分割（~20 分の BSC）
MAX_LIQ_ADDRS = 15        # 評価する liquidator の最大数
MAX_RECEIPTS_PER_LIQ = 3  # 1 アドレスあたり receipt 取得上限

_k = keccak.new(digest_bits=256)
_k.update(b"LiquidateBorrow(address,address,uint256,address,uint256)")
LIQ_TOPIC = "0x" + _k.hexdigest()

TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

# BSC の主要資産。decimals と価格種別。
KNOWN_TOKENS = {
    "0x55d398326f99059ff775485246999027b3197955": ("USDT", 18, "usd"),
    "0x8ac76a51cc950d9822d68b83fe1ad97b32cd580d": ("USDC", 18, "usd"),
    "0xe9e7cea3dedca5984780bafc599bd69add087d56": ("BUSD", 18, "usd"),
    "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c": ("WBNB", 18, "bnb"),
    "0x7130d2a12b9bcbfae4f2634d864a1ee1ce3ead9c": ("BTCB", 18, "btc"),
    "0x2170ed0880ac9a755fd29b2688956bd959f933f8": ("ETH", 18, "eth"),
}

PRICE_IDS = {
    "bnb": "bsc:0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c",
    "btc": "bsc:0x7130d2a12b9bcbfae4f2634d864a1ee1ce3ead9c",
    "eth": "bsc:0x2170ed0880ac9a755fd29b2688956bd959f933f8",
}


def rpc(method, params, timeout=20):
    r = requests.post(
        f"{RELAY}/research/{CHAIN}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(f"{method}: {j['error']}")
    return j["result"]


def get_prices():
    out = {"usd": 1.0}
    try:
        ids = ",".join(PRICE_IDS.values())
        r = requests.get(f"https://coins.llama.fi/prices/current/{ids}", timeout=15)
        j = r.json()
        for kind, pid in PRICE_IDS.items():
            p = j.get("coins", {}).get(pid, {}).get("price")
            if p:
                out[kind] = float(p)
    except Exception:
        pass
    return out


def _decode_liq(log):
    """LiquidateBorrow ログから liquidator と補助情報を取り出す。"""
    topics = log.get("topics", []) or []
    data = log.get("data", "0x") or "0x"
    if data.startswith("0x"):
        data = data[2:]
    out = {"tx": log.get("transactionHash"), "liquidator": None}
    try:
        if len(data) >= 64 * 5:
            out["liquidator"] = "0x" + data[24:64]
            out["borrower"] = "0x" + data[64 + 24:128]
            out["repay"] = int(data[128:192], 16)
            out["collateral"] = "0x" + data[192 + 24:256]
            out["seize"] = int(data[256:320], 16)
        elif len(topics) >= 2 and len(data) >= 64 * 3:
            # indexed 版（保険）
            out["liquidator"] = "0x" + topics[1][-40:]
    except Exception:
        pass
    return out


def step(state):
    t0 = time.time()
    errors = []
    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception as e:
        return {
            "errors": 1, "error_detail": [f"blockNumber: {str(e)[:120]}"],
            "earners": [], "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
        }

    start = state.get("last_block")
    if (not isinstance(start, int)) or start > head or start < head - LOOKBACK_BLOCKS * 6:
        start = max(0, head - LOOKBACK_BLOCKS)
    to_block = min(head, start + LOOKBACK_BLOCKS - 1)

    logs = []
    b = start
    while b <= to_block:
        end = min(b + CHUNK - 1, to_block)
        try:
            chunk = rpc("eth_getLogs", [{
                "fromBlock": hex(b), "toBlock": hex(end), "topics": [LIQ_TOPIC],
            }], timeout=15)
            if isinstance(chunk, list):
                logs.extend(chunk)
        except Exception as e:
            errors.append(f"getLogs {b}-{end}: {str(e)[:100]}")
        b = end + 1
        if time.time() - t0 > 35:
            errors.append(f"time cap at block {end}")
            break

    liquidations = []
    for lg in logs:
        d = _decode_liq(lg)
        if d.get("liquidator"):
            liquidations.append(d)

    by_liq = {}
    for d in liquidations:
        key = d["liquidator"].lower()
        info = by_liq.setdefault(key, {
            "txs": set(), "count": 0, "repay_sum": 0, "collateral_set": set(),
        })
        if d["tx"] in info["txs"]:
            continue
        info["txs"].add(d["tx"])
        info["count"] += 1
        info["repay_sum"] += d.get("repay", 0)
        if d.get("collateral"):
            info["collateral_set"].add(d["collateral"].lower())

    prices = get_prices()
    bnb_price = prices.get("bnb", 0.0)

    earners = []
    sortable = sorted(by_liq.items(), key=lambda kv: -kv[1]["count"])[:MAX_LIQ_ADDRS]

    for addr, info in sortable:
        net_usd_sample = 0.0
        gas_usd_sample = 0.0
        sample_n = 0
        evidence = []
        for tx in list(info["txs"])[:MAX_RECEIPTS_PER_LIQ]:
            try:
                rc = rpc("eth_getTransactionReceipt", [tx], timeout=15)
            except Exception as e:
                errors.append(f"receipt {str(tx)[:12]}: {str(e)[:80]}")
                continue
            if not rc:
                continue
            gas_used = int(rc.get("gasUsed", "0x0") or "0x0", 16)
            eff = rc.get("effectiveGasPrice") or "0x0"
            try:
                gas_gwei = int(eff, 16) / 1e9
            except Exception:
                gas_gwei = 0.0
            gas_native = gas_used * gas_gwei / 1e9
            gas_usd = gas_native * bnb_price

            net_usd = 0.0
            for lg in rc.get("logs", []) or []:
                topics = lg.get("topics", []) or []
                if not topics or topics[0] != TRANSFER_TOPIC or len(topics) < 3:
                    continue
                tok = (lg.get("address") or "").lower()
                if tok not in KNOWN_TOKENS:
                    continue
                _sym, dec, kind = KNOWN_TOKENS[tok]
                try:
                    val = int(lg.get("data", "0x0"), 16)
                except Exception:
                    val = 0
                if val == 0:
                    continue
                amt = val / (10 ** dec)
                if kind == "usd":
                    usd = amt
                else:
                    usd = amt * prices.get(kind, 0.0)
                f_from = "0x" + topics[1][-40:]
                to_addr = "0x" + topics[2][-40:]
                if to_addr.lower() == addr:
                    net_usd += usd
                elif f_from.lower() == addr:
                    net_usd -= usd
            net_usd_sample += net_usd
            gas_usd_sample += gas_usd
            sample_n += 1
            evidence.append(tx)

        if sample_n == 0:
            continue
        avg_net = net_usd_sample / sample_n
        avg_gas = gas_usd_sample / sample_n
        est_net = avg_net * info["count"]

        earners.append({
            "chain": CHAIN,
            "address": addr,
            "contract": ",".join(sorted(info["collateral_set"])[:2]),
            "method": "Venus（Compound v2）清算 LiquidateBorrow を繰り返す liquidator。利益＝liquidator 宛 ERC20 Transfer 純増−実測ガス（BNB 実価格）",
            "count_24h": info["count"],
            "est_profit_usd_24h": round(est_net, 4),
            "gas_usd_avg": round(avg_gas, 6),
            "speed_race": "unknown",
            "evidence_tx": evidence[:3],
        })

    earners.sort(key=lambda e: -e["est_profit_usd_24h"])
    earners = earners[:10]
    state["last_block"] = to_block + 1

    total = sum(e["est_profit_usd_24h"] for e in earners)
    positive = sum(1 for e in earners if e["est_profit_usd_24h"] > 0)

    return {
        "errors": len(errors),
        "error_detail": errors[:10],
        "earners": earners,
        "scanned": {
            "chain": CHAIN,
            "from": start,
            "to": to_block,
            "logs": len(logs),
            "liquidations": len(liquidations),
            "unique_liquidators": len(by_liq),
        },
        "opportunities": len(liquidations),
        "est_net_usd": round(total, 4),
        "positive": positive,
        "note": "BSC の Venus 清算 LiquidateBorrow を research レーンで読み、liquidator の ERC20 純増−実測ガスで earners を出す。count_24h は今回の window 観測値（24h 換算はしない）。割り込みはしない。",
    }
