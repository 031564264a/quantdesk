# fb_liq_aave2_curve_poly を審査済みに載せた記録（12-23 13:00 paper-judge）

2026-12-23 13:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:3514d9a523d0d9b9abffedc67ace48546b1fd9000c7578f87572a8d1e38abd81）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（50 回、清算できる借り手 0 人、さかのぼりの途中）。liquidate・rescue は owner だけ。フラッシュローンのコールバックは Morpho・Balancer の Vault・Aave v3（どれも constructor で固定）から実行中（active）だけで、Aave v3 は始めた人が自分かも見る。uniswapV3SwapCallback はいま交換しているプール（curPool）からだけ。清算の失敗・返せない・利益が minProfit 未満は全体を取り消し。道の最後は借入の通貨でなければ取り消し。利益は借入の通貨（単位が選ぶのは USDC.e・USDT・DAI で、どれも CASH にある）で同じ取引の中で owner へ。売り場への承認は売るたびに 0 へ戻す。delegatecall なし。minProfit は試算の半分とガス代の 1.5 倍の大きい方。弱いところ：売り場の番地は依頼の中身で決まり、契約では固定していない（残高を置かないので、失うのはガス代）。途中の通貨の残りは契約では取り消さず、送る直前の確かめで止まる。預かり証（amWBTC・amWETH）の丸めで 1 単位残ると、その確かめが黒字の依頼も止める（P170）。12-05 の 3 件の再現（+9,018〜+21,715 ドル）は作った役の測定で、動かし直していない

- チェーン：Polygon。
- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。
- 次の回にすること：wiki の status/ai_live.json でデプロイを確かめ、送信があれば受領書の損益（received_usd − gas_usd）を見る。合計がマイナスになったら止める。
