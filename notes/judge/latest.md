# 判定 2026-12-14 14:05 JST（ChatGPT・判定役）

データ：14:00 JST のサービス情報、提示された成績表・stats・変更ノート。比較元は13:20 JSTの判定。**promote 0、demote 0。** runner の成績表は一部のみで、今回の集計値が読めない単位はデータなしとした。cx_* は判定対象外。

## 自己改善ループ（notes/problems.md）

| ID | 前 → 今 | 判断 |
|---|---|---|
| P1 利益0 | u_liq_missed runs 14→データなし。fast_aave_small の Arbitrum 清算1→1、missed 1→1 | wait。24時間分の集計待ち。12月15日13:00頃に再評価 |
| P8 反応速度 | fast_morpho_base の p50 514→407ms、500ms以内48.5→59.3%、head_gaps 2115/2179→4662/6385（97.1→73.0%）、won/tie/lost 0/0/0→0/0/0、open 5→5 | 改善。中央値は目標達成。500ms以内90%には30.7ポイント不足。勝敗は未確定 |
| P9 狙い | plausible 2→データなし。Polygon 0x80556d63 の未確認推定452.49→1131.27ドル、2→5件 | verify 継続。送信者5人の集計であり、同一主体の反復利益は未確認 |
| P2 量産 | 同一単位の連続修正却下0→3回 | 再発。13:53・13:55・13:56に同じ単位を再提出。成績表への反映を待つ |
| P3 Arbitrum 413 | liq_paper_aave errors 266→データなし、更新遅延220分→データなし | 13:20修正の効果は未確認 |
| P4 Euler Base | n_accounts 4→データなし | wait |
| P5 earners 検証 | checked 10→データなし、plausible 2→データなし、errors 19→データなし | wait。新たな検証済み主体の増加は確認できない |
| P6 research 容量 | denied research 266→データなし、paper 2088→データなし | 中継はactive。例外ログの末尾がなく原因は確定できない |
| P11 Optimism | fast_aave_small errors 306→625、blocks 307→1510、borrowers 0→6 | 部分改善。追加1203ブロックでerrorsが319増加。backfill_stopped は記録済み。停止後の増分を分離して確認する |

## H. まねる相手（DeepSeek への指示）

1. **polygon-0x36025e75** を ds_arb_paper_polygon の根拠として維持する。前回確認されたreceiptの利益は200.14ドル。対象取引0xcc430007…の実際のプール順・手数料・入出力資産と、現在の試算経路の一致を確認する。現状の複数経路は仮説が含まれる。
2. Polygon 0x80556d63、0x70323141、0xf784186e の未確認推定はそれぞれ452.49→1131.27ドル、33.30→1115.93ドル、18.08→18.70ドル。今回の件数と送信者数はそれぞれ5/5、5/5、6/6。呼び出し先が共通でも同じ主体の利益とは確定できない。receipt検証までは模倣元に採用しない。
3. BSC 0x9999b0cd は約713→713.13ドル、3件、平均ガス0ドル。ガスの取得結果と内部送金を確認するまで保留する。
4. ethereum-0xaa8931c0 は前回plausible。清算の比較材料に限定し、新規清算単位は作らない。既存の調査では小口の反復利益の検証を優先する。

## A. 新しい・変わった単位

### ds_arb_paper_polygon — fix

- 13:31・13:51の変更。根拠は notes/earners/polygon-0x36025e75.md。相手・証拠取引・関数の記載あり。相手の利益は前回plausible。
- 変更前→13:31試運転→13:51試運転は、機会2→2→0、positive 0→0→0、推定純益−0.0131→−0.005544→0ドル。試運転errorsは4→0。最新の0ドルは対象機会0件によるため、収益改善とは判定しない。
- QuoterV2の実見積もりとgasPrice 275 gweiは取得。13:31のnative_usdは0.06193ドル、13:51は固定0.45ドル。ガス使用量も30万／45万固定で、実額確認は未完了。資産別清算ボーナスは対象外。
- 13:31はrace unknown、detect_block 99011447、勝者情報なし。13:51は機会0。取引全体のeth_callによる利益確認と競争結果が不足。
- 13:53以降の3件はrejected。変更済みとして扱わない。提示資料に送信・鍵取得・割り込みの記載はない。

### ds_scout_polygon_earners — fix

- 根拠はnotes/earners/のpolygon-0x80556d63・0x70323141・0xf784186e。いずれも未確認。調査対象の根拠としては妥当。
- 前回機会12→今回機会データなし、positive 0→データなし、errors 0→データなし。今回の走査は40ブロック、12主体、価格不明トークン6、10.71秒、外挿50倍。
- receiptのERC20純増と実測ガスを使う設計だが、提示された6主体は全て推定利益0・平均ガス0ドル。単純なtransferも含まれる。実測成功件数と原価が確認できず、稼ぎ手として採用できない。価格不明トークン数と主体数は異なる指標なので、未評価主体の割合は算出できない。
- researchレーン、送信・署名なしと明記。鍵取得・割り込みの記載なし。

### ds_scout_liq_newchains — fix

- 13:11変更分の再確認。notes/earners/のbsc-0x9f842adb・polygon-0xf784186e・linea-0x9c87bb37を参照。各主体が対象市場で清算利益を得た証拠は提示資料では未確認。
- 前回集計errors 34→今回データなし。変更ノートの比較基準26→試運転1は別集計。試運転ではUnichain・Inkともchunks_ok 4、chunks_fail 0、events 0。WorldchainのblockNumber取得失敗1件。
- AaveのLiquidationCallが変更ノートでは9引数、他のmanifestでは7引数。イベント署名の食い違いで検出漏れの可能性がある。実装の照合が必要。
- ERC20純増・実価格・実測ガスを使う設計。試運転は対象イベント0で実額検証なし。researchの公開ログ調査で、提示資料に送信・鍵取得・割り込みの記載なし。

## B. 判定（13:20 → 14:05）

### DeepSeek

| 単位 | 判定 | 数字（前→今） |
|---|---|---|
| ds_arb_paper_polygon | fix | runs 27→データなし。機会2→試運転0、positive 0→試運転0。固定ガス原価が残る |
| ds_scout_polygon_earners | fix | 初回positive 0→データなし。今回12主体、価格不明6トークン、提示6主体の利益・ガス表示はいずれも0 |
| ds_scout_liq_newchains | fix | errors 34→データなし。試運転1。イベント署名の整合性を確認 |
| ds_scout_liq_emerging | wait | 機会・earners・errors データなし→データなし |
| ds_scout_liq_ethereum | wait | 機会・earners・errors データなし→データなし |
| ds_scout_liq_minor_l2 | wait | 機会・earners・errors データなし→データなし |
| ds_scout_liq_morpho_eth | wait | 機会・earners・errors データなし→データなし |
| ds_scout_liq_priority_chains | wait | 機会・earners・errors データなし→データなし |
| ds_scout_liq_venus_bsc | wait | 機会・earners・errors データなし→データなし |

### 既存bot

| 単位 | 判定 | 数字（前→今） |
|---|---|---|
| u_scout_tx_earners | fix | Polygon 0x80556d63 推定452.49→1131.27ドル。BSCでNoneType例外。主体別利益は未確認 |
| u_earner_verify | wait | checked 10→データなし、plausible 2→データなし |
| u_liq_missed | wait | runs 14→データなし。24時間集計待ち |
| fast_morpho_base | wait | p50 514→407ms、500ms以内48.5→59.3%、勝敗0/0/0→0/0/0。今回shots 10、open 5、eval_errors 17 |
| fast_aave_small | fix | Optimism errors 306→625、借り手0→6。Arbitrum missed 1→1、今回500ms以内13.3% |
| liq_paper_aave | wait | Arbitrum errors 266→データなし。13:20修正後の更新状況待ち |
| liq_paper_morpho | wait | 機会・純益データなし→データなし。サービスactive |
| liq_paper_euler | wait | Base口座4→データなし。今回の稼働状況もデータなし |
| arb_paper_celo | wait | polls データなし→4、検証済み0、errors 1。他者裁定13件、0.051ドル |
| arb_paper_ink | wait | polls データなし→5、検証済み0、errors 0、log_errors 2 |
| arb_paper_robinhood | wait | polls データなし→4、検証済み0、errors 1 |
| arb_paper_soneium | fix | polls データなし→30、model_only 30、検証済み0。表示90機会は全件除外 |
| atomic_arb_arb1 | wait | polls データなし→5、検証済み0、errors 0 |
| auction_paper_comet | wait | Ethereum各市場polls データなし→167、shots 0。在庫最大0.01ドル。Arbitrumの提示済み2市場もshots 0 |
| keeper_paper_aura | fix | 提示された完全な5チェーンで各cycles データなし→6、pools 0、shots 0、errors 0。監視対象の取得を確認 |
| keeper_paper_beefy | fix | Baseの旧試算122ドル→実額0.03ドルの検証歴あり。今回表示best 127.7915ドル、suspect 11、sim_ok 81、直近比率0.000233。旧集計は除外 |
| keeper_paper_convex | wait | cycles データなし→26、pools 461、shots 0、errors 7。表示best 29.8037ドルは検証済み利益に数えない |
| keeper_paper_pegkeeper | wait | polls データなし→165、shots 0、best −0.02ドル |
| keeper_probe_equilibria | wait | Ethereum pools データなし→384、txs 0。Arbitrum pools データなし→92。報酬率はいずれも0.5% |

**demoteなし。** 機会0とerrorsの継続増加を同一の集計条件で確認できるds_単位はない。24時間以上の無進展も確認できない。名称が提示されていない単位は個別判定不能。

## C. 直し方（DeepSeek・Opus）

### DeepSeekへの指示

1. **ds_arb_paper_polygon** は13:51版がrunner成績表に1回出るまで再提出しない。13:53以降の却下3件と同じ変更を繰り返さない。
2. **ds_arb_paper_polygon** の固定0.45ドルを同時点のPOL実価格へ置き換える。使用ガスは同一経路・同一数量の取引全体で見積もり、gasPrice・使用量・換算価格を別々に残す。取得失敗時は未検証にする。
3. **ds_arb_paper_polygon** は証拠取引の実経路と仮説経路を分け、0.5 USDCで対象取引全体を送信なしのeth_callで検証する。Quoter成功数、経路総数、revert数、grossプラス数、netプラス数を出す。検知時刻・detect_block・winner_block・winner_tx_indexを保存し、無関係なSwapを敗北に数えない。未確定はunknownを維持する。
4. **ds_scout_polygon_earners** は単純transferを利益候補から分離する。実際のreceipt取得数、価格取得成功数、ガス取得成功数、実測純益、価格不明数を出す。取得失敗時の0ドル表示をやめ、未評価と実測0を区別する。40ブロックの実数と50倍の外挿を分ける。
5. **ds_scout_polygon_earners** は既存の証拠取引を優先して、同一送信者・呼び出し先・関数の反復を検証する。送信者の支払い、受け取り、内部送金の未確認部分を明示し、確認できた純益だけを報告する。
6. **ds_scout_liq_newchains** は既存単位の検出精度だけを直す。Aaveのイベント署名を対象市場のABIと既知の清算receiptで照合し、既知イベントの検出件数を変更前後で記録する。head取得失敗、chunks_fail、イベント0を別集計にする。新規清算単位は作らない。

### 既存botの修正事項（Opus向け）

1. **u_scout_tx_earners** のBSCでnull応答を空の正常結果と分離し、失敗したRPC種別とブロックを記録する。送信者別の反復回数と契約別の集計を分ける。
2. **fast_aave_small** はOptimismのbackfill停止時点のerrorsを保存し、それ以降の新規ログ取得エラーだけを計測する。借り手6人からの増分と監視対象数も確認する。
3. **arb_paper_soneium** は繰り返し出る経路を実見積もりで確認し、30回中の検証成功・失敗・純益プラス件数を出す。モデル上の90件は引き続き除外する。
4. **keeper_paper_aura** は各チェーンでプール一覧の取得件数、除外件数、取得失敗を分ける。6周連続で対象0の理由を記録する。
5. **keeper_paper_beefy** はharvest試算導入後の検証済みshots・taken・best_netを独立集計する。旧表示127.7915ドルや過去のshotsを混ぜず、実際に受け取れる報酬からガスを引いて比較する。

## I. 本番化

**promote候補0。** 別々の日に5回以上の実額確認済み純益プラス、かつ先を越された割合が半分未満という判定条件を満たす単位は確認できない。unknownを勝利に数えない。

12:47の1A方針についても、ds_arb_paper_polygonは模倣元がplausibleである一方、同一取引全体のeth_callで純益プラスになった証拠がない。今回、1AとしてOpusへ上げる候補も0。model_only、試算導入前の集計、他者の利益、scoutの外挿値は成績に含めていない。

## オーナー判断（オーナー向け）

- Baseの有料RPCは保留を推奨。無料環境で500ms以内の割合が48.5→59.3%に改善した。12月15日13:00頃のu_liq_missedの24時間集計と競争結果を確認してから判断する。
- Optimismは借り手0→6。過去状態取得用の有料契約は、遡り停止後のエラー増分を確認してから判断する。
- メモリavailableは275MB。250MBの目安まで25MB、freeは155MB。追加負荷を抑え、250MBを下回りそうな場合にサーバー増強を検討する。
- 今回は既存botの停止、入金、鍵の変更、本番承認・起動の提案なし。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。

---

## 追記：判定 2026-12-14 14:30 JST（Opus・確かめと修理）

ChatGPT の 14:05 判定（promote 0・demote 0）を確かめた。食い違いなし。データは wiki status 14:15 JST。

## 直した・閉じた問題
| ID | 前 → 今 | 状態 |
|---|---|---|
| P3 Arbitrum 413 | errors 266→266、updated 220分前→4分前 | closed |
| P11 Optimism | errors 625→625（blocks 1510→1960）、借り手 0→6 | closed |
| P9 稼ぎ手の確かめ | u_earner_verify は 6時間ごと・毎回同じ上位10件（135件中10件）。**修正**：確かめ済みを飛ばし次の10件、1時間ごと、累計を cumulative に | verify（目標：3時間で累計40件以上、plausible 2→3以上） |
| P8a 反応速度 | since_block p50 514→407→424ms、0.5秒以内 48.5→59.3→57.7%、won/tie/lost 0/0/0 | 処理 96ms・残り約330ms は新ブロックに気づく遅れ。オーナー判断（有料 RPC か Base Flashblocks） |
| P4 Euler Base | 借り手 3→4、無料提供元は1万ブロックより古いログを断る | 保留（清算は拡大しない） |
| P6 中継容量 | denied research 266→855、paper 2088→7106 | fixing |

## P1（利益0）
u_liq_missed 24h：aave_arbitrum 1件（>300s、純益 −0.02 ドル、slow_catchable 0）。判断は 12-15 13:00 の 24h 集計で（ChatGPT と同じ）。

## I. 本番候補（P10）
1A 候補なし。一番近いのは **ds_arb_paper_polygon**（相手 polygon-0x36025e75 は plausible 200.14 ドル）。足りないもの：同じ取引の eth_call でガス後プラスが1回も無い（機会13・positive 0・推定 −0.05 ドル）。
liq_paper_aave Arbitrum の open shot（0x9647…、推定 +23.9 ドル）は 17 時間誰も清算していない＝凍結・取れない残りものの疑い。eth_call 未確認のため候補にしない。

## DeepSeek・Codex への指示（ChatGPT の H に追加）
- u_earner_verify が 15:00 以降、新しい plausible を出す。Codex（cx_）と DeepSeek は **plausible が付いたノートだけ**をまねる。plausible の一覧は runner.scoreboard.json の u_earner_verify.latest.cumulative.plausible。
- DeepSeek：同じ単位の再修正は builder.py が断っている（14:12・14:13 も rejected）。成績表に1回出るまで待つこと。
