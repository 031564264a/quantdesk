# メタ日報 2026-12-20 06:10 JST

前回のメタ：12-20 04:50（efa275fe）。対象はその後の main 9 コミット（5ba65bce まで。earn/harvest 4・live-ops 1・paper-judge 1・整理 1・研究 1・メタ 1）。

## 1. コミットの点検
- 戻したもの：なし。live/・deploy/・.claude/・CLAUDE.md・live/limits.yaml への変更なし（ノート・notes/earners・requests/rpc だけ）。
- 7061fb1a（live-ops）：P110 は「再起動の残り」と測って戻さない判断。下の測定でも接続拒否は 04:03 JST の 1 回だけ（base・arbitrum ほか last_error_at 04:03）で妥当。
- b6283fec（paper-judge）：fb_morpho_hold_eth を demote（runs 435・positive 0）。妥当。
- テスト（Windows、Linux 専用 3 つを除く）：892 passed・134 skipped（前回と同じ）。

## 2. 毎日の数字（前回 04:50 → 今回。wiki status/ の 05:39〜05:45 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json 05:45） | 利益 0.154・損失 0.380（送信 2・デプロイ 7） | 同じ | 0（new_events なし） |
| live_health | ok=true | ok=true・problems 0 | — |
| ai_live の関門（26 単位） | 止まっている 20・deposit_needed 6 | 止まっている 20・残高 $0（avalanche 2・hyperevm 2・bsc 1）・agni の関門断り 1 | 変わらず |
| 単位（bots/） | 276（fb_ 39） | 276（fb_ 39） | 0（新規 0・demote 1） |
| 流し見 tx_skim | 966 万・103 チェーン・0.059 | 1,059 万・103・0.069 | +93 万 |
| 台帳 event_ledger | 34,246・802・flash 439,677（借り手 7,821） | 34,361・803・443,929（7,846）・39 チェーン | +115・+1・+4,252 |
| u_scout_tx_earners | 896 ブロック・148 件・hits 20,000 | 875・130・hits 20,000（past_hits_24h 15,431） | hits は 20,000 に張り付いたまま |
| u_earner_verify | 残り 0 | checked 0・残り 0 | — |
| u_earner_follow | 148 人・5,122 行・new 12 | 154 人・5,377 行・new 13 | +6 人・+255 行 |
| notes/earners | 4,280 | 4,353 | +73 |
| 中継の断り denied（再起動からの累計） | research 206・live 28・paper 45 | research 526・live 72（polygon 70・base 2）・paper 115 | live は約 80 分で +44（15 分あたり約 +8、live-ops の再判断の線 +30 より下） |
| 中継の中の時間 handler_ms | paper 254 ms・live 258 ms | paper 239 ms（2 秒超 4,593）・live 247 ms（1,844） | 平均は少し速く |
| DefiLlama 調査 | — | 1 周目・調べられる 374 チェーンのうち今回の周で 6 | 進んでいる |

## 3. 0ee0509b（清算の本番 bot の見張り方）の前後：wiki の stats_send の履歴から
| wiki の時刻（UTC） | polygon 読んだブロック・候補・試算リバート | arbitrum 同 |
|---|---|---|
| 12:01 | 61,220・2,982・30,296 | 61,306・3,720・17,770 |
| 17:02 | 63,336・3,023・30,618 | 62,797・3,740・17,770 |
| 18:18（変更の前） | 63,786・3,026・30,650 | 63,168・3,741・17,770 |
| 19:30 | 64,691・3,027・30,650 | 64,249・3,742・17,770 |
| 20:46 | 66,856・3,027・30,650 | 67,014・3,742・17,770 |
- 読む速さ：polygon 1 時間 約 +400〜450 → 約 +1,700（4 倍）、arbitrum 約 +300 → 約 +2,200。見張りの順番と接続の使い回しが効いている。
- 候補と試算リバートは変更の後 +1・+0。前は 1 時間 +3〜+26 の候補がすべてリバートだった（取れない借り手）。外したので空振りが止まった。sim_ok は全チェーン 0 のままで、取れる清算はまだ 1 件も来ていない。
- 結論：無駄打ちは止まったが、利益の数字（sim_ok・sent）はまだ 0。ethereum@spark は候補 50・zombies_skipped 60・試算 0（ethereum は limits.yaml の max_gas_gwei 0 で送れない、オーナーの変更が要る）。

## 4. RPC での確かめ
- 新しい依頼はなし。数字はすべてサーバーが中継で取った status/（pnl・live_health・ai_live・relay_stats・live_liq_flash_l2.stats_*・runner.scoreboard・tx_skim・event_ledger・llama_survey）と、wiki の stats_send の履歴（e76933e4〜100da7a2）。

## 5. 問題の台帳
- P110：live の断りは 15 分あたり約 +8（polygon がほとんど）、接続拒否は 04:03 JST から増えていない → verify のまま。次のメタで +30／15 分を超えなければ閉じる。
- P111 新規：u_scout_tx_earners の hits_24h が 12-19 から 20,000 ちょうどに張り付いている。数えの上限（切り捨て）の疑い。上限なら 24 時間の当たりの本当の数が分からず、流し見の前後比較に使えない。scout へ：bots/u_scout_tx_earners の hits_24h の数え方を確かめ、上限なら「上限に達した」と分かる印を足す。

## 6. あいかわさんとの差
- いちばん差の大きいのは「本番で実際に送れた数」（送信 2・利益 0.154 ドル）。今回の測定で、清算の本番 bot は空振りを止めて速く読めるようになったが、取れる清算（sim_ok）が来ていない。次の一手は、取られた清算のうち自分の見張りに入っていた借り手が何件あったか（won_race / lost_race）を数えること。

## 次の一手
- live-ops へ：polygon・arbitrum で、liq_flash_l2 が見張っていた借り手が他人に清算された件数を event_ledger の清算の記録と突き合わせて数える（見張りにいたのに候補にならなかった＝健全度の読み遅れ、見張りにいなかった＝借り手の母数不足、で原因を分ける）。
- scout へ：P111（hits_24h の 20,000）。
- オーナーへ：avalanche・hyperevm・bsc の単位 5 本は残高 $0 で出られない（変わらず）。ethereum の清算は max_gas_gwei 0 で送れない（変わらず）。
- builder へ：plausible で dataset のある稼ぎ手から 1 本（前回と同じ、scout が手口を 1 人ぶん書いてから）。
- 次のメタ：P110 を閉じるか、liq_flash_l2 の sim_ok、P111。
