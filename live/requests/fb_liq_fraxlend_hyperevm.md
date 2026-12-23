# fb_liq_fraxlend_hyperevm を審査済みに載せた記録（12-23 17:00 paper-judge）

2026-12-23 17:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:5ac0bf168dd3bcb899827b9f99e47fba8af15c5db82aeb52d6516d222de0643e）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（19 回、借り手の一覧はまだ 0 人）。take・rescue は owner だけ。onMorphoFlashLoan は constructor で決めた貸し手から、実行中（active）だけ。uniswapV3SwapCallback は、いま使っているプール（pool）から実行中だけで、払うのは決めた通貨だけ。清算の失敗・返済に足りない・途中までしか売れない・借入の通貨か担保が増えて残る・利益が minProfit 未満か 0 は全体を取り消し。利益は USDC（CASH にある）に替えて同じ取引の中で owner へ。清算の契約・Curve への承認は 0 へ戻す。delegatecall なし。minProfit は見込みの半分とガス代の 1.5 倍の大きい方（見込みは超えない）。弱いところ：清算の契約と売り場の番地は依頼の中身で決まり、契約では固定していない（残高を置かないので、失うのはガス代）。Curve の最低受け取りは 0 で、守りは最後の minProfit だけ。証拠 2 件の再現（+45.57・+1.95 USDC、ガスの前）は作った役の測定で、動かし直していない。大きい方の勝者は 423 gwei を払っていて、上限 50 gwei では同じ値段を出せない

- チェーン：HyperEVM。
- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。
- 次の回にすること：wiki の status/ai_live.json でデプロイを確かめ、送信があれば受領書の損益（received_usd − gas_usd）を見る。合計がマイナスになったら止める。
