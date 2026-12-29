"""fb_liq_abra_weth_arb：Arbitrum の Abracadabra（WETH 担保の Cauldron）の清算を、元手なし・1 取引の形で試算する。

作り手：稼ぎ手（earner-pc、Opus 5.6、2026-12-24）。この単位は鍵を持たず送信もしない。
しくみ：契約は借金の通貨 MIM を 1 ドルと数えるが、市場では約 0.016 ドル。割れた借り手の借金を返すと、値段の係で数えた 1.05 倍の WETH を受け取る。
  返す MIM の買い代は受け取りの約 1.4% なので、担保がほぼ丸ごと残る。liquidate(address[],uint256[],address,address) はだれでも呼べる公開の関数。
まねた相手（調査役が見つけ、受領書で確かめた。notes/earners/2026-12-24-arbitrum-abracadabra-cheap-mim-liquidation.md）：
  送り主 0xeef29cb278c36aa87e83c53402fade7ba6468b5b、契約 0xb9998d64c875e1c107bd70a38c857949fd8d8f01（0x1e7ce1e6）：
    0x72678c748883c55e031b463fe8d17f5a9d18f4cd012715bfeaa1825f53106dee（12-05、+7.953136 WETH、ガス 0.0000115 ETH）
    0x2d5db6ec5f730216b76dd706e7f47b105ce1d167cf441748a12ee6f781311399（12-05、+3.270304 WETH、ガス 0.0000501 ETH）
再現（12-24）：live/Contract.sol の実行後コードを 1 つ前のブロックに置いた eth_call で 7.953136220741113・3.270304008637828 WETH＝相手の残りと同じ。2 つ前のブロックでは「all are solvent」。
やること：
  1. 値段の係の今の値（peekSpot）と借金の合計を 1 回の eth_call で読み、覚えてある借り手の持分から割れた人を計算する。割れていなければそこで終わる（本番の係はブロックごとに動く）。
  2. 割れた人は、本番で送るのと同じ取引（AbraWethLiquidator.liquidate）を試算し、ガス後の純益が MIN_NET_USD 以上なら positive に数え（同じ機会は 1 回だけ）、依頼（intents）を出す。
  3. 60 秒ごとに LogBorrow（新しい借り手）と LogLiquidation（他人の清算）を読み、won_race / lost_race / unknown を記録する。
正直な限界：大きい 2 件は割れた次のブロック（約 0.25 秒）で取られた＝速さの勝負。ふだんは機会 0 で、値下がりの日だけの仕事。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_abra_weth_arb"
CHAIN = "arbitrum"
RELAY = "http://127.0.0.1:8545/paper/arbitrum"

CAULDRON = "0xc89958b03a55b5de2221acb25b58b89a000215e6"
ORACLE = "0xe4e58df3956bc6423a62e87ddd99ca3120f1dd4b"      # Cauldron の oracle()。peekSpot は 1 ドル分の WETH（18 桁）
BOX = "0x74c764d41b77dbbb4fe771dab1939b00b146894a"
WETH = "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"
PRICE_POOL = "0xc6962004f452be9203591991d15f6b388e09e8d0"  # Uniswap v3 WETH/USDC 0.05%（token0 = WETH。ドル換算だけ）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
RATE = 85_000                                              # COLLATERIZATION_RATE（10 万分率）
# 12-24 09:52 に担保 0.0002 WETH 超と借金があった人（LogBorrow の全部から。最近 17 日で新しい借り入れは 0）
SEEDS = (
    "0xbaf25eaa3861a7ccb069ddfcacde9d54f95546ce",
    "0x43f76ec710c9ac7b10c2dec2e2eb2f788175187a",
    "0xde4f9fdf3562e388401b4a385719525dde7ed4ab",
    "0x6d443add7ffded8c4b187629d0133e96a1cf1422",
    "0x79f37a3d42b19bca7a67c5a312aef3066619ae67",
    "0x1d1ec8969bd49833b6512483a75c62fa98621e8b",
    "0x33a8846a4f3e8aafbaaf1b0ab92baa72576d7d8e",
    "0xc3add58099ae66ead29daec76989ee9011ea1cd5",
    "0xc3e4aaf70f746acd1e28dfef20e26ace711ca71a",
    "0x1c7c3ee8619573e3501f7be5734e75c8c92f7694",
    "0x080e617f07af30eecbe12d19fa8f1c6cb6687cd4",
    "0x93059a1683f5d250e739811ae783b06a6e89eeb2",
    "0x96f5771eecaa02314bbb98c5f301cecefdfe111f",
    "0x84940720bb6aa5241a41c686a2d3f80f9eff745f",
    "0x50e2e09b3dcb1be58d58cb33a6b2c5eca16af5a2",
    "0xe60ea83e22eeea643beaa6ad09b36fd00238c689",
    "0x329f8c891f0b1e33875956740b3c027524a87b80",
    "0xadd7af2ed1e8d727af65c71acab47ddf8453c956",
    "0x6f6f4d8505623afaf21caf9daf80b082602947bd",
    "0xca3f95ae40abd59326618c76004dccd75e5edf7e",
    "0xb46fe4da6d3638a2710a67e1a942276639b92818",
    "0x15d1145eb216c6c9d45e7e8997b6368c8bb50ef0",
    "0xa51def7044bf4d7d3b5d8e25fc94177268b325e3",
    "0xc2f362ea014aa9170a96a778a12a6c57c60263dc",
    "0x35164610721ffab73d28e4a16e32607288946af4",
    "0x7ae331f53168b66e5f95759ba4ab70475402a393",
    "0x2f2b2689c7073edc941cbc2c1c2de4da733721dc",
    "0x42a6978c26316f525d3116ab1dd4caefa527dedd",
    "0x8b399cdfcb151666345d8f6281869931c48ef78e",
    "0x03428127771dc492e6cacb7c68d3b80c46706b29",
    "0xc3c81b5ebaffa0b20171be5c98d193d115a9effd",
    "0xa76765c44767da8107f6a33e44a1d828f1438919",
    "0x1657973e8cf3c8ae6a17602d54ee82d5e9ddcb81",
    "0x33485e68a8c147f5585daff2bbbabc59216853f1",
    "0x94866be528385546b658c85bdcc6f414a2fb5fd4",
    "0x6c5723d4213fdc467c2ced33a7b997c85fdd84d0",
    "0xa890cd9f82b615bc4c1dc7174d3c602fe7515bb0",
    "0xdc8c25005bc558fc5ec9ae7aea2916d40f67cb12",
    "0x367e0972f7c90f7ca53d26e448a3c561a404b0d1",
    "0x0c4d4ac146582e737c2d0922a43a13b4eb002e6e",
    "0x6a577f0a95d533e93a0c240b7c37e9c25465dd40",
    "0x167b5fb5280daa742992330fb0d9433fba4429df",
    "0x4e2d61841ef9eb558c481e85a5b7be726d6532ff",
    "0x2dc8e54e4912d4256223e46c8676bef477d24e74",
    "0xb5023d5762d5f75e63b54a6f1f0fd604f6e74cd7",
    "0xe8e549d2b801586c919bc61d156320a001c92be8",
    "0x78947805246fa30f80533d77486dbee786acce6e",
    "0xced59c0997636e4bd56aee604601f253a4b00ffd",
    "0xf5eb2293bb18199fdf58f4f85fc9d4fbfea0638b",
    "0xd01da9bf52ae113308236d058b766ead02b04151",
    "0x942e4c0078364a53eb7d1e6c599b3adfa1069f19",
    "0x88ac25cb56f000f64fb16a0b7a3e0e81ad9193ca",
    "0x00e93f0545ac0e74a34e30b99c9edb104537fade",
    "0xfbcaf205d3a0e51a19361e6d31b3d10efd880a27",
    "0x0bba9956e4daf62b142228c631af56a59946291a",
    "0x6588a930ed24e5cee498aac0b5fa6567ca914faa",
    "0x34f0365d08ce1b532e825fc937b326da364d92db",
    "0x13908d3fab410220fcc549353e34bd29f7f6d308",
    "0xbdf99be834f1a57b32f992c2455353cb98a94f34",
    "0x567ed903a3db164a19af18d45b9067feff59bce4",
    "0x5ac5b3385ef03c2bfa76dcc9173f0f4ce501e13c",
    "0x5352d32c1a37248c381e4ce8a78fe632dddbdad4",
    "0x1ef7c913738bd9257dad44fcd7bb3041d9caaa19",
    "0x49c624eca155107054f0fa06fc53fe6d6d155176",
    "0x1ff0c7a044957fea82d1ec234d77bd2d876c37e6",
    "0x5e49a561b35d6867d98d67b702c3b7946edef044",
    "0xc221f41c08656e9fd49141306a9365ff8702b8a5",
    "0xd874387ebb001a6b0bea98072f8de05f8965e51e",
    "0x90575a22267a27f93a3135f32291a5880eb29185",
    "0xbf018593242ceb4997f9b9c5d11812114711e27f",
    "0x090be0cdcb491cbd96008c5fcf5e28104ed11dcb",
    "0x14c9cf222854978680533941771176e48bd1fa77",
    "0xfd7f8e7517ea045199d7d867c29df802ba578a5c",
    "0xf6cb72bbc21834f639e82eaf361fbb2eab3efe28",
    "0x749f8e38ba7aab51d25d7e699c754eb7fa0a44ed",
    "0xb86a352cffe8629266fd0279407ecddb67e5c328",
    "0x945d5bcda8dcd9cd8b221fd23cf4b6c0e7e50bd5",
    "0xd8533f2752744397ff82ab139e5e63b8a1450b21",
    "0xa336d53e9a31430212dadd784bd5d232881871b0",
    "0x5f38305c7583c269f1b89087101c9e65d605bfeb",
    "0x76523e213586e48626391f75e42b17937c210d7b",
    "0x65d357351a4c7ece158c5850fd7370cd2cf94381",
    "0xee970cd2aee28778c1bd384283c80c50c19f1616",
    "0xe46a064257e1f6d676029df69fa43239139af662",
    "0x6cf39eded7ffc1305b2e138866ff64e356532e42",
    "0x12e17500ac413cf3c87b7e6c7b61bdedd30fa768",
    "0x0be4b45d83753ac4d1066c464130701dc3a8232b",
    "0x019607eec7981d52897e71272d53014d1515057d",
    "0xbde51770dc4b3df2e1f9cada019a17c911838569",
    "0x193642c6d5c3da200eda6232219740bda84dc751",
    "0x6e4a701f9e42a7e742326052e212a071f0995a0a",
    "0x637697f3341febde2614cb1999cc21972eaaa723",
    "0x11d645ecdca8e8226b529e284d4c7554d7ebc252",
    "0xb1047cf39cb01f177145c7b3cfc10d9e2b7f3b95",
    "0x398a281e6fb99aa451ac30c6ba6c08ab7e1d3399",
    "0xa052d4df26b0972fafec6d855e044e70b5935ad6",
    "0x1eb313d25f6c0aa68ffde00f9d24b2390a130cd7",
    "0x9ea9f8d0697672dd2a504c3ae4f85eee67c5b4e4",
    "0x5853ed4f26a3fcea565b3fbc698bb19cdf6deb85",
    "0x20131c31eadb2b0fb24e7bc0b4d8267a06b92b28",
    "0x8c28b6c1556bfca4448b5a1cf8417ec076a110fd",
    "0x23af7289f6bd6a85b8332e0b79148d1b6b64616b",
    "0x003dfd836b5aecc95f0e42f1e1f21879c31e8f46",
    "0x6468ac6abb72377cab7dcda999be4cdff81d8387",
    "0x2c7ab7512c4b368e1ee937156bfaa57fe8a1a1f2",
    "0xd7e453e9096319f2dbb7db4befbe46563ece94e8",
    "0x035d5e9aef9c24c42764a90b1ef6207d22fda0e7",
    "0x2e2728c3e44e58b186191e4db0445df866e4d62e",
    "0xa5c2164bee8a08221a235affa59f4b0471bdc59c",
    "0x17ec0dddff4d92a9ea75a076a7ee73ae1cc39d40",
    "0x2698b3032b055374dee1ecdb6da2dfeb2c036606",
    "0x5bcc31d3a34b019f73262b7f5257b53d1e2db8ea",
    "0xc2fc4d5b3fb1cb11828f0e03b69376e3466252c2",
    "0x28e38d3bf57969ddb28eab925ad4de50be0280fb",
    "0x08fe7b24bb0e98b7ae78e45d96f2b58356c8582e",
    "0xaac8a151414d38330bd8ce9d7abe55e92b63be38",
    "0x7bfaf79751cc86aa1cfaeccb6c735fcc504e5fab",
    "0x2a0059610c92842dc2ef84af76b244c28687e647",
    "0x3889e903ac79adf0e9c0a75be64852d8bc1fe92c",
    "0x635a0c839c184f2c2420630f0828db1f0a72cbc6",
    "0x197da6348ec7542c3b349292da0a088f6d3dff80",
    "0xd2649197de0df2943ce07e99c40aafaacb39fc89",
    "0xf01057a583e1e5939ebfa7805380f1f412e88d7c",
    "0x27e1c5f18b7498f7b8d4db2ce768c28c907d5645",
    "0x14e27302100a769b3821333ea9276d77bb7f8832",
    "0x5001f992df93dc089c356514eec6ac40b0e1c792",
    "0xeb258ee4d01bc2d519fbc43ff1681d0c85e36b42",
    "0xaef96d21f166edcc4d9ae7be78d6224aa48a3ab2",
    "0xb6593e130b516bd1b90a02507d9280cc6ef0417c",
    "0x20226d66e3b084289d5eb1eb6c7d49262a43e15d",
    "0xee4db7c0c2648cd9171d4217a1ae036d0cae0e75",
    "0x29aba5f506695debb0a9f52ad4987c33cf7e4da3",
    "0x234eff0ef68c4289a46eccb50e06a257e3e39c57",
    "0x4b8d8e734c47d9d359f6524f4586ce2124aa232b",
    "0x1d3f6a9bf59dbb1360158ee7a8f6f4a115cdc1e9",
    "0xac1b80e06f970879bfb8f2b92b59442593f332b6",
    "0xf3513c1261d7c9470c064bf3c7b80a8cb8a24e86",
    "0x56796d5774b480351cadcc006feb45f501583e0c",
    "0xa5e1bac0ee7b3afe9bfa1ea11e3cc141f72cff38",
    "0x23462caeb2b918845b648740d66a20f4ebf791f7",
    "0x2aeede7192a8a90892357b34e71bf51ab375985d",
    "0xa3a22abb89a2f6ffc0b6e406e126ea1ec142482c",
    "0x1aa92044fc962abda6c32992a516f52552603769",
    "0xe4c7d2c9dc99ceca5beffc9a8ecd4aa013f22abc",
    "0x23337471394b3e70e79a62107fb37dfe9553e97f",
    "0xff935e24d108e316484d07bbd9d7d6469677c23e",
    "0xd10218408815125ce7dcad1e330dc225bcb05058",
    "0x6c4bff4b6a355ec56e7945682eebc973558572a9",
    "0xca9a5ebe271233778ac0fd861f5939cf1b1301b0",
    "0x94046b4000fefc937f9ae219e2d92bf44a36393e",
    "0xbc182f7b0ee71184b826402dee7656dec4c72582",
    "0xd249e9c040ab88a0028482419a6933db2850500c",
    "0x38c650e7a2d89c8ecb07ab2c00c9b14dbafc873f",
    "0xe3f7ce6a12da04892d6bd1689632c16ecda89c65",
    "0x37becdd0a1ea37e4c406e9876780c18d64c2caae",
    "0x773cdfcd6674384506c30f307ab173b6484ed867",
    "0xb38f7145533a3e56933e161d698adcdf48461d2f",
    "0x2e3b324fa334fd0588de072a66a3d4d22a9ac24a",
    "0xe7fa32b4c0fa376ffcca543544232229dff77895",
    "0x3fa38a6a32827c0a7e9a30ee2bbbe5b6c83b8772",
    "0x43f80ebdd759aa381c85751a5c6d688e4d4b150c",
    "0x7711ba231e5edbf3b11c85e7577ffc5496ac068b",
    "0x98c7a0c5ec68939d43f30488e673f59b668967ea",
    "0x075cdb277a21d2e7343f58265b5d8085dfe47555",
    "0x0da2b44edd7ba460cfce12f99f351cac8f216096",
    "0xa5becdc2f3f970aac58b65d82a95c6fcd13e9872",
    "0x31738dac34244088ce78284db1074e03db6f1743",
    "0x5e662f556917f644477120fcd154d4c098f173a6",
    "0x371f3cc034671119fc5fd4c06377cf090586a92f",
    "0x899b2d61a5943dd2452cbc9ff5d158c63a2275dd",
    "0x1f16a131169e602fe0271daf538d721442f5180a",
    "0xa1975897cce2d418fe2697df1345d2b4530e8875",
    "0x4f1b6e636e2b05d31d3c908b41d4e108a7019acc",
    "0x064e9ea8eeb3ea9a0e68b397db271fb7ac525e33",
    "0xed0b38cecbaca4b6c75ab79d6c57d62c8af0e7ba",
    "0x442eead2edb0ef4b75833fad04b49601e47819c8",
    "0x47eeb072a8dae3ab80b1e6123a44ecc80d2c49ff",
    "0xfb563cb2572c50480f0ff1a009da54f1fc5d9af3",
    "0xa6c4194d906e79dcb586f7e5acc9fd0005147b76",
    "0x6f923e527a9ac0fca4e4a14ee10778fbf0d8013c",
    "0xce315f241b21a2e7522de1c1af9e56506c0123f2",
    "0xd407cb51bf6cddbf0e4aa4c4167a3c2d4ece0094",
    "0xcf9df692cd650f4e3bbc8ab94bb3e2138543bb8c",
    "0x7d547ff02fb38b588d2cc75cb496629bd2bee1cc",
    "0x7babe54f2dbbfe966123064e4ce6cedb17dd0f14",
    "0x1134172945a6300788c9d3ee9b597fc2c2b6bb15",
    "0xc4cd57b06c9f735abd6240a2683026e308f716c7",
    "0xd1ba9fa36bdf2a84e788f72d69b5eef2464af9f2",
    "0x02532e6164fd4ebd0fad96bf624a85d758ededc1",
    "0x4bd7900605a9649cd5a0d868ec0d9cab06674316",
    "0x1f1f0397c672e73046d6a158d865dad3dfcbd963",
    "0x46bc86527c2034b9f46db0cc2d4f76e33df50c95",
    "0xc5354aae4d5cd4492c965c688b616b2cd0c95337",
    "0xb87425090935054d55a7b4df73c8447885935c69",
    "0x7f04eb7ba1a3a05f6cb1100dd0173d68af94a728",
    "0x7bda4f067ae2d1aef97dd24a3337b6bf9df68987",
    "0x11025b00e509350c883f70e3b8c2c2472ff59d39",
    "0x13b0c67137ea036a77de9b689ad46744b9069ce4",
    "0x77632f07cd337223aabad3aba2b2ae874a24c156",
    "0xcbfc78d7e26c2ff131867ed74fa65572dad6fc90",
    "0xf2f6dbdb681026544b74c430f381b68a750bfb04",
    "0xbd1490e5d9e52094c68e33c0d51b9cc9cbde08bf",
    "0x356485c93a81663f6ae2f4d6b456cf158566fc2e",
    "0x633249293df633d11d656d5aa53e51b8f7a8a54c",
    "0x86f07e7a32552c1bc34adecbd89839426ccc006c",
    "0x8dd447f877f4b75b66e151ecec331a9808cc0591",
    "0xa0e27626cb0f54a717ee3315b2a592e2bfbe7f48",
    "0x614a88bdac70ddb63c36cde8918b9cb3755fc021",
    "0x6278d51296cc9d2b3343597ad63ed6a273e31675",
    "0x81121696caf4d05ad0954ed8ab552534448f9d29",
    "0x7f03784e9330d55d56afe36ab70196d29821ce02",
    "0xb99b5ddb298b299fa0bcfe49a1d993f7d79e08b4",
    "0xfa074aca1174a75541790cf6d836f3050f4f1808",
    "0x6e4f00dd6f0623b1a7cb6c97dc651ac642f8c199",
    "0xade02c0d4ca194d8640f12129ea76200b23d5b97",
    "0x13bebb9b26dc017f40404786f62e2ea8ad3d8d70",
    "0x0793cbd223d1a39ec74b3641dafcb41daa5133b8",
    "0x21ef6d3490739798d1328321ba04492bdfac92f3",
    "0xdd7130d8e86485d9e41401a6654a6f99f348da2e",
    "0x5c9d09716404556646b0b4567cb4621c18581f94",
    "0x088c0bc225f1aa7534f0bb67b90378c831b0c11c",
)
E18 = 10 ** 18
DRY_ADDR = "0x00000000000000000000000000000000000fb51c"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e3"   # 仮の owner（eth_call の from に使うだけ）
ALL = 1 << 250                                             # 借金の全部
MIN_NET_USD = 0.05
SIM_GAS, GAS_FALLBACK = 3_000_000, 600_000
NEAR = 1.02                                                # 値段の係がこの倍率だけ動くと割れる人も、持分を読み直す
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS = 10_000, 100, 4, 4
SCAN_EVERY_SEC, REFRESH_EVERY_SEC = 60, 600
GONE_SLACK = 20                                            # 「健全に戻った」と書くブロックは、読む前に聞いた番号なので少し小さいことがある（12-27）
MC_CHUNK, MAX_CANDIDATES = 250, 4

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


S_LIQ, S_TRY = sel("liquidate(address,uint256,uint256)"), sel("tryAggregate(bool,(address,bytes)[])")
S_PEEK, S_TOTAL, S_ACCRUE = sel("peekSpot(bytes)") + encode(["bytes"], [b""]), sel("totalBorrow()"), sel("accrueInfo()")
S_PART, S_COLL, S_SLOT0, S_TOTALS = sel("userBorrowPart(address)"), sel("userCollateralShare(address)"), sel("slot0()"), sel("totals(address)")
T_BORROW = "0x" + kec(b"LogBorrow(address,address,uint256,uint256)").hex()
T_REPAY = "0x" + kec(b"LogRepay(address,address,uint256,uint256)").hex()
T_LIQUIDATE = "0x" + kec(b"LogLiquidation(address,address,address,uint256,uint256,uint256)").hex()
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


def eth_usd():
    b = multicall([(PRICE_POOL, S_SLOT0)])[0]
    return (word(b) / 2 ** 96) ** 2 * 1e12 if b else 0.0


# ---------- 割れているか ----------

def market():
    """→ (値段の係の値, 借金の合計 elastic（いままでの利息を足したもの）, 持分の合計 base, WETH の箱の [量, 持分])。1 回の eth_call。"""
    p, t, a, w = multicall([(ORACLE, S_PEEK), (CAULDRON, S_TOTAL), (CAULDRON, S_ACCRUE), (BOX, S_TOTALS + pad(WETH))])
    if not p or not t or not a or not w or not word(p) or not word(t, 1) or not word(w, 1):
        raise RpcError("値段の係か借金の合計が読めない")
    owed = word(t)
    owed += owed * word(a, 2) * max(0, int(time.time()) - word(a)) // E18        # accrue() と同じ式：借金 × 1 秒の利率 × 秒
    return word(p), owed, word(t, 1), (word(w), word(w, 1))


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
    us = state.setdefault("users", sorted(SEEDS))
    r = multicall([(CAULDRON, s + pad(u)) for u in us for s in (S_PART, S_COLL)])
    old, pos = state.get("pos") or {}, {}
    for i, u in enumerate(us):
        p, c = r[2 * i], r[2 * i + 1]
        if p is None or c is None:
            if u in old:
                pos[u] = old[u]                            # 読めないときは前の値のまま見る
        elif word(p) and word(c):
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
            logs = rpc("eth_getLogs", [{"address": CAULDRON, "fromBlock": hex(frm), "toBlock": hex(to), "topics": [[T_BORROW, T_REPAY, T_LIQUIDATE]]}], 20) or []
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs:" + str(e)[:110])
            state["chunk"] = max(MIN_CHUNK, chunk // 4)
            break
        state["chunk"], state["fwd"] = min(LOG_CHUNK, chunk * 2), to + 1
        for lg in logs:
            tp = lg["topics"]
            if tp[0] == T_LIQUIDATE:
                liqs.append((int(lg["blockNumber"], 16), lg["transactionHash"], "0x" + tp[2][-40:].lower()))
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
        e = eps.get(u)
        spans = [*e.get("past", []), [e["block"], e.get("gone_block", b)]] if e else []      # 12-27：始まりから終わりまでの間の清算だけを勝ちにする
        if e and e["block"] < b:
            del eps[u]
        if any(s < b <= g + GONE_SLACK for s, g in spans):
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
    row.update({"result": "sim_ok", "profit_weth": profit / E18, "gas": gas, "gas_usd": round(cost / E18 * eth, 5), "net_usd": round(net, 5)})
    if net < MIN_NET_USD:
        return fail(res, "sim_negative" if net <= 0 else "dust_skipped")
    res["sim_positive_now"] += 1
    # 本番の依頼。送り先は送る係（固定のプログラム）がデプロイした契約に決まる。先に取られていれば Cauldron が取り消す
    res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Abracadabra の清算 {user[:10]} 純益 {net:.3f} ドル",
                                          "data": "0x" + liq_data(user, min_profit_for(profit, cost)).hex()})
    eps = state.setdefault("episodes", {})
    e = eps.get(user)
    if e is None or "gone_block" in e:                      # 同じ機会は 1 回だけ数える。12-27：健全に戻った後の再不足は新しい機会（前の分は past に残す）
        eps[user] = {"block": head, "net_usd": round(net, 5), **({"past": [*e.get("past", []), [e["block"], e["gone_block"]]][-5:]} if e else {})}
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
    if any(line[u] < m[0] * NEAR for u in line):            # 割れそうな人がいるときは、次の回に持分を読み直す（だれかが返していれば外れる）
        state["dirty"] = 1
    near = sorted(line, key=lambda u: line[u])[:5]
    res.update({"watching": len(line), "insolvent": len(bad), "eth_oracle_usd": round(E18 / m[0], 2),
                "nearest": [[u, round(E18 / line[u], 2), round(state["pos"][u][1] / E18, 5)] for u in near],
                "collateral_weth": round(sum(c for _, c in state["pos"].values()) / E18, 3)})
    if bad:
        eth = eth_usd()
        for u in bad[:MAX_CANDIDATES]:
            evaluate(state, res, u, head, eth)
    else:
        fail(res, "no_opportunity")
    eps = state.setdefault("episodes", {})
    for u in [u for u in eps if u not in bad and "gone_block" not in eps[u]]:
        eps[u]["gone_block"] = head                         # 健全に戻った（値段が戻った・返した・取られた）
    if now - state.get("scan_t", 0) >= SCAN_EVERY_SEC and not res.get("intents"):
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


# AbraWethLiquidator の実行後バイトコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる）。
RUNTIME = "0x608060405234801561000f575f80fd5b506004361061004a575f3560e01c80630710285c1461004e57806310d1e85c146100745780637a4e4ecf146100895780638da5cb5b1461009c575b5f80fd5b61006161005c366004611029565b6100c6565b6040519081526020015b60405180910390f35b61008761008236600461105b565b610765565b005b6100876100973660046110e9565b610dc8565b5f546100ae906001600160a01b031681565b6040516001600160a01b03909116815260200161006b565b5f80546001600160a01b031633146100f1576040516330cd747160e01b815260040160405180910390fd5b5f54600160a01b900460ff161561011b57604051633ef3337560e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f907382af49447d8a07e3bd95bd0d56f35241523fbab1906370a0823190602401602060405180830381865afa15801561016a573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061018e9190611113565b6040516370a0823160e01b81523060048201529091505f9073fea7a6a0b346362bf88a9e4a88416b77a57d6c2a906370a0823190602401602060405180830381865afa1580156101e0573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102049190611113565b905073c89958b03a55b5de2221acb25b58b89a000215e66001600160a01b031663f8ba4cff6040518163ffffffff1660e01b81526004015f604051808303815f87803b158015610252575f80fd5b505af1158015610264573d5f803e3d5ffd5b50506040516324720b1f60e11b81526001600160a01b03891660048201525f925073c89958b03a55b5de2221acb25b58b89a000215e691506348e4163e90602401602060405180830381865afa1580156102c0573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102e49190611113565b9050808610156102f15750845b805f03610311576040516308d1fde360e11b815260040160405180910390fd5b5f61031b82610e86565b604051630acc462360e31b815273fea7a6a0b346362bf88a9e4a88416b77a57d6c2a600482015260248101829052600160448201529091505f907374c764d41b77dbbb4fe771dab1939b00b146894a90635662311890606401602060405180830381865afa15801561038f573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103b39190611113565b90505f8073b6dd51d5425861c808fd60827ab6cfbffe6049596001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610407573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061042b9190611145565b506001600160701b031691506001600160701b031691508083106104625760405163379b8ab560e01b815260040160405180910390fd5b5f805460ff60a01b1916600160a01b17815573b6dd51d5425861c808fd60827ab6cfbffe6049599063022c0d9f9085308f8a8a846104a0818b6111a5565b6104ac906103e56111be565b6104b68d8d6111be565b6104c2906103e86111be565b6104cc91906111d5565b6104d79060016111f4565b604080516001600160a01b0390961660208701528501939093526060840191909152608083015260a082015260c0016040516020818303038152906040526040518563ffffffff1660e01b81526004016105349493929190611207565b5f604051808303815f87803b15801561054b575f80fd5b505af115801561055d573d5f803e3d5ffd5b50505f805460ff60a01b1916905550506040516370a0823160e01b8152306004820152869073fea7a6a0b346362bf88a9e4a88416b77a57d6c2a906370a0823190602401602060405180830381865afa1580156105bc573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105e09190611113565b146105fe57604051630aa4da2360e21b815260040160405180910390fd5b6040516370a0823160e01b815230600482015287907382af49447d8a07e3bd95bd0d56f35241523fbab1906370a0823190602401602060405180830381865afa15801561064d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106719190611113565b61067b91906111a5565b975087158061068957508888105b156106b55760405163c7cdcdad60e01b815260048101899052602481018a905260440160405180910390fd5b5f5460405163a9059cbb60e01b81526001600160a01b039091166004820152602481018990527382af49447d8a07e3bd95bd0d56f35241523fbab19063a9059cbb906044016020604051808303815f875af1158015610716573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061073a9190611271565b61075757604051631fa04fcd60e11b815260040160405180910390fd5b505050505050509392505050565b3373b6dd51d5425861c808fd60827ab6cfbffe60495914158061079157506001600160a01b0385163014155b806107a557505f54600160a01b900460ff16155b156107c357604051630d84beff60e31b815260040160405180910390fd5b5f808080806107d486880188611297565b60405163095ea7b360e01b81527374c764d41b77dbbb4fe771dab1939b00b146894a6004820152602481018390529499509297509095509350915073fea7a6a0b346362bf88a9e4a88416b77a57d6c2a9063095ea7b3906044016020604051808303815f875af115801561084a573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061086e9190611271565b61088b57604051631fa04fcd60e11b815260040160405180910390fd5b60405162ae511b60e21b815273fea7a6a0b346362bf88a9e4a88416b77a57d6c2a6004820152306024820181905260448201525f6064820152608481018490527374c764d41b77dbbb4fe771dab1939b00b146894a906302b9446c9060a40160408051808303815f875af1158015610905573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061092991906112d7565b50506040516391e0eab560e01b81527399d8a9c45b2eca8864373a26d1459e3dff1e17f360048201523060248201527374c764d41b77dbbb4fe771dab1939b00b146894a906391e0eab590604401602060405180830381865afa158015610992573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109b69190611271565b610a4f5760405163c0a47c9360e01b81523060048201527399d8a9c45b2eca8864373a26d1459e3dff1e17f36024820152600160448201525f606482018190526084820181905260a48201527374c764d41b77dbbb4fe771dab1939b00b146894a9063c0a47c939060c4015f604051808303815f87803b158015610a38575f80fd5b505af1158015610a4a573d5f803e3d5ffd5b505050505b6040805160018082528183019092525f916020808301908036833750506040805160018082528183019092529293505f929150602080830190803683370190505090508686835f81518110610aa657610aa66112f9565b60200260200101835f81518110610abf57610abf6112f9565b60209081029190910101919091526001600160a01b03909116905260405163912860c560e01b815273c89958b03a55b5de2221acb25b58b89a000215e69063912860c590610b17908590859030905f9060040161130d565b5f604051808303815f87803b158015610b2e575f80fd5b505af1158015610b40573d5f803e3d5ffd5b5050604051633de222bb60e21b815273fea7a6a0b346362bf88a9e4a88416b77a57d6c2a60048201523060248201527374c764d41b77dbbb4fe771dab1939b00b146894a925063f7888aec9150604401602060405180830381865afa158015610bab573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610bcf9190611113565b15610bed57604051630aa4da2360e21b815260040160405180910390fd5b604051633de222bb60e21b81527382af49447d8a07e3bd95bd0d56f35241523fbab16004820181905230602483018190527374c764d41b77dbbb4fe771dab1939b00b146894a926397da6d3092919081905f90869063f7888aec90604401602060405180830381865afa158015610c66573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c8a9190611113565b6040516001600160e01b031960e088901b1681526001600160a01b03958616600482015293851660248501529390911660448301526064820152608481019190915260a40160408051808303815f875af1158015610cea573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d0e91906112d7565b505060405163a9059cbb60e01b815273b6dd51d5425861c808fd60827ab6cfbffe6049596004820152602481018490527382af49447d8a07e3bd95bd0d56f35241523fbab19063a9059cbb906044016020604051808303815f875af1158015610d79573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d9d9190611271565b610dba57604051631fa04fcd60e11b815260040160405180910390fd5b505050505050505050505050565b5f546001600160a01b03163314610df2576040516330cd747160e01b815260040160405180910390fd5b5f5460405163a9059cbb60e01b81526001600160a01b039182166004820152602481018390529083169063a9059cbb906044016020604051808303815f875af1158015610e41573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e659190611271565b610e8257604051631fa04fcd60e11b815260040160405180910390fd5b5050565b5f805f73c89958b03a55b5de2221acb25b58b89a000215e66001600160a01b0316638285ef406040518163ffffffff1660e01b81526004016040805180830381865afa158015610ed8573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610efc91906113c7565b915091505f816001600160801b0316836001600160801b031686610f2091906111be565b610f2a91906111d5565b9050606481620186a0610f408262019a286111be565b610f4a91906111d5565b610f5491906111a5565b610f5f90600a6111be565b610f6991906111d5565b610f7390826111f4565b604051636d289ce560e11b815273fea7a6a0b346362bf88a9e4a88416b77a57d6c2a600482015260248101829052600160448201529091507374c764d41b77dbbb4fe771dab1939b00b146894a9063da5139ca90606401602060405180830381865afa158015610fe5573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906110099190611113565b95945050505050565b6001600160a01b0381168114611026575f80fd5b50565b5f805f6060848603121561103b575f80fd5b833561104681611012565b95602085013595506040909401359392505050565b5f805f805f6080868803121561106f575f80fd5b853561107a81611012565b94506020860135935060408601359250606086013567ffffffffffffffff808211156110a4575f80fd5b818801915088601f8301126110b7575f80fd5b8135818111156110c5575f80fd5b8960208285010111156110d6575f80fd5b9699959850939650602001949392505050565b5f80604083850312156110fa575f80fd5b823561110581611012565b946020939093013593505050565b5f60208284031215611123575f80fd5b5051919050565b80516001600160701b0381168114611140575f80fd5b919050565b5f805f60608486031215611157575f80fd5b6111608461112a565b925061116e6020850161112a565b9150604084015163ffffffff81168114611186575f80fd5b809150509250925092565b634e487b7160e01b5f52601160045260245ffd5b818103818111156111b8576111b8611191565b92915050565b80820281158282048414176111b8576111b8611191565b5f826111ef57634e487b7160e01b5f52601260045260245ffd5b500490565b808201808211156111b8576111b8611191565b8481525f602085602084015260018060a01b03851660408401526080606084015283518060808501525f5b8181101561124e5785810183015185820160a001528201611232565b505f60a0828601015260a0601f19601f8301168501019250505095945050505050565b5f60208284031215611281575f80fd5b81518015158114611290575f80fd5b9392505050565b5f805f805f60a086880312156112ab575f80fd5b85356112b681611012565b97602087013597506040870135966060810135965060800135945092505050565b5f80604083850312156112e8575f80fd5b505080516020909101519092909150565b634e487b7160e01b5f52603260045260245ffd5b608080825285519082018190525f9060209060a0840190828901845b8281101561134e5781516001600160a01b031684529284019290840190600101611329565b505050838103828501528651808252878301918301905f5b8181101561138257835183529284019291840191600101611366565b50506001600160a01b0387166040860152925061139d915050565b6001600160a01b0383166060830152611009565b80516001600160801b0381168114611140575f80fd5b5f80604083850312156113d8575f80fd5b6113e1836113b1565b91506113ef602084016113b1565b9050925092905056fea2646970667358221220a8008d39744933652ce701baac05944fc5bbfb1dfc43870ba039f1081cf6be2c64736f6c63430008180033"
