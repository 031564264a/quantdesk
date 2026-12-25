"""可否の報告：全部の調べた結果を、重複なしで 1 つにまとめる。

EVM の清算＝enum_scan ＋ liq_families（契約・市場の id で重複を除く）。EVM のアビトラ＝enum_scan・factory_scan・evm_gaps（トークンの組の id で除く）。
非 EVM＝nonevm_sim・sim_*・liq_nonevm。取引所＝cex_more（気配だけ。試算ではない）。
出力：data/coverage/FEASIBILITY.md・feasibility.json・liq_can.csv・arb_can.csv。使い方：python coverage/report_enum.py
"""
import csv

from common import OUT, load, now, save

ST = ("can", "no_borrow", "paused", "infeasible", "unexplored")


def evm_liq(en, lf, lb=None):
    """市場の id → 市場。列挙で判定がつかなかった物だけ、liq_families の判定で置き換える。"""
    ms = {m["id"].lower(): m for r in en.values() for m in r.get("liq_markets", [])}
    for m in (lf.get("part1") or {}).get("markets", []) + (lb or {}).get("markets", []):
        k = m["id"].lower()
        if ms.get(k, {"status": "unexplored"})["status"] == "unexplored":
            ms[k] = m
    seen = {(m["chain"], m["contract"].lower()) for m in ms.values() if m["status"] == "can"}
    for f in ((lf.get("part2") or {}).get("families") or {}).values():
        for m in f.get("markets", []):
            if (m["chain"], m["contract"].lower()) not in seen:
                ms[m["id"].lower()] = m
    return ms


def evm_arb(en, fa, ga):
    """組の id → (チェーン, 見つけ方, 組)。試算が通った組だけ。"""
    arb = {}
    src = [("ログの列挙", en), ("工場の列挙", fa)] + [("追加の列挙", (ga.get(p) or {}).get("chains") or {}) for p in ("part1", "part2", "part3")]
    for how, d in src:
        for k, r in d.items():
            for p in (r.get("arb") or {}).get("pairs", []):
                if p.get("status") == "can":
                    arb.setdefault(p["id"].lower(), (k, how, p))
    return arb


def nonevm_arb():
    ns, cw, sm = load("nonevm_sim.json", {}), load("sim_cosmwasm.json", {}), load("sim_solana_more.json", {})
    sa, sc, sl = load("sim_sui_aptos.json", {}), load("sim_starknet_cardano.json", {}), load("sim_ledgers.json", {})
    rows = [("Solana", sm), ("TON", ns.get("ton")), ("NEAR", ns.get("near")), ("Osmosis（ネイティブの池）", ns.get("osmosis")), ("CosmWasm の DEX", cw),
            ("Sui", sa.get("sui")), ("Aptos", sa.get("aptos")), ("Starknet", sc.get("starknet")), ("Cardano", sc.get("cardano"))]
    rows += [(n, sl.get(k)) for n, k in (("Stellar", "stellar"), ("XRPL", "xrpl"), ("Algorand", "algorand"), ("MultiversX", "multiversx"), ("Hedera", "hedera"), ("ICP", "icp"))]
    return [{"chain": n, **{k: d.get(k) or 0 for k in ("candidates", "examined", "can", "cannot", "undetermined", "unexamined")},
             **({"candidates": d["candidates_both_dex"]} if "candidates_both_dex" in d else {})} for n, d in rows if d]


def main():
    en, lf = load("enum_scan.json", {}), load("liq_families.json", {})
    ms, arb = evm_liq(en, lf, load("liq_borrowers.json", {})), evm_arb(en, load("factory_scan.json", {}), load("evm_gaps.json", {}))
    names = {k: r.get("name") or k for k, r in en.items()}
    can = [m for m in ms.values() if m["status"] == "can"]
    lc, ac, fam = {m["chain"] for m in can}, {v[0] for v in arb.values()}, {}
    for m in can:
        fam[m["family"]] = fam.get(m["family"], 0) + 1
    ne, nl = nonevm_arb(), load("liq_nonevm.json", {}).get("protocols", [])
    cx = load("cex_more.json", {}).get("part3_direct_only") or {}
    S = {"at": now(),
         "evm": {"liq": {"found": len(ms), "chains_can": len(lc), **{s: sum(1 for m in ms.values() if m["status"] == s) for s in ST}, "by_family": fam},
                 "arb": {"chains_can": len(ac), "pairs_can": len(arb), "unexamined_log": sum((r.get("arb") or {}).get("unexamined", 0) for r in en.values())},
                 "both_chains": len(lc & ac)},
         "nonevm": {"arb": ne, "arb_can": sum(r["can"] for r in ne),
                    "liq": [{k: p.get(k) for k in ("protocol", "chain", "status", "markets_read", "markets_with_borrow", "reason")} for p in nl]},
         "cex": {"direct_venues": load("cex_more.json", {}).get("quote_confirmed_direct_venues"), **cx}}
    save("feasibility.json", S)
    with open(OUT / "liq_can.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["chain", "chain_name", "contract", "family", "assets_total", "assets_with_borrow", "simulation"])
        for m in sorted(can, key=lambda m: (m["chain"], m["family"])):
            w.writerow([m["chain"], names.get(m["chain"], ""), m["contract"], m["family"], m.get("sub_total"), m.get("sub_with_borrow"), m.get("sim")])
    with open(OUT / "arb_can.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["chain", "chain_name", "token_a", "token_b", "pools", "found_by"])
        for k, how, p in sorted(arb.values(), key=lambda v: v[0]):
            w.writerow([k, names.get(k, ""), *p["tokens"][:2], " ".join(str(q.get("pool")) for q in p["pools"]), how])
    L, A = S["evm"]["liq"], S["evm"]["arb"]
    md = [f"# 可否の報告（{S['at']}）", "", "契約の読み取りと試算で確かめたものだけを「できる」に数える。どの数も「少なくとも」。利益が出るかは見ていない。", "",
          "## EVM", "", "| | できるチェーン | できる市場 |", "|---|---|---|", f"| 清算 | {L['chains_can']} | {L['can']} |",
          f"| アビトラ | {A['chains_can']} | {A['pairs_can']} 組 |", f"| 両方 | {S['evm']['both_chains']} | — |", "",
          f"- 清算で見つけた市場 {L['found']}：できる {L['can']}／借入が無い {L['no_borrow']}／停止中 {L['paused']}／権限か値段の故障で止まる {L['infeasible']}／未調査 {L['unexplored']}。",
          "- 系統：" + "、".join(f"{k} {v}" for k, v in sorted(fam.items(), key=lambda kv: -kv[1])) + "。", f"- アビトラの未調査の候補（ログの列挙）：{A['unexamined_log']} 組。", "",
          "## 非 EVM のアビトラ", "", "| チェーン | 候補 | 調べた | できる | できない | 判定がつかない | 未調査 |", "|---|---|---|---|---|---|---|"]
    md += [f"| {r['chain']} | {r['candidates']} | {r['examined']} | {r['can']} | {r['cannot']} | {r['undetermined']} | {r['unexamined']} |" for r in ne]
    md += ["", "Solana・Stellar・XRPL と、Algorand の大半は取引の試算ではなく、台帳の状態と公式の計算式での計算。", "", "## 非 EVM の清算（署名なしの試算）", "",
           "| プロトコル | 判定 | 読んだ市場 | 借入のある市場 |", "|---|---|---|---|"]
    md += [f"| {p['protocol']} | {p['status']} | {p['markets_read'] or ''} | {p['markets_with_borrow'] or ''} |" for p in S["nonevm"]["liq"]]
    md += ["", "## 取引所（気配の確認だけ。試算ではない）", "", f"- 気配を直接読めた {S['cex']['direct_venues']}。2 つ以上で気配がある銘柄 {cx.get('on_2plus')}。"]
    (OUT / "FEASIBILITY.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(L, A, S["evm"]["both_chains"], "nonevm", S["nonevm"]["arb_can"])


if __name__ == "__main__":
    main()
