import yaml
from quantdesk.agentdesk.wiki import DuplicatePage, Wiki
c = yaml.safe_load(open("config/agentdesk.yaml", encoding="utf-8"))["wiki"]
w = Wiki(c["path"], c["search_k"], c["dup_threshold"], c["page_types"])
body = ("2026-12-13 オーナー決定。主要銘柄の正面アトミック裁定は速さ勝負で個人に不利なので、競争の少ない場所を優先する。\n"
        "1. ゴールド（PAXG・XAUT）担保の清算: Aave v3 Ethereum、Morpho（Ethereum・Base）。週末休場→月曜再開で清算時刻が予測できる。\n"
        "2. 放置されたプール・旧版プロトコル: 移行前のプール、凍結市場の小口、止まった keeper 報酬。\n"
        "3. 別チェーンへの移植: 稼いでいる手口を競争の少ないチェーンへ。\n"
        "atomic_arb_arb1 は基準データとして paper で継続。agents/objective.md の『現在の重点方針』と同じ内容。")
try:
    print(w.write("方針: 競争の少ない場所を狙う（ゴールド清算・放置プール・別チェーン）", body, "method", "meta/claude-opus", ["policy", "gold", "liquidation"]))
except DuplicatePage as e:
    print(w.write("方針", body, "method", "meta/claude-opus", update=e.page_id))
