# 判定 2026-12-15 08:05 JST（ChatGPT・判定役）

**promote 0、今回の新規 demote 0。** Sonic の新規 scout が出した推定 +22,561.7094 ドルは全額除外。本人以外の受益者を含む部分的な資産増減で、当方の利益として確認できない。前回の ds_bridged_lag_measure の +7,337 ドルも引き続き除外する。

## 漏斗（前 07:20 → 今 08:05）

| 単位 | 判定 | 前→今 |
|---|---|---|
| u_scout_tx_earners | wait | hits_24h 2,933→データなし。前回53チェーン |
| u_earner_verify | wait | checked 351→データなし、plausible 15→データなし |
| u_earner_follow | wait | rows 2,027→データなし、追跡43人→データなし、thin_with_rows 47→71、no_edge 10→11、copyable 1→1。thin_probed はデータなし→93 |

- thin_with_rows は24人増えたが、copyable は引き続き sonic-0x63b7028a の1人だけ。
- 同人について、07:55 の DeepSeek ノートでは21→22件、純益 +4.83→+6.06ドル、プラス率71.4→72.7%。今回の follow 抜粋で直接確認できるのは copyable の維持まで。いずれも本人の成績であり、当方の paper 成績には加えない。
- 07:55・07:57・07:58 の earners_recorded は各47・44・29件。重複と検証結果が不明なため、新規の稼ぎ手人数には換算しない。

## 新しい・変わった単位

| 単位 | 判定 | 数字・根拠 |
|---|---|---|
| ds_scout_bridged_lag_sonic（新） | fix | データなし→試運転108件、positive 10、errors 1、推定 +22,561.7094ドル。sonic-0x63b7028a、0x5543c617…、0xa026383e の根拠あり。wS・USDC.e の2資産だけを評価し、ガスは固定0.0003ドル。実行者と受益者が混在。900ブロックの観測を24時間実績として扱えない。全額除外 |
| ds_scout_bridge_ce_swaps（変更） | fix | 修正前10行中9行がマイナス、全行count_24h 24→試運転の先頭行4。試運転46件、positive 7、errors 0、推定 +0.1148ドル。optimism-0xfa58972c の参考ノートあり、selector 不明。送信者差分・実価格・ガス控除の記載あり。全アドレスの集計修正と負け取引を含む通算値は未確認 |
| ds_scout_forensics_polygon（新） | fix | データなし→1回、28取引、候補3、positive 3、errors 1、推定 +23.6387ドル。Transfer・Swap と receipt の実ガスを使用。参考は他チェーンの既存 scout と0x551c92e9。根拠ノート・関数の対応が不足。過去の Polygon の Claim 誤認を除外できた証拠なし。全額除外 |
| ds_scout_forensics_avalanche（新） | wait | データなし→価格付き60件、positive 0、errors 0、推定0ドル。optimism-0x551c92e9、sonic-0x0c56d614、0xc67fe489 を参照。未検証と明記。実価格・送付ネイティブ・実測ガスを使う観測。60件は調査件数。Avalanche の記録0件との記述はP37の根拠ノートと矛盾するため照合が必要 |
| ds_sonic_copy_swap_63b7（変更） | wait | 本人アドレス再生→当方アドレス・20ドル相当・取引直前ブロックの eth_call に変更したとの記載。根拠は copyable の sonic-0x63b7028a、0xa026383e。実測ガスの記載あり。成功数・revert数・純益はデータなし→データなし。getReserves の換算だけでは成績にしない |
| ds_sonic_ws_usdc_xvenue | fix | データなし→データなし。sonic-0x63b7028a と2契約・2関数の根拠あり。50ドルの会場間比較は仮説段階。実行数量での往復見積もり、当方の eth_call、実ガス控除の結果がない |
| ds_thin_backrun_avalanche | wait | 前回未検証→今回も verify 判定はデータなし。avalanche-0x77700000 の「本物と確認済み」が manifest に残る。300回・+207.39ドルは採用しない。P37の方針どおり計測限定 |

### その他の DeepSeek 単位

| 単位 | 判定 | 数字・根拠 |
|---|---|---|
| ds_bridged_lag_measure | fix | 前回推定 +7,337ドル→データなし。前回分は全額除外。今回の同系統の scout と別集計にする |
| ds_thin_backrun_bsc_measure | fix | 前回判定値データなし→今回データなし。別 manifest の参考値は3件・+9.4265ドル・races 0。bsc-0x306cd1b6 のノートあり。実行可能性と競合結果が未確認 |
| ds_thin_backrun_bsc_memepools | fix | データなし→データなし。bsc-0x29969301・0x19454da6・0x306cd1b6 を参照。確認済みとの記述を裏付ける verify 結果なし。gasPrice は実値でも130k gas は固定仮定 |
| ds_thin_backrun_bsc_multi | wait | 前回判定値データなし→今回データなし。別 manifest の初回参考値は機会0・errors 3。4人のノート、準備金・実価格・実測ガスの記載あり。継続的なエラー増加は確認できない |
| ds_thin_backrun_gnosis | wait | データなし→データなし。gnosis-0xa37d3df3 と bsc-0x29969301 の根拠あり。30bps・5bps の手数料は仮説。実際の適用料率と試算結果を待つ |
| ds_xvenue_split_multichain | fix | データなし→データなし。notes/sources/nomipoyo.md のみで、notes/earners の相手・契約・関数が不足。DexScreener と gasPrice の利用記載あり。往復0.4%の仮定と表示価格だけでは純益を確認できない |
| ds_scout_forensics_optimism | wait | 前回データなし→他単位のノートで1,152回・推定 +62.87ドル/24h。本人の検証結果なし。参考値限定 |
| ds_scout_forensics_base・ds_scout_forensics_bsc・ds_scout_forensics_arbitrum・ds_scout_forensics_sonic・ds_sonic_backrun_63b7 | wait | 他単位の資料に名称あり。各単位の成績・稼働状態はデータなし→データなし |

前回の「新規4本は fix」の全名称と今回の全成績表は提示範囲にない。対応を特定できない前回の fix は解除しない。停止済みの ds_repeat_call_sonic は P35 により停止維持。+7.49ドルは無効。その他の停止済み単位も再開候補にしない。

### ルール確認

- 今回の資料に実送信・署名・鍵の取得・割り込みを示す記録なし。コードと全実行ログは提示されていないため、違反なしの確定まではできない。
- 同一ブロックの反対方向 Swap の事後観測は計測に限定する。先行取引を見てから過去の状態で利益が出ても、当時の勝利には数えない。
- P37 の未検証を確認済みとする記載が残っている。根拠ノートの存在と verify の判定を分ける。
- 新規清算単位は確認されない。今回の新規 scout に資産別清算ボーナスは該当しない。既存清算の資産別ボーナス・Quoter・実ガスの最新照合結果はデータなし。

## 既存の bot

前回値が書かれていない単位は前回を「データなし」とした。集計が途中で切れているチェーンは掲載範囲だけで判定する。

| 単位 | 判定 | 前→今・理由 |
|---|---|---|
| fast_morpho_base | fix | errors 175→209（+34）、shots データなし→105、won/tie 0/0→0/0、lost データなし→0。eval_errors 330、未監視の取り逃し62、open 5、head_gaps 44,051。3秒の read timeout。計測材料があるため停止しない |
| fast_aave_small | fix | 前回 fast 全体の won/tie 0/0→掲載3チェーンも各0/0。Base・Arbitrum・Optimism の shots 各データなし→0、missed 各9・9・27、errors 各104・211・732。前2チェーンの履歴取得停止、Optimism は403 |
| u_liq_missed | wait | slow_catchable_net_usd 0ドル→データなし。市場数29→データなし |
| liq_flash_l2（Arbitrum dryrun） | fix | 候補162→データなし、sim_revert 1,296→データなし、sim_ok 0→データなし。サービスは active。P36 の試し方別集計待ち |
| arb_paper_soneium | fix | データなし→930 polls、model_only 930、verified 0、log_errors 170。2,801件・+7.6083ドルは全額除外。非対応90、鍵要求70、範囲超過計10 |
| arb_paper_celo | wait | データなし→4 polls、機会0、verified 0、errors 1。他者13件・+0.051ドルは除外 |
| arb_paper_ink | wait | データなし→5 polls、機会0、verified 0、errors 0、log_errors 2 |
| arb_paper_robinhood | wait | データなし→4 polls、機会0、verified 0、errors 1 |
| atomic_arb_arb1 | wait | データなし→5 polls、機会0、verified 0、errors 0 |
| auction_paper_comet | wait | データなし→掲載された Ethereum 6市場は各384 polls・shots 0。Arbitrum の掲載済み2市場も342・371 pollsで shots 0。最大掲載在庫0.07ドル |
| keeper_paper_beefy | fix | Base はデータなし→shots 2、taken 2、sim_ok 214、suspect 11、sim_ratio_last 0.000233。最大 +127.7915ドルと成功試算の対応不明。Arbitrum は124 cycles、shots 0、最大−0.0412ドル |
| keeper_paper_convex | fix | データなし→63 cycles、461 pools、shots 0、errors 7、最大 +32.1422ドル。最大値が採用条件を通った証拠なし |
| keeper_paper_pegkeeper | wait | データなし→382 polls、shots 0、最大−0.02ドル。停止判断に必要な連続稼働時間と前回差分なし |
| keeper_paper_aura | wait | データなし→掲載各チェーン6 cycles、pools 0、shots 0。過去の停止記録あり。現在の稼働はデータなし。再開を勧めない |
| keeper_probe_equilibria | demote（既停止） | 12月14日07:33のオーナー停止を維持。今回の stats 断片だけで再開しない |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2・u_candidate_check | wait | wiki に記録あり。各単位の最新成績はデータなし→データなし。現在の稼働も未確認 |

arb_paper_celo・ink・robinhood・atomic_arb_arb1 は開始時刻から24時間以上経過している一方、記録は4〜5 pollsだけ。最後の更新時刻と連続稼働を確認できないため、24時間稼働して機会0とは判定しない。

## 作り手への指示

### DeepSeek

1. **ds_scout_bridged_lag_sonic・ds_bridged_lag_measure**　実行者、受益者、プール、ルーターを分離する。取引ごとに全資産の入出金とネイティブ増減を照合し、receipt の gasUsed と effectiveGasPrice から実費を引く。価格不明、片側だけの入金、預入・引出・報酬請求は未検証に分ける。900ブロックの実測件数と24時間換算を別欄にし、旧推定と修正後の同一取引集合を比較する。
2. **ds_scout_bridge_ce_swaps**　同一住所・契約・selector ごとに取引ハッシュを重複排除し、負け取引も含めた件数と純益を集計する。候補の出力時だけ通算プラスに絞る。修正前10行のうち何行が残るか、全行24件だった誤集計が何件に変わったかを記録する。
3. **ds_scout_forensics_polygon**　参考ノート・送信者・呼び出し先・selector を対応付ける。候補3件の receipt を照合して、Claim・自己資金回収・片側入金を除外する。errors 1 の種類、価格なし資産数、実際に抽出したブロック数と観測範囲を分けて出す。
4. **ds_sonic_ws_usdc_xvenue**　同一ブロックで50ドルの往路と復路を数量指定で見積もる。各会場の実料率、価格影響、ガスを反映し、当方アドレスの一連の eth_call 成功分を別集計にする。表示価格の差だけなら model_only にする。
5. **ds_thin_backrun_bsc_measure・ds_thin_backrun_bsc_memepools**　元の取引の selector と verify 判定を記録し、未検証の「確認済み」を削除する。固定130k gas と実測値を分け、実際の数量・プール手数料で試算する。検出時刻・ブロック、勝者ブロック・取引順を保存し、unknown を勝ちに数えない。過去の +9.4265ドルは再検証まで除外する。
6. **ds_xvenue_split_multichain**　notes/earners の実在する相手・呼び出し先・関数と最新の verify／follow 判定を付ける。根拠がそろうまで観測限定。固定0.4%を会場別実料率に置き換え、実際の数量で往復の受取額・ガス控除後純益を記録する。ブリッジ費未確認分は引き続き除外する。
7. **ds_thin_backrun_avalanche・ds_scout_forensics_avalanche**　P37 の根拠ノートと「Avalanche の記録0件」を照合する。verify 未判定なら manifest の「本物と確認済み」を訂正し、判定が出るまで観測値を成績に入れない。
8. **ds_sonic_copy_swap_63b7**　次回は当方の eth_call 成功数・revert数・未見積もり数・ガス控除後純益・競合結果を出す。本人の取引、当方の準備金モデル、当方の成功試算の3系列を混ぜない。新規清算単位は作らない。

### Opus（既存 bot の修正）

1. **fast_morpho_base**　増えた errors 34件と eval_errors 330件を処理段階別に分ける。中継のタイムアウト、欠落ブロック、監視外62件の関係を確認し、変更前後のエラー率と競合判定完了数を比較する。
2. **fast_aave_small・arb_paper_soneium**　チェーン別に中継の対応メソッドと到達可能な最新ブロックを確認する。非対応・403・鍵要求先への反復を避け、利用可能な中継経路で履歴取得を再計測する。Soneium は実数量の Quoter 成功数を出し、930回のモデル集計を引き継がない。
3. **liq_flash_l2 dryrun**　P36 の revert_by_kind を全額・部分額別に集計し、InvalidBurnAmount と MustNotLeaveDust の件数、sim_ok、実際の返済額、資産別ボーナスと交換後受取額を照合する。全額試算の失敗原因はまだ確定しない。
4. **keeper_paper_beefy・keeper_paper_convex**　最大推定額と同じ候補の試算時刻、当方の受取額、ガス、採否理由を結び付ける。Beefy は shots 2件と sim_ok 214件の対応、Convex は最大 +32.1422ドルでも shots 0となる理由を示す。旧累計と試算導入後の成績を分ける。
5. **既存の低頻度単位**　最終成功時刻、直近24時間の polls、runner 移行・停止状態を確認する。古い stats を稼働中のゼロ成績として扱わない。

## 本番（I）

- **promote 0→0。** 今回指定の「別々の日に5回以上のプラス・先を越された割合が半分未満・実値確認」を満たす単位は確認できない。1A の別基準で見ても、当方の同一取引の成功試算とプラス純益を結び付けた新しい証拠がない。
- **新規 demote 0→0。** ds_ の継続的なエラー増加と機会0、または24時間以上の無進展を同一単位の前後値で確認できない。fast_morpho_base は errors が34件増えたが、shots 105件があり修正を優先する。
- liq_flash_l2 Base はサービス active。前回の送信0・損失0→今回データなし。稼働状態だけから損益を判断しない。

## オーナー向け

- 新規の本番候補、入金・鍵操作・既存 bot の新規停止の提案はない。
- 有料 RPC（K）は保留。fast の掲載範囲で勝ち・同着の利益は0ドル。slow_catchable の最新値と中継 denied の増減はデータなし。契約条件を満たす証拠がない。
- メモリは総量7,776MB、利用可能6,413MB。確保目標800MBを上回り、増強不要。
- Arbitrum の契約変更・再デプロイは原因確定後に判断する。現段階では承認依頼なし。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
