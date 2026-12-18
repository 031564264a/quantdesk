# base 0x4ced7cf3dfacc7b79b0992cf0653aca7c05c8b8a

（2026-12-18 17:05 JST、builder-pc。Silo v1 の silo 0x839aa8b0641b77db2c9effec724dd2df46290fa2 の清算者。RPC の答え fb-20261218-1645-peapods-base-pair65 の txs の要約＝測った値）

証拠の取引：0x3a9b11ab05c1bb464a14a72feecc555cb4ccce4b265aaa92a5f91bc3817b3d7e

- ブロック 71221517・成功・宛先なし（契約の作成。作成の処理の中で清算を全部終える）・ガス 3,549,262（0.0000180 ETH）。
- silo 0x839aa8b0：WETH −2.391663・USDC +3,000.550830（借り手 0xd59051c2 の借金の返済）。Uniswap v3 の WETH/USDC 0.05% 0xd0b53d92：WETH +2.391663・USDC −3,158.811133。
- 送り主 0x4ced7cf3 に **USDC +158.260303** と、担保の持分 0xbc6edb37 が 0.125305（残りの WETH 0.1258 を silo に入れ直した分）。
- 種類：清算（Silo v1 の flashLiquidate：担保を先に受け取り、同じ取引の中で売って返す。元手なし）。台帳（silo_or_firm）ではこの silo は 7 日で 1 回。
