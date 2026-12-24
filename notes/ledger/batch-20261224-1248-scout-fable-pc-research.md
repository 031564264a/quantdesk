# research の単位の候補の仕分け（2026-12-24 12:48 JST、scout-fable-pc）

tools/scout_batch_research.py：research の単位 132 本（結果に取引なし 81 本）、拾った取引 383 件、新しい取引 24 件（optimism 22・ethereum 2）。
受領書は tools/rpc_quick.py（公開 RPC）で 24 件とも読んだ（同じ取引の依頼 scout-fable-pc-20261224-1245-research-optimism・-ethereum も出してある）。

| チェーン | 送り主 → 呼び出し先 | 回数 | 種類 | 差し引き（送り主＋呼び出し先） | 判定 |
|---|---|---|---|---|---|
| optimism | 5 人 → 0x551c92e9ffc4f3120f139533a8dcadd05fa8cb7d | 5 | DEX の輪（OP・WETH・WBTC） | +0.00000006〜+0.0023 OP/WETH、ガス 約 1e-8 ETH | 台帳にあり（12-18 のまとめ）。端数の速さ勝負・まねない |
| optimism | 4 件 → 0xabceebcc89004cef61c614b72afe5b12d71b0149 | 5 | DEX の輪 | +1.2e-8〜+5.1e-8 WETH | 台帳にあり（earners/optimism-0xabceebcc）。端数 |
| optimism | 3 人 → 0xf8f14c427485d26d2ec1b36edaeb171e36bd7ec3 | 3 | DEX の輪 | +1.1e-8〜+6.9e-8 WETH | 台帳にあり。端数 |
| optimism | 0x581a9a11… → 0xb359dc03… | 5 | 利用者の交換（OP ⇄ USDC） | 片側（OP 数百〜2,000 の出入り） | 入口を通した売り買い。まねない |
| optimism | 0xb95cfffa… → 0x9ee35bf1… | 2 | 交換（OP ±900） | 片側 | 台帳にあり。まねない |
| optimism | 0x7c04e0b3… → 0x68b34658…（SwapRouter02） | 2 | 利用者の交換（USDC.e → WETH） | 片側 | 公開の入口 |
| ethereum | 0x61289bc3… → 0x45a490cc… | 1 | NFT の買い（WETH −0.0616） | 片側 | まねない |
| ethereum | 0x2a246c8e… → 0x9008d19f…（CoW の決済） | 1 | 決済の係 | +0.50 USDC、ガス 0.00024 ETH | 許可制の係。まねない |

結論：受領書でプラスだった輪は全部、前からノートにある Optimism の端数の輪（1 回 0.01 ドル未満）。まねる相手 0。
