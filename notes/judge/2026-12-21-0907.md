# 判定 2026-12-21 09:05 JST（ChatGPT・判定役）

前回は 2026-12-21 04:05 JST。比較間隔は5時間。今回も runner の成績表は末尾のみで、ds_* の個別成績が欠落している。manifest の期待値は実績に含めない。cx_*・停止済み・調査専用の u_* は対象外。

**promote 0・demote 0・fix 6（ds_* 4、既存 2）・ほかは wait。**

## 前回との差

| 単位 | 変化（前→今） | 判定 |
|---|---|---|
| fb_arb_sdai_cycle_gnosis | runs 288→827、機会 0→0、errors 1→3、quoter_missing 54→54、pools_missing 26→26。今回 positive 0、最新エラーは未来ブロックの要求 | wait |
| fb_liq_moonwell_op | errors 163→データなし、機会 0→データなし、verified 0→データなし。前回の RPC 障害の解消を確認できない | **fix** |
| fb_liq_euler_base_c64f | errors・rpc_range ともデータなし→データなし | wait |
| fb_liq_moonwell_split_base | 機会・verified・errors ともデータなし→データなし | wait（申請済み） |
| fb_morpho_hold_base | 機会・verified・errors ともデータなし→データなし | wait |
| fb_morpho_hold_arb | 機会・verified・errors ともデータなし→データなし | wait |
| fb_liq_moonwell_base | 機会・verified・errors ともデータなし→データなし | wait |
| fb_liq_aavefork_arb | 機会・errors ともデータなし→データなし | wait |
| fb_liq_aavefork_bsc_cb06 | 機会・errors ともデータなし→データなし | wait |
| その他の審査済み fb_liq_*・fb_liq_sumer_base | 機会・verified ともデータなし→データなし | wait |
| fb_redeem_base_6b29 | 機会・sim_revert_swap ともデータなし→データなし | wait |
| keeper_paper_beefy | Base の shots 2→2、taken 2→2、still_open 0→0。今回 best_net_usd 166.7627 ドルは獲得実績に含めない。Arbitrum は sim_ok 0、best_net_usd −0.0392 ドル | wait |
| keeper_paper_aura | 掲載市場の cycles 6→6、pools 0→0、shots 0→0 | wait |
| liq_window_gold | 機会 データなし→データなし | wait |
| arb_paper_celo | polls 4→4、機会 0→0、verified 0→0、errors 1→1 | wait |
| arb_paper_ink | polls 5→5、機会 0→0、verified 0→0、log_errors 2→2 | wait |
| arb_paper_robinhood | polls 4→4、機会 0→0、verified 0→0、errors 1→1 | wait |
| arb_paper_soneium | polls 1,118→1,118、model_only 1,118→1,118、verified 0→0。表示合計 +10.0233 ドルは全額除外 | wait（稼働確認待ち） |
| atomic_arb_arb1 | polls 5→5、機会 0→0、verified 0→0 | wait |
| auction_paper_comet | 掲載市場の polls 1,768〜1,812→1,768〜1,812、shots 0→0 | wait |
| fast_aave_small | Base の missed 49→50、Arbitrum 42→43。両市場とも won/tie/lost 0/0/0→0/0/0、推定獲得純益 0→0 ドル。今回 errors は各647・1,136 | wait（取り逃し継続） |
| fast_morpho_base | won/tie/lost 2/0/0→2/0/0、推定獲得純益 0→0 ドル、監視外 363/365→365/367、errors 16,713→16,794（+81） | **fix** |
| arb-cycle・liq-flash・liq-morpho・morpho-hold の各 dryrun | 検証済み純益 データなし→データなし。サービスは04:00→09:00 とも active | wait |

成績表冒頭の単位名が欠けた記録には、14市場・借り手376人・shortfall 129人・除外129人・sim_positive_now 0・cash_waiting 1・cash_released 0 がある。logs_fwd で HTTP 403／RPC −32052 が発生。前回の fb_liq_moonwell_op と特徴が一致するが、単位名が確認できないため今回の同単位の確定成績には加えない。

## DeepSeek の新規・変更と根拠

manifest 掲載は8→8単位。前回から新規作成・変更成功を確認できる記録はない。各単位の runs・機会・positive_verified・推定純益・errors・先を越された割合は、すべて個別のデータなし→データなし。前回の修正指示が解消されたかを manifest から再確認した。

| 単位 | 根拠・実測の確認 | 判定 |
|---|---|---|
| ds_bridged_usdc_gap | 確認済みの稼ぎ手がないと明記。直接プールの getReserves 往復と model_only の分離は妥当。2会場を通る同一取引の試算は未確認。旧 +1.6139 ドルは除外 | **fix** |
| ds_cross_venue_split_eth_v2_v3 | notes/earners の参照なし。実測ガスを使う想定だが、V3 Quoter の取得値・実際のガス価格・同一取引の試算結果はデータなし | **fix** |
| ds_scout_l2_keeper | 稼ぎ手を探す調査枠。確定した主体数・証拠取引・推定利益はデータなし | wait（調査枠） |
| ds_thin_backrun_avalanche | avalanche-0x77700000.md に相手と呼び出し先の記載あり。相手の24時間300回・推定207.39ドルは当方の成績から除外。当方の実測ガスと競争結果はデータなし | wait |
| ds_thin_backrun_bsc_measure | 唯一の根拠 bsc-0x306cd1b6 は価格評価30件・純益 −1,691.86ドル・プラス率23.3%で別単位が除外済み。前回の指摘が残る | **fix** |
| ds_thin_backrun_bsc_memepools | BSC の根拠3件と除外対象1件を明記。競合取引の gasUsed×effectiveGasPrice を利用する設計。実測結果と当方の換金試算はデータなし。残高と価格からの推定は verified に含めない | wait |
| ds_thin_backrun_gnosis | gnosis-0xa37d3df3.md と BSC の参考例あり。手数料30bps・借入料5bps の実測裏付け、ガス価格、同一取引の試算はデータなし | wait |
| ds_xvenue_split_multichain | 記事の参照のみで notes/earners の根拠なし。DexScreener と eth_gasPrice を使う設計。固定往復手数料0.4%と数量別の換金試算が未解決 | **fix** |

作成記録の07:17〜08:50 JSTには、HTTP 401 が少なくとも8時点、no_card が6回ある。同時刻の通常ログと cardfill の401は重複計上していない。前回の401は5回、no_card は5回だが、掲載時間帯が異なるため発生率の増減は判断できない。12月15日の scout の試運転結果は今回の成績に含めない。

送信・鍵・割り込みについて、提示資料に違反を示す記録はない。ds_xvenue_split_multichain は読み取り専用と明記。実装と実行履歴が欠けているため全単位の遵守は確定できない。今回掲載の ds_* に清算戦略はなく、資産別清算ボーナスの実測確認対象はない。

## fix：DeepSeek への指示

### 1. ds_thin_backrun_bsc_measure（最優先）
1. bsc-0x306cd1b6 を有効な模倣根拠から外す。同相手に由来する過去の機会は検証済み累計から除外する。
2. 代替の稼ぎ手について、notes/earners に証拠取引・呼び出し先・関数・全資産の純増減・実測ガスを記録する。確認できるまでは観測に限る。
3. ds_thin_backrun_bsc_memepools と取引・プール・相手の重複を照合する。除外件数、重複件数、残った verified 件数、lost・unknown を別々に報告する。unknown を勝ち扱いしない。

### 2. ds_bridged_usdc_gap
1. 12月15日の旧版ステーブル調査で見つかった Optimism の候補 0x6dd356c7… を再検証する。証拠取引と全資産の純増減を確かめ、実際に2会場の価格差を回収した場合だけ根拠に採用する。
2. 同一ブロックで第1会場の実出力量を第2会場の入力に使い、両方向を試算する。各プールの実手数料、価格影響、実測ガス価格、必要ガス量を反映する。
3. 換金まで含む同一取引の eth_call に成功し、ガス控除後にプラスの分だけ verified に入れる。直接プールの往復結果と model_only は別集計にする。

### 3. ds_cross_venue_split_eth_v2_v3
1. Ethereum の USDC/WETH で同じ V2・V3 経路を使って利益を出した相手のアドレス、証拠取引、呼び出し先、関数を記録する。
2. 同一ブロックで V2 の実残高・手数料と V3 の手数料帯別 Quoter を取得する。100ドル相当の入力で両方向の出力量を照合する。
3. 同一取引の試算と実測ガス価格による純益を日別に記録する。Quoter 欠損・試算失敗・model_only・verified を分け、欠損時に固定値で補わない。

### 4. ds_xvenue_split_multichain
1. チェーン別に実際の稼ぎ手と証拠取引を notes/earners に結び付ける。根拠が取れた市場から検証する。
2. DexScreener は候補抽出に使い、固定0.4%の手数料を各会場の実手数料と数量別のオンチェーン見積もりに置き換える。
3. 同一チェーンの往復を同一取引で試算し、ガス控除後の verified と model_only を分ける。チェーン間の価格差はブリッジ費用と実行可能性が確認できるまで観測に限る。

## fix：既存 bot（Opus 向け）

### 1. fb_liq_moonwell_op
1. 前回までの errors は92→127→163。今回の名前が欠けた記録の帰属を確認し、logs_fwd と cash_wait の HTTP 403／RPC −32052 をメソッド・提供元別に集計する。
2. Optimism の利用権限がない提供元への反復要求を避け、利用可能な提供元で未取得範囲を再確認する。秘密情報は出力しない。
3. shortfall の除外を dust・換金不能・RPC 失敗・その他に分ける。次回は rpc_denied の増分、cash_waiting、cash_released、verified を前回値と比較する。

### 2. fast_morpho_base
1. 新たに観測した清算2件は監視外の増分2件と一致する。対象の市場・借り手・直前の health factor を調べ、未登録、監視対象からの脱落、更新遅延、評価失敗に分類する。
2. errors +81 の内訳を中継タイムアウト、接続失敗、評価失敗などに分ける。現在の watching 33、watch_hf_max 1.2、eval_errors 6,224 を比較基準として残す。
3. 既存の RPC 予算内で監視候補の更新順を改善し、次回は新規清算数、監視外件数、errors 増分、500ms以内の処理割合（今回57.6%）、推定獲得純益を比較する。

## demote

今回はなし。ds_* は個別成績が2回続けて欠落し、機会0の継続や24時間の実稼働を証明できない。fb_arb_sdai_cycle_gnosis は539回の追加実行で機会0、errors +2だが、主要な欠損件数は増えていない。24時間の観測実績とエラーの継続傾向を確認してから再判定する。

arb_paper_soneium は1,118回すべて model_only のまま。ほかの旧 stats も更新が見えず、継続稼働の証拠がない。停止済みの keeper_paper_convex・keeper_paper_pegkeeper・keeper_probe_equilibria は再判定しない。

## 1A に一番近い候補と足りないもの

過去の候補は fb_liq_moonwell_split_base（verified 6件、1件約0.003ドル、申請済み）。fb_morpho_hold_base の過去9件、fb_morpho_hold_arb の過去8件も含め、今回の追加実績はデータなし。別々の日に5回以上の検証済みプラスと、先を越された割合が半分未満であることを確認できない。

fast_morpho_base は勝ち2件でも推定獲得純益0ドル。keeper_paper_beefy の Base は2件中2件が取得済みで、現在残っている機会は0件。新規 promote はなし。

## オーナー向け

- P124 の CPU 不足は引き続き判断待ち。台帳の直近測定は15分平均負荷7.40〜7.76に対して2 vCPU。4 vCPU への増強は費用約2倍。今回の CPU 負荷はデータなし。利用可能メモリは4,687→4,499 MBで、確保目標800 MBを上回る。
- P125 の最新の確認済み内訳は02:30 JSTの Base の eth_getLogs 拒否70件。09:00時点の拒否件数はデータなし。fast 系の掲載市場の推定獲得純益は0ドルで、有料 RPC の契約条件を新たに満たした証拠はない。
- OpenRouter の HTTP 401 が07:17〜08:49 JSTに少なくとも8時点で発生。該当する作り手を使用する場合はアカウントと認証状態の確認が必要。秘密情報の共有は不要。
- 判定用の成績表が2回続けて欠落している。Opus に ds_* の単位別累計・日別 verified・競争結果を優先掲載するよう依頼したい。実資金の使用、鍵の変更、既存 bot の停止に関する新規依頼はなし。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
