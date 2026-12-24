# avalanche 0xe15aa18ec20a2bd677e3dae67256f5cbe2c6f16a（Aave V4 の清算。V3 とは別の契約・別のイベントで、quantdesk は見ていなかった）

## 要点（12-24 整理役。数字は下の本文の写し）
- 判定：**深掘りする → 作った（契約つき）**：fb_liq_aave4_avax（fb/2026-12-23-1400-fb_liq_aave4_avax）。
- 大きさ：Avalanche は 11-25〜12-23 に 71 件、うち 12-05 が 44 件・260,723 ドル。値下がりの日に固まり、ほかの日はほぼ 0。
- 速さ：証拠の 1 件は 約 8 秒 取れた。単位の側の測定では、大きい 40 件のうち 1 つ前のブロックで割れていたのは 27 件、5 つ前は 7 件。
- 他のチェーン：[Optimism](2026-12-23-optimism-aave-v4-etherfi-liquidation.md)・[Ethereum](2026-12-23-ethereum-aave-v4-liquidation.md)・[Base](2026-12-23-base-aave-v4-liquidation.md)。

（ここから下は書かれた順のまま）

2026-12-23 12:46 JST、scout-pc。値下がりの日にだけ増えるイベントを契約の番地から探す道具（tools/scout_batch_crashaddr.py）で見つけた。
notes・bots・requests に、この 4 つの契約の番地（Spoke）も清算の印も出てこない（12-23 12:41 に grep）。前に見たのは Base の V4 だけで、ふだんの 9 時間に 0 件だったので「作らない」としていた（fb/2026-12-20-2150）。

## 仮説
Aave V4 の清算は V3 の bot からは見えない（イベントの形も入口も違う）。V4 の貸し借りが育ったチェーンに、うちの見ていない清算がある。

## しくみ（測った）
- 清算の入口は Spoke という契約。イベントは `LiquidationCall(uint256,uint256,address,address,bool,uint256,uint256,(int256,int256,uint256),uint256,uint256,uint256)`＝**0x2a1f12d996f530f89d8038aa293f9fde81cac44b6dfd6225e3358d09b78a4a37**（担保の番号・借金の番号・借り手が topic）。
- 担保と借金はトークンの番地でなく番号。`getReserveCount()`・`getReserve(uint256)` で番号 → トークンが読める。健全度は `getUserAccountData(address)`（0xbf92857c。V3 と同じ番号だが、返す並びは違い、3 つ目が健全度）。
- `getLiquidationConfig()` は 3 チェーンとも（1.24, 0.9, 9000）。返済は健全度 1.24 に戻る額まで（清算の後の健全度が 1.2399〜1.24 で止まったものが 3 件）。健全度が 0.9 に近いほど取り分が増える形と読める（0.9・9000 の意味は名前からの推測）。

| チェーン | Spoke | 12-05 の 10 時間（00:00〜10:00 JST）の清算 |
|---|---|---|
| ethereum | 0x94e7a5dcbe816e498b89ab752661904e2f56c485・0x973a023a77420ba610f06b3858ad991df6d85a08 | 111 件・34 件 |
| **optimism** | 0xdffcc3536d932eb51df51a7f5fa407c4270d5308（番号は 30 個。担保の並びが ether.fi のカードの貸し借り 0x0078c5a4 とほぼ同じ） | **79 件以上**（7 区間中 3 区間は読めず） |
| **avalanche** | 0x435272ceff93a1e657e8abfdf0a13e95900a3a56（番号 0 WAVAX・1 BTC.b・2 USDC・3 USDt・4 WETH.e・5 EURC・6 0x9a5926fd） | 39 件（9 区間中 1 区間は読めず） |
| arc | 0xb843bdc3a87a05e77e07df9fe48928b3a34b134d（番号 0 USDC・1 EURC・2 0x171a4217（8 桁）・3 0x128cc466） | 11 件（40 区間中 12 区間は読めず） |
| arbitrum・ink・gnosis | — | 0 件（全区間） |
| base・bsc・monad・polygon・plasma・okb ほか | — | 公開ノードが断り、読めていない |

## 測った数字（Avalanche、送り主＋契約に残った額）
| 取引 | 返した額 | 残った額 | ガス | 割れていた長さ（前のブロックの健全度） |
|---|---|---|---|---|
| 0xff7d976ee6c30398f50a94d85b66e87eb58b6dbeb44de9d30f5ded0feb367db6 | 18,917 USDC | **+237.32 USDC** | 1.64 AVAX | **10 ブロック前から 0.9980**（30 ブロック前は 1.0303） |
| 0x915aae4858dfe686bbf58f9eaef3d9da13c670632e2677e45feb7d4e3c8ad39f | 9,914 USDt | +402.65 USDC | 27.5 AVAX | 1 ブロック前から 0.9967 |
| 0x0769b6ce53b2efc5d1399d55e348e964175353abd9df62bd00d80c6ff054c067 | 1,816 USDC | +64.61 USDC | 0.099 AVAX | 1 ブロック前だけ（0.9992） |
| 0x62b03f701f2425d7f4dcd3fc824431f338f0f02d2ebc223c8afbb13304c850ac | 1,653 USDt | +25.69 USDC | 2.51 AVAX | **20 ブロック前から 0.9911**（40 ブロック前は 1.0022） |
| 0xe14f49d2852a7d55421ac2e931d31e9628366d0b46cad7e452dbee8d778307f7 | 1,798 USDt | +60.51 USDt | 0.109 AVAX | 同じブロック（1 つ前は 1.0038） |
| 0x612a38c2da5250eac1598fbac02f0d0f68d66a980f4bb23e2701c5b92cabfc59 | 660 USDC | +52.86 USDC | 0.084 AVAX | 同じブロック（1 つ前は 1.0018） |
| 0xd67427fd9f7024d1095ba7e1b66e48e2138324e57b59f2329c7a693847a05980 | 17,459 USDt | 契約に残らない（行き先は未確認） | 2.2 AVAX | **10 ブロック前から 0.9905** |

- 取り手は 20 以上の送り主。多くが同じ契約 0x22e8fc5c853fc2adcfcd584f432ac9ded955c7ee（関数 0xf65463e1）。1 ブロックは約 0.83 秒。
- 大きい順 14 件の健全度：1 ブロック前に割れていたのは 11 件、5 ブロック前は 4 件、10 ブロック（約 8 秒）前は 3 件、30 ブロック前は 0 件。残り 2 件は読めなかった。

証拠の取引：0xff7d976ee6c30398f50a94d85b66e87eb58b6dbeb44de9d30f5ded0feb367db6、0x0769b6ce53b2efc5d1399d55e348e964175353abd9df62bd00d80c6ff054c067、0x612a38c2da5250eac1598fbac02f0d0f68d66a980f4bb23e2701c5b92cabfc59

## 判定：**深掘りする（作る候補 1 位の見込み）**
- 元手はフラッシュローンでよい。担保は WAVAX・BTC.b・WETH.e で、受領書の相手は DEX で売って USDC・USDt だけが残っている。
- 0xff7d976e を無関係に昔のブロックで流し直すと、1・2・3・5・10 ブロック前とも通り、20 ブロック前は止まる＝**約 8 秒 取れた**。
- Optimism は earners/2026-12-23-optimism-aave-v4-etherfi-liquidation、Ethereum は earners/2026-12-23-ethereum-aave-v4-liquidation。

## 日ごとの件数（13:00 に公開ノードで読んだ。借金はドルのトークンの分だけ）
| チェーン | 読んだ範囲 | 件数と返した額 |
|---|---|---|
| avalanche | 11-25〜12-23（読めない 0） | **71 件**。12-03 9 件・67,864、12-04 1 件・1,907、12-05 44 件・260,723、12-06 13 件・85,966、12-21 2 件・82。ほかの日はほぼ 0 |
| optimism | 11-13〜12-23（172 区間中 18 は読めず、多くは 1 つのノードだけの空） | **999 件**。11-15 93 件・18,300、11-21 76 件・30,287、12-03 94 件・51,259、**12-05 691 件・1,101,679** |
| ethereum | 11-15〜12-23（読めない 0） | **479 件**。11-21 78 件・3,035,374、12-03 56 件・860,965、12-05 273 件・13,500,626、12-15 11 件・10,967 |

値下がりの日に固まる。日付はブロック番号から割り出した（Avalanche は 2 点の間の割り算なので 1 日ほどずれることがある）。

## いまの大きさ（12-23 12:46）
Avalanche の Spoke の借金は 7,175,066 USDC・1,363,300 USDt・4,247 WAVAX・119 WETH.e。担保は 3,355,517 WAVAX・78.8 BTC.b ほか。

## 作るときに使うもの（コードと eth_call で確かめた）
- 入口：`liquidationCall(uint256 担保の番号, uint256 借金の番号, address 借り手, uint256 返す額, bool)`＝**0xc2fa746c**。Optimism ではこの番号で Spoke を直接呼んだ取引が 17 件あり、だれでも呼べる。
- 取り分：`getLiquidationBonus(uint256,address,uint256)`＝0x46fbf741。`getDynamicReserveConfig(uint256,uint32)`＝0xec17bb00 は（担保の率, 取り分の上限, 手数料）で、Avalanche は WAVAX 11000・BTC.b 10722・WETH.e 10555、手数料 1000（取り分の 1 割がプロトコルへ、と読んだ）。
- 借り手の一覧は、Spoke のイベントの借り手（topic）から作る。

## Arc（ガスは USDC で払う）
11 件・返済 約 12,300（USDC・EURC）。元手なしで残ったもの：0xdcbb06fecdf3a7358fddd36d6f82e5f5e3e61ab76d63e4138cbadb2c79daadae +40.19 USDC（ガス 0.126 USDC）、0x9801f267c9eef96ad30b48d120621cf37349d50828afdfd1ffdcb7c10c2566e3 +8.23 EURC、0x5f461f5f72ff583a8e924d67153cf820d46872ecbde514f06dfb76c15682f2e1 +6.56 USDC。健全度は 1〜2 ブロック前まで 1 より上＝速さ勝負。いまの借金は 4.06M USDC・43 万 EURC。
