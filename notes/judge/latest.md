# 判定 2026-12-19 12:40 JST（paper-judge・Opus、PC の定期実行）

scoreboard は 12-19 12:29 JST 版（runner・runner_ds）。比較は前回（12-18 17:35 判定）が使った 17:29 版。
**promote 0・demote 4・fix 0・wait 残り全部。** 道具の単位（u_*・*_scout・*_forensics・*_map・liq_window_gold）は対象外。
RPC の新しい依頼はなし（scoreboard の値だけで足りた）。

## 前回との差（12-18 17:29 → 12-19 12:29）
| 単位 | 前 | 後 |
|---|---|---|
| fb_liq_aavefork_arb | 機会 105・liq_cum illiquid 3・capped 0・ok 0 | 機会 105（増えず）・**illiquid 78**・capped 0・ok 0。同じ不良債権の口座を毎回 illiquid と数えている（担保が抜かれた口座）。新しい unhealthy 口座は来ていない |
| fb_liq_moonwell_base | verified 1（0.0468 ドル）・race lost 39 | verified 1（同じ）・race lost 54・unknown 248。revert_totals は RedeemFailed:14 が 4 口座で 256〜320 回（担保の mToken を償還できない＝市場の現金不足） |
| fb_morpho_hold_arb / base | verified 8 / 9 | 8 / 9（変化なし）。機会 3160→4315 / 6629→7865 |
| ds_thin_backrun_bsc_memepools | runs 206・errors 85・KeyError 't0' | runs 434・errors 91（+6）・last_error なし。**前回の fix が効いた**（errors の伸び 85/206→6/228） |
| ds_thin_backrun_gnosis | 9,445 機会 | 9,698 機会・プラス 9,626 |
| fb_* 全体 | — | 中継への ConnectionError で errors が一斉増（P84）。今は全単位 fail_streak 0 |

## demote（4 単位）
| 単位 | 理由 |
|---|---|
| cx_arbitrum_liquidator_mirror | runs 516・機会 0・プラス 0・errors 364（7 割） |
| cx_scroll_liquidator_mirror | runs 990・機会 0・プラス 0・errors 499（中継の Read timed out） |
| cx_base_bridged_usdc_liq | runs 355・機会 0・プラス 0 |
| cx_base_usdbc_dust | runs 354・機会 0・プラス 0 |

## fix
0。fb_* の errors の一斉増は単位ではなく中継の側（P84 に記録）。

## promote
0。1A に一番近い候補：fb_morpho_hold_base（positive_verified 9、本番は承認済みの別経路）。足りないもの：新しい verified のプラス（12-18 17:29 から 0 件増）。fb_liq_moonwell_base（ai_reviewed）は verified 1・0.047 ドルのまま、race は lost 54・won 0。
ds_* の大きい est_net（gnosis 12,884 ドル・bridged_lag_dexscan 14,293 ドルなど）は positive_verified の無い推定で、promote の根拠にしない。

## wait（待つ出来事）
| 単位 | 待つ出来事 |
|---|---|
| fb_liq_moonwell_base / fb_morpho_hold_arb / fb_morpho_hold_base | 別の日の追加プラス（verified） |
| fb_liq_aavefork_arb | 流動性のある unhealthy 口座（capped・ok）。今の口座は不良債権 |
| fb_liq_trove_eth・fb_liq_hyperlend_hyperevm・fb_liq_aavefork_bsc_cb06・fb_liq_aavefork_avax_b702・fb_liq_aave_mantle・fb_liq_aavefork_mantle_d9a4・fb_liq_euler_arb_0a1e・fb_liq_aave2_avax・fb_liq_silo1_base・fb_liq_euler_hyperevm_f9bb | 担保価格の急落で unhealthy 口座（機会 0） |
| fb_morpho_hold_robinhood（1309）・fb_redeem_base_6b29（1729、償還の機会 0） | 償還・保有の出来事 |
| cx_base_weth_self_dust | runs 290・機会 104・プラス 0。300 runs で 0 なら次回 demote |
| cx_base_cbeth_reversal_window（288）・cx_mantle_pool_dust（292）・cx_morpho_base_single_pool（287）・cx_morpho_eth_dust_mirror（291）・cx_optimism_dust_liquidation（292）・cx_optimism_liquidation_receipts（191）・keeper_paper_convex（264） | 規定の 300 runs（どれも機会 0。次回 300 を超えて 0 なら demote） |
| redeem_paper_liquity2 / auction_paper_comet / keeper_paper_beefy | BOLD のペッグ割れ / Comet の absorb / beefy の追加プラス |
| ds_cross_venue_split_eth_v2_v3・ds_bridged_lag_thin_l2・ds_bridged_usdc_gap | プラスが動かない |
