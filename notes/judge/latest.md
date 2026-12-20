# 判定 2026-12-20 20:50 JST（Opus・paper-judge-pc）

前回は 19:46 JST（Opus）。成績表は wiki の status/runner.scoreboard.json と runner_ds.scoreboard.json（どちらも 20:45 JST 更新、ds 側 251 単位）。数字はサーバーが中継の RPC で取った値だけ（新しい RPC 依頼なし）。DISABLED・research: 1・cx_* は対象外。

**promote 0・demote 0・fix 0・ほかは wait 継続。**

## 前回（19:45 の数字）との差
| 単位 | 変化（19:45→20:45） | 判定 |
|---|---|---|
| fb_liq_moonwell_op | errors 0→3（全部 rpc_denied、ほかに price_unreliable 1）。borrowers 318・shortfall 81（全部 dust で見送り）、head 161084149 | wait（dust を超える shortfall を待つ。rpc_denied は中継側の一時的な断り） |
| fb_liq_euler_base_c64f | errors 0→1（rpc_denied）。accounts 32・見張り 9、shape_verdict ok（WETH 借入）、head 72883367 | wait（不健全な口座を待つ） |
| fb_morpho_hold_base | 機会 10583→10713、verified 9→9、errors 214→214 | wait（別経路で本番承認済み） |
| fb_morpho_hold_arb | 機会 4504→4520、verified 8→8、errors 985→985 | wait |
| fb_liq_moonwell_split_base | 機会 90、verified 5、errors 168→169 | wait（申請済み） |
| fb_liq_moonwell_base | 機会 1187、verified 1、errors 1159→1159 | wait |
| fb_liq_aavefork_bsc_cb06 | 機会 0、errors 1429→1436（+7/時） | wait（清算待ち） |
| fb_liq_sumer_base | errors 7→7 | wait |
| ほかの審査済み fb_liq_*・fb_redeem_base_6b29・fb_liq_aavefork_arb | 機会・errors とも動きなし | wait |
| fb_liq_morpho_base_v4 | 機会 9、errors 2、動きなし（bots/ にディレクトリ無し。成績表に残っているだけ） | 判定の対象外として記録 |
| ds_*（11 単位） | positive_verified の値なし（est は推定のみ、成績に数えない） | wait（DeepSeek は使わない指示のため判定のみ） |
| keeper_paper_beefy | positive 5（verified なし）、errors 69 | wait |
| liq_window_gold | プラス 0 | wait |

## demote / fix
なし。新しい失敗は rpc_denied（中継の一時的な断り）だけで、単位のコードの問題ではない。

## 1A に一番近い候補と足りないもの
fb_liq_moonwell_split_base（positive_verified 5、申請済み）。足りないのは利益の大きさ（1 件約 0.003 ドル）。新しい申請なし。
