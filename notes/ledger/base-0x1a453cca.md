# base-0x1a453cca：Compound v2 型市場 0x225886c9 の粉の清算（Morpho フラッシュ）

（2026-12-18 14:30 JST、Opus 定期調査。入力 wiki status/tx_skim.json・event_ledger.json 14:11 JST 版。RPC はこの砂場からプロキシで 403、受領書は explorer の取引ページを web-fetch で読んだ＝測った数字。ドル額は explorer の価格）

- 台帳：市場 0x225886c9 の清算 7 日 15 回（24h 14）、送り主はこの 1 者（10 回を標本）。
- 証拠 0xe4d17e9bc9856355647e8adff2f04dc51833a5f9f4889c7a60ae9d5ecde30d72（ブロック 71771197）：Morpho から WETH 0.000285 → USDbC 0.424 に替えて 8 件を一度に清算 → sobWET を償還して WETH で返す。送り主に WETH 0.00001395、手数料約 0.0000121 ETH → 差し引き約 +0.003 ドル。
- 判定：**深掘り済み・まねない**（1 取引 0.3 セント。quantdesk には cx_base_usdbc_dust・cx_base_bridged_usdc_liq がすでにある。earners/2026-12-18-base-dust-liq-225886.md）
