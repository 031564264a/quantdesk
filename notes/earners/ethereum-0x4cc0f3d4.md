# ethereum 0x4cc0f3d44020aa796279b71d472cc6a583000032

（2026-12-18 17:15 JST 偵察役。受領書の要約＝wiki status/rpc_answers/scout-20261218-1630-gather-ethereum.json、サーバーが中継で取ったもの。tools/scout_batch_classify.py で「深掘り候補（loop）」）

- 0x054f430f49…（ブロック 26633974、呼び出し先 0xe212c04fed5e637014940cbea00c44a1fc2f6299、関数 0x00000000、ログ 389）：送り主＋契約の WETH 差し引き +16.889933、ガス 0.00104 ETH。
- 0x77574a0cb1…（ブロック 26632511、呼び出し先 0xe212c04fed5e637014940cbea00c44a1fc2f6299、関数 0x00000000、ログ 17）：送り主＋契約の WETH 差し引き +0.002627、ガス 5.17e-05 ETH。
- 読み：同じ取引の中でトークンが出て戻る輪（1 取引の裁定の形）。Ethereum の裁定 bot は builder への ETH の支払い（coinbase 送金）を内部送金で払うことが多く、上の WETH は**粗利**。builder への支払いは**未確認**（erc20_net に出ない）。
- 判定：**保留**（u_earner_verify の純益待ち）。Ethereum の本番は limits.yaml の max_gas_gwei が 0 なのでオーナーの変更が要る。速さ勝負（同じブロックの順番争い）と思われるが未確認。サンドイッチかどうかは 1 取引の中の輪なので該当しない見込み（前後に同じ送り主の取引があるかは未確認）。

証拠の取引：0x054f430f49f977d73fc403eb218a7d9cab17c88250623a01a219a116d7e0edca
証拠の取引：0x77574a0cb181a12d281a24892e51675e75efd984ad93cb7fc7b0e62fc81fb5af
