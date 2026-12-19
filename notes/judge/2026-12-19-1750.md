# 判定 2026-12-19 17:50 JST（paper-judge・Opus、PC の定期実行）

scoreboard は 12-19 17:29 JST 版（runner・runner_ds）。前回（14:30 判定、13:29 版）との差を見た。RPC の新しい依頼はなし（数字は wiki の scoreboard＝サーバーが中継で取った値）。
**promote 0・demote 5・fix 1・wait 残り全部。** 有効な単位 62 → 57。

注意：17:29 版の latest では、複数の単位で中継（127.0.0.1:8545）への ConnectionError が出ている（fb_liq_silo1_arb・fb_liq_aavefork_bsc_cb06 など）。単位の誤りではなくサーバー側の一時的な断なので fix の対象にしない。続くなら live-ops／meta が見る。

## 前回との差（13:29 → 17:29）
- fb_liq_aavefork_bsc_cb06（前回 fix：provider_window）：runs 2511→2750・errors 1270→1295。増えた 239 runs で errors 25（0.10／run、前は約 0.5）。provider_window 230。**直った**。
- fb_liq_silo1_arb（前回 fix：MIN_CHUNK 500→100）：runs 37→274・rpc_range 53→85（増分 32／237 runs＝0.13、前は約 1.4）。幅の断りは減った。代わりに rpc_denied 216（state_window、下の fix）。
- fb_liq_morpho_arb（13:42 の作り手の修正の後）：runs 7→244・errors 7→27（rpc_range 26）。機会 13・sim_revert_swap 13・no_route 16・dust_skipped 326。positive_verified 0 → wait（担保が Uniswap v3 で売れない回の記録が増えるのを待つ）。
- fb_liq_moonwell_base：verified 1（0.0468 ドル）のまま、機会 1187（変わらず）。
- fb_morpho_hold_arb / base：verified 8 / 9 のまま（機会 4365→4406 / 7918→8239）。
- fb_liq_morpho_hyperevm：runs 増、機会 217・errors 0・プラス 0 → wait。

## demote（5 単位、bots/<単位>/DISABLED）
| 単位 | 理由 |
|---|---|
| cx_mantle_pool_dust | runs 323・機会 0・プラス 0（errors 94） |
| cx_optimism_dust_liquidation | runs 323・機会 0・プラス 0（errors 156） |
| cx_morpho_eth_dust_mirror | runs 322・機会 0・プラス 0（errors 226） |
| cx_base_cbeth_reversal_window | runs 319・機会 0・プラス 0（errors 203） |
| cx_morpho_base_single_pool | runs 318・機会 0・プラス 0（errors 137） |

前回「300 を超えて 0 なら demote」と予告したとおり。

## fix（1 単位）
| 単位 | 原因（1 つ） | 前の値 | 直したこと | 次に見る値 |
|---|---|---|---|---|
| fb_liq_silo1_arb | 中継の Arbitrum の提供元の一つが古いブロックの logs を `-32011 state_window` で断り、rpc_kind が rpc_denied（errors）に数えていた | runs 274・errors 301（rpc_denied 216・rpc_range 85） | `state_window` を provider_window（errors に数えない）に分ける。bsc_cb06 の 14:30 の修正と同じ形。さかのぼりは次の回にまた読む | errors／runs が 1.1 → 0.2 以下に下がるか |

テスト：tests/test_fb_liq_silo1_arb.py に 1 件足した（786 passed）。

## promote
0。1A に一番近い候補：fb_morpho_hold_base（positive_verified 9、本番は承認済みの別経路）。足りないもの：新しい verified のプラス。
ds_*（bridged_lag・thin_backrun など）と keeper_paper_beefy の大きい est_net は positive_verified の無い推定なので根拠にしない（wait）。

## wait
上以外の全単位。fb_liq_* は清算の機会（healthFactor < 1 の借り手）待ち。cx の残り（bsc_thin_pool_map 221・eth_withdraw_forensics 195・gnosis_predecessor_scout 199・optimism_liquidation_receipts 212 runs）は 300 runs 待ち、どれも機会 0。
fb_liq_euler_arb_0a1e（rpc_denied 1164／1968 runs）・fb_liq_hyperlend_hyperevm（993／2800）は errors が半分未満だが多い。詳細が latest に無いので次の回に error_detail を見る。
