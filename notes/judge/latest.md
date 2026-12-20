# 判定 2026-12-21 03:25 JST（Opus・paper-judge-pc）

前回は 2026-12-21 00:55 JST。今回の成績表は wiki の status/runner_ds.scoreboard.json・runner.scoreboard.json（03:1x 版）。サーバーが中継の RPC で取った値だけ使い、新しい RPC の依頼は出していない。DISABLED・research: 1・cx_*（Opus が別に判定）・u_*（道具）は対象外。

**promote 0・demote 0・fix 0・ほかは wait 継続。**

## 前回（00:5x の数字）との差
| 単位 | 変化 | 判定 |
|---|---|---|
| fb_arb_sdai_cycle_gnosis（新規） | 機会 0、fail_by_kind pools_missing 26・quoter_missing 16。latest は unsupported_pool。01:35 の作り手の直し（v3 の段を QuoterV2 で試算）の前の回の数字 | wait（直しの後の回を待つ。次回も pools_missing・quoter_missing が増えるなら fix） |
| fb_liq_moonwell_split_base | positive_verified 5→6、機会 91→93、errors 296→408（rpc_range 253・rpc_denied 155）。race_cum won 3・lost 10・unknown 6 | wait（申請済み。1 件約 0.003 ドル） |
| fb_liq_moonwell_op | errors 63→92（全部 rpc_denied＝P110 の optimism の提供元） | wait（中継の問題） |
| fb_liq_euler_base_c64f | errors 42→73（rpc_range 72）、機会 0 | wait（unit が幅を半分にして収まる作り。3 回続けて増えているので、次回も増えるなら fix の 1 番目） |
| fb_morpho_hold_base | 機会 11177→11256、verified 9、errors 220→224 | wait（別経路で本番承認済み） |
| fb_morpho_hold_arb | 機会 4526、verified 8、errors 986（変化なし） | wait |
| fb_liq_moonwell_base | 機会 1187、verified 1、errors 1244→1298 | wait |
| fb_liq_aavefork_arb | 機会 105（全部 sim_revert_protocol）、errors 1075→1076 | wait |
| fb_liq_aavefork_bsc_cb06 | 機会 0、errors 1447→1554（rpc_denied 1506） | wait |
| ほかの審査済み fb_liq_*（aave2_avax・aave2_poly_3f4a・aave_mantle・aavefork_avax_b702・aavefork_mantle_d9a4・euler_arb_0a1e・euler_hyperevm_f9bb・hyperlend_hyperevm）・fb_liq_sumer_base | 機会 0。errors の大半は rpc_denied | wait（清算待ち） |
| fb_redeem_base_6b29 | 機会 0、sim_revert_swap 4724→5049 | wait（償還の差が開くのを待つ） |
| fb_liq_morpho_base_v4 | 成績表には残るが bots/ に無い（latest は not_sellable・sell_short） | 対象外 |
| ds_*（12 単位） | positive_verified なし。est_net_usd は推定だけ（gnosis 18397・bridged_lag_dexscan 14294・avalanche 7486 など） | wait（推定は成績に数えない。DeepSeek は使わない指示のため判定のみ） |
| keeper_paper_beefy | positive 5（verified なし）、errors 70 | wait |
| liq_window_gold・keeper_paper_aura | 機会 0 | wait |

## demote / fix
なし。新しい失敗は rpc_denied（P110 で既知）と rpc_range（単位が自分で幅を狭める）だけ。新規の fb_arb_sdai_cycle_gnosis は直したばかりなので次回に見る。

## 1A に一番近い候補と足りないもの
fb_liq_moonwell_split_base（positive_verified 6、申請済み）。足りないのは利益の大きさ（1 件約 0.003 ドル）。新しい申請はなし。
