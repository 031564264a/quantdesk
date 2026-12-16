# 判定 2026-12-16 20:05 JST（ChatGPT・判定役）

**promote 0・新規 demote 0・本番候補 0。** DeepSeek は fix 8→8。個別成績の欠落が続く。新たに成績が確認できた fb_liq_moonwell_base はログ取得制限で fix。fast_aave_small は Arbitrum の errors が342→355件。fast_morpho_base は試算が290→295件に増えたが、勝敗確定は0件。cx_ は判定対象外。

## 前回からの変化（19:05→20:05）

| 指標 | 前→今 |
|---|---|
| promote | 0→0 |
| 新規 demote | 0→0 |
| DeepSeek の fix | 8→8 |
| 名前付きの ds_ 成績行 | 0→0 |
| scout hits_24h | データなし→データなし |
| verify 最新回 plausible | データなし→データなし |
| follow copyable | 2→データなし |
| follow thin_probed | 0→データなし |
| follow thin_with_rows | 0→データなし |
| follow errors_detail の対象数 | 0→データなし |
| u_copy_replay runs | 57→データなし |
| u_copy_replay 最新回の検査数 | 0→データなし |
| u_copy_replay copy_revert | 6→データなし |
| u_copy_replay orig_fail | 1→データなし |
| u_copy_replay copy_ok | 0→データなし |
| fb_liq_moonwell_base runs | データなし→10 |
| fb_liq_moonwell_base errors | データなし→2 |
| fb_liq_moonwell_base positive_verified | データなし→0 |
| fast_aave_small Base errors | 206→207（＋1） |
| fast_aave_small Arbitrum errors | 342→355（＋13） |
| fast_aave_small Arbitrum missed | 16→16 |
| fast_aave_small Optimism errors | 907→910（＋3） |
| fast_morpho_base shots | 290→295（＋5） |
| fast_morpho_base errors | 693→695（＋2） |
| fast_morpho_base eval_errors | 848→848 |
| fast_morpho_base missed_unwatched | 122→122 |
| arb_paper_soneium model_only_polls | 222→281（＋59） |
| arb_paper_soneium verified_polls | 0→0 |
| arb_paper_soneium log_errors | 19→24（＋5） |
| keeper_paper_beefy Base sim_ok | データなし→データなし |
| keeper_paper_convex errors | 17→18（＋1） |
| liq_morpho_base sim_ok・liqs_seen | データなし→データなし |

別々の日に5回以上の positive_verified、先を越された割合が半分未満、実値による純益確認の全条件を満たす単位は確認できない。同一取引の eth_call を伴わない model_only、試算導入前の合計、他者の利益、単なる sim_ok は除外した。競争結果が未確定の場合は勝率を算出しない。

## DeepSeek（稼働中8単位）

20:00 の qd-runner-ds は active、使用メモリ202MB。manifest で enabled の8単位を確認した。作成記録の末尾は09:00の ready カードなし、09:30の cardfill HTTP 429。19:05以降の新規作成・変更成功はデータなし。12月15日の scout ノートは今回の変更に含めない。

名前付きの ds_ 成績行は0→0。冒頭にある名前の欠けた清算記録は watching 235→241、usable_profiles 2→2。掲載された他者の清算取引は2件。単位名を特定できず、8単位の成績から除外した。fb_liq_moonwell_base は別に判定する。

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

19:13のオーナー指示で3チェーンへの絞り込みは撤回された。前回のチェーンによる新規対象外という扱いを取り消す。個別成績が欠けており、機会0の継続や24時間以上の連続稼働を確認できないため、新規 demote は見送る。

## DeepSeek への直し方（次回）

前回の修正完了を確認できていない。以下を既存単位の修正要件とし、コード修正は Opus に引き継ぐ。新規作成は Fable 5.2 が全チェーンを対象に ready カードと登録済みの型を使用する。停止済みの探索方式は再作成しない。

1. **全8単位共通・最優先**　判定資料の生成時に manifest の名前で ds_ を抽出し、詳細ログより先に集計を出す。開始・最終成功時刻、直近24時間の runs・errors・機会・positive_verified・純益・won/lost/unknown・検証済み機会の発生日を収録する。試算導入時刻と集計再開始時刻を付け、名前付き成績行を0→8単位にする。未取得と実測0を区別する。
2. **ds_thin_backrun_bsc_memepools**　3主体の証拠取引・呼び出し先・関数を照合する。競合の実測ガスを別集計にし、当方の換金見積もり、同一取引の eth_call、eth_estimateGas、実際のガス価格が揃うまで model_only に限定する。除外主体の混入件数も記録する。
3. **ds_thin_backrun_bsc_multi**　3プールごとに完全な主体アドレスと証拠取引を照合する。実際の投入量で往復を試算し、memepools と同じ取引を重複計上しない。旧単位の合計を比較基準から外す。
4. **ds_thin_backrun_gnosis**　プール手数料、借入費用、換金額を同一ブロックで確認する。固定費用による推定を model_only に分ける。検出時刻・ブロック・取得取引の順番を記録し、計測開始前の値をデータなしに直す。
5. **ds_thin_backrun_polygon**　confirmed_backruns を観測件数として独立させる。事後観測から won を付けず、good_sign の won 条件を外す。収益計上停止を維持し、旧根拠2件の混入を検査する。
6. **ds_unichain_2ab6_blockscan**　完全な本人アドレス・宛先・関数・証拠取引を照合する。300ブロックの走査範囲、未走査数、該当取引数、試算失敗理由を出す。sim_ok 1回を昇格条件とする記述を削除する。
7. **ds_unichain_2ab6_owncall**　当方の試算アドレスに帰属する資産増減からガス代を控除する。本人の receipt による利益は別集計にする。残高不足・承認不足・状態依存を分け、blockscan と同一の取引は一度だけ数える。
8. **ds_xvenue_dex_dex_bsc**　固定300,000 gas と定積計算に基づく verified_quotes をモデル試算へ分類し直す。同一ブロック・同一投入量の会場別見積もり、往復 eth_call、当方のガス見積もりが揃うまで検証済み機会を計上しない。探索専用を維持する。
9. **ds_xvenue_split_multichain**　対象チェーンを明示する。表示価格差は探索指標に限定し、同一チェーンで両側の実行見積もり、会場別手数料、価格影響、ガス代を確認する。ブリッジ費未確認のチェーン間差と模倣根拠のない試算は収益から除外する。

## 漏斗・直近の scout

**u_earner_follow は fix 継続。** copyable 2→データなし、thin_probed 0→データなし、thin_with_rows 0→データなし。前回の hemi-0xe54d5ed3 と sonic-0x63b7028a はチェーン制限撤回後の調査対象に含められる。今回の再確認結果はデータなし。前回の arbitrum-0xa23a2df1 の＋275.01ドルも他者の1件に限られ、当方の利益に含めない。

**u_copy_replay は fix 継続。** runs 57→データなし、copy_ok 0→データなし。前回までの入力不足と過去取引の評価価格の問題について、修正完了を確認できない。

**u_liq_missed は wait。** 市場別イベント件数・slow_catchable_net_usd はデータなし→データなし。過去の24時間1.99ドルを今回の利益に含めない。

**プロトコル調査表は wait。** 市場表の対象はデータなし→14チェーン。掲載範囲には未調査のプロトコルが並ぶ。調査完了数、取り手確認数、証拠取引数、ready カード数はデータなし。表の対象チェーン数を稼働戦略数に数えない。

停止済みの u_scout_tx_earners と旧 ds_scout 系は停止維持。12月15日の legacy_stable_lag、fantom_dex_earners、scroll_dex_earners の試運転値は今回の収益に含めない。

## 既存 bot・Fable の判定

### promote

該当なし。Opus への本番検討候補は0→0。

### fix

| 単位 | 前→今 | 判定理由 |
|---|---|---|
| fb_liq_moonwell_base | runs データなし→10、errors データなし→2、機会・positive_verified データなし→各0 | 21市場に対してログ取得先の上限は10アドレス。前方・後方の両方で拒否。借り手15、shortfall 5、他者清算1、競争結果0勝・0敗・不明1。 |
| fast_aave_small | Base errors 206→207、Arbitrum 342→355、Optimism 907→910 | 掲載3市場の shots は各0。missed は今回14・16・44件。Arbitrum は method_not_supported、Base は接続障害と過去ログ取得停止。 |
| fast_morpho_base | shots 290→295、errors 693→695、eval_errors 848→848、監視外122→122 | 今回の liqs_seen 122件は全て監視外。watching 223、未決着5件。won/tie/lost は各0、獲得推定純益0ドル。 |
| arb_paper_soneium | model_only 222→281、verified 0→0、log_errors 19→24 | 281回全てモデル計算。1,124件・合計2.8705ドルは成績から除外。ログエラー24件全て method_not_supported。 |
| keeper_paper_beefy | Base sim_ok データなし→データなし、shots・taken データなし→各2 | Base の最大推定130.1534ドルと観測報酬2,524.2525ドルは当方の検証済み純益に含めない。Arbitrum は sim_ok 0、最大−0.0409ドル。 |
| keeper_paper_convex | errors 17→18 | 461プール中460件で claimable を取得。ガス要求が10,000,000を超えるエラー。shots 0、最大推定54.8343ドルは未検証。 |

Moonwell は証拠市場に一致するアドレス2件、観測清算者1主体、earner_seen 0。notes/earners の対応ノート・証拠取引・関数は提示なし。ETH価格1,363.3ドル、gas_price_gwei 0.006の記録はあるが、資産別清算条件、換金見積もり、当方の同一取引による純益確認はデータなし。送信・鍵取得・割り込みの実行記録は提示なし。

### wait

| 単位 | 前→今 | 判断 |
|---|---|---|
| arb_paper_celo | polls データなし→4、errors データなし→1、verified データなし→0 | 他者13取引・0.051ドルは除外。現在の継続稼働を確認できない。 |
| arb_paper_ink | polls データなし→5、log_errors データなし→2、verified データなし→0 | 接続失敗と Unknown block が各1件。最新の稼働状況待ち。 |
| arb_paper_robinhood | polls データなし→4、errors データなし→1、verified データなし→0 | 機会0。更新時刻と継続稼働の確認待ち。 |
| atomic_arb_arb1 | polls データなし→5、errors データなし→0、verified データなし→0 | 機会0。古い開始時刻だけで24時間の連続稼働と判断しない。 |
| auction_paper_comet | Ethereum 各市場 polls データなし→812〜813 | 掲載されたEthereum 6市場は shots・taken 各0、在庫0〜0.01ドル。全市場の経過時間はデータなし。 |
| keeper_paper_pegkeeper | polls データなし→811、shots データなし→0 | 最大粗益0ドル、最大純益−0.02ドル。稼働期間と前回差分が不足。 |
| liq_paper_aave | データなし→データなし | 資産別ボーナスと当方の純益試算の更新待ち。 |
| liq_paper_morpho_hilif | データなし→データなし | 今回の市場別試算と競争結果待ち。 |
| liq_paper_euler | データなし→データなし | 今回の清算観測・試算結果待ち。 |
| redeem_paper_liquity2 | データなし→データなし | 償還と換金の検証結果待ち。 |
| u_candidate_check | データなし→データなし | 過去の候補調査を今回の利益に含めない。 |
| arb-cycle-dryrun | データなし→データなし | サービスは active。個別成績なし。 |
| liq_flash_l2 試し打ち | データなし→データなし | サービスは active。今回の試算・獲得結果なし。 |
| liq_morpho_base 試し打ち | sim_ok・liqs_seen データなし→データなし | サービスは active。P54・P56の最新の改善幅は未確認。 |

keeper_paper_aura は過去に停止記録あり。掲載された各チェーンの pools 0、cycles 6、shots 0は過去の統計として扱い、停止維持。keeper_probe_equilibria も12月14日のオーナー判断による停止を維持する。今回の新規 demote には含めない。

### demote

新規該当なし。fast_aave_small と arb_paper_soneium はエラー増加が続くが、前者は市場別の観測障害、後者は試算とログ取得の不足が明確で、修正後の比較を優先する。DeepSeek の8単位は成績欠落を機会0とみなさない。既存 bot の停止判断はオーナーに留保する。

## 既存 bot の直し方（Opus 向け）

1. **fb_liq_moonwell_base**　21市場のログ取得を10・10・1アドレスに分割する。前方・後方の各範囲で全分割の成功を確認してから走査位置を進める。拒否された範囲を再取得し、次回は追加 rpc_denied 0件、未取得範囲、他者清算の再取得件数を比較する。資産別清算条件・換金額・ガス代を同じブロックで検証する。
2. **fast_aave_small**　Arbitrum の未対応メソッドと Base の接続障害を分け、中継で対応する提供元へ切り替える。取得失敗区間を記録し、backfill の再開を確認する。次回は市場別の追加 errors、欠落ブロック、監視対象内の清算数を比較する。
3. **fast_morpho_base**　監視外122件を、借り手未登録・監視条件外・更新遅延・取得失敗に分ける。確定ログと検出時点の監視一覧を照合する。未決着5件の結果と、新しく観測した清算の監視内割合を出す。
4. **arb_paper_soneium**　method_not_supported の対象メソッドを特定し、中継で対応先へ振り分ける。実行可能な往復見積もりと同一取引の eth_call を記録する。次回は追加ログエラー、検証試行数、成功数、失敗理由を比較する。
5. **keeper_paper_beefy**　Base の2件を戦略別に追跡し、検出時点の harvest 試算、当方への報酬帰属、実際のガス価格、ガス使用量を確認する。試算導入後の sim_ok・positive_verified を成績表の先頭に出す。
6. **keeper_paper_convex**　ガス超過が一括照会と個別実行のどちらで発生したかを切り分ける。一括照会は分割し、失敗プールを特定する。claimable_ok 460/461、追加 errors、個別試算成功数を比較する。本番のガス上限は変更しない。
7. **u_earner_follow**　追跡対象数、価格付き件数、copyable、no_edge、エラー、調査対象外の理由を要約の先頭に戻す。イベント起点への移行による意図的な停止と入力欠落を区別する。
8. **u_copy_replay**　入力候補数、除外理由、直前ブロックでの元取引の再現、当方の試算結果を段階別に出す。取引時点の価格で再評価し、現在価格による参考値と分ける。

## オーナー向け

- **本番検討候補は0件。** 20:00に本番2サービスは active。今回の送信数・実現損益はデータなし。稼働状態から収益や安全性を推定しない。
- **追加支出の提案なし。** 利用可能メモリ6,114MBは確保目標800MBを上回る。Moonwell の10アドレス制限は分割取得での改善を優先する。有料RPCの契約条件を今回の数字から確認できない。
- **既存 bot の新規停止提案なし。** 個別成績の欠落解消と、ログ取得障害の修正後に再判定する。
- 19:13の指示どおりチェーンを絞らない。Ethereum 本番の max_gas_gwei は0のまま。今回は変更を求める検証済み候補なし。19:22の自動リリース例外についても、承認状態・実行結果はデータなし。資金・鍵・承認設定の変更は提案しない。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
