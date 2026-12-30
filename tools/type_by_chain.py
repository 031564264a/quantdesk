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
    "Compound v2 型の清算": (["Compound V2", "Venus Core Pool"], ["comp2", "capyfi", "venus", "moonwell", "benqi", "sumer", "sonne", "layerbank", "mendi"]),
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
# プロトコルの名前そのものの語。単位の名前にこの語だけが当たるときは、同じ名前のプロトコルの行にだけ数える
# （12-25 meta：fb_liq_venus_arb が Arbitrum の Compound v2 型の全部の行、fb_keeper_stabilize_avax が Avalanche の Liquity 型の全部の行を「単位あり」にしていた）
NAMED = {"hyperlend", "lendle", "zerolend", "radiant", "seamless", "spark", "geist", "granary", "venus", "moonwell", "benqi", "sumer", "sonne",
         "capyfi", "layerbank", "mendi", "liquidloans", "powercity", "nerite", "felix", "quill", "stabilize", "enosys"}
# 1 本で複数のチェーンを見る単位（名前にチェーンの語が無い）が見ているチェーン。単位の CHAINS・BLOCK_SEC を写した（12-24）
MULTI = {"keeper_paper_beefy": "arb base op poly sonic linea avax mantle scroll zksync gnosis bsc metis", "fb_keeper_ripcord": "eth base arb",
         "keeper_paper_aura": "arb base op poly gnosis avax"}
CHAIN = {"binance": "bsc", "zksync era": "zksync", "xdai": "gnosis", "gnosis": "gnosis", "hyperliquid l1": "hyperevm", "avalanche": "avax",
         "arbitrum": "arb", "optimism": "op", "polygon": "poly", "ethereum": "eth", "berachain": "bera", "plume mainnet": "plume",
         "x layer": "xlayer", "world chain": "world", "polygon zkevm": "zkevm", "robinhood chain": "robinhood", "klaytn": "kaia", "op_bnb": "opbnb",
         "flare": "flr", "cronos": "cro", "pulse": "pls", "fraxtal": "frax",
         # 12-25 meta：単位の名前の略し方（fb_liq_comp2_filda_esc・_btt・wanlend_wan）が当たらず「無し」と出ていた
         "elastos": "esc", "bittorrent": "btt", "wanchain": "wan"}
LONG = {"arb": {"arbitrum"}, "poly": {"polygon"}, "eth": {"ethereum", "mainnet"}, "op": {"optimism"}, "avax": {"avalanche"}, "bera": {"berachain"}}
NOT_EVM = {"solana", "aptos", "sui", "tron", "near", "stellar", "ton", "starknet", "cardano", "bitcoin", "algorand", "hedera", "tezos", "osmosis",
           "injective", "terra", "terra2", "elrond", "icp", "waves", "eos", "neo", "fuel-ignition", "movement", "supra", "radix", "stacks", "flow"}


def norm(x):
    return re.sub(r"[^a-z0-9]", "", x.lower())


def skipped(text, chains):
    """type_by_chain_skip.md の「作らない・保留・埋めた」の行を [(型, プロトコル, チェーン, 日付, 一言)] に。後の行ほど新しい。
    3 列目は「A ＠ X・Y、B・C ＠ Z」の形：＠ の無い語は、チェーンの名前なら前のプロトコルの続き、そうでなければ次の ＠ を待つプロトコル。"""
    known, out = {norm(c): c for c in chains}, []
    for line in text.splitlines():
        # skip/<番号>.md の書き方：「- 名前@チェーン：理由」
        m = re.match(r"- ([^@：]+)@([^：]+)：(.*)", line)
        if m:
            names = [x for x in re.split(r"[・、]", re.sub(r"（[^）]*）", "", m[1])) if len(norm(x)) >= 4]
            out += [("", norm(n), known[norm(c)], "12-24", re.split(r"[（。、：]", m[3])[0].strip()[:12])
                    for n in names for c in re.split(r"[・、]", m[2]) if norm(c) in known]
            continue
        cell = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cell) < 4 or not re.fullmatch(r"\d\d-\d\d", cell[0]):
            continue
        why = re.split(r"[（。：:]", cell[3])[0].strip()[:12]
        names, waiting = [], []
        for tok in re.split(r"[・、]", re.sub(r"（[^）]*）", "", cell[2])):
            left, at, right = tok.partition("＠")
            if at:
                names, waiting = waiting + [left], []
                ch = known.get(norm(right)) or next((v for k, v in known.items() if norm(right).startswith(k)), None)
            else:
                ch = known.get(norm(tok))
                if not ch:
                    waiting.append(tok)
            if ch:
                out += [(cell[1], norm(n), ch, cell[0], why) for n in names if len(norm(n)) >= 4]
    return out


def seen(skips, fam, name, chain):
    """この行を前に見た記録（いちばん新しいもの）。無ければ None。型の名前が表に無い書き方なら、プロトコルとチェーンだけで見る。"""
    n, got = norm(name), None
    for f, p, c, day, why in skips:
        if c == chain and (n.startswith(p) or p.startswith(n)) and (f == fam or f not in FAMILIES):
            got = (day, why)
    return got


def units():
    out = []
    for d in sorted((ROOT / "bots").glob("*")):
        if (d / "unit.py").exists():
            out.append((d.name, (d / "DISABLED").exists()))
            out += [(f"{d.name}_{c}", (d / "DISABLED").exists()) for c in MULTI.get(d.name, "").split()]
    # 本番の清算 bot（単位ではない）が見ている所
    out += [("live:liq_flash_l2_aave3_poly", False), ("live:liq_flash_l2_aave3_arb", False), ("live:liq_flash_l2_aave3_base", False),
            ("live:liq_morpho_base", False)]
    # 12-25：targets.json で足した市場が抜けていて、BSC・Optimism・Avalanche の Aave v3 本体が別の分家の単位に当たって見えていた
    try:
        t = json.loads((ROOT / "live" / "bots" / "liq_flash_l2" / "targets.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        t = {}
    for k in t:
        ch, _, sub = k.partition("@")
        if not sub or "spark" in sub:      # 「@aave_auto_…」は名前の無い分家なので数えない
            out.append((f"live:liq_flash_l2_{'spark' if sub else 'aave3'}_{CHAIN.get(ch, ch)}", False))
    return out


_TXT = {}


def multi_has(u, c, ch):
    """名前に _multi がある単位は、unit.py にそのチェーンの名前が書いてある時だけ「見ている」と数える
    （12-25：前は _multi なら全チェーンに当てていて、Comet の Unichain・Mantle など見ていない行が「単位あり」と出た）。"""
    if "_multi" not in u or u.startswith("live:"):
        return False
    if u not in _TXT:
        f = ROOT / "bots" / u / "unit.py"
        _TXT[u] = f.read_text(encoding="utf-8", errors="ignore").lower() if f.exists() else ""
    names = {c, ch.lower(), ch.lower().replace(" ", "")} | LONG.get(c, set())
    # 12-25（earner-pc）：設定の見出し（"ethereum": …）だけを数える。前は値段の名前（"native": "ethereum"）でも当たり、
    # fb_liq_euler_multi が見ていない Euler V2 ＠ Ethereum（1,142 万ドル）が「単位あり」に見えていた
    return any(re.search(rf"[\"']{re.escape(n)}[\"']\s*:", _TXT[u]) for n in names)


def main():
    if len(sys.argv) > 1:
        P = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    else:
        req = urllib.request.Request("https://api.llama.fi/protocols", headers={"User-Agent": "curl/8"})
        P = json.loads(urllib.request.urlopen(req, timeout=120).read())
    name = {str(p.get("id")): p["name"] for p in P}
    U = units()
    off = {u for u, x in U if x}
    cov = ROOT / "notes" / "coverage"
    files = [f for f in (*sorted((cov / "skip").glob("*.md")), cov / "type_by_chain_skip.md") if f.exists()]
    skips = skipped("\n".join(f.read_text(encoding="utf-8") for f in files), {c for p in P for c in p.get("chains") or []})
    lines = ["# まねた型 × 全チェーンの表（tools/type_by_chain.py が作る。手で書き換えない）", "",
             "12-24 オーナー指示「同じチェーン同じ市場ではなく、まねた全 bot はすべて全チェーンに適用して」。",
             "出どころは DefiLlama の公開の一覧（本家とフォーク）。金額は借入の残高（無ければ預かり）で、**推定の目安**。「単位」は bots/ の名前に型の語とチェーンの語が両方あるかの粗い突き合わせ。",
             "「見た」＝単位は無いが、type_by_chain_skip.md に理由を書いた行（取り直さない。理由が古くなったら読み直す）。",
             "稼ぎ手は「単位 無し」の行を、金額の大きい順に 1 行ずつ測り、見込みの票（kind は port、tools/prospect.py）が通るものだけ作る（12-31 オーナー決定「はい、変えていいです」。前は通るかを測らずに埋めていた）。通らない行は、数字と見直す条件を type_by_chain_skip.md に書く。", ""]
    total = gaps = looked = stopped = 0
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
                fit = [w for w in words if w not in NAMED or w in norm(p["name"])] + [slug]
                have = [u for u, off in U if any(w in u for w in fit) and (re.search(rf"_({'|'.join(sorted({c, ch.lower().replace(' ', '')} | LONG.get(c, set())))})(_|$)", u) or multi_has(u, c, ch))]
                have.sort(key=lambda u: words[0] not in u)      # 型の名前（aave3 など）が入る単位を先に出す（表は 3 つまで）
                exact = [u for u in have if slug and slug in u]
                rows.append((usd, p["name"], ch, c, exact or have, bool(ct.get(f"{ch}-borrowed"))))
        rows.sort(reverse=True)
        lines += [f"## {fam}（{len(rows)} 行）", "", "| プロトコル | チェーン | 金額（ドル） | 単位 |", "|---|---|---|---|"]
        for usd, pn, ch, c, have, borrowed in rows:
            total += 1
            old = None if have else seen(skips, fam, pn, ch)
            looked += bool(old)
            gaps += not have and not old
            dead = bool(have) and all(u in off for u in have)      # 止めた単位しか無い（12-25：Ethereum の Compound v2 型 約 20 行が、12-18 に止めた 1 本で「単位あり」に見えていた）
            stopped += dead
            lines.append(f"| {pn} | {ch} | {usd:,.0f}{'' if borrowed else '（預かり）'} | {('止めた単位だけ：' if dead else '') + '、'.join(sorted(have, key=lambda u: u in off)[:3]) if have else f'見た（{old[0]} {old[1]}）' if old else '**無し**'} |")
        lines.append("")
    lines.insert(6, f"合計 {total} 行、うち単位が無くまだ見ていないのは **{gaps} 行**（見て作らないと決めた・保留は {looked} 行）。ほかに、止めた単位しか無い行が {stopped} 行（止めた理由が今も正しいかを、大きい順に読み直す。戻すときは、見込みの票が要る）。")
    out = ROOT / "notes" / "coverage" / "type_by_chain.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(total, gaps, looked, out)


if __name__ == "__main__":
    main()
