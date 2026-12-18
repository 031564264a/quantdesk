# 判定 2026-12-18 14:50 JST（paper-judge・Opus、定期実行）

scoreboard は 14:45 JST 版（wiki e6d375a8）。比較は前回 14:05 の判定が使った 13:59 版（wiki afc319cc）。
**promote 0・demote 2・fix 1・wait 残り全部。** 道具の単位（u_*・*_scout・*_forensics・*_map・liq_window_gold）は対象外。
**RPC の確かめ：未確認。** 今回は新しい RPC の依頼を出していない（status/rpc_answers/ に paper-judge の依頼は無い）。数字はすべて scoreboard の値。

## 前回（13:59 版）との差（約 45 分）
| 単位 | プラス | 推定純益（累計ドル） |
|---|---|---|
| ds_thin_backrun_gnosis | 9,204→9,240 | 11,686→12,050 |
| ds_bridged_lag_dexscan | 188→191 | 10,334→10,514 |
| ds_bridged_lag_measure | 392→398 | 6,431→6,451 |
| ds_thin_backrun_bsc_memepools | 479→481 | 1,660→1,760 |
| ds_xvenue_split_multichain | 250→253 | 687→700 |
fb_* の positive_verified は変化なし（fb_morpho_hold_arb 8・fb_morpho_hold_base 9・fb_liq_moonwell_base 1）。

## 前回の fix の結果
| 単位 | 前の値 | 後の値 | 結論 |
|---|---|---|---|
| cx_base_weth_self_dust（実行後バイトコードを埋め込み） | sim_ok 0・毎回 compiled_runtime_unavailable | latest で sim_ok true・sim_net_usd −0.0041 ドル（借り手 0x7eba92c0…、ブロック 71910834、gas 657,519、reason below_safety） | **直った**（試算が動く）。ただし dust の清算はガス後マイナス。runs 160 なので wait |
| fb_liq_aavefork_arb（Error(string) の文を残す） | 機会 94・revert 94 | 機会 96・revert 96、latest の revert_detail は空（その回に機会なし） | latest だけでは文が消えて見えない → 今回 revert_cum を足した |
| fb_liq_aavefork_manta_2f9b（同じ） | 機会 159・プラス 0 | 機会 174・プラス 0、文は見えず | 前回の約束どおり demote |

## fix（1 単位）
| 単位 | 原因 | 直したこと | 前の値 | 次に見る値 |
|---|---|---|---|---|
| fb_liq_aavefork_arb（ai_reviewed） | revert の理由が latest（その回だけ）にしか残らず、機会が来た回の文が次の回で消える | state に revert_cum（理由ごとの累計、最大 30 種）を持ち、latest.revert_cum に出す | 機会 96・プラス 0・理由の累計なし | latest.revert_cum の最多の理由で原因を 1 つに絞る |

## promote
0。ds_thin_backrun_*・ds_bridged_lag_* は測定の単位で送る経路が無い（前回と同じ）。fb_* で positive_verified があるのは 3 単位だけで、変化なし。

## demote（2 単位、bots/<単位>/DISABLED）
| 単位 | 理由 |
|---|---|
| fb_liq_aavefork_manta_2f9b | runs 606・機会 174 件すべて sim_revert_protocol・試算のプラス 0 |
| cx_eth_liquidator_unwind | runs 373・errors 187（半分以上）・機会 0 |

## wait（待つ出来事）
| 単位 | 待つ出来事 |
|---|---|
| fb_liq_moonwell_base / fb_morpho_hold_arb / fb_morpho_hold_base | プラスあり（verified）。別の日の追加プラス。moonwell の機会は 1,187 のまま動かず |
| fb_liq_trove_eth・fb_liq_hyperlend_hyperevm・fb_liq_aavefork_bsc_cb06・fb_liq_aavefork_avax_b702・fb_liq_aave_mantle・fb_liq_aavefork_mantle_d9a4・fb_liq_euler_arb_0a1e | 担保価格の急落で unhealthy 口座（機会 0） |
| fb_liq_aave2_avax | 同上。logs の method_not_supported は 1,900 回中 339 回、前方の走査は head に追いついている（fwd 103430217・head 103430218）ので検知漏れは小さい |
| fb_redeem_base_6b29・fb_morpho_hold_robinhood（runs 7） | 償還の機会／規定の runs |
| cx_ink/arbitrum/scroll_liquidator_mirror | 各チェーンの清算（機会 0） |
| cx_base_cbeth_weth_dust | 機会 0。errors 85/158（54%）だが機会に届く前の失敗で、兄弟の weth_self_dust は dust がガス後マイナスと分かった。次回 errors の中身が見えなければ demote |
| redeem_paper_liquity2 / auction_paper_comet / keeper_paper_beefy | BOLD のペッグ割れ / Comet の absorb / beefy の追加プラス（5 件・175.7 ドルのまま） |
| ds_cross_venue_split_eth_v2_v3・ds_bridged_lag_thin_l2・ds_bridged_usdc_gap | プラスが動かない（3.1・0.86・1.61 ドル） |
| 300 runs 未満（cx_base_*・cx_morpho_*・cx_mantle_pool_dust・cx_optimism_*・cx_plasma_thin_reversal・keeper_paper_convex など） | 規定の runs |
