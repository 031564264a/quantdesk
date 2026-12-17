# 判定 2026-12-17 20:30 JST（Opus・修理役）

ChatGPT の新しい判定なし（latest は 19:30 の Opus）。promote 0・新規 demote 0。

## 自己改善
- P61（fixing）：live の断りの内訳 arbitrum 223・base 108・polygon 86。中継の denied は pick の空振り（rps の待ち・遅れた提供元の選び直し・ログ分割の途中）も数えていて、呼び出し元に失敗が返った数ではなかった。denied/denied_by を「no capacity を返した数」に限り、空振りは pick_miss_by に分けた（テスト通過、中継の再起動で有効）。
- P62（open）：paper:hyperevm の断り 345 で fb_liq_hyperlend_hyperevm errors 73→163、fb_hold_comp2_sei errors 32→92。P61 の直しのあと本当の断りで判断。
- 健康診断 problems 0（20:15）。あいかわ原則の差：live レーンの断り（P61）のまま。

## 稼ぎ手の漏斗
- scout 止め、verify 最新回 checked 0、follow 136 人・rows 4,600→4,603。本線は u_liq_missed → fb_ 単位。

## 本番化（P10）
- 本番 morpho_hold_base：候補 555→693、プラス 16→16、送信 1 のまま（net_below_min 532・not_sellable 144・not_enough_eth 15）。
- 1A に一番近い：fb_liq_moonwell_base（プラス 1 件・0.047 ドル、機会 832→868）。足りないもの：別の日の追加プラス。

## 単位（B）
| 単位 | 前→今 | 判定 |
|---|---|---|
| fb_liq_moonwell_base | プラス 1→1（機会 868） | wait |
| fb_liq_aavefork_arb | 機会 19→23・プラス 0 | wait |
| fb_morpho_hold_base / arb | プラス 9→9 / 8→8（売れるプラス 0） | wait |
| fb_liq_hyperlend_hyperevm / fb_hold_comp2_sei | 機会 0→0 / 0→1、errors 増（P62） | fix（中継の断り） |
| fb_liq_aavefork_bsc_cb06（新規 19:xx、まねる相手あり） | 機会 0 | wait |
| ds_・cx_ 全単位 | 変化なし | 前回どおり |
