# polygon の Aave v2：預かり証（amWBTC・amWETH）を Curve の aTriCrypto で売る清算（2026-12-23、earner-pc）

**判定：まねる（単位 fb_liq_aave2_curve_poly）。** 値下がりの日だけ。

| 取引（12-05） | 契約 | 中身 | 手取り（ガスの前） | ガス代 |
|---|---|---|---|---|
| 0x9f597ba97da3493136a0775302c0bd85a348eb0f9ad8118a053f469bd74f5d05（98480192） | 0xa8fcef0f8959befccd10060df57e51fad3fb44cc | 返済 47,620 USDT → amWBTC 1.2335 → am3CRV 49,848 → USDC.e 57,084 → USDT | **+9,537.65 USDT** | 4,095.7 POL |
| 0x3ffe782a67674e8a9cecf0ba180bf7b40a2a25a9529fe885ff969dee7fe9148f（98480127） | 0xbdbd76180979c70474183e472b2702db9d8d1dfb | 返済 47,124 USDC.e → amWETH 37.18 → am3CRV 60,088 → USDC.e 68,813。31.3 USDC.e が Aave v3 の預かり口に渡っている（フラッシュローンの手数料とみられる） | **+21,658.25 USDC.e** | 378.9 POL |
| 0x3dbb677881a1fe011b44e454883b92cf534113015f538bff022c72ebc5bac033（98480129） | 0xbdbd76180979c70474183e472b2702db9d8d1dfb | 返済 41,993 USDC.e、担保 33.13 WETH | 未読 | 未読 |

- 売り場：aTriCrypto 0x92215849c439e1f8612b6646060b4e3e5ef822cc（coins = am3CRV・amWBTC・amWETH）→ Curve の aave プール 0x445fe580ef8d70ff569ab36e80c647af338db351 で 1 種類に戻す。
- 清算の関数の最後の引数（預かり証で受け取る）を true にしている。
- 残っていた時間：WBTC の件は 60 ブロック（約 90 秒）以上、WETH の 2 件は 5 ブロック以上 20 未満。
- 見つけ方：単位の失敗が全部「換金不足」だったので、相手の受領書の売り場と比べた。成績表だけでは「機会なし」にしか見えない。
