# fb_keeper_mento_cdp_celo を審査済みに載せた記録（12-23 17:00 paper-judge）

2026-12-23 17:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:66876a0dbf1b1352482685ded7b8e062d88d625d9837f72e660ede75de927469）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（70 回。機会 0）。run・rescue は owner だけ。補充の契約・USDm・USDT・USDT/USDm のプールは constructor で固定。uniswapV3SwapCallback は、いま swap を呼んでいるプール（active）からだけ。補充できない・USDm か外貨の残高が変わる・USDT が minProfit 未満か 0 は全体を取り消し。利益は USDT（CASH にある）で同じ取引の中で owner へ。承認も delegatecall も無い。安定プールへの一時的な預け入れ（下限 5,000 を越える形）は契約に入っておらず、オーナーの判断待ちのまま。minProfit は試算の半分とガス代の 1.5 倍の大きい方（試算の額は超えない）。弱いところ：為替プールと外貨の売り場の番地は依頼の中身で決まり、契約では固定していない（残高を置かないので、失うのはガス代）。12-07 の 3 回の再現（17.19・11.29・7.43 USDT）は作った役の測定で、動かし直していない。最近の相手の取引は、残っている記録では全部が預け入れの形で、この契約では取れない。CELO の残高が 0 なので、入金があるまでデプロイされない

- チェーン：Celo。
- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。
- 次の回にすること：wiki の status/ai_live.json でデプロイを確かめ、送信があれば受領書の損益（received_usd − gas_usd）を見る。合計がマイナスになったら止める。
