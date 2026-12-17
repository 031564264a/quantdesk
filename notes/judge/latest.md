# 判定 2026-12-17 22:30 JST（Opus・修理役）

ChatGPT の判定なし（22:05 も使用上限で失敗）。promote 0・新規 demote 0。

## 自己改善
- P62（fixing→verify）：中継の再起動で hyperevm_pn1 が有効（calls 198・errors 0）。denied_by paper:hyperevm 85→上位外（2 未満）。fb_liq_hyperlend_hyperevm の rpc_denied 累計 252→281（+29、再起動前を含む）。次の回に増え方で閉じる。
- P63（新規・オーナー）：作り手 3 つとも停止。Fable は ANTHROPIC_API_KEY が無い、OpenRouter は 401「User not found」、Codex は ChatGPT の使用上限。
- 22:15 ごろ中継の再起動で fb_ 全単位の last_error が接続切れ（一過性）。live_health problems 0。

## 稼ぎ手の漏斗
- scout hits_24h 4,052、verify 最新回 checked 0、follow 136 人・rows 4,605（新規 0）。漏斗は止まったまま（本線は u_liq_missed → fb_ 単位）。

## 本番化（P10）
- 本番 morpho_hold_base：候補 829→969、プラス 16→16、送信 1 のまま（net_below_min 744・not_sellable 208・not_enough_eth 15）。
- 1A に一番近い：fb_liq_moonwell_base（プラス 1 件・0.047 ドル、機会 906→944、sim_revert_protocol 930）。足りないもの：別の日の追加プラス。

## 単位（B）
| 単位 | 前→今 | 判定 |
|---|---|---|
| fb_liq_moonwell_base | 機会 906→944・プラス 1 | wait |
| fb_liq_aavefork_arb | 機会 27→31・プラス 0（全部 sim_revert_protocol） | wait |
| fb_liq_hyperlend_hyperevm / fb_hold_comp2_sei | 機会 0 / 5、rpc_denied 281 / 213 | fix（P62 の効果待ち） |
| keeper_paper_beefy | base 130.2 ドル（変化なし） | wait |
| その他 fb_・ds_・cx_ | 変化なし | 前回どおり |
