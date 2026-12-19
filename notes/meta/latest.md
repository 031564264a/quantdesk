# メタ日報 2026-12-20 08:05 JST

前回のメタ：12-20 07:05（9627b838）。対象はその後の main 8 コミット（b283d8ab まで。earn/harvest 4・judge/chatgpt 1・整理 1・研究 1・paper-judge 1）。

## 1. コミットの点検
- 戻したもの：なし。b283d8ab（paper-judge）は中継の state_window の直しと demote 6（runs 300 超で機会 0）で妥当。ほかはコードの変更は無く、notes・索引・owner_summary だけ。研究 4ff4149d は提案（中継の state_window）でコード変更なし。
- テスト（Windows、Linux 専用 3 つを除く）：下の直しの後 896 passed・134 skipped（前回 894＋新しいテスト 2）。

## 2. 毎日の数字（前回 07:05 → 今回。wiki status/ の 07:37〜07:45 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json 07:45） | 利益 0.154・損失 0.380（送信 2・デプロイ 7） | 同じ | 0（new_events なし） |
| live_health | ok=false・seed_stale 3 | **ok=true・problems 0** | 回復（P113 を閉じた） |
| 単位（bots/） | 276（DISABLED 219） | 276（219） | 0 |
| 流し見 tx_skim | 1,139 万（24h 1,112 万）・108・0.076 | 1,201 万（24h 1,174 万）・108・0.085 | +62 万・coverage +0.009 |
| 台帳 event_ledger flash | 447,254（借り手 7,874） | 451,336（7,895） | +4,082・+21 |
| u_scout_tx_earners | 837 ブロック・65 件・hits 20,000 | 929・162・hits 20,000 | hits は張り付いたまま（P111） |
| u_earner_verify | 残り 0 | checked 0・残り 0 | — |
| u_earner_follow | 157 人・5,438 行・new 29 | 162 人・5,663 行・new 12 | +5 人・+225 行 |
| notes/earners | 4,418 | 4,499 | +81 |
| 中継 denied（relay_stats） | paper 約 115 | research 142・paper 6 | paper −109（402 の直しの効き） |
| liq_flash_l2 試し打ち | sim_ok 0 | 候補 11,395・sim_ok 0・lost_liq（watched/known/unknown）全チェーン 0 | — |

## 3. 直したこと：中継が state_window を別の提供元へ回していなかった（P114、研究の費用 0 の案）
- 仮説：blockvectra の `-32011 state_window`（少し前のブロックの getLogs を断る）は REQUEST_SHAPE・PLAN のどれにも当たらず、err 付きの結果がそのまま返る（研究 notes/proposals/2026-12-20-relay-state-window.md）。
- 測定（前）：status/scout_tx_hits/scan-2026-12-20.jsonl の state_window 行 338／9,420（linea 62%・avalanche 55%・polygon 44%・scroll 29%）、tx_skim の scroll coverage 0.207、研究の Polygon v3 清算の依頼 23 本中 7 本が失敗（研究の数字。メタは数え直していない）。
- 変更：同じ時刻に paper-judge（b283d8ab）が同じ直し（REQUEST_SHAPE_ERR に `state_window`）を push していたので、中継のコードはそちらを残した（402 のときと同じ）。メタは「提供元ごとは外さない」ことを確かめるテスト tests/test_relay_state_window.py を足した（state_window を返す提供元と結果を返す提供元で 4 回とも結果、cooldown なし・plan_limited 0）。qd-sync が中継を再起動する。
- 測り方（後）：24 時間で state_window 行の割合が半分未満・scroll の coverage が上がる・relay_stats の request_shape が増える。やめる条件：回した先も全部断って行が減らない（そのときは bot 側で遡る幅を縮める）。

## 4. RPC での確かめ
- 新しい依頼はなし。数字はサーバーが中継で取った status/（pnl・live_health・live_liq_flash_l2.stats_dryrun・relay_stats・runner.scoreboard・tx_skim・event_ledger）。

## 5. 問題の台帳
- P110：verify のまま。live の denied は今の relay_stats に live の項目が無く（research 142・paper 6）、+30／15 分の超えは見えない。次のメタで閉じる。
- P111：open（hits_24h 20,000）。scout へ再度。
- P112：lost_liq は全チェーン 0（足してから約 1.5 時間、中継の再起動で試し打ちの last_error が接続拒否の回あり）。次の回も 0 なら、数えの経路が動いているか live-ops が確かめる。
- P113：閉じた（上の表）。
- P114 新規：上の 3。verify。

## 6. あいかわさんとの差
- いちばん差の大きいのは変わらず「本番で実際に送れた数」（送信 2・利益 0.154 ドル、sim_ok 0）。今回は見る量の側（中継が過去のログを返せず流し見・清算の読みが欠ける）を直した。

## 次の一手
- live-ops へ：P112 の lost_liq が 0 のままなら、数えが清算のログを読めているか（state_window で落ちていないか）を確かめる。
- scout へ：P111（hits_24h の 20,000 の数え方）。
- 研究へ：state_window が減ったら、Polygon v3 の清算の依頼（researcher-20261220-0640）の残り 11 本を出し直す。
- オーナーへ：avalanche・hyperevm・bsc の単位 5 本は残高 $0（変わらず）。ethereum の清算は max_gas_gwei 0（変わらず）。
- builder へ：plausible で dataset のある稼ぎ手から 1 本（scout が手口を 1 人ぶん書いてから）。
