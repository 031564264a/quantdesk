# Alpha Homora v2 の位置を番号で全部読んだ（2026-12-25 05:13〜05:24 JST、scout-pc）

判定：**今は取れない（止まっている）。avalanche に割れた位置が 29 個残り、貸し手の信用枠が戻った時だけ開く**。まねる相手（取り手）は見つけていない。

## 仮説
てこ付きの LP の位置は番号（nextPositionId）で並ぶので、ログなしで全部読める。止まった契約に割れた位置が残っていないか。

## 測定（公開 RPC、latest。getPositionInfo → getBorrowETHValue・getCollateralETHValue）
| チェーン | 契約 | 位置 | 担保のある位置 | 借金のある位置 | 割れている | 値段が読めない |
|---|---|---|---|---|---|---|
| avalanche | 0x376d16C7dE138B01455a51dA79AD65806E9cd694 | 13,215 | 365 | 273（借金の合計 9,129、係の要因をかけた native 建て） | **29** | 10 |
| ethereum | 0xba5eBAf3fc1Fcca67147050Bf80462393814E54B | 3,234 | 185 | 18（合計 17.27） | 0 | 166 |
| fantom | 0x060E91A44f16DFcc1e2c427A0383596e1D2e886f | 1,275 | 117 | 0 | 0 | 117（全部） |

avalanche の大きい順（借金・担保は係の要因つき、native 建て）：
| 位置 | 借金 | 担保 | 担保の LP | 借りている通貨 |
|---|---|---|---|---|
| 12141 | 663.0 | 662.2 | PGL WETH.e/WAVAX 0x7c05d54f… | WAVAX 131.742・WETH.e 1.618 |
| 12370 | 272.4 | 270.0 | JLP USDt/WAVAX 0xbb4646a7… | USDt 1,540.604 |
| 13145 | 213.0 | 207.0 | PGL WBTC.e/USDC 0x9d86243a… | USDC 791.18・WBTC.e 0.007 |
| 12679 | 193.9 | 100.9 | PGL WAVAX/USDC 0x0e0100ab… | USDC 1,095.472 |
| 11767 | 166.4 | 141.2 | JLP WAVAX/USDC 0xf4003f4e… | USDC 939.775 |

## 取れない理由（無関係の番地からの eth_call）
- liquidate(位置, 通貨, 1000) は 6 位置とも「insufficient credit limit」で取り消し。
- 原因は清算の手前の accrue(通貨)。7 通貨（MIM・WETH.e・WBTC.e・USDt・USDC.e・WAVAX・USDC）とも同じ文で取り消す。貸し手 Iron Bank（Comptroller 0x2ee80614ccbc5e28654324a66a396458fa5cd7cc）が、この契約の信用枠を 7 市場のうち 6 市場で 1、MIM で 128.26 枚にしていて、借金はそれよりずっと大きい（例：WAVAX 2,263.6 枚・USDC 184,625 枚）。清算も返済も引き出しも、この関数を通る。
- 枠を変えられるのは貸し手の管理者だけ。**回り道は探さない**（CLAUDE.md 3）。

## 再開の条件
avalanche の accrue(WAVAX) が通るようになった時。tools/scout_batch_gatecheck.py の決まった番地の表に入れたので、「changed」と出たら開いている。
開いた直後にすること：29 位置を読み直し、担保の包み（ERC1155）をほどいて LP → 2 通貨に戻し、DEX で売れるかを 1 取引で試す（未確認）。

## 未確認
- いつ枠が 1 になったか、過去の清算の取り手、清算の上乗せの実際の額（係の要因の 3 つ目が 10,050〜10,250。これが上乗せかは読んでいない）。
- 値段の読めない 293 位置（ethereum 166・fantom 117・avalanche 10）の中身。
