# katana・robinhood Morpho の小口清算者（0x5725fa5c・0xf200edff）（2026-12-17 14:05 JST、Opus 調査）

- 手口：清算（Morpho Blue Liquidate）
- チェーン：katana・robinhood
- 市場：katana：avKAT/vbUSDT(62.5%)／robinhood：CASHCAT/USDG(62.5%)
- 稼ぎ手：katana 0x5725fa5c46d5109f5fe5654c84d0ea1d37b227be／robinhood 0xf200edff719b0519eb3ced3cc05802d493a04ca8
- 中身：Morpho.liquidate。換金ルートは未読。LLTV 62.5% の市場は清算ボーナスが大きい（約 12.7%）。
- 証拠の取引：
  - 0xebea7ebef07fc7cc80b0679a0b5873b01fab7b0c7467abfcfbaed572818ace52（katana、返済 24.18、総額 +12.07（読んだ。返済に対して 50% は価格の確認が要る））
  - 0xb58689766219c68be7ffd8bd869560b7fb7afa990349d2f767764da19a0d1a22（robinhood、返済 177.30、総額 +13.21（読んだ））
- 利益：（読んだ・ガス抜き）各 1 件、+12〜13 ドル。
- 速さ：未測定。
- 換金ルート：未読。
- 元手：未読。
- quantdesk のカバー：paper のみ（liq_paper_morpho の good_signs に Robinhood・Katana。liq_paper_morpho_hilif は robinhood を Quoter で検算）。
- まね方：LIF の大きい小さな市場を 1 件ずつ。katana の 1 件は返済の 50% が総額＝担保の価格の誤りの疑いがあるので、受領書で確かめるまで数に入れない。
- 出典：読んだ元：Dune の Morpho チームの公開クエリ 4216704（Morpho Liquidation Events）の保存済み結果（実行 2026-11-12 15:57 UTC、11-08〜11-12 の 3,000 件）。利益＝押収額 − 返済額（Morpho API の価格、**ガス代・スワップの損を引いていない総額**）。自分では測っていない＝他人の数字。
