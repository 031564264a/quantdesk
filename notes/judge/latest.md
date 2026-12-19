# 判定 2026-12-20 06:00 JST（paper-judge・Opus、PC の定期実行）

scoreboard は wiki 100da7a2（12-20 05:46 JST 版、runner・runner_ds）。前回（05:00 判定、e50d9933＝04:45 版）との差を見た。RPC の新しい依頼はなし（数字はサーバーが中継で取った scoreboard の値）。
**promote 0（新規）・demote 2（keeper_paper_convex・fb_liq_aave_mantle_agni）・fix 0・wait 残り全部。** fb_liq_moonwell_split_base は promote 済み（live/requests/fb_liq_moonwell_split_base.md）のまま。

## 前回との差（04:45 → 05:46）
| 単位 | 変化 | 判定 | メモ |
|---|---|---|---|
| fb_liq_moonwell_split_base | runs 459→519、機会 87 のまま、verified 4 のまま | promote のまま | dust_skipped +172、rpc_denied +13（latest に Infura の 402 Payment Required） |
| keeper_paper_convex | runs 298→300、機会 0、positive 0 | **demote** | 規定の 300 runs で 0。still_open 0（earmark は他者が先）。best_net_usd 110 は試算だけ |
| fb_liq_aave_mantle_agni | runs 298→358、機会 0 | **demote** | 借り手 66・healthFactor<1 0・第三者の清算 0。ai_reviewed 外。前回「300 runs 超えで再検討」 |
| fb_morpho_hold_base | 機会 8970→9045、verified 9 のまま | wait | price_unreliable +365・sim_revert_protocol +40・sell_short +30 |
| fb_morpho_hold_arb | 差なし（verified 8） | wait | |
| fb_liq_moonwell_base | errors 716→740（rpc_denied +23）、verified 1 | wait | |
| fb_liq_aave2_poly_3f4a | runs 639→757、errors 206→297（rpc_denied +91） | wait | errors/runs 39%（半分未満）。中継の rpc_denied が増え続けている。半分を超えたら fix（中継側） |
| fb_liq_morpho_arb | 機会 43→48（sim_revert_swap +3） | wait | |
| fb_liq_morpho_hyperevm | price_unreliable +240 | wait | |
| fb_liq_surge_arb | runs 56→116、機会 3→7（sim_negative 4） | wait | 300 runs 未満 |
| fb_redeem_base_6b29 | sim_revert_swap +53 | wait | ai_reviewed 済み。換金の経路の revert が続く |
| cx_optimism_liquidation_receipts | runs 261、errors 158（61%） | wait | 300 runs で demote 判定 |
| keeper_paper_beefy | positive 5・est 175.66 のまま | wait | positive_verified 無しなので promote の根拠にしない |

ほかの fb_liq_*（ai_reviewed 済みの清算待ち）は no_opportunity が増えただけ。u_*・ds_*・research: 1 の単位は判定の対象外。

## demote / fix
- demote 2：bots/keeper_paper_convex/DISABLED、bots/fb_liq_aave_mantle_agni/DISABLED（理由は上の表）。
- fix 0。runs 300 以上・errors が半分以上の動いている単位は無い。

## promote
新規 0。1A に一番近い（promote 済みを除く）：fb_morpho_hold_base（verified 9、本番は承認済みの別経路）。次点 fb_liq_moonwell_base（verified 1）。足りないもの：新しい positive_verified。
