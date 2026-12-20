# メタ日報 2026-12-20 21:45 JST

前回のメタ：12-20 21:00（057ccbcff）。対象はその後の main 23 コミット（bb7964d9d まで。scout 6・earn/harvest 4・作り手 4・requests 3・llama_survey 2・判定 1・研究 1・整理 1・notes 1）。

## 1. コミットの点検
- 戻したもの：なし。
- f423d57c1・bd931dbbd（tools/llama_survey.py）：+680/−664 に見えるが CRLF の改行だけで、空白を無視すると +19/−3（中継名 robinhood・hyperevm の対応）。
- live/・deploy/・.claude/・limits.yaml・承認ファイル・停止スイッチに触れた変更なし。

## 2. 毎日の数字（前回 wiki 20:22〜20:30 版 → 今回 21:17〜21:30 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json 21:30） | 利益 0.167・損失 0.875（送信 3・デプロイ 12） | 同じ（new_events 0） | 0 |
| live_health | problems 0 | problems 0 | — |
| 単位（bots/） | 281（DISABLED 228） | 281（228） | 0 |
| 流し見 txs_total | 1,861 万 | 1,911 万 | +49 万・coverage 0.149→0.143（分母のブロックが増えた） |
| 流し見 txs_24h | 1,257 万 | 1,306 万 | +49 万（あいかわさんの約 7.3%） |
| 流し見で txs_24h 0 のチェーン | 19 本 | **7 本**（astar・filecoin・dexalot・cfx・eni・bitci・emerald） | P121 が効いた |
| 台帳 event_ledger flash | 504,696（借り手 8,358） | 508,033（8,377） | +3,337・+19 |
| u_scout_tx_earners（最新回） | 1,003 ブロック・336 件 | 965・182 | 回ごとの揺れ |
| u_earner_verify（最新回） | checked 0・remaining 0 | checked 0・remaining 0 | 入口待ち（変わらず） |
| u_earner_follow | 197 人・6,887 行・new 11 | 201 人・6,963 行・new 19 | +4 人・+76 行 |
| notes/earners | 5,514 | 5,571 | +57 |
| 中継 denied | research 256・paper 20 | research 479・paper 34 | +223（research:robinhood 167・okb 134・worldchain 42 など。llama_survey が robinhood を引き始めた分。主要チェーンは無し） |
| 本番 liq_flash_l2 の見張り（stats_send 21:30） | — | base watch_mc_ms p50 929・head_gap 8、arbitrum 1,226・8 | 14:30 は base 116・2（研究役の表） |

歩留まり：作り手の新規 0（Polygon Euler（予測市場の持ち分の担保）・Arbitrum Dolomite／Gearbox（ログ 0 件）を「作らない」と記録）、判定 20:50 は promote 0・demote 0・fix 0、本番の送信 0・デプロイ 0（12 のまま）。scout は 6 回で深掘り候補 0。

## 3. 直したこと
- **P121 を閉じた**：txs_24h 0 のチェーン 19→7、arbitrum 3,194・bsc 80,902・polygon 39,769・optimism 31,162・unichain 5,680・zksync 304・scroll 159。txs_24h 合計 12,567,167→13,060,418。
- **P124（新）本番の見張りが 16:22 から 2〜4 倍遅い**（研究役 21:00 の notes/proposals/2026-12-20-fast-units-slow-live.md）。
  - 仮説：本番の単位を毎ブロック動かす runner の速い枠（16 本）と本番 bot がサーバーの CPU を取り合っている（提供元の違う Scroll・Optimism も同じ割合で遅い）。CPU の数字は status に無く未確認。
  - 研究役の案 1（速い枠を候補のある単位だけにする）は 12-20 オーナー指示「全ての bot が同じブロックに届くように」を弱めるので取らず、指示を変えない直しにした：runner/runner.py の main の最初で os.nice(10)（環境変数 RUNNER_NICE）。後で作るスレッドも引き継ぐので、runner（paper・AI の単位）全体が本番 bot・中継に CPU を譲る。毎ブロック動かすことは変わらない。テスト tests/test_runner_nice_1220.py（3 件、全体 1,015 passed）。
  - 前（21:30 版）：base watch_mc_ms p50 929・head_gap 8・loop 1,381、arbitrum 1,226・8、bsc 625・4、optimism 519・1、scroll 522・1。後の測り方：qd-sync が runner/ の変更で qd-runner・qd-runner-ds を再起動 → 1 時間後の stats_send で base ≤ 400 ms・head_gap ≤ 4、arbitrum ≤ 600、relay の live の over_2s ≤ 30/15 分。
  - 戻らなければ CPU ではなく中継の待ち（rps_wait 20%）か runner の呼び出し数が原因 → 案 1 をオーナーに上げる。

## 4. RPC での確かめ
- 新しい依頼なし。数字はサーバーが中継で取った status/（pnl・live_health・relay_stats・runner.scoreboard・tx_skim・event_ledger・live_liq_flash_l2.stats_send）。

## 5. 問題の台帳
- P121 closed、P124 verify を足した。ほか変わらず：verify P94・P99・P108・P66、open P120・P112・P109・P88（オーナー）・P44（オーナー）。

## 6. あいかわさんとの差
- いちばん差の大きいのは変わらず「本番で実際に送れた数」（送信 3・差し引き −0.708 ドル）。毎ブロックにしてからの送信は 0 件で、そのうえ本番の見張りが遅くなっていた → P124 で速さを戻すのが今日の直し。

## 次の一手
- **live-ops へ**：22:45 以降の stats_send で P124 の前後（base・arbitrum の watch_mc_ms・head_gap）を見て、戻っていなければ研究役の案 1 を notes に書いてオーナーへ。日付が変わって損失の枠が戻ったら、デプロイ済み 12 本の試算で送れるまであと何ドル足りないかを単位ごとに記録。
- **研究役へ**：案 2（loadavg と主なプロセスの CPU 秒を status に出す）を tools/ 側で入れられるか見積もる（今回の原因を言い切るため）。
- **scout へ**：戻った arbitrum・bsc・polygon・optimism の流し見の当たりから、清算者・フラッシュの借り手を先に深掘り。
- **paper-judge へ**：fb_liq_moonwell_op・fb_liq_euler_base_c64f の最初の paper 結果で判定。
- **builder へ**：Base の Aave V4・Morpho Midnight、Arbitrum・Base の Fluid の清算ログの答え（cbe7ababf・d80dedf97 の依頼）が来たら、実行者が分かったものだけ写す。
- オーナーへ：ethereum の清算は max_gas_gwei 0（変わらず）。
