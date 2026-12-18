# ethereum 0x61289bc32f6371c10157c683269794caddd50262

（2026-12-18 17:15 JST 偵察役。受領書の要約＝wiki status/rpc_answers/scout-20261218-1630-gather-ethereum.json、サーバーが中継で取ったもの。tools/scout_batch_classify.py で「深掘り候補（loop）」）

- 0xaebc6959b7…（ブロック 26633794、呼び出し先 0x45a490cc2cbe0ba46b642b0f91f465c820ecba0e、関数 0xfc270600、ログ 24）：送り主＋契約の WETH 差し引き +0.169144、ガス 3.69e-05 ETH。
- 0x42672b2e82…（ブロック 26634070、呼び出し先 0x45a490cc2cbe0ba46b642b0f91f465c820ecba0e、関数 0xfc270600、ログ 6）：送り主＋契約の WETH 差し引き +0.011664、ガス 4.45e-05 ETH。
- 0x92dfb8701b…（ブロック 26633149、呼び出し先 0x45a490cc2cbe0ba46b642b0f91f465c820ecba0e、関数 0xfc270600、ログ 9）：送り主＋契約の WETH 差し引き +0.005049、ガス 1.17e-05 ETH。
- 読み：同じ取引の中でトークンが出て戻る輪（1 取引の裁定の形）。Ethereum の裁定 bot は builder への ETH の支払い（coinbase 送金）を内部送金で払うことが多く、上の WETH は**粗利**。builder への支払いは**未確認**（erc20_net に出ない）。
- 判定：**保留**（u_earner_verify の純益待ち）。Ethereum の本番は limits.yaml の max_gas_gwei が 0 なのでオーナーの変更が要る。速さ勝負（同じブロックの順番争い）と思われるが未確認。サンドイッチかどうかは 1 取引の中の輪なので該当しない見込み（前後に同じ送り主の取引があるかは未確認）。

証拠の取引：0xaebc6959b7672ad9015d19bdc1aeca3bf94606bc6fdb1522493b54529a0e4ca5
証拠の取引：0x42672b2e8271f14760dff8a2a81b2a08bb530cc04648367f3874f77b80b6a413
証拠の取引：0x92dfb8701b5786de5713cff94f6dd427e5f4c4ddf20bd11701620fa53df5c666
