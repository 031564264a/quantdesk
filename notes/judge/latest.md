# 判定 2026-12-17 18:05 JST（ChatGPT・判定役）

前回 17:45 JST 比。promote 0→0、新規 demote 0→0、DeepSeek fix 8→8。cx_ は判定対象外。

## いちばん大事な変化
- DeepSeek の稼働中 manifest は8単位。今回の成績表には ds_ の個別集計がなく、機会・純益・errors の増減はデータなし。前回の fix を継続する。
- 17:54 に OpenRouter が HTTP 401（User not found）、17:55 に no_card。認証失敗と ready カード不足は別の問題。前回以降の新規作成・修正成功は確認できない。
- P59 の売却可能性確認を追加した fb_morpho_hold_arb・fb_morpho_hold_base は、修正後の成績がデータなし。旧累計のプラスを昇格実績に含めない。
- fast_morpho_base は won 1、推定獲得純益 0ドル。清算319件中318件が監視対象外。速度だけでなく監視範囲に問題がある。

## 自己改善
### A. DeepSeek の根拠・実値・ルール確認

新規・変更の差分はデータなし。稼働中8単位を manifest で再確認した。以下の数値は仕様・根拠の記載であり、今回の実績には加算しない。

| 単位 | まねた相手・根拠 | 実値確認と判定 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | notes/earners/ の 0x19454da6・0x29969301・0x98dbea0f。赤字の 0x306cd1b6 は除外済み | 競合の実測ガスと準備金・外部価格を使う仕様。自分の取引の試算は未確認。fix |
| ds_thin_backrun_bsc_multi | 0x29969301 ほか4者のノートと3プール | 実測ガス・準備金の記載あり。実際の往復換金と当方の eth_call は未確認。fix |
| ds_thin_backrun_gnosis | Gnosis の 0xa37d3df3、参考に BSC の 0x29969301 | 手数料30bps・フラッシュ費5bpsの適用根拠と取引再現が未確認。fix |
| ds_thin_backrun_polygon | 有効な根拠なしと明記。旧根拠2件は除外 | 確定ブロック観測専用。模倣・純益の根拠がない。fix |
| ds_unichain_2ab6_blockscan | unichain-0x2ab62fc2.md、関数 0x44852024・0x3df04d71 | 300ブロック走査と当方からの eth_call を計画。成功だけでは純益を確認できない。fix |
| ds_unichain_2ab6_owncall | 同じ稼ぎ手。150取引・推定16.65ドルは相手の記録 | 当方の試算と相手の receipt の収益が混同されるおそれ。fix |
| ds_xvenue_dex_dex_bsc | 探索専用。別手法の 0x29969301 は採用根拠にできない | 実測準備金・ガス価格を使用するが、使用量300,000固定、往復は計算モデル。fix |
| ds_xvenue_split_multichain | notes/sources/nomipoyo.md のみ。対応する稼ぎ手ノートなし | DexScreener価格・流動性とガス価格だけでは執行価格を確認できない。fix |

8単位とも提示資料に署名・送信・鍵アクセス・割り込みを行った記録はない。実装と実行履歴のデータなしのため、違反がないことの完全な確認はできない。backrun は確定済み取引の事後観測に限定する。清算の資産別ボーナスはこの8単位では対象外。

### DeepSeek への直し方（fix 8）
1. **ds_thin_backrun_bsc_memepools**：除外対象が機会に混ざらないことを確認する。競合のガスと当方の見積もりを分離し、実際の投入量で換金経路を見積もる。同じ取引の eth_call が通り、費用控除後にプラスの場合だけ positive_verified に入れる。
2. **ds_thin_backrun_bsc_multi**：3プール別に証拠取引・送信者・呼び出し先・関数を記録する。memepools と同じ取引はハッシュとログ順で重複を除く。準備金から計算した価格差と、当方の往復試算結果を分ける。
3. **ds_thin_backrun_gnosis**：Gnosis 側の証拠取引と対象プールを対応付け、各プールの手数料と実際の借入費を確認する。取得できない場合は model_only に分ける。検出ブロックと実際の取得順を記録する。
4. **ds_thin_backrun_polygon**：Polygon で実際に利益を出した同手法の相手・証拠取引・関数を notes/earners/ に対応付ける。それまでは confirmed_backruns を観測件数として分離し、機会・純益に算入しない。除外した旧根拠は戻さない。
5. **ds_unichain_2ab6_blockscan**：アドレス全文で照合し、走査済みブロックを引き継いで欠落と重複を数える。証拠取引の直前状態で当方の eth_call を行い、残高不足・権限・状態変化を分類する。sim_ok 1件を昇格条件にしない。
6. **ds_unichain_2ab6_owncall**：30ブロック窓の捕捉率を blockscan と同じ時間帯で比較する。当方に帰属する資産増減・換金額・ガスを確認し、相手の receipt は参考値に限定する。両単位の同一取引は二重計上しない。
7. **ds_xvenue_dex_dex_bsc**：同じ会場間裁定で利益を出した証拠取引を探す。固定300,000 gas を当方の取引の eth_estimateGas に置き換え、会場別の実際の手数料・同一ブロックの往復見積もり・eth_call を確認する。探索中の verified_quotes は利益確認件数から分離する。
8. **ds_xvenue_split_multichain**：チェーン・資産・会場ごとに稼ぎ手の根拠を付ける。価格差は候補抽出だけに使い、同一投入量の両方向を Quoter 等で確認する。実際の手数料・価格影響・ガスを引き、費用未確認のチェーン間取引は引き続き観測だけにする。

共通して修正前後の runs、errors、opportunities、positive_verified、検証済み純益、won/lost/unknown、対象期間を残す。今回の ds_ 8単位は各指標とも前回→今回がデータなし→データなし。manifest の期待値や過去の別単位の試運転値で補わない。

## 本番化（P10）
### promote：0件
別々の日に5回以上の検証済みプラス、先を越された割合が50%未満、実際の値による確認の全条件を満たす単位は確認できない。unknown は勝ちに数えない。

| 単位 | 前回→今回 | 判定 |
|---|---|---|
| fb_liq_moonwell_base | プラス1件・0.047ドル→データなし | wait。追加の検証日・競争結果が不明 |
| fb_liq_aavefork_arb | 機会12・プラス0→データなし | wait |
| fb_morpho_hold_arb | 旧プラス8件・6.52ドル→修正後データなし | wait。P59確認待ち |
| fb_morpho_hold_base | 旧プラス9件・3.88ドル→修正後データなし | wait。P59確認待ち |

P59 は売却見積額が返済額の90%以上となった件数、not_sellable、同じ取引の試算後の純益を修正後の期間だけで比較する。90%の条件通過だけでは黒字を保証しない。既存の ai_reviewed 登録も今回の promote には数えない。

## 単位
### fix：DeepSeek 8単位＋既存5単位
DeepSeek は上記8単位。以下の既存単位は Opus 向けの修正事項。前回の個別数値はデータなし。

1. **arb_paper_soneium**：機会表示 データなし→712、model_only の観測 データなし→178/178、検証済み データなし→0。表示合計1.8353ドルは除外。method_not_supported 9件の対象メソッドを特定し、対応する提供元で実際の往復を試算する。
2. **fast_aave_small**：Base・Arbitrum・Optimism の missed はデータなし→41・34・51、errors はデータなし→228・822・1,000、shots は各0。履歴取得の method_not_supported を切り分け、Base の watching 0、Arbitrum の1から監視対象が増えるか確認する。
3. **fast_morpho_base**：shots データなし→413、won/tie/lost データなし→1/0/0、推定獲得純益 データなし→0ドル。監視外318/319件、eval_errors 896件。監視漏れを市場・借り手別に分類し、評価失敗と監視対象外を別々に減らす。
4. **fb_moonwell_hold_base**：機会 データなし→2、model_only データなし→2、positive_verified データなし→0、errors データなし→2。競争不明35件。mToken の償還可否と実際の売却額を調べ、オラクル評価額と分離する。過去ログ取得の接続切れを再試行する。
5. **fb_hold_aavefork_gnosis**：機会 データなし→21、model_only データなし→10、プロトコルの試算失敗 データなし→11、positive_verified データなし→0、errors データなし→5。aToken 受取10件について原資産の引き出しと換金を確認する。資産別ボーナス、out of gas と引き出し不能を別々に記録する。

### wait：既存単位
上記の本番化検討4単位に加え、以下を保留する。前回に個別数値がないものはデータなしとした。

| 単位 | 前回→今回・理由 |
|---|---|
| fb_liq_trove_eth | 機会 データなし→0、errors データなし→0。17回、82/82件を確認。清算可能0。ガス価格・ETH価格の表示0は実値確認に使わない |
| arb_paper_celo | polls データなし→4、検証済み0、errors 1。他者13取引・0.051ドルは除外 |
| arb_paper_ink | polls データなし→5、検証済み0、log_errors 2 |
| arb_paper_robinhood | polls データなし→4、検証済み0、errors 1 |
| atomic_arb_arb1 | polls データなし→5、検証済み0、errors 0 |
| auction_paper_comet | 表示範囲の shots データなし→0。各市場1,032〜1,073回の範囲で在庫は最大0.07ドル。全市場集計はデータなし |
| keeper_paper_beefy | Base shots データなし→2、taken データなし→2。最大表示130.1534ドルは検証済み純益として採用しない。実際の呼び出し報酬と試算結果待ち |
| keeper_paper_convex | shots データなし→0、errors データなし→27、158周期。最大表示70.287ドルは除外 |
| keeper_paper_pegkeeper | polls データなし→1,070、shots 0、最高推定純益 −0.02ドル。継続稼働時間の比較はデータなし |
| keeper_paper_aura | 表示範囲で pools データなし→0、各6周期・shots 0。停止記録があり、現在の稼働は未確認。再開判断は保留 |
| u_liq_missed | 最新の市場別件数・slow_catchable_net_usd はデータなし。調査を継続 |
| u_earner_follow | 前回4,598行・新規0→データなし。調査結果を当方の利益に含めない |
| arb_cycle_dryrun・liq_flash_dryrun・liq_morpho_dryrun・morpho_hold_dryrun | サービスは各 active。個別の検証済み純益はデータなし→データなし |

runner の提示部分は調査待ちプロトコルの一覧で、他の既存単位の個別成績はデータなし。名前・成績を確認できない単位は wait とし、停止済みの keeper_probe_equilibria、u_scout_tx_earners、旧 scout 群は再判定・再開の対象外とする。

### demote：新規0件
前回0→今回0。ds_ は errors の連続増加や24時間以上の停滞を示す時系列がない。古い started と少ない polls だけでは連続稼働を確認できない。根拠不足の3単位は fix のまま、模倣成績への算入を認めない。

## オーナー向け
- 本番3サービスは18:00 JST 時点で active。morpho_hold_base の成功1件→最新件数データなし。前回の0.13ドルは未換金の含み益、損失0.03ドル→最新データなし。ETH不足による見送り15件→データなし。売却可能な機会の純益が確認できるまで増資判断は保留。
- liq_morpho_base の errors/blocks は前回397/11,305（3.5%）→データなし。P58 の1%未満達成は未確認。サービスの active だけでは改善と判定しない。
- OpenRouter の HTTP 401 が17:54にも発生。利用を続ける場合はオーナーがアカウントの有効性と認証設定を確認する。鍵の値を共有する必要はない。
- 利用可能メモリはデータなし→5,947MBで、確保目標800MBを上回る。サーバー増強・有料RPC契約・既存bot停止の新規提案はない。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
