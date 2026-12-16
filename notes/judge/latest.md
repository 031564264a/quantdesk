# 判定 2026-12-16 19:05 JST（ChatGPT・判定役）

**promote 0・新規 demote 0・本番候補 0。** DeepSeek は fix 8→8。個別成績の欠落が続く。fast_morpho_base は監視外の取り逃しが115→122件、fast_aave_small は Arbitrum の errors が331→342件。u_earner_follow のエラーは2→0件に改善したが、u_copy_replay の再現成功は0→0件。cx_ は判定対象外。

## 前回からの変化（18:05→19:05）

| 指標 | 前→今 |
|---|---|
| promote | 0→0 |
| 新規 demote | 0→0 |
| DeepSeek の fix | 8→8 |
| 名前付きの ds_ 成績行 | 0→0 |
| scout hits_24h | データなし→データなし |
| verify 最新回 plausible | データなし→データなし |
| follow 追跡数・rows | データなし→データなし |
| follow copyable | 2→2 |
| follow thin_probed | 0→0 |
| follow thin_with_rows | 0→0 |
| follow errors_detail の対象数 | 2→0（−2） |
| u_copy_replay runs | 45→57（＋12） |
| u_copy_replay 最新回の検査数 | 0→0 |
| u_copy_replay copy_revert | 6→6 |
| u_copy_replay orig_fail | 1→1 |
| u_copy_replay copy_ok | 0→0 |
| fast_aave_small Base errors | 206→206 |
| fast_aave_small Arbitrum errors | 331→342（＋11） |
| fast_aave_small Arbitrum missed | 16→16 |
| fast_aave_small Optimism errors | 903→907（＋4） |
| fast_morpho_base shots | 285→290（＋5） |
| fast_morpho_base errors | 691→693（＋2） |
| fast_morpho_base eval_errors | 846→848（＋2） |
| fast_morpho_base missed_unwatched | 115→122（＋7） |
| arb_paper_soneium model_only_polls | 163→222（＋59） |
| arb_paper_soneium verified_polls | 0→0 |
| arb_paper_soneium log_errors | 14→19（＋5） |
| keeper_paper_beefy Base sim_ok | データなし→データなし |
| keeper_paper_convex errors | 16→17（＋1） |
| liq_morpho_base sim_ok・liqs_seen | データなし→データなし |

別々の日に5回以上の positive_verified、先を越された割合が半分未満、実値による純益確認の全条件を満たす単位はない。同一取引の eth_call を伴わない model_only、試算導入前の合計、他者の利益、単なる sim_ok は除外した。競争結果が全て0の場合は勝率を算出せず、unknown は勝ちに含めない。

## DeepSeek（稼働中8単位）

19:00 の qd-runner-ds は active。manifest で enabled の8単位を確認した。作成記録の末尾は09:00の ready カードなし、09:30の cardfill HTTP 429 のまま。18:05以降の新規作成・変更成功はデータなし。12月15日の scout ノートは今回の変更に含めない。

名前付きの ds_ 成績行は0→0。成績表冒頭の清算記録には watching 235、usable_profiles 2、他者の清算取引2件が見えるが、単位名が欠けている。どの ds_ にも帰属させず、成績から除外した。

以下8単位の runs・機会・positive_verified・推定純益・errors・競争結果・連続稼働時間は全てデータなし→データなし。

| 単位 | 判定 | 根拠・試算の点検 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | notes/earners の3主体と契約あり。赤字の 0x306cd1b6 は除外済み。競合の実測ガス、準備金、外部価格による推定。当方の換金結果と純益は未確認。 |
| ds_thin_backrun_bsc_multi | fix | 4主体・3プールの参照あり。証拠取引、関数、当方の往復試算が不足。旧単位の9.4265ドルは除外。 |
| ds_thin_backrun_gnosis | fix | Gnosis の 0xa37d3df3 と参考例あり。手数料30bps・借入費用5bpsの実値、換金見積もり、当方の試算は未確認。 |
| ds_thin_backrun_polygon | fix | 有効な模倣根拠なし。旧根拠2件の除外と収益計上停止を維持。事後観測で won を期待する記述が残る。 |
| ds_unichain_2ab6_blockscan | fix | ノート、関数2個、相手契約あり。本人アドレスは接頭辞のみ。証拠取引が不足し、sim_ok 1回で本番検討という記述も現行基準と不一致。 |
| ds_unichain_2ab6_owncall | fix | 本人の150件・16.65ドルは参考値。当方の eth_call 成功と本人の receipt だけでは当方への利益帰属を確認できない。 |
| ds_xvenue_dex_dex_bsc | fix | 同じ会場間裁定を行う稼ぎ手の根拠なし。準備金と gasPrice が実値でも、固定300,000 gas と定積計算による往復は model_only。 |
| ds_xvenue_split_multichain | fix | 記事の出典のみ。稼ぎ手の証拠なし。DexScreener の表示価格と一律0.4%の費用による推定。対象9チェーンの内訳はデータなし。 |

8単位に清算型はなく、資産別清算ボーナスの点検は対象外。Quoter または対応する実行見積もり、当方のガス使用量・ガス価格を揃えた検証結果はデータなし。

送信・署名・秘密鍵取得・割り込みを実行した記録は提示材料にない。実装と実行ログが不足しているため、違反なしとは断定しない。逆方向 Swap の調査は確定済み取引の観測に限定する。

単一チェーンが特定できる7単位は全て新規対象外。07:45の対象チェーン制限は新規作成に適用する。個別成績が欠けており、機会0の継続や24時間以上の連続稼働を確認できないため、新規 demote は見送る。

## DeepSeek への直し方（次回）

前回の修正完了を確認できていない。以下は既存単位の修正要件とし、コード修正は Opus に引き継ぐ。新規作成は Fable 5.2 が Arbitrum・Ethereum・HyperEVM の ready カードと登録済みの型を使用する。停止済みの探索方式は再作成しない。

1. **全8単位共通・最優先**　判定資料の生成時に manifest の名前で ds_ を抽出し、詳細ログより先に集計を出す。開始・最終成功時刻、直近24時間の runs・errors・機会・positive_verified・純益・won/lost/unknown・検証済み機会の発生日を収録する。試算導入時刻と集計再開始時刻を付け、名前付き成績行を0→8単位にする。出力が途中で切れても集計を残す。
2. **ds_thin_backrun_bsc_memepools**　3主体の証拠取引・呼び出し先・関数を照合する。競合の実測ガスを別集計にし、当方の換金見積もり、同一取引の eth_call、eth_estimateGas、実際のガス価格が揃うまで model_only に限定する。除外主体の混入件数も記録する。
3. **ds_thin_backrun_bsc_multi**　3プールごとに完全な主体アドレスと証拠取引を照合する。実際の投入量で往復を試算し、memepools と同じ取引を重複計上しない。旧単位の合計を比較基準から外す。
4. **ds_thin_backrun_gnosis**　プール手数料、借入費用、換金額を同一ブロックで確認する。固定費用による推定を model_only に分ける。検出時刻・ブロック・取得取引の順番を記録し、計測開始前の値をデータなしに直す。
5. **ds_thin_backrun_polygon**　confirmed_backruns を観測件数として独立させる。事後観測から won を付けず、good_sign の won 条件を外す。収益計上停止を維持し、旧根拠2件の混入を検査する。
6. **ds_unichain_2ab6_blockscan**　完全な本人アドレス・宛先・関数・証拠取引を照合する。300ブロックの走査範囲、未走査数、該当取引数、試算失敗理由を出す。sim_ok 1回を昇格条件とする記述を削除する。
7. **ds_unichain_2ab6_owncall**　当方の試算アドレスに帰属する資産増減からガス代を控除する。本人の receipt による利益は別集計にする。残高不足・承認不足・状態依存を分け、blockscan と同一の取引は一度だけ数える。
8. **ds_xvenue_dex_dex_bsc**　固定300,000 gas と定積計算に基づく verified_quotes をモデル試算へ分類し直す。同一ブロック・同一投入量の会場別見積もり、往復 eth_call、当方のガス見積もりが揃うまで検証済み機会を計上しない。探索専用を維持する。
9. **ds_xvenue_split_multichain**　対象チェーンを明示する。表示価格差は探索指標に限定し、同一チェーンで両側の実行見積もり、会場別手数料、価格影響、ガス代を確認する。ブリッジ費未確認のチェーン間差と模倣根拠のない試算は収益から除外する。

## 漏斗・直近の scout

**u_earner_follow は fix。** errors_detail は2→0件。前回の Polygon と Arbitrum のエラーは今回の一覧から消えた。再取得成功件数はデータなし。thin_probed は17→0→0、thin_with_rows は12→0→0。調査方式の変更による意図的な停止か、入力欠落かを区別できない。

copyable は2→2。hemi-0xe54d5ed3、sonic-0x63b7028a のままで、新規対象3チェーンの copyable は0→0。今回の no_edge はデータなし→24主体。

| 稼ぎ手 | 前→今 | 判断 |
|---|---|---|
| arbitrum-0xa23a2df1 | 1件・＋275.01ドル→1件・＋275.01ドル | 調査優先。価格付き1/1件、ガス0.0604ドル、関数0xe3ead59e。unproven。当方の再現成功はデータなし。 |
| arbitrum-0x056485d1 | データなし→データなし | エラー一覧から消えたが、今回の取引数と純益は確認できない。 |
| ethereum-0xc5cb8cbe | 36件・−2,634.10ドル→同値 | 正の割合13.9%、中央値−129.325ドル。no_edge を維持。 |
| ethereum-0xe947edbd | 37件・−166,576.14ドル→同値 | 価格付き30/37件、中央値−0.1038ドル。未評価7件と負の外れ値の確認待ち。 |
| polygon-0xe66b1a6c | データなし→データなし | 名前と集計値の対応を確認できない。新規対象外。 |
| sonic-0x96d9fae5 | データなし→データなし | 今回の掲載範囲では確認できない。新規対象外。 |
| linea-0x3e982097 | 6件・−18.53ドル→8件・−10.77ドル | 価格付き7/8件、正の割合14.3%。新規対象外。 |
| linea-0x975d81ae | 8件・−3.15ドル→同値 | 価格付き7/8件、正の割合14.3%。新規対象外。 |
| linea-0xc4ef1525 | 5件・＋7.72ドル→8件・−3.09ドル | 合計が10.81ドル低下して赤字。少数事例の黒字を継続的な利益とみなさない。 |
| linea-0x3795acf0 | 3件・−10.49ドル→5件・−10.53ドル | 価格付き4/5件、正の割合0%。新規対象外。 |

**u_copy_replay は fix。** runs 45→57、最新回の検査数0→0。累計の機会0→0、positive 0→0、errors 0→0、推定純益0→0ドル。copy_revert 6→6、orig_fail 1→1、copy_ok 0→0。12回の実行増に対して掲載された再現結果の件数は増えていない。過去取引を現在価格で評価する仕様も残る。

**u_liq_missed は wait。** 14:25以降の市場別イベント件数・slow_catchable_net_usd はデータなし→データなし。過去の24時間1.99ドルを今回の利益に含めない。停止済みの u_scout_tx_earners と旧 scout 群は再判定しない。

### 漏斗の直し方（Opus）

1. **u_earner_follow**　入力主体数、対象3チェーンの件数、除外理由、取得成功数を毎回記録する。thin の調査終了が設計どおりなら停止理由を明示する。前回失敗した2主体は再取得結果を個別に出す。
2. **u_copy_replay**　受け取った候補数、既検査・対象外・証拠不足による除外数、実際の検査件数を各回で出す。累計7件の失敗を取引別に分類し、Arbitrum の＋275.01ドルの事例が検査対象に入ったか確認する。直前ブロックの状態と当時の価格・ガス代で当方の純益を検証し、現在価格による評価は参考値に分ける。

## 既存 bot の判定

### promote

該当なし。Opus に渡す本番検討候補は0→0。

### fix

| 単位 | 前→今 | 判断 |
|---|---|---|
| fast_aave_small | Arbitrum errors 331→342、Base 206→206、Optimism 903→907 | 掲載3チェーンの shots は今回全て0。Arbitrum は method_not_supported、Base は接続障害、Optimism は API キー関連のエラー。 |
| fast_morpho_base | shots 285→290、監視外115→122、errors 691→693、eval_errors 846→848 | 今回 liqs_seen 122件と監視外122件が同数。won/tie/lost は今回0/0/0、open_shots 5。監視対象の選定を優先して確認する。 |
| arb_paper_soneium | model_only_polls 163→222、verified_polls 0→0、log_errors 14→19 | 今回888件・合計2.2737ドルは全222回がモデル上の観測。検証済み合計0ドル。ログエラー19件は全て method_not_supported。 |
| keeper_paper_beefy | Base sim_ok データなし→データなし、shots データなし→2、taken データなし→2 | Base の最大推定130.1534ドルは検証対象。Arbitrum は今回36戦略、sim_ok 0、最大−0.0409ドル。 |
| keeper_paper_convex | errors 16→17、shots データなし→0 | 今回461プール中460件で claimable_ok。最大推定54.0848ドルと shots 0の差を確認する。 |
| liq_morpho_base（試し打ち） | sim_ok・liqs_seen データなし→データなし | P54・P56 の修正効果を今回の資料で追跡できない。サービスは active。 |
| u_earner_follow | errors_detail 2→0、thin_probed 0→0 | 調査入力と停止理由の記録が不足。 |
| u_copy_replay | runs 45→57、copy_ok 0→0 | 検査対象の流入と除外理由が不明。 |

### wait

| 単位 | 前→今 | 判断 |
|---|---|---|
| arb_paper_celo | polls データなし→4、verified_polls データなし→0 | errors 1。他者13取引・0.051ドルは除外。最新の稼働状況はデータなし。 |
| arb_paper_ink | polls データなし→5、verified_polls データなし→0 | errors 0、log_errors 2。最新の稼働状況はデータなし。 |
| arb_paper_robinhood | polls データなし→4、verified_polls データなし→0 | errors 1。最新の稼働状況はデータなし。 |
| atomic_arb_arb1 | polls データなし→5、verified_polls データなし→0 | errors 0。更新継続を確認できない。 |
| auction_paper_comet | Ethereum 6市場の polls データなし→800〜802、shots データなし→全て0 | 掲載された Ethereum 6市場と Arbitrum 2市場の在庫は0〜0.07ドル。試算済み純益はデータなし。 |
| keeper_paper_pegkeeper | polls データなし→799、shots データなし→0 | 最大純益−0.02ドル、最大粗益0ドル。連続稼働時間はデータなし。 |
| liq_flash_l2（試し打ち） | 機会・試算結果・競争結果 データなし→データなし | dryrun は active。今回の個別成績がない。 |
| arb_cycle（試し打ち） | 機会・試算結果 データなし→データなし | dryrun は active。atomic_arb_arb1 との対応は未確認。 |
| u_liq_missed | 市場別件数・取り逃し純益 データなし→データなし | イベント起点の市場調査を継続。 |

liq_paper_aave、liq_paper_morpho_hilif、liq_paper_euler、redeem_paper_liquity2、u_candidate_check は過去の記録に名前があるが、今回の稼働状態・成績はデータなし→データなし。資料上は wait とし、稼働中の本数には含めない。

### demote

**新規該当なし。** fast_aave_small の Arbitrum errors は319→331→342と増加している。ただし単位全体の機会数と全市場の直近24時間の進捗はデータなし。fast_morpho_base は shots が増えている。arb_paper_soneium はモデル観測が増えており、試算方法の修正を先に行う。いずれも今回の資料だけで単位全体の停止を決めない。

keeper_probe_equilibria、keeper_paper_aura、fb_liq_moonwell_base は停止記録を優先する。残存 stats を新しい稼働実績として数えない。fb_liq_moonwell_base の残存値は runs 8、errors 2、positive_verified 0。再開は提案しない。

## 既存 bot の直し方（Opus）

1. **fast_aave_small**　Arbitrum で未対応の RPC メソッドと提供元を特定し、中継で対応可能な提供元に振り替える。ログ取得範囲を提供元の上限に合わせて分割する。Base の接続障害、Optimism の認証要求を別集計にする。次回は Arbitrum の errors 増分11件、missed 16件、watching 3件を比較する。
2. **fast_morpho_base**　監視外で増えた7件について、借り手の取得有無、監視入り前の健康度、最終評価時刻、評価失敗、清算ブロックを照合する。監視中222件と未監視の内訳を残す。未決着5件の結果を追跡し、監視外を一律に lost としない。
3. **arb_paper_soneium**　method_not_supported の対象メソッドを記録し、対応する提供元でログを再取得する。同一ブロックの実行見積もり、往復 eth_call、実際のガス価格とガス見積もりを揃える。次回は verified_polls 0件と log_errors 増分5件を比較する。
4. **keeper_paper_beefy**　Base の2件について検出時点の報酬受取先、当方の harvest 試算、換金額、ガス控除後純益、他者が取得した時刻を照合する。sim_ok と positive_verified を長い harvesters 一覧より先に出す。最大130.1534ドルを未検証のまま加算しない。
5. **keeper_paper_convex**　最大54.0848ドルを示したプールの報酬計算、実行条件、当方の受取額、試算結果を照合する。shots 0の理由を条件未達・試算失敗・価格欠落に分ける。未取得1プールと errors 増分1件の対応も確認する。
6. **liq_morpho_base**　試し打ちの blocks・logs_calls・liqs_seen・sim_cut・sim_deferred・sim_ok・copied を毎時の判定資料に戻す。P54 のログ遅延変更後の清算捕捉数と P56 の処理速度を同じ時間幅で比較する。本番の再起動は行わない。

## オーナー向け

- **本番候補・新規停止提案ともに0件。** Base の既存本番2サービスは19:00に active。今回の送信数・損益はデータなし。過去の送信0・損失0を今回の実績として繰り越さない。
- **サーバー増強は不要。** 19:00 の利用可能メモリはデータなし→6,155MB。確保目標800MBを5,355MB上回る。中継は active だが例外ログの末尾と denied 件数はデータなし。
- **有料 RPC の契約は保留。** 掲載された fast 系の勝利推定純益は今回0ドル。直近24時間の遅延による取り逃し純益と、公開 RPC が本番候補を妨げた証拠はデータなし。接続障害の件数だけでは契約条件を確認できない。
- Ethereum の max_gas_gwei は0のまま。今回は本番候補がなく、上限変更・追加入金・鍵の変更・既存 bot の停止を求めない。
- 最優先は ds_ 8単位の成績表復旧と、Morpho Base の監視外7件の原因確認。作成担当のタイマーが active でも新規作成成功は確認できない。旧作成担当の課金再開は提案しない。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
