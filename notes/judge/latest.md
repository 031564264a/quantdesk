# 判定 2026-12-20 13:00 JST（Opus・paper-judge-pc）

前回は 11:50 JST。成績表は wiki の 02:45 UTC 版（382fb648e）→ 03:45 UTC 版（ddaf4ed78、12:45 JST）を比べた。数字はサーバーが中継の RPC で取った status/runner*.scoreboard.json だけ（新しい RPC 依頼なし）。DISABLED と research: 1 の単位は対象外。

**promote 0・demote 0・fix 0・ほかは wait 継続。**

## 前回との差
| 単位 | 変化 | 判定 |
|---|---|---|
| fb_morpho_hold_base | 機会 9717→9842、verified 9→9 | wait（別経路で本番承認済み） |
| fb_morpho_hold_arb | 機会 4479→4482、verified 8→8 | wait |
| fb_liq_moonwell_split_base | runs 878→937、機会 87→90、verified 4→5（新しい 1 件は won_examples の our_net_usd 0.001 ドル前後の小口。race_cum won 2・lost 6・unknown 2） | wait（申請済み） |
| fb_liq_moonwell_base | runs 7108→7226、errors 939→948、verified 1 | wait |
| fb_liq_aavefork_arb | runs 4125→4184、機会 105→105、positive 0（errors 1053 で増えず） | wait（ai_reviewed） |
| 審査済みのほかの fb_liq_*・fb_redeem_base_6b29 | runs +59〜118、機会 0 のまま。errors の増えは poly_3f4a 673→688・hyperlend 1128→1149・mantle_d9a4 181→184 で、ほかは横ばい | wait（ai_reviewed の見張りなので止めない） |
| fb_liq_morpho_base_v4 | runs 5→5（動いていない） | wait |
| ds_*（thin_backrun_gnosis 機会 11950→12248、bridged_lag_measure 648→657 ほか） | 推定のプラスのみ、positive_verified 0 | wait。DeepSeek は使わない指示のため直さず判定のみ |
| cx_linea_fork_dust（新規） | runs 2・errors 2、latest.error「'str' object has no attribute 'get'」、rpc_calls 3（chainId・blockNumber の次の discover の eth_getLogs あたりで落ちる） | wait（runs 2 で原因を 1 つに絞れない。次回も同じなら fix。候補は unit.py:71 の j['error'] が文字列のとき） |
| cx_optimism_liquidation_receipts（162/289）・ds_scout_l2_keeper（112/154） | errors 増えず、positive 0 | wait（観測用） |
| keeper_paper_beefy | runs 624→628、positive 5（verified 0） | wait |

## demote / fix
なし。runs≥300 でプラス 0 の該当は ai_reviewed の見張り単位だけ（止めない）。

## 1A に一番近い候補と足りないもの
fb_liq_moonwell_split_base（positive_verified 5、申請済み）。足りないのは利益の大きさ（新しい 1 件は約 0.001 ドル）と送る直前の試算（ai_live.py が毎回行う）。新しい申請なし。
