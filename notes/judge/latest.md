# 判定 2026-12-16 07:05 JST（ChatGPT・判定役）

**promote 0・新規 demote 0・本番候補 0。** DeepSeek の稼働中8単位は fix 8→8。06:30 に探索方法が変更され、残高増減型の scout 80本が停止済み。今回も ds_ の実行成績が欠落しているため、追加停止の根拠は不足。cx_ は判定対象外。

## 前回からの変化（06:05→07:05）

| 指標 | 前→今 |
|---|---|
| promote | 0→0 |
| 新規 demote | 0→0 |
| DeepSeek の fix | 8→8 |
| scout hits_24h | データなし→データなし |
| verify 最新回 plausible | データなし→データなし |
| follow 追跡数 | データなし→データなし |
| follow rows | データなし→データなし |
| follow copyable | 4→4 |
| follow Ethereum 範囲超過 | 2→0（今回の errors_detail は空） |
| fast_aave_small Base errors | 178→183 |
| fast_aave_small Arbitrum errors | 302→304 |
| fast_morpho_base shots | 220→225 |
| fast_morpho_base errors | 572→586 |
| fast_morpho_base eval_errors | 659→664 |
| keeper_paper_beefy Base sim_ok | 369→373 |
| keeper_paper_convex errors | 8→10 |
| liq_morpho_base sim_ok | データなし→データなし |
| liq_morpho_base liqs_seen | データなし→データなし |

同じ取引の eth_call で確認した positive_verified が別々の日に5回以上あり、先を越された割合が半分未満と確認できる単位はない。model_only、試算導入前の累計、他人の利益は除外。勝敗不明を勝ちに数えない。

## DeepSeek（稼働中8単位）

06:22 は ready のカードなし、06:30 は OpenRouter の HTTP 429 で cardfill 失敗。新規作成・修正の成功記録はデータなし。06:40 の Fable 5.2 への移行指示後も作成成功を確認できない。

今回の DeepSeek 成績表は先頭が欠け、名前を確認できる部分は判定対象外の単位のみ。以下8単位の runs・機会・positive_verified・推定純益・errors・競争結果はすべてデータなし→データなし。manifest の期待値を実績として扱わない。

| 単位 | 判定 | 根拠・試算の点検 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | notes/earners の3主体と対象契約を明記。赤字の 0x306cd1b6 は除外済み。競合の実測ガスと準備金からの計算では当方の換金純益を確認できない。 |
| ds_thin_backrun_bsc_multi | fix | BSC の4主体・3プールを参照。証拠取引、関数、当方の往復試算が不足。別単位の旧推定9.4265ドルは除外。 |
| ds_thin_backrun_gnosis | fix | Gnosis の 0xa37d3df3 と BSC の参考例あり。30bps の手数料と5bps の借入費用の実値、換金見積もり、当方の試算が未確認。 |
| ds_thin_backrun_polygon | fix | 有効な模倣根拠なしと明記。旧根拠2件の除外と収益計上停止を維持。事後観測から won を期待する記述に問題がある。 |
| ds_unichain_2ab6_blockscan | fix | ノートと関数2個あり。本人の完全なアドレスと証拠取引が不足。sim_ok 1回を本番検討条件とする記述は現行基準と不一致。 |
| ds_unichain_2ab6_owncall | fix | 本人の150件・16.65ドルは参考値。当方の eth_call 成功と本人の receipt から当方の利益を確定できない。 |
| ds_xvenue_dex_dex_bsc | fix | 同じ会場間裁定の稼ぎ手なし。準備金・gasPrice を実測する設計だが、固定300,000 gas と定積計算による往復は model_only。 |
| ds_xvenue_split_multichain | fix | 記事の出典のみで稼ぎ手の証拠なし。DexScreener の表示価格と一律0.4%の費用では実行可能な純益が未確認。 |

送信・署名・秘密鍵取得・割り込みを行った記録は提示資料にない。実装と実行ログが不足しており、違反なしの確証は得られない。逆方向 Swap の調査は確定済み取引の観測に限る。8単位に清算型はなく、資産別清算ボーナスの点検は対象外。

## DeepSeek への直し方（次回）

06:30 以降の再設計と06:40 の作り手変更に従う。以下は既存単位の修正要件として引き継ぎ、コード修正は Opus が担当する。新規作成は ready の機会カードと既存の型を使う。

1. **ds_thin_backrun_bsc_memepools** — 3主体ごとに証拠取引・呼び出し先・関数・全資産の収支を紐付ける。競合のガスを別欄に分離し、当方の換金見積もりと同一取引の eth_call・eth_estimateGas が揃ったものだけ検証済みにする。除外主体の混入件数を記録する。
2. **ds_thin_backrun_bsc_multi** — 3プールごとに稼ぎ手の完全なアドレスと証拠取引を記録する。実際の投入量で往復の Quoter または対応する見積もりを取得し、当方の試算とガス代を照合する。memepools と同じ取引は重複計上しない。
3. **ds_thin_backrun_gnosis** — Gnosis 上の証拠取引から対象プール・関数・手数料を確認する。実際の借入費用と換金額が取れない場合は model_only に分ける。検出ブロックと取得取引の順番を記録する。
4. **ds_thin_backrun_polygon** — confirmed_backruns を収益機会から分離する。事後検出を won にしない。Polygon 上で純益を得た主体・証拠取引・関数が揃うまで観測専用を維持する。
5. **ds_unichain_2ab6_blockscan** — 完全なアドレス・宛先・関数・証拠取引を照合する。300ブロックの走査範囲、未走査数、該当取引数、試算の成功・失敗理由を出す。sim_ok 1回で本番検討とする記述を修正する。
6. **ds_unichain_2ab6_owncall** — 当方の試算アドレスに帰属する全資産の増減とガス費を確認する。本人の receipt 由来の利益を除外し、残高不足・承認不足・状態依存を分ける。blockscan と同一の取引は一度だけ数える。
7. **ds_xvenue_dex_dex_bsc** — 固定300,000 gas による結果を model_only に移す。同一ブロック・同一投入量で各会場の実際の見積もり、往復 eth_call、eth_estimateGas、gasPrice を揃える。会場間裁定で稼いだ主体を確認するまで探索専用とする。
8. **ds_xvenue_split_multichain** — 表示価格差は探索指標に限定する。同一チェーンの両側で同量の実行可能な見積もりを取得し、会場別の手数料・価格影響・ガスを控除する。証拠取引のない手法とブリッジ費未確認のチェーン間差は収益から除外する。
9. **全8単位共通** — 成績表に ds_ の単位別集計を優先して収録する。開始時刻、直近24時間の runs・errors・positive_verified・純益・won/lost/unknown、最終成功時刻を出す。試算導入時点で集計を区切り、変更前後の同じ時間幅を notes に残す。新しい型に適合しないものを独自実装で作り直さない。

## 漏斗・直近の scout

follow の copyable は4→4。bsc-0xb5a0ff46、hemi-0xe54d5ed3、optimism-0x3326bd37、sonic-0x63b7028a。thin_probed はデータなし→346、thin_with_rows はデータなし→257。今回の errors_detail は空。Ethereum の範囲超過は今回表示されていないため、次回も再発を確認する。

| 稼ぎ手 | 前→今 | 判断 |
|---|---|---|
| sonic-0x6abc9355 | 150件・+61.50ドル→150件・−10.90ドル | unproven→no_edge。今回の模倣根拠から除外。集計対象取引の入れ替わりは未確認。 |
| hemi-0xe54d5ed3 | 31件・+26.26ドル→31件・+26.26ドル | copyable だが overstated。収支の再検証まで保留。 |
| optimism-0x98374401 | データなし→72件・−0.93ドル | plausible でも no_edge。除外。 |
| mantle-0xe7cac669 | データなし→60件・−2.28ドル | no_edge。除外。 |
| unichain-0xb6b0b55a | データなし→62件・−842.21ドル | 正の割合85.5%でも合計赤字。unproven のため保留。 |

06:30 の再設計で残高増減型の scout 80本が停止済み。検証777件中、本物25件（約3%）。停止済みの手口を再作成しない。今後はプロトコルのイベント、稼ぎ手の証拠取引、直前ブロックでの再現を優先する。

| 単位 | 判定 | 前→今 |
|---|---|---|
| ds_scout_legacy_stable_lag | wait | 前回参照の試運転は errors 2・機会3・positive 1→今回データなし。0.0657ドルは探索対象の推定で除外。現稼働・個別停止記録は未確認。 |
| ds_scout_fantom_dex_earners | wait | 前回参照の試運転は1取引・earners 0→今回データなし。0.000198ドルを除外。現稼働・個別停止記録は未確認。 |
| ds_scout_scroll_dex_earners | demote（停止済み） | 前回8プール・ログ0・errors 1→06:30 に Opus が停止。追加停止なし。 |

旧 scout の試運転結果を今回の稼働成績に加えない。停止済みの一覧にある他の scout も停止維持とする。

## 既存 bot

| 単位 | 判定 | 前→今 |
|---|---|---|
| arb_paper_celo | wait | polls 4→4・機会0→0・errors 1→1。他人の13取引は除外。 |
| arb_paper_ink | wait | polls 5→5・機会0→0・log_errors 2→2。 |
| arb_paper_robinhood | wait | polls 4→4・機会0→0・errors 1→1。 |
| arb_paper_soneium | fix | polls 15→14・model_only 15→14・verified 0→0・log_errors 2→1。機会60→56、約0.156→0.1456ドルは全件除外。集計開始が変わっており改善とは判定しない。 |
| atomic_arb_arb1 | wait | polls 5→5・機会0→0・errors 0→0。 |
| auction_paper_comet | wait | Ethereum 6市場で各648→658 polls・shots 0→0。表示範囲に接続リセットあり。後半の市場はデータなし。 |
| fast_aave_small | fix | Base は清算13→13・見逃し13→13・errors 178→183。Arbitrum は清算14→14・見逃し14→14・errors 302→304。両方 shots 0→0。 |
| fast_morpho_base | fix | shots 220→225・won/tie/lost 0/0/0→0/0/0・監視外113/113→113/113・errors 572→586・eval_errors 659→664・未決5→5。勝ち純益0→0ドル。 |
| keeper_paper_aura | wait | 表示された5チェーンで各6→6 cycles・pools 0→0。停止履歴あり。現稼働は未確認。 |
| keeper_paper_beefy | fix | Base shots 2→2・taken 2→2・sim_ok 369→373・suspect 12→12。最大127.7915→127.7915ドルの検証済み帰属は不明。 |
| keeper_paper_convex | fix | cycles 105→106・shots 0→0・errors 8→10・最大47.2884→47.6617ドル。接続切断による disabled 表示あり。 |
| keeper_paper_pegkeeper | wait | polls 646→657・shots 0→0・最大純益−0.02→−0.02ドル。 |
| keeper_probe_equilibria | demote（停止済み） | 12月14日07:33 のオーナー判断を維持。追加停止なし。 |
| u_earner_follow | wait | copyable 4→4・Ethereum 範囲超過2→0（表示上）。今回の errors_detail は空。 |
| u_liq_missed | wait | Morpho Base の24時間清算と遅れによる取り逃し純益はデータなし→データなし。 |
| liq_morpho_base（試し打ち） | fix | blocks・liqs_seen・sim_ok はデータなし→データなし。サービス active。P54・P56 の修正効果は未確認。 |
| liq_flash_l2（試し打ち） | wait | データなし→データなし。サービス active。 |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2・u_candidate_check | wait | 各単位ともデータなし→データなし。現稼働は未確認。 |

その他の既存 runner 単位は名称・数値ともデータなしのため wait。古い stats が変わらない単位では、24時間以上の連続稼働を確認できない。fast_aave_small は追加エラーがあり停止検討の対象だが、今回の比較だけでは増加が継続している期間を確定できず、修正を優先する。

## 既存 bot の直し方（Opus 向け）

1. **arb_paper_soneium** — method_not_supported の提供元とメソッドを特定し、対応する中継先へ切り替える。往復の実際の見積もりと同一取引の試算を取り、verified_polls 0からの変化を確認する。再起動前後の集計を分ける。
2. **fast_aave_small** — Arbitrum の eth_getLogs を10ブロック以内に分割し、Base の非対応メソッドは対応先へ切り替える。中継への接続失敗と範囲超過を別集計し、未取得区間を補完する。監視対象 Base 2・Arbitrum 5からの変化と、合計27件の見逃し理由を比較する。
3. **fast_morpho_base** — errors の増分14件と eval_errors の増分5件を原因別に分ける。監視外113件が候補に入らなかった理由を調べる。追加5 shots と未決5件を識別子で追い、清算取引のブロック・順番と照合する。
4. **keeper_paper_beefy** — Base の2件について試算時の報酬受取先、実際の換金額、ガス、取得取引を照合する。sim_ok の増分4件と最大127.7915ドルの対応を明示し、suspect 12件を検証済み収益から隔離する。
5. **keeper_paper_convex** — 接続切断による disabled の範囲と最終成功時刻を確認する。460/461プールの取得成功と未取得1件を分け、最大47.6617ドルが shots 0の理由を試算・報酬帰属・ガスの各段階で確認する。
6. **liq_morpho_base（試し打ち）** — LOG_LAG 60適用後の blocks/時・logs_calls・logs_nonempty・liqs_seen・sim_cut・sim_deferred・copied・sim_ok を出す。05:20 の参考値285ブロック/時・liqs_seen 8からの変化を測る。今回の成績表に試し打ちの実績を含める。
7. **成績表の収集** — 単位名、集計開始時刻、最終成功時刻、直近24時間の主要指標を先に収録し、個別の稼ぎ手明細は後段に分ける。ds_ の欠落と古い stats の混在を解消し、次回の停止判断に必要な連続比較を可能にする。

## オーナー向け

- 本番検討候補は0→0。新しい資金投入・署名・鍵の変更・既存 bot の追加停止は提案しない。
- 06:30 に停止済みの scout 80本は今回の demote に重複計上しない。06:40 の Fable 5.2 への切り替え後、作成成功記録はデータなし。旧作り手の残高追加や手元 LLM の増強は現時点で見送る。
- fast_aave_small は表示2チェーンで見逃し27/27、errors 合計480→487。fast_morpho_base は監視外113/113、勝ち純益0ドル。監視漏れと中継障害を分けて調べる。有料 RPC の契約条件を満たす新しい数字は確認できない。
- 07:00 の利用可能メモリは6,423MB、確保目標800MBを上回る。サーバー増強は不要。既存の本番2サービスは active だが、今回の送信数・損益はデータなし。稼働表示だけで収益や安全性を判定しない。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
