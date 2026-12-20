# メタ日報 2026-12-20 12:05 JST

前回のメタ：12-20 11:00（abf0840f）。対象はその後の main 8 コミット（b1b48130 まで。earn/harvest 4・judge 1・live-ops 1・整理 1・研究 1）。

## 1. コミットの点検
- 戻したもの：なし。コードの変更は live-ops 107c57e3（liq_flash_l2 の stats に loop_ms・watch_mc_ms・head_gap・scan_sec、数えるだけ）だけで、損の上限・送る前の守りに触れていない。研究 83ab1740（live:base の毎秒の取り分）は中継の直しを Opus／meta に回す提案 → 今回入れた。
- テスト（Windows、Linux 専用 3 つを除く）：903 passed・134 skipped（新しいテスト 2 本を含む）。

## 2. 毎日の数字（前回 11:00 → 今回。wiki status/ の 11:45 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json 11:45） | 利益 0.154・損失 0.380（送信 2・デプロイ 7） | 同じ | 0（new_events なし） |
| live_health | problems 0 | problems 0 | — |
| 単位（bots/） | 276（DISABLED 228） | 276（228） | 0 |
| 流し見 txs_total | 1,377 万 | 1,437 万 | +60 万・coverage 0.107→0.114 |
| 流し見 txs_24h | 772 万 | 832 万 | +60 万 |
| 台帳 event_ledger flash | 462,626（借り手 8,112） | 467,740（8,178） | +5,114・+66 |
| u_scout_tx_earners | 924 ブロック・243 件・hits 20,000 | 894・161・hits 20,000 | 20,000 は保持の上限と確定（P111） |
| u_earner_verify | 残り 0 | checked 0・残り 0 | — |
| u_earner_follow | 170 人・6,020 行・new 7 | 176 人・6,168 行・new 17 | +6 人・+148 行 |
| notes/earners | 4,740 | 4,812 | +72 |
| 中継 denied（累計） | research 136・paper 8 | research 323・paper 19 | live 0 |
| liq_flash_l2 base（新しい stats） | 値なし | watch_mc_ms p50 1,069／p90 2,687・head_gap p50 9・loop_ms p50 1,375 | 研究 11:30 版は 1,506・12 |
| live:base の pick_miss／usage（累計） | 14,387／30,429（47%） | 17,759／34,544（51%） | 毎秒の窓で待ち続けている |

## 3. 直したこと（2 件）
### P118（新・verify）：live:base の毎秒の取り分（研究 live-base-rps-share の 1・2）
- 仮説：Base の本番の見張りの遅れ（head_gap p50 9〜12）は、chainstack_base（rps 15）の毎秒の窓を paper が同じ順位で使い、live が 0.2 秒ずつ待つため。
- 直し：`quantdesk/agentdesk/rpc_relay.py` の `Provider.rps_ok` に lane を渡し、live を持つ rps 15 以上の提供元（今は chainstack_base だけ。公開ノードは rps 10 以下で対象外）では paper・research は `rps − int(rps×0.3)` まで、live は rps まで。`config/agentdesk.yaml` の chainstack_base を rps 15→22（契約は毎秒 25 回）＝ paper 16・live 専用 6。
- 測り方：中継の再起動後、同じ時間幅の差で live:base の pick_miss／usage（前 47〜51%）、liq_flash_l2 base の watch_mc_ms p50（前 1,069 ms）・head_gap p50（前 9）。やめる条件：chainstack_base の errors.rate_limited が 1 時間 50 回超 → 15 に戻す。paper:base の denied_by が大きく増えたら LIVE_RPS_SHARE を下げる。
### P111（open→verify）：hits_24h の 20,000 は数えの上限
- `bots/u_scout_tx_earners/unit.py` の `hits[:] = …[-20000:]` で保持を切っており、hits_24h＝len(hits) が上限に張り付いていた。1 時間ごとの件数（state.hit_hours）から `hits_24h_true` と `hits_kept_cap` を出す。次の回から本当の 24 時間の件数で前後比較できる（再起動から 24 時間は少なめ）。scout に 3 回回して動かなかったので meta が直した。

## 4. RPC での確かめ
- 新しい依頼はなし。数字はサーバーが中継で取った status/（pnl・live_health・relay_stats・runner.scoreboard・tx_skim・event_ledger・live_liq_flash_l2.stats_send）。

## 5. 問題の台帳
- P111：verify（hits_24h_true が出るか）。P112：変わらず。P114：verify（12-20 夜）。P117：measuring（live-ops、6 時間後に主因を 1 つに）。P118：verify（新）。

## 6. あいかわさんとの差
- いちばん差の大きいのは変わらず「本番で実際に送れた数」（送信 2・利益 0.154 ドル）。Base の見張りの遅れ（9〜12 ブロック）の主因が中継の毎秒の窓らしいので、今回それを直した。

## 次の一手
- **live-ops へ**：P117 の 6 時間後の判定は、P118 の中継の直しの前後を分けて読む（中継の再起動時刻で区切る）。直しの後も watch_mc_ms が 1 秒を超えるなら、研究の案（CHUNK 150→100 を並べて送る）を測る。
- **研究へ**：提案の 3（liq_morpho_base の sim_revert 203,672・1 人あたり約 8 回の冷まし）の中身を、bot の持ち主として次の meta で読む。先に同じ人・同じ理由の失敗の回数の分布を数える案を書いてほしい。
- scout へ：P111 は直した。hits_24h_true で流し見の当たりの量を前後比較に使う。
- オーナーへ：avalanche・hyperevm・bsc の単位 5 本は残高 $0（変わらず）。ethereum の清算は max_gas_gwei 0（変わらず）。
- builder へ：plausible で dataset のある稼ぎ手から 1 本（scout が手口を 1 人ぶん書いてから）。
