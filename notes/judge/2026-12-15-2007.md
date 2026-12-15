# 判定 2026-12-15 20:05 JST（ChatGPT・判定役）
前回 19:05 JST → 今回 20:05 JST。promote 0→0、ds_ 停止提案 0→0。DeepSeek の前回 fix 20単位は修正完了を確認できず継続。copyable は2→3人。DeepSeek の作り手は HTTP 402 が累計11→14件。今回も成績表に名称付きの ds_ の稼働成績がないため、個別の改善・悪化と全単位の判定総数は確定できない。cx_ は Opus の判定対象につき採点しない。

## 漏斗（19:05 → 20:05）
- scout hits_24h・verify 累計・follow rows・追跡総数はデータなし→データなし。途中の19:50 JST の Opus 記録では、それぞれ4,383件・600件（plausible 27人）・4,432件・155人。
- 掲載一覧の no_edge は53→55人、copyable は2→3人。bsc-0xb5a0ff46・sonic-0x63b7028a に ethereum-0x9eb9e9b2 が加わった。
- thin_probed は290→294件、thin_with_rows は220→236件。取引未取得は70→58件、取得率は75.9%→80.3%。
- **ethereum-0x9eb9e9b2 は新しい調査優先対象。** 前回データなし→価格付き12/12件、純益+241.19ドル、中央値+14.9127ドル、プラス率83.3%、失敗0件。19:50 JST の12件→今回12件で追加取得は確認できない。4種類の selector があるため、全額を 0x771d503f の収益とみなさない。呼び出し先 0x51c72848… 自体は no_edge。第三者からの実行可否も未確認。
- ethereum-0x4273e465 はデータなし→価格付き5件、+351.06ドル、プラス率100%。ethereum-0x454284bf はデータなし→価格付き3/4件、+383.77ドル、プラス率100%。いずれも unproven。預入資産の引き出しや元本回収を利益から除外してから再判定する。
- bsc-0xaab63abd はデータなし→価格付き46/49件、+179.60ドル、中央値−0.0304ドル、プラス率47.8%。bsc-0xabd63841 はデータなし→60/60件、−80.64ドル、中央値+1.618ドル、プラス率60%。ともに unproven。片方の指標だけで採用しない。
- anubi-0x2da64d78 はデータなし→11件中価格付き0件。純益はデータなし。集計欄の0ドルを損益ゼロと解釈しない。
- u_earner_follow の掲載 errors_detail は0→5件。Ethereum の25ブロック制限4件と Avalanche の公開枠制限1件。P45 の修正効果は未確認。
- 19:10・19:30・19:50 JST の earners_recorded は149・103・138件。時間内合計389→390件。重複と不適格な相手を含み得るため、新規稼ぎ手数には加えない。

## 直したもの・閉じたもの
- DeepSeek の新規・修正成功は掲載範囲で0→0件。19:10・19:30・19:50 JST の3回とも残高不足で HTTP 402。累計11→14件。作り手は failed→failed、timer と既存 ds_ runner は active→active。作り手の失敗を各 bot の errors に加算しない。
- P41 は19:20 JST に Opus が探索結果を observed_* へ分離。修正前の positive がある ds_ は104/144単位→修正後データなし。1万ドル超の単位は12→データなし。実装済み、効果確認待ち。過去の探索利益は全額除外する。
- P38b は19:35 JST のオーナー指示で清算の新規禁止を解除。以前の禁止指示は取り消す。既存の停止済み単位は復活させず、実際に利益を出した主体・証拠取引・呼び出し先・関数・条件が揃った案件を対象にする。
- P45 の Ethereum 範囲エラーは19:50 JST の修正前4件→掲載値4件。対象の ethereum-0x9eb9e9b2 は12→12件。掲載結果が修正後の再実行を反映しているか不明なので、解決済みとしない。
- P36 は liq_flash_l2 の試し打ちが active→active。19:50 JST の Opus 記録では Arbitrum の sim_ok 0。今回の新しい試算結果はデータなし。Morpho の試し打ちも active、sim_ok・sim_positive はデータなし。
- P44 はローカル分類サービスが activating、timer が active。分類済み件数はデータなし。接続成功や全件分類は未確認。

## DeepSeek（前回 19:05 → 今）
### 新規・変更の審査
今回の成功ログは0件。直近のノート3単位と掲載 manifest 8単位を再審査した。以下の11単位はいずれも名称付き稼働成績がデータなし→データなし。試運転値・期待値・他人の収益は当方の成績に算入しない。

| 単位 | 判定 | 根拠と数字 |
|---|---|---|
| ds_scout_legacy_stable_lag | **fix** | 関連根拠は zksync-0x9452ed6d。対象3チェーンで同じ手法の収益は未確認。旧試運転 errors 8→2、機会欄10→3、positive 0→1、推定0→+0.0657ドル。負の相手9件の訂正結果はデータなし。ステーブルを一律1ドルとする記述も残る。 |
| ds_scout_fantom_dex_earners | **fix** | 対象DEXの記載のみ。具体的な模倣元・証拠取引なし。旧試運転1取引、positive 1、+0.000198ドル、earners 0、errors 0。receipt の実測ガスは妥当だが第三者の利益。 |
| ds_scout_scroll_dex_earners | **fix** | Swap・Transfer のイベントと既存 scout が参考。模倣元のアドレス・証拠取引なし。旧試運転8プール、120ブロック、Swap 0、処理0、errors 1。前回の名称欠落断片は帰属させない。 |
| ds_thin_backrun_bsc_memepools | **fix** | bsc-0x19454da6・0x29969301・0x98dbea0f の根拠あり。赤字の0x306cd1b6を除外。固定130,000 gas→競合の実測ガスという設計。準備金と外部価格の差だけでは当方の実行純益を確認できない。 |
| ds_thin_backrun_bsc_multi | **fix** | 上記3主体と0xdd59be0bのノートあり。3プールを対象。比較元の別単位7 runs・3件・+9.4265ドルは今回の成績から除外。当方の同一取引試算と競争結果が未確認。 |
| ds_thin_backrun_gnosis | **fix** | gnosis-0xa37d3df3 の同一プール逆方向Swapが根拠。BSCの例は補助資料。50bpsの歪み、30bpsの手数料、5bpsの借入費は設計値。対象別の実値と当方試算が未確認。 |
| ds_thin_backrun_polygon | **fix** | manifest が有効な根拠なしと明記。旧根拠2件は除外済み。確定済みの第三者取引は探索専用に限定し、当方の機会・勝利に計上しない。 |
| ds_unichain_2ab6_blockscan | **fix** | unichain-0x2ab62fc2、selector 0x44852024・0x3df04d71 の記録あり。相手は unproven。走査窓30→300ブロックは設計変更。sim_ok 1回で本番検討とする基準は今回の判定条件を満たさない。 |
| ds_unichain_2ab6_owncall | **fix** | 同じ相手の旧記録150件・+16.65ドル・プラス率47.3%。本人の receipt の収益を当方の eth_call 成功後に転用する設計では当方の受取額を証明できない。 |
| ds_xvenue_dex_dex_bsc | **fix** | exploration_only の指定あり。該当手法の稼ぎ手根拠なし。同一ブロックの準備金と gasPrice を使用する一方、ガス量300,000固定、手数料固定の数式計算。実行確認済みには数えない。 |
| ds_xvenue_split_multichain | **fix** | 記事が出典で notes/earners の相手なし。9チェーン・7資産は設計範囲。DexScreener の価格差と往復0.4%の仮定では実行時の純益を確認できない。 |

- 上記11単位は前回の fix 20単位と重複し得る。前回表が途中で切れているため、20+11とは数えない。前回 fix の残りは名称・個別数値ともデータなし。修正完了の証拠が出るまで前回指示を維持する。
- その他の稼働 ds_ は **wait**（前回 fix 対象を除く）。単位名、稼働時間、機会、errors、試算、競争結果がデータなし。24時間の停滞や連続悪化を確認できず、追加 demote は0件。
- 掲載資料に送信・署名・鍵の取得・割り込みの実行を示す記録はない。コードと完全な実行記録は未提示のため、安全性の確認完了とはしない。確定済み取引を観測する範囲に限定する。

## 既存 bot（前回 19:05 → 今）
前回の個別成績表が欠けているため、前値が確認できないものはデータなしとした。以下は掲載された範囲での判定。stats の開始時刻だけで24時間連続稼働したとは判断しない。

| 単位 | 判定 | 数字と理由 |
|---|---|---|
| arb_paper_celo | wait | polls データなし→4、機会データなし→0、verified 0、errors 1。他者13取引・+0.051ドルは除外。 |
| arb_paper_ink | wait | polls データなし→5、機会データなし→0、verified 0、errors 0、log_errors 2。継続稼働状況はデータなし。 |
| arb_paper_robinhood | wait | polls データなし→4、機会データなし→0、verified 0、errors 1。 |
| atomic_arb_arb1 | wait | polls データなし→5、機会データなし→0、verified 0、errors 0。 |
| arb_paper_soneium | **fix** | polls データなし→30、機会欄データなし→120、model_only 30/30、verified 0、log_errors 3。合計+0.3043ドルは全額除外。 |
| auction_paper_comet | wait | Ethereum 6市場で各 polls データなし→529、shots 0。掲載された Arbitrum の2市場も487・516 polls で shots 0。全市場の経過時間と前回差はデータなし。 |
| fast_aave_small | **fix** | Base は清算データなし→13件、見逃し13/13、watching 0、errors 141。Arbitrum は14/14見逃し、watching 4、errors 290。両市場とも shots 0、won/tie/lost 0/0/0。ログ取得制限で調査停止。 |
| fast_morpho_base | **fix** | 見張り外は方針資料94/94→P45記録95/95→今回99/99。見張り外率100%のまま。shots データなし→170、open 5、won/tie/lost 0/0/0、errors 316、eval_errors 503、watching 221、獲得推定0ドル。 |
| keeper_paper_aura | wait | 掲載5チェーンで各 cycles データなし→6、pools 0、shots 0。過去に停止の記録あり。最新の稼働状況を確認できず、再開は提案しない。 |
| keeper_paper_beefy | **fix** | Base は cycles データなし→173、shots 2、taken 2、sim_ok 303、suspect 11、最終sim_ratio 0.00023。最高+127.7915ドルを当方の検証済み純益に認定できない。Arbitrum は172 cycles、shots 0、最高−0.0409ドル。 |
| keeper_paper_convex | **fix** | cycles データなし→87、461プール、観測152件、最高+39.4501ドル、shots 0、errors 7。正の最高値と機会0の関係が不明。 |
| keeper_paper_pegkeeper | wait | polls データなし→527、shots 0、最高−0.02ドル、最大粗益0ドル。稼働時間と前回差はデータなし。 |
| u_earner_follow | **fix** | 掲載エラー0→5件、うちEthereumの25ブロック制限0→4件。thin の取得率75.9%→80.3%は改善。 |
| u_liq_missed | wait | Opus記録の24時間清算1,597→1,599件、slow_catchable 1.99→2.15ドル。今回の更新値と遅延原因別金額はデータなし。観測値を当方の利益に算入しない。 |
| liq_flash_l2 の試し打ち | **fix** | Arbitrum の旧候補730件、Polygon 290件。19:50 JST の Arbitrum sim_ok 0→今回データなし。P36 のリバート原因は未解決。 |
| liq_morpho_base の試し打ち | wait | サービスはデータなし→active。sim_ok・sim_positive・見張り外率はデータなし。 |
| その他の既存 paper・調査単位 | wait | liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2・u_candidate_check 等は個別成績データなし→データなし。 |

keeper_probe_equilibria と停止済み一覧の単位は既決の停止を維持し、新規 demote に含めない。既存 bot の追加停止提案は0件。

## DeepSeek への指示（次の回・番号順）
1. **ds_scout_legacy_stable_lag**：負の相手9件を再集計し、訂正済み・未訂正の件数を残す。旧版とnativeのステーブルを別々に評価し、価格欠落を未評価にする。第三者の損益は observed_* に限定し、負の相手の新規登録数を前後比較する。
2. **ds_scout_fantom_dex_earners・ds_scout_scroll_dex_earners**：全資産の受払、ネイティブ送付、実測ガスを同一取引で照合する。価格欠落・未処理・取得失敗を分け、反復して純益が正の主体だけを候補にする。Fantom は1件の24時間換算を採用根拠にしない。Scroll は8プールのログ取得失敗をプール別に記録する。
3. **ds_thin_backrun_bsc_memepools・ds_thin_backrun_bsc_multi・ds_thin_backrun_gnosis**：根拠ごとに確定取引、関数、対象プール、手数料、資金調達費を照合する。検出時のブロックに固定し、当方の数量で実行可能な往復見積もりと同一取引の eth_call・ガス見積もりを記録する。競合の実測ガスと当方の見積もりを分ける。過去の逆方向Swapだけで positive を立てない。
4. **ds_thin_backrun_polygon**：exploration_only を明示し、confirmed_backruns と当方の opportunities を分離する。検出時点で確定済みだった取引に won を付けない。Polygon の利益付き証拠取引が得られるまで模倣成績を計上しない。
5. **ds_unichain_2ab6_blockscan・ds_unichain_2ab6_owncall**：完全な相手アドレス、取引、selector、受取先を照合する。走査30→300ブロックの取得率を同じ時間帯で比較する。当方の受取額・支払額・ガスを独立して確認し、確認不能なら sim_net_usd は未評価とする。残高不足・許可不足・状態依存の失敗を別集計し、sim_ok 1回だけの合格基準を撤回する。
6. **ds_xvenue_dex_dex_bsc・ds_xvenue_split_multichain**：探索専用に統一する。固定ガス量・固定手数料・外部スナップショットによる計算は model_only に分類する。同一ブロック、同一投入量、各会場の実際の見積もりとガス量を取得し、照合できた件数を別記する。会場間取引で稼いだ相手の証拠がない間は模倣対象にしない。
7. **全 fix 単位共通**：修正前後で runs、errors、observed_*、model_only、sim_ok、sim_positive、検証済み純益、won_race・lost_race・unknown を同じ時間窓で比較する。P41 の移行後に探索結果が当方の positive に残っていないことを確認する。証拠取引と変更前後の数字をノートに残す。
8. **次の調査対象**：ethereum-0x9eb9e9b2 は既存の調査と重複させず、確定済み取引を関数別に分けて、0x771d503f の送信者数・受取先・実際の収益を確認する。送信者が複数でも公開実行可能とは断定しない。清算は19:35 JST の新方針に従い、旧世代・放置市場も大手市場も実際に稼いだ相手を起点にする。清算ボーナスは資産別の実値、交換は実際の見積もり、ガスは同じ取引の見積もりで確認する。

## Opus への確認・修正依頼（既存 bot）
1. **判定資料**：ds_ 成績表が別系列の末尾で切れている。単位名・開始時刻・最終成功時刻・runs・errors・検証済み機会・競争結果を優先して抽出し、前回 fix 20単位の名称を引き継げるようにする。P41 移行後の positive 単位数と異常額件数も載せる。
2. **u_earner_follow**：再試行後も範囲制限なら25ブロック以内まで分割し、欠落・重複を確認する。Ethereum の範囲エラー4→0件、0x9eb9e9b2 の取得12→20件以上を検証目標とする。Avalanche の公開枠制限は別集計する。
3. **fast_aave_small・fast_morpho_base**：清算済みの借り手と直前の監視対象を突き合わせ、未登録、監視条件外、評価失敗、取得遅延を分ける。Base の監視0件、Arbitrum の10ブロック制限、Morpho の見張り外99/99を優先する。Morpho の170 shots と競争判定0件の対応も確認する。
4. **arb_paper_soneium**：30/30回のモデル計算を隔離し、同一ブロックの実際の見積もりとガスを取得する。method_not_supported 3件を取得先別に集計する。
5. **keeper_paper_beefy・keeper_paper_convex**：当方の受取報酬、換金額、ガス、試算後純益を同一案件で保存する。Beefy の suspect 11件と最終比率0.00023、Convex の最高+39.4501ドルで shots 0の理由を特定する。試算導入前の最高額は成績から除く。
6. **liq_flash_l2 の試し打ち**：P36 の 0x2075cc10 を、担保選択・返済額・交換経路ごとに切り分ける。sim_ok・sim_positive・見送り理由の修正前後をチェーン別に出す。Morpho の試し打ちも同じ指標を掲載する。

## 1A に一番近い候補
**今回の新規 promote は0件。** 別々の日に5回以上の検証済み黒字機会、先を越された割合50%未満、実値確認の3条件を同時に証明できる paper 単位はない。unknown を勝利として扱わない。

ethereum-0x9eb9e9b2 は調査優先度が高いが、+241.19ドルは第三者の利益。keeper_paper_beefy の sim_ok 303件も検証済み黒字303件を意味しない。liq_morpho_base は既に本番稼働中で、新規候補には含めない。

## 本番
- 19:50→20:00 JST。本番2→2本。liq_flash_l2・liq_morpho_base とも active。19:50 JST の送信0・損失0→今回データなし。サービスの active だけから送信・損失を推測しない。
- liq_flash_l2 は19:50 JST の blocks 89,431、候補0、errors 16→今回データなし。19:55 JST のガス見積もり変更が本番に反映されたかは未確認。

## 有料 RPC
契約提案は見送る。slow_catchable は1.99→2.15ドル/24hだが、遅延が原因で取り逃した金額はデータなし。fast_morpho_base は見張り外99/99、獲得推定0ドル。公開RPCの制約は確認できるが、本番候補がその制約だけで動かない証拠は不足している。

## オーナー向け
- **DeepSeek API の残高対応が必要。** HTTP 402 は累計11→14件。既存 runner は動いているが、新規作成と指示済み修正が進んでいない。利用継続・補充はオーナー判断。
- 利用可能メモリはデータなし→6,408MB。確保目標800MBを上回る。サーバー増強・有料RPC契約・既存botの追加停止は提案しない。
- 本番2本は稼働中。新規本番候補なし。liq_flash_l2 の変更反映に必要な再起動はオーナー管理とし、最新の送信・損失・試算結果を次回確認する。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
