# flare Morpho の清算者（0xabcacd2d は 3 市場、0x1ccf37f2 は FXRP の大口）（2026-12-17 14:05 JST、Opus 調査）

- 手口：清算（Morpho Blue Liquidate）
- チェーン：flare
- 市場：Morpho Blue（flare）の FXRP/USD₮0(77%)・stXRP/USD₮0(62.5%)・WFLR/USD₮0(62.5%)
- 稼ぎ手：0xabcacd2dccd3c9d1dce54cb1477d5704f99dc63c／0x1ccf37f23ebd391378346f3c79690b7f2b4195c2（Morpho の Liquidate イベントの caller）
- 中身：Morpho.liquidate。換金ルートは未読（受領書を読めていない）。
- 証拠の取引：
  - 0x234dbf89f7ca73706fde5889996c8bf28897ff90baa5443ef7beb53fbfcacb1a（0xabcacd2d、FXRP/USD₮0、返済 6,316.81、総額 +545.21（読んだ））
  - 0xc23784ab33ad5aee1ed3b91eb010c5bea229b3252689bfe742c57db65a847a75（0xabcacd2d、WFLR/USD₮0、返済 686.70、総額 +77.48（読んだ））
  - 0xc954b5b7cfd7a56ba5b76e78b391a83498ab1ff6cd5fc6e5f18804cf4fc24642（0xabcacd2d、stXRP/USD₮0、返済 106.83、総額 +10.32（読んだ））
  - 0x91d658c53dd8d0e9e08ecc14a0feea10af0c44d247507ef387071cac8280677f（0xabcacd2d、FXRP/USD₮0、返済 15.07、総額 +1.08（読んだ））
  - 0x0827170aa2d752806615ae8c831653cbe7903003af70d48d349f90d66f0fcf74（0x1ccf37f2、FXRP/USD₮0、返済 75,324.64、総額 +4,321.66（読んだ））
- 利益：（読んだ・ガス抜き）11-08〜11-12 の 4 日で flare 全体 15 件・清算者 5。0xabcacd2d 4 件で総額 +634、0x1ccf37f2 3 件で +4,322（ほぼ 1 件）。
- 速さ：未測定（Dune の結果に時間差が無い）。
- 換金ルート：未読。flare の DEX（SparkDEX など）での FXRP・WFLR→USD₮0 の売却が要るはず。
- 元手：未読（フラッシュの有無を受領書で確かめる）。
- quantdesk のカバー：paper のみ。liq_paper_morpho（全 Morpho チェーン）・liq_paper_morpho_hilif（flare は式だけ＝model_only、DEX の Quoter 未確認）。u_liq_missed の 45 チェーンに flare はあるが、24 時間の表に flare の Morpho 市場は出ていない（12-17 14:00）。
- まね方：1) 上の 5 件の受領書を u_liq_missed の換金ルートの読み方で読む（中継に flare があるか先に確かめる）。2) liq_paper_morpho_hilif の flare を Quoter で検算できるようにする。
- 出典：読んだ元：Dune の Morpho チームの公開クエリ 4216704（Morpho Liquidation Events）の保存済み結果（実行 2026-11-12 15:57 UTC、11-08〜11-12 の 3,000 件）。利益＝押収額 − 返済額（Morpho API の価格、**ガス代・スワップの損を引いていない総額**）。自分では測っていない＝他人の数字。
