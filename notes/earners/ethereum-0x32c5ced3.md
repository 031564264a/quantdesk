# ethereum 0x32c5ced3570bb372c8ed980b8c27fe03f1d18047

（2026-12-18 17:15 JST 偵察役。受領書の要約＝wiki status/rpc_answers/scout-20261218-1630-gather-ethereum.json、サーバーが中継で取ったもの。tools/scout_batch_classify.py で「深掘り候補（loop）」）

- 0xb1a8215d40…（ブロック 26635158、呼び出し先 0x3f6f55e802b7ec2c80592ae43b3156e77450ac5d、関数 0x69277b67、ログ 10）：送り主＋契約の WETH 差し引き +0.466110、ガス 5.19e-05 ETH。
- 0x94d2422faf…（ブロック 26635853、呼び出し先 0x3f6f55e802b7ec2c80592ae43b3156e77450ac5d、関数 0x69277b67、ログ 15）：送り主＋契約の WETH 差し引き +0.225715、ガス 0.000185 ETH。
- 読み：同じ取引の中でトークンが出て戻る輪（1 取引の裁定の形）。Ethereum の裁定 bot は builder への ETH の支払い（coinbase 送金）を内部送金で払うことが多く、上の WETH は**粗利**。builder への支払いは**未確認**（erc20_net に出ない）。
- 判定：**保留**（u_earner_verify の純益待ち）。Ethereum の本番は limits.yaml の max_gas_gwei が 0 なのでオーナーの変更が要る。速さ勝負（同じブロックの順番争い）と思われるが未確認。サンドイッチかどうかは 1 取引の中の輪なので該当しない見込み（前後に同じ送り主の取引があるかは未確認）。

証拠の取引：0xb1a8215d4083b9e50422d7d14b67e61609d4130f7adda415c9f28c9d517b82ef
証拠の取引：0x94d2422fafbb97ac88ed6e97693a5e59b8b6fe90a1fc2c60aee05977f3443b91
