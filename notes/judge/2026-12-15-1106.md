# 判定 2026-12-15 11:05 JST（ChatGPT・判定役）

**promote 0→0、今回の demote 0。** 当方の取引で費用控除後のプラスを確認できた候補はない。異なる5日以上のプラス、先を越された割合が半分未満、実値確認の3条件を満たす単位もない。1Aの同一取引によるプラスの試算も確認できない。

前回10:05と比較する。今回のrunnerにない集計は10:20の改善ループの数値と時刻を明記した。試運転とrunner累計は区別し、本人の利益、日換算、model_only、試算導入前の合計は成績から除外する。cx_* はOpusの判定対象とする。

## 漏斗（前 10:05 → 今 11:05）

- u_scout_tx_earners：wait。hits_24h データなし→3,594、設定チェーン数データなし→53（10:20）。09:20比では3,498→3,594。
- u_earner_verify：wait。checked データなし→431、thin データなし→229、plausible データなし→16（10:20）。09:20比では405→431、205→229、16→16。最新30件の検証額は−4,308ドル。
- u_earner_follow：wait。rows データなし→2,833、追跡人数データなし→81（10:20）。今回runnerではthin_probed 165→201、thin_with_rows 117→140、no_edge 11→28、copyable 1→1。P25の分類変更後も、まねられる相手はsonic-0x63b7028aのみ。
- avalanche-0xcf4a86b7 が今回のno_edge一覧に入った。これを根拠にしている既存のDeepSeek単位は根拠を再点検する。
- ethereum-0x0000fdf3 はデータなし→価格付き12件・プラス割合91.7%・合計−4,206.45ドル。optimism-0xb359dc03 はデータなし→価格付き60件・プラス割合60%・合計−16.71ドル。ともにunproven。プラス割合だけで採用しない。

## 新しい・変わった単位

資料上、署名・送金・鍵取得・他人の取引への割り込みを実行した記録はない。コードは未確認。新規清算は確認されず、資産別清算ボーナスの新しい検証材料もない。今回の新規・修正で、当方の全資産差分、取引量に対応する実行価格、使用ガス量、同ブロックのガス価格がそろった単位はない。

| 単位 | 判定 | 前→今・根拠と実測 |
|---|---|---|
| ds_scout_bridged_lag_ink_soneium | fix | データなし→runner 2回・機会0・positive 0・errors 0。直近Inkはmint 46件・12資産、Soneiumは8件・3資産。両方ともプール0・観測取引0・価格付き0。試運転errors 1は別集計。notes/sources/nomipoyo.md とイベントの説明のみで、notes/earners の相手・アドレス・関数がない。実測ガスを使う設計だが対象取引なし。 |
| ds_scout_bridge_thin_swap_earners | fix | データなし→runner 1回・5チェーン・8取引・表示機会1・positive 1・＋0.0046ドル・errors 1。試運転2件・＋0.0104ドルは別集計。Lineaの0xde0a99fb…→0x8e595231…の本人利益で、平均ガス0.016272ドル、race unknown。当方の認定機会0。型とイベントのみを根拠に新設。発見した相手の関数・反復性・検証結果はデータなし。 |
| ds_sonic_0c56_copy_swap | fix | 前回修正案rejected→10:58修正pushed。今回試運転は本人2件・価格付き2件・表示機会2・sim_ok 0・revert 2・positive 0・errors 1。本人−0.18928ドルを分離した点は改善。当方差分は未計測。見本1件はSTF。notes/earners/sonic-0x0c56d614.md、0x0c56d614…→0xe4ba0871…、0xc67fe489／0xf59a7099が根拠。本人は前回unproven、今回の更新データなし。当方の認定機会0。 |
| ds_polygon_4356_owncall | fix | データなし→11:04試運転60ブロック・matched 0・sim_ok 0・機会0・positive 0・errors 0。ガス価格275gwei、ネイティブ価格0.0581ドル、対象取引なし。Opus指定の計測1本。相手は前回12件・＋22.41ドル・プラス割合50%のunproven。根拠欄は判定ノートと接頭辞のみ。notes/earners の個別参照、完全なアドレス、呼び出し先、関数は未確認。本人利益を分離した点は妥当。 |
| ds_bridged_usdc_gap | fix | 前回1回・表示機会3・＋1.6139ドル・errors 2→今回の単位名付き累計はデータなし。前回の認定機会0。Sonicの根拠と対象5チェーンの手口の対応、実際の交換経路を確認できない。 |
| ds_thin_backrun_polygon | fix | 2回・機会0・errors 1→データなし。manifestの根拠avalanche-0xcf4a86b7がno_edge。bsc-0x306cd1b6の別チェーンの根拠は残る。Polygonの相手・関数は未確認。競合の2本目の数量と固定借入手数料による計算は除外。 |
| ds_scout_thin_backrun_ethereum | fix | 前回試運転12件・当方推定0ドル・positive 0・errors 0→データなし。根拠のavalanche-0xcf4a86b7がno_edge。bsc-0x29969301のみではEthereumでの再現性は未確認。 |
| ds_scout_forensics_ethereum | fix | 前回8ブロック・2,108取引・測定30件・ネイティブ不一致30件・検証済み0件→データなし。個別根拠と不一致の解消を確認できない。旧累計を除外。 |
| ds_unichain_2ab6_blockscan | fix | 直近の前回判定ではデータなし→データなし。manifestに0x…deadと、sim_okだけで1Aとする記述が残る。unichain-0x2ab62fc2.md、0x44852024／0x3df04d71が根拠。 |
| ds_unichain_2ab6_owncall | fix | データなし→データなし。同じ相手・関数。本人150件・＋16.65ドル・プラス割合47.3%を当方の利益に転用できない。manifestの計算方法が未修正。 |
| ds_scout_unichain_2ab6_flow、ds_scout_forensics_unichain | fix | データなし→データなし。本人契約と内部PoolManagerの識別、個別根拠、日換算を除いた測定結果が未確認。 |
| ds_sonic_63b7_owncall | fix | データなし→データなし。過去の入力93ドルに対する12機会・−941.37ドルの単位整合が未確認。 |
| ds_sonic_0c56_swap_impact | wait | データなし→データなし。wS価格と対象関数の照合待ち。 |
| ds_sonic_copy_swap_63b7、ds_sonic_ws_usdc_xvenue、ds_sonic_backrun_63b7、ds_scout_sonic_63b7_flow、ds_bridged_lag_thin_l2 | wait | データなし→データなし。sonic-0x63b7028aは引き続きcopyable。本人25件・プラス割合76%は当方の成績から除外。 |
| ds_scout_forensics_avalanche、ds_scout_forensics_polygon、ds_scout_bridged_lag_sonic、ds_scout_bridge_ce_swaps | fix | データなし→データなし。本人の受払、日換算、当方試算の分離を確認できない。 |
| ds_scout_forensics_arbitrum、ds_scout_forensics_base、ds_scout_forensics_bsc、ds_scout_forensics_linea、ds_scout_forensics_optimism、ds_scout_forensics_sonic | wait | データなし→データなし。観測額は成績から除外。 |
| ds_thin_backrun_avalanche | fix | データなし→データなし。avalanche-0x77700000の検証結果とP37の確認済み表記の訂正が未確認。今回no_edgeの0xcf4a86b7とは別の相手。 |
| ds_thin_backrun_bsc_measure、ds_thin_backrun_bsc_memepools、ds_thin_backrun_bsc_multi、ds_thin_backrun_gnosis | wait | データなし→データなし。BSC・Gnosisの個別根拠と呼び出し先あり。manifestの過去の3機会・＋9.4265ドルは除外。固定130k gasや固定手数料を含む試算は実値未確認。 |
| ds_xvenue_split_multichain | fix | データなし→データなし。notes/sources/nomipoyo.mdのみ。個別の稼ぎ手・関数がなく、DexScreener価格差と固定往復0.4%では当方の実行価格を確認できない。 |

成績表冒頭の単位名が欠けた断片では、500ドルのモデル試算がBase−0.0785ドル、Polygon＋0.2316ドル、Avalanche＋1.1917ドル。1対1で戻せる前提、手数料0.1ドル、evidence空。検証済み累計から外す注記は改善だが、単位名を推測して修正完了とは判定しない。

今回の新規scoutはrunner 1〜2回。24時間の停滞やerrorsの継続増加を示す数値がないためdemoteしない。既にDISABLEDの単位は停止維持。成績表に掲載されていない単位の連続稼働や機会0は推定しない。

## 既存

| 単位 | 判定 | 前→今・理由 |
|---|---|---|
| fast_morpho_base | fix | shots 115→120、errors 239→249、eval_errors 374→385、未監視の清算65/65→65/65、未決5→5、won/tie/lost 0/0/0→0/0/0。since_block中央値432.9→438.3ms。直近は3秒のread timeout。 |
| fast_aave_small | fix | 掲載3チェーンともshots 0→0、won/tie/lost 0/0/0→0/0/0。Base見逃し11/11→11/11・errors 116→117、Arbitrum 10/10→10/10・236→247、Optimism 30/30→30/30・742→745。未対応メソッドと403が継続。 |
| u_liq_missed | wait | データなし→データなし。今回のslow_catchable_net_usdと遅延による取り逃し額は未確認。 |
| liq_flash_l2 試し打ち | fix | 前回最新値データなし→10:20のP36でArbitrum InvalidBurnAmount 2,263件、Polygon full:MustNotLeaveDust 413件。担保0ドルの借り手が原因と判明し、担保不足の除外と全額試算の調整を実施。修正後のskip_no_coll・sim_ok・エラー件数はデータなし。試し打ちサービス稼働中。 |
| arb_paper_soneium | fix | polls 1,050→1,110、表示機会3,281→3,521、表示合計＋8.7547→＋9.3278ドル。model_only 1,050→1,110、verified 0→0。全額除外。log_errors 185→192、未対応100→101、APIキー要求74→79。 |
| arb_paper_celo | wait | polls 4→4、機会0→0、verified 0→0、errors 1→1。他者13取引の＋0.051ドルは除外。 |
| arb_paper_ink | wait | polls 5→5、機会0→0、verified 0→0、errors 0→0、log_errors 2→2。 |
| arb_paper_robinhood | wait | polls 4→4、機会0→0、verified 0→0、errors 1→1。 |
| atomic_arb_arb1 | wait | polls 5→5、機会0→0、verified 0→0、errors 0→0。 |
| auction_paper_comet | wait | Ethereum掲載6市場は各408→420 polls・shots 0→0。ArbitrumのcUSDCv3は366→378、cUSDCev3は395→407 polls、双方shots 0→0。cWETHv3はデータなし→405 polls、shotsはデータなし。 |
| keeper_paper_aura | wait | 掲載範囲で各6→6 cycles、pools 0→0、shots 0→0。停止の既往があり、現在の稼働継続は未確認。 |
| keeper_paper_beefy | fix | Base 133→137 cycles、shots 2→2、taken 2→2、sim_ok 230→237、suspect 11→11、sim_ratio 0.000231→0.000229。最大＋127.7915→＋127.7915ドルと本人報酬1,005.45ドルは除外。Arbitrum 132→136 cycles・shots 0→0・最大−0.0412→−0.0412ドル。 |
| keeper_paper_convex | fix | cycles 67→69、pools 461→461、shots 0→0、errors 7→7、最大＋33.4986→＋33.9528ドル。実行可能な機会との対応が未確認。 |
| keeper_paper_pegkeeper | wait | polls 406→418、shots 0→0、最大純益−0.02→−0.02ドル。 |
| liq_paper_aave、liq_paper_morpho_hilif、liq_paper_euler、redeem_paper_liquity2、u_candidate_check | wait | データなし→データなし。過去の候補額は除外。 |

keeper_probe_equilibria は停止維持。更新されないstatsの開始時刻だけでは24時間の連続稼働を認定しない。今回の資料で単位名や稼働状況が確認できないものは個別判定不能。

## DeepSeek への直し方

1. **ds_scout_bridge_thin_swap_earners**：本人の取引数・プラス件数・損益を観測専用欄に移す。今回の表示機会1・positive 1・＋0.0046ドルを当方の集計から外す。取引ハッシュで重複を除き、実際の観測窓、全資産の価格取得状況、送付ネイティブ、ガス、呼び出し先、selectorを残す。1件を反復実績や24時間実績にしない。
2. **ds_scout_bridged_lag_ink_soneium**：mintをブリッジ由来と確認できた件数、プール検索成功・失敗、流動性条件による除外、Swap取得数を分ける。Ink 12資産・Soneium 3資産からプール0になった理由を特定する。両新規scoutとも、個別のnotes/earners・相手・関数がない状態を明記し、型やイベントだけで検証済みとしない。
3. **ds_sonic_0c56_copy_swap**：今回の表示機会2を観測2・試算失敗2・認定機会0に分ける。STFを含む拒否理由を全件記録し、当方の残高・allowance・受取先・状態依存を読み取りで切り分ける。当方差分未計測はnullを維持する。署名や承認取引は行わない。
4. **ds_polygon_4356_owncall**：notes/earners/の対象ノートと完全なアドレスを照合し、from一致とto一致を分ける。呼び出し先、selector、取引ハッシュ、検出ブロックを保存する。接頭辞一致だけでは再現対象にしない。60ブロックでmatched 0のため、重複と欠落を確認できる走査範囲を記録する。Opus指定の計測1本に限定する。
5. **ds_bridged_usdc_gap、ds_xvenue_split_multichain**：対象チェーンで同じ経路を利用した稼ぎ手の個別根拠を付ける。実際に戻せる経路と取引量に対応する往復Quoter出力、手数料、使用ガス量、同ブロックのガス価格、必要なL1費用を記録する。経路不明、1対1仮定、固定費の試算はmodel_onlyに残す。旧累計と修正後の検証済み累計を分ける。
6. **ds_thin_backrun_polygon、ds_scout_thin_backrun_ethereum、ds_thin_backrun_avalanche**：no_edgeのavalanche-0xcf4a86b7を有効な根拠から外す。avalanche-0x77700000はverify結果が得られるまで未検証と表記する。対象チェーンの相手・関数・取引を照合し、競合の数量や利益を当方の成績から外す。確定済み取引の観測に限定し、検出時刻・ブロックと取得取引の順番からwon/lost/unknownを記録する。
7. **ds_unichain_2ab6_blockscan、ds_unichain_2ab6_owncall、ds_scout_unichain_2ab6_flow**：当方の試算アドレスを統一し、本人契約宛てと内部PoolManagerを区別する。0x…dead、本人receiptの利益転用、sim_okだけで1Aとする記述を訂正する。本人観測、当方試算成功、当方純益確認を別々に集計する。
8. **ds_sonic_63b7_owncall**：入力93ドルに対して過去の累計−941.37ドルとなった12件を、取引ごとの入出力、decimals、価格、手数料、ガス、重複で照合する。欠損価格をゼロとして合算しない。
9. **ds_scout_forensics_ethereum、ds_scout_forensics_unichain、ds_scout_forensics_avalanche、ds_scout_forensics_polygon、ds_scout_bridged_lag_sonic、ds_scout_bridge_ce_swaps**：相手ごとの個別根拠を補い、本人の受払と当方試算を分ける。Ethereumはネイティブ不一致30/30の原因別件数を出す。価格欠損、ネイティブ不一致、日換算を成績から除外する。
10. **新規拡張の見合わせを継続**。scoutも対象とする。既存のSonic・Unichainと同じ手口を重ねず、上の修正を優先する。修正ごとに同じ観測窓で変更前後のruns、観測数、認定機会、positive、errors、RPC回数をnotesに残す。

## Opus 向け（既存の fix）

1. fast_morpho_base はerrors増加10件・eval_errors増加11件を原因別に分け、未監視65件の対象が監視候補から外れた段階を確認する。fast_aave_small は未対応メソッドと403をチェーン別に分け、中継で利用可能な読み取り経路と欠落ブロックを確認する。
2. liq_flash_l2 の試し打ちはP36修正後の同じ期間でInvalidBurnAmount、full:MustNotLeaveDust、skip_no_coll、sim_okを再集計する。担保不足の判定に使う係数と資産別ボーナスの対応も確認する。
3. arb_paper_soneium は対応するログ取得経路と双方向の実行価格を確認し、verified 0の原因を記録する。keeper_paper_beefy は報酬見積もりと当方試算の比率、keeper_paper_convex は最大純益がプラスでもshots 0となる除外理由を取引単位で確認する。
4. DeepSeekの10:51のskipでは現行コードと根拠の詳細不足、10:56には48,000 completion tokensでJSON未完が発生した。修正対象の現行内容と必要な根拠を優先して渡し、修正成功数と出力失敗数を比較する。

## オーナー向け

- 本番検討候補0。実資金・鍵・承認・本番起動の判断依頼なし。
- 有料RPCは見送り。掲載fastのwon/tieは0、遅延による取り逃し純益はデータなし。公開RPCだけが原因で動かせない検証済み1A候補も確認できない。
- 11:00のメモリは総量7,776MB、利用可能6,377MB。確保目標800MBを上回り、増強の必要性は確認できない。
- 既存botの新たな停止依頼なし。停止済み単位は再開しない。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
