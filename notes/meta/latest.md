# メタ日報 2026-12-19 12:30 JST

前回のメタ：12-18 17:50。対象はその後の main 80 コミット（b61335cf まで。75 本は earn/harvest）。この PC の前の回が途中で止まったので続きから行った。

## 1. コミットの点検
- 戻したもの：なし。live/limits.yaml・.claude/hooks・承認ファイル・停止スイッチに触れたコミットは無い。
  - f2c4126b（earn/auto）：bsc@aave_auto_bsc_0xcb0620 を本番 liq_flash_l2 の targets.json に（再現 証拠なし）。limits.yaml の max_gas_gwei に bsc が無いので auto_release は出さない（害は無い）。ついでに note_1218 が \u エスケープに書き換わった（見た目だけ）。
- テスト（Windows、Linux 専用 3 つを除く）：690 passed・125 skipped（前 681・125。+3 は今回の test_relay_live_chains）。

## 2. 毎日の数字（前回 12-18 17:50 → 今回、wiki status/ の 12-19 12:21〜12:30 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json） | 利益 0.13・損失 0.03（sent 1・deploys 1） | 同じ（new_events 0） | 0 |
| 本番の健康診断 live_health | ok=false（live の断り +3） | ok=false（live の断り +3） | 原因を特定（P85） |
| 本番 liq_flash_l2（send） | Polygon 候補 2,905・Arbitrum 3,658、sim_ok 0 | Polygon 2,953・Arbitrum 3,707、sim_ok 0・sent 0。optimism・ink・scroll は stats に行すら無い | P36b・P85 |
| 関門 ai_live | 通過 0／29 | 通過 0／29（paper のプラス 0 回 14・止まっている 13・args_base 2） | 0 |
| 単位（bots/） | 268（fb_ 31） | 268（fb_ 31） | 0（作り手は P63 で止まったまま） |
| 流し見 tx_skim（txs_24h・chains・coverage） | 240 万・77・0.058 | **652 万**・80・0.068 | +412 万 |
| 台帳 event_ledger（events・sources・flash） | 24,330・656・240,789 | 30,402・739・304,936 | +6,072・+83・+64,147 |
| u_scout_tx_earners | 562 ブロック・当たり 141・hits_24h 4,325 | 388 ブロック・当たり 29・hits_24h 20,000（上限の値に張り付いている見込み） | 増えた |
| u_earner_verify | checked 6・remaining 150 | checked 0・**remaining 0**、累計 3,784 人（plausible 1,299・no_profit 1,915・one_sided 460・own_funds 15・unverified 95） | 詰まりが解けた（P81 closed） |
| u_earner_follow | 137 人・rows 4,759・new_rows 6 | 145 人・rows 4,821・new_rows 2 | +8 人・+62 行 |
| DefiLlama 調査 | rows 660／1,770 | protocol_rows 3,201・list 3,200／3,612・TVL の 67% 済み | 進んだ |
| 中継 denied（起動からの累計） | research 77・paper 6・live 12 | research 1,992・paper 87・**live 296**（optimism 148・ink 74・scroll 74、すべて pick_miss＝live の提供元なし） | live +284 |
| 中継の鍵付き keyed_probe | added 6／19 | added 31／87（Alchemy の多くは -32600＝その鍵で有効でないネットワーク） | P76 closed |

## 3. RPC での確認
- 今回の新しい依頼はなし。数字はすべてサーバーが中継で取った wiki status/（relay_stats・live_liq_flash_l2.stats_send・runner.scoreboard）による。
- ai_live のデプロイ tx は変わらず wiki に無く**未確認**。

## 4. 問題の台帳・直したこと
- closed：P81（remaining 150→0）、P76（keyed_probe added 6→31）。
- 新しく P85 を見つけて直した：中継の live レーンの公開ノードが base・arbitrum・polygon 固定。limits.yaml が本番を許す optimism・scroll・ink・gnosis の live の呼び出しは提供元が無く全部断られていた（live の断り 296 のすべて、live_health ok=false の原因、liq_flash_l2 の optimism 市場（再現 positive）が一度も動けない）。
  - 直し：rpc_relay.py の LIVE_PUBLIC_CHAINS を limits.yaml の max_gas_gwei > 0 から読む（読むだけ。書き換えない）。config/agentdesk.yaml の op_public・scroll_public・ink_pub0/1・gnosis_public に live を足す（P65 の polygon_public と同じ形）。テスト tests/test_relay_live_chains.py（limits の本番チェーンにはすべて live の提供元があること）。qd-sync が中継を自動で再起動する。
  - 仮説：再起動後の denied.live 296→0 付近、liq_flash_l2 の stats_send に optimism・ink・scroll の行が出る。測り方：次回の relay_stats の denied_by の live:*、live_health。
  - 送る守り（limits・停止スイッチ・関門・CASH の確かめ）は bot 側にあり、この変更で緩むものは無い。

## 5. あいかわさんとの差
- 数の差がいちばん大きいのは変わらず流し見（coverage 6.8%、1 日 652 万＝約 3.6%）。ただ前回から 2.7 倍に増え、後ろの確かめも追いついた。今回は「本番が読めない」という漏斗の出口の詰まり（P85）を先に直した。

## 次の一手
- builder へ：plausible 1,299 人のうち plausible_evented（清算などのイベント付き）9 人：mantle 4（0x0cc26940・0x16074648・0x71e0ea4c・0xdf4eeb1d）・ethereum 2・base 0xb28ffbd2・arbitrum 0xb1c7571c・gnosis 0x10497611。limits に入っている base・arbitrum・gnosis の 3 人から u_earner_follow の行が 10 件以上たまった相手を 1 単位。mantle・ethereum は paper のみ（P80）。
- live-ops へ：中継が 12-18 夜〜12-19 に何度か Connection refused・Read timed out（liq_flash_l2 の全市場の last_error）。P85 の再起動後、live の断りと optimism・ink・scroll の市場の stats を見る。ai_live のデプロイ tx を wiki に出す（持ち越し）。
- 次のメタ：P85 を数字で閉じる。P36b（経路の無い組への試算、sim_ok 0 のまま 3 日目）に 3 回目の手を検討。
- オーナーへ：Fable の鍵（P63）は変わらず待ち。Alchemy の鍵で optimism などのネットワークを有効にすると、鍵付きの live の提供元を増やせる（keyed_probe の -32600）。
- 台帳の番号：P83・P84 は同じ時刻に live-ops・判定役が使ったので、この回の問題は P85。

## 12:50 追記（短い回、詳細は notes/meta/2026-12-19-1250.md）
- 戻したもの なし。テスト 692 passed・125 skipped。live_health は 12:45 版で ok=true。live の断りは 150・75・75 でまだ増加中（P85 の直しは中継に未反映）。次回に閉じるか判定。
