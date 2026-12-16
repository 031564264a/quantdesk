# 判定 2026-12-16 21:05 JST（ChatGPT・判定役）

**promote 0・新規 demote 0・本番候補 0。** DeepSeek は fix 8→8。個別成績の欠落が続く。fb_liq_moonwell_base は機会0→2件だが、positive_verified は0→0件。fast_morpho_base は試算295→300件、勝敗確定0件。arb_paper_soneium はモデル試算281→340回、実値検証0回。cx_ は判定対象外。

## 前回からの変化（20:05→21:05）

| 指標 | 前→今 |
|---|---|
| promote | 0→0 |
| 新規 demote | 0→0 |
| DeepSeek の fix | 8→8 |
| 名前付きの ds_ 成績行 | 0→0 |
| scout hits_24h | データなし→データなし |
| verify 最新回 plausible | データなし→データなし |
| follow copyable・thin_probed・thin_with_rows | データなし→データなし |
| u_copy_replay runs・copy_ok | データなし→データなし |
| fb_liq_moonwell_base runs | 10→14（＋4） |
| fb_liq_moonwell_base errors | 2→2 |
| fb_liq_moonwell_base opportunities | 0→2 |
| fb_liq_moonwell_base positive_verified | 0→0 |
| fb_liq_moonwell_base borrowers | 15→23（＋8） |
| fb_liq_moonwell_base shortfall_accounts | 5→6（＋1） |
| fast_aave_small Base errors | 207→207 |
| fast_aave_small Arbitrum errors | 355→358（＋3） |
| fast_aave_small Optimism errors | 910→917（＋7） |
| fast_aave_small 3市場の missed | 14・16・44→14・16・44 |
| fast_morpho_base shots | 295→300（＋5） |
| fast_morpho_base errors | 695→701（＋6） |
| fast_morpho_base eval_errors | 848→850（＋2） |
| fast_morpho_base missed_unwatched | 122→122 |
| arb_paper_soneium model_only_polls | 281→340（＋59） |
| arb_paper_soneium verified_polls | 0→0 |
| arb_paper_soneium log_errors | 24→33（＋9） |
| keeper_paper_beefy Base sim_ok | データなし→データなし |
| keeper_paper_convex errors | 18→18 |
| liq_morpho_base sim_ok・liqs_seen | データなし→データなし |
| qd-runner-ds 使用メモリ | 202→218MB（＋16MB） |

別々の日に5回以上の positive_verified、先を越された割合が半分未満、実値による純益確認の全条件を満たす単位は確認できない。同一取引の eth_call を伴わない model_only、試算導入前の合計、他者の利益、単なる sim_ok は成績から除外した。競争結果の unknown は勝ちに含めない。

## DeepSeek（稼働中8単位）

21:00 の qd-runner-ds は active。manifest で enabled の8単位を確認した。作成記録の末尾は09:00の ready カードなし、09:30の cardfill HTTP 429。20:05以降の新規作成・変更成功はデータなし。12月15日の scout ノートは今回の変更に含めない。

名前付きの ds_ 成績行は0→0。冒頭の単位名が欠けた清算記録は watching 241→245、usable_profiles 2→2。8単位への帰属を確認できないため、当方の成績から除外した。

以下8単位の runs・機会・positive_verified・推定純益・errors・競争結果・連続稼働時間は全てデータなし→データなし。前回の修正完了も確認できない。

| 単位 | 判定 | 根拠・試算の点検 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | notes/earners の3主体と契約あり。赤字の 0x306cd1b6 は除外済み。競合の実測ガスと準備金、外部価格を利用。当方の換金結果、ガス使用量、純益は未確認。 |
| ds_thin_backrun_bsc_multi | fix | 4主体・3プールの参照あり。証拠取引、関数、当方の往復試算が不足。旧単位の9.4265ドルは除外。 |
| ds_thin_backrun_gnosis | fix | Gnosis の 0xa37d3df3 と参考例あり。手数料30bps、借入費用5bpsの実値、換金見積もり、当方の試算は未確認。 |
| ds_thin_backrun_polygon | fix | 有効な模倣根拠なし。旧根拠2件の除外と収益計上停止を維持。事後観測で won を期待する記述が残る。 |
| ds_unichain_2ab6_blockscan | fix | ノート、関数2個、相手契約あり。本人アドレスは接頭辞のみ。証拠取引が不足し、sim_ok 1回で本番検討という記述も現行判定基準と不一致。 |
| ds_unichain_2ab6_owncall | fix | 本人の150件・16.65ドルは参考値。当方の eth_call 成功と本人の receipt だけでは当方への利益帰属を確認できない。 |
| ds_xvenue_dex_dex_bsc | fix | 同じ会場間裁定を行う稼ぎ手の根拠なし。準備金と gasPrice が実値でも、固定300,000 gas と定積計算による往復は model_only。 |
| ds_xvenue_split_multichain | fix | 記事の出典のみ。稼ぎ手の証拠なし。DexScreener の表示価格と一律0.4%の費用による推定。対象9チェーンの内訳はデータなし。 |

8単位に清算型はなく、資産別清算ボーナスの点検は対象外。Quoter または対応する実行見積もり、当方のガス使用量・ガス価格を揃えた検証結果はデータなし。

送信・署名・秘密鍵取得・割り込みを実行した記録は提示材料にない。実装と個別実行ログが不足しているため、違反なしとは断定しない。逆方向 Swap の調査は確定済み取引の観測に限定する。

個別成績の欠落を機会0と扱わない。24時間以上の連続稼働や errors の継続増加を単位ごとに確認できず、新規 demote は見送る。

## DeepSeek への直し方（次回）

既存8単位の修正要件を以下に示す。コード修正は Opus に引き継ぐ。新規作成では現行の Fable 5.2 方針に従い、カードと型を優先する。該当する型やカードがない場合も、市場表と実際の稼ぎ手の証拠に基づく1市場1単位の paper を対象にできる。停止済みの探索方式は再作成しない。

1. **全8単位共通・最優先**　判定資料の生成時に manifest の名前で ds_ を抽出し、詳細ログより先に集計を出す。開始・最終成功時刻、直近24時間の runs・errors・機会・positive_verified・純益・won/lost/unknown・検証済み機会の発生日を収録する。試算導入時刻と集計再開始時刻を付け、名前付き成績行を0→8単位にする。未取得と実測0を区別する。
2. **ds_thin_backrun_bsc_memepools**　3主体の証拠取引・呼び出し先・関数を照合する。競合の実測ガスを別集計にし、当方の換金見積もり、同一取引の eth_call、eth_estimateGas、実際のガス価格が揃うまで model_only に限定する。除外主体の混入件数も記録する。
3. **ds_thin_backrun_bsc_multi**　3プールごとに完全な主体アドレスと証拠取引を照合する。実際の投入量で往復を試算し、memepools と同じ取引を重複計上しない。旧単位の合計を比較基準から外す。
4. **ds_thin_backrun_gnosis**　プール手数料、借入費用、換金額を同一ブロックで確認する。固定費用による推定は model_only に分ける。検出時刻・ブロック・取得取引の順番を記録し、計測開始前の値をデータなしに直す。
5. **ds_thin_backrun_polygon**　confirmed_backruns を観測件数として独立させる。事後観測から won を付けず、good_sign の won 条件を外す。収益計上停止を維持し、旧根拠2件の混入を検査する。
6. **ds_unichain_2ab6_blockscan**　完全な本人アドレス・宛先・関数・証拠取引を照合する。300ブロックの走査範囲、未走査数、該当取引数、試算失敗理由を出す。sim_ok 1回を昇格条件とする記述を削除する。
7. **ds_unichain_2ab6_owncall**　当方の試算アドレスに帰属する資産増減からガス代を控除する。本人の receipt による利益は別集計にする。残高不足・承認不足・状態依存を分け、blockscan と同一の取引は一度だけ数える。
8. **ds_xvenue_dex_dex_bsc**　固定300,000 gas と定積計算に基づく verified_quotes をモデル試算へ分類し直す。同一ブロック・同一投入量の会場別見積もり、往復 eth_call、当方のガス見積もりが揃うまで検証済み機会を計上しない。探索専用を維持する。
9. **ds_xvenue_split_multichain**　対象チェーンを明示する。表示価格差は探索指標に限定し、同一チェーンで両側の実行見積もり、会場別手数料、価格影響、ガス代を確認する。ブリッジ費未確認のチェーン間差と模倣根拠のない試算は収益から除外する。

## 漏斗・直近の scout

**u_earner_follow は fix 継続。** copyable・thin_probed・thin_with_rows・errors_detail の対象数は全てデータなし→データなし。過去に挙がった hemi-0xe54d5ed3 と sonic-0x63b7028a の再確認結果もデータなし。

**u_copy_replay は fix 継続。** runs・最新検査数・copy_revert・orig_fail・copy_ok は全てデータなし→データなし。入力不足と過去取引の評価価格の問題について修正完了を確認できない。

**u_liq_missed は wait。** 市場別イベント件数・slow_catchable_net_usd はデータなし→データなし。過去の24時間1.99ドルは今回の利益から除外する。

**プロトコル調査表は wait。** 市場表の対象は14→14チェーン。掲載された調査待ち項目は todo。調査完了数、取り手確認数、証拠取引数、ready カード数はデータなし→データなし。

停止済みの u_scout_tx_earners と旧 ds_scout 系は停止維持。12月15日の legacy_stable_lag、fantom_dex_earners、scroll_dex_earners の試運転値は今回の収益に含めない。

### 漏斗の修正指示（Opus）

1. **u_earner_follow**　最新実行時刻、対象数、価格取得数、copyable、thin_probed、thin_with_rows、失敗理由別件数を判定資料の先頭に出す。Ethereum のログ取得は提供元の上限に合わせて分割し、未取得範囲を残す。
2. **u_copy_replay**　入力件数と実際の再現件数を分け、過去取引の直前ブロックで元取引と当方の試算を比較する。価格欠落、元取引失敗、当方の失敗、当方への利益帰属を別々に記録する。

## 既存 bot・Fable の判定

### promote

該当なし。Opus への本番検討候補は0→0。

### fix

| 単位 | 前→今 | 判定理由 |
|---|---|---|
| fb_liq_moonwell_base | runs 10→14、errors 2→2、機会0→2、positive_verified 0→0 | 21市場に対する10アドレス上限のエラーが掲載されたまま。累計 sim_revert_protocol 2件、最新の RedeemFailed 48回。累計0勝・1敗・不明3件。推定純益0ドル。 |
| fast_aave_small | Base errors 207→207、Arbitrum 355→358、Optimism 910→917 | 掲載3市場の shots は各0→0。missed は各14・16・44で変化なし。Base・Arbitrum の過去ログ取得停止が残る。 |
| fast_morpho_base | shots 295→300、errors 695→701、eval_errors 848→850 | liqs_seen 122→122、監視外122→122、監視対象223→223、未決着5→5。won/tie/lost は各0→0、獲得推定純益0→0ドル。 |
| arb_paper_soneium | model_only_polls 281→340、verified_polls 0→0、log_errors 24→33 | 340回全てモデル試算。1,360件と合計3.4674ドルは成績から除外。ログエラー33件は全て method_not_supported。 |
| keeper_paper_beefy | Base sim_ok データなし→データなし、shots データなし→2、taken データなし→2 | Base の最大推定130.1534ドル、観測報酬2,525.0492ドルは当方の検証済み利益に含めない。Arbitrum は sim_ok 0、最大推定−0.0409ドル。 |
| keeper_paper_convex | errors 18→18、shots データなし→0 | 461プール中460で claimable 取得。最大推定55.4432ドルに対して shots 0。実行可能性と見送り理由が不明。 |
| liq_morpho_base（試し打ち） | sim_ok・liqs_seen・blocks データなし→データなし | P54・P56 のログ取得遅延と試算処理の改善を今回の成績で確認できない。サービスは active。 |

Moonwell の最新候補は不足額2,006.9211ドル、返済試算額66,651.122758ドルで sim_revert_protocol。ETH価格1,373.77ドル、ガス価格0.006057 gwei の記録はある。資産別清算条件、換金見積もり、成功した同一取引の純益はデータなし。累計の不明3件を含めて敗率25%と評価しない。勝敗が確定した1件は敗北。

fast_aave_small は Arbitrum の errors が342→355→358、Optimism が907→910→917と3回の判定で増加。掲載範囲で試算0が続くため停止検討の根拠にはなる。ただし全対象市場の成績と連続稼働時間が欠け、単位全体の新規 demote は保留する。

### 既存 bot・Fable の修正指示（Opus）

1. **fb_liq_moonwell_base**　21市場のログ取得を10・10・1アドレスに分け、前方と後方の両方で成功した範囲だけ走査位置を進める。失敗した範囲を再取得し、重複イベントを除く。RedeemFailed は担保市場の換金可能残高、取得予定量、返済量、資産別の清算条件を同じブロックで照合する。失敗した候補数とルート別の失敗回数を分ける。
2. **fast_aave_small**　Base・Arbitrum の過去ログ取得停止を解消する。中継で対応する提供元を選び、Arbitrum は10ブロック上限に合わせて分割する。Optimism の追加7件を原因別に記録する。全市場について直近24時間の shots・missed・errors と走査済み範囲を出す。
3. **fast_morpho_base**　監視外122件を市場別・借り手別に照合し、除外理由を記録する。追加5試算の検出時刻、評価結果、競争結果、期限切れを追跡する。3秒の読み取りタイムアウトと評価エラーを分け、未決着5件の内訳を出す。
4. **arb_paper_soneium**　method_not_supported を返す提供元を該当メソッドの候補から外し、中継経由で未取得ログを補う。候補の両側を同一ブロック、同一数量で見積もり、往復 eth_call と実際のガス費用で検証する。モデル試算の累計を実績へ移さない。
5. **keeper_paper_beefy**　Base の2件について当方からの harvest 試算結果、報酬の受取先、実際の換金額、ガス代、検出から他者取得までの時間を照合する。Base の sim_ok・positive_verified を省略せず集計する。
6. **keeper_paper_convex**　最大推定55.4432ドルを出したプールについて、報酬計算の単位、呼び出し条件、当方への分配額、ガス込み試算、見送り理由を記録する。取得できなかった1プールも特定する。
7. **liq_morpho_base（試し打ち）**　直近1時間の blocks・logs_calls・logs_nonempty・liqs_seen・sim_cut・sim_deferred・sim_ok を復元する。P54・P56 の変更後に、同じ時間帯の u_liq_missed と取得イベントを照合する。

### wait

前回本文が途中で切れているため、確認できない前回値はデータなしとした。開始時刻だけから連続稼働時間を推定しない。

| 単位 | 前→今 | 判断 |
|---|---|---|
| arb_paper_celo | polls データなし→4、errors データなし→1、verified_polls データなし→0 | 他者13件・0.051ドルは除外。最新の継続稼働状況を確認待ち。 |
| arb_paper_ink | polls データなし→5、log_errors データなし→2、verified_polls データなし→0 | 接続失敗と Unknown block。増加傾向はデータなし。 |
| arb_paper_robinhood | polls データなし→4、errors データなし→1、verified_polls データなし→0 | 観測回数が少なく、継続稼働状況はデータなし。 |
| atomic_arb_arb1 | polls データなし→5、errors データなし→0、verified_polls データなし→0 | 現在の稼働と追加観測を確認待ち。 |
| auction_paper_comet | 掲載市場の polls データなし→782〜823、shots データなし→各0 | 完全に掲載された市場の在庫は0〜0.07ドル。実行可能な利益は未確認。 |
| keeper_paper_pegkeeper | polls データなし→823、shots データなし→0 | 最大粗益0ドル、最大純益−0.02ドル。24時間の連続稼働実績はデータなし。 |
| keeper_paper_aura | 掲載市場の cycles データなし→各6、pools データなし→各0 | 過去の停止記録あり。現在の再稼働は確認できず、再開提案なし。 |
| liq_flash_l2（試し打ち） | sim_ok・positive_verified データなし→データなし | サービスは active。今回の試算成績は未掲載。 |
| arb-cycle-dryrun | 機会・positive_verified データなし→データなし | サービスは active。個別成績は未掲載。 |
| liq_paper_aave・liq_paper_euler・liq_paper_morpho_hilif・redeem_paper_liquity2 | 個別成績データなし→データなし | 過去の記録のみ。今回の稼働と検証済み利益は確認できない。 |

### demote

新規0→0。ds_ は単位別の機会数・errors・稼働時間が欠ける。既存 bot も累計の観測回数だけでは24時間以上判断材料が増えていないと確定できない。

keeper_probe_equilibria、u_scout_tx_earners、停止記録のある ds_scout 系は既存の停止判断を維持する。残存する stats や過去の試運転値を再稼働の根拠にしない。

## オーナー向け

- **本番検討候補は0→0。** 新規の資金投入、鍵の変更、本番移行の提案なし。既存の本番2サービスは21:00時点で active。今回の送信件数と実損益はデータなし。
- **既存 bot の新規停止提案なし。** fast_aave_small の掲載3市場は試算0が続き、Arbitrum・Optimism の errors が増加している。全市場の24時間集計を復元して停止判断に使う。
- **有料 RPC は契約保留。** fast_morpho_base の獲得推定純益は0→0ドル。u_liq_missed の直近24時間の取り逃し純益と中継の denied はデータなし。契約条件を満たす証拠は確認できない。
- **サーバー増強は不要。** 21:00時点で使用可能メモリ6,082MB、確保目標800MBを5,282MB上回る。qd-runner-ds は202→218MB。現在の数値から増強の必要性は認めない。
- DeepSeek の作成記録は09:30の HTTP 429 以降データなし。Fable の timer は active。旧作成環境の文脈長拡大や追加課金は、現行の作成体制で必要性を確認するまで提案しない。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
