"""互換性の確認（要件 6）と報告（成果物）。data/coverage/ の実測の結果だけから作る。数字を足したり推測で埋めたりしない。

互換性は、このリポジトリのファイルを読んで決める（basis=code。import はしない）:
  型の状態          … agents/templates/code/registry.json（ready / pending）
  中継のチェーン    … wiki ブランチの status/public_rpcs.json（git show。無ければ config/agentdesk.yaml の chains）
  本番の上限の表    … live/limits.yaml の max_gas_gwei にあるチェーン（読むだけ。書き換えない）
  もう見ている市場  … bots/・live/ のファイルに市場の契約アドレスが書いてあるか（本番＝live/ と bots/*/live、paper＝それ以外）
  取引所のアダプタ  … quantdesk/adapters/ccxt_adapter.py（ccxt。ファイルに「実取引所での動作は未検証」とある）
出力：REPORT.md・report.json・chains.csv・protocols.csv・markets.csv（data/coverage/）
"""
import csv
import json
import re
import statistics
import subprocess
import time
from pathlib import Path

from common import ROOT, OUT, load, save, now, VERIFIED, UNEXPLORED, INFEASIBLE, UNSUPPORTED

RELAY_ALIAS = {"ethereum": 1, "arbitrum": 42161, "base": 8453, "optimism": 10, "polygon": 137, "avalanche": 43114, "bsc": 56, "gnosis": 100,
               "scroll": 534352, "ink": 57073, "mantle": 5000, "hyperevm": 999}
INV_ALIAS = {v: k for k, v in RELAY_ALIAS.items()}
DEPLOY_GAS = 2_000_000     # 清算の契約 1 本のデプロイの概算（置いた数。ガス価格とネイティブの値段は実測）


def repo_facts(wanted):
    f = {}
    try:
        reg = json.loads((ROOT / "agents/templates/code/registry.json").read_text(encoding="utf-8"))
        f["templates"] = {k: v.get("status") for k, v in reg.items() if isinstance(v, dict)}
    except Exception:  # noqa: BLE001
        f["templates"] = {}
    relay = {}
    try:
        raw = subprocess.check_output(["git", "-C", str(ROOT), "show", "origin/wiki:status/public_rpcs.json"], stderr=subprocess.DEVNULL)
        for c in json.loads(raw):
            relay[int(c["chain_id"])] = c["name"]
        f["relay_source"] = "origin/wiki:status/public_rpcs.json"
    except Exception:  # noqa: BLE001
        f["relay_source"] = "config/agentdesk.yaml（wiki が読めなかった）"
    try:
        y = (ROOT / "config/agentdesk.yaml").read_text(encoding="utf-8")
        for m in re.finditer(r"chains:\s*\[([^\]]+)\]", y):
            for n in m.group(1).split(","):
                n = n.strip()
                if n in RELAY_ALIAS:
                    relay.setdefault(RELAY_ALIAS[n], n)
    except Exception:  # noqa: BLE001
        pass
    f["relay"] = relay
    lim = {}
    try:
        t = (ROOT / "live/limits.yaml").read_text(encoding="utf-8")
        m = re.search(r"max_gas_gwei:\s*\{([^}]*)\}", t)
        for kv in (m.group(1).split(",") if m else []):
            k, _, v = kv.partition(":")
            if k.strip() in RELAY_ALIAS and float(v) > 0:
                lim[RELAY_ALIAS[k.strip()]] = k.strip()
    except Exception:  # noqa: BLE001
        pass
    f["limits"] = lim
    # アドレス → [(本番か, 近くの文)]。同じアドレスが複数のチェーンにある（Aave の Pool・Morpho）ので、近くにチェーン名があるかで照合する
    ctx = {}
    pat = re.compile(r"0x[0-9a-fA-F]{40}\b")
    for base in ("bots", "live"):
        for p in (ROOT / base).rglob("*"):
            if not p.is_file() or p.suffix not in (".py", ".json", ".yaml", ".yml", ".sol", ".md") or p.stat().st_size > 2_000_000:
                continue
            if "__pycache__" in p.parts or (p.parent / "DISABLED").exists():
                continue
            try:
                s = p.read_text(encoding="utf-8", errors="ignore")
            except Exception:  # noqa: BLE001
                continue
            rel = p.relative_to(ROOT / base)
            is_live = base == "live" or "live" in rel.parts
            for m in pat.finditer(s):
                a = m.group(0).lower()
                if a in wanted:
                    ctx.setdefault(a, []).append((is_live, (str(rel) + " " + s[max(0, m.start() - 500):m.end() + 300]).lower()))
    f["ctx"] = ctx
    f["bot_dirs"] = sum(1 for p in (ROOT / "bots").iterdir() if p.is_dir())
    f["ccxt_adapter"] = (ROOT / "quantdesk/adapters/ccxt_adapter.py").exists()
    f["nonevm_code"] = sorted({k for k in ("solana", "cosmos", "sui", "aptos", "starknet", "tron")
                               if subprocess.run(["git", "-C", str(ROOT), "grep", "-qil", k, "--", "live", "runner", "quantdesk"],
                                                 capture_output=True).returncode == 0})
    return f


def cid(key):
    return int(key.split(":")[1]) if key.startswith("eip155:") else None


def fmt(x, d=0):
    if x is None:
        return "—"
    if isinstance(x, (int, float)):
        return f"{x:,.{d}f}"
    return str(x)


def main():
    chains = load("chains.json", {})
    conn = load("conn.json", {})
    protos = load("protocols.json", {})
    listed = load("markets_listed.json", [])
    venues = load("venues.json", [])
    vconn = load("conn_venues.json", {})
    liq = load("liq_scan.json", {})
    arb = load("arb_scan.json", {})
    cex = load("cex_scan.json", {})
    disc = load("discover_summary.json", {})
    lm = [m for r in liq.values() for m in r.get("markets", [])]
    F = repo_facts({m["contract"].lower() for m in lm})
    main_ = {k: c for k, c in chains.items() if not c["testnet"]}
    R = {"generated_at": now()}

    # ---------- チェーン ----------
    def cstate(k):
        return (conn.get(k) or {}).get("state", "not_tested")
    st = {}
    for k, c in main_.items():
        st.setdefault(c["kind"] if c["kind"] in ("evm", "cosmos", "unknown") else "other_nonevm", {}).setdefault(cstate(k), 0)
        st[c["kind"] if c["kind"] in ("evm", "cosmos", "unknown") else "other_nonevm"][cstate(k)] += 1
    evm_ok = [k for k, c in main_.items() if c["kind"] == "evm" and cstate(k) == "rpc_ok"]
    caps = [conn[k].get("cap", {}) for k in evm_ok]
    R["chains"] = {
        "total": len(chains), "mainnet": len(main_), "testnet_excluded": len(chains) - len(main_),
        "rows_before_dedup": disc.get("chain_rows_before_dedup"), "by_kind": disc.get("chains_by_kind"),
        "on_defillama": disc.get("chains_on_defillama"), "not_on_defillama": disc.get("chains_not_on_defillama"),
        "conn_state": st, "evm_rpc_ok": len(evm_ok),
        "evm_ws_ok": sum(1 for k in evm_ok if conn[k].get("ws_ok")),
        "evm_getlogs_no_address": sum(1 for c in caps if c.get("getlogs_no_address_span")),
        "evm_simulateV1": sum(1 for c in caps if c.get("eth_simulateV1")),
        "evm_debug_traceCall": sum(1 for c in caps if c.get("debug_traceCall")),
        "evm_pending_block": sum(1 for c in caps if c.get("pending_block")),
        "evm_multicall3": sum(1 for c in caps if c.get("multicall3")),
        "cosmos_grpc_tls_h2": sum(1 for k, v in conn.items() if v.get("kind") == "cosmos" and any(g.get("tls_h2") for g in v.get("grpc", []))),
        "cosmos_grpc_tcp_only": sum(1 for k, v in conn.items() if v.get("kind") == "cosmos" and any(g.get("tcp") for g in v.get("grpc", []))
                                    and not any(g.get("tls_h2") for g in v.get("grpc", []))),
        "relay_chains": len(F["relay"]), "relay_source": F["relay_source"], "limits_chains": len(F["limits"]),
        "evm_ok_in_relay": sum(1 for k in evm_ok if cid(k) in F["relay"]),
        "evm_ok_not_in_relay": sum(1 for k in evm_ok if cid(k) not in F["relay"]),
        "retried": sum(1 for v in conn.values() if v.get("retried")),
    }
    with open(OUT / "chains.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["key", "name", "kind", "sources", "on_defillama", "tvl_usd(registry)", "conn_state", "http_ok", "ws_ok", "grpc", "best_ms",
                    "block_sec", "getlogs_no_address_span", "eth_simulateV1", "debug_traceCall", "pending_block", "in_relay", "in_limits",
                    "liq_scan", "liq_markets_verified", "arb_scan", "arb_pairs_verified", "checked_at"])
        for k, c in sorted(main_.items(), key=lambda kv: -(kv[1].get("tvl_usd") or 0)):
            v = conn.get(k) or {}
            cp = v.get("cap", {})
            lq, ab = liq.get(k) or {}, arb.get(k) or {}
            g = v.get("grpc") or []
            w.writerow([k, c["name"], c["kind"], "|".join(c["sources"]), any(s.startswith("defillama") for s in c["sources"]),
                        round(c["tvl_usd"]) if c.get("tvl_usd") else "", v.get("state", "not_tested"), len(v.get("http_ok", [])),
                        len(v.get("ws_ok", []) or []), ("tls_h2" if any(x.get("tls_h2") for x in g) else "tcp" if any(x.get("tcp") for x in g) else ""),
                        min((h["ms"] for h in v.get("http_ok", [])), default=""), cp.get("block_sec", ""), cp.get("getlogs_no_address_span", ""),
                        cp.get("eth_simulateV1", ""), cp.get("debug_traceCall", ""), cp.get("pending_block", ""),
                        cid(k) in F["relay"] if cid(k) else "", cid(k) in F["limits"] if cid(k) else "",
                        lq.get("state", "not_scanned"), sum(1 for m in lq.get("markets", []) if m["verdict"]["status"] == VERIFIED),
                        ab.get("state", "not_scanned"), sum(1 for p in ab.get("pairs", []) if p["verdict"]["status"] == VERIFIED), v.get("checked_at", "")])

    # ---------- プロトコル ----------
    cats = {}
    for p in protos.values():
        cats[p.get("category") or "?"] = cats.get(p.get("category") or "?", 0) + 1
    R["protocols"] = {"total": len(protos), "not_on_defillama_by_name": sum(1 for p in protos.values() if p.get("not_on_defillama")),
                      "illegal_excluded": sum(1 for p in protos.values() if p.get("illegal")),
                      "liquidation_category": sum(1 for p in protos.values() if p.get("has_liquidation_category") and not p.get("illegal")),
                      "arb_category": sum(1 for p in protos.values() if p.get("has_arb_category") and not p.get("illegal")),
                      "top_categories": sorted(cats.items(), key=lambda kv: -kv[1])[:15],
                      "geckoterminal_networks_done": (disc.get("geckoterminal_dexes") or {})}
    with open(OUT / "protocols.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["slug", "name", "category", "sources", "tvl_usd(registry)", "dex_volume_24h_usd(registry)", "chains", "liquidation_category",
                    "arb_category", "excluded_legal", "status"])
        for s, p in sorted(protos.items(), key=lambda kv: -(kv[1].get("tvl_usd") or 0)):
            w.writerow([s, p["name"], p.get("category"), "|".join(p["sources"]), round(p["tvl_usd"]) if p.get("tvl_usd") else "",
                        round(p["dex_volume_24h_usd"]) if p.get("dex_volume_24h_usd") else "", "|".join(p["chains"][:40]),
                        p.get("has_liquidation_category"), p.get("has_arb_category"), p.get("illegal"),
                        "excluded（CLAUDE.md 3）" if p.get("illegal") else "unexplored（一覧に載っているだけ。市場ごとの判定は markets.csv）"])

    # ---------- 清算の市場 ----------
    for m in lm:
        a = m["contract"].lower()
        c = cid(m["chain"])
        names = {F["relay"].get(c), INV_ALIAS.get(c)} | {x for x in (chains.get(m["chain"]) or {}).get("aliases", []) if len(x) >= 5}
        names = {n for n in names if n}
        hit = [lv for lv, t in F["ctx"].get(a, []) if any(n in t for n in names) or re.search(rf"\b{c}\b", t)]
        m["qd"] = "live" if any(hit) else "paper" if hit else "none"
        tpl = m.get("template")
        ts = F["templates"].get(tpl) if tpl else None
        need = []
        if m["verdict"]["status"] == VERIFIED and m["qd"] == "none":
            if ts != "ready":
                need.append(f"型 {tpl} が {ts or '無い'}（実装が要る）")
            if c not in F["relay"]:
                need.append("中継に接続先を足す")
            if c not in F["limits"]:
                need.append("本番は limits.yaml にチェーンが無い（オーナーの判断）")
        cp = (conn.get(m["chain"]) or {}).get("cap", {})
        if not (cp.get("eth_simulateV1") or cp.get("debug_traceCall")):
            need.append("公開の接続先で閉じ込めの守りの試算（eth_simulateV1・debug_traceCall）が通らない")
        m["needs"] = need
        m["template_status"] = ts
        gp = (cp.get("gas_price_wei") or 0)
        nat = None
        if m.get("gas"):
            g = [x for x in m["gas"] if x.get("fee_usd") and x.get("fee_native")]
            nat = g[0]["fee_usd"] / g[0]["fee_native"] if g else None
        m["deploy_usd_est"] = round(gp * DEPLOY_GAS / 1e18 * nat, 3) if nat and gp else None
    ver = [m for m in lm if m["verdict"]["status"] == VERIFIED]
    scanned = [r for r in liq.values() if r.get("state") == "scanned"]
    hrs = [r["window_hours"] for r in scanned if r.get("window_hours")]
    tot24 = sum(m.get("gross_usd_24h") or 0 for m in ver)
    cov = [m for m in ver if m["qd"] != "none"]
    R["liquidation"] = {
        "chains_scanned": len(scanned), "chains_cannot_scan": sum(1 for r in liq.values() if r.get("state") == "cannot_scan"),
        "chains_scan_error": sum(1 for r in liq.values() if r.get("state") == "scan_error"),
        "chains_with_events": sum(1 for r in scanned if r.get("events")),
        "window_hours_median": round(statistics.median(hrs), 2) if hrs else None,
        "chains_window_24h": sum(1 for h in hrs if h >= 23.5),
        "markets_found": len(lm), "verified": len(ver),
        "unexplored": sum(1 for m in lm if m["verdict"]["status"] == UNEXPLORED),
        "infeasible": sum(1 for m in lm if m["verdict"]["status"] == INFEASIBLE),
        "by_family": {f: sum(1 for m in lm if m["family"] == f) for f in sorted({m["family"] for m in lm})},
        "verified_by_family": {f: sum(1 for m in ver if m["family"] == f) for f in sorted({m["family"] for m in ver})},
        "emitters_not_read": sum(r.get("other_emitters") or 0 for r in scanned),
        "gross_usd_24h_verified": round(tot24, 2),
        "qd_live": sum(1 for m in ver if m["qd"] == "live"), "qd_paper": sum(1 for m in ver if m["qd"] == "paper"),
        "qd_none": sum(1 for m in ver if m["qd"] == "none"),
        "coverage_count": round(len(cov) / len(ver), 3) if ver else None,
        "coverage_gross": round(sum(m.get("gross_usd_24h") or 0 for m in cov) / tot24, 3) if tot24 else None,
        "listed_lending_markets_registry": sum(1 for x in listed if x["type"] == "lending"),
    }

    # ---------- 裁定 ----------
    ap = [p for r in arb.values() for p in r.get("pairs", [])]
    aver = [p for p in ap if p["verdict"]["status"] == VERIFIED]
    ascan = [r for r in arb.values() if r.get("state") == "scanned"]
    shadow = []
    try:
        for line in open(OUT / "shadow_arb.jsonl", encoding="utf-8"):
            shadow.append(json.loads(line))
    except Exception:  # noqa: BLE001
        pass
    sh_ok = [s for s in shadow if s.get("net_usd") is not None]
    by_chain = {}
    for s in sh_ok:
        d = by_chain.setdefault(s["chain"], {"n": 0, "pos": 0, "sum_pos": 0.0, "best": None})
        d["n"] += 1
        if s["net_usd"] > 0:
            d["pos"] += 1
            d["sum_pos"] += s["net_usd"]
        d["best"] = s["net_usd"] if d["best"] is None else max(d["best"], s["net_usd"])
    unsup = {}
    for r in ascan:
        for k, v in (r.get("unsupported_types") or {}).items():
            unsup[k] = unsup.get(k, 0) + v
    arb_units = sorted({m.group(1) for p in (ROOT / "bots").glob("arb_*") if not (p / "DISABLED").exists()
                        for m in [re.match(r"arb_paper_(\w+)", p.name)] if m})
    R["arbitrage"] = {
        "chains_scanned": len(ascan), "chains_with_swaps": sum(1 for r in ascan if r.get("swap_events")),
        "chains_with_pools_read": sum(1 for r in ascan if r.get("pools")), "pools_read": sum(r.get("pools") or 0 for r in ascan),
        "pools_fee_unknown": sum(r.get("pools_fee_unknown") or 0 for r in ascan),
        "factories": len({(r["key"], f) for r in ascan for f in r.get("factories", [])}),
        "pairs_multi_pool": len(ap), "verified": len(aver), "unexplored": len(ap) - len(aver),
        "pairs_single_pool": sum(r.get("pairs_single_pool") or 0 for r in ascan),
        "unsupported_pool_emitters": unsup, "chains_with_verified": len({p["chain"] for p in aver}),
        "shadow_obs": len(shadow), "shadow_priced": len(sh_ok), "shadow_positive_after_gas": sum(1 for s in sh_ok if s["net_usd"] > 0),
        "shadow_sum_positive_usd": round(sum(s["net_usd"] for s in sh_ok if s["net_usd"] > 0), 4),
        "shadow_rounds_max": max((r.get("rounds") or 0 for r in ascan), default=0),
        "qd_arb_units_active": arb_units,
    }
    both_chain = sorted({m["chain"] for m in ver} & {p["chain"] for p in aver})
    R["both"] = {"chains_with_both": len(both_chain), "chains": both_chain,
                 "liq_markets_on_chains_with_verified_arb": sum(1 for m in ver if m["chain"] in both_chain),
                 "definition": "同じチェーンに、確かめた清算の市場と確かめた裁定の組の両方がある（清算の担保を同じチェーンの池で売れる土台がある）"}

    # ---------- 取引所 ----------
    vok = [v for v in vconn.values() if v.get("ok")]
    R["venues"] = {"total": len(venues), "with_ccxt": sum(1 for v in venues if v.get("ccxt_id")), "conn_ok": len(vok),
                   "conn_fail": len(vconn) - len(vok), "book_ok": sum(1 for v in vok if v.get("book_ok")),
                   "with_swap": sum(1 for v in vok if v.get("swap")), "markets_total": sum(v.get("markets") or 0 for v in vok),
                   "has_fetchLiquidations": sum(1 for v in vok if (v.get("has") or {}).get("fetchLiquidations")),
                   "cex_shadow": cex.get("rows", []), "cex_shadow_positive": sum(1 for r in cex.get("rows", []) if r["net_bps"] > 0),
                   "ccxt_adapter_in_repo": F["ccxt_adapter"]}

    # ---------- 市場の一覧（全部） ----------
    with open(OUT / "markets.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "type", "chain", "protocol_or_family", "name", "status", "reason", "basis", "tvl_or_supply_usd", "borrow_usd",
                    "events_in_window", "window_hours", "liquidators", "bonus_bps", "gross_usd_24h", "gas_usd_median", "quantdesk", "needs",
                    "checked_at"])
        for m in sorted(lm, key=lambda m: -(m.get("gross_usd_24h") or 0)):
            w.writerow([m["id"], "liquidation", m["chain_name"], m["family"], m["contract"], m["verdict"]["status"], m["verdict"]["reason"],
                        "|".join(sorted({e["basis"] for e in m["verdict"]["evidence"]})), m.get("supply_usd"), m.get("borrow_usd"), m["events"],
                        m.get("window_hours"), m["liquidators"], m.get("bonus_bps"), m.get("gross_usd_24h"), m.get("gas_usd_median"), m["qd"],
                        " / ".join(m["needs"]), m["verdict"]["checked_at"]])
        for p in sorted(ap, key=lambda p: -(p.get("liq_usd_min") or 0)):
            b = p.get("best") or {}
            w.writerow([p["id"], "arbitrage_pair", p["chain_name"], "|".join(sorted({q.get("dex_type") or "?" for q in p["pools"]})),
                        "/".join(str(s) for s in p["symbols"]), p["verdict"]["status"], p["verdict"]["reason"],
                        "|".join(sorted({e["basis"] for e in p["verdict"]["evidence"]})), p.get("liq_usd_min"), "", len(p["pools"]), "", "",
                        f"gap {b.get('gap_bps')} / fees {b.get('fees_bps')}", b.get("net_usd"), b.get("gas_usd"), "", "", p["verdict"]["checked_at"]])
        for v in venues:
            c = vconn.get(v["key"]) or {}
            stt = UNSUPPORTED if c.get("ok") else UNEXPLORED
            why = ("公開の API につながり板が読めた。取引所をまたぐ戦略と在庫の管理が無い" if c.get("ok") else
                   ("ccxt に無い（専用の API の実装が要る）" if not v.get("ccxt_id") else "接続テストが失敗：" + str(c.get("error"))[:60]))
            w.writerow([v["key"], "cex_venue", "", v.get("kind"), v["name"], stt, why, "conn_test|code" if c.get("ok") else "registry", "", "",
                        c.get("markets", ""), "", "", "", "", "", "none", "", c.get("checked_at", "")])
        for x in listed:
            w.writerow([x["id"], "listed_" + x["type"], (chains.get(x["chain"]) or {}).get("name", x["chain"]), x["protocol"], x["symbol"],
                        UNEXPLORED, "一覧（DefiLlama yields）に載っているだけ。オンチェーンの確認はイベントの走査で見つかった市場だけ", "registry",
                        round(x["supply_usd"] or x["tvl_usd"] or 0), round(x["borrow_usd"]) if x.get("borrow_usd") else "", "", "", "", "", "", "",
                        "", "", disc.get("updated", "")])
    R["markets"] = {"liquidation_found_onchain": len(lm), "arb_pairs_found_onchain": len(ap), "cex_venues": len(venues),
                    "listed_registry": len(listed), "total_rows": len(lm) + len(ap) + len(venues) + len(listed)}

    # ---------- 非 EVM ----------
    ne = []
    liq_tvl = {}
    for p in protos.values():
        if p.get("has_liquidation_category") and not p.get("illegal"):
            for ck, t in (p.get("chain_tvl") or {}).items():
                liq_tvl[ck] = liq_tvl.get(ck, 0) + t
    for k, c in main_.items():
        if c["kind"] in ("evm", "unknown"):
            continue
        v = conn.get(k) or {}
        ne.append({"key": k, "name": c["name"], "kind": c["kind"], "state": v.get("state"), "ws": bool(v.get("ws_ok")),
                   "grpc": "tls_h2" if any(g.get("tls_h2") for g in v.get("grpc", [])) else ("tcp" if any(g.get("tcp") for g in v.get("grpc", [])) else ""),
                   "lending_tvl_registry": round(liq_tvl.get(k, 0))})
    ne.sort(key=lambda x: -x["lending_tvl_registry"])
    R["nonevm"] = {"total": len(ne), "rpc_ok": sum(1 for x in ne if x["state"] == "rpc_ok"), "top": ne[:25], "adapter_code_in_repo": F["nonevm_code"]}

    # ---------- ロードマップ ----------
    road = []
    for m in ver:
        if m["qd"] != "none":
            continue
        g24 = m.get("gross_usd_24h") or 0
        effort = 0 if not [n for n in m["needs"] if "型" in n or "中継" in n] else (1 if not any("中継" in n for n in m["needs"]) else 2)
        score = g24 / max(1, m["liquidators"])
        road.append({"market": m["id"], "chain": m["chain_name"], "family": m["family"], "gross_usd_24h": g24, "liquidators": m["liquidators"],
                     "events": m["events"], "window_hours": m.get("window_hours"), "gas_usd_median": m.get("gas_usd_median"),
                     "needs": m["needs"], "tier": effort, "score": round(score, 3)})
    road.sort(key=lambda r: (-r["score"], r["tier"]))
    R["roadmap"] = road[:40]
    save("report.json", {**R, "liq_markets": [{k: v for k, v in m.items() if k != "gas"} for m in lm]})

    # ---------- REPORT.md ----------
    C, L, A, V = R["chains"], R["liquidation"], R["arbitrage"], R["venues"]
    o = []
    o.append(f"# 世界の市場の網羅調査（{time.strftime('%Y-%m-%d %H:%M', time.gmtime())} UTC）\n")
    o.append("数字はすべて、このエンジンが実際に取った一覧・接続テスト・チェーンの読み取り・試算の結果です。一覧に載っているだけのものは「未調査」のままにしています。\n")
    o.append("## 1. まとめ\n")
    o.append("| 項目 | 数 | 根拠 |\n|---|---|---|")
    o.append(f"| 見つけたチェーン（本番網。重複を除いた後） | {C['mainnet']:,}（除く前の行 {fmt(C['rows_before_dedup'])}、テスト網 {C['testnet_excluded']:,} は別） | 一覧 8 種 |")
    o.append(f"| うち DefiLlama に無いチェーン | {fmt(C['not_on_defillama'])} | 一覧の突き合わせ |")
    o.append(f"| RPC がつながった EVM のチェーン | {C['evm_rpc_ok']:,} | 接続テスト |")
    o.append(f"| 見つけたプロトコル | {R['protocols']['total']:,}（法的に触らない分類 {R['protocols']['illegal_excluded']} は除外の印） | 一覧 3 種 |")
    o.append(f"| 見つけた市場（行の合計） | {R['markets']['total_rows']:,} | 一覧 {R['markets']['listed_registry']:,}＋チェーンの走査 {len(lm) + len(ap):,}＋取引所 {len(venues)} |")
    o.append(f"| **清算可能な市場（確かめた）** | **{L['verified']}**（見つけた {L['markets_found']}、未調査 {L['unexplored']}、実行不可能 {L['infeasible']}） | チェーンのイベント＋契約の読み取り＋権限の試算 |")
    o.append(f"| **裁定の経路がある組（確かめた）** | **{A['verified']}**（池が 2 つ以上の組 {A['pairs_multi_pool']}） | スワップのイベント＋池の読み取り＋往復の試算 |")
    o.append(f"| **両方ある** | チェーン {R['both']['chains_with_both']}、その上の清算の市場 {R['both']['liq_markets_on_chains_with_verified_arb']} | 上の 2 つの重なり |")
    o.append(f"| QuantDesk のカバー率（確かめた清算の市場） | 件数 {fmt((L['coverage_count'] or 0) * 100, 1)}%、24 時間の粗利 {fmt((L['coverage_gross'] or 0) * 100, 1)}%（本番 {L['qd_live']}・paper {L['qd_paper']}・無し {L['qd_none']}） | bots/・live/ に、契約アドレスと近くにチェーン名があるか |")
    o.append(f"| QuantDesk のカバー率（チェーン） | 中継 {C['evm_ok_in_relay']}/{C['evm_rpc_ok']}＝{fmt(C['evm_ok_in_relay'] / max(1, C['evm_rpc_ok']) * 100, 1)}%、本番の上限の表 {C['limits_chains']}/{C['evm_rpc_ok']} | {C['relay_source']}・live/limits.yaml |")
    o.append("")
    o.append("## 2. チェーンと接続（RPC・高速フィード）\n")
    o.append("| 種類 | " + " | ".join(["rpc_ok", "stale", "unreachable", "no_public_endpoint", "その他"]) + " |\n|---|---|---|---|---|---|")
    for kd, d in C["conn_state"].items():
        oth = sum(v for s, v in d.items() if s not in ("rpc_ok", "stale", "unreachable", "no_public_endpoint"))
        o.append(f"| {kd} | {d.get('rpc_ok', 0)} | {d.get('stale', 0)} | {d.get('unreachable', 0)} | {d.get('no_public_endpoint', 0)} | {oth} |")
    o.append("")
    o.append("言葉：stale＝つながるが最新ブロックが 1 時間より古い（止まっている）。unreachable＝一覧にある公開の接続先が全部だめ（2 回試した）。"
             "no_public_endpoint＝一覧に公開の接続先が無い（専用の API・自前のノードが要る。まだ調べていない＝未調査）。\n")
    o.append(f"RPC がつながった EVM {C['evm_rpc_ok']} チェーンのうち：WebSocket（newHeads）{C['evm_ws_ok']}、アドレスなしの getLogs {C['evm_getlogs_no_address']}、"
             f"eth_simulateV1 {C['evm_simulateV1']}、debug_traceCall {C['evm_debug_traceCall']}、pending ブロック {C['evm_pending_block']}、Multicall3 {C['evm_multicall3']}。")
    o.append(f"Cosmos：gRPC の入口に TLS（h2）でつながった {C['cosmos_grpc_tls_h2']}、TCP だけ {C['cosmos_grpc_tcp_only']}（gRPC のメソッドは呼んでいない）。"
             "有料の専用フィード（Solana の Yellowstone など）は契約が無いので未接続＝未調査。\n")
    o.append("### EVM でないチェーン（貸し出しの TVL は一覧の数字。大きい順）\n")
    o.append("| チェーン | 種類 | 接続 | WS | gRPC | 貸し出し系の TVL（一覧） | 清算・裁定の判定 |\n|---|---|---|---|---|---|---|")
    for x in R["nonevm"]["top"][:20]:
        o.append(f"| {x['name']} | {x['kind']} | {x['state']} | {'○' if x['ws'] else ''} | {x['grpc']} | {fmt(x['lending_tvl_registry'])} | 未調査（読む道具が無い）。QuantDesk は未対応（アダプタ無し） |")
    o.append("")
    o.append("## 3. 清算\n")
    o.append(f"走査したチェーン {L['chains_scanned']}（アドレスなしの getLogs が通らず走査できない {L['chains_cannot_scan']}、途中で失敗 {L['chains_scan_error']}）。"
             f"清算のイベントがあったチェーン {L['chains_with_events']}。読めた幅の中央値 {L['window_hours_median']} 時間（24 時間ぶん読めたチェーン {L['chains_window_24h']}）。")
    o.append(f"系統ごと（見つけた／確かめた）：" + "、".join(f"{f} {n}／{L['verified_by_family'].get(f, 0)}" for f, n in L["by_family"].items()) + "。"
             f"読み切れなかった発行元 {L['emitters_not_read']}（1 チェーン 12 市場までの上限）。\n")
    o.append("### 確かめた清算の市場（24 時間あたりの粗利の大きい順。上位 40）\n")
    o.append("| チェーン | 系統 | 契約 | 件数/幅(h) | 清算者 | 報酬(bps) | 借入($) | 粗利/24h($) | 清算者が払った手数料の中央値($・優先手数料込み) | QuantDesk | 足りないもの |\n|---|---|---|---|---|---|---|---|---|---|---|")
    for m in sorted(ver, key=lambda m: -(m.get("gross_usd_24h") or 0))[:40]:
        o.append(f"| {m['chain_name']} | {m['family']} | `{m['contract'][:10]}…` | {m['events']}/{m.get('window_hours')} | {m['liquidators']} | {m.get('bonus_bps')} | "
                 f"{fmt(m.get('borrow_usd'))} | {fmt(m.get('gross_usd_24h'), 2)}{'＊' if str(m.get('usd_check', '')).startswith('照合できず') else ''} | {fmt(m.get('gas_usd_median'), 4)} | {m['qd']} | {'；'.join(m['needs']) or '—'} |")
    o.append("")
    o.append("粗利の読み方：Aave・Morpho は「受け取った担保 − 返した借入」を今の値段で評価。Compound v2 型は返済額 × 報酬率（上限）。Comet は引き取られた担保 × 割引（上限）。"
             "他人が実際に取った額であって、QuantDesk が取れる額ではない（競争に勝つ必要がある）。幅が 24 時間より短いチェーンは 24 時間に直した値。"
             "＊＝Compound v2 型で、オラクルの単位を外の値段と照合できなかったもの（額は参考）。残高が 500 億ドルを超える市場は値段が壊れているので粗利を数えていない。\n")
    un = [m for m in lm if m["verdict"]["status"] != VERIFIED]
    if un:
        o.append("### 未調査・実行不可能の清算の市場（理由つき。上位 25）\n")
        o.append("| チェーン | イベントの形 | 契約 | 件数 | 清算者 | 判定 | 理由 |\n|---|---|---|---|---|---|---|")
        for m in sorted(un, key=lambda m: -m["events"])[:25]:
            o.append(f"| {m['chain_name']} | {m['event_family']}→{m['family']} | `{m['contract'][:10]}…` | {m['events']} | {m['liquidators']} | {m['verdict']['status']} | {m['verdict']['reason'][:90]} |")
        o.append("")
    o.append("## 4. 裁定\n")
    o.append(f"走査したチェーン {A['chains_scanned']}、直近にスワップがあったチェーン {A['chains_with_swaps']}、池を読めたチェーン {A['chains_with_pools_read']}（池 {A['pools_read']:,}、DEX の factory {A['factories']}）。"
             f"同じ組の池が 2 つ以上 {A['pairs_multi_pool']} 組、うち往復の試算が通った {A['verified']} 組（{A['chains_with_verified']} チェーン）。池が 1 つだけの組 {A['pairs_single_pool']}。"
             f"手数料が測れなかった池 {A['pools_fee_unknown']}。未対応の型の池（発行元の数）：{A['unsupported_pool_emitters']}。\n")
    o.append(f"影の取引：記録 {A['shadow_obs']} 件（値段が付いた {A['shadow_priced']}）、ガス代を引いてプラス {A['shadow_positive_after_gas']} 件、プラスの合計 {A['shadow_sum_positive_usd']} ドル。"
             f"回数は 1 チェーン最大 {A['shadow_rounds_max']} 回（まだ少ない。続けて回すと増える）。\n")
    if by_chain:
        o.append("| チェーン | 記録 | ガス後プラス | プラスの合計($) | 最大の純益($) |\n|---|---|---|---|---|")
        for k, d in sorted(by_chain.items(), key=lambda kv: -(kv[1]["best"] or -9))[:25]:
            o.append(f"| {(chains.get(k) or {}).get('name', k)} | {d['n']} | {d['pos']} | {round(d['sum_pos'], 4)} | {d['best']} |")
        o.append("")
    pos = sorted([s for s in sh_ok if s["net_usd"] > 0], key=lambda s: -s["net_usd"])[:15]
    if pos:
        o.append("### ガス代を引いてプラスだった記録（上位 15。1 回の観測。次のブロックで消えるものが多いはずなので、繰り返しを見てから判断する）\n")
        o.append("| チェーン | 組 | 差(bps) | 手数料(bps) | 入れた額($) | 純益($) | 試算の方法 |\n|---|---|---|---|---|---|---|")
        for s in pos:
            o.append(f"| {(chains.get(s['chain']) or {}).get('name', s['chain'])} | `{s['pair'][0][:8]}…/{s['pair'][1][:8]}…` | {s['gap_bps']} | {s['fees_bps']} | {s.get('in_usd')} | {s['net_usd']} | {'+'.join(str(x) for x in s['methods'])} |")
        o.append("")
    o.append("## 5. 取引所（CEX・板・無期限）\n")
    o.append(f"見つけた取引所 {V['total']}（ccxt にある {V['with_ccxt']}）。公開の API につながった {V['conn_ok']}、だめ {V['conn_fail']}。板が読めた {V['book_ok']}、無期限がある {V['with_swap']}、銘柄の合計 {V['markets_total']:,}。")
    o.append("清算：取引所の中の処理で、外から実行する入口が無い（ccxt の統一 API に実行のメソッドが無い）＝実行不可能。裁定：下の影の計測。QuantDesk は ccxt のアダプタがあるが、"
             "ファイルに「実取引所での動作は未検証」とあり、取引所をまたぐ戦略も無い＝未対応。\n")
    if V["cex_shadow"]:
        o.append("| 銘柄 | 売る | 買う | 差(bps) | 手数料(bps) | 純(bps) | 板の先頭の額 | 取引所の数 |\n|---|---|---|---|---|---|---|---|")
        for r in V["cex_shadow"]:
            o.append(f"| {r['symbol']} | {r['sell_on']} | {r['buy_on']} | {r['gross_bps']} | {r['fees_bps']} | {r['net_bps']} | {r['top_size_quote']} | {r['venues']} |")
        o.append("\n同じ瞬間の板ではない（3 秒以内）。出金の手数料・時間は入っていない。両方の取引所の口座と在庫が要る。\n")
    o.append("## 6. 追加の運用コスト（確かめた清算の市場で、QuantDesk がまだ見ていないもの）\n")
    o.append("| チェーン | 市場 | 清算者が払った 1 回の手数料($・実測・優先手数料込み) | デプロイの概算($) | 無料の接続先の数 | 試算の道具 | 中継 | 上限の表 |\n|---|---|---|---|---|---|---|---|")
    for m in sorted([m for m in ver if m["qd"] == "none"], key=lambda m: -(m.get("gross_usd_24h") or 0))[:25]:
        v = conn.get(m["chain"]) or {}
        cp = v.get("cap", {})
        tool = "simulateV1" if cp.get("eth_simulateV1") else "traceCall" if cp.get("debug_traceCall") else "無し"
        o.append(f"| {m['chain_name']} | {m['family']} `{m['contract'][:8]}…` | {fmt(m.get('gas_usd_median'), 4)} | {fmt(m.get('deploy_usd_est'), 3)} | {len(v.get('http_ok', []))} | {tool} | "
                 f"{'○' if cid(m['chain']) in F['relay'] else '足す'} | {'○' if cid(m['chain']) in F['limits'] else 'オーナー'} |")
    o.append(f"\nデプロイの概算＝ガス {DEPLOY_GAS:,} × 実測のガス価格 × ネイティブの値段（ガスの量は置いた数）。新しいチェーンは、ガス代のネイティブを送る必要がある（資金の移動はオーナー）。\n")
    o.append("## 7. 優先順位つきの実装ロードマップ\n")
    o.append("点数＝24 時間の粗利 ÷ 清算者の数（リポジトリの市場の表と同じ考え方）。段階：0＝型が ready で中継にもある（設定 1 行）、1＝型の実装が要る、2＝中継に接続先を足す。\n")
    o.append("| # | チェーン | 系統 | 粗利/24h($) | 清算者 | 件数/幅(h) | 段階 | 足りないもの |\n|---|---|---|---|---|---|---|---|")
    for i, r in enumerate(R["roadmap"][:25], 1):
        o.append(f"| {i} | {r['chain']} | {r['family']} | {fmt(r['gross_usd_24h'], 2)} | {r['liquidators']} | {r['events']}/{r['window_hours']} | {r['tier']} | {'；'.join(r['needs']) or '—'} |")
    o.append("")
    o.append("## 8. 未対応の理由と、要る実装\n")
    o.append("| 範囲 | 状態 | 数 | 要る実装 |\n|---|---|---|---|")
    o.append(f"| 清算のイベントは出ているが系統を読めない契約 | 未調査 | {sum(1 for m in lm if m['family'] == 'unknown')} | 系統ごとの読み取り（Silo・Liquity・GMX・Fluid など）を liq_scan に足す |")
    o.append(f"| 清算の発行元のうち上限で読まなかった分 | 未調査 | {L['emitters_not_read']} | 次の回で続きを読む（MAX_MARKETS を上げる） |")
    o.append(f"| アドレスなしの getLogs が通らないチェーン | 未調査 | {L['chains_cannot_scan']} | 有料の接続先か、一覧のアドレスからの走査 |")
    o.append(f"| つながらない・公開の接続先が無い EVM | 未調査 | {C['conn_state'].get('evm', {}).get('unreachable', 0) + C['conn_state'].get('evm', {}).get('no_public_endpoint', 0)} | 専用の API・自前のノード（費用を見てから） |")
    o.append(f"| 名前だけ分かるチェーン（種類も接続先も不明） | 未調査 | {sum(C['conn_state'].get('unknown', {}).values())} | 公式の文書から接続の仕方を seeds/nonevm.json に足す |")
    o.append(f"| EVM でないチェーン（Solana・Cosmos・Sui など） | 未対応 | {R['nonevm']['total']}（つながった {R['nonevm']['rpc_ok']}） | チェーンごとの読み取りと実行のアダプタ（リポジトリに無い） |")
    o.append(f"| Uniswap v4・Curve・Balancer・Solidly stable の池 | 未対応 | {sum(unsup.values())} 発行元＋ | 池の型ごとの読み取りと試算 |")
    o.append(f"| 中央の取引所 | 未対応 | {V['total']} | 取引所をまたぐ戦略・在庫の管理・口座（オーナー）。清算は実行不可能 |")
    o.append(f"| 一覧にだけある貸し出しの市場 | 未調査 | {L['listed_lending_markets_registry']:,} | 清算が起きたときにイベントの走査で拾う。アドレスからの確認を足す |")
    o.append("")
    o.append("## 9. 限界（読むときの注意）\n")
    o.append("- 清算の発見は、知っている 8 種のイベントの形だけ。別の形のプロトコルは見えない。読めた幅に清算が無かった市場も見えない。\n"
             "- 「確かめた」は、清算の関数がだれでも呼べて実際に清算が起きている、という意味。QuantDesk が勝てる・もうかる、という意味ではない。\n"
             "- 値段は今の値段。ガス代は実際の清算の取引の受領書（最大 3 件）。応答の時間は並行で測ったので、単独で測るより遅く出る。\n"
             "- 裁定の往復は 1 ブロックの 1 回の観測。v2 型の足は式、v3 型の足は本物の池の試算。ガスの量（往復 30 万）は置いた数。\n"
             "- L2BEAT の API は終了の応答（410）だったので、情報源に入れていない。\n")
    (OUT / "REPORT.md").write_text("\n".join(o), encoding="utf-8")
    print("\n".join(o[:28]))
    print("...\nout:", OUT / "REPORT.md")


if __name__ == "__main__":
    main()
