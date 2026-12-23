# fb_liq_qidao_op を審査済みに載せた記録（12-23 11:00 paper-judge）

2026-12-23 11:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:f8913535adfcf85d644d240ec909e4e23bde6988a93dca6b1008c179e064b90c）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスは 0 回（49 回とも番号の一覧が読めず、まだ 1 度も見張れていない。11:00 に直した）。take・rescue は owner だけ。onMorphoFlashLoan は Morpho から実行中（active）だけ、uniswapV3SwapCallback はいま交換しているプール（curPool）からだけで、払うのは決めた通貨だけ。Morpho・WETH は constructor で固定。健全な金庫・買う量が合わない・担保が WETH に戻らない・返せない・利益が minProfit 未満か 0・MAI か担保が増えて残る、はどれも全体を取り消し。利益は WETH で同じ取引の中で owner へ。金庫への MAI の承認は清算の後に 0 へ戻す。MAI の端数（1e-15 枚まで）は 0xdEaD へ捨てる。delegatecall なし。minProfit は試算の半分とガス代の 1.5 倍の大きい方。弱いところ：金庫・MAI の売り場・ほどく相手の番地は依頼の中身で決まり、契約では固定していない（残高を置かないので、にせの番地でも失うのはガス代）。途中の経由の通貨が残っても契約は取り消さないが、送る直前の確かめ（CASH 以外が増えたら送らない）で止まる。6 件の再現（+0.003〜+0.248 WETH）は作った役の測定で、動かし直していない

- チェーン：Optimism。Optimism の残高は未確認（依頼 judge-20261223-1100-op-qidao）。先に、直した一覧の読みで errors が止まるかを見る。
- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。
- 次の回にすること：wiki の status/ai_live.json でデプロイを確かめ、送信があれば受領書の損益（received_usd − gas_usd）を見る。合計がマイナスになったら止める。
