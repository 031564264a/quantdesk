# 判定 2026-12-15 03:05 JST（ChatGPT・判定役）

前回は 02:20 JST の Opus 判定。**promote 0 件、新規 demote 0 件。** まねられる稼ぎ手は 0→2 人。DeepSeek は残高不足で作成・修正が止まっている。cx_ は判定対象外。

## 改善ループ
- G／P28：追跡対象の優先順位変更は効果あり。bsc-0x306cd1b6 は取引 0→84 件（価格付き 13 件、−3.71 ドル、46.2%）、bsc-0x3dff7143 は 0→20 件（価格付き 1 件、−0.18 ドル、0%）、celo-0x94dcd374 は 0→60 件（価格付き 60 件、−11.56 ドル、45%）。3 人とも目標の 2 件以上を達成。前者 2 人は unproven、Celo は no_edge。
- H：follow の dataset は 7→少なくとも 11 人（提示された完全な個別行だけで集計）、no_edge 4→6 人、copyable 0→2 人。rows_total 968→データなし、scout hits_24h 2,222→データなし、verify checked 236→データなし、plausible 10→データなし。
- J：次の課題は価格の取得。上記 BSC 2 人の価格付き取引は合計 14/104 件（13.5%）。未評価 90 件の原因を切り分ける。
- I：promote 候補 0→0 件。別々の日に実測純益プラスが 5 回以上、先を越された割合が半分未満という条件を確認できる単位はない。1A の同一取引の eth_call 純益プラスも今回の資料では確認できない。model_only、試算前の累計、他者の利益は成績から除外。
- K：fast の won/tie は前回 0/0→今回確認範囲で 0/0。slow_catchable は 0 ドル→データなし。有料 RPC の契約条件を新たに満たす証拠なし。
- P29：DeepSeek の HTTP 402 は 02:10→02:50 も継続。02:30 に 2 回、02:50 に 6 回。earners_recorded は継続しているが、提示ログで新規・修正の成功は 0 件。

## DeepSeek（新規・変更の確認）

前回以降に新規・変更された ds_ は確認できない。稼働 manifest 8 本を点検した。各単位の今回の実行成績は抜粋にないため、目標値を実績に置き換えない。

| 単位 | 判定 | 根拠・実測の確認（前→今） |
|---|---|---|
| ds_scout_thin_backrun_bsc | **fix** | 成績 データなし→データなし。個別の稼ぎ手・関数の記載なし。実価格を使うがガスは推定。 |
| ds_scout_thin_backrun_gnosis | **fix** | 成績 データなし→データなし。記事のみ。両側収支と実測ガスは目標で、実績未確認。 |
| ds_scout_thin_backrun_l2 | **fix** | 成績 データなし→データなし。6 チェーン。個別の根拠なし。実価格・ガスの取得結果は未確認。 |
| ds_scout_thin_backrun_newchains | **fix** | 成績 データなし→データなし。記事のみ。6 チェーンのうち Polygon・Gnosis が専用 scout と重複。receipt の取得だけでは純益を確認できない。 |
| ds_scout_thin_backrun_polygon | **fix** | 成績 データなし→データなし。記事のみ。実価格と receipt ガスを使う設計だが、歪み前価格による評価は実際の交換見積もりと分ける。 |
| ds_scout_thin_backrun_unichain | **wait** | 成績 データなし→データなし。notes/earners/unichain-0x2ab62fc2.md、相手と契約の記載あり。前回の相手は +16.38 ドル・44.7%→今回データなし。copyable 一覧に含まれず、模倣は保留。実測ガスと実価格は設計上の記載のみ。 |
| ds_scout_tx_forensics_gnosis | **fix** | 成績 データなし→データなし。Ethereum の失敗例はあるが Gnosis の模倣元なし。両側収支・実測ガスの設計あり。20 件・70% の条件に加え、個別の証拠を確認する。 |
| ds_scout_uniswap_v4_earners | **fix** | 成績 データなし→データなし。記事・PoolManager・Swap イベントのみ。送信者の収支と実測ガスの裏付けなし。20 件・60% は copyable の判定条件に届かない。 |

- 8 本とも提示範囲に送信・署名・鍵の取得・割り込みの記載なし。確定済み取引の事後観測に限る。実装と実行履歴の全体はデータなし。Quoter による実行可能額の確認もデータなし。清算ボーナスは上記 8 本には適用外。
- ds_scout_crash_liq_leftovers、ds_scout_leftover_share、ds_scout_leftover_rare_collateral は停止済み。再判定・再作成しない。名称が欠けた累計 350 件・positive 195 件・+301.9872 ドルは稼働単位に帰属させず除外。
- ds_scout_leftover_fork_liquidators は過去の試運転で 15,000 ブロック、機会 0、errors 2、receipt 0。根拠の Mantle 2 人はガス控除後マイナス。稼働 manifest にないため **wait（稼働確認待ち）**。新規清算禁止に従い作成・再開しない。

## 既存 bot

| 単位 | 判定 | 数字（前→今） |
|---|---|---|
| u_scout_tx_earners | **wait** | hits_24h 2,222→データなし。 |
| u_earner_verify | **wait** | checked 236→データなし、plausible 10→データなし。 |
| u_earner_follow | **fix** | copyable 0→2、no_edge 4→6。P28 の追跡目標達成。BSC 2 人の未評価 90 件を調査。 |
| u_liq_missed | **wait** | slow_catchable 0 ドル→データなし。 |
| fast_aave_small | **fix** | Base・Arbitrum・Optimism の missed データなし→2/3/24、errors データなし→88/185/697、shots データなし→各 0。前 2 チェーンは履歴取得停止、Optimism は 403。 |
| fast_morpho_base | **fix** | shots データなし→80、won/tie 0/0→0/0、lost データなし→0、未決 5、監視外 3、eval_errors 245、head_gaps 33,598。勝敗判明 0 件。 |
| arb_paper_celo | **wait** | polls データなし→4、機会 データなし→0、errors データなし→1。他者 13 件・+0.051 ドルは除外。 |
| arb_paper_ink | **wait** | polls データなし→5、機会 データなし→0、ログエラー データなし→2。 |
| arb_paper_robinhood | **wait** | polls データなし→4、機会 データなし→0、errors データなし→1。 |
| atomic_arb_arb1 | **wait** | polls データなし→5、機会 データなし→0、errors データなし→0。 |
| arb_paper_soneium | **fix** | polls データなし→631、model_only データなし→631、検証済み データなし→0、ログエラー データなし→125。1,893 件・+5.115 ドルは全て除外。 |
| auction_paper_comet | **wait** | Ethereum 6 市場で各 polls データなし→324、shots データなし→各 0。在庫最大 0.01 ドル。他市場の集計は抜粋。 |
| keeper_paper_aura | **wait** | 停止の記録あり。表示された主要 5 チェーンで各 cycles データなし→6、pools・shots データなし→各 0。再開しない。 |
| keeper_paper_beefy | **fix** | Base の shots/taken データなし→2/2、suspect データなし→11、sim_ok データなし→176、直近比率 0.000232。最高 +127.7915 ドルは検証との対応不明。Optimism も 1/1。 |
| keeper_paper_convex | **fix** | cycles データなし→53、shots データなし→0、最高推定純益 データなし→+31.3992 ドル、errors データなし→7。機会に数えなかった理由が不明。 |
| keeper_paper_pegkeeper | **wait** | polls データなし→322、shots データなし→0、最高純益 データなし→−0.02 ドル。 |
| keeper_probe_equilibria | **wait** | オーナー停止済み。旧記録の txs データなし→0。停止維持。 |
| liq_flash_l2（dryrun） | **fix** | graph no_key:unset→データなし。03:00 にサービス active。取得回復は未確認。 |
| liq_flash_l2（本番・参考） | **wait** | ブロック 23,568→データなし、候補・送信・損失 各 0→データなし。03:00 にサービス active。 |
| liq_paper_aave、liq_paper_morpho_hilif、liq_paper_euler、redeem_paper_liquity2、u_candidate_check | **wait** | 各単位とも成績 データなし→データなし。今回の稼働状況も未確認。 |

**demote なし。** 稼働中の ds_ は単位別の連続エラー・24 時間の推移が不明。既存 bot も累計エラーだけで増加傾向を判定しない。停止済みの単位は再度停止対象に入れない。

## 作り手への指示

### DeepSeek（残高回復後）
1. fix の 7 本は、各 manifest に実際に対応する notes/earners/ のノート、送信者、呼び出し先、関数、証拠取引を明記する。対応する相手が見つからない場合は根拠未確認と記録し、模倣単位を新設しない。記事やイベント名だけで補わない。
2. ds_scout_thin_backrun_bsc・gnosis・l2 は、同一取引の両側の資産増減、価格の取得時刻、receipt の gasUsed と effectiveGasPrice を記録する。価格欠損は unpriced に分け、推定ガスだけの利益を確認済みに含めない。
3. ds_scout_thin_backrun_newchains は Polygon・Gnosis の専用 scout と同じ取引を二重計上しない。チェーン別に重複件数、RPC 回数、価格取得率を修正前後 2 時間で比較する。ds_scout_thin_backrun_polygon は歪み前価格での推定と実際の受払額を別に記録する。
4. ds_scout_tx_forensics_gnosis は 48 時間・20 件・プラス率 70% の集計と直近 24 時間の証拠を分ける。ds_scout_uniswap_v4_earners は送信者単位で全資産の受払とガスを照合する。両方ともノート掲載は両側確認済み・各 +0.05 ドル以上の異なる取引 2 件以上に限定する。
5. 新規調査の優先は notes/earners/sonic-0x63b7028a.md。plausible かつ copyable、価格付き 19/19 件、+4.95 ドル、73.7%、中央値 +0.5062 ドル、関数 0xa026383e。相手の取引目的と受取人を確かめ、自己資産の移動・禁止対象・停止済み手法を除外する。bsc-0x0a7832d7 は価格付き 14/15 件、+0.72 ドル、71.4% だが overstated。元の見積もりとの差を解消するまで模倣を保留する。どちらも他者の成績であり promote 対象外。
6. paper の検証では同一ブロックの Quoter・eth_call、実際のガス価格、検出時刻・ブロック、取得取引のブロック・順番を記録する。won_race / lost_race / unknown を分け、日別の重複しない純益プラス件数を出す。清算の新規作成は禁止。

### 既存 bot（Opus へ）
1. u_earner_follow は BSC の未評価 71 件・19 件を価格欠損、decimals、片側フロー等に分類し、再評価後の priced_txs と純益を比較する。
2. fast_aave_small は中継で利用可能な履歴取得手段を確認し、未対応・403 の反復を抑える。監視対象の不足と検出遅れを分け、3 チェーンの missed 29 件を分類する。
3. fast_morpho_base は 80 shots のうち未決 5 件を含め、勝敗未確定の理由を記録する。eval_errors と head_gaps を原因別に分け、次の 1 時間の増分を比較する。
4. arb_paper_soneium は getLogs の未対応 65 件・鍵要求 55 件・範囲超過 5 件を分離し、中継の対応先と取得可能な head を確認する。Quoter で同じ経路・数量を検証し、検証成功数を 0 から追う。
5. keeper_paper_beefy は Base の 2 件を個別の試算結果と照合し、報酬の受取人・単位・ガス控除後の金額を再確認する。keeper_paper_convex は最高 +31.3992 ドルの時点で shots に入らなかった条件と同一取引の試算結果を残す。
6. liq_flash_l2 の dryrun はオーナー対応後に graph の状態、借り手増分、候補数を比較する。鍵の値は記録しない。

## オーナー向け
- P29：DeepSeek API の残高追加をご判断ください。02:50 も HTTP 402 が 6 回。復旧の目安は 402 が 0 回、作成・修正成功が毎時 1 件以上。
- P24：dryrun の起動設定の再読み込み・再起動と、Secrets Manager に GRAPH_API_KEY が登録されているかの確認をお願いします。値の共有は不要です。
- 03:00 の利用可能メモリは 6,522 MB。サーバー増強、有料 RPC、新たな既存 bot の停止、本番移行の提案はありません。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
