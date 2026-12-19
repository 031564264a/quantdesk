# 判定 2026-12-19 23:50 JST（paper-judge・Opus、PC の定期実行）

scoreboard は wiki 06c805b2（12-19 23:32 JST 版、runner・runner_ds）。前回（23:00 判定、a60414bb＝22:31 版）との差を見た。RPC の新しい依頼はなし（数字はサーバーが中継で取った scoreboard の値）。
**promote 0（新規）・demote 0・fix 0・wait 残り全部。** fb_liq_moonwell_split_base は前回 promote 済み（申請書 live/requests/fb_liq_moonwell_split_base.md）のまま。

## 前回との差（22:31 → 23:32）
| 単位 | 変化 | 判定 | メモ |
|---|---|---|---|
| fb_liq_moonwell_split_base | runs 213→251、positive_verified 3→4、est_net 0.0096→0.016 ドル、機会 43→69 | promote のまま | 1 回の純益は約 0.006 ドルのまま。fail_by_kind は dust_skipped 48・sim_negative 15・sim_revert_protocol 4・race_lost 2。errors 44 のまま（中継に一時つながらない回の rpc_denied） |
| fb_liq_aave_mantle_agni | 新規、runs 4、errors 2（rpc_denied） | wait | 作り手の新しい単位（Mantle の Aave v3 型プール 0x458F2934、まねた相手 0xb17ac940）。借り手 7・healthFactor<1 は 0。清算の機会待ち。本番の契約は bots/…/live にあり未確認（機会が出てから読む） |
| fb_liq_aave_mantle | errors 164→170（rpc_denied） | wait | 借り手 69・不健全 0 |
| fb_liq_aavefork_mantle_d9a4 | errors 128→130 | wait | 前の注意（テストが 15 ドルの返済で 15,000 ドルを固定）は未解決、機会が出るまで本番に進まない |
| fb_liq_aave2_poly_3f4a | errors 59→66（service temporarily unavailable・rpc_range） | wait | 不健全 67 はすべて dust_skipped |
| fb_liq_moonwell_base | errors 638→653 | wait | verified 1（0.0468 ドル）のまま |
| fb_morpho_hold_base / eth | 機会 8576→8627 / 680→757 | wait | verified 9 / 0 のまま |
| ds_*（bridged_lag・thin_backrun・xvenue_split） | positive が増加 | 判定しない | positive_verified の無い推定。DeepSeek を使わない指示で直さない |
| cx_eth_withdraw_forensics・cx_gnosis_predecessor_scout・cx_optimism_liquidation_receipts | errors +2 ずつ | wait | 300 runs 未満 |

ほかの単位は差なし。u_*（サーバーの道具）は判定の対象外。

## demote / fix
0 / 0。300 runs 以上で errors が半分以上・直す見込みの無い fb_* は無い。

## promote
新規 0。1A に一番近い（promote 済みを除く）：fb_morpho_hold_base（verified 9、本番は承認済みの別経路）。次点 fb_liq_moonwell_base（verified 1、errors の大半は中継の rpc_denied）。
