# ethereum 0x5d1c00b0c10d2a4cf4c0ecaf091ee6d4f4f70c4a

（2026-12-18 17:15 JST 偵察役。受領書の要約＝wiki status/rpc_answers/scout-20261218-1630-gather-ethereum.json、サーバーが中継で取ったもの。tools/scout_batch_classify.py で「深掘り候補（loop）」）

- 0x5df9fe1da1…（ブロック 26632909、呼び出し先 0x5ec72d014d76bed6da4900b0f5b94703c8952811、関数 0x4f6b7df0、ログ 43）：送り主＋契約の WETH 差し引き +0.386891、ガス 8.98e-05 ETH。
- 0x491c0f161e…（ブロック 26632993、呼び出し先 0x5ec72d014d76bed6da4900b0f5b94703c8952811、関数 0x4f6b7df0、ログ 19）：送り主＋契約の WETH 差し引き +0.110677、ガス 3.06e-05 ETH。
- 0xa7fb1b1ca5…（ブロック 26641942、呼び出し先 0x5ec72d014d76bed6da4900b0f5b94703c8952811、関数 0x4f6b7df0、ログ 21）：送り主＋契約の WETH 差し引き +0.052944、ガス 0.000171 ETH。
- 0xe6a42a1db2…（ブロック 26633313、呼び出し先 0x5ec72d014d76bed6da4900b0f5b94703c8952811、関数 0x4f6b7df0、ログ 18）：送り主＋契約の WETH 差し引き +0.017818、ガス 5.95e-05 ETH。
- 0x2d961ae75a…（ブロック 26632876、呼び出し先 0xae3950cdef0b1c2b8ced045e6d78dba495b198ff、関数 0x251c0100、ログ 8）：送り主＋契約の WETH 差し引き +0.000019、ガス 1.36e-05 ETH。
- 読み：同じ取引の中でトークンが出て戻る輪（1 取引の裁定の形）。Ethereum の裁定 bot は builder への ETH の支払い（coinbase 送金）を内部送金で払うことが多く、上の WETH は**粗利**。builder への支払いは**未確認**（erc20_net に出ない）。
- 判定：**保留**（u_earner_verify の純益待ち）。Ethereum の本番は limits.yaml の max_gas_gwei が 0 なのでオーナーの変更が要る。速さ勝負（同じブロックの順番争い）と思われるが未確認。サンドイッチかどうかは 1 取引の中の輪なので該当しない見込み（前後に同じ送り主の取引があるかは未確認）。

証拠の取引：0x5df9fe1da17afd32259abfd9ff7ffda81a43f585d9e196502dd953f71e07eaa8
証拠の取引：0x491c0f161e5f83d98644e18e0e6cb93781100ec617f371f322648d6ac8920e87
証拠の取引：0xa7fb1b1ca5259b27d2be48039a7df122bd86582ac83643c185ac818d36700904
