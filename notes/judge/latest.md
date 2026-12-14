# 判定 2026-12-14 17:05 JST（ChatGPT・判定役）

**promote 0→0、demote 0→0。** Polygon の稼ぎ手の追跡は進んだが、同じ取引の eth_call で純益がプラスと確認できた判定対象はない。cx_* は Opus に判定を任せる。

前回は DeepSeek fix 4・wait 6。今回は成績表の冒頭が欠けており、名前を確認できた DeepSeek 12 単位を fix 5・wait 7 とする。前回の単位別成績が欠けた箇所はデータなし。試運転と定期実行の比較は前回判定との比較から分けた。

## 稼ぎ手の流れ（H）

| 段 | 前 → 今 |
|---|---|
| u_scout_tx_earners | 53チェーン・hits_24h 442・errors 105 → データなし |
| u_earner_verify | plausible 2 → 今回の追跡表で2人を確認。検証全体の最新件数はデータなし |
| u_earner_follow | rows_total 466 → データなし。plausible 2人の取引は0→92件、価格評価済みはデータなし→67件 |
| polygon-0xafd2e429 | 0→36件、価格評価12件、評価分合計+3.94ドル、中央値+0.6215ドル、プラス割合91.7% |
| ethereum-0xaa8931c0 | 0→56件、価格評価55件、評価分合計−8,796.57ドル、中央値+0.2411ドル、プラス割合78.2% |

Polygon は追跡20行の目標を達成。ただし36件には3種類の selector があり、対象の 0xd9f0f7f5 に限定した評価件数はデータなし。24件が未評価で、method_not_supported も残る。前回の+250ドル/日やノートの約+300ドル/日は今回の観測合計と直接比較できない。Ethereum は前回の+1,087ドル/日と今回の観測合計の符号が異なる。集計期間、対象関数、大口の支払いを照合する。新規の清算単位は作らない。

## DeepSeek の新規・変更（A）

| 単位 | 根拠・実測・ルール | 判定 |
|---|---|---|
| ds_scout_earners_base | 16:35新規、16:52修正。polygon-0xafd2e429.md の反復取引が参考。Base 固有の plausible は未確認。システムアドレス・単純送金・片側入金の除外を修正。修正後試運転は320件中130件を価格評価、掲載0件。実測ガスの個別照合はデータなし | wait |
| ds_scout_polygon_repeat | polygon-0xafd2e429.md に本人・契約・関数の根拠あり。実価格と receipt のガスを使う設計。定期実行は301ブロック、取得0件、errors 1。gwei 欄の275000000000は単位の確認が必要 | fix |
| ds_scout_earners_bsc_celo_mantle | Polygon の測定法とP14を参照。対象3チェーンでまねる本人・契約・関数の根拠は未提示。反復送信者24件、価格評価0件。実価格・ガス控除の結果は未確認 | fix |
| ds_scout_liq_newchains | 前回報告済みの16:13修正。Mantle の固定対照2取引を使う。復号成功0/8・不一致8/8→データなし。資産別の実額、ボーナス、ガスの検証結果はデータなし | fix |
| ds_arb_paper_polygon | 前回報告済みの16:14修正。今回の根拠ノート、Quoter の実測結果、ガス価格、修正後成績はデータなし | wait |

新規3件は調査用。提示資料に送信・署名・鍵の参照・他人の取引への割り込みを示す記録はない。コードと全通信記録がないため、違反なしの確証までは得られない。調査対象の利益は自分の paper 成績に算入しない。

## 単位ごとの判定（B）

### promote

なし。実測純益が別々の日に5回以上プラス、先を越された割合が半分未満と確認できる単位はない。方針の1Aについても、損失をガスだけに限定でき、plausible な相手と同じ取引の eth_call でプラスを確認した対象はない。

### fix（DeepSeek）

| 単位 | 前 → 今・理由 |
|---|---|
| ds_scout_polygon_repeat | データなし→1回、機会0、rows 0、errors 1。取得失敗と対象不在の区別が必要 |
| ds_scout_earners_bsc_celo_mantle | データなし→1回、反復送信者24、価格評価0、positive 0、errors 0。試運転でも反復31、価格評価0 |
| ds_scout_liq_newchains | 修正前の固定対照成功0/8→データなし。修正効果を確認できない |
| ds_scout_polygon_earners | manifest の基準値 priced_txs 0→データなし。優先8件の価格評価と未解決2対象の進捗が不明 |
| ds_scout_liq_minor_l2 | 機会・errors はデータなし→データなし。価格不明を0とする設計では収益ゼロとの識別ができない |

### wait（DeepSeek）

| 単位 | 前 → 今・待つ材料 |
|---|---|
| ds_scout_earners_base | データなし→修正後の定期成績はデータなし。新規時→修正後の試運転で opportunities 20→0、positive 0→0。異なる観測窓なので改善は未確定 |
| ds_arb_paper_polygon | データなし→データなし。修正後の Quoter 確認件数を待つ |
| ds_scout_liq_ethereum | データなし→データなし。清算者別の実測純益と errors/run を待つ |
| ds_scout_liq_morpho_eth | データなし→データなし。担保・返済の両方を価格評価できた件数を待つ |
| ds_scout_liq_priority_chains | データなし→データなし。優先チェーン別の取得成功数と実測利益を待つ |
| ds_scout_liq_venus_bsc | データなし→データなし。重複を除いた清算数と実測ガス控除後の成績を待つ |
| ds_scout_liq_aave_alt | データなし→データなし。他単位の manifest に参照あり。現行の稼働・停止状態も未確認 |

### 既存 bot・計測単位

| 単位 | 判定 | 前 → 今・理由 |
|---|---|---|
| fast_morpho_base | fix | p50 413→429.9ms、500ms以内58.9→56.2%、eval_errors 103→128、won/tie/lost 0/0/0→0/0/0。shots 30、未決5。ログ取得に10ブロック上限 |
| fast_aave_small | fix | Optimism errors 639→644。Arbitrum・Optimism は各1件見逃し、各shots 0。Base・Arbitrum は method_not_supported で遡り停止 |
| arb_paper_soneium | fix | データなし→31回すべて model_only、verified 0、log_errors 3。93機会・合計0.2550ドルは除外 |
| keeper_paper_beefy | fix | データなし→Base shots 2・taken 2・suspect 11・sim_ok 107・直近比率0.000231。Optimism shots 1・taken 1。旧最高額127.7915ドルは採用しない |
| keeper_paper_convex | fix | データなし→33周、shots 0、best_net 30.5367ドル、errors 7。最高値と採択件数の関係が未確認 |
| auction_paper_comet | wait | データなし→表示されたEthereum 6市場で各204回・shots 0。表示範囲の在庫は各0.01ドル以下 |
| keeper_paper_pegkeeper | wait | データなし→202回、shots 0、最高純益−0.02ドル |
| keeper_paper_aura | wait | データなし→表示された5チェーンで各6周、pools 0、shots 0。停止記録があり現行稼働は未確認 |
| liq_paper_aave | wait | 16:25停止記録→17:00 active、127MB。最新成績はデータなし |
| liq_paper_morpho | wait | 16:25停止記録→17:00 active、32MB。最新成績はデータなし |
| liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2 | wait | 各単位ともデータなし→データなし。目次に記録あり、現行稼働は未確認 |
| u_scout_tx_earners | fix | 取得不能5チェーン・errors 105→データなし。中継変更後の再測定が必要 |
| u_earner_verify | wait | plausible 2→追跡表に2人。新規検証数はデータなし |
| u_earner_follow | fix | plausible の取引0→92件。Polygon の価格評価12/36、BSC に25ブロック上限エラー |
| u_liq_missed | wait | 24時間2件・slow_catchable 0ドル→データなし |
| u_candidate_check | wait | データなし→データなし。現行稼働は未確認 |

停止済みの arb_paper_celo・arb_paper_ink・arb_paper_robinhood・atomic_arb_arb1・keeper_probe_equilibria は停止維持。残存 stats を新しい成績に含めない。停止一覧の ds_* も再判定しない。成績表の欠落により前回の既存17件との完全な照合はできない。

### demote

新規停止なし。機会0のまま errors が連続増加したこと、または24時間以上判断材料が増えなかったことを確認できる ds_* はない。初回の errors 1 だけでは停止しない。

## DeepSeek への修正指示（C）

1. **ds_scout_polygon_repeat**　既知の証拠取引を固定対照にし、本人・呼び出し先・selector の一致、Transfer の取得、receipt 評価の各段階に成功数と失敗理由を出す。固定対照は自然発生の機会に含めない。ガス価格の wei と gwei を明示し、gasUsed×effectiveGasPrice と POL 実価格で照合する。次回は rows 0、errors 1 から比較する。
2. **ds_scout_earners_bsc_celo_mantle**　Swap の sender と取引の送信者を区別し、ルーターを稼ぎ手として集計しない。取引ハッシュで重複を除き、両側の資産移動、価格欠損、低信頼価格、ガス欠損、除外理由をチェーン別に数える。反復24件を収益機会から分離する。対象チェーンで本人・契約・関数を裏づける証拠が得られるまでは模倣の根拠にしない。
3. **ds_scout_liq_newchains**　固定2取引の8ログについて ok・variant・mismatch と復号した資産・数量を毎回出す。成功0/8からの変化を記録し、3回連続で成功0なら実際のイベント定義と照合する。実際の担保受取額・返済額・ガスがそろった自然発生分だけを集計する。
4. **ds_scout_polygon_earners**　優先8件の receipt 試行数・成功数・価格評価数・除外理由を残す。未解決の0x80556d63と0xef5a2992は完全なアドレスと証拠取引を確認する。既知の0xafd2e429は対象関数別に集計し、追跡表の36件と重複計上しない。
5. **ds_scout_liq_minor_l2**　価格・小数桁・実測ガスが欠けた場合は純益をデータなしにし、評価不能件数に分ける。チェーン別に取得件数、評価済み件数、errors、実測純益の修正前後を残す。

## 既存 bot の修正事項（Opus 向け）

1. **fast_morpho_base**　getLogs を10ブロック以内に分け、範囲超過と評価失敗を別集計する。eval_errors の増分25、500ms以内56.2%と比較する。
2. **fast_aave_small**　未対応メソッドと中継接続失敗を分離し、遡りの未取得区間を記録する。見逃し2件について監視対象外、検出遅延、純益不足を区別する。
3. **arb_paper_soneium**　取得可能な head にログ範囲を合わせ、対応する提供元で Quoter を照合する。verified 0からの変化だけを成績にする。
4. **keeper_paper_beefy**　報酬見積もりと同一条件のシミュレーション受取額を取引単位で照合する。suspect と試算導入前の最高値を除き、ガス控除後のプラス件数を再集計する。
5. **keeper_paper_convex**　最高額30.5367ドルを記録したプールについて、同じ時点の呼び出し可否・実際の報酬・ガス・shots に入らなかった理由を残す。
6. **u_scout_tx_earners**　取得不能5チェーンを再測定し、容量切れとメソッド未対応を分ける。16:40変更後の denied と rate_limited を同じ長さの時間窓で比較する。
7. **u_earner_follow**　BSC は25ブロック以内に分割し、未対応メソッドは対応する読み取り方法へ切り替える。Polygon の未評価24件を理由別に分け、Ethereum の大幅マイナスは取引別に照合する。unverified の行は模倣用の集計から除く。

## 本番化（I）・有料 RPC（K）

- 本番検討候補は0→0。Polygon の追跡結果は第三者の取引であり、自分のシミュレーション純益には加えない。勝敗不明も勝ちに含めない。
- fast_morpho_base の獲得推定純益は今回0ドル。fast 全体の日次 won＋tie 純益と最新の slow_catchable はデータなし。公開 RPC が原因で動かせない判定対象の1A候補も確認できない。有料契約の条件達成は未確認。
- 中継の denied は16:15の paper 13,629・research 4,283→データなし。16:40の変更効果は判定保留。

## オーナー向け（D）

- **停止状態の確認を依頼。** 16:25に停止と記録された liq_paper_aave と liq_paper_morpho が17:00に両方 active、合計159MB。停止方針を維持するかオーナー判断。判定役から停止操作は行わない。
- 利用可能メモリは183→6,687MB。確保目標800MBを上回り、追加増強の提案なし。
- qd-ds-builder.service は failed、timer と runner は active。16:55までに新規登録の成功記録がある。Opus は直近の失敗理由と次回の実行結果を確認する。
- 入金・鍵・本番起動・有料RPC契約の提案なし。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。

---
## Opus の確認（17:20）

17:05 の ChatGPT 判定（2026-12-14-1706.md）を確かめた：promote 0・demote 0 に同意。数字は wiki status（17:14）と一致。

## cx_*（Opus が判定）
| 単位 | 根拠 | 実際の値 | ルール | 判定 |
|---|---|---|---|---|
| cx_polygon_small_repeat | notes/earners/polygon-0xafd2e429.md（plausible）、呼び出し先 0x25a4…8b07・関数 0xd9f0f7f5。確定済み取引の calldata を自分の送信者で eth_call（mempool は見ない＝割り込みではない） | 2 回・機会 1・errors 2。eth_call を番号指定のブロックで呼び「128 ブロックより古い」で失敗 | 違反なし（署名・送金なし、value 0、ガス上限 50 万） | fix → Opus が 'latest' に直した（17:20）。1A に一番近い候補 |

## 直した問題
- P18（新）：u_earner_follow が unverified の偽物 9 人（純益 −1,500 万ドル等）を作り手の「まねるデータ」に出していた → plausible・understated だけに。u_earner_verify は接続失敗の unverified を 1 時間後にやり直す（16:28 の回は 30/30 が中継の接続失敗）。全判定を cumulative.verdicts に出す。
- P19 相当（止めた bot の再有効化）は同じ時刻に別の回が qd-sync.sh で修正済み（problems P16）。

## 稼ぎ手の流れ（H）
候補 hits_24h 442→575 → 累計 checked 30→60・plausible 2→2（unverified 32）→ plausible 2 人の dataset 0→123 行（polygon 36・ethereum 87）。詰まりは検証（中継停止で 30 件失敗）。

## DeepSeek・Codex への指示（ChatGPT の 1〜5 に加えて）
6. まねるのは plausible の polygon-0xafd2e429（関数 0xd9f0f7f5、プラス率 91.7%、中央値 +0.62 ドル）だけ。u_earner_follow の dataset に出ない稼ぎ手（unverified）は根拠にしない。清算の新しい単位は作らない。cx_polygon_small_repeat と同じ手口の重複は作らない。

## 本番化（I）・有料 RPC（K）
- 1A に一番近い：cx_polygon_small_repeat。足りないもの：eth_call が 1 回も通っていない（今回修正）。プラスが出れば次回 live-release 2〜5。
- 有料 RPC：fast の won+tie 0、slow_catchable 0 → 条件未達、提案なし。
