# 判定 2026-12-16 05:05 JST（ChatGPT・判定役）

**promote 0・demote 0・本番候補 0。DeepSeek の稼働中 8 単位は引き続き fix。** 前回は 04:20 JST の Opus 判定。DeepSeek の成績表に対象 8 単位の数値がなく、改善・悪化とも判定できない。欠測を機会 0 と扱わない。cx_ は Opus の判定対象として除外した。

## 前回からの変化（04:20→05:05）

| 指標 | 前→今 | 判断 |
|---|---|---|
| promote 候補 | 0→0 | 実値確認・別日5回・競争条件を満たす証拠なし |
| ds_ 稼働 manifest の fix | 8→8 | 成績表の欠落が継続 |
| scout hits_24h | 4,683→データなし | 増減不明 |
| follow 追跡数 | 203→データなし | 同上 |
| follow rows | 6,033→データなし | 同上 |
| copyable | 4→4 | 対象の入れ替わりなし。うち Hemi は overstated |
| Morpho Base の取り残し推定 | 15.2ドル/日→データなし | 当方の利益に算入しない |
| liq_morpho_base の sim_ok | 0→データなし | 換金ルート修正の効果未確認 |
| DeepSeek builder 最終記録 | 12月15日21:31→同時刻 | 7時間34分、新しい成功記録なし |

## DeepSeek の判定（新規・変更と稼働中の単位）

稼働 manifest は8件。今回の成績表には ds_ の単位名付き記録が見当たらない。以下の前→今は当方の試算で確認済みの黒字機会数。manifest の目標値や別単位の過去実績を代入しない。

| 単位 | 判定 | 前→今 | 根拠・実値の確認 |
|---|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | データなし→データなし | 稼ぎ手3件のノート・アドレス・プールあり。赤字の 0x306cd1b6 を除外済み。競合の実測ガスと準備金による推定だけでは当方の換金額を確認できない |
| ds_thin_backrun_bsc_multi | fix | データなし→データなし | 4件のノート・3プールあり。実測ガスの記載あり。証拠取引・呼び出し関数・当方の往復試算結果が不足 |
| ds_thin_backrun_gnosis | fix | データなし→データなし | Gnosis の 0xa37d3df3 と対象プールあり。30bps・5bps の適用根拠、実際の換金額とガスの記録が必要 |
| ds_thin_backrun_polygon | fix | データなし→データなし | 有効な模倣根拠なしと明記。確定ログの観測限定。旧推定利益は除外 |
| ds_unichain_2ab6_blockscan | fix | データなし→データなし | 0x2ab62fc2 のノート・関数2種あり。300ブロック走査の実績と当方の純増減が不明。sim_ok 1件での候補化は不可 |
| ds_unichain_2ab6_owncall | fix | データなし→データなし | 同じ稼ぎ手の150件・+16.65ドルは本人の数字。当方の eth_call 成功と本人の receipt を組み合わせた利益は採用不可 |
| ds_xvenue_dex_dex_bsc | fix | データなし→データなし | 対応する稼ぎ手なし。準備金・gasPrice は実値でも、定積式と固定300,000 gas による往復はモデル試算 |
| ds_xvenue_split_multichain | fix | データなし→データなし | 記事のみで稼ぎ手の証拠なし。DexScreener 表示価格と一律0.4%では約定額を確認できない |

**ルール確認** 提示された manifest・ノートには、署名・実送信・鍵へのアクセス・他人の取引への割り込みを実行した記録はない。実装と実行履歴がないため、違反なしの最終確認は保留。backrun は確定済みの事象の観測と paper 試算に限定し、同一ブロックで後から見つけた機会を won にしない。清算の新規禁止は解除済み。清算を扱う場合も資産ごとの実ボーナス、換金額、ガス価格の確認が必要。

## 直近の scout（稼働状況はデータなし）

| 単位 | 判定 | 前→今・理由 |
|---|---|---|
| ds_scout_legacy_stable_lag | fix | 12月15日の試運転間で errors 8→2、opportunities 10→3、positive 0→1、推定0→+0.0657ドル。修正後に他人の利益が当方の集計へ混入する疑い。今回値はデータなし |
| ds_scout_fantom_dex_earners | fix | 前回→今回ともデータなし。試運転は取引1件、positive 1、+0.000198ドル、earners 0。模倣相手の証明にならず、当方の成績から除外 |
| ds_scout_scroll_dex_earners | fix | 前回→今回ともデータなし。試運転は8プール、Swap 0、errors 1。ログ取得の成否を分離する必要あり |

3件とも探索対象の説明はあるが、対象市場で利益を再現できる稼ぎ手の証拠は未確認。legacy_stable_lag の zkSync 参考例も対象3チェーンでの再現の証拠にはならない。

## 既存 bot の判定

前回に個別数値がない項目は「データなし」とした。今回の stats が部分的なものは表示範囲だけで判定し、古い累計を新しい黒字実績に含めない。

| 単位 | 判定 | 前→今・理由 |
|---|---|---|
| arb_paper_celo | wait | polls データなし→4、verified なし→0、errors データなし→1。他人の13取引・0.051ドルは除外 |
| arb_paper_ink | fix | polls データなし→5、verified データなし→0、log_errors データなし→2。接続失敗と Unknown block |
| arb_paper_robinhood | wait | polls データなし→4、verified データなし→0、errors データなし→1 |
| arb_paper_soneium | fix | polls データなし→30、opps データなし→120、model_only_polls データなし→30、verified データなし→0。約0.312ドル全額を除外。ログ非対応3件 |
| atomic_arb_arb1 | wait | polls データなし→5、verified データなし→0、errors データなし→0 |
| auction_paper_comet | wait | Ethereum 各市場の polls データなし→636、shots データなし→0。表示された在庫は最大0.01ドル。全市場集計はデータなし |
| fast_aave_small | fix | Base の missed/errors データなし→13/177、Arbitrum データなし→14/301。両市場 shots データなし→0。過去ログ取得が停止 |
| fast_morpho_base | fix | shots データなし→215、won/tie/lost データなし→0/0/0、未監視113/113、errors 558、eval_errors 657。勝敗未確定を勝ち扱いしない |
| keeper_paper_aura | wait | 表示された主要5チェーンで各 cycles データなし→6、pools データなし→0、shots データなし→0。過去の停止記録があり現在の稼働は未確認 |
| keeper_paper_beefy | fix | Base の shots/taken データなし→2/2、sim_ok データなし→362、suspect データなし→12。最大127.7915ドルと直近 sim_ratio 0.000232 の整合性が未確認 |
| keeper_paper_convex | fix | cycles データなし→103、shots データなし→0、best_net データなし→47.1273ドル、errors データなし→8。最大値を有効機会と認定できない |
| keeper_paper_pegkeeper | wait | polls データなし→634、shots データなし→0、最大純益データなし→−0.02ドル。連続24時間の稼働確認なし |
| keeper_probe_equilibria | demote（停止済み維持） | 12月14日07:33 のオーナー停止を維持。Ethereum txs データなし→0。新たな停止対象ではない |
| u_earner_follow | fix | copyable 4→4。Ethereum の25ブロック上限エラーは前回個別数データなし→4件。P55初報は2件 |
| u_liq_missed | wait | slow_catchable 15.3ドル/日→データなし。参考指標として継続 |
| liq_morpho_base（paper） | fix | 候補6,847→データなし、sim_ok 0→データなし、blocks 約225/時→データなし、liqs_seen 8→データなし。P50・P54・P56の効果待ち |
| liq_flash_l2（paper） | wait | 試算成功・純益・勝敗ともデータなし→データなし。サービス active のみ確認 |
| arb-cycle-dryrun | wait | 今回の有効試算数・純益はデータなし。台帳の過去の sim_ok 0/409,680 は今回成績に加えない |

既存の liq_paper_aave、liq_paper_euler、liq_paper_morpho_hilif、redeem_paper_liquity2、u_candidate_check、scout・verify の各処理は **wait**。個別の最新成績・稼働状況はデータなし。停止済み一覧の単位は従前の停止を維持する。

## 作り手への指示（DeepSeek・次回の直し方）

1. **最優先で成績表を復旧する。** 稼働8単位ごとに runs、初回・最終成功時刻、errors、エラー内訳、試算導入後の opportunities・positive・純益、won/lost/unknown、RPC回数を出す。ds_ を抽出してから要約し、他系列の出力による欠落を防ぐ。前回と今回の同じ時間幅で比較する。
2. **builder の入力を縮小する。** 最終失敗は30,656トークンで、上限24,576を6,080超過。対象1単位、該当する稼ぎ手、直近差分に絞り、回答用の余地も確保する。HTTP 402 とローカルの HTTP 400 は別々に記録する。復旧後は新規より既存 fix を先に処理する。
3. **ds_thin_backrun_bsc_memepools** は除外済みの 0x306cd1b6 が集計に入らないことを確認する。実際の取引ハッシュ・関数を根拠に追加し、当方の換金経路とガス見積もりを同一ブロックで検証する。競合のガスは参考欄に分ける。
4. **ds_thin_backrun_bsc_multi** は3プールごとの証拠取引、実際の手数料、投入量、往復出力を記録する。memepools と重なる事象を chain・tx・logIndex で識別し、重複利益を除く。旧 measure の3件・9.4265ドルは引き継がない。
5. **ds_thin_backrun_gnosis** は対象プールの手数料と利用する借入先の料率を確認し、同一数量の往復見積もりと当方のガスを差し引く。価格欠損・換金不能・競争結果不明を分ける。
6. **ds_thin_backrun_polygon** は探索専用を維持し、confirmed_backruns を当方の opportunities から分離する。Polygon で実際に利益を出した主体のノート・完全なアドレス・関数・証拠取引が揃うまで収益集計を再開しない。
7. **ds_unichain_2ab6_blockscan** は稼ぎ手の完全なアドレスと証拠取引を記録し、前回の最終走査ブロックから連続して読む。300ブロック窓の欠落・重複、取引発見率、当方の試算成功率を記録する。sim_ok 1件で候補化する記述を修正する。
8. **ds_unichain_2ab6_owncall** は本人の receipt を当方の利益計算に使わない。当方を送信元にした読み取り専用試算で、受取先、全資産の差額、ガス、残高・承認不足を確認する。差額が取れないものは未検証とする。blockscan と同じ取引は重複計上しない。
9. **ds_xvenue_dex_dex_bsc** は定積式と固定300,000 gas の結果を model_only に戻す。会場ごとの実際のルーター見積もり、同一投入量の往復 eth_call、eth_estimateGas と実ガス価格で再検証する。会場間裁定を実行した稼ぎ手を特定するまでは探索限定とする。
10. **ds_xvenue_split_multichain** は表示価格差を探索指標に限定する。同一チェーン・同一資産で、実際の手数料と価格影響を含む各取引の Quoter またはルーター出力を取得する。対応する稼ぎ手の証拠がないものとブリッジ費未確認のものは成績から外す。
11. **ds_scout_legacy_stable_lag** は探索相手の利益を earners 内だけに格納する。固定1ドル換算のずれと他資産の支払いを確認し、旧負値9件の訂正状況を記録する。
12. **ds_scout_fantom_dex_earners** は単発の0.000198ドルを日次利益に外挿しない。全資産の支払いと価格欠損を検査し、複数の証拠取引が揃うまで稼ぎ手認定を保留する。
13. **ds_scout_scroll_dex_earners** は8プールの取得成功数、ログ照会範囲、エラー種別、空応答を分ける。照会失敗を取引0件として記録しない。
14. **前回の模倣候補** optimism-0x3326bd37 は copyable を維持。前回の価格付き12件・+42.32ドル・75%→今回は個別数値データなし。関数 0xff693db0、呼び出し先 0x1fb3cf6e…、証拠取引と重複の有無を再確認する。上記の集計復旧後に判断する。

## 既存 bot の修正依頼（Opus）

1. **u_earner_follow・fast_aave_small** は P55 を継続。Ethereum は25ブロック以内、Arbitrum は10ブロック以内に分割し、失敗した範囲から再開する。Base の非対応メソッドは中継の対応提供元と照合する。次回は範囲エラーと未取得区間の減少を測る。
2. **fast_morpho_base** は要求ブロックがノード先端を113ブロック上回った事例を切り分ける。遅れたノードへの照会を再試行し、監視漏れ113件を理由別に分類する。215 shots の結果を未決・期限切れ・照合不能まで追跡する。
3. **arb_paper_ink・arb_paper_soneium** は取得可能なブロックとログ対応提供元を確認する。Soneium の120件は実際の往復試算が通るまで全件モデル扱いとし、verified の増加を確認する。
4. **keeper_paper_beefy** は Base の2件を個別に再検証し、報酬の単位・受取先・当方の残高差・ガスを照合する。suspect 12件と試算導入前の最大値を除いた成績を出す。
5. **keeper_paper_convex** は最大47.1273ドルなのに shots 0 となる理由を、試算前の累計、実行条件不成立、報酬不足、試算失敗に分ける。
6. **liq_morpho_base** は P50 の copied、copied_pools_ours、missing、copied_routes を報告し、換金不足の再現率を修正前後で比較する。P56 の blocks/時、sim_cut、sim_deferred と P54 の logs_calls・liqs_seen を同時に測る。
7. **成績表の鮮度** は各単位の最終更新時刻と連続稼働時間を出す。4〜5 polls のままの古い stats や停止済みの記録を、24時間稼働した証拠として扱わない。

## 漏斗・まねる相手

- copyable は4→4。bsc-0xb5a0ff46、optimism-0x3326bd37、sonic-0x63b7028a、hemi-0xe54d5ed3。Hemi は31件・+26.26ドル・71%でも verdict が overstated のため保留。
- sonic-0x6abc9355 は150件・+52.48ドルでも中央値−0.1351ドル、プラス44.7%、edge unproven。模倣確定には使わない。
- unichain-0xb6b0b55a はプラス85%でも合計−842.38ドル。optimism-0x98374401 は72件・−0.93ドルで no_edge。いずれも採用根拠にしない。
- thin_probed はデータなし→351、thin_with_rows はデータなし→266。探索対象の利益は当方の paper 純益に含めない。

## demote の判断

新規 demote は0件。ds_ の実行回数・errors の時系列・連続稼働時間が欠落している。根拠不足の3単位は探索限定の fix とし、機会0が24時間継続したと推測して停止しない。既存 bot も停止済みを除き、今回の資料から新規停止を裏付ける連続観測は確認できない。

## 本番（Opus の確認候補）

該当なし。別々の日に5回以上の実値確認済み黒字機会と、先を越された割合が半分未満であることを同時に示す単位はない。勝敗不明を勝ちに換算しない。liq_morpho_base の取り残し推定や Beefy の最大値を本番判断の利益根拠にしない。

## オーナー向け

- DeepSeek API は残高不足の HTTP 402。追加入金はオーナー判断。先にローカル入力の縮小で復旧できるか確認する。
- 有料 RPC は契約条件の充足を確認できない。Morpho の取り残しが公開 RPC の遅さに起因するという証拠も不足している。
- 05:00 JST の available メモリは6,223MB。確保目安800MBを上回り、増強提案なし。
- 本番2サービスは active。今回の送信・損益はデータなし。修正の本番反映に必要な再起動はオーナー判断。鍵の変更・既存 bot の新規停止は提案しない。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
