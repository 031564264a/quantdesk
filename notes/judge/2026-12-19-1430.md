# 判定 2026-12-19 14:30 JST（paper-judge・Opus、PC の定期実行）

scoreboard は 12-19 13:29 JST 版（runner・runner_ds）。前回（13:00 判定、12:44 版）との差を見た。RPC の新しい依頼はなし（数字は wiki の scoreboard＝サーバーが中継で取った値）。
**promote 0・demote 10・fix 2・wait 残り全部。**

## 前回との差（12:44 → 13:29）
- fb_liq_moonwell_base：verified 1（0.0468 ドル）のまま、機会 1187。
- fb_morpho_hold_arb / base：verified 8 / 9 のまま（機会 4365 / 7918）。
- fb_liq_morpho_arb：runs 7・errors 7（rpc_range）。13:42 の作り手の修正（幅 100 まで）が入った後の数字はまだ無い。
- cx_* の 300 runs 待ち：mantle_pool_dust 299・optimism_dust_liquidation 299・morpho_eth_dust_mirror 298・cbeth_reversal 295・morpho_base_single_pool 294。どれも機会 0。次の回で 300 を超えて 0 なら demote。

## demote（10 単位、bots/<単位>/DISABLED）
| 単位 | 理由 |
|---|---|
| cx_bsc_c_token_venue_scout | runs 362・機会 0・プラス 0（venues 0） |
| cx_eth_recipient_forensics | runs 417・errors 100・候補 0 |
| cx_gnosis_pool_peer_forensics | runs 376・errors 90・samples 0 |
| cx_mantle_thin_reversal_scout | runs 360・reversals 0 |
| cx_soneium_thin_cycle_scout | runs 374・swaps 0 |
| cx_sonic_peer_router_scout | runs 391・errors 214・候補 0 |
| cx_sonic_reverse_flow_scout | runs 616・reverse_pairs 0 |
| cx_sonic_swap_pool_map | runs 423・edge unproven |
| ds_scout_keeper_chainlink | runs 190・errors 463（runs 超え）・earners 0 |
| ds_scout_beefy_harvest_keepers | runs 112・errors 223（runs 超え）・earners 0 |

cx の偵察専用の 8 単位は、これまで 300 runs の規定の外として残していたが、どれも 300 runs を超えて機会・候補 0（多くは ReadTimeout）。規定（runs 300 以上でプラス 0）どおり止めて RPC を回す。

## fix（2 単位）
| 単位 | 原因（1 つ） | 前の値 | 直したこと | 次に見る値 |
|---|---|---|---|---|
| fb_liq_silo1_arb | eth_getLogs の幅の下限 500 が、中継の Arbitrum の幅 100 までの提供元に断られる | runs 37・errors 54（rpc_range 53）・chunk 500 で固定 | MIN_CHUNK 500→100（fb_liq_morpho_arb の 13:42 の修正と同じ値） | rpc_range／runs が 1 未満に下がるか |
| fb_liq_aavefork_bsc_cb06 | 中継の BSC の提供元の一つが「最新 250 ブロックだけ」の logs で、さかのぼりが断られて rpc_denied に数えられる | runs 2511・errors 1270（rpc_denied 1237） | その答えを provider_window（errors に数えない）に分ける。さかのぼりは次の回にまた読む | errors／runs が 0.5→0.05 程度に下がるか |

テスト：tests/test_fb_liq_silo1_arb.py・tests/test_fb_liq_aavefork_bsc_cb06.py に 1 件ずつ足した。

## promote
0。1A に一番近い候補：fb_morpho_hold_base（positive_verified 9、本番は承認済みの別経路）。足りないもの：新しい verified のプラス。
ds_*（bridged_lag・thin_backrun など）と keeper_paper_beefy の大きい est_net は positive_verified の無い推定なので根拠にしない（wait）。

## wait
上以外の全単位。fb_liq_* は清算の機会（healthFactor < 1 の借り手）待ち。前回（2026-12-19-1240.md）の表と同じ。
