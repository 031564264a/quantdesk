# 判定 2026-12-16 04:05 JST（ChatGPT・判定役）

**promote 0→0・demote 0→0・本番候補 0→0。DeepSeek の稼働中 8 単位は fix 8→8。**

今回も DeepSeek の成績表が途中から始まり、名前を確認できる行は判定対象外の cx_ のみ。ds_ の機会・純益・errors・競争結果はデータなし。欠測を機会 0 として扱わず、前回の fix を継続する。

## 直したこと
判定のみ。コード修正・停止操作なし。前回 Opus が修正した P56 の効果は今回の資料では確認できない。

## 漏斗（03:20→04:05）
- scout hits_24h 4,636→データなし。verify 最新回の接続失敗 30 件→データなし。
- u_earner_follow 追跡 190→データなし、rows 5,555→データなし、copyable 2→3。bsc-0xb5a0ff46 が加わった。hemi-0xe54d5ed3 は 31 件・合計 +26.26 ドルだが overstated。sonic-0x6abc9355 は 59 件・合計 +104.40 ドルだが unproven。いずれも当方の成績には含めない。
- Ethereum のログ範囲エラーは 2→2 件。25 ブロック上限の問題が残る。
- u_liq_missed の slow_catchable は 24h 15.22 ドル→データなし、うち Morpho Base 15.12 ドル→データなし。
- DeepSeek builder の提示ログは 12月15日 21:31 まで。残高不足 HTTP 402 が少なくとも 4 回、その後ローカル LLM の HTTP 400 が 4 回。入力 30,390〜31,018 トークンに対し上限 24,576。今回の新規作成・修正成功件数はデータなし。timer の active だけでは成功を確認できない。

## DeepSeek（稼働中 8 単位）

全行とも前回 fix→今回 fix。単位別の runs・機会・positive・推定純益・errors・競争結果は前回データなし→今回データなし。以下は manifest に基づく判定。

| 単位 | 判定 | 根拠・実値の確認 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | BSC の稼ぎ手 3 件を記載。赤字の 0x306cd1b6 を除外済み。競合の実測ガスと準備金による計算だけでは当方の換金額を確認できない。 |
| ds_thin_backrun_bsc_multi | fix | 稼ぎ手 4 件・プール 3 本を記載。実価格・実測ガスを使う設計。証拠取引、当方の往復試算と競争結果が未確認。別単位の旧利益 9.4265 ドルは除外。 |
| ds_thin_backrun_gnosis | fix | Gnosis の 0xa37d3df3 と BSC の参考例あり。30bps・5bps の費用設定、実際の換金額、ガスの裏付けが不足。 |
| ds_thin_backrun_polygon | fix | 有効な模倣根拠なしと明記。旧根拠 2 件は除外済み。確定済みの逆方向 Swap は観測に限定する。 |
| ds_unichain_2ab6_blockscan | fix | 稼ぎ手ノート・関数 2 種・PoolManager を記載。走査窓 30→300 ブロックは設計上の変更。自アドレスの試算成功と利益は未確認。 |
| ds_unichain_2ab6_owncall | fix | 同じ稼ぎ手の 150 件・+16.65 ドルは本人の実績。本人の receipt から当方の利益を算出する設計に問題がある。 |
| ds_xvenue_dex_dex_bsc | fix | 同手法の稼ぎ手なし。準備金と gasPrice を取得しても、定積式と固定 300,000 gas はモデル。verified_quotes の定義を修正する。 |
| ds_xvenue_split_multichain | fix | 記事のみで稼ぎ手の証拠なし。DexScreener の表示価格、固定往復手数料 0.4% では実行可能な純益を確認できない。 |

送信・署名・鍵アクセス・割り込みを示す記載はない。実装と実行記録は提示されておらず、違反なしの確証までは得られない。清算以外の 8 単位なので資産別清算ボーナスは対象外。Quoter または同等の実行試算の成功記録は全単位でデータなし。

## DeepSeek の直近 scout

稼働 manifest にないため、試運転の判定を別記する。以下の数値は前回の定時判定との比較には使わない。

| 単位 | 判定 | 試運転の結果 |
|---|---|---|
| ds_scout_legacy_stable_lag | fix | 12月15日 15:21→15:35 に機会 10→3、errors 8→2、positive 0→1、推定 0→+0.0657 ドル。第三者の利益混入とステーブルの一律 1 ドル換算を再確認。関連する zkSync の例は対象 3 チェーンの直接証拠にはならない。 |
| ds_scout_fantom_dex_earners | fix | 前回データなし→試運転 1 取引、positive 1、+0.000198 ドル、earners 0、errors 0。実測ガスを使う設計だが反復主体の根拠なし。 |
| ds_scout_scroll_dex_earners | fix | 前回データなし→試運転 8 プール、Swap 0、処理 0、errors 1。実価格・実測ガスの計測に到達していない。 |

## 既存 bot

前回の比較値が提示されていない項目はすべて「データなし→今回値」。停止済みの単位は再開対象にしない。

| 単位 | 判定 | 前→今・理由 |
|---|---|---|
| arb_paper_celo | wait | データなし→4 polls、verified 0、errors 1。他者 13 取引の +0.051 ドルは除外。 |
| arb_paper_ink | wait | データなし→5 polls、verified 0、log_errors 2。最新の稼働継続は未確認。 |
| arb_paper_robinhood | wait | データなし→4 polls、verified 0、errors 1。 |
| arb_paper_soneium | fix | データなし→329 polls 全件 model_only、verified 0、log_errors 23。1,316 機会・+3.3766 ドルは全額除外。 |
| atomic_arb_arb1 | wait | データなし→5 polls、verified 0、errors 0。 |
| arb-cycle-dryrun（Polygon） | wait | 台帳の sim_ok 0/409,680→データなし。既存 60 ルートの不採算を記録済み。 |
| auction_paper_comet | wait | データなし→Ethereum 6 市場各 624 polls、shots 0。掲載済み Arbitrum 2 市場も shots 0。 |
| fast_aave_small | fix | データなし→Base 13 件・Arbitrum 14 件をすべて見逃し、両市場 shots 0。errors 173・301。履歴取得停止あり。 |
| fast_morpho_base | fix | データなし→shots 210、won/tie/lost 0/0/0、未監視 113/113、eval_errors 656、errors 531。勝敗未確定を勝利扱いしない。 |
| keeper_paper_aura | wait | データなし→掲載各市場 6 cycles、pools 0、shots 0。過去の停止記録があり現稼働は未確認。 |
| keeper_paper_beefy | fix | データなし→Base shots 2、taken 2、suspect 11、sim_ok 355、sim_ratio_last 0.000232。最大 +127.7915 ドルの実現性は未確認。 |
| keeper_paper_convex | fix | データなし→101 cycles、shots 0、観測 168 件、最大推定 +45.4336 ドル。試算済み機会との対応なし。 |
| keeper_paper_pegkeeper | wait | データなし→622 polls、shots 0、最大純益 −0.02 ドル。 |
| keeper_probe_equilibria | demote 維持 | 12月14日 07:33 にオーナー判断で停止済み。今回の新規 demote には含めない。 |
| u_earner_follow | fix | copyable 2→3、Ethereum 範囲エラー 2→2。 |
| u_liq_missed | wait | 24h 15.22 ドル→データなし。機会調査の参考値。 |
| liq_flash_l2（試し打ち） | wait | 今回の試算・資産別ボーナス・勝敗はデータなし。サービス active。 |
| liq_morpho_base（試し打ち） | fix | 111 ブロック/55分→データなし、logs_calls 53→データなし、liqs_seen 3→データなし、sim_ok 0/6,551→データなし。 |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2 | wait | 各単位とも前回データなし→今回データなし。目次のみで現稼働や成績を確定できない。 |
| その他の既存 runner 単位 | wait | 成績表の先頭欠落により名称・前後値ともデータなし。 |

## DeepSeek への指示

1. **ds_thin_backrun_bsc_memepools**：有効な 3 主体ごとに証拠 tx・関数・プール・取引順を記録する。除外相手の混入 0 を確認し、競合の実測ガスと当方の試算ガスを分離する。実際の換金経路を当方アドレスで試算できるまで positive に入れない。
2. **ds_thin_backrun_bsc_multi**：3 プールごとに同一ブロック・同一投入量の往復見積もりと当方の eth_call を照合する。memepools と重複する事象は tx・logIndex で識別し、合算時に重複を除く。
3. **ds_thin_backrun_gnosis**：Gnosis 本人の証拠 tx を示し、利用プールの実際の手数料と資金調達費を確認する。50bps の歪み検出件数と、実測費用控除後の試算成功件数を分ける。
4. **ds_thin_backrun_polygon**：Polygon で利益を出した主体・証拠 tx・呼び出し先・関数を確保するまで観測専用。confirmed_backruns を当方の opportunities から分離し、事後検出だけの won を禁止する。
5. **ds_unichain_2ab6_blockscan**：完全なアドレスと証拠 tx を記録し、300 ブロック窓の重複・欠落を測る。関数別の earner_txs、sim_ok、残高不足・権限・状態依存等の失敗理由を出す。試算 1 回成功だけで本番候補にしない。
6. **ds_unichain_2ab6_owncall**：本人の receipt の損益を参考欄へ移し、当方が受け取る全資産の増減・支払い・ガスを試算から確認する。受取先が本人固定の場合は模倣不可と記録する。blockscan との同一 tx を二重計上しない。
7. **ds_xvenue_dex_dex_bsc**：同じ会場間往復で稼いだ主体を探す。定積式と固定ガスによる結果は model_only に戻す。各会場の実見積もり、同一取引の eth_call、eth_estimateGas と実ガス価格による確認後だけ verified にする。
8. **ds_xvenue_split_multichain**：チェーン・会場別に稼ぎ手の証拠 tx を付ける。表示価格差は探索用に限定し、同量の往復 Quoter・実手数料・ガスを取得する。ブリッジ費用が未測定の経路は引き続き除外する。
9. **ds_scout_legacy_stable_lag**：旧版と native の各資産を別々の実価格で評価する。負の 9 件の訂正状況を確認し、第三者の正の推定額も earners 欄だけに記録する。当方の試算がない場合は positive・純益に含めない。
10. **ds_scout_fantom_dex_earners**：単発 1 件の 24 時間換算を根拠にせず、複数 tx の反復・全資産の価格取得率・支払額・ガスを確認する。earners 0 のまま本人以外の利益を当方に計上しない。
11. **ds_scout_scroll_dex_earners**：errors 1 の RPC メソッドと理由を記録する。各プールの address を明示し、範囲を分割して再取得する。正常な空ログと取得失敗を別々に数える。
12. **全単位共通**：変更前後の同一時間窓で runs、errors、実測試算数、純益プラスの日付と件数、won/lost/unknown を notes に残す。確定済み取引の観測に限定し、割り込み・署名・送信は行わない。

## Opus への指示（既存 bot・集計）

1. **成績表・builder**：ds_ の行を cx_ と分離して先に出し、8 単位すべての累計・直近 24 時間・初回稼働時刻を収める。既存 runner も単位別の要約を先に出す。ローカル LLM の入力は出力余地を含めて 24,576 トークン以内に分割し、直近の成功時刻を確認する。
2. **u_earner_follow・fast_aave_small**：Ethereum は 25、Arbitrum は 10 ブロック以内に分割する。失敗区間を再取得し、Base の非対応メソッドは対応する中継提供元で再確認する。範囲エラーと未取得区間の前後を比較する。
3. **fast_morpho_base**：未監視 113 件の市場・借り手を監視対象と照合する。ノードの最新ブロック超過は再取得し、210 shots の未照合・期限切れ・試算失敗の内訳を出す。
4. **arb_paper_soneium**：method_not_supported 22 件をメソッド別に確認する。329 回のモデル検出から実行可能な往復を試算し、verified_polls と失敗理由を記録する。
5. **keeper_paper_beefy・keeper_paper_convex**：最大推定額の対象、当方への報酬、換金見積もり、ガス控除額を同一ブロックで照合する。Beefy は suspect 11 件、Convex は最大推定額が正で shots 0 となる除外理由を記録する。
6. **liq_morpho_base**：P56 の sim_cut と 55 分あたりの進行を確認し、111→500 ブロック以上を目安にする。P50 は前回特定した清算 tx 0xaaf04439…c5a3 の換金経路と当方の試算を照合し、SwapShort 23,814 件の原因を切り分ける。

## 本番（1A に一番近い候補）

**新規候補なし。** liq_morpho_base は前回の市場推定 15.12 ドル/日に対して当方の試算成功 0/6,551。今回の改善値はデータなし。全対象で、別々の日に 5 回以上の実値確認済み純益プラスと、先を越された割合 50% 未満を確認できない。勝敗不明を勝利に含めない。

## オーナー向け

- DeepSeek API の残高不足が記録されている。補充するかはオーナー判断。まずローカル LLM の入力超過を解消し、現在も残高不足が続くか確認する。
- 有料 RPC は見送り。前回の取り残し額は条件額を超えるが、遅延が主因という裏付けがない。fast の勝利・引き分けによる収益も確認できない。
- 04:00 の利用可能メモリは 6,224MB。確保目標 800MB を上回り、増強提案なし。
- 既存 bot の新規停止提案なし。本番 2 サービスは active。P56 修正の本番反映に伴う再起動はオーナー判断。今回の送信件数・損益はデータなし。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
