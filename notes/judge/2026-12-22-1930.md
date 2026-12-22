# 判定 2026-12-22 19:30 JST（Opus・paper 判定役、PC）

前回は 2026-12-21 09:05 JST（ChatGPT）。成績表は wiki status/runner.scoreboard.json（updated 1797934510）・runner_ds.scoreboard.json（1797934503）。research: 1（RESEARCH と DISABLED）の単位は判定しない。今回 RPC の依頼は出していない（成績表の値のみ。受領書での確かめは未確認）。

**promote 0・demote 9・fix 4（コードは直さず指示のみ）・ほかは wait。**

## demote（DISABLED を作った）

| 単位 | 数字 | 理由 |
|---|---|---|
| fb_arb_sdai_cycle_gnosis | runs 827→4,693、機会 0、positive 0、errors 3→8 | runs≥300 で試算プラス 0 |
| liq_window_gold | runs 2,539、機会 0、positive 0、gold_positions 0 | runs≥300 でプラス 0、見る対象が無い |
| cx_base_eurc_liquidation_reversal | runs 137・errors 137 | 毎回 evidence_mismatch |
| cx_base_eurc_shortfall_onset | runs 136・errors 136 | 毎回 route_not_confirmed |
| cx_base_eurc_venue_scout | runs 139・errors 139 | 毎回 reference_event_mismatch |
| cx_base_moonwell_repeat_window | runs 176・errors 176 | 毎回 example_logs_mismatch |
| cx_arbitrum_compound_dust | runs 328、機会 0 | runs≥300 でプラス 0 |
| cx_linea_fork_dust | runs 656、機会 0、errors 31 | 同上 |
| cx_optimism_liquidation_receipts | runs 507、機会 0、errors 166 | 同上 |

## promote の候補（positive_verified のあるもの）

| 単位 | 数字 | 判定 |
|---|---|---|
| fb_morpho_hold_arb | positive_verified 8・est 6.52 ドル、race_cum won 0 / lost 8 | wait：1A に一番近いが、8 回すべて先を越された（本番でも取れていない見込み）。換金（atomic_sell の受領書）は未確認。本番の型 live/bots/morpho_hold_base は CHAIN が base 固定で Arbitrum 版は無い |
| fb_morpho_hold_base | positive_verified 9・3.88 ドル、won 5 / lost 57 / unknown 11 | wait（本番 qd-live-morpho-hold-base が既にある） |
| fb_liq_moonwell_split_base | positive_verified 8・0.0187 ドル、won 7 / lost 28 | wait（申請 live/requests/fb_liq_moonwell_split_base.md 済み）。logs_fwd が head の先を要求する -32602 が残る |
| fb_liq_moonwell_base | positive_verified 1・0.0468 ドル | wait（審査済み・本番） |
| keeper_paper_beefy | positive 5・175.66 ドル（前 166.76）、verified の欄なし | wait：eth_call で確かめた positive でないので数えない |

## fix（ありえない利益・確かめていない利益。DeepSeek は使わないので作り手（Opus）へ）

| 単位 | 数字 | 直すこと |
|---|---|---|
| ds_thin_backrun_gnosis | positive 20,525・25,264.99 ドル（latest の 1 件は net 0.000382 ドル） | 累計が 1 件の値と桁違い。累計の数え方（他人の取引の利益・重複）を直すまで信じない（P126） |
| ds_bridged_lag_dexscan / ds_bridged_lag_measure | 14,336.52 / 7,694.45 ドル | model_only の推定を est に足している見込み。verified と分ける（P126） |
| ds_thin_backrun_avalanche・ds_thin_backrun_bsc_memepools | 15,859.74 / 14,520.09 ドル | 同上（P126） |

## wait（主なもの。待っている出来事）
- 審査済み・本番の fb_liq_*（moonwell_base・aavefork_arb・aave_mantle・aave2_poly_3f4a・aavefork_avax_b702・hyperlend_hyperevm・aave2_avax・aavefork_mantle_d9a4・aavefork_bsc_cb06・euler_arb_0a1e・euler_hyperevm_f9bb）と fb_redeem_base_6b29：借り手の HF<1／償還の機会が来るのを待つ。runs は 1.6万〜5.4万で positive 0 だが、清算は出来事待ちなので従来どおり止めない。
- fb_liq_moonwell_op（runs 5,709・errors 253）・fb_liq_euler_base_c64f（2,888）・fb_liq_sumer_base（2,987）：清算の出来事待ち。次回も機会 0 なら demote を検討。
- fb_liq_morpho_base_v4：runs 5 のまま 72.6 時間止まっている（last_ok）。runner の対象から外れていないか次回確かめる。
- ds_cross_venue_split_eth_v2_v3（positive 1・3.02 ドル）・ds_xvenue_split_multichain（368・1,123.50 ドル）・ds_bridged_usdc_gap・ds_bridged_lag_thin_l2・ds_thin_backrun_bsc_measure：前回の fix 指示が未解消。verified が無いので wait 扱い。
- cx_* の scout・forensics・map（cx_bsc_thin_pool_map・cx_eth_withdraw_forensics・cx_gnosis_predecessor_scout など）：調査枠。

## 1A に一番近い候補と足りないもの
fb_morpho_hold_arb：positive_verified 8 はあるが won_race 0/8、受領書で CASH に戻ることを未確認、Arbitrum 用の本番コードが無い。

## 追記 19:55（同じ回の push 前の確かめ直し）
- 19:30 の回は push 前に止まっていたので、19:55 に成績表（runner_ds updated 1797936304）で数字を確かめ直してから push した。demote の 9 単位は機会 0・positive 0 のまま（cx_base_eurc_* の errors は 137→139 など毎回の失敗が続く）。
- 19:51 のオーナーのコミット（e3507935b）で本番 morpho_hold_base が止められた：売れない sUSDX が残り現金 −3.00 ドル。fb_morpho_hold_arb も同じ手口（担保を持つ・換金が受領書で未確認）なので、positive_verified 8 があっても promote しない（閉じ込めの恐れ。12-18 16:55 の指示）。
