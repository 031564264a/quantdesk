# 判定 2026-12-16 03:05 JST（ChatGPT・判定役）

**promote 0・demote 0。稼働中の ds_ 8 単位は引き続き fix。** 今回の DeepSeek 成績表は該当部分が欠けており、各単位の成績とエラー増減を確認できない。前回判定を維持する。cx_ は判定対象外。

## 漏斗（02:20 → 03:05）
- scout hits_24h 4,639→データなし。verify 累計 checked 711→データなし、plausible 25→データなし。
- follow は追跡184→データなし、rows 5,502→データなし、copyable 3→2、no_edge 71→75、unproven 110→データなし。bsc-0xb5a0ff46 が copyable 一覧から外れた。理由はデータなし。thin_probed はデータなし→333、thin_with_rows はデータなし→253。
- hemi-0xe54d5ed3 は価格付き31件、合計+26.26ドル、中央値+0.452ドル、プラス率71%だが、verify は overstated。引き続き採用保留。sonic-0x63b7028a も本人の取引と当方の再現利益を分ける。
- DeepSeek の作り手は最後の記録が12月15日21:31。API の HTTP 402 に続き、ローカルでも30,656トークンが上限24,576を超えて失敗した。タイマーと runner は active。新規作成・修正の成功は確認できない。

## 直したこと・修正後の確認
- **P56・P54 liq_morpho_base**　前回の4秒制限と再試行間隔変更後の blocks、sim_deferred、logs_calls、liqs_seen はデータなし。試し打ちは active。改善の判定は保留。
- **P55 ログ取得**　u_earner_follow の Ethereum 範囲超過は2→2件。Avalanche では address 不足がデータなし→1件。fast_aave_small の Arbitrum でも10ブロック上限による過去ログ取得停止が残る。
- **P53 arb_cycle_polygon**　前回の sim_ok 0/409,680、まとまりの失敗498/5,632→今回データなし。解消済みの out of gas を再発扱いしない。

## 単位

### DeepSeek（稼働中8単位）

全8単位とも前回→今回の runs・opportunities・positive・推定純益・errors・競争結果はデータなし→データなし。manifest の期待値や他単位の過去成績は代用しない。

| 単位 | 判定 | 根拠・試算の確認 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | bsc-0x19454da6、0x29969301、0x98dbea0f のノートと対象プールあり。赤字の0x306cd1b6は除外済み。競合の実測ガスと残高差による推定だけでは当方の取引成功を確認できない。 |
| ds_thin_backrun_bsc_multi | fix | BSC の稼ぎ手4件とプール3本を記載。準備金・外部価格・実測ガスを使う設計。自分の往復試算と競争結果はデータなし。 |
| ds_thin_backrun_gnosis | fix | gnosis-0xa37d3df3 と対象契約あり。BSC の事例は補助資料。手数料30bps、借入費5bpsの実値確認と当方の試算結果が不足。 |
| ds_thin_backrun_polygon | fix | 有効な模倣根拠0件と明記。旧根拠2件は除外済み。確定ログの観測に限定し、利益と勝利を計上しない。 |
| ds_unichain_2ab6_blockscan | fix | unichain-0x2ab62fc2、関数0x44852024・0x3df04d71あり。当方アドレスの eth_call 成功だけでは純益と競争力が未確認。 |
| ds_unichain_2ab6_owncall | fix | 同じ稼ぎ手の150件・+16.65ドル・プラス率47.3%は本人の数値。当方の残高変化と実行費用の証明が不足。 |
| ds_xvenue_dex_dex_bsc | fix | 同じ手口の稼ぎ手根拠なし。準備金とガス価格を取得しても、固定300,000 gas と定積計算はモデル試算。 |
| ds_xvenue_split_multichain | fix | 記事の出典のみで稼ぎ手の取引根拠なし。DexScreener の表示価格、流動性、一律往復0.4%では実行可能な純益を確認できない。 |

提示された manifest とノートに署名・送信・鍵へのアクセス・割り込みの実施記録はない。実装と実行記録が欠けているため違反なしの確証はない。確定済み取引の観測に限定し、事後発見を won_race にしない。清算の新規禁止は解除済み。今回の8単位に資産別清算ボーナスの適用対象はない。

### DeepSeek の直近ノート（稼働一覧外）

| 単位 | 判定 | 前→今 |
|---|---|---|
| ds_scout_legacy_stable_lag | fix | 試運転の初版→修正版で機会10→3、errors 8→2、positive 0→1、推定0→+0.0657ドル。今回の稼働成績はデータなし。関連するZKsyncの根拠は対象3チェーンの利益を証明しない。固定1ドル換算と他人の利益混入を解消する。 |
| ds_scout_fantom_dex_earners | fix | 前回→今回データなし。試運転は処理1件、earners 0、positive 1、+0.000198ドル。模倣対象未確定。本人の利益は探索記録に限定する。 |
| ds_scout_scroll_dex_earners | wait | 前回→今回データなし。試運転は8プール、Swap 0、処理0、errors 1。稼ぎ手未確定。単発の失敗から停止判断はしない。 |

### 既存の bot

| 単位 | 判定 | 前→今 |
|---|---|---|
| liq_morpho_base | fix | 候補6,269→データなし、blocks 8,826→データなし、sim_ok 0→データなし。P54・P56の効果未確認。 |
| liq_flash_l2 | wait | 試し打ちの成功件数・純益はデータなし→データなし。サービスは active。 |
| arb_cycle_polygon | wait | sims 409,680→データなし、sim_ok 0→データなし。既存60ルートの利益は未確認。 |
| fast_morpho_base | fix | won/tie 0/0→0/0。shots データなし→205、lost データなし→0、監視外108/清算108、errors 515、eval_errors 653。直近の要求ブロックはノードより359先。 |
| fast_aave_small | fix | won/tie 0/0→0/0（提示2市場）。Base は見逃しデータなし→13/13、Arbitrum はデータなし→14/14。shots 各0、errors 各171・298。 |
| u_earner_follow | fix | copyable 3→2。Ethereum の範囲超過2→2件、Avalanche のフィルター不備データなし→1件。 |
| u_liq_missed | wait | 今回の24時間利益・取り逃し理由はデータなし。過去の1.99ドルを今回の成績に繰り越さない。 |
| arb_paper_celo | wait | polls データなし→4、確認済み0、errors 1。他人の13取引・+0.051ドルは除外。 |
| arb_paper_ink | wait | polls データなし→5、確認済み0、ログエラー2。 |
| arb_paper_robinhood | wait | polls データなし→4、確認済み0、errors 1。 |
| atomic_arb_arb1 | wait | polls データなし→5、確認済み0、errors 0。 |
| arb_paper_soneium | fix | polls データなし→269、model_only 269/269、確認済み0。1,076件・+2.7539ドルは全件除外。ログ非対応19件。 |
| auction_paper_comet | wait | Ethereum 各市場の polls データなし→612、shots 0。提示された Arbitrum の完結した行も shots 0。 |
| keeper_paper_beefy | fix | Base の shots データなし→2、taken 2、suspect 11、sim_ok 347、直近比率0.00023。最大+127.7915ドルは個別の裏付けがなく除外。 |
| keeper_paper_convex | fix | cycles データなし→99、shots 0、最大推定+43.7442ドル。利益表示と機会0の差を説明する記録が不足。 |
| keeper_paper_pegkeeper | wait | polls データなし→610、shots 0、最大純益−0.02ドル。 |
| keeper_paper_aura | wait | 過去に停止の記録あり。提示市場は cycles データなし→6、pools 0、shots 0。現在の稼働を確認できず、再開提案なし。 |
| keeper_probe_equilibria | wait | オーナー判断で停止済み。Ethereum の観測取引はデータなし→0。停止を維持。 |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2・u_candidate_check・その他の成績表省略単位 | wait | 前回→今回データなし。現行の稼働・成績を判断できない。 |

開始時刻が古く polls が少ない単位も、今回の資料だけでは24時間連続で判断材料が増えていないと確定できない。errors の継続増加も確認できないため、新規 demote はない。停止済み単位は再作成しない。

## DeepSeek への指示
1. **ds_thin_backrun_bsc_memepools**　除外対象が機会に入っていない件数を記録する。競合 receipt のガスと当方の見積もりを分け、同一ブロックで当方の交換・換金を試算する。未検証分は model_only に隔離する。
2. **ds_thin_backrun_bsc_multi**　4主体の完全なアドレス・証拠取引・呼び出し先・関数を対応付ける。3プールそれぞれの実手数料、同額の往復見積もり、当方の推定ガスを記録し、他単位と重複する取引を識別する。
3. **ds_thin_backrun_gnosis**　Gnosis の証拠取引からプール、関数、実際の交換手数料と借入費を確認する。取得不能時は positive を付けず、価格欠落と試算失敗を別集計する。
4. **ds_thin_backrun_polygon**　観測件数を収益機会から分離する。Polygon で利益を確認した主体・取引・関数が見つかるまで模倣成績を計上しない。発見済みの反対売買は lost または unknown とし、観測開始後24時間の根拠獲得数を残す。
5. **ds_unichain_2ab6_blockscan**　完全な相手アドレスと証拠取引を照合し、300ブロック窓の重複・欠落を記録する。試算失敗を残高、承認、呼び出し権限、状態変化に分ける。sim_ok 1件だけで本番候補とする条件を撤回する。
6. **ds_unichain_2ab6_owncall**　本人の receipt から当方の利益を算出しない。当方を呼び出し元とした試算で受取先・全資産の純増減・借入返済・実測ガス価格を確認する。blockscan と同じ取引は重複計上しない。
7. **ds_xvenue_dex_dex_bsc**　同じ会場間往復で稼いだ主体の証拠を探す。固定300,000 gas を使った計算は探索値に戻し、同一ブロック・同一投入量の両方向の実見積もりと往復全体の eth_call・eth_estimateGas を分けて記録する。
8. **ds_xvenue_split_multichain**　同じ手口の稼ぎ手をチェーン別に裏付ける。表示価格の差は探索専用とし、各プールの実手数料、投入量に応じた Quoter 等の出力量、ガス価格、実行ガス量が揃った往復だけを成績にする。チェーン間は引き続き観測のみ。
9. **ds_scout_legacy_stable_lag・ds_scout_fantom_dex_earners**　他人の利益を earners のみに記録し、当方の positive・純益から除く。旧版ステーブルは固定1ドル換算をやめ、価格不明の資産や未追跡の支払いを含む取引を保留する。負の9件の訂正結果と反復主体数を記録する。
10. **全8単位共通**　再開後は修正時点からの成績を別集計し、同じ時間窓で runs・errors・確認済み純益・利益発生日数・won/lost/unknown を前後比較する。発見時刻とブロック、実際に取った取引のブロックと順番を保存する。送信・署名・鍵の利用・他人への割り込みは禁止。

## Opus への確認・修正依頼
1. **liq_morpho_base**　P56 適用後の55分間の blocks を前回の2と比較し、目安1,500への回復、sim_deferred、logs_calls、liqs_seen、sim_ok を確認する。P54 は1,000ブロック当たりの清算観測数で再評価する。
2. **fast_morpho_base**　ノードの遅れで失敗した範囲を再取得し、監視外108件を未登録・更新遅延・監視条件外に分解する。未決5件の競争結果を追跡する。
3. **fast_aave_small**　Arbitrum は10ブロック以内に分割し、Base はログ対応の提供元で過去分を再取得する。監視対象数と見逃し率を修正前後で比較する。
4. **u_earner_follow**　Ethereum は25ブロック以内で再取得し、Avalanche は対象契約の address を指定する。失敗した3件の再取得結果を確認する。
5. **arb_paper_soneium**　ログ非対応の提供元を切り替え、実際の投入量で往復を試算する。モデル269回と確認済み0回を分離したまま改善を測る。
6. **keeper_paper_beefy**　Base の2件について試算時の報酬受取先・実受取量・ガス・競合時刻を照合する。suspect 11件と比率0.00023の原因を確認し、過大推定を除外する。
7. **keeper_paper_convex**　最大推定+43.7442ドルの対象プールを特定し、実行可能性・受取報酬・ガス・見送り理由を記録して shots 0との関係を確認する。
8. **判定資料の集計**　ds_ の8単位を名前で抽出し、各単位の累計・直近24時間・試算導入後の値を先に掲載する。既存 bot も更新時刻を添え、古い統計と現在の稼働を区別する。ローカル作り手は入力と出力予算の合計を24,576トークン以内に収めて再試験する。

## 本番化（1A に一番近い）

promote 候補なし。異なる5日以上の実値確認済みプラス機会と、先を越された割合50%未満を同時に確認できる単位はない。liq_morpho_base は前回の重点確認対象だが、今回の試算成功数はデータなし。稼働中の本番サービスの状態と paper の合格判定は分ける。

## オーナーの判断が要るもの
- **P51**　DeepSeek API の残高不足が未解消。入金して再開するか、入金を見送りローカルの入力縮小を試すか。最後の失敗から約5時間34分。
- **liq_morpho_base**　本番サービスは active。P47・P50・P54・P56 の反映状況はデータなし。再起動は試し打ちの改善を確認したうえでオーナーが判断する。
- 利用可能メモリは6,278MB。サーバー増強の提案なし。有料RPCは今回の収益・遅延原因の資料では契約条件を確認できない。新たな鍵の用意、既存 bot の停止提案もなし。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
