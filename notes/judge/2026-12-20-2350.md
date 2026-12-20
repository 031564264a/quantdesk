# 判定 2026-12-20 23:50 JST（Opus・paper-judge-pc）

前回は 23:05 JST（ChatGPT、抜粋のため多くが「データなし」）。数字は 22:45 版（22:50 の Opus 判定）と比べる。成績表は wiki の status/runner_ds.scoreboard.json・runner.scoreboard.json（updated 2026-12-20 23:44:50 JST）。サーバーが中継の RPC で取った値だけで、新しい RPC 依頼なし。DISABLED・research: 1・cx_* は対象外。

**promote 0・demote 0・fix 0・ほかは wait 継続。**

## 前回（22:45 の数字）との差
| 単位 | 変化（22:45→23:44） | 判定 |
|---|---|---|
| fb_liq_moonwell_op | runs 494、errors 14→39（全部 rpc_denied・P110 の optimism の提供元）、no_opportunity 340→454、dust_skipped 124→125、price_unreliable 5（新） | wait（中継の振り分けの問題。単位の不具合ではない。rpc_denied の増え方が早いので次回も見る） |
| fb_liq_euler_base_c64f | runs 279、errors 1→8（rpc_range 7）、機会 0 | wait |
| fb_morpho_hold_base | 機会 10974→11052、verified 9→9、errors 214→215 | wait（別経路で本番承認済み） |
| fb_morpho_hold_arb | 機会 4523→4523、verified 8、errors 986→986 | wait |
| fb_liq_moonwell_split_base | 機会 90、verified 5、errors 170→195（rpc_denied 155） | wait（申請済み） |
| fb_liq_moonwell_base | 機会 1187、verified 1、errors 1160→1177 | wait |
| fb_liq_aavefork_bsc_cb06 | 機会 0、errors 1445→1446 | wait（清算待ち） |
| fb_liq_aavefork_arb | 機会 105（全部 sim_revert_protocol）、errors 1073→1075 | wait |
| ほかの審査済み fb_liq_*（aave2_avax・aave2_poly_3f4a・aave_mantle・aavefork_avax_b702・aavefork_mantle_d9a4・euler_arb_0a1e・euler_hyperevm_f9bb・hyperlend_hyperevm）・fb_liq_sumer_base | 機会 0。errors の大半は rpc_denied（中継） | wait（清算が来るのを待つ。runs≥300・プラス 0 だが、出来事待ちの清算 bot で本番審査済みなので demote しない） |
| fb_redeem_base_6b29 | 機会 0、sim_revert_swap 4332（換金経路の試算が通らない） | wait（償還の差が開くのを待つ） |
| fb_liq_morpho_base_v4 | runs 5・機会 9（not_sellable 4・sell_short 4）、bots/ に無い | 対象外 |
| ds_*（11 単位） | positive_verified の値なし。est_net_usd は推定だけ（gnosis 18015・avalanche 7471・bridged_lag_dexscan 14294 など、同じ取引の eth_call で確かめていない） | wait（推定は成績に数えない。DeepSeek は使わない指示のため判定のみ） |
| keeper_paper_beefy | positive 5（verified なし）、errors 69→70 | wait |
| liq_window_gold | プラス 0 | wait |

## demote / fix
なし。新しい失敗は rpc_denied（中継の提供元・既知 P110）と rpc_range（一時的）だけで、単位の中身の不具合は見つからない。

## 1A に一番近い候補と足りないもの
fb_liq_moonwell_split_base（positive_verified 5、申請済み）。足りないのは利益の大きさ（1 件約 0.003 ドル）。新しい申請なし。
