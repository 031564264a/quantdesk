# fb_liq_morpho_plume を審査済みに載せた記録（12-23 22:00 paper-judge）

2026-12-23 22:00 paper-judge（Opus 5.6、作った役とは別の役）が live/Contract.sol を最後まで読んだ（sha256:a748e1df269da3a3e85a9cd1c56f2f442ed796f3f97d9831d9292f93e62393a6）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。サーバーの paper のプラスはまだ 0 回（32 回、機会 0、errors 0）。liquidate・rescue は owner だけ、二重の実行は Busy。onMorphoLiquidate は Morpho から実行中だけ、プールの呼び返し 2 つは、いま呼んでいるプールから実行中だけ、決めた通貨だけ払う。返済に足りない・担保や借入の通貨の売り残し・minProfit 未満は全体を取り消し。利益は同じ取引で WPLUME（ラップした native）に替えて owner へ。Nest の換金（instantRedeem）への承認は使う額だけで、終わりに 0 に戻す。delegatecall なし。minProfit は試算の半分とガス代の 1.5 倍の大きい方。弱いところ：売り場と換金の番地は依頼の中身で決まる（契約に残高を置かないので、失うのはガス代）。WPLUME の値段は native（PLUME）の値段で数えるようにした（WRAPPED_NATIVE）。CASH の symbol・decimals、閉じ込めの確認が中継で動くか、残高は依頼 judge-20261223-2200-cash-plume の答え待ち（動かなければ送らない側に倒れる）。相手の 1 つ前のブロックの再現（3.67・1.10・0.077 ドル、ガスの前）は作った役の測定で、動かし直していない。30 秒ごとの見張りで届くのは 10 件中 1〜3 件の見込み

- チェーン：Plume。ガス代の残高が無い間はデプロイされない（入金はオーナーだけ）。
- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。1 回・1 日の上限は live/limits.yaml のまま。
- デプロイと送信は live/ai_live.py だけが行う。
- 次の回にすること：wiki の status/ai_live.json が deposit_needed かデプロイ済みかを見る。送信があれば受領書の損益を見て、合計がマイナスになったら止める。
