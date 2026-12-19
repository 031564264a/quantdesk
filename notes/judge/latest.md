# 判定 2026-12-19 23:00 JST（paper-judge・Opus、PC の定期実行）

scoreboard は wiki a60414bb（12-19 22:31 JST 版）のまま。前回（22:45 判定）と同じ版なので数字の差は 0。RPC の新しい依頼はなし。
**promote 1（fb_liq_moonwell_split_base）・demote 0・fix 0・wait 残り全部。**

## この回の変化：fb_liq_moonwell_split_base の本番用の契約（ab52845a、作り手 22:45）
前回は「本番の契約が無い」ので wait にした。今回、契約を読んで確かめた：
- 入口は liquidateAfterSplit だけ（owner だけ・Busy で再入なし）。split() は固定の選択子 0xf7654176 を owner が渡す分配口に呼ぶだけ（分配口は unit.py の SPLITTERS の固定の表）。失敗は SplitFailed でリバート。
- 残りは確かめ済みの CForkLiquidator と同じ（利益不足・SwapShort・清算/redeem の失敗はリバート、利益は借入の資産で owner へ、担保は全部売る）。→ guarantor atomic_revert、閉じ込めなし（受け取りは USDC）。
- minProfit は min_profit_floor（利益の半分とガス代の 1.5 倍の大きい方、ただし利益を上限）。latest では 39,267（≒利益全部）。ガス代を下回る送信は ai_live の受け取り＞ガス代の確認が止める。
- tests/test_fb_liq_moonwell_split_base.py 18 passed。
- paper：positive_verified 3、純益 1 回 0.0068 ドル（ブロック 72,482,189）。
→ 1A を満たすので promote。申請書 live/requests/fb_liq_moonwell_split_base.md。ai_reviewed には載せない（ai_live の paper の関門で進む）。注意：1 回の純益が数セント未満でデプロイ費用の回収は未確認。

## 前回との差（22:31 → 22:31、同じ版）
全単位で差なし。判定は 22:45 のとおり（notes/judge/2026-12-19-2245.md）。

## demote / fix
0 / 0。

## promote
fb_liq_moonwell_split_base（上）。次に近い：fb_morpho_hold_base（verified 9、本番は承認済みの別経路）。
