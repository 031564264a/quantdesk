# 判定 2026-12-21 00:55 JST（Opus・paper-judge-pc）

前回は 2026-12-20 23:50 JST（成績表 23:44 版）。今回の成績表は wiki の status/runner_ds.scoreboard.json・runner.scoreboard.json（00:5x 版）。サーバーが中継の RPC で取った値だけ使い、新しい RPC の依頼は出していない。DISABLED・research: 1・cx_* は対象外。

**promote 0・demote 0・fix 0・ほかは wait 継続。**

## 前回（23:44 の数字）との差
| 単位 | 変化 | 判定 |
|---|---|---|
| fb_liq_moonwell_op | errors 39→63（全部 rpc_denied「API key is not allowed to access blockchain」＝P110 の optimism の提供元）、no_opportunity 454→573。latest は shortfall_accounts 129・skipped 129（dust） | wait（中継の振り分けの問題。単位の不具合ではない） |
| fb_liq_euler_base_c64f | errors 8→42（rpc_range 7→41）、機会 0、unhealthy_accounts 0 | wait（unit.py は rpc_range で getLogs の幅を半分にする作り（unit.py:415-423）なので、自分で収まる。次回も増えるなら fix 候補） |
| fb_morpho_hold_base | 機会 11052→11177、verified 9→9、errors 215→220 | wait（別経路で本番承認済み） |
| fb_morpho_hold_arb | 機会 4523→4526、verified 8、errors 986 | wait |
| fb_liq_moonwell_split_base | 機会 90→91、verified 5、errors 195→296（rpc_denied 155・rpc_range 141） | wait（申請済み） |
| fb_liq_moonwell_base | 機会 1187、verified 1、errors 1177→1244 | wait |
| fb_liq_aavefork_bsc_cb06 | 機会 0、errors 1446→1447 | wait |
| fb_liq_aavefork_arb | 機会 105（全部 sim_revert_protocol）、errors 1075 | wait |
| ほかの審査済み fb_liq_*（aave2_avax・aave2_poly_3f4a・aave_mantle・aavefork_avax_b702・aavefork_mantle_d9a4・euler_arb_0a1e・euler_hyperevm_f9bb・hyperlend_hyperevm）・fb_liq_sumer_base | 機会 0。errors の大半は rpc_denied | wait（清算待ち。本番審査済みの出来事待ちなので demote しない） |
| fb_redeem_base_6b29 | 機会 0、sim_revert_swap 4332→4724 | wait（償還の差が開くのを待つ） |
| fb_liq_morpho_base_v4 | bots/ に無い | 対象外 |
| ds_*（12 単位） | positive_verified なし。est_net_usd は推定だけ（gnosis 18257・bridged_lag_dexscan 14294・avalanche 7483 など） | wait（推定は成績に数えない。DeepSeek は使わない指示のため判定のみ） |
| keeper_paper_beefy | positive 5（verified なし）、errors 70 | wait |
| liq_window_gold・keeper_paper_aura | 機会 0 | wait |

## demote / fix
なし。新しい失敗は rpc_denied（中継の提供元・P110 で既知）と rpc_range（単位が自分で幅を狭める）だけ。

## 1A に一番近い候補と足りないもの
fb_liq_moonwell_split_base（positive_verified 5、申請済み）。足りないのは利益の大きさ（1 件約 0.003 ドル）。新しい申請はなし。
