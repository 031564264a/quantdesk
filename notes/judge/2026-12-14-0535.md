# 判定 2026-12-14 05:35 JST（Opus・判定役、初回）

データ：wiki status/（最終更新 05:15 JST）、main 6246b0a。前回の判定ファイルは無し（初回）。比較は DeepSeek 判定（status/deepseek_judge.json）と notes 00:40〜03:03。

## DeepSeek の単位
- bots/ds_* は 0 件。status/runner_ds.scoreboard.json・deepseek_builder.tail.jsonl も未生成（builder は 05:40 が初回の見込み）。A の検査対象なし。

## promote：なし
条件（推定純益プラスの機会が別々の日に5回以上・先を越され半分未満・実際の値で確認済み）を満たす単位は無い。

## 既存の単位（前の値→今の値）
| 単位 | 判定 | 根拠 |
|---|---|---|
| keeper_paper_beefy | fix | scoreboard の est_net 175.66ドル・positive 5 は試算導入前の callReward() の値で無効。試算後 base sim_ratio 0.00023（suspect 11）、最良は Optimism +0.03ドル・BSC -0.14ドル。直し方：試算（eth_simulateV1）が通らない・ratio<0.5 の shot を positive に数えない／scoreboard の totals を試算導入時点でリセット。DeepSeek 判定の promote（114ドル）→ 取り消し。 |
| liq_paper_aave | wait | arbitrum・polygon の positive_open 各1（23.87・59.38ドル）は notes 01:50 で実行不可と確認済みの2件。他チェーンは 05:09 頃の中継停止で Max retries（不具合でなく中継）。arbitrum に 413 Payload Too Large → getLogs の範囲を縮める要。 |
| liq_paper_morpho | wait | Ethereum の shot 20 は全て不良債権、est_net_open -54ドル。L2 は shot 0。Ethereum は本番対象外。 |
| liq_paper_morpho_hilif | wait | shot 0。Robinhood で「no capacity for lane paper」（中継の容量）。 |
| liq_paper_euler | wait | EVC イベント名の修正後、base の口座 3・shot 0。修正後のデータが数時間分しかない。 |
| liq_window_gold / liq_monitor_eth | wait | 機会0（急落待ち）。liq_monitor_eth は Ethereum のみで参考用。 |
| keeper_paper_convex | wait | best_net 28.76ドルだが Ethereum（本番対象外、ガス高）。試算未実施。L2 の手口が無ければ demote 候補。 |
| keeper_paper_pegkeeper / keeper_paper_aura / keeper_probe_equilibria | wait | 機会0。equilibria は errors 27/12回 → 次回も同じなら demote。 |
| auction_paper_comet | wait | 機会0、errors 37/61回。 |
| redeem_paper_liquity2 | wait | 機会0。 |
| arb_paper_soneium | fix | 機会 326回は全て model_only、最大 0.008ドル。QuoterV2 で検算し、通らないものを機会に数えない。 |
| arb_paper_celo / ink / robinhood | wait | 機会0。他者の裁定 celo 26件・計0.28ドル、ink 1件、robinhood 0件 ＝ まねる相手が稼いでいない。次回も同じなら demote。 |
| atomic_arb_arb1 | demote（提案） | 326回で機会0・検算0。Arbitrum は速さ勝負（notes/earners/base-atomicarb-ranks と同型）。既存 bot なので停止はオーナー判断。 |

## 基盤の問題（オーナー向け）
- 05:09 JST 頃に中継（qd-relay）が例外で落ち、多くの単位が Max retries。現在は active。メモリ空き 288MB/909MB で、DeepSeek の別 runner を足すと逼迫の恐れ。

## DeepSeek への指示（次に作る・直すもの）
1. 新しい単位は notes/earners/ のうち **L2・速さ勝負でない・1回0.50ドル以内で成り立つ** 手口だけ。Ethereum 本体と、相手の利益が1日1ドル未満の手口は作らない。
2. 推定は必ず実際の値で：売却は Quoter の見積もり、報酬は eth_call / eth_simulateV1 の試算、清算はその資産の実際のボーナスと担保の使用可否。計算上だけの値は model_only として機会に数えない。
3. 統計（stats.json）に「model_only と verified を分けた件数」「先を越された件数と相手のアドレス」を必ず出す。これが無い単位は promote の対象にしない。
