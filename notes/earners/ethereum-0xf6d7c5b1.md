# ethereum 0xf6d7c5b12ad519b7dde5dd54b188066df80bc253

（2026-12-18 17:15 JST 偵察役。受領書の要約＝wiki status/rpc_answers/scout-20261218-1630-gather-ethereum.json、サーバーが中継で取ったもの。tools/scout_batch_classify.py で「深掘り候補（loop）」）

- 0x09237ba711…（ブロック 26637036、呼び出し先 0x5283f3367345a6dbbbe45c0dd019a50200e9ea47、関数 0x2c4415d1、ログ 10）：送り主＋契約の WETH 差し引き +0.362466、ガス 8.68e-05 ETH。
- 0xda06d590d7…（ブロック 26637727、呼び出し先 0x5283f3367345a6dbbbe45c0dd019a50200e9ea47、関数 0xc074baf0、ログ 24）：送り主＋契約の WETH 差し引き +0.218301、ガス 0.00013 ETH。
- 読み：同じ取引の中でトークンが出て戻る輪（1 取引の裁定の形）。Ethereum の裁定 bot は builder への ETH の支払い（coinbase 送金）を内部送金で払うことが多く、上の WETH は**粗利**。builder への支払いは**未確認**（erc20_net に出ない）。
- 判定：**保留**（u_earner_verify の純益待ち）。Ethereum の本番は limits.yaml の max_gas_gwei が 0 なのでオーナーの変更が要る。速さ勝負（同じブロックの順番争い）と思われるが未確認。サンドイッチかどうかは 1 取引の中の輪なので該当しない見込み（前後に同じ送り主の取引があるかは未確認）。

証拠の取引：0x09237ba7115241168eba88755dc5e0415b3ae02283ad4a24ba950a9c7ed3e6fb
証拠の取引：0xda06d590d74d36d793759f092860b8335d825afbe404392a1e75092e96771338
