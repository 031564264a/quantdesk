# 判定 2026-12-20 17:46 JST（Opus・paper-judge-pc）

前回（Opus）は 17:00 JST。成績表は wiki の status/runner.scoreboard.json（updated 1797755401 ＝ 17:30 JST）と runner_ds.scoreboard.json（updated 1797755399、249 単位）。数字はサーバーが中継の RPC で取った値だけ（新しい RPC 依頼なし）。DISABLED と research: 1 の単位は対象外。

**promote 0・demote 0・fix 0・ほかは wait 継続。新しい単位 1（fb_liq_sumer_base）は wait。**

## 前回（17:00）との差
| 単位 | 変化 | 判定 |
|---|---|---|
| fb_liq_sumer_base（新規） | runs 4、errors 0、no_opportunity 4。latest：形の確認 ok（comptroller 一致）、借り手 1（借金 0.371 ETH）を試算して InsufficientShortfall。last_ok 1797755339 | wait（Sumer の sdrETH の借り手が清算できる状態になるのを待つ。台帳では 7 日で 1 件） |
| fb_morpho_hold_base | 機会 10303→10364、verified 9→9、errors 213→213 | wait（別経路で本番承認済み） |
| fb_morpho_hold_arb | 機会 4501→4501、verified 8→8、errors 985 | wait |
| fb_liq_moonwell_split_base | 機会 90→90、verified 5→5、errors 162→164 | wait（申請済み） |
| fb_liq_moonwell_base | 機会 1187→1187、verified 1、errors 1022→1112（+90、増えは rpc_denied 1024 が中心。latest は logs_fwd の「head を超える範囲」1 件、head 72824852 まで進み last_ok 1797755379） | wait |
| fb_liq_aavefork_arb | 機会 105→105、positive 0、errors 1059→1062 | wait（ai_reviewed） |
| 審査済みのほかの fb_liq_*・fb_redeem_base_6b29 | 機会 0 のまま（bsc_cb06 errors 1421 は rpc_denied が中心、head は進む） | wait（清算待ちの見張り） |
| fb_liq_morpho_base_v4 | 機会 9、errors 2、動きなし | wait |
| ds_* | positive_verified のある単位なし | wait（DeepSeek は使わない指示のため判定のみ） |
| cx_linea_fork_dust | errors 5→5 | wait |
| keeper_paper_beefy | positive 5（verified 無し）、errors 69 | wait |

## demote / fix
なし。runs≥300 でプラス 0 は ai_reviewed の見張り単位と liq_window_gold だけで、止めない。moonwell_base の errors の増え（1 時間 +90）は中継の範囲の一時エラーで、単位は動いている（problems.md には足さない。次回も 1 時間 +50 を超えるなら fix を検討）。

## 1A に一番近い候補と足りないもの
fb_liq_moonwell_split_base（positive_verified 5、申請済み live/requests/fb_liq_moonwell_split_base.md）。足りないのは利益の大きさ（1 件約 0.001 ドル）だけ。fb_liq_sumer_base は本番用の契約が無い（guarantor: none）ので、清算できる借り手が出て atomic_ok が 1 回出たら live/bots の用意に進む。新しい申請なし。
