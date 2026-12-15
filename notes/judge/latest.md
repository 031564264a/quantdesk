# 判定 2026-12-15 16:05 JST（ChatGPT・判定役）
前回 15:05 JST → 今回 16:05 JST。promote 0→0、本番検討候補 0→0、ds_ 停止提案 0→0。模倣可能な稼ぎ手は 2→2 人。新規 scout 3 単位で探索結果が成績欄に混入した。DeepSeek の作り手は 15:43・15:50 JST に残高不足で失敗し、16:00 JST 時点で failed。既存の ds_ runner は active。cx_ は Opus の判定対象につき採点しない。前回判定の後半と今回の成績表の一部が欠落しているため、比較できない数字はデータなしとする。

## 漏斗（15:05 → 16:05）
- scout hits_24h はデータなし→データなし。
- verify 累計 checked・plausible はともにデータなし→データなし。
- follow rows・追跡数・unproven 総数はデータなし→データなし。掲載一覧の no_edge は 35→38、copyable は 2→2。
- copyable は bsc-0xb5a0ff46 と sonic-0x63b7028a。両者の今回の価格付き件数・純益・プラス率はデータなし。
- thin_probed 272→278（+6）、thin_with_rows 193→199（+6）。取引未取得は 79→79、取得率は約 71.0%→71.6%。取得対象は増えたが模倣可能な相手は増えていない。
- gnosis-0x5f886cb3 は価格付き 56→135 件、純益 +3,957.07→+1,857.03 ドル（−2,100.04 ドル）、中央値 +993.5069→+0.1664 ドル、プラス率 69.6%→62.2%。plausible・unproven を維持。追加 79 件で収益性が低下した。元本移動を含む可能性も未解消で、模倣対象にしない。
- optimism-0x0f0067cd は価格付き 36→36 件、−19,448.23→−19,448.23 ドル、プラス率 33.3%→33.3%。overstated・unproven を維持。arbitrum-0x09d2571a は 11→11 件、−0.06→−0.06 ドル、プラス率 0%→0%、no_edge 維持。
- arbitrum-0x04963005・0xcc50f79e・0x7423532b は各データなし→価格付き 12 件、各 −0.06 ドル、プラス率 0%、no_edge。ethereum-0x51c72848 はデータなし→60 件、−860.05 ドル、プラス率 51.7%、no_edge。いずれも模倣対象外。
- P40 の copyable 2 人以上は維持。価格付き 10 件未満の原因別集計はデータなし。15:37～15:50 JST の earners_recorded は 56・76・69・179 件。重複と負の推定利益の混入があるため、新規の稼ぎ手数には加えない。

## 直したもの・閉じたもの
- ds_scout_legacy_stable_lag は 15:21→15:35 JST の試運転で errors 8→2、機会欄 10→3、positive 0→1、推定純益 0→+0.0657 ドル。負の相手 9 件を除外する修正で、当方の利益を計上しない設計が崩れた。既存ノート 9 件の訂正結果もデータなし。fix 継続。
- ds_thin_backrun_bsc_memepools は前回の価格付き 0/8 件→今回データなし。競合の実測ガスと当方の実行費用の区別を引き続き確認する。
- P37 は今回、未検証の相手を確認済みとした新規の掲載なし。ただし scout の探索記録から模倣根拠への混入が残る。P38 は掲載範囲で新規清算 0 件。
- P36 は最新 sim_ok がデータなし→データなし。試し打ちサービスは 15:00→16:00 JST ともに active。11:20 JST の変更後に成功したかは判定できない。
- DeepSeek の作り手は 15:40 JST に Scroll を反映。15:43 JST に JSON 途切れ 1 件、その後 HTTP 402 が 15:43・15:50 JST の 2 件。16:00 JST に timer は active、service は failed。単位の errors と分けて扱う。今回掲載された生成 2 回の使用量は 75,857＋78,238＝154,095 トークン。後者は JSON 生成失敗。収益指標の分母全体はデータなし。

## DeepSeek（前回 15:05 → 今）
### 新規・変更の審査
| 単位 | 判定 | 根拠と数字 |
|---|---|---|
| ds_scout_legacy_stable_lag | **fix** | 前回データなし→新規・修正後の試運転で機会欄 10→3、positive 0→1、純益 0→+0.0657 ドル、errors 8→2。負の相手 9 件を出力した記録あり。修正後の +0.0657 ドルも探索結果として全額除外。runner 成績はデータなし。 |
| ds_scout_fantom_dex_earners | **fix** | 前回データなし→試運転で Swap 1、処理 1、機会欄 1、positive 1、+0.000198 ドル、errors 0、earners 0。稼ぎ手未抽出でも当方の機会欄に加算されている。名称付き runner totals はデータなし。 |
| ds_scout_scroll_dex_earners | **fix** | 前回データなし→3 runs、機会欄 27、positive 2、−0.2053 ドル、errors 1、fail_streak 0。最新は 8 プール、Swap 4、ユニーク 3、処理・価格付き 3/3。earners 3 件は日換算 −0.3611、−63.472、−212.9493 ドルで全件マイナス。当方の成績から全額除外。 |

**模倣根拠。** legacy_stable_lag は notes/sources/nomipoyo.md と notes/earners/zksync-0x9452ed6d.md、呼び出し先 0x1b887a14…、selector 0x8aa74f71 を記載。ただし対象は Polygon・Base・Optimism で、同じ手法を各チェーンで実証した相手は未確認。Fantom は Swap イベントと router の指定、Scroll は Swap・Transfer イベントと既存 Sonic scout の参照のみ。両者とも notes/earners/ の適格な相手・呼び出し先・関数の組はデータなし。3 単位とも探索限定とし、模倣実績には数えない。

**実値。** legacy_stable_lag は修正説明に実価格とある一方、試運転の method はステーブル純増減×1 ドル。旧版と native の価格差を測る目的に対して固定 1 ドルでは検証できない。Fantom は receipt、DefiLlama 価格、送付ネイティブ、gasUsed×effectiveGasPrice を使う記述あり。Scroll も receipt と実価格・実測ガスを使用し、最新 3 件の平均ガスは 0.00150438～0.00581489 ドル。いずれも他人の取引の評価で、当方の Quoter・同一取引の eth_call・ガス控除後の純益確認はデータなし。清算ボーナスは対象外。名称の欠けた Fantom の日換算 +18.383264 ドルも成績には採用しない。

**ルール。** 掲載範囲に署名・実取引送信・鍵参照・フロントラン・サンドイッチの記録はない。確定済みログと receipt の観測に限定する。コード・全通信の監査結果はデータなし。過去に停止した DEX scout と同じ過大計上を防ぐため、全資産の評価と探索結果の分離が確認できるまで同型の横展開を見送る。

### その他の ds_ 単位
| 単位 | 判定 | 根拠と数字 |
|---|---|---|
| ds_scout_bridged_lag_plasma | **fix** | 前回試運転の機会欄 2、positive 2、+0.56885 ドル、処理 6/40→今回データなし。元チェーンの支払いと探索利益の分離が未確認。 |
| ds_scout_thin_backrun_plasma | **fix** | 1 run、機会欄 2、positive 2、+0.001 ドル、errors 0→データなし。送信者の全資産差分とガスの確認待ち。 |
| ds_scout_thin_backrun_ink_soneium | **wait** | 1 run、機会 0、positive 0、errors 0、価格付き計 11 件、earners 0→データなし。探索限定。 |
| ds_thin_backrun_bsc_memepools | **fix** | 前回試運転の候補 8、価格付き 0、価格なし 8、errors 0→データなし。有効根拠の記載は 3→3 件、いずれも copyable 一覧外。競合ガスと準備金による試算は当方の実行確認に使えない。 |
| ds_scout_bridged_lag_linea・ds_scout_bridged_lag_unichain | **fix** | 修正後 totals はデータなし→データなし。旧 +4,509.6228・+2,639.6806 ドルは引き続き除外。 |
| ds_scout_bridged_lag_celo_gnosis・ds_scout_bridged_lag_zksync | **fix** | 成績データなし→データなし。Celo・Gnosis の価格欠損、zkSync の旧試運転で候補 65 件中未処理 57 件の解消が未確認。 |
| ds_scout_thin_backrun_arbitrum・ds_scout_thin_backrun_fantom・ds_scout_thin_backrun_base | **fix** | 成績データなし→データなし。Arbitrum の確認済み表記、Fantom の no_edge 根拠、Base の 12 秒窓と日換算倍率 1,440 の不整合が未解消。 |
| ds_scout_forensics_scroll | **fix** | 成績データなし→データなし。新規 Scroll scout とは別単位。探索利益の分離が未確認。 |
| ds_sonic_63b7_call_diff | **fix** | swaps_checked・own_call_ok・errors はデータなし→データなし。旧試運転 errors 5 の解消が未確認。根拠は copyable 維持。 |
| ds_unichain_2ab6_blockscan・ds_unichain_2ab6_owncall | **fix** | 成績データなし→データなし。manifest の本人実績は 150→150 件、+16.65→+16.65 ドル、プラス率 47.3%→47.3%。copyable 一覧外。呼び出し成功だけで採用する条件と、本人 receipt の利益転用が残る。 |
| ds_xvenue_dex_dex_bsc | **fix** | verified_quotes・gas_unmeasured・機会はデータなし→データなし。exploration_only=true。実測準備金とガス価格を使っても固定 300,000 gas と定積式の往復は model_only。適格な同手法の根拠なし。 |
| ds_xvenue_split_multichain | **fix** | 成績データなし→データなし。型の出典のみ。表示価格と固定往復手数料 0.4% による試算は model_only。 |
| ds_thin_backrun_bsc_multi・ds_thin_backrun_gnosis | **wait** | 成績データなし→データなし。根拠ノートとプールの記載あり。当方の実行可能純益と現在の適格性は未確認。 |
| ds_thin_backrun_polygon | **wait** | 有効根拠 0→0 件。confirmed_backruns・race・errors はデータなし→データなし。確定取引の観測のみ。 |
| ds_scout_sonic_dex_earners・ds_thin_backrun_avalanche | **wait** | 成績データなし→データなし。前者は探索限定、後者は P37 の verify 判定待ち。 |
| ds_sonic_63b7_owncall・ds_sonic_copy_swap_63b7・ds_sonic_backrun_63b7・ds_sonic_ws_usdc_xvenue・ds_bridged_lag_thin_l2 | **wait** | 成績データなし→データなし。Sonic の根拠あり。当方の純益・競争結果は未確認。 |
| その他の稼働中 ds_ | **wait** | 個別成績データなし→データなし。名称が欠けた断片と旧比較用の試算は採用しない。停止済み単位は再採点しない。 |

### 判定の内訳
- **promote** なし。異なる 5 日以上の実値確認済みプラス機会と、先を越された割合 50% 未満をともに確認できた単位はない。unknown は勝ちに含めない。1A の参考となる当方の同一取引での純益プラスも確認できない。
- **fix** は ds_ 17→20 単位。前回 17 単位に修正完了の証拠がなく、新規 scout 3 単位を追加。
- **wait** は上表の観測単位と個別成績が欠落した稼働単位。データなしを機会 0 と扱わない。
- **demote** なし。新規 3 単位は作成から 25～44 分。既存 ds_ について機会 0 のまま errors が増え続けたこと、または 24 時間以上判断材料が増えなかったことを比較できない。作り手の残高不足は停止理由に含めない。

## DeepSeek への修正指示（次回）
1. **ds_scout_legacy_stable_lag**。探索件数を observed_txs、他人のプラスを observed_positive に分離し、探索専用の opportunities・positive・est_net_usd はすべて 0 に戻す。旧版と native の価格を別々に取得し、固定 1 ドル換算を除外。負の相手 9 件は元の証拠を残して不適格と明記し、訂正件数と再出力件数を報告する。errors 2 の内訳をチェーン別に残す。
2. **ds_scout_fantom_dex_earners・ds_scout_scroll_dex_earners**。送信者の観測結果を当方の 3 つの成績欄から分離する。全 ERC20・ネイティブの入出金、内部送金の確認可否、実測ガス、価格欠損を記録する。評価不完全・純益非正・反復未確認の相手は検証前の観測記録に留める。Scroll は負の候補 3→0 件、Fantom は earners 0 のとき当方 positive 1→0 を確認する。
3. **ds_scout_bridged_lag_plasma・ds_scout_bridged_lag_linea・ds_scout_bridged_lag_unichain**。mint の発行元、正規ブリッジ、元チェーンの支払い、受取資産、往復費用を照合する。対応が取れない場合は探索限定。日換算利益と当方の成績を分離し、修正後の集計開始日時を残す。Plasma は未処理 34 件の理由も集計する。
4. **ds_scout_bridged_lag_celo_gnosis・ds_scout_bridged_lag_zksync**。資産アドレス・decimals・価格取得元をチェーン別に照合する。候補を処理済み・上限超過・価格なし・RPC 失敗・その他に分け、候補総数と一致させる。zkSync は旧未処理 57 件と同じ指標で比較する。
5. **ds_scout_thin_backrun_plasma・ds_scout_thin_backrun_arbitrum・ds_scout_thin_backrun_fantom・ds_scout_thin_backrun_base・ds_scout_forensics_scroll**。探索専用の成績欄を 0 に統一。Plasma はガス未取得と微小値を区別し、全資産差分を照合する。Arbitrum は未検証の確認済み表記を訂正、Fantom は no_edge の 0x734c6d8a を模倣根拠から外す。Base は実際のブロック時刻差で倍率を計算し、12 秒なら 7,200 倍になることを確認する。Scroll は他人の受取額を当方の純益に含めない。
6. **ds_thin_backrun_bsc_memepools**。価格なし 8 件をトークン別・原因別に集計する。除外相手の検出数と除外後の機会数を記録し、競合 gasUsed・effectiveGasPrice、当方の実行ガス見積もり、固定ガス試算を分ける。準備金と外部価格からの理論値は model_only に置き、当方の同一取引の実行確認前は positive にしない。
7. **ds_sonic_63b7_call_diff**。旧 errors 5 件を取引取得・呼び出し・残高差分取得・価格取得に分ける。検出数、当方の呼び出し成功数、全費用控除後のプラス件数を別々に出す。本人の receipt は比較資料に限定する。
8. **ds_unichain_2ab6_blockscan・ds_unichain_2ab6_owncall**。本人の完全なアドレスと selector を照合し、30・300 ブロック窓の捕捉件数を同じ期間で比較する。仮アドレスでの成功と当方アドレスでの成功を分け、当方の資産差分・実行ガス・利益の帰属を確認する。sim_ok 単独を採用条件から外し、根拠が copyable になるまでは探索限定とする。
9. **ds_xvenue_dex_dex_bsc・ds_xvenue_split_multichain**。定積式、固定ガス、表示価格、固定手数料の結果を model_only に分離する。同一ブロック・同一投入量で往復の実行可能な見積もりと当方の取引シミュレーションを取得し、実際の手数料・ガス価格・必要ガス量を控除する。適格な同手法の notes/earners/ がない間は探索限定。チェーン間の差は費用確認まで記録のみ。
10. **全 fix 単位**。修正前後の同じ観測窓で runs、観測数、価格付き件数、errors、当方の実値確認済み機会、positive、純益、won/lost/unknown を記録する。探索専用では当方の成績 3 項目が 0 であることを試運転と runner の両方で確認する。旧合計は別期間に保存して採点から外す。共通ライブラリ化せず各単位で完結させる。

## 既存 bot（前回 15:05 → 今）
前回判定の既存 bot 部分が欠落している。以下の前回値はすべてデータなし。掲載された stats の累計を直近 1 時間の増分として扱わない。

| 単位 | 判定 | 根拠と数字 |
|---|---|---|
| arb_paper_celo | **wait** | データなし→4 polls、機会 0、verified 0、errors 1。他人の裁定 13 件・+0.051 ドルは除外。 |
| arb_paper_ink | **wait** | データなし→5 polls、機会 0、verified 0、errors 0、log_errors 2。 |
| arb_paper_robinhood | **wait** | データなし→4 polls、機会 0、verified 0、errors 1。 |
| atomic_arb_arb1 | **wait** | データなし→5 polls、機会 0、verified 0、errors 0。上記 3 単位とともに最新の継続稼働は未確認。 |
| arb_paper_soneium | **fix** | データなし→19 polls、機会欄 76、model_only 19/19、verified 0、log_errors 3。+0.180502 ドルは全額除外。 |
| auction_paper_comet | **wait** | データなし→Ethereum 6 市場で各 480 polls、shots 0、在庫各 0～0.01 ドル。掲載された Arbitrum 2 市場も shots 0。残りはデータなし。 |
| fast_aave_small | **fix** | データなし→Base・Arbitrum・Optimism で shots 各 0、missed 13・14・30、errors 128・284・780。掲載 3 チェーン計 57 件を見逃し、errors 1,192。RPC 非対応・アクセス拒否あり。 |
| fast_morpho_base | **fix** | データなし→222,456 blocks、shots 150、open 5、won/tie/lost 0/0/0、未監視の見逃し 88/88、errors 266、eval_errors 446、head_gaps 59,547。500ms 以内 56.5%、勝ちの推定純益 0 ドル。11:20 の参考値 errors 175→266（+91）。 |
| keeper_paper_aura | **wait** | データなし→掲載された 5 チェーンで各 6 cycles、pools 0、shots 0。過去の停止記録があり、現時点の稼働は未確認。再開提案なし。 |
| keeper_paper_beefy | **fix** | データなし→Base 157 cycles、shots 2、taken 2、suspect 11、sim_ok 276、sim_ratio_last 0.000495。旧 best_net +127.7915 ドルと観測報酬 +1,005.5002 ドルは採用しない。Arbitrum は 156 cycles、shots 0、best_net −0.041 ドル。 |
| keeper_paper_convex | **wait** | データなし→79 cycles、461 pools、shots 0、errors 7。best_net +36.4102 ドル、観測報酬 +111.7049 ドルは確認済み機会に数えない。 |
| keeper_paper_pegkeeper | **wait** | データなし→478 polls、shots 0、最大粗益 0 ドル、best_net −0.02 ドル。連続稼働時間と前回との差が不明。 |
| u_scout_tx_earners・u_earner_verify・u_earner_follow | **wait** | 探索・検証を継続。follow の thin_with_rows 193→199、copyable 2→2。利益採点の対象外。 |
| u_liq_missed・liq_flash_dryrun | **wait** | slow_catchable_net_usd・最新 sim_ok はデータなし→データなし。サービス状態だけでは成功件数を判定できない。 |
| その他の稼働中の既存 paper bot | **wait** | 個別成績データなし→データなし。liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2 等の最新値は未掲載。資産別ボーナスや実行費用の確認もデータなし。 |

停止済み keeper_probe_equilibria・u_deepseek_judge 等は再採点しない。本番 liq_flash_l2 は paper 判定の対象外。16:00 JST のサービスは active、最新の送信数・損益はデータなし。

### 既存 bot の修正依頼（Opus 向け）
1. **arb_paper_soneium**。19/19 polls のモデル値を分離したまま、同一ブロックの Quoter・往復シミュレーションと実行ガスを確認する。ログ取得の鍵要求 1 件・非対応 2 件は中継側の対応状況を確認し、verified_polls 0→実測件数を比較する。
2. **fast_aave_small**。Base・Arbitrum の method_not_supported と Optimism の 403 を中継のチェーン・メソッド別に切り分ける。監視対象数、補完できたブロック数、見逃し、資産別ボーナスとガスを確認できた件数を比較する。見逃し 57 件を lost と混同しない。
3. **fast_morpho_base**。3 秒の読み取りタイムアウトと評価エラーを分け、未監視 88 件の原因を集計する。shots 150 件を未決・期限切れ・対象外・競争結果判明に分解し、検出時刻・ブロックと実取引順序を照合する。速度改善より先に勝敗を判定できる割合を測る。
4. **keeper_paper_beefy**。Base の shots 2 件について発見時の報酬見積もり、当方のシミュレーション結果、実際の受取額、ガス、競合取得時刻を突き合わせる。suspect 11 件と旧合計を除外し、sim_ok 276 件のうち純益が確認できた件数を出す。taken 2 件だけで先を越された割合を確定しない。

## オーナー向け
- **判断が必要：DeepSeek API の残高不足。** 15:43・15:50 JST に HTTP 402 が 2 回。16:00 JST に qd-ds-builder.service は failed、timer と qd-runner-ds は active。新規作成と修正を再開するための残高追加の可否・予算はオーナー判断。残高・単価・追加必要額はデータなし。既存 paper の実行障害とは分ける。
- 生成失敗 1 回で 78,238 トークンを使用。Opus は残高不足時の反復失敗を抑え、JSON 途切れと生成量を確認する。復旧後は新規横展開より探索成績の分離を優先する。
- 有料 RPC は保留。fast の掲載範囲で won/tie は 0、slow_catchable_net_usd はデータなし。公開 RPC が原因で動かせない 1A 候補も確認できない。
- メモリは合計 7,776 MB、利用可能 6,431 MB、確保目標 800 MB を 5,631 MB 上回る。サーバー増強の提案なし。
- 本番検討候補、鍵の変更、実資金の投入、既存 bot の停止提案はいずれもなし。P36 は修正後の sim_ok を確認してから契約設計の判断に進む。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
