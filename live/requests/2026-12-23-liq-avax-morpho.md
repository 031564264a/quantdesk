# 本番の記録：清算の単位 4 つ（Avalanche の Benqi・Aave v3、Arbitrum と Optimism の Morpho）

判定 12-23 01:00 JST（paper-judge・Opus 5.6、作り手とは別の役）。オーナー指示 12-19 22:50・12-22 19:50 により、契約を確かめて live/ai_reviewed.json に載せた。サーバーの paper のプラスはまだ 0 回。

| 単位 | チェーン | 契約 | 要るガス代 |
|---|---|---|---|
| fb_liq_benqi_avax | avalanche | BenqiLiquidator（新しい。最後まで読んだ） | AVAX |
| fb_liq_aave3_avax | avalanche | AaveForkLiquidator（fb_liq_aave2_avax と同じ） | AVAX |
| fb_liq_morpho_major_arb | arbitrum | MorphoLiquidator（fb_liq_morpho_kaia とコメント以外同じ） | ETH |
| fb_liq_morpho_op | optimism | 同上 | ETH |

- 手口と出典：各単位の manifest.yaml（earner_evidence）と notes/fb/2026-12-23-*。
- 1 回の最大損失：guarantor は atomic_revert。清算の失敗・換金不足・minProfit 未満はどれも取り消しで、失うのはガス代だけ。1 回と 1 日の上限は live/limits.yaml。
- 閉じ込め：利益は同じ取引で owner へ。CASH に無い通貨が残る取引は、送る係が送る前に止める。
- 確かめていないこと：相手より先に出せるか、3 チェーン分のデプロイ代が残高で足りるか、フォークでの再現（作り手の数字を写した）。
- 止め方：bots/<単位>/DISABLED か停止スイッチ。受領書の損益の合計がマイナスになったら止める。
- 次の回に見るもの：wiki の status/ai_live.json（デプロイ）と ai_live_sent.json（受領書の損益）。
