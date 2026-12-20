# メタ日報 2026-12-20 10:05 JST

前回のメタ：12-20 09:05（0b0912b0）。対象はその後の main 6 コミット（97d02853 まで。earn/harvest 4・整理 1・研究 1）。

## 1. コミットの点検
- 戻したもの：なし。コードの変更は無く、notes・索引・提案だけ。研究 8d83ac79 は前回のメタが出した last_err を初めて読んだ費用 0 の提案（妥当、下の 3 で採用）。
- テスト（Windows、Linux 専用 3 つを除く）：900 passed・134 skipped（直す前）→ 直した後も relay のテスト 19 passed（新しいテスト 2）。

## 2. 毎日の数字（前回 09:05 → 今回。wiki status/ の 09:33〜09:45 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json 09:45） | 利益 0.154・損失 0.380（送信 2・デプロイ 7） | 同じ | 0（new_events なし） |
| live_health | problems 0 | problems 0 | — |
| 単位（bots/） | 276（DISABLED 225） | 276（225） | 0 |
| 流し見 tx_skim txs_total | 1,263 万 | 1,311 万 | +48 万・coverage 0.094→0.099 |
| 流し見 txs_24h | 1,236 万 | 707 万 | −529 万（窓の外れ。下の注） |
| 台帳 event_ledger flash | 456,188（借り手 7,911） | 460,351（8,035） | +4,163・+124 |
| u_scout_tx_earners | 913 ブロック・155 件・hits 20,000 | 911・195・hits 20,000 | 張り付いたまま（P111） |
| u_earner_verify | 残り 0 | checked 0・残り 0 | — |
| u_earner_follow | 163 人・5,786 行・new 0 | 167 人・5,905 行・new 7 | +4 人・+119 行 |
| notes/earners | 4,591 | 4,661 | +70 |
| 中継 denied | research 144・live 7・paper 13 | research 145・paper 6 | live 0 |
| 中継 handler_ms live | 193.5 ms・over_2s 674 | 196.0 ms・over_2s 678（n 47,283） | 横ばい |

注：txs_24h は 08:52→09:02 に 1,244 万→676 万。txs_total は増え続けており（07:48→09:33 で +100 万、1 日あたり約 1,370 万）、12-19 朝の大きな読み直し分が 24 時間の窓から外れただけ。流し見の速さは落ちていない。

## 3. 直したこと（中継、2 件。どちらも提供元を外しすぎていたのを狭める）
### P116：dRPC の範囲エラーを plan_limited と取り違えていた（研究 09:40 の提案）
- 仮説：dRPC の「ranges over 100 blocks are not supported on free plan」が RANGE_ERR に当たらず、is_plan_error（free plan）で提供元ごと 1 時間外れている。
- 測定（前）：relay_stats 09:45 版で dRPC 45 本中 30 本の last_err.plan_limited がこの文面、dRPC の calls 累計 6,085・plan_limited 44。pick_miss_by paper:base 21,810・paper:bsc 7,139・paper:hyperevm 5,411・research:base 22,698。
- 変更：RANGE_ERR を `ranges?` と `over \d+ blocks` に広げた（上限 100 を覚えて 100 ブロックずつ分けて読む）。「Request timeout on the free plan」「method is not available on free plan」の振り分けは変わらないことをテストで確かめた。
### P115 の続き：chainstack_base の断りの文面が分かった
- 文面（前回入れた last_err）：code -32002「Archive, Debug and Trace requests are not available on your current plan」、method eth_getLogs。アカウントの枠切れではなく、古いブロックの読みだけの断り。
- 変更：文面に archive・debug・trace を含む plan_limited は、そのメソッドだけ 1 時間外し、提供元ごとは外さない（本番 bot の eth_call・eth_blockNumber をキー付きで読み続けられる）。提案の 3（rate_limited の冷まし 60→5 秒）は入れていない。
- 測定（前）：live:base のキー付きの割合 15.5%（chainstack_base 78＋alchemy_base 1,135／7,826）、handler_ms live 196.0 ms。
- 測り方（後）：qd-sync の中継の再起動後 1〜2 時間の relay_stats で、(1) live:chainstack_base の usage の増え方、(2) dRPC の plan_limited と log_range、(3) pick_miss_by を比べる。

## 4. RPC での確かめ
- 新しい依頼はなし。数字はサーバーが中継で取った status/（pnl・live_health・relay_stats・runner.scoreboard・tx_skim・event_ledger）。

## 5. 問題の台帳
- P111：open（hits_24h 20,000）。scout へ再度。
- P112：清算が起きた後に再確認（変わらず）。
- P114：verify（24 時間待ち）。
- P115：verify（上の 3、条件を書き足した）。
- P116 新規：verify。

## 6. あいかわさんとの差
- いちばん差の大きいのは変わらず「本番で実際に送れた数」（送信 2・利益 0.154 ドル）。今回は Base の本番 bot がキー付きの提供元で読める時間を増やす（P115）ところまで。

## 次の一手
- 次のメタ／paper-judge へ：中継の再起動後の relay_stats で P115（live:chainstack_base の usage）と P116（dRPC の plan_limited・log_range）を前後で比べ、閉じるか戻す。
- scout へ：P111（hits_24h の 20,000 の数え方）。
- 研究へ：state_window が減ったら、Polygon v3 の清算の依頼の残り 11 本を出し直す。
- オーナーへ：avalanche・hyperevm・bsc の単位 5 本は残高 $0（変わらず）。ethereum の清算は max_gas_gwei 0（変わらず）。
- builder へ：plausible で dataset のある稼ぎ手から 1 本（scout が手口を 1 人ぶん書いてから）。
