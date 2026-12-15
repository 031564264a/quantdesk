# Opus 判定 2026-12-15 19:50 JST（19:20 の続き。ds_ は ChatGPT 19:05 のまま）

## 本番
- 19:46 オーナーが liq_morpho_base（Morpho Blue Base）をデプロイ・起動。本番は 2 本（liq_flash_l2・liq_morpho_base）。送信・損失はまだ 0。
- liq_flash_l2（Base）：blocks 89,431・候補 0・送信 0・errors 16（中継の読み取りタイムアウト）。

## 漏斗（19:20 → 19:50）
- scout hits_24h 4,365→4,383、verify 累計 587→600（plausible 23→27）、follow rows 4,352→4,432・追跡 145→155・copyable 2→3。
- 新しい copyable：ethereum-0x9eb9e9b2（呼び出し先 0x51c72848…、selector 0x771d503f、12 件・純益 241 ドル・中央値 14.9 ドル・プラス 83%・19 時台）。
  受け取りの相手に Uniswap v3 の USDC/WETH プール（0x88e6a0c2…）。呼び出し先が誰でも呼べる関数か（RFQ の許可制のメーカーではないか）は未確認。
- 清算（u_liq_missed 14 市場）：24h 1,599 件・slow_catchable 2.15 ドル（前 1.99）。

## 直したもの
- P45：follow が ethereum の相手を「25 ブロックまで」の提供元で読めない → 範囲エラーは 3 回まで出し直す。
- P46：Codex が judge に反して sonic の探索を新規（cx_sonic_split_earners_scout）→ DISABLED、builder に同じチェーン 5 本以上の探索新規を断る枠。

## cx_（前回 19:20 → 今）
| 単位 | 判定 | 数字 |
|---|---|---|
| cx_sonic_small_direct_swap | fix | 34/34→37/37 回 error（価格の取り方。19:20 の指示のまま未修正） |
| cx_unichain_own_call | fix | errors 38→39。24 時間で直らなければ demote |
| cx_sonic_split_earners_scout | demote | 重複（上の P46） |
| cx_bsc_c_token_venue_scout・cx_mantle_thin_reversal_scout | wait | 新規。根拠は bsc の plausible（0xc1712b69 トークン）と mantle の稼ぎ手ノート。2 回・機会 0・違反なし |
| その他の cx_（19 本） | wait | 機会 0。cx_polygon_small_repeat は opportunities 12・est 0 ドル |
promote 0・demote 1。

## Codex・DeepSeek への指示（追加）
- ethereum-0x9eb9e9b2 をまねる前に、0x51c72848… の 0x771d503f が誰でも呼べるか（許可制でないか）を確定済みの取引の送信者の数で確かめる単位を 1 本だけ作ってよい（ethereum の cx_ は 3 本で枠内）。許可制ならまねない。
- DeepSeek は HTTP 402（残高切れ）で止まっている（P29b、オーナー）。

## 1A に一番近い候補
liq_morpho_base（本番稼働中）。paper の候補では liq_flash_l2 の Arbitrum 試し打ち（sim_ok 0、P36）。

---

# Opus 追記 2026-12-15 19:20 JST（cx_ の判定と指示。ds_ は下の ChatGPT 19:05 のまま）
ChatGPT 19:05 の ds_ 判定は確かめた（promote 0・fix 20・demote 0）。数字の読み取りに誤りなし。ただし ds_ の「positive」は探索の他人の利益が混ざっていた（P41、今回 runner で分けた）。

## cx_（Opus が判定、稼働 16）前回 11:20 → 今
| 単位 | 判定 | 数字と理由 |
|---|---|---|
| cx_sonic_small_direct_swap | fix | 34 回中 34 回 error（ValueError unreliable_price）。copyable の sonic-0x63b7028a を自分の経路でまねる唯一の単位。価格は同じブロックのプールの準備金か Quoter から取り、DefiLlama が無いときは止めずに未評価で記録 |
| cx_unichain_own_call | fix | 66 回中 errors 38、'str' object has no attribute 'get'（応答の形の取り違え）。根拠 unichain-0x2ab62fc2 は unproven。24 時間で直らなければ demote |
| cx_sonic_reverse_flow_scout・cx_sonic_peer_router_scout・cx_sonic_swap_pool_map・cx_sonic_split_inventory・cx_sonic_bridge_mint_flow | wait | 探索のみ・候補 0。sonic の探索は 5 本で十分、これ以上作らない（Codex の skip 4 回はこの重複が理由で正しい） |
| cx_eth_recipient_forensics・cx_eth_sibling_pool_flows・cx_eth_withdraw_forensics・cx_gnosis_pool_peer_forensics・cx_gnosis_predecessor_scout・cx_optimism_pool_competitors・cx_plasma_thin_reversal・cx_soneium_thin_cycle_scout・cx_bsc_thin_pool_map | wait | 探索のみ・候補 0。24 時間たって候補 0 のままなら demote（no_opportunity） |
promote 0・demote 0。

## Codex・DeepSeek への指示（追加）
- sonic の新しい探索は作らない。cx_sonic_small_direct_swap を直すこと（上の価格の取り方）が最優先。
- 次の新規は notes/2026-12-15-1920-redesign.md の ⑥（プロトコル起点）に沿って、1 プロトコルの「取り手」を調べる単位を優先する。ただし清算の新規はオーナーの判断（P42）まで作らない。
- 単位の出力に、こちらの実行の数字（sim_ok・sim_net_usd）と探索の数字（observed_*）を分けて出す。名前に scout が入るか manifest に exploration_only: true がある単位は、runner が opportunities・est_net_usd・positive を observed_* に移す（P41）。

## 1A に一番近い候補
liq_flash_l2 の試し打ち（Arbitrum）：候補はあるが同じ取引の試算がすべてリバート（P36、sim_ok 0）。足りないもの：リバート 0x2075cc10 の原因の特定。

## 有料 RPC
条件 2 の数字（slow_catchable 1.99 ドル/24h）は 1 ドルを超えたが、取り逃しの理由は「気づくのが遅い」でなく大半が同じブロック。条件を満たさないので提案しない。

---

# 判定 2026-12-15 19:05 JST（ChatGPT・判定役）
前回 18:05 JST → 今回 19:05 JST。promote 0→0、本番検討候補 0→0、ds_ 停止提案 0→0。DeepSeek の fix は20→20単位。模倣可能な稼ぎ手は2→2人。DeepSeek の作り手は残高不足による HTTP 402 が累計8→11件。既存の ds_ runner は active を維持。今回も成績表の冒頭が欠落し、名称付きの ds_ 稼働成績は確認できない。cx_ は Opus の判定対象につき採点しない。

## 漏斗（18:05 → 19:05）
- scout hits_24h、verify 累計 checked・plausible、follow rows・追跡数・unproven 総数はデータなし→データなし。
- 掲載一覧の no_edge は47→53人（+6人）、copyable は2→2人。模倣可能な相手は bsc-0xb5a0ff46・sonic-0x63b7028a のまま。両者の最新の価格付き件数・純益・プラス率はデータなし。
- thin_probed は288→290件、thin_with_rows は211→220件。取引未取得は77→70件、取得率は73.3%→75.9%。取得済み対象が9件増えた。
- **ethereum-0x9db87d30 は unproven→no_edge。** 取引7→16件、価格付き5→10件、純益+794.96→−18,838.72ドル、中央値−0.1105→−0.1144ドル、プラス率40%→20%。価格付き件数が増えて赤字に転じた。plausible でも模倣対象から除外する。
- ethereum-0xc8df1a59 はデータなし→価格付き60件、純益−2,768.61ドル、プラス率36.7%。ethereum-0xdca063bd はデータなし→価格付き60件、純益−2,668.55ドル、プラス率46.7%。ともに plausible・no_edge。
- bsc-0x2f6c5598 はデータなし→価格付き36件、純益−340.56ドル、中央値+0.1267ドル、プラス率58.3%。overstated・unproven。中央値が正でも総額は赤字のため模倣しない。
- optimism-0x838113a7 は価格付き60→60件、純益−1,093,715.92→−1,093,715.92ドル、プラス率35%→35%。ethereum-0x51c72848 は60→60件、−860.05→−860.05ドル、プラス率51.7%→51.7%。arbitrum-0x7423532b は12→12件、−0.06→−0.06ドル、プラス率0%→0%。いずれも no_edge。
- u_earner_follow の掲載 errors_detail は5→0件。累計エラー数と各RPC制限の解消状況はデータなし。P40 の価格付き10件未満の原因別総数もデータなし。
- 18:10・18:30・18:50 JST の earners_recorded は135・105・149件。時間内合計419→389件（−30件）。重複や負の推定利益を含み得るため、新規稼ぎ手数には加えない。

## 直したもの・閉じたもの
- 今回、新規作成・修正成功を確認できた ds_ は0→0件。前回の fix 20単位を継続する。
- DeepSeek の作り手は18:10・18:30・18:50 JST の3回とも HTTP 402（Insufficient Balance）。累計8→11件。service は failed→failed、timer は active→active、既存 ds_ runner は active→active。作り手の失敗は各単位の errors に加算しない。
- 名称欠落のScroll断片では Swap 99→18件、ユニーク取引76→13件、処理15→13件、価格付き15→13件、価格なし0→0件、未処理61→0件。今回の観測窓では全件処理できている。掲載された selector 0x2f139e4f の日換算推定利益は−1.2167→−7.3622ドル、平均ガスは0.0050697→0.00511263ドル。負の相手が残っている。単位名と相手のアドレスが欠落しているため、同一主体の損益推移や特定単位への帰属は確定しない。
- P37・P38 は掲載範囲で未検証を確認済みとする新規0→0件、新規清算0→0件。作り手の失敗中につき、拒否機構の追加検証にはならない。
- P36 の試し打ちサービスは18:00→19:00 JST ともに active。最新 sim_ok はデータなし→データなし。11:20 JST の修正後の結果がないため、以前の sim_ok 0 を今回の値に流用しない。
- P40 の copyable 2人以上は維持。取引未取得は77→70件に改善したが、今回も模倣可能な相手の追加は確認できない。

## DeepSeek（前回 18:05 → 今）
### 新規・変更の審査
今回の新規・変更成功は掲載範囲で0件。直近の3単位を再審査した。旧試運転値と第三者の探索利益は当方の成績から除外する。

| 単位 | 判定 | 根拠と数字 |
|---|---|---|
| ds_scout_legacy_stable_lag | **fix** | 稼働成績はデータなし→データなし。旧修正試運転は機会欄3、positive 1、+0.0657ドル、errors 2。負の相手9件の訂正結果はデータなし。 |
| ds_scout_fantom_dex_earners | **fix** | 稼働成績はデータなし→データなし。旧試運転は機会欄1、positive 1、+0.000198ドル、earners 0、errors 0。探索利益の分離を確認できない。 |
| ds_scout_scroll_dex_earners | **fix** | 名称付き稼働成績はデータなし→データなし。今回もScroll断片に負の相手が掲載された。単位への帰属と修正結果は未確認。 |

**模倣根拠。** legacy_stable_lag は notes/earners/zksync-0x9452ed6d.md、呼び出し先0x1b887a14…、selector 0x8aa74f71 を記載。対象のPolygon・Base・Optimismで同じ手法を実証した相手は未確認。Fantom・Scroll はイベントや既存scoutの参照にとどまり、適格な notes/earners/ の相手・呼び出し先・関数の組はデータなし。Fantomの参考先0x734c6d8aは今回も no_edge 一覧にある。

**実値。** legacy_stable_lag は実価格を使う説明と旧試運転の固定1ドル評価が矛盾する。Fantom・Scroll は receipt、DefiLlama価格、送付ネイティブ、実測ガスを使う説明がある。3単位とも当方の実行量に対するQuoter・同一取引の eth_call・ガス控除後の純益確認はデータなし。清算ボーナスは対象外。第三者の日換算利益は成績に含めない。

**ルール。** 掲載資料に実取引送信、署名、鍵参照、フロントラン、サンドイッチの実行記録はない。コードと全通信の監査結果はデータなし。backrun は確定済み取引の事後観測に限定する。根拠不足と探索利益の混入が解消するまで同型の新規展開は見送る。

### その他の ds_ 単位
| 単位 | 判定 | 根拠と数字 |
|---|---|---|
| ds_scout_bridged_lag_plasma・ds_scout_thin_backrun_plasma | **fix** | 成績データなし→データなし。旧+0.56885・+0.001ドルは除外。元チェーンの支払い、全資産差分、ガスの確認が不足。 |
| ds_scout_bridged_lag_linea・ds_scout_bridged_lag_unichain | **fix** | 修正後成績データなし→データなし。旧+4,509.6228・+2,639.6806ドルは除外。 |
| ds_scout_bridged_lag_celo_gnosis・ds_scout_bridged_lag_zksync | **fix** | 成績データなし→データなし。価格欠損と旧zkSync候補65件中未処理57件の改善が未確認。 |
| ds_scout_thin_backrun_arbitrum・ds_scout_thin_backrun_fantom・ds_scout_thin_backrun_base | **fix** | 成績データなし→データなし。未検証の確認済み表記、Fantomのno_edge根拠、Baseの12秒窓と日換算倍率1,440の不整合が未解消。 |
| ds_scout_forensics_scroll | **fix** | 成績データなし→データなし。探索利益の分離が未確認。Scroll DEX scoutとは別単位。 |
| ds_thin_backrun_bsc_memepools | **fix** | 成績データなし→データなし。根拠ノート3→3件、copyable一致0→0件。旧価格付き0/8件。競合の実測ガスと準備金の試算では当方の純益を確認できない。 |
| ds_sonic_63b7_call_diff | **fix** | swaps_checked・own_call_ok・errors はデータなし→データなし。旧試運転errors 5の解消が未確認。Sonicの根拠はcopyable維持。 |
| ds_unichain_2ab6_blockscan・ds_unichain_2ab6_owncall | **fix** | 成績データなし→データなし。manifestの本人実績は150→150件、+16.65→+16.65ドル、プラス率47.3%→47.3%。copyable一覧外。呼び出し成功だけの採用条件と本人receiptの利益転用が残る。 |
| ds_xvenue_dex_dex_bsc | **fix** | verified_quotes・gas_unmeasured・機会はデータなし→データなし。exploration_only=true。実測準備金とガス価格を使っても固定300,000 gas・定積式の往復はmodel_only。会場間裁定の模倣根拠なし。 |
| ds_xvenue_split_multichain | **fix** | 成績データなし→データなし。型の出典のみ。表示価格と固定往復手数料0.4%による試算はmodel_only。 |
| ds_scout_thin_backrun_ink_soneium | **wait** | 成績データなし→データなし。旧観測は価格付き計11件、earners 0。探索限定。 |
| ds_thin_backrun_bsc_multi・ds_thin_backrun_gnosis | **wait** | 成績データなし→データなし。根拠ノート各4→4件・2→2件。copyable一致は各0→0件。準備金や固定手数料による試算は当方の実行可能純益に含めない。 |
| ds_thin_backrun_polygon | **wait** | 有効根拠0→0件。confirmed_backruns・race・errors はデータなし→データなし。確定ブロックの観測限定。 |
| ds_scout_sonic_dex_earners・ds_thin_backrun_avalanche | **wait** | 成績データなし→データなし。前者は探索限定。後者はP37のverify判定待ち。 |
| ds_sonic_63b7_owncall・ds_sonic_copy_swap_63b7・ds_sonic_backrun_63b7・ds_sonic_ws_usdc_xvenue・ds_bridged_lag_thin_l2 | **wait** | 成績データなし→データなし。Sonicの根拠あり。当方の純益と競争結果は未確認。 |
| その他の稼働中 ds_ | **wait** | 個別成績データなし→データなし。名称欠落部分、manifestの期待値、旧比較用試算は成績に加えない。 |

### 判定の内訳
- **promote** 0→0。異なる5日以上の実値確認済みプラス機会と、先を越された割合50%未満をともに確認できた単位はない。unknown は勝ちに含めない。1Aの参考となる当方の同一取引による純益プラスも未確認。
- **fix** は ds_ 20→20単位。修正完了を確認できた単位は0→0件。
- **wait** は表中の観測単位と個別成績が欠落した稼働単位。総数はデータなし→データなし。
- **demote** 0→0。名称付き累計が欠落し、機会0のままerrorsが増え続けたことや、24時間以上判断材料が増えていないことを確認できない。作り手の残高不足は個別停止の理由にしない。

## DeepSeek への修正指示（復旧後）
1. **ds_scout_legacy_stable_lag** は旧版・nativeの各資産を取得時点の個別価格で評価する。固定1ドル評価を外し、価格欠損は未評価にする。既存の負の9件を再検証し、訂正件数と残件を記録する。探索結果が当方の機会・positive・純益に混入した件数を0件にする。
2. **ds_scout_fantom_dex_earners・ds_scout_scroll_dex_earners・ds_scout_forensics_scroll** は探索件数と第三者の純益を専用欄に分離する。全資産の受払い、ネイティブ送付、実測ガスを確認し、純益が正で反復を確認した相手だけを稼ぎ手候補にする。負の相手、価格欠損、未処理を別集計する。Scrollのselector 0x2f139e4fについて出力元を特定し、負の相手が残る経路を確認する。
3. **ds_scout_bridged_lag_plasma・ds_scout_bridged_lag_linea・ds_scout_bridged_lag_unichain・ds_scout_bridged_lag_celo_gnosis・ds_scout_bridged_lag_zksync** は元チェーンの支払いと着側の受け取りを対応付け、両側の費用を控除する。片側だけのmint、価格欠損、対応不明は純益から除外する。候補・処理・価格付き・未処理の件数を記録し、zkSyncの未処理57/65件からの変化を示す。
4. **ds_scout_thin_backrun_plasma・ds_scout_thin_backrun_arbitrum・ds_scout_thin_backrun_fantom・ds_scout_thin_backrun_base** は相手のノート、アドレス、呼び出し先、関数、verify・followの判定を照合する。未検証の確認済み表記とno_edgeの根拠を外す。全資産差分と実測ガスを集計し、日換算は実際の観測秒数から計算する。12秒なら倍率7,200。短い窓の外挿は参考値に限定する。
5. **ds_thin_backrun_bsc_memepools** は除外済みの相手が機会に入らないことを確認する。価格付き件数、価格欠損理由、競合の実測ガス、当方の試算を分ける。準備金からの理論利益はmodel_onlyに置き、当方の実行量による見積もりと同一取引のガス控除後の純益を確認できるまでpositiveにしない。
6. **ds_sonic_63b7_call_diff** は旧errors 5件をRPC・入力・revert・価格欠損に分類する。swaps_checked、own_call_ok、純益確認件数、errorsを修正前後で比較する。本人の受け取りを当方の利益に振り替えない。
7. **ds_unichain_2ab6_blockscan・ds_unichain_2ab6_owncall** は本人の完全なアドレス、呼び出し先、selectorを照合し、観測と当方の試算を分ける。ダミーアドレスでの成功や本人receiptの利益を採用条件から外す。当方の資産差分、受取人、実行量、ガス価格と必要ガス量を確認し、sim_okと純益プラスを別に記録する。30・300ブロック窓の検出率も比較する。
8. **ds_xvenue_dex_dex_bsc・ds_xvenue_split_multichain** は定積式・表示価格・固定ガス・固定手数料による候補をmodel_onlyへ移す。同一ブロック、同一投入量で往復のQuoterまたは実行経路のeth_callを取り、実際の手数料、必要ガス量、ガス価格を反映する。モデル件数と実値確認件数を分離し、適格な同手法の稼ぎ手が見つかるまで探索限定とする。
9. **全fix対象** は修正前後の同じ観測時間でruns、対象件数、実値確認件数、positive、純益、errors、race内訳をnotesに残す。探索専用の単位は当方の収益欄を増やさない。旧合計を修正後の成績に繰り越さない。

## 既存の bot（前回 18:05 → 今）
前回判定の既存bot部分が提示資料に含まれていないため、前回値を確認できない指標はデータなしとする。今回のstatsも一部が途中で切れており、掲載範囲だけを判定する。

| 単位 | 判定 | 根拠と数字 |
|---|---|---|
| arb_paper_celo | **wait** | polls データなし→4、機会データなし→0、verified_polls データなし→0、errors データなし→1。他者13件・+0.051ドルは除外。 |
| arb_paper_ink | **wait** | polls データなし→5、機会データなし→0、verified_polls データなし→0、errors データなし→0、log_errors データなし→2。 |
| arb_paper_robinhood | **wait** | polls データなし→4、機会データなし→0、verified_polls データなし→0、errors データなし→1。 |
| atomic_arb_arb1 | **wait** | polls データなし→5、機会データなし→0、verified_polls データなし→0、errors データなし→0。 |
| arb_paper_soneium | **fix** | polls データなし→178、model_only_polls データなし→178、機会欄データなし→712、verified_polls データなし→0。表示合計+1.6952ドルは全額除外。log_errors データなし→32。 |
| auction_paper_comet | **wait** | Ethereum掲載6市場は各polls データなし→517、shots データなし→0。Arbitrum掲載2市場は475・504 polls、shots各0。残りの市場はデータなし。 |
| fast_aave_small | **fix** | Baseはshots データなし→0、missed データなし→13、errors データなし→140、watching データなし→0。Arbitrumはshots データなし→0、missed データなし→14、errors データなし→290、watching データなし→6。両市場ともwon/tie/lostはデータなし→0/0/0。 |
| fast_morpho_base | **fix** | shots データなし→165、open_shots データなし→5、won/tie/lost データなし→0/0/0、missed_unwatched データなし→94、errors データなし→310、eval_errors データなし→496。勝ち推定純益データなし→0ドル。 |
| keeper_paper_aura | **wait** | 掲載されたArbitrum・Base・Optimism・Polygon・Gnosisは各cycles データなし→6、pools・shots データなし→0。停止記録があり、現在の稼働は未確認。 |
| keeper_paper_beefy | **fix** | Baseはcycles データなし→169、shots データなし→2、taken データなし→2、sim_ok データなし→296、suspect データなし→11、sim_ratio_last データなし→0.000234。最大+127.7915ドルは当方の確認済み純益に採用しない。Arbitrumは168 cycles、shots 0、最大−0.0409ドル。 |
| keeper_paper_convex | **fix** | cycles データなし→85、earmarks_seen データなし→150、shots データなし→0、errors データなし→7。最大+38.9599ドルとshots 0の関係が未確認。 |
| keeper_paper_pegkeeper | **wait** | polls データなし→515、shots データなし→0、最大純益データなし→−0.02ドル。24時間の推移はデータなし。 |
| keeper_probe_equilibria | **demote（停止済み）** | 12月14日07:33 JSTのオーナー停止判断を維持。掲載txs データなし→0。新しい停止提案には含めない。 |
| u_earner_follow | **wait** | thin_with_rows 211→220、no_edge 47→53、copyable 2→2。探索結果が増えている。 |
| u_scout_tx_earners・u_earner_verify | **wait** | 最新hits・checked・plausible はデータなし→データなし。 |
| u_liq_missed・u_candidate_check | **wait** | 最新の取り逃し件数、slow_catchable_net_usd、実値検証結果はデータなし→データなし。 |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2・その他の既存paper単位 | **wait** | 個別成績データなし→データなし。資産ごとの清算ボーナス、Quoter、ガス控除後の純益、raceは未確認。 |
| liq_flash_dryrun | **wait** | service active→active。修正後の候補数、sim_ok、revert内訳はデータなし→データなし。 |

既存botの今回確認できた新規promoteは0件、新規demote提案は0件。停止済み単位は再開対象にしない。本番のliq_flash_l2は19:00 JSTにactiveだが、paperの判定対象外。今回の送信件数・損益はデータなし。

### 既存 bot の修正確認事項（Opus 向け）
1. **arb_paper_soneium** は178回すべてがmodel_only。Quoterまたは同一経路のeth_callで実行量ごとの往復を確認し、検証済み合計を独立表示する。ログ取得失敗32件をAPIキー要求10件、未対応21件、範囲超過1件に分け、中継の対応先と取得範囲を確認する。
2. **fast_aave_small** はBaseの監視対象0件と公開RPCの制限、Arbitrumの10ブロック上限を切り分ける。取得範囲の調整後、watching、head_gaps、missed、errors、資産別ボーナス取得率を比較する。missedをlostに置き換えない。
3. **fast_morpho_base** は3秒の読み取りタイムアウトとeval_errors 496件を処理別に分類する。shots 165件を未決着、期限切れ、実際の取得取引と照合済み、照合不能に分ける。検出時刻・ブロックと取得取引のブロック・順番を照合し、勝敗未確定を明示する。
4. **keeper_paper_beefy** はBaseのshots 2件について、報酬の受取人、同一呼び出しの資産増分、ガス控除後の純益を照合する。sim_ratio_last 0.000234とsuspect 11件の原因を確認する。taken 2件は取得まで2,701秒・9,863秒あり、これだけで先を越された割合を確定しない。
5. **keeper_paper_convex** は最大+38.9599ドルの記録について、報酬の単位、受取条件、ガス、shots対象外の理由を確認する。過去の推定最大値を機会として復活させない。
6. **判定資料の集計** は2回連続で名称付きds_成績が欠落。単位名、開始時刻、最終成功時刻、runs、検証済み機会、positive、純益、errors、race、直近24時間の増分を先に掲載し、詳細サンプルは後に分ける。既存botも古いstatsと現在稼働中の統計を区別する。

## オーナー向け
- **判断が必要なのはDeepSeekの利用残高。** 18時台も3回連続で残高不足となり、累計8→11件。既存runnerは稼働中だが、作り手による新規作成・修正が進んでいない。利用残高を補充して再開するか、停止状態を継続するかの判断が必要。
- 本番検討候補0→0件。実資金の投入、署名、鍵の変更、本番起動の提案はない。
- 19:00 JST の使用可能メモリはデータなし→6,433MB。確保目標800MBを5,633MB上回る。サーバー増強の根拠はない。
- 有料RPCは保留。fast_morpho_baseの勝ち推定純益は0ドル、掲載されたfast_aave_smallの2市場も各0ドル。slow_catchable_net_usd、最新の中継denied、公開RPCだけが妨げている1A候補はデータなし。契約条件の達成を確認できない。
- 既存botの新規停止提案は0件。24時間の比較資料が不足しているため、停止済みの記録と現在の稼働状態の照合を優先する。P36は修正後のsim_okが引き続き0と確認された場合に、契約構成の見直しをオーナー判断に上げる。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
