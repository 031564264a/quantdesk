# base 0xe48dab3f2f7bf5db588858166b5583418da47a6b（Morpho フラッシュローンの借り手、scout-pc 12-18 17:55）

- 出所：event_ledger の flash_borrowers（flash_morpho、24 時間 115 回）。
- 受領書（tx 0x97b3c621c1d013ccb5607fae7b9349053c0a8624bb72df331cdf5489101732d7・block 71917670）：送り主 0x59e17cd6b6b26cbf6285fd6a2cd665b975d07b90 → 0xe48dab3f（関数 0x010d0449）、ログ 51、ガス 0.0000167 ETH。USDC→USDT→WETH→USDC の輪を 6 プール（0x59e6f913・0xd4489908・0x66c4aa1f・0x02571e76・0xa41bc0af・0x2dbe0e26）で回し、WETH 0.0000587 が 0xa2162c84 に残る。
- 読み：フラッシュローンで元手なしの安定コインと WETH の輪の裁定。1 回の粗利 0.0000587 WETH、ガス後 +0.000042 WETH（約 0.06 ドル、1 ETH ≒ 1,395 USDC の読み、未確認）。115 回／日でも数ドル。
- 判定：**保留**（1 取引で取り消せる形で換金もできるが、1 回の利益がガスの 3.5 倍しかなく薄い。速さ勝負）。利益の受け取り先が送り主でも契約でもない 0xa2162c84 なので、u_earner_verify では no_profit に見える見込み。
