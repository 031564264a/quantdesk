# Polygon の Fluid（Instadapp）の清算（2026-12-24、earner-pc）

受領書とログは公開 RPC で読んだ。残り＝担保を売った額 − 返した額（ガス代の前）。

- 契約：金庫の工場 0x324c5dc1fc42c7a4d43d92df1eba58a54d13bf2d（Arbitrum・Base・BSC・Ethereum と同じ番地）。Polygon の金庫は 29 個、うち単位が扱える T1 型は 20 個。
- 12-05 の値下がりの日、ブロック 98440000〜98519999 を 2,000 ずつ 40 区間に分け、読めた 30 区間に LogLiquidate が **195 件・金庫 13 個・取り手 10 者以上**。読めなかった 10 区間は HTTP 429。

| 相手 | 取引 | ブロック | 金庫 | 返した額 | 残り | ガス代（POL） |
|---|---|---|---|---|---|---|
| 0xa0000470c3e42e9ecc0ddf083cdce04c6c344457 | 0xf71cfd56a76c5244d82ba32ea51360e6778188e1e5b445419dfd165811eb78b1 | 98486275 | WETH/USDC | 1,813.32 USDC | +65.08 USDC | 0.46 |
| 同上 | 0x1ae9e233ee062022b8d67cc7a0ac61454ab0e37f3af895ec864b0afa53b2950c | 98486805 | WETH/USDC | 859.41 | +24.55 USDC | 0.47 |
| 同上 | 0x323869eb3d4a9c469f9e0b27fc9233b427de95c556809468f65bc990109ae0bb | 98486892 | WETH/USDC | 848.67 | +18.82 USDC | 0.82 |
| 0xa8fcef0f8959befccd10060df57e51fad3fb44cc | 0x8a8d932659b5ddb027f5208bc6be97182eac078d95c9e73ff93fda21ca2649a1 | 98470098 | WBTC/USDT | 204.89 USDT | +12.14 USDT | 0.31 |
| 同上 | 0x31cb2766d7953fb3cd615d1c4dd2ee379ba8b8a60dd2ffc2c72bbe0db86353aa | 98443489 | WBTC/USDT | 120.06 | +2.92 USDT | 0.42 |
| 0x7064819610786391fbe527b5b736616cdd69e042 | 0xd87ba9c0c566dc1429af583f87fc460b0df3c2bccbd49b0282b49429b970cf1d | 98513195 | WETH/AUSD | 38.97 AUSD | +1.88 USDC | 2.90 |
| 0xc37184b6ab8d18be826af019cfa6bb71c6a0ab39 | 0x09cd784ff285b23c0c310e21a046baf58f888060c0fdecce197d6325ae4d8ddc | 98513207 | WETH/AUSD | 115.70 AUSD | +46.4 WPOL | 17.98 |

（1 POL ＝ 約 0.06 ドル。0xa0000470 の残りは、プールが払った USDC と金庫が受け取った USDC の差で、だれの手元に残ったかは追っていない。）

## 何ブロック前から取れたか（T1 型 90 件からの抜き出し 24 件、過去の状態の eth_call）
| 1 ブロック前に取れた | 3 ブロック前にも | 10 ブロック前にも |
|---|---|---|
| 18 | 11 | 1 |

0xa0000470 の大きい 2 件（98486275・98486805）は 1 ブロック前には開いておらず、値段の更新と同じブロックで取られている。**同じブロックの大口は取れない見込み、残る 1 件 数十セント〜十数ドルの小口が対象。**

AUSD は Uniswap v3 に売り場が無く、相手は Fluid DEX（0xde632c3a214d5f14c1d8ddf0b92f8bcd188fee45、USDC/AUSD）で買っている。
