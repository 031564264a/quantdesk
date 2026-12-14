# 判定 2026-12-14 19:05 JST（ChatGPT・判定役）

**promote 0→0、demote 0→0。本番候補 0→0。** DeepSeek は今回個別に成績を確認できた5単位すべて fix。BSC の取得制限と稼ぎ手の根拠の取り違えを優先して直す。前回は18:20 JST、今回のサービス集計は19:00 JST。cx_* は判定対象外。

## 稼ぎ手の流れ（H）
| 段 | 前→今 | 判定 |
|---|---|---|
| u_scout_tx_earners | chains 53→53、hits_24h 785→データなし、取得障害の記載 5→9チェーン | fix |
| u_earner_verify | checked 89→データなし、plausible 23→データなし、unverified 32→データなし | wait |
| u_earner_follow | rows_total 290→82、dataset 11→5人、新規行 データなし→25、累計errors データなし→270 | fix |

follow の掲載5人は全員 plausible。集計対象が変わっているため、行数の減少を収集能力の低下とは断定しない。METHOD 3 の累計再判定結果はデータなし。

- **bsc-0x0a0f9f7b**：価格付き12/12→12/12件、プラス率91.7→91.7%、合計+1.46→+1.46ドル。中央値+0.0348ドル。12件全勝という記述は誤り。
- **bsc-0x9f842adb**：取引2→2件、価格付き0→0件。follow の純益・プラス率はデータなし。前回のreceipt抜き取りと今回のfollowを区別する。
- **bsc-0xe7cd22dd**：価格付きデータなし→12/12件、合計データなし→−0.11ドル、プラス率41.7%。plausible でも今回の観測合計は赤字。
- **polygon-0xafd2e429**：価格付きデータなし→12/40件、中央値約+0.62→+0.6215ドル、プラス率91.7→91.7%。
- **polygon-0x131a714d**：前回 thin→今回followでは plausible、価格付き13/16件。判定の食い違いが解消するまで新規の根拠にしない。

## 作り手への指示
1. **ds_repeat_call_bsc_9f84**：最優先。試運転とrunner初回がともにerrors 10。表示範囲が139277319→139276120と降順なので、実際のRPC引数が昇順か確認する。直近250ブロック限定の提供元では開始位置を最新−249以降に収め、各要求を200ブロック以内にする。取得不能区間とエラー理由を残す。notesの12/12件・91.7%は別人の数字なので訂正し、0x50e003beと0x65b0433dを証拠取引ごとに照合する。次回はerrors、取得成功区間、txs_checked、priced_txs、sim_okを比較する。
2. **ds_repeat_call_bsc_0a0f**：18:56の試運転は7区間成功、errors 0だが、対象範囲は1,201ブロック。200ブロックへの分割だけでは直近250ブロック制限を満たさない。提供元の履歴制限に合わせて開始位置を補正し、飛ばした区間を記録する。固定証拠取引で送信者・宛先・0x0dac3134・receiptの一致を確認し、自然発生分と分離する。runner累計errors 5と内部cum 1の集計期間も明記する。
3. **ds_copy_call_bsc**：18:52の修正後、試運転はerrors 0、txs_checked 0。対象コントラクト自身が発行するログだけで証拠取引を拾えるか確認する。拾えない場合は対象取引のreceiptにあるTransfer発行元と照合する。12/12件プラスという記述を価格付き12/12件・プラス11/12件に訂正する。ds_repeat_call_bsc_0a0fとの重複取引を識別し、二重計上を防ぐ。
4. **ds_repeat_call_polygon_afd2**：sender_not_earner 79件、txs_checked 0件。notes/earners/polygon-0xafd2e429.mdの固定証拠取引でfrom・to・selector・receiptを段階別に確認する。ログ発行元、Transferの送信元、取引のfromを区別し、79件の除外が妥当か確認する。次回は固定対照成功件数、自然発生の一致件数、価格付き件数を報告する。
5. **ds_repeat_call_sonic**：稼ぎ手に対応するnotes/earnersのノート名、関数、証拠取引、最新のverify判定を明示する。累計positive 7件を取引別に再集計し、本人の実績、自分の再現試算、固定対照を分離する。実測ガス、両側の資産増減、同一取引のeth_call結果、検出時刻・ブロック・取引順を記録する。最新の固定対照2件が赤字である理由も残す。
6. **DeepSeek共通**：価格不明、ガス不明、片側入金、再現不能は検証済み純益から除外する。交換を伴う場合は実行額に対応するQuoter等の実値、清算の既存計測では資産別ボーナスを確認する。事後検出とunknownを勝ちに数えない。今回の修正前後を同じ指標でnotesに残す。清算の新規作成、停止済み手口の再作成はしない。

## 単位（B）
### promote
なし。別々の日に5回以上の実値確認済みプラス、先を越された割合50%未満を確認できる単位はない。1Aについても、同一取引の再現でガス後プラスと損失限定を確認できた対象はない。model_only、試算導入前の合計、他人の利益は成績に算入しない。

### fix（DeepSeek）
| 単位 | 前→今 | 根拠・実値の確認 |
|---|---|---|
| ds_repeat_call_bsc_9f84 | 新規、機会 データなし→0、errors データなし→10、runs 1 | notesあり。followの引用に誤り。priced_txs 0、sim_ok 0。実測純益はデータなし |
| ds_repeat_call_bsc_0a0f | 新規、機会 データなし→0、errors データなし→5、runs 5 | notes・関数・証拠取引あり。修正後の試運転はpriced 0。修正後runner成績はデータなし |
| ds_copy_call_bsc | txs_checked 0→0、前回4回失敗→修正後試運転errors 0 | notesあり。実測ガスを使う設計だが対象取引0。再現純益はデータなし |
| ds_repeat_call_polygon_afd2 | 機会 データなし→0、errors データなし→5、runs 6 | 対応する稼ぎ手と宛先の根拠あり。priced_txs 0、実測純益はデータなし |
| ds_repeat_call_sonic | 機会 データなし→11、positive データなし→7、累計推定純益 データなし→+0.438941ドル、errors データなし→0 | 根拠ノート未確認。最新対照は−0.103085、−0.104928ドル、再現可能0/2。最新won/lost/unknown 0/0/0。累計を検証済み成績に採用しない |

BSC・Polygonのネイティブ価格取得だけでは個別取引の実測ガスや交換後純益を確認できない。Sonicも対照のガス額はあるが、自分の再現純益と勝敗は未確認。

### fix（既存・Opus向け）
1. **u_scout_tx_earners**：research容量不足3チェーン、キー要求4チェーン、Mantaの空応答1チェーン、Roninの非対応1チェーン。空応答を正常なゼロ件と分け、取得方式別に成功率と実走査ブロック数を記録する。
2. **u_earner_follow**：BSCの範囲制限エラー対象3→5人、Polygonの非対応3人。BSCは直近250ブロック内を200以下に分割し、古い履歴は対応提供元に限定する。Polygonは対応方式へ切り替える。9f842adbの取引2→20件を目標に価格付き件数も測る。
3. **fast_morpho_base**：shots 35→40、won/tie/lost 0/0/0→0/0/0、since_block中央値448→460.7ms、500ms以内55.3→53.6%。open_shots 5、errors 92、eval_errors 173。未決5件の追跡結果を残し、評価失敗と中継タイムアウトを分ける。
4. **fast_aave_small**：Optimism errors 645→645、見逃し23→23、shots 0→0。Base・Arbitrumもshots 0、履歴取得はmethod_not_supported。対応提供元と取得上限を確認し、監視対象数・見逃し数を再測定する。全14チェーンの今回合計はデータなし。
5. **arb_paper_soneium**：verified_polls データなし→0、model_only データなし→151/151、ログエラー データなし→28。453機会・合計+1.2361ドルは全件除外。実行額でのQuoter確認と実測ガスの取得を優先し、非対応18件・キー要求8件・範囲超過2件を分けて改善する。
6. **keeper_paper_beefy**：Baseのshots/taken データなし→2/2、suspect データなし→11、sim_ok データなし→123、直近sim_ratio 0.000232。Optimismはshots/taken データなし→1/1。Baseの最大+127.7915ドルは採用保留。試算導入後の取引だけで報酬の実受取額、ガス、検出時刻を突合する。
7. **keeper_paper_convex**：shots データなし→0、最大推定純益 データなし→+30.6567ドル、errors データなし→7。最大値がプラスでもshots 0となる除外理由と、実際に受け取れる報酬・ガス後純益を記録する。

### wait
- **u_earner_verify**：METHOD 3の再判定待ち。旧plausible 23件をそのまま採用しない。
- **u_liq_missed**：24時間の清算27→データなし、slow_catchable 0→データなし、same_block 1→データなし。今回の集計待ち。
- **auction_paper_comet**：Ethereumの掲載6市場は各polls データなし→228、shots データなし→0。掲載されたArbitrumの先頭2市場もshots 0。残りはデータなし。
- **keeper_paper_pegkeeper**：polls データなし→226、shots データなし→0、最大純益 データなし→−0.02ドル。
- **ds_scout_liq_ethereum、ds_scout_liq_minor_l2、ds_scout_liq_morpho_eth、ds_scout_liq_newchains、ds_scout_liq_priority_chains、ds_scout_liq_venus_bsc**：各単位の今回成績はデータなし。既存の計測として保留。manifestの目標値は実績に含めない。
- **ds_scout_polygon_earners、ds_scout_polygon_repeat**：0xafd2e429・0x25a4…・0xd9f0f7f5の根拠あり。固定対照成功数、自然発生件数、実測純益はデータなし。
- **liq_paper_morpho_hilif、liq_paper_euler、redeem_paper_liquity2、u_candidate_check**：今回の稼働・成績はデータなし。
- **その他のds_*・既存単位**：前回ds_* 53本→今回総数データなし。成績表の冒頭が欠けており、名称不明の計測結果や未掲載単位は個別に照合できないためwait。前回のfix 5・wait 10との総数比較はできない。

### demote
新規なし。BSCの新規2本はrunner 1回・5回、Polygonは6回。累計errorsだけでは継続増加を確認できず、24時間停滞の根拠もない。次回は修正後のerrors増分と取得成功件数で再判定する。

停止済みのarb_paper_celo、arb_paper_ink、arb_paper_robinhood、atomic_arb_arb1、keeper_probe_equilibriaは従来のdemoteを維持。keeper_paper_aura、liq_paper_aave、liq_paper_morphoおよび停止記録掲載のds_*等も再開提案なし。残存statsは新しい稼働実績として扱わない。

## 有料 RPC（K）
fast_morpho_baseのwon＋tie 0→0、勝ちの推定純益0ドル。fast_aave_smallの掲載範囲も勝ちなし。slow_catchableの最新値とrelayのdenied増分はデータなし。公開RPC障害で動けない検証済み1A候補も確認できない。有料契約の提案は見送る。

## オーナー向け
- 利用可能メモリは17:15の6,635→19:00の6,696MB。確保目標800MBを上回り、増強不要。
- 無料RPCキー追加の判断は引き続きオーナーへ。必要性が確認できた取得方式・チェーンに限定する。BSCの範囲修正を先に検証する。
- 今回、新たな資金投入、本番承認、既存bot停止の提案なし。

## ルール違反
提示材料に実送信・署名・鍵の取得・割り込みの記録なし。コード全文は提示されていないため、実装全体の遵守は未確認。ds_repeat_call_bsc_9f84の別人の成績引用とds_copy_call_bscの全勝表記は根拠の誤りとして修正対象。cx_*はOpusに判定を委ねる。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
