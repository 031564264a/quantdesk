# 判定 2026-12-18 14:05 JST（paper-judge・Opus、定期実行）

scoreboard は 13:59 JST 版（wiki afc319cc）。比較は前回 09:50 の判定が使った 09:30 版（wiki f27c58c2）。
**promote 0・demote 6・fix 3・wait 残り全部。** 道具の単位（u_*・*_scout・*_forensics・*_map・liq_window_gold）は対象外。
**RPC の確かめ：未確認。** このクラウドの作業場からは公開 RPC（arb1.arbitrum.io・publicnode・ankr）に届かない（プロキシが 403）。数字はすべて scoreboard の値。

## 前回（09:30 版）との差（プラスが動いた単位）
| 単位 | プラス | 推定純益（累計ドル） |
|---|---|---|
| ds_thin_backrun_gnosis | 9,041→9,204 | 11,064→11,686 |
| ds_bridged_lag_dexscan | 171→188 | 9,312→10,334 |
| ds_bridged_lag_measure | 357→392 | 6,290→6,431 |
| ds_xvenue_split_multichain | 232→250 | 629→687 |
| ds_thin_backrun_bsc_measure | 731→739 | 2,469→2,489 |
| ds_thin_backrun_bsc_memepools | 472→479 | 1,613→1,660 |
| ds_thin_backrun_avalanche | 122→125 | 5,330→5,333 |
| ds_cross_venue_split | 11→13 | −101.3→−108.8（悪化） |
| ds_sonic_copy_swap_63b7 | 327→331 | −51.2→−51.3（悪化） |
| ds_sonic_ws_usdc_xvenue | 1→1 | −188.2→−199.9（悪化） |
fb_* はプラスの変化なし（fb_morpho_hold_arb 8・fb_morpho_hold_base 9・fb_liq_moonwell_base 1）。

前回の fix の結果：ds_thin_backrun_bsc_memepools は runs 117→164・last_ok 13:50・プラス 472→479。**直った。**

## fix（3 単位）
| 単位 | 原因 | 直したこと | 前の値 | 次に見る値 |
|---|---|---|---|---|
| fb_liq_aavefork_arb（ai_reviewed） | 機会 94 件が全部 sim_revert_protocol。revert_detail は `0x08c379a0`（Error(string)）35 件で、**どこで何の理由で落ちたかが記録されていない**（例：借り手 0xec0bbf37…、hf 0.189、担保 USDC.e 58 ドル・借入 WETH 262 ドル、ブロック 534295486） | classify_revert が Error(string) の文を `Error:<文>` として revert_detail に残す | 機会 94・プラス 0・sim_revert_protocol 94 | revert_detail の文（Aave の番号・Uniswap の "SPL"/"TF" など）で原因を 1 つに絞り、次回直す |
| fb_liq_aavefork_manta_2f9b | 同じ（機会 159 件が全部 sim_revert_protocol、`0x08c379a0` 18 件。例：借り手 0x29f01c42…、hf 0.768、借入 28.5 ドル） | 同じ修正（単位ごとに別々に書いた。共通ライブラリにしない） | 機会 159・プラス 0 | 同上。runs 561 で本来 demote の水準。次回までに文が出なければ demote |
| cx_base_weth_self_dust | 機会 91 件で毎回 `compiled_runtime_unavailable`：state の compiled_runtime_hex を入れる者がいない（errors 155＝runs 155） | live/Contract.sol を solc 0.8.24（npm の solc-js）・optimizer 200 でコンパイルし RUNTIME として埋め込み。状態変数の並び（owner・market・weth・morpho が slot 0〜3）は override と一致を確認。tests/test_cx_base_weth_self_dust.py を追加 | errors 155/155・sim_ok 0 | errors が runs の半分未満に下がり、shots に sim_ok・sim_net_usd が出ること |
同じ原因の cx_base_cbeth_weth_dust（errors 84/153）は 1 回 3 単位の上限で今回は直していない。次回の候補。

## promote
0。プラスの多い ds_thin_backrun_*・ds_bridged_lag_* は測定の単位で送る経路が無い（前回と同じ）。

## demote（6 単位、bots/<単位>/DISABLED）
| 単位 | 理由 |
|---|---|
| ds_sonic_63b7_call_diff | runs 302・機会 508・試算のプラス 0 |
| ds_unichain_2ab6_owncall | runs 312・機会 459・試算のプラス 0 |
| ds_thin_backrun_polygon | errors 3,744（runs 898 の 4 倍）・累計 −76.6 ドルで変化なし。DeepSeek を使わないので直す見込みなし |
| ds_sonic_copy_swap_63b7 | errors 397/482（82%）・累計マイナスが悪化 |
| ds_sonic_ws_usdc_xvenue | runs 939・プラス 1 件・累計 −199.9 ドルに悪化（実質プラス 0） |
| ds_cross_venue_split | runs 525・プラス 13 件でも累計 −108.8 ドルに悪化 |
下の 3 つは「プラス 0」の規則そのものではなく、「累計の試算がマイナスで悪化し続ける」ための判断。DISABLED を消せば戻る。

## wait（待つ出来事）
| 単位 | 待つ出来事 |
|---|---|
| fb_liq_moonwell_base / fb_morpho_hold_arb / fb_morpho_hold_base | プラスあり。別の日の追加プラス |
| fb_liq_trove_eth・fb_liq_hyperlend_hyperevm・fb_liq_aavefork_bsc_cb06・fb_liq_aavefork_avax_b702・fb_liq_aave_mantle・fb_liq_aavefork_mantle_d9a4・fb_liq_euler_arb_0a1e | 担保価格の急落で unhealthy 口座が出ること（機会 0） |
| fb_liq_aave2_avax | 同上。ただし logs が method_not_supported（rpc_denied 334）で検知漏れのおそれ。次の fix の候補 |
| fb_redeem_base_6b29 | 償還の機会が出ること（機会 0） |
| cx_ink/arbitrum/scroll_liquidator_mirror・cx_eth_liquidator_unwind | 各チェーンの清算（機会 0） |
| redeem_paper_liquity2 / auction_paper_comet | BOLD のペッグ割れ / Comet の absorb |
| ds_cross_venue_split_eth_v2_v3 | プラス 1（3.1 ドル）のまま。機会 1 |
| keeper_paper_beefy | プラス 5（175.7 ドル）変化なし |
| 300 runs 未満（cx_base_* ・cx_morpho_* ・cx_mantle_pool_dust・cx_optimism_* ・cx_plasma_thin_reversal・keeper_paper_convex・ds_bridged_usdc_gap など） | 規定の runs |
