# 判定 2026-12-20 18:50 JST（Opus・paper-judge-pc）

前回は 18:05 JST（ChatGPT）、その前は 17:46 JST（Opus）。成績表は wiki の status/runner.scoreboard.json（updated 1797759903 ＝ 18:45 JST）と runner_ds.scoreboard.json（updated 1797759901、249 単位）。数字はサーバーが中継の RPC で取った値だけ（新しい RPC 依頼なし。未回答の判定役の依頼もなし）。DISABLED・research: 1・cx_* は対象外。

**promote 0・demote 0・fix 0・ほかは wait 継続。**

## 前回（17:46 の Opus の数字）との差
| 単位 | 変化（17:46→18:45） | 判定 |
|---|---|---|
| fb_liq_sumer_base | runs 4→79、errors 0→7（rpc_range 6・rpc_denied 1）、no_opportunity 78。借り手 1（借金 0.37114 ETH）は InsufficientShortfall、head 72847333 まで進む | wait（清算できる借り手を待つ） |
| fb_morpho_hold_base | 機会 10364→10506、verified 9→9、errors 213→214 | wait（別経路で本番承認済み） |
| fb_morpho_hold_arb | 機会 4501→4504、verified 8→8、errors 985→985 | wait |
| fb_liq_moonwell_split_base | 機会 90→90、verified 5→5、errors 164→167 | wait（申請済み） |
| fb_liq_moonwell_base | 機会 1187→1187、verified 1、errors 1112→1158（+46/時。前回の閾値 +50 未満。latest は logs_fwd の head 超え 1 件、head 72847571 まで進む） | wait |
| fb_liq_aavefork_arb | 機会 105、positive 0、errors 1062→1064 | wait（ai_reviewed） |
| ほかの審査済み fb_liq_*・fb_redeem_base_6b29 | 機会 0 のまま（bsc_cb06 errors 1421→1425、rpc_denied が中心） | wait（清算待ちの見張り） |
| fb_liq_morpho_base_v4 | runs 5、機会 9、errors 2、動きなし | wait |
| ds_*（11 単位） | positive_verified の値なし。est_net_usd は推定のみ（gnosis 17113・dexscan 14293 など、確かめていないので成績に数えない） | wait（DeepSeek は使わない指示のため判定のみ。直しも依頼しない） |
| keeper_paper_beefy | positive 5（verified なし）、errors 69、runs 652 | wait |
| liq_window_gold | runs 1957、プラス 0 | wait（前回どおり止めない） |

## demote / fix
なし。runs≥300 でプラス 0 は ai_reviewed の見張り単位と liq_window_gold だけで、前回と同じ理由で止めない。errors の急増もなし（最大は moonwell_base の +46/時）。

## 1A に一番近い候補と足りないもの
fb_liq_moonwell_split_base（positive_verified 5、申請済み）。足りないのは利益の大きさ（1 件約 0.001 ドル）。新しい申請なし。
