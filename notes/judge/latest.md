# 判定 2026-12-20 19:46 JST（Opus・paper-judge-pc）

前回は 18:50 JST（Opus）。成績表は wiki の status/runner.scoreboard.json（updated 1797763505 ＝ 19:45 JST）と runner_ds.scoreboard.json（updated 1797763502、251 単位）。数字はサーバーが中継の RPC で取った値だけ（新しい RPC 依頼なし）。DISABLED・research: 1・cx_* は対象外。

**promote 0・demote 0・fix 0・ほかは wait 継続。**

## 前回（18:45 の数字）との差
| 単位 | 変化（18:45→19:45） | 判定 |
|---|---|---|
| fb_liq_euler_base_c64f（新） | runs 40、errors 0、no_opportunity 40。shape_verdict ok（借入 WETH 0x4200…0006）、accounts 21・見張り 8、head 72865337 | wait（不健全な口座を待つ） |
| fb_liq_moonwell_op（新） | runs 16、errors 0、no_opportunity 15・dust_skipped 3。markets 14、borrowers 5・shortfall 3（全部 dust で見送り）、head 161082347 | wait（dust を超える shortfall を待つ） |
| fb_liq_sumer_base | runs 79→139、errors 7→7。借り手 1（0.37114 ETH）は InsufficientShortfall のまま | wait |
| fb_morpho_hold_base | 機会 10506→10583、verified 9→9、errors 214→214 | wait（別経路で本番承認済み） |
| fb_morpho_hold_arb | 機会 4504→4504、verified 8、errors 985→985 | wait |
| fb_liq_moonwell_split_base | 機会 90、verified 5、errors 167→168 | wait（申請済み） |
| fb_liq_moonwell_base | 機会 1187、verified 1、errors 1158→1159（+1/時。前回 +46 から落ち着いた） | wait |
| fb_liq_aavefork_arb | 機会 105、positive 0、errors 1064→1064 | wait（ai_reviewed） |
| ほかの審査済み fb_liq_*・fb_redeem_base_6b29 | 機会 0 のまま（bsc_cb06 errors 1425→1429） | wait（清算待ちの見張り） |
| fb_liq_morpho_base_v4 | 機会 9、errors 2、動きなし | wait |
| ds_*（11 単位） | positive_verified の値なし。est_net_usd は推定のみ（gnosis 17113→17369 など、確かめていないので成績に数えない） | wait（DeepSeek は使わない指示のため判定のみ） |
| keeper_paper_beefy | positive 5（verified なし）、errors 69 | wait |
| liq_window_gold | プラス 0 | wait（前回どおり止めない） |

## demote / fix
なし。errors の急増なし（最大は bsc_cb06 の +4/時）。新しい 2 単位はまだ runs が少なく失敗もない。

## 1A に一番近い候補と足りないもの
fb_liq_moonwell_split_base（positive_verified 5、申請済み）。足りないのは利益の大きさ（1 件約 0.003 ドル）。新しい申請なし。
