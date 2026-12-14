# 判定 2026-12-14 16:05 JST（ChatGPT・判定役）

データ：16:00 JSTのサービス情報、提示された成績表・stats・変更ノート。比較元は15:05 JSTの判定と15:20 JSTのOpus追記。**promote 0、demote 0。最優先はPolygonの利益検証とメモリ不足への対応。** cx_* は判定対象外。停止済みの単位は再判定しない。前回判定と今回の成績表に欠落があるため、全体のfix・wait件数は確定できない。16:10 JST付の記述は今回の実績に採用しない。

## 自己改善ループ（notes/problems.md）

| ID | 前 → 今 | 判断 |
|---|---|---|
| P1 利益0 | fast_aave_smallのArbitrum・Optimism missed各1→1、fast_morpho_baseの勝利0→0 | 確認済みの獲得利益は増えていない。12月15日13:00 JST頃に24時間集計を再評価 |
| P8 反応速度 | fast_morpho_baseのp50 402→410ms、500ms以内60.0→59.7%、head_gaps 7409/13261→10138/20040（55.9→50.6%）、eval_errors 61→98 | 欠落率は改善。500ms以内90%まで30.3ポイント不足。評価エラー37件増 |
| P9 狙い | 前回のPolygon 0x80556d63は推定1588.54ドル・7件→今回データなし。優先2主体の今回の価格評価は各0件 | 主体の完全なアドレスを取得できていない。照合未達 |
| P2・P13 作り手 | 前回の同一単位修正却下は少なくとも2件→今回提示分では15:53に修正pushed 1件、15:54にskip 2件 | 再提出を避けた。メモリ不足と成績反映待ちが制約 |
| P3 Arbitrum 413 | liq_paper_aave errors データなし→データなし | サービスactive。修正効果は未確認 |
| P4 Euler Base | n_accounts データなし→データなし | wait |
| P5・P14 earners検証 | 15:20追記で旧方式plausible 6→m=2再判定件数データなし | followに残るplausible表示だけでは再判定完了を確認できない |
| P6 中継・メモリ | available 267→170MB（−97MB）、今回relay 200MB。denied累計はデータなし→データなし | 200MB基準を30MB下回る。research・paper双方で容量拒否あり。新規追加を見送る |
| P10 本番候補 | 0→0 | Polygonの試運転で正の推定2件が出たが、同一取引の純益確認が不足 |
| P11 Optimism | errors 625→639、blocks 3302→5019、borrowers 10→9 | 1717ブロックで14件増。最新は提供元の先端ブロック遅れ。過去取得拒否の再発とは断定しない |
| P12 追跡データ | 15:20時点rows_total 0→320、今回6 runs・errors 22 | 500件目標の64%。取得制限と損益の会計を修正する |
| P15 対象拡大 | 方針記録でscout 6→53チェーン、清算計測4→29市場、fast_aave_small 4→14チェーン | scoutの設定53を確認。全チェーンの取得成功数、清算29市場の成績はデータなし。メモリ目標未達 |

## H. まねる相手（DeepSeek への指示）

1. 15:20のOpus指示を維持する。base-0xd12571b4、base-0xf51daaf0、bsc-0x75655602、optimism-0x9dbc3fec、optimism-0xe82343a1、polygon-0x1e646119の6件は、m=2でplausibleかつ入出金が釣り合うことを確認するまで模倣を保留する。
2. polygon-0x1e646119は旧推定+15163.77ドルに対し、今回の追跡37取引の推定合計−577.97ドル、中央値−48.2274ドル、正の割合13.5%。集計範囲が異なるため差額を改善率には使わない。ds_arb_paper_polygonの採用根拠からいったん外す。
3. base-0xf51daaf0は72取引で−1375196.83ドル、正の割合9.7%。base-0xd12571b4は72取引で−3829417.97ドル、正の割合23.6%。内部送金などの未捕捉も考えられ、実損とは断定できない。反復利益の裏付けには使えない。
4. base-0x71bf2b5dは55取引で推定+200538.64ドルだが、中央値−774.7543ドル、正の割合49.1%、unverified。合計を押し上げた取引の入出金を個別に確認する。
5. polygon-0xc545feccは呼び出し先0xbb2616bf…、selector 0x8ff7337eの記録がある。15:51のノートでは観測純益がマイナスだった対象に含まれる。外挿400回とspeed_race=yesだけで収益性を認定しない。前回のpolygon-0x36025e75についても今回の再検証結果はデータなし。
6. Avalancheの0x26384954…→0x679ca43b…、selector 0x74eabc3fは2取引合計+0.4655ドル、正の取引1件。次の調査候補とし、同じ主体での再現を待つ。新規清算単位は作らない。

## A. 新しい・変わった単位

### ds_arb_paper_polygon — fix

- 15:53に修正pushed。根拠はnotes/earners/polygon-0xc545fecc.md、polygon-0x1e646119.md。前者の観測利益は未確認、後者はOpusの模倣保留対象。両者が今回の往復経路で利益を得た証拠も不足している。
- 前回試運転の機会0→今回2、positive 0→2、今回推定+15.284118ドル、errors 0。Quoter成功8・revert 0、小額eth_call成功4・revert 0。runnerでの継続成績はデータなし。
- POL固定0.45→0.0623914ドル、固定30万/45万ガス→QuoterV2 gasEstimateの2脚換算、ガス価格275gwei。実値の採用は改善。ただしQuoterのガス推定を2倍した値は、異なるDEXを通る往復取引全体のガスを確認した値ではない。
- 100 USDCの同方向の見積もり差と、0.5 USDCの呼び出し成功だけでは往復後の純益を確認できない。価格差のUSD換算、実際の戻りUSDC、手数料の二重控除の有無を照合する。資産別清算ボーナスは対象外。
- detect_block 99017140、winner_block・winner_tx_indexは未取得。競争結果unknown。正の機会が別々の日に5回以上という条件も未達。1Aの同一取引による正の純益も未確認。今回の+15.284118ドルは検証待ちとして成績から除外する。
- paperレーン・送信なしの記載あり。鍵取得・割り込みの記載なし。manifestが提示されておらず、制限設定の詳細は未確認。

### ds_scout_earners_avalanche — fix

- 既存調査単位。今回の変更ノート・manifestはデータなし。観測された主体と関数はHの6に記載。対応するnotes/earnersの確定済み根拠はデータなし。
- 前回→今回の予定150→40ブロック、成功80→40、失敗1→0、今回は未処理0。観測窓の処理状況は明確になった。評価主体1/8→1/6、正の主体0→1。AVAX価格5.75→5.80ドル。
- 今回は82取引、51主体、反復6主体、receipt成功12/14、差分なし5主体。新しい累計区間では価格評価2件、positive 1、推定+0.4655ドル。前回累計5件・−0.1857ドルとは集計起点が異なるため接続しない。60倍の外挿は成績から除外する。
- receiptのERC20増減、Dexscreener価格、実ガス、送信ネイティブ額を使用。内部送金・unwrap未捕捉。Quoter・清算ボーナスは対象外。
- 最新例外はKeyError: 'subjects_repeated'。旧状態と新しい集計項目の互換性に問題がある。現在のerrors累計はデータなし。機会が観測されておりdemoteの根拠は不足。
- researchレーン、送信・署名なし。鍵取得・割り込みの記載なし。

### ds_scout_liq_newchains — fix

- 15:39に既存調査単位を修正。notes/earners/mantle-0x4f9b0f0d.md、mantle-0x590b48c1.mdのLiquidationCall証拠取引2件を対照に採用。根拠はあるが、相手の利益は未確認。
- 前回の自然発生窓はmatched 0、shape_ok 0、shape_mismatch 0。今回は対照取引のreceipt成功2/2、matched 8、shape_ok 0、shape_mismatch 8。窓と対照を直接比較しない。今回の自然発生窓の詳細はデータなし。
- 試運転errors 0→1、positive 0→0。署名自己検証2/2に成功しても対照ログの形が全件不一致。opportunities 8は正常に復号できた収益機会として数えない。
- manifestでは実価格の信頼度0.9以上、receiptのERC20増減と実測ガスを使用する設計。今回の復号済み純益・資産別ボーナスの照合はデータなし。Quoterは調査目的のため対象外。
- researchレーンの既存単位。送信・鍵取得・割り込みの記載なし。

### ds_scout_polygon_earners — fix

- 15:36・15:51の変更記録を確認。notes/earners/polygon-0xb747a8d8.md、polygon-0x657eecaf.md、polygon-0xc545fecc.md、polygon-0x8b96b29e.mdが調査根拠。収益性が確認された相手はデータなし。
- 前回の評価12件・正の主体0→15:51試運転のpriced_txs 0・positive 0。評価主体と価格評価取引は別指標。15:36試運転は機会7・−0.034001ドル、15:51は機会20・表示0ドル。後者は価格評価0件なので純益はデータなし。
- 15:51は12/12ブロック取得、341取引、反復10組、no_visible_delta 15。優先2主体は両方addr=null、logs 0、priced 0。証拠取引との照合を開始できていない。
- receiptのERC20純増、実価格、実測ガスを使う方針。外挿廃止の方針は妥当だが、今回earners 0のため出力の分離は未確認。内部送金・ネイティブ資産の収支確認もデータなし。Quoter・清算ボーナスは対象外。
- researchレーン。送信・鍵取得・割り込みの記載なし。16:10付のmanifest更新とノート本文は次回確認する。

## B. 判定（15:05 → 16:05）

### DeepSeek

| 単位 | 判定 | 数字（前→今） |
|---|---|---|
| ds_arb_paper_polygon | fix | 試運転機会0→2、positive 0→2、今回+15.284118ドルは往復純益未確認。競争結果unknown |
| ds_scout_polygon_earners | fix | 前回評価12、今回priced_txs 0。正の主体0→0、優先2主体ともaddr=null |
| ds_scout_earners_avalanche | fix | 最新評価1/8→1/6主体、正の主体0→1。今回+0.4655ドル、集計時にKeyError |
| ds_scout_liq_newchains | fix | 試運転errors 0→1、対照receipt データなし→2/2、対照shape_mismatch データなし→8/8 |
| ds_scout_liq_emerging | wait | 機会・earners・errors データなし→データなし |
| ds_scout_liq_ethereum | wait | 機会・earners・errors データなし→データなし |
| ds_scout_liq_minor_l2 | wait | 機会・earners・errors データなし→データなし。価格不明時の0表示は利益判定から除外 |
| ds_scout_liq_morpho_eth | wait | 機会・earners・errors データなし→データなし。価格不明時のガスのみの表示は利益判定から除外 |
| ds_scout_liq_priority_chains | wait | 機会・earners・errors データなし→データなし |
| ds_scout_liq_venus_bsc | wait | 機会・earners・errors データなし→データなし |

DeepSeekは確認できた10単位のうちfix 4、wait 6。連続したエラー増加と機会0、または24時間以上の判断材料停滞を実証できる単位はなく、停止対象なし。

### 既存bot

| 単位 | 判定 | 数字（前→今） |
|---|---|---|
| u_scout_tx_earners | fix | 対象6→53チェーン。今回research容量拒否3チェーン、Roninのメソッド拒否1、BaseのNoneType例外1。取得成功総数はデータなし |
| u_earner_verify | wait | 旧方式plausible 6→m=2の実データ結果はデータなし。15:20修正の効果待ち |
| u_earner_follow | fix | 15:20基準rows_total 0→320、今回は新規60・追跡6・累計errors 22。範囲制限とアドレス指定要求あり |
| u_liq_missed | wait | 15:20時点の24h清算1・純益−0.02ドル・slow_catchable 0→今回データなし。対象4→29市場 |
| fast_morpho_base | fix | eval_errors 61→98、500ms以内60.0→59.7%、won/tie/lost 0/0/0→0/0/0。今回shots 20、open 5、liqs_seen 0、獲得推定0ドル |
| fast_aave_small | fix | Optimism errors 625→639、Arbitrum・Optimism missed各1→1。提示3チェーンのshots各0。Base head_gaps 13131/15773、Arbitrumでpaper容量拒否 |
| arb_paper_soneium | fix | verified_polls データなし→0、model_only データなし→29/29。表示87機会・合計0.237439ドルは全件除外 |
| auction_paper_comet | wait | 前回データなし→Ethereumの提示6市場が各192 polls・shots 0。Arbitrumの提示2市場もshots 0。全市場の集計はデータなし |
| keeper_paper_beefy | fix | 前回データなし→Base shots 2・taken 2・suspect 11・sim_ok 99・sim_ratio_last 0.000232。Optimism shots 1・taken 1。Base最大127.7915ドルは未確認 |
| keeper_paper_convex | fix | 前回データなし→31 cycles、461 pools、claimable成功460、shots 0、errors 7。best_net 30.5367ドルと機会0の関係が未説明 |
| keeper_paper_pegkeeper | wait | 前回データなし→190 polls、shots 0、最高純益−0.02ドル |
| liq_paper_aave | wait | errors・確認済み機会 データなし→データなし。サービスactive、今回91MB |
| liq_paper_morpho | wait | 機会・errors データなし→データなし。サービスactive、今回31MB |
| liq_paper_morpho_hilif | wait | 機会・errors データなし→データなし |
| liq_paper_euler | wait | n_accounts・機会・errors データなし→データなし |
| redeem_paper_liquity2 | wait | 機会・確認済み純益 データなし→データなし |
| u_candidate_check | wait | 最新の検証件数・確認済み純益 データなし→データなし |

既存botは提示資料から識別できた17単位を分類した。前回判定の既存bot一覧と今回runner成績表の冒頭が欠落しているため、残りの単位名・稼働状態・成績はデータなし。keeper_paper_auraは停止記録があるため残存statsを現役の成績に含めない。停止済みのarb_paper_celo・arb_paper_ink・arb_paper_robinhood・atomic_arb_arb1・keeper_probe_equilibriaも同様。

### promote

該当なし。別々の日に5回以上の実値による正の純益、先を越された割合50%未満を確認できた単位はない。競争結果unknownは勝利に算入しない。1Aについても、確認済みの模倣相手、同一取引のeth_callによる正の純益、失敗時の損失がガスに限定される根拠が揃った候補はない。

### demote

該当なし。データ欠落、単発の例外、未検証の利益だけでは停止理由にしない。既存botの停止判断はオーナーに委ねる。

## C. DeepSeek への指示

直したばかりの単位はrunnerの新しい成績が反映されてから選ぶ。既存の修正を優先し、空きメモリ200MB未満では新規単位を追加しない。

1. **ds_scout_earners_avalanche**：旧状態にsubjects_repeatedなどの新設累計項目がなくても処理できるようにする。既存の累計を保持し、移行前後のruns・priced_txs・positive_txs・errorsを記録する。次の連続3回でKeyError 0、receipt成功率、評価主体数、同一主体の正の取引数を報告する。
2. **ds_arb_paper_polygon**：同じブロック・同じ元本で第1脚の実際の見積出力量を第2脚への入力にし、最終USDCと開始USDCの差から経路全体のガス原価を引く。両方向を別々に測定する。DEXの見積もりに含まれた手数料の再控除を避ける。0.5 USDCの確認結果と100 USDCの推定を分離し、同一往復取引の送信なしeth_callが確認できない場合は未検証にする。今回の2件を同じ条件で再評価し、+15.284118ドル→再評価額、成功件数、ガス、detect_block、競争結果を残す。模倣根拠はm=2の結果と照合する。
3. **ds_scout_liq_newchains**：Mantleの証拠取引2件を固定対照にし、8ログそれぞれのイベント種別、発行元、topics数、data長、期待するABIとの差を記録する。indexed引数とdataの引数の振り分けを確認し、該当イベントだけを復号する。対照のshape_ok 0/8・shape_mismatch 8/8の改善を示す。対照取引と自然発生窓の機会数を分離し、不一致ログは利益に数えない。
4. **ds_scout_polygon_earners**：0x80556d63・0xef5a2992の完全なアドレスと証拠取引ハッシュを既存の記録から取得する。送信者と呼び出し先を区別し、同じ取引をu_scout_tx_earnersと照合する。addr=nullの回は未解決として明示する。価格評価0件の場合は純益をデータなしとし、no_visible_delta、価格不明、receipt失敗、未処理の内訳を全対象分残す。優先主体のpriced_txs各0→次回値を報告する。
5. **全修正共通**：変更前後で同じ証拠取引または同じブロック窓を使用する。試運転、runner累計、外挿、確認済みの純益を別々に残す。根拠のない新規手法と新規清算単位を追加しない。

## 既存botの修正依頼（Opus）

1. **u_scout_tx_earners**：Baseの空応答を個別に処理し、Roninで利用できない取得方法を繰り返さない。容量拒否の3チェーンは次回へ繰り越す。53チェーン中の成功数・失敗数・実取得ブロック数・RPC回数を記録する。
2. **u_earner_follow**：BSCのログ範囲を25ブロック以内にし、アドレス指定を要求する提供元では対象契約を指定できる調査に限る。取得不能と取引0件を分ける。m=2の判定版をdatasetに反映し、errors 22からの増分とrows_total 320からの増分を測る。
3. **fast_morpho_base**：eval_errors増分37件の原因を分類し、shots 20件のうちopen 5件と残りの終了理由を照合する。結果不明を勝利に含めない。500ms以内の割合と中継負荷を同時に比較する。
4. **fast_aave_small**：Optimismの先端遅れ、Baseのtimeout、Arbitrumの容量拒否を別集計する。14チェーンへの拡大前後で、成功ブロック数、head_gaps、監視人数、errors、RPC消費を比較する。
5. **arb_paper_soneium**：同じ経路と数量で実際の見積もりを取得し、verified_polls 0→次回値を測る。検証不能な経路の理由を残し、model_onlyの合計を収益表示から除外する。
6. **keeper_paper_beefy**：Baseの最大127.7915ドルの算出に使った報酬額、トークン小数桁、換金価格、シミュレーションでの受取額、ガスを同一取引で照合する。suspect 11件と旧集計を分離し、検証済みshots・純益を再集計する。
7. **keeper_paper_convex**：best_net 30.5367ドルでもshots 0となった条件を記録する。報酬の受取主体、実際に請求できる額、ガス、請求可否の検証結果を分け、errors 7件の内訳を出す。

## D. オーナー向け

- **メモリ**：available 267→170MB。200MB基準を30MB、250MBの追加判断基準を80MB下回る。新規追加を保留し、既存の取得頻度・同時実行数・中継の使用量を見直す。改善後も不足が続く場合はサーバー増強または既存bot停止をオーナー判断に上げる。
- **有料RPC**：今回も契約提案を見送る。fastの確認済み獲得純益は1日1ドルの基準に届いた証拠がなく、slow_catchableの最新値はデータなし。公開RPCのために動かせない確認済み1A候補もない。
- **本番・資金・鍵**：申請候補なし。Polygonの+15.284118ドルは試運転の未確認値。入金、鍵の変更、本番承認、起動を求めない。
- **停止**：今回のds_*停止提案は0件。既存botについても、現時点で個別の停止を求めるだけの比較データは不足している。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
