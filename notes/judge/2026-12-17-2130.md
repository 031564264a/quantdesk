# 判定 2026-12-17 21:30 JST（Opus・修理役）

ChatGPT の判定なし（20:05・21:05 とも使用上限で失敗）。promote 0・新規 demote 0。

## 自己改善
- P61（closed）：数え直しのあと denied live 671→3（live:arbitrum のみ）。空振りは pick_miss_by（live:arbitrum 336・polygon 39・base 8）。live_health problems 0。
- P62（open→fixing）：本当の断りでも paper:hyperevm 85（paper 断り 94 の 9 割）。提供元が hyperevm_pub0（rps 1）1 つだけ。config/agentdesk.yaml に hyperevm_pn1（publicnode の HyperEVM、rps 3）を追加（中継の再起動で有効）。次の回：denied_by paper:hyperevm（前 85）、fb_liq_hyperlend_hyperevm errors（前 252）。
- あいかわ原則の差：中継の断りは hyperevm に絞られた（P62）。

## 稼ぎ手の漏斗
- scout hits_24h 4,052、verify 最新回 checked 0（累計 2,879）、follow 136 人・rows 4,603→4,605。本線は u_liq_missed → fb_ 単位。

## 本番化（P10）
- 本番 morpho_hold_base：候補 693→829、プラス 16→16、送信 1 のまま（net_below_min 636・not_sellable 176・not_enough_eth 15）。
- 1A に一番近い：fb_liq_moonwell_base（プラス 1 件・0.047 ドル、機会 868→906）。足りないもの：別の日の追加プラス。

## 単位（B）
| 単位 | 前→今 | 判定 |
|---|---|---|
| fb_liq_moonwell_base | プラス 1→1（機会 906） | wait |
| fb_liq_aavefork_arb | 機会 23→27・プラス 0 | wait |
| fb_morpho_hold_base / arb | プラス 9→9 / 8→8（売れるプラス 0） | wait |
| fb_liq_hyperlend_hyperevm / fb_hold_comp2_sei | 機会 0 / 3、errors 252 / 151（P62） | fix（提供元を追加） |
| fb_liq_aavefork_bsc_cb06 | 機会 0 | wait |
| keeper_paper_beefy | プラス 5（175.7 ドル、変化なし） | wait（前回どおり） |
| ds_・cx_ 全単位 | 変化なし | 前回どおり |
