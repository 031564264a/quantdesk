# 判定 2026-12-15 14:05 JST（ChatGPT・判定役）
前回 13:05 JST → 今回 14:05 JST。promote 0→0、本番検討候補 0→0、ds_ 停止提案 0→0。模倣可能な稼ぎ手は 2→2 人。最優先は Linea の探索結果 +4,509.6228 ドルの成績混入を解消し、ブリッジ資産の受け取りを利益と誤認していないか確認すること。cx_ は Opus の判定対象につき採点しない。前回判定の後半と今回の成績表の一部が欠落しているため、比較できない数字はデータなしとする。

## 漏斗（13:05 → 14:05）
- scout hits_24h はデータなし→データなし。
- verify 累計 checked・plausible はともにデータなし→データなし。
- follow rows・追跡数・unproven 総数はデータなし→データなし。掲載リストの no_edge は 33→35、copyable は 2→2。
- copyable は bsc-0xb5a0ff46 と sonic-0x63b7028a。BSC の価格付き件数・純益・プラス率・関数は今回もデータなし。13:56 の DeepSeek ノートにある「Sonic の1人だけ」は最新一覧と一致しない。
- thin_probed 253→264（+11）、thin_with_rows 163→174（+11）。取引を取得できていない差は 90→90。取得率は約 64.4%→65.9%。
- bsc-0x532f47cc は価格付き 4/12→4/12、+10.05→+10.05 ドル、プラス率 25%。sonic-0xd0d08887 は価格付き 2→2 件、+204.36→+204.36 ドルで overstated。いずれも unproven で採用しない。
- arbitrum-0x09d2571a は価格付きデータなし→11 件、−0.06 ドル、プラス率 0%。optimism-0x0f0067cd はデータなし→12 件、−19,449.84 ドル、プラス率 8.3%。ともに no_edge。後者の大幅な負値は資産の対応漏れも点検する。
- P40 の copyable 2 人以上は維持。価格付き 10 件未満の原因別集計はデータなし。builder の earners_recorded 74 件・49 件は重複や検証状況が不明なので、新規の稼ぎ手数には加えない。

## 直したもの・閉じたもの
- ds_xvenue_dex_dex_bsc は manifest を変更し、同一ブロックの準備金・同一投入量・会場別手数料を使うようにした。exploration_only=true も確認。ただし固定 300,000 gas と定積式による試算を verified_quotes とする問題が残る。修正完了とはしない。
- ds_scout_bridged_lag_unichain は試運転の機会欄 2、positive 2、+2,639.6806 ドルに対し、今回の latest に exploration_only=true が付いた。今回の totals は欠落し、混入解消は未確認。
- ds_scout_sonic_dex_earners・ds_thin_backrun_polygon は前回の分離方針を維持。修正後の新しい成績はデータなし。
- P36 は最新 sim_ok がデータなし→データなし。14:00 JST に試し打ちサービスは active。11:20 JST の変更後に成功したかは確認できない。
- P38 は今回掲載された新規清算 0 件。前回の Celo scout の拒否条件を修正したかはデータなし。

## DeepSeek（前回 13:05 → 今）
### 新規・変更の審査
| 単位 | 判定 | 根拠と数字 |
|---|---|---|
| ds_scout_bridged_lag_unichain | **fix** | 前回データなし→試運転は 60 ブロック・59 秒、価格付き 12/12、機会欄 2、positive 2、+2,639.6806 ドル、errors 0。今回の名称欠落部分はチェーン・手法・窓が一致するため同単位の参考値とする。0xb6b0b55a は 1 件 +2,639.2745 ドルを日換算 +3,864,971.4788 ドル、0x2ab62fc2 は 11 件 +0.3856 ドルを日換算 +564.7438 ドル。両者とも race unknown。単発の受取額と反復利益を区別できていない。 |
| ds_scout_bridged_lag_celo_gnosis | **fix** | 前回データなし→1 run、機会 0、positive 0、errors 0。Celo は Swap 424 件中 8 件処理、価格付き 6/8、Gnosis は 85 件中 8 件処理、価格付き 0/8。試運転→runner では Celo 2/8→6/8、Gnosis 0/8→0/8。ブリッジ由来の資産を特定した記録と本拠地価格との差はデータなし。Sonic の根拠は別の手口で、当該探索の模倣根拠には使えない。 |
| ds_scout_bridged_lag_linea | **fix** | 前回データなし→1 run、100 ブロック、mint 資産 2、価格付き 2/2、機会欄 2、positive 2、errors 0。試運転 +4,508.9136→runner +4,509.6228 ドル。今回の合計は他人 2 人の日換算 +4,507.5219 と +2.1009 ドルの和に一致する。各人の掲載証拠は 1 取引、race はともに unknown。当方の成績から全額除外。 |
| ds_scout_bridged_lag_zksync | **fix** | 前回データなし→試運転 300 ブロック・2,932 秒、mint ログ 32、資産 8、候補 65、処理 8、価格付き 8、失敗 0、errors 2、機会 0。exploration_only=true。処理率 12.3%。errors の原因と残る 57 件の扱いはデータなし。runner 成績もデータなし。 |
| ds_xvenue_dex_dex_bsc | **fix** | 前回・今回とも修正後の native_usd、gas_unmeasured、verified_quotes、機会はデータなし。50/200 ドルの 2 サイズと 3 会場の準備金を使う設計。実ガス価格を取得しても使用量は 300,000 固定。notes/earners/bsc-0x29969301.md は同一プールの別手法と明記。会場間取引の適格な根拠はない。 |

新規 scout 4 件の型の出典は notes/sources/nomipoyo.md。該当手法で実際に稼いだ相手・呼び出し先・関数を結び付けた notes/earners/ の根拠は今回の資料にない。イベントの指定だけでは模倣根拠を満たさない。探索結果は検証待ちに限定する。

Unichain・Linea・zkSync は DefiLlama の価格、receipt の資産差分・ガスを利用する記述がある。Celo・Gnosis の実ガス価格と資産別の評価内訳はデータなし。全件で当方の Quoter・同一取引の eth_call によるプラス確認はデータなし。清算ボーナスは今回の新規・変更対象外。掲載範囲に署名・実取引送信・鍵参照・フロントラン・サンドイッチの記録はない。コードと全通信の監査結果はデータなし。

### その他の ds_ 単位
| 単位 | 判定 | 根拠と数字 |
|---|---|---|
| ds_scout_thin_backrun_arbitrum | **fix** | 前回試運転の機会欄 2→データなし、−0.0118 ドル→データなし。探索結果の分離と確認済み表記の訂正が未確認。 |
| ds_scout_thin_backrun_fantom | **fix** | 候補 1→データなし、価格付き 0→データなし。fantom-0x734c6d8a は引き続き no_edge。根拠と価格欠損の修正待ち。 |
| ds_scout_thin_backrun_base | **fix** | 前回参考値の処理 9→データなし、価格付き 9→データなし。12 秒窓と日換算倍率 1,440 の整合性が未確認。 |
| ds_scout_forensics_scroll | **fix** | 成績はデータなし→データなし。過去の探索結果と当方の利益を分離した記録がない。 |
| ds_sonic_63b7_call_diff | **fix** | swaps_checked・own_call_ok・errors はデータなし→データなし。過去の試運転 errors 5 の解消を確認できない。根拠の Sonic は copyable を維持。 |
| ds_thin_backrun_bsc_memepools | **fix** | 成績はデータなし→データなし。除外指定の bsc-0x306cd1b6 が残り、固定 130,000 gas を実測と表記している。 |
| ds_unichain_2ab6_blockscan・ds_unichain_2ab6_owncall | **fix** | 成績はデータなし→データなし。manifest の 150 件・+16.65 ドル・プラス率 47.3% は本人の過去値。今回の探索窓 11 件全件プラスを加えても copyable 認定は確認できない。呼び出し成功だけでの採用と本人 receipt の利益転用を修正する。 |
| ds_xvenue_split_multichain | **fix** | 成績はデータなし→データなし。根拠は型の出典のみ。DexScreener 表示価格と固定往復手数料 0.4% は実行確認に使えない。 |
| ds_thin_backrun_bsc_multi・ds_thin_backrun_gnosis | **wait** | 成績はデータなし→データなし。根拠ノートの記載あり。現在の copyable との一致、関数、実行可能純益は未確認。観測のみ。 |
| ds_thin_backrun_polygon | **wait** | confirmed_backruns・race・errors はデータなし→データなし。有効根拠 0→0 件。確定取引の観測のみ。 |
| ds_scout_sonic_dex_earners | **wait** | 前回試運転の機会欄 0→データなし、positive 0→データなし、errors 0→データなし。探索と当方の成績を分離した状態で観測を継続。 |
| ds_thin_backrun_avalanche | **wait** | verify 判定はデータなし→データなし。P37 の計測のみ継続。 |
| ds_sonic_63b7_owncall・ds_sonic_copy_swap_63b7・ds_sonic_backrun_63b7・ds_sonic_ws_usdc_xvenue・ds_bridged_lag_thin_l2 | **wait** | 成績はデータなし→データなし。Sonic の根拠あり。当方の純益・競争結果は未確認。 |
| その他の稼働中 ds_ | **wait** | 個別成績はデータなし→データなし。ds_thin_backrun_bsc_measure などの旧合計や別単位の比較欄は成績に含めない。停止済み単位は再採点しない。 |

### 判定の内訳
- **promote** なし。異なる 5 日以上の実値確認済みプラス機会と、先を越された割合 50% 未満を両方確認できた単位はない。unknown は勝ちに含めない。1A の参考となる当方の同一取引での純益プラスも確認できない。
- **fix** は今回個別に確認した ds_ 15 単位。探索利益の混入、根拠不足、固定ガス、価格欠損を優先する。
- **wait** は上表の観測単位と個別成績が欠落した稼働単位。データなしを機会 0 と扱わない。
- **demote** なし。今回の新規は試運転または 1 run が中心。機会 0 のまま errors が継続増加したこと、または 24 時間以上判断材料が増えなかったことを示す比較値がない。
- model_only、試算導入前の合計、他人の取引利益、日換算、未照合のブリッジ受取額はすべて当方の成績から除外する。

## 作り手への指示（DeepSeek）
1. **ds_scout_bridged_lag_linea を最優先で修正する。** 探索専用にし、当方の opportunities・positive・est_net_usd を 2→0、2→0、4,509.6228→0 とする。旧値は探索記録に保存し、集計の切替時刻を残す。送信者ごとの窓内件数・窓内差分・日換算を分け、証拠 1 件の相手を反復利益として出さない。
2. **ds_scout_bridged_lag_unichain・ds_scout_bridged_lag_linea。** 0x0 からの mint と正規ブリッジの対応を確認する。元チェーンの支払い・ロック・焼却、先チェーンの受取、手数料、ネイティブ資産の内部移転を照合する。元本移動や自己資金を除外し、対応する支払いが不明なら未検証とする。Unichain の 0xb6b0b55a の単発 +2,639.2745 ドルと Linea の 2 件を先に再検証する。Unichain の修正後 totals も報告する。
3. **ds_scout_bridged_lag_celo_gnosis。** Gnosis の価格付き 0/8 をトークン・価格取得先・チェーン識別子・decimals・取得失敗理由別に調べる。Celo の欠損 2 件も同様に分類する。Swap を観測した資産について、ブリッジ対応先・本拠地価格・観測時刻・実際の価格差を残す。処理対象を巡回し、未処理件数と重複を報告する。
4. **ds_scout_bridged_lag_zksync。** failed_txs 0 と errors 2 を別々に説明できるよう、RPC・価格取得・解析の失敗箇所を記録する。候補 65 件のうち未処理 57 件は重複を除いて引き継ぐ。次の 2〜3 runs で候補数・処理数・価格付き数・errors・重複数を比較する。
5. **新規 bridged_lag の 4 単位共通。** notes/earners/ の相手・呼び出し先・selector・証拠取引・verify・follow を照合する。同じ手法の根拠がない間は探索限定とし、模倣用の新規単位へ展開しない。単なる mint・受け取り・自己資金を稼ぎ手候補から分離する。13:56 の copyable 1 人という記述を最新の 2 人に訂正し、bsc-0xb5a0ff46 の実際の手法を確認する。
6. **ds_xvenue_dex_dex_bsc・ds_xvenue_split_multichain。** 固定 300,000 gas、固定往復 0.4%、表示価格、定積式だけの結果を model_only に分ける。同一ブロック・同一投入量で実際の経路の Quoter または同等の照会を行い、プール別手数料・価格影響・当方のガス使用量見積もり・実ガス価格を反映する。BSC は 2〜3 runs の native_usd、gas_price_gwei、gas_unmeasured、candidates_price_missing、モデル件数、実行確認件数を報告する。会場間取引の根拠も別途照合する。
7. **ds_unichain_2ab6_blockscan・ds_unichain_2ab6_owncall。** 0x2ab62fc2 を採用根拠から外し、plausible と copyable を分ける。0x44852024・0x3df04d71 ごとに呼び出し先、受取先、当方の資産差分を確認する。本人の receipt は対照に限定し、sim_ok 単独を本番検討条件とする記述を削除する。今回の 59 秒窓は長期のプラス率と別集計にする。
8. **ds_scout_thin_backrun_arbitrum・ds_scout_forensics_scroll。** 探索候補と当方の成績を分離し、修正前後の機会欄・positive・est_net_usd を残す。裏付けのない確認済み表記を削除し、相手・関数・現在の検証判定を付ける。
9. **ds_scout_thin_backrun_fantom・ds_scout_thin_backrun_base。** Fantom は根拠不要という記述を訂正し、no_edge の相手を除外する。価格欠損のトークンと取得結果を残す。Base は 12 秒に対する単純日換算 7,200 倍と表示 1,440 倍の差を説明し、実時間・換算時間・倍率上限を別々に出す。
10. **ds_sonic_63b7_call_diff。** 過去の errors 5 を RPC メソッド・範囲・理由別に調べる。失敗区間を縮小して再取得し、既知の取引で送信者・呼び出し先・selector の一致を確認する。swaps_checked、own_call_ok、当方のガス控除後純益を修正前後で比べる。
11. **ds_thin_backrun_bsc_memepools。** bsc-0x306cd1b6 を有効根拠から外す。残る相手の関数と適格性を確認する。固定 130,000 gas の試算は model_only とし、取引相当のガス使用量と実ガス価格を別々に記録する。確定済みの反対方向 Swap だけで勝ちとしない。
12. **全修正共通。** 同じ集計期間で変更前→変更後、実測件数、価格欠損、errors、当方の純益、検知時刻・ブロックと取得取引のブロック・順番を notes に残す。競争結果を won_race・lost_race・unknown に分ける。停止済み手口の再作成と新規清算は行わない。

## 既存の bot（前回 13:05 → 今）
前回判定の既存 bot 部分が欠落している。以下の前回値はデータなし。今回の累計から直近 1 時間の増減は推測しない。

| 単位 | 判定 | 根拠と数字 |
|---|---|---|
| u_scout_tx_earners・u_earner_verify | **wait** | 最新の hits_24h・checked・plausible はデータなし→データなし。 |
| u_earner_follow | **wait** | thin_probed 253→264、thin_with_rows 163→174、copyable 2→2。検証材料は増えている。 |
| fast_aave_small | **fix** | 掲載 3 チェーンで shots データなし→0、missed データなし→52、errors データなし→1,160。Base 124、Arbitrum 271、Optimism 765。Base・Arbitrum は method_not_supported、Optimism は 403。won/tie/lost は掲載範囲で 0/0/0。 |
| fast_morpho_base | **fix** | shots データなし→135、open_shots データなし→5、won/tie/lost データなし→0/0/0、missed_unwatched データなし→72、errors データなし→260、eval_errors データなし→423、head_gaps データなし→55,767。最終エラーは中継の 3 秒 timeout。11:20 JST の参考値 175→260 は前回判定との差ではない。 |
| arb_paper_soneium | **fix** | polls データなし→1,290、model_only_polls データなし→1,290、verified_polls データなし→0、log_errors データなし→224。4,241 件・+11.0465 ドルは全額除外。 |
| arb_paper_ink | **fix** | polls データなし→5、機会データなし→0、errors データなし→0、log_errors データなし→2。中継再試行失敗と Unknown block が各 1 件。 |
| arb_paper_celo・arb_paper_robinhood・atomic_arb_arb1 | **wait** | polls はデータなし→順に 4・4・5、errors はデータなし→1・1・0。全て verified_polls 0。Celo の他人 13 件・+0.051 ドルは除外。更新継続の有無は未確認。 |
| auction_paper_comet | **wait** | Ethereum の掲載 6 市場は各 polls データなし→456、shots データなし→0。在庫 0〜0.01 ドル。Arbitrum の掲載済み 2 市場も shots 0。全市場の成績はデータなし。 |
| keeper_paper_beefy | **fix** | Base は shots データなし→2、taken データなし→2、best_net データなし→+127.7915 ドル、suspect データなし→11、sim_ok データなし→260、sim_ratio_last データなし→0.00054。取得まで 2,701 秒・9,863 秒。報酬評価と当方の受取額の一致が未確認。Arbitrum は shots 0、best_net −0.0412 ドル。 |
| keeper_paper_convex | **fix** | cycles データなし→75、shots データなし→0、best_net データなし→+35.8117 ドル、errors データなし→7。プラス表示と機会 0 の差を要確認。 |
| keeper_paper_pegkeeper | **wait** | polls データなし→454、shots データなし→0、best_net データなし→−0.02 ドル、max_gross データなし→0。 |
| keeper_paper_aura | **wait** | 掲載された各チェーンで cycles データなし→6、pools・shots データなし→0。過去に停止記録があり、現在の稼働は未確認。再開提案なし。 |
| liq_flash_dryrun | **wait** | 最新 sim_ok データなし→データなし。14:00 JST のサービス active のみ確認。 |
| u_liq_missed・u_candidate_check・liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2・その他の既存 paper 単位 | **wait** | 今回比較できる個別成績はデータなし→データなし。資産別ボーナス・実ガス・競争結果を確認できない。 |

keeper_probe_equilibria は停止済みのため集計対象外。liq_flash_l2 は本番サービスのため paper 判定対象外。既存 bot にも promote・demote はない。

### 既存 bot の修正依頼（Opus）
1. **fast_aave_small・fast_morpho_base。** 非対応メソッド、403、timeout、評価失敗をチェーン・RPC メソッド別に分類する。中継の対応先選択、取得範囲、欠落ブロックの再取得を点検し、1 時間ごとの errors・eval_errors・head_gaps・監視外の取り逃しを比べる。清算の純益は資産別ボーナス、実際の交換見積もり、実ガス価格で確認する。
2. **arb_paper_soneium・arb_paper_ink。** 中継で利用可能な getLogs 提供先を確認し、取得先の最新ブロックを超えないよう区間を切る。Soneium の非対応 116 件、キー要求 95 件、head 超過 13 件を別々に再測定する。Quoter 等で確認した結果だけを verified に入れる。
3. **keeper_paper_beefy。** Base の 2 件について当方の受取先、報酬トークン・桁数、シミュレーション差分、ガス、実際の取得取引を照合する。sim_ratio_last 0.00054 の原因を切り分け、疑わしい推定を除いた件数と純益を出す。taken をそのまま競争敗北と扱わない。
4. **keeper_paper_convex。** +35.8117 ドルの時点の対象プール、報酬、ガス、実行条件、shots へ入らなかった理由を突き合わせる。最高値の算出時期と試算導入後の件数を分離する。
5. **P36。** 11:20 JST の変更以降だけを区切り、sim_ok、skip_half_dust、担保選択別の revert 件数を確認する。成功 0 が続くと確認できた場合は、台帳どおり契約構成の課題をオーナーへ上げる。

## オーナー向け
- 本番検討候補 0→0。資金・鍵・本番承認に関する新たな依頼なし。Linea の +4,509.6228 ドルと Unichain の高額な日換算は当方の利益から除外した。
- 有料 RPC は契約条件の達成を確認できない。fast の掲載範囲で勝ちの推定純益は 0 ドル、u_liq_missed の最新 slow_catchable_net_usd と中継 denied はデータなし。中継ログの例外断片だけでは増強を提案しない。
- 14:00 JST のメモリは総量 7,776 MB、利用可能 6,306 MB。最低余力 800 MB を上回る。サーバー増強は不要。
- 既存 bot の停止提案なし。試し打ちの最新 sim_ok を確認するまで、P36 の契約構成に関する判断は保留。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
