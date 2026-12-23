# avalanche 0xe15aa18ec20a2bd677e3dae67256f5cbe2c6f16a（Aave V4 の清算。V3 とは別の契約・別のイベントで、quantdesk は見ていなかった）

2026-12-23 12:46 JST、scout-pc。値下がりの日にだけ増えるイベントを契約の番地から探す道具（tools/scout_batch_crashaddr.py）で見つけた。
notes・bots・requests に、この 4 つの契約の番地（Spoke）も清算の印も出てこない（12-23 12:41 に grep）。前に見たのは Base の V4 だけで、ふだんの 9 時間に 0 件だったので「作らない」としていた（fb/2026-12-20-2150）。

## 仮説
Aave V4 の清算は V3 の bot からは見えない（イベントの形も入口も違う）。V4 の貸し借りが育ったチェーンに、うちの見ていない清算がある。

## しくみ（測った）
- 清算の入口は Spoke という契約。イベントは `LiquidationCall(uint256,uint256,address,address,bool,uint256,uint256,(int256,int256,uint256),uint256,uint256,uint256)`＝**0x2a1f12d996f530f89d8038aa293f9fde81cac44b6dfd6225e3358d09b78a4a37**（担保の番号・借金の番号・借り手が topic）。
- 担保と借金はトークンの番地でなく番号。`getReserveCount()`・`getReserve(uint256)` で番号 → トークンが読める。健全度は `getUserAccountData(address)`（0xbf92857c。V3 と同じ番号だが、返す並びは違い、3 つ目が健全度）。
- `getLiquidationConfig()` は 3 チェーンとも（1.24, 0.9, 9000）。返済は健全度 1.24 に戻る額まで（清算の後の健全度が 1.2399〜1.24 で止まったものが 4 件）。健全度が 0.9 に近いほど取り分が増える形と読める（0.9・9000 の意味は名前からの推測）。

| チェーン | Spoke | 12-05 の 10 時間（00:00〜10:00 JST）の清算 |
|---|---|---|
| ethereum | 0x94e7a5dcbe816e498b89ab752661904e2f56c485・0x973a023a77420ba610f06b3858ad991df6d85a08 | 111 件・34 件 |
| **optimism** | 0xdffcc3536d932eb51df51a7f5fa407c4270d5308（番号は 30 個。担保の並びが ether.fi のカードの貸し借り 0x0078c5a4 とほぼ同じ） | **79 件以上**（7 区間中 3 区間は読めず） |
| **avalanche** | 0x435272ceff93a1e657e8abfdf0a13e95900a3a56（番号 0 WAVAX・1 BTC.b・2 USDC・3 USDt・4 WETH.e・5 EURC・6 0x9a5926fd） | 39 件（9 区間中 1 区間は読めず） |
| arbitrum | — | 0 件（全区間） |

## 測った数字（Avalanche、送り主＋契約に残った額）
| 取引 | 返した額 | 残った額 | ガス | 割れていた長さ（前のブロックの健全度） |
|---|---|---|---|---|
| 0xff7d976ee6c30398f50a94d85b66e87eb58b6dbeb44de9d30f5ded0feb367db6 | 18,917 USDC | **+237.32 USDC** | 1.64 AVAX | **10 ブロック前から 0.9980**（30 ブロック前は 1.0303） |
| 0x915aae4858dfe686bbf58f9eaef3d9da13c670632e2677e45feb7d4e3c8ad39f | 9,914 USDt | +402.65 USDC | 27.5 AVAX | 1 ブロック前から 0.9967 |
| 0x0769b6ce53b2efc5d1399d55e348e964175353abd9df62bd00d80c6ff054c067 | 1,816 USDC | +64.61 USDC | 0.099 AVAX | まだ |
| 0xe14f49d2852a7d55421ac2e931d31e9628366d0b46cad7e452dbee8d778307f7 | 1,798 USDt | +60.51 USDt | 0.109 AVAX | まだ |
| 0x612a38c2da5250eac1598fbac02f0d0f68d66a980f4bb23e2701c5b92cabfc59 | 660 USDC | +52.86 USDC | 0.084 AVAX | まだ |
| 0xd67427fd9f7024d1095ba7e1b66e48e2138324e57b59f2329c7a693847a05980 | 17,459 USDt | 契約に残らない（行き先は未確認） | 2.2 AVAX | **10 ブロック前から 0.9905** |

- 取り手は 20 以上の送り主。多くが同じ契約 0x22e8fc5c853fc2adcfcd584f432ac9ded955c7ee（関数 0xf65463e1）。1 ブロックは約 0.83 秒。
- 大きい順 14 件の健全度：1 ブロック前に割れていたのは 12 件、5 ブロック前は 5 件、10 ブロック（約 8 秒）前は 4 件、30 ブロック前は 0 件。残り 2 件は読めなかった。

証拠の取引：0xff7d976ee6c30398f50a94d85b66e87eb58b6dbeb44de9d30f5ded0feb367db6、0x0769b6ce53b2efc5d1399d55e348e964175353abd9df62bd00d80c6ff054c067、0x612a38c2da5250eac1598fbac02f0d0f68d66a980f4bb23e2701c5b92cabfc59

## 判定：**深掘りする（作る候補 1 位の見込み）**
- 元手はフラッシュローンでよい。担保は WAVAX・BTC.b・WETH.e で、受領書の相手は DEX で売って USDC・USDt だけが残っている。
- 12-05 の値下がりの日の額で、ふだんの日の額ではない。45 日分を依頼 scout-20261223-1245-aavev4-liq-* に出した（答え待ち）。
- Optimism・Ethereum の受領書と長さは、この後に足す。
