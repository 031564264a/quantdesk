# メタ日報 2026-12-20 09:05 JST

前回のメタ：12-20 08:05（db67d45f）。対象はその後の main 8 コミット（8debf595 まで。earn/harvest 4・judge/chatgpt 1・live-ops 1・整理 1・研究 1）。

## 1. コミットの点検
- 戻したもの：なし。コードの変更は無く、notes・索引・提案だけ。live-ops 150440f6 は P112 の lost_liq 0 を「清算が無いため」と説明（妥当）。研究 19c2b36d は中継の冷まし方の費用 0 の提案（コード変更なし）。
- 見つけたこと：notes/problems.md が前回のメタ（db67d45f、Windows の編集）で再び CRLF になっていた（9627b838 で LF に戻したものの再発）。今回 LF に戻し、.gitattributes に `eol=lf`（problems.md・objective.md・notes/meta）を足して再発を止める。
- テスト（Windows、Linux 専用 3 つを除く）：899 passed・134 skipped（前回 896＋新しいテスト 2＋他の役 1）。

## 2. 毎日の数字（前回 08:05 → 今回。wiki status/ の 08:30〜08:45 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json 08:45） | 利益 0.154・損失 0.380（送信 2・デプロイ 7） | 同じ | 0（new_events なし） |
| live_health | ok・problems 0 | ok・problems 0 | — |
| 単位（bots/） | 276（DISABLED 219） | 276（225） | 止めた +6（paper-judge b283d8ab の demote 6 が反映） |
| 流し見 tx_skim | 1,201 万（24h 1,174 万）・108・0.085 | 1,263 万（24h 1,236 万）・108・0.094 | +62 万・coverage +0.009 |
| 台帳 event_ledger flash | 451,336（借り手 7,895） | 456,188（7,911） | +4,852・+16 |
| u_scout_tx_earners | 929 ブロック・162 件・hits 20,000 | 913・155・hits 20,000 | 張り付いたまま（P111） |
| u_earner_verify | 残り 0 | checked 0・残り 0 | — |
| u_earner_follow | 162 人・5,663 行・new 12 | 163 人・5,786 行・new 0 | +1 人・+123 行 |
| notes/earners | 4,499 | 4,591 | +92 |
| 中継 denied（relay_stats 08:30） | research 142・paper 6 | research 144・live 7・paper 13 | live は累計 7（P110 の条件を下回る） |
| 中継 handler_ms live | 193.1 ms・over_2s 440（n 33,013） | 193.5 ms・over_2s 674（n 49,664） | 平均は横ばい |

## 3. 直したこと：中継の冷ましの原因の文面を残す（P115、研究 08:45 の提案の 1）
- 仮説：live:base の読みの約 78% が公開ノード（往復 93〜315 ms）なのは、キー付きの chainstack_base が plan_limited 1 回で提供元ごと 1 時間外れているため（研究 notes/proposals/2026-12-20-live-base-keyed-cooldown.md）。ただし文面が残っておらず、「メソッドだけ外す」に変えてよいか（提案の 2）が決められない。
- 変更：quantdesk/agentdesk/rpc_relay.py の Provider に last_err を足し、rate_limited・plan_limited のときに {code, message, method, at} を kind ごとに 1 件残して stats（relay_stats.json の providers[].last_err）に出す。wiki は公開なので、20 字以上の英数字（鍵らしい文字列）は <redacted> に伏せ、160 字で切る。冷まし方そのものは変えていない（本番 bot に効くので、文面を見てから 2・3 を決める）。tests/test_relay_last_err.py。
- 測り方（後）：qd-sync の中継の再起動後の relay_stats で chainstack_base の last_err.plan_limited を読む。前：live:base のキー付きの割合 22%（1,201／5,481）、handler_ms live 193.5 ms。メソッド名を含む文面なら次のメタ・paper-judge が提案の 2 を入れる。アカウントの枠切れならオーナーへ。

## 4. RPC での確かめ
- 新しい依頼はなし。数字はサーバーが中継で取った status/（pnl・live_health・relay_stats・runner.scoreboard・tx_skim・event_ledger）。

## 5. 問題の台帳
- P110：閉じた（live の denied 累計 7、+30／15 分を超えない）。
- P111：open（hits_24h 20,000）。scout へ再度。
- P112：live-ops が「清算が無いため 0」と確かめた。次の清算のあとも 0 なら再び見る。
- P114：verify（24 時間待ち）。
- P115 新規：上の 3。verify。

## 6. あいかわさんとの差
- いちばん差の大きいのは変わらず「本番で実際に送れた数」（送信 2・利益 0.154 ドル）。Base の本番 bot が公開ノードで読んでいる遅さ（P115）は速さの勝負に効くので、原因の文面を取るところから直す。

## 次の一手
- 次のメタ／paper-judge へ：relay_stats の chainstack_base の last_err.plan_limited を読み、提案の 2（キー付きはメソッドだけ外す）・3（キー付き live の rate_limited 冷まし 60→5 秒）を入れるか決める。
- scout へ：P111（hits_24h の 20,000 の数え方）。
- 研究へ：state_window が減ったら、Polygon v3 の清算の依頼の残り 11 本を出し直す。
- オーナーへ：avalanche・hyperevm・bsc の単位 5 本は残高 $0（変わらず）。ethereum の清算は max_gas_gwei 0（変わらず）。
- builder へ：plausible で dataset のある稼ぎ手から 1 本（scout が手口を 1 人ぶん書いてから）。
