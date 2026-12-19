# 判定 2026-12-20 07:50 JST（paper-judge・Opus、PC の定期実行）

scoreboard は wiki origin/wiki（runner・runner_ds とも updated 1797720261 前後＝12-20 07:45 JST 版）。前回の Opus 判定（07:00、06:45 版）との差。RPC の新しい依頼はなし（数字はサーバーが中継で取った scoreboard・relay_stats の値）。
**promote 0（新規）・demote 6・fix 1（中継：blockvectra の state_window を別の提供元へ回す）・wait 残り。** fb_liq_moonwell_split_base は promote 済み（live/requests/fb_liq_moonwell_split_base.md）のまま。

## 前回との差（06:45 → 07:45）
| 単位 | 変化 | 判定 | メモ |
|---|---|---|---|
| fb_liq_moonwell_split_base | runs 579→638、機会 87 のまま、verified 4 のまま、errors 131→152 | promote のまま | rpc_denied 147 |
| fb_liq_aave2_poly_3f4a | runs 877→995、errors 444→547、rpc_denied 419→522 | wait | 402 の直しの前の分を含む（下） |
| fb_liq_moonwell_base | runs →6629、verified 1 のまま、errors 839→875 | wait | latest は out of gas（10M）の eth_call |
| fb_liq_surge_arb | runs 176→235、機会 13→19（sim_negative 19）、rpc_denied 73→92 | wait | 300 runs 未満 |
| fb_liq_morpho_arb | 機会 51→53、errors 61→70 | wait | sim_revert_swap 50・no_route 53 |
| fb_liq_morpho_hyperevm | 機会 277 のまま、errors 8 | wait | |
| fb_morpho_hold_base | 機会 9169→9254、verified 9 のまま | wait | 本番は承認済みの別経路 |
| fb_morpho_hold_arb | 機会 4460 のまま、verified 8 のまま | wait | |
| ai_reviewed 済みの fb_liq_*（aave2_avax・aave_mantle・aavefork_*・euler_*・hyperlend）・fb_redeem_base_6b29 | 機会 0 のまま、errors 少し増 | wait（清算・償還の出来事待ち） | 本番デプロイ済み・審査済みなので demote しない（これまでどおり） |
| keeper_paper_beefy | positive 5 のまま | wait | positive_verified 無し |
| liq_window_gold | 機会 0 | wait | 待つ出来事：金の現物の再開（日曜 22 時 UTC＝12-21 07:00 JST）の窓 |
| cx_* 4 単位 | 機会 0 | wait | cx_optimism_liquidation_receipts は runs 269（300 で demote 判定） |
u_*・ds_*・research: 1 の単位は対象外。

## demote（6）：runs 300 以上で試算プラス 0（機会 0）
| 単位 | runs | 機会 | errors |
|---|---|---|---|
| auction_paper_comet | 1819 | 0 | 311 |
| redeem_paper_liquity2 | 917 | 0 | 65 |
| fb_liq_trove_eth | 3693 | 0 | 87 |
| fb_morpho_hold_robinhood | 2436 | 0 | 14 |
| fb_liq_silo1_base | 2280 | 0 | 498 |
| fb_liq_silo1_arb | 1068 | 0 | 423 |
どれも live/ の本番・申請・ai_reviewed に名前が無いことを確かめた（grep）。bots/<単位>/DISABLED に理由 1 行。

## 402 の直し（07:00）の確かめ
- relay_stats：infura_* 13 本すべて calls 1・plan_limited 1 → 中継は再起動済みで、402 を受けた Infura を 1 時間外している（直しは効いている）。
- scoreboard の latest の 402 は再起動の前の回の値を含む。後の値（1 時間の rpc_denied の増え方：poly_3f4a は前 +103／h）は次の判定で比べる。

## fix：中継が blockvectra の「-32011 state_window」を呼び出し元へ返していた
- 仮説（研究の提案 notes/proposals/2026-12-20-relay-state-window.md）：少し前のブロックの eth_getLogs を `-32011 state_window` で断る提供元があり、-32011 も文面も中継のどの分類にも当たらず、そのまま返っていた。
- 測定（前の値、研究役の 07:30 版）：scout_tx_hits の state_window 338／9,420 行（linea 62%・avalanche 55%・polygon 44%・scroll 29%）、tx_skim の scroll coverage 0.207。
- 直し：quantdesk/agentdesk/rpc_relay.py の `REQUEST_SHAPE_ERR` に `state_window` を足した（その要求だけ別の提供元へ回し、提供元は止めない）。テスト tests/test_relay_old_block.py::test_blockvectra_state_window_goes_to_other_provider（直しを外すと失敗することを確かめた）。全テスト 896 passed。
- 後の値：中継の再起動の後、上の 2 つの数と poly_3f4a の rpc_denied を比べる（未確認）。

## promote
新規 0。1A に一番近い（promote 済みを除く）：fb_morpho_hold_base（verified 9、本番は承認済みの別経路）。次点 fb_liq_moonwell_base（verified 1）。足りないもの：新しい positive_verified。
