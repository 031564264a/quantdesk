# 判定 2026-12-19 19:46 JST（paper-judge・Opus、PC の定期実行）

scoreboard は 12-19 19:32 JST 版（runner・runner_ds、wiki 585fedb1）。前回（18:50 判定、18:31 版 2839e9d2）との差を見た。RPC の新しい依頼はなし（数字は wiki の scoreboard＝サーバーが中継で取った値）。
**promote 0・demote 0・fix 0・wait 残り全部。** 前回までの fix 3 件がすべて効いたことを確かめた。新しい単位 fb_liq_morpho_base_v4 が scoreboard に載った（5 runs）。

## 前回との差（18:31 → 19:32）
| 単位 | runs | errors | 判定 | メモ |
|---|---|---|---|---|
| fb_liq_hyperlend_hyperevm（18:50 fix：execution aborted を rpc_range に） | 2858→2916 | 1042→1047 | wait | rpc_denied の増え方 +47／58 runs → +4／58 runs。**直った** |
| fb_liq_silo1_arb（17:50 fix：provider_window） | 334→393 | 324→325 | wait | +23／60 → +1／59。**直った**（中継の ConnectionError も止んだ） |
| fb_liq_euler_arb_0a1e（作り手 18:15 の幅の修正） | 2028→2088 | 1199→1200 | wait | rpc_denied +35／60 → +0／60。**直った** |
| fb_liq_aavefork_bsc_cb06 | 2810→2870 | 1296→1298 | wait | 直ったまま |
| fb_morpho_hold_base | 2944→2986 | 134→135 | wait | 機会 8313→8389（sell_short +54・sim_revert_protocol +21・price_unreliable +35）。verified 9 のまま |
| fb_morpho_hold_eth | 155→186 | 16→25 | wait | 機会 351→460、すべて sim_revert_protocol / not_sellable / sell_short。rpc_denied +9／31 は様子見 |
| fb_morpho_hold_arb | 3124 | 941 | wait | verified 8 のまま |
| fb_liq_moonwell_base | 5743 | 596 | wait | verified 1（0.0468 ドル）のまま |
| fb_liq_morpho_arb / hyperevm | 362 / 242 | 30 / 3 | wait | 機会 18 / 243 は全部 sim_revert_swap。verified 0 |
| fb_liq_morpho_base_v4（新） | 5 | 2 | wait | 機会 9（not_sellable 4・sell_short 4）。errors は simulate の RemoteDisconnected（中継側）。latest の候補に debt_usd 9.46M・potential 96,600 ドル・repay 20,000 に対し hold 1,482 ドルの行があり、値段か市場の読み違いの疑い（not_sellable なのでプラスには数えていない）。次の版でも続けば fix |
| auction_paper_comet | 1661→1673 | 272→280 | wait | errors +8／12 runs。latest にはエラーが無く still_open 0。続けば次回見る |

ds_*（bridged_lag・thin_backrun・xvenue_split）の est_net の伸びは positive_verified の無い推定なので根拠にしない。

## demote
0。300 runs 未満の cx（bsc_thin_pool_map 225・eth_withdraw_forensics 199・gnosis_predecessor_scout 203・optimism_liquidation_receipts 220）はまだ対象外。fb_liq_* は清算の機会待ちとして前回までと同じく wait。

## fix
0（今回の 1 時間で errors が runs の 3 割を超えて増えた fb_* は無い）。

## promote
0。1A に一番近い候補：fb_morpho_hold_base（positive_verified 9、本番は承認済みの別経路）。足りないもの：新しい verified のプラス。
