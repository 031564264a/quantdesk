# ethereum 0x72e27fdf90b51bfede514e60ea7d0db02233943d

（2026-12-18 17:15 JST 偵察役。受領書の要約＝wiki status/rpc_answers/scout-20261218-1630-gather-ethereum.json、サーバーが中継で取ったもの。tools/scout_batch_classify.py で「深掘り候補（loop）」）

- 0x06a6db28aa…（ブロック 26633818、呼び出し先 0xe75ce336b2b30aab5a869026711df48782cf7d42、関数 0x3a276523、ログ 49）：送り主＋契約の WETH 差し引き +0.846645、ガス 0.00013 ETH。
- 0x62ad0db8e6…（ブロック 26633984、呼び出し先 0xe75ce336b2b30aab5a869026711df48782cf7d42、関数 0x3a276523、ログ 37）：送り主＋契約の WETH 差し引き +0.323356、ガス 0.000336 ETH。
- 読み：同じ取引の中でトークンが出て戻る輪（1 取引の裁定の形）。Ethereum の裁定 bot は builder への ETH の支払い（coinbase 送金）を内部送金で払うことが多く、上の WETH は**粗利**。builder への支払いは**未確認**（erc20_net に出ない）。
- 判定：**保留**（u_earner_verify の純益待ち）。Ethereum の本番は limits.yaml の max_gas_gwei が 0 なのでオーナーの変更が要る。速さ勝負（同じブロックの順番争い）と思われるが未確認。サンドイッチかどうかは 1 取引の中の輪なので該当しない見込み（前後に同じ送り主の取引があるかは未確認）。

証拠の取引：0x06a6db28aae9b6591858409ce3a20bfa1cbaeadf861e2d9e29650ebb4481f607
証拠の取引：0x62ad0db8e68d02e0e0cd67a320ee8f00eff018e45f55c0d74c7e1ff2007135e1
