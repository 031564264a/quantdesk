# hyperevm Morpho の清算者 0x0a9657cbad1b8534289a9086c4ffc2949edff3b4（WHYPE・kHYPE 担保）（2026-12-17 14:05 JST、Opus 調査）

- 手口：清算（Morpho Blue Liquidate）
- チェーン：hyperevm
- 市場：Morpho Blue（HyperEVM）の WHYPE/USDC(77%)・kHYPE/USDC(62.5%)・WHYPE/USD₮0(62.5%)
- 稼ぎ手：0x0a9657cbad1b8534289a9086c4ffc2949edff3b4（caller）
- 中身：Morpho.liquidate。1 取引で同じ市場を 2 回清算する例あり（0xa0f190d2…）。換金ルートは未読。
- 証拠の取引：
  - 0x7250206e668b8afde6c826bce4d7c52e04bdfa3819d091e7d54769c4a350f10e（WHYPE/USDC、返済 6,801.99、総額 +383.35（読んだ））
  - 0x6c84155a017ed0337a3a4516050e25192deb1b4c22795eebac7fef7c63821f0e（WHYPE/USDC、返済 7,161.03、総額 +262.48（読んだ））
  - 0x523c7e315b7776b643a2eb43fbc194c0b915b94195e94b0f377a5d4c6a4203ed（kHYPE/USDC、返済 3,187.74、総額 +283.21（読んだ））
  - 0xa0f190d2bb2529df58065f22d185c96f03e16a222ea40f3c7f3428e3c9a3a3e8（WHYPE/USD₮0、2 回で総額 +1.87（読んだ））
- 利益：（読んだ・ガス抜き）4 日で 5 件・総額 +930.92。hyperevm 全体 17 件・清算者 8（最大は 0x9be3e318… の 1 件 +32,734、価格の確認が要る）。
- 速さ：未測定。
- 換金ルート：未読。
- 元手：未読。
- quantdesk のカバー：paper のみ（liq_paper_morpho、liq_paper_morpho_hilif は hyperevm を model_only）。HyperLend（Aave 系）は u_liq_missed の表にある（hyperlend_hyperevm、24 時間 2 件 283 ドル、同じブロック）。
- まね方：受領書を読んで換金ルート（HyperSwap などの v3 プール）を確かめ、hilif の model_only を Quoter 検算にする。
- 出典：読んだ元：Dune の Morpho チームの公開クエリ 4216704（Morpho Liquidation Events）の保存済み結果（実行 2026-11-12 15:57 UTC、11-08〜11-12 の 3,000 件）。利益＝押収額 − 返済額（Morpho API の価格、**ガス代・スワップの損を引いていない総額**）。自分では測っていない＝他人の数字。
