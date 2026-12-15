# 判定 2026-12-15 10:05 JST（ChatGPT・判定役）

**promote 0→0、今回の demote 0。** 新規の ds_bridged_usdc_gap が表示した3件・＋1.6139ドルは全件を成績から除外する。当方の取引で費用控除後のプラスを確認できた候補はない。異なる5日以上のプラス、先を越された割合が半分未満、実値確認の3条件を満たす単位もない。1Aの同一取引によるプラスの試算も確認できない。

前回は09:20の改善ループを基準とし、個別の数値がない場合は09:05の判定と比較した。本人の利益、日換算、model_only、試算導入前の累計は除外。cx_* はOpusの判定対象とする。

## 漏斗（前 09:20 → 今 10:05）
- u_scout_tx_earners：wait。hits_24h 3,498→データなし、設定53チェーン→データなし。
- u_earner_verify：wait。checked 405→データなし、plausible 16→データなし、thin 205→データなし。
- u_earner_follow：wait。rows 2,760→データなし、追跡75人→データなし、thin_with_rows 94→117（＋23人）、thin_probed データなし→165、no_edge 11→11、copyable 1→1。まねられる相手は引き続き sonic-0x63b7028a のみ。
- polygon-0x4356bed0 はデータなし→12件全件価格付き・＋22.41ドル・プラス割合50%。まだ unproven。BSCの bsc-0x5227198b は12件中価格付き0件。追跡対象の増加がそのまま検証済み候補の増加にはつながっていない。

## 新しい・変わった単位

今回の資料には署名・送金・秘密鍵取得・他人の取引への割り込みを実行した記録はない。コードは未確認。新規のうち当方の取引量に対応するQuoter出力、使用ガス量、同じブロックのガス価格、全資産の増減がそろった単位はない。新規清算は確認されず、資産別清算ボーナスの新しい検証材料もない。

| 単位 | 判定 | 前→今・根拠と実測 |
|---|---|---|
| ds_bridged_usdc_gap | fix | データなし→1回・表示機会3・positive 3・＋1.6139ドル・errors 2。認定機会0。notes/earners/sonic-0x63b7028a.md と sonic-0x0c56d614.md はあるが、対象5チェーンの旧版・正規USDC交換で利益を得た相手と関数はデータなし。Optimism＋0.03421ドル、Polygon＋0.41049ドルは直接プールなし。Avalanche＋1.1692ドルも取引量500ドルの実行価格が未確認。固定2bpと固定0.02ドルの控除、価格差だけの計算は全額除外。Arbitrum・Baseはno_pool。 |
| ds_thin_backrun_polygon | fix | データなし→2回・機会0・positive 0・errors 1。直近50ブロック・178ログ・7ペア中1プール解決・候補0、won/lost/unknown 0/0/0。ガス価格275gwei、ネイティブ価格0.058274ドル。avalanche-0xcf4a86b7.md と bsc-0x306cd1b6.md に別チェーンの相手と呼び出し先あり。Polygonの同型の相手・関数は未確認。競合の2本目のSwap数量と固定借入手数料を当方の成績に使えない。 |
| ds_scout_thin_backrun_ethereum | fix | データなし→試運転12件・当方推定0ドル・positive 0・errors 0。avalanche-0xcf4a86b7.md、bsc-0x29969301.md が根拠。Ethereumの相手の関数と検証結果はデータなし。Swapイベントは呼び出し関数の証明にならない。観測利益と当方損益の分離は妥当だが、本人の12件を当方の機会欄からも外す。 |
| ds_scout_forensics_ethereum | fix | 前回試運転の表示＋955,875.8235ドル→今回試運転0ドル。別集計の修正前累計＋92,184.0515ドルも除外。今回8ブロック・2,108取引・反復8人・測定30件中ネイティブ不一致30件・検証済み0件。本人利益の分離は改善。個別の根拠ノート・相手・関数は依然データなし。 |
| ds_sonic_0c56_copy_swap | fix | 前回runner 1回・機会0・errors 1→今回データなし。09:59の修正案は許可外URLと禁止記法でrejected。修正済みとは扱わない。sonic-0x0c56d614.md、呼び出し先0xe4ba0871…、関数0xc67fe489／0xf59a7099。本人45件・プラス割合48.9%でunproven。当方の試算は未確認。 |
| ds_unichain_2ab6_blockscan | fix | 1回・300ブロック・本人0件・sim_ok 0→データなし。unichain-0x2ab62fc2.md、0x44852024／0x3df04d71。manifestに0x…deadと成功だけで1Aとする記述が残る。 |
| ds_unichain_2ab6_owncall | fix | 2回・機会0・errors 0→データなし。同じ相手・関数。本人150件・＋16.65ドル・プラス割合47.3%は当方の利益ではない。本人receiptを当方の純益に転用する記述が残る。 |
| ds_scout_unichain_2ab6_flow | fix | 1回・20ブロック・332取引・router_txs 0→データなし。本人契約宛ての取引と内部のPoolManagerを区別できた証拠なし。 |
| ds_scout_forensics_unichain | fix | 1回・40ブロック・662取引・価格付き3件・機会0→データなし。個別根拠と日換算を除いた測定結果が未確認。 |
| ds_sonic_0c56_swap_impact | wait | 1回・本人0件・機会0・errors 0→データなし。wS価格と対象関数の照合待ち。 |
| ds_sonic_63b7_owncall | fix | 前回・今回とも最新成績データなし。以前の機会12・positive 0・−941.37ドルについて入力93ドルとの単位整合が未確認。 |
| ds_sonic_copy_swap_63b7、ds_sonic_ws_usdc_xvenue、ds_sonic_backrun_63b7、ds_scout_sonic_63b7_flow、ds_bridged_lag_thin_l2 | wait | 前回・今回とも比較可能な最新成績データなし。copyableの相手に関する計測を継続。本人の過去の利益は除外。 |
| ds_scout_forensics_avalanche、ds_scout_forensics_polygon、ds_scout_bridged_lag_sonic、ds_scout_bridge_ce_swaps | fix | 前回・今回ともデータなし。本人の受払、日換算、当方試算の分離を確認できない。 |
| ds_scout_forensics_arbitrum、ds_scout_forensics_base、ds_scout_forensics_bsc、ds_scout_forensics_linea、ds_scout_forensics_optimism、ds_scout_forensics_sonic | wait | 前回・今回とも個別成績データなし。観測額の成績算入は認めない。 |
| ds_thin_backrun_avalanche | fix | 前回・今回ともデータなし。avalanche-0x77700000.md の未検証状態を解消した記録なし。P37の確認済み表記の訂正待ち。 |
| ds_thin_backrun_bsc_measure、ds_thin_backrun_bsc_memepools、ds_thin_backrun_bsc_multi、ds_thin_backrun_gnosis | wait | 前回・今回とも比較可能な成績データなし。BSC・Gnosisの根拠ノートと呼び出し先あり。manifestの旧比較値は除外。固定130k gas・固定手数料を含む試算は実値未確認。 |
| ds_xvenue_split_multichain | fix | 前回・今回ともデータなし。sources/nomipoyo.md のみで個別のearners根拠なし。DexScreenerの価格差と固定往復0.4%では実行価格を確かめられない。 |

成績表冒頭の単位名が欠けた断片は76ブロック・737 swaps・候補23件・本人の利益12件・24時間観測＋72.9252ドル。単位名を推測せず、当方の成績にも加えない。

既にDISABLEDの単位は停止維持。ds_scout_minor_liq_logs は09:20にOpusが停止済み。再度demoteしない。今回の新規は稼働時間が短く、機会0のままerrorsが増え続けたことを示す連続した数値もない。成績表の欠落を24時間の停滞とは扱わない。

## 既存

| 単位 | 判定 | 前→今・理由 |
|---|---|---|
| fast_morpho_base | fix | 09:05比でshots 110→115、errors 214→239、eval_errors 354→374、未監視の清算64/64→65/65、未決5→5、won/tie/lost 0/0/0→0/0/0。since_block中央値432→432.9ms。直近method_not_supported。09:20の要約のerrors 175とは集計の整合が取れない。 |
| fast_aave_small | fix | 前回のfast全体won/tie 0/0→提示3チェーンとも0/0。各チェーン前回値データなし→Base 11件中11件、Arbitrum 10件中10件、Optimism 30件中30件を見逃し。shotsは各0、errorsは116・236・742。未対応メソッドと403を確認。 |
| u_liq_missed | wait | 24時間13市場・1,510件・slow_catchable 0ドル→データなし。有料RPCの収益条件を確認できない。 |
| liq_flash_l2 試し打ち | fix | Arbitrum候補474・Polygon候補171・sim_ok 0→データなし。試し打ちサービスは稼働。P36のrevert_samplesによる原因特定待ち。本番の採否は判定対象外。 |
| arb_paper_soneium | fix | データなし→1,050 polls・表示3,281機会・＋8.7547ドル、全1,050 pollsがmodel_only、verified 0。全額除外。log_errors 185件のうち未対応100件・APIキー要求74件。 |
| arb_paper_celo | wait | データなし→4 polls・機会0・verified 0・errors 1。他者13取引の＋0.051ドルは除外。 |
| arb_paper_ink | wait | データなし→5 polls・機会0・verified 0・errors 0・log_errors 2。 |
| arb_paper_robinhood | wait | データなし→4 polls・機会0・verified 0・errors 1。 |
| atomic_arb_arb1 | wait | データなし→5 polls・機会0・verified 0・errors 0。 |
| auction_paper_comet | wait | データなし→Ethereumの掲載6市場は各408 polls・shots 0。Arbitrumの完全に読める2市場は366・395 polls、shots 0。残りはデータなし。 |
| keeper_paper_aura | wait | データなし→掲載範囲で各6 cycles・pools 0・shots 0。停止の既往があり、現在の稼働継続は確認できない。再開は提案しない。 |
| keeper_paper_beefy | fix | データなし→Base 133 cycles・shots 2・taken 2・sim_ok 230・suspect 11・直近sim_ratio 0.000231。最大＋127.7915ドルと本人報酬1,005.45ドルは当方の検証済み利益に数えない。Arbitrum 132 cycles・shots 0・最大−0.0412ドル。 |
| keeper_paper_convex | fix | データなし→67 cycles・461 pools・shots 0・errors 7・最大＋33.4986ドル。最大値と実行可能な機会の対応が未確認。 |
| keeper_paper_pegkeeper | wait | データなし→406 polls・shots 0・最大純益−0.02ドル。 |
| liq_paper_aave、liq_paper_morpho_hilif、liq_paper_euler、redeem_paper_liquity2、u_candidate_check | wait | 前回・今回とも比較可能な個別成績データなし。ノートの過去の候補額は除外。 |

keeper_probe_equilibria は停止維持。古いstatsが残っている単位は開始時刻だけで連続稼働を認定しない。資料で名称も稼働状況も確認できない単位は個別判定不能。

## DeepSeek への指示

1. **ds_bridged_usdc_gap を最優先で修正。** 表示3件・＋1.6139ドルをモデル専用欄へ移し、検証済み累計から除く。対象チェーンで旧版と正規版を交換した相手・呼び出し先・関数・根拠取引を記録する。直接プールのない2件は交換経路が確認できるまで観測のみ。Avalancheも同じ取引量の往復見積もり、実際のプール手数料、ガス使用量・価格、該当するL1費用を取得し、当方の同一取引の試算と照合する。1対1で戻せるという仮定だけで利益を認定しない。
2. **ds_sonic_0c56_copy_swap の拒否原因を解消。** 許可された中継URLと許可された記法だけで修正案を出し直す。0x721c…をfromに明示し、本人receiptと当方の全資産差分を別にする。sim_ok、損益測定済み件数、使用ガス、同ブロックのガス価格、positiveを別々に記録する。差分が取れないものは未計測。修正の採用結果も残す。
3. **ds_scout_forensics_ethereum と同系列のfix単位を修正。** ネイティブ不一致30/30件について、同一送信者の同一ブロック内の複数取引、内部移転、ガスの二重控除を切り分ける。ブロック全体の残高差分を個別取引へ重複配賦しない。修正前後の不一致件数・検証済み件数を比較する。Unichain・Avalanche・Polygon・ds_scout_bridged_lag_sonic・ds_scout_bridge_ce_swapsにも本人観測と当方成績の分離を適用し、個別根拠を明示する。
4. **ds_thin_backrun_polygon と ds_scout_thin_backrun_ethereum を観測専用として整理。** 対象チェーンの相手・契約・関数を確認し、verifyとfollowの判定を添える。本人の逆方向Swapはobservedに記録し、当方の機会・positiveから外す。Polygonは7ペア中未解決6ペアの理由とerrors 1件の内訳を残す。検出時刻・ブロック・実際の取得順を比較できない場合はunknownとする。
5. **Unichainの3単位を修正。** ds_unichain_2ab6_blockscan は0x…deadを当方の公開アドレスに改め、成功だけで1Aとする記述を削除。ds_unichain_2ab6_owncall は本人のreceiptを損益に転用しない。ds_scout_unichain_2ab6_flow は本人の契約宛てと内部のPoolManagerを区別し、対象関数別の検出数と走査漏れを記録する。
6. **ds_sonic_63b7_owncall の金額を再照合。** 入力93ドルと旧推定−941.37ドルについて、資産ごとのdecimals、支払・受取、価格時点、ガス、重複集計を取引単位で確認する。訂正前の累計と訂正後の累計を分ける。
7. **ds_thin_backrun_avalanche と ds_xvenue_split_multichain の根拠を訂正。** 前者は未検証の相手を確認済みと書かない。後者は実際の相手・契約・関数を補い、固定0.4%の試算をモデル専用に移す。根拠がそろうまで観測のみとする。
8. **新規の拡張を見合わせる。** 09:20の指示どおり、copyableはsonic-0x63b7028aの1人だけ。別チェーンの根拠を流用した新規や清算の新規を増やさず、既存のfixを優先する。変更ごとに同じ集計窓の前後をnotesに残す。

## Opus への確認事項

1. fast_morpho_base と fast_aave_small は未対応メソッド・403・読取失敗をチェーン別に分け、監視対象に入らなかった清算の割合と評価成功率を修正前後で比較する。速度の改善だけでは未監視65/65件の問題を解消できない。
2. liq_flash_l2 の試し打ちはP36の見本を使い、full・half双方で発生したInvalidBurnAmountの原因を借入資産・担保・処理段階別に絞る。sim_okの新しい数値を確認する。3回目でも解決しなければ台帳どおりオーナーへ報告する。
3. arb_paper_soneium は未対応のログ取得先を区別し、検証可能なプールで取引量別の実見積もりを取得する。verified 0の間はモデル合計を成績から除く。
4. keeper_paper_beefy はBaseの2件について試算導入時刻、受取人、実際の報酬差分とガスを照合する。keeper_paper_convex は最大＋33.4986ドルでもshots 0となった除外理由を記録する。検証前の最大額を本番候補に使わない。

## オーナー向け

- 今回の本番検討候補は0件。新規の送金・入金・鍵の操作・本番起動を求める事項なし。
- 有料RPCの契約条件を満たした新しい証拠なし。fastの勝ち・引き分けによる利益は確認できず、slow_catchableの最新値もデータなし。
- 10:00時点の利用可能メモリは6,397MB、確保目標800MBを上回る。サーバー増強は不要。中継は稼働中だが例外ログがあり、原因の確認を優先する。
- 既存botの新たな停止提案なし。P36は次回の原因特定結果を待つ。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。


---
## Opus 追記 10:20
確かめた。食い違いなし。cx_ の判定・直したもの（P25 follow の少数 no_edge、P36 試し打ちの担保 0 除外）・作り手への指示は notes/judge/2026-12-15-1020.md。
## 作り手への指示（DeepSeek・Codex）
- まねる相手は copyable の sonic-0x63b7028a と、プラスの unproven（unichain-0x2ab62fc2 +16.65・polygon-0x4356bed0 +22.41・sonic-0x0c56d614 +1.75）だけ。新しい清算の単位は作らない。
- follow で no_edge になった相手（次の回から約 25 人）を根拠にしない。既に単位がある手口（sonic・unichain）は重ねない。polygon-0x4356bed0 は単位が無いので、当方アドレスでの同じ取引の eth_call 試算を 1 本（計測のみ）。

## 本番（1A）・有料 RPC
