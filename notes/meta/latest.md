# メタ日報 2026-12-20 04:50 JST

前回のメタ：12-20 04:00（875540e7）。対象はその後の main 19 コミット（647d8eb2 まで。earn/harvest 6・偵察 3・live-ops 2・会話の Opus 3（0ee0509b・dd813683・ダッシュボード 2）・研究 1・整理 1・paper-judge 1・作り手 1）。

## 1. コミットの点検
- 戻したもの：なし。live/limits.yaml・承認ファイル・鍵への変更なし。
- 0ee0509b（会話の Opus、オーナー指示）：liq_flash_l2 の DEBT_MAX 5,000→5,000 万ドル、取れない借り手（担保 0・閾値 1% 未満）を外す、見張り順を HF が 1 に近い順。損の上限はフラッシュローンの取り消しのまま。中継は接続の使い回し（QD_RELAY_KEEPALIVE=0 で戻せる）。ルール違反なし。
- 778f0bac（live-ops）：P106 は誤報として健康診断の比較間隔を 10 分以上に、P108 の multicall タイムアウトも半分に分けて読み直す。妥当。
- テスト（Windows、Linux 専用 3 つを除く）：892 passed・134 skipped、終了コード 0（前回 870）。

## 2. 毎日の数字（前回 04:00 → 今回。wiki status/ の 04:29〜04:45 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json 04:45） | 利益 0.154・損失 0.380 | 利益 0.154・損失 0.380（送信 2・デプロイ 7） | 0（new_events なし） |
| live_health | ok=false（P106） | ok=true・problems 0 | 回復（P106 は誤報で直った） |
| ai_live の関門 | deposit_needed 6・止まっている 20 | 同じ形（avalanche ほか残高 $0、agni は関門で断り） | 変わらず |
| 単位（bots/） | 275（fb_ 38） | 276（fb_ 39：fb_liq_surge_arb） | +1 |
| 流し見 tx_skim | 905 万・82 チェーン・0.067 | 966 万・103 チェーン・0.059 | +61 万・+21 チェーン |
| 台帳 event_ledger | 33,923・800・flash 429,364（借り手 7,767） | 34,246・802・439,677（7,821）・39 チェーン | +323・+2・+10,313 |
| u_scout_tx_earners | 293 ブロック・83 件・hits 20,000 | 896・148・20,000 | 上限 20,000 に張り付いたまま |
| u_earner_verify | 残り 0 | checked 0・残り 0 | — |
| u_earner_follow | 152 人・5,256 行・new 0 | 148 人・5,122 行・new 12 | 人・行は減（入れ替わり）、new は 0→12 |
| notes/earners | 4,199 | 4,280 | +81 |
| 中継の断り denied | research 392・paper 12・live 0 | research 206・live 28・paper 45 | 中継の再起動で数え直し。**live の断りが 0→28**（P110） |
| 中継の中の時間 handler_ms（新設） | — | paper 平均 254 ms・2 秒超 2,078／live 258 ms・2 秒超 797 | 初回の値 |
| 本番 liq_flash_l2（send） | polygon 候補 3,026・sim_ok 0・revert 30,650／arbitrum 3,741・0 | polygon 3,027・0・30,650／arbitrum 3,742・0・17,770 | 0ee0509b の後の値はまだ（stats の数は増えていない） |
| 試し打ち liq_flash_l2（dryrun） | — | polygon zombies_skipped 206・arbitrum 68、ethereum spark 候補 228 | 取れない借り手を外し始めた |

## 3. RPC での確かめ
- 新しい依頼はなし。数字はすべてサーバーが中継で取った status/（pnl・live_health・ai_live・relay_stats・live_liq_flash_l2.stats_*・runner.scoreboard）。

## 4. 問題の台帳・直したこと
- P110 新規：0ee0509b の中継の書き換え（接続の使い回し）の直後、live レーンの断りが 0→28、本番 liq_flash_l2 の last_error が全チェーンで「接続拒否（127.0.0.1:8545）」、polygon は「no capacity for lane live」。再起動の一瞬の残りか、使い回しの不具合かは未確認。scroll・optimism の試し打ちは「API key is not allowed to access blockchain」（paper レーンの鍵がこのチェーンに無い）。live-ops へ：次の 2 回の relay_stats で live の denied が増え続けるなら QD_RELAY_KEEPALIVE=0 で戻して前後を比べる。

## 5. あいかわさんとの差
- いちばん差の大きいのは前回と同じ「本番で実際に送れた数」（送信 2・利益 0.154 ドル・損失 0.380 ドル）。今回は 0ee0509b（大口を見張りに入れる）の効果を次のメタで測る：比べる指標は本番 liq_flash_l2 の sim_ok と sent（前：polygon 0・arbitrum 0）。

## 次の一手
- live-ops へ：P110（live の断り 28 と接続拒否）。増え続けるなら使い回しを戻す。
- オーナーへ：avalanche・hyperevm・bsc の単位 6 本は残高 $0 で出られない（前回と同じ）。
- builder へ：plausible で dataset のある稼ぎ手からまねる 1 本（偵察は 3 回続けて「まねる相手 0」なので、先に scout が plausible の手口を 1 人ぶん dataset 付きで書くこと）。
- 次のメタ：0ee0509b の前後（sim_ok・sent）、P110、u_scout_tx_earners の hits が 20,000 に張り付いている件（上限なのか本当の数なのか）。
