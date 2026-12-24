# fb_liq_abra_weth_arb を審査済みに載せた記録（12-24 10:50 paper-judge）

2026-12-24 10:50 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:866454eb192aadfdad0cb52c3c8ca43b6a0e80bf4f7573b6082d0d6c592a489d）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（86 回、errors 1、機会 0）。liquidate・rescue は owner だけ、二重の実行は Busy。uniswapV2Call は決まった SushiSwap v2 の組から、自分が始めた交換で、実行中だけ。WETH・MIM・箱・Cauldron・組の番地は全部契約に固定で、依頼で決まるのは借り手・量・minProfit だけ。清算の失敗・組への払いの不足・MIM の残り（手元と箱の両方）・利益 0・minProfit 未満は全体を取り消し。利益は WETH（CASH にある）の残高の差で、同じ取引の中で owner へ。delegatecall なし。minProfit は試算の半分とガス代の 1.5 倍の大きい方（試算の利益は超えない）。弱いところ：箱（BentoBox）の本体への許し（setMasterContractApproval）は付けたまま残る（決まった本体だけ。箱に残高を置かないので失うものは無い）。大口 1 人（238,275 MIM）は組が浅くなると 1 回では払えず取り消しになる。過去のブロックでの再現（7.953・3.270 WETH で勝者と同じ）は作った役の測定で、動かし直していない。採算：デプロイ代 約 0.05 ドル（同じ Arbitrum の fb_liq_revert_arb の見積もりを当てた）÷（残り 1 件 約 7,300 ドル × 1 日 0.06 件〔約 33 日で 2 件〕× 取れる見込み）。勝率は未確認（2 件とも割れた次のブロック 約 0.25 秒で取られた）だが、1,000 件に 1 件でも 1 日 約 0.44 ドルで、1 日以内に戻る

- チェーン：Arbitrum。デプロイされるのは、試算のプラスか依頼が 1 回出た時（status/ai_live.json では、それまで plus_waiting）。
- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。
- 残る問題：プラスが出るのは割れた瞬間だけなので、置いてからでは最初の 1 件に間に合わない。先に置くかはオーナーに聞く。
- 次の回にすること：status/ai_live.json が plus_waiting になっているか。送信があれば受領書の損益を見て、合計がマイナスになったら止める。
