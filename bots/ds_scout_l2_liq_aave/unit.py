"""ds_scout_l2_liq_aave（scout）：L2 の Aave v3 系の清算を繰り返す liquidator を research レーンで見つける。

自己完結。書き込みは runner が渡す state（dict）だけ。ファイルは作らない（前版は
bots/ds_scout_l2_liq_aave/state.json を作って PermissionError になっていた＝判定 notes/judge 09:15 の fix）。
取引の送信・署名・鍵・OS 操作はしない。RPC は中継の research レーンだけ。
利益＝清算 tx の receipt で liquidator を出入りした ERC20 の純増×coins.llama.fi の価格−実測ガス
（gasUsed×effectiveGasPrice×ネイティブ価格）。価格の取れないトークンは数えない＝利益は下限。
"""
import json
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_l2_liq_aave"

# Aave v3 LiquidationCall(address indexed collateralAsset, address indexed debtAsset,
#   address indexed user, uint256 debtToCover, uint256 liquidatedCollateralAmount,
#   address liquidator, bool receiveAToken)
LIQ_TOPIC = "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

# この単位が担当する Aave v3 Pool（公式ドキュメントの V3 Pool アドレス）
POOLS = {
    "arbitrum": ["0x794a61358D6845594F94dc1DB02A252b5b4814aD"],
    "optimism": ["0x794a61358D6845594F94dc1DB02A252b5b4814aD"],
    "polygon": ["0x794a61358D6845594F94dc1DB02A252b5b4814aD"],
    "base": ["0xA238Dd80C259a72e81d7e4664a9801593F98d1c5"],
}
# ガス代の換算に使うネイティブ（WETH / WMATIC）
NATIVE = {
    "arbitrum": "0x82af49447d8a07e3bd95bd0d56f35241523fbab1",
    "optimism": "0x4200000000000000000000000000000000000006",
    "base": "0x4200000000000000000000000000000000000006",
    "polygon": "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270",
}
# 1 step で見る最大ブロック幅（増分スキャン。interval 1800 秒で 24h をカバーする）
WINDOW = {"arbitrum": 3600, "optimism": 900, "base": 900, "polygon": 600}
MAX_RECEIPTS = 40


def rpc(chain, method, params, timeout=25):
    r = requests.post(
        f"{RELAY}/research/{chain}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def prices(keys):
    out = {}
    ks = [k for k in dict.fromkeys(keys) if k]
    for i in range(0, len(ks), 40):
        try:
            r = requests.get("https://coins.llama.fi/prices/current/" + ",".join(ks[i:i + 40]), timeout=20)
            out.update(r.json().get("coins", {}))
        except Exception:  # noqa: BLE001
            pass
    return out


def get_logs(chain, pool, frm, to, chunk, errors):
    """チェーンの getLogs 上限に当たったらチャンクを半分にして再試行する。"""
    out, cur = [], frm
    while cur <= to:
        end = min(cur + chunk - 1, to)
        try:
            logs = rpc(chain, "eth_getLogs", [{"address": pool, "fromBlock": hex(cur),
                                                "toBlock": hex(end), "topics": [LIQ_TOPIC]}])
            out.extend(logs or [])
            cur = end + 1
        except Exception as e:  # noqa: BLE001
            if chunk > 20:
                chunk = max(20, chunk // 2)
                continue
            errors.append(f"{chain}:getLogs {cur}-{end}: {str(e)[:90]}")
            cur = end + 1
    return out, chunk


def parse_liq(log):
    """LiquidationCall の data から liquidator（第3ワードの下位20バイト）を取り出す。"""
    data = (log.get("data") or "0x")[2:]
    if len(data) < 192:
        return None
    return "0x" + data[152:192].lower()


def step(state):
    now = int(time.time())
    errors = []
    hist = state.get("hist") or []
    chunk_book = state.get("chunk") or {}
    events = []
    scanned = {"chains": {}, "logs": 0, "events": 0, "receipts": 0}

    for chain, pools in POOLS.items():
        try:
            latest = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{chain}:blockNumber {str(e)[:90]}")
            continue
        last = state.get("last_" + chain)
        if last is None:
            last = latest - WINDOW[chain]
        frm = max(int(last) + 1, latest - WINDOW[chain])
        state["last_" + chain] = latest
        if frm > latest:
            scanned["chains"][chain] = {"from": frm, "to": latest, "logs": 0, "liq": 0}
            continue
        chunk = int(chunk_book.get(chain) or WINDOW[chain])
        n_logs = n_liq = 0
        for pool in pools:
            logs, chunk = get_logs(chain, pool, frm, latest, chunk, errors)
            chunk_book[chain] = chunk
            n_logs += len(logs)
            for lg in logs:
                addr = parse_liq(lg)
                if not addr:
                    continue
                n_liq += 1
                try:
                    blk = int(lg.get("blockNumber", "0x0"), 16)
                except Exception:  # noqa: BLE001
                    blk = 0
                events.append({"chain": chain, "pool": pool, "tx": lg.get("transactionHash"),
                               "block": blk, "address": addr})
        scanned["chains"][chain] = {"from": frm, "to": latest, "logs": n_logs, "liq": n_liq,
                                    "chunk": chunk_book.get(chain)}
        scanned["logs"] += n_logs

    scanned["events"] = len(events)
    competitors = {}
    for ev in events:
        competitors.setdefault((ev["chain"], ev["block"]), set()).add(ev["address"])

    uniq, seen = [], set()
    for ev in events:
        key = (ev["chain"], ev["tx"])
        if not ev["tx"] or key in seen:
            continue
        seen.add(key)
        uniq.append(ev)
    uniq = uniq[:MAX_RECEIPTS]

    recs_net = []
    for ev in uniq:
        try:
            rc = rpc(ev["chain"], "eth_getTransactionReceipt", [ev["tx"]])
        except Exception as e:  # noqa: BLE001
            errors.append(f"{ev['chain']}:receipt {str(e)[:80]}")
            continue
        if not rc:
            continue
        liq = ev["address"]
        net = {}
        for lg in rc.get("logs") or []:
            tp = lg.get("topics") or []
            if len(tp) < 3 or str(tp[0]).lower() != TRANSFER_TOPIC:
                continue
            frm_a = ("0x" + str(tp[1])[-40:]).lower()
            to_a = ("0x" + str(tp[2])[-40:]).lower()
            if frm_a != liq and to_a != liq:
                continue
            d = lg.get("data") or "0x"
            if len(d) < 66:
                continue
            amt = int(d, 16)
            tok = str(lg.get("address", "")).lower()
            net[tok] = net.get(tok, 0) + (amt if to_a == liq else -amt)
        gas_used = int(rc.get("gasUsed", "0x0"), 16)
        gp = rc.get("effectiveGasPrice")
        if gp:
            gas_wei = gas_used * int(gp, 16)
        else:
            gas_wei = 0
            try:
                gas_wei = gas_used * int(rpc(ev["chain"], "eth_gasPrice", []), 16)
            except Exception:  # noqa: BLE001
                errors.append(f"{ev['chain']}:gasPrice")
        recs_net.append((ev, net, gas_wei))
    scanned["receipts"] = len(recs_net)

    keys = [f"{c}:{NATIVE[c]}" for c in POOLS]
    for ev, net, _ in recs_net:
        for tok, amt in net.items():
            if amt:
                keys.append(f"{ev['chain']}:{tok}")
    px = prices(keys)

    new_recs, unvalued, suspect = [], 0, 0
    for ev, net, gas_wei in recs_net:
        usd = 0.0
        for tok, amt in net.items():
            if not amt:
                continue
            info = px.get(f"{ev['chain']}:{tok}")
            if not info or not info.get("price"):
                unvalued += 1
                continue
            dec = int(info.get("decimals") or 18)
            usd += amt / (10 ** dec) * float(info["price"])
        if abs(usd) > 20000:  # 会計ノイズは earners に入れない
            suspect += 1
            continue
        nat = px.get(f"{ev['chain']}:{NATIVE[ev['chain']]}")
        nat_px = float(nat["price"]) if nat and nat.get("price") else 0.0
        gas_usd = gas_wei / 1e18 * nat_px
        comp = competitors.get((ev["chain"], ev["block"]), set())
        new_recs.append({"t": now, "chain": ev["chain"], "address": ev["address"],
                         "contract": ev["pool"], "profit": round(usd - gas_usd, 8),
                         "gas_usd": round(gas_usd, 8), "tx": ev["tx"], "block": ev["block"],
                         "race": "yes" if (comp - {ev["address"]}) else "unknown"})
    scanned["unvalued_tokens"] = unvalued
    scanned["suspect"] = suspect

    hist.extend(new_recs)
    cutoff = now - 3 * 86400
    hist = [h for h in hist if int(h.get("t", 0)) >= cutoff]
    state["hist"] = hist
    state["chunk"] = chunk_book

    agg = {}
    for h in hist:
        if int(h.get("t", 0)) < now - 86400 or h.get("profit", 0) <= 0:
            continue
        k = (h["chain"], h["address"])
        a = agg.setdefault(k, {"contract": h.get("contract"), "count": 0, "usd": 0.0,
                               "gas": [], "tx": [], "race": "unknown"})
        a["count"] += 1
        a["usd"] += h["profit"]
        a["gas"].append(h.get("gas_usd", 0.0))
        if len(a["tx"]) < 3:
            a["tx"].append(h["tx"])
        if h.get("race") == "yes":
            a["race"] = "yes"

    earners = []
    for (chain, address), a in sorted(agg.items(), key=lambda kv: -kv[1]["usd"])[:10]:
        earners.append({
            "chain": chain, "address": address, "contract": a["contract"],
            "method": "清算(LiquidationCall)を繰り返す liquidator。利益＝liquidator 宛 ERC20 純増×価格−実測ガス",
            "count_24h": a["count"], "est_profit_usd_24h": round(a["usd"], 6),
            "gas_usd_avg": round(sum(a["gas"]) / max(1, len(a["gas"])), 8),
            "speed_race": a["race"], "evidence_tx": a["tx"],
        })

    pos = [r for r in new_recs if r["profit"] > 0]
    return {
        "errors": len(errors),
        "opportunities": len(pos),
        "est_net_usd": round(sum(r["profit"] for r in pos), 6),
        "positive": len(pos),
        "earners": earners,
        "scanned": scanned,
        "errors_detail": errors[:8],
        "chunk": chunk_book,
        "note": "L2（arbitrum・optimism・base・polygon）の Aave v3 LiquidationCall を research レーンで読み、繰り返す liquidator を earners に。利益＝liquidator を出入りした全 ERC20 の純増（coins.llama.fi 価格）−実測ガス。価格の取れないトークンは数えない＝下限。20,000 ドル超/1tx は会計ノイズとして除外。count_24h/est_profit_usd_24h は state.hist の 24h 実測（初回は 24h 未満＝下限）。同じブロックに別の清算者がいたら speed_race=yes、いなければ unknown。割り込み（サンドイッチ・フロントラン）はしない。state 以外に書き込まない。",
    }
