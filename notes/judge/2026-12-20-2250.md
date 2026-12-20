# 判定 2026-12-20 22:50 JST（Opus・paper-judge-pc）

前回は 21:50 JST（Opus）。成績表は wiki の status/runner.scoreboard.json と runner_ds.scoreboard.json（22:45 JST 頃の版）。数字はサーバーが中継の RPC で取った値だけ（新しい RPC 依頼なし）。DISABLED・research: 1・cx_* は対象外。

**promote 0・demote 0・fix 0・ほかは wait 継続。**

## 前回（21:45 の数字）との差
| 単位 | 変化（21:45→22:45） | 判定 |
|---|---|---|
| fb_liq_moonwell_op | errors 6→14（全部 rpc_denied：提供元の「API key is not allowed to access blockchain」-32052、P110 の optimism の paper の鍵の非対応と同じ）。no_opportunity 340・dust_skipped 124 に対し約 3%。borrowers 375→376・shortfall 128（全部 dust）、head 161087742 | wait（dust を超える shortfall を待つ。中継の optimism の提供元の振り分けの問題で単位の不具合ではない） |
| fb_liq_euler_base_c64f | errors 1→1、unhealthy 0 | wait |
| fb_morpho_hold_base | 機会 10800→10974、verified 9→9、errors 214→214 | wait（別経路で本番承認済み） |
| fb_morpho_hold_arb | 機会 4520→4523、verified 8、errors 985→986 | wait |
| fb_liq_moonwell_split_base | 機会 90、verified 5、errors 169→170（rpc_range、一時的） | wait（申請済み） |
| fb_liq_moonwell_base | 機会 1187、verified 1、errors 1160→1160 | wait |
| fb_liq_aavefork_bsc_cb06 | 機会 0、errors 1438→1445 | wait（清算待ち） |
| fb_liq_aavefork_arb | 機会 105（全部 sim_revert_protocol、Error:45）、errors 1073（大半 rpc_range） | wait |
| ほかの審査済み fb_liq_*・fb_redeem_base_6b29・fb_liq_sumer_base | 機会 0、errors 少し増えただけ | wait |
| fb_liq_morpho_base_v4 | 動きなし（bots/ に無い） | 対象外 |
| ds_*（11 単位） | positive_verified の値なし（推定のみ） | wait（DeepSeek は使わない指示のため判定のみ） |
| keeper_paper_beefy | positive 5（verified なし）、errors 69 | wait |
| liq_window_gold | プラス 0 | wait |

## demote / fix
なし。新しい失敗は rpc_denied（optimism の提供元・既知 P110）と rpc_range（一時的）だけ。

## 1A に一番近い候補と足りないもの
fb_liq_moonwell_split_base（positive_verified 5、申請済み）。足りないのは利益の大きさ（1 件約 0.003 ドル）。新しい申請なし。
