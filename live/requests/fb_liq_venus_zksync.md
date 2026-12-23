# fb_liq_venus_zksync を審査済みに載せた記録（12-23 21:00 paper-judge）

2026-12-23 21:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:1eea469826214a42390cbf2b258e52d0364d035b99f13ab38764722be455c4dc）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（199 回、機会 0、errors 19）。liquidate・rescue は owner だけ、二重の実行は Busy。pancakeV3FlashCallback・uniswapV3FlashCallback はいま借りているプールから、実行中だけ。pancakeV3SwapCallback・uniswapV3SwapCallback はいま呼んでいるプールから、実行中だけ、決めた通貨だけ払う。vToken が決めた Comptroller のものかを確かめる。清算・redeem の失敗（番号が 0 でない）・返済に足りない・minProfit 未満は全体を取り消し。利益は借入の通貨で同じ取引の中で owner へ。vToken への承認は 0 に戻す。delegatecall なし。minProfit は試算の半分とガス代の 1.5 倍の大きい方。弱いところ：担保や途中の通貨の売り残しは契約では確かめていない（送る直前の閉じ込めの確認が止める。この確認に使う読み取りは zkSync で 6 回中 6 回通ったと稼ぎ手が記録。本物の依頼ではまだ動いていない）。プールの番地は依頼の中身で決まる（契約に残高を置かないので、失うのはガス代）。12-03 からは割れた次のブロックで取られていて、ふだんの機会は 0。過去 2 件の再現（+257.86 USDC.e・+31.93 USDT、ガスの前、先を越されなければの額）は作った役の測定で、動かし直していない

- チェーン：zkSync Era。KMS のアドレスの残高は 0 なので、入金があるまでデプロイされない（入金はオーナーだけ）。
- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。
- 一緒に変えたもの：live/ai_live.py の CALLBACKS に pancakeV3FlashCallback を足した（呼び出し元の確かめは静的検査が今までどおり求める）。
- 次の回にすること：wiki の status/ai_live.json が deposit_needed になっているか。送信があれば受領書の損益を見て、合計がマイナスになったら止める。
