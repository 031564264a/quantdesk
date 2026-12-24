"""まねた型 × 全チェーンの表を作る（12-24 オーナー指示「まねた全 bot はすべて全チェーンに適用して」）。
DefiLlama の公開の一覧（api.llama.fi/protocols）から、同じ仕組み（本家とフォーク）がどのチェーンにあるかを取り、
bots/ にその「型 × チェーン」の単位があるかを突き合わせて notes/coverage/type_by_chain.md に書く。鍵は要らない。読むだけ。
使い方：python tools/type_by_chain.py [保存済みの protocols.json]
"""
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# 型 → (DefiLlama の本家の名前, bots/ の単位の名前に出る語)
FAMILIES = {
    "Aave v3 型の清算": (["Aave V3"], ["aave3", "aavefork", "aave_", "hyperlend", "lendle", "zerolend", "radiant", "seamless", "spark"]),
    "Aave v2 型の清算": (["Aave V2"], ["aave2", "aavefork", "radiant", "geist", "granary"]),
    "Compound v2 型の清算": (["Compound V2", "Venus Core Pool"], ["comp2", "venus", "moonwell", "benqi", "sumer", "sonne", "layerbank", "mendi"]),
    "Compound v3（Comet）の清算・買い取り": (["Compound V3"], ["comet", "comp3"]),
    "Morpho の清算": (["Morpho Blue"], ["morpho"]),
    "Euler v2 の清算": (["Euler V2"], ["euler"]),
    "Silo の清算": (["Silo V1", "Silo V2"], ["silo"]),
    "Liquity 型の償還・清算": (["Liquity V1", "Liquity V2"], ["redeem", "liquity", "trove", "bold",
                           # 12-25：keeper_ で始まる Liquity 型の単位が当たらず、PulseChain の 4 行が「無し」と出ていた
                           "liquidloans", "powercity", "nerite", "felix", "quill", "stabilize", "enosys"]),
    "Dolomite の清算": (["Dolomite"], ["dolomite"]),
    "Fluid の清算": (["Fluid Lending"], ["fluid"]),
    # 12-24 meta（P212）：表が清算の型だけだと、埋めるほど清算に偏る。いま動いている清算以外の型も同じ表に載せる
    "金庫の harvest の報酬（Beefy 型）": (["Beefy"], ["beefy"]),
    "ロックの期限切れの追い出し・報酬の回収（Convex 型）": (["Convex Finance"], ["convex", "vlcvx"]),
    "報酬の回収（Aura 型）": (["Aura"], ["aura"]),
    "指数の組み替えの競売（Reserve の Folio）": (["Reserve Protocol"], ["folio"]),
    "指数の緊急の巻き戻しの報酬（Index Coop の ripcord）": (["Index Coop"], ["ripcord"]),
    "担保の競売（RAI・HAI 型）": (["Reflexer", "Lets Get HAI"], ["auction_hai"]),
    "清算の競売の始めと終わりの報酬（Arcadia）": (["Arcadia V2"], ["arcadia"]),
    "為替プールの補充（Mento v3）": (["Mento V3"], ["mento"]),
}
# 1 本で複数のチェーンを見る単位（名前にチェーンの語が無い）が見ているチェーン。単位の CHAINS・BLOCK_SEC を写した（12-24）
MULTI = {"keeper_paper_beefy": "arb base op poly sonic linea avax mantle scroll zksync gnosis bsc metis", "fb_keeper_ripcord": "eth base arb",
         "keeper_paper_aura": "arb base op poly gnosis avax"}
CHAIN = {"binance": "bsc", "zksync era": "zksync", "xdai": "gnosis", "gnosis": "gnosis", "hyperliquid l1": "hyperevm", "avalanche": "avax",
         "arbitrum": "arb", "optimism": "op", "polygon": "poly", "ethereum": "eth", "berachain": "bera", "plume mainnet": "plume",
         "x layer": "xlayer", "world chain": "world", "polygon zkevm": "zkevm", "robinhood chain": "robinhood", "klaytn": "kaia", "op_bnb": "opbnb"}
LONG = {"arb": {"arbitrum"}, "poly": {"polygon"}, "eth": {"ethereum", "mainnet"}, "op": {"optimism"}, "avax": {"avalanche"}, "bera": {"berachain"}}
NOT_EVM = {"solana", "aptos", "sui", "tron", "near", "stellar", "ton", "starknet", "cardano", "bitcoin", "algorand", "hedera", "tezos", "osmosis",
           "injective", "terra", "terra2", "elrond", "icp", "waves", "eos", "neo", "fuel-ignition", "movement", "supra", "radix", "stacks", "flow"}


def units():
    out = []
    for d in sorted((ROOT / "bots").glob("*")):
        if (d / "unit.py").exists():
            out.append((d.name, (d / "DISABLED").exists()))
            out += [(f"{d.name}_{c}", (d / "DISABLED").exists()) for c in MULTI.get(d.name, "").split()]
    # 本番の清算 bot（単位ではない）が見ている所
    out += [("live:liq_flash_l2_aave3_poly", False), ("live:liq_flash_l2_aave3_arb", False), ("live:liq_flash_l2_aave3_base", False),
            ("live:liq_morpho_base", False)]
    return out


def main():
    if len(sys.argv) > 1:
        P = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    else:
        req = urllib.request.Request("https://api.llama.fi/protocols", headers={"User-Agent": "curl/8"})
        P = json.loads(urllib.request.urlopen(req, timeout=120).read())
    name = {str(p.get("id")): p["name"] for p in P}
    U = units()
    lines = ["# まねた型 × 全チェーンの表（tools/type_by_chain.py が作る。手で書き換えない）", "",
             "12-24 オーナー指示「同じチェーン同じ市場ではなく、まねた全 bot はすべて全チェーンに適用して」。",
             "出どころは DefiLlama の公開の一覧（本家とフォーク）。金額は借入の残高（無ければ預かり）で、**推定の目安**。「単位」は bots/ の名前に型の語とチェーンの語が両方あるかの粗い突き合わせ。",
             "稼ぎ手は「単位 無し」の行を、金額の大きい順に 1 行ずつ埋める（同じプロトコルの別のチェーンは同じ unit.py の設定を変えるだけで足りることが多い）。", ""]
    total = gaps = 0
    for fam, (roots, words) in FAMILIES.items():
        rows = []
        for p in P:
            src = [name.get(str(f), "") for f in (p.get("forkedFromIds") or [])]
            if p["name"] not in roots and not any(r in src for r in roots):
                continue
            ct = p.get("chainTvls") or {}
            for ch in p.get("chains") or []:
                if ch.lower() in NOT_EVM:
                    continue
                usd = ct.get(f"{ch}-borrowed") or ct.get(ch) or 0
                if usd < 1000:
                    continue
                c = CHAIN.get(ch.lower(), ch.lower().replace(" ", ""))
                slug = re.sub(r"[^a-z0-9]", "", p["name"].lower().split(" ")[0])
                have = [u for u, off in U if any(w in u for w in words + [slug]) and re.search(rf"_({'|'.join(sorted({c, ch.lower().replace(' ', '')} | LONG.get(c, set())))})(_|$)|_multi(_|$)", u)]
                exact = [u for u in have if slug and slug in u]
                rows.append((usd, p["name"], ch, c, exact or have, bool(ct.get(f"{ch}-borrowed"))))
        rows.sort(reverse=True)
        lines += [f"## {fam}（{len(rows)} 行）", "", "| プロトコル | チェーン | 金額（ドル） | 単位 |", "|---|---|---|---|"]
        for usd, pn, ch, c, have, borrowed in rows:
            total += 1
            gaps += not have
            lines.append(f"| {pn} | {ch} | {usd:,.0f}{'' if borrowed else '（預かり）'} | {'、'.join(have[:3]) if have else '**無し**'} |")
        lines.append("")
    lines.insert(5, f"合計 {total} 行、うち単位が無いのは **{gaps} 行**。")
    out = ROOT / "notes" / "coverage" / "type_by_chain.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(total, gaps, out)


if __name__ == "__main__":
    main()
