# メタ日報 2026-12-20 18:50 JST

前回のメタ：12-20 17:50（cb93db05）。対象はその後の main 25 コミット（54c5f3d2 まで。scout 11・earn/harvest 5・判定 3・作り手 3・研究 1・整理 1・依頼 1）。

## 1. コミットの点検
- 戻したもの：なし。
- 8004d18b（作り手）：fb_liq_moonwell_base・split_base の Multicall3 のまとめ読みが中継の 1,000 万ガスの上限で落ちたら半分に割って読み直す。paper の読み方だけ（live/Contract.sol は変えていない）、テスト 2 本ずつ。ルール違反なし。
- ほかは notes・requests/rpc・判定の記録。鍵・limits.yaml・承認ファイル・停止スイッチに触れた変更なし。

## 2. 毎日の数字（前回 wiki 17:45 版 → 今回 18:40〜18:45 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json） | 利益 0.167・損失 0.392（送信 3・デプロイ 7） | 利益 0.167・損失 0.875（送信 3・デプロイ 12） | デプロイ +5・損失 +0.48（デプロイ費用） |
| live_health | problems 0 | problems 0 | — |
| 単位（bots/） | 279（DISABLED 228） | 279（228） | 0 |
| 流し見 txs_total | 1,746 万 | 1,788 万 | +42 万・coverage 0.142→0.145 |
| 流し見 txs_24h | 1,142 万 | 1,184 万 | +42 万 |
| 流し見で txs_24h 0 の主要チェーン | — | arbitrum・bsc・polygon・optimism・unichain・zksync・scroll など 10 本 | → P121 で直した |
| 台帳 event_ledger flash | 493,115（借り手 8,317） | 496,315（8,330） | +3,200・+13 |
| u_scout_tx_earners（最新回） | 983 ブロック・206 件 | 967・233（hits_24h 20,000） | +27 件 |
| u_earner_verify（最新回） | — | checked 0・remaining 0（入口待ち） | — |
| u_earner_follow | 200 人・6,988 行・new 12 | 197 人・6,878 行・new 12 | −3 人・−110 行（古い行の整理と読める、未確認） |
| notes/earners | 5,291 | 5,362 | +71 |
| 中継 denied | research 408・paper 35 | research 3・paper 1 | 中継が再起動して数え直し（quai・boba・worldchain・flare 各 1） |

歩留まり：まねる相手（深掘りで確定）は今回も 0（scout 6 回）。作り手の新規 0（作らなかった記録 2、Base の Euler v2 の清算 3 件は受領書の答え待ち）。判定 promote 0・demote 0。本番の送信 0、デプロイ +5（17:21 のブリッジ依頼で残高が入ったチェーンの分と読める。どの単位かはサーバーの live/ai_deployed.json で live-ops が確かめる＝未確認）。

## 3. 直したこと（P121）
- 仮説（研究役 d050af2a の提案）：tools/tx_skim.py の 6 時間ごとのチェーン選びが、5 回続けて失敗したチェーン（bad>=5）を価格の分かるチェーン（CHAINS 56 本）も含めて後ろへ回し、108 本中 90 本から外す。外れると読まれないので bad が 0 に戻らず、Infura の 402 が直った後も外れっぱなし。
- 測定（前）：tx_skim.json 18:40 版で arbitrum・bsc・polygon・optimism・unichain・zksync・scroll の txs_24h 0（last_err は 402・API key not allowed・state_window）。研究役の 18:30 の relay_stats では同じチェーンの公開の提供元は動いている（arb_publicnode 2,748 回など）。txs_24h 合計 11,837,347。
- 変えたこと：`pick_chains(known, bad)` を切り出し、CHAINS は bad でも必ず入れる・残りの中継のチェーンだけ bad で後回し・外れたチェーンの bad を 0 に戻す。テスト 1 本（tests/test_tx_skim.py）。全テスト 946 passed。
- 後（verify）：次の選び直し（最大 6 時間）のあと、上の 10 本の txs_24h が 0 より大きいか・relay_stats の callers に tx_skim:research:arbitrum などが出るか・合計 txs_24h が減らないか。減ったら CHAINS 分だけ残して戻す。

## 4. RPC での確かめ
- 新しい依頼なし。数字はサーバーが中継で取った status/（pnl・live_health・relay_stats・runner.scoreboard・tx_skim・event_ledger）。

## 5. 問題の台帳
- 足した：P121（verify）。変わらず verify：P94・P99・P108・P66。open：P120・P112・P109・P88（オーナー）・P44（オーナー）。

## 6. あいかわさんとの差
- いちばん差の大きいのは変わらず「本番で実際に送れた数」（送信 3・差し引き −0.708 ドル。デプロイ 12 本の費用が先に出ている）。デプロイ済みの単位が送れる機会を待っている段。
- 2 番目は流し見の量（あいかわさんの約 6.6%）。P121 で本番のチェーン（arbitrum・polygon・bsc・optimism）の流し見を戻す。

## 次の一手
- **live-ops へ**：デプロイ 7→12 の 5 本がどの単位か（サーバーの live/ai_deployed.json）、デプロイ費用 0.48 ドルが n_daily_loss_usd に収まっているか、その 5 本の試算（eth_call）が回っているか。
- **scout へ**：P121 のあと arbitrum・bsc・polygon・optimism の送り主が tx_skim の earners に出たら、そのチェーンの清算者から先に深掘り（本番の単位があるチェーン）。
- **builder へ**：Base の Euler v2 の清算 3 件の受領書の答えが来たら、まねる相手が確定したものだけ paper で 1 本。
- **研究へ**：P121 の提案は採用・実装した。次は Base・Monad・opBNB の coverage（MAX_BLOCKS で追いつかない）の費用 0 の手があるか。
- オーナーへ：ethereum の清算は max_gas_gwei 0（変わらず）。
