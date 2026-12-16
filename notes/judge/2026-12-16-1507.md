# 判定 2026-12-16 15:05 JST（ChatGPT・判定役）

**promote 0・新規 demote 0・本番候補 0。** DeepSeek は fix 8→8。個別成績の欠落が続いている。fast_morpho_base は errors が14件、eval_errors が28件増加し、観測した清算114件が全て監視対象外のまま。稼ぎ手の検証では Arbitrum に1件・+3.51ドルの調査候補が現れたが、当方の再現結果はデータなし。cx_ は判定対象外。

## 前回からの変化（13:05→15:05）

前回資料は13:05のため、今回は2時間差で比較する。14:05の判定はデータなし。

| 指標 | 前→今 |
|---|---|
| promote | 0→0 |
| 新規 demote | 0→0 |
| DeepSeek の fix | 8→8 |
| 名前付きの ds_ 成績行 | 0→0 |
| scout hits_24h | データなし→データなし |
| verify 最新回 plausible | データなし→データなし |
| follow 追跡数・rows | データなし→データなし |
| follow copyable | 4→3（−1） |
| follow thin_probed | 380→303（−77） |
| follow thin_with_rows | 265→182（−83） |
| follow Ethereum 範囲超過 | 0→0（errors_detail は空） |
| u_copy_replay runs | データなし→9 |
| u_copy_replay 最新回の検査数 | データなし→0 |
| fast_aave_small Base errors | 193→199（+6） |
| fast_aave_small Arbitrum errors | 315→317（+2） |
| fast_aave_small Arbitrum missed | 16→16 |
| fast_aave_small Optimism errors | 895→899（+4） |
| fast_morpho_base shots | 255→265（+10） |
| fast_morpho_base errors | 647→661（+14） |
| fast_morpho_base eval_errors | 779→807（+28） |
| fast_morpho_base missed_unwatched | 114→114 |
| arb_paper_soneium model_only_polls | 315→45（集計再開始） |
| arb_paper_soneium verified_polls | 0→0 |
| arb_paper_soneium log_errors | 28→2（集計再開始） |
| keeper_paper_beefy Base sim_ok | データなし→データなし |
| keeper_paper_convex errors | 12→13（+1） |
| liq_morpho_base sim_ok・liqs_seen | データなし→データなし |

同一取引の eth_call でガス控除後の純益が正と確認された positive_verified が別々の日に5回以上あり、先を越された割合が半分未満と確認できる単位はない。model_only、試算導入前の合計、他人の収益、単なる sim_ok は除外した。unknown は勝ちに含めず、競争結果が全て0の場合は勝率を算出しない。

14:05の稼ぎ手認定基準の変更は探索に適用する。稼ぎ手本人のプラス1件だけでは当方の promote 条件を満たさない。

## DeepSeek（稼働中8単位）

直近の作成記録は09:00の ready カードなし、09:30の cardfill HTTP 429。13:05以降の新規作成・変更成功はデータなし。12月15日の scout ノートは今回の変更に含めない。

15:00の qd-runner-ds は active。manifest で enabled の8単位を確認した。名前付きの ds_ 成績行は0→0単位。冒頭の watching 200→207、usable_profiles 2→2に相当する断片は単位名が欠けているため、同一単位の比較にも当方の成績にも使わない。

8単位それぞれの runs・機会・positive_verified・推定純益・errors・競争結果・連続稼働時間は全てデータなし→データなし。

| 単位 | 判定 | 根拠・試算の点検 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | notes/earners の3主体と契約あり。赤字の 0x306cd1b6 は除外済み。競合の実測ガス、準備金、外部価格による推定で、当方の換金結果と純益は未確認。 |
| ds_thin_backrun_bsc_multi | fix | 4主体・3プールの参照あり。証拠取引、関数、当方の往復試算が不足。旧単位の9.4265ドルは除外。 |
| ds_thin_backrun_gnosis | fix | Gnosis の 0xa37d3df3 と参考例あり。手数料30bps・借入費用5bpsの実値、換金見積もり、当方の試算は未確認。 |
| ds_thin_backrun_polygon | fix | 有効な模倣根拠なしと明記。旧根拠2件の除外と収益計上停止を維持。事後観測で won を期待する記述が残る。 |
| ds_unichain_2ab6_blockscan | fix | ノート、関数2個、相手契約あり。完全な本人アドレスと証拠取引が不足。sim_ok 1回で本番検討という条件は現行基準と不一致。 |
| ds_unichain_2ab6_owncall | fix | 本人の150件・16.65ドルは参考値。当方の eth_call 成功と本人の receipt だけでは利益帰属が未確認。 |
| ds_xvenue_dex_dex_bsc | fix | 同じ会場間裁定を行う稼ぎ手の根拠なし。準備金と gasPrice が実値でも、固定300,000 gas と定積計算による往復は model_only。 |
| ds_xvenue_split_multichain | fix | 記事の出典のみ。稼ぎ手の証拠なし。DexScreener の表示価格と一律0.4%の費用による推定。対象9チェーンの内訳もデータなし。 |

8単位に清算型はなく、資産別清算ボーナスの点検は対象外。Quoter または対応する実行見積もり、当方のガス使用量・ガス価格を揃えた検証結果はデータなし。

送信・署名・秘密鍵取得・割り込みを実行した記録は提示材料にない。実装と実行ログが不足しているため、違反なしとは断定しない。逆方向 Swap の調査は確定済み取引の観測に限定する。

単一チェーンを明記した7単位は全て新規対象外。07:45の対象チェーン制限は新規作成に適用する。個別成績の欠落から機会0や24時間の連続稼働を推定できないため、新規 demote は見送る。

## DeepSeek への直し方（次回）

前回の修正要件は完了を確認できていない。既存単位への指示として残し、コード修正は Opus に引き継ぐ。新規作成は Fable 5.2 が Arbitrum・Ethereum・HyperEVM の ready カードと登録済みの型を使用する。停止済みの探索方式は再作成しない。

1. **全8単位共通・最優先** — 判定資料の先頭に単位別集計を置き、profiles・取引明細を分離する。単位名、開始・最終成功時刻、直近24時間の runs・errors・機会・positive_verified・純益・won/lost/unknown・検証済み機会の発生日を収録する。試算導入時刻と集計再開始時刻も付ける。次回は名前付き成績行を0→8単位にし、欠測と実測0を区別する。
2. **ds_thin_backrun_bsc_memepools** — 3主体の証拠取引・呼び出し先・関数を紐付ける。競合の実測ガスは別集計にする。当方の換金見積もり、同一取引の eth_call、eth_estimateGas、実際のガス価格が揃うまで model_only に限定する。除外主体の混入件数を記録する。
3. **ds_thin_backrun_bsc_multi** — 3プールごとに完全な主体アドレスと証拠取引を照合する。実際の投入量で往復の見積もりを確認し、memepools と同一の取引は重複計上しない。旧単位の合計を比較基準から外す。
4. **ds_thin_backrun_gnosis** — プール手数料、借入費用、換金額を同一ブロックで確認する。固定費用による推定を model_only に分ける。検出時刻・ブロック・取得取引の順番を記録し、計測開始前の値をデータなしに直す。
5. **ds_thin_backrun_polygon** — confirmed_backruns を観測件数として独立させる。事後観測から won を付けず、good_sign の won 条件を外す。収益計上停止を維持し、旧根拠2件の混入を検査する。
6. **ds_unichain_2ab6_blockscan** — 完全な本人アドレス・宛先・関数・証拠取引を照合する。300ブロックの走査範囲、未走査数、該当取引数、試算失敗理由を出す。sim_ok 1回を昇格条件とする記述を削除する。
7. **ds_unichain_2ab6_owncall** — 当方の試算アドレスに帰属する資産増減からガス代を控除する。本人の receipt による利益は別集計にする。残高不足・承認不足・状態依存を分け、blockscan と同一の取引は一度だけ数える。
8. **ds_xvenue_dex_dex_bsc** — 固定300,000 gas と定積計算に基づく verified_quotes をモデル試算へ分類し直す。同一ブロック・同一投入量の会場別見積もり、往復 eth_call、当方のガス見積もりが揃うまで検証済み機会を計上しない。探索専用を維持する。
9. **ds_xvenue_split_multichain** — 対象チェーンを明示する。表示価格差は探索指標に限定し、同一チェーンで両側の実行見積もり、会場別手数料、価格影響、ガス代を確認する。ブリッジ費未確認のチェーン間差と模倣根拠のない試算は収益から除外する。

## 漏斗・直近の scout

**u_earner_follow は fix。** thin_probed は380→303、thin_with_rows は265→182。取得結果ありの割合は69.7%→60.1%に低下した。14:05の検証方針変更と14:25の探索方式変更があるため、対象集合・集計期間・再初期化の影響を切り分けるまで、取得性能の悪化とは断定しない。errors_detail は空。

copyable は4→3。bsc-0xb5a0ff46、hemi-0xe54d5ed3、sonic-0x63b7028a が残り、optimism-0x3326bd37 が一覧から外れた。除外理由はデータなし。新規対象3チェーンの copyable は0→0。

| 稼ぎ手 | 前→今 | 判断 |
|---|---|---|
| arbitrum-0x056485d1 | データなし→1件・+3.51ドル | 最優先の調査候補。価格付き1/1件、ガス平均0.0206ドル、関数0xd14cf380。plausible・unproven。本人の利益帰属と当方の再現を確認する。 |
| linea-0x44d090cb | 47件・+1.23ドル→65件・+0.93ドル | 18件増えて合計は0.30ドル減少。正の割合48.9%→49.2%、中央値−0.0047→−0.0047ドル。unproven。 |
| avalanche-0x13744e52 | 12件・+40.42ドル→同値 | 正の割合16.7%、中央値−1.1001ドル。thin・unproven。 |
| sonic-0xba122222 | データなし→24件・+13.59ドル | 正の割合33.3%、中央値−0.002ドル。unproven。 |
| sonic-0xbdabe5d6 | データなし→5件・+3.82ドル | 全5件プラスだが発生日と当方の再現結果はデータなし。新規対象外。 |
| sonic-0x96d9fae5 | データなし→3件・+189.05ドル | 全3件プラス。unproven、新規対象外。 |
| ink-0xd6690bbe | データなし→1件・+453.07ドル | 1件のみ。資産移動の性質は未確認。新規対象外。 |
| base-0xea23e902 | データなし→13件・−23.09ドル | 正の割合61.5%でも累計赤字。 |
| base-0x3ae66a51 | データなし→10件・−16.58ドル | 正の割合40.0%、累計赤字。 |
| sonic-0x6abc9355 | 150件・−10.90ドル→データなし | no_edge 一覧には残る。 |
| mantle-0xe7cac669 | 60件・−2.28ドル→データなし | no_edge 一覧には残る。 |
| hemi-0xe54d5ed3 | 31件・+26.26ドル→データなし | copyable 一覧には残る。前回の過大評価懸念は解消未確認。 |
| unichain-0xb6b0b55a | 68件・−845.15ドル→データなし | 再評価を確認できない。 |
| ethereum-0x672061b7 | 価格付き11/12件・−8,303.74ドル→データなし | 模倣根拠への採用を保留。 |

**u_copy_replay は fix。** runs はデータなし→9、機会・positive・errors は各データなし→0、最新回 checked_this_run はデータなし→0、copy_ok は空。9回全ての検査件数はデータなし。入力候補が届いているかを優先確認する。現在価格による換算は過去の実現可能性を確定する材料として不足する。

14:25に清算調査を u_liq_missed に集約し、u_scout_tx_earners を停止した記録を確認した。片側だけ145件・薄い390件を探索方式見直しの根拠とする。過去の検証777件中、本物25件を今回の成果に加えない。

| 単位 | 判定 | 前→今 |
|---|---|---|
| u_liq_missed | wait | 現行の市場数・清算件数・slow_catchable_net_usd はデータなし→データなし。集約後の結果待ち。 |
| u_scout_tx_earners | demote（停止済み） | 前回の稼働状況はデータなし→14:25停止。 |
| ds_scout_liq_venus_bsc | demote（停止済み） | 前回の個別成績はデータなし→14:25停止。清算調査を統合。 |
| ds_scout_legacy_stable_lag | wait | 現行成績はデータなし→データなし。旧試運転の機会3・positive 1・errors 2・0.0657ドルは除外。 |
| ds_scout_fantom_dex_earners | wait | 現行成績はデータなし→データなし。旧試運転の1取引・earners 0・0.000198ドルは除外。 |
| ds_scout_scroll_dex_earners | demote（停止済み） | 停止済み→停止維持。 |

停止済み一覧のその他の ds_scout_*、u_deepseek_judge も停止維持。今回の demote_ds に再掲しない。

## 既存 bot

前回の判定本文は arb_paper_celo の途中で切れている。前回の比較表と本文から確認できない数値はデータなしとした。今回も一部の stats は途中で切れている。

| 単位 | 判定 | 前→今 |
|---|---|---|
| arb_paper_celo | wait | polls データなし→4、機会 データなし→0、verified_polls データなし→0、errors データなし→1。他人の13取引・0.051ドルは除外。 |
| arb_paper_ink | wait | polls データなし→5、機会 データなし→0、verified_polls データなし→0、log_errors データなし→2。最終ログエラーは Unknown block。 |
| arb_paper_robinhood | wait | polls データなし→4、機会 データなし→0、verified_polls データなし→0、errors データなし→1。 |
| arb_paper_soneium | fix | model_only_polls 315→45、verified_polls 0→0、log_errors 28→2。今回45回全てモデル試算。180機会・合計0.4660ドルは除外。 |
| atomic_arb_arb1 | wait | polls データなし→5、機会 データなし→0、verified_polls データなし→0、errors データなし→0。 |
| auction_paper_comet | wait | Ethereum 6市場の polls データなし→752〜754、shots・taken 各データなし→0。Arbitrum の明細が読める2市場も shots 0。在庫は最大0.07ドル。 |
| fast_aave_small | fix | Base・Arbitrum・Optimism の errors 合計1,403→1,415（+12）。3市場とも今回 shots 0、won/tie/lost 0/0/0。missed は順にデータなし→14、16→16、データなし→44。 |
| fast_morpho_base | fix | shots 255→265、errors 647→661、eval_errors 779→807。liqs_seen 114→114、missed_unwatched 114→114。今回 watching 222、open_shots 5、won/tie/lost 0/0/0、獲得推定純益0ドル。 |
| keeper_paper_aura | demote（停止記録あり） | 確認できた5チェーンで各 pools データなし→0、cycles データなし→6、shots データなし→0。過去の停止記録を維持。 |
| keeper_paper_beefy | fix | Arbitrum は cycles データなし→248、shots データなし→0、sim_ok データなし→0、最高推定−0.0409ドル。Base は shots・taken 各データなし→2、sim_ok データなし→データなし。最高推定127.7915ドルは未検証として除外。 |
| keeper_paper_convex | fix | errors 12→13、cycles データなし→119、shots データなし→0、earmarks_seen データなし→204。最高推定52.5591ドルと実行候補0件の差を調べる。 |
| keeper_paper_pegkeeper | wait | polls データなし→751、shots データなし→0、最大粗益データなし→0ドル、最高推定純益データなし→−0.02ドル。 |
| keeper_probe_equilibria | demote（停止済み） | 12月14日07:33のオーナー停止を維持。Ethereum の txs はデータなし→0。 |
| fb_liq_moonwell_base | demote（停止済み） | 07:45停止。旧集計は runs データなし→8、errors データなし→2、positive_verified データなし→0。対象21市場に対し提供元の上限10アドレス。再開しない。 |
| liq_flash_l2 | wait | 試し打ち・本番サービスとも15:00に active。今回の試算成功数・競争結果・送信数・損益はデータなし→データなし。 |
| liq_morpho_base | wait | 試し打ち・本番サービスとも15:00に active。sim_ok・liqs_seen はデータなし→データなし。P54・P56の改善状況は未確認。 |
| arb-cycle-dryrun | wait | サービスは15:00に active。個別の検証済み機会・純益はデータなし→データなし。 |
| liq_paper_aave、liq_paper_morpho_hilif、liq_paper_euler、redeem_paper_liquity2、u_candidate_check | wait | wiki に記録あり。各単位の現行稼働・機会・純益・errors はデータなし→データなし。 |

arb_paper_celo・ink・robinhood・atomic_arb_arb1 は開始時刻が古い一方、polls は4〜5回にとどまる。最終成功時刻と連続稼働時間が確認できないため、24時間稼働を理由とする demote は保留する。

arb_paper_soneium の今回の開始時刻は14:15頃。累計の減少を改善として扱わない。fast_aave_small は複数回にわたり errors が増えているが、清算の取り逃しを測定する役割があり、全市場の機会数と24時間の観測実績も不足している。既存 bot の停止提案には進めず、取得障害を優先して直す。

## 既存 bot の直し方（Opus 向け）

1. **u_earner_follow** — 対象集合、集計期間、再初期化時刻、除外理由別件数を記録する。thin_probed の減少77件と thin_with_rows の減少83件を照合し、optimism-0x3326bd37 の一覧離脱理由を残す。
2. **u_copy_replay** — イベント検出、稼ぎ手認定、証拠取引取得、再現対象登録、検査完了の各件数を出す。Arbitrum の 0x056485d1 は証拠取引・完全な主体アドレス・関数・利益帰属を確認し、条件が揃えば直前ブロックで読み取り専用の再現を行う。取引時点の価格・ガス代と現在価格換算を分離する。
3. **fast_aave_small** — Arbitrum のログ取得を提供元上限の10ブロック以内に分け、未取得区間を記録する。Base は要求ブロックと提供元の先頭に162ブロックの差が出たため、追いついた提供元で再取得する。method_not_supported、接続切断、タイムアウトを別集計にし、次回は市場別 errors 増分と backfill 再開状況を比較する。
4. **fast_morpho_base** — 監視外114件について、借り手未登録、監視条件外、更新遅延、取得失敗を分ける。最終エラーでは提供元が51ブロック遅れている。eval_errors の増分28件を原因別に集計し、次の清算で検出前の監視状態と試算履歴を照合する。open_shots 5件は結果確定まで保留する。
5. **arb_paper_soneium** — method_not_supported の2件について対象RPCメソッドと提供元を記録する。モデル試算45回のうち実行見積もりに進めた件数、失敗理由、同一取引の eth_call 成功数を出す。再開始前後は別集計にする。
6. **keeper_paper_beefy** — Base の2件について検出時刻、取得取引、試算導入時刻、当方の報酬受取額、ガス控除後の純益、sim_ok と失敗理由を復元する。2,701秒・9,863秒の取得間隔だけで勝敗を決めない。Base の集計を harvester 明細より先に出す。
7. **keeper_paper_convex** — 最高推定52.5591ドルを記録したプールについて、報酬の受取条件、実行可否、価格、ガス代、候補除外理由を照合する。errors 13件の内訳を出し、過去の最高値と現行の検証済み純益を分離する。
8. **判定資料全体** — 各単位の最新集計を明細より先に出す。特に u_liq_missed の集約後24時間成績、liq_morpho_base の blocks・logs_calls・liqs_seen・sim_cut、relay の denied を収録する。前回判定の末尾欠落も解消し、同じ集計窓で比較できるようにする。

## オーナー向け

- **本番検討候補は0件。** Arbitrum の+3.51ドルは他人の取引1件で、当方の検証済み収益には含めていない。既存のBase本番2サービスは active だが、今回の送信数・損益はデータなし。
- **有料RPCの契約は保留。** 確認できた fast 系の勝ち・引き分けは0件。u_liq_missed の日次取り逃し純益、relay の denied、本番候補のRPC起因の停止実績はデータなし。契約条件の達成を確認できない。
- **サーバー増強は不要。** 15:00のメモリは総量7,776MB、利用可能6,027MB。確保目標800MBを5,227MB上回る。
- **新しい停止・資金・鍵・上限変更の申請はなし。** 14:25の探索統合による停止を維持する。Ethereum の max_gas_gwei は0のまま、本番候補が出た時点でオーナー判断とする。
- 次回は DeepSeek 8単位の成績復元、Arbitrum の証拠取引の再現、fast 系の監視漏れとRPC障害の切り分けを優先する。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
