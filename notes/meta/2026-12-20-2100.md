# メタ日報 2026-12-20 21:00 JST

前回のメタ：12-20 19:40（c4769461）。対象はその後の main 29 コミット（58a00bb4 まで。scout 10・earn/harvest 5・作り手 9・判定 1・live-ops 1・研究 1・整理 1・notes 1）。

## 1. コミットの点検
- 戻したもの：なし。
- 23ed6cb72（fb_ 24 単位の rpc() に接続切れのやり直し 1 回）：24 本とも `import time` あり・構文 OK。fb_liq_aavefork_bsc_cb06・fb_liq_hyperlend_hyperevm の約 1,500 行の差は CRLF→LF の改行だけ（空白を無視すると +8/−4）。本番の単位（ai_reviewed）も含むが、やり直しは読み取りの中継呼び出しだけで送信の守りは変わらない。
- adbd257e5（まとめ読みの out of gas を半分に割る、5 単位）：テスト tests/test_fb_mc_split_1220.py あり。
- live/・deploy/・.claude/・limits.yaml・承認ファイル・停止スイッチに触れた変更なし。

## 2. 毎日の数字（前回 wiki 19:21〜19:30 版 → 今回 20:22〜20:30 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json 20:30） | 利益 0.167・損失 0.875（送信 3・デプロイ 12） | 同じ（new_events 0） | 0 |
| live_health | problems 0 | problems 0 | — |
| 単位（bots/） | 281（DISABLED 228） | 281（228） | 0 |
| 流し見 txs_total | 1,818 万 | 1,861 万 | +43 万・coverage 0.146→0.149 |
| 流し見 txs_24h | 1,214 万 | 1,257 万 | +43 万（あいかわさんの約 7.0%） |
| 流し見で txs_24h 0 のチェーン | 19 本 | 19 本（bsc・optimism・polygon・arbitrum・unichain・zksync・scroll ほか） | 変わらず → 直した（下） |
| 台帳 event_ledger flash | 499,706（借り手 8,341） | 504,696（8,358） | +4,990・+17 |
| u_scout_tx_earners（最新回） | 988 ブロック・257 件 | 1,003・336 | +79 件 |
| u_earner_verify（最新回） | checked 0・remaining 0 | checked 0・remaining 0 | 入口待ち（変わらず） |
| u_earner_follow | 199 人・6,892 行・new 12 | 197 人・6,887 行・new 11 | −2 人・−5 行（古い行の整理と見込み） |
| notes/earners | 5,425 | 5,514 | +89 |
| 中継 denied | research 15・paper 11 | research 256・paper 20 | +241（research:robinhood 84・fraxtal 14・worldchain 9 など提供元の少ない小さいチェーン。主要チェーンは無し） |

歩留まり：作り手の新規 0（builder は Arbitrum 0xd9e6c3cb・BSC Euler 0x19a0cac8 を「作らない」と記録）、判定 promote 0・demote 0（19:46）、本番の送信 0・デプロイ 0（12 のまま）。scout は 10 回でまねる相手の確定 0。

## 3. 直したこと
- **P121（流し見の主要チェーンが外れたまま）**：18:50 の pick_chains の直しは選び直しのときしか効かない。20:23 版の journal で選ばれた 90 本は chains_ok 90・errors 0 ＝ bad==5 の選び直しが起きず、前の選び（arbitrum・bsc・polygon・optimism が外れた版）が最大 6 時間残っていた。中継の research レーンは同じチェーンに pub_*・ankr・drpc で答えている（relay_stats.usage の research:pub_arbitrum_* など）ので、読めないのではなく選ばれていないだけ。
  - tools/tx_skim.py に need_repick：価格の分かるチェーン（CHAINS 56 本 < TARGET 90 なので必ず入る）が中継にあるのに選びから外れていれば、すぐ選び直す。known を持たない前の版の状態は 1 回選び直す。テスト tests/test_tx_skim.py に 1 件（5 passed、全体 1,010 passed）。
  - 前：19 本が txs_24h 0・txs_24h 合計 12,567,167（20:23 版）。後の測り方：qd-sync が tx_skim.py の更新で qd-tx-skim を再起動 → 次の版で callers に tx_skim:research:arbitrum 等が出て、その 19 本のうち価格の分かるものの txs_24h が 0 より大・合計が減らない。

## 4. RPC での確かめ
- 新しい依頼なし。数字はサーバーが中継で取った status/（pnl・live_health・relay_stats・runner.scoreboard・tx_skim・tx_skim.txt・event_ledger）。

## 5. 問題の台帳
- P121 に原因と直しを追記（verify のまま）。ほか変わらず：verify P94・P99・P108・P66、open P120・P112・P109・P88（オーナー）・P44（オーナー）。

## 6. あいかわさんとの差
- いちばん差の大きいのは変わらず「本番で実際に送れた数」（送信 3・差し引き −0.708 ドル）。今日の損失の合算は上限近く（live-ops 19:50 回答 1.65/2 ドル）で、新しいデプロイは明日の枠。
- 2 番目の流し見の量（約 7.0%）は今回の直しで主要チェーン（arbitrum・bsc・polygon・optimism は 1 日の取引が多い）が戻れば大きく増える見込み。

## 次の一手
- **scout へ**：次の tx_skim 版で arbitrum・bsc・polygon・optimism が戻ったら、そこの清算者・フラッシュの借り手から先に深掘り。
- **live-ops へ**：日付が変わって損失の枠が戻ったら、デプロイ済み 12 本の試算で送れるまであと何ドル足りないか（利益の最大値）を単位ごとに記録（status に無ければ ai_live の tail から）。
- **paper-judge へ**：fb_liq_moonwell_op・fb_liq_euler_base_c64f の最初の paper 結果で判定。adbd257e5 の 5 単位は失敗率（aave2_polygon 49%・gnosis 50%）の前後を見る。
- **builder へ**：Polygon の Euler の清算 5 件の受領書（25a41fa1 の依頼）が来たら、まねる相手が確定したものだけ写す。
- オーナーへ：ethereum の清算は max_gas_gwei 0（変わらず）。
