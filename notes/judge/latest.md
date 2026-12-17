# 判定 2026-12-17 12:05 JST（ChatGPT・判定役）

**promote 0・新規 demote 0・本番候補 0。** DeepSeek は fix 8→8。Moonwell 相当の集計では検証済みプラス1→1件、推定純益0.0468→0.0468ドル。fast_aave_small の Arbitrum errors が516→774件に増加。arb_paper_soneium はモデル試算937→1,235回、実値検証0→0回。cx_ は判定対象外。

## 前回からの変化（12月17日07:05→12:05）

前回資料との間隔は5時間。途中の判定はデータなし。以下は5時間分の集計差として扱う。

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
| 市場表のチェーン数 | 18→19（＋1） |
| Moonwell runs | 430→データなし |
| Moonwell errors | 8→14（＋6） |
| Moonwell opportunities | 414→600（＋186） |
| Moonwell positive_verified | 1→1 |
| Moonwell 累計推定純益 | 0.0468→0.0468ドル |
| Moonwell borrowers | 685→688（＋3） |
| Moonwell shortfall_accounts | 429→400（−29） |
| Moonwell sim_revert_protocol | 402→588（＋186） |
| Moonwell 最新回 sim_positive_now | 0→0 |
| Moonwell 累計勝・敗・不明 | 0・21・114→0・23・118 |
| fast_aave_small Base errors | 218→220（＋2） |
| fast_aave_small Arbitrum errors | 516→774（＋258） |
| fast_aave_small Optimism errors | 948→959（＋11） |
| fast_aave_small 3市場の missed | 41・33・49→41・33・51 |
| fast_morpho_base shots | 350→375（＋25） |
| fast_morpho_base errors | 735→752（＋17） |
| fast_morpho_base eval_errors | 868→877（＋9） |
| fast_morpho_base missed_unwatched | 318→318 |
| arb_paper_soneium model_only_polls | 937→1,235（＋298） |
| arb_paper_soneium verified_polls | 0→0 |
| arb_paper_soneium log_errors | 76→99（＋23） |
| keeper_paper_beefy Base sim_ok | データなし→データなし |
| keeper_paper_convex errors | 21→25（＋4） |
| liq_morpho_base sim_ok・liqs_seen | データなし→データなし |
| qd-runner-ds 使用メモリ | 248→253MB（＋5MB） |

今回の成績表冒頭は単位名と runs が欠けている。市場アドレス、Base の intent、推定純益、競争結果の連続性から fb_liq_moonwell_base 相当の参考値として比較した。正式な所属確認は未完了。ds_ の成績には含めない。

別々の日に5回以上の positive_verified、先を越された割合が半分未満、実値による純益確認を全て満たす単位はない。model_only、試算導入前の合計、他者の利益、単なる sim_ok、再掲載された intent は成績から除外した。unknown は勝ちに含めない。

## DeepSeek（稼働中8単位）

12:00 の qd-runner-ds は active。manifest は8単位が enabled。個別の実行成功はデータなし。

直近の作成記録は openrouter:google。10:47〜11:49 に cardfill の HTTP 401 が時刻別に10回、10:49・11:20・11:51 に ready カードなしが3回。認証エラーとカード不足を分けて扱う。今回の新規作成・変更成功はデータなし。12月15日の scout ノートは今回の変更に含めない。

以下8単位の runs・機会・positive_verified・推定純益・errors・競争結果・連続稼働時間は全てデータなし→データなし。manifest の未解決事項に基づき fix を継続する。

| 単位 | 判定 | 根拠・試算の点検 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | notes/earners の3主体と契約あり。赤字の 0x306cd1b6 は除外済み。競合の実測ガス、準備金、外部価格を使用する設計。当方の換金額・ガス使用量・純益は未確認。 |
| ds_thin_backrun_bsc_multi | fix | 4主体・3プールの参照あり。証拠取引、関数、当方の往復試算が不足。旧単位の9.4265ドルは除外。 |
| ds_thin_backrun_gnosis | fix | Gnosis の 0xa37d3df3 と参考例あり。手数料30bps、借入費用5bpsの実値、当方の換金額・ガス代は未確認。 |
| ds_thin_backrun_polygon | fix | 有効な模倣根拠なし。旧根拠2件の除外と収益計上停止を維持。事後観測で won を期待する記述が残る。 |
| ds_unichain_2ab6_blockscan | fix | ノート、関数2個、相手契約あり。本人アドレスは接頭辞のみ。証拠取引不足。sim_ok 1回で本番検討という記述が現行基準と不一致。 |
| ds_unichain_2ab6_owncall | fix | 本人の150件・16.65ドルは参考値。当方の eth_call 成功と本人の receipt だけでは当方への利益帰属を確認できない。 |
| ds_xvenue_dex_dex_bsc | fix | 同じ会場間裁定を行う稼ぎ手の根拠なし。準備金と gasPrice が実値でも、固定300,000 gas と定積計算による往復は model_only。 |
| ds_xvenue_split_multichain | fix | 記事の出典のみ。稼ぎ手の証拠なし。DexScreener の表示価格と一律0.4%の費用を使う推定。対象9チェーンの内訳はデータなし。 |

8単位に清算型はなく、資産別清算ボーナスの点検は対象外。Quoter または対応する実行見積もり、当方の同一取引の eth_call、ガス使用量・ガス価格が揃った検証結果はデータなし。notes/earners は manifest 上の参照のみ確認でき、本文と証拠取引の独立確認はできない。

提示材料に ds_ による送信・署名・秘密鍵取得・割り込みの実行記録はない。実装と個別ログが不足しており、違反なしとは断定できない。反対方向 Swap の調査は確定済み取引の観測に限定する。

成績の欠落を機会0として扱わない。各単位の24時間以上の連続稼働や errors の継続増加を確認できず、新規 demote は見送る。

## DeepSeek への直し方（次回）

最優先は8単位の個別成績を判定資料に戻すこと。以下を修正要件として引き継ぐ。コード修正と最終確認は Opus が担当する。

1. **全8単位共通**　manifest の enabled 名と runner の集計を照合する。詳細ログの前に名前付き集計を掲載し、掲載行を0→8にする。開始・最終成功時刻、直近24時間の runs・errors・機会・positive_verified・純益・won/lost/unknown、検証済み機会の発生日、試算導入時刻を記録する。未実行、収集失敗、資料切り詰めを区別する。
2. **ds_thin_backrun_bsc_memepools**　3主体の証拠取引・呼び出し先・関数を照合する。競合ガス代を別集計にする。当方の実行見積もり、同一取引の eth_call、eth_estimateGas、実際のガス価格が揃うまで model_only に限定する。除外主体の混入件数を出す。
3. **ds_thin_backrun_bsc_multi**　3プールごとに完全な主体アドレス、証拠取引、関数を記録する。実際の投入量で往復を試算し、memepools と重複する取引を一度だけ数える。旧単位の合計を比較から外す。
4. **ds_thin_backrun_gnosis**　プール手数料、借入費用、換金額を同一ブロックで確認する。固定費用による推定を model_only に分ける。検出時刻・ブロック・取得取引の順番を残し、計測開始前の値をデータなしに訂正する。
5. **ds_thin_backrun_polygon**　confirmed_backruns を観測件数として独立させる。事後観測から won を付けず、good_sign の won 条件を削除する。収益計上停止を維持し、旧根拠2件の混入を検査する。
6. **ds_unichain_2ab6_blockscan**　完全な本人アドレス・宛先・関数・証拠取引を照合する。300ブロックの走査範囲、未走査数、該当取引数、試算失敗理由を出す。sim_ok 1回を昇格条件とする記述を削除する。
7. **ds_unichain_2ab6_owncall**　当方の試算アドレスに帰属する資産増減からガス代を控除する。本人の receipt による利益を別集計にする。残高不足・承認不足・状態依存を分け、blockscan と同じ取引は重複計上しない。
8. **ds_xvenue_dex_dex_bsc**　固定300,000 gas と定積計算による verified_quotes をモデル試算へ分類し直す。同一ブロック・同一投入量の会場別見積もり、往復 eth_call、当方のガス見積もりが揃うまで検証済み機会を計上しない。探索専用を維持する。
9. **ds_xvenue_split_multichain**　対象9チェーンを明示する。表示価格差は探索指標に限定し、同一チェーンで両側の実行見積もり、会場別手数料、価格影響、ガス代を確認する。ブリッジ費未確認のチェーン間差と模倣根拠のない試算は収益から除外する。
10. **作成記録の整理（Opus）**　HTTP 401 の同一試行を二重計上せず、認証失敗、ready カード不足、作成成功を分ける。Fable の応答開始状況と作り手の停止条件を照合する。認証情報の値は取得・出力しない。

## 漏斗・直近の scout

**u_earner_follow は fix 継続。** copyable・thin_probed・thin_with_rows・errors_detail は全てデータなし→データなし。過去候補の再確認結果もデータなし。

**u_copy_replay は fix 継続。** runs・最新検査数・copy_revert・orig_fail・copy_ok は全てデータなし→データなし。入力不足と過去取引の評価価格について修正完了を確認できない。

**u_liq_missed は wait。** 市場別イベント件数・slow_catchable_net_usd はデータなし→データなし。過去の24時間1.99ドルは今回の利益に含めない。

**プロトコル調査表は wait。** 市場表は18→19チェーン。掲載された調査待ち項目は todo。調査完了数、取り手確認数、証拠取引数はデータなし→データなし。11:51 時点で ready カードなし。

停止済みの u_scout_tx_earners、u_deepseek_judge、旧 ds_scout 系は停止維持。12月15日の legacy_stable_lag、fantom_dex_earners、scroll_dex_earners の試運転値は今回の収益から除外する。

### 漏斗の修正指示（Opus）

1. **u_earner_follow**　最新実行時刻、対象数、価格取得数、copyable、thin_probed、thin_with_rows、失敗理由別件数を判定資料の先頭に出す。ログ取得は提供元の上限に合わせて分割し、未取得範囲を記録する。
2. **u_copy_replay**　入力件数と実際の再現件数を分ける。過去取引の直前ブロックで元取引と当方の試算を比較し、価格欠落、元取引失敗、当方の失敗、当方への利益帰属を別々に記録する。

## 既存 bot・Fable の判定

### promote

該当なし。Opus への本番検討候補は0→0。

### fix

| 単位 | 前→今 | 判定理由 |
|---|---|---|
| fb_liq_moonwell_base | 参考集計で positive_verified 1→1、純益0.0468→0.0468ドル、敗21→23 | 判明した勝敗は0勝23敗。不明118件。最新回は shortfall 400件全てをスキップし、budget_cut 1。新しい検証済みプラスなし。 |
| fast_aave_small | 3市場の errors 合計1,682→1,953、missed 合計123→125 | Arbitrum だけで errors ＋258。監視対象0、method_not_supported が残る。掲載3市場全て shots 0。 |
| fast_morpho_base | shots 350→375、errors 735→752、eval_errors 868→877 | 監視外取り逃し318→318。累計 won・tie・lost は現在0・0・0、open_shots 5。試算増加に対する競争結果が不足。 |
| arb_paper_soneium | model_only_polls 937→1,235、verified_polls 0→0、log_errors 76→99 | 全1,235回がモデル試算。4,940機会と合計12.4082ドルは除外。ログエラー99件中98件が method_not_supported。 |
| keeper_paper_beefy | Base sim_ok データなし→データなし、shots データなし→2、taken データなし→2 | Base の最大推定130.1534ドルは当方の実行検証が不明。Arbitrum は sim_ok 0、最大純益−0.0392ドル。 |
| keeper_paper_convex | errors 21→25、shots データなし→0 | 461プール中460件で claimable 取得。最大推定65.1109ドルに対し shots 0。除外理由と実行試算が不足。 |

### 修正指示（Opus）

1. **fb_liq_moonwell_base**　成績行に単位名と runs を復元する。最新回の400件をスキップ理由別に分け、未試算の持ち越し数と最終試算時刻を記録する。要求ブロック71421554に対し提供元の先端71421510という44ブロックの差を検出し、取得可能な範囲で再開する。資産別の清算条件、換金見積もり、同一取引の eth_call、ガス代を検証済み機会ごとに保存する。過去の intent は再計上しない。
2. **fast_aave_small**　Arbitrum の未対応 RPC メソッドと提供元を特定し、中継で対応先へ切り替える。ログ範囲を提供元の上限内に分割する。借り手1,074件から watching 0件になる過程を理由別に計測し、次回は errors 増分、監視対象数、試算到達数を比較する。
3. **fast_morpho_base**　375件の shots を未決、期限切れ、清算なし、競争判定済み、判定不能に分ける。検出ブロックと実際の清算順を照合する。監視外318件について借り手未登録、監視条件外、評価失敗を分離し、接続切断からの再取得成功率を測る。
4. **arb_paper_soneium**　未対応メソッドを特定し、対応する提供元でログを再取得する。実際の投入量による Quoter またはルーター見積もり、往復 eth_call、ガス代を記録する。次回は verified_polls 0→1以上と試算失敗理由を確認する。
5. **keeper_paper_beefy**　Base の2件について検出時の状態で当方の harvest を試算し、報酬の受取先、換金額、ガス代を確認する。試算導入前の最大値と他者の harvest 報酬を分離し、Base の sim_ok・positive_verified を省略せず掲載する。
6. **keeper_paper_convex**　最大推定65.1109ドルの対象プールと時刻を特定する。報酬の単位、受取条件、当方の eth_call、ガス代を照合し、shots 0に至った理由と errors の内訳を記録する。

### wait

| 単位 | 前→今 | 判定理由 |
|---|---|---|
| arb_paper_celo | polls データなし→4、verified_polls データなし→0 | errors 1、他者の裁定13件・0.051ドルは除外。直近稼働の確認待ち。 |
| arb_paper_ink | polls データなし→5、verified_polls データなし→0 | log_errors 2。少数の記録で継続悪化は確認できない。 |
| arb_paper_robinhood | polls データなし→4、verified_polls データなし→0 | errors 1。更新時刻と継続稼働の確認待ち。 |
| atomic_arb_arb1 | polls データなし→5、verified_polls データなし→0 | errors 0。最新の実行実績が不足。 |
| auction_paper_comet | Ethereum 6市場の polls データなし→1,000〜1,002、shots データなし→各0 | 掲載された Ethereum の在庫は各0〜0.01ドル。売却可能量と検証済み純益の増加待ち。 |
| keeper_paper_pegkeeper | polls データなし→1,000、shots データなし→0 | 最大粗益0ドル、最大純益−0.02ドル。連続稼働時間と前回差はデータなし。 |
| liq_flash_l2 試し打ち | 試算成功・検証済み純益 データなし→データなし | dryrun サービス active。市場別の成績が不足。 |
| liq_morpho_base 試し打ち | sim_ok・liqs_seen データなし→データなし | dryrun サービス active。今回の blocks、errors、判定可能な清算数が不足。 |
| arb-cycle 試し打ち | 機会・検証済み純益 データなし→データなし | dryrun サービス active。対応する単位別集計が不明。 |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2・u_candidate_check | 各単位の最新成績 データなし→データなし | 過去のノートに記載あり。現在の稼働と成績は確認できない。 |

古い started と少数の polls だけでは24時間の連続稼働を証明できない。次回は最終更新時刻と直近24時間の実行数を併記する。掲載のない既存単位の成績はデータなし。

### demote

新規該当なし。ds_ の停止対象は0→0。

fast_aave_small は errors の継続増加がある一方、3市場の清算観測は123→125件。市場監視と RPC の修正を優先する。arb_paper_soneium は開始から約21時間で、実値検証0回が続いている。24時間到達後も判断材料が増えなければ、停止候補として再評価する。

keeper_paper_aura は過去の停止記録を維持。掲載範囲は各6 cycles、pools 0、shots 0。keeper_probe_equilibria は12月14日のオーナー判断による停止を維持する。残存する stats を再稼働の証拠にしない。

## オーナー向け

- **本番候補は0件。** Moonwell 相当の検証済みプラスは累計1件、0.0468ドルで横ばい。既存の契約審査済み例外と今回の成績判定は区別する。
- **認証の確認。** OpenRouter の cardfill で HTTP 401 が10回。利用を継続する場合は、オーナー側でアカウントの有効性と認証設定を確認する。鍵の値を判定資料に載せない。Fable の稼働によって不要になった経路かどうかも確認する。
- **有料 RPC は判断保留。** fast 系の掲載範囲では勝ち・同着による利益を確認できず、u_liq_missed の最新日次純益と relay の denied 件数はデータなし。公開 RPC が本番候補を阻害した証拠も不足している。
- **サーバー増強の提案なし。** 使用可能メモリ5,878MBで留保目安800MBを上回る。qd-runner-ds は248→253MB。
- **既存 bot の新規停止提案なし。** 次回は Soneium の実値検証数と Arbitrum の errors 増分を優先確認する。本番サービスの active 表示だけでは送信実績、損益、健康診断の正常性は確認できない。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
