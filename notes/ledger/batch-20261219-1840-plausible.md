| 判定 | チェーン | 送り主 | 呼び出し先 | 証拠 | 答え | 種類 | 差し引き（安定・WETH） | 他に増えた | ガス(native) | 関数 | ノートの手口・主張 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 深掘り候補 | bsc | 0xbcc93303 | 0x57b70edd | 1 | 1 | loop_pos1 | USDT+8.562 | 0x5c401134 | 0.00012 | 0x07aba09d | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.4083$ |
| 深掘り候補 | bsc | 0x94cfa2d8 | 0x57b70edd | 1 | 1 | loop_pos1 | USDT+8.486 | 0x5c401134 | 0.00013 | 0x07aba09d | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.3769$ |
| 深掘り候補 | bsc | 0x704640f4 | 0x57b70edd | 1 | 1 | loop_pos1 | USDT+8.486 | 0x5c401134 | 0.00013 | 0x07aba09d | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.4064$ |
| 深掘り候補 | bsc | 0x6256d6e7 | 0x57b70edd | 1 | 1 | loop_pos1 | USDT+8.412 | 0x5c401134 | 0.00013 | 0x07aba09d | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.3847$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x55a7dcfb | 0x45312ea0 | 3 | 3 | swap3 | USDC-1.01e+06 USDT+1.001e+06 | 0x056b269e | 0.00037 | 0x5c9c18e2 | selector 0x5c9c18e2（全取引の流し見で検出）（呼び出し先 0x 10 回 602.4$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0xa0b9e327 | 0x6a000f20 | 3 | 2 | swap2 | USDT-1e+04 USDC+2.001e+04 | 0xb58e61c3 | 0.00039 | 0x876a02f6 | selector 0x876a02f6（全取引の流し見で検出）（呼び出し先 0x 8 回 636.82$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0xd5f8dd86 | 0x2f68417a | 3 | 1 | swap1 | WETH+0.2206 USDC-319.4 | - | 0.00015 | 0xedad400c | selector 0xedad400c（全取引の流し見で検出）（呼び出し先 0x 18 回 459.61$ |
| 答え待ち | base | 0x515c7849 | 0xe4a42541 | 3 | 0 | - | - | - | 0 |  | selector 0x42377c20（全取引の流し見で検出）（呼び出し先 0x 33 回 744.24$ |
| まねない見込み（公開の入口：plausible の送り主 1 人） | bsc | 0x08940137 | 0xf09bef60 | 3 | 0 | - | - | - | 0 |  | selector 0xead6f976（全取引の流し見で検出）（呼び出し先 0x 50 回 533.53$ |
| 答え待ち | bsc | 0x14d6da54 | 0x10ed43c7 | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.3348$ |
| まねない見込み（公開の入口：plausible の送り主 6 人） | bsc | 0x5e4ee534 | 0x57b70edd | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.3685$ |
| 答え待ち | bsc | 0x81e357aa | 0xe03261c0 | 1 | 0 | - | - | - | 0 |  | selector 0x0d7a16c3（全取引の流し見で検出）（呼び出し先 0x 1 回 1182.62$ |
| まねない見込み（公開の入口：plausible の送り主 6 人） | bsc | 0xd837b5df | 0x57b70edd | 1 | 0 | - | - | - | 0 |  | thin-pool backrun: 同一ブロック内で同じ PancakeSwa 1 回 -0.3924$ |
| 答え待ち | ethereum | 0x0c9f1112 | 0xba412d8b | 3 | 0 | - | - | - | 0 |  | selector 0x39ecce49（全取引の流し見で検出）（呼び出し先 0x 8 回 577.36$ |
| 答え待ち | ethereum | 0x103b6137 | 0x88888888 | 3 | 0 | - | - | - | 0 |  | selector 0x47f1de22（全取引の流し見で検出）（呼び出し先 0x 7 回 854.71$ |
| まねない見込み（片方向の売買・値動き持ち） | ethereum | 0x292811aa | 0x87870bca | 3 | 3 | swap3 | USDC-1.135e+05 | 0x98c23e9d | 0.0013 | 0x02c205f0 | selector 0x02c205f0（全取引の流し見で検出）（呼び出し先 0x 9 回 1898.52$ |
| 答え待ち | ethereum | 0x36f3848d | 0x8feab81d | 3 | 0 | - | - | - | 0 |  | selector 0x08298b5a（全取引の流し見で検出）（呼び出し先 0x 23 回 641.87$ |
| 答え待ち | ethereum | 0xb725398c | 0x9588dd21 | 2 | 0 | - | - | - | 0 |  | selector 0x1cff79cd（全取引の流し見で検出）（呼び出し先 0x 2 回 1066.0$ |
| 答え待ち | ethereum | 0xc8ee7b88 | 0x2f68417a | 3 | 0 | - | - | - | 0 |  | selector 0xedad400c（全取引の流し見で検出）（呼び出し先 0x 18 回 478.58$ |
