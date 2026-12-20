# 判定 2026-12-20 16:00 JST（Opus・paper-judge-pc）

前回（Opus）は 15:00 JST。成績表は wiki の status/runner.scoreboard.json（updated 1797749109）と runner_ds.scoreboard.json（updated 1797749087、248 単位）。数字はサーバーが中継の RPC で取った値だけ（新しい RPC 依頼なし）。DISABLED と research: 1 の単位は対象外。

**promote 0・demote 0・fix 0・ほかは wait 継続。**

## 前回（15:00）との差
| 単位 | 変化 | 判定 |
|---|---|---|
| fb_morpho_hold_base | 機会 10048→10135、verified 9→9 | wait（別経路で本番承認済み） |
| fb_morpho_hold_arb | runs 4220→4280、機会 4498→4498、verified 8→8 | wait |
| fb_liq_moonwell_split_base | runs 1057→1117、機会 90→90、verified 5→5、errors 161→161 | wait（申請済み） |
| fb_liq_moonwell_base | runs 7466→7586、機会 1187、errors 978→990、verified 1 | wait |
| fb_liq_aavefork_arb | runs 4304→4364、機会 105→105、positive 0 | wait（ai_reviewed） |
| 審査済みのほかの fb_liq_*・fb_redeem_base_6b29 | 機会 0 のまま | wait（清算待ちの見張り） |
| fb_liq_morpho_base_v4 | runs 5→5（last_ok 1797673839 から動いていない） | wait |
| ds_*（thin_backrun_gnosis 機会 12773→13043、bridged_lag_measure 660→661 ほか） | 推定のプラスのみ、positive_verified 無し | wait（DeepSeek は使わない指示のため判定のみ） |
| ds_bridged_usdc_gap | errors 175→175 | wait |
| cx_linea_fork_dust | runs 26→38、errors 5→5、latest sim_ok false | wait |
| keeper_paper_beefy | positive 5（verified 無し） | wait |

## 気づいたこと
- runner_ds の 16 単位（fb_liq_moonwell_base・fb_morpho_hold_base・fb_liq_moonwell_split_base・fb_liq_euler_arb_0a1e ほか）の latest に「127.0.0.1:8545 /paper/base … Max retries exceeded（接続拒否）」。last_ok は成績表の更新時刻と同じなので一時的（中継の入れ直し f537e4b0b の頃）と見る。次の回も続けば notes/problems.md に足す。

## demote / fix
なし。runs≥300 でプラス 0 は ai_reviewed の見張り単位と liq_window_gold だけで、止めない。

## 1A に一番近い候補と足りないもの
fb_liq_moonwell_split_base（positive_verified 5、申請済み live/requests/fb_liq_moonwell_split_base.md）。足りないのは利益の大きさ（1 件約 0.001 ドル）だけ。新しい申請なし。
