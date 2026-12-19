| 判定 | チェーン | 送り主 | 呼び出し先 | 証拠 | 答え | 種類 | 差し引き（安定・WETH） | 他に増えた | ガス(native) | 関数 | ノートの手口・主張 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 深掘り候補 | ethereum | 0xee33d083 | 0x881d4023 | 3 | 2 | loop_pos1 swap1 | USDT+1618 | 0x26e550ac | 0.0017 | 0x5f575529 | selector 0x5f575529（全取引の流し見で検出）（呼び出し先 0x 59 回 2020.64$ |
| まねない見込み（片方向の売買・値動き持ち） | base | 0xa0280c52 | 0x9ee35bf1 | 3 | 2 | swap2 | USDC+1060 | - | 3.8e-06 | 0xa026383e | selector 0xa026383e（全取引の流し見で検出）（呼び出し先 0x 33 回 586.3$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x5c17dcc3 | 0xd322a490 | 3 | 2 | swap2 | WETH+403 | - | 0.00097 | 0x80500d20 | selector 0x80500d20（全取引の流し見で検出）（呼び出し先 0x 10 回 5476.12$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x7ed3da61 | 0xd322a490 | 3 | 2 | swap2 | WETH+403 | - | 0.00097 | 0x80500d20 | selector 0x80500d20（全取引の流し見で検出）（呼び出し先 0x 9 回 5144.45$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x998375ac | 0xd322a490 | 3 | 2 | swap2 | WETH+403 | - | 0.00097 | 0x80500d20 | selector 0x80500d20（全取引の流し見で検出）（呼び出し先 0x 8 回 4789.02$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0xc132e158 | 0x2f68417a | 3 | 3 | swap3 | USDT-1086 WETH+8.12 USDC-1.1e+04 | - | 0.002 | 0x9e3fb61b | selector 0x9e3fb61b（全取引の流し見で検出）（呼び出し先 0x 7 回 473.21$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x521e4189 | 0xeff6cb8b | 3 | 3 | swap3 | WETH+7.316 USDC-1.055e+04 | - | 0.00012 | 0x92928cad | selector 0x92928cad（全取引の流し見で検出）（呼び出し先 0x 27 回 4515.47$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0xcfd1ef20 | 0x1b6257ca | 3 | 2 | swap2 | WETH+3.559 USDC-5000 | - | 0.0011 | 0x9be111d1 | selector 0x9be111d1（全取引の流し見で検出）（呼び出し先 0x 10 回 2283.28$ |
| まねない見込み（片方向の売買・値動き持ち） | bsc | 0x67799576 | 0x2fba633d | 3 | 2 | swap2 | WBNB+2.149 USDT-969.8 | - | 1.4e-05 | 0x4b3499cb | selector 0x4b3499cb（全取引の流し見で検出）（呼び出し先 0x 37 回 625.89$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x41194de3 | 0x1b6257ca | 3 | 2 | swap2 | WETH+0.2929 | - | 0.0024 | 0x9be111d1 | selector 0x9be111d1（全取引の流し見で検出）（呼び出し先 0x 10 回 2669.56$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0xd8cb9d13 | 0x1b6257ca | 3 | 2 | swap2 | WETH+0.2929 | - | 0.0024 | 0x9be111d1 | selector 0x9be111d1（全取引の流し見で検出）（呼び出し先 0x 9 回 2280.69$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x02393bc4 | 0x2f68417a | 3 | 3 | swap3 | USDT-100 WETH+0.2551 USDC-319.4 | 0x85f17cf9 | 0.00065 | 0xedad400c | selector 0xedad400c（全取引の流し見で検出）（呼び出し先 0x 18 回 799.32$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x7c11d8f6 | 0x709de0b9 | 3 | 2 | swap2 | WETH+0.2472 DAI-350 | - | 0.00087 | 0x17567b42 | selector 0x17567b42（全取引の流し見で検出）（呼び出し先 0x 40 回 872.56$ |
| 答え待ち | base | 0x01c2fceb | 0xe4a42541 | 3 | 0 | - | - | - | 0 |  | selector 0x42377c20（全取引の流し見で検出）（呼び出し先 0x 28 回 729.18$ |
| 答え待ち | base | 0x76cb971c | 0x517f3765 | 1 | 0 | - | - | - | 0 |  | selector 0xf668e219（全取引の流し見で検出）（呼び出し先 0x 1 回 526.51$ |
| まねない見込み（公開の入口：plausible の送り主 20 人） | bsc | 0x0024876d | 0x1de460f3 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 11.5812$ |
| まねない見込み（公開の入口：plausible の送り主 20 人） | bsc | 0x00b87051 | 0x1de460f3 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 17.4703$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x0177fc7b | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -58.6776$ |
| 答え待ち | bsc | 0x01a21c85 | 0x27f24035 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 51.9771$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x01af5ed5 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 24.2899$ |
| 答え待ち | bsc | 0x0fcd26e6 | 0x0fcd26e6 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.053$ |
| まねない見込み（公開の入口：plausible の送り主 11 人） | bsc | 0x11fcb641 | 0x57b70edd | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.3938$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x147b63b6 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.3813$ |
| まねない見込み（公開の入口：plausible の送り主 8 人） | bsc | 0x14c0a2e6 | 0xb585639f | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 2 回 0.0862$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x14f5376a | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 21.7927$ |
| 答え待ち | bsc | 0x150b9592 | 0xd9c500df | 3 | 0 | - | - | - | 0 |  | selector 0x24856bc3（全取引の流し見で検出）（呼び出し先 0x 48 回 310.28$ |
| まねない見込み（公開の入口：plausible の送り主 11 人） | bsc | 0x1531812a | 0x57b70edd | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.3679$ |
| 答え待ち | bsc | 0x1781b814 | 0xacce36f5 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 2.5238$ |
| まねない見込み（公開の入口：plausible の送り主 20 人） | bsc | 0x19454da6 | 0x1de460f3 | 2 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 2 回 24.8949$ |
| 答え待ち | bsc | 0x1cf157e2 | 0xacce36f5 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.2736$ |
| まねない見込み（公開の入口：plausible の送り主 8 人） | bsc | 0x1d799692 | 0x07964f13 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.2968$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x1d807fbc | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.0294$ |
| 答え待ち | bsc | 0x1eeaca57 | 0x7139dd70 | 1 | 0 | - | - | - | 0 |  | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 2.1725$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x1f1c027c | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 0.0$ |
| まねない見込み（公開の入口：plausible の送り主 11 人） | bsc | 0x215a3231 | 0x57b70edd | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.3842$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x21a73712 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0621$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x2420f575 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 23.0659$ |
| 答え待ち | bsc | 0x263620e5 | 0xb4c62e73 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 2 回 0.0658$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x28b35532 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.2156$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x28b98458 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 6.0283$ |
| 答え待ち | bsc | 0x2a5a0fa0 | 0xb300000b | 3 | 0 | - | - | - | 0 |  | selector 0x810c705b（全取引の流し見で検出）（呼び出し先 0x 12 回 74.01$ |
| まねない見込み（公開の入口：plausible の送り主 20 人） | bsc | 0x2c9c38ee | 0x1de460f3 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.2228$ |
| まねない見込み（公開の入口：plausible の送り主 4 人） | bsc | 0x2d560d2d | 0xf09bef60 | 3 | 0 | - | - | - | 0 |  | selector 0xead6f976（全取引の流し見で検出）（呼び出し先 0x 58 回 556.41$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x2d585051 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.3044$ |
| 答え待ち | bsc | 0x2ea04d6c | 0x894bf911 | 3 | 0 | - | - | - | 0 |  | selector 0x7b6ec27f（全取引の流し見で検出）（呼び出し先 0x 14 回 649.34$ |
| 答え待ち | bsc | 0x2f285fc1 | 0xe5782a49 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 8.5217$ |
| まねない見込み（公開の入口：plausible の送り主 20 人） | bsc | 0x2fb62bab | 0x1de460f3 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 2.5767$ |
| まねない見込み（公開の入口：plausible の送り主 2 人） | bsc | 0x33d4e52b | 0x278d858f | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.1904$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x354465c1 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0633$ |
| 答え待ち | bsc | 0x36c8e7db | 0xaaaaab5a | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0128$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x372e0bdc | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 59.0487$ |
| 答え待ち | bsc | 0x382eae6e | 0x26f807a5 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 3 回 -0.3321$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x3a5b814e | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.5085$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x3b8cfdd9 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0296$ |
| 答え待ち | bsc | 0x3c25b205 | 0xb096b052 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 1047125.8071$ |
| 答え待ち | bsc | 0x3d25738a | 0xf782d4d3 | 1 | 0 | - | - | - | 0 |  | selector 0x4559b892（全取引の流し見で検出）（呼び出し先 0x 1 回 22.72$ |
| 答え待ち | bsc | 0x3ddcab8a | 0x894bf911 | 3 | 0 | - | - | - | 0 |  | selector 0x7b6ec27f（全取引の流し見で検出）（呼び出し先 0x 10 回 642.15$ |
| まねない見込み（公開の入口：plausible の送り主 11 人） | bsc | 0x3e6cc40a | 0x57b70edd | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.7359$ |
| 答え待ち | bsc | 0x3f5b17a6 | 0xd9c500df | 3 | 0 | - | - | - | 0 |  | selector 0x24856bc3（全取引の流し見で検出）（呼び出し先 0x 47 回 308.42$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x40b67887 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 21.6161$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x412786c9 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0284$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x4244558a | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.0838$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x448d9fa4 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.2139$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x45ee15cb | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0057$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x4c0b111f | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.3483$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x4c874ed4 | 0x10ed43c7 | 2 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 2 回 0.0384$ |
| まねない見込み（公開の入口：plausible の送り主 7 人） | bsc | 0x4d1ca44c | 0x29be31e7 | 3 | 0 | - | - | - | 0 |  | selector 0x00000001（全取引の流し見で検出）（呼び出し先 0x 43 回 349.87$ |
| 答え待ち | bsc | 0x4e3f2506 | 0x4e3f2506 | 1 | 0 | - | - | - | 0 |  | selector 0x34fcd5be（全取引の流し見で検出）（呼び出し先 0x 1 回 70.2$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x4e865cc0 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0461$ |
| まねない見込み（公開の入口：plausible の送り主 11 人） | bsc | 0x4f622133 | 0x57b70edd | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -1.4057$ |
| 答え待ち | bsc | 0x4f8db164 | 0x2f6e12ad | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 10.2672$ |
| まねない見込み（公開の入口：plausible の送り主 20 人） | bsc | 0x4fff5b38 | 0x1de460f3 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 15.3934$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x50900756 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0441$ |
| 答え待ち | bsc | 0x50c1813b | 0xaaaaab5a | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0128$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x50da46d8 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 18.0515$ |
| 答え待ち | bsc | 0x50fa7197 | 0x4803a111 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -11.5549$ |
| 答え待ち | bsc | 0x5227198b | 0xe5782a49 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 1.7613$ |
| 答え待ち | bsc | 0x522a5dd3 | 0x6fe3f898 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0033$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x532f47cc | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.3516$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x541e3d04 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0103$ |
| 答え待ち | bsc | 0x5594115b | 0x7a4a5c91 | 2 | 0 | - | - | - | 0 |  | selector 0xdd46508f（全取引の流し見で検出）（呼び出し先 0x 2 回 3007.91$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x55aecb4c | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.0614$ |
| まねない見込み（公開の入口：plausible の送り主 8 人） | bsc | 0x55fc2277 | 0x07964f13 | 1 | 0 | - | - | - | 0 |  | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 8.7434$ |
| 答え待ち | bsc | 0x56ad26e3 | 0xaaaaab5a | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0115$ |
| 答え待ち | bsc | 0x56f7a7a3 | 0x29493fde | 3 | 0 | - | - | - | 0 |  | selector 0x36e3ab34（全取引の流し見で検出）（呼び出し先 0x 31 回 7.7$ |
| まねない見込み（公開の入口：plausible の送り主 20 人） | bsc | 0x5744b8f2 | 0x1de460f3 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 25.2026$ |
| まねない見込み（公開の入口：plausible の送り主 4 人） | bsc | 0x577e07ca | 0xf09bef60 | 3 | 0 | - | - | - | 0 |  | selector 0xead6f976（全取引の流し見で検出）（呼び出し先 0x 46 回 457.43$ |
| まねない見込み（公開の入口：plausible の送り主 7 人） | bsc | 0x58657450 | 0x29be31e7 | 3 | 0 | - | - | - | 0 |  | selector 0x00000001（全取引の流し見で検出）（呼び出し先 0x 45 回 350.6$ |
| まねない見込み（公開の入口：plausible の送り主 8 人） | bsc | 0x58b31c3b | 0x07964f13 | 1 | 0 | - | - | - | 0 |  | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 91.5604$ |
| まねない見込み（公開の入口：plausible の送り主 11 人） | bsc | 0x58e6620f | 0x57b70edd | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -1.1673$ |
| 答え待ち | bsc | 0x595db43f | 0x45a6a2ec | 1 | 0 | - | - | - | 0 |  | selector 0x038fd96c（全取引の流し見で検出）（呼び出し先 0x 1 回 4.88$ |
| 答え待ち | bsc | 0x5b32c7d2 | 0xaaaaab5a | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0106$ |
| 答え待ち | bsc | 0x5b33e6cb | 0x5b33e6cb | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0084$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x5b4d0388 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 1.653$ |
| 答え待ち | bsc | 0x5e55b056 | 0x7139dd70 | 1 | 0 | - | - | - | 0 |  | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 2.9332$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x5e7381b4 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0104$ |
| 答え待ち | bsc | 0x5ff0247e | 0x249cc488 | 1 | 0 | - | - | - | 0 |  | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 4.5811$ |
| まねない見込み（公開の入口：plausible の送り主 2 人） | bsc | 0x60e21514 | 0x278d858f | 3 | 0 | - | - | - | 0 |  | selector 0x0dac3134（全取引の流し見で検出）（呼び出し先 0x 370 回 2268.67$ |
| まねない見込み（公開の入口：plausible の送り主 7 人） | bsc | 0x64fda118 | 0x29be31e7 | 3 | 0 | - | - | - | 0 |  | selector 0x00000001（全取引の流し見で検出）（呼び出し先 0x 38 回 348.73$ |
| まねない見込み（公開の入口：plausible の送り主 20 人） | bsc | 0x6572bc35 | 0x1de460f3 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 10.9321$ |
| 答え待ち | bsc | 0x692bd464 | 0xe2ce6ab8 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 2 回 7.6987$ |
| まねない見込み（公開の入口：plausible の送り主 20 人） | bsc | 0x6c971c4b | 0x1de460f3 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 13.5983$ |
| 答え待ち | bsc | 0x6cb2d0ae | 0x3508dca9 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 15.4705$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x6db23ffa | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 13.2721$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x6df2932b | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.1137$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x6e8e11d5 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.3521$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x70f81edb | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.1804$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x73fe6031 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 11.4285$ |
| 答え待ち | bsc | 0x74a4558b | 0xa86b7b91 | 1 | 0 | - | - | - | 0 |  | selector 0xd1003900（全取引の流し見で検出）（呼び出し先 0x 1 回 0.44$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x78a1f72c | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 8.2361$ |
| まねない見込み（公開の入口：plausible の送り主 20 人） | bsc | 0x78eec63e | 0x1de460f3 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 1.0132$ |
| 答え待ち | bsc | 0x79bef7bd | 0x13f4ea83 | 3 | 0 | - | - | - | 0 |  | selector 0xb858183f（全取引の流し見で検出）（呼び出し先 0x 21 回 32.52$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x7a169942 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 1.1089$ |
| 答え待ち | bsc | 0x7b505e04 | 0x3508dca9 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0368$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x7d6931b2 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.0129$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x7e617ce9 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.5026$ |
| 答え待ち | bsc | 0x7f59ff38 | 0x926486ea | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.005$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x80dde880 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 4.0798$ |
| まねない見込み（公開の入口：plausible の送り主 11 人） | bsc | 0x816e5821 | 0x57b70edd | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.3849$ |
| 答え待ち | bsc | 0x8633a0ce | 0xe89c6089 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 1.4245$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x87691db2 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -6.8893$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x8834bb20 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0541$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x8a530cbc | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.0494$ |
| 答え待ち | bsc | 0x8b5649db | 0x415ed6cc | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 9.7106$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x8b6f0f70 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 2.7223$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x8dcbcc9d | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0788$ |
| まねない見込み（公開の入口：plausible の送り主 20 人） | bsc | 0x90a120e1 | 0x1de460f3 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 8.3205$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x929bfee1 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0429$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x94c7aef9 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 2.7656$ |
| まねない見込み（公開の入口：plausible の送り主 20 人） | bsc | 0x95406cfd | 0x1de460f3 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 12.0678$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x95b86a8b | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0207$ |
| まねない見込み（公開の入口：plausible の送り主 4 人） | bsc | 0x962a21cd | 0xf09bef60 | 3 | 0 | - | - | - | 0 |  | selector 0xead6f976（全取引の流し見で検出）（呼び出し先 0x 50 回 511.48$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x97eebd8c | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0032$ |
| 答え待ち | bsc | 0x997b6825 | 0x5994814f | 1 | 0 | - | - | - | 0 |  | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 0.0$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x9a075968 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0835$ |
| 答え待ち | bsc | 0x9a77c28a | 0xbde91d62 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.063$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x9acb2948 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.0367$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x9ae3e1a3 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0614$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x9be99603 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 45.144$ |
| まねない見込み（公開の入口：plausible の送り主 11 人） | bsc | 0x9c14538b | 0x57b70edd | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.7495$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0x9d227bbc | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 1.0209$ |
| 答え待ち | bsc | 0x9fc6858a | 0x2b214a66 | 3 | 0 | - | - | - | 0 |  | selector 0x8e8c0d6f（全取引の流し見で検出）（呼び出し先 0x 16 回 7.57$ |
| 答え待ち | bsc | 0xa283bbec | 0xbde91d62 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0078$ |
| 答え待ち | bsc | 0xa4221486 | 0xa4221486 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0513$ |
| まねない見込み（公開の入口：plausible の送り主 7 人） | bsc | 0xa46c7752 | 0x29be31e7 | 3 | 0 | - | - | - | 0 |  | selector 0x00000001（全取引の流し見で検出）（呼び出し先 0x 30 回 375.71$ |
| 答え待ち | bsc | 0xa6ba9394 | 0xa6ba9394 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0085$ |
| まねない見込み（公開の入口：plausible の送り主 20 人） | bsc | 0xa83b73f5 | 0x1de460f3 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 121.6398$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0xab4f62d0 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.0292$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0xab8b57ce | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 2.6719$ |
| まねない見込み（公開の入口：plausible の送り主 8 人） | bsc | 0xab95c617 | 0xb585639f | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 2 回 0.03$ |
| まねない見込み（公開の入口：plausible の送り主 11 人） | bsc | 0xabdbbe01 | 0x57b70edd | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -1.1766$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0xad94ee77 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0024$ |
| まねない見込み（公開の入口：plausible の送り主 20 人） | bsc | 0xade30b9f | 0x1de460f3 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 31.9718$ |
| 答え待ち | bsc | 0xaf40adb8 | 0xbde91d62 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.012$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0xb266ef18 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.0981$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0xb4960af0 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 167.2924$ |
| 答え待ち | bsc | 0xb743d3f5 | 0x5994814f | 3 | 0 | - | - | - | 0 |  | selector 0xf2c42696（全取引の流し見で検出）（呼び出し先 0x 26 回 166.21$ |
| 答え待ち | bsc | 0xb904a990 | 0xd6be068f | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.0003$ |
| 答え待ち | bsc | 0xb9b017a6 | 0xbc35a414 | 3 | 0 | - | - | - | 0 |  | selector 0xc46bb5f8（全取引の流し見で検出）（呼び出し先 0x 23 回 34.55$ |
| まねない見込み（公開の入口：plausible の送り主 7 人） | bsc | 0xba1657ba | 0x29be31e7 | 3 | 0 | - | - | - | 0 |  | selector 0x00000001（全取引の流し見で検出）（呼び出し先 0x 32 回 400.13$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0xbcee3bb6 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.7389$ |
| 答え待ち | bsc | 0xbd14d2a8 | 0xe2fa480b | 3 | 0 | - | - | - | 0 |  | selector 0x67656e33（全取引の流し見で検出）（呼び出し先 0x 95 回 3414.85$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0xbd50716f | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.1405$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0xbf21a8f8 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 4.9447$ |
| まねない見込み（公開の入口：plausible の送り主 11 人） | bsc | 0xc03410e7 | 0x57b70edd | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -1.1834$ |
| まねない見込み（公開の入口：plausible の送り主 8 人） | bsc | 0xc0a4aba7 | 0xb585639f | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.0033$ |
| まねない見込み（公開の入口：plausible の送り主 8 人） | bsc | 0xc1c71835 | 0xb585639f | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 3 回 1.5199$ |
| 答え待ち | bsc | 0xc2b15f7e | 0x7dcb05c5 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 2 回 1.32$ |
| まねない見込み（公開の入口：plausible の送り主 8 人） | bsc | 0xc332afbd | 0x07964f13 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0792$ |
| まねない見込み（公開の入口：plausible の送り主 4 人） | bsc | 0xc3647e28 | 0xf09bef60 | 3 | 0 | - | - | - | 0 |  | selector 0xead6f976（全取引の流し見で検出）（呼び出し先 0x 63 回 1200.34$ |
| まねない見込み（公開の入口：plausible の送り主 7 人） | bsc | 0xc3fff65a | 0x29be31e7 | 3 | 0 | - | - | - | 0 |  | selector 0x00000001（全取引の流し見で検出）（呼び出し先 0x 36 回 398.76$ |
| まねない見込み（公開の入口：plausible の送り主 8 人） | bsc | 0xc661ebb3 | 0x07964f13 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.1903$ |
| まねない見込み（公開の入口：plausible の送り主 8 人） | bsc | 0xc72310cf | 0xb585639f | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.0006$ |
| 答え待ち | bsc | 0xc76beff4 | 0x6a8eb670 | 1 | 0 | - | - | - | 0 |  | cross-venue-split 型の候補: Swap tx の送信者トークン 1 回 1.5902$ |
| 答え待ち | bsc | 0xc912027e | 0x52f9eea3 | 1 | 0 | - | - | - | 0 |  | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 0.0$ |
| まねない見込み（公開の入口：plausible の送り主 20 人） | bsc | 0xcae60766 | 0x1de460f3 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 13.267$ |
| まねない見込み（公開の入口：plausible の送り主 20 人） | bsc | 0xd098dc86 | 0x1de460f3 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 1.5787$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0xd77d5300 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0471$ |
| まねない見込み（公開の入口：plausible の送り主 8 人） | bsc | 0xdcfcf981 | 0x07964f13 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.164$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0xdfe295f4 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.6188$ |
| 答え待ち | bsc | 0xe04723b8 | 0x1a0a18ac | 1 | 0 | - | - | - | 0 |  | selector 0x3593564c（全取引の流し見で検出）（呼び出し先 0x 1 回 462.21$ |
| まねない見込み（公開の入口：plausible の送り主 8 人） | bsc | 0xe064a0e7 | 0xb585639f | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 3 回 0.0577$ |
| まねない見込み（公開の入口：plausible の送り主 8 人） | bsc | 0xe25cc1bd | 0xb585639f | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 2 回 0.2196$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0xe2c4c415 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 7.7911$ |
| 答え待ち | bsc | 0xe3a993d0 | 0xb300000b | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.167$ |
| 答え待ち | bsc | 0xe571759d | 0x0ed943ce | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.004$ |
| まねない見込み（公開の入口：plausible の送り主 7 人） | bsc | 0xe59d46d5 | 0x29be31e7 | 3 | 0 | - | - | - | 0 |  | selector 0x00000001（全取引の流し見で検出）（呼び出し先 0x 66 回 337.27$ |
| 答え待ち | bsc | 0xe65edc9a | 0xbc35a414 | 3 | 0 | - | - | - | 0 |  | selector 0xc46bb5f8（全取引の流し見で検出）（呼び出し先 0x 30 回 40.94$ |
| まねない見込み（公開の入口：plausible の送り主 8 人） | bsc | 0xe742285a | 0x07964f13 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 0.0571$ |
| まねない見込み（公開の入口：plausible の送り主 20 人） | bsc | 0xe9550ccc | 0x1de460f3 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 15.957$ |
| まねない見込み（公開の入口：plausible の送り主 11 人） | bsc | 0xe9b87a29 | 0x57b70edd | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -1.902$ |
| 答え待ち | bsc | 0xeb3a5c78 | 0x894bf911 | 3 | 0 | - | - | - | 0 |  | selector 0x7b6ec27f（全取引の流し見で検出）（呼び出し先 0x 18 回 657.67$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0xec05f7e8 | 0x10ed43c7 | 2 | 0 | - | - | - | 0 |  | Swap/LiquidationCall の receipt 観測（トークン純増 2 回 0.0$ |
| 答え待ち | bsc | 0xed2243c8 | 0xda012034 | 1 | 0 | - | - | - | 0 |  | selector 0xdd9d4fa0（全取引の流し見で検出）（呼び出し先 0x 1 回 1.37$ |
| 答え待ち | bsc | 0xed22cef2 | 0xe2ce6ab8 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0194$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0xefcbad24 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.059$ |
| まねない見込み（公開の入口：plausible の送り主 8 人） | bsc | 0xf0568d8d | 0xb585639f | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0137$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0xf2f3c008 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 0.0$ |
| 答え待ち | bsc | 0xf4c21a1c | 0x0ed943ce | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0744$ |
| 答え待ち | bsc | 0xf4efc353 | 0x415ed6cc | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 14.1674$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0xf57e59de | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 15.0254$ |
| まねない見込み（公開の入口：plausible の送り主 20 人） | bsc | 0xf6001e87 | 0x1de460f3 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 1.8137$ |
| まねない見込み（公開の入口：plausible の送り主 20 人） | bsc | 0xf655c1ec | 0x1de460f3 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 29.9636$ |
| まねない見込み（公開の入口：plausible の送り主 20 人） | bsc | 0xf6d10037 | 0x1de460f3 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 21.8007$ |
| 答え待ち | bsc | 0xf728fb2c | 0x2fba633d | 3 | 0 | - | - | - | 0 |  | selector 0x4b3499cb（全取引の流し見で検出）（呼び出し先 0x 37 回 529.42$ |
| まねない見込み（公開の入口：plausible の送り主 70 人） | bsc | 0xf77532e2 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.0289$ |
| まねない見込み（公開の入口：plausible の送り主 8 人） | bsc | 0xfff8d79e | 0x07964f13 | 1 | 0 | - | - | - | 0 |  | Swap/LiquidationCall の receipt 観測（トークン純増 1 回 78.7135$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x30a26c28 | 0x88888888 | 3 | 2 | swap2 | - | 0x386c162c,0x762c6529,0x80850712,0xf6895551 | 0.001 | 0x9fa02c86 | selector 0x9fa02c86（全取引の流し見で検出）（呼び出し先 0x 8 回 480.21$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x41b45898 | 0xb300000b | 3 | 1 | swap1 | USDT-62.99 | 0xf72ae3e0 | 0.00015 | 0x810c705b | selector 0x810c705b（全取引の流し見で検出）（呼び出し先 0x 46 回 2099.71$ |
| 答え待ち | ethereum | 0x7280a1b9 | 0x45312ea0 | 3 | 0 | - | - | - | 0 |  | selector 0x5c9c18e2（全取引の流し見で検出）（呼び出し先 0x 11 回 839.79$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x84b3b137 | 0x87870bca | 3 | 3 | swap3 | USDC-8.756e+04 | 0x98c23e9d | 0.00084 | 0x02c205f0 | selector 0x02c205f0（全取引の流し見で検出）（呼び出し先 0x 9 回 1941.01$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x97045d23 | 0x87870bca | 3 | 3 | swap3 | USDC-1.135e+05 | 0x98c23e9d | 0.0013 | 0x02c205f0 | selector 0x02c205f0（全取引の流し見で検出）（呼び出し先 0x 10 回 1917.74$ |
| 答え待ち | ethereum | 0xa239fbd7 | 0xa239fbd7 | 1 | 0 | - | - | - | 0 |  | selector 0x99e1d016（全取引の流し見で検出）（呼び出し先 0x 1 回 442.4$ |
| 答え待ち | ethereum | 0xf3291e9d | 0x88888888 | 3 | 0 | - | - | - | 0 |  | selector 0xf06a07a0（全取引の流し見で検出）（呼び出し先 0x 18 回 390.56$ |
| 答え待ち | ethereum | 0xfdec89f6 | 0x9ee35bf1 | 3 | 0 | - | - | - | 0 |  | selector 0xa026383e（全取引の流し見で検出）（呼び出し先 0x 16 回 491.57$ |
