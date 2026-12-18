# ethereum 0xa97994a603ac6e32151961cb30a59f177cc40d01

（2026-12-18 17:15 JST 偵察役。受領書の要約＝wiki status/rpc_answers/scout-20261218-1630-gather-ethereum.json、サーバーが中継で取ったもの。tools/scout_batch_classify.py で「深掘り候補（loop）」）

- 0x4fa926f82a…（ブロック 26640448、呼び出し先 0xb0ce843aaa73d8e9c1bb35baa667ca38a4432205、関数 0x3a276523、ログ 10）：送り主＋契約の WETH 差し引き +0.000915、ガス 1.84e-05 ETH。
- 0x90f2204fef…（ブロック 26640475、呼び出し先 0xb0ce843aaa73d8e9c1bb35baa667ca38a4432205、関数 0x3a276523、ログ 10）：送り主＋契約の WETH 差し引き +0.000639、ガス 1.87e-05 ETH。
- 読み：同じ取引の中でトークンが出て戻る輪（1 取引の裁定の形）。Ethereum の裁定 bot は builder への ETH の支払い（coinbase 送金）を内部送金で払うことが多く、上の WETH は**粗利**。builder への支払いは**未確認**（erc20_net に出ない）。
- 判定：**保留**（u_earner_verify の純益待ち）。Ethereum の本番は limits.yaml の max_gas_gwei が 0 なのでオーナーの変更が要る。速さ勝負（同じブロックの順番争い）と思われるが未確認。サンドイッチかどうかは 1 取引の中の輪なので該当しない見込み（前後に同じ送り主の取引があるかは未確認）。

証拠の取引：0x4fa926f82a49ef2fc71738b99c74af5a34736fd2f38dc72db72a6ccd6e00d1d3
証拠の取引：0x90f2204fef1ec3b966412e99093fb3599d6ed8c65c58f16711ca3f1521622a2c
