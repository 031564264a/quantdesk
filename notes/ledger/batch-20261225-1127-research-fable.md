判定ごとの組数：深掘り候補 1、値段待ち（swap） 14、値段待ち（未知トークンが増える） 4、まねない（増えない） 8、まねない（公開の入口の利用者） 5

仕分けた取引 53 件（答え 10 件）、送り主×呼び出し先 32 組。

| 判定 | チェーン | 送り主 | 呼び出し先 | 回数 | 種類 | 差し引き（安定・WETH） | ガス(native) | 主な関数 | 例の取引 |
|---|---|---|---|---|---|---|---|---|---|
| 深掘り候補 | optimism | 0xa79c12bc | 0xbed703ac | 3 | flat1 loop_pos2 | WETH+3.893e-08 | 3.19e-08 | 0x4298fcf6 | 0x55c90a8181d31d8e… |
| 値段待ち（swap） | celo | 0x94dcd374 | 0xa6f99933 | 3 | swap3 | - | 0.298 | 0x096b2dc6 | 0x3127a0a8a1f995ca… |
| 値段待ち（swap） | ethereum | 0xe6bb8230 | 0xe6bb8230 | 3 | swap3 | USDT-275 | 0.00181 | 0xe9ae5c53 | 0xe2670b4e3d80ec2d… |
| 値段待ち（swap） | ethereum | 0x4c521367 | 0x9008d19f | 2 | swap2 | USDC-249.9 USDT+255.6 WETH-0.003561 | 8.48e-05 | 0x13d79a0b | 0x1db93623cb0d1b9d… |
| 値段待ち（未知トークンが増える） | ethereum | 0x1b2e668d | 0x9008d19f | 2 | loop_pos2 | DAI+1.498e-05 | 0.000101 | 0x13d79a0b | 0xb1b7aa88868e1cc8… |
| 値段待ち（swap） | ethereum | 0x38e59dcc | 0x9008d19f | 2 | swap2 | USDC+6.855 WETH-0.00433 | 6.55e-05 | 0x13d79a0b | 0xbc9d8a4541d18ab1… |
| 値段待ち（swap） | linea | 0xeef3187f | 0x2abf4690 | 1 | swap1 | - | 1.65e-05 | 0x02751cec | 0x82cec77bef68e8f8… |
| 値段待ち（swap） | linea | 0xcf783abc | 0xdfcb0cec | 1 | swap1 | - | 4.62e-05 | 0x0c307f76 | 0xd7b040737b0dea0b… |
| 値段待ち（未知トークンが増える） | mantle | 0xdf4eeb1d | 0x9208b0db | 2 | loop_pos2 | - | 1.18 | 0x3948af85 | 0x237628ff70ca403d… |
| 値段待ち（swap） | polygon | 0x42185e9b | 0x8ca97f41 | 3 | swap3 | - | 0.227 | 0xd9f0f7f5 | 0x56c9201984c71616… |
| 値段待ち（swap） | polygon | 0xd5a1401c | 0x8ca97f41 | 2 | swap2 | - | 0.134 | 0xd9f0f7f5 | 0x1c90ab47cfaaea83… |
| 値段待ち（swap） | polygon | 0xd6592f34 | 0x25a4b842 | 2 | swap2 | - | 0.138 | 0xd286f3cf | 0x4e2a4cdafc35bfcd… |
| 値段待ち（swap） | polygon | 0x2e61f816 | 0x8ca97f41 | 2 | swap2 | - | 0.147 | 0xd9f0f7f5 | 0x7c2ee6dc475892ed… |
| 値段待ち（未知トークンが増える） | polygon | 0x2224c5f5 | 0x6652d0f0 | 2 | loop_pos2 | - | 0.207 | 0xd286f3cf | 0x7e2cc9bec407f804… |
| 値段待ち（swap） | polygon | 0x44776dc7 | 0x25a4b842 | 1 | swap1 | - | 0.0714 | 0xd9f0f7f5 | 0x7e594a74c02bfbac… |
| 値段待ち（未知トークンが増える） | polygon | 0x677a1331 | 0x6652d0f0 | 1 | loop_pos1 | - | 0.146 | 0xd286f3cf | 0xfb83be1cc8162124… |
| 値段待ち（swap） | polygon | 0x677a1331 | 0x8ca97f41 | 1 | swap1 | - | 0.0649 | 0xd286f3cf | 0xfbf008dc8fb985cf… |
| 値段待ち（swap） | sonic | 0x86de987c | 0x9282a6c6 | 1 | swap1 | - | 0.00939 | 0xdb3e2198 | 0x7a14950b0eb5b0c4… |
| 値段待ち（swap） | sonic | 0x93a0dc72 | 0x276e4d37 | 1 | swap1 | - | 0.0102 | 0x2ff93c72 | 0xafcd3a31ab87c07b… |
| まねない（増えない） | base | 0x8d47ba07 | 0x5ff137d4 | 3 | flat3 | - | 6.22e-06 | 0x1fad948c | 0x371550e1f04f365d… |
| まねない（増えない） | base | 0x08f9d9ed | 0x4337084d | 3 | flat3 | - | 2.84e-06 | 0x765e827f | 0x412eb2549a1acc24… |
| まねない（増えない） | bsc | 0x9999b0cd | 0x9999b0cd | 1 | flat1 | - | 0 | 0xd4d6ab16 | 0xa356de647a90a6fa… |
| まねない（増えない） | ethereum | 0x49406f6d | 0x9008d19f | 2 | flat2 | - | 7.08e-05 | 0x13d79a0b | 0x22415873896d4b52… |
| まねない（公開の入口の利用者） | ethereum | 0x4337dda8 | 0x00000000 | 1 | flat1 | - | 1.97e-05 | 0x765e827f | 0x4f61ff23e47faaba… |
| まねない（公開の入口の利用者） | ethereum | 0x43370e5b | 0x00000000 | 1 | flat1 | - | 1.81e-05 | 0x765e827f | 0x6901672c9df96525… |
| まねない（公開の入口の利用者） | ethereum | 0x43377e27 | 0x00000000 | 1 | flat1 | - | 1.41e-05 | 0x765e827f | 0x9c030a1412f63cb4… |
| まねない（増えない） | ethereum | 0x43371d3b | 0x4337084d | 1 | flat1 | - | 1.29e-05 | 0x765e827f | 0xa1bf5a7784d63222… |
| まねない（公開の入口の利用者） | ethereum | 0x48f07c16 | 0x00000000 | 1 | flat1 | - | 1.51e-05 | 0x765e827f | 0xacf415166b06d268… |
| まねない（増えない） | ethereum | 0x43371386 | 0x4337084d | 1 | flat1 | - | 1.33e-05 | 0x765e827f | 0xcda1d0b59aea82e8… |
| まねない（増えない） | ethereum | 0x4d0e7d94 | 0x031e8f07 | 1 | flat1 | - | 0.000285 | 0x3bb52701 | 0xd110ce10b1acef67… |
| まねない（増えない） | ethereum | 0x7b5cb95e | 0x5ff137d4 | 1 | flat1 | - | 2.36e-05 | 0x1fad948c | 0xec9fa58cdd5a0442… |
| まねない（公開の入口の利用者） | ethereum | 0x8f47a238 | 0x00000000 | 1 | flat1 | - | 3.63e-05 | 0x765e827f | 0xedc99cb49828fe22… |

## 追記（scout-fable-pc 11:29）
- 深掘り候補の optimism 0xa79c12bc→0xbed703ac は WETH +0.00000003893（3 回の合計）＝小さい・まねない。
- 流し見の候補 ethereum 0xe6bb8230（自分あての 0xe9ae5c53、3 回）は USDT で新しいトークンを買い、別のトークンを売る利用者（USDT −275）＝まねない。
- 値段待ちの 18 組は両替か、値段の付かないトークンが増えただけ。受領書で差し引きがプラスと言えるものは 0。
