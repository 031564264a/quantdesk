判定ごとの組数：値段待ち（swap） 20、値段待ち（未知トークンが増える） 2、まねない（公開の入口の利用者） 12

仕分けた取引 35 件（答え 6 件）、送り主×呼び出し先 34 組。

| 判定 | チェーン | 送り主 | 呼び出し先 | 回数 | 種類 | 差し引き（安定・WETH） | ガス(native) | 主な関数 | 例の取引 |
|---|---|---|---|---|---|---|---|---|---|
| 値段待ち（swap） | base | 0x515c7849 | 0xe4a42541 | 1 | swap1 | WETH+0.08808 | 2.47e-06 | 0x42377c20 | 0x34baac71d56e61cf… |
| 値段待ち（swap） | base | 0x0047621c | 0xe4a42541 | 1 | swap1 | USDC-241.5 | 3.73e-05 | 0x42377c20 | 0xa8275f5cc8e8c4e6… |
| 値段待ち（swap） | base | 0x00379b75 | 0xe4a42541 | 1 | swap1 | USDC-138.9 | 5.93e-06 | 0x42377c20 | 0xedaf7168c0d078f8… |
| 値段待ち（swap） | bsc | 0x81e357aa | 0xe03261c0 | 1 | swap1 | USDT-2.601e+04 | 3e-05 | 0x0d7a16c3 | 0x85c737813e8bd4e5… |
| 値段待ち（swap） | ethereum | 0xb725398c | 0x9588dd21 | 2 | swap2 | USDC-3500 WETH+0 | 0.00064 | 0x1cff79cd | 0x0ac8083c01409d5e… |
| 値段待ち（swap） | ethereum | 0x2b41a085 | 0x88888888 | 1 | swap1 | - | 0.000209 | 0x47f1de22 | 0x04bc917abc9a8376… |
| 値段待ち（swap） | ethereum | 0x9f02d36f | 0x8feab81d | 1 | swap1 | WETH+0.01215 | 4.89e-05 | 0x08298b5a | 0x191099f6e627b9e1… |
| 値段待ち（swap） | ethereum | 0x36f3848d | 0x8feab81d | 1 | swap1 | WETH+0.1496 | 4.82e-05 | 0x08298b5a | 0x199af2925167af35… |
| 値段待ち（swap） | ethereum | 0x5f7688e4 | 0x2f68417a | 1 | swap1 | USDC-164.3 WETH+0.1138 | 0.000117 | 0xedad400c | 0x20acfe29e679b79a… |
| 値段待ち（未知トークンが増える） | ethereum | 0x9395c27e | 0xba412d8b | 1 | loop_pos1 | - | 0.000493 | 0x39ecce49 | 0x219cfd74a483050f… |
| 値段待ち（swap） | ethereum | 0xed1c4425 | 0x8feab81d | 1 | swap1 | USDT-1 WETH+0.0006967 | 5.55e-05 | 0x08298b5a | 0x2ddfe3a2e9aecdc4… |
| 値段待ち（swap） | ethereum | 0xce1a59c7 | 0xba412d8b | 1 | swap1 | WETH+0.04228 | 0.000612 | 0x39ecce49 | 0x365d57c718b07376… |
| 値段待ち（swap） | ethereum | 0x37a0d442 | 0x88888888 | 1 | swap1 | - | 7.62e-05 | 0x47f1de22 | 0x66c992b52e4063fe… |
| 値段待ち（未知トークンが増える） | ethereum | 0x0328551e | 0xba412d8b | 1 | loop_pos1 | - | 0.000167 | 0x39ecce49 | 0x7e661ff3f0127e5c… |
| 値段待ち（swap） | ethereum | 0x91f39f0c | 0x2f68417a | 1 | swap1 | WETH+0.01609 | 0.000132 | 0xedad400c | 0x9eb1a2a8e194cdc7… |
| 値段待ち（swap） | ethereum | 0x4e2eb9da | 0x2f68417a | 1 | swap1 | WETH+0.00759 | 0.000115 | 0xedad400c | 0xc16d8ecb9bf5d75a… |
| 値段待ち（swap） | ethereum | 0x4a067dbd | 0x88888888 | 1 | swap1 | - | 8.59e-05 | 0x47f1de22 | 0xce263c460187668b… |
| 値段待ち（swap） | linea | 0xbf4ebea7 | 0xc47b8c00 | 1 | swap1 | - | 7.93e-06 | 0x69328dec | 0x20eb377611b93fc6… |
| 値段待ち（swap） | linea | 0x3d23ea1b | 0x31a239f3 | 1 | swap1 | - | 8.19e-06 | 0x80500d20 | 0x8b139d07d68fbd42… |
| 値段待ち（swap） | linea | 0x5644ca32 | 0x31a239f3 | 1 | swap1 | - | 8.19e-06 | 0x80500d20 | 0xc21b7875648b01e5… |
| 値段待ち（swap） | linea | 0xfb8e9b06 | 0x31a239f3 | 1 | swap1 | - | 8.88e-06 | 0x80500d20 | 0xf80956e05cae37e8… |
| 値段待ち（swap） | monad | 0x9fb2e866 | 0x9c76e91b | 1 | swap1 | - | 0.0673 | 0x827d6bd8 | 0xfa1eb61cb51d7f1a… |
| まねない（公開の入口の利用者） | bsc | 0x50506e2a | 0xf09bef60 | 1 | swap1 | USDT+78.16 | 1.97e-05 | 0xead6f976 | 0xd61de2b3993199c1… |
| まねない（公開の入口の利用者） | bsc | 0xfae3d896 | 0xf09bef60 | 1 | swap1 | USDT-139.9 | 1.65e-05 | 0xead6f976 | 0xfcc21d1c9cd7360a… |
| まねない（公開の入口の利用者） | hyperevm | 0x225ebe02 | 0xafbe3a3c | 1 | swap1 | - | 0.0194 | 0x0000008f | 0x2782ee77c8acddde… |
| まねない（公開の入口の利用者） | hyperevm | 0x7de358d2 | 0xafbe3a3c | 1 | swap1 | - | 0.000256 | 0x00560000 | 0x3ed837d1cc0ea0ae… |
| まねない（公開の入口の利用者） | hyperevm | 0xaef9f672 | 0xafbe3a3c | 1 | swap1 | - | 0.00708 | 0x0000008f | 0x56128d0e1ae9edf1… |
| まねない（公開の入口の利用者） | hyperevm | 0x763c77ce | 0xafbe3a3c | 1 | swap1 | - | 0.0181 | 0x0000008f | 0x594528cc9d9a1cec… |
| まねない（公開の入口の利用者） | hyperevm | 0x814de89e | 0xafbe3a3c | 1 | swap1 | - | 0.0135 | 0x0000008f | 0x70a827435fbc88e0… |
| まねない（公開の入口の利用者） | hyperevm | 0x6d1b9e61 | 0xafbe3a3c | 1 | swap1 | - | 0.0612 | 0x0000008f | 0x9794d4ebce319fb1… |
| まねない（公開の入口の利用者） | hyperevm | 0xa19dca96 | 0xafbe3a3c | 1 | swap1 | - | 0.0607 | 0x0000008f | 0xbbf6f6e134d03c11… |
| まねない（公開の入口の利用者） | hyperevm | 0xca372e59 | 0xafbe3a3c | 1 | swap1 | - | 0.00579 | 0x0000008f | 0xdc8c6921dd809401… |
| まねない（公開の入口の利用者） | hyperevm | 0xacdb2d4c | 0xafbe3a3c | 1 | swap1 | - | 0.000467 | 0x00560000 | 0xe0e8941bf6aed49b… |
| まねない（公開の入口の利用者） | hyperevm | 0x570056a2 | 0xafbe3a3c | 1 | swap1 | - | 0.000304 | 0x00560000 | 0xfe5856246b31b23b… |
