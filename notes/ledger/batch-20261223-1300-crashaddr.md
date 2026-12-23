# まとめ仕分け（2026-12-23 13:00 JST、scout-pc）

## 数
- 流し見の当たり 602,656 件（46,104 組。サーバーの値だけで仕分け）。深掘り候補の上位 100 組を受領書と突き合わせ：両側の売買 84、答え待ち 16。
- 受領書の依頼：gather 812・research 31・cand 3。**この回に届いて仕分けたのは 369 件**（243 組：値段待ち 113、公開の入口 111、増えない 18、深掘り候補 1＝optimism 0x06375bb1 の 0.00000015 WETH）。受領書からの新しい稼ぎ手は 0。
- research の単位：132 本を見た（取引の無いもの 76）。拾った取引 383 件、新しい 31 件を依頼。
- 値下がりの日とふだんの日の比べ：番地 6,029 個のうち base・bsc を除く 4,431 個。

## 新しく出た相手
| チェーン | 相手 | 何をしているか | 判定 |
|---|---|---|---|
| avalanche | 0xa8fcef0f・0x6ebfb347・0x1885c5dc・0x22e8fc5c | Aave V4 の清算 | **深掘りする**（earners/2026-12-23-avalanche-aave-v4-liquidation） |
| optimism | 0x039136ab・0x4661f836・0x65689d97・0x485ef327 | Aave V4（ether.fi）の清算 | 保留（earners/2026-12-23-optimism-aave-v4-etherfi-liquidation） |
| ethereum | 0x22330d95・0x5ec72d01・0xd1c6aca7・0x00acd500 | Aave V4 の清算 | 保留（earners/2026-12-23-ethereum-aave-v4-liquidation） |
| arc | 0x0251fc03・0xa8fcef0f | Aave V4 の清算 | 保留（速さ勝負） |
| optimism | 0x94e85e3d・0x5c0d6430・0x9f81f0ea・0x285d0eab | ether.fi の貸し借り 0x0078c5a4 の清算 | まねない（10 時間に 17 件・取り分 1〜3.5%） |
| polygon | 0xd1ff5951・0xd479770e・0x4d2fc167・0x05380b0a | 12-05 の Aave の清算の契約が自分で出す印。1 件 0.94〜2.87 ドル、ガス 0.55〜5.67 POL | 既知の取り合い |
| arbitrum | 0x77040b08（送り主 0x4bd35545） | Abracadabra の清算 | 保留（1 件 約 2 ドル） |

## 終えられなかったこと
- 値下がりの日の別の印 71 個（scout-20261223-1200-crash3-*）は、届いた分に Polygon の 56 件だけ。残りは答え待ち。
