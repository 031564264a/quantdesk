# 判定 2026-12-18 17:35 JST（paper-judge・Opus、PC の定期実行）

scoreboard は 17:29 JST 版（runner・runner_ds、wiki の updated 1797582599）。比較は前回（16:48 判定）が使った 16:45 版。
**promote 0・demote 1・fix 1・wait 残り全部。** 道具の単位（u_*・*_scout・*_forensics・*_map・liq_window_gold）は対象外。
RPC の新しい依頼はなし（今回は scoreboard の値だけで足りた）。

## 前回との差（16:45 → 17:29）
| 単位 | 前 | 後 |
|---|---|---|
| fb_liq_aavefork_arb | 機会 104・Error:45 81 | 機会 105・Error:45 88・**liq_cum：illiquid 3・capped 0・ok 0**。前回の fix（cap_by_liquidity）が効き始めた。illiquid の口座 0x73a84049（借入 185.7 ドル、担保 USDT の流動性 0.0023 ドル）・0xec0bbf37（256.1 ドル、USDC.e 0.0073 ドル）は担保が抜かれた不良債権で、誰にも清算できない。Error:45 の +7 は fix の反映前の回とみる（次回、増えていなければ確定） |
| fb_liq_moonwell_base | positive_verified 1（0.0468 ドル） | 同じ。race_cum lost 39・unknown 240 |
| fb_morpho_hold_arb / base | verified 8 / 9 | 8 / 9（変化なし） |
| ds_thin_backrun_gnosis | 9,366 機会 | 9,445 機会・プラス 9,375 |
| ds_thin_backrun_bsc_memepools | — | runs 206・errors 85・last_error KeyError 't0' |

## fix（1 単位）
| 単位 | 原因 | 直したこと | 前の値 | 次に見る値 |
|---|---|---|---|---|
| ds_thin_backrun_bsc_memepools | state['pools'] に古い版が残した t0 の無いキャッシュ（r0・r1・ts だけ）があり、pool_info がそれを返して step が KeyError 't0' で落ちる | pool_info でキャッシュに t0・t1・d0・d1 がそろっていなければ捨てて読み直す（自己完結のまま 2 行） | runs 206・errors 85・last_error KeyError 't0' | last_error が消え、errors の伸びが止まるか |
テスト：tests/test_ds_thin_backrun_bsc_memepools_cache.py（古いキャッシュを読み直す）。

## demote（1 単位）
| 単位 | 理由 |
|---|---|
| cx_plasma_thin_reversal | runs 301・機会 0・プラス 0（errors 22）。規定の 300 runs に達して 0 |

## promote
0。1A に一番近い候補：fb_morpho_hold_base（positive_verified 9、本番は承認済みの別経路）。足りないもの：atomic_sell の数え方での新しい verified のプラス。fb_liq_moonwell_base（ai_reviewed）の verified 1 は 0.047 ドルで、race は lost 39・won 0。

## wait（待つ出来事）
| 単位 | 待つ出来事 |
|---|---|
| fb_liq_moonwell_base / fb_morpho_hold_arb / fb_morpho_hold_base | 別の日の追加プラス（verified） |
| fb_liq_aavefork_arb | fix 後の capped・ok（流動性のある unhealthy 口座）。今の 2 口座は不良債権 |
| fb_liq_trove_eth・fb_liq_hyperlend_hyperevm（rpc_denied 504/1374）・fb_liq_aavefork_bsc_cb06・fb_liq_aavefork_avax_b702・fb_liq_aave_mantle・fb_liq_aavefork_mantle_d9a4・fb_liq_euler_arb_0a1e・fb_liq_aave2_avax | 担保価格の急落で unhealthy 口座（機会 0） |
| fb_liq_silo1_base（runs 8）・fb_liq_euler_hyperevm_f9bb（92）・fb_morpho_hold_robinhood（172）・fb_redeem_base_6b29（592、償還の機会 0） | 規定の runs / 償還の出来事 |
| cx_base_weth_self_dust | runs 176・機会 100・プラス 0（dust はガス後マイナス）。300 runs で 0 なら demote |
| cx_scroll/arbitrum_liquidator_mirror | 清算（機会 0）。scroll は中継の読み取り切れ（Read timed out）が続く |
| redeem_paper_liquity2 / auction_paper_comet / keeper_paper_beefy | BOLD のペッグ割れ / Comet の absorb / beefy の追加プラス |
| ds_cross_venue_split_eth_v2_v3・ds_bridged_lag_thin_l2・ds_bridged_usdc_gap | プラスが動かない |
| 300 runs 未満（cx_base_*・cx_morpho_*・cx_mantle_pool_dust・cx_optimism_*・keeper_paper_convex など） | 規定の runs |
