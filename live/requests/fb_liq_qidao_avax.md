# fb_liq_qidao_avax を審査済みに載せた記録（12-23 16:00 paper-judge）

2026-12-23 16:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:1a62e479e667fcc637214a1d6fa8739cab45fd720efc4840e57cd18258c0d54e）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（28 回。機会 624 は担保がほぼ空の金庫で全部取り消し、15:36 に作り手が見ないように直した）。take・rescue は owner だけ。receiveFlashLoan は Balancer（constructor で固定）から実行中（active）だけで、借りた通貨が WAVAX かも見る。交換のコールバックは無い（v2 型のプールに先に払う）。清算できない・返せない・利益が minProfit 未満か 0・MAI か担保が増えて残る、はどれも全体を取り消し。道の最後は WAVAX でなければ取り消し。利益は WAVAX（CASH にある）で同じ取引の中で owner へ。金庫への MAI の承認は 0 へ戻す。delegatecall なし。minProfit は試算の半分とガス代の 1.5 倍の大きい方（試算の利益は超えない）。弱いところ：金庫・MAI のプール・担保をほどく先の番地は依頼の中身で決まり、契約では固定していない（残高を置かないので、失うのはガス代）。買いすぎた MAI は 1e-15 枚まで捨てる。12-05 の 3 件の再現は作った役の測定で、動かし直していない。その時のガス価格では、上限 230 gwei を超えて送れない時間が多い

- チェーン：Avalanche。
- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。
- 次の回にすること：wiki の status/ai_live.json でデプロイを確かめ、送信があれば受領書の損益（received_usd − gas_usd）を見る。合計がマイナスになったら止める。
