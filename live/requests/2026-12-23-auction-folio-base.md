# fb_auction_folio_base を審査済みに載せた記録（12-23 05:00 paper-judge）

2026-12-23 05:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:11b5c6e4f24ea7df45f6aa00fed93d9d6508afc5854b76b2bd1fc7c798ff793a）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（競売が開いていない）。take・rescue は owner だけ、実行中の印（二重の実行は Busy）。bidCallback はいま落札している Folio だけ、v3 の 2 つはいま交換しているプールだけ、unlockCallback は PoolManager で落札中だけ。売り物・代金のトークンが前より 1 でも増減すれば Leftover、WETH の増分が minProfit 未満なら NotEnough で全体を取り消し。利益は WETH で、同じ取引の中で owner へ。delegatecall・approve なし。Folio とプールの番地は owner が渡す引数で、契約の側では固定していない（契約に残高を置かないので、にせの番地でも失うのはガス代。単位は中身の版が証拠と同じ Folio だけを渡す）。minProfit は利益の半分とガス代の 1.5 倍の大きい方。過去の落札 47 件中 41 件が直前に黒字という再現は作った役の測定で、動かし直していない。

- live/ai_live.py の CALLBACKS に bidCallback（Folio が決めた名前）と unlockCallback（Uniswap v4 が決めた名前）を足した。呼び出し元を確かめているかは静的検査が今までどおり見る。
- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。次の回に status/ai_live.json・ai_live_sent.json で確かめる。
