"""可否の報告：列挙（enum_scan）・工場（factory_scan）・非 EVM（nonevm_scan・nonevm_sim）・取引所（cex_enum）をまとめる。

出力：data/coverage/FEASIBILITY.md（人が読む）・feasibility.json（数字）・liq_can.csv・arb_can.csv（できる市場の一覧）。
使い方：python coverage/report_enum.py
"""
import csv

from common import OUT, load, now, save


def main():
    en, fa = load("enum_scan.json", {}), load("factory_scan.json", {})
    ne, ns, cx = load("nonevm_scan.json", {}), load("nonevm_sim.json", {}), load("cex_enum.json", {})
    sc = [r for r in en.values() if r.get("state") == "scanned"]
    ms = [m for r in en.values() for m in r.get("liq_markets", [])]
    can = [m for m in ms if m["status"] == "can"]
    arb = {}                      # 組の id → (チェーン, 見つけ方)
    for r in sc:
        for p in r["arb"]["pairs"]:
            arb[p["id"]] = (r["key"], r["name"], "ログの列挙", p)
    for r in fa.values():
        for p in (r.get("arb") or {}).get("pairs", []):
            arb.setdefault(p["id"], (r["key"], r["name"], "工場の列挙", p))
    arb_chains = {v[0] for v in arb.values()}
    liq_chains = {m["chain"] for m in can}
    fam = {}
    for m in can:
        fam[m["family"]] = fam.get(m["family"], 0) + 1
    st = {s: sum(1 for m in ms if m["status"] == s) for s in ("can", "no_borrow", "infeasible", "unexplored")}
    osm, sol = ns.get("osmosis") or {}, ns.get("solana") or {}
    S = {"at": now(),
         "evm": {"chains_reachable": len(en), "chains_log_scanned": len(sc),
                 "liq_hist_complete": sum(1 for r in sc if r["liq_hist"].get("complete")),
                 "pool_hist_complete": sum(1 for r in sc if r["pool_hist"].get("complete")),
                 "liq": {"chains_can": len(liq_chains), "markets_can": len(can), "sub_markets_can": sum(m["sub_with_borrow"] or 0 for m in can),
                         "by_family": fam, **{"markets_" + k: v for k, v in st.items() if k != "can"}, "contracts_found": len(ms)},
                 "arb": {"chains_can": len(arb_chains), "pairs_can": len(arb),
                         "pairs_can_from_factories_only": sum(1 for v in arb.values() if v[2] == "工場の列挙"),
                         "candidates_log": sum(r["arb"]["candidates"] for r in sc), "examined_log": sum(r["arb"]["examined"] for r in sc),
                         "unexamined_log": sum(r["arb"]["unexamined"] for r in sc),
                         "factory_chains": sum(1 for r in fa.values() if r.get("state") == "scanned"),
                         "factory_v2_pairs_total": sum(r.get("v2_pairs_total", 0) for r in fa.values()),
                         "factory_v2_pairs_read": sum(r.get("v2_pairs_read", 0) for r in fa.values())},
                 "both_chains": len(liq_chains & arb_chains)},
         "nonevm": {"readers": len(ne.get("readers", [])), "readers_read": sum(1 for r in ne.get("readers", []) if r["state"] == "read"),
                    "cosmos_chains": len(ne.get("cosmos", [])), "cosmos_with_market_module": sum(1 for c in ne.get("cosmos", []) if c["modules"]),
                    "arb": {"osmosis": {k: osm.get(k) for k in ("candidates", "examined", "can", "cannot")},
                            "solana": {k: sol.get(k) for k in ("candidates_both_dex", "examined", "can", "cannot", "unexamined")}},
                    "liq": "貸付の市場は読めた（Kamino・Save・NAVI・Vesu・Burrow・Kava）。だれでも清算できるかの試算は未実装＝未調査"},
         "cex": {k: cx.get(k) for k in ("exchanges", "exchanges_tickers_read", "markets_total", "symbols_quoted_on_2plus", "spot_on_2plus", "swap_on_2plus")}}
    save("feasibility.json", S)
    with open(OUT / "liq_can.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["chain", "chain_name", "contract", "family", "assets_total", "assets_with_borrow", "found_by", "simulation", "checked"])
        for m in sorted(can, key=lambda m: (m["chain_name"], m["family"])):
            w.writerow([m["chain"], m["chain_name"], m["contract"], m["family"], m["sub_total"], m["sub_with_borrow"], m["found_by"], m["sim"],
                        (m["evidence"] or [{}])[-1].get("at", "")])
    with open(OUT / "arb_can.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["chain", "chain_name", "token_a", "token_b", "pool_1", "kind_1", "pool_2", "kind_2", "found_by"])
        for _, (k, nm, how, p) in sorted(arb.items(), key=lambda kv: kv[1][1]):
            q = p["pools"]
            w.writerow([k, nm, p["tokens"][0], p["tokens"][1], q[0]["pool"], q[0]["kind"], q[1]["pool"], q[1]["kind"], how])
    e, a, L = S["evm"], S["evm"]["arb"], S["evm"]["liq"]
    top_l, top_a = {}, {}
    for m in can:
        top_l[m["chain_name"]] = top_l.get(m["chain_name"], 0) + 1
    for v in arb.values():
        top_a[v[1]] = top_a.get(v[1], 0) + 1
    md = [f"# 可否の報告（{S['at']}）", "",
          "期間・件数・粗利では数えない。「清算ができる」「アビトラができる」を、契約の読み取りと試算で確かめたものだけ数える。どの数も「少なくとも」。", "",
          "## EVM", "", "| | できるチェーン | できる市場 |", "|---|---|---|",
          f"| 清算 | {L['chains_can']} | {L['markets_can']}（資産ごと {L['sub_markets_can']}） |",
          f"| アビトラ | {a['chains_can']} | {a['pairs_can']} 組 |", f"| 両方 | {e['both_chains']} | — |", "",
          f"- 清算：見つけた契約 {L['contracts_found']}。できる {L['markets_can']}／借入が無い {L['markets_no_borrow']}／権限で止まる {L['markets_infeasible']}／未調査 {L['markets_unexplored']}。",
          "- 系統：" + "、".join(f"{k} {v}" for k, v in sorted(fam.items(), key=lambda kv: -kv[1])) + "。",
          f"- アビトラ：ログの列挙の候補 {a['candidates_log']} 組のうち試算 {a['examined_log']}、未調査 {a['unexamined_log']}。"
          f"工場の列挙は {a['factory_chains']} チェーン（v2 型の池 {a['factory_v2_pairs_total']} のうち読んだ {a['factory_v2_pairs_read']}）で、工場からだけ見つかった組 {a['pairs_can_from_factories_only']}。",
          f"- さかのぼり：ログを走査できた {e['chains_log_scanned']} チェーンのうち、最初のブロックまで読めたのは清算 {e['liq_hist_complete']}・池 {e['pool_hist_complete']}。", "",
          "清算ができる市場の多いチェーン：" + "、".join(f"{k} {v}" for k, v in sorted(top_l.items(), key=lambda kv: -kv[1])[:12]), "",
          "アビトラができる組の多いチェーン：" + "、".join(f"{k} {v}" for k, v in sorted(top_a.items(), key=lambda kv: -kv[1])[:12]), "",
          "## 非 EVM", "",
          f"- 読み口 {S['nonevm']['readers_read']}/{S['nonevm']['readers']} が応答。Cosmos 系 {S['nonevm']['cosmos_chains']} チェーンのうち市場のモジュールがある {S['nonevm']['cosmos_with_market_module']}。",
          f"- アビトラ（試算つき）：Osmosis できる {osm.get('can')}／候補 {osm.get('candidates')}。Solana（Raydium × Orca）できる {sol.get('can')}／試算 {sol.get('examined')}／候補 {sol.get('candidates_both_dex')}。",
          "- 清算：" + S["nonevm"]["liq"], "", "| チェーン | 読み口 | 種類 | 読めた数 | 呼ぶ先 |", "|---|---|---|---|---|"]
    for r in ne.get("readers", []):
        n = r.get("markets") if r.get("markets") is not None else r.get("pools")
        md.append(f"| {r['chain']} | {r['name']} | {r['kind']} | {'' if n is None else n}{'＋' if r.get('at_least') else ''} | {r['endpoint']} |")
    md += ["", "## 取引所", "",
           f"- ccxt でつながる {S['cex']['exchanges']} のうち {S['cex']['exchanges_tickers_read']} で全銘柄の気配を読めた（市場 {S['cex']['markets_total']}）。",
           f"- 買い・売りの気配が 2 つ以上の取引所で読めた銘柄 {S['cex']['symbols_quoted_on_2plus']}（現物 {S['cex']['spot_on_2plus']}・無期限 {S['cex']['swap_on_2plus']}）。注文の試算の仕組みは無いので、気配での確認。",
           "- 他人の建玉の清算は取引所が行う（ccxt の統一 API に実行のメソッドが無い）。", "",
           "一覧：liq_can.csv（清算ができる市場）・arb_can.csv（アビトラができる組）。"]
    (OUT / "FEASIBILITY.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print({k: S["evm"][k] for k in ("liq", "arb", "both_chains")})


if __name__ == "__main__":
    main()
