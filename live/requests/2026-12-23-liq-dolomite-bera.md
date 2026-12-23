# fb_liq_dolomite_bera を審査済みに載せた記録（12-23 10:00 paper-judge）

2026-12-23 10:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:8e8ca34505fff303b571be13ee51742ad2f8f0655d218714204479ef15f8661a）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（23 回、清算できる口座が 0 個）。liquidate・rescue は owner だけ。exchange は DolomiteMargin から、清算の途中（busy）だけ。uniswapV3SwapCallback は、いま交換しているプール（pool）からだけ。margin と代行の番地は constructor で固定、呼ぶ関数も固定。売った額が minOut 未満・プールで売り切れない・担保が自分の口座に残る（Leftover）・owner に届く量が minProfit 未満か 0 は、どれも全体を取り消し。利益は同じ取引の中で owner へ。単位が選ぶ借金は WBERA・WETH・USDC.e か、最後に USDC.e へ替える HONEY・USD₮0 だけ。元手・借入なし、delegatecall なし。margin への承認は売って得た量だけ。minProfit は試算の半分とガス代の 1.2 倍の大きい方。弱いところ：外の代行 0x8564f36e の中身は読んでいない。売り場のプールの番地は依頼の中身で決まり、契約では固定していない。残高を置かないので、どちらが悪さをしても失うのはガス代。取られる 40 秒〜16 分前に黒字だった再現（+149〜+303 ドル）は作った役の測定で、動かし直していない。浅く割れた口座は許された人だけが先に取れるので、勝てる割合は分からない

- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- 送る係の静的検査は、`exchange` の名前を知らないので止めていた。呼び出し元を確かめていることを契約で読み、CALLBACKS に足した（呼び出し元の確かめが無い契約は、今までどおり止まる）。
- デプロイと送信は live/ai_live.py だけが行う。ガス代は、07:58 にブリッジした BERA（見積もり 4.47 BERA。今の残高は未確認）を使う。
- 次の回にすること：wiki の status/ai_live.json でデプロイを確かめ、送信があれば受領書の損益（received_usd − gas_usd）を見る。合計がマイナスになったら止める。
