# research の単位の新しい取引 44 件と、流し見の候補 3 組（2026-12-25 01:12 JST、scout-pc）

research の単位 132 本（結果に取引なし 78 本）から、まだ頼んでいない 44 件を拾い、tools/scout_batch_quickrcpt.py で受領書まで読んだ（読めたのは 43 件。unichain 0x683125b3… は not_found）。

| チェーン | 相手 | 件数 | 測った差し引き（送り主＋宛先） | 判定 |
|---|---|---|---|---|
| ethereum | 0x1236c920… → 0xb1e4c92c…（0xdabcb7da、ブロック 26,701,074） | 1 | Aave v3 の清算（WETH 担保・USDT 12,910 の返済）。USDT +12.65 と WETH 0.5791（ほどいた）。送り主の ETH は 0.01738 → 0.01443（ガス 0.00294 だけ減る）、契約の ETH はブロックの後も 0。0.5791 ETH の行き先は読んでいない（ブロックの作り手への払いの見込み） | 既にノートあり（earners/ethereum-0xb1e4c92c）。手元に残ったのは USDT 12.65 まで＝速さ勝負、まねない |
| ethereum | CoW の精算 0x9008d19f… ほか | 7 | WETH +0.0000096〜+0.0461 など。精算の係の契約の残り（本人の利益ではない） | 係（許可制）＝まねない |
| ethereum・base・arbitrum | 口座の束ね（0x765e827f・0x1fad948c・0x3593564c） | 15 | ERC20 の差し引き 0、または利用者の両替 | まねない |
| ethereum | 0x323fb995…・0xf5c488c8…（→ 0x8f5835e9…、0x4a7cf362） | 2 | 送り主・宛先の差し引き 0、ガス 0.00035 ETH | まねない |
| polygon | 0x25a4b842…（0xd9f0f7f5・0xd286f3cf） | 6 | 1:1 のほどき（0x99a57e6c → 0xeb51d9a3） | 利用者（前の回と同じ） |
| mantle | 0xdf4eeb1d…・0xefd516e9… | 2 | 0x78c1b0c9 +0.384 枚／0xcabae6f6 +73（最小の単位）。ガス 0.234・0.123 MNT | 既にノートあり |
| gnosis | 0x07bf3459… → 0x6c69c1e8… | 1 | 0xe91d153e +0.02695・0x0ca4f555 +0.02、ガス 0.00116 xDAI | 端数 |
| gnosis・celo・linea・scroll・sonic・metis・bsc | 残り | 9 | 両替・端数（scroll は WETH +0.0000549 と +0.0000085、ガス 0.0000033） | まねない |

流し見の候補 3 組（ledger/batch-20261225-0112-hits-scout-pc）も受領書を 1 件ずつ読んだ：
- ethereum 0x98e97971…（自分あて 0x3f707e6b、24 時間で 4 回・流し見の額 360 ドル）：0x72934cd2… を 653.6 枚 Uniswap v4 で売って USDT 188.19＝売り。
- bsc 0x0aeefc46… → 0x16f1b9b3…：USDT 85.41 → WBNB 0.1951＝両替。
- unichain 0x9870c002… → 0xf22ca90b…：USDC 149.25 → 0x15d0e0c5… 2.164＝両替。

新しい稼ぎ手 0。
