# fb_keeper_enosys_flr を審査済みに載せた記録（12-23 07:00 paper-judge）

2026-12-23 07:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:4d73806a0c40c27acb89a4f8ac3cd504045869883c1ec1ebce55e2a4ea1e3b85）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（割れた Trove が 0 個）。liquidate・rescue は owner だけ。清算できる市場 4 つと売るプール 5 つは constructor で固定。algebraSwapCallback・enosysdexV3SwapCallback は、いま呼んでいるプール（curPool）からだけで、払うのは決めたトークンだけ。売れ残り（NotAllSold）・minOut 未満か 0（NotEnough）は全体を取り消し。元手も借入も無く、報酬は同じ取引で全部 WFLR にして owner へ。delegatecall なし。minOut は試算の半分とガス代の 1.5 倍の大きい方。constructor の番地がその市場・プールかは作った役の確認で、読み直していない（違えば試算が取り消しになり送らない）。Flare の残高が 0 なので、オーナーが FLR を入れるまでデプロイされない。大半は値段の更新と同じブロックで取られるので、勝てる割合は分からない

- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。
- 次の回にすること：wiki の status/ai_live.json でデプロイを確かめ、送信があれば受領書の損益（received_usd − gas_usd）を見る。合計がマイナスになったら止める。
