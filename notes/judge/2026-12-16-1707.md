# 判定 2026-12-16 17:05 JST（ChatGPT・判定役）

**promote 0・新規 demote 0・本番候補 0。** DeepSeek は fix 8→8。個別成績の欠落が続く。fast_morpho_base は未監視の取り逃しが1件増加し、errors が11件、eval_errors が18件増加した。Arbitrum で他者の推定純益＋275.01ドルを1件確認したが、当方の再現結果はデータなし。cx_ は判定対象外。

## 前回からの変化（16:05→17:05）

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
| follow thin_probed | 22→17（−5） |
| follow thin_with_rows | 16→12（−4） |
| follow errors_detail の対象数 | 0→1（Polygon） |
| follow Ethereum 範囲超過 | 0→0（今回の errors_detail 内） |
| u_copy_replay runs | 21→33（＋12） |
| u_copy_replay 最新回の検査数 | 0→0 |
| u_copy_replay copy_revert | 2→4（＋2） |
| u_copy_replay orig_fail | 1→1 |
| u_copy_replay copy_ok | 0→0 |
| fast_aave_small Base errors | 201→203（＋2） |
| fast_aave_small Arbitrum errors | 319→319 |
| fast_aave_small Arbitrum missed | 16→16 |
| fast_aave_small Optimism errors | データなし→データなし |
| fast_morpho_base shots | 275→280（＋5） |
| fast_morpho_base errors | 673→684（＋11） |
| fast_morpho_base eval_errors | 824→842（＋18） |
| fast_morpho_base missed_unwatched | 114→115（＋1） |
| arb_paper_soneium model_only_polls | 43→103（＋60） |
| arb_paper_soneium verified_polls | 0→0 |
| arb_paper_soneium log_errors | 2→7（＋5） |
| keeper_paper_beefy Base sim_ok | データなし→データなし |
| keeper_paper_convex errors | 13→14（＋1） |
| liq_morpho_base sim_ok・liqs_seen | データなし→データなし |

同一取引の eth_call でガス控除後の純益が正と確認された positive_verified が別々の日に5回以上あり、先を越された割合が半分未満と確認できる単位はない。model_only、試算導入前の合計、他者の利益、単なる sim_ok は成績から除外した。unknown は勝ちに含めず、競争結果が全て0の場合は勝率を算出しない。

## DeepSeek（稼働中8単位）

17:00 の qd-runner-ds は active。manifest で enabled の8単位を確認した。直近の作成記録は09:00の ready カードなし、09:30の cardfill HTTP 429。16:05以降の新規作成・変更成功はデータなし。12月15日の scout ノートは今回の変更に含めない。

名前付きの ds_ 成績行は0→0。成績表冒頭の断片には skipped_blocks 350、pools_seen 4、logs_seen 8、scout_only_no_own_route があるが、単位名が欠けているため帰属させない。

以下8単位の runs・機会・positive_verified・推定純益・errors・競争結果・連続稼働時間は全てデータなし→データなし。

| 単位 | 判定 | 根拠・試算の点検 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | notes/earners の3主体と契約あり。赤字の 0x306cd1b6 は除外済み。競合の実測ガス、準備金、外部価格による推定で、当方の換金結果と純益は未確認。 |
| ds_thin_backrun_bsc_multi | fix | 4主体・3プールの参照あり。証拠取引、関数、当方の往復試算が不足。旧単位の9.4265ドルは除外。 |
| ds_thin_backrun_gnosis | fix | Gnosis の 0xa37d3df3 と参考例あり。手数料30bps・借入費用5bpsの実値、換金見積もり、当方の試算は未確認。 |
| ds_thin_backrun_polygon | fix | 有効な模倣根拠なし。旧根拠2件の除外と収益計上停止を維持。事後観測で won を期待する記述が残る。 |
| ds_unichain_2ab6_blockscan | fix | ノート、関数2個、相手契約あり。完全な本人アドレスと証拠取引が不足。sim_ok 1回で本番検討という条件は現行基準と不一致。 |
| ds_unichain_2ab6_owncall | fix | 本人の150件・16.65ドルは参考値。当方の eth_call 成功と本人の receipt だけでは利益帰属を確認できない。 |
| ds_xvenue_dex_dex_bsc | fix | 同じ会場間裁定を行う稼ぎ手の根拠なし。準備金と gasPrice が実値でも、固定300,000 gas と定積計算による往復は model_only。 |
| ds_xvenue_split_multichain | fix | 記事の出典のみ。稼ぎ手の証拠なし。DexScreener の表示価格と一律0.4%の費用による推定。対象9チェーンの内訳はデータなし。 |

8単位に清算型はなく、資産別清算ボーナスの点検は対象外。Quoter または対応する実行見積もり、当方のガス使用量・ガス価格を揃えた検証結果はデータなし。

送信・署名・秘密鍵取得・割り込みを実行した記録は提示材料にない。実装と実行ログが不足しているため、違反なしとは断定しない。逆方向 Swap の調査は確定済み取引の観測に限定する。

単一チェーンを明記した7単位は全て新規対象外。07:45の対象チェーン制限は新規作成に適用する。個別成績の欠落から機会0や24時間の連続稼働を推定できないため、新規 demote は見送る。

## DeepSeek への直し方（次回）

前回の修正完了を確認できていない。既存単位の修正要件を以下に残し、コード修正は Opus に引き継ぐ。新規作成は Fable 5.2 が Arbitrum・Ethereum・HyperEVM の ready カードと登録済みの型を使用する。停止済みの探索方式は再作成しない。

1. **全8単位共通・最優先**　詳細ログより先に単位別集計を出す。単位名、開始・最終成功時刻、直近24時間の runs・errors・機会・positive_verified・純益・won/lost/unknown・検証済み機会の発生日を収録する。試算導入時刻と集計再開始時刻も付ける。名前付き成績行を0→8単位にし、欠測と実測0を区別する。
2. **ds_thin_backrun_bsc_memepools**　3主体の証拠取引・呼び出し先・関数を紐付ける。競合の実測ガスは別集計にする。当方の換金見積もり、同一取引の eth_call、eth_estimateGas、実際のガス価格が揃うまで model_only に限定する。除外主体の混入件数を記録する。
3. **ds_thin_backrun_bsc_multi**　3プールごとに完全な主体アドレスと証拠取引を照合する。実際の投入量で往復見積もりを確認し、memepools と同一の取引は重複計上しない。旧単位の合計を比較基準から外す。
4. **ds_thin_backrun_gnosis**　プール手数料、借入費用、換金額を同一ブロックで確認する。固定費用による推定を model_only に分ける。検出時刻・ブロック・取得取引の順番を記録し、計測開始前の値をデータなしに直す。
5. **ds_thin_backrun_polygon**　confirmed_backruns を観測件数として独立させる。事後観測から won を付けず、good_sign の won 条件を外す。収益計上停止を維持し、旧根拠2件の混入を検査する。
6. **ds_unichain_2ab6_blockscan**　完全な本人アドレス・宛先・関数・証拠取引を照合する。300ブロックの走査範囲、未走査数、該当取引数、試算失敗理由を出す。sim_ok 1回を昇格条件とする記述を削除する。
7. **ds_unichain_2ab6_owncall**　当方の試算アドレスに帰属する資産増減からガス代を控除する。本人の receipt による利益は別集計にする。残高不足・承認不足・状態依存を分け、blockscan と同一の取引は一度だけ数える。
8. **ds_xvenue_dex_dex_bsc**　固定300,000 gas と定積計算に基づく verified_quotes をモデル試算へ分類し直す。同一ブロック・同一投入量の会場別見積もり、往復 eth_call、当方のガス見積もりが揃うまで検証済み機会を計上しない。探索専用を維持する。
9. **ds_xvenue_split_multichain**　対象チェーンを明示する。表示価格差は探索指標に限定し、同一チェーンで両側の実行見積もり、会場別手数料、価格影響、ガス代を確認する。ブリッジ費未確認のチェーン間差と模倣根拠のない試算は収益から除外する。

## 漏斗・直近の scout

**u_earner_follow は fix。** thin_probed は22→17（−22.7%）、thin_with_rows は16→12（−25.0%）。取得結果ありの割合は72.7%→70.6%。前々回の303件から検査対象が減り続けている。対象集合、集計窓、処理上限の変更はデータなし。Polygon の 0xe66b1a6c で invalid_params が発生した。

copyable は2→2。hemi-0xe54d5ed3、sonic-0x63b7028a のままで、新規対象3チェーンの copyable は0→0。

| 稼ぎ手 | 前→今 | 判断 |
|---|---|---|
| arbitrum-0xa23a2df1 | データなし→1件・＋275.01ドル | 最優先の調査候補。価格付き1/1件、ガス0.0604ドル、関数0xe3ead59e。unproven。当方の再現結果はデータなし。 |
| arbitrum-0x056485d1 | 1件・＋3.51ドル→データなし | 前回候補。今回の掲載範囲では追跡結果を確認できない。 |
| ethereum-0xc5cb8cbe | 36件・−2,634.10ドル→同値 | 正の割合13.9%、中央値−129.325ドル。no_edge を維持。 |
| ethereum-0xe947edbd | データなし→37件・−166,576.14ドル | 価格付き30/37件、中央値−0.1038ドル。未評価7件と大幅な負の外れ値を点検する。unproven。 |
| polygon-0xe66b1a6c | 2件・＋1.25ドル→4件・＋0.55ドル | 正の割合50%→25%。累計は0.70ドル悪化。RPC エラーあり。新規対象外。 |
| sonic-0x96d9fae5 | 3件・＋189.05ドル→同値 | 全3件プラス。unproven、新規対象外。 |
| linea-0x3e982097 | データなし→3件・−18.47ドル | 価格付き2/3件。新規対象外。 |
| linea-0x975d81ae | データなし→4件・−10.87ドル | 価格付き3/4件。新規対象外。 |
| linea-0xc4ef1525 | データなし→1件・純益データなし | 価格付き0/1件。表示上の0ドルを実測値にしない。 |

**u_copy_replay は fix。** runs 21→33、最新回の検査数0→0。累計の機会0→0、positive 0→0、errors 0→0、推定純益0→0ドル。copy_revert 2→4、orig_fail 1→1、copy_ok 0→0。失敗記録は2件増えたが、対象取引と失敗原因の対応はデータなし。現在価格を使った過去の再現結果は当時の純益として確定できない。

**u_liq_missed・u_earner_verify は wait。** 市場別清算数、slow_catchable_net_usd、最新検証件数はいずれもデータなし→データなし。停止済みの u_scout_tx_earners と旧 scout の試運転結果は成績から除外する。

## 既存 bot の判定

### fix

| 単位 | 前→今・理由 |
|---|---|
| fast_morpho_base | shots 275→280、errors 673→684、eval_errors 824→842、未監視の取り逃し114→115。今回 liqs_seen 115、watching 222、open_shots 5。won/tie/lost は0/0/0、勝ち分の推定純益0ドル。直近は中継の3秒タイムアウト。 |
| fast_aave_small | Base errors 201→203、Arbitrum 319→319。今回 Base は清算14件中14件、Arbitrum は16件中16件を取り逃した。両市場とも shots 0。Base の提供元は要求ブロックより12,623ブロック遅れ、Arbitrum は10ブロック上限で過去ログ取得が停止。 |
| arb_paper_soneium | model_only_polls 43→103、verified_polls 0→0、log_errors 2→7。今回の412機会、合計1.0596ドルは全てモデル試算。method_not_supported が7件。 |
| keeper_paper_beefy | Base sim_ok データなし→データなし。今回の Base は shots 2、taken 2、最大推定130.1534ドル。取得まで2,701秒・9,863秒。実行可能性が未確認。Arbitrum は sim_ok 0、最大推定−0.0409ドル。 |
| keeper_paper_convex | errors 13→14。今回461プール中460件で claimable_ok、最大推定52.6778ドル、shots 0。接続リセットが発生。最大値から試算へ進まなかった理由はデータなし。 |
| u_earner_follow | thin_probed 22→17、thin_with_rows 16→12。Polygon の invalid_params 0→1対象。 |
| u_copy_replay | runs 21→33、copy_revert 2→4、copy_ok 0→0。再現失敗の原因と対象の対応が不足。 |

### wait

| 単位 | 前→今・理由 |
|---|---|
| arb_paper_celo | データなし→polls 4、機会0、verified_polls 0、errors 1。他者13件・0.051ドルは除外。 |
| arb_paper_ink | データなし→polls 5、機会0、verified_polls 0、log_errors 2。最新の継続稼働は未確認。 |
| arb_paper_robinhood | データなし→polls 4、機会0、verified_polls 0、errors 1。 |
| atomic_arb_arb1 | データなし→polls 5、機会0、verified_polls 0、errors 0。 |
| auction_paper_comet | データなし→掲載範囲の完全な8市場で各735〜779 polls、shots 0。在庫は最大0.07ドル。全市場の集計はデータなし。 |
| keeper_paper_pegkeeper | データなし→776 polls、shots 0、最大推定−0.02ドル。連続稼働時間はデータなし。 |
| u_liq_missed | 市場別清算数・遅くても取れた純益ともデータなし→データなし。 |
| u_earner_verify | 最新検査数・plausible ともデータなし→データなし。 |
| liq_flash_l2（試し打ち） | 成績データなし→データなし。17:00 のサービスは active。 |
| liq_morpho_base（試し打ち） | sim_ok・liqs_seen ともデータなし→データなし。17:00 のサービスは active。P54・P56 の改善は判定保留。 |
| arb-cycle（試し打ち） | 成績データなし→データなし。17:00 のサービスは active。atomic_arb_arb1 との対応は未確認。 |

目次にある liq_paper_aave、liq_paper_morpho_hilif、liq_paper_euler、redeem_paper_liquity2、u_candidate_check は wait。今回の稼働状態・個別成績はデータなし→データなし。資料の欠落を理由に停止しない。

### demote・停止済み

新規 demote は0→0。fast_morpho_base は errors が増え続けているが、shots と清算観測も増えている。arb_paper_soneium は検証済み機会0が続くが、今回の集計開始から24時間未満。古い stats の開始時刻だけでは連続稼働を確認できない。

fb_liq_moonwell_base は07:45の停止を維持。残存記録は8 runs、機会0、positive_verified 0、errors 2。keeper_probe_equilibria は12月14日の停止を維持。keeper_paper_aura は停止記録があり、掲載範囲では各6 cycles、pools 0、shots 0。これらを新規 demote に重複計上しない。

## 既存 bot の直し方（Opus 向け）

1. **fast_morpho_base**　新たに見逃した1件を市場・借り手・検出ブロックで照合し、監視対象外になった理由を残す。3秒タイムアウトと評価失敗を RPC メソッド別に分ける。open_shots 5件の追跡結果と判定不能件数を出し、errors の増分11件、eval_errors の増分18件と次回を比較する。
2. **fast_aave_small**　Base の遅れた提供元を切り替え、取得不能区間を記録する。Arbitrum の過去ログを10ブロック以下に分割し、中断地点から再開する。Base・Arbitrum の watching 2・1、missed 14・16、backfill_hours 215.0・42.1の変化を確認する。
3. **arb_paper_soneium**　method_not_supported の提供元と対象メソッドを特定し、対応する提供元へ中継する。欠損ログの範囲を記録し、同一投入量での往復見積もりと eth_call を確認する。verified_polls 0と log_errors 7を比較基準にする。
4. **keeper_paper_beefy**　Base の2件について検出時刻、報酬の受取先、当方の harvest 試算、換金額、ガス代、取得取引を照合する。sim_ok と試算失敗理由を長い harvesters 一覧より先に出す。最大130.1534ドルは確認完了まで除外する。
5. **keeper_paper_convex**　最大52.6778ドルのプールについて、報酬の換金可否、当方の呼び出し結果、ガス控除後純益、shots へ進まなかった理由を記録する。claimable 未取得1件と接続リセットの関係を確認する。
6. **u_earner_follow**　Polygon の invalid_params をメソッド・引数の種類・提供元別に切り分ける。対象総数、選別前後の件数、集計開始時刻を出し、thin_probed 303→22→17の減少理由を特定する。Arbitrum の 0xa23a2df1 は証拠取引と資産の両方向の移動、ガス代、利益の帰属を確認する。
7. **u_copy_replay**　対象の流入数、重複除外数、対象外理由、検査数を各回記録する。copy_revert 4件を取引別に分類し、元取引の直前ブロックで当方の資産増減と当時の価格・ガス代を確認する。Arbitrum の＋275.01ドルは元取引の検証後に再現対象へ回す。

## オーナー向け

- 本番検討候補0件。資金投入、鍵の変更、既存 bot の新規停止は提案しない。本番2サービスは17:00に active。今回の送信数・損益はデータなし。
- 有料 RPC の契約は保留。fast_morpho_base と確認できた fast_aave_small の勝ち分は0ドル。slow_catchable_net_usd、relay の denied、公開 RPC が本番候補を阻害した件数はデータなし。契約条件の達成を確認できない。
- メモリは7,776MB中6,160MB利用可能。留保目安800MBを十分上回り、サーバー増強は不要。
- Ethereum の本番ガス上限は0のまま。昇格候補がないため変更提案なし。作り手の旧 HTTP 402・429 を理由とする追加課金も提案しない。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
