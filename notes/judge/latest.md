# 判定 2026-12-18 09:50 JST（paper-judge・Opus）

役の定義（.claude/agents/paper-judge.md、12-18 08:55）での初回。前回 05:30（Opus 改善ループ）から約 4 時間。scoreboard は 09:29 版。
**promote 0・demote 35・fix 1・wait 残り全部。** 判定の読み方：「runs 300 以上・試算のプラス 0」は demote。ただし清算・償還など**出来事が来ていない（機会 0・no_opportunity が主）**単位は wait とし、待つ出来事を名指しした。道具の単位（u_*・scout・forensics・map・measure・ledger・liq_window_gold など、試算をしないもの）は判定の対象外。

## 前回（05:30）との差（プラスが増えた単位だけ）
| 単位 | プラス | 推定純益（累計ドル） |
|---|---|---|
| ds_thin_backrun_gnosis | 8,545→9,041 | 10,964→11,064 |
| ds_bridged_lag_dexscan | 155→171 | 8,248→9,312 |
| ds_thin_backrun_avalanche | 109→122 | 4,569→5,330 |
| ds_bridged_lag_measure | 333→357 | 6,254→6,290 |
| ds_xvenue_split_multichain | 222→232 | 619→629 |
| ds_thin_backrun_bsc_measure | 728→731 | 2,447→2,469 |
| ds_sonic_copy_swap_63b7 | 324→327 | −51→−51（プラス件数は増えても合計は負） |
| ds_cross_venue_split | 10→11 | −95→−101 |
fb_* はすべて変化なし（fb_morpho_hold_arb 16・fb_morpho_hold_base 18・fb_liq_moonwell_base 2）。

## fix（1 単位）
- ds_thin_backrun_bsc_memepools：06:23 から毎回 `TypeError: list indices must be integers` で失敗→10 回ごとに 1 時間停止。原因は state.json の `seen` が list 形（古い版の残り）。`seen` が dict でなければ空の dict に作り直すようにした。前：runs 117・last_ok 06:23・プラス 472（累計 1,613 ドル）。次の回：last_ok が新しくなり runs が増えること。

## promote
0。プラスの多い ds_thin_backrun_*・ds_bridged_lag_* は「測定」の単位（model_only を含む・送る経路なし）で、live-release の条件（1 回の最大損失を名指しできる本番コード）を満たす用意が無い。前回までの判定と同じ。

## wait（待つ出来事）
| 単位 | 待つ出来事 |
|---|---|
| fb_liq_aavefork_arb | ai_reviewed（本番デプロイ許可済み）。Arbitrum の Aave フォークで清算可能な口座が出ること |
| fb_liq_moonwell_base / fb_morpho_hold_arb / fb_morpho_hold_base | プラスあり。別の日の追加プラス |
| fb_liq_trove_eth・fb_liq_hyperlend_hyperevm・fb_liq_aavefork_bsc_cb06・fb_liq_aave2_avax・fb_liq_aavefork_avax_b702・fb_liq_aave_mantle | 担保価格の急落で unhealthy 口座が出ること（機会 0・no_opportunity が主） |
| cx_ink/arbitrum/scroll_liquidator_mirror・cx_eth_liquidator_unwind | 各チェーンで清算が起きること（機会 0） |
| redeem_paper_liquity2 | Liquity v2 の BOLD がペッグ割れして償還が出ること |
| auction_paper_comet | Comet の absorb（担保の売り出し）が起きること |
| 300 runs 未満の単位 | 規定の runs に達するまで |
注：fb_liq_aave2_avax は logs が method_not_supported（rpc_denied 284）。急落の日に検知漏れになりうる。次の fix の候補。

## demote（35 単位、bots/<単位>/DISABLED を作成）
| 単位 | 判定 | 理由 |
|---|---|---|
| arb_paper_soneium | demote | runs 6327・試算のプラス 0・機会 6308・errors 50 |
| keeper_paper_pegkeeper | demote | runs 1266・試算のプラス 0・機会 0・errors 16 |
| liq_paper_morpho_hilif | demote | runs 1262・試算のプラス 0・機会 209・errors 362 |
| liq_paper_euler | demote | runs 1249・試算のプラス 0・機会 3・errors 450 |
| ds_liq_paper_emerging | demote | runs 384・試算のプラス 0・機会 0・errors 1336 |
| ds_repeat_call_copy | demote | runs 1053・試算のプラス 0・機会 0・errors 1411 |
| ds_copy_call_bsc | demote | runs 1049・試算のプラス 0・機会 0・errors 117 |
| ds_repeat_call_bsc_9f84 | demote | runs 1039・試算のプラス 0・機会 10・errors 146 |
| cx_sonic_split_inventory | demote | runs 474・試算のプラス 0・機会 0・errors 143 |
| cx_eth_sibling_pool_flows | demote | runs 305・試算のプラス 0・機会 0・errors 170 |
| ds_thin_backrun_bsc_multi | demote | runs 452・試算のプラス 0・機会 0・errors 8 |
| cx_sonic_bridge_mint_flow | demote | runs 451・試算のプラス 0・機会 0・errors 74 |
| ds_backrun_race_bsc_verified | demote | runs 893・試算のプラス 0・機会 0・errors 301 |
| ds_sonic_backrun_63b7 | demote | runs 445・試算のプラス 0・機会 0・errors 470 |
| ds_sonic_63b7_owncall | demote | runs 884・試算のプラス 0・機会 727・errors 438 |
| cx_unichain_own_call | demote | runs 441・試算のプラス 0・機会 61・errors 326 |
| ds_sonic_0c56_copy_swap | demote | runs 447・試算のプラス 0・機会 1317・errors 191 |
| ds_sonic_0c56_swap_impact | demote | runs 437・試算のプラス 0・機会 0・errors 55 |
| ds_unichain_2ab6_blockscan | demote | runs 868・試算のプラス 0・機会 0・errors 60 |
| ds_polygon_4356_owncall | demote | runs 424・試算のプラス 0・機会 1・errors 60 |
| ds_xvenue_dex_dex_bsc | demote | runs 419・試算のプラス 0・機会 0・errors 115 |
| cx_optimism_pool_competitors | demote | runs 386・試算のプラス 0・機会 0・errors 73 |
| fb_liq_aave2_polygon | demote | runs 1883・試算のプラス 0・機会 0・errors 922・rpc_denied 920 |
| fb_liq_aavefork_arb_ee40 | demote | runs 1023・試算のプラス 0・機会 34・errors 48・no_opportunity 959 |
| fb_liq_aavefork_poly_15ec | demote | runs 959・試算のプラス 0・機会 0・errors 574・no_opportunity 917 |
| fb_moonwell_hold_base | demote | runs 956・試算のプラス 0・機会 502・errors 71・no_opportunity 575 |
| fb_hold_aavefork_gnosis | demote | runs 940・試算のプラス 0・機会 2689・errors 472・sim_revert_protocol 1917 |
| fb_liq_venus_bsc | demote | runs 769・試算のプラス 0・機会 22・errors 101・no_opportunity 713 |
| fb_liq_aave2_eth | demote | runs 1247・試算のプラス 0・機会 91・errors 75・dust_skipped 524 |
| fb_liq_comp2_base_fd68 | demote | runs 597・試算のプラス 0・機会 43・errors 17・no_opportunity 531 |
| fb_liq_moonwell_dust_base | demote | runs 529・試算のプラス 0・機会 66・errors 50・no_opportunity 385 |
| fb_liq_lendle_mantle | demote | runs 409・試算のプラス 0・機会 718・errors 65・sim_revert_protocol 718 |
| fb_liq_comp2_eth_de2a | demote | runs 355・試算のプラス 0・機会 46・errors 19・no_opportunity 308 |
| fb_arb_cycle_arb_479b | demote | runs 318・試算のプラス 0・機会 0・errors 0・no_opportunity 318 |
| fb_arb_cycle_base_8a7c | demote | runs 305・試算のプラス 0・機会 7・errors 0・sim_revert_swap 220 |
機会は来ていたのにプラス 0 のもの（fb_liq_lendle_mantle の sim_revert_protocol 718、fb_hold_aavefork_gnosis 1,917、fb_liq_aave2_eth 91、fb_liq_comp2_base_fd68 の sim_negative 43 など）は、試算の作りを直せば拾える可能性がある。作り手が動き出したら（P63）、まねた相手の実際の清算取引と比べて作り直すこと。DISABLED を消せば戻る。
