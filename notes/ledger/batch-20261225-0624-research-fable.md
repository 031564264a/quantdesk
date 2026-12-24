判定ごとの組数：深掘り候補 1、値段待ち（swap） 17、値段待ち（未知トークンが増える） 5、まねない（増えない） 7、まねない（公開の入口の利用者） 5

仕分けた取引 67 件（答え 12 件）、送り主×呼び出し先 35 組。

| 判定 | チェーン | 送り主 | 呼び出し先 | 回数 | 種類 | 差し引き（安定・WETH） | ガス(native) | 主な関数 | 例の取引 |
|---|---|---|---|---|---|---|---|---|---|
| 深掘り候補 | arbitrum | 0x189af870 | 0x7fa89a91 | 2 | loop_pos2 | WETH+5.665e-05 | 3.22e-05 | 0xc1c0e9c4 | 0x08c0072447336a1d… |
| 値段待ち（swap） | avalanche | 0xf9d13ee4 | 0x60ae616a | 1 | swap1 | - | 0.00293 | 0xa2a1623d | 0x74864fbaa3786a99… |
| 値段待ち（swap） | base | 0x0f0067cd | 0x0b0b18ef | 4 | swap4 | WETH-0.06514 | 5.49e-05 | 0xa618ec1a | 0x291081da78100bf5… |
| 値段待ち（swap） | fantom | 0xa217bda8 | 0xf491e7b6 | 3 | swap3 | - | 0.000489 | 0x7ff36ab5 | 0x2534526c1ef844e0… |
| 値段待ち（swap） | ink | 0xb143f6ca | 0x422615e3 | 1 | swap1 | - | 2.45e-06 | 0x67bf9bac | 0x0d1de58d6c86a545… |
| 値段待ち（swap） | ink | 0xdeb594c3 | 0xb38a3523 | 1 | swap1 | - | 1.03e-05 | 0x6495aad3 | 0xe605245a0aa74b35… |
| 値段待ち（未知トークンが増える） | mantle | 0xefd516e9 | 0x0cc26940 | 5 | loop_pos5 | - | 1.19 | 0x817a50bf | 0x587703b880a5c3a5… |
| 値段待ち（未知トークンが増える） | mantle | 0x12fb82fc | 0x5d521b4f | 2 | loop_pos2 | - | 0.208 | 0x00000000 | 0x02b089d0b32fe490… |
| 値段待ち（未知トークンが増える） | mantle | 0xdf4eeb1d | 0x9208b0db | 1 | loop_pos1 | - | 0.128 | 0x3948af85 | 0x2910e2c7ce4280b8… |
| 値段待ち（swap） | optimism | 0x4a753e9c | 0x68b34658 | 3 | swap3 | USDT-131.5 WETH+0.08602 | 1.32e-06 | 0x04e45aaf | 0x1bb1e4bbf1d8f392… |
| 値段待ち（swap） | optimism | 0xb95cfffa | 0x9ee35bf1 | 3 | swap3 | WETH+0.1159 | 1.99e-06 | 0xa026383e | 0x33824ad7e1fa3c83… |
| 値段待ち（swap） | optimism | 0xf621c9e6 | 0x9ee35bf1 | 3 | swap3 | USDC-12.57 | 1e-07 | 0xa026383e | 0x591c9cc5aec23a52… |
| 値段待ち（swap） | optimism | 0xc4c62b05 | 0x9ee35bf1 | 2 | swap2 | USDC-38.72 | 6.26e-07 | 0xa026383e | 0x0d232985fcc125ba… |
| 値段待ち（swap） | optimism | 0x151a4b8d | 0x1f5b4312 | 2 | swap2 | USDC-3e+04 | 4.99e-08 | 0xf2c42696 | 0x4c1f9256e90ccee8… |
| 値段待ち（swap） | optimism | 0x7c04e0b3 | 0x68b34658 | 1 | swap1 | WETH+0.009767 | 4.15e-08 | 0x04e45aaf | 0xc3178af3348c778d… |
| 値段待ち（swap） | scroll | 0xdfcdc02f | 0x80e38291 | 1 | swap1 | - | 2.37e-06 | 0x2cc4081e | 0x25e8c5d2384a9b13… |
| 値段待ち（swap） | scroll | 0xc5f6fe56 | 0xf952b81a | 1 | swap1 | - | 4.72e-06 | 0x2f139e4f | 0xa81dafbc3aac7569… |
| 値段待ち（swap） | sonic | 0x0c56d614 | 0xe4ba0871 | 6 | swap6 | - | 0.0664 | 0xf59a7099 | 0x0e7a94ffa2356483… |
| 値段待ち（swap） | sonic | 0x4cd934be | 0x6abc9355 | 3 | swap3 | - | 0.0476 | 0x2f139e4f | 0x303359531ac1939a… |
| 値段待ち（swap） | sonic | 0x63b7028a | 0x5543c617 | 2 | swap2 | - | 0.0187 | 0xa026383e | 0x23f959cb10ef2298… |
| 値段待ち（未知トークンが増える） | sonic | 0x7c327200 | 0x1fa4c4e7 | 1 | loop_pos1 | - | 0.0339 | 0x9c4771b1 | 0x6743a9ecafa1f8c5… |
| 値段待ち（swap） | unichain | 0xe75e6a3c | 0x5ba5d507 | 2 | swap2 | - | 2.2e-07 | 0x0000003f | 0x07905009e354c806… |
| 値段待ち（未知トークンが増える） | wan | 0x1fdb9724 | 0x22dd0eed | 1 | loop_pos1 | - | 0.000479 | 0xfae6324a | 0x080f448fb36a3c73… |
| まねない（増えない） | arbitrum | 0x40834929 | 0x2e104e30 | 1 | flat1 | - | 8.59e-06 | 0x3a726a6a | 0x219697b0dec89765… |
| まねない（増えない） | arbitrum | 0xaaefb6d0 | 0x93c30e6e | 1 | flat1 | - | 3.27e-06 | 0xb2460c48 | 0x4a64e50de6128efe… |
| まねない（増えない） | base | 0x7c40c792 | 0x0b0b18ef | 1 | flat1 | - | 2.12e-05 | 0xa618ec1a | 0x047fcdc856cedd0d… |
| まねない（増えない） | ethereum | 0x7b5cb95e | 0x5ff137d4 | 3 | flat3 | - | 0.000168 | 0x1fad948c | 0x2833843d6a4f9780… |
| まねない（公開の入口の利用者） | ethereum | 0x43374e57 | 0x00000000 | 1 | flat1 | - | 4.29e-05 | 0x765e827f | 0x54237f5e1dbaa523… |
| まねない（公開の入口の利用者） | ethereum | 0x43371158 | 0x00000000 | 1 | flat1 | - | 8.31e-05 | 0x765e827f | 0x55bd2731d7c9f336… |
| まねない（公開の入口の利用者） | ethereum | 0x4337363d | 0x00000000 | 1 | flat1 | - | 4.66e-05 | 0x765e827f | 0x943c16dd2ac600d9… |
| まねない（増えない） | ethereum | 0x433722d2 | 0x4337084d | 1 | flat1 | - | 4.42e-05 | 0x765e827f | 0xbe173c1198af0b51… |
| まねない（公開の入口の利用者） | ethereum | 0x48f07c16 | 0x00000000 | 1 | flat1 | - | 1.97e-05 | 0x765e827f | 0xc43539ad3b730e50… |
| まねない（公開の入口の利用者） | ethereum | 0x43370e5b | 0x00000000 | 1 | flat1 | - | 2.56e-05 | 0x765e827f | 0xfdeb28cc16259113… |
| まねない（増えない） | mantle | 0x4dde0002 | 0x4783a040 | 2 | flat2 | - | 0.494 | 0x06895412 | 0x4a2ad2018bb8aa03… |
| まねない（増えない） | unichain | 0x26960d28 | 0x099b1a87 | 2 | flat2 | - | 8.77e-07 | 0x6bfd6286 | 0x96762b19bc7a4de1… |
