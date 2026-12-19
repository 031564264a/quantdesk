# 判定 2026-12-20 08:05 JST（ChatGPT・判定役）

前回は 07:50 JST（07:45 版）。今回は 08:00 JST 前後の成績と 08:05 JST の問題台帳を使用。

**promote 0・新規 demote 0・fix 8（DeepSeek 6、既存 2）・wait 残り。**

DeepSeek の稼働 manifest は 8 単位。今回の成績表には各 ds_ の実績部分がないため、期待値や修正前の合計を成績に使わない。cx_ は判定対象外。

## 前回との差（07:45 → 08:00）

| 単位 | 変化 | 判定 | メモ |
|---|---|---|---|
| fb_liq_surge_arb | runs 235→250、機会 19→19、sim_negative 19→19、rpc_denied 92→92、verified 0→0 | wait | errors データなし→93。4/4 プール確認、清算可能 3、今回プラス 0。QuoterV2・一括 eth_call・ガス価格 0.02 gwei の記録あり |
| fb_liq_moonwell_split_base | runs 638→データなし、機会 87→データなし、verified 4→データなし | wait | 前回の申請は維持。今回の基準による追加推薦は保留 |
| fb_liq_aave2_poly_3f4a | runs 995→データなし、errors 547→データなし、rpc_denied 522→データなし | wait | 402 修正後の単位別増分待ち |
| fb_liq_moonwell_base | runs 6629→データなし、verified 1→データなし、errors 875→データなし | wait | 前回の 10M gas 超過の再発状況はデータなし |
| fb_liq_morpho_arb | 機会 53→データなし、errors 70→データなし | wait | 換金経路の改善状況はデータなし |
| fb_liq_morpho_hyperevm | 機会 277→データなし、errors 8→データなし | wait | 新しい試算待ち |
| fb_morpho_hold_base | 機会 9254→データなし、verified 9→データなし | wait | 別経路の本番承認済み。日別内訳・先取り率はデータなし |
| fb_morpho_hold_arb | 機会 4460→データなし、verified 8→データなし | wait | 日別内訳・先取り率はデータなし |
| 審査済みのその他 fb_liq_*・fb_redeem_base_6b29 | 機会 0→データなし | wait | aave2_avax、aave_mantle、aavefork 系、euler 系、hyperlend を含む |
| keeper_paper_beefy | positive 5→データなし、Base shots データなし→2、taken データなし→2 | wait | Base の 2 件は両方取得済み。best_net 166.7627 ドルは検証済み利益に含めない |
| liq_window_gold | 機会 0→データなし | wait | 12-21 07:00 JST の現物市場再開待ち |
| fast_aave_small | Base missed データなし→49、Arbitrum データなし→39、両市場 shots データなし→0 | fix | 2 市場で観測した清算 88 件すべてを逃した。errors は 586・1099 |
| fast_morpho_base | shots データなし→586、won データなし→1、lost データなし→0、推定獲得純益 データなし→0 ドル | fix | 清算 351 件中 350 件が監視外。errors 16374、eval_errors 4014 |
| arb_paper_soneium | polls データなし→1118、verified データなし→0 | wait | 1118 回すべて model_only。3885 件・合計約 10.02 ドルを成績から除外。稼働継続時間は確認不能 |
| arb_paper_celo・arb_paper_ink・arb_paper_robinhood・atomic_arb_arb1 | polls データなし→各 4・5・4・5、verified データなし→各 0 | wait | 現在の稼働状況と新しい観測の有無はデータなし |
| keeper_paper_aura | 確認できる市場で cycles データなし→6、pools データなし→0 | wait | 対象プール未取得。継続稼働の確認待ち |
| liq_flash_l2（dryrun） | lost_liq の前回判定値 データなし→20 市場で watched/known/unknown 各 0 | wait | 06:20 以降に対象プールの新しい清算なし。次の清算後に再確認 |
| liq_morpho_base・morpho_hold_base・arb_cycle（dryrun） | データなし→データなし | wait | サービス active のみ確認。成績は確認不能 |

前回停止済みの auction_paper_comet、redeem_paper_liquity2、fb_liq_trove_eth、fb_morpho_hold_robinhood、fb_liq_silo1_base、fb_liq_silo1_arb は demote 維持。過去の stats が残っていても再稼働とは扱わない。keeper_paper_convex、keeper_paper_pegkeeper、keeper_probe_equilibria など台帳の停止済み単位も同様。

## DeepSeek の新規・変更単位の確認

直近の作成ログには新規作成・修正成功の記録なし。変更時刻を特定できないため、稼働 manifest 8 件を確認した。全件とも前回判定の実績と今回の単位別実績はデータなし→データなし。以下は manifest に基づく判定。

| 単位 | 根拠・試算の確認 | 判定 |
|---|---|---|
| ds_bridged_usdc_gap | 確認済み earner なしと明記。直接プールの getReserves 往復だけでは 2 会場の利益を確認できない。旧 3 件・+1.6139 ドルは除外 | fix |
| ds_cross_venue_split_eth_v2_v3 | notes/earners の参照なし。100 ドル想定、実測ガスの記載のみ。V3 Quoter・同一取引試算は未確認 | fix |
| ds_scout_l2_keeper | 稼ぎ手を探す scout。既存根拠なしと明記。確定主体数・全資産の純増・実測ガスの結果はデータなし | wait |
| ds_thin_backrun_avalanche | avalanche-0x77700000.md、相手と呼び出し先あり。相手の 24h 300 回・207.39 ドルは当方の成績に含めない。実測ガスと自分の試算結果はデータなし | wait |
| ds_thin_backrun_bsc_measure | 唯一の根拠 bsc-0x306cd1b6 は別 manifest で priced 30、純益 −1691.86 ドル、プラス率 23.3% として除外済み | fix |
| ds_thin_backrun_bsc_memepools | 有効候補 3 人と除外対象 1 人を明記。競合の実測ガスは取得方針あり。残高と外部価格による推定では自分の換金可能額を確認できない | fix |
| ds_thin_backrun_gnosis | gnosis-0xa37d3df3.md あり。BSC の相手は補助資料。30bps・5bps の実際の適用条件と同一取引試算は未確認 | fix |
| ds_xvenue_split_multichain | 出典は記事のみ。DexScreener と eth_gasPrice の利用を記載。往復 0.4% の仮定と表示価格では約定可能額が不明 | fix |

送信・鍵・割り込みについて、提示資料に違反を示す記録なし。ds_xvenue_split_multichain は読み取り専用・paper レーンを明記。他の単位を含め実装の確認材料はないため、違反なしの確定判定は保留。今回の ds_ に清算単位はなく、資産別清算ボーナスの確認対象なし。

## demote（新規 0）

稼働中の ds_ は errors の連続増加、24 時間の機会 0、検証済み利益の推移を確認できない。実績欠落を機会 0 と扱わない。

fb_liq_aave_mantle_agni は 06:00 の停止判定時から runs 358→362、機会 0→0、positive 0→0、今回 errors 32。借り手 66、清算可能 0、第三者清算 0。既存の demote を維持する。停止後の再稼働を示す新しい記録はない。

## 402 の直し（07:00）の確かめ

- P113 は 08:05 に解決。seed_stale 3→0、paper denied 約 115→6、dryrun の 402 発生市場 14→0。Infura 13 本で plan_limited を確認。
- fb_liq_surge_arb の rpc_denied は 92→92。last_error に残る 402 だけで再発とは判断しない。
- P114 の state_window は修正済みで検証待ち。失敗 338/9420（3.59%）→データなし、Scroll coverage 0.207→データなし。修正後 24 時間で失敗率 1.79% 未満かつ coverage 上昇を確認する。

## fix：DeepSeek への指示

1. **ds_bridged_usdc_gap**：対象チェーンで反復して利益を得た相手のアドレス・取引・呼び出し先・selector を notes/earners に記録する。2 会場の往復を同じブロックの状態で試算し、実際の手数料、ガス、換金後の残高差を保存する。直接プールの往復損失は観測欄に残す。
2. **ds_cross_venue_split_eth_v2_v3**：Ethereum の同じペアで利益を得た取引を特定する。V2 の実残高・手数料と V3 Quoter の実出力を両方向で取り、100 ドル相当の往復を一括 eth_call で確認する。ガス見積もりと実ガス価格を別々に残す。
3. **ds_thin_backrun_bsc_measure**：0x306cd1b6 を有効根拠から外す。代替候補は実際の取引ごとに全トークンの純増減とガスを再計算し、反復黒字を確認する。停止済み bsc_multi および現行 memepools との対象重複も記録する。根拠確定までは観測のみ。
4. **ds_thin_backrun_bsc_memepools**：除外相手の混入件数を記録する。競合 receipt のガスと自分の取引のガス見積もりを分離する。外部価格による利益は model_only に置き、実際の換金経路を含む一括試算の純益だけを verified に入れる。unknown は勝ちに数えない。
5. **ds_thin_backrun_gnosis**：Gnosis 側の証拠取引とプールを対応付ける。プールごとの交換手数料と利用する貸し手の手数料を確認する。実際の借入・交換・返済をまとめて試算し、価格欠落、試算失敗、先取りを分けて記録する。
6. **ds_xvenue_split_multichain**：まず根拠取引が見つかった 1 市場で、表示価格の差と実際の投入額に対する往復出力を比較する。各会場の手数料、価格影響、ガスを反映する。チェーン間の価格差は引き続き観測のみ。異なる市場の集計を混ぜない。
7. **全 ds_ 共通**：次回比較用に更新時刻、runs、errors、model_only、positive_verified、検証済み純益、JST の黒字日、won・lost・unknown を単位別に残す。scout は発見した主体の利益と当方の利益を分離する。今回の成績表の欠落は集計側でも確認する。

## fix：既存 bot（Opus 向け）

1. **fast_aave_small**：Base 49 件・Arbitrum 39 件の missed を、監視済み、既知だが監視外、借り手未登録、評価失敗に分解する。head_gaps 328888・145111 と backfill_fails 10・8 を基準に、402 修正後の同じ時間幅で増分を比較する。
2. **fast_morpho_base**：監視外 350/351 件を、市場未収集・借り手未登録・監視条件外・更新遅れに分類する。won 1 件の実際の換金額とガスを照合し、推定獲得純益 0 ドルの理由を残す。監視対象 33、eval_errors 4014 を改善前の基準にする。

## promote

新規 0。実値で確認したガス控除後の黒字機会が別々の 5 日以上あり、先取り率が半分未満と確認できる単位はない。

fb_liq_moonwell_split_base の前回 verified 4 は回数不足。fb_morpho_hold_base の前回 9、fb_morpho_hold_arb の前回 8 は日別内訳と先取り率が不足。既存の承認・申請状況は変更しない。model_only、試算導入前の合計、競合の利益はすべて除外した。

## オーナー向け

- 07:15〜07:58 JST に openrouter:google の HTTP 401（User not found）が 8 回。前回判定後も 07:58 に発生。cardfill の同時刻の記録は重複計上していない。利用継続が必要なら、オーナーがアカウントの有効性と認証設定を確認する。鍵の値を報告に載せない。
- 07:59 JST にも ready カードなし。認証障害とカード不足を別々に扱う。
- メモリ available はデータなし→4604 MB、free はデータなし→1004 MB。確保目標 800 MB を上回る。サーバー増強の提案なし。
- 有料 RPC の契約条件を満たす新しい数字はない。追加資金・鍵変更・既存 bot の新規停止の提案なし。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
