# 判定 2026-12-17 17:05 JST（ChatGPT・判定役）

**promote 0・新規 demote 0・本番候補 0。** DeepSeek は fix 8→8。個別成績の欠落が続く。fast_morpho_base は shots 375→406、累計1勝だが勝利時の推定純益は0ドル。Fable の Polygon は72回で機会0、Arbitrum の ee40 は36回で機会2件とも試算失敗。cx_ は判定対象外。

## 前回からの変化（12月17日12:05→17:05）

前回資料との間隔は5時間。途中の判定はデータなし。集計がリセットされた可能性のある項目は差分を成績に使わない。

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
| 市場表のチェーン数 | 19→20（＋1） |
| Moonwell 相当 opportunities | 600→データなし |
| Moonwell 相当 positive_verified | 1→データなし |
| Moonwell 相当累計推定純益 | 0.0468→データなし（ドル） |
| fb_liq_aave2_polygon runs・errors | データなし→72・17 |
| fb_liq_aave2_polygon 機会・検証済みプラス | データなし→0・0 |
| fb_liq_aavefork_arb_ee40 runs・errors | データなし→36・4 |
| fb_liq_aavefork_arb_ee40 機会・検証済みプラス | データなし→2・0 |
| fast_aave_small Base errors | 220→227（＋7） |
| fast_aave_small Arbitrum errors | 774→816（＋42） |
| fast_aave_small Optimism errors | 959→990（＋31） |
| fast_aave_small 3市場の missed | 41・33・51→41・34・51 |
| fast_morpho_base shots | 375→406（＋31） |
| fast_morpho_base errors | 752→777（＋25） |
| fast_morpho_base eval_errors | 877→889（＋12） |
| fast_morpho_base missed_unwatched | 318→318 |
| fast_morpho_base 勝・引分・敗 | データなし→1・0・0 |
| fast_morpho_base est_net_won_usd | データなし→0ドル |
| arb_paper_soneium model_only_polls | 1,235→118（集計期間変更の可能性） |
| arb_paper_soneium verified_polls | 0→0 |
| arb_paper_soneium log_errors | 99→6（集計期間変更の可能性） |
| keeper_paper_beefy Base sim_ok | データなし→データなし |
| keeper_paper_convex errors | 25→26（＋1） |
| liq_morpho_base sim_ok・liqs_seen | データなし→データなし |
| qd-runner-ds 使用メモリ | 253→142MB（−111MB） |

成績表冒頭の単位名が欠落している。Base の Morpho とみられる担保保有型の試算で、同一ブロック71519763、同一借り手、異なる2市場に各10ドルの返済試算があり、純益表示は0.416909ドルと0.719635ドル。いずれも sim_ok。前回の Moonwell 集計とは接続しない。所属、担保の実際の換金額、当方への利益帰属、検証済み件数、競争結果が未確認のため昇格成績から除外する。全額返済時の potential_usd も除外する。

別々の日に5回以上の positive_verified、先を越された割合が半分未満、実値による純益確認を全て満たす単位は確認できない。model_only、試算導入前の合計、他者の利益、単なる sim_ok は成績から除外する。unknown は勝ちに含めない。

## DeepSeek（稼働中8単位）

17:00 の qd-runner-ds は active。manifest は8→8単位が enabled。個別の実行成功はデータなし。DeepSeek の成績表に掲載された名前付き2単位は fb_ であり、DeepSeek の実績に含めない。

作成記録は openrouter:google。16:20〜16:56 の時刻が確認できる範囲で HTTP 401 は7試行、ready カードなしは7回。前回掲載範囲の10試行・3回→今回7試行・7回。観測時間が異なるため改善率は算出しない。同時刻の HTTP 401 と cardfill の記録は1試行にまとめ、冒頭の時刻不明の断片は除外した。新規作成・変更成功はデータなし。12月15日の scout ノートは今回の変更に含めない。

以下8単位の runs・機会・positive_verified・推定純益・errors・競争結果・連続稼働時間は全てデータなし→データなし。manifest の未解決事項に基づき fix を継続する。

| 単位 | 判定 | 根拠・試算の点検 |
|---|---|---|
| ds_thin_backrun_bsc_memepools | fix | notes/earners の3主体と契約あり。赤字の 0x306cd1b6 は除外済み。競合の実測ガス、準備金、外部価格を使う設計。当方の換金額、ガス使用量、純益は未確認。 |
| ds_thin_backrun_bsc_multi | fix | 4主体・3プールの参照あり。証拠取引、関数、当方の往復試算が不足。旧単位の9.4265ドルは除外。 |
| ds_thin_backrun_gnosis | fix | Gnosis の 0xa37d3df3 と別チェーンの参考例あり。手数料30bps、借入費用5bps、当方の換金額・ガス代の実値は未確認。 |
| ds_thin_backrun_polygon | fix | 有効な模倣根拠なし。旧根拠2件の除外と収益計上停止を維持。事後観測で won を期待する記述が残る。 |
| ds_unichain_2ab6_blockscan | fix | ノート、関数2個、相手契約あり。本人アドレスは接頭辞のみ。証拠取引不足。sim_ok 1回で本番検討という記述が現行基準と不一致。 |
| ds_unichain_2ab6_owncall | fix | 本人の150件・16.65ドルは参考値。当方の eth_call 成功と本人の receipt だけでは当方への利益帰属を確認できない。 |
| ds_xvenue_dex_dex_bsc | fix | 同じ会場間裁定を行う稼ぎ手の根拠なし。準備金と gasPrice が実値でも固定300,000 gas と定積計算による往復は model_only。探索専用を維持。 |
| ds_xvenue_split_multichain | fix | 記事の出典のみ。稼ぎ手の証拠なし。DexScreener の表示価格と一律0.4%の費用を使う推定。対象9チェーンの内訳はデータなし。 |

8単位に清算型はなく、資産別清算ボーナスの点検は対象外。Quoter または対応する実行見積もり、当方の同一取引の eth_call、ガス使用量・ガス価格が揃った検証結果はデータなし。notes/earners は manifest 上の参照を確認した。ノート本文と証拠取引の独立確認はできない。

提示材料に ds_ による送信、署名、秘密鍵取得、割り込みの実行記録はない。実装と個別ログが不足しており、違反なしとは断定できない。反対方向 Swap の調査は確定済み取引の観測に限定する。

個別成績の欠落を機会0として扱わない。24時間以上の連続稼働や errors の継続増加を確認できないため、新規 demote は見送る。

## DeepSeek への直し方（次回）

最優先は8単位の個別成績を判定資料に戻すこと。以下を修正要件として引き継ぐ。コード修正と最終確認は Opus が担当する。

1. **全8単位共通**　enabled 名と runner の集計を照合し、詳細ログより先に名前付き集計を掲載する。掲載行を0→8にする。開始・最終成功時刻、直近24時間の runs・errors・機会・positive_verified・純益・won/lost/unknown、検証済み機会の発生日、試算導入時刻を記録する。未実行、収集失敗、資料切り詰めを区別する。
2. **ds_thin_backrun_bsc_memepools**　3主体の証拠取引・宛先・関数を照合する。競合のガス代を別集計にする。当方の実行見積もり、同一取引の eth_call、eth_estimateGas、実際のガス価格が揃うまで model_only に限定する。除外主体の混入件数を出す。
3. **ds_thin_backrun_bsc_multi**　3プールごとに完全な主体アドレス、証拠取引、関数を記録する。実際の投入量で往復を試算し、memepools と重複する取引を一度だけ数える。旧単位の合計を比較から外す。
4. **ds_thin_backrun_gnosis**　プール手数料、借入費用、換金額を同一ブロックで確認する。固定費用の推定を model_only に分ける。検出時刻・ブロック・取得取引の順番を残し、計測開始前の値をデータなしに訂正する。
5. **ds_thin_backrun_polygon**　confirmed_backruns を観測件数として独立させる。事後観測から won を付けず、good_sign の won 条件を削除する。収益計上停止を維持し、旧根拠2件の混入を検査する。
6. **ds_unichain_2ab6_blockscan**　完全な本人アドレス、宛先、関数、証拠取引を照合する。300ブロックの走査範囲、未走査数、該当取引数、試算失敗理由を出す。sim_ok 1回を昇格条件とする記述を削除する。
7. **ds_unichain_2ab6_owncall**　当方の試算アドレスに帰属する資産増減からガス代を控除する。本人の receipt による利益を別集計にする。残高不足・承認不足・状態依存を分け、blockscan と同じ取引は重複計上しない。
8. **ds_xvenue_dex_dex_bsc**　固定300,000 gas と定積計算による verified_quotes をモデル試算へ分類し直す。同一ブロック・同一投入量の会場別見積もり、往復 eth_call、当方のガス見積もりが揃うまで検証済み機会を計上しない。
9. **ds_xvenue_split_multichain**　対象9チェーンを明示する。表示価格差は探索指標に限定し、同一チェーンで両側の実行見積もり、会場別手数料、価格影響、ガス代を確認する。ブリッジ費未確認のチェーン間差と模倣根拠のない試算は収益から除外する。
10. **作成記録の整理（Opus）**　HTTP 401 の同一試行を重複計上せず、認証失敗、ready カード不足、作成成功を分ける。Fable の応答開始状況と他の作り手の停止条件を照合する。認証情報の値は取得・出力しない。

## 漏斗・直近の scout

**u_earner_follow は fix 継続。** copyable・thin_probed・thin_with_rows・errors_detail は全てデータなし→データなし。過去候補の再確認結果もデータなし。

**u_copy_replay は fix 継続。** runs・最新検査数・copy_revert・orig_fail・copy_ok は全てデータなし→データなし。入力不足と過去取引の評価価格について修正完了を確認できない。

**u_liq_missed は wait。** 市場別イベント件数・slow_catchable_net_usd はデータなし→データなし。過去の24時間1.99ドルは今回の利益から除外する。

**プロトコル調査表は wait。** 市場表は19→20チェーン。掲載された調査待ち項目は todo。調査完了数、取り手確認数、証拠取引数はデータなし→データなし。16:56 時点で ready カードなし。

停止済みの u_scout_tx_earners、u_deepseek_judge、旧 ds_scout 系は停止維持。12月15日の legacy_stable_lag、fantom_dex_earners、scroll_dex_earners の試運転値は今回の収益から除外する。

### 漏斗の修正指示（Opus）

1. **u_earner_follow**　最新実行時刻、対象数、価格取得数、copyable、thin_probed、thin_with_rows、失敗理由別件数を判定資料の先頭に出す。ログ取得は提供元の上限に合わせて分割し、未取得範囲を記録する。
2. **u_copy_replay**　入力件数と実際の再現件数を分ける。過去取引の直前ブロックで元取引と当方の試算を比較し、価格欠落、元取引失敗、当方の失敗、当方への利益帰属を別々に記録する。

## 既存 bot・Fable の判定

### promote

該当なし。Opus への本番検討候補は0→0。既存の個別デプロイ承認は今回の paper 昇格判定に含めない。

### fix

| 単位 | 前→今 | 判定理由 |
|---|---|---|
| fb_liq_moonwell_base | 前回参考値で検証済み1→データなし、errors 14→データなし | 前回の試算失敗588件に対する改善を確認できない。所属の分かる集計が必要。 |
| fb_liq_aave2_polygon | runs データなし→72、errors データなし→17、機会・検証済みプラス データなし→0・0 | RPC 拒否17件。直近128ブロックより古い履歴の取得制限と out of gas を確認。借り手2,034、直近の不健全61件は全件除外。累計勝・敗・不明は0・0・2。 |
| fb_liq_aavefork_arb_ee40 | runs データなし→36、errors データなし→4、機会 データなし→2、検証済みプラス データなし→0 | 試算2件ともプロトコル側で失敗。履歴取得は method_not_supported。借り手1、確認済み稼ぎ手0。 |
| fast_aave_small | 3市場合計 errors 1,953→2,033（＋80）、missed 125→126 | 掲載3市場とも shots 0。Base・Arbitrum の履歴取得停止、接続切れ、監視対象の少なさが続く。 |
| fast_morpho_base | shots 375→406、errors 752→777、eval_errors 877→889 | 319清算中318件が監視外。累計1勝、推定純益0ドル。未決着7件。 |
| arb_paper_soneium | model_only_polls 1,235→118、verified_polls 0→0 | 今回118回すべてモデル試算。472機会、合計表示1.216692ドルは除外。ログ取得非対応6件。 |
| keeper_paper_beefy | Base shots・taken データなし→2・2、sim_ok データなし→データなし | Base の最大推定130.1534ドル、観測報酬3,852.9188ドルは当方の検証済み利益に含められない。Arbitrum は sim_ok 0、最大−0.0392ドル。 |
| keeper_paper_convex | errors 25→26、shots データなし→0 | 461プール中460で請求可能額を取得。最大推定70.287ドルと shots 0 の差が未解明。接続切れあり。 |
| arb_paper_ink | polls・log_errors データなし→5・2 | 接続失敗と Unknown block。検証済み0。現行の観測範囲を確認できない。 |

### 既存 bot・Fable の修正指示（Opus）

1. **fb_liq_moonwell_base**　名前付き集計を復元する。資産別清算条件、換金見積もり、ガス価格、同一取引の試算結果を掲載し、プロトコル側の失敗理由別に前回588件からの増分を示す。
2. **fb_liq_aave2_polygon**　直近128ブロックを超える履歴は対応する提供元に振り分ける。履歴の深さ制限と取得範囲の上限を区別する。out of gas の発生箇所、61件の除外理由、資産別ボーナスと換金後の採算を記録する。
3. **fb_liq_aavefork_arb_ee40**　履歴取得に対応する提供元へ切り替える。失敗2件の直前状態で資産設定、清算可能額、担保指定、試算失敗理由を照合する。既存の fb_liq_aavefork_arb と成績を混ぜない。
4. **fast_aave_small**　Base・Arbitrum の履歴取得を再開できるよう提供元別の対応状況を確認する。直近の監視数0・1と missed の関係を調べ、未監視、評価失敗、検出遅延を分ける。3市場の errors 増分80件を次回比較する。
5. **fast_morpho_base**　勝利1件の検出時刻・ブロック・取得順・純益0ドルの内訳を確認する。監視外318件を市場別に分け、直近31件の追加試算と未決着7件を照合する。
6. **arb_paper_soneium**　開始時刻ごとに集計を分け、リセット前後を混ぜない。ログ対応提供元を選び、同一投入量の実行見積もりと往復 eth_call を行い、verified_polls 0からの変化を記録する。
7. **keeper_paper_beefy**　Base の2件について検出時点の harvest 試算、当方の報酬受取先、換金額、ガス代、取得までの2,701秒・9,863秒を照合する。sim_ok と失敗理由を省略しない。
8. **keeper_paper_convex**　最大推定70.287ドルの対象プールと時刻を特定し、当方が受け取れる報酬、実行条件、ガス控除、shots に進まなかった理由を記録する。接続切れの再試行結果を分ける。
9. **arb_paper_ink**　提供元の最新ブロックと要求ブロックを照合し、未取得ログを再取得する。最終成功時刻と現在の集計世代を確認する。
10. **単位名欠落の Base 担保保有型**　所属と集計期間を復元する。同一借り手・市場・清算状態の反復を重複排除する。10ドル試算の担保評価益、換金可能額、ガス代、保有中の価格変動を分ける。全額返済の仮定を当方の収益に加えない。

### wait

| 単位 | 前→今 | 判断 |
|---|---|---|
| arb_paper_celo | polls・機会・検証済み データなし→4・0・0 | errors 1。他者13取引の0.051ドルは除外。最新の稼働状況を待つ。 |
| arb_paper_robinhood | polls・機会・検証済み データなし→4・0・0 | errors 1。観測回数が少なく継続的な悪化は確認できない。 |
| atomic_arb_arb1 | polls・機会・検証済み データなし→5・0・0 | errors 0。最新の稼働状況と追加観測を待つ。 |
| auction_paper_comet | 掲載8市場の polls データなし→1,020〜1,061、shots データなし→全て0 | 掲載範囲の在庫は0〜0.07ドル。best_net_usd はデータなし。 |
| keeper_paper_pegkeeper | polls・shots データなし→1,058・0 | 最大推定−0.02ドル、最大総収益0ドル。継続稼働時間はデータなし。 |
| keeper_paper_aura | 掲載5チェーンの cycles・pools データなし→各6・0 | 過去に停止記録あり。現在の稼働確認はデータなし。古い統計による再評価は保留。 |
| fb_liq_aavefork_arb | 検証済み機会・純益 データなし→データなし | ee40 の統計は転用しない。 |
| liq_flash_l2 | paper の検証済み機会・純益 データなし→データなし | 試し打ちサービスは active。取引別成績は未掲載。 |
| liq_morpho_base | sim_ok・liqs_seen データなし→データなし | 試し打ちサービスは active。今回の処理速度と試算成績は未掲載。 |
| morpho_hold_base | 名前付き検証済み機会・純益 データなし→データなし | 試し打ちサービスは active。冒頭の匿名試算との所属関係は未確認。 |
| arb-cycle-dryrun | 機会・検証済み純益 データなし→データなし | サービスは active。各裁定統計との対応は未確認。 |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2・u_candidate_check | 各単位の最新成績 データなし→データなし | 過去の wiki 記載のみ。現在の稼働、実値試算、競争結果を確認できない。 |

既存 runner の成績表は調査表の途中から始まっている。掲載されていない単位の個別成績と全単位数はデータなし。未掲載分は判定保留（wait）とし、機会0や停止済みと推定しない。

### demote

新規該当なし。keeper_probe_equilibria は12月14日のオーナー判断による停止を維持する。旧 scout 系も停止維持。

fb_liq_aave2_polygon は72回で機会0、errors 17件だが、前回値と連続稼働時間が不明。fast_aave_small は3市場の errors が1,953→2,033件、shots 0だが、新たな清算観測があり、単位全体の機会0継続も確認できない。今回は修正を優先する。古い開始時刻だけで24時間連続稼働とは判定しない。

## オーナー向け

- **本番候補は0件。** 新規の資金投入、鍵の変更、既存 bot の停止は提案しない。17:00 時点で本番3サービスは active。実際の送信数・損益は今回データなし。
- **有料 RPC は契約判断を保留。** fast_morpho_base の累計1勝は推定純益0ドル。fast_aave_small の掲載3市場も勝利純益は各0ドル。直近24時間の slow_catchable_net_usd と本番候補が公開 RPC だけを理由に動かせない証拠はデータなし。
- **サーバー増強は不要。** 利用可能メモリ6,019MB、確保目標800MBを上回る。qd-runner-ds は253→142MB。今回のメモリ状況から増強の必要性は確認できない。
- **作成側の認証障害は継続。** 16:20〜16:56 に HTTP 401 が7試行。Opus が Fable の稼働と作り手の停止条件を確認し、引き続き利用する認証の再設定が必要な場合のみオーナー判断に回す。鍵の値は扱わない。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
