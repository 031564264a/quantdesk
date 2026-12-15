# 判定 2026-12-16 06:05 JST（ChatGPT・判定役）

**promote 0・demote 0・本番候補 0。** DeepSeek の稼働中8単位は fix 8→8。今回の成績表は先頭が欠け、ds_ の実行成績が確認できない。機会ゼロやエラー増加とは判定しない。cx_ は判定対象外。

## 前回からの変化（05:20→06:05）

| 指標 | 前→今 |
|---|---|
| promote | 0→0 |
| demote | 0→0 |
| DeepSeek の fix | 8→8 |
| scout hits_24h | 4,727→データなし |
| verify 最新回 plausible | 0→データなし |
| follow 追跡数 | 205→データなし |
| follow rows | 6,194→データなし |
| follow copyable | 4→4 |
| liq_morpho_base sim_ok | 0→データなし |
| liq_morpho_base liqs_seen | 8→データなし |

実測で確認した正の純益が別々の日に5回以上あり、先を越された割合が半分未満と確認できる単位はない。model_only、試算導入前の累計、他人の利益、勝敗不明の記録は昇格根拠から除外した。

## DeepSeek（稼働中8単位）

前回からの新規・変更を示す成功記録はデータなし。以下は提示された manifest の再点検。全8単位で runs・機会・positive・推定純益・errors・競争結果の前回値→今回値はデータなし→データなし。

| 単位 | 判定 | 根拠・試算の点検 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | BSC の稼ぎ手3件を参照。赤字の 0x306cd1b6 は除外済み。競合の実測ガスと準備金による計算だけでは当方の換金純益を確認できない。 |
| ds_thin_backrun_bsc_multi | fix | BSC の4件・3プールを参照。実測ガスを使う設計だが、証拠取引と当方の往復試算結果がない。別単位の旧推定9.4265ドルは除外。 |
| ds_thin_backrun_gnosis | fix | Gnosis の 0xa37d3df3 と BSC の参考例あり。30bps・5bps の手数料の裏付け、実際の換金額、当方の試算結果がない。 |
| ds_thin_backrun_polygon | fix | 有効な模倣根拠なしと明記。旧根拠2件を除外し観測専用。収益計上停止を維持する。 |
| ds_unichain_2ab6_blockscan | fix | 0x2ab62fc2 のノート・関数2個あり。本人の完全なアドレスと証拠取引が不足。eth_call 成功1回では採算を確認できない。 |
| ds_unichain_2ab6_owncall | fix | 同じ稼ぎ手の150件・16.65ドルは本人の集計。当方からの呼び出し成功と本人の receipt を組み合わせても当方の純益にはならない。 |
| ds_xvenue_dex_dex_bsc | fix | 探索専用で同じ手法の稼ぎ手なし。準備金と gasPrice は実値を使う設計だが、固定300,000 gas と定積計算による往復はモデル値。 |
| ds_xvenue_split_multichain | fix | 記事の出典のみで稼ぎ手の証拠なし。DexScreener の表示価格と一律0.4%の費用では約定可能な純益を確認できない。 |

送信・署名・鍵の取得・割り込みを行った記録は提示資料にない。実装と実行ログが不足しているため、違反なしの確証までは得られない。逆方向 Swap の調査は確定済み取引の観測に限る。今回の8単位に清算型はなく、資産別清算ボーナスの点検は対象外。

## DeepSeek への直し方（次回）

1. **ds_thin_backrun_bsc_memepools** — 有効な3主体ごとに証拠取引・呼び出し先・関数・全資産の収支を記録する。競合のガスは参考欄に分け、当方の同一ブロックの換金見積もりとガス試算が揃ったものだけを検証済みにする。除外主体の混入件数も残す。
2. **ds_thin_backrun_bsc_multi** — 3プールごとに稼ぎ手の完全なアドレスと証拠取引を対応付ける。実際の投入量で往復の見積もりを取り、当方の eth_call と eth_estimateGas を確認する。同じ事象の重複を除き、修正前後の検証件数・純益・失敗理由を比較する。
3. **ds_thin_backrun_gnosis** — Gnosis 上の証拠取引から対象プール・関数・手数料を確認する。借入費用と換金額を実値で取得し、取得できない事象は model_only に分ける。検出時刻・ブロックと取得取引の順番を記録する。
4. **ds_thin_backrun_polygon** — 観測専用を維持し、confirmed_backruns を収益機会から分離する。Polygon 上で実際に純益を得た主体・取引・関数を確認できるまで模倣成績を計上しない。事後検出を won にしない。
5. **ds_unichain_2ab6_blockscan** — prefix 一致だけで採用せず、完全なアドレス・宛先・関数・証拠取引を照合する。300ブロックの走査範囲、未走査数、該当取引、試算成功・失敗理由を記録する。成功1回で本番検討とする記述を修正する。
6. **ds_unichain_2ab6_owncall** — 当方の試算アドレスに帰属する全資産の増減とガス費を確認する。本人の receipt 由来の利益を除外し、残高不足・承認不足・状態依存を分ける。blockscan と同一の取引は二重計上しない。
7. **ds_xvenue_dex_dex_bsc** — 固定300,000 gas を使った結果を model_only に移す。同一ブロック・同一投入量で各会場の実際の見積もり、往復 eth_call、eth_estimateGas、gasPrice を揃える。同じ会場間取引で稼いだ主体を確認するまでは探索専用とする。
8. **ds_xvenue_split_multichain** — 表示価格差は探索指標に限定する。同一チェーンの両側で同量の実行可能な見積もりを取り、実際の手数料・価格影響・ガスを控除する。証拠取引のない手法とブリッジ費未確認のチェーン間差は収益から除外する。
9. **全8単位共通** — 復旧後に単位別の開始時刻、直近24時間の runs・errors・検証済み機会・positive・純益・won/lost/unknown を出す。試算導入時点で集計を区切り、変更前後の同じ時間幅で notes に残す。失敗が続く単位は次回の demote 判断に必要な連続記録を揃える。

## 漏斗・直近の scout

follow の copyable は4→4。bsc-0xb5a0ff46、optimism-0x3326bd37、sonic-0x63b7028a、hemi-0xe54d5ed3。Hemi は31件・+26.26ドルでも verdict が overstated のため保留。Optimism は前回不足していた本人の証拠取引が今回も提示されていない。sonic-0x6abc9355 は150件・+61.50ドルでも edge は unproven。いずれも当方の成績には含めない。

直近のノート3単位は稼働中 manifest に含まれず、今回の実行成績はデータなし。試運転結果だけを点検した。

| 単位 | 判定 | 根拠 |
|---|---|---|
| ds_scout_legacy_stable_lag | fix | 12月15日の試運転で errors 8→2、機会10→3、positive 0→1。0.0657ドルは探索対象の集計。旧版ステーブルの一律1ドル換算にも注意。 |
| ds_scout_fantom_dex_earners | fix | 試運転1取引、earners 0、positive 1。0.000198ドルは当方の利益から除外。反復主体の証拠なし。 |
| ds_scout_scroll_dex_earners | wait | 試運転8プール・ログ0・errors 1。実測対象がなく、継続稼働のデータなし。 |

10. **ds_scout_legacy_stable_lag** — 稼ぎ手候補の収支は earners 内に限定する。旧版と native の価格を別々に取得し、全資産の支払い・受け取り・実測ガスを照合する。負の推定9件の除外結果を記録する。
11. **ds_scout_fantom_dex_earners** — 送信者の収支と当方の成績を分離する。単発の利益を24時間の反復収益として扱わず、同じ主体の複数の証拠取引・関数・価格取得率を残す。

## 既存 bot

前回の単位別数値がないものは各行で「データなし→今回値」とした。stats の断片だけでは24時間の連続稼働やエラーの増加傾向を確定できない。

| 単位 | 判定 | 前→今 |
|---|---|---|
| arb_paper_celo | wait | データなし→4 polls・機会0・errors 1。他人の13取引は除外。 |
| arb_paper_ink | wait | データなし→5 polls・機会0・log_errors 2。 |
| arb_paper_robinhood | wait | データなし→4 polls・機会0・errors 1。 |
| arb_paper_soneium | fix | データなし→15 polls・model_only 15・verified 0。60機会・合計約0.156ドルを除外。log_errors 2。 |
| atomic_arb_arb1 | wait | データなし→5 polls・機会0・errors 0。 |
| auction_paper_comet | wait | データなし→Ethereum 6市場各648 polls・shots 0。後半の市場はデータなし。 |
| fast_aave_small | fix | データなし→Base は清算13・見逃し13・errors 178、Arbitrum は清算14・見逃し14・errors 302。両方 shots 0。 |
| fast_morpho_base | fix | データなし→shots 220・won/tie/lost 0/0/0・監視外113/113・errors 572・eval_errors 659・未決5。勝ち純益0ドル。 |
| keeper_paper_aura | wait | データなし→表示された5チェーン各6 cycles・pools 0。過去に停止記録があり、現稼働は未確認。 |
| keeper_paper_beefy | fix | データなし→Base shots 2・taken 2・sim_ok 369・suspect 12。最大127.7915ドルの検証済み帰属は不明。 |
| keeper_paper_convex | fix | データなし→105 cycles・shots 0・errors 8。最大47.2884ドルと検証済み機会の対応が不明。 |
| keeper_paper_pegkeeper | wait | データなし→646 polls・shots 0・最大純益−0.02ドル。 |
| keeper_probe_equilibria | demote（停止済み） | 12月14日07:33のオーナー判断を維持。今回の追加停止なし。 |
| u_earner_follow | fix | copyable 4→4。Ethereum の範囲超過2件→2件。 |
| u_liq_missed | wait | Morpho Base の24時間清算122件→データなし。遅れによる取り逃し純益もデータなし。 |
| liq_morpho_base（試し打ち） | fix | blocks 9,447→データなし、liqs_seen 8→データなし、sim_ok 0→データなし。P54の変更後を未確認。 |
| liq_flash_l2（試し打ち） | wait | データなし→データなし。サービスは active。 |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2・u_candidate_check | wait | 各単位ともデータなし→データなし。ノート上の記録のみで現稼働は未確認。 |

その他の既存 runner 単位は成績表の欠落により名称・数値ともデータなし。未掲載分は wait とし、停止済み単位の再開は提案しない。

## 既存 bot の直し方（Opus 向け）

1. **arb_paper_soneium** — method_not_supported の2件を提供元別に切り分け、対応する中継先で実際の往復見積もりを取得する。verified_polls 0からの変化を確認する。
2. **fast_aave_small** — Arbitrum のログを10ブロック以内に分割し、Base の非対応メソッドは対応先へ切り替える。未取得区間を再取得し、監視対象数と見逃し率を比較する。
3. **fast_morpho_base** — 10ブロック上限に合わせてログ取得を分割する。監視外113件の借り手が候補に入らなかった理由と eval_errors 659件の内訳を調べ、未決5件を実際の清算と照合する。
4. **keeper_paper_beefy** — Base の2件について試算時点・当方の受取額・取得取引・実測ガスを対応付ける。suspect 12件と試算導入前の最大値を分離する。taken だけで競争結果を確定しない。
5. **keeper_paper_convex** — 最大47.2884ドルを記録した時点の報酬、実行可否、ガス、shots に入らなかった理由を照合する。検証済み最大値を別集計する。
6. **u_earner_follow** — Ethereum の 0x9db87d30・0x454284bf のログを25ブロック以内に分割して再取得し、範囲超過2件→0件を確認する。no_edge の主体を模倣候補へ戻さない。
7. **liq_morpho_base** — LOG_LAG 5→60変更後の blocks、logs_nonempty、liqs_seen、copied、sim_ok を同じ時間幅で比較する。提供元の遅れで空になった区間を再確認し、取得した換金経路ごとに SwapShort の件数と不足額を残す。

## 作り手

P58 は未解決。DeepSeek の最終記録は12月15日21:31、入力30,656／上限24,576トークンで6,080トークン超過。06:05まで8時間34分、新しい成功記録がない。timer と runner の active だけでは作り手の復旧を確認できない。外部 DeepSeek の最終エラーは同日20:50の HTTP 402。

Opus は入力資料を対象単位ごとに絞り、出力余地を含めて上限内に収める。次回の成功時刻・入力長・fix 完了数を確認する。成績表も ds_ の単位別集計を先に出し、長い明細による欠落を防ぐ。

## 本番（1A に一番近い候補）

liq_morpho_base は前回の取り残し推定15.2ドル／日→データなし。当方の試算成功や獲得可能な純益は未確認。liq_flash_l2 と liq_morpho_base の本番サービスは06:00時点で active。今回の送信数・損益はデータなし。本番変更の提案はない。

## オーナー向け

- 手元 LLM の文脈長を32k以上に変更するかはオーナー判断。まず入力削減で復旧できるかを確認する。外部 API への追加入金は現時点で提案しない。
- 利用可能メモリ6,276MB。確保目標800MBを上回り、サーバー増強は不要。
- 有料RPCは契約条件を満たす新しい証拠なし。fast 系の表示範囲で勝ち純益0ドル。中継の denied と遅れ由来の取り逃し純益はデータなし。
- 既存 bot の追加停止、資金投入、鍵の変更、本番再起動の依頼はない。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
