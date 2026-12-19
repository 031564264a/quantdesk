# 判定 2026-12-20 05:00 JST（paper-judge・Opus、PC の定期実行）

scoreboard は wiki e50d9933（12-20 04:45 JST 版、runner・runner_ds）。前回（04:10 判定、932048cb＝03:32 版）との差を見た。RPC の新しい依頼はなし（数字はサーバーが中継で取った scoreboard の値）。
**promote 0（新規）・demote 1（fb_morpho_hold_eth）・fix 0・wait 残り全部。** fb_liq_moonwell_split_base は promote 済み（live/requests/fb_liq_moonwell_split_base.md）のまま。

## 前回との差（03:32 → 04:45）
| 単位 | 変化 | 判定 | メモ |
|---|---|---|---|
| fb_liq_moonwell_split_base | runs 398→459、機会 87 のまま、positive_verified 4 のまま | promote のまま | dust_skipped 361→590。新しい verified 無し |
| fb_morpho_hold_eth | runs 381→435、機会 1016→1345、positive 0 | **demote** | 前回「次回も 0 なら demote」。sim_revert_protocol 625→723・not_sellable 206→326・sell_short 166→276。Ethereum 本番は max_gas_gwei 0、本番契約なし。live/ai_reviewed.json に載っていない |
| fb_morpho_hold_base | 機会 8808→8970、verified 9 のまま | wait | not_sellable +44・sell_short +91・price_unreliable 67→175 |
| fb_morpho_hold_arb | 機会 +3、verified 8 のまま | wait | |
| fb_liq_moonwell_base | errors 701→716（rpc_denied +14）、verified 1 のまま | wait | dust_skipped +227 |
| fb_liq_aave2_poly_3f4a | runs 531→639、errors 132→206（rpc_denied 107→181） | wait | errors/runs 32%（半分未満）。中継の rpc_denied。様子見 |
| fb_liq_morpho_arb / morpho_hyperevm | 機会 +5 / +6、すべて sim_revert_swap | wait | hyperevm は price_unreliable +280 |
| fb_liq_surge_arb | 新規 runs 56、機会 3（sim_negative 3） | wait | 300 runs 未満 |
| Mantle 系（aave_mantle・mantle_agni・aavefork_mantle_d9a4） | errors +6 / +9 / +10（rpc_denied） | wait | agni は runs 298、healthFactor<1 は 0。ai_reviewed 外だが清算の待ち。次回 300 runs 超えで再検討 |
| cx_optimism_liquidation_receipts | runs 257、errors 144→156（61%） | wait | 300 runs で demote 判定 |
| keeper_paper_beefy | positive 5・est 175.66 のまま | wait | 変化なし。positive_verified の欄が無い（同じ取引の eth_call で確かめていない）ので promote の根拠にしない |

ほかの単位は差なし（errors +1 程度）。u_*・ds_*・research: 1 の単位は判定の対象外。

## demote / fix
- demote 1：fb_morpho_hold_eth（bots/fb_morpho_hold_eth/DISABLED）。理由は上の表。
- fix 0。runs 300 以上・positive 0 の fb_liq_* は 12-19 22:50 のオーナー指示で live/ai_reviewed.json に載った清算の待ちなので止めない。errors が runs の半分以上で 300 runs 以上の動いている単位は無い。

## promote
新規 0。1A に一番近い（promote 済みを除く）：fb_morpho_hold_base（verified 9、本番は承認済みの別経路）。次点 fb_liq_moonwell_base（verified 1）。足りないもの：新しい positive_verified。
