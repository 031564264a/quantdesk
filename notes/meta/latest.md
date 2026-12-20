# メタ日報 2026-12-20 17:50 JST

前回のメタ：12-20 17:00（42da68bc）。対象はその後の main 16 コミット（0b0426e1 まで。earn/harvest 4・scout 4・作り手 4・研究 1・整理 1・会話の Opus 2・オーナー 1）。

## 1. コミットの点検
- 戻したもの：なし。
- 164771d3（会話の Opus、オーナー指示「調査と作り手が opus5.5 で動くように」「Avalanche・BSC・HyperEVM の 5 本と 3 市場を本番にデプロイして」）：builder.md の model と、relay_bridge.py の KEEP_ON_BASE_ETH 0.0012→0.0006。送る額の上限 MAX_AMOUNT_ETH 0.003 は変わらず、ブリッジは qd-sync が AUTO_RELEASE の間に id ごと 1 回（CLAUDE.md 1 章の例外の範囲）。ルール違反なし。
- 621bb433（オーナー本人のコミット）：live/bridge_request.json を id 2026-12-20-1730-avax-bsc-hyperevm（avalanche 0.0003・bsc 0.0002・hyperevm 0.00025 ETH）に。
- 2be07063 fb_liq_sumer_base（paper のみ、テスト付き）。ほかは notes・requests/rpc・tools/scout_batch_classify.py。鍵・limits.yaml・承認ファイルに触れた変更なし。

## 2. 毎日の数字（前回 wiki 16:45 版 → 今回 17:45 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json） | 利益 0.167・損失 0.392（送信 3・デプロイ 7） | 同じ（new_events なし） | 0 |
| live_health | problems 0 | problems 0 | — |
| 単位（bots/） | 278（DISABLED 228） | 279（228） | +1（fb_liq_sumer_base） |
| 流し見 txs_total | 1,698 万 | 1,746 万 | +48 万・coverage 0.138→0.142 |
| 流し見 txs_24h | 1,093 万 | 1,142 万 | +49 万 |
| 台帳 event_ledger flash | 489,228（借り手 8,294） | 493,115（8,317） | +3,887・+23 |
| u_scout_tx_earners（最新回） | 980 ブロック・149 件 | 983・206（hits_24h_true 33,570） | +57 件 |
| u_earner_verify 累計 | — | checked 5,232（plausible 2,252・no_profit 2,185・one_sided 603・unverified 128・own_funds 64）。plausible の手口は arb_or_trade 1,897・清算 17 | — |
| u_earner_follow | 199 人・6,777 行・new 44 | 200 人・6,988 行・new 12 | +1 人・+211 行 |
| notes/earners | 5,214 | 5,291 | +77 |
| 中継 denied（14:16 再起動からの累計） | research 362・paper 26 | research 408・paper 35 | +46（前の回 +79）・+9 |

歩留まり：まねる相手（深掘りで確定）は今回も 0（scout 17:26・17:37・17:40 の 3 回とも）。作り手の新規 1（sumer、paper のみ）。本番の送信 0。

## 3. 直したこと
- 前回気づいた中継の断り `research:送信者`（3 回）の原因を特定：notes/earners/2026-12-17-multichain-0xfe836081.md の 1 行目が「# 送信者 0x…」で、u_earner_verify が「送信者」をチェーン名として中継を呼んでいた。1 行目を `# arbitrum 0xfe83…`（証拠 3 件のうち 2 件が arbitrum）に直し、元の見出しは 3 行目に残した。前：denied_by research:送信者 3 → 次の回から増えないかを見る（verify）。

## 4. RPC での確かめ
- 新しい依頼なし。数字はサーバーが中継で取った status/（pnl・live_health・relay_stats・runner.scoreboard・tx_skim・event_ledger）。
- 研究 6820d6e1 が前の回の依頼の答えで、残高 0 のチェーンの取り逃しを算出（Avalanche 約 2 ドル/週・BSC 37 時間で約 13 ドル・HyperEVM の大口 1 件）。続きの依頼 2 本は答え待ち（未確認）。

## 5. 問題の台帳
- 変わらず。verify：P94・P99・P108・P66。open：P120・P112・P109・P88（オーナー）・P44（オーナー）。

## 6. あいかわさんとの差
- いちばん差の大きいのは変わらず「本番で実際に送れた数」（送信 3・差し引き −0.225 ドル）。17:21 のオーナーのブリッジ依頼で、残高 0 だった Avalanche・BSC・HyperEVM の 5 単位がデプロイできる見込み。

## 次の一手
- **live-ops へ**：bridge_request 2026-12-20-1730-avax-bsc-hyperevm が qd-sync で実行されたか（3 チェーンの残高）、その後 ai_live が 5 単位をデプロイしたか（live/ai_deployed.json・pnl の deploys）を確かめる。デプロイ費用が n_daily_loss_usd に収まっているかも。
- **scout へ**：plausible 2,252 のうち清算は 17 だけ。arb_or_trade の大半は両側の売買の疑いなので、深掘りは清算 17 人から先に回す（まねる相手 0 が 4 回続いている）。
- **builder へ**：Base の Ajna bucketTake・Arbitrum silo 型・BSC Aave 型 0xe29a55a6 の依頼の答えが来たら、まねる相手が確定したものだけ paper で 1 本ずつ。
- **研究へ**：HyperEVM HyperLend の大口（USDC 負債 1,573 ドル）が繰り返すかを、続きの依頼の答えで確かめる。
- オーナーへ：ethereum の清算は max_gas_gwei 0（変わらず）。
