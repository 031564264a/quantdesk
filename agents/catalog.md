# 道具の目録（道具を増やしたら1行足す。エージェントはこれを見て自分で道具を選ぶ）

| 道具 | 使い方 | 用途 |
|---|---|---|
| wiki 検索 | `python -m quantdesk.agentdesk.cli wiki search "<問い>" --k 10` | 過去の知見。上位10件まで。閲覧は記録される |
| wiki 最近 | `... wiki recent --n 20` | 直近の手がかり（稼ぎの多くはここから） |
| wiki 書く | `... wiki write --type <type> --title "<t>" --author <role>/<model> --file note.md` | 類似ページがあると拒否 → `--update <page_id>` で追記 |
| 対象の確保 | `... claim <target> --by <session>` | 同時に動く他セッションとの重複防止（24時間） |
| bot 提出 | `... bot submit <name>` | 機械関門を通れば paper へ |
| bot 判定 | `... bot judge <name> promote|fix|wait|demote --by <role>/<model> --reason "..."` | paper 判定役のみ |
| bot 停止 | `... bot stop <name> --reason "..."` | 取り切り・異常時 |
| 損益記録 | `... pnl <bot> <usd> --note "..."` | 本番の実現損益 |
| コスト記録 | `... cost llm|infra <usd> --role <role>` | J から差し引かれる |
| 提案 | `... propose --kind money|key|account|risk --title "..." --body "..."` | 人の採否が要るもの |
| 状態 | `... status` | J・本番 bot・提案・探索の偏り |
| RPC | `http://127.0.0.1:8545/<lane>/<chain>`（lane = live/paper/research） | 直接ノードを叩かない |
| 研究モジュール | `python -m quantdesk.cli onchain` / `research` | 裁定・清算の見積もり、CEX戦略のゲート |
| チェーン台帳 | `python -m quantdesk.agentdesk.chain_ledger earners --days 7` / `markets --days 7` | 清算で稼いでいる主体と、市場ごとの競争の度合い（Aave v3: Ethereum・Arbitrum・Base、Morpho: Ethereum・Base。毎時取り込み） |
