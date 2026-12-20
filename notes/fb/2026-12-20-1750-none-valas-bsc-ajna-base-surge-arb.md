# 作らなかった記録：BSC の Valas（0xe29a55a6）・Base の Ajna（0x36e95edb）・Arbitrum の Surge A53（0xf8f68e37）

（2026-12-20 17:50 JST、builder-pc。数字はサーバーが中継の research レーンで読んだ RPC の答え）

## 1. BSC の Aave 型プール 0xe29a55a6aeff5c8b1beede5bcf2f0cb3af8f91f5（markets.json の aave_auto_bsc_0xe29a55、net_pos 18,711 ドル）
- 仮説：24 時間に清算 3 件・3 件とも >300s（遅い）・net 2,429〜10,854 ドル・単位なし＝遅くても取れる大口なら fb_liq_aavefork_bsc_cb06 の写しで取れる。
- 測定（答え fb-20261220-1730-bsc-e29a55-liqs、17:46 の wiki）：
  - プールは **Valas Finance（Aave v2 型）**：ADDRESSES_PROVIDER() は取り消し・FLASHLOAN_PREMIUM_TOTAL() = 9・getReserveData(WBNB) の aToken 0xb11a912c… の symbol は「valBNB」（name「Valas BNB」）。実装 0x20080d97…。reserves 10。
  - 清算のログ（140,346,838〜最新）は証拠の 3 件だけ（ブロック 140352817・824・838、借り手 0xdc6e5d08…、担保・借金とも WBNB、receiveAToken = true）。
  - 受領書：3 件とも valBNB を受け取り（借り手から 505.0・252.5・113.0 valBNB）、一部だけ引き出して返し、残りを Uniswap v4 の PoolManager 0x28e2ea09… に流している。
    0xf53b7de5…（0x953c1ba7…）は valBNB 24.05 を出して **USDT 6.85** を得ただけ（valBNB 1 枚 約 0.28 ドル＝ほぼ値段なし）。
    0x605d03f9…（契約 0x3ee0a37f…）は **WBNB +0.00161**（約 1 ドル）。0x103eb4d7…（契約 0xd3cbdc13…）は valBNB 1 wei が残るだけ（ネイティブの受け取りは要約に出ない＝未確認）。
  - 借り手の getUserAccountData（latest）：担保 0・借金だけが残る（不良債権）。
- 結論：**作らない。** markets.json の net は受け取った valBNB をオラクルの値段で数えた「持ったまま」の額（unrealized）。Valas は WBNB の現金が足りず valBNB を全部は引き出せない＝換金できないトークンが残る形（12-18 オーナー指示の閉じ込めにあたる）。実際に手に入ったのは 1 件 1〜7 ドル。
  markets.json を使う役へ：aave_auto_bsc_0xe29a55 の net_pos は実現の額ではない（kept が 1 wei・unrealized true が印）。

## 2. Base の Ajna プール 0x36e95edba5403aaca3acc83a81f46e86a60fddb7（台帳の ajna_bucket_take 2 件）
- 測定（答え fb-20261220-1735-base-ajna-36e95e-logs）：担保 WETH・quote 0x04d5ddf5…。72,814,000〜72,821,500 のログ 13 本。
  同じ 0xf21a22b6… が AddQuoteToken → 借り手 0x12d46f4b… を Kick（0x78f74768…、72817032）→ 自分で BucketTake（BucketTakeLPAwarded の受け手も自分、0xe5b1613a…、72817058）。
  もう 1 件 0xd5d6ce05…（72818696）は 0xac04b171… の bucketTake で LP の受け手は 0xf21a22b6…。
- 結論：**作らない。** bucketTake の報酬はバケットの LP（持ち続ける形・現金でない）。1 取引で現金で閉じる take（呼び戻し付き）ではない。件数も 1 日 2 件。

## 3. Arbitrum の 0xf8f68e376f4b0b290083e3d6541a9362506386c7（台帳の silo_or_firm 1 件）
- 測定（答え fb-20261220-1735-arb-silo-f8f68e-logs）：name() =「Surge A53 Pool」＝ Surge 型。清算は 1 件（0xf8bee01e…、534867640、借り手 0xf10d7539…、清算者 0xb2174762…）。
- 結論：**作らない。** Surge 型は fb_liq_surge_arb（判定役が DISABLED：機会 33・sim_negative 31・プラス 0）と同じ形。プールを 1 つ足しても止められた単位は動かない。清算者 0xb2174762 の純益は未確認（要るなら受領書を依頼）。
