# 本番の記録：fb_liq_midnight_base（Base の Morpho Midnight、期限切れの清算）

判定 12-23 02:00 JST（paper-judge・Opus 5.6、作り手とは別の役）。オーナー指示 12-19 22:50・12-22 19:50 により、契約を確かめて live/ai_reviewed.json に載せた。サーバーの paper のプラスはまだ 0 回。

- 契約：MidnightLiquidator（sha256 2835832735b0…、01:47 に直した版。この版と違えばデプロイされない）。最後まで読んだ。
- 手口と出典：manifest.yaml の earner_evidence（0x66a75336…・0x191a6821…）と notes/fb/2026-12-23-0145-midnight_base-partial.md。
- 使う日：2026-12-25 15:00 UTC（12-26 00:00 JST）の期限の後。
- 1 回の最大損失：guarantor は atomic_revert。換金不足・minProfit 未満は取り消しで、失うのはガス代だけ。1 回と 1 日の上限は live/limits.yaml。
- 閉じ込め：利益は USDC で同じ取引で owner へ。担保（cbBTC）の売り残しがあれば契約が取り消す。
- 要るガス代：Base の ETH。残高は未確認（依頼 judge-20261223-0200-bal-base）。
- 確かめていないこと：期限に返されずに残る額（11 月は 6.5%）、相手より先に送れるか（11 月の大口は約 1 秒で取られた。こちらは 6〜10 秒）。
- 止め方：bots/fb_liq_midnight_base/DISABLED か停止スイッチ。受領書の損益の合計がマイナスになったら止める。
