# 数ブロックで往復して増える相手 2 組と、呼んだ人に払う契約（2026-12-23 17:05 JST、earner-pc）

**やり方**：報酬・締めに関係しそうな印 32 個を 12 チェーンの直近 約 2〜2.7 万ブロックで、番地を絞らず数えた（polygon・bsc は公開ノードが断って読めていない）。ノートに無い契約だけ受領書を読んだ。

| チェーン | 契約・相手 | 測ったこと | 判定 |
|---|---|---|---|
| ethereum | 0xe06260e4e50365c0621ce496c54800a159f905c6（担い手のトークンは 0xb8f69b26316818db0ea3b6d1639fedf744a2df41、symbol ENZF・name B100。締めの印 Settled は 0xfaf2c3db614e9d38fe05edc634848be7ff0542b9）。相手 0xd4658a…・0x95a718… | DAI を入れ（0xbeebc5da）、3〜5 ブロック後に出す（0x3462fcc1）。0xd4658a は 約 9,800 DAI を 7 往復（約 1,310 ブロック＝約 4.4 時間）で **+128.02 DAI**、ガス 0.00677 ETH。0x95a718 は 約 2,850 DAI を 5 往復で +14.31 DAI、ガス 0.00072 ETH | **まねない**。入る取引と出る取引が別なので元手なしにできず、取り消しで守れない。取り分は 1 回 約 0.2% で、元手 1 万ドルで 1 回 約 18 ドル、10 ドルならガスに負ける。溜まった分に短い間だけ乗る形に見え（推定）、CLAUDE.md 3 の「バグの悪用」に当たるかもしれない |
| ethereum | 0x45f1b268cc6412b454dae20f8971fc4a36af0d29（同じ印、約 5,000 ブロックに 424 件）。相手 0xa48cc8… → 0xf30b5856… | 約 609 USDC で 0x4631138a を作り、次の取引で USDC 約 490・WETH 約 0.0134・WBTC 約 0.0021 に崩す | **まねない**。受け取る通貨が違う売買（inventory の形）で、利益は読めていない |
| ethereum | 0xb1f131437e314614313aab3a3016fa05c1b0e087（RewardPaid、約 5,000 ブロックに 31 取引） | 4 件の手元は +0.000055・−0.00027・+0.000037・+0.000055 WETH、ガスは 0.000045〜0.000066 ETH | **まねない**。残りがガスと同じ |
| ethereum | 0x4316f36f6081c10da1cb4ecb7bee82997d326084（KeeperPaid、約 2 万ブロックに 106 回・受け取り 8 者以上） | 3 件で、受け取りとガスの差は +0.00002〜+0.00023 ETH | 05:32 の判定（まねない）のまま |

ほかのチェーンに出た RewardPaid は、預けた人への配当の印とみられる（1 件ずつは確かめていない）。

## 追記 17:15：値下がりの日（12-05）の Ethereum で、清算らしい印 37 個を番地を絞らず数えた
約 6,000 ブロック（4 区間のうち読めた 3 つ）で 7 契約。多くは取り手の bot が自分で出す記録で、新しい貸し借りは見つからなかった。Base は公開ノードが断って読めていない。

| 契約 | 測ったこと | 判定 |
|---|---|---|
| ethereum 0xecbd86bc0695ef3987540110c5d0330a840a1e4a | Aave v3 の清算の取り手（Morpho から借りて清算し、Uniswap v3 で売る）。取引 0x149bbb6e91… の 2 件で、手元に残したのは 7.18 PYUSD と 4.23 USDT、ブロックの作り手（0x4838b106fc…）に払ったのは **0.0347 ETH と 0.0088 ETH** | まねない。残ったのは 1 件目で約 12%、2 件目で約 24%（ETH を 1,524 ドルとした目安）。早期清算の Ethereum の再現（1 ブロック前で +1,549 ドル）も、手取りはこの割合まで減ると見ておく |
| ethereum 0xb34c6bc45be752878dae4ab4e85507763a823fc6（89 件）・0x4ed5c72816abc1b67ac31ddabe31cff4a8c56a15（5 件）・0xd6b873ed4129e440a6850c8cef99a608cff8fd06（2 件） | 同じ形の印。0xb34c6bc4 は早期清算の取り手の 1 者でもある | 取り手の bot の記録とみられる（未確認） |

数えた印（依頼 1720-crash-unseen-* も同じ。これに PreLiquidate を足した 38 個）：
- `PartiallyLiquidate(address,address,address,uint256,uint256,uint256)`
- `LiquidateCreditAccount(address,address,address,uint256)`
- `LogLiquidation(address,address,address,uint256,uint256,uint256)`
- `AgreementLiquidatedV2(address,address,address,bytes32,address,address,uint256,int256,bytes)`
- `PositionLiquidated(uint256,address,uint256)`
- `PositionLiquidated(address,address,uint256)`
- `Liquidated(address,address,uint256)`
- `Liquidated(address,address,uint256,uint256)`
- `Liquidated(address,address,address,uint256,uint256)`
- `Liquidated(address,address,uint256,uint256,uint256)`
- `Liquidated(uint256,address,uint256)`
- `Liquidated(uint256,address,uint256,uint256)`
- `Liquidated(uint256,uint256,uint256)`
- `Liquidate(address,address,uint256)`
- `Liquidate(uint256,address,uint256)`
- `Liquidate(uint256,address,uint256,uint256)`
- `Liquidate(address,address,address,uint256)`
- `LiquidateAccount(address,address,uint256)`
- `LiquidatePosition(address,address,uint256,uint256)`
- `LiquidatePosition(uint256,address,uint256,uint256)`
- `LoanLiquidated(uint256,address,uint256)`
- `LiquidationExecuted(address,address,uint256,uint256)`
- `LiquidationCall(address,address,uint256,uint256)`
- `LiquidateBorrow(address,address,uint256,address,uint256,uint256)`
- `Deleverage(address,address,uint256,uint256)`
- `Deleveraged(address,uint256,uint256)`
- `ForceClosed(address,address,uint256)`
- `AuctionStarted(uint256,address,uint256,uint256)`
- `AuctionStarted(address,address,uint256,uint256)`
- `AuctionStarted(bytes32,address,uint256)`
- `AuctionStarted(uint256,uint256,uint256)`
- `VaultLiquidated(uint256,address,uint256,uint256)`
- `VaultLiquidated(address,address,uint256,uint256)`
- `TroveLiquidated(address,uint256,uint256,uint256)`
- `LiquidationReward(address,uint256)`
- `PositionForcedClosed(address,uint256)`
- `Redeemed(address,address,uint256,uint256,uint256)`
