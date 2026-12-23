# fb_liq_qidao_base を審査済みに載せた記録（12-23 11:00 paper-judge）

2026-12-23 11:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:40c951387e5c6121a94384947ad2f6d47549ca6fc1a5c629fee3d300340988c6）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（75 回、割れた金庫が 0 個）。take・rescue は owner だけ。onMorphoFlashLoan は Morpho から実行中（active）だけ、uniswapV3SwapCallback はいま交換しているプール（curPool）からだけで、払うのは決めた通貨だけ。Morpho・USDC・MAI・MAI の売り場は constructor で固定。清算が 1 回もできない・返せない・利益が minProfit 未満か 0・MAI か担保かほどいた通貨が増えて残る、はどれも全体を取り消し。売りの道の最後は USDC でなければ取り消し。利益は USDC で同じ取引の中で owner へ。金庫への MAI の承認は清算の後に 0 へ戻す。delegatecall なし。minProfit は試算の半分とガス代の 1.5 倍の大きい方。弱いところ：金庫と担保の売り場の番地は依頼の中身で決まり、契約では固定していない（残高を置かないので、にせの番地でも失うのはガス代）。途中の経由の通貨が残っても契約は取り消さないが、送る直前の確かめ（CASH 以外が増えたら送らない）で止まる。約 90 秒前から黒字だった再現（1 件、+5.51〜+80.20 ドル）は作った役の測定で、動かし直していない

- チェーン：Base。ガスは約 260 万（3 回・3 か所。作った役の測定）。
- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。
- 次の回にすること：wiki の status/ai_live.json でデプロイを確かめ、送信があれば受領書の損益（received_usd − gas_usd）を見る。合計がマイナスになったら止める。
