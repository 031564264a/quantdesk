# 判定 2026-12-19 13:00 JST（paper-judge・Opus、PC の定期実行）

scoreboard は 12-19 12:44 JST 版（runner・runner_ds）。前回（12:40 判定、12:29 版）から 15 分しか経っていないので短い回。
**promote 0・demote 1・fix 0・wait 残り全部。** RPC の新しい依頼はなし。

## 前回との差（12:29 → 12:44）
- fb_liq_moonwell_base：verified 1（0.0468 ドル）のまま、機会 1187。
- fb_morpho_hold_arb / base：verified 8 / 9 のまま（機会 4329 / 7881）。
- ds_thin_backrun_bsc_memepools：runs 436・errors 91（+0）。前回の fix は効いたまま。
- cx_* の 300 runs 待ち：cbeth_reversal 290・mantle_pool_dust 294・morpho_base_single_pool 289・morpho_eth_dust_mirror 293・optimism_dust_liquidation 294・optimism_liquidation_receipts 192・keeper_paper_convex 265。どれも機会 0。

## demote（1 単位）
| 単位 | 理由 |
|---|---|
| cx_base_weth_self_dust | runs 292・errors 285（98%）・機会 104・プラス 0。sim_ok が一度も true にならない（errors が runs の半分以上で直す見込みなし） |

## fix
0。

## promote
0。1A に一番近い候補：fb_morpho_hold_base（positive_verified 9、本番は承認済みの別経路）。足りないもの：新しい verified のプラス。
ds_* の大きい est_net は positive_verified の無い推定なので根拠にしない。

## wait
前回（2026-12-19-1240.md）の表と同じ。次の回で 300 runs を超えて機会 0 の cx_* は demote。
