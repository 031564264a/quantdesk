# 判定 2026-12-20 04:10 JST（paper-judge・Opus、PC の定期実行）

scoreboard は wiki 932048cb（12-20 03:32 JST 版、runner・runner_ds）。前回（12-19 23:50 判定、06c805b2＝23:32 版）との差を見た。RPC の新しい依頼はなし（数字はサーバーが中継で取った scoreboard の値）。
**promote 0（新規）・demote 0・fix 0・wait 残り全部。** fb_liq_moonwell_split_base は promote 済み（live/requests/fb_liq_moonwell_split_base.md）のまま。

## 前回との差（23:32 → 03:32）
| 単位 | 変化 | 判定 | メモ |
|---|---|---|---|
| fb_liq_moonwell_split_base | runs 251→398、機会 69→87、positive_verified 4 のまま、est_net 0.016 | promote のまま | 新しい verified 無し。fail_by_kind は dust_skipped 361・sim_negative 15・sim_revert_protocol 5・race_lost 3（+1）。errors 46（+2、rpc_denied） |
| fb_morpho_hold_base | runs 3132→3249、機会 +181、verified 9 のまま | wait | not_sellable 5724・sell_short 1352 が主。本番は承認済みの別経路 |
| fb_morpho_hold_arb | 機会 +22、verified 8 のまま | wait | dust_skipped 12670 が主 |
| fb_morpho_hold_eth | 機会 +259、positive 0、runs 381 | wait | 300 runs を超えたが保有型（機会は来ていて売れる額が出ない）。次回も 0 なら demote を検討 |
| fb_liq_moonwell_base | errors +48（rpc_denied）、verified 1 のまま | wait | sim_revert_protocol 1165・dust_skipped 5727 |
| fb_liq_aave2_poly_3f4a | errors 66→132（rpc_denied 107・rpc_range 25） | wait | 中継側の一時エラー。不健全はすべて dust_skipped |
| fb_liq_aave_mantle / mantle_agni / aavefork_mantle_d9a4 | errors +13 / +11 / +11 | wait | Mantle の中継が rpc_denied を返す回が増えた。agni は runs 224、healthFactor<1 は 0 |
| fb_liq_morpho_arb / morpho_hyperevm | 機会 +10 / +10 | wait | hyperevm は price_unreliable 1949・sim_revert_swap 265 が主。価格の読み違いではなく値段の取れない担保を正しく除外している（推定の正 0） |
| ds_*（thin_backrun・bridged_lag・xvenue_split） | positive が増加 | 判定しない | positive_verified の無い推定。DeepSeek を使わない指示で直さない |
| cx_eth_withdraw_forensics・cx_gnosis_predecessor_scout・cx_optimism_liquidation_receipts | errors +6 / +4 / +4 | wait | 300 runs 未満（receipts は errors が runs の半分超、300 runs で demote 判定） |

ほかの単位は差なし。u_*・research: 1 の単位は判定の対象外。

## demote / fix
0 / 0。runs 300 以上・positive 0 の fb_liq_* は 12-19 22:50 のオーナー指示で live/ai_reviewed.json に載った清算の待ち（機会＝不健全な借り手が出ることを待つ）なので、前回と同じく止めない。errors が runs の半分以上で 300 runs 以上の単位は無い。

## promote
新規 0。1A に一番近い（promote 済みを除く）：fb_morpho_hold_base（verified 9、本番は承認済みの別経路）。次点 fb_liq_moonwell_base（verified 1、errors の大半は中継の rpc_denied）。足りないもの：新しい positive_verified。
