# fb_liq_aave2_loop_poly を審査済みに載せた記録（12-23 14:00 paper-judge）

2026-12-23 14:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:bbc1bdbe73ac456196e073d64ae76c3496cce2a5bcdd31077a1fac332d766fec）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（62 回、割れそうな借り手 0 人、さかのぼりの途中）。確かめ済みの fb_liq_aave2_curve_poly の契約との差（Curve の道の向き・Aave v2 からの引き出し）も 1 行ずつ見た。liquidate・rescue は owner だけ。フラッシュローンのコールバックは Morpho・Balancer の Vault・Aave v3（どれも constructor で固定）から実行中（active）だけで、Aave v3 は始めた人が自分かも見る。uniswapV3SwapCallback はいま交換しているプール（curPool）からだけ。引き出し（種類 60）は清算するプールだけで、受け取りは自分。清算の失敗・返せない・利益が minProfit 未満は全体を取り消し。道の最後は借入の通貨でなければ取り消し。delegatecall なし。minProfit は試算の半分とガス代の 1.5 倍の大きい方。利益は借入の通貨で同じ取引の中で owner へ（CASH に無い通貨なら送る直前の確かめで止まる）。売り場への承認は売るたびに 0 へ戻す。弱いところ：売り場の番地は依頼の中身で決まり、契約では固定していない（残高を置かないので、失うのはガス代）。途中の通貨の残りは契約では取り消さず、送る直前の確かめで止まる。預かり証（amUSDC・amWETH など）の丸めで 1 単位残ると、その確かめが黒字の依頼も止める（P170）。再現（4 件で 22.6 → 69.5 USDC.e、ガスの前）は作った役の測定で、動かし直していない

- チェーン：Polygon。
- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。
- 次の回にすること：wiki の status/ai_live.json でデプロイを確かめ、送信があれば受領書の損益（received_usd − gas_usd）を見る。合計がマイナスになったら止める。
