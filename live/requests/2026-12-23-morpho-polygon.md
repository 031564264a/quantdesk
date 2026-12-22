# fb_liq_morpho_polygon を審査済みに載せた記録（12-23 03:00 paper-judge）

2026-12-23 03:00 paper-judge（Opus 5.6、作った役とは別の役）が Contract.sol（sha256:a67ed66c37c02a826d4d2af729b8e3a00a0c70500d6b2243131675683c9b148c）を確かめた。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回。最後まで読んだ。liquidate・rescue は owner だけ、実行中の印（二重の実行は Busy）。返済に届かなければ SwapShort、minProfit 未満なら NotEnoughProfit で全体を取り消し。利益は同じ取引の中で owner へ。delegatecall・任意の宛先への自由な呼び出しなし。minProfit は利益の半分とガス代の 1.5 倍の大きい方。Morpho のコールバックは morpho と実行中の印、プールのコールバックはいま呼んでいるプールだけ。どの段でも売り残しがあれば Unsold で取り消し。利益の通貨（USDC・USDC.e・USDT0・WETH・WPOL）は全部 CASH にある。作り手の記録：過去の 15 点のうち 13 点でプラス 0.19〜9.22 USDC（判定役は動かし直していない）。

- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。次の回に status/ai_live.json・ai_live_sent.json で確かめる。
