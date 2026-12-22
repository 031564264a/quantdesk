# fb_liq_morpho_bera を審査済みに載せた記録（12-23 03:00 paper-judge）

2026-12-23 03:00 paper-judge（Opus 5.6、作った役とは別の役）が Contract.sol（sha256:3268b799ff31d96636fa16e508323cf5a969ed3ab20394af1c8e18e0c1314928）を確かめた。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回。最後まで読んだ fb_liq_morpho_polygon の契約と diff を取り、違いは利益を別の通貨に替える段（_settle。売り残しがあれば取り消し）と、途中の段に Unsold の確かめが無いことだけ。liquidate・rescue は owner だけ、実行中の印（二重の実行は Busy）。返済に届かなければ SwapShort、minProfit 未満なら NotEnoughProfit で全体を取り消し。利益は同じ取引の中で owner へ。delegatecall・任意の宛先への自由な呼び出しなし。minProfit は利益の半分とガス代の 1.5 倍の大きい方。Morpho のコールバックは morpho と実行中の印、プールのコールバックはいま呼んでいるプールだけ。担保の売り残しは契約では取り消されないが、送る直前の確かめ（CASH 以外が増えたら送らない）で止まる。CASH の 3 通貨（WBERA・WETH・USDC.e）を判定役の側でも確かめた：status/rpc_answers/judge-20261223-0200-cash-bera.json。注意：02:00 の Berachain の残高は 0。

- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。次の回に status/ai_live.json・ai_live_sent.json で確かめる。
