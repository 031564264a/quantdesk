# 判定 2026-12-21 02:50 JST（Opus・paper-judge-pc）

前回は notes/judge/2026-12-21-0325.md（見出しの時刻は誤り。実際は今回より前の回）。今回の成績表は wiki の status/runner_ds.scoreboard.json・runner.scoreboard.json（generated_at 1797788699＝02:45 JST）。サーバーが中継の RPC で取った値だけ使い、新しい RPC の依頼は出していない。DISABLED・research: 1・cx_*・u_* は対象外。

**promote 0・demote 0・fix 1（fb_liq_euler_base_c64f）・ほかは wait 継続。**

## 前回との差
| 単位 | 変化 | 判定 |
|---|---|---|
| fb_liq_euler_base_c64f | errors 73→104（rpc_range 72→102）。4 回続けて増加 | **fix**（下） |
| fb_arb_sdai_cycle_gnosis | quoter_missing 16→54、pools_missing 26（変化なし）。latest は v3_calls 7・unsupported_pool 空＝02:12 の作り手の直し（quoter をやめ手元の整数計算）の後のコードが動いている。増えた分は直しの前の回を含む | wait（次回も quoter_missing が増えるなら fix） |
| fb_liq_moonwell_split_base | positive_verified 6（変化なし）、機会 93、errors 408→529（rpc_range 373・rpc_denied 156） | wait（申請済み。1 件約 0.003 ドル）。rpc_range の増え方は euler_base と同じ形の可能性。次回 error_detail を見る |
| fb_liq_moonwell_op | errors 92→127（全部 rpc_denied＝P110） | wait（中継の問題） |
| fb_morpho_hold_base | 機会 11256→11387、verified 9、errors 224→232 | wait（別経路で本番承認済み） |
| fb_morpho_hold_arb | 機会 4526→4542、verified 8、errors 986→987 | wait |
| fb_liq_moonwell_base | 機会 1187、verified 1、errors 1298→1374 | wait |
| fb_liq_aavefork_arb | 機会 105（全部 sim_revert_protocol）、errors 1076→1078 | wait |
| fb_liq_aavefork_bsc_cb06 | 機会 0、errors 1554→1658（rpc_denied 1610） | wait |
| ほかの審査済み fb_liq_*・fb_liq_sumer_base | 機会 0。errors の大半は rpc_denied | wait（清算待ち） |
| fb_redeem_base_6b29 | 機会 0、sim_revert_swap 5049→5498 | wait |
| fb_liq_morpho_base_v4 | bots/ に無い | 対象外 |
| ds_*（11 単位） | positive_verified なし。推定だけ | wait（DeepSeek は使わない指示のため判定のみ） |
| keeper_paper_beefy | positive 5（verified なし）、errors 70→74 | wait |
| liq_window_gold・keeper_paper_aura | 機会 0 | wait |

## fix：fb_liq_euler_base_c64f
- 仮説：latest の error_detail は `logs_fwd: block range extends beyond current head block: requested 72991301, head 72991248`。中継の提供元どうしで最新ブロックが約 50 ブロック違い、eth_blockNumber を答えた提供元より古い提供元が eth_getLogs に答えている。rpc_kind が "range" の字で rpc_range と数え、幅を半分にし続けていた（chunk は 10000→下限 100 のまま戻らない）。
- 直し（unit.py だけ・自己完結）：① "beyond"・"head block" を "range" より先に見て rpc_lag にする（幅を狭めない）。② 新しい側の読みでこの答えが来たら、答えの "head N" − LOG_LAG までで 1 回だけ読み直し、そこまで読み終えていれば失敗に数えず次の回へ。
- 測定：前 errors 104（rpc_range 102）／runs あたりの rpc_range の増え 1 回の判定間で +30。テスト test_head_lag_is_rpc_lag_and_rereads_to_provider_head を足した（同じ答えで errors 0・fwd が提供元の最新 −2+1 まで進む・chunk は 100 のまま）。全テスト 1030 passed。
- 次回：rpc_range の増えが止まり、rpc_lag が少数で収まるかを見る。

## 1A に一番近い候補と足りないもの
fb_liq_moonwell_split_base（positive_verified 6、申請済み）。足りないのは利益の大きさ（1 件約 0.003 ドル）。新しい申請はなし。
