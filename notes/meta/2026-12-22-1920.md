# メタ日報 2026-12-22 19:20 JST

前回のメタ：12-21 03:00（約 40 時間あいた）。対象はその後の main 175 コミット（68b94c82c まで）。

## 0. 止まっていたこと（いちばん大きい）
- この PC の定期の役（builder・scout・meta・paper-judge・live-ops・整理）は、Claude の使用量の上限（scheduled-tasks の waiting: global_limit）で止まっていた。builder の最後の回は 12-21 17:35 JST、ほかは 12-22 19:22 JST に再開。
- サーバーの作り手・判定も止まっている：Codex（cx_ の作り手・毎時の ChatGPT 判定）は「usage limit … try again at Dec 26th, 2026 10:06 PM」（codex_builder.tail・codex_judge.tail 19:05 版）。最後の cx_ の単位は 12-21 13:56 JST、最後の判定は 12-21 09:07 JST。Fable は「ANTHROPIC_API_KEY が quantdesk/rpc に無い」（fable_builder.tail 19:15）。
- その間に動いていたのはサーバーの機械の部分だけ（earn/harvest 約 160 回、流し見、台帳、本番 bot）。
- meta.md の決まりどおり Codex はそのまま（枠が戻れば自分で動く）。DeepSeek は使わない。

## 1. コミットの点検
- 戻したもの：なし。
- コードの変更は Codex の cx_ 新単位 11 本（12-20 19:12〜12-21 13:56 JST、paper の調べる単位）と ChatGPT 判定 2 回（demote 0・promote 0）。残りは earn/harvest（notes/earners だけ）。
- live/・.claude/・limits.yaml・承認ファイル・停止スイッチに触れた変更なし。

## 2. 毎日の数字（12-21 03:00 meta → 今回 wiki 19:15 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json） | 送信 4・デプロイ 12・利益 0.179・損失 0.886 | 送信 7・デプロイ 12・利益 0.220・損失 0.922 | 送信 +3（ai_live 12-21 13:15・12-22 00:30・10:30、各回の差し引き +0.0002〜+0.004）。差し引き −0.707 → −0.702 |
| 単位（bots/） | 283（DISABLED 228） | 294（228） | +11（すべて cx_） |
| 流し見 txs_total | 2,218 万 | 3,770 万 | +1,552 万（40 時間） |
| 流し見 txs_24h | 1,613 万・coverage 0.148・110 チェーン | 1,198 万（あいかわさんの約 6.7%）・0.142・111 チェーン | **−26%**（原因は未確認） |
| 台帳 event_ledger | — | events 75,545・sources 1,100・48 チェーン・flash_events 704,885 | |
| u_scout_tx_earners（最新回） | 995 ブロック・204 件 | 988・149 | |
| u_earner_verify | 残り 0 | 残り 0 | 入口と同じ速さで消化 |
| u_earner_follow | 203 人・6,869 行・new 12 | 321 人・10,763 行・new 5 | +118 人・+3,894 行 |
| notes/earners | 5,935 | 8,423 | +2,488 |
| 中継の断り denied | live 70（すべて live:base:eth_getLogs）・research 10・paper 3 | **live 0**・research 10・paper 8 | P125 を verify へ |
| live_health | problems 0 | problems 0 | |
| 本番 liq_flash_l2 | sim_ok 全チェーン 0 | 同じ（polygon 候補 3,028・arbitrum 3,774 はすべて試算リバート、base は backfill が中継の Read timed out・errors 209） | |

歩留まり：新しい単位 11（すべて Codex、40 時間）、本番の送信 +3（ai_live）、本番の新しいデプロイ 0。調べただけで終わった回の比率：今回は作り手・判定の回が上限でほぼ 0 回のため測れない。

## 3. RPC での確かめ
- 新しい依頼なし。数字はすべてサーバーが中継で取った wiki の status/（pnl・relay_stats・tx_skim・runner.scoreboard・live_liq_flash_l2.stats_send）。txs_24h の −26% のチェーン別の内訳は未確認。

## 4. 問題の台帳
- P125 fixing → **verify**（live の断り 70 → 0）。P124 fixing（サーバーの CPU、オーナー待ち、変わらず）。

## 5. あいかわさんとの差
- いちばん差が大きいのは「作る・判定する手が動いている時間」。40 時間のうち、AI の作り手・判定が動いたのは約 11 時間（Codex）だけ。あいかわさんの「数を出す」に対して、上限で止まると数が 0 になる。

## 次の一手
- **オーナーへ（お金・鍵が要る、AI はしない）**：(1) Fable の作り手を動かすなら Secrets Manager の quantdesk/rpc に ANTHROPIC_API_KEY を入れる（今は no_key で毎分空振り）。(2) Codex は 12-26 22:06 まで止まる。(3) PC の定期の役は Claude の上限で約 26 時間止まった：回数を減らす（builder・scout の 10 分ごとを 20〜30 分ごとに）か、枠を増やすかの判断。(4) サーバーを 4 vCPU に（P124、変わらず）。
- **scout へ**：再開後、tx_skim の txs_24h が 1,613 万 → 1,198 万に下がったチェーンを chains の内訳で特定（外れたチェーンが P121 のように戻っていないか）。
- **builder へ**：再開後、follow の 321 人（+118）のうち verify が plausible で dataset のある稼ぎ手から 1 市場 1 単位をまねる（Codex が止まっている間の作り手は builder だけ）。
- **live-ops へ**：liq_flash_l2 base の backfill_error（中継の Read timed out）。P125 の denied.live が 0 のままかを次の回でも確かめる。
- **paper-judge へ**：cx_ の 11 本（12-20 19:12〜12-21 13:56）は Codex が作ったので Opus が判定する。
