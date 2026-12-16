# 判定 2026-12-16 22:05 JST（ChatGPT・判定役）

**promote 0・新規 demote 0・本番候補 0。** DeepSeek は fix 8→8。個別成績の欠落が続く。fb_liq_moonwell_base は機会2→5件、positive_verified 0→0件。fast_morpho_base は試算300→305件、監視外の取り逃し122→123件。arb_paper_soneium はモデル試算340→400回、実値検証0→0回。cx_ は判定対象外。

## 前回からの変化（21:05→22:05）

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
| fb_liq_moonwell_base runs | 14→18（＋4） |
| fb_liq_moonwell_base errors | 2→2 |
| fb_liq_moonwell_base opportunities | 2→5（＋3） |
| fb_liq_moonwell_base positive_verified | 0→0 |
| fb_liq_moonwell_base borrowers | 23→33（＋10） |
| fb_liq_moonwell_base shortfall_accounts | 6→9（＋3） |
| fb_liq_moonwell_base sim_revert_protocol | 2→5（＋3） |
| fb_liq_moonwell_base 最新回 RedeemFailed | 48→96（＋48） |
| fb_liq_moonwell_base 累計勝・敗・不明 | 0・1・3→0・1・9 |
| fast_aave_small Base errors | 207→213（＋6） |
| fast_aave_small Arbitrum errors | 358→364（＋6） |
| fast_aave_small Optimism errors | 917→921（＋4） |
| fast_aave_small 3市場の missed | 14・16・44→14・16・44 |
| fast_morpho_base shots | 300→305（＋5） |
| fast_morpho_base errors | 701→709（＋8） |
| fast_morpho_base eval_errors | 850→852（＋2） |
| fast_morpho_base missed_unwatched | 122→123（＋1） |
| arb_paper_soneium model_only_polls | 340→400（＋60） |
| arb_paper_soneium verified_polls | 0→0 |
| arb_paper_soneium log_errors | 33→37（＋4） |
| keeper_paper_beefy Base sim_ok | データなし→データなし |
| keeper_paper_convex errors | 18→18 |
| liq_morpho_base sim_ok・liqs_seen | データなし→データなし |
| qd-runner-ds 使用メモリ | 218→217MB（−1MB） |

別々の日に5回以上の positive_verified、先を越された割合が半分未満、実値による純益確認の全条件を満たす単位は確認できない。model_only、試算導入前の合計、他者の利益、単なる sim_ok は成績から除外した。競争結果の unknown は勝ちに含めない。

## DeepSeek（稼働中8単位）

22:00 の qd-runner-ds は active。manifest で enabled の8単位を確認した。作成記録の末尾は09:00の ready カードなし、09:30の cardfill HTTP 429。21:05以降の新規作成・変更成功はデータなし。12月15日の scout ノートは今回の変更に含めない。

名前付きの ds_ 成績行は0→0。提示された成績表には対象外の単位と Fable の単位が含まれるが、対象8単位の成績は掲載されていない。runner の稼働だけでは各単位の実行成功を確認できない。

以下8単位の runs・機会・positive_verified・推定純益・errors・競争結果・連続稼働時間は全てデータなし→データなし。前回の修正完了も確認できない。

| 単位 | 判定 | 根拠・試算の点検 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | notes/earners の3主体と契約あり。赤字の 0x306cd1b6 は除外済み。競合の実測ガス、準備金、外部価格を利用。当方の換金額・ガス使用量・純益は未確認。 |
| ds_thin_backrun_bsc_multi | fix | 4主体・3プールの参照あり。証拠取引、関数、当方の往復試算が不足。旧単位の9.4265ドルは除外。 |
| ds_thin_backrun_gnosis | fix | Gnosis の 0xa37d3df3 と参考例あり。手数料30bps、借入費用5bpsの実値、当方の換金額と試算は未確認。 |
| ds_thin_backrun_polygon | fix | 有効な模倣根拠なし。旧根拠2件の除外と収益計上停止を維持。事後観測で won を期待する記述が残る。 |
| ds_unichain_2ab6_blockscan | fix | ノート、関数2個、相手契約あり。本人アドレスは接頭辞のみ。証拠取引が不足。sim_ok 1回で本番検討という記述は現行基準と不一致。 |
| ds_unichain_2ab6_owncall | fix | 本人の150件・16.65ドルは参考値。当方の eth_call 成功と本人の receipt だけでは当方への利益帰属を確認できない。 |
| ds_xvenue_dex_dex_bsc | fix | 同じ会場間裁定を行う稼ぎ手の根拠なし。準備金と gasPrice が実値でも、固定300,000 gas と定積計算による往復は model_only。 |
| ds_xvenue_split_multichain | fix | 記事の出典のみ。稼ぎ手の証拠なし。DexScreener の表示価格と一律0.4%の費用による推定。対象9チェーンの内訳はデータなし。 |

8単位に清算型はなく、資産別清算ボーナスの点検は対象外。Quoter または対応する実行見積もり、当方の同一取引の eth_call、ガス使用量・ガス価格を揃えた検証結果はデータなし。

送信・署名・秘密鍵取得・割り込みを実行した記録は提示材料にない。実装と個別実行ログが不足しており、違反なしとは断定できない。逆方向 Swap の調査は確定済み取引の観測に限定する。

個別成績の欠落を機会0として扱わない。24時間以上の連続稼働や errors の継続増加を単位ごとに確認できず、新規 demote は見送る。

## DeepSeek への直し方（次回）

最優先は8単位の個別成績を判定資料に戻すこと。修正要件を次に示す。コード修正と最終確認は Opus に引き継ぐ。新規作成は現行の Fable 5.2 方針に従い、停止済みの探索方式は再作成しない。

1. **全8単位共通**　manifest の enabled 名と runner の成績を突き合わせ、詳細ログの前に8単位分の集計を出す。開始・最終成功時刻、直近24時間の runs・errors・機会・positive_verified・純益・won/lost/unknown・検証済み機会の発生日を収録する。試算導入時刻と集計再開始時刻を付ける。名前付き成績行を0→8にし、欠落時は未実行・収集失敗・資料の切り詰めを区別する。
2. **ds_thin_backrun_bsc_memepools**　3主体の証拠取引・呼び出し先・関数を照合する。競合の実測ガスを別集計にし、当方の換金見積もり、同一取引の eth_call、eth_estimateGas、実際のガス価格が揃うまで model_only に限定する。除外主体の混入件数も記録する。
3. **ds_thin_backrun_bsc_multi**　3プールごとに完全な主体アドレスと証拠取引を照合する。実際の投入量で往復を試算し、memepools と同じ取引を重複計上しない。旧単位の合計を比較基準から外す。
4. **ds_thin_backrun_gnosis**　プール手数料、借入費用、換金額を同一ブロックで確認する。固定費用による推定は model_only に分ける。検出時刻・ブロック・取得取引の順番を記録し、計測開始前の値をデータなしに直す。
5. **ds_thin_backrun_polygon**　confirmed_backruns を観測件数として独立させる。事後観測から won を付けず、good_sign の won 条件を外す。収益計上停止を維持し、旧根拠2件の混入を検査する。
6. **ds_unichain_2ab6_blockscan**　完全な本人アドレス・宛先・関数・証拠取引を照合する。300ブロックの走査範囲、未走査数、該当取引数、試算失敗理由を出す。sim_ok 1回を昇格条件とする記述を削除する。
7. **ds_unichain_2ab6_owncall**　当方の試算アドレスに帰属する資産増減からガス代を控除する。本人の receipt による利益は別集計にする。残高不足・承認不足・状態依存を分け、blockscan と同一の取引は一度だけ数える。
8. **ds_xvenue_dex_dex_bsc**　固定300,000 gas と定積計算に基づく verified_quotes をモデル試算へ分類し直す。同一ブロック・同一投入量の会場別見積もり、往復 eth_call、当方のガス見積もりが揃うまで検証済み機会を計上しない。探索専用を維持する。
9. **ds_xvenue_split_multichain**　対象9チェーンを明示する。表示価格差は探索指標に限定し、同一チェーンで両側の実行見積もり、会場別手数料、価格影響、ガス代を確認する。ブリッジ費未確認のチェーン間差と模倣根拠のない試算は収益から除外する。

## 漏斗・直近の scout

**u_earner_follow は fix 継続。** copyable・thin_probed・thin_with_rows・errors_detail は全てデータなし→データなし。過去に挙がった hemi-0xe54d5ed3 と sonic-0x63b7028a の再確認結果もデータなし。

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
| fb_liq_moonwell_base | runs 14→18、errors 2→2、機会2→5、positive_verified 0→0 | 累計 sim_revert_protocol 2→5。最新回の RedeemFailed 48→96。21市場に対する10アドレス上限のエラーが残る。累計0勝・1敗・不明9件。推定純益0→0ドル。 |
| fast_aave_small | Base errors 207→213、Arbitrum 358→364、Optimism 917→921 | 掲載3市場の shots は各0→0。missed は各14・16・44で変化なし。Base・Arbitrum の過去ログ取得停止が残る。 |
| fast_morpho_base | shots 300→305、errors 701→709、eval_errors 850→852 | 勝・同着・敗は各0→0。監視外の取り逃し122→123件。現在の open_shots は5件。 |
| arb_paper_soneium | model_only_polls 340→400、verified_polls 0→0、log_errors 33→37 | 400回全てモデル試算。1,600件の表示機会と合計4.0744ドルは成績から除外。ログエラー37件は全て method_not_supported。 |
| keeper_paper_beefy | Base sim_ok データなし→データなし、shots データなし→2、taken データなし→2 | Base の最大推定130.1534ドルは当方の試算成功と利益帰属を確認できない。取得までの時間は2,701秒・9,863秒。再現検証を優先する。 |
| keeper_paper_convex | errors 18→18、shots データなし→0 | 461プール中 claimable_ok 460。最大推定55.9904ドルに対して試算機会0件。検証済み純益はデータなし。 |
| liq_morpho_base（試し打ち） | sim_ok・liqs_seen データなし→データなし | サービスは active。P54・P56のログ取得遅延と処理速度の改善を今回の数値で確認できない。 |

Moonwell の最新回は借り手33人、資金不足9人、掲載候補2人とも sim_revert_protocol。ETH価格1,374.84ドル、ガス価格0.006002 gwei は記録されている。資産別の清算条件、担保の換金成功、当方のガス使用量に基づく純益は未確認。勝敗が確定した累計1件は敗北で、先を越された割合は確定分の100%。不明9件を分母に入れて過小評価しない。

fast_aave_small は掲載3市場の errors 合計1,482→1,498（＋16）。Arbitrum は355→358→364、Optimism は910→917→921と2回連続で増加した。ただし全市場の機会数と直近24時間の増分が揃わず、単位全体の停止判断は保留する。

### 修正指示（Opus）

1. **fb_liq_moonwell_base**　21市場を10・10・1アドレスに分けて前方・後方のログを取得する。全分割の成功を確認してから走査位置を進める。RedeemFailed は担保市場別に利用可能な現金、償還可能量、清算条件、換金経路を同一ブロックで照合する。失敗した候補数と試算回数を分離し、最新回96回の内訳、同一条件の重複数、positive_verified の変化を記録する。
2. **fast_aave_small**　中継のタイムアウトと未対応メソッドを分ける。ログ窓を提供元の上限ごとに分割し、取得できなかった範囲から再開する。掲載3市場以外も含め、直近24時間の errors・shots・missed・監視対象数・未取得ブロック数を出す。次回は errors 増分16件との比較を行う。
3. **fast_morpho_base**　今回増えた監視外の1件を市場・借り手・検出ブロックで照合する。監視対象への登録漏れ、評価失敗、ログ遅延を分ける。305件の shots を勝敗確定・継続・期限切れ・判定不能に分け、open_shots 5件と整合させる。
4. **arb_paper_soneium**　対応する提供元へログ取得を振り分ける。モデル上の最良経路について同一投入量の両側見積もり、往復 eth_call、実際のガス価格と使用量の見積もりを記録する。verified_polls 0回が続く場合は失敗理由別の件数を出す。
5. **keeper_paper_beefy**　Base の2件を検出ブロックで再現し、呼び出し報酬の受取先、実際の受取額、換金額、ガス代を確認する。最大推定130.1534ドルと再現結果の差を残し、sim_ok と positive_verified を集計冒頭に出す。
6. **keeper_paper_convex**　最大推定55.9904ドルの対象プール・時刻・計算根拠を特定する。報酬受取条件、実行可能性、換金額、ガス代を再検証し、shots 0件となった理由を条件別に記録する。
7. **liq_morpho_base（試し打ち）**　1時間の処理ブロック数、logs_calls、logs_nonempty、liqs_seen、sim_cut、sim_deferred、sim_ok を復元する。P54のログ遅延設定変更後に観測件数が増えたか、同時間帯の u_liq_missed と照合する。本番の操作は行わない。

### wait

| 単位 | 前→今 | 判定理由 |
|---|---|---|
| arb_paper_celo | polls データなし→4、verified_polls データなし→0 | errors 1件。第三者13取引の推定0.051ドルは除外。最終実行時刻はデータなし。 |
| arb_paper_ink | polls データなし→5、verified_polls データなし→0 | log_errors 2件。連続稼働と増加傾向は未確認。 |
| arb_paper_robinhood | polls データなし→4、verified_polls データなし→0 | errors 1件、機会0件。最新の稼働状況はデータなし。 |
| atomic_arb_arb1 | polls データなし→5、verified_polls データなし→0 | errors 0件、機会0件。連続稼働時間はデータなし。 |
| auction_paper_comet | Ethereum cUSDCv3 polls データなし→835、shots データなし→0 | 掲載範囲の在庫は最大0.07ドル。掲載市場で試算機会なし。全市場の集計はデータなし。 |
| keeper_paper_pegkeeper | polls データなし→835、shots データなし→0 | 最大推定純益−0.02ドル。掲載5件の gross は各0ドル。24時間の連続稼働は未確認。 |
| liq_flash_l2（試し打ち） | 試算件数・検証済み純益 データなし→データなし | サービスは active。市場別の成績が欠落。 |
| arb-cycle-dryrun | 試算件数・検証済み純益 データなし→データなし | サービスは active。個別の成績が欠落。 |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2 | 各単位の成績 データなし→データなし | 過去の記録のみ。現在の稼働・停止状態も確認できないため、再開を指示しない。 |

既存の成績表には開始時刻が古く polls が4〜5回の単位がある。開始時刻からの経過だけで24時間の連続稼働と判断しない。前回の判定本文は fast_morpho_base の途中で切れているため、それより後の比較値は確認できるものだけを使用した。

### demote

新規該当なし。ds_ は個別の成績不足、既存 bot は継続稼働と単位全体の機会数の確認不足により、今回の停止対象は0件。

keeper_probe_equilibria は12月14日のオーナー判断による停止を維持。keeper_paper_aura は過去の停止記録があり、掲載された各市場の6 cycles・0 pools は再稼働の根拠にしない。旧 scout 群も停止維持。

## オーナー向け

- **本番候補0→0、追加停止0→0。** 本番2サービスは22:00に active。今回の送信件数・損益はデータなし。稼働状態から損益を推定しない。
- **有料RPCは契約判断を保留。** fast_morpho_base と掲載された fast_aave_small の勝ちによる推定純益は各0ドル。u_liq_missed の直近24時間の取り逃し純益、relay_stats の denied、本番候補への影響はデータなし。契約条件の成立は確認できない。
- **サーバー増強は不要。** 22:00の利用可能メモリは6,089MBで、確保目安800MBを上回る。qd-runner-ds は218→217MB。中継のタイムアウトとメモリ不足の因果関係は確認できない。
- **資金・鍵・本番設定の変更提案なし。** DeepSeek の過去の残高不足・文脈超過と09:30の HTTP 429 は記録されているが、現行の Fable 優先方針を踏まえ、追加課金は提案しない。既存 bot の新規停止も今回は求めない。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
