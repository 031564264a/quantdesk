# まとめ仕分け 2026-12-23 14:38 JST（scout-pc）

- 流し見の当たり **615,572 件**（重なり除く。サーバーの過去分を含む累計。前の回 13:50 は 609,550 なので、新しい分は 6,022）、47,037 組・46 チェーン。サーバーの値だけで仕分け。
- 深掘り候補に残った 20 組を受領書と突き合わせ：両側の売買 17、答え待ち 3。
- この回に頼んだ受領書 914 件（gather 854・research 60）のうち、338 件の答えが届き、読めたのは 265 件（73 件は not_found などのエラー）。残り 576 件（ethereum 270・bsc 306）は答え待ち。
- 265 件（177 組）の内訳：値段待ち（両側の売買）71、公開の入口の利用者 79、増えない 20、値段の分からないトークンが増える 6、道具が「深掘り候補」とした 1 組は CoW Protocol の決済の契約（0x9008d19f58aabd9ed0d60971565aa8510560ab41）で、決済の代行＝許可制なので取れない。
- research の単位 132 本（結果に取引の無いもの 71）、拾った取引 412 件、新しい 60 件。読めた 58 件のうち、差し引きがプラスで新しい稼ぎ手は 0：ethereum は CoW の決済と口座抽象化の代行、base は 1 人（0x0f0067cd）の売買と代行、polygon の 23 件は同じ 2 つのトークンの入れ替え（0xd9f0f7f5・0xd286f3cf。預けた分の引き出しとみられる。未確認）。
- 答え待ち 3 組のうち 2 組は公開ノードで読んだ（14:37）：base の 0xd37b612d は 10 件とも USDC と O の自己資金の売り買い（1 件 33〜135 USDC、買い 8・売り 2）＝まねない。ethereum の 0xcb6bfc06 は 4 件とも ETH を払って MEH を買っただけ（受け取りの側しか流し見に出ていなかった）＝まねない。bsc の 0xe123fc6d は受領書が公開ノードに無く、答え待ちのまま。

## 深掘り候補の突き合わせ
| 判定 | チェーン | 送り主 | 呼び出し先 | 流し見の回数 | 流し見の純益(USD・読んだ数字) | 受領書の数 | 種類 | 受領書の例 |
|---|---|---|---|---|---|---|---|---|
| 答え待ち | ethereum | 0xcb6bfc06ead39c10419b79ede3d21ed407d04c33 | 0xcb6bfc06ead39c10419b79ede3d21ed407d04c33 | 3 | 112.83 | 0 | - |  |
| 答え待ち | base | 0xd37b612d5f02893b9908062f54f34c2f6e05ba57 | 0x820f72fa18492b67f28b893c5eb9d6717aba6c5c | 9 | 41.10 | 0 | - |  |
| まねない（両側の売買） | optimism | 0xad7b0330097d3989569fa666bbf895ba280c5f31 | 0xf332ecd3935462df7e3e73811d91c25b016db990 | 3 | 1.79 | 3 | swap 3 | 0x6c771ad7ef58c202b2b2324532a823a5db755433f73fda23b395ad37ae585fb5 |
| まねない（両側の売買） | unichain | 0xf3d5f5623f67a69403eacb655ef608b3d907f7f1 | 0xc92e094ca0f1ebc19cb18ebcdf0507e2ce9bec66 | 9 | 1.71 | 3 | swap 3 | 0x081859496bd221c5fb9baa10b08fc0c8807c79fc4342880d42916ede2b28afcc |
| まねない（両側の売買） | ethereum | 0x422d81709ef92a7c013b8e74d6e3fdcc44d0444b | 0x5597278e3baa59d53e256db5cbabc9b491499ce5 | 6 | 1.69 | 2 | swap 2 | 0xb1139c049b31683f1ecc6f2e617f624551983fb0021a93af334f37cd7e5ff692 |
| まねない（両側の売買） | bsc | 0xd12a3fed90c6f89b5a01a62efce92297b5c3958b | 0xbd2964a5cfae92cc0b86dc6877f78391c16ae24c | 3 | 1.67 | 2 | swap 2 | 0xa29246ecd2fd47b2f88307fc2121e265bc9d0c31e49febb1d1e226ada3000d35 |
| まねない（両側の売買） | polygon | 0xfc4d8cf0dc417592b5c0aa44da03a2630250368b | 0xa63ab63422160e745d47e24aab5cc9732e90873a | 7 | 1.65 | 4 | swap 4 | 0x01ce451280323466230a6d1b31135ea2bb2372f559e249daa1d05bd2095c8a0d |
| まねない（両側の売買） | sonic | 0x0f25e8280fb6a342c6bc54af56d25c6e4ca0dac0 | 0xd3854924b7d739d263ac160722b77d09477e5cf5 | 5 | 1.64 | 3 | swap 3 | 0x339af105b0c06ad0cb5f17368a4b874e5583bfd9e93f2171118c722978c320e3 |
| まねない（両側の売買） | mantle | 0x8f9b1498e6108d9828b68e2b5abacab0822b88dd | 0x013e138ef6008ae5fdfde29700e3f2bc61d21e3a | 4 | 1.60 | 3 | swap 3 | 0xcf6faa31bcf437033bdbe6bfebf9e0c76129ae0bf53fea66cd30b112715fbf1b |
| まねない（両側の売買） | hyperevm | 0x77a7b455e11af225cf93a7d1be2589dcb32b6b1f | 0x4e73e421480a7e0c24fb3c11019254ede194f736 | 8 | 1.55 | 4 | swap 4 | 0xa267c07b5b357fed41f11cc84d095bc74d0d456880e788eed178e92414f46fe8 |
| まねない（両側の売買） | megaeth | 0x40832172eef5c1886f00c8e03291e658df479f40 | 0x7c0073370c9d4f5dea4c06fc0d9036e8c85af7f6 | 4 | 1.46 | 4 | swap 4 | 0x650c2c52db5b55a886c84cf8b738568662400589686b519c4f68e407a4c1e6dd |
| まねない（両側の売買） | bsc | 0xfbf9fbaa26c8474d7b5a864c3d7ed3bfa2105fbd | 0x7d901c884208c950681a4de6d7bc012127248f63 | 5 | 1.46 | 3 | swap 3 | 0x0ec303856ad4134b0c516015f5ad81fdc86e3c531fd3edc7e5e5fadf85aaa5ec |
| 答え待ち | bsc | 0xe123fc6d346687edb377d53a084f562279d332e4 | 0x0fa34e3dc55a2ef458ac2bcc90b8f6f2ed6284ab | 21 | 1.25 | 1 | swap 1 | 0xa5097189d6299929ca3fed6a29b3640b43d599bfd1560a46b1723923d24d8b88 |
| まねない（両側の売買） | optimism | 0xfa29c3743fdb05c6ce6d2509cc9f672953fa2dd0 | 0x3f3dbcad3cd9d1fee856a8e8b9ff7e84bf7ed0d9 | 9 | 1.22 | 4 | swap 4 | 0x2a2ffaad07fcac180fac33b1878b75c127fc3db11d9147b0c4d5c813448743f2 |
| まねない（両側の売買） | ink | 0xf246a8837ea20c4233b6a8216c080a35b788795f | 0x7ab2e9e97ac81da5112714ed1bff95d7f83b27b5 | 13 | 1.21 | 6 | swap 6 | 0x3c1978c591f1f3257483c764b6fe797418a4c1d48d9f895935628e93cc040c67 |
| まねない（両側の売買） | bsc | 0x9a55640d24bc01c06dcc3f858ad2f912a6a88a47 | 0xeb56bcba5ced36682cc60491ecd1af4595d3ec7d | 3 | 1.20 | 3 | pay 3 | 0x6fc4202ed74285ebf2f27ae5b90f866c7657826a9f144f1337bb442826419359 |
| まねない（両側の売買） | ink | 0x287a8e111c22f159bb0b0ba5f9b3345428fbea7b | 0xb4099781900f10d22f8e8fb1795e52426d57a0c9 | 12 | 1.18 | 2 | swap 2 | 0xd6c1e00e98ec1e2f0251933a7c404599270393e076ee8903c277fbcd2f7c524d |
| まねない（両側の売買） | fuse | 0xe9e388075bee849034ac911d9470dede3d6a92af | 0x6e055ffa786dfe9dbb214b649a9b2a169e6b820b | 9 | 1.07 | 8 | swap 8 | 0x28bf3264cb572c63b3162c790ef4fb7867ec1ddb67ddd0918d7bf96d8c4ae0cb |
| まねない（両側の売買） | bsc | 0xdf6668e3130368561214c2f3bd09ebf91289423c | 0xdf6668e3130368561214c2f3bd09ebf91289423c | 4 | 1.04 | 3 | swap 3 | 0xf1800ed12e15d6724977a63498aa6d8a9e0c820f65a734138294134f95e12497 |
| まねない（両側の売買） | soneium | 0xec8d3d74d52f4659cf2b208615280cc057ab353d | 0x0dc73fe1341365929ed8a89dd47097a9fdd254d0 | 5 | 1.04 | 5 | swap 5 | 0x2bd70771d51e38ba7b617bb1d0102a4791acaa0ad52444f3c358753462dfd3fa |

## 届いた受領書のうち、公開の入口・増えない以外

| 判定 | チェーン | 送り主 | 呼び出し先 | 回数 | 種類 | 差し引き（安定・WETH） | ガス(native) | 主な関数 | 例の取引 |
|---|---|---|---|---|---|---|---|---|---|
| 深掘り候補 | ethereum | 0x62cef545 | 0x9008d19f | 2 | loop_pos2 | WETH+0.0002258 | 7.97e-05 | 0x13d79a0b | 0xbb2e86fad4a8fe27… |
| 値段待ち（swap） | arbitrum | 0x8fcc4875 | 0xa51afafe | 1 | swap1 | USDC+823.9 | 3.98e-06 | 0x3593564c | 0xb264a7239ac22851… |
| 値段待ち（swap） | avalanche | 0x26384954 | 0x679ca43b | 5 | swap5 | - | 0.0166 | 0x74eabc3f | 0x1b8a9421abdbe843… |
| 値段待ち（swap） | avalanche | 0xfe04bdf5 | 0x20bb82bb | 5 | swap5 | - | 0.00864 | 0x6c68385c | 0x3971c0d77c73aa23… |
| 値段待ち（swap） | avalanche | 0xb1319738 | 0xd0ed4834 | 3 | swap3 | - | 0.0128 | 0x91e8fa5f | 0x24e195e2eeb05742… |
| 値段待ち（swap） | avalanche | 0x351087a7 | 0x2512902a | 1 | swap1 | - | 0.0027 | 0x05f81855 | 0x163e667cd086544d… |
| 値段待ち（swap） | avalanche | 0x70a833af | 0x6131b5fa | 1 | swap1 | - | 0.00225 | 0xe21fd0e9 | 0xce54e8ab01d1b0a7… |
| 値段待ち（swap） | avalanche | 0xc51920b9 | 0x00000000 | 1 | swap1 | - | 0.00126 | 0x2213bc0b | 0x0bb7a50658afa6c5… |
| 値段待ち（swap） | avalanche | 0x12a77d51 | 0x00000000 | 1 | swap1 | - | 0.00978 | 0x2213bc0b | 0xf147cd3183932201… |
| 値段待ち（swap） | avalanche | 0xf04c572e | 0xfdacc52f | 1 | swap1 | - | 0.00313 | 0x2bf07dff | 0x2de5a3fb5ddaeb74… |
| 値段待ち（swap） | base | 0x0f0067cd | 0x0b0b18ef | 4 | swap4 | WETH-0.2779 | 1.77e-05 | 0xfd66ae06 | 0x62a1d75c2b6ece01… |
| 値段待ち（swap） | base | 0xf4ca2260 | 0xb8c6f7fb | 3 | swap3 | USDC-666.3 WETH+0.4672 | 1.08e-05 | 0x0652372b | 0x2b8293e9b7cf8af7… |
| 値段待ち（swap） | base | 0x5a41161d | 0x61040e14 | 3 | swap3 | WETH+1.137 | 2.49e-05 | 0x000000e1 | 0x672d7a7621f14077… |
| 値段待ち（swap） | base | 0xd52f8276 | 0x61040e14 | 2 | swap2 | USDC-3914 | 4.78e-06 | 0x000000e1 | 0xdb65e0616eb27dd2… |
| 値段待ち（swap） | base | 0x682718ef | 0xf59b378e | 2 | swap2 | WETH+1.214 | 1.67e-05 | 0xe00d469f | 0x7bc3e5abe012cd64… |
| 値段待ち（swap） | base | 0xa5d793eb | 0xb8c6f7fb | 2 | swap2 | USDC-466.6 WETH+0.3272 | 6.81e-06 | 0x0652372b | 0x1d3896815815d984… |
| 値段待ち（swap） | base | 0x00bbd5d9 | 0xe4a42541 | 1 | swap1 | WETH+0.3022 | 5.82e-06 | 0x42377c20 | 0xd7bf626bfa877fe3… |
| 値段待ち（swap） | base | 0x00eb1273 | 0xe4a42541 | 1 | swap1 | USDC-5015 | 4.01e-05 | 0x42377c20 | 0x033fbf3230d87524… |
| 値段待ち（swap） | base | 0x0029f336 | 0xe4a42541 | 1 | swap1 | USDC+353.5 | 1.87e-05 | 0x42377c20 | 0xdf9ea5f31e59f770… |
| 値段待ち（swap） | base | 0x06bdf169 | 0xe4a42541 | 1 | swap1 | USDC+133.6 | 6.41e-06 | 0x42377c20 | 0x557c19aedcd59e39… |
| 値段待ち（swap） | base | 0x70d0e06f | 0xb8c6f7fb | 1 | swap1 | USDC-176.6 WETH+0.1238 | 3.4e-06 | 0x0652372b | 0xa737491ee7336415… |
| 値段待ち（swap） | base | 0x0ee06b54 | 0xb8c6f7fb | 1 | swap1 | USDC-263.5 WETH+0.1848 | 3.52e-06 | 0x0652372b | 0x3122b36aeccd822e… |
| 値段待ち（swap） | base | 0x1a1ae4fc | 0x61040e14 | 1 | swap1 | USDC+907.6 | 1.25e-05 | 0x00002082 | 0x4db16bd7e1ca7c36… |
| 値段待ち（swap） | base | 0xc4efc719 | 0x61040e14 | 1 | swap1 | USDC+150.7 | 8.63e-06 | 0x00002082 | 0x323204c5599d645a… |
| 値段待ち（swap） | base | 0x48fcafbf | 0x6ff5693b | 1 | swap1 | USDC-62.28 | 1.05e-06 | 0x24856bc3 | 0x090e58be8db7a551… |
| 値段待ち（swap） | base | 0xe26d7ea2 | 0x6ff5693b | 1 | swap1 | USDC-25.44 | 1.01e-06 | 0x24856bc3 | 0xc05d019f3a4cf9cf… |
| 値段待ち（swap） | base | 0x527b39eb | 0x6ff5693b | 1 | swap1 | USDC-90.11 | 1e-06 | 0x24856bc3 | 0x63cf1c6c3932c988… |
| 値段待ち（swap） | base | 0x2da12089 | 0x6ff5693b | 1 | swap1 | USDC-31.47 | 1.01e-06 | 0x24856bc3 | 0xa138a44ca2503965… |
| 値段待ち（swap） | base | 0x7f528b26 | 0x08fb3354 | 1 | swap1 | WETH+8.918 | 2.85e-05 | 0x000000d5 | 0xae517cac83a59fec… |
| 値段待ち（swap） | berachain | 0x581a9a11 | 0x0ac011eb | 4 | swap4 | - | 0.0428 | 0x2f139e4f | 0x538a653b1f037fda… |
| 値段待ち（未知トークンが増える） | bsc | 0x3e45d98a | 0xc93e5fa9 | 1 | loop_pos1 | USDT+0.01993 | 2.88e-05 | 0xd47a8a9a | 0xcf42be4dcb0729d0… |
| 値段待ち（swap） | celo | 0x94dcd374 | 0xa6f99933 | 2 | swap2 | - | 0.124 | 0x086b2b50 | 0x65a2e85777ff6bc6… |
| 値段待ち（swap） | flr | 0x4cd934be | 0x2dc9dd18 | 5 | swap5 | - | 15.2 | 0x2f139e4f | 0xd2fd0c62c24cab34… |
| 値段待ち（未知トークンが増える） | flr | 0xa7bdf0ff | 0x2bdc5d2b | 1 | loop_pos1 | - | 67.5 | 0x5b9dd784 | 0xff00d4570ce01965… |
| 値段待ち（swap） | flr | 0xf975a697 | 0x17aca823 | 1 | swap1 | - | 0.812 | 0x3593564c | 0x745531aac007aa15… |
| 値段待ち（swap） | fraxtal | 0x14c0d4a6 | 0x39cd4db6 | 4 | swap4 | - | 0.0782 | 0x38ed1739 | 0xd2b0ad4d8818653f… |
| 値段待ち（swap） | fraxtal | 0xae75b438 | 0xf613e798 | 3 | swap3 | - | 1.79e-05 | 0xf9dc9ce5 | 0x1b024dd448302f40… |
| 値段待ち（swap） | fraxtal | 0xb05d3bac | 0x39cd4db6 | 1 | swap1 | - | 0.0357 | 0x38ed1739 | 0x92d322b9760502b9… |
| 値段待ち（swap） | fraxtal | 0x9008ea4c | 0x39cd4db6 | 1 | swap1 | - | 6.75e-06 | 0x38ed1739 | 0x062bad87766403d5… |
| 値段待ち（swap） | gnosis | 0x4cd934be | 0x08c985f2 | 4 | swap4 | - | 0.0123 | 0x2f139e4f | 0x06a5f4b1b2f4503b… |
| 値段待ち（swap） | gnosis | 0x5f886cb3 | 0x6a000f20 | 4 | swap4 | WXDAI-4000 | 0.000335 | 0xe3ead59e | 0x4b92acf0747d33ec… |
| 値段待ち（未知トークンが増える） | gnosis | 0x171b25bc | 0x30809644 | 1 | loop_pos1 | - | 1.17e-11 | 0x522bb704 | 0xfa802a201a6d6792… |
| 値段待ち（swap） | gnosis | 0xc0aa8d23 | 0x6a000f20 | 1 | swap1 | WXDAI+67.78 | 0.00033 | 0xe3ead59e | 0xcfc90e1b48f986d0… |
| 値段待ち（swap） | gnosis | 0xb07c94a0 | 0x1dafb31c | 1 | swap1 | WETH+0.01646 WXDAI-25 | 0.000319 | 0xf5863ba5 | 0x1ad0dc11b6b3d7bd… |
| 値段待ち（swap） | hyperevm | 0x8109ea0f | 0x76d91074 | 3 | swap3 | - | 8.32e-05 | 0xa026383e | 0xad3bdeee90cc6a53… |
| 値段待ち（swap） | ink | 0x19dadee1 | 0x112908da | 2 | swap2 | - | 2.32e-07 | 0x3593564c | 0x19768a42a7566f28… |
| 値段待ち（swap） | ink | 0xb0da7679 | 0x112908da | 1 | swap1 | - | 6.42e-08 | 0x3593564c | 0x75945c1831ce3b23… |
| 値段待ち（swap） | ink | 0xe1597b02 | 0x112908da | 1 | swap1 | - | 1.92e-07 | 0x3593564c | 0xcae0d337f4454252… |
| 値段待ち（swap） | linea | 0xe3229309 | 0x0b64ba23 | 1 | swap1 | - | 1.14e-05 | 0xad271fa3 | 0x2a13d6b6b0d310a2… |
| 値段待ち（swap） | linea | 0xc700b28c | 0x3921e8cb | 1 | swap1 | - | 1.21e-05 | 0xbc651188 | 0xa5de729a991fc0bd… |
| 値段待ち（swap） | mantle | 0x8a0b8392 | 0x5628a59d | 2 | swap2 | - | 0.0188 | 0x414bf389 | 0xc8f8905f864ef255… |
| 値段待ち（swap） | mantle | 0xe7cac669 | 0x5628a59d | 2 | swap2 | - | 0.0162 | 0x414bf389 | 0x699ea8f1838c64f1… |
| 値段待ち（swap） | morph | 0x58235bf9 | 0xa7304d32 | 2 | swap2 | - | 2.31e-06 | 0x5023b4df | 0xcbc9d5c25c422d6f… |
| 値段待ち（swap） | morph | 0xacc18e53 | 0xa7304d32 | 1 | swap1 | - | 2.04e-06 | 0x5023b4df | 0xe8fda6a05ccd36f5… |
| 値段待ち（swap） | optimism | 0x18a3dcf7 | 0x98374401 | 4 | swap4 | USDC-140.2 WETH+0.1 | 2.9e-06 | 0x49c36c07 | 0x71b6c9e34ff89326… |
| 値段待ち（swap） | polygon | 0xa69daccd | 0x68b34658 | 3 | swap3 | USDT+778 | 0.197 | 0x5ae401dc | 0x2bce875c100287da… |
| 値段待ち（swap） | polygon | 0x4f457642 | 0x8ca97f41 | 3 | swap3 | - | 0.206 | 0xd9f0f7f5 | 0x012eb433d2d7d6a3… |
| 値段待ち（swap） | polygon | 0x57c8ec7e | 0x8ca97f41 | 3 | swap3 | - | 0.196 | 0xd9f0f7f5 | 0x058414250ffe2063… |
| 値段待ち（swap） | polygon | 0x40f6f051 | 0x25a4b842 | 3 | swap3 | - | 0.173 | 0xd9f0f7f5 | 0x113147bd0b2ac37f… |
| 値段待ち（swap） | polygon | 0xcd88f399 | 0x25a4b842 | 3 | swap3 | - | 0.179 | 0xd9f0f7f5 | 0x3e6fefb70911c88c… |
| 値段待ち（swap） | polygon | 0x0fe0a995 | 0x8ca97f41 | 3 | swap3 | - | 0.308 | 0xd9f0f7f5 | 0x55f96f0aa03e4dbd… |
| 値段待ち（swap） | polygon | 0x754e519f | 0x25a4b842 | 2 | swap2 | - | 0.179 | 0xd286f3cf | 0xa393cb19b345c3c2… |
| 値段待ち（swap） | polygon | 0x96d0e9a1 | 0xb21e8ec8 | 2 | swap2 | WETH+0.008562 | 0.0903 | 0x192b4f9e | 0x9f72602bd0f9b63d… |
| 値段待ち（swap） | polygon | 0x9c4eca2f | 0x8ca97f41 | 2 | swap2 | - | 0.124 | 0xd9f0f7f5 | 0x68ef592fc0312301… |
| 値段待ち（swap） | polygon | 0xd5682dfd | 0x25a4b842 | 2 | swap2 | - | 0.115 | 0xd9f0f7f5 | 0xf9a8b8086ea874ea… |
| 値段待ち（未知トークンが増える） | polygon | 0x1fbbd549 | 0x6652d0f0 | 2 | loop_pos2 | - | 0.204 | 0xd9f0f7f5 | 0x3e6614c1a99df3d5… |
| 値段待ち（未知トークンが増える） | polygon | 0x3975d9ab | 0x6652d0f0 | 2 | loop_pos2 | - | 0.22 | 0xd9f0f7f5 | 0x50387775ec898c32… |
| 値段待ち（swap） | polygon | 0x1fad466f | 0x8ca97f41 | 2 | swap2 | - | 0.198 | 0xd286f3cf | 0x828fa06ef77610ec… |
| 値段待ち（swap） | polygon | 0x2d372f18 | 0x25a4b842 | 2 | swap2 | - | 0.121 | 0xd286f3cf | 0xfc930e3b641d334f… |
| 値段待ち（swap） | polygon | 0xee8411a0 | 0xb21e8ec8 | 1 | swap1 | WETH+0.009002 | 0.0594 | 0x192b4f9e | 0x2f512da9484e3864… |
| 値段待ち（swap） | polygon | 0xb747a8d8 | 0xcea0bb7d | 1 | swap1 | WETH+0.07548 | 0.0985 | 0x2f139e4f | 0x7158cff079da1686… |
| 値段待ち（swap） | polygon | 0x8c2c2bf2 | 0xa5e0829c | 1 | swap1 | - | 0.259 | 0x5c11d795 | 0x27845f7646e1bca1… |
| 値段待ち（swap） | robinhood | 0x01f5be60 | 0xe4a42541 | 1 | swap1 | - | 3.78e-06 | 0x42377c20 | 0x73bc0f2893bc5683… |
| 値段待ち（swap） | robinhood | 0x020c648c | 0xe4a42541 | 1 | swap1 | - | 1.04e-05 | 0x42377c20 | 0xc3a55fdef204f7ff… |
| 値段待ち（swap） | robinhood | 0x014007e8 | 0xe4a42541 | 1 | swap1 | - | 8e-06 | 0x42377c20 | 0xe6a480e4946d9e1f… |
| 値段待ち（swap） | sonic | 0x0f0067cd | 0x4346f1a8 | 1 | swap1 | - | 0.0231 | 0xfd66ae06 | 0xfe0cab0cb1a77288… |
| 値段待ち（swap） | unichain | 0x0de6f029 | 0xc9f37846 | 1 | swap1 | - | 1.76e-06 | 0x00040000 | 0xfd3c452332be3043… |
| 値段待ち（未知トークンが増える） | zksync | 0xffffffff | 0x8cc4947a | 1 | loop_pos1 | - | 9.83e-06 | 0x457094cc | 0x138a13943a0a62a5… |
