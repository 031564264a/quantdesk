# fb_keeper_fxusd_eth を審査済みに載せた記録（12-23 19:00 paper-judge）

2026-12-23 19:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:b1ad403b93c539fb6b6c55e2ddf5dd97b935bb9eb6ea95a7f665d2d135243904）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（8 回、機会 0、errors 0）。rebalance・rescue は owner だけ、二重の実行は Busy。onMorphoFlashLoan は constructor で決めた Morpho から、実行中だけ。uniswapV3SwapCallback はいま呼んでいるプールから、実行中だけ、決めた通貨だけ払う。担保を受け取れない（開いていない）・売り残し・返済に足りない・minProfit 未満は全体を取り消し。利益は USDC（CASH にある）で同じ取引の中で owner へ。FxUSDBasePool への承認は 0 に戻す。delegatecall なし。低い水準の call は token の transfer・approve だけ。minProfit は試算の半分とガス代の 1.5 倍の大きい方で、届かなければ依頼を出さない。送信は非公開の口だけ（live/ai_live.py の PRIVATE）で、先に取られた分はふつうブロックに入らない。弱いところ：開いたのと同じブロックで取られることが多く、12-05 の 39 回のうち次のブロックまで黒字が残ったのは 6 回、今の上限（2 gwei・1 回 5 ドル）で送れるのはそのうち 2 つの窓（ガスの前 +487、+456→+157→+203 USDC）。これは作った役の再現で、動かし直していない。ふだんの日に開く分は 11〜148 fxUSD と小さく、ほぼ残らない。rebalance の minOut は 0 で、守りは最後の minProfit だけ。プールの番地は依頼の中身で決まる（契約に残高を置かない）。

- チェーン：Ethereum。
- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。デプロイの見積もりは、コードの大きさからの計算で約 106 万ガス（0.2 gwei で約 0.0002 ETH、0.3 ドル）。
- 次の回にすること：デプロイされたかと、Ethereum の残高（作った役の 18:33 の読みで 0.0029 ETH）を見る。送信があれば受領書の損益（received_usd − gas_usd）を見て、合計がマイナスになったら止める。
