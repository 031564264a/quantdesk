# 調査の表の Lending・CDP の番地（台帳に無いもの）に、Aave 型の値段の係の読み取りを流した（2026-12-24 12:16 JST、tools/scout_batch_staleoracle_survey.py、scout-fable-pc）

読んだもの：wiki の status/llama_survey の Lending・CDP の行の contracts_live のうち、event_ledger の top に無い番地。公開ノード（tools/rpc_quick.py）に Multicall3 の aggregate3 で、番地 → ADDRESSES_PROVIDER()／getAddressesProvider()／getPool()／getLendingPool() → getReservesList() → getPriceOracle() → getAssetPrice（全通貨、40 個まで）。読んだブロックは 12:10〜12:12 JST の latest。
「行」が（番地の係から）のものは、表の番地が読み取り用の契約で、そこから Pool にたどったもの。TVL はその行の値（たどった Pool は 0 と出る）。

番地 1898 個（63 チェーン）、Aave 型の Pool と読めたもの 82、値段が取り消し・0 のある Pool 15、読めないチェーン 6（citrea, filecoin, robinhood, somnia, vc, xdc）

| チェーン | 行 | TVL(USD) | Pool | 値段の係 | 通貨 | ok | 値段 0 | 取り消し | 取り消しの中身 |
|---|---|---|---|---|---|---|---|---|---|
| arbitrum | zarban | 26,462 | 0xc62545b7f466317b014773d1c605ca0d0931b0fd | 0x3d6a1200c2cda34d1497d66aba0e526f071629a9 | 8 | 8 | 0 | 0 |  |
| arbitrum | aimstrong | 16 | 0x7c94606f2240e61e242d14ed984aa38fa4c79c0c |  | 0 | 0 | 0 | 0 |  |
| arbitrum | themis-protocol | 2 | 0x75f805e2fb248462e7817f0230b36e9fae0280fc | 0xc8f42db9eb6ab58bbfa6e2642107a6086cb4473b | 14 | 0 | 0 | 14 | revert×14 |
| arbitrum | （番地の係から） | 0 | 0x4b801fb6f0830d070f40aff9adfc8f6939cc1f8d | 0x406010da9450f62339fbf9e0abbb2cef6e426918 | 2 | 2 | 0 | 0 |  |
| arbitrum | （番地の係から） | 0 | 0xe1ee45db12ac98d16f1342a03c93673d74527b55 | 0x16d0d4d24305ae29161a42f51d15dc8586bbdc9b | 8 | 7 | 0 | 1 | 0x08c379a0×1 |
| arbitrum | （番地の係から） | 0 | 0x794a61358d6845594f94dc1db02a252b5b4814ad | 0xb56c2f0b653b2e0b10c9b928c8580ac5df02c7c7 | 21 | 21 | 0 | 0 |  |
| avalanche | （番地の係から） | 0 | 0x794a61358d6845594f94dc1db02a252b5b4814ad | 0xebd36016b3ed09d4693ed4251c67bd858c3c7c9c | 18 | 18 | 0 | 0 |  |
| base | radiant-v2 | 64,065 | 0x17042a220b138b203f67fdf62fa7add8cb16ccaa | 0x211dd83f6e49fd63c8db4dbaea5358256acfb350 | 2 | 2 | 0 | 0 |  |
| base | radiant-v2 | 64,065 | 0x260000459e0d1c46ade027e552adc911e0742b50 | 0x211dd83f6e49fd63c8db4dbaea5358256acfb350 | 2 | 2 | 0 | 0 |  |
| base | radiant-v2 | 64,065 | 0x520411c27a950b731e0d4d5350e0caea51b1426f | 0x211dd83f6e49fd63c8db4dbaea5358256acfb350 | 2 | 2 | 0 | 0 |  |
| base | radiant-v2 | 64,065 | 0xd111c7da1ebdf4d2ff2d234a61a806b03187cec9 | 0x211dd83f6e49fd63c8db4dbaea5358256acfb350 | 2 | 1 | 0 | 1 | revert×1 |
| base | polter-finance | 1,840 | 0x33ca62504cebab919f0fca94562413ee121a9798 | 0xc588bf881a1a743d70d9dd3faf9ef4885edaeda7 | 4 | 4 | 0 | 0 |  |
| base | aimstrong | 48 | 0x7c94606f2240e61e242d14ed984aa38fa4c79c0c |  | 0 | 0 | 0 | 0 |  |
| base | （番地の係から） | 0 | 0x525ee31c7f150e0c9383c5c5e3644c6aa02ed6f2 | 0x7f4d47fde1db469388f945305a1d46e88f1010cd | 3 | 3 | 0 | 0 |  |
| base | （番地の係から） | 0 | 0x6374a1f384737bccccd8fae13064c18f7c8392e5 | 0x1e013acd4540a2b7803405eb0433386a5aad9d80 | 3 | 3 | 0 | 0 |  |
| base | （番地の係から） | 0 | 0xa238dd80c259a72e81d7e4664a9801593f98d1c5 | 0x2cc0fc26ed4563a5ce5e8bdcfe1a2878676ae156 | 15 | 15 | 0 | 0 |  |
| bob | （番地の係から） | 0 | 0x6d8fe6eaa893860aa1b877a8ca4f0a6cbd4249f7 | 0x89d2e832edaaff8c228a57a1602a1f7950ea2d39 | 2 | 2 | 0 | 0 |  |
| bob | （番地の係から） | 0 | 0x35b3f1bfe7cbe1e95a3dc2ad054eb6f0d4c879b6 | 0x1ad709515052e51057553187624dea464bc00dd2 | 5 | 5 | 0 | 0 |  |
| bob | （番地の係から） | 0 | 0xf30be9e5ef4359b1c75c3d4e11a5ec16c6515dd5 | 0x6b383ea59457e608b04853d0e501a581394a884a | 3 | 0 | 0 | 3 | 0xbc97cdd2×3 |
| bsc | radiant-v2 | 40,743 | 0x486a97dd8341c7590238b583580c78dc9151b8a6 | 0x1029a53c7e8e00bf9272533cd1cbec395073a165 | 2 | 1 | 0 | 1 | 0x012c7617×1 |
| bsc | radiant-v2 | 40,743 | 0x8e4660b30d09c94ea77795727c55d69799a9abd1 | 0x1029a53c7e8e00bf9272533cd1cbec395073a165 | 2 | 2 | 0 | 0 |  |
| bsc | radiant-v2 | 40,743 | 0xc4a09dd3dcc7d95e0bd525eff7f2968514de23b2 | 0x1029a53c7e8e00bf9272533cd1cbec395073a165 | 2 | 2 | 0 | 0 |  |
| bsc | multiplier | 27,152 | 0x503fba251cdc4c06a1eeea4faf89e3fafc5923a6 | 0x09acd9fab68294f461fbded1f5cadd9eecfaffb2 | 7 | 6 | 0 | 1 | revert×1 |
| bsc | aimstrong | 74 | 0xa0a61cfa5798976b0064fbbffc73dc81080d929f |  | 0 | 0 | 0 | 0 |  |
| btr | （番地の係から） | 0 | 0xea5c99a3cca5f95ef6870a1b989755f67b6b1939 | 0x191a6ac7cbc29de2359de10505e05935a1ed5478 | 10 | 10 | 0 | 0 |  |
| btr | （番地の係から） | 0 | 0xc486115c7db399f0e080a3713bf01b65cc8a5b64 | 0x7595dac82a694cb03bfa4e83a2feb5fda55d481d | 2 | 2 | 0 | 0 |  |
| cataclysm-1 | （番地の係から） | 0 | 0x7e76506a31215a7ac6cb91ebd8d4abd345c52158 | 0x03672e0898094c7f33e81345f8e10093079175ee | 4 | 3 | 0 | 1 | 0x08c379a0×1 |
| celo | （番地の係から） | 0 | 0x3e59a31363e2ad014dcbc521c4a0d5757d9f3402 | 0x1e693d088cefd1e95ba4c4a5f7eea41a1ec37e8b | 6 | 6 | 0 | 0 |  |
| celo | （番地の係から） | 0 | 0x970b12522ca9b4054807a2c5b736149a5be6f670 | 0xba2224905ad3cdba6c1b764cd62fda52bd524d29 | 5 | 5 | 0 | 0 |  |
| core | （番地の係から） | 0 | 0x7454e4acc4b7294f740e33b81224f50c28c29301 | 0x90ad8dcad1455cd7face0f72de8eb5ab5ea1e6e6 | 2 | 2 | 0 | 0 |  |
| core | （番地の係から） | 0 | 0x67197de79b2a8fc301bab591c78ae5430b9704fd | 0x5ca296a74278bfc0fe3ee86abf7f536afef520f8 | 6 | 6 | 0 | 0 |  |
| ethereum | aave-v2 | 11,374,093,824 | 0x7937d4799803fbbe595ed57278bc4ca21f3bffcb | 0xa50ba011c48153de246e5192c8f9258a2ba79ca9 | 23 | 23 | 0 | 0 |  |
| ethereum | （番地の係から） | 0 | 0x4e033931ad43597d96d6bcc25c280717730b58b1 | 0xe3c061981870c0c7b1f3c4f4bb36b95f1f260be6 | 9 | 9 | 0 | 0 |  |
| ethereum | （番地の係から） | 0 | 0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2 | 0x54586be62e3c3580375ae3723c145253060ca0c2 | 40 | 40 | 0 | 0 |  |
| ethereum | （番地の係から） | 0 | 0x35b3f1bfe7cbe1e95a3dc2ad054eb6f0d4c879b6 | 0x1ad709515052e51057553187624dea464bc00dd2 | 5 | 5 | 0 | 0 |  |
| ethereum | （番地の係から） | 0 | 0x0aa97c284e98396202b6a04024f5e2c65026f3c0 | 0x43b64f28a678944e0655404b0b98e443851cc34f | 4 | 4 | 0 | 0 |  |
| fantom | polter-finance | 9,691 | 0x867faa51b3a437b4e2e699945590ef4f2be2a6d5 | 0x6808b5ce79d44e89883c5393b487c4296abb69fe | 10 | 10 | 0 | 0 |  |
| fantom | （番地の係から） | 0 | 0x794a61358d6845594f94dc1db02a252b5b4814ad | 0xfd6f3c1845604c8ae6c6e402ad17fb9885160754 | 10 | 0 | 0 | 10 | revert×10 |
| flow-mainnet | （番地の係から） | 0 | 0xbc92aac2dbbf42215248b5688eb3d3d2b32f2c8d | 0x7287f12c268d7dff22aaa5c2aa242d7640041cb1 | 9 | 9 | 0 | 0 |  |
| flow-mainnet | （番地の係から） | 0 | 0x23946e2fa751f0aecf655a59613bef86e20881b5 | 0xb84736f2864139f4e78760bd2fa54b2de960bf5d | 3 | 3 | 0 | 0 |  |
| gnosis | （番地の係から） | 0 | 0x5e15d5e33d318dced84bfe3f4eace07909be6d9c | 0x062b9d1d3f5357ef399948067e93b81f4b85db7a | 11 | 10 | 0 | 1 | revert×1 |
| gnosis | （番地の係から） | 0 | 0xb50201558b00496a145fe76f7424749556e326d8 | 0xeb0a051be10228213baeb449db63719d6742f7c4 | 9 | 9 | 0 | 0 |  |
| gnosis | （番地の係から） | 0 | 0x207e9def17b4bd1045f5af2c651c081f9fdb0842 | 0x80e08a2042f4135f6ca72ba2fd0e7caeb2ee30ef | 7 | 6 | 0 | 1 | revert×1 |
| goat | （番地の係から） | 0 | 0x4b801fb6f0830d070f40aff9adfc8f6939cc1f8d | 0x406010da9450f62339fbf9e0abbb2cef6e426918 | 6 | 6 | 0 | 0 |  |
| hemi | （番地の係から） | 0 | 0xfeace246dc83ba5e4e95a67b1357d6fd7c3c088f | 0xbd7b508ca45da9165dd833aa4926a78bccd57d7a | 13 | 13 | 0 | 0 |  |
| hyperevm | （番地の係から） | 0 | 0xc0fd3f8e8b0334077c9f342671be6f1a53001f12 | 0x2a740743fc385197a71f0d1773e419715b88d734 | 6 | 4 | 0 | 2 | 0x19abf40e×2 |
| hyperevm | （番地の係から） | 0 | 0x8cc02b048dea40d8d0d13eac9866f5bb42d3f4e9 | 0xa9e767e74aaaf77419a10f8c58535a785321647a | 2 | 2 | 0 | 0 |  |
| iotex-mainnet | （番地の係から） | 0 | 0x4b801fb6f0830d070f40aff9adfc8f6939cc1f8d | 0x406010da9450f62339fbf9e0abbb2cef6e426918 | 2 | 2 | 0 | 0 |  |
| iotex-mainnet | （番地の係から） | 0 | 0x29ee512b76f58ff4d281c49c7d1b6b248c79f009 | 0x7e7f585ae9cd6fec3d5a761a39eea75bf72bcf7a | 4 | 4 | 0 | 0 |  |
| kaia-mainnet | （番地の係から） | 0 | 0x29ee512b76f58ff4d281c49c7d1b6b248c79f009 | 0x7e7f585ae9cd6fec3d5a761a39eea75bf72bcf7a | 2 | 2 | 0 | 0 |  |
| kaia-mainnet | （番地の係から） | 0 | 0xcf1af042f2a071df60a64ed4bdc9c7dee40780be | 0x821d2e44984168d278c698fd742d5138c01baaa2 | 7 | 7 | 0 | 0 |  |
| linea | （番地の係から） | 0 | 0xc47b8c00b0f69a36fa203ffeac0334874574a8ac | 0xcfdada7dcd2e785cf706badbc2b8af5084d595e9 | 9 | 9 | 0 | 0 |  |
| mantle | （番地の係から） | 0 | 0x458f293454fe0d67ec0655f3672301301dd51422 | 0x47a063cfda980532267970d478ec340c0f80e8df | 10 | 10 | 0 | 0 |  |
| mantle | （番地の係から） | 0 | 0x7c9c6f5bed9cfe5b9070c7d3322cf39ead2f9492 | 0x6f1b94b8260af71fec42ec61fc354f43fb3d6293 | 11 | 10 | 0 | 1 | 0x08c379a0×1 |
| megaeth | （番地の係から） | 0 | 0x7e324abc5de01d112afc03a584966ff199741c28 | 0x421117d7319e96d831972b3f7e970bbfe29c4f21 | 9 | 9 | 0 | 0 |  |
| metis | （番地の係から） | 0 | 0x90df02551bb792286e8d4f13e0e357b4bf1d6a57 | 0x38d36e85e47ea6ff0d18b0adf12e5fc8984a6f8e | 5 | 5 | 0 | 0 |  |
| mode | （番地の係から） | 0 | 0x7454e4acc4b7294f740e33b81224f50c28c29301 | 0x90ad8dcad1455cd7face0f72de8eb5ab5ea1e6e6 | 2 | 2 | 0 | 0 |  |
| monad | （番地の係から） | 0 | 0x69a5f9ad4f96ebf0a0c792dd42a01cc5c0102fef | 0x0c02b2c2038066c10eab8fe1d5cdb73d5a78a1bf | 14 | 14 | 0 | 0 |  |
| okb | （番地の係から） | 0 | 0xe3f3caefdd7180f884c01e57f65df979af84f116 | 0x91fc11136d5615575a0fc5981ab5c0c54418e2c6 | 13 | 13 | 0 | 0 |  |
| optimism | （番地の係から） | 0 | 0x794a61358d6845594f94dc1db02a252b5b4814ad | 0xd81eb3728a631871a7ebbad631b5f424909f0c77 | 14 | 14 | 0 | 0 |  |
| pharos | （番地の係から） | 0 | 0xd9b9e4f8257bff9b1415d74c1ef88d8057f60cba | 0xa2ed1c2149978cc817ccf4bb1bb0a9982163a7be | 3 | 3 | 0 | 0 |  |
| pharos | （番地の係から） | 0 | 0xdef0eb584700fc81c73accd555cb6cea5fb85c3e | 0xdc6b05da37cec58f0f31cceb857503f1df0d0ad9 | 2 | 2 | 0 | 0 |  |
| plasma | 246club | 73,241 | 0x925a2a7214ed92428b5b1b090f80b25700095e12 | 0x33e0b3fc976dc9c516926ba48cfc0a9e10a2aaa5 | 19 | 19 | 0 | 0 |  |
| plume-mainnet | （番地の係から） | 0 | 0x6d8fe6eaa893860aa1b877a8ca4f0a6cbd4249f7 | 0x89d2e832edaaff8c228a57a1602a1f7950ea2d39 | 5 | 5 | 0 | 0 |  |
| plume-mainnet | （番地の係から） | 0 | 0xb8fcefbb1c92ae7b41eee40ebc91c810836fac46 | 0xe776a6e8e4cc93b66430feed830a0deae6f13a1d | 8 | 8 | 0 | 0 |  |
| plume-mainnet | （番地の係から） | 0 | 0x83aa6ba98e09a7d4f52dd171f5a0c49d1916ffd6 | 0x773cf8a4cd082d1b695e76cbb619f6042c7ead99 | 16 | 16 | 0 | 0 |  |
| polygon | rnt-lend | 20,622,603 | 0x67dc8037db6309dd5571d82c65f5f593f7da1505 | 0x9e313d8cda997dceea20bea444720702958cd0f3 | 40 | 40 | 0 | 0 |  |
| polygon | （番地の係から） | 0 | 0x794a61358d6845594f94dc1db02a252b5b4814ad | 0xb023e699f5a33916ea823a16485e259257ca8bd1 | 21 | 21 | 0 | 0 |  |
| rsk | （番地の係から） | 0 | 0x526d06c65777ea6d56d7a1dd47cd79230ddf72e9 | 0x2f4e2f13fd5ee376299cf1ddf9191c4d8691c0b9 | 11 | 11 | 0 | 0 |  |
| scroll | （番地の係から） | 0 | 0xa90fb5234a659b7e5738775f8b48f8f833b3451c | 0xca2d15d6c7d9f8f9a6952c92097be6043bd695a7 | 2 | 2 | 0 | 0 |  |
| scroll | （番地の係から） | 0 | 0x11fcfe756c05ad438e312a7fd934381537d3cffe | 0x04421d8c506e2fa2371a08efaabf791f624054f3 | 5 | 5 | 0 | 0 |  |
| sei | （番地の係から） | 0 | 0xe5eb6abba365a49c8624532acaed54a47cc36d3c | 0xfb8327097e19c16b7a8c9167d9c3ddbe0075bd44 | 2 | 2 | 0 | 0 |  |
| sei | （番地の係から） | 0 | 0x4a4d9abd36f923cba0af62a39c01dec2944fb638 | 0xa1ce28cebab91d8df346d19970e4ee69a6989734 | 19 | 19 | 0 | 0 |  |
| sei | （番地の係から） | 0 | 0x7b5b1a719d54664657451db7600fd5c3ca0fa136 | 0xbdecf329328cd5a8b0035697163b61d7268887ae | 2 | 2 | 0 | 0 |  |
| soneium | （番地の係から） | 0 | 0x6807dc923806fe8fd134338eabca509979a7e0cb | 0xb1532b76d054c9f9e61b25c4d91f69b4133e4671 | 2 | 2 | 0 | 0 |  |
| soneium | （番地の係から） | 0 | 0xdd3d7a7d03d9fd9ef45f3e587287922ef65ca38b | 0x20040a64612555042335926d72b4e5f667a67fa1 | 3 | 3 | 0 | 0 |  |
| sonic | polter-finance | 0 | 0x4de3e7e8be48d6094cfa34323e6cc22308d56b52 | 0xdbe14aaf6fb1a076f2744e88a908844cf9111282 | 4 | 4 | 0 | 0 |  |
| sonic | （番地の係から） | 0 | 0x974e2b16ddbf0ae6f78b4534353c2871213f2dc9 | 0x8b838ea8572c57df644baa71b3aeb454251056a4 | 2 | 2 | 0 | 0 |  |
| sonic | （番地の係から） | 0 | 0x3c1daa1c94cc948bdb128d0469e70a699030ff25 | 0x319f2e658a6291606b977ceef469190d60a0ef66 | 3 | 3 | 0 | 0 |  |
| sonic | （番地の係から） | 0 | 0x5362dbb1e601abf3a4c14c22ffeda64042e5eaa3 | 0xd63f7658c66b2934bd234d79d06aef5290734b30 | 4 | 4 | 0 | 0 |  |
| tko-mainnet | （番地の係から） | 0 | 0xa7f1c55530b1651665c15d8104663b3f03e3386f | 0xbfe57a4cf34dd87c5476ad5a8f520f603ec46f16 | 3 | 3 | 0 | 0 |  |
| zksync | （番地の係から） | 0 | 0x78e30497a3c7527d953c6b1e3541b021a98ac43c | 0xc7f58fca663a8d377b6d0c9703c697f56dc40088 | 8 | 8 | 0 | 0 |  |
