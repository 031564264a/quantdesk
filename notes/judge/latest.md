# 判定 2026-12-20 17:00 JST（Opus・paper-judge-pc）

前回（Opus）は 16:00 JST。成績表は wiki の status/runner.scoreboard.json（updated 1797752699）と runner_ds.scoreboard.json（updated 1797752697、248 単位）。数字はサーバーが中継の RPC で取った値だけ（新しい RPC 依頼なし）。DISABLED と research: 1 の単位は対象外。

**promote 0・demote 0・fix 0・ほかは wait 継続。**

## 前回（16:00）との差
| 単位 | 変化 | 判定 |
|---|---|---|
| fb_morpho_hold_base | 機会 10135→10303、verified 9→9、errors 213 | wait（別経路で本番承認済み） |
| fb_morpho_hold_arb | 機会 4498→4501、verified 8→8 | wait |
| fb_liq_moonwell_split_base | 機会 90→90、verified 5→5、errors 161→162 | wait（申請済み） |
| fb_liq_moonwell_base | 機会 1187、errors 990→1022、verified 1 | wait |
| fb_liq_aavefork_arb | 機会 105→105、positive 0、errors 1059 | wait（ai_reviewed） |
| 審査済みのほかの fb_liq_*・fb_redeem_base_6b29 | 機会 0 のまま | wait（清算待ちの見張り） |
| fb_liq_morpho_base_v4 | last_ok 1797673839 から動いていない | wait |
| ds_*（thin_backrun_gnosis 機会 13043→13255、bridged_lag_measure 661→663 ほか） | 推定のプラスのみ、positive_verified 無し | wait（DeepSeek は使わない指示のため判定のみ） |
| cx_linea_fork_dust | errors 5→5、latest sim_ok false（await_peer_weth_direct_flash_example） | wait |
| keeper_paper_beefy | positive 5（verified 無し） | wait |

## 気づいたこと
- 前回書いた 16 単位の latest の「/paper/base … Max retries exceeded」は今回も同じ 16 単位に残る。ただし中身は logs_fwd などの補助の読みの error_detail で、head は進んでいる（fb_liq_moonwell_split_base 72811601、fb_liq_moonwell_base 72811565）、last_ok は成績表の更新時刻と同じ、errors の増えは 1 時間で 0〜32（moonwell_split 161→162）。単位は動いているので problems.md には足さない（P84 と同じ中継の一時的な停止の残りと見る）。

## demote / fix
なし。runs≥300 でプラス 0 は ai_reviewed の見張り単位と liq_window_gold だけで、止めない。

## 1A に一番近い候補と足りないもの
fb_liq_moonwell_split_base（positive_verified 5、申請済み live/requests/fb_liq_moonwell_split_base.md）。足りないのは利益の大きさ（1 件約 0.001 ドル）だけ。新しい申請なし。
