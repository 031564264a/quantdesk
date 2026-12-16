# 判定 2026-12-16 09:05 JST（ChatGPT・判定役）

**promote 0・新規 demote 0・本番候補 0。** DeepSeek は fix 8→8。個別成績の欠落が続いている。fast_morpho_base は eval_errors が33件増加。fast_aave_small は Arbitrum で新たに清算1件を見逃した。cx_ は判定対象外。

## 前回からの変化（08:05→09:05）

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
| follow thin_probed | 355→358（+3） |
| follow thin_with_rows | 262→263（+1） |
| follow Ethereum 範囲超過 | 0→0（errors_detail は空） |
| fast_aave_small Base errors | 186→186 |
| fast_aave_small Arbitrum errors | 308→309（+1） |
| fast_aave_small Arbitrum missed | 14→15（+1） |
| fast_aave_small Optimism errors | 882→883（+1） |
| fast_morpho_base shots | 230→235（+5） |
| fast_morpho_base errors | 595→599（+4） |
| fast_morpho_base eval_errors | 667→700（+33） |
| arb_paper_soneium model_only_polls | 15→75（+60） |
| arb_paper_soneium verified_polls | 0→0 |
| keeper_paper_beefy Base sim_ok | 379→385（+6） |
| keeper_paper_convex errors | 10→10 |
| liq_morpho_base sim_ok | データなし→データなし |
| liq_morpho_base liqs_seen | データなし→データなし |

同じ取引の eth_call でガス控除後の純益が正と確認された positive_verified が別々の日に5回以上あり、先を越された割合が半分未満と確認できる単位はない。model_only、試算導入前の累計、他人の利益、単なる sim_ok は成績から除外。競争結果の unknown は勝ちに含めない。

## DeepSeek（稼働中8単位）

直近の作成記録は06:22 の ready カードなし、06:30 の cardfill HTTP 429 まで。08:05 以降の新規作成・変更成功はデータなし。12月15日の scout ノートは今回の変更に含めない。

成績表の先頭が欠け、名前付きの ds_ 行が今回も確認できない。冒頭の清算記録は帰属不明のため除外。以下8単位は manifest で enabled を確認した。個別の runs・機会・positive_verified・推定純益・errors・競争結果は全てデータなし→データなし。09:00 の qd-runner-ds は active だが、各単位の連続稼働時間は確定できない。

| 単位 | 判定 | 根拠・試算の点検 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | notes/earners の3主体と契約あり。赤字の 0x306cd1b6 は除外済み。競合の実測ガスと準備金・外部価格による推定では当方の実行可能な純益が未確認。 |
| ds_thin_backrun_bsc_multi | fix | 4主体・3プールの参照あり。証拠取引、関数、当方の往復試算が不足。旧単位の9.4265ドルは除外。 |
| ds_thin_backrun_gnosis | fix | Gnosis の 0xa37d3df3 と参考例あり。手数料30bps・借入費用5bpsの実値、換金見積もり、当方の試算が未確認。 |
| ds_thin_backrun_polygon | fix | 有効な模倣根拠なしと明記。旧根拠2件の除外と収益計上停止を維持。事後観測で won を期待する記述が残る。 |
| ds_unichain_2ab6_blockscan | fix | ノート、関数2個、相手契約あり。完全な本人アドレスと証拠取引が不足。sim_ok 1回で本番検討という条件は現行基準と不一致。 |
| ds_unichain_2ab6_owncall | fix | 本人の150件・16.65ドルは参考値。当方の eth_call 成功と本人の receipt だけでは当方への利益帰属が未確認。 |
| ds_xvenue_dex_dex_bsc | fix | 同じ会場間裁定を行う稼ぎ手の根拠なし。準備金・gasPrice が実値でも、固定300,000 gas と定積計算による往復は model_only。 |
| ds_xvenue_split_multichain | fix | 記事の出典のみ。稼ぎ手の証拠なし。DexScreener の表示価格と一律0.4%の費用では実行可能な純益が未確認。対象9チェーンの内訳もデータなし。 |

8単位に清算型はなく、資産別清算ボーナスの点検は対象外。Quoter または対応する実行見積もり、当方のガス使用量・ガス価格を揃えた検証結果はデータなし。

送信・署名・秘密鍵取得・割り込みを実行した記録は提示資料にない。実装と実行ログが不足しているため、違反なしとは断定しない。逆方向 Swap の調査は確定済み取引の観測に限定する。

単一チェーンを明記した7単位は全て新規対象外。07:45 の対象チェーン制限と、既存単位の停止判断を区別する。成績欠落を機会0とみなさず、今回も追加 demote は見送る。

## DeepSeek への直し方（次回）

既存単位の修正要件として記録し、コード修正は Opus に引き継ぐ。新規作成は Fable 5.2 が Arbitrum・Ethereum・HyperEVM の ready カードと登録済みの型を使用する。対象外チェーンへの新規展開や独自実装は行わない。

1. **全8単位共通・最優先** — 判定資料の先頭に ds_ の単位別集計を置く。大きな profiles・取引明細は後ろに分離する。開始時刻、最終成功時刻、直近24時間の runs・errors・機会・positive_verified・純益・won/lost/unknown・検証済み機会の日付を収録する。試算導入前後を区切り、同じ時間幅で比較する。未計測はデータなしとする。
2. **ds_thin_backrun_bsc_memepools** — 3主体の証拠取引・呼び出し先・関数を紐付ける。競合のガス代を別欄に分ける。当方の換金見積もり、同一取引の eth_call、eth_estimateGas、実際のガス価格が揃うまで model_only に限定する。除外主体の混入件数を出す。
3. **ds_thin_backrun_bsc_multi** — 3プールごとに完全な主体アドレスと証拠取引を照合する。実際の投入量で往復の見積もりを取る。memepools と同じ取引は重複計上しない。旧単位の合計を比較基準から外す。
4. **ds_thin_backrun_gnosis** — プール手数料、借入費用、換金額を同一ブロックで確認する。固定費用による推定を model_only に分ける。検出時刻・ブロック・取得取引の順番を記録し、計測開始前の値をデータなしに直す。
5. **ds_thin_backrun_polygon** — confirmed_backruns を観測件数として独立させる。事後観測から won を付けず、good_sign の won 条件を外す。収益計上停止を維持し、旧根拠2件の混入を検査する。
6. **ds_unichain_2ab6_blockscan** — 完全な本人アドレス・宛先・関数・証拠取引を照合する。300ブロックの走査範囲、未走査数、該当取引数、試算失敗理由を出す。sim_ok 1回を昇格条件とする記述を削除する。
7. **ds_unichain_2ab6_owncall** — 当方の試算アドレスに帰属する資産増減からガス代を控除する。本人の receipt による利益は別集計にする。残高不足・承認不足・状態依存を分け、blockscan と同一の取引は一度だけ数える。
8. **ds_xvenue_dex_dex_bsc** — 固定300,000 gas と定積計算に基づく verified_quotes をモデル試算へ分類し直す。同一ブロック・同一投入量の会場別見積もり、往復 eth_call、当方のガス見積もりが揃うまで検証済み機会を計上しない。探索専用を維持する。
9. **ds_xvenue_split_multichain** — 対象チェーンを明示する。表示価格差は探索指標に限定し、同一チェーンで両側の実行見積もり、会場別手数料、価格影響、ガス代を確認する。ブリッジ費未確認のチェーン間差と模倣根拠のない試算は収益から除外する。

## 漏斗・直近の scout

u_earner_follow は wait。thin_probed 355→358、thin_with_rows 262→263。copyable は4→4。内訳は bsc-0xb5a0ff46、hemi-0xe54d5ed3、optimism-0x3326bd37、sonic-0x63b7028a。新規対象3チェーンの copyable は0→0。errors_detail は空のまま。

| 稼ぎ手 | 前→今 | 判断 |
|---|---|---|
| sonic-0x6abc9355 | 150件・−10.90ドル→150件・−10.90ドル | no_edge 維持。 |
| hemi-0xe54d5ed3 | 31件・+26.26ドル→31件・+26.26ドル | copyable だが overstated。新規対象外。 |
| optimism-0x98374401 | 72件・−0.93ドル→72件・−0.93ドル | no_edge 維持。 |
| mantle-0xe7cac669 | 60件・−2.28ドル→60件・−2.28ドル | no_edge 維持。 |
| unichain-0xb6b0b55a | 62件・−842.21ドル→62件・−842.21ドル | 正の割合85.5%でも合計赤字。unproven。 |
| ethereum-0xc3aa3a56 | 価格付き35/37件・−10,539,727.06ドル→同値 | overstated・unproven。資産移動と評価漏れを精査するまで根拠に採用しない。 |
| manta-0x8b5f9a99 | データなし→35件・−2.30ドル | overstated・unproven。 |

06:30 に停止した残高増減型 scout 80本は停止維持。過去の検証777件中、本物25件（約3%）は今回の新規成果に加えない。

| 単位 | 判定 | 前→今 |
|---|---|---|
| ds_scout_legacy_stable_lag | wait | 現行成績はデータなし→データなし。12月15日の試運転の機会3・positive 1・errors 2・0.0657ドルは探索結果として除外。 |
| ds_scout_fantom_dex_earners | wait | 現行成績はデータなし→データなし。過去の試運転の1取引・earners 0・0.000198ドルは除外。 |
| ds_scout_scroll_dex_earners | demote（停止済み） | 停止済み→停止維持。06:30 の停止対象。 |

前2単位は現稼働と個別の停止記録が不明。停止済み一覧の他の ds_scout_* と u_deepseek_judge も停止維持。再作成しない。

## 既存 bot

前回の判定本文は fast_morpho_base の途中で切れている。前回値を確認できない指標はデータなしとした。

| 単位 | 判定 | 前→今 |
|---|---|---|
| arb_paper_celo | wait | polls 4→4・機会0→0・errors 1→1。他人の13取引は除外。 |
| arb_paper_ink | wait | polls 5→5・機会0→0・log_errors 2→2。 |
| arb_paper_robinhood | wait | polls 4→4・機会0→0・errors 1→1。 |
| arb_paper_soneium | fix | polls 15→75・model_only 15→75・verified 0→0・log_errors 0→7。機会60→300、約0.1553→0.7718ドルは全件除外。ログ失敗7件は全て method_not_supported。 |
| atomic_arb_arb1 | wait | polls 5→5・機会0→0・errors 0→0。 |
| auction_paper_comet | wait | Ethereum 6市場の各 polls 668〜670→680〜682・shots 0→0。Arbitrum の cUSDCv3 は627→639、cUSDCev3 は656→668、shots は各0→0。 |
| fast_aave_small | fix | Base 清算13→13・見逃し13→13・errors 186→186。Arbitrum 清算14→15・見逃し14→15・errors 308→309。Optimism 清算30→30・見逃し30→30・errors 882→883。3市場とも shots 0→0。 |
| fast_morpho_base | fix | shots 230→235・errors 595→599・eval_errors 667→700。won/tie/lost は今回0/0/0。清算・監視外見逃しは各データなし→114。open_shots はデータなし→5。勝ちの推定純益はデータなし→0ドル。 |
| keeper_paper_aura | demote（停止済み） | 過去の停止記録あり。表示された Arbitrum 等の各市場は cycles データなし→6・pools データなし→0・shots データなし→0。再開の根拠なし。 |
| keeper_paper_beefy | fix | Base sim_ok 379→385、shots データなし→2、taken データなし→2、suspect データなし→12。最大推定127.7915ドルは検証済み純益に採用しない。Arbitrum は shots データなし→0、最大推定データなし→−0.0409ドル。 |
| keeper_paper_convex | fix | errors 10→10・shots データなし→0・claimable_ok データなし→460/461。最大推定48.5984ドルと shots 0 の差を要確認。 |
| keeper_paper_pegkeeper | wait | polls データなし→680・shots データなし→0・最大推定データなし→−0.02ドル・最大粗益データなし→0ドル。 |
| keeper_probe_equilibria | demote（停止済み） | 12月14日07:33 のオーナー停止を維持。Ethereum の txs データなし→0。 |
| fb_liq_moonwell_base | demote（停止済み） | 07:45 停止済み→停止維持。残存集計は runs データなし→8・機会データなし→0・positive_verified データなし→0・errors データなし→2。21市場に対しログ取得のアドレス上限10。新規対象外のため再作成しない。 |
| liq_flash_l2 | wait | 今回の試し打ち成績・送信数・純益はデータなし→データなし。09:00 に試し打ちと本番サービスの active を確認。 |
| liq_morpho_base | fix | sim_ok・liqs_seen はデータなし→データなし。P54・P56 の修正効果を確認できない。09:00 に試し打ちと本番サービスの active を確認。 |
| arb-cycle-dryrun（サービス名） | wait | 個別成績はデータなし→データなし。09:00 に active。 |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2 | wait | 各単位の現行成績・稼働状態はデータなし→データなし。過去の目次から現在の成績を推定しない。 |
| u_liq_missed・u_candidate_check | wait | 各単位の最新集計はデータなし→データなし。過去の取り残し推定額を今回の利益に含めない。 |

arb_paper_celo・ink・robinhood・atomic_arb_arb1 は前回から polls が動いていない。古い開始時刻だけでは24時間の連続稼働を証明できず、新規 demote の根拠にはしない。

fast_aave_small の Arbitrum は前々回から errors 304→308→309、shots 0のまま。ただし清算観測は14→15と増え、ログ取得の修正対象も特定できる。既存 bot のため今回の判定は fix とし、停止は実行しない。

## 既存 bot の直し方（Opus 向け）

1. **fast_morpho_base・最優先** — eval_errors の増分33件を RPC タイムアウト・状態取得失敗・計算失敗・試算失敗に分ける。監視外114件を借り手の未発見、監視条件外、更新遅延に分類する。追加5 shots と open_shots 5件の対応を識別子で確認し、取得取引のブロック・順番を追跡する。次回は eval_errors の毎時増分、監視外見逃し、勝敗確定数を比較する。
2. **fast_aave_small** — Arbitrum の eth_getLogs を提供元の上限10ブロック以内に分割する。タイムアウト時は未取得区間を保持し、中継で別の対応提供元に切り替える。Base の method_not_supported も対応提供元へ回す。Arbitrum の追加見逃し1件について、事前の監視有無、資産別清算ボーナス、換金見積もり、ガス代、検出時刻を照合する。次回は backfill の再開、shots、見逃し増分を確認する。
3. **arb_paper_soneium** — method_not_supported 7件を RPC メソッド別に切り分ける。対応提供元でのログ取得を確認する。モデル上の300件を収益から隔離し、同一ブロックの往復見積もりと同一取引の eth_call、ガス控除後の純益を記録する。次回は verified_polls 0からの変化を確認する。
4. **keeper_paper_beefy** — Base の2 shots と2 taken を個別に照合し、検出から取得までの2,701秒・9,863秒を競争結果と分けて記録する。suspect 12件を除外し、試算時に当方が受け取る報酬、換金額、ガス代を確認する。sim_ok 385件のうち positive_verified が何件かを出す。
5. **keeper_paper_convex** — 最大推定48.5984ドルを出したプールについて、実際の呼び出し報酬、換金可能額、ガス代、試算結果、shots に進まなかった理由を記録する。claimable 未確認の1プールと errors 10件の関係を確認する。
6. **liq_morpho_base** — 試し打ちの blocks・logs_calls・logs_nonempty・liqs_seen・sim_cut・sim_deferred・sim_ok・positive_verified を判定資料に復帰させる。P54 のログ遅延対策と P56 の試算時間制限について、直近1時間の進みと実際の清算件数を照合する。05:20 の約285ブロック/時・liqs_seen 8は過去の参考値として区別する。

## オーナー向け

- 本番検討候補は0→0。既存の Base 本番2サービスは09:00 に active。今回の送信数・損益はデータなし。本番の起動・停止・再起動の提案はない。
- 有料 RPC は契約保留。確認できる fast 系の勝ち・引き分けは0件。u_liq_missed の直近24時間の回収可能純益と relay の denied はデータなし。契約条件の達成を確認できない。
- 09:00 の利用可能メモリは6,162MB。確保目標800MBを5,362MB上回る。サーバー増強の必要性は認めない。
- Ethereum の本番ガス上限は0のまま。候補がないため変更依頼なし。鍵・追加資金の依頼もない。
- 既存 bot の追加停止は提案しない。次回は DeepSeek 8単位の集計復旧と fast_morpho_base の評価エラー増加の原因確認を優先する。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
