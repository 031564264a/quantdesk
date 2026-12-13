"""bot の paper 成績（stats.json）を wiki の「日次記録」ページに追記する。systemd タイマーで毎日実行。
使い方: python -m quantdesk.agentdesk.report_to_wiki bots/atomic_arb_arb1"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .wiki import DuplicatePage, Wiki


def main(bot_dir: str, config: str = "config/agentdesk.yaml"):
    cfg = yaml.safe_load(open(config, encoding="utf-8"))["wiki"]
    wk = Wiki(cfg["path"], cfg["search_k"], cfg["dup_threshold"], cfg["page_types"])
    d = Path(bot_dir)
    name = d.name
    st = json.loads((d / "stats.json").read_text()) if (d / "stats.json").exists() else {}
    hours = (datetime.now(timezone.utc).timestamp() - st.get("started", 0)) / 3600 if st else 0
    if "verified_polls" not in st:   # 汎用: stats.json の項目をそのまま箇条書きにする
        body = "\n".join(f"- {k}: {json.dumps(v, ensure_ascii=False)}" for k, v in st.items()) or "- (stats.json なし)"
    else:
        body = (
        f"- 稼働時間: {hours:.1f} 時間 / 読み込み回数: {st.get('polls', 0)} / エラー: {st.get('errors', 0)}\n"
        f"- モデル上プラスの回: {st.get('polls_with_opp', 0)}（うち実コントラクト検証でもプラス: {st.get('verified_polls', 0)}、"
        f"モデルだけプラス: {st.get('model_only_polls', 0)}）\n"
        f"- 検証済み利益の合計（1回ずつ全部取れた場合の上限）: {st.get('verified_sum_usd', 0):.4f} USD、最大: {st.get('verified_max_usd', 0):.4f} USD\n"
        f"- 最終ブロック: {st.get('last_block')}\n"
        "- 注意: 競争相手に負ける分・入札は含まない。実際に取れる額はこれより小さい。"
    )
    title = f"{name} paper 日次記録"
    pid = next((p.pid for p in wk.all() if p.title == title), None)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if pid:
        wk.write(title, f"### {stamp}\n{body}", "result", "live_ops/script", update=pid)
    else:
        try:
            wk.write(title, f"bot `{name}` の paper 成績を毎日追記するページ。\n\n### {stamp}\n{body}",
                     "result", "live_ops/script", tags=[name, "paper", "daily"])
        except DuplicatePage as e:
            wk.write(title, f"### {stamp}\n{body}", "result", "live_ops/script", update=e.page_id)
    print(f"wiki updated: {title}")


if __name__ == "__main__":
    main(sys.argv[1])
