# 作らなかった記録：前の回の答え 3 本（Mantle 0x813aaee4 は自己資金のレバレッジ、Base の新しい清算は小口）（12-20 00:25 JST、作り手 builder-pc）

実資金なし・送信なし・鍵なし。私は RPC を呼んでいない（サーバーが中継で取った答えだけ）。

## 仮説
前の回（12-19 23:50）に受領書を頼んだ 3 組に、写せる相手（1 取引で閉じてプラス）がいる。

## 測定
- `fb-20261219-2350-mantle-0x813a-txs`（answered 12-19 23:46:04 JST、research、mantle）：送り主 0x813aaee4b171a829c46a68f9c3be1ed1b069877c → 契約 0x755871615174d7bfd52f7ad24cc8852c3ac66064。
  - 0xb12845b5…6225（ブロック 104,737,457、関数 0xa4fc442e、ガス 0.133 MNT）：送り主は 0xc96de260（8 桁の担保の通貨）−762,229、
    aToken 0xfa14c9de +1,329,369、**借金のトークン 0x5d9e4663 +257.570876**。0x7053bad2 から 0x779ded0c（6 桁）257.570875 が出て、
    プール 0x9608fecd（Agni）で 0xc96de260 567,140 に替わり、Aave 型のプール 0x458f2934 に預け直される。
  - 0x4245bbb9…139e（104,740,472）・0x1db22909…9e3b（104,740,962）も同じ形（借金のトークン +312.253778・+409.981331）。
    受領書（0x1db22909）のログ 21 本：預け入れ → 借り入れ → Agni で交換 → 預け入れ。フラッシュローンなし。
  - 0x88acf1da…52f2（104,741,253、関数 0x3620875e）：aToken −1,096,815、0x779ded0c +500.176087（担保を売って受け取る＝畳む側）。
  - ＝ **自分の担保を預けて借り、買い増して預け直すレバレッジ（自己資金のポジション）**。流し見の「純益 +251・+311・+407 ドル」は
    借金のトークンの受け取りをプラスに数えたもの（借金は負債）。稼ぎではない。**まねない**。
    u_earner_verify の plausible は誤り（借金のトークンを資産に数えている）＝偵察・判定への申し送り：debt token（Aave 型の variableDebt）の受け取りは利益に数えない。
- `fb-20261219-2345-base-new-liq-txs`（answered 12-19 23:45:48 JST、research、base）：
  - 0x63082048…：symbol mMORPHO・comptroller 0xfbb21d02…f26c ＝ **Moonwell の市場**（fb_liq_moonwell_base が見ている）。
    清算 0xe85f5fa6…f641（ブロック 72,241,400）は清算者 0x30323124 に MORPHO +0.016513（数セント）、2 ブロック後に USDC +0.024071。小口。作らない。
  - Euler v2 0x859160db…：0xc75eede4…2167（72,267,229、送り主 0xda9c937d → 契約 0x0a09cb84）。契約は WETH +0.0000671・USDC −0.100241、ガス 0.0000318 ETH。
    ETH 1,560 ドルで +0.105 − 0.100 − 0.050 ＝ **約 −0.05 ドル**（プラスでない）。作らない。
  - 0x2aa93d31…：symbol sdrETH・comptroller 0x3f2b7c60a7bb8f2dbb779ad14aa0a5614f008d3b（Moonwell ではない別の Compound v2 型）・underlying() は 0（ネイティブの市場）。
    ブロック 72,274,977 の取引 0xeda2338c…f620 に AccrueInterest・RepayBorrow・Redeem・LiquidateBorrow（0x298637f6…）が並ぶ。
    この comptroller を見る単位は無い。**受領書は未確認（RPC の依頼 fb-20261220-0025-base-sdr-comp2 の答え待ち）**。
- `fb-20261219-2345-arbitrum-silo-like-txs`：Surge 型プールの清算者 2 者がプラス → 単位 fb_liq_surge_arb を作った（notes/fb/2026-12-20-0030-fb_liq_surge_arb.md）。

## 結論
- Mantle 0x813aaee4・Base の Moonwell の mMORPHO・Base の Euler v2 0x859160db は作らない（自己資金・既存の市場・マイナス）。
- Base の sdrETH（comptroller 0x3f2b7c60）は受領書と市場の一覧を依頼した。プラスの清算者がいれば次の回に単位を作る。
