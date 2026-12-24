# 値段の係が取り消す Aave 型の Pool（2026-12-24 11:56 JST、tools/scout_batch_staleoracle.py、scout-fable-pc）

台帳（event_ledger の top）の Aave 型 57 行（35 チェーン）と Core の Colend に、Pool → 番地の係 → 値段の係 → getAssetPrice（先頭 2 通貨）を公開ノードで流した。動いている 54、読めない 3（hyperliquid の 2 行は hyperevm と同じ番地、fraxtal・taiko は別名の行で読めている）、止まっている 1（Colend）。
結論：清算の印が台帳に出た Pool に、値段が止まったものは無い（印が出る＝値段が動いている、なので当たり前の結果）。この軸で探すべきは台帳に無い Pool で、--pool で足して流す。

| チェーン | Pool | 値段の係 | 判定 | 取り消しの中身 |
|---|---|---|---|---|
| mantle | 0x458f293454fe0d67ec0655f3672301301dd51422 | 0x47a063cfda980532267970d478ec340c0f80e8df | 動いている |  |
| mantle | 0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3 | 0x870c9692ab04944c86ec6feef63f261226506efc | 動いている |  |
| mantle | 0xd9a41322336133f2b026a65f2426647bd0bf690c | 0xce8aba854d0dc9e620c318102c80528bc7e3ef19 | 動いている |  |
| hdx | 0x1b02e051683b5cfac5929c25e84adb26ecf87b38 | 0xad33c0f0c42c5a0eaa65b5895d2bdb20cb6e8760 | 動いている |  |
| hdx | 0x2ce2cfff743cdb6637f4b5d351937a541b8c8923 | 0xce5bb65e09f69c038b1f1ea447eedbf1c365afcc | 動いている |  |
| astr | 0x4df48b292c026f0340b60c582f58aa41e09ff0de | 0x5f7c3639a854a27dff64b320de5c9caf9c4bd323 | 動いている |  |
| astr | 0x90384334333f3356efdd5b20016350843b90f182 | 0xbb5893e0f744b3d6305d49b1da6bc04fe922ac15 | 動いている |  |
| manta | 0x2f9bb73a8e98793e26cb2f6c4ad037bdf1c6b269 | 0xff679e5b4178a2f74a56f0e2c0e1fa1c80579385 | 動いている |  |
| kava | 0x4492aebccccc52fb3d95834622d05404aca6657a | 0xbdee40f785bf4ff06c6420f9f1415e384ca5f8e5 | 動いている |  |
| kava | 0x4938b9a8c5753cbb1f4f85c4a09105d2434d2155 | 0x49a7b8c9390d067ff517d956f15ce1d04aeb621d | 動いている |  |
| pls | 0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2 | 0x54586be62e3c3580375ae3723c145253060ca0c2 | 動いている |  |
| celo | 0x970b12522ca9b4054807a2c5b736149a5be6f670 | 0xba2224905ad3cdba6c1b764cd62fda52bd524d29 | 動いている |  |
| optimism | 0x345d2827f36621b02b783f7d5004b4a2fec00186 | 0x1bc889345c912d5462b71e019f9dccba33d83db4 | 動いている |  |
| optimism | 0x794a61358d6845594f94dc1db02a252b5b4814ad | 0xd81eb3728a631871a7ebbad631b5f424909f0c77 | 動いている |  |
| optimism | 0x801e0dc6383f26e8152fecaafba04f1835583fbf | 0xe49108f219d50e9fec2a683a79d9970120256aa4 | 動いている |  |
| optimism | 0x8fd4af47e4e63d1d2d45582c3286b4bd9bb95dfe | 0x9aeefef549323511e027d70562f0c7edcdeb294c | 動いている |  |
| linea | 0xc6ff96aefd1cc757d56e1e8dcc4633dd7aa5222d | 0xcf3c9bf6cad62a5ef2037322de6da8216f31f9ec | 動いている |  |
| gnosis | 0xfb9b496519fca8473fba1af0850b6b8f476bfdb3 | 0xb4ae809ad7ceb7e5b579dedd0de7c213ad5ab516 | 動いている |  |
| ink | 0x2816cf15f6d2a220e789aa011d5ee4eb6c47feba | 0x4758213271bfdc72224a7a8742dc865fc97756e1 | 動いている |  |
| polygon | 0x794a61358d6845594f94dc1db02a252b5b4814ad | 0xb023e699f5a33916ea823a16485e259257ca8bd1 | 動いている |  |
| polygon | 0x8dff5e27ea6b7ac08ebfdf9eb090f32ee9a30fcf | 0x0229f777b0fab107f9591a41d5f02e4e98db6f2d | 動いている |  |
| ethereum | 0x7d2768de32b0b80b7a3454c06bdac94a69ddc7a9 | 0xa50ba011c48153de246e5192c8f9258a2ba79ca9 | 動いている |  |
| ethereum | 0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2 | 0x54586be62e3c3580375ae3723c145253060ca0c2 | 動いている |  |
| ethereum | 0xc13e21b648a5ee794902342038ff3adab66be987 | 0x8105f69d9c41644c6a0803fda7d03aa70996cfd9 | 動いている |  |
| ethereum | 0xd55b0b380a84b365bba7a9eed4dd6156eb0ccb1a | 0xa9dde8cc10c7903f62cd9a27514db2f693d7e337 | 動いている |  |
| arbitrum | 0x794a61358d6845594f94dc1db02a252b5b4814ad | 0xb56c2f0b653b2e0b10c9b928c8580ac5df02c7c7 | 動いている |  |
| arbitrum | 0xee40097b7c3dc7ef73dc21ac7d15eb00f4b4964e | 0xd99117e07007d577f89b9c0b9e197a00ddff36da | 動いている |  |
| base | 0x8f44fd754285aa6a2b8b9b97739b79746e0475a7 | 0xfdd4e83890bccd1fbf9b10d71a5cc0a738753b01 | 動いている |  |
| base | 0xa238dd80c259a72e81d7e4664a9801593f98d1c5 | 0x2cc0fc26ed4563a5ce5e8bdcfe1a2878676ae156 | 動いている |  |
| plume-mainnet | 0x2a8d6a5fab9190580006187b6693f4f69ee2b07d | 0x4e269bba050a1a4ea0a0008858513faf6b0f6375 | 動いている |  |
| plume-mainnet | 0x83aa6ba98e09a7d4f52dd171f5a0c49d1916ffd6 | 0x773cf8a4cd082d1b695e76cbb619f6042c7ead99 | 動いている |  |
| scroll | 0x11fcfe756c05ad438e312a7fd934381537d3cffe | 0x04421d8c506e2fa2371a08efaabf791f624054f3 | 動いている |  |
| scroll | 0x4ce1a1ec13dbd9084b1a741b036c061b2d58dabf | 0x1958be6b2dabeff36ff0665149e667717f5e573a | 動いている |  |
| mode | 0x04c3f4c9b12b1041b2fd2e481452e7c861fe1ff8 | 0xdb8f22d946e401f800c42dfe55c7b1e812b6d710 | 動いている |  |
| soneium | 0x3c3987a310ee13f7b8cbbe21d97d4436ba5e4b5f | 0x18530af497f558e23134e223244f353ea776af2a | 動いている |  |
| zksync | 0x78e30497a3c7527d953c6b1e3541b021a98ac43c | 0xc7f58fca663a8d377b6d0c9703c697f56dc40088 | 動いている |  |
| metis | 0x65dec665ea1e96ee5203db321b5cd413b81b2bd2 | 0xc4ae6cea0f15f5a44e0f8eea1d516af2eccb9709 | 動いている |  |
| metis | 0x90df02551bb792286e8d4f13e0e357b4bf1d6a57 | 0x38d36e85e47ea6ff0d18b0adf12e5fc8984a6f8e | 動いている |  |
| hyperevm | 0x00a89d7a5a02160f20150ebea7a2b5e4879a1a8b | 0xc9fb4fbe842d57eac1df3e641a281827493a630e | 動いている |  |
| hyperevm | 0xcecce0eb9dd2ef7996e01e25dd70e461f918a14b | 0x9be2ac1ff80950dceb816842834930887249d9a8 | 動いている |  |
| hyperliquid | 0x00a89d7a5a02160f20150ebea7a2b5e4879a1a8b |  | 読めない |  |
| hyperliquid | 0xcecce0eb9dd2ef7996e01e25dd70e461f918a14b |  | 読めない |  |
| avalanche | 0x4f01aed16d97e3ab5ab2b501154dc9bb0f1a5a2c | 0xdc336cd4769f4cc7e9d726da53e6d3fc710ceb89 | 動いている |  |
| avalanche | 0x794a61358d6845594f94dc1db02a252b5b4814ad | 0xebd36016b3ed09d4693ed4251c67bd858c3c7c9c | 動いている |  |
| bsc | 0xcb0620b181140e57d1c0d8b724cde623ca963c8c | 0xec203e7676c45455bf8cb43d28f9556f014ab461 | 動いている |  |
| bsc | 0xe29a55a6aeff5c8b1beede5bcf2f0cb3af8f91f5 | 0x3436c4b4a27b793539844090e271591cbcb0303c | 動いている |  |
| fantom | 0x9fad24f572045c7869117160a571b2e50b10d068 | 0xc466e3fee82c6bdc2e17f2eaf2c6f1e91ad10fd3 | 動いている |  |
| fraxtal | 0xd76c827ee2ce1e37c37fc2ce91376812d3c9bce2 |  | 読めない |  |
| kaia-mainnet | 0x4659f938458afb37f3340270fc9cdfe665809c1b | 0x5498066800295fc886d17ba013d578df478f61b6 | 動いている |  |
| kaia-mainnet | 0xcf1af042f2a071df60a64ed4bdc9c7dee40780be | 0x821d2e44984168d278c698fd742d5138c01baaa2 | 動いている |  |
| abstract | 0x8f16b5713f412c5de4951aaf678eb8409101f819 | 0xe4cd99d4698482ff263c300fbe2fa5fe08af1622 | 動いている |  |
| sonic | 0xedc3cfb1aa36c570cc1d374876268bdda2d460cc | 0x4ef3aa6af9174e01c893aa4cd7f26e23c69b7b83 | 動いている |  |
| taiko | 0x4ab85bf9ea548410023b25a13031e91b4c4f3b91 |  | 読めない |  |
| etlk | 0x3bd16d195786fb2f509f2e2d7f69920262ef114d | 0xecf313de38aa85ef618d06d1a602baa917d62525 | 動いている |  |
| frax | 0xd76c827ee2ce1e37c37fc2ce91376812d3c9bce2 | 0x29adcba0244be0dd9220ae114f8edae5ccda87ab | 動いている |  |
| tko-mainnet | 0x4ab85bf9ea548410023b25a13031e91b4c4f3b91 | 0x47bd9d96b420709b2c6270da99459de9b3550ea1 | 動いている |  |
| zkcro | 0x4643aca481f5c9843cb73cd9ed274a1b247f3d2b | 0xf43e78e5f1204c5cab40dd2825f1bee9451e267e | 動いている |  |
| core | 0x0cea9f0f49f30d376390e480ba32f903b43b19c5 | 0x6b994bdf6dff79db2dac6ee1475b4d91b4ac1d97 | 止まっている（Pyth の StalePrice） | 0x19abf40e |
