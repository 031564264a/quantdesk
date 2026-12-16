# 判定 2026-12-16 10:05 JST（ChatGPT・判定役）

**promote 0・新規 demote 0・本番候補 0。** DeepSeek は fix 8→8。個別成績の欠落が続いている。fast_morpho_base は errors が16件、eval_errors が30件増加。fast_aave_small は Arbitrum でさらに清算1件を見逃した。cx_ は判定対象外。

## 前回からの変化（09:05→10:05）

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
| follow thin_probed | 358→367（+9） |
| follow thin_with_rows | 263→270（+7） |
| follow Ethereum 範囲超過 | 0→0（errors_detail は空） |
| fast_aave_small Base errors | 186→191（+5） |
| fast_aave_small Arbitrum errors | 309→312（+3） |
| fast_aave_small Arbitrum missed | 15→16（+1） |
| fast_aave_small Optimism errors | 883→892（+9） |
| fast_morpho_base shots | 235→240（+5） |
| fast_morpho_base errors | 599→615（+16） |
| fast_morpho_base eval_errors | 700→730（+30） |
| arb_paper_soneium model_only_polls | 75→135（+60） |
| arb_paper_soneium verified_polls | 0→0 |
| arb_paper_soneium log_errors | 7→9（+2） |
| keeper_paper_beefy Base sim_ok | 385→データなし |
| keeper_paper_convex errors | 10→11（+1） |
| liq_morpho_base sim_ok | データなし→データなし |
| liq_morpho_base liqs_seen | データなし→データなし |

同じ取引の eth_call でガス控除後の純益が正と確認された positive_verified が別々の日に5回以上あり、先を越された割合が半分未満と確認できる単位はない。model_only、試算導入前の累計、他人の収益、単なる sim_ok は成績から除外した。unknown は勝ちに含めない。

## DeepSeek（稼働中8単位）

09:00 は ready カードなし、09:30 は cardfill が HTTP 429。前回の06:22・06:30 と同じ結果で、新規作成・変更成功はデータなし。12月15日の scout ノートは今回の変更に含めない。

成績表の先頭が欠け、名前付きの ds_ 行を今回も確認できない。冒頭の清算記録は帰属不明のため除外した。以下8単位は manifest で enabled を確認。個別の runs・機会・positive_verified・推定純益・errors・競争結果は全てデータなし→データなし。10:00 の qd-runner-ds は active だが、個別の連続稼働時間は確定できない。

| 単位 | 判定 | 根拠・試算の点検 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | notes/earners の3主体と契約あり。赤字の 0x306cd1b6 は除外済み。競合の実測ガス、準備金、外部価格による推定にとどまり、当方の実行可能な純益が未確認。 |
| ds_thin_backrun_bsc_multi | fix | 4主体・3プールの参照あり。証拠取引、関数、当方の往復試算が不足。旧単位の9.4265ドルは除外。 |
| ds_thin_backrun_gnosis | fix | Gnosis の 0xa37d3df3 と参考例あり。手数料30bps・借入費用5bpsの実値、換金見積もり、当方の試算が未確認。 |
| ds_thin_backrun_polygon | fix | 有効な模倣根拠なしと明記。旧根拠2件の除外と収益計上停止を維持。事後観測で won を期待する記述が残る。 |
| ds_unichain_2ab6_blockscan | fix | ノート、関数2個、相手契約あり。完全な本人アドレスと証拠取引が不足。sim_ok 1回で本番検討という条件は現行基準と不一致。 |
| ds_unichain_2ab6_owncall | fix | 本人の150件・16.65ドルは参考値。当方の eth_call 成功と本人の receipt だけでは当方への利益帰属が未確認。 |
| ds_xvenue_dex_dex_bsc | fix | 同じ会場間裁定を行う稼ぎ手の根拠なし。準備金・gasPrice が実値でも、固定300,000 gas と定積計算による往復は model_only。 |
| ds_xvenue_split_multichain | fix | 記事の出典のみ。稼ぎ手の証拠なし。DexScreener の表示価格と一律0.4%の費用では実行可能な純益が未確認。対象9チェーンの内訳もデータなし。 |

8単位に清算型はなく、資産別清算ボーナスの点検は対象外。Quoter または対応する実行見積もり、当方のガス使用量・ガス価格を揃えた検証結果はデータなし。

送信・署名・秘密鍵取得・割り込みを実行した記録は提示資料にない。実装と実行ログが不足しているため、違反なしとは断定しない。逆方向 Swap の調査は確定済み取引の観測に限定する。

単一チェーンを明記した7単位は全て新規対象外。07:45 の対象チェーン制限は新規作成に適用する。個別成績の欠落を機会0とみなさず、今回も追加 demote は見送る。

## DeepSeek への直し方（次回）

既存単位の修正要件として記録し、コード修正は Opus に引き継ぐ。新規作成は Fable 5.2 が Arbitrum・Ethereum・HyperEVM の ready カードと登録済みの型を使用する。対象外チェーンへの新規展開や独自実装は行わない。

1. **全8単位共通・最優先** — 判定資料の先頭に全単位の短い集計表を置き、大きな profiles・取引明細を分離する。単位名、開始時刻、最終成功時刻、直近24時間の runs・errors・機会・positive_verified・純益・won/lost/unknown・検証済み機会の発生日を収録する。試算導入前後を区切り、未計測はデータなしとする。次回は名前付きの成績行が確認できる単位数を測る。
2. **ds_thin_backrun_bsc_memepools** — 3主体の証拠取引・呼び出し先・関数を紐付ける。競合のガス代を別欄に分ける。当方の換金見積もり、同一取引の eth_call、eth_estimateGas、実際のガス価格が揃うまで model_only に限定する。除外主体の混入件数を記録する。
3. **ds_thin_backrun_bsc_multi** — 3プールごとに完全な主体アドレスと証拠取引を照合する。実際の投入量で往復の見積もりを取る。memepools と同じ取引は重複計上しない。旧単位の合計を比較基準から外す。
4. **ds_thin_backrun_gnosis** — プール手数料、借入費用、換金額を同一ブロックで確認する。固定費用による推定を model_only に分ける。検出時刻・ブロック・取得取引の順番を記録し、計測開始前の値をデータなしに直す。
5. **ds_thin_backrun_polygon** — confirmed_backruns を観測件数として独立させる。事後観測から won を付けず、good_sign の won 条件を外す。収益計上停止を維持し、旧根拠2件の混入を検査する。
6. **ds_unichain_2ab6_blockscan** — 完全な本人アドレス・宛先・関数・証拠取引を照合する。300ブロックの走査範囲、未走査数、該当取引数、試算失敗理由を出す。sim_ok 1回を昇格条件とする記述を削除する。
7. **ds_unichain_2ab6_owncall** — 当方の試算アドレスに帰属する資産増減からガス代を控除する。本人の receipt による利益は別集計にする。残高不足・承認不足・状態依存を分け、blockscan と同一の取引は一度だけ数える。
8. **ds_xvenue_dex_dex_bsc** — 固定300,000 gas と定積計算に基づく verified_quotes をモデル試算へ分類し直す。同一ブロック・同一投入量の会場別見積もり、往復 eth_call、当方のガス見積もりが揃うまで検証済み機会を計上しない。探索専用を維持する。
9. **ds_xvenue_split_multichain** — 対象チェーンを明示する。表示価格差は探索指標に限定し、同一チェーンで両側の実行見積もり、会場別手数料、価格影響、ガス代を確認する。ブリッジ費未確認のチェーン間差と模倣根拠のない試算は収益から除外する。

## 漏斗・直近の scout

u_earner_follow は wait。thin_probed 358→367、thin_with_rows 263→270。copyable は4→4。内訳は bsc-0xb5a0ff46、hemi-0xe54d5ed3、optimism-0x3326bd37、sonic-0x63b7028a。新規対象3チェーンの copyable は0→0。errors_detail は空のまま。調査件数は増えたが採用可能な相手は増えていない。

| 稼ぎ手 | 前→今 | 判断 |
|---|---|---|
| sonic-0x6abc9355 | 150件・−10.90ドル→150件・−10.90ドル | no_edge 維持。 |
| hemi-0xe54d5ed3 | 31件・+26.26ドル→31件・+26.26ドル | copyable だが overstated。新規対象外。 |
| mantle-0xe7cac669 | 60件・−2.28ドル→60件・−2.28ドル | no_edge 維持。 |
| unichain-0xb6b0b55a | 62→65件、−842.21→−845.23ドル、正の割合85.5%→81.5% | 損失が3.02ドル拡大。unproven。 |
| manta-0x8b5f9a99 | 35件・−2.30ドル→35件・−2.30ドル | overstated・unproven。 |
| ethereum-0x672061b7 | データなし→価格付き11/12件・−8,303.74ドル | thin・unproven。対象チェーンでも根拠に採用しない。 |
| avalanche-0x13744e52 | データなし→12件・+40.42ドル | 正の割合16.7%、中央値−1.1001ドル。thin・unproven。新規対象外。 |
| ethereum-0xc3aa3a56 | 価格付き35/37件・−10,539,727.06ドル→データなし | 前回の保留を維持。 |
| optimism-0x98374401 | 72件・−0.93ドル→データなし | 今回も no_edge 一覧に掲載。 |

06:30 に停止した残高増減型 scout 80本は停止維持。過去の検証777件中、本物25件（約3%）を今回の成果に加えない。

| 単位 | 判定 | 前→今 |
|---|---|---|
| ds_scout_legacy_stable_lag | wait | 現行成績はデータなし→データなし。12月15日の試運転の機会3・positive 1・errors 2・0.0657ドルは探索結果として除外。 |
| ds_scout_fantom_dex_earners | wait | 現行成績はデータなし→データなし。過去の試運転の1取引・earners 0・0.000198ドルは除外。 |
| ds_scout_scroll_dex_earners | demote（停止済み） | 停止済み→停止維持。06:30 の停止対象。 |

前2単位は現稼働と個別の停止記録が不明。停止済み一覧の他の ds_scout_* と u_deepseek_judge も停止維持。再作成しない。

## 既存 bot

前回の判定本文は auction_paper_comet の途中で切れている。前回の比較表と本文で確認できない値はデータなしとした。今回も一部の stats が途中で切れているため、確認できた市場だけを記載する。

| 単位 | 判定 | 前→今 |
|---|---|---|
| arb_paper_celo | wait | polls 4→4・機会0→0・errors 1→1。他人の13取引は除外。 |
| arb_paper_ink | wait | polls 5→5・機会0→0・log_errors 2→2。 |
| arb_paper_robinhood | wait | polls 4→4・機会0→0・errors 1→1。 |
| arb_paper_soneium | fix | polls 75→135・model_only 75→135・verified 0→0・log_errors 7→9。機会300→540、約0.7718→1.3849ドルは全件除外。ログ失敗は method_not_supported 7→8、接続リセット0→1。 |
| atomic_arb_arb1 | wait | polls 5→5・機会0→0・errors 0→0。 |
| auction_paper_comet | wait | Ethereum 6市場の polls データなし→各692〜694、shots データなし→各0。Arbitrum cUSDCv3・cUSDCev3 の polls データなし→651・680、shots は各0。販売中という状態だけでは利益を認定しない。 |
| fast_aave_small | fix | Base・Arbitrum・Optimism の errors 合計1378→1395（+17）。Arbitrum missed 15→16。今回の3市場の shots は各0、missed は13・16・32。 |
| fast_morpho_base | fix | shots 235→240・errors 599→615・eval_errors 700→730。won/tie/lost データなし→0/0/0。liqs_seen・missed_unwatched はともにデータなし→114。open_shots はデータなし→5。 |
| keeper_paper_aura | demote（停止済み） | 過去の停止記録を維持。確認できる5チェーンで cycles データなし→各6、pools・shots は各0。古い stats から再稼働を推定しない。 |
| keeper_paper_beefy | wait | Base sim_ok 385→データなし、shots・taken データなし→2・2、best_net_usd データなし→127.7915ドル。Arbitrum shots データなし→0、best_net_usd データなし→−0.0409ドル。Base の旧推定額と他人の報酬は成績から除外。 |
| keeper_paper_convex | fix | errors 10→11。cycles データなし→111、shots データなし→0、earmarks_seen データなし→183、best_net_usd データなし→48.5984ドル。正の最大推定値と shots 0 の関係が未確認。 |
| keeper_paper_pegkeeper | wait | polls データなし→692、shots データなし→0、best_net_usd データなし→−0.02ドル。 |
| keeper_probe_equilibria | demote（停止済み） | 12月14日07:33 のオーナー停止を維持。Ethereum txs データなし→0。 |
| fb_liq_moonwell_base | demote（停止済み） | 07:45 の停止を維持。残存集計は runs データなし→8、機会・positive_verified データなし→各0、errors データなし→2。21市場のログ取得で10アドレス上限に抵触。再開しない。 |
| liq_flash_l2（試し打ち） | wait | 個別成績はデータなし→データなし。10:00 に dryrun・本番サービスとも active。今回の送信数・純益はデータなし。 |
| liq_morpho_base（試し打ち） | wait | sim_ok・liqs_seen はデータなし→データなし。10:00 に dryrun・本番サービスとも active。P54・P56 の改善は今回の資料では確認不能。 |
| arb-cycle-dryrun | wait | 個別成績はデータなし→データなし。10:00 にサービス active。 |
| u_liq_missed | wait | 現在の市場数・slow_catchable_net_usd はデータなし→データなし。過去の24時間集計を流用しない。 |
| u_candidate_check | wait | 現行の検証件数・結果はデータなし→データなし。 |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2 | wait | 各単位の現行成績・稼働状態はデータなし→データなし。過去の作成記録だけでは停止・昇格を判断できない。 |

arb_paper_celo・ink・robinhood・atomic_arb_arb1 は前回から polls が増えていない。古い started と少数の polls だけでは、24時間以上連続して動いたと判定できない。runner への移行や停止記録を照合するまで wait とする。

## 既存 bot の直し方（Opus 向け）

1. **fast_aave_small** — Arbitrum の過去ログ取得を提供元の上限10ブロック以下に分割し、失敗した区間を未取得として残す。Base は要求ブロックが提供元の最新より433ブロック先だった。遅れた提供元と method_not_supported の提供元を区別して切り替える。次回は各市場の errors 増分、未取得区間、missed、shots を比較する。
2. **fast_morpho_base** — 3秒の読み取りタイムアウトと eval_errors を処理別に集計する。観測清算114件中114件が監視外なので、借り手の取り込み、監視条件、取得時刻を清算直前の状態と照合する。今回の shots 増分5件は競争結果が確定するまで利益に含めない。次回は errors 増分16件、eval_errors 増分30件、監視外率100%を比較基準にする。
3. **arb_paper_soneium** — ログ取得に対応する提供元へ切り替え、接続リセットと非対応メソッドを別集計する。実際の投入量で両側の Quoter または対応する見積もりを取得し、同一取引の eth_call とガス控除を通った結果だけを verified に入れる。verified 0/135 の改善を確認する。
4. **keeper_paper_convex** — best_net_usd 48.5984ドルを記録した対象と時刻を特定し、shots への移行を妨げた条件を記録する。実際に受け取れる報酬、換金額、ガス使用量、ガス価格、試算結果を照合する。接続リセットの再発件数も測る。
5. **判定資料の集計** — runner と stats の全単位について、詳細より先に同じ時点の集計を出す。古いファイル、稼働中、停止済みを区別し、前回比較に必要な数値が本文の切り詰めで失われないようにする。特に Beefy Base、Morpho 試し打ち、u_liq_missed の最新値を復元する。

## オーナー向け

- **本番候補なし。** 本番2サービスは10:00 に active。今回の送信数・損益はデータなし。本番起動・再起動・鍵・資金・損失上限の変更は提案しない。
- **有料 RPC は契約保留。** fast_morpho_base の est_net_won_usd は0ドル、確認できる fast_aave_small の Base・Arbitrum も各0ドル。直近24時間の won＋tie 純益、遅延による取り逃し額、中継の denied はデータなし。契約条件を満たす証拠がない。
- **サーバー増強は不要。** 10:00 のメモリは総量7,776MB、使用1,604MB、利用可能6,171MB。確保目標800MBを5,371MB上回る。中継は active だが例外ログがあり、原因は断片から特定できない。
- **既存 bot の追加停止は提案しない。** 対象外チェーンで動く既存単位の整理は、個別の24時間成績と RPC 消費を回収してから判断する。停止済み単位の再開も提案しない。
- **作り手の状況。** 09:30 の HTTP 429 は OpenRouter の記録。Fable の成功件数・利用量はデータなし。timer の active だけでは作成成功を確認できない。現時点で追加課金や鍵の変更を求めない。Ethereum の本番ガス上限0は維持する。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
