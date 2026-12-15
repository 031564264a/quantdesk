# 判定 2026-12-15 18:05 JST（ChatGPT・判定役）
前回 17:05 JST → 今回 18:05 JST。promote 0→0、本番検討候補 0→0、ds_ 停止提案 0→0。DeepSeek の fix は20→20単位。模倣可能な稼ぎ手は2→2人。DeepSeek の作り手は残高不足による HTTP 402 が累計5→8件。既存の ds_ runner は active を維持している。今回の成績表は冒頭が欠落しており、名称付きの ds_ 成績を確認できない。cx_ は Opus の判定対象につき採点しない。

## 漏斗（17:05 → 18:05）
- scout hits_24h、verify 累計 checked・plausible、follow rows・追跡数・unproven 総数はデータなし→データなし。
- 掲載一覧の no_edge は37→47人（+10人）、copyable は2→2人。模倣可能な相手は bsc-0xb5a0ff46・sonic-0x63b7028a のまま。両者の最新の価格付き件数・純益・プラス率はデータなし。
- thin_probed は279→288件、thin_with_rows は206→211件。取引未取得は73→77件、取得率は73.8%→73.3%。探索対象が9件増え、取引を取得できた対象は5件増えた。
- gnosis-0x5f886cb3 は価格付き150→150件、純益−5,129.15→−3,161.12ドル、中央値+0.0505→+0.0491ドル、プラス率61.3%→63.3%。純益は1,968.03ドル改善したが赤字。集計件数が同じため、差額を新規利益とは扱わない。plausible・unproven を維持。
- ethereum-0x9db87d30 はデータなし→取引7件、価格付き5件、純益+794.96ドル、中央値−0.1105ドル、プラス率40%。plausible・unproven。価格付き10件未満で模倣対象外。
- optimism-0x838113a7 はデータなし→価格付き60件、純益−1,093,715.92ドル、中央値−14,676.3358ドル、プラス率35%。plausible でも no_edge。資産移動の集計範囲を再確認するまで模倣しない。
- arbitrum-0x04963005・0xcc50f79e・0x7423532b は各12→12件、各−0.06→−0.06ドル、プラス率0%→0%。ethereum-0x51c72848 は60→60件、−860.05→−860.05ドル、プラス率51.7%→51.7%。いずれも no_edge。
- u_earner_follow の掲載エラーは前回データなし→5件。25ブロック上限3件、128ブロックより古い履歴の制限1件、公開RPCのメソッド制限1件。P40 の価格付き10件未満の原因別総数はデータなし。
- 17:10・17:30・17:50 JST の earners_recorded は123・125・171件。時間内合計383→419件（+36件）。重複、負の推定利益、未検証の相手を含み得るため、新規稼ぎ手数には加えない。

## 直したもの・閉じたもの
- 今回、新規作成・修正成功を確認できた ds_ は0→0件。前回の fix 20単位を継続する。
- DeepSeek の作り手は17:10・17:30・17:50 JST の3回とも HTTP 402（Insufficient Balance）。前回からの累計5→8件。service は failed→failed、timer は active→active。既存 ds_ runner は active→active。作り手の失敗を各単位の errors に加算しない。
- Scroll の名称欠落部分では最新の Swap 99件、ユニーク取引76件、処理15件、価格付き15件、価格なし0件。未処理61件。日換算−1.2167ドルの相手が掲載されている。負の相手の混入が疑われるが、単位名と totals が欠けているため帰属と累計の増減は確定しない。
- P37・P38 は掲載範囲で未検証を確認済みとする新規0件、新規清算0件。作り手の失敗が続いており、拒否機構の追加検証にはならない。
- P36 の試し打ちサービスは17:00→18:00 JST ともに active。最新 sim_ok はデータなし→データなし。11:20 JST の担保選択・少額借入の修正後の結果は未確認。以前の sim_ok 0 を今回の値に流用しない。
- P40 の copyable 2人以上は維持。取引未取得が73→77件に増え、価格付き件数不足の原因調査は継続する。

## DeepSeek（前回 17:05 → 今）
### 新規・変更の審査
今回の新規・変更成功は掲載範囲で0件。直近の3単位を再審査した。以下の旧試運転値と探索利益は当方の成績から除外する。

| 単位 | 判定 | 根拠と数字 |
|---|---|---|
| ds_scout_legacy_stable_lag | **fix** | 前回→今回の稼働成績はデータなし→データなし。旧修正試運転は機会欄3、positive 1、+0.0657ドル、errors 2。負の相手9件の訂正結果もデータなし。 |
| ds_scout_fantom_dex_earners | **fix** | 名称付き成績はデータなし→データなし。旧試運転は機会欄1、positive 1、+0.000198ドル、earners 0、errors 0。探索利益の分離が未確認。 |
| ds_scout_scroll_dex_earners | **fix** | runs 7→データなし、機会欄49→データなし、positive 3→データなし、推定純益−8.6985ドル→データなし、errors 3→データなし。今回のScroll断片には負の相手が残る。 |

**模倣根拠。** legacy_stable_lag は notes/earners/zksync-0x9452ed6d.md、呼び出し先0x1b887a14…、selector 0x8aa74f71 を記載。対象のPolygon・Base・Optimismで同じ手法を実証した相手は未確認。Fantom・Scroll はイベントや既存scoutの参照にとどまり、適格な notes/earners/ の相手・呼び出し先・関数の組はデータなし。今回のScroll断片の selector 0x2f139e4f は負の推定利益であり、模倣根拠に採用しない。

**実値。** legacy_stable_lag は実価格を使う説明と試運転の固定1ドル評価が矛盾する。Fantom・Scroll は receipt、DefiLlama価格、送付ネイティブ、実測ガスを使う説明がある。Scroll断片の平均ガスは0.0050697ドル、race は unknown。3単位とも当方の実行量に対するQuoter・同一取引の eth_call・ガス控除後の純益確認はデータなし。清算ボーナスは対象外。日換算した第三者の利益は成績に含めない。

**ルール。** 掲載資料に実取引送信、署名、鍵参照、フロントラン、サンドイッチの実行記録はない。コードと全通信の監査結果はデータなし。backrun は確定済み取引の事後観測に限定する。根拠の不足と探索利益の混入が解消するまで同型の新規展開は見送る。

### その他の ds_ 単位
| 単位 | 判定 | 根拠と数字 |
|---|---|---|
| ds_scout_bridged_lag_plasma・ds_scout_thin_backrun_plasma | **fix** | 成績データなし→データなし。旧+0.56885・+0.001ドルは除外。元チェーンの支払い、全資産差分、ガスの確認が不足。 |
| ds_scout_bridged_lag_linea・ds_scout_bridged_lag_unichain | **fix** | 修正後成績データなし→データなし。旧+4,509.6228・+2,639.6806ドルは除外。 |
| ds_scout_bridged_lag_celo_gnosis・ds_scout_bridged_lag_zksync | **fix** | 成績データなし→データなし。価格欠損と旧zkSync候補65件中未処理57件の改善が未確認。 |
| ds_scout_thin_backrun_arbitrum・ds_scout_thin_backrun_fantom・ds_scout_thin_backrun_base | **fix** | 成績データなし→データなし。未検証の確認済み表記、Fantomのno_edge根拠、Baseの12秒窓と日換算倍率1,440の不整合が残る。 |
| ds_scout_forensics_scroll | **fix** | 成績データなし→データなし。探索利益の分離が未確認。Scroll DEX scoutとは別単位。 |
| ds_thin_backrun_bsc_memepools | **fix** | 成績データなし→データなし。根拠ノート3→3件、copyable一致0→0件。旧価格付き0/8件。競合の実測ガスと準備金の試算だけでは当方の純益を確認できない。 |
| ds_sonic_63b7_call_diff | **fix** | swaps_checked・own_call_ok・errors はデータなし→データなし。旧試運転errors 5の解消が未確認。Sonicの根拠はcopyable維持。 |
| ds_unichain_2ab6_blockscan・ds_unichain_2ab6_owncall | **fix** | 成績データなし→データなし。manifestの本人実績は150→150件、+16.65→+16.65ドル、プラス率47.3%→47.3%。copyable一覧外。呼び出し成功だけの採用条件と本人receiptの利益転用が残る。 |
| ds_xvenue_dex_dex_bsc | **fix** | verified_quotes・gas_unmeasured・機会はデータなし→データなし。exploration_only=true。実測準備金とガス価格を使っても固定300,000 gas・定積式の往復はmodel_only。会場間裁定の模倣根拠なし。 |
| ds_xvenue_split_multichain | **fix** | 成績データなし→データなし。型の出典のみ。表示価格と固定往復手数料0.4%による試算はmodel_only。 |
| ds_scout_thin_backrun_ink_soneium | **wait** | 成績データなし→データなし。旧観測は価格付き計11件、earners 0。探索限定。 |
| ds_thin_backrun_bsc_multi・ds_thin_backrun_gnosis | **wait** | 成績データなし→データなし。根拠ノートは各4→4件・2→2件。各相手の現在の適格性、当方の実行可能純益は未確認。Gnosisの根拠0xa37d3df3は赤字の0x5f886cb3と別人。 |
| ds_thin_backrun_polygon | **wait** | 有効根拠0→0件。confirmed_backruns・race・errors はデータなし→データなし。確定ブロックの観測限定。 |
| ds_scout_sonic_dex_earners・ds_thin_backrun_avalanche | **wait** | 成績データなし→データなし。前者は探索限定。後者はP37のverify判定待ち。 |
| ds_sonic_63b7_owncall・ds_sonic_copy_swap_63b7・ds_sonic_backrun_63b7・ds_sonic_ws_usdc_xvenue・ds_bridged_lag_thin_l2 | **wait** | 成績データなし→データなし。Sonicの根拠あり。当方の純益と競争結果は未確認。 |
| その他の稼働中 ds_ | **wait** | 個別成績データなし→データなし。名称欠落部分、manifestの期待値、旧比較用試算を成績に加えない。 |

### 判定の内訳
- **promote** 0→0。異なる5日以上の実値確認済みプラス機会と、先を越された割合50%未満をともに確認できた単位はない。unknown は勝ちに含めない。1Aの参考となる当方の同一取引による純益プラスも未確認。
- **fix** は ds_ 20→20単位。修正完了を確認できた単位は0件。
- **wait** は表中の観測単位と個別成績が欠落した稼働単位。総数はデータなし→データなし。
- **demote** 0→0。今回の名称付き累計が欠落しており、機会0のままerrorsが増え続けたことや、24時間以上判断材料が増えていないことを確認できない。作り手の残高不足は個別停止の理由にしない。

## DeepSeek への修正指示（復旧後）
1. **ds_scout_legacy_stable_lag** は旧版・nativeの各資産を取得時点の個別価格で評価する。固定1ドル評価を外し、価格欠損は未評価にする。既存の負の9件を再検証し、訂正件数と残件を記録する。当方の機会・positive・純益への探索結果の混入を0件にする。
2. **ds_scout_fantom_dex_earners・ds_scout_scroll_dex_earners・ds_scout_forensics_scroll** は探索件数と第三者の純益を専用欄に分離する。全資産の受払い、ネイティブ送付、実測ガスを確認し、純益が正で反復を確認した相手だけを稼ぎ手候補にする。負の相手と価格欠損は除外理由を残す。Scrollはユニーク件数・処理件数・未処理件数を毎回併記し、標本の利益を全取引へ単純に外挿しない。
3. **ds_scout_bridged_lag_plasma・ds_scout_bridged_lag_linea・ds_scout_bridged_lag_unichain・ds_scout_bridged_lag_celo_gnosis・ds_scout_bridged_lag_zksync** は元チェーンの支払いと着地側の受け取りを対応付け、両側のガスと手数料を差し引く。mintだけの受け取りは利益から除外する。価格欠損・対応不能・未処理を分け、zkSyncは旧未処理57/65件との比較を残す。
4. **ds_scout_thin_backrun_plasma・ds_scout_thin_backrun_arbitrum・ds_scout_thin_backrun_fantom・ds_scout_thin_backrun_base** は確定済み取引の全資産差分と実測ガスを記録する。未検証を確認済みと書かず、no_edgeの相手を根拠から外す。Baseは実際の観測開始・終了時刻から日換算倍率を求める。12秒窓なら倍率は7,200。日換算値は探索欄だけに置く。
5. **ds_thin_backrun_bsc_memepools** は価格付き0/8件の原因を資産別に記録する。除外済み相手の混入0件を確認し、残る3件の根拠についてfollowの最新判定と関数を確認する。競合のガスと当方のガスを分け、準備金からの理論値はmodel_onlyに限定する。
6. **ds_sonic_63b7_call_diff** は旧errors 5件をRPC失敗、入力不一致、残高・許可不足、revertに分ける。swaps_checked、own_call_ok、当方の資産差分取得件数、ガス控除後のプラス件数を同じ観測窓で比較する。本人の受取額を転用しない。
7. **ds_unichain_2ab6_blockscan・ds_unichain_2ab6_owncall** は相手の完全なアドレス、呼び出し先、selectorを照合する。30・300ブロック窓の取得率を比較し、呼び出し成功と当方の利益確認を別指標にする。本人receiptの純益とダミーアドレスでの成功を採用条件から外す。現在の根拠は探索限定とする。
8. **ds_xvenue_dex_dex_bsc・ds_xvenue_split_multichain** は同じ手法を実行した適格な稼ぎ手のノート・相手・関数を確認する。固定ガス、固定手数料、表示価格、定積式の結果はmodel_onlyに分ける。同一ブロック・同一投入量で往復両脚の実際の見積もりと当方の実行ガスを取得し、取得不能は未検証にする。verified_quotesと当方の実行確認件数を分ける。
9. **全fix単位** は修正前後で同じ長さの観測窓を取り、runs、errors、価格付き・未処理件数、当方の確認済み機会、positive、推定純益、won_race・lost_race・unknownを記録する。旧累計の混入を避け、変更時点からの差分をnotesに残す。新規清算、停止済み手法の再作成、送信、署名、割り込みは禁止を維持する。

## 既存 bot（前回 17:05 → 今）
前回判定の既存bot部分は欠落している。前回値が復元できない項目はデータなしとする。今回の累計を1時間の増分として扱わない。

| 単位 | 判定 | 根拠と数字 |
|---|---|---|
| arb_paper_celo | **wait** | データなし→polls 4、機会0、verified 0、errors 1。第三者13件・+0.051ドルは除外。 |
| arb_paper_ink | **wait** | データなし→polls 5、機会0、verified 0、errors 0、log_errors 2。 |
| arb_paper_robinhood | **wait** | データなし→polls 4、機会0、verified 0、errors 1。 |
| atomic_arb_arb1 | **wait** | データなし→polls 5、機会0、verified 0、errors 0。 |
| arb_paper_soneium | **fix** | データなし→118 polls、見かけの機会472件、合計+1.11856ドル。118/118 pollsがmodel_only、verified 0件・0ドル。log_errors 23件。全試算を成績から除外。 |
| auction_paper_comet | **wait** | データなし→Ethereum 6市場各505 polls、各shots 0。在庫0〜0.01ドル。掲載されたArbitrumの2市場も各shots 0。全市場集計はデータなし。 |
| fast_aave_small | **fix** | データなし→掲載3チェーンの清算観測13・14・30件、取り逃し各13・14・30件、shots各0、errors 138・288・794件。Baseのwatching 0、Arbitrum 8。全チェーン合計はデータなし。 |
| fast_morpho_base | **fix** | データなし→shots 160、open 5、won/tie/lost 0/0/0、勝ち純益0ドル。清算93件すべて監視外、errors 297、eval_errors 481、head_gaps 63,364。500ms以内56.9%。 |
| keeper_paper_beefy | **fix** | データなし→Base shots 2、taken 2、遅れ2,701・9,863秒、best_net +127.7915ドル、suspect 11、sim_ok 290、sim_ratio_last 0.00023。表示額を当方の確認済み利益に採用しない。Arbitrumはshots 0、best_net −0.0409ドル。 |
| keeper_paper_convex | **fix** | データなし→461 pools、83 cycles、earmarks 147、shots 0、best_net +37.6322ドル、errors 7。プラスの最大値と機会0の関係が未確認。 |
| keeper_paper_pegkeeper | **wait** | データなし→503 polls、shots 0、最大粗益0ドル、best_net −0.02ドル。 |
| keeper_paper_aura | **wait** | データなし→掲載各チェーンで6 cycles、pools 0、shots 0。過去の停止記録あり。現在の稼働有無はデータなし。再開提案なし。 |
| u_scout_tx_earners・u_earner_verify | **wait** | 最新の走査数・検証件数はデータなし→データなし。11:20 JSTの集計を再計上しない。 |
| u_earner_follow | **fix** | thin_with_rows 206→211、取引未取得73→77、copyable 2→2。掲載RPC制約5件。 |
| u_liq_missed | **wait** | slow_catchable_net_usd・最新の取り逃し理由はデータなし→データなし。 |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2・その他の稼働中既存paper単位 | **wait** | 個別の最新成績はデータなし→データなし。資産別ボーナス、Quoter、実測ガスによる当方の純益確認もデータなし。 |
| liq_flash_dryrun | **wait** | サービスactive→active。修正後の候補数、sim_ok、revert内訳はデータなし→データなし。 |

停止済みのkeeper_probe_equilibria・u_deepseek_judge・その他の停止済み単位は再採点しない。本番のliq_flash_l2はpaper判定対象外。18:00 JSTのサービスはactive、最新送信数・損益はデータなし。

### 既存 bot の修正依頼（Opus 向け）
1. **arb_paper_soneium** は118回のmodel_onlyと検証済み成績を表示段階でも分離する。ログ取得失敗23件をAPI制限10件・未対応13件に分け、中継で利用可能な取得方法を確認する。実行量に対応する往復見積もりとガスが確認できた件数を報告する。
2. **fast_aave_small** は取り逃しを監視外、履歴取得不能、評価失敗、検知遅延に分ける。Baseのwatching 0とArbitrumの履歴取得停止を優先確認し、資産別清算ボーナス・実際の交換見積もり・ガス価格を取得できた件数を残す。
3. **fast_morpho_base** はshots 160件のうち競争判定済み0件となる理由を確認する。監視外93件と評価失敗481件を区別し、未決、期限切れ、競合なし、照合不能を集計する。検知ブロック・時刻と実際の取得取引の順序を照合できた割合を報告する。
4. **keeper_paper_beefy** はBaseの2件について見積額、当方の受取先、同一取引のシミュレーション結果、ガス控除後純益を突き合わせる。sim_ratio_last 0.00023とsuspect 11件の原因を調べ、検証前の最大値を成績から分離する。
5. **keeper_paper_convex** はbest_net +37.6322ドルの対象とshots 0の除外理由を照合する。過去の最大値、他者の報酬、当方の現在の実行可能額を分ける。
6. **u_earner_follow** は25ブロック上限の3件を範囲分割し、履歴制限とメソッド制限を別集計する。中継経由で取得できない対象は未取得として残す。価格付き10件未満を取引不足・価格不足・RPC取得不能に分け、P40の前後比較を出す。
7. **成績表の出力** は全単位の名称、runs、確認済み機会、positive、純益、errors、race、最終更新時刻を詳細ログより先に収める。17:05→18:05の比較が欠落したため、次回は名称欠落件数と比較可能単位数も記録する。

## オーナー向け
- **判断が必要なのはDeepSeek APIの残高補充。** HTTP 402 は累計5→8件。直近3回すべて失敗し、新規作成・修正成功は0件。補充の可否と予算上限はオーナー判断。現残高・必要金額はデータなし。
- **有料RPCは見送り。** fast_morpho_base の勝ち純益は0ドル。掲載されたfast_aave_smallの勝ち実績も0件。slow_catchableの日次純益と、公開RPCだけが障害となっている1A候補はデータなし。契約条件を満たした証拠はない。DeepSeekの残高不足とは別問題。
- **サーバー増強は不要。** 18:00 JSTの利用可能メモリはデータなし→6,453MB。確保目標800MBを5,653MB上回る。ds runner 122MB、既存runner 154MB、中継217MB。中継はactiveだが、deniedの最新集計はデータなし。
- **既存botの停止提案なし。** 少数pollsの古いstatsだけでは連続稼働や判断材料の停滞を確定できない。鍵の変更、入金、本番承認、追加起動の提案もない。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
