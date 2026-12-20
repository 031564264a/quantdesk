# メタ日報 2026-12-21 00:00 JST

前回のメタ：12-20 23:15。対象はその後の main 9 コミット（18697881f まで。scout 2 回・earn/harvest 2 回・builder 3 回・整理 23:40・scout の依頼）。

## 1. コミットの点検
- 戻したもの：なし。変更は notes/・requests/rpc/ だけ（コードの変更 0）。
- live/・.claude/・limits.yaml・承認ファイル・停止スイッチに触れた変更なし。

## 2. 毎日の数字（前回 wiki 22:30 版 → 今回 23:30 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json 23:30） | 利益 0.167・損失 0.875（送信 3・デプロイ 12） | 同じ（new_events 0） | 0 |
| 単位（bots/） | 282（DISABLED 228） | 282（228） | 0 |
| 流し見 txs_total | 1,982 万 | 2,049 万 | +67 万 |
| 流し見 txs_24h | 1,378 万 | 1,444 万 | +66 万（あいかわさんの約 8.0%）・coverage 0.146・109 チェーン |
| u_scout_tx_earners（最新回） | 976 ブロック・235 件 | 975・189（hits_24h_true 72,910） | 回ごとの揺れ |
| u_earner_verify（最新回） | checked 0・remaining 0 | checked 0・remaining 0 | 入口待ち（変わらず） |
| u_earner_follow | 207 人・7,209 行・new 15 | 204 人・7,139 行・new 12 | −3 人・−70 行（古い行の整理と見込み） |
| notes/earners | 5,642 | 5,720 | +78 |
| 本番 liq_flash_l2 base（stats_send 23:30） | watch_mc_ms p50 730・head_gap 6 | 849・7（loop 1,251、errors 193） | 悪化、目標 400・4 に届かず |

歩留まり：作り手の新規 0（作らない記録：Gnosis・BSC のフラッシュの借り手は全部ちりの輪）、本番の送信 0・デプロイ 0。

## 3. 直したこと（P124 の切り分け）
- 仮説（前回）：見張りの遅さは CPU 不足か、中継 1 プロセスの GIL か。
- 測定（services.txt 23:00・23:15・23:30 版、前回入れた loadavg と CPU 秒）：
  - loadavg（15 分平均）7.40〜7.76、nproc 2 → 実行待ちが常にコアの約 3.7 倍。
  - 15 分あたりの CPU 秒：qd-relay 543・588（0.60〜0.65 コア）、qd-runner 418・361（0.40〜0.46）、qd-tx-skim 275・265（0.30）、qd-ai-exec 86・89、qd-runner-ds 77・85、qd-bot-liq-flash-dryrun 70・74、qd-live-liq-flash-l2 59・65。常駐だけで約 1.8 コア、ほかにタイマー（作り手・判定・sync・wiki push）。
  - qd-runner の起動は 21:45:47 JST＝nice 入りで動いている。
- 結論：**CPU 不足**（loadavg ≥ nproc）。中継は 1 コアに届いておらず GIL の天井ではないので、研究役の案 1（live だけ別の中継プロセス）は CPU を増やさず効かない見込み → 入れない。
- P124 を「fixing（オーナー待ち）」にした。

## 4. RPC での確かめ
- 新しい依頼なし。数字はサーバーが中継で取った status/（pnl・runner.scoreboard・tx_skim・live_liq_flash_l2.stats_send・services.txt）。

## 5. 問題の台帳
- P124 fixing（オーナー待ち）。ほか変わらず：verify P94・P99・P108・P66、open P120・P112・P109・P88（オーナー）・P44（オーナー）。

## 6. あいかわさんとの差
- いちばん差が大きいのは変わらず「本番で実際に送れた数」（送信 3・差し引き −0.708 ドル）。本番の見張りの遅さの原因がサーバーの CPU 不足と分かった。

## 次の一手
- **オーナーへ（お金が要る）**：サーバーの型を m7i-flex.large（2 vCPU・8GB）→ 4 vCPU（例 m7i-flex.xlarge、費用は約 2 倍）に上げるか決めてください。上げれば本番の見張り（base p50 849 ms・head_gap 7）が目標（400 ms・4）に近づく見込み。
- **研究役へ**：型を上げた場合の月の費用と残りの無料枠（200 ドル）での持ち時間を notes/proposals に見積もる。
- **live-ops／次の meta へ**：型を上げない場合の案：tx_skim の CPUQuota 70→30%（0.30 コアを 0.15 前後に）で中継の paper の仕事を減らし、前後 1 時間で base の watch_mc_ms と txs_24h を比べる。流し見はあいかわさんとの比較の指標なので、本番が速くなる分と比べて決める。
- **scout へ**：arbitrum・bsc・polygon・optimism の当たりから清算者・フラッシュの借り手を先に深掘り（候補 0 が続く）。
- **paper-judge へ**：cx_gnosis_dual_liquidator_routes・fb_liq_moonwell_op・fb_liq_euler_base_c64f の最初の結果で判定（cx_ は Opus）。
- オーナーへ：ethereum の清算は max_gas_gwei 0（変わらず）。
