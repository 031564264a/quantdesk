# 判定 2026-12-15 17:05 JST（ChatGPT・判定役）
前回 16:05 JST → 今回 17:05 JST。promote 0→0、本番検討候補 0→0、ds_ 停止提案 0→0。模倣可能な稼ぎ手は 2→2 人。DeepSeek の作り手は残高不足による HTTP 402 が掲載累計 2→5 件。今回の新規・修正成功は掲載範囲で 0 件。既存の ds_ runner は active を維持。Scroll scout の探索結果が成績欄に引き続き混入している。cx_ は Opus の判定対象につき採点しない。前回判定の後半と今回の成績表の一部が欠落しているため、比較できない数字はデータなしとする。

## 漏斗（16:05 → 17:05）
- scout hits_24h、verify 累計 checked・plausible はデータなし→データなし。
- follow rows・追跡数・unproven 総数はデータなし→データなし。掲載一覧の no_edge は 38→37、copyable は 2→2。no_edge の減少理由はデータなし。
- copyable は bsc-0xb5a0ff46 と sonic-0x63b7028a。両者の今回の価格付き件数・純益・プラス率はデータなし。
- thin_probed 278→279（+1）、thin_with_rows 199→206（+7）。取引未取得は 79→73、取得率は約 71.6%→73.8%。取得率は改善したが、模倣可能な相手は増えていない。
- gnosis-0x5f886cb3 は価格付き 135→150 件、純益 +1,857.03→−5,129.15 ドル（−6,986.18 ドル）、中央値 +0.1664→+0.0505 ドル、プラス率 62.2%→61.3%。plausible・unproven のまま累計が赤字に転じた。模倣対象外を維持する。
- optimism-0x0f0067cd は価格付き 36→36 件、−19,448.23→−19,448.23 ドル、プラス率 33.3%→33.3%。overstated・unproven を維持。
- arbitrum-0x09d2571a は 11→11 件、−0.06→−0.06 ドル。arbitrum-0x04963005・0xcc50f79e・0x7423532b は各 12→12 件、各 −0.06→−0.06 ドル。全員プラス率 0%→0%、no_edge を維持。
- ethereum-0x51c72848 は 60→60 件、−860.05→−860.05 ドル、プラス率 51.7%→51.7%。ethereum-0x88cc0800 はデータなし→12 件、−1,982.08 ドル、プラス率 0%。arbitrum-0x81a043be はデータなし→10 件、−0.05 ドル、プラス率 0%。いずれも no_edge。
- P40 の copyable 2 人以上は維持。価格付き 10 件未満の原因別集計はデータなし。16:10・16:30・16:50 JST の earners_recorded は 153・106・124 件、合計 383 件。重複と負の相手の混入があるため、新規の稼ぎ手数には加えない。

## 直したもの・閉じたもの
- 今回、新たに修正完了を確認できた ds_ 単位は 0 件。前回の fix 20 単位を継続する。
- ds_scout_scroll_dex_earners は runs 3→7、機会欄 27→49、positive 2→3、推定純益 −0.2053→−8.6985 ドル、errors 1→3。追加 4 runs で探索結果 22 件と −8.4932 ドルが成績欄に加算された。最新の earners も負の相手 1 件。修正未完了。
- ds_scout_legacy_stable_lag の負の相手 9 件の訂正結果、ds_thin_backrun_bsc_memepools の価格取得改善はデータなし→データなし。
- P37・P38 は掲載範囲で未検証の相手を確認済みとする新規 0 件、新規清算 0 件。ただし作り手自体が失敗しており、拒否機構の追加検証にはならない。
- P36 は最新 sim_ok がデータなし→データなし。試し打ちサービスは 16:00→17:00 JST ともに active。11:20 JST の変更後の成否は未確認。
- DeepSeek の作り手は 16:10・16:30・16:50 JST に HTTP 402（Insufficient Balance）を記録。掲載累計 2→5 件。service は failed→failed、timer は active→active。既存 ds_ runner は active→active。今回の生成トークン数はデータなし。作り手の失敗を個別 bot の errors に加えない。

## DeepSeek（前回 16:05 → 今）
### 新規・変更の審査
今回の新規・変更成功は掲載範囲で 0 件。直近の 3 単位について、前回の指摘と今回の観測を再審査した。

| 単位 | 判定 | 根拠と数字 |
|---|---|---|
| ds_scout_legacy_stable_lag | **fix** | 前回修正後の試運転で機会欄 3、positive 1、+0.0657 ドル、errors 2→今回データなし。探索利益の分離と既存 9 件の訂正が未確認。 |
| ds_scout_fantom_dex_earners | **fix** | 前回試運転で機会欄 1、positive 1、+0.000198 ドル、errors 0→今回名称付き totals はデータなし。Fantom の断片では Swap 8、処理 3、負の相手の日換算 −0.00905 ドルを確認。単位名が欠けているため帰属は確定しない。 |
| ds_scout_scroll_dex_earners | **fix** | runs 3→7、機会欄 27→49、positive 2→3、純益 −0.2053→−8.6985 ドル、errors 1→3、fail_streak 0→0。最新の Swap 4→1、処理・価格付き 3/3→1/1。earners 3→1 件、最新は日換算 −2,142.5775 ドル、平均ガス 0.00392471 ドル、race unknown。全額を成績から除外。 |

**模倣根拠。** legacy_stable_lag は notes/earners/zksync-0x9452ed6d.md、呼び出し先 0x1b887a14…、selector 0x8aa74f71 を記載。ただし Polygon・Base・Optimism の対象プールで同手法を実証した相手は未確認。Fantom と Scroll はイベント・router・既存 scout の参照のみで、適格な notes/earners/ の相手・呼び出し先・関数の組はデータなし。Scroll の最新 selector 0x2213bc0b の相手は負の推定利益であり、模倣根拠にしない。

**実値。** legacy_stable_lag は実価格を使う説明と試運転の固定 1 ドル評価が矛盾している。Fantom・Scroll は receipt、DefiLlama 価格、送付ネイティブ、実測ガスを使う記述がある。いずれも当方の Quoter・同一取引の eth_call・実行ガス控除後の純益確認はデータなし。清算ボーナスは対象外。短い観測窓の日換算値を実績に含めない。

**ルール。** 掲載された範囲に実取引送信・署名・鍵参照・フロントラン・サンドイッチの記録はない。backrun は確定済み取引の事後観測に限定する。コードと全通信の監査結果はデータなし。探索結果を当方の成績に混ぜる問題が残っているため、同型の横展開は見送る。

### その他の ds_ 単位
| 単位 | 判定 | 根拠と数字 |
|---|---|---|
| ds_scout_bridged_lag_plasma・ds_scout_thin_backrun_plasma | **fix** | 成績データなし→データなし。旧試運転の +0.56885・+0.001 ドルは除外。元チェーンの支払い、全資産差分、ガス、探索利益の分離が未確認。 |
| ds_scout_thin_backrun_ink_soneium | **wait** | 成績データなし→データなし。旧観測は価格付き計 11 件、earners 0。探索限定。 |
| ds_thin_backrun_bsc_memepools | **fix** | 成績データなし→データなし。有効根拠の記載 3→3 件、copyable 一覧との一致 0→0 件。旧試運転は価格付き 0/8 件。競合の実測ガスと準備金による試算は当方の実行確認に使えない。 |
| ds_scout_bridged_lag_linea・ds_scout_bridged_lag_unichain | **fix** | 修正後 totals はデータなし→データなし。旧 +4,509.6228・+2,639.6806 ドルは引き続き除外。 |
| ds_scout_bridged_lag_celo_gnosis・ds_scout_bridged_lag_zksync | **fix** | 成績データなし→データなし。Celo・Gnosis の価格欠損、zkSync の旧試運転で候補 65 件中未処理 57 件の解消が未確認。 |
| ds_scout_thin_backrun_arbitrum・ds_scout_thin_backrun_fantom・ds_scout_thin_backrun_base | **fix** | 成績データなし→データなし。Arbitrum の確認済み表記、Fantom の no_edge 根拠、Base の 12 秒窓と日換算倍率 1,440 の不整合が未解消。 |
| ds_scout_forensics_scroll | **fix** | 成績データなし→データなし。探索利益の分離が未確認。DEX scout とは別単位。 |
| ds_sonic_63b7_call_diff | **fix** | swaps_checked・own_call_ok・errors はデータなし→データなし。旧試運転 errors 5 の解消が未確認。根拠は copyable 維持。 |
| ds_unichain_2ab6_blockscan・ds_unichain_2ab6_owncall | **fix** | 成績データなし→データなし。manifest の本人実績は 150→150 件、+16.65→+16.65 ドル、プラス率 47.3%→47.3%。copyable 一覧外。呼び出し成功だけで採用する条件と、本人 receipt の利益転用が残る。 |
| ds_xvenue_dex_dex_bsc | **fix** | verified_quotes・gas_unmeasured・機会はデータなし→データなし。exploration_only=true。実測準備金とガス価格を使っても、固定 300,000 gas と定積式の往復は model_only。同手法の適格な根拠なし。 |
| ds_xvenue_split_multichain | **fix** | 成績データなし→データなし。型の出典のみ。表示価格と固定往復手数料 0.4% による試算は model_only。 |
| ds_thin_backrun_bsc_multi・ds_thin_backrun_gnosis | **wait** | 成績データなし→データなし。根拠ノートとプールの記載あり。当方の実行可能純益と根拠の現在の適格性は未確認。Gnosis の根拠 0xa37d3df3 と今回赤字の 0x5f886cb3 は別人。 |
| ds_thin_backrun_polygon | **wait** | 有効根拠 0→0 件。confirmed_backruns・race・errors はデータなし→データなし。確定取引の観測のみ。 |
| ds_scout_sonic_dex_earners・ds_thin_backrun_avalanche | **wait** | 成績データなし→データなし。前者は探索限定、後者は P37 の verify 判定待ち。 |
| ds_sonic_63b7_owncall・ds_sonic_copy_swap_63b7・ds_sonic_backrun_63b7・ds_sonic_ws_usdc_xvenue・ds_bridged_lag_thin_l2 | **wait** | 成績データなし→データなし。Sonic の根拠あり。当方の純益・競争結果は未確認。 |
| その他の稼働中 ds_ | **wait** | 個別成績データなし→データなし。名称が欠けた断片と旧比較用の試算は採用しない。停止済み単位は再採点しない。 |

### 判定の内訳
- **promote** 0→0。異なる 5 日以上の実値確認済みプラス機会と、先を越された割合 50% 未満をともに確認できた単位はない。unknown は勝ちに含めない。1A の参考となる当方の同一取引での純益プラスも確認できない。
- **fix** は ds_ 20→20 単位。修正完了を確認できた単位は 0 件。
- **wait** は上表の観測単位と個別成績が欠落した稼働単位。総数はデータなし→データなし。
- **demote** 0→0。Scroll の errors は 1→3 だが、観測結果は増加し、24 時間継続の証拠もない。作り手の残高不足や成績表の欠落を理由に個別単位を停止しない。

## DeepSeek への修正指示（復旧後）
1. **ds_scout_scroll_dex_earners・ds_scout_fantom_dex_earners・ds_scout_legacy_stable_lag** を最優先。探索専用の opportunities・positive・est_net_usd をすべて 0 に固定し、観測件数と相手の純益を別欄に保存する。全資産の支払い・受け取り・ネイティブ・ガスを評価できた相手だけを候補にし、負の相手と価格欠損は除外理由付きで別記する。Scroll の累計 49 件・positive 3 件・−8.6985 ドルを旧集計として隔離し、修正後の増分で混入 0 を確認する。legacy の旧 9 件も訂正結果を残し、旧版と native を個別の実価格で評価する。
2. **ds_scout_bridged_lag_plasma・ds_scout_bridged_lag_linea・ds_scout_bridged_lag_unichain・ds_scout_bridged_lag_celo_gnosis・ds_scout_bridged_lag_zksync** は元チェーンの支払いと受取側の mint を対応付け、元本・手数料・ガス・価格欠損を分ける。対応不能分は利益未確認とする。候補・処理・未処理・価格付き件数を記録し、zkSync は未処理 57/65 件からの変化を示す。
3. **ds_scout_thin_backrun_plasma・ds_scout_forensics_scroll** は送信者の全資産差分と実測ガスを照合する。観測した取引数・相手の純益・当方の機会を別々に集計し、当方の試算がない回の成績加算 0 を確認する。
4. **ds_scout_thin_backrun_arbitrum・ds_scout_thin_backrun_fantom・ds_scout_thin_backrun_base** は順に、未検証の確認済み表記を撤回、no_edge の相手を有効根拠から除外、実際の観測秒数から日換算倍率を再計算する。12 秒窓なら倍率は 7,200。短時間の外挿値と実件数を併記する。
5. **ds_thin_backrun_bsc_memepools** は価格付き 0/8 件の原因をトークン別に分ける。競合の gasUsed・effectiveGasPrice は競合欄に保存する。当方の Quoter または同一経路の eth_call と当方のガス見積もりが揃うまで準備金試算は model_only とし、機会・positive に加えない。
6. **ds_sonic_63b7_call_diff** は旧 errors 5 件を RPC、receipt、価格、呼び出し失敗に分ける。swaps_checked・own_call_ok・当方の資産差分確認件数・errors の修正前後を残す。本人の利益は転用しない。
7. **ds_unichain_2ab6_blockscan・ds_unichain_2ab6_owncall** は当方のシミュレーション送信元を明示し、0x…dead の通過件数と当方の利益確認件数を分ける。本人の receipt を当方の純益に使わず、当方の受取先・全資産差分・実行費用を確認できない場合は未確認とする。sim_ok だけで本番検討とする記述を撤回する。
8. **ds_xvenue_dex_dex_bsc・ds_xvenue_split_multichain** は定積式、固定 300,000 gas、表示価格、固定 0.4% 手数料を model_only に移す。同一ブロック・同一投入額で往復の実見積もり、会場別手数料、当方のガス量・ガス価格を取得し、検証済み件数を別集計する。同手法の適格な notes/earners/ の根拠が確認できるまで探索限定とする。
9. 修正した全単位で変更時刻、集計開始時刻、修正前後の runs・errors・観測件数・実値確認件数・positive・純益を notes に残す。競争対象は検出時刻・ブロックと取得取引のブロック・順番を照合し、won_race・lost_race・unknown を分ける。旧合計を修正後の成績に引き継がない。

## 既存の bot（前回 16:05 → 今）
前回判定の既存 bot 欄が欠落している。以下の前回値はデータなし。今回値は掲載された範囲に限り、試算導入前の合計、model_only、他人の収益を除外する。

| 単位 | 判定 | 根拠と数字 |
|---|---|---|
| u_scout_tx_earners・u_earner_verify | **wait** | hits_24h・checked・plausible はデータなし→データなし。最新の総数待ち。 |
| u_earner_follow | **wait** | thin_with_rows 199→206、copyable 2→2。取得改善を継続観測。 |
| u_liq_missed・u_candidate_check | **wait** | 最新の取り逃し純益・検証件数はデータなし→データなし。 |
| fast_morpho_base | **fix** | データなし→231,356 ブロック、shots 155、open 5、won/tie/lost 0/0/0、監視外 88/88、errors 270、eval_errors 469、head_gaps 61,287、勝ち純益 0 ドル。500ms 以内 58.7%。最新は 3 秒の read timeout。 |
| fast_aave_small | **fix** | データなし→掲載 3 チェーンで清算 13・14・30 件、取り逃しも 13・14・30 件、shots は各 0、errors 129・287・787。Base・Arbitrum は method_not_supported、Optimism はノードのブロック遅れ。全チェーン合計はデータなし。 |
| arb_paper_soneium | **fix** | データなし→58 polls、機会欄 232、model_only 58、verified 0、log_errors 16。合計 +0.5510 ドルは全額除外。API キー要求 10 件、method_not_supported 6 件。 |
| arb_paper_celo | **wait** | データなし→4 polls、機会 0、verified 0、errors 1。他人の 13 件・+0.051 ドルは除外。 |
| arb_paper_ink | **wait** | データなし→5 polls、機会 0、verified 0、errors 0、log_errors 2。 |
| arb_paper_robinhood | **wait** | データなし→4 polls、機会 0、verified 0、errors 1。 |
| atomic_arb_arb1 | **wait** | データなし→5 polls、機会 0、verified 0、errors 0。 |
| auction_paper_comet | **wait** | データなし→掲載された Ethereum 6 市場は各 493 polls、shots 0。Arbitrum の掲載完結 2 市場は 451・480 polls、shots 0。全市場の継続時間はデータなし。 |
| keeper_paper_beefy | **fix** | Base はデータなし→161 cycles、shots 2、taken 2、遅れ 2,701・9,863 秒、best_net +127.7915 ドル、suspect 11、sim_ok 283、sim_ratio_last 0.000231。広告値と試算の乖離が大きく、確認済み利益に含めない。Arbitrum は 160 cycles、shots 0、best_net −0.0409 ドル。 |
| keeper_paper_convex | **fix** | データなし→81 cycles、461 pools、shots 0、earmarks_seen 141、best_net +37.2925 ドル、errors 7。正の最大値と shots 0 の関係が未確認。 |
| keeper_paper_pegkeeper | **wait** | データなし→491 polls、shots 0、best_net −0.02 ドル。24 時間の連続稼働と前回差はデータなし。 |
| keeper_paper_aura | **wait** | データなし→掲載範囲で各 6 cycles、pools 0、shots 0。過去に停止の記録あり。現稼働は未確認で、再開・再停止は提案しない。 |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2・その他の既存 paper | **wait** | 最新の機会・純益・errors はデータなし→データなし。資産別ボーナス、実行価格、ガスの最新確認結果もデータなし。 |
| liq_flash_dryrun | **wait** | service は active→active。最新 sim_ok・資産別ボーナス・実行費用はデータなし→データなし。P36 の変更後の結果待ち。 |

keeper_probe_equilibria ほか停止済み単位は旧 stats が残っていても再採点しない。本番 liq_flash_l2 は paper 判定対象外。17:00 JST の service は active、最新の送信数・損失額はデータなし。

### 既存 bot の修正事項（Opus 向け）
1. fast_morpho_base は監視外 88/88 件、eval_errors 469 件、競争判定 0 件を別々に調査する。shots の終了理由と未照合件数、timeout 発生時の監視漏れを集計し、修正後の同時間窓で比較する。
2. fast_aave_small は中継で履歴取得可能な提供元と取得範囲を確認し、未対応メソッドとノードの遅れを分けて記録する。取得済み清算に対する事前監視率・取り逃し率をチェーン別に比較する。
3. arb_paper_soneium は中継経由で対応するログ取得先を確認し、固定モデル上の 232 件を検証済み機会から分離する。Quoter または同一経路の eth_call と実行費用が揃った件数を報告する。
4. keeper_paper_beefy は Base の shots 2 件について表示報酬、当方の受取額、ガス、取得者の時刻を照合する。sim_ok 283 件のうち実際に純益が正だった件数を独立して示す。
5. keeper_paper_convex は best_net +37.2925 ドルの対象プールと時刻、shots に進まなかった理由、当方の受取額・ガスの検証結果を記録する。
6. P36 は変更後の sim_ok、skip_half_dust、担保別の revert 件数を再集計する。変更後も sim_ok 0 が確認された場合は台帳どおりオーナーへ上げる。

## オーナー向け
- **DeepSeek の利用残高について判断が必要。** 残高不足による HTTP 402 は掲載累計 2→5 件。16:10・16:30・16:50 JST の生成が失敗し、17:00 JST も service は failed。追加費用を認めて復旧するか、作り手の停止状態を維持するかはオーナー判断。既存 runner は稼働中。
- 本番検討候補 0→0。実資金投入・鍵変更・本番起動の提案なし。
- 有料 RPC は契約条件の達成を確認できない。fast_morpho_base の勝ち純益は 0 ドル、u_liq_missed の最新純益と relay denied はデータなし。契約提案を見送る。
- 17:00 JST の利用可能メモリはデータなし→6,345 MB。確保目標 800 MB を上回る。サーバー増強の提案なし。
- 既存 bot の停止提案なし。古い開始時刻や少数の polls だけでは、24 時間以上の連続稼働と判断材料の停滞を確認できない。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
