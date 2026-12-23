# fb_liq_aave4_op を審査済みに載せた記録（12-23 14:00 paper-judge）

2026-12-23 14:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:65b6a8bb3a5f75bcdbccb61029dd1b9910eade900ff003a47897b14545d34f3b）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper はまだ 1 回も成績に出ていない（13:38 版）。liquidate・rescue は owner だけ。担保と借入のトークンは引数でなく Spoke に番号で聞く。onMorphoFlashLoan は Morpho、executeOperation は Aave v3、unlockCallback は Uniswap v4 の PoolManager（どれも constructor で固定）から実行中（active）だけで、Aave v3 は始めた人が自分かも見る。uniswapV3SwapCallback はいま交換しているプール（curPool）からだけ。Uniswap v4 は hooks 0 のプールだけ。清算の失敗・返せない・利益が minProfit 未満は全体を取り消し。道の最後は借入の通貨でなければ取り消し。delegatecall なし。minProfit は試算の半分とガス代の 1.5 倍の大きい方。どの段でも売り残しがあれば取り消し（Unsold）。利益は借入の通貨（単位が選ぶのは USDC・USDT・WETH で、どれも CASH にある）で同じ取引の中で owner へ。native は WETH に包む。Spoke・Curve への承認は使うたびに 0 へ戻す。弱いところ：売り場の番地は依頼の中身で決まり、契約では固定していない（残高を置かないので、失うのはガス代）。receive() はだれからの native も受け取る（rescue で戻せる）。12-05 の 66 件中 52 件で利益（中央 41 ドル、ガスの前）は作った役の測定で、動かし直していない

- チェーン：Optimism。
- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。
- 次の回にすること：wiki の status/ai_live.json でデプロイを確かめ、送信があれば受領書の損益（received_usd − gas_usd）を見る。合計がマイナスになったら止める。
