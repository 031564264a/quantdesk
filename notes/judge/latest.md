# 判定 2026-12-16 18:05 JST（ChatGPT・判定役）

**promote 0・新規 demote 0・本番候補 0。** DeepSeek は fix 8→8。個別成績の欠落が続く。u_earner_follow の thin_probed が17→0に減少し、u_copy_replay は再現成功0件のまま失敗が2件増加した。fast_aave_small は Arbitrum の errors が12件増加。Arbitrum の他者の推定純益＋275.01ドルは前回と同じ1件で、当方の再現結果はデータなし。cx_ は判定対象外。

## 前回からの変化（17:05→18:05）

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
| follow thin_probed | 17→0（−17） |
| follow thin_with_rows | 12→0（−12） |
| follow errors_detail の対象数 | 1→2（Polygon・Arbitrum） |
| follow Ethereum 範囲超過 | 0→0（今回の errors_detail 内） |
| u_copy_replay runs | 33→45（＋12） |
| u_copy_replay 最新回の検査数 | 0→0 |
| u_copy_replay copy_revert | 4→6（＋2） |
| u_copy_replay orig_fail | 1→1 |
| u_copy_replay copy_ok | 0→0 |
| fast_aave_small Base errors | 203→206（＋3） |
| fast_aave_small Arbitrum errors | 319→331（＋12） |
| fast_aave_small Arbitrum missed | 16→16 |
| fast_aave_small Optimism errors | データなし→903 |
| fast_morpho_base shots | 280→285（＋5） |
| fast_morpho_base errors | 684→691（＋7） |
| fast_morpho_base eval_errors | 842→846（＋4） |
| fast_morpho_base missed_unwatched | 115→115 |
| arb_paper_soneium model_only_polls | 103→163（＋60） |
| arb_paper_soneium verified_polls | 0→0 |
| arb_paper_soneium log_errors | 7→14（＋7） |
| keeper_paper_beefy Base sim_ok | データなし→データなし |
| keeper_paper_convex errors | 14→16（＋2） |
| liq_morpho_base sim_ok・liqs_seen | データなし→データなし |

同一取引の eth_call でガス控除後の純益が正と確認された positive_verified が別々の日に5回以上あり、先を越された割合が半分未満と確認できる単位はない。model_only、試算導入前の合計、他者の利益、単なる sim_ok は成績から除外した。unknown は勝ちに含めず、競争結果が全て0の場合は勝率を算出しない。

## DeepSeek（稼働中8単位）

18:00 の qd-runner-ds は active。manifest で enabled の8単位を確認した。作成記録の末尾は09:00の ready カードなし、09:30の cardfill HTTP 429。17:05以降の新規作成・変更成功はデータなし。12月15日の scout ノートは今回の変更に含めない。

名前付きの ds_ 成績行は0→0。成績表冒頭には skipped_blocks 350、pools_seen 2、logs_seen 4、rpc_calls 2、scout_only_no_own_route がある。単位名が欠けているため、前回の断片との比較や個別単位への帰属は行わない。

以下8単位の runs・機会・positive_verified・推定純益・errors・競争結果・連続稼働時間は全てデータなし→データなし。

| 単位 | 判定 | 根拠・試算の点検 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | notes/earners の3主体と契約あり。赤字の 0x306cd1b6 は除外済み。競合の実測ガス、準備金、外部価格による推定。当方の換金結果と純益は未確認。 |
| ds_thin_backrun_bsc_multi | fix | 4主体・3プールの参照あり。証拠取引、関数、当方の往復試算が不足。旧単位の9.4265ドルは除外。 |
| ds_thin_backrun_gnosis | fix | Gnosis の 0xa37d3df3 と参考例あり。手数料30bps・借入費用5bpsの実値、換金見積もり、当方の試算は未確認。 |
| ds_thin_backrun_polygon | fix | 有効な模倣根拠なし。旧根拠2件の除外と収益計上停止を維持。事後観測で won を期待する記述が残る。 |
| ds_unichain_2ab6_blockscan | fix | ノート、関数2個、相手契約あり。完全な本人アドレスと証拠取引が不足。sim_ok 1回で本番検討という条件は現行基準と不一致。 |
| ds_unichain_2ab6_owncall | fix | 本人の150件・16.65ドルは参考値。当方の eth_call 成功と本人の receipt だけでは当方への利益帰属を確認できない。 |
| ds_xvenue_dex_dex_bsc | fix | 同じ会場間裁定を行う稼ぎ手の根拠なし。準備金と gasPrice が実値でも、固定300,000 gas と定積計算による往復は model_only。 |
| ds_xvenue_split_multichain | fix | 記事の出典のみ。稼ぎ手の証拠なし。DexScreener の表示価格と一律0.4%の費用による推定。対象9チェーンの内訳はデータなし。 |

8単位に清算型はなく、資産別清算ボーナスの点検は対象外。Quoter または対応する実行見積もり、当方のガス使用量・ガス価格を揃えた検証結果はデータなし。

送信・署名・秘密鍵取得・割り込みを実行した記録は提示材料にない。実装と実行ログが不足しているため、違反なしとは断定しない。逆方向 Swap の調査は確定済み取引の観測に限定する。

単一チェーンを明記した7単位は全て新規対象外。07:45の対象チェーン制限は新規作成に適用する。個別成績がないため、機会0や24時間の連続稼働を推定できない。新規 demote は見送る。

## DeepSeek への直し方（次回）

前回の修正完了を確認できていない。既存単位の修正要件を以下に残し、コード修正は Opus に引き継ぐ。新規作成は Fable 5.2 が Arbitrum・Ethereum・HyperEVM の ready カードと登録済みの型を使用する。停止済みの探索方式は再作成しない。

1. **全8単位共通・最優先**　判定用の成績表を単位名で抽出し、詳細ログより先に集計を出す。開始・最終成功時刻、直近24時間の runs・errors・機会・positive_verified・純益・won/lost/unknown・検証済み機会の発生日を収録する。試算導入時刻と集計再開始時刻も付ける。名前付き成績行を0→8単位にし、欠測と実測0を区別する。
2. **ds_thin_backrun_bsc_memepools**　3主体の証拠取引・呼び出し先・関数を紐付ける。競合の実測ガスは別集計にする。当方の換金見積もり、同一取引の eth_call、eth_estimateGas、実際のガス価格が揃うまで model_only に限定する。除外主体の混入件数を記録する。
3. **ds_thin_backrun_bsc_multi**　3プールごとに完全な主体アドレスと証拠取引を照合する。実際の投入量で往復見積もりを確認し、memepools と同一の取引は重複計上しない。旧単位の合計を比較基準から外す。
4. **ds_thin_backrun_gnosis**　プール手数料、借入費用、換金額を同一ブロックで確認する。固定費用による推定を model_only に分ける。検出時刻・ブロック・取得取引の順番を記録し、計測開始前の値をデータなしに直す。
5. **ds_thin_backrun_polygon**　confirmed_backruns を観測件数として独立させる。事後観測から won を付けず、good_sign の won 条件を外す。収益計上停止を維持し、旧根拠2件の混入を検査する。
6. **ds_unichain_2ab6_blockscan**　完全な本人アドレス・宛先・関数・証拠取引を照合する。300ブロックの走査範囲、未走査数、該当取引数、試算失敗理由を出す。sim_ok 1回を昇格条件とする記述を削除する。
7. **ds_unichain_2ab6_owncall**　当方の試算アドレスに帰属する資産増減からガス代を控除する。本人の receipt による利益は別集計にする。残高不足・承認不足・状態依存を分け、blockscan と同一の取引は一度だけ数える。
8. **ds_xvenue_dex_dex_bsc**　固定300,000 gas と定積計算に基づく verified_quotes をモデル試算へ分類し直す。同一ブロック・同一投入量の会場別見積もり、往復 eth_call、当方のガス見積もりが揃うまで検証済み機会を計上しない。探索専用を維持する。
9. **ds_xvenue_split_multichain**　対象チェーンを明示する。表示価格差は探索指標に限定し、同一チェーンで両側の実行見積もり、会場別手数料、価格影響、ガス代を確認する。ブリッジ費未確認のチェーン間差と模倣根拠のない試算は収益から除外する。

## 漏斗・直近の scout

**u_earner_follow は fix。** thin_probed は17→0、thin_with_rows は12→0。前々回から22→17→0と減少した。今回は分母0のため取得率を算出できない。調査方式の変更による意図的な停止か、入力の欠落かはデータなし。errors_detail は1→2件。Polygon の invalid_params が続き、Arbitrum で接続リセットが加わった。

copyable は2→2。hemi-0xe54d5ed3、sonic-0x63b7028a のままで、新規対象3チェーンの copyable は0→0。

| 稼ぎ手 | 前→今 | 判断 |
|---|---|---|
| arbitrum-0xa23a2df1 | 1件・＋275.01ドル→1件・＋275.01ドル | 調査優先。価格付き1/1件、ガス0.0604ドル、関数0xe3ead59e。unproven。追加事例と当方の再現結果はデータなし。 |
| arbitrum-0x056485d1 | データなし→データなし | 今回は接続リセット。16:05の1件・＋3.51ドルを今回の成績に繰り越さない。 |
| ethereum-0xc5cb8cbe | 36件・−2,634.10ドル→同値 | 正の割合13.9%、中央値−129.325ドル。no_edge を維持。 |
| ethereum-0xe947edbd | 37件・−166,576.14ドル→同値 | 価格付き30/37件、中央値−0.1038ドル。未評価7件と大幅な負の外れ値の確認待ち。 |
| polygon-0xe66b1a6c | 4件・＋0.55ドル→データなし | invalid_params が継続。新規対象外。 |
| sonic-0x96d9fae5 | 3件・＋189.05ドル→データなし | 今回の掲載範囲では確認できない。新規対象外。 |
| linea-0x3e982097 | 3件・−18.47ドル→6件・−18.53ドル | 価格付き5/6件、正の割合0%。新規対象外。 |
| linea-0x975d81ae | 4件・−10.87ドル→8件・−3.15ドル | 価格付き7/8件、正の割合14.3%。新規対象外。 |
| linea-0xc4ef1525 | 1件・純益データなし→5件・＋7.72ドル | 価格付き4/5件、中央値−0.0238ドル。unproven、新規対象外。 |
| linea-0x3795acf0 | データなし→3件・−10.49ドル | 価格付き2/3件。新規対象外。 |

**u_copy_replay は fix。** runs 33→45、最新回の検査数0→0。累計の機会0→0、positive 0→0、errors 0→0、推定純益0→0ドル。copy_revert 4→6、orig_fail 1→1、copy_ok 0→0。再現失敗は前々回から2→4→6と増加した。対象取引と失敗理由の対応はデータなし。現在価格を用いた過去の再現結果は当時の純益として確定できない。

**u_liq_missed・u_earner_verify は wait。** 市場別清算数、slow_catchable_net_usd、最新検証件数はいずれもデータなし→データなし。停止済みの u_scout_tx_earners と旧 scout の試運転結果は成績から除外する。

### 漏斗の直し方（Opus 向け）

1. **u_earner_follow**　thin_probed の対象総数、対象外理由、処理上限、未処理数を記録する。イベント起点への移行で廃止した集計なら、その旨と代替指標を明記する。Arbitrum の接続リセットは中継の障害記録と照合し、Polygon は要求形式を確認する。
2. **u_copy_replay**　新規入力数・重複除外数・検査数・失敗理由を取引単位で対応付ける。arbitrum-0xa23a2df1 の証拠取引が検査対象に入ったか確認する。直前ブロックの本人側と当方側の試算を分け、当時の価格とガスで再評価する。再現失敗だけから専用契約や元手不足と断定しない。

## 既存 bot の判定

### fix

| 単位 | 前→今 | 判定理由 |
|---|---|---|
| fast_aave_small | Base errors 203→206、Arbitrum errors 319→331、missed 16→16 | Arbitrum は shots 0、liqs_seen 16、watching 4、500ms以内8.8%。Base は shots 0、liqs_seen 14、missed 14。両方で backfill が method_not_supported により停止。Optimism は errors データなし→903、missed データなし→44。 |
| fast_morpho_base | shots 280→285、errors 684→691、eval_errors 842→846、missed_unwatched 115→115 | 今回の won/tie/lost は0/0/0、open_shots 5、watching 223。観測した清算115件が全て未監視。新たな取り逃しは増えていないが、接続タイムアウトが残る。 |
| arb_paper_soneium | model_only_polls 103→163、verified_polls 0→0、log_errors 7→14 | 163回全てモデル試算。表示上の652機会・合計約1.675ドルは除外。ログエラー14件は全て method_not_supported。 |
| keeper_paper_convex | errors 14→16、shots データなし→0 | 461プール中460件の claimable 取得成功。直近は out of gas。best_net_usd 52.6778ドルは検証済み利益に含めない。 |
| keeper_paper_beefy | Base sim_ok データなし→データなし、shots データなし→2、taken データなし→2 | Base の best_net_usd 130.1534ドル、観測報酬2,523.8618ドルは当方の検証済み利益に含めない。Arbitrum は sim_ok 0、shots 0、best_net_usd −0.0409ドル。 |
| liq_morpho_base（試し打ち） | sim_ok・liqs_seen データなし→データなし | サービスは active。P54・P56 のログ取得遅延と試算処理速度の改善を今回の数値で確認できない。 |

### 直し方（Opus 向け）

1. **fast_aave_small**　中継のメソッド非対応と接続失敗をチェーン別に集計する。ログ範囲の分割と対応提供元への切り替え後、backfill の再開地点、未取得区間、errors 増分、監視済み清算数を比較する。Arbitrum の秒単位時刻による誤差を残して速度を評価する。
2. **fast_morpho_base**　未監視115件を借り手未登録・監視条件外・更新遅延・RPC失敗に分ける。未決着5件を確定ログと照合し、eval_errors の原因別件数を出す。監視条件の変更前後で捕捉率と処理時間を比較する。
3. **arb_paper_soneium**　非対応メソッドを特定して中継の対応提供元へ振り分ける。ログ取得失敗時の未走査範囲を保存する。実行可能な往復見積もりと同一取引の試算が通ったものだけ verified に分け、モデル上の652件を成績へ移さない。
4. **keeper_paper_convex**　out of gas の対象プールと呼び出しを記録し、一括読み取りを分割して失敗箇所を特定する。報酬見積もりと当方の試算成功・ガス控除後純益を分ける。本番のガス上限は変更しない。
5. **keeper_paper_beefy**　Base の2件について検出時刻、他者取得時刻、当方の試算成功、報酬の受取先、換金額、ガス代を照合する。sim_ok と positive_verified を詳細な harvester 一覧より先に出す。
6. **liq_morpho_base（試し打ち）**　直近1時間の blocks、logs_calls、liqs_seen、copied、sim_cut、sim_deferred、sim_ok を判定資料に追加する。P54 のログ遅延変更後に u_liq_missed と同じ時間窓で捕捉率を確認する。

### wait

| 単位 | 前→今 | 判断 |
|---|---|---|
| arb_paper_celo | polls データなし→4、verified_polls データなし→0、errors データなし→1 | 他者13件・0.051ドルは除外。現在の継続稼働はデータなし。 |
| arb_paper_ink | polls データなし→5、verified_polls データなし→0、log_errors データなし→2 | 過去の接続失敗と Unknown block あり。最新の更新時刻はデータなし。 |
| arb_paper_robinhood | polls データなし→4、verified_polls データなし→0、errors データなし→1 | 継続稼働と直近の増分はデータなし。 |
| atomic_arb_arb1 | polls データなし→5、verified_polls データなし→0 | 99プール。直近の更新と試算結果はデータなし。 |
| auction_paper_comet | Ethereum の掲載6市場で polls データなし→788〜790、shots データなし→各0 | 掲載範囲の在庫は0〜0.07ドル。全市場の情報と連続稼働時間はデータなし。 |
| keeper_paper_pegkeeper | polls データなし→787、shots データなし→0 | max_gross_usd 0ドル、best_net_usd −0.02ドル。前回値と24時間の連続稼働はデータなし。 |
| liq_flash_l2（試し打ち） | 機会・試算成功・純益 データなし→データなし | 18:00 にサービス active。資産別ボーナス、当方の換金額、ガス控除後純益の最新記録を待つ。 |
| arb-cycle（試し打ち） | 機会・試算成功・純益 データなし→データなし | 18:00 にサービス active。単位別成績との対応はデータなし。 |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2・u_candidate_check | 個別成績 データなし→データなし | 過去のノートに記載あり。現在の稼働状態と成績が確認できるまで保留。 |

冒頭が欠けた runner の成績表に載るその他の単位は、名前・成績ともデータなし。未掲載を機会0と扱わない。keeper_paper_aura、keeper_probe_equilibria、fb_liq_moonwell_base は停止記録があるため、残存する stats を今回の稼働成績に含めない。

### promote

該当なし（0→0）。検証済みの利益機会が5日以上あり、先を越された割合が半分未満と確認できる単位はない。

### demote

新規該当なし（0→0）。DeepSeek の個別成績と連続稼働時間が欠けている。既存 bot では errors が増加したものがあるが、単位全体の機会0の継続や24時間以上の判断材料の停滞を確認できない。古い started と少数の polls だけから連続稼働を認定しない。停止済みの単位は再度 demote しない。

## オーナー向け

- **本番候補・追加停止の提案なし。** 18:00 時点で Base の本番2サービスは active。今回の送信数・実現損益はデータなし。本番の再起動や設定変更は提案しない。
- **有料 RPC は保留。** fast の掲載範囲で勝ちによる推定純益は0ドル。直近24時間の slow_catchable_net_usd と relay_stats の denied はデータなし。公開 RPC が検証済み本番候補を妨げた事例も確認できない。中継の接続失敗とメソッド非対応を先に切り分ける。
- **サーバー増強は不要。** 18:00 時点で総メモリ7,776MB、利用可能6,214MB。留保目標800MBを上回る。新たな資金・鍵・API契約の依頼なし。
- Ethereum の本番ガス上限は現行ルールで0。今回は昇格候補がないため変更判断は不要。作り手の過去の残高不足・文脈超過・HTTP 429 についても、現行の Fable 運用を踏まえ、追加支出は提案しない。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
