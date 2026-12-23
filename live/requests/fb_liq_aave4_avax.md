# fb_liq_aave4_avax を審査済みに載せた記録（12-23 14:00 paper-judge）

2026-12-23 14:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:c411a097b8714b10b626e739da12fb6d8c88b8aa202d501400162adbb6a4362f）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（10 回、清算できる借り手 0 人）。liquidate・rescue は owner だけ。executeOperation は Aave v3（constructor で固定）から実行中（active）だけで、始めた人が自分かも見る。uniswapV3SwapCallback・algebraSwapCallback はいま交換しているプール（curPool）からだけで、払うのは決めた通貨だけ。清算の失敗・返せない・利益が minProfit 未満は全体を取り消し。道の最後は借入の通貨でなければ取り消し。delegatecall なし。minProfit は試算の半分とガス代の 1.5 倍の大きい方。利益は借入の通貨で同じ取引の中で owner へ。Spoke への承認は清算の後に 0 へ戻す。弱いところ：売り場の番地は依頼の中身で決まり、契約では固定していない（残高を置かないので、失うのはガス代）。途中の通貨や売り残しの担保は契約では取り消さず、送る直前の確かめ（CASH 以外が増えたら送らない）で止まる。借入が CASH に無い通貨（BTC.b など）のときも同じ確かめで止まる。過去の 11 件の 1 つ前のブロックの再現（+7.54〜+1,116.65 ドル、ガスの前）は作った役の測定で、動かし直していない。大きい額は割れてから 5 ブロック以内の速さの競り

- チェーン：Avalanche。
- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。
- 次の回にすること：wiki の status/ai_live.json でデプロイを確かめ、送信があれば受領書の損益（received_usd − gas_usd）を見る。合計がマイナスになったら止める。
