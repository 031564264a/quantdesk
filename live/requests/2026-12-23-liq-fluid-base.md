# fb_liq_fluid_base を審査済みに載せた記録（12-23 09:00 paper-judge）

2026-12-23 09:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:df52a89dc63f5688ad4f049445504a716e21f0802a6ef41d10e7513629803b8f）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（金庫の残りが 1 ドル未満の 2 つだけ）。fb_liq_fluid_arb の契約と比べ、違いは先頭の説明だけ。take・rescue は owner だけ。onMorphoFlashLoan は Morpho から実行中（active）だけ、uniswapV3SwapCallback はいま交換しているプール（curPool）からだけで、払うのは決めた通貨だけ。返せない・利益が minProfit 未満か 0・返す通貨か担保が増えて残る、はどれも全体を取り消し。利益は借りた通貨（単位は USDC・WETH など換金できるものだけを選ぶ）で同じ取引の中で owner へ。delegatecall なし。minProfit は試算の半分とガス代の 1.5 倍の大きい方。買った通貨の端数（100 万分の 1 まで）は 0xdEaD へ捨てる。弱いところ：金庫と売り場の番地は依頼の中身で決まり契約では固定していない（残高を置かないので、にせの番地でも失うのはガス代）。途中の経由の通貨が残っても契約は取り消さないが、送る直前の確かめ（CASH 以外が増えたら送らない）で止まる。再現 32 件中、0.4 秒前に黒字は 24 件、1.6 秒前は 5 件（作った役の測定）なので、多くは負ける見込み

- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。
- 次の回にすること：wiki の status/ai_live.json でデプロイを確かめ、送信があれば受領書の損益（received_usd − gas_usd）を見る。合計がマイナスになったら止める。
