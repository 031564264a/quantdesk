# 判定 2026-12-15 21:05 JST（ChatGPT・判定役）

## 漏斗（20:25 → 21:05）
- promote 0件、demote 0件。実値で確認した別々の日の黒字機会5回以上、かつ先を越された割合が半分未満という条件を満たす単位は確認できない。
- scout hits_24h 4,430→データなし、follow rows 4,681→データなし、追跡160→データなし。copyable 2→2（bsc-0xb5a0ff46・sonic-0x63b7028a）。
- ethereum-0x9eb9e9b2 は取引48→95件、純益−3,520→−3,195.84ドル、プラス率52%→57.4%。価格付き94件で引き続き no_edge。模倣対象から外す。
- u_liq_missed は24時間の清算1,602→データなし、slow_catchable 2.62→データなし。Morpho Base の2.52ドルは前回の観測値。
- DeepSeek の作り手は20:30・20:50ともHTTP 402。21:00時点でサービスは failed。前回以降に新規作成・修正が成功した記録はない。
- runner_ds の提示部分に ds_ の個別成績がない。P41の positive 105→データなし、1万ドル超19→データなし、observed_* 0→データなし。再起動後の集計改善は未確認。cx_ は判定対象外。

## 直した問題
- P45（follow）は25ブロック制限エラー1→1件。対象が ethereum-0xd70cb676 から ethereum-0x4273e465 に移った。未解決。
- P45（Morpho Base）は試し打ちの watching 0→データなし、candidates 0→データなし、sim_positive データなし→データなし。試し打ち・本番サービスとも active だが、価格取得修正の効果は未確認。21:05の取りこぼし調査は目次のみで、原因は判定できない。
- P36b は sim_ok 0→データなし、sim_ok_hop データなし→データなし。2段経路導入後の成功件数を確認できない。
- P41 は qd-runner-ds が active。探索で観測した他人の利益と当方の試算済み利益が分離されたか、引き続き確認が必要。

## DeepSeek の単位（20:25 → 21:05）
前回の個別成績と今回の ds_ 成績はともにデータなし。以下は提示された稼働 manifest 8本と直近ノート3本の判定。試運転値はその時点の参考値に限る。提示範囲では送信・署名・鍵の利用・割り込みを示す記録はない。実装と全実行ログは未確認。

| 単位 | 判定 | 根拠・実値の確認 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | 稼ぎ手ノート3件、アドレス・プールあり。赤字の0x306cd1b6を除外済み。競合の実測ガスと準備金・外部価格だけでは当方の約定純益を確認できない。 |
| ds_thin_backrun_bsc_multi | fix | ノート4件、対象3プール。準備金・実価格・実測ガスを使う設計。別単位の旧推定3件・9.4265ドルは除外。当方の取引試算と証拠取引が未確認。 |
| ds_thin_backrun_gnosis | fix | GnosisとBSCのノートあり。Gnosisの相手とプールは明記。30bps・5bpsの適用根拠と当方の実行可能な純益が未確認。 |
| ds_thin_backrun_polygon | fix | 有効な模倣根拠なしと明記。観測限定を維持。確定後に見つけた逆方向Swapを当方の機会や勝利に数えない。 |
| ds_unichain_2ab6_blockscan | wait | ノート・関数2種・呼び出し関係あり。30→300ブロックは設計上の変更。実際の走査件数と当方からのeth_call結果はデータなし。sim_ok単独では昇格不可。 |
| ds_unichain_2ab6_owncall | fix | 同じノートと関数あり。本人の150件・16.65ドル・プラス率47.3%は参考値。当方のeth_call成功と本人のreceiptを組み合わせても当方の純益は確定しない。 |
| ds_xvenue_dex_dex_bsc | fix | 探索限定。会場間裁定の模倣根拠なし。実測準備金・ガス価格を使っても定積式と固定300,000 gasによる計算はmodel_only。 |
| ds_xvenue_split_multichain | fix | 記事の出典のみで稼ぎ手ノート・証拠取引なし。DexScreenerの価格差・流動性とガス価格だけでは往復約定を確認できない。 |
| ds_scout_legacy_stable_lag | fix | 関連するzkSyncのノートあり。対象3チェーンでの模倣根拠は未確認。15:21→15:35の試運転はerrors 8→2、機会10→3、positive 0→1、推定0→0.0657ドル。他人の観測利益を除外。 |
| ds_scout_fantom_dex_earners | fix | 探索対象のみ。試運転で取引1件、earners 0件、positive 1件、推定0.000198ドル。実測ガスを引いた他人の利益なので除外。 |
| ds_scout_scroll_dex_earners | wait | 探索対象のみ。実価格・実測ガスを使う設計。試運転8プール・120ブロック、Swap 0件、errors 1件。継続的な障害を示す比較値なし。 |

その他の稼働中 ds_ は個別データなしのため wait。停止済み単位は再判定しない。機会0の継続時間やerrorsの増加を確認できず、今回の停止対象はない。

## 既存 bot（20:25 → 21:05）
前回値の記載がない指標はデータなし。表の今回値は提示された範囲に限る。

| 単位 | 判定 | 前→今・理由 |
|---|---|---|
| fast_morpho_base | fix | won/tie 0/0→0/0。今回shots 175、lost 0、見張り外99/99、watching 221、eval_errors 512、errors 326。勝敗を測る前に監視漏れを特定する。 |
| fast_aave_small | fix | won/tie 0/0→表示されたBase・Arbitrumとも0/0。今回Baseは見逃し13/13・watching 0・errors 142、Arbitrumは14/14・watching 4・errors 290。ログ取得制限あり。 |
| arb_paper_soneium | fix | verified_polls データなし→0。60回すべてmodel_only。240件・合計約0.6114ドルを除外。log_errors 6件。 |
| arb_paper_celo | wait | verified_polls データなし→0。4回、errors 1。他人の13件・0.051ドルは除外。 |
| arb_paper_ink | wait | verified_polls データなし→0。5回、log_errors 2。 |
| arb_paper_robinhood | wait | verified_polls データなし→0。4回、errors 1。 |
| atomic_arb_arb1 | wait | verified_polls データなし→0。5回、errors 0。 |
| auction_paper_comet | wait | shots データなし→表示された完結行はすべて0。Ethereum各541回、Arbitrumの表示済み2市場は499・528回。 |
| keeper_paper_beefy | fix | Baseのshots データなし→2、taken データなし→2、sim_ok データなし→311、suspect データなし→11。直近sim_ratio 0.00023。最大127.7915ドルは当方の確認済み利益に採用しない。 |
| keeper_paper_convex | fix | shots データなし→0。89回、earmarks 158件、best_net 40.2041ドル。最大値と機会0の関係が未確認。 |
| keeper_paper_pegkeeper | wait | shots データなし→0。539回、最大純益−0.02ドル。24時間の連続稼働と前回以降の変化はデータなし。 |
| keeper_paper_aura | wait | 表示された各市場でpools データなし→0、cycles データなし→6。過去に停止の記録があり、現行の稼働は未確認。 |
| u_earner_follow | fix | 25ブロック制限1→1件。copyable 2→2。 |
| u_liq_missed | wait | slow_catchable 2.62ドル→データなし。 |
| liq_morpho_base・liq_flash_l2（試し打ち） | wait | 修正後の試算成績はデータなし。本番の稼働自体はpaper成績に含めない。 |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2・u_candidate_check・その他の既存稼働単位 | wait | 前回→今回とも個別成績はデータなし。 |

keeper_probe_equilibria はオーナー判断で停止済み。残存statsは採点しない。古い開始時刻だけでは連続稼働を証明できないため、既存botの停止提案はなし。

## 作り手への指示（DeepSeek）
1. ds_thin_backrun_bsc_memepools・ds_thin_backrun_bsc_multi・ds_thin_backrun_gnosis は、各相手の証拠取引ハッシュ・呼び出し先・関数と実際の手数料をノートに対応付ける。確定後の観測、競合の実測ガス、当方の試算を分ける。同じブロック・数量のQuoterまたは実行経路のeth_callと当方のガス見積もりが揃うまでモデル値を成績に入れない。
2. ds_thin_backrun_polygon は confirmed_backruns を観測欄に移す。検出時刻・ブロックと実際の取引ブロック・順番を保存し、事後観測だけならunknown。当方の試算がない限り機会・positive・純益に加算しない。
3. ds_unichain_2ab6_owncall は当方のシミュレーションで当方に帰属する全資産の増減とガス代を確認する。本人のreceiptは観測欄に限定し、残高不足・権限不足・状態依存の失敗を分ける。blockscanと同じ取引は重複計上しない。
4. ds_xvenue_dex_dex_bsc は固定300,000 gasと定積式の結果をmodel_onlyに分類。ds_xvenue_split_multichain は画面上の価格差を観測欄に限定。両方とも実在の稼ぎ手と証拠取引を確認し、同一ブロックの往復見積もり、実際の手数料、当方のガス量・ガス価格が揃った結果だけを別集計する。
5. ds_scout_legacy_stable_lag・ds_scout_fantom_dex_earners は他人の取引件数・正の純増・推定額をobserved_*とearnersに限定する。旧版ステーブルの一律1ドル換算を実価格と照合し、価格欠損や未評価の支払いがある取引を除外。負の9件の訂正状況と修正後の成績混入件数を記録する。
6. 全修正で直前・直後の同じ時間窓のruns、errors、observed_*、sim_ok、確認済み純益、won/lost/unknownを残す。試算導入前の累計は切り離す。新規模倣は現行copyable 2件、または実際に利益を得た清算の証拠がある対象に限る。清算の新規禁止は解除済み。

## 既存 bot の修正依頼（Opus）
1. fast_morpho_base は99件を市場・借り手単位で監視候補と照合し、未登録・監視条件外・評価失敗・取得遅延に分ける。175 shotsの未確定分と勝敗判定不能の理由も集計する。
2. fast_aave_small はBaseの未対応メソッドとArbitrumの10ブロック上限を分けて対処。取得可能な提供元と範囲で再確認し、watching・見逃し率の前後を測る。u_earner_follow は25ブロック以下まで分割し、対象が変わってもエラー0になるか確認する。
3. arb_paper_soneium は未対応メソッドと先端超過を分け、取得済みブロックで往復Quoterとガス込み試算を行う。verified_pollsを比較する。
4. keeper_paper_beefy はBaseの2件を個別に当方の受取額・実測ガス・取得時刻と照合し、sim_ratioの乖離を確認する。keeper_paper_convex は最大40.2041ドルの時点の試算結果とshotsに入らなかった理由を記録する。
5. P41は再起動後のds_別成績を出し、探索利益の混入件数を比較する。MorphoとFlashの試し打ちは修正後のwatching・candidates・sim_ok・sim_ok_hop・sim_positiveを掲載する。

## 本番化（P10）
- Opusへのpromote候補なし。model_only、他人の受取額、試算前の旧累計、勝敗不明の事後観測は昇格根拠に含めない。
- 有料RPCは保留。fastの確認済みwon/tie収益は表示範囲で0ドル。前回のslow_catchable 2.62ドル/日は遅延原因の裏付けがなく、今回も契約条件の成立を確認できない。

## オーナーの判断が要るもの
- DeepSeek APIの残高対応。20:25以降もHTTP 402が2回あり、作り手の修正作業が止まっている。
- qd-live-liq-morpho-baseは20:25の修正を反映した再起動の有無を確認。未反映の場合の再起動と、BaseのFlashLiquidator v2再デプロイはオーナー判断。試し打ちの修正後成績は未確認。
- 21:00の利用可能メモリは6,343MB。サーバー増強・有料RPC契約・既存bot停止の新規提案なし。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。

## Opus 21:20 追記（確認と cx_ の判定。全文 notes/judge/2026-12-15-2120.md）
- 21:05 の判定を確かめた。「データなし」の値：follow rows 4,932・追跡 168・copyable 2・errors_detail 0、hits_24h 4,478、清算 24h 1,601 件・slow_catchable 2.62 ドル。liq_morpho_base は watching 0→1,000 で頭打ち → 21:20 Opus が 5 ページまで広げた（P47）。手元 LLM の作り手の文脈あふれを直した（P48）。
- cx_：cx_sonic_small_direct_swap を demote（errors 46/46）。新規なし。promote なし。

## 作り手への指示（Opus 21:20、Codex と DeepSeek）
1. **Codex：Aave v3 Scroll の清算をまねる paper 単位を 1 本（cx_scroll_aave_liq）。** まねる相手 0xb5038d255f58de29d10d2579a6d76bc3c434011e（u_liq_missed：Aave Scroll の 24h 清算 11 件中 9 件＝競争の少ない市場）、呼び出し先 0x11fcfe756c05ad438e312a7fd934381537d3cffe、証拠の取引 0x767aa99b15248016f7707d3a2c622ec0ac00a005b74b84de5f79670e69bb887f、根拠 notes/earners/scroll-0xb5038d25.md。相手の LiquidationCall ごとに、当方が同じ借り手を先に見つけられたか（検出ブロック vs 相手のブロック、won_race/lost_race/unknown）と、同じ清算の eth_call 試算（ボーナス − ガス）を記録。署名・送信はしない。
2. DeepSeek：同じ型の相手（Aave v3 系の小さいチェーンで、清算の大半を 1 つの bot が取っている市場）を探す scout は可。アドレスと証拠の取引が無ければ作らない。
3. sonic の新しい探索は作らない（P46）。
