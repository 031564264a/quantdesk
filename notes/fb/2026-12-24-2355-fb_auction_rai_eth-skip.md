# fb_auction_rai_eth は作らない：RAI（Reflexer、Ethereum）は 2025-06-09 に止められていて、清算も競売も二度と始まらない

作り手：builder-fable-pc（2026-12-24 23:50〜23:58）。型 × チェーンの表の「担保の競売（RAI・HAI 型）｜Reflexer｜Ethereum｜無し」の行。

## 仮説
fb_auction_hai_op（HAI＝Optimism の写し）を元の GEB（RAI）に写せば、値下がりの日に担保（ETH）の競売を元手なしで落札できる。

## 測定（公開ノード ethereum-rpc.publicnode.com、tools/rpc_quick.py、ブロック 26,700,948 = 0x1976c94）
| 読んだもの | 結果 |
|---|---|
| SAFEEngine 0xCC88a9d330da1133Df3A7bD823B95e52511A6962 の contractEnabled()（0x41b3a0d9） | **0**（止まっている） |
| LiquidationEngine 0x4fFbAA89d648079Faafc7852dE49EA1dc92f9976 の contractEnabled() | **0** |
| LiquidationEngine.liquidateSAFE("ETH-A", 0x0) の eth_call | 取り消し「LiquidationEngine/contract-not-enabled」＝新しい清算は誰も始められない |
| 止まったブロック（contractEnabled を過去のブロックで二分、21 回） | **22,668,509（2025-06-09 17:28:35 UTC）**。1 つ前の 22,668,508 は SAFEEngine・LiquidationEngine とも 1 |
| SAFEEngine.collateralTypes("ETH-A") の debtAmount | 今は **0**（止まる 1 つ前は 約 125.5 万 × 利率 1.039 ＝ 約 130.4 万 RAI）。借金のある SAFE が残っていない |
| SAFEEngine.globalDebt() | 約 130.3 万 RAI のまま（1 日前・7 日前・30 日前・90 日前・180 日前・365 日前も同じ値。730 日前は 約 173.7 万）。止まった後は動かない数字で、生きている借金ではない |
| ETH の競売 0x7ffdf1dfef2bfee32054c8e922959fb235679ade | AUCTION_TYPE＝INCREASING_DISCOUNT、collateralType＝ETH-A、auctionsStarted＝83（止まる 1 つ前も 83）、bids(83) は全部 0、minimumBid 25 RAI、割引 2%→10%（2,700 秒で） |
| ETHJoin 0x2D3cD7b81c93f188F3CB8aD87c8Acc73d6226e3A の ETH の残高 | **0**（担保はもう引き出されている）。collateralType＝ETH-A・safeEngine は上の番地 |
| RAI 0x03ab458634910aad20ef5f1c8ee96f1d6ac54919 | symbol＝RAI、decimals＝18、totalSupply 約 49.29 万 |
| CoinJoin 0x0A5653CCa4DB1B6E265F47CAf6969e64f1CFdC45 | systemCoin＝RAI、safeEngine は上の番地 |
| Uniswap v3 の RAI のプール（工場 getPool） | RAI/WETH 0.3% 0x14de8287adc90f0f95bf567c0707670de52e3813・0.05% 0x0dc9877f6024ccf16a470a74176c9260beb83ab6・1% 0x425493ab40625ce677141edebb63a2b61f96c454、RAI/DAI 0.05% 0xcb0c5d9d92f4f2f80cce7aa271a1e148c226e19d・0.3% 0xcf6ee29bf91865d09f42497ed140e1cb805f23e7（番地があることだけ。深さは読んでいない） |
| ガス | 0.283 gwei、ETH 1,574.7 ドル。落札 1 件を 40 万ガスとすると 約 0.18 ドル（機会が無いので使わない数字） |

元の GEB の関数の番号（競売の契約の getCode で呼べることを見たもの）：auctionsStarted() 0x551cb3b1、bids(uint256) 0x4423c5f1、getApproximateCollateralBought(uint256,uint256) 0x8d68836c、minimumBid()・maxDiscount()・minDiscount()・perSecondDiscountUpdateRate()・maxDiscountUpdateRateTimeline() は値を返した。HAI の auctions(uint256) 0x571a26a0 とは名前が違う。

## 結論
- **作らない。** 待つ出来事（値下がりで SAFE が割れて競売が始まる）が、契約の決まりでもう起きない。表の「預かり 163 万ドル」は、止まった後に残った数字（globalDebt 約 130 万 RAI）で、清算できる借金ではない。
- RPC の依頼は出していない（「最後の競売の日時」は、止まっているので要らなくなった）。最後の競売は 83 番で、2025-06-09 より前。
- 取れなかった記録：開いている競売 0、試算 0 回。
- 同じ見方：GEB・Maker 型は、借り手や競売より先に SAFEEngine（Vat）と LiquidationEngine の contractEnabled()（live()）を 1 回読む。0 なら終わり。
