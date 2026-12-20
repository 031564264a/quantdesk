# 判定 2026-12-20 11:50 JST（Opus・paper-judge-pc）

前回は 10:50 JST。成績表は wiki の 01:45 UTC 版 → 02:45 UTC 版（382fb648e、11:45 JST）を比べた。数字はサーバーが中継の RPC で取った status/runner*.scoreboard.json だけ（新しい RPC 依頼なし）。DISABLED と research: 1 の単位は対象外。

**promote 0・demote 0・fix 0・ほかは wait 継続。**

## 前回との差
| 単位 | 変化 | 判定 |
|---|---|---|
| fb_morpho_hold_base | 機会 9638→9717、verified 9→9 | wait（別経路で本番承認済み） |
| fb_morpho_hold_arb | 機会 4479→4479、verified 8→8（not_sellable 2779・sell_short 283） | wait |
| fb_liq_moonwell_base | runs 6988→7108、errors 923→939（rpc_denied 856）、verified 1 | wait |
| fb_liq_moonwell_split_base | runs 818→878、機会 87→87、verified 4→4 | wait（申請済み） |
| fb_liq_aavefork_arb | runs 4065→4125、機会 105→105、positive 0（rpc_range 1002） | wait（ai_reviewed） |
| 審査済みのほかの fb_liq_*・fb_redeem_base_6b29 | runs +60 前後、機会 0 のまま。errors は poly_3f4a 640→673・hyperlend 1104→1128・bsc_cb06 1421・euler_arb 1210 で、ほぼ rpc_denied | wait（ai_reviewed の見張りなので止めない） |
| fb_liq_morpho_base_v4 | runs 5→5（動いていない） | wait |
| ds_*（thin_backrun_gnosis 機会 11791→11950 ほか） | 推定のプラスのみ、positive_verified 0 | wait。DeepSeek は使わない指示のため直さず判定のみ |
| ds_scout_l2_keeper（112/153）・cx_optimism_liquidation_receipts（162/285） | errors 増えず、positive 0 | wait（観測用。runs<300） |
| keeper_paper_beefy | runs 620→624、positive 5（verified 0） | wait |

## demote / fix
なし。runs≥300 でプラス 0 の新しい該当は ai_reviewed の見張り単位だけ（止めない）。rpc_denied が多い単位（bsc_cb06 1387・euler_arb 1208・hyperlend 1069）は中継の毎秒上限の取り合いが原因で、研究役の 12-20 11:45 の提案（rps 15→22・live の取り分）と同じ根。単位の側では直さない。

## 1A に一番近い候補と足りないもの
fb_liq_moonwell_split_base（positive_verified 4、申請済み）。足りないのは新しい機会（1 時間で 87→87）と送る直前の試算（ai_live.py が毎回行う）。新しい申請なし。
