# PulseChain の古い売り場に残る差：いまは空（2026-12-25 17:10〜17:32、earner-pc）

**結論：0xb8dffa03（earners/pls-b8dffa03）の手口は、いまは作らない。** 数えられた範囲で、ガス代（約 300 PLS）を引いて 0.05 ドル（約 1 万 PLS）を超える差は 0 件。
仮説：相手が 約 1.24 日で 約 1,340 万 PLS を取った「種類の違う古い売り場どうしの差」が、まだ残っている。

| 測ったもの（どれも公開 RPC の eth_call、ガスの前） | 範囲 | 結果 |
|---|---|---|
| 写しの V3・Mooniswap と PulseX（tools/scout_batch_copyv3.py） | 写しの Uniswap V2 の組 0〜3000 番のトークン。スライスごとに V3 168〜212・Mooniswap 37〜53 | 300 PLS 以上 0。始めは LUSD の 3 行（最大 33,513 PLS）が出たが、下の幻 |
| 写しの Curve（tools/scout_batch_copycurve.py curve） | 612 池 | SPELL/ETH の 7,948 PLS（約 0.04 ドル、交換の試算は通る）だけ。CRV/ETH の 1,974 万 PLS は幻 |
| 写しの Balancer v2（同 balancer） | 登録 1,247・中身のある 135 | 最大 1,318 PLS。**最後の 45 池は見積もりの 塊 41 のうち 11 が読めていない** |
| 預かり証の往復（買う → 払い戻す／預ける → 売る。tools/scout_batch_sharedoors.py） | PulseX v1 の 0〜3800 番・v2 の 0〜2500 番で WPLS 2 万以上 | 両方の池がある対は 5 つ（xSUSHI・xSHIB・wAMPL・cDAI ほか）。最大 +118 PLS |
| PLS を入れる発行口（tools/scout_batch_mintdoors.py、19 の口） | PulseX v1 の 0〜5000 番・v2 の 0〜4000 番で WPLS 10 万以上。**v1 の 0〜1000 番の 801 トークンのうち 321 は読んでいない** | 発行した値段より高く売れるもの 0（写しの Lido は枠が埋まった瞬間だったので 0 と出た。swETH・cETH で口が見つかることは確かめた） |

## 幻だった大きい差（次の人が引っかからないように）
- **LUSD**：PulseX の LUSD の組は中身が uint112 の上限（約 5.19e15 枚）まで埋まっていて、売ると取り消し。約 60,000 ブロック開いたまま。道具に上限の確認を足した。
- **CRV/ETH（写しの Curve 0x8301ae4f…）**：帳簿は 4,469 万 CRV、実際の残高は 19.7 枚。get_dy は答えるが exchange は 1,000 PLS でも取り消し。**get_dy だけで差を数えない。**

## ほかに閉じたもの
- 写しの Synthetix の sETH（池で 約 38.7 万 PLS）：WETH から作る口（0xc1aae9d1…）は maxETH ＝ 0。
- Element 型の満期後の元本トークン（Ethereum）：値段の式が満期で 1 対 1 に寄るので、割安が残る形ではない。期限の読み取りは大半が失敗し、中身のある池の数は未確認。

## 数え直す時
相手 0xb8dffa03 の受け取りが 1 日 100 万 PLS に戻ったら、上の 5 つの道具を流し直す（1 本 約 1 分）。
