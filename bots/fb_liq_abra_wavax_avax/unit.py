"""fb_liq_abra_wavax_avax：Avalanche の Abracadabra（WAVAX 担保の Cauldron）の清算を、元手なし・1 取引の形で試算する。

作り手：稼ぎ手（earner-pc、Opus 5.6、2026-12-24）。この単位は鍵を持たず送信もしない。
しくみ：Cauldron は借金の通貨 MIM を 1 ドルと数えるが、市場では約 0.016 ドル。割れた借り手の借金を返すと、値段の係で数えた 1.125 倍の WAVAX を受け取る。
  返す MIM の買い代は、担保の箱（BentoBox）から WAVAX を借りて払う。受け取りの約 1.4% なので、ほぼ丸ごと残る。liquidate(address[],uint256[],address,address) はだれでも呼べる公開の関数。fb_liq_abra_weth_arb（Arbitrum）と同じ形。
まねた相手（受領書で確かめた。notes/earners/2026-12-24-avalanche-abracadabra-cheap-mim-liquidation.md）：
  送り主 0x4fb384597a3f7a3e5a31e3534813c54a94e1509a、契約 0x3c49b7779332fea5bd5a591982daa829165133cd（0x56b178c0）：
    0xb4dfe729ae66fdb0c1d70ad70c9052b5184bfa294a7dc61295a97f27c02a4c44（12-05、+14.61646 WAVAX、ガス 0.2802 AVAX）
    0xfdf79b87390f57e29de36eb8ab9550920d9c6b6d6fa8232fcf4b798c6213844a（12-05、+25.19867 WAVAX、ガス 0.3209 AVAX）
  小口：送り主 0x5b1138f7d457079152b7e471745ff664edf64f3b、契約 0x2f2ce28b5c03af84a8026f8327bba55519023c7c（9 取引、1 件 0.015〜0.458 WAVAX）
再現（12-24）：live/Contract.sol の実行後コードを 1 つ前のブロックに置いた eth_call で 14.616357・25.198499 WAVAX（相手の受け取りとの差は、箱から借りる手数料の 約 0.0001〜0.0002）。2 つ前のブロックでは「all are solvent」。
やること：
  1. 値段の係の今の値と借金の合計を 1 回の eth_call で読み、覚えてある借り手の持分から割れた人を計算する。割れていなければそこで終わる。
  2. 割れた人は、本番で送るのと同じ取引（AbraWavaxLiquidator.liquidate）を試算し、ガス後の純益が MIN_NET_USD 以上なら positive に数え（同じ機会は 1 回だけ）、依頼（intents）を出す。
  3. 60 秒ごとに LogBorrow（新しい借り手）と、返済＋担保の受け取りの組（他人の清算）を読み、won_race / lost_race / unknown を記録する。
正直な限界：大きい 2 件は割れた次のブロック（約 1 秒）で取られた＝速さの勝負。小口は 200 ブロック以上残っていた例が 1 件ある。ふだんは機会 0。借り手の名簿はまだ全部ではない（watching と collateral_wavax を見る）。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_abra_wavax_avax"
CHAIN = "avalanche"
RELAY = "http://127.0.0.1:8545/paper/avalanche"

CAULDRON = "0x3cfed0439ab822530b1ffbd19536d897ef30d2a2"
BOX = "0xf4f46382c2be1603dc817551ff9a7b333ed1d18f"
WAVAX = "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7"
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
RATE = 75_000                                              # COLLATERIZATION_RATE（10 万分率）
# 12-24 12:20 に担保 0.01 WAVAX 超と借金があった人（LogBorrow から。読めた区間は notes/fb/2026-12-24-1230-fb_liq_abra_wavax_avax.md。残りは依頼 earner-20261224-1215-abra-avax-borrowers-0〜3 の答えで足す）
SEEDS = (
    "0xa19f43a690e5429b3d04e6c560f7c07db6ab94ab",
    "0xfcb9d9d5b4a35cb32a3094514896daf1e563ec24",
    "0xc12eb97f725c5d16d895c8aabf07672f547c537d",
    "0x230d0d4121feb7f9a8f68251a07ead580ada3ccf",
    "0x06e54660aca90644265f3a1ffbcc59f639157e42",
    "0xba0d6d3245c87fd89a70435d72ac3728039bdfc3",
    "0x25e25d9794ff383f5cc164938bd04b769e814fdc",
    "0x7f3c1ae33ac0725a20f2d5791828d82b494a38be",
    "0xf3fe2b88a7f4eab8bfdd2ca8a51e61222c52e449",
    "0x32c1607479b3ffc4369702f3e1088698040045d4",
    "0x7de0b940c0cf4262788a1d87e1e83ece636830d2",
    "0xfa66050cc0d0504d7529ae9bf9ef55bce29fa40e",
    "0xa8e29ad6f811f61794e70312bb43c68b332cd702",
    "0xbca8a0e845eb406b83b02ac33b5e645e24b2dc6d",
    "0x196a35e14da97a68e685e17957d047f904513254",
    "0x5ebc7a858eb797ded74ec137cc2cb3f111b3b12e",
    "0x32b41b4f976b2f80c6da19c2aad4a15752fb14c2",
    "0x89cfa684dca2b82eace42791128449266696fba6",
    "0x343c2d46a403ddfe56fcf865f87edee94c6be8b1",
    "0x5f15afe0e615c428109b211fa0e07f01e9c3972c",
    "0xc33f049ca56f801c48796362764b1ed65beab4ad",
    "0x3ba5db69f2c3394abc4895697e74d252babfc611",
    "0xfef5647320da8e51fc7e3aec25e1cbacb0974ac6",
    "0xad915b57fa83355ba26a07774f881f83894bf7c4",
    "0xa2973e5ef30c1d8fafeff4d53b494ebb2a697f07",
    "0xf19248cb64ac526ef956c5242b6a629cb17143ae",
    "0xff199eddccf244a983a35445dec858bc525ad0fc",
    "0x6ec54a0af77f1b18269b20f8c46043a285fbfd35",
    "0xe955fc993430b64881888b815570857658a24a2e",
    "0xd5faa495e02523a492168204753cc8f61c149f36",
    "0x96ab39d8b033ce3e206fccca0783e7f850328c6a",
    "0x2120364151898b9fcfed919a0bcf501e33b3d7d7",
    "0xd66cacd4eb74d772a461ac0ce89703aaf3ecb968",
    "0x0a441afe56272b233142b37074142fab1890446e",
    "0xc8894017a7782693b4c126ffc2f3a2a2dd5038c8",
    "0xd2b04f34af121a8a3c44582a4e056b39cd2f1a1a",
    "0x22861d57ab9b13f55e7a81b2262184b539c9e564",
    "0xada0a4ae0e52a178e0e32e1422c90aeafe78dde2",
    "0x432eba51db227e712f22d0010642f88fe681c4ce",
    "0x75495ff7dd4572cddb361e93422baf6f4d02490b",
    "0xadb47c689210209b16c08206da0486a054f56b27",
    "0xd9f03ce06ae8e4f0ed5d6a95e7b8e7f058db17cd",
    "0xf293007585882dfb2ff4368f70af54200b368749",
    "0x9d616bb33a737aa6fa1d615f7adb4a94d02ebb44",
    "0x1226e9c6fb9ea3872693463b5f1ec2b6e36a7d0d",
    "0x9f0292cfad379dbf70b2640b3e493c28309818ca",
    "0xb1d0082195f99fa885c74f7ff4ec1ec5c759962d",
    "0x03334dbb5fe0c648b15e4e3e325935361d795778",
    "0x9237a9921f663ca4fc224cd8de3c4d858259a3e8",
    "0x57e1046aa0871dcd446edf903ed6ff4e9891e398",
    "0x0e1f9cdea9a46cb6b0acb045249389786a438dbe",
    "0x67d1bf17fed8b44ad59ecb4a7508886529d9d03c",
    "0x4694d430799fd31ab0a5486779ec8e60ca157f0b",
    "0xeff3cda467bf4a54e625be15e1e06dd5ddc2c2d6",
    "0xcc0907e3cad06e328d27f33b1b6aefb7a7bf4cf4",
    "0x60a202bcdfb9a88f81a15126fdf6d2372145a4e1",
    "0x4678cb6580b20bd4340fb5269e91af3e921180d8",
    "0x915aabffec9896917f12651769b0bec7d552b250",
    "0x6f2321bdfa007b3300dca41cbb05c269f17213b9",
    "0x51e3a9c4a4be519eafd86d139aed3de4632d5109",
    "0xea65a365a14973a165620dae52b58c0a418fdbc1",
    "0xf1ddef8097bf455b2a59ed8eb0b721d3e2d137ca",
    "0x6de1cf45ccc32536a15e3d7f59a596541d3298e1",
    "0xf834c6da7aa4aa71d94c2496554e54103492d5ee",
    "0x4a57dcd3e412e38520f7601e24a35958b9418c08",
    "0x40c6b3761691bcc20c6ea3ca52e39b1bd2e39f8f",
    "0xc77c59a04a068bac19abe9e921de59c4d545d101",
    "0x3d1d6b8ba453e4af2d59c5f39eec0f797332fccf",
    "0x148a778a076af7fb96c5ef5d57058b6c847dfce4",
    "0xc56e12fd9435bbedd79e03429cfe798271aa4b5e",
    "0x1019dab4630b882c75c5cd7e688cde6a08680d4c",
    "0x07364d2dbc220d48ff2ac78efcdb4882770858ff",
    "0xb1b0bced7e6225c1e42eec7b72ebb2991bb4ed9a",
    "0xe0b458936faa9beea9a8673372e25b63cd5e7543",
    "0x0bfa2e4c18d7b85bea0e9de0bc3ca677af6d6fb7",
    "0x6c6a427cd43e1747e4adeddc56fbc9c8fa492d1c",
    "0x8ec79d67cf11b485576834aed7f6f0fb93a12614",
    "0xb318ce8588476493039825dacad36a56c876b7b9",
    "0x3ae23e3ed350af189a60d43bce5ea0acb8d6271b",
    "0x15ed9639c0d5b77bbec040f8721b49a67ac82954",
    "0xe265ac4ae2d427f756080270b8b055d981d03522",
    "0xc0e46b22188ee3c046209d9d3bfb4eaf59b897b8",
    "0xea0a7a1d735eb21d65353ccb6fbef560c6a24698",
    "0x841fe8e3518bdfa1073f0cb524e9b0663d6cbfb8",
    "0xa82891dc6e18469df615a95f5ccad53ff3d13227",
    "0xa1318db8ae112328627f4f1fe4444c584b6e6750",
    "0x106e5f12bdc985829598f48cf26cb315bbf355e6",
    "0x972132eb3642d47842c837a68c5bb18521a9ad38",
    "0x771738a044c49a06303b0037cb303535aca94d73",
    "0xa821f8b70b5e5a1ff04d3e3d04086bcb26c17675",
    "0xbd5d89102a0347bb18d7b6a3ed25dc4ef3087134",
    "0x8fc1fd346d80f96a63e8de6d59c55106be4eaa4b",
    "0x8a8b5a97978db4a54367d7dcf6a50980990f2373",
    "0x2d8b7dfb8e549a15eb8453c961ef68ed2e0103fa",
    "0xaac515cb95444d1782fc8160b381e9b7a6962207",
    "0xccf0ab64471653b21188591012188773c034fe33",
    "0xb95663029d0dd985623c88ba8a3ab17e592d3765",
    "0x42fbda7a91115a8233027497c3760622d1d0438a",
    "0xd5a3e16c8f60edefed9ff0ed9ff82972d07e1d3f",
    "0x95c8e1ca28779259f0fa7264ee3ec765f372f847",
    "0x9ae995b5e07be16e2728b51ed127bb24ec787128",
    "0x5bd5e0b946fde628fb06bbcd3a0f8e111da667df",
    "0xe8782344d7faadcc3f5c9c287467edba649149be",
    "0xb9f708b66208eee92e555cd3bfbfc63810ce953a",
    "0x507c16614dda15f6917b090e2256e40a1c29cd93",
    "0x5b2349675f51472808a5e24b983f661d3f4a3e95",
    "0x9ee08af8562e0f81dc643a5642de2a81789463f1",
    "0xc8cae4dbff0ed4fca7d9d66a08a922e112e68e14",
    "0x9bdf5dd5c7b6c57379db9d370e9faaa6c01c3066",
    "0xd69bb38deb500846c99fd0402f723651b8c42de0",
    "0x2cd68d58c54964995a60dfa8d0f465fd2cb0da98",
    "0xce5f8f888a43185ce8435942fa0eaa8eb269df6d",
    "0xaf4316c1bc7462aaccafd0b124657b918145f866",
    "0x57f6253bc0e471b1559044f37719cfec5e4e0d0e",
    "0x3080b5c3f1868c75252eef30ef2569407714eed3",
    "0xaf535f8a3ee6c85622ab86f72697fad26fa15f2d",
    "0xab476e53ab9aa8caa6d8c02aa69b5399b4c5346a",
    "0x9ec272603e9c97c037e15752cc70e7582d55df8a",
    "0x8ea87bc8389b35d2e5a38950555316be2740ff16",
    "0xb1c5dff3d9909cc768c6d012f2dcf99429c9d214",
    "0x8842cf41f06b742d86c285c6b97af2651d47cecf",
    "0xa3f4fb0fc015b16cc7b291d11b5b87ecbd6a5992",
    "0xd57bca61d6eafa90e01e259d2dda9c2d12c91280",
    "0x325584b7ddb2c8730323a0095b7ec04b23523308",
    "0x4b6773edcec6152d2875bf05e3eb5ef4fa3e30b3",
    "0xcda28019c5c478ce214a64a42105faf29c93817f",
    "0xd4b265f20223421da462a8141e41e7bc3a96fb0a",
    "0x76b60dcf71da2294f8aa034432d925d1eed8cf68",
    "0x2ee4fc37dec95a8cd808c0242b0a1f683bfa612f",
    "0x934c12067f5081df66385e3edc998313e9b0bec2",
    "0xecdc5336fad409d4a73354cc74d2b8cb7f673a44",
    "0x0c182720174ff29e5eba0ea6e734c9a9c5e1a80f",
    "0x477d7293ffdc344f4acc74838d72adb7ffeff8b3",
    "0xc2fb6f0c90314ef5098d1c3d93331ae619077408",
    "0x5da4a3a4c9138cc01d27f95cf791deceb5541f5f",
    "0xd1842504ac51cd693ac1e435fb335bab4fd47ade",
    "0x5183530c28741ce02e425995c2a14c237d0fbcc6",
    "0xcf9060b126ed8995403d876e0f0bc3a1237bd8f9",
    "0x07f2382982560b4355bcec72dd47370f88d8b8d8",
    "0x89d1519c07c45dd952389765867a3a71ebd2f534",
    "0xedacd0165213bdc3478d7ea0f08ce7ff873286e9",
    "0x14402f210c5271272abc80eccdc20a8bd0941ee6",
    "0x0ca4c4effedb86c34348ef7c943a84599cd6138f",
    "0x46e7744bf177e1f3c37b33f85f80926493d805ee",
    "0xa98d6528fe0d2f7832c1d33d442cff7b5495d51b",
    "0xd654587cc1168717aebdccf2a23c6dea55410adb",
    "0x452fcd9f73a5f09f6b6be34b708e4c2b7d8fc46b",
    "0x8f2c10b6770c707ae0df941aee969ea7de8981db",
    "0x462bf050708c83b118574e5b7c74ed46ce2c3416",
    "0xeb18ac9d9734eb2bca33e72f823bd1fad4ede103",
    "0xf2da8b05f3a9d20e3331326ee48d19a21842dfeb",
    "0x367ab8ee15445063002a0881cd5866d141ceb571",
    "0x67524a9f8217f9e47ede045c25d7402b0dc40467",
    "0x8c39f76b8a25563d84d8bbad76443b0e9cbb3d01",
    "0xc539b4b6d0b1c9dbe0ba584f9ac7de76fb3d47b1",
    "0xc87aa491a29317949dcf081d3997b1682d04170f",
    "0x6ab105d86cdaa5c93442696b0bc436564d71fcf8",
    "0x418119aec1c1a537e4238a71080c0b5617b38e8e",
    "0x49e9f2958d66c88fc1e57faf176e70db9e75ad94",
    "0x0250cc14ef2f99daaf2ca70c7dca277896067d0e",
    "0x8cd3c12b92bc778057afa4a96e006a4837f051e2",
    "0x2a03ce6f10f359361f575b2be88d6483f8c8dad5",
    "0x2ddaab93127828f445f65c8d176b06081684683f",
    "0x7fe5de3ec7a08e5e8ed1f192735a4f44cdd0267b",
    "0xc6b9371cdceff744fb7cd5c6a99a3873547c3a93",
    "0x85afbf9984014398b1811c2fc7336f3ab83a36f0",
    "0x366e47bef7fe76690b1b2d28da558c1b96c00901",
    "0x3f6e4667fec54733fb3b15993b9ce96b69b65cb3",
    "0x2735005463d73bd25b1728e21b7770502d1dfc2a",
    "0xd8b1d41a77f12bb972ead1b4c3503693f1cd0560",
    "0x38e6240ee8b9ec0aa4320c839e1c6a2c1d992e6f",
    "0x12c5eacf06d71e7a13127e98ccb515b6b3c5f186",
    "0x5b199465a7a099e406f7bf999967339acbb863d6",
    "0x82a376358f29b18018a9c18a76cf64257863b375",
    "0x63812b048d1b434fb91aa0dbd036cf88be8059dd",
    "0xda5623a8aea1a1c6cfca32b76c14a4fd1ed84037",
    "0x6ea5b7964cd0f679bc40ab2a146d792491025f33",
    "0xf4b8aa0dbff7e82b1b735d7fa974b04079fe440b",
    "0x24672a33e6dbbfa02a260e2f89207e6d24666f05",
    "0xb2ce5553add3369f4aded617242f55bfd6d11d1a",
    "0x178f35e24e04779f1aa22c541f8c75eed9cd382a",
    "0xd11120ab550ec859ab913276762ddc990490bcc4",
    "0x86ebf98b070c1a509bf41a8cef7a3c464c89739c",
    "0x889a41f6db415c8e41e52b3755913f33fbe3afb1",
    "0xc787fcf073f703dbf24533b0a6a1a1ddba806190",
    "0x24a2b3847862b4f5efa398ac1359b1e2a67589c1",
    "0xab323106d8444c2e35df24e6ec036576bfac94f5",
    "0x49b8d58e204e4f4cd4095d0900286d1ddb97b3a9",
    "0xa20c07f94a127fd76e61fbea1019cce759225002",
    "0xee86dc9e20db1ea678173d4fa3dd5c85f4653778",
    "0xe693eece393fb0446e67f348d23cc5ddc87373f0",
    "0x79d273a7202b787f10b9603f3e661455cdaca864",
    "0x019218cb876c7e22a903ca74c0b62ec90344920d",
    "0xbff089b0410a3066e4355abba2f6ab317d37abdf",
    "0xbdbe2942b99331218cbd52fc5374c45cc1b67af8",
    "0xea6fb26ca46a5bd6c2f246c83e6490b7cc50dc97",
    "0x2f62fb8aed461f31633161d274031ddfb4bdb789",
    "0x0dd87633aabf4eb4030cb504cd5cf59065479bcd",
    "0xc4b4107bd9c106eb4ddef715af6b7c7dec2fade1",
    "0x9c7a8fd95c4a4513636a3e9b014b2f0fd420b98c",
    "0xcb0e70eefc3b009b62067479695b2c4a849fd900",
    "0xca6c9146ed1c93c45a96c9c7da84e2489c0bca1b",
    "0x85caa700fb752d254366af5379c7f25c32250b9a",
    "0xc24ac1ca7c0044b86143263f6e48636ed2f27ddc",
    "0xd40716445ae032101789bcdc649f14d2875fa709",
    "0x84b0c991d237e07f45d96f8fa66fe9f642980f5d",
    "0x010da5ff62b6e45f89fa7b2d8ced5a8b5754ec1b",
    "0xcaf0721e4bc59efb78515c6516efb3d25b2c25e6",
    "0xa5af5e167c2b106d4e67f917d8d1a6def85cd6f6",
    "0xf6a85728ffeec71c6ac9577422f3ac9516cd665a",
    "0x0a6b79540dce74bad9e2c0105c18719266855245",
    "0xa5c1d468f719ac0cb99c726108711c6d59f5325d",
    "0xec36454a3449d960f62e7c5127cc8eb115d5fed7",
    "0x251940ac86500ebf7ba4068b914279d687cb0987",
    "0xc4ff293174198e9aeb8f655673100eeedcbbfb1a",
    "0x86c5545892b43ebbfa5800013689a2a27c786f7f",
    "0x92cd26304c475c7638107dee8c6a7e83f499aa6f",
    "0x9d8b79abebc1d6206e216121b015b51ca8e641ea",
    "0xda90b8fc64996efa0c7ed6454be76d8941932854",
    "0x76598cf1486efa28e1d49ed1c483574b874ac6d7",
    "0x4548c88e26f6474b877a86f224482a6e5672c6db",
    "0xd7952c2575e54cb0417590339a97161e05581bc2",
    "0x376fca19c4d51160c042ec06728fd28d4cbe9091",
    "0x966ac585824f5b3e6abeef8218613d28514a65af",
    "0x505e278f9a13b9885535aa1dd6bd9824d320b375",
    "0x0af407ca53b08c404c82d89ed581de0379bdac45",
    "0xa498a2ae96bae03b74538f3605db3a02ee3c34d5",
    "0xe341d029a0541f84f53de23e416bee8132101e48",
    "0x9786f5385a99758d95ac509592f680d30e776b69",
    "0x105d7aeb70e2cc45c11c0318f517a7f1ba150686",
    "0x9fefd0eeb69e34ca3b0ebeac2936ced115d1c698",
    "0xe5bb8d98a3a5c70a8c3d8484fd3c296ef3d90c94",
    "0x6e7ec0c37b12564a8893412efe89d83f08ba52e5",
    "0x44edb4e4c0a2668f3fc56a934160bf4481541e51",
    "0xe9e1512fb690be1b30c2efaa6965d46aedb963ef",
    "0xed8592dc5ba20d68714a161c38346aaa03185506",
    "0x063e962c2acf9718196f85e42ffd5b35cd312784",
    "0x3febd52b1cc49dd3ef9c4c1eebb6f64e24132df3",
    "0x766cac197fda58835551ec32117ec0189fcdf07e",
    "0xc4f11b15b48f8ef5cde1e44a926eb14a22d4cc0b",
    "0xdea4244507af11544e020c3d5723dfe0b192689e",
    "0x500ce5b115602a1dc9c6a9ad6ea80ca07ae91058",
    "0x82148d42749c5adee3f7c3a67901a769f0917fcc",
    "0x1e1f3ff05b930131c4dba2747114eb00e9a98b6f",
    "0xa96b1111415c02f3d010641ad2ba4c2548c63e24",
    "0x74859aa7e242ce5f9ec8bfdd86f0342e7661f1db",
    "0x7aa22ab99edd9edc6254bfa59b6d0a9613d522b2",
    "0x9b237fe80652b6bb6e7932751106374e2437c53d",
    "0x311ddf76c51051c9a32653d692f7a78fd6e48106",
    "0xe6cce4ef900c451c583e1fa4fa2b79c207fdd71c",
    "0x75621c7db6ddf34913214352b03a6820a8784c94",
    "0x1e402aa87615e6af8fa49e454b81a263def84c69",
    "0x91ebce363cfb97222d73939569be9c5a11cc33c6",
    "0x29cc199669fcf3e099c32ea9550b067b69a58598",
    "0xa0ca469bf6909d07fa5203055da6212625e0a59a",
    "0xcc43fff85ba22f1620b92e792f16b343a2bfd9a7",
    "0x70b1bcb7244fedcaea2c36dc939da3a6f86af793",
    "0x713239442018ac24d3e7f3ae1fd726ff7dc6b2a3",
    "0xf949ba54b1e45e1de430c8393eeb37c25dfd17e0",
    "0xd63cdee3587d9a5a6a67d25ede3f55375da8005d",
    "0xab3f7ade65ec3c0e6fd4f0135a09fcce349f50b7",
    "0x4e2cbf19594581a7ea21d03040b4e1a9a80de6e5",
    "0x55589e6cb1d8f48dee149993754ed379ded2aff0",
    "0xbba241112fdac2b310b005e255ba33c906bf962f",
    "0xf58764c35ed1528ec78df18bebb24fa20f6a626f",
    "0xc2352b1bb2115074b4c13a529b2c221e118d9817",
    "0xcdf92d86865a764bcdcf225481cf50298e0f5c7c",
    "0xa2b9c5c0b544aa161624b6767744d4106a1e32c1",
    "0x9d7a253ef2a8b887ee496ca87c8d8f19eebf28cc",
    "0x2e634d607fc2204919484c44b91ccbf2890e2a41",
    "0xcef40a3ffc332ae82750d4373925bae217d09979",
    "0x34d35895aee474e3c37881ff5db24ae01856dc9e",
    "0x155f64a5c850c42b21023cfa0305b054a76d27f1",
    "0x8e34dc7f30b26c97c7ad9c6f555be46f0ac82c10",
    "0x23cff58fc9893ecc1864ac2f302e3bd0071176a1",
    "0xabfa935b2c7ce2405d51b4f5c94a8c114936c977",
    "0x90c981f84b4cba39336b95bbf2dedc80de72a2d9",
    "0xa549adf5afa3a852f1a72fc7a33734555e10cd05",
    "0xce63c9069c1a808e8a9b75edc0122f1fdf02a1a5",
    "0xe8e42551bb10d40cecc35e745339d8ef31fb4b01",
    "0x96479da95a9d1f921d4478e33b5ccdb7811c898a",
    "0x6a8b40fb25a90a09151453aa79d569a7279f1ff6",
    "0x65a2014e4834a5886f22c0f79437b6a56e7671ff",
    "0x393c4dbd93a8921da8c7633d2f2a98e55867c789",
    "0x1ed4064b9e2a6fdae2e86bd17a43c987aa11df06",
    "0x2bb8ab3c2a9837de97a83c228a07e16928b4f07f",
    "0x37c8b931c1177c906abfbe9a969b262a032e5168",
    "0x7e67a9862585636fac35d6f6bb996e1b9060f6cd",
    "0x0f1f63b6e262cb406ace6e9267ac4f8e156ba7fe",
    "0x2379dd05b8ae7b799a583674136c348bb47a2c2c",
    "0x9ed4e184df17c6e0455e8ca3db9b4e54d802ddb0",
    "0xea4c5bd8fb85130439e01ee3a3f0348edcac0858",
    "0x870ba18ce2ff81097f9729e7ecf5330020ef6ac8",
    "0xf898b46662caea721fe1f4dba94248754189525d",
    "0x2fda5598a892051f2c03a4355a3b5106deb9a214",
    "0x0d094e1354aee5323a832f0c32964f6a7a22f400",
    "0xb6643b2508f196b2fc97c826ad432575634facb4",
    "0x821d02ff01054daa7372f6f1549eed27e97f41b5",
    "0xe08563966aca5f5297cf58ff11cf28ca660e0012",
    "0x113054567c1e1d6bc581515d6c002b74ed852c6c",
)
E18 = 10 ** 18
DRY_ADDR = "0x00000000000000000000000000000000000fb51d"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"   # 仮の owner（eth_call の from に使うだけ）
ALL = 1 << 250                                             # 借金の全部
MIN_NET_USD = 0.05
MIN_COLL = E18 // 100                                      # 担保 0.01 WAVAX 以下の人は見ない（担保 0 の焦げ付きが数百人いて、ずっと「割れ」に見える）
SIM_GAS, GAS_FALLBACK = 3_000_000, 600_000
NEAR = 1.02                                                # 値段の係がこの倍率だけ動くと割れる人も、持分を読み直す
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS = 10_000, 100, 4, 4
SCAN_EVERY_SEC, REFRESH_EVERY_SEC = 60, 600
SCAN_MAX_SEC = 300                                         # 依頼が続いても、ログの読み取りはこの秒数より長く後回しにしない
MC_CHUNK, MAX_CANDIDATES = 250, 4

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


S_LIQ, S_TRY = sel("liquidate(address,uint256,uint256)"), sel("tryAggregate(bool,(address,bytes)[])")
S_PEEK, S_TOTAL, S_ACCRUE, S_NOW = sel("updateExchangeRate()"), sel("totalBorrow()"), sel("accrueInfo()"), sel("getCurrentBlockTimestamp()")
S_PART, S_COLL, S_TOTALS = sel("userBorrowPart(address)"), sel("userCollateralShare(address)"), sel("totals(address)")
T_BORROW = "0x" + kec(b"LogBorrow(address,address,uint256,uint256)").hex()
T_REPAY = "0x" + kec(b"LogRepay(address,address,uint256,uint256)").hex()
T_REMOVE = "0x" + kec(b"LogRemoveCollateral(address,address,uint256)").hex()      # この版の Cauldron は清算だけの印を出さない
REVERT_KIND = {"0x" + sel(s).hex(): v for s, v in (
    ("NotEnoughProfit(uint256,uint256)", ("sim_negative", "NotEnoughProfit")), ("Leftover()", ("sim_revert_route", "Leftover")),
    ("PoolTooSmall()", ("no_route", "PoolTooSmall")), ("NoDebt()", ("sim_revert_protocol", "NoDebt")), ("BadCallback()", ("sim_revert_route", "BadCallback")))}


class RpcError(RuntimeError):
    def __init__(self, err):
        self.err = err if isinstance(err, dict) else {"message": str(err)}
        super().__init__(json.dumps(self.err)[:300])

    @property
    def data(self):
        d = self.err.get("data")
        if isinstance(d, dict):
            d = d.get("data")
        return d if isinstance(d, str) and d.startswith("0x") else ""


def rpc(method, params, timeout=20):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)          # 中継の接続切れは 1 回だけやり直す
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(j["error"])
    return j["result"]


def rpc_kind(e):
    m = str(e).lower()
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m:
        return "rpc_denied"
    if "range" in m or "too many results" in m or "limit" in m or "too complex" in m or "lesser input" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def classify_revert(e):
    """試算のリバート → (理由コード, 細かい名前)。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    if d[:10] == "0x08c379a0":
        try:
            return "sim_revert_protocol", "req:" + decode(["string"], bytes.fromhex(d[10:]))[0][:60]
        except Exception:  # noqa: BLE001
            return "sim_revert_protocol", "req:?"
    if "revert" in str(e).lower() or d:
        return "sim_revert_protocol", d[:10] if len(d) >= 10 else "revert_no_data"
    return rpc_kind(e), "rpc"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 読む ----------

def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


def multicall(calls, gas=None):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls[i:i + MC_CHUNK]]])
        tx = {"to": MULTICALL3, "data": "0x" + data.hex()}
        raw = rpc("eth_call", [dict(tx, gas=hex(gas)) if gas else tx, "latest"])
        out += [bytes(b) if ok and len(b) >= 32 else None for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]
    return out


def word(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big")


# ---------- 割れているか ----------

def market():
    """updateExchangeRate() は、送ると値段を書き換える関数。ここでは eth_call なので読むだけ（清算の中でも最初に呼ばれる値と同じ）。
    → (値段の係の値, 借金の合計 elastic（いままでの利息を足したもの）, 持分の合計 base, WAVAX の箱の [量, 持分])。1 回の eth_call。"""
    p, t, a, w, ts = multicall([(CAULDRON, S_PEEK), (CAULDRON, S_TOTAL), (CAULDRON, S_ACCRUE), (BOX, S_TOTALS + pad(WAVAX)), (MULTICALL3, S_NOW)])
    if not p or len(p) < 64 or not t or not a or not w or not word(p, 1) or not word(t, 1) or not word(w, 1):
        raise RpcError("値段の係か借金の合計が読めない")
    owed = word(t)
    ts = word(ts) if ts else int(time.time())               # 12-27：読んだブロックの時刻まで数える（手元の時計だと、答えが遅れた分だけ借金を多く見る）
    owed += owed * word(a, 2) * max(0, ts - word(a)) // E18        # accrue() と同じ式：借金 × 1 秒の利率 × 秒
    return word(p, 1), owed, word(t, 1), (word(w), word(w, 1))


def break_rate(part, share, m):
    """この人が割れる、値段の係の値（これより大きくなると割れる）。Cauldron の _isSolvent と同じ式。"""
    _, elastic, base, (amount, shares) = m
    if not part:
        return 1 << 255
    return share * (E18 // 100_000 * RATE) * amount // shares * base // (part * elastic)


def min_profit_for(profit, cost_wei):
    """本番の minProfit：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    return max(1, min(profit, max(profit // 2, cost_wei * 3 // 2)))


def liq_data(user, min_profit=1):
    return S_LIQ + encode(["address", "uint256", "uint256"], [user, ALL, min_profit])


def dry_override(owner=DRY_OWNER):
    """未デプロイの契約を仮のアドレスに置く state override（owner は slot 0）。"""
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {"0x" + "0" * 64: "0x" + pad(owner).hex()}}}


# ---------- 借り手と相手 ----------

def refresh(state):
    """借り手の持分を読み直す。借金も担保も残っている人だけを見る。"""
    us = state["users"] = sorted(set(state.get("users") or ()) | set(SEEDS))      # SEEDS を足したら、動いている状態にも入る
    r = multicall([(CAULDRON, s + pad(u)) for u in us for s in (S_PART, S_COLL)])
    old, pos = state.get("pos") or {}, {}
    for i, u in enumerate(us):
        p, c = r[2 * i], r[2 * i + 1]
        if p is None or c is None:
            if u in old:
                pos[u] = old[u]                            # 読めないときは前の値のまま見る
        elif word(p) and word(c) > MIN_COLL:
            pos[u] = [word(p), word(c)]
    state["pos"] = pos


def scan(state, head, res):
    """新しい借り手・返済・他人の清算を読む。→ [(ブロック, 取引, 借り手)]"""
    tip, liqs = head - LOG_LAG, []
    state.setdefault("fwd", max(0, tip - 20_000))
    for _ in range(FWD_CHUNKS):
        chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
        frm, to = state["fwd"], min(state["fwd"] + chunk - 1, tip)
        if frm > to:
            break
        try:
            logs = rpc("eth_getLogs", [{"address": CAULDRON, "fromBlock": hex(frm), "toBlock": hex(to), "topics": [[T_BORROW, T_REPAY, T_REMOVE]]}], 20) or []
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs:" + str(e)[:110])
            state["chunk"] = max(MIN_CHUNK, chunk // 4)
            break
        state["chunk"], state["fwd"] = min(LOG_CHUNK, chunk * 2), to + 1
        # 清算 ＝ 同じ取引の中で、借り手でない人が返し、その人へ借り手の担保が渡っている
        took = {(lg["transactionHash"], lg["topics"][1][-40:].lower(), lg["topics"][2][-40:].lower()) for lg in logs if lg["topics"][0] == T_REMOVE}
        for lg in logs:
            tp = lg["topics"]
            if tp[0] == T_REPAY:
                payer, user = tp[1][-40:].lower(), tp[2][-40:].lower()
                if payer != user and (lg["transactionHash"], user, payer) in took:
                    liqs.append((int(lg["blockNumber"], 16), lg["transactionHash"], "0x" + user))
            elif tp[0] == T_BORROW:
                u = "0x" + tp[1][-40:].lower()
                if u not in state["users"]:
                    state["users"].append(u)
            state["dirty"] = 1
    return liqs


def judge(state, liqs, res):
    """他人の清算：先に依頼を出せる試算をしていた → won、見張っていたのに出せていなかった → lost、知らない借り手 → unknown。"""
    cum, eps = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0}), state.setdefault("episodes", {})
    for b, tx, u in dict.fromkeys(liqs):
        e = eps.get(u)                                      # 12-27：清算より後に始まった記録（一部だけ取られた残り）は消さない
        if e and e["block"] < b:
            eps.pop(u)
            r = "won_race"
        elif u in state["users"] and b > state.get("first_block", b):
            r = "lost_race"
            fail(res, "race_lost")
        else:
            r = "unknown"
        cum[r] += 1
        state["takes"] = (state.get("takes") or [])[-14:] + [{"block": b, "tx": tx, "user": u, "race": r, "ours": e}]


# ---------- 1 回 ----------

def evaluate(state, res, user, head, eth):
    """割れた借り手 1 人を、本番と同じ取引で試算する。"""
    row = {"user": user}
    res["candidates"].append(row)
    res["opportunities"] += 1
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(user).hex()}
    try:
        profit = int(rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), "latest", dry_override()]), 16)
    except Exception as e:  # noqa: BLE001
        kind, name = classify_revert(e)
        row["result"] = name
        return fail(res, kind, name)
    try:
        gas = int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16)
    except Exception:  # noqa: BLE001
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    cost = gas * int(rpc("eth_gasPrice", []), 16)
    net = (profit - cost) / E18 * eth
    row.update({"result": "sim_ok", "profit_wavax": profit / E18, "gas": gas, "gas_usd": round(cost / E18 * eth, 5), "net_usd": round(net, 5)})
    if net < MIN_NET_USD:
        return fail(res, "sim_negative" if net <= 0 else "dust_skipped")
    res["sim_positive_now"] += 1
    # 本番の依頼。送り先は送る係（固定のプログラム）がデプロイした契約に決まる。先に取られていれば Cauldron が取り消す
    res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Abracadabra の清算 {user[:10]} 純益 {net:.3f} ドル",
                                          "data": "0x" + liq_data(user, min_profit_for(profit, cost)).hex()})
    eps = state.setdefault("episodes", {})
    if user not in eps:                                     # 同じ機会は 1 回だけ数える
        eps[user] = {"block": head, "net_usd": round(net, 5)}
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 6)


def _step(state, res):
    now = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    res.update({"head": head, "sim_positive_now": 0, "candidates": []})
    state.setdefault("first_block", head)
    if "pos" not in state or state.get("dirty") or now - state.get("refresh_t", 0) >= REFRESH_EVERY_SEC:
        refresh(state)
        state["refresh_t"], state["dirty"] = now, 0
    m = market()
    line = {u: break_rate(p, c, m) for u, (p, c) in state["pos"].items()}
    bad = sorted((u for u in line if m[0] > line[u]), key=lambda u: -state["pos"][u][0])      # 借金の大きい順
    # 12-27：試算が落ちた人は後ろへ回す（落ち続ける大口が枠を埋めると、小口に順番が来なかった）。同じなら借金の大きい順のまま
    tried = state["tried"] = {u: t for u, t in (state.get("tried") or {}).items() if u in bad}
    bad.sort(key=lambda u: tried.get(u, 0))
    if any(line[u] < m[0] * NEAR for u in line):            # 割れそうな人がいるときは、次の回に持分を読み直す（だれかが返していれば外れる）
        state["dirty"] = 1
    near = sorted(line, key=lambda u: line[u])[:5]
    res.update({"watching": len(line), "insolvent": len(bad), "avax_oracle_usd": round(E18 / m[0], 2),
                "nearest": [[u, round(E18 / line[u], 2), round(state["pos"][u][1] / E18, 5)] for u in near],
                "collateral_wavax": round(sum(c for _, c in state["pos"].values()) / E18, 3)})
    if bad:
        eth = E18 / m[0]                                # 担保＝ガスの通貨なので、同じ値段を使う
        for u in bad[:MAX_CANDIDATES]:
            n, errs = len(res.get("intents", [])), res["errors"]
            evaluate(state, res, u, head, eth)
            if len(res.get("intents", [])) > n:
                tried.pop(u, None)
            elif res["errors"] == errs:                     # 通信の失敗は、試したことにしない
                tried[u] = now
    else:
        fail(res, "no_opportunity")
    eps = state.setdefault("episodes", {})
    for u in [u for u in eps if u not in bad and "gone_block" not in eps[u]]:
        eps[u]["gone_block"] = head                         # 健全に戻った（値段が戻った・返した・取られた）
    late = now - state.setdefault("scan_t", now - SCAN_EVERY_SEC)
    if late >= SCAN_EVERY_SEC and (not res.get("intents") or late >= SCAN_MAX_SEC):      # 依頼が出た回はすぐ渡す（ログは次の回）。12-27：ただし SCAN_MAX_SEC まで
        state["scan_t"] = now
        judge(state, scan(state, head, res), res)
    for u in [u for u, e in eps.items() if head - e.get("gone_block", head) > 5000]:
        del eps[u]
    res.update({"race_cum": state.get("race_cum"), "last_takes": (state.get("takes") or [])[-5:], "episodes": dict(list(eps.items())[-5:]),
                "scan": {"fwd": state.get("fwd"), "chunk": state.get("chunk")}, "sec": round(time.time() - now, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# AbraWavaxLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b506004361061004a575f3560e01c80630710285c1461004e57806323e30c8b146100745780637a4e4ecf146100895780638da5cb5b1461009c575b5f80fd5b61006161005c3660046111b5565b6100c6565b6040519081526020015b60405180910390f35b6100876100823660046111e7565b61052d565b005b610087610097366004611289565b610c04565b5f546100ae906001600160a01b031681565b6040516001600160a01b03909116815260200161006b565b5f80546001600160a01b031633146100f1576040516330cd747160e01b815260040160405180910390fd5b5f54600160a01b900460ff161561011b57604051633ef3337560e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f9073b31f66aa3c1e785363f0875a1b74e27b85fd66c7906370a0823190602401602060405180830381865afa15801561016a573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061018e91906112b3565b6040516370a0823160e01b81523060048201529091505f9073130966628846bfd36ff31a822705796e8cb8c18d906370a0823190602401602060405180830381865afa1580156101e0573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061020491906112b3565b9050733cfed0439ab822530b1ffbd19536d897ef30d2a26001600160a01b031663f8ba4cff6040518163ffffffff1660e01b81526004015f604051808303815f87803b158015610252575f80fd5b505af1158015610264573d5f803e3d5ffd5b50506040516324720b1f60e11b81526001600160a01b03891660048201525f9250733cfed0439ab822530b1ffbd19536d897ef30d2a291506348e4163e90602401602060405180830381865afa1580156102c0573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102e491906112b3565b9050808610156102f15750845b805f03610311576040516308d1fde360e11b815260040160405180910390fd5b5f805460ff60a01b1916600160a01b17905561032d8782610cc2565b5f805460ff60a01b191690556040516370a0823160e01b8152306004820152829073130966628846bfd36ff31a822705796e8cb8c18d906370a0823190602401602060405180830381865afa158015610388573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103ac91906112b3565b146103ca57604051630aa4da2360e21b815260040160405180910390fd5b6040516370a0823160e01b8152306004820152839073b31f66aa3c1e785363f0875a1b74e27b85fd66c7906370a0823190602401602060405180830381865afa158015610419573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061043d91906112b3565b61044791906112de565b935083158061045557508484105b156104815760405163c7cdcdad60e01b8152600481018590526024810186905260440160405180910390fd5b5f5460405163a9059cbb60e01b81526001600160a01b0390911660048201526024810185905273b31f66aa3c1e785363f0875a1b74e27b85fd66c79063a9059cbb906044016020604051808303815f875af11580156104e2573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061050691906112f7565b61052357604051631fa04fcd60e11b815260040160405180910390fd5b5050509392505050565b3373f4f46382c2be1603dc817551ff9a7b333ed1d18f14158061055957506001600160a01b0386163014155b8061058157506001600160a01b03851673b31f66aa3c1e785363f0875a1b74e27b85fd66c714155b8061059557505f54600160a01b900460ff16155b156105b357604051630d84beff60e31b815260040160405180910390fd5b5f8080806105c38587018761131d565b60405163a9059cbb60e01b815273781655d802670bba3c89aebaaea59d3182fd755d6004820152602481018d90529397509195509350915073b31f66aa3c1e785363f0875a1b74e27b85fd66c79063a9059cbb906044016020604051808303815f875af1158015610636573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061065a91906112f7565b61067757604051631fa04fcd60e11b815260040160405180910390fd5b60405163022c0d9f60e01b8152600481018290525f6024820181905230604483015260806064830152608482015273781655d802670bba3c89aebaaea59d3182fd755d9063022c0d9f9060a4015f604051808303815f87803b1580156106db575f80fd5b505af11580156106ed573d5f803e3d5ffd5b505060405163095ea7b360e01b815273f4f46382c2be1603dc817551ff9a7b333ed1d18f60048201526024810184905273130966628846bfd36ff31a822705796e8cb8c18d925063095ea7b391506044016020604051808303815f875af115801561075a573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061077e91906112f7565b61079b57604051631fa04fcd60e11b815260040160405180910390fd5b60405162ae511b60e21b815273130966628846bfd36ff31a822705796e8cb8c18d6004820152306024820181905260448201525f60648201526084810183905273f4f46382c2be1603dc817551ff9a7b333ed1d18f906302b9446c9060a40160408051808303815f875af1158015610815573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108399190611355565b50506040516391e0eab560e01b815273c568a699c5b43a0f1ae40d3254ee641cb86559f4600482015230602482015273f4f46382c2be1603dc817551ff9a7b333ed1d18f906391e0eab590604401602060405180830381865afa1580156108a2573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108c691906112f7565b61095f5760405163c0a47c9360e01b815230600482015273c568a699c5b43a0f1ae40d3254ee641cb86559f46024820152600160448201525f606482018190526084820181905260a482015273f4f46382c2be1603dc817551ff9a7b333ed1d18f9063c0a47c939060c4015f604051808303815f87803b158015610948575f80fd5b505af115801561095a573d5f803e3d5ffd5b505050505b6109698484610f17565b604051633de222bb60e21b815273130966628846bfd36ff31a822705796e8cb8c18d600482015230602482015273f4f46382c2be1603dc817551ff9a7b333ed1d18f9063f7888aec90604401602060405180830381865afa1580156109d0573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109f491906112b3565b15610a1257604051630aa4da2360e21b815260040160405180910390fd5b604051633de222bb60e21b815273b31f66aa3c1e785363f0875a1b74e27b85fd66c760048201819052306024830181905273f4f46382c2be1603dc817551ff9a7b333ed1d18f926397da6d3092919081905f90869063f7888aec90604401602060405180830381865afa158015610a8b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610aaf91906112b3565b6040516001600160e01b031960e088901b1681526001600160a01b03958616600482015293851660248501529390911660448301526064820152608481019190915260a40160408051808303815f875af1158015610b0f573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b339190611355565b5073b31f66aa3c1e785363f0875a1b74e27b85fd66c7905063a9059cbb73f4f46382c2be1603dc817551ff9a7b333ed1d18f610b6f8a8c611377565b6040516001600160e01b031960e085901b1681526001600160a01b03909216600483015260248201526044016020604051808303815f875af1158015610bb7573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610bdb91906112f7565b610bf857604051631fa04fcd60e11b815260040160405180910390fd5b50505050505050505050565b5f546001600160a01b03163314610c2e576040516330cd747160e01b815260040160405180910390fd5b5f5460405163a9059cbb60e01b81526001600160a01b039182166004820152602481018390529083169063a9059cbb906044016020604051808303815f875af1158015610c7d573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ca191906112f7565b610cbe57604051631fa04fcd60e11b815260040160405180910390fd5b5050565b5f610ccc82611012565b604051630acc462360e31b815273130966628846bfd36ff31a822705796e8cb8c18d600482015260248101829052600160448201529091505f9073f4f46382c2be1603dc817551ff9a7b333ed1d18f90635662311890606401602060405180830381865afa158015610d40573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d6491906112b3565b90505f8073781655d802670bba3c89aebaaea59d3182fd755d6001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610db8573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ddc91906113a5565b506001600160701b031691506001600160701b03169150818310610e135760405163379b8ab560e01b815260040160405180910390fd5b5f610e1e84846112de565b610e2a906103e56113f1565b610e3485846113f1565b610e40906103e86113f1565b610e4a9190611408565b610e55906001611377565b604080516001600160a01b038a1660208201528082018990526060810188905260808082018890528251808303909101815260a082019283905263f1676d3760e01b90925291925073f4f46382c2be1603dc817551ff9a7b333ed1d18f9163f1676d3791610ee1913091829173b31f66aa3c1e785363f0875a1b74e27b85fd66c791889160a401611427565b5f604051808303815f87803b158015610ef8575f80fd5b505af1158015610f0a573d5f803e3d5ffd5b5050505050505050505050565b6040805160018082528183019092525f916020808301908036833750506040805160018082528183019092529293505f929150602080830190803683370190505090508383835f81518110610f6e57610f6e61149f565b60200260200101835f81518110610f8757610f8761149f565b60209081029190910101919091526001600160a01b03909116905260405163912860c560e01b8152733cfed0439ab822530b1ffbd19536d897ef30d2a29063912860c590610fdf908590859030905f906004016114b3565b5f604051808303815f87803b158015610ff6575f80fd5b505af1158015611008573d5f803e3d5ffd5b5050505050505050565b5f805f733cfed0439ab822530b1ffbd19536d897ef30d2a26001600160a01b0316638285ef406040518163ffffffff1660e01b81526004016040805180830381865afa158015611064573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190611088919061156d565b915091505f816001600160801b0316836001600160801b0316866110ac91906113f1565b6110b69190611408565b9050606481620186a06110cc826201b7746113f1565b6110d69190611408565b6110e091906112de565b6110eb90600a6113f1565b6110f59190611408565b6110ff9082611377565b604051636d289ce560e11b815273130966628846bfd36ff31a822705796e8cb8c18d6004820152602481018290526001604482015290915073f4f46382c2be1603dc817551ff9a7b333ed1d18f9063da5139ca90606401602060405180830381865afa158015611171573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061119591906112b3565b95945050505050565b6001600160a01b03811681146111b2575f80fd5b50565b5f805f606084860312156111c7575f80fd5b83356111d28161119e565b95602085013595506040909401359392505050565b5f805f805f8060a087890312156111fc575f80fd5b86356112078161119e565b955060208701356112178161119e565b94506040870135935060608701359250608087013567ffffffffffffffff80821115611241575f80fd5b818901915089601f830112611254575f80fd5b813581811115611262575f80fd5b8a6020828501011115611273575f80fd5b6020830194508093505050509295509295509295565b5f806040838503121561129a575f80fd5b82356112a58161119e565b946020939093013593505050565b5f602082840312156112c3575f80fd5b5051919050565b634e487b7160e01b5f52601160045260245ffd5b818103818111156112f1576112f16112ca565b92915050565b5f60208284031215611307575f80fd5b81518015158114611316575f80fd5b9392505050565b5f805f8060808587031215611330575f80fd5b843561133b8161119e565b966020860135965060408601359560600135945092505050565b5f8060408385031215611366575f80fd5b505080516020909101519092909150565b808201808211156112f1576112f16112ca565b80516001600160701b03811681146113a0575f80fd5b919050565b5f805f606084860312156113b7575f80fd5b6113c08461138a565b92506113ce6020850161138a565b9150604084015163ffffffff811681146113e6575f80fd5b809150509250925092565b80820281158282048414176112f1576112f16112ca565b5f8261142257634e487b7160e01b5f52601260045260245ffd5b500490565b5f60018060a01b03808816835260208188166020850152818716604085015285606085015260a06080850152845191508160a08501525f5b8281101561147b5785810182015185820160c00152810161145f565b50505f60c0828501015260c0601f19601f8301168401019150509695505050505050565b634e487b7160e01b5f52603260045260245ffd5b608080825285519082018190525f9060209060a0840190828901845b828110156114f45781516001600160a01b0316845292840192908401906001016114cf565b505050838103828501528651808252878301918301905f5b818110156115285783518352928401929184019160010161150c565b50506001600160a01b03871660408601529250611543915050565b6001600160a01b0383166060830152611195565b80516001600160801b03811681146113a0575f80fd5b5f806040838503121561157e575f80fd5b61158783611557565b915061159560208401611557565b9050925092905056fea264697066735822122038a13a6935ef14ec896097c92349e1c9ab03a1d6e6cc698460d7f10d36267e2864736f6c63430008180033"
