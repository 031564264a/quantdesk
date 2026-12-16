# 判定 2026-12-16 23:05 JST（ChatGPT・判定役）

**promote 0・新規 demote 0・本番候補 0。** DeepSeek は fix 8→8。個別成績の欠落が続く。fb_liq_moonwell_base は機会5→13件に増えたが、positive_verified は0→0件。fast_morpho_base は試算305→310件、勝敗確定0件。arb_paper_soneium はモデル試算400→459回、実値検証0→0回。cx_ は判定対象外。

## 前回からの変化（22:05→23:05）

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
| fb_liq_moonwell_base runs | 18→22（＋4） |
| fb_liq_moonwell_base errors | 2→2 |
| fb_liq_moonwell_base opportunities | 5→13（＋8） |
| fb_liq_moonwell_base positive_verified | 0→0 |
| fb_liq_moonwell_base borrowers | 33→55（＋22） |
| fb_liq_moonwell_base shortfall_accounts | 9→15（＋6） |
| fb_liq_moonwell_base sim_revert_protocol | 5→13（＋8） |
| fb_liq_moonwell_base 最新回 RedeemFailed | 96→192（＋96） |
| fb_liq_moonwell_base 累計勝・敗・不明 | 0・1・9→0・1・9 |
| fast_aave_small Base errors | 213→214（＋1） |
| fast_aave_small Arbitrum errors | 364→378（＋14） |
| fast_aave_small Optimism errors | 921→926（＋5） |
| fast_aave_small 3市場の missed | 14・16・44→14・16・44 |
| fast_morpho_base shots | 305→310（＋5） |
| fast_morpho_base errors | 709→715（＋6） |
| fast_morpho_base eval_errors | 852→855（＋3） |
| fast_morpho_base missed_unwatched | 123→123 |
| arb_paper_soneium model_only_polls | 400→459（＋59） |
| arb_paper_soneium verified_polls | 0→0 |
| arb_paper_soneium log_errors | 37→39（＋2） |
| keeper_paper_beefy Base sim_ok | データなし→データなし |
| keeper_paper_convex errors | 18→18 |
| liq_morpho_base sim_ok・liqs_seen | データなし→データなし |
| qd-runner-ds 使用メモリ | 217→225MB（＋8MB） |

別々の日に5回以上の positive_verified、先を越された割合が半分未満、実値による純益確認の全条件を満たす単位は確認できない。model_only、試算導入前の合計、他者の利益、単なる sim_ok は成績から除外した。unknown は勝ちに含めない。22:35の自動本番化方針についても、今回の判定基準は変更しない。

## DeepSeek（稼働中8単位）

23:00 の qd-runner-ds は active。manifest では8単位が enabled。作成記録の末尾は09:00の ready カードなし、09:30の cardfill HTTP 429。22:05以降の新規作成・変更成功はデータなし。12月15日の scout ノートは今回の変更に含めない。

名前付きの ds_ 成績行は0→0。今回も対象8単位の成績が掲載されていない。runner の稼働と個別単位の実行成功は区別する。

以下8単位の runs・機会・positive_verified・推定純益・errors・競争結果・連続稼働時間は全てデータなし→データなし。manifest に残る課題に基づき fix を継続する。

| 単位 | 判定 | 根拠・試算の点検 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | notes/earners の3主体・契約あり。赤字の 0x306cd1b6 は除外済み。競合の実測ガスと準備金・外部価格を使うが、当方の換金額・ガス使用量・純益は未確認。 |
| ds_thin_backrun_bsc_multi | fix | 4主体・3プールの参照あり。証拠取引、関数、当方の往復試算が不足。旧単位の9.4265ドルは除外。 |
| ds_thin_backrun_gnosis | fix | Gnosis の 0xa37d3df3 と参考例あり。手数料30bps、借入費用5bpsの実値、当方の換金額と試算は未確認。 |
| ds_thin_backrun_polygon | fix | 有効な模倣根拠なし。旧根拠2件の除外と収益計上停止を維持。事後観測で won を期待する記述が残る。 |
| ds_unichain_2ab6_blockscan | fix | ノート、関数2個、相手契約あり。本人アドレスは接頭辞のみ。証拠取引が不足。sim_ok 1回で本番検討という記述は現行基準と不一致。 |
| ds_unichain_2ab6_owncall | fix | 本人の150件・16.65ドルは参考値。当方の eth_call 成功と本人の receipt だけでは当方への利益帰属を確認できない。 |
| ds_xvenue_dex_dex_bsc | fix | 同じ会場間裁定を行う稼ぎ手の根拠なし。準備金・gasPrice が実値でも、固定300,000 gas と定積計算による往復は model_only。 |
| ds_xvenue_split_multichain | fix | 記事の出典のみ。稼ぎ手の証拠なし。DexScreener の表示価格と一律0.4%の費用による推定。対象9チェーンの内訳はデータなし。 |

8単位に清算型はなく、資産別清算ボーナスの点検は対象外。Quoter または対応する実行見積もり、当方の同一取引の eth_call、ガス使用量・ガス価格を揃えた検証結果はデータなし。

提示材料に送信・署名・秘密鍵取得・割り込みを実行した記録はない。実装と個別実行ログが不足しており、違反なしとは断定できない。逆方向 Swap の調査は確定済み取引の観測に限定する。

個別成績の欠落を機会0として扱わない。24時間以上の連続稼働や errors の継続増加を単位ごとに確認できず、新規 demote は見送る。

## DeepSeek への直し方（次回）

最優先は8単位の個別成績を判定資料に戻すこと。次の修正要件を引き継ぎ、コード修正と最終確認は Opus が担当する。新規作成は現行の Fable 5.2 方針に従う。

1. **全8単位共通**　manifest の enabled 名と runner の成績を突き合わせ、詳細ログより先に8単位分の集計を出す。名前付き成績行を0→8にする。開始・最終成功時刻、直近24時間の runs・errors・機会・positive_verified・純益・won/lost/unknown・検証済み機会の発生日、試算導入時刻を収録する。未実行・収集失敗・資料の切り詰めを区別する。
2. **ds_thin_backrun_bsc_memepools**　3主体の証拠取引・呼び出し先・関数を照合する。競合のガス代を別集計にし、当方の換金見積もり、同一取引の eth_call、eth_estimateGas、実際のガス価格が揃うまで model_only に限定する。除外主体の混入件数を記録する。
3. **ds_thin_backrun_bsc_multi**　3プールごとに完全な主体アドレス、証拠取引、関数を記録する。実際の投入量で往復を試算し、memepools と重複する取引を一度だけ数える。旧単位の合計は比較対象から外す。
4. **ds_thin_backrun_gnosis**　プール手数料、借入費用、換金額を同一ブロックで確認する。固定費用による推定は model_only に分ける。検出時刻・ブロック・取得取引の順番を記録し、計測開始前の値をデータなしに訂正する。
5. **ds_thin_backrun_polygon**　confirmed_backruns を観測件数として独立させる。事後観測から won を付けず、good_sign の won 条件を削除する。収益計上停止を維持し、旧根拠2件の混入を検査する。
6. **ds_unichain_2ab6_blockscan**　完全な本人アドレス・宛先・関数・証拠取引を照合する。300ブロックの走査範囲、未走査数、該当取引数、試算失敗理由を出す。sim_ok 1回を昇格条件とする記述を削除する。
7. **ds_unichain_2ab6_owncall**　当方の試算アドレスに帰属する資産増減からガス代を控除する。本人の receipt による利益は別集計にする。残高不足・承認不足・状態依存を分け、blockscan と同一の取引は重複計上しない。
8. **ds_xvenue_dex_dex_bsc**　固定300,000 gas と定積計算に基づく verified_quotes をモデル試算へ分類し直す。同一ブロック・同一投入量の会場別見積もり、往復 eth_call、当方のガス見積もりが揃うまで検証済み機会を計上しない。探索専用を維持する。
9. **ds_xvenue_split_multichain**　対象9チェーンを明示する。表示価格差は探索指標に限定し、同一チェーンで両側の実行見積もり、会場別手数料、価格影響、ガス代を確認する。ブリッジ費未確認のチェーン間差と模倣根拠のない試算は収益から除外する。

## 漏斗・直近の scout

**u_earner_follow は fix 継続。** copyable・thin_probed・thin_with_rows・errors_detail は全てデータなし→データなし。過去に挙がった hemi-0xe54d5ed3 と sonic-0x63b7028a の再確認結果もデータなし。

**u_copy_replay は fix 継続。** runs・最新検査数・copy_revert・orig_fail・copy_ok は全てデータなし→データなし。入力不足と過去取引の評価価格の問題について修正完了を確認できない。

**u_liq_missed は wait。** 市場別イベント件数・slow_catchable_net_usd はデータなし→データなし。過去の24時間1.99ドルは今回の利益から除外する。

**プロトコル調査表は wait。** 市場表は14→14チェーン。掲載された調査待ち項目は todo。調査完了数、取り手確認数、証拠取引数、ready カード数はデータなし→データなし。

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
| fb_liq_moonwell_base | runs 18→22、errors 2→2、機会5→13、positive_verified 0→0 | sim_revert_protocol 5→13。最新回の RedeemFailed 96→192。21市場に対する10アドレス上限のエラーが残る。累計0勝・1敗・不明9件。推定純益0→0ドル。 |
| fast_aave_small | Base errors 213→214、Arbitrum 364→378、Optimism 921→926 | 掲載3市場で errors 合計1,498→1,518。missed 合計74→74。現在の shots は各0件。タイムアウトと過去ログ取得停止が残る。 |
| fast_morpho_base | shots 305→310、errors 709→715、eval_errors 852→855 | missed_unwatched 123→123。現在の liqs_seen 123件が全て監視外。勝・同着・敗は現在0・0・0、open_shots 5件、勝ち純益0ドル。 |
| arb_paper_soneium | model_only_polls 400→459、verified_polls 0→0、log_errors 37→39 | 現在の1,836機会・合計4.6713ドルは全てモデル値として除外。ログエラー39件は method_not_supported。 |
| keeper_paper_beefy | Base sim_ok データなし→データなし、shots データなし→2、taken データなし→2 | Base の最大推定130.1534ドルは当方の検証済み収益に含めない。Arbitrum は現在 sim_ok 0、最大純益−0.0409ドル。 |
| keeper_paper_convex | errors 18→18、shots データなし→0 | 461プール中 claimable_ok 460。最大推定56.8604ドルと shots 0件の関係が不明。検証済み純益はデータなし。 |
| liq_morpho_base（試し打ち） | sim_ok・liqs_seen データなし→データなし | P54・P56 の改善後の進捗が判定資料にない。サービスは active。過去の進捗を今回の値として使用しない。 |

### 修正指示（Opus・Fable）

1. **fb_liq_moonwell_base**　21市場のログ取得を10・10・1アドレスに分け、前進・遡及の両方で取得成功後に走査位置を更新する。最新回の4候補について、担保市場の換金可能額、交換レート、清算条件、返済可能額、資産別の清算報酬と手数料を同一ブロックで確認する。RedeemFailed を市場・返済量別に集計し、同じ失敗の重複試算を抑える。最新のガス価格0.006004 gwei と ETH 1,366.72ドルは記録されているが、換金完了・ガス使用量・純益の確認が必要。最新回のログエラーと累計 errors 2件の集計差も調べる。
2. **fast_aave_small**　Arbitrum の errors ＋14を優先する。ログ窓を提供元の許容範囲に分け、method_not_supported とタイムアウトを別集計する。監視対象数、未取得ブロック、清算時の監視有無、shots に進まない理由を市場別に残す。
3. **fast_morpho_base**　監視外123件を借り手未登録・監視条件外・更新遅延・ログ欠落に分ける。open_shots 5件の検出時刻、ブロック、競争結果、期限切れ理由を追跡する。評価失敗と3秒タイムアウトの重複を確認する。
4. **arb_paper_soneium**　ログ取得対応の提供元へ切り替え、未取得範囲を記録する。最大モデル純益は現在0.01036ドル程度なので、実際の投入量で両側の Quoter 相当の見積もり、同一取引の eth_call、ガス代を確認する。verified_polls 0→1以上を次の確認点とする。
5. **keeper_paper_beefy**　Base の2件について検出時刻、対象戦略、当方への報酬、実際の換金額、試算成否、ガス代を出す。taken までの2,701秒・9,863秒は競争判定の材料として保存する。sim_ok と positive_verified を資料の先頭へ移す。
6. **keeper_paper_convex**　最大推定56.8604ドルの対象プールと記録時刻を特定し、現在の請求可能額、当方の受取額、同一取引の eth_call、ガス代、shots に進まない理由を照合する。試算導入前の最大値を別集計にする。
7. **liq_morpho_base**　試し打ちの直近1時間の blocks・logs_calls・liqs_seen・sim_ok・sim_cut・sim_deferred と最新ブロックとの差を復元する。P54 のログ遅延対策と P56 の試算時間制限を同じ時間窓で比較する。

### wait

| 単位 | 前→今 | 判定理由 |
|---|---|---|
| arb_paper_celo | polls データなし→4、verified_polls データなし→0 | errors 1。競合13取引・0.051ドルは当方の利益から除外。最新稼働時刻はデータなし。 |
| arb_paper_ink | polls データなし→5、verified_polls データなし→0 | errors 0、log_errors 2。直近の増減と連続稼働時間はデータなし。 |
| arb_paper_robinhood | polls データなし→4、verified_polls データなし→0 | errors 1。古い集計の可能性があり、現在の実行状況を確認するまで保留。 |
| atomic_arb_arb1 | polls データなし→5、verified_polls データなし→0 | errors 0。現在の連続稼働を確認できない。 |
| auction_paper_comet | Ethereum cUSDCv3 polls データなし→847、shots データなし→0 | 掲載範囲で試算機会なし。最大純益はデータなし。記載された在庫は最大0.07ドル。 |
| keeper_paper_pegkeeper | polls データなし→847、shots データなし→0 | 現在の最大純益−0.02ドル、最大粗利0ドル。24時間の連続稼働と前回差はデータなし。 |
| liq_flash_l2（試し打ち） | sim_ok・positive_verified データなし→データなし | サービスは active。市場別の試算結果は未掲載。 |
| arb-cycle-dryrun | 機会・検証済み純益 データなし→データなし | サービスは active。個別成績は未掲載。 |
| liq_paper_aave・liq_paper_euler・liq_paper_morpho_hilif・redeem_paper_liquity2・u_candidate_check | 各単位の runs・機会・検証済み純益 データなし→データなし | 過去の記録に登場するが、今回の稼働状況と成績は未掲載。稼働中とは断定しない。 |

既存 runner の資料は調査表の途中から始まり、全単位の一覧が欠けている。未掲載の単位は成績データなしとして判定保留。次回は全 enabled 単位の名前・最終成功時刻・集計を先に掲載する。

### demote

新規該当なし。既存の keeper_probe_equilibria、keeper_paper_aura、u_scout_tx_earners、停止済み ds_scout 系は停止維持。旧 stats の掲載だけでは再稼働と判断しない。

fast_aave_small は掲載3市場で errors が2回連続増加し、今回は合計＋20件。掲載外市場を含む単位全体の機会数と24時間の進捗が不足しているため、今回は fix。既存 bot の停止はオーナー判断とする。

## オーナー向け

- **本番検討候補0件。** 22:35の自動本番化方針に関して、今回の資料から検証済みのプラスを確認できる新規候補はない。自動審査で model_only・他者利益・試算導入前の合計が混入しないことを Opus が確認する。
- **追加支出・サーバー増強の提案なし。** 23:00 の利用可能メモリは5,993MB。確保目標800MBを上回る。中継は active だが、denied 件数と提供元別の遅延はデータなし。
- **有料 RPC は保留。** fast 系の掲載範囲で勝ち純益0ドル。u_liq_missed の直近24時間の取り逃し純益はデータなし。契約条件の成立を確認できない。
- **資金・鍵・既存 bot 停止の新規判断依頼なし。** 本番2サービスは active。今回の送信数・実現損益はデータなし。過去の送信0・損失0を今回の値として扱わない。
- **最優先は判定資料の復旧。** DeepSeek 8単位の個別成績が引き続き0行。成績欠落の解消と Moonwell の換金失敗の切り分けを優先する。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
