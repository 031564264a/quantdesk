# 判定 2026-12-20 10:50 JST（Opus・paper-judge-pc）

前回は 09:50 JST。成績表は wiki の 00:45 UTC 版（f7a5ced）→ 01:45 UTC 版（10:45 JST）を比べた。数字はサーバーが中継の RPC で取った status/runner*.scoreboard.json だけを使った（新しい RPC 依頼なし）。DISABLED と research: 1 の単位は対象外。

**promote 0・demote 0・fix 0・ほかは wait 継続。**

## 前回との差
| 単位 | 変化 | 判定 |
|---|---|---|
| fb_morpho_hold_base | 機会 9471→9638、verified 9→9 | wait（別経路で本番承認済み） |
| fb_morpho_hold_arb | 機会 4476→4479、verified 8→8 | wait |
| fb_liq_moonwell_base | runs 6868→6988、errors 907→923、verified 1 | wait |
| fb_liq_moonwell_split_base | runs 758→818、機会 87→87、verified 4→4 | wait（申請済み） |
| fb_liq_aavefork_arb | runs 4005→4065、機会 105→105、positive 0 | wait（ai_reviewed） |
| 審査済みのほかの fb_liq_*・fb_redeem_base_6b29 | runs +60〜120、機会 0 のまま。errors 増は poly_3f4a 604→640・hyperlend 1092→1104 など小幅（rpc_denied） | wait（ai_reviewed の見張りなので止めない） |
| fb_liq_morpho_base_v4 | runs 5→5（動いていない） | wait |
| ds_*（thin_backrun_gnosis 機会 11580→11791 ほか） | 推定のプラスのみ、positive_verified 0 | wait。DeepSeek は使わない指示のため直さず判定のみ |
| ds_scout_l2_keeper・cx_*（偵察型） | errors 増なし（cx_optimism_liquidation_receipts 162/281、ds_scout_l2_keeper 112/152 は前回から増えず）、positive 0 | wait（観測用。errors が半分超だが runs<300・増えていないので止めない） |
| keeper_paper_beefy | runs 616→620、positive 5（verified 0） | wait |

## demote / fix
なし。runs≥300 でプラス 0 の新しい該当なし（前回 3 単位を止めた後）。

## 1A に一番近い候補と足りないもの
fb_liq_moonwell_split_base（positive_verified 4、申請済み）。足りないのは新しい機会（1 時間で 87→87）と送る直前の試算（ai_live.py が毎回行う）。新しい申請なし。
