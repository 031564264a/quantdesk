判定ごとの組数：値段待ち（swap） 7、値段待ち（未知トークンが増える） 1、まねない（増えない） 3

仕分けた取引 20 件（答え 7 件）、送り主×呼び出し先 11 組。

| 判定 | チェーン | 送り主 | 呼び出し先 | 回数 | 種類 | 差し引き（安定・WETH） | ガス(native) | 主な関数 | 例の取引 |
|---|---|---|---|---|---|---|---|---|---|
| 値段待ち（swap） | avalanche | 0x30b2b3b6 | 0xc4729e56 | 2 | swap2 | - | 0.00617 | 0x6bf2df86 | 0x61f3bb4cf3c01c3b… |
| 値段待ち（swap） | bsc | 0xa3329bfa | 0xa3329bfa | 2 | swap2 | USDT-20 | 3.32e-05 | 0x34fcd5be | 0x31d815ce259a2948… |
| 値段待ち（swap） | bsc | 0xc2c8bb7a | 0xdc264714 | 1 | swap1 | USDT+298.3 | 1.1e-05 | 0x3593564c | 0x000f8a84041dc4ce… |
| 値段待ち（swap） | ethereum | 0x38e59dcc | 0x9008d19f | 2 | loop_pos1 swap1 | USDC-0.0354 USDT+0.04659 WETH+4.74e-05 | 9.95e-05 | 0x13d79a0b | 0x2e309173999eac02… |
| 値段待ち（未知トークンが増える） | ethereum | 0x2a246c8e | 0x9008d19f | 2 | loop_pos2 | WETH+1.205e-05 | 6.91e-05 | 0x13d79a0b | 0x397d4fc3b206e4df… |
| 値段待ち（swap） | linea | 0x313bf921 | 0xc47b8c00 | 1 | swap1 | - | 5.83e-06 | 0x617ba037 | 0x04c33e61421ea608… |
| 値段待ち（swap） | polygon | 0xf59da789 | 0x25a4b842 | 2 | swap2 | - | 0.126 | 0xd286f3cf | 0x4be8aba1fb50b3e4… |
| 値段待ち（swap） | polygon | 0x92452ec1 | 0x8ca97f41 | 1 | swap1 | - | 0.0786 | 0xd9f0f7f5 | 0xd0ac36a941f22433… |
| まねない（増えない） | ethereum | 0x49406f6d | 0x9008d19f | 2 | loop_pos2 | USDT+0.00072 | 7.13e-05 | 0x13d79a0b | 0x19bac91abcf64944… |
| まねない（増えない） | ethereum | 0x1b2e668d | 0x9008d19f | 2 | loop_pos1 pay1 | USDC+0.01505 WETH-1.031e-06 | 0.000139 | 0x13d79a0b | 0x87a0309ad3b734f7… |
| まねない（増えない） | optimism | 0xa79c12bc | 0xbed703ac | 3 | flat2 loop_pos1 | WETH+4.855e-07 | 3.39e-08 | 0x43ade5aa | 0x5abb1f91c6b83693… |
