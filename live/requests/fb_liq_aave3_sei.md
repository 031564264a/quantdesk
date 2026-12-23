# fb_liq_aave3_sei を審査済みに載せた記録（12-23 22:00 paper-judge）

2026-12-23 22:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:32f9054265635861aeba9019b553049661439a3a41c3edd35c5e3a09fffee7e2）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（92 回、機会 184＝同じ小口 2 人の繰り返しで、売り場の額が返済に届かない SwapShort と、道なし。errors 21）。最後まで読んだ fb_liq_aave3_xlayer との違いは呼び返し 3 つ（dragonswapV2・xeiV3・algebra。中身と守りは uniswapV3SwapCallback と同じ）だけ。liquidate・rescue は owner だけ、二重の実行は Busy。借りる先の呼び返しは決めた相手から、実行中だけ（executeOperation は自分が始めたものだけ）。プールの呼び返しは、いま呼んでいるプールから実行中だけ、決めた通貨だけ払う。返済に足りない・担保の売り残し・利益の替え残し・minProfit 未満は全体を取り消し。利益は同じ取引の中で owner へ。プールへの承認は 0 に戻す。delegatecall なし。minProfit は替えた後の通貨で、試算の半分とガス代の 1.5 倍の大きい方。弱いところ：売り場の番地は依頼の中身で決まる（契約に残高を置かないので、失うのはガス代）。この契約のために、関門の CALLBACKS に dragonswapV2SwapCallback・xeiV3SwapCallback を足した。閉じ込めの確認に使う debug_traceCall は中継で 3 回中 3 回動いた（依頼 earner-20261223-2055-sendcheck-sei。eth_simulateV1 は無い）。CASH の sei の symbol・decimals は作った役が公開 RPC で読んだもので、サーバーでの確かめは依頼 judge-20261223-2200-cash-sei の答え待ち。作った役の記録では残高 0.00064 SEI なので、入金があるまでデプロイされない。見込みは小さい（市場全体で 1 日 約 0.39 ドル、作った役の測定）

- チェーン：Sei。ガス代の残高が無い間はデプロイされない（入金はオーナーだけ）。
- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。
- 次の回にすること：wiki の status/ai_live.json が deposit_needed かデプロイ済みかを見る。送信があれば受領書の損益を見て、合計がマイナスになったら止める。
