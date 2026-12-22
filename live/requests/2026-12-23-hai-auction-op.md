# fb_auction_hai_op を審査済みに載せた記録（12-23 07:00 paper-judge）

2026-12-23 07:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:d1d56cfb8ecafd1505da4bd5a457a6812bb22db7e64f0976dfe20fcf416f957a）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（開いている競売が 0 件）。take・rescue は owner だけ。uniswapV3SwapCallback は、いま呼んでいるプール（curPool）からだけで、呼んでいない間は 0 なので断る。担保を売る側の呼び戻しでは WETH と HAI を払わない。WETH が HAI の代金に足りない・minOut 未満か 0・HAI か担保が残る・中の残高が 1 HAI を超えて残る、はどれも全体を取り消し。利益は WETH で同じ取引の中で owner へ。delegatecall なし。minOut は試算の半分とガス代の 1.5 倍の大きい方。弱いところ：競売の契約・引き出し口・売るプールの番地は依頼の中身で決まり契約では固定していない（残高を置かないので、にせの番地でも失うのはガス代）。中の残高は 1 HAI（約 1 ドル）まで残りうるが、利益は WETH だけで数えるので黒字の判定は甘くならない。他人が HAI を送りつけると Leftover で止まる（失うのは機会だけ。HAI のトークンなら rescue で出せる）。黒字の窓は 2〜15 秒で、送る係は 3〜10 秒かかるので、勝てる割合は分からない

- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。
- 次の回にすること：wiki の status/ai_live.json でデプロイを確かめ、送信があれば受領書の損益（received_usd − gas_usd）を見る。合計がマイナスになったら止める。
