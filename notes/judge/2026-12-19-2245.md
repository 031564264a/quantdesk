# 判定 2026-12-19 22:45 JST（paper-judge・Opus、PC の定期実行）

scoreboard は wiki a60414bb（12-19 22:31 JST 版、runner・runner_ds）。前回（19:46 判定、585fedb1＝19:32 版）との差を見た。RPC の新しい依頼はなし（数字はサーバーが中継で取った scoreboard の値）。
**promote 0・demote 0・fix 0・wait 残り全部。** 新しい positive_verified が出たのは fb_liq_moonwell_split_base（0→3）だけ。

## 前回との差（19:32 → 22:31）
| 単位 | runs | errors | 判定 | メモ |
|---|---|---|---|---|
| fb_liq_moonwell_split_base | 93→213 | 44→44 | wait（1A に一番近い） | positive_verified 0→3、est_net 合計 0.0096 ドル。latest の候補 2 件は mUSDC の借入・mcbBTC の担保、返済 0.59 ドル、利益 0.039 ドル − ガス 0.032 ドル＝純益 0.006〜0.007 ドル（eth_estimateGas、ブロック 72,482,189）。受け取りは借入の資産 USDC（CASH）で閉じ込めは無い。revert_totals は 0xf877acaf:SwapShort 128（cbBTC の換金が足りない回）。本番の契約（split と清算を 1 取引で行う入口）が未作成で、1 回の純益が数セント未満なのでデプロイ費用を回収できない。**累計の verified 純益がデプロイ費用の見積もりを超えるまで申請は用意しない**（この回の判断） |
| fb_liq_hyperlend_hyperevm | 2916→3090 | 1047→1048 | wait | rpc_denied +1／174 runs。直ったまま |
| fb_liq_silo1_arb | 393→570 | 325→327 | wait | 直ったまま。no_opportunity のみ |
| fb_liq_euler_arb_0a1e | 2088→2267 | 1200→1200 | wait | 直ったまま |
| fb_morpho_hold_base | 2986→3100 | 135→141 | wait | sell_short +120・sim_revert_protocol +24。verified 9 のまま |
| fb_morpho_hold_eth | 186→270 | 25→31 | wait | 機会 460→680、sim_revert_protocol +122・not_sellable +66。verified 0 |
| fb_morpho_hold_arb | 3124 | 941 | wait | verified 8 のまま |
| fb_liq_moonwell_base | — | 596→638 | wait | verified 1（0.0468 ドル）のまま |
| fb_liq_morpho_base_v4 | 5 | 2 | （消えた） | 作り手が ecbc2cd2 で削除（相手 0x0b1fa504 は受領書で純益 約 −0.02 ドル）。前回の「値段か市場の読み違い」の疑いは単位ごと無くなった |
| auction_paper_comet | — | 280→285 | wait | errors +5 のみ |

errors が runs の 3 割を超えて増えたのは cx_eth_withdraw_forensics（+4／6）・cx_gnosis_predecessor_scout（+3／6）・cx_optimism_liquidation_receipts（+8／12）・ds_scout_l2_keeper（+1／3）・ds_thin_backrun_avalanche（+16／36）と u_*（サーバーの道具、判定の対象外）。cx はどれも 300 runs 未満、ds_* は DeepSeek を使わない指示のため直さない。

ds_*（bridged_lag・thin_backrun・xvenue_split）の est_net の伸びは positive_verified の無い推定なので根拠にしない。

## demote
0。300 runs 以上で errors が半分以上・直す見込みの無い fb_* は無い（fb_liq_* は清算の機会待ち）。

## fix
0。

## promote
0。1A に一番近い候補：fb_liq_moonwell_split_base（positive_verified 3、純益 1 回 0.006 ドル前後）。足りないもの：本番の契約（liquidateAfterSplit 型、owner だけ・利益不足はリバート）と、デプロイ費用を超える累計純益。次点 fb_morpho_hold_base（verified 9、本番は承認済みの別経路）。
