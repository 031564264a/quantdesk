判定ごとの組数：深掘り候補 1、値段待ち（swap） 20、値段待ち（未知トークンが増える） 5、まねない（公開の入口の利用者） 24、まねない（増えない） 13

仕分けた取引 80 件（答え 14 件）、送り主×呼び出し先 63 組。

| 判定 | チェーン | 送り主 | 呼び出し先 | 回数 | 種類 | 差し引き（安定・WETH） | ガス(native) | 主な関数 | 例の取引 |
|---|---|---|---|---|---|---|---|---|---|
| 深掘り候補 | optimism | 0x06375bb1 | 0xabceebcc | 2 | loop_pos2 | WETH+4.777e-08 | 1.99e-08 | 0x05040000 | 0x01bc719b79434c7b… |
| 値段待ち（swap） | arbitrum | 0xacdb2d4c | 0x96daa0b8 | 1 | swap1 | USDC+2335 WETH-1.523 | 2.55e-06 | 0x000000e7 | 0xf328758ac1a24b26… |
| 値段待ち（swap） | arbitrum | 0xc2107b85 | 0x96daa0b8 | 1 | swap1 | USDC+1015 WETH-0.6626 | 2.43e-06 | 0x000000e7 | 0xf3d65d4ddbea6e2a… |
| 値段待ち（swap） | avalanche | 0xb0c7fc0f | 0x6131b5fa | 1 | swap1 | - | 0.004 | 0xe21fd0e9 | 0x880415be7a7bcdb3… |
| 値段待ち（swap） | base | 0xbd449451 | 0x6ff5693b | 1 | swap1 | USDC+67.85 | 9.55e-07 | 0x24856bc3 | 0xa5dc7cb21c802950… |
| 値段待ち（swap） | base | 0xa912e205 | 0x6ff5693b | 1 | swap1 | USDC+44.07 | 9.55e-07 | 0x24856bc3 | 0xb59a68cf6438c5fd… |
| 値段待ち（未知トークンが増える） | bsc | 0x7603da03 | 0x7603da03 | 2 | loop_pos2 | - | 0.00132 | 0x011002fc | 0x250a77ab990edf61… |
| 値段待ち（swap） | bsc | 0x5b4d0388 | 0x37dc44b6 | 1 | swap1 | - | 6.96e-06 | 0xc3b6d0a1 | 0x3a306b5f982cd875… |
| 値段待ち（swap） | bsc | 0x5cb758fe | 0x37dc44b6 | 1 | swap1 | - | 6.93e-06 | 0xc3b6d0a1 | 0xcbb03cc1214e0c30… |
| 値段待ち（swap） | ethereum | 0xc0ffeeba | 0xe08d97e1 | 1 | swap1 | DAI-1e-18 USDT-1e-06 | 0.000175 | 0x1d23a9c4 | 0x11b0907e52aa54b6… |
| 値段待ち（swap） | fantom | 0xa217bda8 | 0xf491e7b6 | 1 | swap1 | - | 0.000136 | 0x7ff36ab5 | 0xe2fee1179ea2fcb0… |
| 値段待ち（未知トークンが増える） | linea | 0x55d91845 | 0x53a73e7a | 1 | loop_pos1 | - | 8.79e-06 | 0x9d0225c9 | 0x59e214bc2e3c44c5… |
| 値段待ち（未知トークンが増える） | linea | 0xde0a99fb | 0x8e595231 | 1 | loop_pos1 | - | 1.09e-05 | 0x00000000 | 0x9a349096be33841e… |
| 値段待ち（未知トークンが増える） | mantle | 0xdf4eeb1d | 0x9208b0db | 2 | loop_pos2 | - | 1.26 | 0x3948af85 | 0x8e2d1b9e7d66e216… |
| 値段待ち（未知トークンが増える） | mantle | 0x52e7a70b | 0xf4f91eaa | 1 | loop_pos1 | - | 0.0245 | 0xa77d38fa | 0x9784bf513303b6ea… |
| 値段待ち（swap） | optimism | 0xdc7602e4 | 0x98374401 | 1 | swap1 | USDC+1072 WETH-0.7 | 5.89e-06 | 0x49c36c07 | 0x29e197f7ce3a7941… |
| 値段待ち（swap） | optimism | 0x1b824b73 | 0x98374401 | 1 | swap1 | USDC+2759 WETH-1.8 | 3.05e-05 | 0x49c36c07 | 0xe7b44bff72fdca4f… |
| 値段待ち（swap） | scroll | 0xdfcdc02f | 0x5ef1d466 | 1 | swap1 | - | 6.72e-07 | 0x00000000 | 0xc27786a5bfce1033… |
| 値段待ち（swap） | scroll | 0xdfcdc02f | 0x80e38291 | 1 | swap1 | - | 1.07e-06 | 0x2cc4081e | 0xeb5a2d1ed5b26a9c… |
| 値段待ち（swap） | soneium | 0xb5332a0b | 0x206d7fbb | 2 | swap2 | - | 1.61e-05 | 0xa5d4096b | 0x5f015845faf4b650… |
| 値段待ち（swap） | sonic | 0xdbdff0bd | 0x5543c617 | 3 | swap3 | - | 0.0297 | 0xa026383e | 0x0290ce04e51e4b23… |
| 値段待ち（swap） | sonic | 0xb923d281 | 0x5543c617 | 3 | swap3 | - | 0.0197 | 0xa026383e | 0x1659455223291de9… |
| 値段待ち（swap） | sonic | 0x5541b7d1 | 0x5543c617 | 3 | swap3 | - | 0.0885 | 0xa026383e | 0x2f0ab964ffa1f341… |
| 値段待ち（swap） | sonic | 0xb393768b | 0x5543c617 | 2 | swap2 | - | 0.0168 | 0xa026383e | 0xa12cc18068f36838… |
| 値段待ち（swap） | zksync | 0xb80d90fc | 0x2da10a1e | 2 | swap2 | - | 1.65e-05 | 0x2cc4081e | 0xaa53f811893a00a7… |
| 値段待ち（swap） | zksync | 0xb80d90fc | 0x46edecea | 1 | swap1 | - | 6.82e-06 | 0x08298b5a | 0xb2bd426528525c4c… |
| まねない（公開の入口の利用者） | arbitrum | 0x3799a37a | 0x278d858f | 1 | swap1 | USDC+1.143e+04 WETH-7.454 | 0.000257 | 0xa00597a0 | 0x71e86329d8a96aaa… |
| まねない（公開の入口の利用者） | arbitrum | 0x15b102f6 | 0x93c30e6e | 1 | flat1 | - | 4.86e-06 | 0xb2460c48 | 0x825d449c591f5847… |
| まねない（公開の入口の利用者） | arbitrum | 0xb4de4a40 | 0x93c30e6e | 1 | flat1 | - | 3.01e-06 | 0xb2460c48 | 0x86b772a0e24de9f3… |
| まねない（公開の入口の利用者） | arbitrum | 0xea767db0 | 0x93c30e6e | 1 | flat1 | - | 4.4e-06 | 0xb2460c48 | 0xcb35f067870dacfc… |
| まねない（公開の入口の利用者） | arbitrum | 0xc7f5b85b | 0x93c30e6e | 1 | flat1 | - | 3.53e-06 | 0xb2460c48 | 0xe22bdac6d82918f8… |
| まねない（公開の入口の利用者） | arbitrum | 0x1d85eafb | 0x93c30e6e | 1 | flat1 | - | 2.99e-06 | 0xb2460c48 | 0xe2fad53364296bb7… |
| まねない（増えない） | avalanche | 0x995be1ca | 0xde5c314a | 3 | flat3 | - | 0.00501 | 0xd0295134 | 0x19fc2d24ce8483cd… |
| まねない（増えない） | avalanche | 0x36d832b9 | 0x1ad5d102 | 3 | flat3 | - | 0.00322 | 0x40c10f19 | 0x2a834eef0dee8038… |
| まねない（増えない） | avalanche | 0x995be1ca | 0x6203c968 | 2 | flat2 | - | 0.00352 | 0xd0295134 | 0x4fb20d621e544cbd… |
| まねない（公開の入口の利用者） | base | 0x3ae66a51 | 0x9ee35bf1 | 1 | swap1 | USDC-372.6 | 2.37e-06 | 0xc714e838 | 0x188994769f670436… |
| まねない（公開の入口の利用者） | base | 0x4b74846c | 0x9ee35bf1 | 1 | swap1 | USDC-282.1 | 1.98e-06 | 0xc714e838 | 0x37be47b6acaa0afa… |
| まねない（公開の入口の利用者） | base | 0xbf360faf | 0x9ee35bf1 | 1 | swap1 | USDC-523.5 | 2.66e-06 | 0xa026383e | 0x529498334030248c… |
| まねない（公開の入口の利用者） | base | 0xb9e646b8 | 0x9ee35bf1 | 1 | swap1 | USDC-525.5 | 5.02e-06 | 0xa026383e | 0x6e5406ab061c0184… |
| まねない（公開の入口の利用者） | base | 0x0668373a | 0x9ee35bf1 | 1 | swap1 | USDC-167.2 | 4.13e-06 | 0xc714e838 | 0x73939c59de4a8be2… |
| まねない（公開の入口の利用者） | base | 0x3cef6b5d | 0x9ee35bf1 | 1 | swap1 | USDC-298.2 | 2.66e-06 | 0xc714e838 | 0x812bbc4e6d49f7ec… |
| まねない（公開の入口の利用者） | base | 0xa38515c9 | 0x9ee35bf1 | 1 | swap1 | USDC-234.3 | 2.64e-06 | 0xc714e838 | 0xa5fbbb13fa468d72… |
| まねない（公開の入口の利用者） | base | 0x9ac6d21f | 0x9ee35bf1 | 1 | swap1 | USDC-290 | 2.34e-06 | 0xc714e838 | 0xe5a69e2f8a93ce64… |
| まねない（増えない） | bsc | 0xb408de95 | 0xda987e74 | 1 | flat1 | - | 6.55e-06 | 0x2e1ceac2 | 0x9b375c5f5ee8f3e3… |
| まねない（増えない） | ethereum | 0x19c1dda1 | 0xa1bf34ef | 1 | flat1 | - | 0.000314 | 0x41080151 | 0x822fe100caf708ba… |
| まねない（増えない） | ink | 0x343b876f | 0x5567954c | 1 | pay1 | - | 6.45e-06 | 0xf9e4bab4 | 0x3a1916706f7e644c… |
| まねない（公開の入口の利用者） | optimism | 0x34202d1e | 0xf8f14c42 | 1 | flat1 | - | 3.8e-08 | 0x15479b28 | 0x012521db11132fc2… |
| まねない（公開の入口の利用者） | optimism | 0xe8bee3d1 | 0xf8f14c42 | 1 | flat1 | - | 9.08e-09 | 0x15479b28 | 0x0165e2815cb67a41… |
| まねない（公開の入口の利用者） | optimism | 0x7798aba7 | 0xf8f14c42 | 1 | flat1 | - | 8.06e-09 | 0x15479b28 | 0x186694b9adfea959… |
| まねない（公開の入口の利用者） | optimism | 0xa912d98d | 0x551c92e9 | 1 | loop_pos1 | WETH+7.057e-09 | 5.83e-09 | 0x00000000 | 0x255c31355ca1fa80… |
| まねない（増えない） | optimism | 0x88d458ad | 0x70fbad54 | 1 | loop_pos1 | WETH+7.113e-08 | 9.93e-09 | 0x2400099c | 0x5610532f78190fe0… |
| まねない（公開の入口の利用者） | optimism | 0xdf854c44 | 0x551c92e9 | 1 | loop_pos1 | WETH+6.558e-09 | 5.58e-09 | 0x00000000 | 0x5c981d59d74acd09… |
| まねない（増えない） | optimism | 0x560b5cc2 | 0xabceebcc | 1 | loop_pos1 | WETH+8.106e-08 | 1.21e-08 | 0x07108000 | 0x6437e4d141c62902… |
| まねない（公開の入口の利用者） | optimism | 0xf28a91f4 | 0xf8f14c42 | 1 | flat1 | - | 8.71e-09 | 0x15479b28 | 0x75be8e730b7c8df9… |
| まねない（公開の入口の利用者） | optimism | 0xf7e030da | 0xf8f14c42 | 1 | flat1 | - | 9.86e-09 | 0x15479b28 | 0x7c8073f1b342cd9d… |
| まねない（公開の入口の利用者） | optimism | 0x8e56d335 | 0x551c92e9 | 1 | loop_pos1 | WETH+1.233e-08 | 7.8e-09 | 0x00000000 | 0x99c7071bf587f34e… |
| まねない（増えない） | optimism | 0x5ef10edf | 0x70fbad54 | 1 | loop_pos1 | WETH+5.46e-06 | 4.06e-06 | 0x0400099c | 0x9d14a34a97fc82b0… |
| まねない（公開の入口の利用者） | optimism | 0x13c79a1f | 0x551c92e9 | 1 | loop_pos1 | WETH+1.09e-08 | 5.19e-09 | 0x00000000 | 0xa5a12b55570e581a… |
| まねない（増えない） | optimism | 0x42192857 | 0xabceebcc | 1 | loop_pos1 | WETH+3.432e-07 | 1.48e-08 | 0x05140000 | 0xac80f215d9235410… |
| まねない（増えない） | optimism | 0x63c591b7 | 0xabceebcc | 1 | loop_pos1 | WETH+8.338e-09 | 3.5e-09 | 0x03800000 | 0xc22850d5b6ce5599… |
| まねない（公開の入口の利用者） | optimism | 0x68b85f9d | 0x551c92e9 | 1 | loop_pos1 | USDC+2.7e-05 | 7.54e-09 | 0x00000000 | 0xc28d11290efdacdf… |
| まねない（増えない） | scroll | 0x64510571 | 0x8eed5e28 | 1 | pay1 | - | 2.81e-06 | 0xd7a08473 | 0x9a40c0f115439523… |
| まねない（増えない） | zksync | 0xffffffff | 0x8cc4947a | 1 | pay1 | - | 2.01e-05 | 0xef6f8990 | 0xdb2deda057c1d05a… |
