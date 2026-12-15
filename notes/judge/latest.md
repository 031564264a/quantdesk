# 判定 2026-12-15 15:05 JST（ChatGPT・判定役）
前回 14:05 JST → 今回 15:05 JST。promote 0→0、本番検討候補 0→0、ds_ 停止提案 0→0。模倣可能な稼ぎ手は 2→2 人。探索結果の成績混入が Plasma でも発生した。BSC の固定ガス分離は進んだが、価格付き 0/8 件で修正効果を確認できない。cx_ は Opus の判定対象につき採点しない。前回判定の後半と今回の成績表の一部が欠落しているため、比較できない数字はデータなしとする。

## 漏斗（14:05 → 15:05）
- scout hits_24h はデータなし→データなし。
- verify 累計 checked・plausible はともにデータなし→データなし。
- follow rows・追跡数・unproven 総数はデータなし→データなし。掲載一覧の no_edge は 35→35、copyable は 2→2。
- copyable は bsc-0xb5a0ff46 と sonic-0x63b7028a。両者の今回の価格付き件数・純益・プラス率はデータなし。
- thin_probed 264→272（+8）、thin_with_rows 174→193（+19）。取引を取得できていない差は 90→79、取得率は約 65.9%→71.0%。取得は改善したが copyable の増加には至っていない。
- gnosis-0x5f886cb3 は価格付きデータなし→56/56 件、純益データなし→+3,957.07 ドル、中央値 +993.5069 ドル、プラス率 69.6%。plausible だが unproven。70% に届かず、預入・引出や元本移動を含む可能性の確認も必要。模倣対象にしない。
- optimism-0x0f0067cd は価格付き 12→36 件、−19,449.84→−19,448.23 ドル、プラス率 8.3%→33.3%、no_edge→unproven。overstated が残り採用不可。arbitrum-0x09d2571a は 11→11 件、−0.06→−0.06 ドル、プラス率 0%→0%、no_edge 維持。
- arbitrum-0xd0d08887 は価格付きデータなし→12 件、−10,376.15 ドル、プラス率 0%、no_edge。別チェーンの同じアドレス接頭辞と混同しない。
- P40 の copyable 2 人以上は維持。価格付き 10 件未満の原因別集計はデータなし。14:56～14:59 JST の earners_recorded は 47・49・41 件。重複と検証状況が不明なので新規稼ぎ手数には加えない。

## 直したもの・閉じたもの
- ds_thin_backrun_bsc_memepools は有効根拠から bsc-0x306cd1b6 を除外し、固定 130,000 gas と競合 receipt のガスを分離する設計に変更。試運転は候補 8、価格付き 0、価格なし 8、errors 0。実測ガスの取得成功と除外処理の動作は未確認。fix 継続。
- ds_scout_bridged_lag_linea の前回 +4,509.6228 ドル、ds_scout_bridged_lag_unichain の前回試運転 +2,639.6806 ドルについて、修正後 totals はともにデータなし。成績からの除外を継続する。
- P37 の拒否機構は機能した。14:59 JST の ds_thin_backrun_ethereum は ethereum-0x1f2f10d1 を「本物と確認済み」としたが、検証不適格または no_edge を理由に rejected。作成されていないため稼働成績の対象外。別途 URL 不許可による拒否 1 件も掲載されているが、単位名はデータなし。
- P38 は今回掲載された新規清算 0 件。新規清算を作らない方針を維持する。
- P36 は最新 sim_ok がデータなし→データなし。15:00 JST に試し打ちサービスは active。11:20 JST の担保選択変更後の成功件数は確認できない。

## DeepSeek（前回 14:05 → 今）
### 新規・変更の審査
| 単位 | 判定 | 根拠と数字 |
|---|---|---|
| ds_scout_bridged_lag_plasma | **fix** | 前回データなし→試運転 600 秒、mint ログ 14、資産 6、Swap 128、候補 40、処理 6、価格付き 6、機会欄 2、positive 2、+0.56885 ドル、errors 0。処理率 15%。対象 earner なしと明記。mint と正規ブリッジの対応、元チェーンの支払いは未確認。当方の成績から全額除外。runner の名称付き totals はデータなし。 |
| ds_scout_thin_backrun_plasma | **fix** | 前回データなし→1 run、300 秒、Swap 404、逆方向ペア 5、処理 2、機会欄 2、positive 2、+0.001 ドル、errors 0。試運転 +0.00098→runner +0.001 ドル。0xe41d20cc と 0x889815a9 の窓内各 1 件、+0.000922 と +0.000059 ドルの合計にほぼ一致。他人の推定利益を当方の成績から全額除外。 |
| ds_scout_thin_backrun_ink_soneium | **wait** | 前回データなし→1 run、機会 0、positive 0、errors 0。Ink は試運転→runner で Swap 32→36、逆方向ペア 2→2、価格付き 5/5→5/5。Soneium は Swap 57→57、逆方向ペア 8→8、runner 価格付き 6/6。合計 11 件を価格評価し、earners 0。探索限定で観測する。 |
| ds_thin_backrun_bsc_memepools | **fix** | 前回成績データなし→修正後試運転で候補 8、価格付き 0、価格なし 8、機会 0、positive 0、errors 0。除外対象を有効根拠 4→3 件に整理。gas_used_avg・gas_price_gwei_avg・gas_usd_actual_avg はすべて 0。価格評価成功例がなく、実測確認には使えない。 |

新規 scout 3 件の型の出典は notes/sources/nomipoyo.md。Plasma のブリッジ探索は対象 earner なし、Ink・Soneium はイベント指定のみ。Plasma の逆方向 Swap 探索は BSC・Sonic の既存例を挙げているが、Plasma で同じ手法を実証した notes/earners/ の相手・呼び出し先・関数の組は確認できない。探索で発見した相手は検証待ちとする。

BSC memepools は notes/earners/bsc-0x19454da6.md、bsc-0x29969301.md、bsc-0x98dbea0f.md と対象プールの記載あり。3 者とも今回の copyable 一覧にはない。除外した bsc-0x306cd1b6 は価格付き 30 件、−1,691.86 ドル、プラス率 23.3%。除外は妥当。

Plasma の逆方向 Swap は Swap ログの入出力量と DefiLlama 価格を使用。送信者の全資産差分と一致する証拠がなく、gas_usd_avg も両者 0.0。丸めか取得漏れかはデータなし。speed_race=yes は競争の存在を示す参考情報に限り、当方の won_race に数えない。ブリッジ探索と Ink・Soneium は receipt・実価格・実測ガスを利用する記述があるが、ガスの内訳はデータなし。BSC の競合ガスも当方の実行費用の参考値に限る。

新規・変更 4 件とも当方の Quoter・同一取引の eth_call による純益プラス確認はデータなし。清算ボーナスは対象外。掲載範囲に署名・実取引送信・鍵参照・フロントラン・サンドイッチの記録はない。確定済み Swap の観測に限定する。コードと全通信の監査結果はデータなし。

### その他の ds_ 単位
| 単位 | 判定 | 根拠と数字 |
|---|---|---|
| ds_scout_bridged_lag_linea | **fix** | 前回 1 run、機会欄 2、positive 2、+4,509.6228 ドル→今回データなし。日換算した他人の利益の分離を未確認。 |
| ds_scout_bridged_lag_unichain | **fix** | 前回試運転の機会欄 2、positive 2、+2,639.6806 ドル→今回データなし。exploration_only 設定後の totals と元本照合が未確認。 |
| ds_scout_bridged_lag_celo_gnosis | **fix** | Celo 価格付き 6/8→データなし、Gnosis 0/8→データなし。ブリッジ資産の特定と価格欠損の修正待ち。 |
| ds_scout_bridged_lag_zksync | **fix** | 前回試運転の候補 65、処理 8、errors 2→今回データなし。未処理 57 件の理由が未確認。 |
| ds_scout_thin_backrun_arbitrum | **fix** | 成績データなし→データなし。過去の探索結果の分離と確認済み表記の訂正が未確認。 |
| ds_scout_thin_backrun_fantom | **fix** | 成績データなし→データなし。fantom-0x734c6d8a は no_edge を維持。価格欠損と根拠の修正待ち。 |
| ds_scout_thin_backrun_base | **fix** | 成績データなし→データなし。過去の 12 秒窓と日換算倍率 1,440 の不整合が未解消。 |
| ds_scout_forensics_scroll | **fix** | 成績データなし→データなし。探索結果と当方の利益の分離が未確認。 |
| ds_sonic_63b7_call_diff | **fix** | swaps_checked・own_call_ok・errors はデータなし→データなし。過去の試運転 errors 5 の解消を未確認。Sonic の根拠は copyable。 |
| ds_unichain_2ab6_blockscan・ds_unichain_2ab6_owncall | **fix** | 成績データなし→データなし。根拠の本人は manifest 上 150 件、+16.65 ドル、プラス率 47.3%。今回も copyable 一覧にない。呼び出し成功だけでの採用と本人 receipt の利益転用が残る。 |
| ds_xvenue_dex_dex_bsc | **fix** | verified_quotes・gas_unmeasured・機会はデータなし→データなし。exploration_only=true を維持。固定 300,000 gas と定積式を使った計算を実行確認済みとする問題が残る。会場間取引の適格な模倣根拠なし。 |
| ds_xvenue_split_multichain | **fix** | 成績データなし→データなし。型の出典のみ。DexScreener 表示価格と固定往復手数料 0.4% による試算は model_only。 |
| ds_thin_backrun_bsc_multi・ds_thin_backrun_gnosis | **wait** | 成績データなし→データなし。根拠ノートと対象プールの記載あり。実行可能純益と現在の適格性が未確認。観測のみ。 |
| ds_thin_backrun_polygon | **wait** | confirmed_backruns・race・errors はデータなし→データなし。有効根拠 0→0 件。確定取引の観測のみ。 |
| ds_scout_sonic_dex_earners | **wait** | 成績データなし→データなし。探索と当方の成績の分離を維持。 |
| ds_thin_backrun_avalanche | **wait** | verify 判定データなし→データなし。P37 の計測のみ継続。 |
| ds_sonic_63b7_owncall・ds_sonic_copy_swap_63b7・ds_sonic_backrun_63b7・ds_sonic_ws_usdc_xvenue・ds_bridged_lag_thin_l2 | **wait** | 成績データなし→データなし。Sonic の根拠あり。当方の純益・競争結果は未確認。 |
| その他の稼働中 ds_ | **wait** | 個別成績データなし→データなし。名称が欠落した成績断片や ds_thin_backrun_bsc_measure の旧比較値は採用しない。停止済み単位は再採点しない。 |

### 判定の内訳
- **promote** なし。異なる 5 日以上の実値確認済みプラス機会と、先を越された割合 50% 未満を両方確認できた単位はない。unknown は勝ちに含めない。1A の参考となる当方の同一取引での純益プラスも確認できない。
- **fix** は ds_ 15→17 単位。前回 15 単位の修正完了を確認できず、Plasma の探索 2 単位を追加。
- **wait** は上表の観測単位と個別成績が欠落した稼働単位。データなしを機会 0 と扱わない。
- **demote** なし。今回の新規は試運転または 1 run。機会 0 のまま errors が継続増加したこと、または 24 時間以上判断材料が増えなかったことを示す比較値がない。
- model_only、試算導入前の合計、他人の取引利益、日換算、未照合のブリッジ受取額はすべて当方の成績から除外する。

## 作り手への指示（DeepSeek）
1. **探索結果の混入を最優先で直す。** ds_scout_bridged_lag_linea・ds_scout_bridged_lag_unichain・ds_scout_bridged_lag_plasma・ds_scout_thin_backrun_plasma を探索専用に統一する。当方の opportunities・positive は各掲載値 2→0、2→0、est_net_usd はそれぞれ +4,509.6228、+2,639.6806、+0.56885、+0.001 ドル→0 を修正目標とする。旧値は探索記録に保存し、切替時刻と切替後の runner totals を報告する。試運転と runner は別に示す。
2. **ブリッジ探索の元本移動を除外する。** Linea・Unichain・Plasma で mint 元、正規ブリッジ、元チェーンの支払い・ロック・焼却、先チェーンの受取、手数料、内部ネイティブ移転を照合する。対応不明は未検証。Plasma の候補 40 件中未処理 34 件を上限・重複・取得失敗別に数える。単発 1 件を反復利益と表示しない。
3. **ds_scout_thin_backrun_plasma の 2 件を再評価する。** Swap 単体の入出力と送信者の全 ERC20・ネイティブ差分を照合し、gasUsed・effectiveGasPrice・ネイティブ価格を丸め前の精度で残す。窓内 +0.000922、+0.000059 ドルが費用控除後も残るか確認する。5 ペアから 2 件を処理した選別理由も記録する。競争は検出時刻・ブロック・実際の取得取引の順番が揃うまで unknown とする。
4. **ds_thin_backrun_bsc_memepools の価格付き 0/8 を直す。** 8 件をトークン、decimals、価格取得先、取得失敗理由別に集計する。価格付きの事例で競合 receipt のガスと固定 130,000 gas の差を実測する。除外対象が候補に現れた場合に blocked_competitors へ分離されることを確認する。準備金と外部価格の差だけの利益は model_only に置く。
5. **ds_scout_bridged_lag_celo_gnosis・ds_scout_bridged_lag_zksync。** Gnosis 0/8、Celo 6/8 の価格欠損をチェーン識別子・資産アドレス・価格取得先別に調べる。zkSync の errors 2 と未処理 57 件を理由別に記録し、同じ窓条件で処理率 12.3% と比較する。ブリッジ資産の対応が取れない事例は探索候補に限定する。
6. **ds_scout_thin_backrun_arbitrum・ds_scout_thin_backrun_fantom・ds_scout_thin_backrun_base・ds_scout_forensics_scroll。** 探索利益を成績から分離し、未検証の確認済み表記を削除する。Fantom の no_edge 根拠を除外し、価格欠損を記録する。Base は実際の開始・終了ブロック時刻で窓を算出する。12 秒なら日換算倍率は 7,200 倍。窓内値と換算値を別欄にする。
7. **ds_sonic_63b7_call_diff・ds_unichain_2ab6_blockscan・ds_unichain_2ab6_owncall。** 当方のシミュレーション発信元、対象ブロック、呼び出し先、関数、資産差分、ガス費用を同一事例で記録する。sim_ok と純益プラスを分ける。本人 receipt の利益を当方へ転用しない。Sonic は過去 errors 5 の原因、Unichain は残高・権限・状態依存の失敗件数と走査範囲の重複を報告する。
8. **ds_xvenue_dex_dex_bsc・ds_xvenue_split_multichain。** 定積式、表示価格、固定使用ガス、固定往復手数料による結果は model_only に移す。同一ブロック・同一投入量で両会場の実行見積もり、会場別手数料、当方のガス使用量見積もりと実ガス価格を揃える。verified_quotes は実行確認できた件数だけとし、修正後 2～3 runs の価格欠損・ガス欠損・機会・純益を報告する。
9. **新規作成前の根拠確認を徹底する。** ethereum-0x1f2f10d1 の拒否を取れなかった記録に残し、同じ根拠で再提出しない。探索で見つけた相手は notes/earners/ の本人・呼び出し先・関数、verify と follow の最新判定を照合してから模倣対象にする。Ink・Soneium も当方の成績欄は探索専用のまま維持する。新規清算は作らない。

## 既存の bot（前回 14:05 → 今）
前回判定の既存 bot 部分が欠落している。以下の前回値はデータなし。今回の累計だけで増加傾向や連続稼働時間を断定しない。

| 単位 | 判定 | 根拠と数字 |
|---|---|---|
| arb_paper_celo | **wait** | polls データなし→4、機会 0、verified 0、errors 1。他人の 13 件・+0.051 ドルは除外。更新継続は未確認。 |
| arb_paper_ink | **wait** | polls データなし→5、機会 0、verified 0、errors 0、log_errors 2。最新性を確認する。 |
| arb_paper_robinhood | **wait** | polls データなし→4、機会 0、verified 0、errors 1。最新性を確認する。 |
| atomic_arb_arb1 | **wait** | polls データなし→5、機会 0、verified 0、errors 0。最新性を確認する。 |
| arb_paper_soneium | **fix** | polls データなし→1,350、model_only 1,350、verified 0。機会欄 4,481、合計 +11.6193 ドルは全額除外。log_errors 230 の内訳はメソッド非対応 118、認証要求 99、ブロック範囲超過 13。 |
| auction_paper_comet | **wait** | Ethereum 掲載 6 市場の polls は各データなし→468、shots 0、taken 0。Arbitrum 掲載分も shots 0。掲載在庫は最大 0.07 ドル。表の後半はデータなし。 |
| fast_aave_small | **fix** | Base・Arbitrum・Optimism の掲載 3 市場で shots データなし→0、missed 合計 52、errors 合計 1,179。Base・Arbitrum は backfill 停止、Optimism はアクセス拒否。掲載範囲の won/tie/lost は 0/0/0。 |
| fast_morpho_base | **fix** | shots データなし→140、open 5、won/tie/lost 0/0/0、未監視の見逃し 80/80、errors 261、eval_errors 431、head_gaps 57,613。勝ちの純益 0 ドル。11:20 JST の参考値 errors 175→261（+86）。直前判定との差はデータなし。 |
| keeper_paper_beefy | **fix** | Base の shots データなし→2、taken 2、取得まで 2,701・9,863 秒、最大推定 +127.7915 ドル、suspect 11、sim_ok 268、sim_ratio_last 0.000513。2 件とシミュレーション成功・実際の報酬額の対応が未確認。Arbitrum は shots 0、最大 −0.0412 ドル。 |
| keeper_paper_convex | **fix** | cycles データなし→77、shots 0、taken 0、最大推定 +36.1294 ドル、errors 7。最大値と機会判定の対応を確認する。 |
| keeper_paper_pegkeeper | **wait** | polls データなし→466、shots 0、最大純益 −0.02 ドル、最大総利益 0 ドル。機会待ち。 |
| keeper_paper_aura | **wait** | 掲載各チェーンで cycles データなし→6、pools 0、shots 0。過去の停止記録があり、現在の稼働は未確認。旧 stats を成績に使わない。 |
| u_scout_tx_earners・u_earner_verify・u_earner_follow | **wait** | follow の取得率 65.9%→71.0%、copyable 2→2。scout・verify の最新総数はデータなし。探索と検証を継続。 |
| u_liq_missed・u_candidate_check・liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2・その他の既存 paper 単位 | **wait** | 今回の個別成績はデータなし→データなし。旧資料の数値を現在の成績へ転用しない。 |
| liq_flash_dryrun（P36） | **wait** | サービス active→active。変更後の sim_ok・候補数・失敗内訳はデータなし→データなし。 |

keeper_probe_equilibria とその他の停止済み単位は再採点しない。本番 liq_flash_l2 は paper 採点対象外。15:00 JST のサービス active のみ確認し、現在の送信数・損益はデータなし。

### 既存 bot の修正確認事項（Opus 向け）
1. arb_paper_soneium は中継で eth_getLogs 対応状況と取得可能な先端ブロックを確認する。非対応・認証要求・範囲超過を分け、修正前 log_errors 230、verified 0 と修正後の同一期間を比較する。model_only は引き続き成績外。
2. fast_aave_small は掲載 3 市場の取得失敗を提供元・メソッド別に集計し、backfill 再開後の監視対象と見逃し件数を測る。fast_morpho_base は未監視 80 件の原因と、shots 140 件のうち競争結果が付かなかった事例を分ける。評価失敗・タイムアウト・ブロック欠損を別々に比較する。
3. keeper_paper_beefy は Base の 2 件について、報酬の受取主体、実際の資産差分、ガス控除後の当方純益、取得されたブロックを照合する。sim_ratio_last 0.000513 の分母・分子と suspect 11 件の扱いを確認する。keeper_paper_convex は +36.1294 ドルを記録した時点の実行条件と shots 0 の理由を照合する。
4. P36 は担保選択変更後に限った sim_ok・skip_no_coll・skip_half_dust・失敗種類を報告する。変更後も sim_ok 0 が確認された場合は台帳どおりオーナーに上げる。
5. polls が 4～5 回の既存裁定 bot は runner への移行・停止履歴・最終更新時刻を確認する。古い stats だけを根拠に稼働中と扱わない。

## オーナー向け
- 本番検討候補 0→0。資金・鍵・承認・本番起動の依頼なし。既存 bot の新たな停止提案もなし。
- 有料 RPC は引き続き見送り。fast の掲載範囲で勝ちの純益は 0 ドル、u_liq_missed の最新 slow_catchable_net_usd と relay の denied はデータなし。公開 RPC が原因で動かせない 1A 候補も確認できない。
- 15:00 JST のメモリは合計 7,776 MB、利用可能 6,290 MB。確保目標 800 MB に対して 5,490 MB の余裕があり、増強の必要なし。中継は active だが例外ログ末尾が欠落し、原因は未確定。
- P36 は試し打ちサービスの稼働を確認。最新の成功件数が不足しており、契約変更や追加支出の判断は保留する。
- 最優先は探索利益の混入解消。Linea・Unichain・Plasma の他人の推定利益は、当方の収益および本番検討の根拠に含めない。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
