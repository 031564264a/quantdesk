# fb_liq_morphopre_base を審査済みに載せた記録（12-23 17:00 paper-judge）

2026-12-23 17:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:f8a7e5c739d0c2fdd10bd7083c222f99cf5a1a0d5dc9fa32cb6ede7085d4c7cb）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（10 回、見張り 0 人）。liquidate・rescue は owner だけ。相手は constructor で決めた公式の工場が作った契約だけ（isPreLiquidation）。onPreLiquidate は、いま清算している相手（curPre）からだけ。uniswapV3SwapCallback は、いま使っているプール（curPool）からだけで、払うのは決めた通貨だけ。返す額はその場の上限に切り下げる。売り残し・返済に足りない・利益が minProfit 未満は全体を取り消し。利益は借入の通貨（この単位の 5 市場は USDC、CASH にある）で同じ取引の中で owner へ。相手への承認は 0 へ戻す。delegatecall なし。minProfit は試算の半分とガス代の 1.5 倍の大きい方（試算の利益は超えない）。弱いところ：契約だけを見ると minProfit 0 なら利益 0 でも通る（単位は 1 以上を渡す）。売り場の番地は依頼の中身で決まり、契約では固定していない（残高を置かないので、失うのはガス代）。この契約のために、関門の CALLBACKS に onPreLiquidate（Morpho が必ず呼び返す名前）を足した。呼び出し元の確かめは静的検査が求める。12-05 の再現（1 ブロック前で 14 人中 10 人が黒字・合計 +46.38 ドル、ガスの前）は作った役の測定で、動かし直していない。黒字の窓は最後の 1 ブロックほどで、取り合いに負ける見込みが高い

- チェーン：Base。
- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。
- 次の回にすること：wiki の status/ai_live.json でデプロイを確かめ、送信があれば受領書の損益（received_usd − gas_usd）を見る。合計がマイナスになったら止める。
