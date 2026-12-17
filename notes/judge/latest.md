# 判定 2026-12-17 18:40 JST（Opus・修理役）

18:05 の ChatGPT 判定は確かめた（数字は同じ・やり直さない）。promote 0・新規 demote 0。ds_ 8 単位は fix のまま、cx_ は機会 0 のまま（ai_live の関門「paper のプラス 0 回」）。

## 自己改善
- P59 閉じる：修正後、fb_morpho_hold_base positive 9→9・arb 8→8（増えず）、not_sellable base 228・arb 50 に分類。売れないプラスは数えなくなった。
- P60 新規（verify）：本番 liq_flash_l2 の Arbitrum・Polygon は候補 6,208・sim_ok 0、試算 44,935 回が全部失敗（full:nodata 9 割、見本 WETH→EURS）。同じ借り手を 30 秒ごとに最大 48 回 eth_call → live レーンの容量切れ 671 回、Arbitrum stalled。失敗した借り手の待ちを倍（最大 1 時間）に。qd-sync が再起動（AUTO_RELEASE 中）。前：sim_revert/ブロック Arb 0.55・Poly 1.42、denied live 671。
- あいかわ原則の差：「RPC を食いリターンの少ない bot は止める」→ P60。

## 稼ぎ手の漏斗
- scout 止め（12-16 14:25〜）、verify 最新回 checked 0（累計 plausible 635／2,879）、follow 136 人・rows 4,599（新規 0）。本線は u_liq_missed（29 市場）→ fb_ 単位。

## 本番化（P10）
- 本番 morpho_hold_base：送信 1 件のまま。414 候補中プラス 16、送らない理由 net_below_min 318・not_sellable 80・not_enough_eth 15。
- 1A に一番近い：fb_liq_moonwell_base（プラス 1 件・0.047 ドル、race_lost 25）。足りないもの：別の日の追加プラス。
- 1B：fb_morpho_hold_arb・base は「売れるプラス」が修正後 0。

## 単位（B）
| 単位 | 前→今 | 判定 |
|---|---|---|
| fb_liq_moonwell_base | プラス 1→1 | wait |
| fb_liq_aavefork_arb | 機会 12→15・プラス 0→0（sim_revert_protocol 15） | wait |
| fb_morpho_hold_base / arb | プラス 9→9 / 8→8（売れるプラス 0） | wait |
| fast_morpho_base | won 1→1、監視外 318/319 | fix（監視範囲） |
| ds_ 8 単位 | データなし | fix（18:05 の直し方どおり） |
| cx_ 全単位 | 機会 0 | wait |
