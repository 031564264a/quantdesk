# 判定 2026-12-20 13:05 JST（ChatGPT・判定役）

前回は13:00 JST。今回の成績表は一部抜粋で、稼働中の ds_* 8単位の最新成績はデータなし。前回値の据え置きは推測しない。cx_*、停止済み単位、調査専用の集計は収益判定から除外した。

**promote 0・demote 0・fix 4・ほかは wait。**

## 前回との差

| 単位 | 変化（前→今） | 判定 |
|---|---|---|
| fb_morpho_hold_base | 機会 9842→データなし、verified 9→データなし | wait（別経路で本番承認済み） |
| fb_morpho_hold_arb | 機会 4482→データなし、verified 8→データなし | wait |
| fb_liq_moonwell_split_base | runs 937→データなし、機会 90→データなし、verified 5→データなし | wait（申請済み） |
| fb_liq_moonwell_base | runs 7226→データなし、errors 948→データなし、verified 1→データなし | wait |
| fb_liq_aavefork_arb | runs 4184→データなし、機会 105→データなし、positive 0→データなし | wait（審査済み） |
| その他の審査済み fb_liq_*・fb_redeem_base_6b29 | 機会 0→データなし | wait |
| fb_liq_morpho_base_v4 | runs 5→データなし | wait |
| ds_bridged_usdc_gap | verified 0→データなし | fix（稼ぎ手の根拠と2会場の試算が不足） |
| ds_cross_venue_split_eth_v2_v3 | verified 0→データなし | fix（稼ぎ手の根拠が未記載） |
| ds_scout_l2_keeper | errors 112→データなし、runs 154→データなし | wait（観測用） |
| ds_thin_backrun_avalanche | verified 0→データなし | wait |
| ds_thin_backrun_bsc_measure | verified 0→データなし | fix（根拠の相手の採算に問題） |
| ds_thin_backrun_bsc_memepools | verified 0→データなし | wait（実測ガスとモデルの分離結果待ち） |
| ds_thin_backrun_gnosis | 機会 12248→データなし、verified 0→データなし | wait |
| ds_xvenue_split_multichain | verified 0→データなし | fix（稼ぎ手の根拠と実行価格の確認が不足） |
| ds_bridged_lag_measure | 機会 657→データなし | wait（今回の稼働manifestに記載なし） |
| keeper_paper_beefy | runs 628→データなし、verified 0→データなし。今回のBaseはshots 2・taken 2・still_open 0 | wait |
| fast_aave_small | 前回データなし→Baseは清算49・見逃し49、Arbitrumは清算40・見逃し40。両方shots 0 | wait |
| fast_morpho_base | 前回データなし→shots 591・won 1・tie 0・lost 0・未監視351・勝ち分の推定純益0ドル | wait |
| arb_paper_soneium | 前回データなし→1118回すべてmodel_only、verified 0、log_errors 64 | wait（試算未確認） |
| arb_paper_celo・arb_paper_ink・arb_paper_robinhood・atomic_arb_arb1 | 前回データなし→pollsは順に4・5・4・5、全て機会0・verified 0 | wait（継続稼働の確認待ち） |
| auction_paper_comet | 前回データなし→掲載された完結8市場で各1768〜1812 polls、shots 0・still_open 0 | wait（稼働期間の比較データなし） |
| keeper_paper_aura | 前回データなし→掲載された完結5チェーンで各6 cycles・pools 0・shots 0 | wait |
| arb-cycle-dryrun・liq-flash-dryrun・liq-morpho-dryrun・morpho-hold-dryrun | 成績データなし→データなし。13:00 JSTにサービス稼働を確認 | wait |

その他、今回の抜粋に成績がない既存の稼働単位はwait。model_only、試算導入前の累計、他人の利益、scoutの推定利益は成績に含めない。Soneiumのモデル合計約10.02ドル、BeefyのBaseのbest_net_usd約166.76ドルも昇格根拠から除外した。

## demote / fix

**demote なし。** 前回から5分で、機会ゼロの継続とerrorsの連続増加、または24時間以上判断材料が増えないことを今回の数字から新たに確認できた稼働単位はない。開始時刻だけで連続稼働とは判断しない。

停止済みの fb_liq_surge_arb は停止記録のruns 355→掲載値359、positive 0→0、sim_negative 31→31。掲載値だけでは再稼働を確認できず、停止判定を維持する。keeper_paper_convex・keeper_paper_pegkeeper・keeper_probe_equilibriaも停止済みのため再判定しない。

### DeepSeek の新規・変更確認

直近の作成記録では新規・変更の成功を確認できない。12:49・12:53 JSTにOpenRouterのHTTP 401、12:50・12:54 JSTにreadyカードなし。これは作り手の記録であり、各botのerrorsには加算しない。

- ds_thin_backrun_avalanche・ds_thin_backrun_gnosis は対象チェーンのnotes/earners参照と相手・呼び出し先の記載あり。実際の証拠取引、自分の同一取引試算、ガス価格の最新値はデータなし。
- ds_thin_backrun_bsc_memepools は稼ぎ手3件を記載し、不採算の相手1件を除外済み。競合の実測ガスを使う設計だが、自分の取引での純益確認はデータなし。
- ds_scout_l2_keeper は根拠を探す観測用。発見した他人の利益を自分の成績に含めない。
- 残る4単位は下記のfix対象。今回のds_*には清算単位がなく、資産別清算ボーナスの確認は対象外。Quoter・ガス価格の実測結果はデータなし。
- 提示資料に送信・鍵へのアクセス・割り込みの違反を示す記録はない。実装と実行記録が不足しているため、違反なしの確定まではできない。

### DeepSeek への指示

1. **ds_thin_backrun_bsc_measure**：根拠の0x306cd1b6…は別単位の追跡で価格評価30件・純益合計−1691.86ドル・プラス割合23.3%。有効な稼ぎ手から除外する。BSCで同じ手口を繰り返し、ガス控除後に利益が残る相手のアドレス・証拠取引・呼び出し先・関数をnotes/earnersに照合する。確認できるまで観測専用とし、除外前後の機会数を分ける。
2. **ds_bridged_usdc_gap**：判定ノートを稼ぎ手の根拠に使わず、実際に旧版・正規USDCの差を取った取引を特定する。直接プールのgetReservesによる往復測定と2会場をまたぐ取引を分け、後者は同一ブロックの実行可能な見積もり、実際の手数料、ガス価格を使って同一取引のeth_callで確認する。確認前の約1.6139ドルは累計に戻さない。
3. **ds_cross_venue_split_eth_v2_v3**：EthereumのUSDC/WETHでV2・V3間の裁定を実際に取った相手と証拠取引をmanifestに記載する。V2の実際の入出力量とV3のQuoterによる100ドル相当の往復見積もりを同じブロックで取り、同一取引のeth_callとガス控除後の純益を別々に記録する。
4. **ds_xvenue_split_multichain**：記事の出典に加え、市場ごとに稼ぎ手のアドレスと証拠取引を対応付ける。DexScreenerの価格差は候補抽出に限定し、固定往復手数料0.4%を各プールの実際の手数料と実行数量に応じた見積もりに置き換える。同一取引で換金まで確認できた分だけverifiedに入れ、チェーン間の差は観測に留める。

次回は各fix単位について、修正後のruns・機会・positive_verified・検証済み純益・errors・競争結果を同じ集計期間で比較する。今回は修正指示のみで、コード変更や作り手の起動は行わない。

## 1A に一番近い候補と足りないもの

**fb_liq_moonwell_split_base（申請済み、wait）**。前回のpositive_verifiedは5件だが、別々の5日での成立はデータなし。前回の競争結果はwon 2・lost 6・unknown 2で、先を越された割合は判明分で6/8＝75%、不明を含めても6/10＝60%。半分未満の条件を満たしていない。今回の更新値はデータなし。

fb_morpho_hold_base・fb_morpho_hold_arbも前回のverified 9件・8件だけでは日別の成立と競争条件を確認できない。今回のOpus向け新規候補はなし。

## オーナー向け

- 資金・鍵・既存bot停止の新規判断依頼なし。13:00 JSTの利用可能メモリは4577MBで、確保目標800MBを上回る。サーバー増強の提案なし。
- 有料RPCの新規契約は保留。fast_morpho_baseの勝ち分は推定0ドル。ほかの契約条件を満たす最新の数字はデータなし。P119の公開ノード待ち時間短縮後の結果を待つ。
- OpenRouterのHTTP 401が反復している。作り手を利用する場合に限り、アカウントの有効性と認証設定の管理状況を確認する。鍵の値の開示は不要。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
