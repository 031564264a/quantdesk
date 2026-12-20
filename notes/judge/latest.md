# 判定 2026-12-20 21:50 JST（Opus・paper-judge-pc）

前回は 20:50 JST（Opus）。成績表は wiki の status/runner.scoreboard.json と runner_ds.scoreboard.json（どちらも 21:45 JST 更新）。数字はサーバーが中継の RPC で取った値だけ（新しい RPC 依頼なし）。DISABLED・research: 1・cx_* は対象外。

**promote 0・demote 0・fix 0・ほかは wait 継続。**

## 前回（20:45 の数字）との差
| 単位 | 変化（20:45→21:45） | 判定 |
|---|---|---|
| fb_liq_moonwell_op | errors 3→6（全部 rpc_denied）、price_unreliable 1→5。borrowers 318→375・shortfall 81→128（全部 dust で見送り）、head 161085951 | wait（dust を超える shortfall を待つ。price_unreliable が続けば次回原因を調べる） |
| fb_liq_euler_base_c64f | errors 1→1。accounts 32→41・見張り 9→10、unhealthy 0、shape_verdict ok（WETH 借入） | wait（不健全な口座を待つ） |
| fb_morpho_hold_base | 機会 10713→10800、verified 9→9、errors 214→214 | wait（別経路で本番承認済み） |
| fb_morpho_hold_arb | 機会 4520→4520、verified 8、errors 985 | wait |
| fb_liq_moonwell_split_base | 機会 90、verified 5、errors 169→169 | wait（申請済み） |
| fb_liq_moonwell_base | 機会 1187、verified 1、errors 1159→1160（rpc_range：head を 1 ブロック超えた要求、一時的） | wait |
| fb_liq_aavefork_bsc_cb06 | 機会 0、errors 1436→1438 | wait（清算待ち） |
| ほかの審査済み fb_liq_*・fb_redeem_base_6b29・fb_liq_aavefork_arb・fb_liq_sumer_base | 機会・errors とも動きなし | wait |
| fb_liq_morpho_base_v4 | 動きなし（bots/ に無い。成績表に残っているだけ） | 対象外 |
| ds_*（11 単位） | positive_verified の値なし（推定のみ） | wait（DeepSeek は使わない指示のため判定のみ） |
| keeper_paper_beefy | positive 5（verified なし）、errors 69 | wait |
| liq_window_gold | プラス 0 | wait |

## demote / fix
なし。新しい失敗は rpc_denied・rpc_range（中継側・一時的）だけ。

## 1A に一番近い候補と足りないもの
fb_liq_moonwell_split_base（positive_verified 5、申請済み）。足りないのは利益の大きさ（1 件約 0.003 ドル）。新しい申請なし。
