# avalanche の Aave v2：預かり証（avWETH・avWBTC）を Curve の aTriCrypto で売る清算（2026-12-23、earner-pc）

**判定：まねる（単位 fb_liq_aave2_curve_avax）。** 値下がりの日だけ。Polygon の同じ形は 2026-12-23-polygon-aave2-curve.md。

| 取引（12-05） | 契約 | 中身 | 手取り（ガスの前） | ガス代 |
|---|---|---|---|---|
| 0x0d23180fa88b7425d692f8d32c7c0d11fd813171e930708aa286bfc4c8f24c0a（102231451） | 0xfa0072d7776c7d960df2f33d8eb1628aca6a2525 | Aave v3 で DAI.e を借りる → 返済 3,744 → avWETH 2.948 → av3CRV 4,995 → DAI.e 5,711 | **+1,965.58 DAI.e** | 2.59 AVAX |
| 0x9e545993f79ff3ad25ca2e0e47b9eb5fbdedcd3d1032f5b9adc7493e058af409（102230993） | 0x6ebfb34731d9714afe453ff447bc9441b25e88c8 | 返済 3,243 → avWETH 2.425 → av3CRV 5,104 → DAI.e 5,835 | **+2,589.69 DAI.e** | 75.45 AVAX |
| 0xe1876b938d…（102230991、借り手 0xb5c6f236） | 0xae6f4f8d43d6d3f677abb0d37399478683db1163 | v2 型のペア 0x63abe32d から DAI.e 2,750 を先に受け取る → avWETH 2.056 → USDC.e 5,278 | **+1,417.70 USDC.e** | 1.79 AVAX |

- この日の清算 183 件のうち 84 件が預かり証で受け取っていた。WETH.e・WBTC.e の担保はほぼ全部。返済の合計は WETH.e → DAI.e 13,219 ドル、WETH.e → USDC.e 11,832、WBTC.e → USDC.e 4,670、WBTC.e → USDT.e 4,574、WBTC.e → DAI.e 2,130、WETH.e → USDT.e 1,015。
- 番地：aTriCrypto 0xb755b949c126c04e0348dd881a5cf55d424742b2（coins = av3CRV・avWBTC・avWETH）、Curve の aave プール 0x7f90122bf0700f9e7e1f688fe926940e8839f353、av3CRV 0x1337bedc9d22ecbe766df105c9623922a27963ec。
- 12-23 01:00 のノートの「Curve の道は frozen で通らない」は、預け入れを伴う exchange_underlying の話。この道は引き出しだけなので凍結中も通る。

## 同じプールの、清算でない裁定（取れない。12-23 12:22 に測った）
Curve の aTriCrypto は今も市場より安い：Avalanche の ETH は約 1,287 ドル（オラクル 1,518.6）、BTC は約 40,560（47,135）。Polygon の ETH は約 1,420、BTC は約 46,750。
入口（av3CRV・am3CRV を手に入れる道）が割高で打ち消される。Aave v2 が凍結中で、新しく預けて作れないため。
| 入口 | 1 枚の値段（本来 約 1.145 ドル） | 量 |
|---|---|---|
| Avalanche の MIM のプール 0x30df229c | − | 残り 1.7 枚だけ |
| Avalanche のゲージの券（取引 0x4ec804d0f70681a2cd02c01328c6150cbc03c5d28d7d963807b7b32054db4306） | 1.24（33 ドル分）・1.37（42 ドル分） | 約 75 ドルで値段が大きく動く |
| Polygon の Balancer のゲージの券 0xadf577b6 | 1.25（35 ドル分） | 約 30 ドルずつ |
| Polygon の MAI のプール 0x447646e8 | 約 1.26（MAI は約 1.00 ドル） | 残り 1,591 枚 |
Polygon ではこの差を元手なしの循環で取る契約が 3 つある：0x60f4f21788f4723832262e33ca26c234262a6d83（0x3aa750d3280cb4770271aa8d45ab8cf7c5ee170da48428e2cfdfdfdd16670349）・0xd3ba904183b4a8ce77d2b567721905d6ec753216・0x3cb2452c615007b9ef94d5814765eb48b71ae520。
1 回に残るのはガスの後で約 1 セント（例：0.0454 USDC.e − 0.65 POL、0.92 WPOL − 0.73 POL）。**作らない。**
