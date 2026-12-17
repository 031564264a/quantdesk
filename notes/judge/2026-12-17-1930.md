# 判定 2026-12-17 19:30 JST（Opus・修理役）

ChatGPT の新しい判定なし（latest は 18:40 の Opus）。promote 0・新規 demote 0。

## 自己改善
- P60 閉じる：本番 liq_flash_l2 の sim_revert/ブロック Arb 0.55→0.05・Poly 1.42→0.04（30 分の差分、backoff_users 各 2）。健康診断 problems 0。
- P61 新規（open）：live レーンの断りが 30 分で +801（1,492→2,293、live 呼び出しの約 7%）。チェーン別が分からないので中継に denied_by（lane:chain）を追加。次の回に内訳から直す。
- あいかわ原則の差：live レーンの断り（P61）。

## 稼ぎ手の漏斗
- scout 止め、verify 最新回 checked 0、follow 136 人・rows 4,599→4,600。本線は u_liq_missed → fb_ 単位。

## 本番化（P10）
- 本番 morpho_hold_base：候補 414→555、プラス 16→16、送信 1 のまま（net_below_min 426・not_sellable 112・not_enough_eth 15）。
- 1A に一番近い：fb_liq_moonwell_base（プラス 1 件・0.047 ドル）。足りないもの：別の日の追加プラス。

## 単位（A・B）
- 新規 fb_liq_hyperlend_hyperevm（まねる相手 0xe2d4f0d5…・証拠 0xf1ee11de…、+283 ドル）・fb_hold_comp2_sei（0xb8bca973…・証拠 0x95b34d9f…）：根拠あり・ルール違反なし。データ 0（hyperlend は paper レーンの容量切れ errors 73、sei errors 32）→ wait。

| 単位 | 前→今 | 判定 |
|---|---|---|
| fb_liq_moonwell_base | プラス 1→1（機会 832） | wait |
| fb_liq_aavefork_arb | 機会 15→19・プラス 0 | wait |
| fb_morpho_hold_base / arb | プラス 9→9 / 8→8（売れるプラス 0） | wait |
| fb_liq_hyperlend_hyperevm / fb_hold_comp2_sei | 新規・機会 0 | wait |
| fast_morpho_base | 変化なし | fix（監視範囲） |
| ds_ 8 単位 | データなし | fix（18:05 の直し方どおり） |
| cx_ 全単位 | 機会 0（ai_live の関門「paper のプラス 0 回」） | wait |
