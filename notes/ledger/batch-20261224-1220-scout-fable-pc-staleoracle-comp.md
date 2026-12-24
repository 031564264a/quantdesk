# 調査の表の Lending・CDP の番地（台帳に無いもの）に、Compound v2 型の値段の係の読み取りを流した（2026-12-24 12:20 JST、tools/scout_batch_staleoracle_survey.py --comp、scout-fable-pc）

読んだもの：12:16 の Aave 型の表（batch-20261224-1216-scout-fable-pc-staleoracle-survey）と同じ番地 1,898 個。番地 → getAllMarkets()・oracle() → 市場ごとに oracle.getUnderlyingPrice(cToken)・totalBorrows()・getCash()（Multicall3、公開ノード、latest）。
最後の列は、値段が取り消し・0 で借金のある市場（6 個まで）。fortube・wing は関数は同じだが作りが別で、全部取り消しになる（下の判定ノート）。

番地 1898 個（63 チェーン）、Compound v2 型の Comptroller と読めたもの 37、値段が取り消し・0 の市場のあるもの 15、読めないチェーン 5（citrea, robinhood, somnia, vc, xdc）

| チェーン | 行 | TVL(USD) | Comptroller | 値段の係 | 市場 | ok | 値段 0 | 取り消し | 取り消しの中身 | 取り消し・0 の市場（借金あり） |
|---|---|---|---|---|---|---|---|---|---|---|
| arbitrum | venus-isolated-pools | 1,036,853 | 0x317c1a5739f39046e20b08ac9beea3f10fd43326 | 0xd55a98150e0f9f5e3f6280fc25617a5c93d96007 | 7 | 7 | 0 | 0 |  |  |
| arbitrum | lodestar-v0 | 45,827 | 0x92a62f8c4750d7fbdf9ee1db268d18169235117b | 0xb7723c5259b287e94fb42bdbdf2c190cdeaf1072 | 10 | 1 | 0 | 9 | revert×1 0x08c379a0×8 | 0xf81263eb84dfa118261cb9377f2c46ca04689e6e 0xc9c043a7f80258d492121d2f34e829eb6517eb17 0x01c7068ea92d3da2a1dad145c96c0f9398be93f2 0x7b571111daff9428f7563582242ed29e5949970e 0x2d5a5306e6cd7133ae576eb5edb2128d79d11a88 0xd917d67f9dd5fa3a193f1e076c8c636867a3571b |
| arbitrum | lodestar-v1 | 45,827 | 0xa86dd95c210dd186fa7639f93e4177e97d057576 | 0xbb23e58b16666c23e0efd94ce87f2b9dda38d216 | 15 | 15 | 0 | 0 |  |  |
| avalanche | benqi-lending | 151,496,449 | 0x486af39519b4dc9a7fccd318217352830e8ad9b4 | 0xf81b4c4abf7de8b8fc560d66f0eb70598d8bf15e | 15 | 15 | 0 | 0 |  |  |
| avalanche | benqi-lending | 151,496,449 | 0xd7c4006d33da2a0a8525791ed212bbcd7aca763f | 0x926c0857bcb6b109c1260c3b6660efa8e633d73a | 7 | 7 | 0 | 0 |  |  |
| avalanche | vee-finance | 12,697 | 0x43aad7d8bc661dfa70120865239529ed92faa054 | 0x2e49dd5318c966989f9005629ba324c156239b8b | 8 | 8 | 0 | 0 |  |  |
| avalanche | vee-finance | 12,697 | 0xa67dfed73025b0d61f2515c531dd8d25d4cfd0db | 0x2e49dd5318c966989f9005629ba324c156239b8b | 3 | 3 | 0 | 0 |  |  |
| avalanche | vee-finance | 12,697 | 0xaf7f6f7a1295dedf52a01f5c3f04ad1b502cda6a | 0xbea62b0d42852716e3f0ab805bf39c2771aa4950 | 2 | 2 | 0 | 0 |  |  |
| avalanche | vee-finance | 12,697 | 0xeef69cab52480d2bd2d4a3f3e8f5ccff2923f6ef | 0xbea62b0d42852716e3f0ab805bf39c2771aa4950 | 4 | 4 | 0 | 0 |  |  |
| avalanche | peridot | 282 | 0xbe938cd7c25e0e4d0604fa3f9f0a8b5b67b3d51a | 0x939520dc0e93b23ad82ab123c728bebfd2979b1b | 3 | 3 | 0 | 0 |  |  |
| base | zebradao | 114,263 | 0xbea1d596ae022fae90d84ffaf0907e38a25ed6e7 | 0xe707f57852b1aae5759afde8b3a564192290f7f1 | 6 | 6 | 0 | 0 |  |  |
| base | basin-dao | 167 | 0xba47ccbe10b6addd8385748311a4a9478e74f38d | 0xf866d3730df96ed1c1e1d81a2e9a209392783db0 | 2 | 2 | 0 | 0 |  |  |
| bsc | venus-isolated-pools | 763,512,250 | 0xfd36e2c2a6789db23113685031d7f16329158384 | 0x6592b5de802159f3e74b2486b091d11a8256ab8a | 40 | 40 | 0 | 0 |  |  |
| bsc | green-planet | 1,463,855 | 0x1e0c9d09f9995b95ec4175aaa18b49f49f6165a3 | 0xe235ee21299b232b13e9a119e553cc5d8a56cd0c | 15 | 15 | 0 | 0 |  |  |
| bsc | green-planet | 1,463,855 | 0xf54f9e7070a1584532572a6f640f09c606bb9a83 | 0xc23b8af5d68222a2fb835ceb07b009b94e36eff9 | 30 | 29 | 0 | 1 | revert×1 |  |
| bsc | peridot | 298 | 0x6fc0c15531cb5901ac72ab3cfcd9df6e99552e14 | 0x42d5b37cd3682edd0a3dbb242c579bdcb108f47c | 17 | 9 | 8 | 0 |  | 0x65ef95deaa390b2ac34c27c16168ad4369f02afb |
| bsc | cashcow-finance | 0 | 0x44f2a790acb1be42d3f7864e9f73762556eb895e | 0xa35a3784eee16c5eb6f4c735902642a40b4107a5 | 19 | 18 | 0 | 1 | revert×1 | 0x37213ff54a784c8073210b702d3dd7f7a0bbeb88 |
| bsc | fortube | 0 | 0xc78248d676debb4597e88071d3d889eca70e5469 | 0x8405af64328e9b5fcf5f4f3647fbaa04cb07c226 | 40 | 0 | 0 | 40 | revert×40 | 0xbf9213d046c2c1e6775da2363fc47f10c4471255 0x57160962dc107c8fbc2a619aca43f79fd03e7556 0x312e1635bcb5d1410f1bc52640592ea4f63820ef 0xe2272a850188b43e94ed6df5b75f1a2fdcd5ac26 0xf330b39f74e7f71ab9604a5307690872b8125ac8 0xb5c15fd55c73d9beec046cb4dace1e7975dcbbbc |
| ethereum | inverse-finance-frontier | 14,667,633 | 0x4dcf7407ae5c07f8681e1659f626e114a7667339 | 0xe8929afd47064efd36a7fb51da3f8c5eb40c4cb4 | 24 | 23 | 0 | 1 | revert×1 |  |
| ethereum | venus-isolated-pools | 1,558,268 | 0x687a01ecf6d3907658f7a7c714749fac32336d1b | 0xd2ce3fb018805ef92b8c5976cb31f84b4e295f94 | 23 | 23 | 0 | 0 |  |  |
| ethereum | wing-finance | 143,787 | 0x2f9fa63066cfa2d727f57ddf1991557ba86f12c9 | 0x9d5f0495721e9002130a1cb1751d5653181b43e0 | 18 | 0 | 0 | 18 | 0x08c379a0×18 | 0x3c22f604cc8b422f43beca8d8cdef9922b96f454 0x65d999ddaaa6b0424be37a53d5574e43e9433788 0x4fa2425edf435b52016447ab897d300d78c0afe4 0x47dac542c5b9377e3a5d30992a6c32a3ad7f33db 0xd93f4cf882d7d576a8dc09e606b38caf18eda796 0x363838fa35711ea3f8c8f95151203723cc6ee535 |
| ethereum | fungify | 97,778 | 0xf9c70750bf615de83fe7ff62d30c7faacd8f8ba0 | 0x9b960808875000ac17dfae13b72bbdf69df6e7a7 | 34 | 6 | 0 | 28 | 0x19abf40e×28 | 0xbf1c1370cc5a96af40499502f8d5ec9403e0a18a 0xa603cee4fd20c589b5aecbf07356b239cb11ee5a 0xbe7fa0ea83b412509fc0ddf195559c12c59208db 0xcf4825fc274fef983a2d8744751fb41d9125e31b 0x72e96354af32cae18e5b43f16f229bb713b96277 0x3b37c50b237d12aefdc48d14f63dc3009ba35155 |
| ethereum | fortube | 0 | 0x936e6490ed786fd0e0f0c1b1e4e1540b9d41f9ef | 0xf8b640779a2528f81c1cd7fb3b8052090197801d | 35 | 0 | 0 | 35 | revert×35 | 0x5993233d88b4424d9c12e468a39736d5948c2835 0x3ce92b88deaec1037335e614eb6409c95edcac76 0x93b9b852fcd2f964faa7e50ec1374e016260718c 0x51da0a7340874674c488b67200d007e422667650 0xfdd543ed2701deb2a172df4876e60918e28ba217 0x556be90ea81e8abceec2737cf6ae0a6cfee58b40 |
| fantom | fmoney | 85 | 0xb911d8064c0aa338241f349ed802ad4bae6ec034 | 0x326d8bf960d125a71e6f17067ad46d6848c89f49 | 9 | 7 | 0 | 2 | revert×1 0x4e487b71×1 | 0xb36c7855fc4285795e89a88ad44393ab2e65101d |
| fantom | iron-finance | 0 | 0xdc4c597e36fc80876801df0309cc11a7c12e0764 | 0x2fd2f4986133991161c42b40cf9c271a6bb10ea5 | 5 | 0 | 0 | 5 | revert×5 | 0xf20e5dd9bb5ba61a30eb7e0f4568d52ccfa21412 0xdfce3e14a8c77d32fe2455a9e56424f149e2f271 0xa52022fdda46cdd4e6305adf1842726d6983aee7 0xca5427db7ad27acbcf53f3cfa94714ef86111ca4 0xa06a706b2ad8faabe5cb1ce01e0c705c24c4e71e |
| iotex-mainnet | fortube | 0 | 0xf8c5965bfbae9c429f91ba357d930ed78ffd4cf9 | 0x57160962dc107c8fbc2a619aca43f79fd03e7556 | 8 | 0 | 0 | 8 | revert×8 | 0xa705d5be9ddce41b084fda5d52c0eaa8db8ffe4d 0xd57f6b7a1027c2dd3e628653784455172f765671 0xacf518211e3d46999c4d07e783ab869b91f64d54 0xadfaeaef163f9b6e647d28904a5719d60265f542 0x3d1b49ee93eed0495013cc629be342f79e34b6d3 0x8f3e3095b4f74c30201b6347e987abd844bcfb29 |
| metis | agora | 4,990 | 0x3fe29d7412acdade27e21f55a65a7ddcce23d9b3 | 0x1b6684484444ec585b6fbdbc18cfebaee006c566 | 12 | 12 | 0 | 0 |  |  |
| metis | agora | 4,990 | 0x92dceceaf4c0fda373899feea00032e8e8da58da | 0xa825839f183999af8cbdf0452a4ee8105a0b462e | 17 | 17 | 0 | 0 |  |  |
| metis | agora | 4,990 | 0xb36df0773abd23081516f54f9dbb9a99ec27dbb0 | 0x1b6684484444ec585b6fbdbc18cfebaee006c566 | 4 | 4 | 0 | 0 |  |  |
| metis | agora | 4,990 | 0xec1a06f320e6e295ab6892bb4e0f9e29c712f11f | 0x60d9283385b204226522156af9eb7be334ab2f24 | 5 | 5 | 0 | 0 |  |  |
| ontologymainnet | wing-finance | 0 | 0x000a4d6b9e553a7f4bc1b8f94bb7dd37bff6d79b | 0x4f2959e4eeca6efa017514852210113ac768e76b | 7 | 0 | 0 | 7 | 0x08c379a0×7 | 0x9b0e6063a7e409542c1eba386e91ba32236790fb 0x239dc35cbfa5d0f16366068dae4a9b9259e4f265 0xdc23f44425848528d973fb206ead75613048abe0 0x0cfd20f39f95fc52121f24610ed306dfe0eb566a 0xe5bb2c6b83e0db9a529ead458c5d6c289ae2ee84 0x19733e75a3b68ab1f531f19a2402a3b90f8f73d4 |
| polygon | iron-finance | 296,485 | 0xf20fcd005afdd3ad48c85d0222210fe168ddd10c | 0x2572ac57821501c33e0750eba89e9f84b43fc775 | 8 | 8 | 0 | 0 |  |  |
| polygon | fortube | 0 | 0x4ac2735652944fe5c3dd95807287643502e5de51 | 0xa705d5be9ddce41b084fda5d52c0eaa8db8ffe4d | 15 | 0 | 0 | 15 | revert×15 | 0x57160962dc107c8fbc2a619aca43f79fd03e7556 0x312e1635bcb5d1410f1bc52640592ea4f63820ef 0xe2272a850188b43e94ed6df5b75f1a2fdcd5ac26 0xf330b39f74e7f71ab9604a5307690872b8125ac8 0xb5c15fd55c73d9beec046cb4dace1e7975dcbbbc 0x33d6d5f813bf78163901b1e72fb1feb90e72fd72 |
| sonic | fmoney | 1 | 0xd41e9fa6ec7a33f0a6aae5e9420c9d60ec1727e4 | 0x6595930d67ef5c65e8064e6bf35fafa12407f623 | 8 | 8 | 0 | 0 |  |  |
| telosevm | eralend | 35 | 0x5d2f22856dfeb4b5d6a4422fe0182b70d49cafca | 0x045ef8c333da483f37bf4ab2f120dcf49eb0f69b | 3 | 2 | 0 | 1 | revert×1 |  |
| zksync | eralend | 0 | 0x0171ca5b372eb510245f5fa214f5582911934b3d | 0x80d6ac1e28b50dd706c3cf9d8ba000054d1b4283 | 4 | 4 | 0 | 0 |  |  |
| zksync | eralend | 0 | 0xc955d5fa053d88e7338317cc6589635cd5b2cf09 | 0x74b23aa73466ef3206a87d9438b717153a9947a4 | 4 | 4 | 0 | 0 |  |  |
