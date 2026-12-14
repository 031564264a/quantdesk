import json
import time

import requests

INTERVAL_SEC = 600
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CHAIN = "mode"
CALLER = "ds_liq_paper_mode"

# 実在の清算者 0x96fc3ca1 が呼ぶ先 = Mode の Aave 互換プール
POOL = "0x04c3f4c9b12b1041b2fd2e481452e7c861fe1ff8"

BORROW_TOPIC = "0xb3d084820fb1a9decffb176436bd02558d15fac9b0ddfed8c465eed160e69b3"
LIQ_TOPIC = "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"
SEL_UAD = "0xbf92857c"    # getUserAccountData(address)
SEL_CFG = "0xc44b11f7"    # getConfiguration(address)
SEL_RLIST = "0xd1946dbc"  # getReservesList()

WINDOW = 300
CHUNK = 100
MAX_USERS = 30
MAX_RESERVES = 15
CLOSE_FACTOR = 0.5
SALE_BPS = 30
GAS_UNITS = 600000

_id = 0


def rpc(method, params, timeout=20):
    global _id
    _id += 1
    r = requests.post(
        f"{RELAY}/paper/{CHAIN}",
        json={"jsonrpc": "2.0", "id": _id, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER, "Content-Type": "application/json"},
        timeout=timeout,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"].get("message", "rpc error")))
    return j.get("result")


def eth_call(to, data):
    return rpc("eth_call", [{"to": to, "data": data}, "latest"])


def pad_addr(a):
    return a.lower().replace("0x", "").rjust(64, "0")


def dec_uints(data, n):
    raw = bytes.fromhex(data[2:])
    return [int.from_bytes(raw[i * 32:(i + 1) * 32], "big") for i in range(n)]


def dec_addr_array(data):
    raw = bytes.fromhex(data[2:])
    off = int.from_bytes(raw[0:32], "big")
    ln = int.from_bytes(raw[off:off + 32], "big")
    out = []
    for i in range(ln):
        w = raw[off + 32 + i * 32: off + 64 + i * 32]
        out.append("0x" + w[12:32].hex())
    return out


def fetch_eth():
    try:
        r = requests.get("https://coins.llama.fi/prices/current/coingecko:ethereum", timeout=15)
        return float(r.json()["coins"]["coingecko:ethereum"]["price"])
    except Exception:  # noqa: BLE001
        return 0.0


def get_logs(topic, frm, to):
    return rpc("eth_getLogs", [{"address": POOL, "fromBlock": hex(frm), "toBlock": hex(to), "topics": [topic]}])


def step(state):
    errors = 0
    opps = []
    est = 0.0
    positive = 0
    races = {"won": 0, "lost": 0, "unknown": 0}

    eth_usd = state.get("eth_usd") or fetch_eth()

    try:
        latest = int(rpc("eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "chain": CHAIN, "pool": POOL, "note": "mode: blockNumber 失敗"}

    frm = max(0, latest - WINDOW + 1)

    # 実測ボーナス：全リザーブの getConfiguration bits32..47 を読んで中央値
    bonus_bps = 10500
    try:
        reserves = dec_addr_array(eth_call(POOL, SEL_RLIST))
        bonuses = []
        for a in reserves[:MAX_RESERVES]:
            try:
                cfg = dec_uints(eth_call(POOL, SEL_CFG + pad_addr(a)), 1)[0]
                b = (cfg >> 32) & 0xFFFF
                if 10000 < b < 20000:
                    bonuses.append(b)
            except Exception:  # noqa: BLE001
                errors += 1
        if bonuses:
            bonus_bps = sorted(bonuses)[len(bonuses) // 2]
    except Exception:  # noqa: BLE001
        errors += 1

    # 実測ガス
    try:
        gp = int(rpc("eth_gasPrice", []), 16)
    except Exception:  # noqa: BLE001
        gp = 0
        errors += 1
    gas_usd = GAS_UNITS * gp * (eth_usd or 0) / 1e18

    # 直近窓の Borrow ログ → 借り手(onBehalfOf = topic2)
    borrowers = []
    b = frm
    while b <= latest:
        to = min(b + CHUNK - 1, latest)
        try:
            for lg in get_logs(BORROW_TOPIC, b, to) or []:
                tp = lg.get("topics", [])
                if len(tp) >= 3:
                    borrowers.append("0x" + tp[2][-40:])
        except Exception:  # noqa: BLE001
            errors += 1
        b = to + 1

    # 窓内で既に清算された借り手（race 判定用）
    liq_users = set()
    b = frm
    while b <= latest:
        to = min(b + CHUNK - 1, latest)
        try:
            for lg in get_logs(LIQ_TOPIC, b, to) or []:
                tp = lg.get("topics", [])
                if len(tp) >= 4:
                    liq_users.add(("0x" + tp[3][-40:]).lower())
        except Exception:  # noqa: BLE001
            pass
        b = to + 1

    uniq = list(dict.fromkeys(borrowers))[:MAX_USERS]
    for u in uniq:
        try:
            d = dec_uints(eth_call(POOL, SEL_UAD + pad_addr(u)), 6)
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        collat = d[0] / 1e8
        debt = d[1] / 1e8
        hf = d[5] / 1e18
        if debt <= 0 or hf >= 1.0:
            continue
        debt_to_cover = debt * CLOSE_FACTOR
        seized = debt_to_cover * bonus_bps / 10000.0
        gross = seized - debt_to_cover
        sale = seized * SALE_BPS / 10000.0
        net = gross - sale - gas_usd
        race = "lost" if u.lower() in liq_users else "unknown"
        races[race] = races.get(race, 0) + 1
        est += net
        if net > 0:
            positive += 1
        opps.append({
            "chain": CHAIN, "user": u, "hf": round(hf, 4),
            "collateral_usd": round(collat, 2), "debt_usd": round(debt, 2),
            "bonus_bps": bonus_bps, "gas_usd": round(gas_usd, 6),
            "est_net_usd": round(net, 6), "race": race, "detect_block": latest,
        })

    state["eth_usd"] = eth_usd
    hist = state.get("hist", [])
    hist.append({"t": int(time.time()), "est": round(est, 6), "n": len(opps)})
    state["hist"] = hist[-96:]

    return {
        "errors": errors,
        "opportunities": len(opps),
        "est_net_usd": round(est, 6),
        "positive": positive,
        "chain": CHAIN,
        "pool": POOL,
        "bonus_bps": bonus_bps,
        "gas_usd": round(gas_usd, 6),
        "eth_usd": eth_usd,
        "latest_block": latest,
        "races": races,
        "opportunities_detail": opps,
        "note": "Mode の Aave 互換プール 0x04c3…（実在の清算者 0x96fc3ca1 が liquidationCall を呼ぶ先）をまねた paper 清算 bot。直近300ブロックの Borrow ログの借り手を getUserAccountData で HF<1 判定（新しく水中になったものだけ＝放置の HF0.005 は窓外で混ざらない）。純益=min(債務×50%,担保)×(実測ボーナス−1)−売却30bps−実測ガス。ボーナスは getConfiguration bits32..47 の全リザーブ中央値。race は窓内に同 user の LiquidationCall があれば lost、無ければ unknown。割り込みはしない。",
    }
