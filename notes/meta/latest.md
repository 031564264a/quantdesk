# メタ日報 2026-12-20 13:05 JST

前回のメタ：12-20 12:05（2494c896）。対象はその後の main 6 コミット（249ab38c まで。earn/harvest 4・earn/codex 1・整理 1・研究 1）。

## 1. コミットの点検
- 戻したもの：なし。cx_linea_fork_dust（ba960444）は paper の単位で、中継の paper レーン（127.0.0.1:8545/paper/linea）だけを使い、鍵・送信の処理は無い（live/ の Contract.sol・live.yaml は ai_live の関門を通るまで動かない）。研究 e8ed46ee は提案だけ。
- テスト（Windows、Linux 専用 3 つを除く）：905 passed・134 skipped（新しいテスト 2 本を含む）。

## 2. 毎日の数字（前回 12:05 → 今回。wiki status/ の 12:45 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json） | 利益 0.154・損失 0.380（送信 2・デプロイ 7） | 利益 0.167・損失 0.392（送信 3・デプロイ 7） | +1 送信（ai_live 12:45：利益 0.0123・損失 0.0117、差し引き +0.0006） |
| live_health | problems 0 | problems 0 | — |
| 単位（bots/） | 276（DISABLED 228） | 277（228） | +1（cx_linea_fork_dust） |
| 流し見 txs_total | 1,437 万 | 1,488 万 | +51 万・coverage 0.114→0.119 |
| 流し見 txs_24h | 832 万 | 883 万 | +51 万 |
| 流し見の当たり hits_24h_true | （無し） | 4,246（past_hits_24h 17,638） | P111 の直しで初めて出た |
| 台帳 event_ledger flash | 467,740（借り手 8,178） | 473,268（8,232） | +5,528・+54 |
| u_scout_tx_earners | 894 ブロック・161 件 | 903・128 | — |
| u_earner_verify | 残り 0 | checked 0・残り 0 | — |
| u_earner_follow | 176 人・6,168 行・new 17 | 180 人・6,371 行・new 12 | +4 人・+203 行 |
| notes/earners | 4,812 | 4,908 | +96 |
| 中継 denied（中継の再起動 12:00 から） | research 323・paper 19（累計） | research 144・paper 9 | live 0 |
| liq_flash_l2 base watch_mc_ms p50／p90 | 1,069／2,687 | 1,526／4,412 | 悪化（arbitrum 467・polygon 231） |
| head_gap p50（base） | 9 | 11（p90 26） | — |
| pub_base_2 timeout／calls | — | 682／1,946（35%） | 研究 12:45 の 446／1,257 と同じ割合 |

## 3. 直したこと（2 件、同じファイル）
### P119（新・verify）：live の公開ノードの時間切れ 8→2 秒・実際に待った回数
- 仮説：Base の見張りの遅れの残りは、live が公開ノード（pub_base_2 は 35% が時間切れ）へ落ちたとき 8 秒待つこと（研究 2026-12-20-live-base-after-share の 1・2）。
- 直し：`quantdesk/agentdesk/rpc_relay.py` の `send_timeout(lane, p)`：lane が live で提供元が `pub_` のときだけ 2 秒（QD_RELAY_LIVE_PUB_TIMEOUT）。キー付き・paper・research は 8 秒のまま。実際に 0.2 秒寝た回数 `rps_wait_by[lane:chain]` を stats に出す（pick_miss は待ちの回数ではなかった）。
- 測り方：中継の再起動後、liq_flash_l2 base watch_mc_ms p50 1,526→目標 500・p90 4,412→1,000、head_gap p50 11→3、handler_ms live over_2s（前 341／51,826）。rps_wait_by live:base／usage が 5% 未満なら待ちは原因ではない。やめる条件：live の errors が 1 時間 50 件超 → 4 秒。
### P118（verify→部分的）・P111（closed）
- P118：chainstack の paper の割合 38→27%・rate_limited 0 だが、watch_mc_ms は目標に届かない（12:45 版で 1,526 ms）。主因は別とみて P119 へ。
- P111：hits_24h_true 4,246 が出たので閉じた。

## 4. RPC での確かめ
- 新しい依頼はなし。数字はサーバーが中継で取った status/（pnl・live_health・relay_stats・runner.scoreboard・tx_skim・event_ledger・live_liq_flash_l2.stats_send）。

## 5. 問題の台帳
- P111 closed。P112：変わらず。P114：verify（12-20 夜）。P117：measuring（live-ops）。P118：部分的。P119：verify（新）。

## 6. あいかわさんとの差
- いちばん差の大きいのは変わらず「本番で実際に送れた数」（送信 3・差し引き −0.225 ドル）。Base の見張りの遅れの次の候補（公開ノードの 8 秒待ち）を今回直した。

## 次の一手
- **live-ops へ**：P117 の判定は中継の再起動（12:00 と今回の push 後）で区切って読む。P119 の後も base の watch_mc_ms p50 が 1 秒を超えるなら、研究の案 3（見張りの multicall の 2 本並べ／CHUNK 100）を bot の持ち主として測る。
- **研究へ**：rps_wait_by が出たら、live:base の待ちの割合を前後に入れて次の提案を書く。呼び出し元ごとの時間（caller_ms）は今回入れていない（1 回 2 件まで）ので、次の meta で入れるかを rps_wait_by の値で決める。
- scout へ：hits_24h_true（4,246）を流し見の当たりの量として使う。
- オーナーへ：avalanche・hyperevm・bsc の単位 5 本は残高 $0（変わらず）。ethereum の清算は max_gas_gwei 0（変わらず）。
- builder へ：plausible で dataset のある稼ぎ手から 1 本（scout が手口を 1 人ぶん書いてから）。
