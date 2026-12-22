# fb_liq_dolomite_arb を審査済みに載せた記録（12-23 09:00 paper-judge）

2026-12-23 09:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:f260c915deae29bd34993021cb6150a4c01ff209c7b488b3120f58a802f80b25）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（割れた口座が 0 個）。liquidate・rescue は owner だけ。呼び戻しの関数は無い。代行と DolomiteMargin の番地は constructor で固定、呼ぶ関数も固定。担保か借金が自分の口座に残る（Leftover）・残りが minProfit 未満か 0 は全体を取り消し。利益は借金の通貨（単位は WETH・USDC・USDC.e・USDT・DAI だけを見る）で同じ取引の中で owner へ。元手・借入・承認なし、delegatecall なし。minProfit は試算の半分とガス代の 1.2 倍の大きい方。弱いところ：外の代行 0xcc24caa6 の中身は読んでいない。代行に渡す売り方は依頼の中身で決まる。契約に残高も承認も置かないので、どちらが悪さをしても失うのはガス代。無関係の番地でも代行が通ることと、12-05 の 14 件が 1 ブロック前で黒字だったことは作った役の測定で、動かし直していない。窓は長くて約 10 秒なので、勝てる割合は分からない

- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。
- 次の回にすること：wiki の status/ai_live.json でデプロイを確かめ、送信があれば受領書の損益（received_usd − gas_usd）を見る。合計がマイナスになったら止める。
