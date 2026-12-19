# 判定 2026-12-20 08:50 JST（Opus・paper-judge-pc）

前回は 08:05 JST（ChatGPT）。成績表は wiki の 23:00 UTC 版（08:00 JST）→ 23:45 UTC 版（08:45 JST）を比べた。

**promote 0・新規 demote 0・新規 fix 0・wait 継続。** 45 分間で数字が動いた単位は少なく、前回の判定を変える材料は無かった。

## 前回との差（08:00 → 08:45 JST）

| 単位 | 変化 | 判定 | メモ |
|---|---|---|---|
| fb_liq_surge_arb | runs 250→295、機会 19→26、sim_negative 19→25、errors 93→94、verified 0→0 | wait（次回 demote 候補） | 清算可能 3 人を毎回試算してマイナス（第三者清算 0）。runs 300 でプラス 0 なら規則どおり demote。last_error は 402 の残り（P113 は解決済み） |
| fb_liq_morpho_hyperevm | runs 952→997、機会 277→283、verified 0 | wait | sim_revert_swap 283・price_unreliable 3100 が主因。換金ルートの改善待ち |
| fb_morpho_hold_base | 機会 9273→9384、verified 9→9、est 3.88 ドル | wait | 別経路で本番承認済み。not_sellable 5774 は閉じ込め回避で正しく捨てている |
| fb_morpho_hold_arb | 機会 4465→4476、verified 8→8、est 6.52 ドル | wait | not_sellable 2779・sell_short 280 は捨て。日別の増分が小さい |
| fb_liq_moonwell_base | runs 6659→6749、errors 881→890、verified 1→1 | wait | dust_skipped 6168 が最多 |
| fb_liq_moonwell_split_base | runs 653→698、verified 4→4 | wait | 既存の申請を維持 |
| 審査済みの fb_liq_*（aave2_avax・aave2_poly_3f4a・aave_mantle・aavefork_arb/avax_b702/bsc_cb06/mantle_d9a4・euler_arb_0a1e/hyperevm_f9bb・hyperlend_hyperevm）・fb_redeem_base_6b29 | runs 各 +45〜90、機会・positive 変化なし。errors は rpc_denied の微増のみ | wait | 清算が起きたときだけ機会が出る市場。runs≥300・プラス 0 だが本番審査済み（ai_reviewed）の見張りなので止めない（前回までと同じ扱い） |
| fb_liq_morpho_arb・fb_liq_morpho_base_v4 | 変化なし | wait | |
| ds_thin_backrun_gnosis | 機会 10992→11252、positive 10916→11176 | fix 継続 | positive_verified の欄が無い。推定だけのプラスは成績に数えない（前回の fix 理由のまま） |
| ds_bridged_lag_measure・ds_thin_backrun_avalanche・ds_thin_backrun_bsc_measure/memepools・ds_xvenue_split_multichain | 機会 +1〜5 | 前回どおり（fix／wait） | 同一取引の試算が無い。DeepSeek は使わない指示のため ds_ は直さず判定のみ |

cx_ は Opus が判定する対象だが、全単位で positive 0・機会の増加なし（cx_base_weth_self_dust 104・cx_unichain_own_call 61・cx_polygon_small_repeat 12 は前回から不変）。wait。

DISABLED のある単位（fb_liq_aave_mantle_agni・silo1_*・trove_eth ほか）は止めたまま。再稼働の記録なし。

## 1A に一番近い候補と足りないもの
fb_liq_moonwell_split_base（positive_verified 4、申請済み）。足りないのは送る直前の試算で換金できるお金だけが増えることの最新の再確認（本番側 ai_live.py の守りで毎回行われる）。新しい申請は無し。

## RPC の依頼
新しい依頼なし（前回までの judge-* の答えは受領済み）。数字は wiki の status/runner*.scoreboard.json（サーバーが中継で取った値）だけを使った。
