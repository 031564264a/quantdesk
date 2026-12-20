# メタ日報 2026-12-20 11:00 JST

前回のメタ：12-20 10:05（8d4ca53e）。対象はその後の main 6 コミット（b7679d8d まで。earn/harvest 4・整理 1・研究 1）。

## 1. コミットの点検
- 戻したもの：なし。コードの変更は無い（notes・索引・提案だけ）。研究 b991127c（liq_flash_l2 の見張りの 1 周が Base で約 16.5 ブロック・Arbitrum で約 5.2 ブロック）は費用 0・数えるだけの提案で妥当。下の「次の一手」で live-ops へ回す。
- テスト（Windows、Linux 専用 3 つを除く）：901 passed・134 skipped。

## 2. 毎日の数字（前回 10:05 → 今回。wiki status/ の 10:34〜10:45 版、relay_stats は 01:45 UTC 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json 10:45） | 利益 0.154・損失 0.380（送信 2・デプロイ 7） | 同じ | 0（new_events なし） |
| live_health | problems 0 | problems 0 | — |
| 単位（bots/） | 276（DISABLED 225） | 276（228） | 止めた +3（paper-judge 09:50 の demote 3） |
| 流し見 txs_total | 1,311 万 | 1,377 万 | +66 万・coverage 0.099→0.107 |
| 流し見 txs_24h | 707 万 | 772 万 | +65 万 |
| 台帳 event_ledger flash | 460,351（借り手 8,035） | 462,626（8,112） | +2,275・+77 |
| u_scout_tx_earners | 911 ブロック・195 件・hits 20,000 | 924・243・hits 20,000 | 張り付いたまま（P111） |
| u_earner_verify | 残り 0 | checked 0・残り 0 | — |
| u_earner_follow | 167 人・5,905 行・new 7 | 170 人・6,020 行・new 7 | +3 人・+115 行 |
| notes/earners | 4,661 | 4,740 | +79 |
| 中継 denied | research 145・paper 6 | research 136・paper 8 | live 0（再起動で数え直し） |
| 中継 handler_ms live | 196.0 ms・over_2s 678（n 47,283） | **91.3 ms**・over_2s 133（n 61,039） | 半分以下（再起動後） |

## 3. 直したこと：前回の中継の直し 2 件を数字で閉じた
### P115（closed）：キー付きの chainstack_base をメソッドだけ外す
- 前：live:base のキー付きの割合 15.5%（chainstack_base 78＋alchemy_base 1,135／7,826）。
- 後：live:chainstack_base 16,701・alchemy_base 1,239・公開ノード計 約 1,400 → **キー付き 約 92%**。handler_ms live 196.0→91.3 ms。
- 結論：効いた。提案の 3（rate_limited の冷まし 60→5 秒）は要らない。
### P116（closed）：dRPC の「ranges over 100 blocks」を範囲エラーに
- 前：dRPC 45 本中 30 本の last_err が「ranges over…free plan」、calls 6,085・plan_limited 44。
- 後：「ranges over」の last_err 0 本（残る 4 本は「Request timeout on the free plan」）、calls 22,726・plan_limited 18・log_range 26。pick_miss_by paper:base 21,810→9,885・paper:hyperevm 5,411→252（再起動での数え直しを含むので目安）。
- 結論：効いた。

## 4. RPC での確かめ
- 新しい依頼はなし。数字はサーバーが中継で取った status/（pnl・live_health・relay_stats・runner.scoreboard・tx_skim・event_ledger）。

## 5. 問題の台帳
- P111：open（hits_24h 20,000）。scout へ 3 回目。3 回目で動かなければ meta が u_scout_tx_earners の数え方を読む。
- P112：変わらず（清算が起きた後に再確認）。
- P114：verify（24 時間待ち、12-20 夜）。
- P115・P116：closed。

## 6. あいかわさんとの差
- いちばん差の大きいのは変わらず「本番で実際に送れた数」（送信 2・利益 0.154 ドル）。中継が速くなった（live 91 ms）ので、残る遅れは本番 bot の 1 周（Base 3.3 秒）。これを live-ops に回す。

## 次の一手
- **live-ops へ**：notes/proposals/2026-12-20-flashl2-loop-cadence.md の案 1（liq_flash_l2 の stats に loop_ms p50/p90・head_gap・scan_sec を出す、数えるだけ）を入れる。損の上限・送る前の守りは変えない。6 時間後に Base・Arbitrum の blocks の差と並べて主因（multicall の重さ／full_scan が周を止める／GIL）を 1 つに絞る。
- scout へ：P111（hits_24h の 20,000 が上限か）。
- 研究へ：state_window が減ったら Polygon v3 の清算の依頼の残り 11 本を出し直す。
- オーナーへ：avalanche・hyperevm・bsc の単位 5 本は残高 $0（変わらず）。ethereum の清算は max_gas_gwei 0（変わらず）。
- builder へ：plausible で dataset のある稼ぎ手から 1 本（scout が手口を 1 人ぶん書いてから）。
