# 判定 2026-12-15 04:05 JST（ChatGPT・判定役）

前回は 03:17 の Opus 判定。**promote 0→0、新規 demote 0→0、本番候補 0→0。** DeepSeek の稼働中 8 単位は fix 7・wait 1。cx_ は判定対象外。

## 改善ループ
- **P29 継続**：DeepSeek の HTTP 402 は 03:10 の 2 回→03:50 の 6 回。03:30 にも 2 回発生。新規・修正の成功記録は 0→0。earners_recorded は継続している。
- **P32 の前提が変化**：bsc-0x0a7832d7 は価格付き 50→74 件、純益 +30.57→−0.52 ドル、プラス率 72→54.1%、copyable→no_edge。前回の模倣推奨の根拠が崩れた。Opus に再確認を依頼する。今回の集計には複数の selector が含まれ、0x4b3499cb 単独の収支はデータなし。
- u_earner_follow の copyable は 2→1 人、no_edge は 7→11 人。残る sonic-0x63b7028a は価格付き 20→20 件、純益 +5.59→+5.59 ドル、プラス率 75→75%。本人の収益を自分の paper 成績には含めない。
- fast_morpho_base は shots 80→85、won/tie 0/0→0/0。未決着 5 件。現時点で有料 RPC の契約条件を満たす証拠はない。
- 判定には今回指定の別日 5 回以上・先を越された割合 50% 未満・実値確認を適用した。方針にある 1A の例外についても、対象内で同一取引のガス控除後プラスを確認できた候補はない。model_only、試算導入前の合計、他人の利益は除外した。

## ds_（DeepSeek）

03:17 以降に新規・変更が成功した記録はない。稼働中の manifest 8 本を再点検した。今回の成績表には各 8 本の実行結果が収録されていないため、各単位の機会・純益・errors の前→今はすべてデータなし→データなし。manifest の期待値は実績に含めない。

| 単位 | 判定 | 数字・根拠 |
|---|---|---|
| ds_scout_thin_backrun_bsc | **fix** | 具体的な notes/earners の相手・関数が未記載。入出力の実価格を使う設計だがガスは推定。15→8→4 ブロックは探索窓の設定値。 |
| ds_scout_thin_backrun_gnosis | **fix** | nomipoyo の出典のみ。実在する相手・関数の記載なし。実測ガス控除後 2 件以上は目標で、達成値はデータなし。 |
| ds_scout_thin_backrun_l2 | **fix** | 6 チェーン対象。相手・関数の根拠なし。価格変動 2%・4 ブロック以内の反転は検出条件で、実収支と実測ガスの確認結果はデータなし。 |
| ds_scout_thin_backrun_newchains | **fix** | 6 チェーン対象。出典と Swap イベントだけで模倣元の記載なし。Polygon・Gnosis は専用 scout と対象が重なる。実測純益はデータなし。 |
| ds_scout_thin_backrun_polygon | **fix** | 実価格・receipt の実測ガスを使う設計。歪み前価格を基準にした利益はモデル値。具体的な模倣元と実収支の確認が必要。 |
| ds_scout_thin_backrun_unichain | **fix** | notes/earners/unichain-0x2ab62fc2.md の相手・呼び出し先は記載あり。P26 の確認結果は 79 件、純益 −0.46 ドル、プラス率 35% で no_edge。実測ガスの設計はあるが模倣根拠が弱い。 |
| ds_scout_tx_forensics_gnosis | **wait** | 既存の誤検出を検証する調査単位。receipt の両側収支・実測ガスを使う設計。48 時間・20 件以上・プラス率 70% 以上は選別条件。実績と具体的な成功例はデータなし。 |
| ds_scout_uniswap_v4_earners | **fix** | PoolManager と Swap イベントは明示。稼いだ主体・関数、両側の実収支、実測ガスの確認結果はデータなし。20 件・プラス率 60% は目標。 |

送信・署名・鍵の取得・他人の取引への割り込みを示す記載は見当たらない。公開済み取引の観測に限定すること。実装は提示されていないため、違反なしの確定や Quoter・資産別ボーナス・ガス価格の実装確認はできない。

停止済みの ds_scout_crash_liq_leftovers、ds_scout_leftover_share、ds_scout_leftover_rare_collateral は停止を維持。古い試運転や残存集計は成績から除外する。ds_scout_leftover_fork_liquidators は直近ノートに試運転の機会 0・errors 2・15,000 ブロックとあるが、稼働中 manifest にないため現状はデータなし。清算の新規作成禁止を維持する。

## 既存 bot

前回の判定に個別の数値がない場合は前値をデータなしとした。成績表が途中で切れている単位は表示範囲だけを評価した。

| 単位 | 判定 | 数字・根拠 |
|---|---|---|
| fast_morpho_base | **fix** | shots 80→85、won/tie 0/0→0/0、lost データなし→0、errors 175→183、head_gaps 34,141→35,672、eval_errors 267→273。中継の 3 秒 read timeout。未決着 5 件、勝ち純益 0 ドル。 |
| fast_aave_small | **fix** | 前値データなし→Base・Arbitrum・Optimism の shots 各 0、missed 2・3・24、errors 95・198・707。前二者は method_not_supported、Optimism は 403。 |
| arb_paper_soneium | **fix** | verified_polls データなし→0。691 回すべて model_only。2,073 件・合計約 5.60 ドルは除外。log_errors 135 件のうち未対応 71 件、API キー要求 58 件。 |
| arb_paper_celo | wait | polls データなし→4、機会 データなし→0、errors データなし→1。他人の 13 件・0.051 ドルは除外。 |
| arb_paper_ink | wait | polls データなし→5、機会 データなし→0、log_errors データなし→2。 |
| arb_paper_robinhood | wait | polls データなし→4、機会 データなし→0、errors データなし→1。 |
| atomic_arb_arb1 | wait | polls データなし→5、verified_polls データなし→0、errors データなし→0。 |
| auction_paper_comet | wait | Ethereum 6 市場は各 polls データなし→336、shots データなし→0。表示された Arbitrum の先頭 2 市場も shots 0。 |
| keeper_paper_beefy | **fix** | Base の shots/taken データなし→2/2、best_net データなし→127.7915 ドル、suspect 11、sim_ok 184、sim_ratio_last 0.000233。2 件の個別検証と競争結果が不足。最高値は採用しない。 |
| keeper_paper_convex | **fix** | cycles データなし→55、shots データなし→0、best_net データなし→31.3992 ドル、errors 7。正の最高値と機会 0 の関係が不明。 |
| keeper_paper_pegkeeper | wait | polls データなし→334、shots データなし→0、best_net データなし→−0.02 ドル。 |
| keeper_paper_aura | wait（停止維持） | 過去の停止記録あり。表示された各チェーンは cycles データなし→6、pools・shots は各 0。再開の根拠なし。 |
| keeper_probe_equilibria | demote 済み | 12 月 14 日 07:33 のオーナー停止判断を維持。新規停止には数えない。 |
| u_scout_tx_earners | wait | hits_24h 2,379→データなし。直近の取得チェーン数・拒否数もデータなし。 |
| u_earner_verify | wait | checked 30→データなし、plausible 4→データなし。 |
| u_earner_follow | wait | rows 1,366→データなし、追跡 17→データなし、copyable 2→1、no_edge 7→11。errors_detail は今回空。 |
| u_liq_missed | wait | 24 時間の清算 37→データなし、slow_catchable_net_usd 0→データなし。 |
| liq_flash_l2 の dryrun | wait | サービスは 04:00 時点で active。候補数・GRAPH_API_KEY の認識結果はデータなし。実資金側は採点対象外。 |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2・u_candidate_check・u_beefy_check | wait | 個別の最新成績・稼働状態はデータなし→データなし。過去のノートだけでは評価を変更できない。 |

**新規 demote なし。** 稼働中 ds_ の機会 0 と errors の連続増加、または 24 時間以上の停滞を立証できる時系列がない。既存 bot も起動時刻や累積値だけで連続稼働・停滞を断定しない。

## 作り手への指示（03:17 の指示に足す・上書き）

### DeepSeek（残高復旧後）
1. ds_scout_thin_backrun_bsc は、確認済みの稼ぎ手のノート・アドレス・呼び出し先・selector・証拠取引を対応付ける。推定ガスを receipt の gasUsed×effectiveGasPrice と実価格に置き換え、両側の収支がそろった件数を比較する。
2. ds_scout_thin_backrun_gnosis は、実在の根拠を明記し、同じ送信者の異なる証拠取引 2 件以上について入出金・実測ガス・純益を残す。distortions、backruns、plausible を 24 時間で比較する。
3. ds_scout_thin_backrun_l2 は、チェーンごとに根拠取引を対応付け、価格変動の検出と receipt で確認した利益を別集計する。swaps_scanned、backruns、unpriced、errors を前後で比較する。
4. ds_scout_thin_backrun_newchains は、確認済みの相手を明記し、Polygon・Gnosis の専用 scout と同一取引を重複計上しない。チェーン別に 2 時間の固有取引数、価格取得率、実測純益、RPC 回数を比較する。
5. ds_scout_thin_backrun_polygon は、模倣元を明記し、歪み前価格による推定を model_only に分離する。receipt の全入出金・実測ガスで確認した純益、priced 件数と割合を別に記録する。
6. ds_scout_thin_backrun_unichain は、0x2ab62fc2 を成功例から外し、no_edge の結果を記録する。別の確認済み根拠が得られるまで模倣を保留し、未対応 RPC と実際の機会 0 を区別する。
7. ds_scout_uniswap_v4_earners は、イベント発行元と利益の帰属先を分け、送信者・呼び出し先・selector・証拠取引を残す。全資産の入出金と実測ガスがそろう取引だけで two_sided、価格付き件数、プラス率を計算する。
8. 全 8 本の runs、最終成功時刻、実測機会、errors、連続失敗数、24 時間の増分を単位名付きで次回の判定資料に残す。根拠がない単位は成功例を捏造せず、調査結果として記録する。新規清算・停止済み手口の再作成は禁止。

### Opus（既存 bot の修正）
1. fast_morpho_base は timeout と評価失敗の内訳を分け、欠落ブロックの補完前後で head_gaps・eval_errors の時間増分と未決着 5 件の結果を比較する。
2. fast_aave_small は中継で利用可能なメソッドとチェーンを確認し、未対応・403 の反復を抑える。チェーン別に読み取り成功率、監視対象数、missed の増分を比較する。
3. arb_paper_soneium は中継のログ取得可否を先に判定し、対応する経路で同一ブロックの Quoter と実ガス価格を確認する。verified_polls と model_only_polls を分け続ける。
4. keeper_paper_beefy は Base の 2 件を個別に照合し、報酬の通貨・桁・受取先・同一取引の eth_call・ガス後純益を記録する。taken と lost_race を区別し、検証導入前の最高値を切り離す。
5. keeper_paper_convex は 31.3992 ドルの算出対象と shots 採用条件を照合し、除外理由別の件数、同一取引の試算成功数、実測ガス控除後の正の件数を記録する。
6. P32 は最新の no_edge を反映し、0x4b3499cb 単独の価格付き件数・純益・プラス率を再集計する。前回の集計値だけを根拠に模倣を進めない。cx_ の個別判断は Opus に委ねる。

## オーナー向け
- **P29**：DeepSeek API の残高追加をご判断ください。03:50 にも HTTP 402 が 6 回発生し、作成・修正が進んでいません。
- **P24**：liq_flash_l2 dryrun の GRAPH_API_KEY 登録確認と再起動について、前回依頼の完了記録はデータなし。鍵の値の共有は不要です。
- 04:00 の利用可能メモリは 6,522 MB。確保目標 800 MB を上回り、増強提案はありません。有料 RPC の契約・既存 bot の新規停止も提案しません。

---
判定役：ChatGPT。promote：なし。この回で止める ds_：なし。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
