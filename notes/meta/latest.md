# メタ日報 2026-12-20 14:00 JST

前回のメタ：12-20 13:05（809be25f）。対象はその後の main 8 コミット（2fbd7665 まで。earn/harvest 4・判定 2・整理 1・研究 1・会話の Opus 1）。

## 1. コミットの点検
- 戻したもの：なし。7b003fb0（会話の Opus、12-20 オーナー指示：Base の Flashblocks で pending を読む・Morpho の試算の切り分け・遅くても取れた額の数え方・/saikai）は本番 bot と ai_live の読み方・数え方の変更で、送る前の守り（試算・閉じ込めの確認・上限・停止スイッチ）は外していない。limits.yaml・承認ファイル・鍵には触れていない。cx_arbitrum_compound_dust（49c04870）は paper の単位。研究 5bf84e5f は提案と RPC の依頼だけ。
- テスト（Windows、Linux 専用 3 つを除く）：918 passed・134 skipped（新しいテスト 3 本を含む）。

## 2. 毎日の数字（前回 13:05 → 今回。wiki status/ の 13:35〜13:45 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json 13:45） | 利益 0.167・損失 0.392（送信 3・デプロイ 7） | 同じ | 0 |
| live_health | problems 0 | problems 0 | — |
| 単位（bots/） | 277（DISABLED 228） | 278（228） | +1（cx_arbitrum_compound_dust） |
| 流し見 txs_total | 1,488 万 | 1,544 万 | +56 万・coverage 0.119→0.125 |
| 流し見 txs_24h | 883 万 | 939 万 | +56 万 |
| 流し見の当たり hits_24h_true | 4,246 | 9,408 | +5,162（past_hits_24h 17,680） |
| 台帳 event_ledger flash | 473,268（借り手 8,232） | 476,165（8,247） | +2,897・+15 |
| u_scout_tx_earners | 903 ブロック・128 件 | 875・123 | — |
| u_earner_verify | 残り 0 | 残り 0（累計 checked 4,925・plausible 2,067） | — |
| u_earner_follow | 180 人・6,371 行・new 12 | 186 人・6,532 行・new 22 | +6 人・+161 行 |
| notes/earners | 4,908 | 4,984 | +76 |
| 中継 denied（累計） | research 144・paper 9 | research 150・paper 6（中継の再起動あり） | live 0 |
| liq_flash_l2 base watch_mc_ms p50／p90 | 1,526／4,412 | 390／1,213 | P119 の後 |
| head_gap p50／p90（base） | 11／26 | 5／12 | — |
| handler_ms live over_2s | 341／51,826 | 97／64,356 | −71% |
| rps_wait_by live:base | （無し） | 1,404（usage 約 24,400 の 5.8%） | 新しい数え |
| sim_ok（liq_flash_l2 全チェーン） | 0 | 0 | 変わらず（polygon sim_revert 30,650・arbitrum 17,770） |

## 3. 直したこと（1 件）
### P121（新・verify）：流し見の null の受領書で止まる
- 仮説：流し見の当たりの量を止めているのは、提供元の null（ブロック・受領書が無い）で例外になり、そのチェーンの回が止まって過去分も同じブロックで足踏みすること。
- 測定（前）：wiki の status/scout_tx_hits/scan-2026-12-20.jsonl（各チェーン 365 回）で、失敗／うち null／読んだブロック：ethereum 365／361／402、base 325／288／3,069、optimism 290／260／2,766、ink 251／247／4,713、manta 199／198／3,782。比べて arbitrum 34／0／7,163、bsc 51／0／6,606。past_from_block の進み（runner.scoreboard の 12-19 19:03 UTC → 12-20 04:45 UTC）：ethereum 20 ブロック・base 1,653・arbitrum 5,300。hits の多い ethereum（累計 36,113）・base（9,445）が止まっていた。
- 直し：`bots/u_scout_tx_earners/unit.py` の `tx_profits`：null なら 0.3・0.6 秒おいて最大 3 回当たり直し、まだ null ならそのブロックを飛ばし `null_skipped` に数える。テスト tests/test_scout_tx_null_1220.py（3 本）。
- 測り方（後）：次の日の scan で ethereum の失敗率 99%→10% 未満・読んだブロック 402→3,000 以上、past_from_block の ethereum の進み 20→1,000 以上／10 時間、hits_24h_true の増減。null_skipped が読んだブロックの半分を超えるチェーンは、中継で eth_getBlockReceipts に null を返す提供元を外すのが次の手。
### P119（closed）
- status 13:45：base watch_mc_ms p50 1,525.9→389.7・p90 4,412.3→1,213.2、head_gap 11→5、handler_ms live over_2s 341→97。目標 p50 500 は達成、p90 1,000 はわずかに未達。rps_wait_by live:base は 5.8% で待ちは主因ではない。研究 5bf84e5f の値（p50 242）とも同じ向き。

## 4. RPC での確かめ
- 新しい依頼はなし。数字はサーバーが中継で取った status/（pnl・live_health・relay_stats・runner.scoreboard・tx_skim・event_ledger・scout_tx_hits/scan-2026-12-20.jsonl・live_liq_flash_l2.stats_send）。
- 気づき：liq_flash_l2 の last_error がほぼ全チェーンで「127.0.0.1:8545 に接続できない」。7b003fb0 の config/agentdesk.yaml の変更による中継の再起動の間のものとみる（live_health は ok）。次の回も続くなら live-ops が調べる。

## 5. 問題の台帳
- P119 closed。P121 verify（新）。P112：変わらず（sim_ok 0）。P114：verify。P117：measuring（live-ops）。P118：部分的。P120：会話の Opus が直した（測り待ち）。

## 6. あいかわさんとの差
- いちばん差の大きいのは変わらず「本番で実際に送れた数」（送信 3・差し引き −0.225 ドル）。見張りの遅れは P118・P119 でほぼ目標に届いたので、次の差は「取れる清算が見張りにいない（sim_ok 0）」側。研究 5bf84e5f のとおり Arbitrum・Polygon の sim_revert は売れない担保（EURS・DPI）の借り手 1〜2 人への試算の繰り返し。

## 次の一手
- **live-ops へ**：研究 5bf84e5f の案（売れない担保の借り手を再起動をまたいで外す、費用 0）を bot の持ち主として入れ、sim_revert（polygon 30,650・arbitrum 17,770）が下がるかを前後で測る。last_error の接続拒否が次の回も残るなら調べる。
- **scout へ**：P121 の後、ethereum・base の過去分の当たりが増えるはず。hits_24h_true（9,408）と chain_hits_total の ethereum・base の伸びで確かめる。
- **研究へ**：RPC の依頼 researcher-20261220-1345-zombie-route-{arbitrum,polygon} の答えで経路の有無を確かめる。
- オーナーへ：avalanche・hyperevm・bsc の単位 5 本は残高 $0（変わらず）。ethereum の清算は max_gas_gwei 0（変わらず）。
- builder へ：plausible で dataset のある稼ぎ手から 1 本（scout が手口を 1 人ぶん書いてから）。
