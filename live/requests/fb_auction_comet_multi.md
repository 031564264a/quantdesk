# fb_auction_comet_multi を審査済みに載せた記録（12-23 15:00 paper-judge）

2026-12-23 15:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:7021f75341588e7bcb65d4b320991e422fe69cac2787af24efec580ff8891d93）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（40 回、在庫は 5 チェーンとも塵だけ）。buy・rescue は owner だけ。executeOperation は Aave v3（constructor で固定）から実行中（active）だけで、始めた人が自分かも見る。uniswapV3SwapCallback・algebraSwapCallback・pancakeV3SwapCallback はいま交換しているプール（curPool）から実行中だけで、払うのは決めた通貨だけ。返せない・売り残しがある（Unsold）・利益が minProfit 未満は全体を取り消し。道の最後は base の通貨でなければ取り消し。delegatecall なし。minProfit は試算の半分とガス代の 1.5 倍の大きい方（試算の利益は超えない）。利益は base（単位が選ぶのは USDC・USDT・WETH）で同じ取引の中で owner へ。Comet・Curve への承認は使うたびに 0 へ戻す。native は WETH に包む。弱いところ：Comet と売り場の番地は依頼の中身で決まり、契約では固定していない（残高を置かないので、失うのはガス代）。receive() はだれからの native も受け取る。静的検査と手元のチェーン（anvil）のテストは通った。12-05 の再現（作った役の測定）は動かし直していない。Base の大口は 0.4〜1 秒の競りで、負ける見込み。Arbitrum の一番大きい機会は 1 回の上限 2 ドルで送られない見込み（P174）

- チェーン：Optimism・Arbitrum・Base・Polygon・Ethereum。
- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。
- 次の回にすること：wiki の status/ai_live.json でデプロイを確かめ、送信があれば受領書の損益（received_usd − gas_usd）を見る。合計がマイナスになったら止める。
