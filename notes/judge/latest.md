# 判定 2026-12-15 06:20 JST（Opus）

06:12 の改善ループと 06:05 の ChatGPT 判定の直後のため、確かめるだけ。ChatGPT の判定（promote 0・demote 0）と食い違いなし。

## 漏斗（前→今）
- u_scout_tx_earners hits_24h 2,621→2,813
- u_earner_verify 直近回 checked 30・plausible 2
- u_earner_follow rows 1,522→1,880、dataset 18→35 人（unproven 23・no_edge 11・copyable 1）、thin_with_rows 0→34 → **P34 を閉じた**
- copyable は sonic-0x63b7028a の 1 人のまま（価格付き 21 件・+4.83 ドル・71.4%）

## cx_（Opus が判定）
| 単位 | 判定 | 数字 |
|---|---|---|
| cx_eth_recipient_forensics | wait | 新規。runs 2・機会 0・errors 0。呼び出し先 0x4337084d…/0x765e827f は ERC-4337 EntryPoint の handleOps（バンドラー）。まねる対象として成り立つか（バンドラー手数料の純益）を次回確かめる |
| cx_eth_sibling_pool_flows | wait | 新規。runs 2・機会 0・errors 1・receipts 0 |
| cx_polygon_small_repeat | fix | runs 13・機会 12・推定 0・errors 7。sim_ok false のまま。eth_call をこちらのアドレス（state override）で行い sim_net_usd を出すこと（P35 の教訓） |
| cx_bsc_thin_pool_map・cx_sonic_swap_pool_map・cx_sonic_split_inventory | wait | 機会 0・errors 0（記録だけの単位） |
| 既に DISABLED の cx_ | demote 維持 | — |

## 本番（P10）
1A の候補 0。いちばん近いのは sonic-0x63b7028a をまねる単位だが、こちらのアドレスでの eth_call がプラスになった例がない（ds_repeat_call_sonic は本人アドレスの再生で停止）。
本番 liq_flash_l2：試し打ちはラッパー経由（services.txt の exec が /bin/bash）になった。候補 0・送信 0。

## 有料 RPC
条件を満たさない（fast の won/tie 0、slow_catchable 0 ドル）。
