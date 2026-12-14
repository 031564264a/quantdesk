"""ds_scout_earners_extra_chains（scout）：まだ調べていないチェーンで「同じ送信者が繰り返し利益を出す」取引を探す。

見るもの：Uniswap V2 互換 Swap（topic0 0xd78ad95f…）と V3 互換 Swap（0xc42079f9…）の公開ログと、その取引の receipt。
稼ぎ手：取引の送信者（tx.from）。Swap の sender（ルーター）は稼ぎ手にしない。
利益：送信者宛の ERC20 Transfer 増分 − 送信者からの Transfer 減分（llama の実価格・小数桁）− 実測ガス
      （gasUsed × effectiveGasPrice × ネイティブ実価格）。価格・小数桁・ガスが欠けた取引は純益にしない（評価不能に数える）。
      入る資産と出る資産の両方がある取引だけを数える（片側だけの入金を利益にしない）。
scout は自分で取引しないので est_net_usd は 0 とし、観測した他人の純益は earners にだけ出す。自己完結。
"""
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545"
LANE = "research"
CALLER = "ds_scout_earners_extra_chains"

CHAINS = ["soneium", "ink", "mode", "blast", "worldchain"]
# OP スタックの WETH プレデプロイ（soneium/ink/mode/worldchain）と blast の WETH。ガス代の実価格に使う。
WNATIVE = {
    "soneium": "0x4200000000000000000000000000000000000006",
    "ink": "0x4200000000000000000000000000000000000006",
    "mode": "0x4200000000000000000000000000000000000006",
    "worldchain": "0x4200000000000000000000000000000000000006",
    "blast": "0x4300000000000000000000000000000000000004",
}
# defillama coins のチェーン名が中継の名前と違う場合の言い換え（無ければ中継の名前をそのまま使う）
ALT_SLUG = {"worldchain": ["world"]}
BLOCK_SEC = {"soneium": 2, "ink": 1, "mode": 2, "blast": 2, "worldchain": 2}
WINDOW_SEC = 600
MAX_TXS = 10
MAX_LOGS = 300
FACTOR_CAP = 60.0
TOPIC_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
TOPIC_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


def _rpc(chain, method, params):
    r = requests.post(f"{RELAY}/{LANE}/{chain}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=15)
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        e = j["error"]
        raise RuntimeError(str(e.get("message", e))[:120])
    return j.get("result")


def _prices(chain, tokens):
    """llama の実価格（price・decimals・confidence）。取れないトークンは入らない。"""
    out = {}
    toks = sorted({t.lower() for t in tokens if t})
    slugs = [chain] + [s for s in ALT_SLUG.get(chain, []) if s != chain]
    for slug in slugs:
        for i in range(0, len(toks), 30):
            part = toks[i:i + 30]
            try:
                r = requests.get("https://coins.llama.fi/prices/current/" +
                                 ",".join(f"{slug}:{t}" for t in part), timeout=12)
                j = r.json()
            except Exception:  # noqa: BLE001
                continue
            for k, v in (j.get("coins") or {}).items():
                try:
                    out[k.split(":", 1)[1].lower()] = v
                except Exception:  # noqa: BLE001
                    continue
    return out


def _excl(st, key):
    ex = st.setdefault("excluded", {})
    ex[key] = ex.get(key, 0) + 1


def step(state):
    t0 = time.time()
    per_chain, earners = {}, []
    priced_total, positive_total = 0, 0
    errors_total = 0
    for chain in CHAINS:
        st = {"logs": 0, "txs": 0, "priced_txs": 0, "positive_txs": 0, "net_sum_usd": 0.0,
              "excluded": {}, "errors": 0}
        per_chain[chain] = st
        if time.time() - t0 > 40:
            st["skipped"] = "time"
            continue
        try:
            head = int(_rpc(chain, "eth_blockNumber", []), 16)
            span = max(20, min(150, int(WINDOW_SEC / BLOCK_SEC.get(chain, 2))))
            frm = head - span
            st["range"] = [frm, head]
            logs = _rpc(chain, "eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(head),
                                                "topics": [[TOPIC_V2, TOPIC_V3]]}])
        except Exception as e:  # noqa: BLE001
            st["errors"] += 1
            errors_total += 1
            st["logs_error"] = str(e)[:120]
            continue
        if not isinstance(logs, list):
            logs = []
        st["logs"] = len(logs)
        seen, hashes = set(), []
        for lg in logs[:MAX_LOGS]:
            h = (lg.get("transactionHash") or "").lower()
            if h and h not in seen:
                seen.add(h)
                hashes.append(h)
            if len(hashes) >= MAX_TXS:
                break
        items = []
        for h in hashes:
            if time.time() - t0 > 50:
                break
            try:
                tx = _rpc(chain, "eth_getTransactionByHash", [h])
                rc = _rpc(chain, "eth_getTransactionReceipt", [h])
            except Exception:  # noqa: BLE001
                st["errors"] += 1
                errors_total += 1
                continue
            if not tx or not rc:
                _excl(st, "no_tx")
                continue
            snd = (tx.get("from") or "").lower()
            if not snd:
                _excl(st, "no_sender")
                continue
            if str(rc.get("status")) not in ("0x1", "1"):
                _excl(st, "reverted")
                continue
            toks = {}
            for lg in rc.get("logs") or []:
                tp = lg.get("topics") or []
                if len(tp) != 3 or (tp[0] or "").lower() != TRANSFER:
                    continue
                try:
                    val = int(lg.get("data") or "0x0", 16)
                except Exception:  # noqa: BLE001
                    continue
                if val <= 0:
                    continue
                src = "0x" + tp[1][-40:].lower()
                dst = "0x" + tp[2][-40:].lower()
                tok = (lg.get("address") or "").lower()
                d = toks.setdefault(tok, [0, 0])
                if dst == snd:
                    d[0] += val
                if src == snd:
                    d[1] += val
            st["txs"] += 1
            if not toks:
                _excl(st, "no_transfer")
                continue
            if not any(v[0] > 0 for v in toks.values()) or not any(v[1] > 0 for v in toks.values()):
                _excl(st, "one_sided")
                continue
            items.append({"hash": h, "sender": snd, "to": (tx.get("to") or "").lower(),
                          "rc": rc, "toks": toks})
        if not items:
            continue
        tokens = set()
        for it in items:
            tokens |= set(it["toks"].keys())
        tokens.add(WNATIVE.get(chain, ""))
        px = _prices(chain, tokens)
        nat = px.get(WNATIVE.get(chain, "").lower()) or {}
        try:
            nat_px = float(nat["price"])
            if nat_px <= 0:
                nat_px = None
        except Exception:  # noqa: BLE001
            nat_px = None
        by_sender = {}
        for it in items:
            net = 0.0
            ok = True
            for tok, (vi, vo) in it["toks"].items():
                p = px.get(tok)
                try:
                    dec = int(p["decimals"])
                    pr = float(p["price"])
                    conf = float(p.get("confidence", 0))
                except Exception:  # noqa: BLE001
                    ok = False
                    break
                if dec < 0 or pr <= 0 or conf < 0.9:
                    ok = False
                    break
                net += (vi - vo) / (10 ** dec) * pr
            if not ok:
                _excl(st, "no_price")
                continue
            try:
                gas_used = int(it["rc"]["gasUsed"], 16)
                eff = it["rc"].get("effectiveGasPrice")
                if eff is None or nat_px is None:
                    raise ValueError("gas")
                gas_usd = gas_used * int(eff, 16) / 1e18 * nat_px
            except Exception:  # noqa: BLE001
                _excl(st, "no_gas")
                continue
            net -= gas_usd
            st["priced_txs"] += 1
            st["net_sum_usd"] = round(st["net_sum_usd"] + net, 6)
            if net > 0:
                st["positive_txs"] += 1
                positive_total += 1
            a = by_sender.setdefault(it["sender"], {"count": 0, "net": 0.0, "gas": 0.0,
                                                    "contract": it["to"], "evidence": []})
            a["count"] += 1
            a["net"] += net
            a["gas"] += gas_usd
            if len(a["evidence"]) < 4:
                a["evidence"].append(it["hash"])
        priced_total += st["priced_txs"]
        factor = min(FACTOR_CAP, 86400.0 / WINDOW_SEC)
        for addr, a in by_sender.items():
            if a["count"] >= 2 and a["net"] > 0.05:
                earners.append({
                    "chain": chain,
                    "address": addr,
                    "contract": a["contract"],
                    "method": "repeat profitable sender (V2/V3 Swap ログ、稼ぎ手＝tx.from)",
                    "count_24h": int(round(a["count"] * factor)),
                    "est_profit_usd_24h": round(a["net"] * factor, 6),
                    "gas_usd_avg": round(a["gas"] / a["count"], 6),
                    "speed_race": "unknown",
                    "evidence_tx": a["evidence"],
                })
    earners.sort(key=lambda e: -e["est_profit_usd_24h"])
    hist = state.setdefault("hist", [])
    if not isinstance(hist, list):
        hist = []
        state["hist"] = hist
    hist.append({"at": int(time.time()),
                 "chains_ok": sum(1 for c in per_chain.values() if c.get("logs")),
                 "earners": len(earners), "priced_txs": priced_total,
                 "errors": errors_total})
    del hist[:-48]
    return {
        "opportunities": priced_total,
        "est_net_usd": 0.0,
        "positive": positive_total,
        "errors": errors_total,
        "chains_scanned": len(per_chain),
        "earners": earners[:10],
        "per_chain": per_chain,
        "rule": ("稼ぎ手＝取引の送信者（tx.from）。Swap の sender（ルーター）は使わない。"
                 "利益＝送信者宛 ERC20 Transfer 増分−送信者からの減分（llama 実価格・小数桁、confidence<0.9 は不可）"
                 "−実測ガス（gasUsed×effectiveGasPrice×ネイティブ実価格）。片側だけの入金・価格/小数桁/ガスの欠損は除外。"
                 "count_24h と est_profit_usd_24h は観測窓（約10分）の実測×factor（上限60倍）の下限見積もり。"
                 "scout は自分で取引しないので est_net_usd は 0。"),
        "sec": round(time.time() - t0, 2),
    }
