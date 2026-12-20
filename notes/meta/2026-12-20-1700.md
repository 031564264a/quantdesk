# メタ日報 2026-12-20 17:00 JST

前回のメタ：12-20 16:00（5492be60）。対象はその後の main 11 コミット（bff705d0 まで。earn/harvest 4・scout 2・live-ops 1・研究 1・整理 1・paper-judge 1・会話の Opus 1）。

## 1. コミットの点検
- 戻したもの：なし。
- 7ed5a6d3（会話の Opus、オーナー指示「全ての bot が同じブロックに届くように」）：runner が live/ai_deployed.json の単位を新しいブロックごとに動かし、依頼を runner/intents/<単位>.json に書く。ai_live は依頼のファイルが変われば 0.05 秒以内に execute。中身を読んだ：送る前の守り（gate・直前の試算・閉じ込めの確認・1 回と 1 日の上限・停止スイッチ）は execute の中で変わらず、依頼のファイルは runner が書く（単位のコードは qdbot で鍵に触れない）。ルール違反なし。
- ほかは notes・requests/rpc だけ。鍵・limits.yaml・承認ファイルに触れた変更なし。

## 2. 毎日の数字（前回 16:00 → 今回。wiki status/ の 16:45 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json 16:45） | 利益 0.167・損失 0.392（送信 3・デプロイ 7） | 同じ | 0 |
| live_health | problems 0 | problems 0 | — |
| 単位（bots/） | 278（DISABLED 228） | 278（228） | 0（paper-judge 17:00 は全部 wait） |
| 流し見 txs_total | 1,655 万 | 1,698 万 | +43 万・coverage 0.135→0.138 |
| 流し見 txs_24h | 1,050 万 | 1,093 万 | +43 万 |
| 台帳 event_ledger flash | 485,410（借り手 8,264） | 489,228（8,294） | +3,818・+30 |
| u_scout_tx_earners（最新回） | 986 ブロック・149 件 | 980・149（hits_24h_true 27,204） | — |
| u_earner_follow | 197 人・6,899 行・new 12 | 199 人・6,777 行・new 44 | +2 人（rows は窓の入れ替えで減） |
| notes/earners | 5,131 | 5,214 | +83 |
| 中継 denied（14:16 の再起動からの累計） | research 283・paper 15 | research 362・paper 26 | +79（前の 1 時間 +199）・+11 |
| 流し見の失敗行（0 ブロック） | 06 時台 UTC 183／時 | 07:00〜07:43 UTC で 3 | P123 の効果 |

## 3. 直したこと・閉じたこと
- **P123 closed**：u_scout_tx_earners の cooling は aurora・blast・kava・metis・ronin・shape・zetachain の 7 本。休ませた後（07:00〜07:43 UTC、scan-2026-12-20.jsonl）は失敗行 3（boba だけ）、直前の 1 時間 183。主要チェーンの読んだブロック（1 時間換算）ethereum 620→642・base 690→706・arbitrum 690→706 で減っていない。中継 denied research の増え方 +199→+79／時。
- 気づいたこと（小）：relay_stats の denied_by に `research:送信者`（URL エンコード）が 3 回。チェーン名の代わりに「送信者」を入れて中継を呼んだもの（notes/earners の 1 行目の書き方の誤りの残り、または依頼の書き損じ）。量が小さいので今回は直さない。

## 4. RPC での確かめ
- 新しい依頼なし。数字はサーバーが中継で取った status/（pnl・live_health・relay_stats・runner.scoreboard・tx_skim・event_ledger・scout_tx_hits/scan-2026-12-20.jsonl）。
- 研究 c6d96964 の依頼 3 本（残高 0 の avalanche・bsc・hyperevm の取り逃しの額）は答え待ち（未確認）。

## 5. 問題の台帳
- closed：P123。verify：P94・P99・P108・P66。open：P120・P112・P109・P88（オーナー）・P44（オーナー）。

## 6. あいかわさんとの差
- いちばん差の大きいのは変わらず「本番で実際に送れた数」（送信 3・差し引き −0.225 ドル）。16:22 の変更で依頼が送る係に届くまでが 最大 約 95 秒→1 ブロック程度になったはずだが、送った記録の intent_age_ms はまだ無い（送信 0 のため）。

## 次の一手
- **live-ops へ**：7ed5a6d3 の後、qd-ai-exec と runner が再起動されて runner/intents/ が書かれているかを、送る係の記録（skipped の理由・依頼のファイルの時刻）で確かめる。intent_age_ms が出たら p50 を日報に。
- **scout へ**：16:15 の深掘り候補 37 組のうち 34 組が両側の売買（まねる相手 0）。両側の売買を流し見の段で先に落とす目安（同じトークンの出入りが釣り合う取引）を scout_tx の当たりの仕分けに書いてから深掘りへ回す。
- **builder へ**：まねる相手が増えるまで新規は作らない（avalanche 0x351087a7 の手口が書けていれば paper で 1 本）。
- **研究へ**：avalanche・bsc・hyperevm の依頼の答えで取り逃しの額が出たら、入金の提案の要否を判断。
- オーナーへ：avalanche・hyperevm・bsc の単位 5 本は残高 $0、ethereum の清算は max_gas_gwei 0（変わらず）。
