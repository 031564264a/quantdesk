# 判定 2026-12-17 07:05 JST（ChatGPT・判定役）

**promote 0・新規 demote 0・本番候補 0。** DeepSeek は fix 8→8。fb_liq_moonwell_base で検証済みプラス1件、推定純益0.0468ドルを確認した。累計の競争結果は勝ち0・負け21・不明114。fast_morpho_base の監視外取り逃しは300→318件。arb_paper_soneium はモデル試算639→937回、実値検証0→0回。cx_ は判定対象外。

## 前回からの変化（12月17日02:05→07:05）

前回資料との間隔は5時間。途中の判定はデータなし。以下の増減は5時間分の差として扱う。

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
| 市場表のチェーン数 | 18→18 |
| fb_liq_moonwell_base runs | データなし→430 |
| fb_liq_moonwell_base errors | データなし→8 |
| fb_liq_moonwell_base opportunities | データなし→414 |
| fb_liq_moonwell_base positive_verified | データなし→1 |
| fb_liq_moonwell_base 累計推定純益 | データなし→0.0468ドル |
| Moonwell borrowers | 346→685（＋339） |
| Moonwell shortfall_accounts | 191→429（＋238） |
| Moonwell sim_revert_protocol | 122→402（＋280） |
| Moonwell 最新回 sim_positive_now | 0→0 |
| Moonwell 累計勝・敗・不明 | 0・11・96→0・21・114 |
| fast_aave_small Base errors | 214→218（＋4） |
| fast_aave_small Arbitrum errors | 418→516（＋98） |
| fast_aave_small Optimism errors | 936→948（＋12） |
| fast_aave_small 3市場の missed | 41・30・44→41・33・49 |
| fast_morpho_base shots | 325→350（＋25） |
| fast_morpho_base errors | 719→735（＋16） |
| fast_morpho_base eval_errors | 859→868（＋9） |
| fast_morpho_base missed_unwatched | 300→318（＋18） |
| arb_paper_soneium model_only_polls | 639→937（＋298） |
| arb_paper_soneium verified_polls | 0→0 |
| arb_paper_soneium log_errors | 54→76（＋22） |
| keeper_paper_beefy Base sim_ok | データなし→データなし |
| keeper_paper_convex errors | 18→21（＋3） |
| liq_morpho_base sim_ok・liqs_seen | データなし→データなし |
| qd-runner-ds 使用メモリ | 240→248MB（＋8MB） |

前回の Moonwell は単位名が欠けた成績断片。今回の名前付き集計と共通する項目だけを参考比較した。前回の intent にも同額の0.0468ドルがあるため、今回の5時間で新たに利益が発生したとは判定しない。

別々の日に5回以上の positive_verified、先を越された割合が半分未満、実値による純益確認の全条件を満たす単位はない。model_only、試算導入前の合計、他者の利益、単なる sim_ok、intent の重複記載は成績から除外した。unknown は勝ちに含めない。

## DeepSeek（稼働中8単位）

07:00 の qd-runner-ds は active。manifest は8単位が enabled。作成記録の末尾は12月16日09:00の ready カードなし、09:30の cardfill HTTP 429。前回以降の新規作成・変更成功はデータなし。12月15日の scout ノートは今回の変更に含めない。

名前付きの ds_ 成績行は0→0。成績表の冒頭にある Scroll の断片は単位名を特定できないため、いずれの ds_ にも割り当てない。

以下8単位の runs・機会・positive_verified・推定純益・errors・競争結果・連続稼働時間は全てデータなし→データなし。manifest の未解決事項に基づき fix を継続する。

| 単位 | 判定 | 根拠・試算の点検 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | notes/earners の3主体・契約あり。赤字の 0x306cd1b6 は除外済み。競合の実測ガスと準備金・外部価格を使用する設計。当方の換金額・ガス使用量・純益は未確認。 |
| ds_thin_backrun_bsc_multi | fix | 4主体・3プールの参照あり。証拠取引、関数、当方の往復試算が不足。旧単位の9.4265ドルは除外。 |
| ds_thin_backrun_gnosis | fix | Gnosis の 0xa37d3df3 と参考例あり。手数料30bps・借入費用5bpsの実値、換金額、当方の試算は未確認。 |
| ds_thin_backrun_polygon | fix | 有効な模倣根拠なし。旧根拠2件の除外と収益計上停止を維持。事後観測で won を期待する記述が残る。 |
| ds_unichain_2ab6_blockscan | fix | ノート、関数2個、相手契約あり。本人アドレスは接頭辞のみ。証拠取引が不足。sim_ok 1回で本番検討という記述は現行判定基準と不一致。 |
| ds_unichain_2ab6_owncall | fix | 本人の150件・16.65ドルは参考値。当方の eth_call 成功と本人の receipt だけでは当方への利益帰属を確認できない。 |
| ds_xvenue_dex_dex_bsc | fix | 同じ会場間裁定を行う稼ぎ手の根拠なし。準備金・gasPrice が実値でも、固定300,000 gas と定積計算による往復は model_only。 |
| ds_xvenue_split_multichain | fix | 記事の出典のみ。稼ぎ手の証拠なし。DexScreener の表示価格と一律0.4%の費用による推定。対象9チェーンの内訳はデータなし。 |

8単位に清算型はなく、資産別清算ボーナスの点検は対象外。Quoter または対応する実行見積もり、当方の同一取引の eth_call、ガス使用量・ガス価格を揃えた検証結果はデータなし。notes/earners は manifest 上の参照のみ確認でき、ノート本文と証拠取引の独立確認はできない。

提示された ds_ の材料に送信・署名・秘密鍵取得・割り込みの実行記録はない。実装と個別ログが不足しており、違反なしとは断定できない。反対方向 Swap の調査は確定済み取引の観測に限定する。

成績の欠落を機会0として扱わない。単位ごとの24時間以上の連続稼働や errors の継続増加を確認できず、新規 demote は見送る。

## DeepSeek への直し方（次回）

最優先は8単位の個別成績を判定資料に戻すこと。以下を修正要件として引き継ぎ、コード修正と最終確認は Opus が担当する。新規作成は現行の Fable 5.2 方針に従う。

1. **全8単位共通**　manifest の enabled 名と runner の集計を突き合わせる。長い詳細ログより先に名前付き集計を掲載し、掲載行を0→8にする。開始・最終成功時刻、直近24時間の runs・errors・機会・positive_verified・純益・won/lost/unknown、検証済み機会の発生日、試算導入時刻を記録する。未実行・収集失敗・資料切り詰めを区別する。
2. **ds_thin_backrun_bsc_memepools**　3主体の証拠取引・呼び出し先・関数を照合する。競合のガス代を別集計にし、当方の換金見積もり、同一取引の eth_call、eth_estimateGas、実際のガス価格が揃うまで model_only に限定する。除外主体の混入件数を出す。
3. **ds_thin_backrun_bsc_multi**　3プールごとに完全な主体アドレス、証拠取引、関数を記録する。実際の投入量で往復を試算し、memepools と重複する取引を一度だけ数える。旧単位の合計は比較対象から外す。
4. **ds_thin_backrun_gnosis**　プール手数料・借入費用・換金額を同一ブロックで確認する。固定費用による推定を model_only に分ける。検出時刻・ブロック・取得取引の順番を記録し、計測開始前の値をデータなしに訂正する。
5. **ds_thin_backrun_polygon**　confirmed_backruns を観測件数として独立させる。事後観測から won を付けず、good_sign の won 条件を削除する。収益計上停止を維持し、旧根拠2件の混入を検査する。
6. **ds_unichain_2ab6_blockscan**　完全な本人アドレス・宛先・関数・証拠取引を照合する。300ブロックの走査範囲、未走査数、該当取引数、試算失敗理由を出す。sim_ok 1回を昇格条件とする記述を削除する。
7. **ds_unichain_2ab6_owncall**　当方の試算アドレスに帰属する資産増減からガス代を控除する。本人の receipt による利益は別集計にする。残高不足・承認不足・状態依存を分け、blockscan と同一の取引は重複計上しない。
8. **ds_xvenue_dex_dex_bsc**　固定300,000 gas と定積計算に基づく verified_quotes をモデル試算へ分類し直す。同一ブロック・同一投入量の会場別見積もり、往復 eth_call、当方のガス見積もりが揃うまで検証済み機会を計上しない。探索専用を維持する。
9. **ds_xvenue_split_multichain**　対象9チェーンを明示する。表示価格差は探索指標に限定し、同一チェーンで両側の実行見積もり、会場別手数料、価格影響、ガス代を確認する。ブリッジ費未確認のチェーン間差と模倣根拠のない試算は収益から除外する。

## 漏斗・直近の scout

**u_earner_follow は fix 継続。** copyable・thin_probed・thin_with_rows・errors_detail は全てデータなし→データなし。過去の候補の再確認結果もデータなし。

**u_copy_replay は fix 継続。** runs・最新検査数・copy_revert・orig_fail・copy_ok は全てデータなし→データなし。入力不足と過去取引の評価価格について修正完了を確認できない。

**u_liq_missed は wait。** 市場別イベント件数・slow_catchable_net_usd はデータなし→データなし。過去の24時間1.99ドルは今回の利益から除外する。

**プロトコル調査表は wait。** 市場表は18→18チェーン。掲載された調査待ち項目は todo。調査完了数、取り手確認数、証拠取引数、ready カード数はデータなし→データなし。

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
| fb_liq_moonwell_base | positive_verified データなし→1、累計純益データなし→0.0468ドル、勝・敗・不明0・11・96→0・21・114 | 検証済みプラスは1件。勝敗判明分の敗率は21/21＝100%。最新回は429件中428件をスキップし、budget_cut 1。 |
| fast_aave_small | 3市場の errors 合計1,568→1,682（＋114）、missed 合計115→123（＋8） | 掲載3市場とも shots 0。Arbitrum の errors が98件増加。未対応メソッド、タイムアウト、提供元のアクセス拒否が残る。 |
| fast_morpho_base | shots 325→350、監視外300→318、errors 719→735、eval_errors 859→868 | 観測清算318件が全て監視外。勝・同着・負けは今回0・0・0、未決着5件。監視対象の選定と結果照合が必要。 |
| arb_paper_soneium | model_only 639→937、verified 0→0、log_errors 54→76 | 全937回がモデル試算。3,748機会・合計9.4066ドルは除外。ログエラー76件中75件が method_not_supported。 |
| keeper_paper_beefy | Base sim_ok データなし→データなし、shots データなし→2、taken データなし→2 | Base の最大推定130.1534ドルと観測報酬3,305.5346ドルの当方への帰属が未確認。Arbitrum は sim_ok 0、最大推定−0.0392ドル。 |
| keeper_paper_convex | errors 18→21、shots データなし→0 | 最大推定60.677ドルでも試行0件。461プール中460件で claimable 取得。out of gas が残る。 |
| arb_paper_ink | polls データなし→5、verified データなし→0、log_errors データなし→2 | 接続失敗と Unknown block が発生。短い集計の更新状況も確認できない。 |
| arb_paper_celo | polls データなし→4、errors データなし→1、verified データなし→0 | プール探索中の接続切断あり。他者の裁定13件・0.051ドルは除外。 |
| arb_paper_robinhood | polls データなし→4、errors データなし→1、verified データなし→0 | エラーの詳細と最終成功時刻が不足。400プールの監視継続を確認できない。 |

Moonwell の累計414機会は検証済みプラス414件を意味しない。集計上の positive_verified は1件。最新回は sim_positive_now 0、open_episodes 0、candidates 空。0.0468ドルの intent が残っているため、有効期限と重複処理の確認を優先する。既存の例外承認は今回の promote 判定に含めない。

### wait

| 単位 | 前→今 | 判定理由 |
|---|---|---|
| atomic_arb_arb1 | polls データなし→5、errors データなし→0、verified データなし→0 | 99プール、機会0。継続稼働時間と最新更新はデータなし。 |
| auction_paper_comet | Ethereum 6市場の polls データなし→940〜942、shots データなし→各0 | 掲載された Ethereum 市場の在庫は0〜0.01ドル。Arbitrum の完全掲載2市場も試行0。残りの集計はデータなし。 |
| keeper_paper_pegkeeper | polls データなし→943、shots データなし→0、最大純益データなし→−0.02ドル | 最大総報酬0ドル。24時間の連続稼働と前回からの変化は未確認。 |
| keeper_paper_aura | 掲載5チェーンの cycles データなし→各6、pools データなし→各0 | 過去に停止の記録あり。残存する成績だけでは再稼働を確認できない。停止済みなら維持する。 |
| liq_paper_aave | 機会・検証済み純益 データなし→データなし | 資産別ボーナス・換金試算の最新結果が未掲載。 |
| liq_paper_morpho_hilif | 機会・検証済み純益 データなし→データなし | 最新の市場別試算が未掲載。 |
| liq_paper_euler | 機会・検証済み純益 データなし→データなし | 最新の清算イベント・試算結果が未掲載。 |
| redeem_paper_liquity2 | 機会・検証済み純益 データなし→データなし | 最新の償還試算が未掲載。 |
| u_candidate_check | 検査数・検証済み純益 データなし→データなし | 過去の候補額は今回の成績に含めない。 |
| liq_flash_l2（試し打ち） | 試算成功・検証済み純益 データなし→データなし | サービスは active。最新の市場別集計がない。 |
| liq_morpho_base（試し打ち） | sim_ok・liqs_seen データなし→データなし | サービスは active。02:30の修正後の進捗と errors/blocks はデータなし。 |
| arb-cycle-dryrun | 機会・検証済み純益 データなし→データなし | サービスは active。対応する最新の個別成績は特定できない。 |

既存 runner の成績表は調査表の末尾しか掲載されていない。上記以外の名前・稼働状態を確認できない単位は個別判定不能のため wait とし、機会0や停止済みとは扱わない。

### demote

新規該当なし。keeper_probe_equilibria は12月14日07:33のオーナー判断による停止を維持する。残存する試験結果は再稼働の根拠に含めない。

arb_paper_soneium は試算が298回増えたが、実値検証は0回のまま。fast_aave_small は errors の増加が続くものの、清算観測と取り逃しの判断材料は増えている。いずれも今回は計測の修正を優先する。既存 bot の停止はオーナー判断とする。

### 既存 bot・Fable の修正指示（Opus）

1. **fb_liq_moonwell_base**　検証済み1件の発生日、対象ブロック、資産別清算条件、換金額、ガス使用量・価格、純益を保存する。最新候補が空の回に残る intent の生成時刻・失効状態・処理済み状態を照合する。429件中428件のスキップを理由別に分け、未評価の借り手を次回へ引き継ぐ。ログ取得の終端は利用先の head 以下に収める。
2. **fast_aave_small**　3市場別に RPC メソッドと失敗理由を集計し、未対応・アクセス拒否の提供元を該当メソッドから外す。取得範囲を分割し、未取得ブロックを記録する。次回は Arbitrum の errors 増分98件、3市場の missed 増分8件と同じ時間幅で比較する。
3. **fast_morpho_base**　監視外318件を借り手未登録、監視条件外、更新遅れ、評価失敗に分ける。監視中223件と実際の清算対象を直前ブロックで照合する。350 shots の結果を追跡し、勝敗・不明・未決着・機会消滅の内訳を出す。
4. **arb_paper_soneium**　method_not_supported の対象メソッドを特定し、中継で対応する提供元へ回す。モデル上の候補を同一投入量の往復見積もりと eth_call に進め、実際のガス代を控除する。次回は verified_polls 0→1以上を確認し、失敗時は理由別件数を出す。
5. **keeper_paper_beefy**　Base の2件について、取得直前の状態で当方からの harvest を試算する。報酬の受取人、数量、換金額、ガス代、sim_ok を記録する。最大推定130.1534ドルの内訳を検証し、他者の受取額を分離する。
6. **keeper_paper_convex**　out of gas をプール別に切り分け、まとめて読む件数を減らして再確認する。最大推定60.677ドルが shots 0に至るまでの見送り理由と、実際の呼び出し試算結果を記録する。
7. **arb_paper_ink**　ログの終端を取得先の head に合わせ、接続失敗時の未取得範囲を保存する。最新成功時刻と runner 側の更新件数を出す。
8. **arb_paper_celo**　探索中に接続が切れた範囲だけを再取得する。検出した42プールの更新時刻と、当方の試算へ進めた件数を記録する。
9. **arb_paper_robinhood**　errors 1件の原因、最終成功時刻、走査済みプール数、検証へ進まなかった理由を出す。古い個別 stats と runner の現行集計を区別する。

## オーナー向け

- **本番検討候補は0件。** Moonwell の検証済み推定純益は累計0.0468ドル、1件。実現利益・実際の送信結果はデータなし。既存の例外承認の変更は提案しない。
- **有料 RPC の契約は保留。** fast 系の掲載分は勝ち・同着0件、推定獲得純益0ドル。u_liq_missed の最新日額と公開 RPC が本番候補を妨げている証拠はデータなし。契約条件の達成を確認できない。
- **サーバー増強は不要。** 07:00 の利用可能メモリは5,902MB。確保目標800MBを5,102MB上回る。qd-runner-ds は248MB。
- **既存 bot の追加停止は提案なし。** DeepSeek の個別成績8件の欠落と既存 runner の集計欠落を先に解消する。
- **資金追加・鍵変更の依頼なし。** 過去の HTTP 402・429 と文脈超過について、今回の資料に新しい発生記録はない。本番の健康診断結果と Morpho の errors/blocks が1%未満になったかはデータなし。Opus の改善確認を待つ。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
