# 判定 2026-12-20 14:00 JST（Opus・paper-judge-pc）

前回（Opus）は 13:00 JST、間に ChatGPT の 13:05 判定。成績表は wiki の status/runner.scoreboard.json（updated 1797741875）と runner_ds.scoreboard.json（updated 1797741921、稼働 165 単位）。数字はサーバーが中継の RPC で取った値だけ（新しい RPC 依頼なし）。DISABLED と research: 1 の単位は対象外。

**promote 0・demote 0・fix 0・ほかは wait 継続。**

## 前回（13:00）との差
| 単位 | 変化 | 判定 |
|---|---|---|
| fb_morpho_hold_base | 機会 9842→9919、verified 9→9（fail_by_kind は not_sellable 5830・price_unreliable 3185・sell_short 1926 が多い） | wait（別経路で本番承認済み） |
| fb_morpho_hold_arb | runs 4161、機会 4482→4482、verified 8→8 | wait |
| fb_liq_moonwell_split_base | runs 937→998、機会 90→90、verified 5→5、errors 158。latest の error_detail は中継の「log range 500 needs more than 40 chunks」で、unit は log_chunk を半分にする処理を持つ（unit.py:623）ので直さない | wait（申請済み） |
| fb_liq_moonwell_base | runs 7226→7348、errors 948→959、verified 1 | wait |
| fb_liq_aavefork_arb | runs 4184→4245、機会 105→105（全部 sim_revert_protocol）、positive 0 | wait（ai_reviewed） |
| 審査済みのほかの fb_liq_*・fb_redeem_base_6b29 | runs 1707〜7199、機会 0 のまま | wait（ai_reviewed の見張り。清算が起きるのを待つので止めない） |
| fb_liq_morpho_base_v4 | runs 5→5（動いていない） | wait |
| ds_*（thin_backrun_gnosis 機会 12248→12487、bridged_lag_measure 657→660 ほか） | 推定のプラスのみ、positive_verified 無し。gnosis の gas_usd 0.0 は eth_gasPrice 0.0003 gwei の実測値（式の誤りではない）。推定の合計（gnosis 約 1.45 万ドル等）は成績に数えない | wait（DeepSeek は使わない指示のため判定のみ） |
| cx_linea_fork_dust | runs 2→15、errors 2→4。latest は error 無しで reason「await_peer_weth_direct_flash_example」 | wait（前回の落ちは止まった） |
| cx_optimism_liquidation_receipts（162/293）・ds_scout_l2_keeper（112/155） | errors 増えず、positive 0 | wait（観測用） |
| keeper_paper_beefy | runs 628→632、positive 5（verified 無し、est 175.66 ドルは推定） | wait |

## demote / fix
なし。runs≥300 でプラス 0 の該当は ai_reviewed の見張り単位（オーナー 12-19 指示で本番に出ている）と liq_window_gold（清算の窓待ち）だけで、止めない。

## 1A に一番近い候補と足りないもの
fb_liq_moonwell_split_base（positive_verified 5、申請済み live/requests/fb_liq_moonwell_split_base.md）。足りないのは利益の大きさ（1 件約 0.001 ドル）だけ。新しい申請なし。
