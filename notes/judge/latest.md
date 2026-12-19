# 判定 2026-12-19 18:50 JST（paper-judge・Opus、PC の定期実行）

scoreboard は 12-19 18:30 JST 版（runner・runner_ds）。前回（17:50 判定、17:29 版）との差を見た。RPC の新しい依頼はなし（数字は wiki の scoreboard＝サーバーが中継で取った値）。
**promote 0・demote 0・fix 1・wait 残り全部。** 有効な単位 57（新しい fb_liq_morpho_base_v4 はまだ scoreboard に無い）。

注意：18:30 版の latest でも中継（127.0.0.1:8545）への ConnectionError が複数の単位に出ている（silo1_arb・morpho_arb・aavefork_arb・hyperlend）。サーバー側の断なので単位の fix にはしない（続くなら live-ops／meta）。

## 前回との差（17:29 → 18:30）
- fb_liq_silo1_arb（17:50 fix：state_window → provider_window）：runs 274→334・errors 301→324（増分 23／60 runs＝0.38、前は 1.1）。provider_window 0→13。残りの rpc_denied +21 は latest では中継への ConnectionError。**一部直った**、次も見る。
- fb_liq_aavefork_bsc_cb06：runs 2750→2810・errors 1295→1296。直ったまま。
- fb_liq_euler_arb_0a1e：runs 1968→2028・rpc_denied 1164→1199。作り手が 18:15 に幅（MIN_CHUNK 500→100・invalid_params で狭める）を直した。効くかは次の版で見る → wait。
- fb_liq_hyperlend_hyperevm：runs 2800→2858・rpc_denied 993→1040（下の fix）。
- fb_liq_morpho_arb：runs 244→302・機会 13→18（sim_revert_swap 18）・errors 27→29。verified 0 → wait。
- fb_liq_morpho_hyperevm：機会 217→243（全部 sim_revert_swap）・errors 0→2。verified 0 → wait。
- fb_liq_moonwell_base：verified 1（0.0468 ドル）のまま。fb_morpho_hold_arb / base：verified 8 / 9 のまま（機会 4406→4409 / 8239→8313）。

## demote
0。300 runs を超えて機会 0 の cx は前回止めた。残りの cx（bsc_thin_pool_map 223・eth_withdraw_forensics 197・gnosis_predecessor_scout 201・optimism_liquidation_receipts 216 runs）はまだ 300 未満。

## fix（1 単位）
| 単位 | 原因（1 つ） | 前の値 | 直したこと | 次に見る値 |
|---|---|---|---|---|
| fb_liq_hyperlend_hyperevm | hyperevm の提供元が重い logs を `-32000 execution aborted (timeout = 5s)` で断り、rpc_kind が最後の既定 rpc_denied に落ちて幅を狭めなかった（古い側が進まない） | runs 2858・errors 1042（rpc_denied 1040）・chunk 250・back 52,799,928（floor 51,529,928） | `execution aborted` を rpc_range に数える（幅を半分にする）。同じチェーンの fb_liq_morpho_hyperevm と同じ扱い | rpc_denied の増え方（+47／58 runs＝0.8）が下がり、back が floor へ進むか |

テスト：tests/test_fb_liq_hyperlend_hyperevm.py に 1 件足した（835 passed）。

## promote
0。1A に一番近い候補：fb_morpho_hold_base（positive_verified 9、本番は承認済みの別経路）。足りないもの：新しい verified のプラス。
ds_*（bridged_lag・thin_backrun など）と keeper_paper_beefy の大きい est_net は positive_verified の無い推定なので根拠にしない（wait）。

## wait
上以外の全単位。fb_liq_* は清算の機会（healthFactor < 1 の借り手）待ち。fb_liq_aavefork_arb は機会 105 がすべて sim_revert_protocol（担保が売れない collateral_illiquid 102）で、プラス 0 のまま。
