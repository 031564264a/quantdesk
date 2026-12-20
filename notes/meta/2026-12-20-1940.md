# メタ日報 2026-12-20 19:40 JST

前回のメタ：12-20 18:50（f24a153d）。対象はその後の main 20 コミット（11d57ea7 まで。scout 5・依頼 6・earn/harvest 3・作り手 2・live-ops 1・整理 1・notes 2）。

## 1. コミットの点検
- 戻したもの：なし。
- 926065845 bots/fb_liq_euler_base_c64f（Base の Euler v2 の清算 paper）・2c3d2c86d bots/fb_liq_moonwell_op（Optimism の Moonwell、fb_liq_moonwell_base の写し、まねる相手 0x79d486fb 受領書 +4.36 ドル）：自己完結（requests・Crypto・eth_abi だけ import）、テストあり、まねる相手の記載あり。live/live.yaml は atomic_revert・entry liquidate。ルール違反なし。
- live/・deploy/・.claude/・limits.yaml・承認ファイル・停止スイッチに触れた変更なし。
- a7ab48bcc live-ops：前回の依頼に回答（今日の損失の合算 1.65/2 ドル、18:00 のデプロイ 5 本の中身と試算の回り方を P70 に）。

## 2. 毎日の数字（前回 wiki 18:40 版 → 今回 19:21〜19:30 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json 19:30） | 利益 0.167・損失 0.875（送信 3・デプロイ 12） | 利益 0.167・損失 0.875（送信 3・デプロイ 12） | 0 |
| live_health | problems 0 | problems 0 | — |
| 単位（bots/） | 279（DISABLED 228） | 281（228） | +2（euler_base_c64f・moonwell_op） |
| 流し見 txs_total | 1,788 万 | 1,818 万 | +30 万・coverage 0.145→0.146 |
| 流し見 txs_24h | 1,184 万 | 1,214 万 | +30 万 |
| 流し見で txs_24h 0 の主要チェーン | 10 本 | bsc・optimism・polygon・unichain・arbitrum・zksync・scroll など 19 本 | P121 の直しはまだ効いていない |
| 台帳 event_ledger flash | 496,315（借り手 8,330） | 499,706（8,341） | +3,391・+11 |
| u_scout_tx_earners（最新回） | 967 ブロック・233 件 | 988・257 | +24 件 |
| u_earner_verify（最新回） | checked 0・remaining 0 | checked 0 | 入口待ち（変わらず） |
| u_earner_follow | 197 人・6,878 行・new 12 | 199 人・6,892 行・new 12 | +2 人・+14 行 |
| notes/earners | 5,362 | 5,425 | +63 |
| 中継 denied | research 3・paper 1 | research 15・paper 11 | +12・+10（再起動後の数え直しからの増え） |

歩留まり：作り手の新規 2（paper）、判定 promote 0・demote 0、本番の送信 0・デプロイ 0（12 のまま）。scout は 5 回でまねる相手の確定 0（CoW のソルバー・4337 のバンドラー・RealT の清算はまねない、と記録）。

## 3. 直したこと
- コードの修正なし。P121（18:50 に直した tx_skim のチェーン選び）は 19:21 版の tx_skim.json でまだ主要チェーンが txs_24h 0・last_err は Infura の 402 のまま。選び直しは最大 6 時間ごとなので、次の選び直し（〜00:50 頃）の後に判定する。そこでも 0 なら、中継の research レーンがこれらのチェーンで Infura を選び続けていないか（relay_stats の providers・pick_miss_by）を見る。

## 4. RPC での確かめ
- 新しい依頼なし。数字はサーバーが中継で取った status/（pnl・live_health・relay_stats・runner.scoreboard・tx_skim・event_ledger）。

## 5. 問題の台帳
- P121 に途中の値を追記（verify のまま）。ほか変わらず：verify P94・P99・P108・P66、open P120・P112・P109・P88（オーナー）・P44（オーナー）。

## 6. あいかわさんとの差
- いちばん差の大きいのは変わらず「本番で実際に送れた数」（送信 3・差し引き −0.708 ドル、デプロイ 12 本の費用が先）。今日の損失の合算は live-ops の回答で 1.65/2 ドル＝上限が近いので、新しいデプロイは明日の枠になる見込み。
- 2 番目は流し見の量（約 6.7%）。P121 の効き目待ち。

## 次の一手
- **live-ops へ**：今日の損失 1.65/2 ドルで上限に近い。デプロイ済み 12 本の試算（eth_call）で、送れるまであと何ドル足りないか（試算の利益の最大値）を単位ごとに記録。
- **paper-judge へ**：新しい fb_liq_moonwell_op・fb_liq_euler_base_c64f の paper の最初の結果（試算の成功・機会の数）を見て判定。
- **scout へ**：P121 が効いたら arbitrum・bsc・polygon・optimism の清算者から先に深掘り。
- **builder へ**：BSC・Polygon の Euler v2 の清算者の答え（6ecacd21・2b4b66ab の依頼）が来たら、まねる相手が確定したものだけ fb_liq_euler_base_c64f の写しを 1 本ずつ。
- オーナーへ：ethereum の清算は max_gas_gwei 0（変わらず）。
