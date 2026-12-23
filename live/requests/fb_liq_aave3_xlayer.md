# fb_liq_aave3_xlayer を審査済みに載せた記録（12-23 22:00 paper-judge）

2026-12-23 22:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:fabc37b868b2ead43c3908eaf251205c93ddd0d56faf846d556b9608b5dfffad）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（244 回、機会 0、errors 0）。liquidate・rescue は owner だけ、二重の実行は Busy。借りる先の呼び返しは決めた相手から、実行中だけ（executeOperation は自分が始めたものだけ）。プールの呼び返しは、いま呼んでいるプールから実行中だけ、決めた通貨だけ払う。返済に足りない・担保の売り残し・利益の替え残し・minProfit 未満は全体を取り消し。利益は同じ取引の中で owner へ。プールへの承認は 0 に戻す。delegatecall なし。minProfit は替えた後の通貨で、試算の半分とガス代の 1.5 倍の大きい方。弱いところ：売り場の番地は依頼の中身で決まる（契約に残高を置かないので、失うのはガス代）。利益は USDC にして受け取る。CASH の okb（WOKB 18 桁・USDC 6 桁）の symbol・decimals と、閉じ込めの確認の読み取り（eth_simulateV1・debug_traceCall・eth_createAccessList）が中継で動くことを依頼 judge-20261223-2000-okb-cash の答えで確かめた。X Layer の残高は 0（同じ答え）なので、入金があるまでデプロイされない

- チェーン：X Layer（okb）。ガス代の残高が無い間はデプロイされない（入金はオーナーだけ）。
- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。
- 次の回にすること：wiki の status/ai_live.json が deposit_needed かデプロイ済みかを見る。送信があれば受領書の損益を見て、合計がマイナスになったら止める。
