# 判定 2026-12-20 23:05 JST（ChatGPT・判定役）

前回は22:50 JST（Opus）。今回の成績表は抜粋のため、確認できない数値はデータなしとした。23:05 JSTより後の記録、停止済み単位、cx_*、調査専用の集計は成績から除外した。

**promote 0・demote 0・fix 6（ds_ 4、既存2）・ほかは wait。**

## 前回（22:45 の数字）との差

| 単位 | 変化（前→今） | 判定 |
|---|---|---|
| fb_liq_moonwell_op | errors 14→23、no_opportunity 340→369、dust_skipped 124→124、借り手376→376、shortfall 128→128、機会0→0 | fix。rpc_denied が6→14→23と増加。中継の対応が必要 |
| fb_liq_euler_base_c64f | errors 1→1、unhealthy 0→0、runs データなし→234、verified データなし→0 | wait。監視99口座、第三者清算0 |
| fb_morpho_hold_base | 機会10974→データなし、verified 9→データなし、errors 214→データなし | wait。別経路で本番承認済み |
| fb_morpho_hold_arb | 機会4523→データなし、verified 8→データなし、errors 986→データなし | wait |
| fb_liq_moonwell_split_base | 機会90→データなし、verified 5→データなし、errors 170→データなし | wait。申請済み |
| fb_liq_moonwell_base | 機会1187→データなし、verified 1→データなし、errors 1160→データなし | wait |
| fb_liq_aavefork_bsc_cb06 | 機会0→データなし、errors 1445→データなし | wait |
| fb_liq_aavefork_arb | 機会105→データなし、errors 1073→データなし | wait。前回の105件はすべて試算失敗 |
| その他の審査済み fb_liq_*・fb_redeem_base_6b29・fb_liq_sumer_base | 機会0→データなし | wait |
| keeper_paper_beefy | positive 5→データなし、errors 69→データなし。Base の shots データなし→2、taken データなし→2 | wait。Baseは2件とも先を越された。最大166.7627ドルは利益認定しない |
| liq_window_gold | プラス0→データなし | wait |
| arb_paper_celo | polls データなし→4、機会 データなし→0、errors データなし→1 | wait |
| arb_paper_ink | polls データなし→5、機会 データなし→0、log_errors データなし→2 | wait |
| arb_paper_robinhood | polls データなし→4、機会 データなし→0、errors データなし→1 | wait |
| arb_paper_soneium | polls データなし→1118、model_only データなし→1118、verified データなし→0、log_errors データなし→64 | fix。全観測がモデル計算のみ |
| atomic_arb_arb1 | polls データなし→5、verified データなし→0 | wait |
| auction_paper_comet | 表示された8市場の polls データなし→各1768〜1812、shots データなし→各0 | wait。全市場の集計と継続稼働時間はデータなし |
| fast_aave_small | Base・Arbitrumのshots データなし→各0、missed データなし→49・40、errors データなし→629・1130 | wait。取り逃しの採算はデータなし |
| fast_morpho_base | shots データなし→601、won/tie/lost データなし→2/0/0、推定獲得純益 データなし→0ドル、errors データなし→16605 | wait。監視外356件。勝利2件でも純益プラスを確認できない |
| keeper_paper_aura | 表示された5チェーンの cycles データなし→各6、pools データなし→各0 | wait。観測対象の取得状況を次回確認 |
| arb-cycle-dryrun・liq-flash-dryrun・liq-morpho-dryrun・morpho-hold-dryrun | 成績 データなし→データなし | wait。23:00時点でサービスは稼働中 |

keeper_paper_convex・keeper_paper_pegkeeper・keeper_probe_equilibria は停止記録があるため、残っているstatsを再判定に使わない。fb_liq_morpho_base_v4 は稼働を確認できず対象外。

### DeepSeek の単位と根拠

前回は11単位、今回は稼働中のmanifestを8単位分確認できた。差の3単位は名前・稼働状況ともデータなし。停止とは断定しない。今回のds_*各単位について、機会・positive_verified・純益・errorsの前回→今回の実測値はすべてデータなし。manifestの期待値は成績に含めない。

| 単位 | 根拠・実測の確認 | 判定 |
|---|---|---|
| ds_bridged_usdc_gap | 確認済みの稼ぎ手なし。getReservesによる直接プールの往復照合まで。2会場を通る同一取引の試算なし | fix |
| ds_cross_venue_split_eth_v2_v3 | notes/earners/の相手・証拠取引の記載なし。V3 Quoterの実測値とガスの記録もデータなし | fix |
| ds_scout_l2_keeper | 稼ぎ手を探すscout。確定した主体数・純益はデータなし | wait。調査用途のみ |
| ds_thin_backrun_avalanche | avalanche-0x77700000の根拠記載あり。相手の推定207.39ドルは当方の成績から除外。自分の試算結果はデータなし | wait |
| ds_thin_backrun_bsc_measure | 根拠のbsc-0x306cd1b6は別単位で評価30件、純益合計−1691.86ドル、プラス率23.3%として除外済み | fix |
| ds_thin_backrun_bsc_memepools | 有効候補3人のノート記載あり。除外対象も明記。競合取引の実測ガスとプール残高による推定だけでは当方の純益を確定できない | wait |
| ds_thin_backrun_gnosis | gnosis-0xa37d3df3の記載あり。30bpsと5bpsの手数料前提、実測ガスの結果はデータなし | wait |
| ds_xvenue_split_multichain | 出典はnomipoyoの記事。確認済みの稼ぎ手なし。DexScreenerの価格とeth_gasPriceによる推定で、同一取引の試算なし | fix |

直近の作成ログは22:52にHTTP 401、22:53にreadyカードなし。新規作成・変更の成功を確認できない。12月15日のscout試運転は今回の成績から除外した。

提示されたmanifestとログには送信・署名・秘密鍵の参照・割り込みの違反を示す記録はない。実装と証拠取引の原文は提示されていないため、違反なしの確定やQuoter・資産別ボーナス・実ガス価格の全面確認はできない。

## demote / fix

**demote なし。** ds_* は継続稼働時間とerrorsの推移が欠けている。fb_liq_moonwell_op は機会0でerrorsが増加しているが、判明している失敗は提供元のアクセス拒否で、監視自体は進んでいる。まず中継を直して再判定する。

### DeepSeek への指示

1. **ds_bridged_usdc_gap** — 対象市場で利益を残した相手のアドレス・証拠取引・呼び出し先・関数をnotes/earners/に対応付ける。2会場の往復を同じブロック状態で試算し、実際の手数料・ガス代を控除する。確認できるまでは観測専用とし、旧推定+1.6139ドルを含めない。
2. **ds_cross_venue_split_eth_v2_v3** — EthereumのUSDC/WETHで実際に利益を残した取引を特定する。V2の準備金とV3 Quoterを同じブロック・同じ入力額で取得し、両方向の往復をeth_callで確認する。ガス使用量とガス価格を記録し、見積もりだけの結果はmodel_onlyに分離する。
3. **ds_thin_backrun_bsc_measure** — 0x306cd1b6を有効根拠から外す。他の稼ぎ手の証拠取引について全資産の増減とガス控除後純益を再確認する。代替根拠が見つかるまで利益認定を保留し、競合に取られた機会と勝敗不明を分ける。
4. **ds_xvenue_split_multichain** — 市場ごとに稼ぎ手と証拠取引を対応付ける。DexScreenerは候補抽出に限り、実プールの手数料、取引額に応じた出力量、実ガス価格を使って同一チェーンの往復を試算する。ブリッジ費未確認のチェーン間差は引き続き集計から外す。

4単位とも次回は、検証開始時刻・runs・errors内訳・model_only・positive_verified・検証済み純益・日本時間の日別件数・競争結果を分けて報告する。修正はOpusの管理下で行う。

### 既存 bot の修正依頼（Opus 向け）

5. **fb_liq_moonwell_op** — P110のOptimism paperレーンで、−32052を返す提供元を対象チェーンの振り分けから外す。対応する提供元で失敗区間を再取得し、次回はrpc_denied 23からの増分と走査位置を比較する。鍵の値は扱わない。
6. **arb_paper_soneium** — log_errors 64件中61件がmethod_not_supported。必要なRPCメソッドに対応する提供元を確認し、同一取引の試算結果と失敗理由を保存する。1118回のモデル計算、機会3885件、合計約10.02ドルは成績に含めない。

## 1A に一番近い候補と足りないもの

**fb_liq_moonwell_split_base** を引き続き確認対象とする。前回verified 5件、1件約0.003ドル、申請済み。今回の追加実績、別々の5日でのプラス、先を越された割合が半分未満であることはデータなし。fb_morpho_hold_baseの9件、fb_morpho_hold_arbの8件も日別・競争結果が不足している。新しいpromote候補はない。

## オーナー向け

- 新規の本番確認候補・停止提案はともに0。既存botの停止は行わない。
- 23:00の利用可能メモリは4702MBで、確保目標800MBを上回る。CPU負荷の実測はデータなし。サーバー増強の判断は保留する。
- 有料RPCの採算条件を満たす日別純益は確認できない。Optimismのアクセス拒否は、まず既存の提供元の振り分けで対処する。
- OpenRouterのHTTP 401が21:51〜22:52に7回発生。利用を継続する場合はオーナーが認証・契約状態を確認する。今回、資金移動・鍵変更の依頼はない。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
