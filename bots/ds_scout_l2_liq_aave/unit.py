"""ds_scout_l2_liq_aave：L2 の Aave v3 清算（LiquidationCall）を research レーンで読み、
繰り返し清算して利益を出している liquidator（送信者・呼び出し先）を earners として返す調査単位。
自己完結。ファイル書き込みは一切しない（runner が渡す state だけに保存する）。
"""
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545/research"
CALLER = "ds_scout_l2_liq_aave"
LLAMA = "https://coins.llama.fi"

# Aave v3 Pool（各チェーン）。LiquidationCall の emit 元。
POOLS = {
    "arbitrum": "0x794a61358D6845594F94dc1DB02A252b5b4814aD",
    "base": "0xA238Dd80C259a72e81d7e4664a9801593F98d1c5",
    "optimism": "0x794a61358D6845594F94dc1DB02A252b5b4814aD",
    "polygon": "0x794a61358D6845594F94dc1DB02A252b5b4814aD",
}
# 走査するブロック数（チェーンごと）。getLogs は CHUNK ブロックずつ分割する。
WINDOW = {"arbitrum": 900, "base": 600, "optimism": 600, "polygon": 600}
CHUNK = 300
MAX_ANALYZE = 40
# 売却手数料の仮定（清算で担保を DEX 売却するコスト、保守的）
FEE = 0.0005
SUSPECT_USD = 20000.0

# ネイティブ価格のためのラップトークン
NATIVE = {
    "arbitrum": "0x82af49447d8a07e3bd95bd0d56f35241523fbab1",
    "base": "0x4200000000000000000000000000000000000006",
    "optimism": "0x4200000000000000000000000000000000000006",
    "polygon": "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270",
}


def _topic0():
    k = keccak.new(digest_bits=256)
    k.update(b"LiquidationCall(address,address,address,uint256,uint256,address,bool)")
    return "0x" + k.hexdigest()


TOPIC0 = _topic0()


def rpc(chain, method, params):
    r = requests.post(
        "%s/%s" % (RELAY, chain),
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=20,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def get_logs(chain, pool, frm, to):
    out = []
    a = frm
    while a <= to:
        b = min(a + CHUNK - 1, to)
        try:
            logs = rpc(chain, "eth_getLogs", [{"address": pool, "fromBlock": hex(a),
                                               "toBlock": hex(b), "topics": [TOPIC0]}])
            if logs:
                out.extend(logs)
        except Exception:  # noqa: BLE001
            pass
        a = b + 1
    return out


def decode_liq(log):
    try:
        topics = log["topics"]
        if len(topics) < 4:
            return None
        data = log["data"][2:]
        if len(data) < 256:
            return None
        debt_to_cover = int(data[0:64], 16)
        liq_coll = int(data[64:128], 16)
        liquidator = "0x" + data[152:192]
        receive_atoken = int(data[192:256], 16) != 0
        collateral = "0x" + topics[1][-40:]
        debt = "0x" + topics[2][-40:]
        return {"liquidator": liquidator.lower(), "collateral": collateral.lower(),
                "debt": debt.lower(), "liq_coll": liq_coll, "debtToCover": debt_to_cover,
                "receive_atoken": receive_atoken, "tx": log["transactionHash"],
                "block": int(log["blockNumber"], 16)}
    except Exception:  # noqa: BLE001
        return None


def decimals(chain, token, cache):
    if token in cache:
        return cache[token]
    try:
        r = rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
        d = int(r, 16)
        d = d if 0 <= d <= 36 else 18
    except Exception:  # noqa: BLE001
        d = 18
    cache[token] = d
    return d


def prices(chain, addrs):
    addrs = [a for a in set(addrs) if a]
    if not addrs:
        return {}
    coins = ",".join("%s:%s" % (chain, a.lower()) for a in addrs)
    try:
        r = requests.get("%s/prices/current/%s" % (LLAMA, coins), timeout=20)
        j = r.json()
        out = {}
        for k, v in j.get("coins", {}).items():
            out[k.split(":", 1)[1].lower()] = float(v.get("price", 0) or 0)
        return out
    except Exception:  # noqa: BLE001
        return {}


def gas_cost_usd(chain, tx, native_price):
    try:
        rc = rpc(chain, "eth_getTransactionReceipt", [tx])
        gu = int(rc["gasUsed"], 16)
        egp = int(rc.get("effectiveGasPrice", "0x0"), 16)
        return (gu * egp / 1e18) * native_price
    except Exception:  # noqa: BLE001
        return 0.0


def step(state):
    errors = 0
    analyzed = 0
    run_net = 0.0
    run_pos = 0
    unvalued = 0
    scanned = {}
    now = time.time()

    seen = state.setdefault("seen", {})       # "chain:addr" -> [[ts, net, gas, valued], ...]
    tx_seen = state.setdefault("tx_seen", {})  # txhash -> ts
    ev = state.setdefault("ev", {})            # "chain:addr" -> [tx, ...]
    decc = state.setdefault("dec", {})

    for chain, pool in POOLS.items():
        if analyzed >= MAX_ANALYZE:
            break
        try:
            head = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        win = WINDOW.get(chain, 600)
        frm = max(0, head - win + 1)
        try:
            logs = get_logs(chain, pool, frm, head)
        except Exception:  # noqa: BLE001
            errors += 1
            logs = []
        items = [d for d in (decode_liq(lg) for lg in logs) if d]
        scanned[chain] = {"from": frm, "to": head, "logs": len(logs), "liq": len(items)}

        assets = set()
        for d in items:
            assets.add(d["collateral"])
            assets.add(d["debt"])
        pr = prices(chain, assets) if assets else {}
        ntok = NATIVE.get(chain, "")
        nprice = prices(chain, [ntok]).get(ntok.lower(), 0.0) if ntok else 0.0

        for d in items:
            if analyzed >= MAX_ANALYZE:
                break
            tx = d["tx"]
            if tx in tx_seen:
                continue
            tx_seen[tx] = now
            analyzed += 1

            pc = pr.get(d["collateral"], 0.0)
            pd = pr.get(d["debt"], 0.0)
            valued = False
            net = 0.0
            gas = 0.0
            if pc > 0 and pd > 0:
                dc = decimals(chain, d["collateral"], decc)
                dd = decimals(chain, d["debt"], decc)
                coll_amt = d["liq_coll"] / (10 ** dc)
                debt_amt = d["debtToCover"] / (10 ** dd)
                gross = coll_amt * pc - debt_amt * pd
                if abs(gross) <= SUSPECT_USD:
                    gas = gas_cost_usd(chain, tx, nprice)
                    net = gross * (1 - FEE) - gas
                    valued = True
                else:
                    unvalued += 1
            else:
                unvalued += 1

            key = "%s:%s" % (chain, d["liquidator"])
            seen.setdefault(key, []).append([now, round(net, 6), round(gas, 6), 1 if valued else 0])
            lst = ev.setdefault(key, [])
            if tx not in lst:
                lst.insert(0, tx)
                del lst[5:]
            run_net += net
            if net > 0:
                run_pos += 1

    # 24h より古い記録を捨てる
    for k in list(seen):
        keep = [r for r in seen[k] if now - r[0] <= 86400]
        if keep:
            seen[k] = keep
        else:
            del seen[k]
    for k in list(tx_seen):
        if now - tx_seen[k] > 86400:
            del tx_seen[k]

    earners = []
    for key, rows in seen.items():
        if not rows:
            continue
        chain_, addr = key.split(":", 1)
        cnt = len(rows)
        val = [r for r in rows if r[3]]
        tot = sum(r[1] for r in val)
        if tot <= 0:
            continue
        gas_avg = (sum(r[2] for r in val) / len(val)) if val else 0.0
        earners.append({
            "chain": chain_,
            "address": addr,
            "contract": addr,
            "method": "Aave v3 LiquidationCall の liquidator（清算して担保を割安取得）。利益＝清算担保額×価格×(1−売却手数料)−返済額×価格−実測ガス",
            "count_24h": cnt,
            "est_profit_usd_24h": round(tot, 4),
            "gas_usd_avg": round(gas_avg, 6),
            "speed_race": "unknown",
            "evidence_tx": ev.get(key, [])[:2],
        })
    earners.sort(key=lambda e: (e["est_profit_usd_24h"], e["count_24h"]), reverse=True)
    earners = earners[:10]

    return {
        "errors": errors,
        "opportunities": analyzed,
        "est_net_usd": round(run_net, 4),
        "positive": run_pos,
        "earners": earners,
        "scanned": scanned,
        "unvalued": unvalued,
        "note": "est は清算担保額×coins.llama.fi 価格×(1−売却手数料)−返済額×価格−実測ガス（gasUsed×effectiveGasPrice×ネイティブ価格）。担保・借入のどちらかの価格が取れない清算は unvalued に数え、利益は下限。同一 tx は state.tx_seen で二重計上しない。count/est は state.hist の 24h 実測（初回は下限）。割り込み（サンドイッチ・フロントラン）はしない。",
    }
