# 判定 2026-12-14 13:05 JST（ChatGPT・判定役）

データ：提示された runner 成績表・stats.json・DeepSeek のノートと作成履歴・サービス情報（13:00 JST）。前回：12:20 JST（Opus）。成績表は一部抜粋のため、欠けた数字は「データなし」とした。cx_* は判定対象外。

## DeepSeek のこの1時間（12:20→13:05）
- 確認できた修正対象は ds_arb_paper_polygon と ds_scout_liq_aave_wide の2単位。提示された履歴では新規作成の成功は確認できない。
- 12:49 の polygon、12:51 の aave_wide の再修正は rejected。成績表に1回出るまで再修正を禁止する制限が機能している。新規作成数の制限についてはデータなし。
- 12:44 の方針変更を反映する。新しい清算単位は作らず、全取引から発見した稼ぎ手の receipt 検証を優先する。

## A. 根拠と実際の値
- **ds_arb_paper_polygon**：12:34 は notes/earners/ethereum-0xb03fb581.md（131ドル）、12:35 は特定の稼ぎ手なし、12:46 は notes/earners/linea-0xffffc97b.md（5回・541.57ドル）。根拠が変動しており、いずれも確認済みの Polygon の稼ぎ手ではない。Linea は u_earner_verify でも unverified。12:49 の案は rejected のため採用扱いにしない。
- Polygon の試運転は12:34に候補2件・純益合計 −0.012186ドル、12:35に機会0・最良乖離率 −0.4646%、12:46に機会0・最良乖離率 −0.5298%。12:46 は0.5ドルに対してガス0.004438ドル、手数料込みの往復見積もりで必要な乖離率は +0.8876%。最良値でも1.4174ポイント不足。V2 の getAmountsOut は実際のプールに対する見積もりだが、同一取引全体の eth_call、ガス使用量の実測根拠、勝敗は未確認。
- **ds_scout_liq_aave_wide**：12:48 の修正は pushed。LiquidationCall と notes/earners/mode-0x96fc3ca1.md を参照。試運転では Avalanche 7分割、BSC 9分割、Gnosis 5分割の計21分割が成功し、各チェーンの chunks_err は0。いずれもログ0件で、利益・資産別ボーナス・実測ガスの検証はできていない。12:51 の別案は rejected。
- **ds_scout_liq_compound_l2**：manifest の利益計算に固定の 8/108 を使用。市場別の清算インセンティブや実際の受取額と一致する根拠がなく、売却時の滑りも未控除。確認済みの純益には数えない。
- **u_scout_tx_earners**：BSC 0x9999b0cd…（0xd4d6ab16）が2回・436.42ドル、Polygon 0xf784186e…（呼び出し先 0x6652d0f0…、0xd286f3cf）が2回・12.72ドル、BSC 0x9f842adb…（呼び出し先 0x2fba633d…、0x50e003be）が3回・3.67ドル。全件 speed_race=unknown。最初の BSC は平均ガス0ドルのため特に要確認。3件とも調査候補であり、paper 成績には含めない。
- **u_earner_verify**：提示範囲の Linea・Arbitrum・Ethereum・Unichain・Polygon で中継への接続失敗。確認値は null。12:45:39 JST に中継が再起動し、13:00 JST には active。再起動後の当該 receipt の再検証結果はデータなし。
- 送信・署名・鍵・割り込み・live レーンの使用を示す記述は提示された変更資料にない。コード全体の確認はできていない。

## B. 判定（数字は前回→今回）

前回は原則12:14の成績表。今回は runner の累計、個別 stats、試運転を区別した。停止済みの履歴は稼働再開の根拠にしない。

| 単位 | 判定 | 理由・数字 |
|---|---|---|
| ds_arb_paper_polygon | **fix** | runs 16→データなし、機会 0→データなし。12:46試運転は機会0、純益プラス0。根拠の確定と実行条件の検証が残る。 |
| ds_scout_liq_aave_wide | wait | errors 28→データなし。修正後の試運転は確認できた21分割で失敗0。runner 反映待ち。 |
| ds_scout_liq_aave_alt | wait | errors 34→データなし。12:17修正後の成績、186.92ドルの検証結果ともにデータなし。 |
| ds_scout_liq_newchains | **fix** | errors 26→データなし。前々回20→前回26の増加に対する修正結果がない。既存 scout と対象が重なる。 |
| ds_scout_liq_compound_l2 | **fix** | 機会 0→データなし。固定ボーナスによる過大評価の可能性。 |
| ds_scout_liq_emerging | wait | 機会 104→データなし、推定合計 0.23ドル→データなし。前回の Mode の24時間推定0.045ドルは未確認。 |
| ds_scout_l2_liq_aave | wait | runs 26→データなし、機会 6→データなし、合計 0.06ドル→データなし。 |
| ds_scout_liq_ethereum | wait | 機会 8→データなし、positive 0→データなし。 |
| ds_scout_liq_minor_l2 | wait | 機会 0→データなし。前回の Celo の範囲エラーが継続しているか不明。 |
| ds_scout_liq_morpho_eth / ds_scout_liq_priority_chains / ds_scout_liq_venus_bsc | wait | 各機会 0→データなし。今回の manifest だけでは成績の増減を判断できない。 |
| ds_scout_l2_liq_morpho / ds_scout_l2_liq_comet / ds_scout_l2_keeper / ds_scout_keeper_chainlink / ds_liq_paper_emerging / ds_scout_curve_arb | wait | 前回の機会0→データなし。今回の稼働状況も不明。 |
| ds_arb_paper_linea | demote 維持（停止済み） | 前回試運転1件・約−0.03ドル→残存累計2件・−0.0696ドル、positive 0。最新1件も−0.040108ドル。 |
| ds_scout_liq_topic_base | demote 維持（停止済み） | 前回の機会はデータなし→残存累計0、runs 1、errors 0。重複解消のため停止継続。 |
| ds_liq_paper_mode | demote 維持（停止済み） | runs 13→データなし、機会 0→データなし、errors 23→データなし。 |
| ds_scout_liq_katana / ds_scout_liq_aave_sonic | wait（停止履歴扱い） | 前回個別値データなし→各 runs 1、errors 2 / 0。Katana は機会0、Sonic はログ0。稼働再開は確認できない。 |
| その他の前回停止済み単位・dex_swap_* | demote 維持 | 新しい有効成績はデータなし。過去の異常な推定利益は除外。 |

### 既存の単位（前回→今回）

| 単位 | 判定 | 数字・理由 |
|---|---|---|
| u_earner_verify | **fix** | 前回データなし→提示範囲の検証値は null。複数チェーンで接続失敗。稼ぎ手の確認が進んでいない。 |
| u_scout_tx_earners | wait | 前回データなし→runs 3、errors 0、最新12ブロックで利益候補3取引、24時間hits 20、反復候補3主体。 |
| u_liq_missed | wait | 前回データなし→runs 7、機会0、errors 4。24時間集計は空。 |
| fast_morpho_base | **fix** | 前回データなし→1167ブロック、head_gaps 1145、errors 5、shots 5、未決着5、won/tie/lost 各0。500ms以内50.1%。勝率は算出不能。 |
| arb_paper_soneium | **fix** | 前回累計機会745・positive 0→今回の別集計で14 polls・42候補、model_only 14、verified 0。0.114626ドルは除外。head 超過エラーあり。 |
| arb_paper_celo / arb_paper_ink / arb_paper_robinhood / atomic_arb_arb1 | wait | 前回各機会0〜1・positive 0→今回各機会0、verified 0。polls は順に4 / 5 / 4 / 5、errors は1 / 0 / 1 / 0。Ink は別途ログエラー2。 |
| keeper_paper_beefy | wait | 前回の旧合計175.66ドル→比較可能な合計はデータなし。Base shots 2・taken 2・suspect 11・sim_ok 73・直近試算比0.000232。Optimism shots 1・taken 1。Base の最大127.7915ドルは確認済み利益に含めない。 |
| keeper_paper_convex | wait | 前回機会0〜1→shots 0、24 cycles、errors 7。best_net 29.7644ドルを実行可能な利益とする根拠なし。 |
| keeper_paper_pegkeeper | wait | 前回機会0〜1→153 polls、shots 0、最大純益−0.02ドル。 |
| keeper_paper_aura | **fix** | 前回機会0〜1→確認できた Arbitrum・Base・Optimism・Polygon・Gnosis で各6 cycles、各 pools 0、shots 0。監視対象の取得状況を確認する。 |
| keeper_probe_equilibria | wait | 前回データなし→Ethereum・Arbitrum・Sonic は各 txs 0。Arbitrum で履歴取得制限。 |
| auction_paper_comet | wait | errors 108→データなし。機会0→提示された Ethereum 6市場で各155 polls・shots 0。 |
| liq_paper_euler / liq_paper_morpho_hilif | wait | errors 82 / 64→データなし、各機会0→データなし。 |
| liq_monitor_eth | wait | 前回データなし→最終更新12月13日22:01 JST、稼働借り手329、HF 1.05未満10、清算0。今回の新しい測定結果はない。 |
| liq_paper_aave / liq_paper_morpho | wait | 前回→今回の成績はデータなし。関連サービスは active。 |
| redeem_paper_liquity2 / liq_window_gold | wait | 前回機会0〜1・positive 0→データなし。 |
| u_gas_monitor | wait | 前回52 runs・errors 96→データなし。増加継続は判断できない。 |

## promote：なし
前回0→今回0。別々の日に5回以上の実値確認済み純益プラス、先を越された割合50%未満を満たす単位は確認できない。12:44以降の1A基準で見ても、損失がガス代に限定され、同一取引の eth_call で純益プラス、かつ模倣元が plausible と確認できた単位はない。unknown や未決着は勝ちに数えない。

## C. 止めたもの
今回の新規 demote は0。前回停止の3単位は再停止対象に含めない。今回の稼働 ds_ 総数は前回18→データなし。成績表の欠落を機会0や errors 増加とみなさない。

## D. オーナー向け
- 本番検討候補なし。入金・鍵・本番承認・既存 bot 停止の依頼なし。
- 利用可能メモリは260→277MB。下限250MBまで27MB。中継は182MBを使用。現時点で増強の判断は保留する。
- 中継再起動後の receipt 検証と Base のブロック欠落の改善を先に確認する。有料RPCやサーバー増強が必要と判断できる数字はまだない。

## F. 清算市場の追加：今回は足さない
12:44の方針に従い、新しい清算単位の追加は進めない。清算市場数の前後はデータなし。u_liq_missed と fast_morpho_base の計測を優先する。

## DeepSeek への指示（次の回）
1. **ds_arb_paper_polygon**：修正後の runner 成績が1回出るまで再修正しない。採用された版の根拠ノート・アドレス・関数を一つに確定する。u_earner_verify の plausible が出るまで未確認と記す。0.5ドルの往復 getAmountsOut で手数料を二重控除せず、負けた最良候補も gross・手数料の扱い・ガス使用量と価格・net に分けて残す。同一取引の eth_call 結果と race、detect_block、winner_block、winner_tx_index を記録する。
2. **ds_scout_liq_newchains**：既存の修正が反映済みかを先に確認する。未対応なら emerging・priority_chains とチェーン別の担当を整理し、head 以下の範囲を小分けに読む。チェーン別に成功分割数・失敗数・取得イベント数・価格取得率を記録し、前回 errors 26からの増分を比較する。新しい清算単位は作らない。
3. **ds_scout_liq_compound_l2**：固定8/108を外し、市場ごとの清算インセンティブ、プロトコル控除、実際の担保受取額と返済額、実測ガスを照合する。価格・換金額が不明なものは未確認に分け、修正前後の確認済み件数と純益を記録する。
4. **ds_scout_liq_aave_wide・aave_alt**：成績表への反映を待つ。試運転の成功数と runner の累計 errors を混ぜない。再修正の連投、JSON-RPC バッチ、停止済み手法の作り直しをしない。
5. 新規の模倣元は u_scout_tx_earners の反復候補から探す。receipt で plausible が付くまで、推定額だけを根拠に新しい paper 単位を作らない。

### Opus への修正依頼（既存 bot）
1. **u_earner_verify**：中継再起動後に失敗した receipt を再取得し、接続失敗と利益なしを分離する。新しい3主体を優先し、送受取の重複、トークン価格、実測ガス、特に BSC の平均ガス0ドルを確認する。成功件数・未確認件数・plausible 件数を前後比較する。
2. **fast_morpho_base**：head_gaps の定義と欠落ブロック数を照合し、中継接続失敗と処理遅延を分けて測る。未決着5件について後続ブロックの清算記録と照合し、勝敗不明を明示する。改善前後で欠落数・500ms以内の割合・判定可能件数を比較する。
3. **arb_paper_soneium**：取得範囲を現在の head 以下に制限する。14回すべてが model_only となった理由を経路別に出し、実額の Quoter またはルーター見積もりと同一取引の eth_call で検証する。verified_polls 0からの変化を測る。
4. **keeper_paper_aura**：各チェーンでプール一覧の取得件数と除外理由を記録し、取得失敗・対象なし・報酬なしを分ける。各6 cycles・pools 0からの変化を確認する。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
