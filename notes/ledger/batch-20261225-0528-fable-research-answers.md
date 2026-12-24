判定ごとの組数：深掘り候補 1、値段待ち（未知トークンが増える） 13、値段待ち（swap） 16、まねない（増えない） 31、まねない（差し引きマイナス） 1

仕分けた取引 86 件（答え 10 件）、送り主×呼び出し先 62 組。

| 判定 | チェーン | 送り主 | 呼び出し先 | 回数 | 種類 | 差し引き（安定・WETH） | ガス(native) | 主な関数 | 例の取引 |
|---|---|---|---|---|---|---|---|---|---|
| 深掘り候補 | ethereum | 0x61289bc3 | 0x45a490cc | 3 | loop_pos3 | WETH+0.004812 | 7.68e-05 | 0xfc270600 | 0x5a9cb7a2659ed32a… |
| 値段待ち（未知トークンが増える） | celo | 0x4b6ac134 | 0x60291825 | 1 | loop_pos1 | - | 0.116 | 0x21dd5b2f | 0x74f2fbd62a46683b… |
| 値段待ち（swap） | ethereum | 0x4c521367 | 0x9008d19f | 2 | pay1 swap1 | USDT+24 WETH-0.03088 | 0.000106 | 0x13d79a0b | 0x446c6ea42012718c… |
| 値段待ち（swap） | ethereum | 0x11111215 | 0x672061b7 | 2 | swap2 | USDT+180.8 | 0.000822 | 0x143a4d05 | 0xe6e0ad7a141d3bb7… |
| 値段待ち（swap） | linea | 0xa1133268 | 0x0b64ba23 | 2 | swap2 | - | 1.42e-05 | 0x8aa74f71 | 0x92fbe981fb3ed5c0… |
| 値段待ち（swap） | linea | 0xab22df44 | 0x6131b5fa | 2 | swap2 | - | 4.2e-05 | 0xe21fd0e9 | 0xd5084b757600fdd1… |
| 値段待ち（swap） | linea | 0xaff2e236 | 0x80e38291 | 1 | swap1 | - | 6.93e-06 | 0x2cc4081e | 0x12bdc06a2d09df8b… |
| 値段待ち（swap） | linea | 0xffffc97b | 0x80e38291 | 1 | swap1 | - | 1.14e-05 | 0x2cc4081e | 0x1e8382f6b098c6d6… |
| 値段待ち（swap） | linea | 0xffffc97b | 0x8be024b5 | 1 | swap1 | - | 9.03e-06 | 0xa026383e | 0x20d700fa7c5e65ae… |
| 値段待ち（swap） | linea | 0x4677574c | 0x9dda6ef3 | 1 | swap1 | - | 1.15e-05 | 0x5f575529 | 0x2c17eb97334181f4… |
| 値段待ち（swap） | linea | 0xea7a3c99 | 0x80e38291 | 1 | swap1 | - | 1.54e-05 | 0x2cc4081e | 0x38acc81e1d49d22d… |
| 値段待ち（未知トークンが増える） | linea | 0xde0a99fb | 0x8e595231 | 1 | loop_pos1 | - | 1.91e-05 | 0x00000000 | 0x88ff44e79920cef3… |
| 値段待ち（swap） | linea | 0xaff2e236 | 0x3921e8cb | 1 | swap1 | - | 1.2e-05 | 0xbc651188 | 0x899805bc765c0994… |
| 値段待ち（未知トークンが増える） | linea | 0x55d91845 | 0x53a73e7a | 1 | loop_pos1 | - | 9.44e-06 | 0x9d0225c9 | 0xb607fa20392e81c6… |
| 値段待ち（未知トークンが増える） | mantle | 0xdf4eeb1d | 0x9208b0db | 1 | loop_pos1 | - | 0.596 | 0x3948af85 | 0x1c1d4e553376493b… |
| 値段待ち（未知トークンが増える） | plasma | 0xe41d20cc | 0xd82743cc | 3 | loop_pos3 | - | 8.73e-06 | 0x00000000 | 0x22271c74ca18696f… |
| 値段待ち（未知トークンが増える） | plasma | 0xa14efb40 | 0xd82743cc | 3 | loop_pos3 | - | 6.73e-05 | 0x00000000 | 0x235bd38b692d2028… |
| 値段待ち（未知トークンが増える） | plasma | 0x0b031290 | 0xacb0f417 | 1 | loop_pos1 | - | 3.67e-06 | 0x2703478d | 0x38a6b96db54e8dc0… |
| 値段待ち（未知トークンが増える） | plasma | 0x2331c08b | 0xd82743cc | 1 | loop_pos1 | - | 1.51e-06 | 0x00000000 | 0x4ba660599ddaaa24… |
| 値段待ち（未知トークンが増える） | plasma | 0x889815a9 | 0xd82743cc | 1 | loop_pos1 | - | 3.99e-10 | 0x00000000 | 0x5c6219edd203ff74… |
| 値段待ち（未知トークンが増える） | plasma | 0xaf528367 | 0xd82743cc | 1 | loop_pos1 | - | 2.52e-09 | 0x00000000 | 0x87df97b41d09370a… |
| 値段待ち（未知トークンが増える） | polygon | 0xc02a11f7 | 0x62d372ba | 1 | loop_pos1 | - | 0.208 | 0x752a0069 | 0x29d85e0477974134… |
| 値段待ち（swap） | scroll | 0xae75b438 | 0xf613e798 | 3 | swap3 | - | 3.15e-06 | 0xf9dc9ce5 | 0x42fc6a5a5165c7c4… |
| 値段待ち（swap） | scroll | 0xacc18e53 | 0x80e38291 | 2 | swap2 | - | 6.7e-06 | 0x2cc4081e | 0x36e94850a5966aa7… |
| 値段待ち（未知トークンが増える） | scroll | 0x8f314cf5 | 0x3f2ebb1a | 1 | loop_pos1 | - | 8.59e-07 | 0x2da00db7 | 0x26e1953d2b9873e7… |
| 値段待ち（未知トークンが増える） | scroll | 0xaccb588d | 0x6c03890d | 1 | loop_pos1 | - | 1.53e-06 | 0x01000000 | 0xd734de5e2b000897… |
| 値段待ち（swap） | sonic | 0x0c56d614 | 0xe4ba0871 | 2 | swap2 | - | 0.0228 | 0xc67fe489 | 0x1949560a38729f47… |
| 値段待ち（swap） | sonic | 0x86de987c | 0x9282a6c6 | 2 | swap2 | - | 0.0188 | 0xdb3e2198 | 0x24f7bb97009a5ce2… |
| 値段待ち（swap） | sonic | 0x110fe984 | 0x5543c617 | 1 | swap1 | - | 0.00621 | 0xa026383e | 0x4860caaedf3414d6… |
| 値段待ち（swap） | sonic | 0x417e6fb7 | 0xe6e9f79e | 1 | swap1 | - | 0.0114 | 0x61d4d5b3 | 0x7ca8e7ce7e53a57f… |
| まねない（増えない） | base | 0xe620926a | 0x5ff137d4 | 1 | flat1 | - | 1.49e-06 | 0x1fad948c | 0x575fa80fe2c24a6c… |
| まねない（増えない） | base | 0x28a16bb5 | 0x5ff137d4 | 1 | flat1 | - | 1.92e-05 | 0x1fad948c | 0x65bebc99873bb740… |
| まねない（増えない） | base | 0x4b5c33c3 | 0x5ff137d4 | 1 | flat1 | - | 2.11e-06 | 0x1fad948c | 0x996aaa1f7ff5b379… |
| まねない（増えない） | ethereum | 0x6a7e8d94 | 0x918fb999 | 3 | flat3 | - | 0.000127 | 0x09c5eabe | 0x10dd9daf97d5c131… |
| まねない（増えない） | ethereum | 0x49406f6d | 0x9008d19f | 2 | flat1 loop_pos1 | USDC+0.1195 | 0.000237 | 0x13d79a0b | 0x127ddc26f0d5bfac… |
| まねない（増えない） | ethereum | 0x4337363d | 0x00000000 | 2 | flat2 | - | 0.0003 | 0x765e827f | 0x1f26dcf8bd77c612… |
| まねない（増えない） | ethereum | 0x4337d53d | 0x4337084d | 1 | flat1 | - | 4.64e-05 | 0x765e827f | 0x0c26b82190d64337… |
| まねない（増えない） | ethereum | 0x43370f34 | 0x4337084d | 1 | flat1 | - | 3.24e-05 | 0x765e827f | 0x0e9029f56fa110d9… |
| まねない（増えない） | ethereum | 0x7424cfc1 | 0x7a250d56 | 1 | pay1 | - | 9.24e-06 | 0x791ac947 | 0x12f5f98ef050b3e2… |
| まねない（増えない） | ethereum | 0xbee44aba | 0xbee162fa | 1 | flat1 | - | 0.00015 | 0x6d7b7040 | 0x1c6f2d2e59db30a8… |
| まねない（増えない） | ethereum | 0x4337db6a | 0x00000000 | 1 | flat1 | - | 4.2e-05 | 0x765e827f | 0x256376eca2b2dce6… |
| まねない（増えない） | ethereum | 0x871ab17f | 0x7a250d56 | 1 | pay1 | - | 9.46e-06 | 0x791ac947 | 0x36b7ddf031527cd9… |
| まねない（増えない） | ethereum | 0x24f630ab | 0x0c8c5891 | 1 | loop_pos1 | WETH+0.02778 | 2.5e-05 | 0x3c07e902 | 0x47d0a50d04a9839e… |
| まねない（増えない） | ethereum | 0xd18cae34 | 0x0c8c5891 | 1 | loop_pos1 | WETH+0.01292 | 1.99e-05 | 0x2407e902 | 0x52cc455b5ef7b181… |
| まねない（増えない） | ethereum | 0x4337d84a | 0x00000000 | 1 | flat1 | - | 8.97e-05 | 0x765e827f | 0x550beba03c9e6e00… |
| まねない（増えない） | ethereum | 0x7b5cb95e | 0x5ff137d4 | 1 | flat1 | - | 7.98e-05 | 0x1fad948c | 0x79eb8aa2698cb71c… |
| まねない（増えない） | ethereum | 0xbee7c5fd | 0xbee162fa | 1 | flat1 | - | 0.000208 | 0x6d7b7040 | 0xa9d09a19b4823eac… |
| まねない（差し引きマイナス） | ethereum | 0x38e59dcc | 0x9008d19f | 1 | pay1 | WETH-0.0004374 | 3.14e-05 | 0x13d79a0b | 0xac6479d6691fb010… |
| まねない（増えない） | ethereum | 0x0e6290e3 | 0x0c8c5891 | 1 | loop_pos1 | WETH+0.006081 | 0.000137 | 0x0032cd00 | 0xbd1118ca83c3e68f… |
| まねない（増えない） | ethereum | 0x8f47a238 | 0x00000000 | 1 | flat1 | - | 9.56e-05 | 0x765e827f | 0xe0d864dbfefc3221… |
| まねない（増えない） | ethereum | 0x2484d8d9 | 0x38e59dcc | 1 | flat1 | - | 3.55e-05 | 0x9008d19f | 0xf4e346988cd08972… |
| まねない（増えない） | ethereum | 0x2242b6c1 | 0x19f18148 | 1 | flat1 | - | 0.000118 | 0x007a9333 | 0xf68fc93868fac84f… |
| まねない（増えない） | ethereum | 0xcad08bf6 | 0x7a250d56 | 1 | pay1 | - | 0.000149 | 0x791ac947 | 0xfa41e807a0aa339d… |
| まねない（増えない） | ethereum | 0x5485bd3c | 0xdd0119ce | 1 | loop_pos1 | WETH+0.0004196 | 4.17e-05 | 0xcea5ed53 | 0xffb9cdc43f91de17… |
| まねない（増えない） | mantle | 0x4dde0002 | 0x4783a040 | 1 | flat1 | - | 0.217 | 0x06895412 | 0x4a9a83e75e930430… |
| まねない（増えない） | mantle | 0x028935c3 | 0xbdbb2e3b | 1 | flat1 | - | 0.326 | 0x00000000 | 0xf1cdf974f9bdaa6a… |
| まねない（増えない） | optimism | 0xa79c12bc | 0xbed703ac | 4 | flat3 loop_pos1 | WETH+1.884e-07 | 4.64e-08 | 0x43a08d06 | 0x0ccd5ae86f8d756f… |
| まねない（増えない） | optimism | 0xe492c95b | 0x81d40f21 | 1 | flat1 | - | 1.61e-07 | 0x57ecfd28 | 0x9cb705bc45b90336… |
| まねない（増えない） | plasma | 0x056eb7ab | 0x334987c8 | 3 | flat3 | - | 1.75e-10 | 0xa9059cbb | 0x497f4a4470bf6769… |
| まねない（増えない） | plasma | 0xa8c416e5 | 0x334987c8 | 1 | flat1 | - | 5.78e-11 | 0xa9059cbb | 0x0820538a5629a739… |
| まねない（増えない） | plasma | 0xdecae63e | 0x6aad3fd1 | 1 | flat1 | - | 4.15e-12 | 0xff | 0x3a338e5bd5b96117… |
| まねない（増えない） | plasma | 0xa2c7dcb9 | 0x334987c8 | 1 | flat1 | - | 5.84e-11 | 0xa9059cbb | 0xb02089308153917c… |
