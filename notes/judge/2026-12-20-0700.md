# 判定 2026-12-20 07:00 JST（paper-judge・Opus、PC の定期実行）

scoreboard は wiki origin/wiki（runner_ds updated 1797716706＝12-20 06:45 JST 版）。前回（06:00 判定、100da7a2＝05:46 版）との差を見た。RPC の新しい依頼はなし（数字はサーバーが中継で取った scoreboard・relay_stats の値）。
**promote 0（新規）・demote 0・fix 1（中継：Infura 402 を別の提供元へ回す）・wait 残り全部。** fb_liq_moonwell_split_base は promote 済み（live/requests/fb_liq_moonwell_split_base.md）のまま。

## 前回との差（05:46 → 06:45）
| 単位 | 変化 | 判定 | メモ |
|---|---|---|---|
| fb_liq_moonwell_split_base | runs 519→579、機会 87 のまま、verified 4 のまま、errors 61→131 | promote のまま | rpc_denied 126（latest は positions の Infura 402） |
| fb_liq_aave2_poly_3f4a | runs 757→877、errors 297→444（51%） | wait（原因は中継、下の fix） | rpc_denied 419。latest は logs_back の Infura 402。単位の不具合ではない |
| fb_liq_moonwell_base | errors 740→839、verified 1 のまま | wait | cash_wait の Infura 402 |
| fb_liq_morpho_arb | 機会 48→51、errors 36→61 | wait | logs の Infura 402 |
| fb_liq_surge_arb | runs 116→176、機会 7→13（sim_negative 13）、errors 9→73 | wait | rpc_denied 73。300 runs 未満 |
| fb_morpho_hold_base | 機会 9045→9169、verified 9 のまま、errors 157→199 | wait | |
| fb_morpho_hold_arb | 機会 4456→4460、verified 8 のまま | wait | |
| fb_liq_morpho_hyperevm | 機会 271→277 | wait | |
| fb_redeem_base_6b29 | errors 109→140 | wait | ai_reviewed 済み |
| cx_optimism_liquidation_receipts | runs 261→265、errors 158→162（61%） | wait | 300 runs で demote 判定 |
| keeper_paper_beefy | positive 5 のまま | wait | positive_verified 無し |

ほかの fb_liq_*（ai_reviewed 済みの清算待ち）・auction_paper_comet・liq_window_gold・redeem_paper_liquity2・cx_* は no_opportunity／少しの errors が増えただけ（これまでの判定どおり wait）。u_*・ds_*・research: 1 の単位は対象外。

## fix：中継が Infura の 402 Payment Required を呼び出し元へ返していた（1 件、全単位に効く）
- 仮説：errors の増加（この 1 時間で poly_3f4a +147・moonwell_base +99・split_base +70・surge_arb +64・morpho_arb +25）の latest がどれも `{"code": 402, ... 'Payment Required' ... infura}`。研究役の提案 notes/proposals/2026-12-20-infura-402-and-live-polygon.md のとおり、402 は rate_limited にも `PLAN_CODES` にも `PLAN_ERR` にも当たらず、同じチェーンに動く提供元があっても返っていた。
- 直し：quantdesk/agentdesk/rpc_relay.py の `PLAN_CODES` に 402、`PLAN_ERR` に `payment required` を足した（そのメソッドだけ別の提供元へ回す既存の経路。支払いはしない）。テスト tests/test_relay_old_block.py::test_infura_402_payment_required_is_plan_error。
- 測定（前の値）：fb_liq_aave2_poly_3f4a の rpc_denied 419／runs 877（errors 51%）、split_base rpc_denied 126、moonwell_base 759、surge_arb 73、morpho_arb 35。
- 後の値：中継の再起動の後の回で比べる（未確認。中継が再起動されないと効かない）。次の判定で上の rpc_denied の 1 時間の増え方を比べる。

## promote
新規 0。1A に一番近い（promote 済みを除く）：fb_morpho_hold_base（verified 9、本番は承認済みの別経路）。次点 fb_liq_moonwell_base（verified 1）。足りないもの：新しい positive_verified。
