"""fb_liq_starlay_astr：Astar の Starlay（Aave v2 型の貸し借り）の清算を、元手なしの 1 取引で取る単位。paper。

作り手：earner（Claude Opus 5.6、2026-12-24）。鍵なし・送信なし。送るのは live/ai_live.py だけ（共有の実行契約 live/shared/Executor.sol を使う）。
根拠：notes/coverage/type_by_chain.md の「Aave v2 型の清算」の「単位 無し」の行。まねた単位は bots/fb_liq_aave2_*（同じ型を別のチェーンへ）。
まねた相手（同じチェーン。全期間 7,228 件、直近 14 日 198 件・返済の合計 207 ドル）：0x8b9cf4bb740c7f1518da2a3ba82204f26351302e
  0xd7e3b9f053591574dbc7f8bddc35e6d57b6f23025982a6245a350a96b9aff680（15905548、担保 WASTR・借金 DAI、返済 196 ドル → 担保 250 ドル。受け取りとの差 約 54 ドルはオラクルの値段での額で、換金の値下がりとガス代は引いていない）
期待値：直近 14 日 198 件のほとんどは小口。大きいもの 1 件で担保との差 約 54 ドル（オラクルの値段）。取れる割合は未測定。
うまくいっている印：nearest の 1 番目の健全度が 1 を割った回に opportunities と sim_positive_step が増える。race_cum に won_race が出る。
だめな印：last_takes に他人の清算が出たのに opportunities が 0（race_cum の lost_race だけが増える）。known（知っている借り手）が増えない。errors が毎回。
待っている出来事：ASTR・ETH・BTC の値動きと、USDT・BUSD・USDC の値段の小さなずれ（例 0xf4dd71c2… 担保 USDT・BUSD、借金 BUSD 4,557 ドル、健全度 1.014）。最後に起きた清算は 16000761（12-22 06:50 UTC）。
一度きり：いいえ
今の様子（12-24）：全資産が凍結（新しい借入は不可、清算は可）で利率は 0＝利息では割れず、値動きだけで割れる。DefiLlama の「借入 0」は誤りで、借金は約 23.9 万ドル。ただし健全度 1.00〜1.08 の大きい口座の多くは担保と借金が同じ通貨（例 USDC を預けて USDC を借りる）で、値動きでは割れない。WBTC・WETH・DOT は現金 0 なので担保として受け取れない。
しくみ：健全度が 1 未満の口座は、だれでも借金の半分までを代わりに返し、上乗せつきで担保を受け取れる（liquidationCall）。担保は預かり証の番地に残る現金の分しか受け取れない。
  1 取引：借金の通貨を借りる → 返して清算 → 担保を池で売る → 返す →（利益が現金でなければ）現金に替える。利益が最低額に届かなければ全部取り消し。
やること：借り手を読む → 割れていたら、担保・返済額・道を式で選ぶ → 本番と同じ calldata を eth_call（契約が無い間は state override）→ ガスの後プラスなら依頼（intents）を出す。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_starlay_astr"
CHAIN = "astr"
RELAY = "http://127.0.0.1:8545/paper/astr"
MARKET = "Astar の Starlay"

POOL = "0x90384334333f3356efdd5b20016350843b90f182"                 # LendingPool（12-24 に getReservesList・paused・オラクルを読んで確かめた）
WNATIVE = "0xaeaaf0e2c81af264101b9129c00f4440ccf0f720"              # ガス代の通貨をラップしたもの
USD_REF = ""                                                 # 空なら、オラクルの値段は USD_UNIT が 1 ドル
USD_UNIT = 10 ** 8
# 利益を残してよい通貨（ラップした native・WETH・USDC・USDT・DAI だけ）
CASH = (
    "0xaeaaf0e2c81af264101b9129c00f4440ccf0f720",  # WASTR
    "0x6a2d262d56735dba19dd70682b39f6be9a931d98",  # USDC
    "0x3795c36e7d12a8c252a20c5a7b455f7c57b60283",  # USDT
    "0x81ecac0d6be0550a00ff064a4f9dd2400585fe9c",  # WETH
    "0x6de33698e9e9b787e09d3bd7771ef63557e148bb",  # DAI
)
# 道の中継ぎ
MIDS = (
    "0xaeaaf0e2c81af264101b9129c00f4440ccf0f720",  # WASTR
    "0x6a2d262d56735dba19dd70682b39f6be9a931d98",  # USDC
)
# v2 型の DEX：(工場, ルーター, 手数料（100 万分率）)
V2 = (
    ("0xa9473608514457b4bf083f9045fa63ae5810a03e", "0xe915d2393a08a00c5a463053edd31bae2199b9e7", 3000),  # ArthSwap
)
# v3 型の DEX：(工場, getPool の 3 番目の型, 手数料か刻み)
V3 = (
)
# 借りる先（自分のプールの flashLoan はいつも候補に入る）
LENDERS = (
)
OWN_FLASH = "aave2"
L1_USD = 0.0
GAS_FALLBACK = 1200000
LOG_CHUNK = 10000
BACK_FLOOR = 16_000_000                                       # 古い Borrow をここまでさかのぼる（12-27：種を読む前の 12-22 05:30 UTC。種から起動までに借りた人も拾う。前はさかのぼらなかった）
# 借金のある口座（12-24 に読んだもの。0x を除いて続けて書く）。新しい借り手は Borrow のログで足す
SEEDS = (
    "00425a3380814a92345d64650834adc9bc1b15be0045cb2b22bc2615a09a90bda866ff272c89390600abc2618b4b9c7087a2a679e2f9fe8e6fdf9e60016f4eb10196d247ae5eb2c9d6c2562d7db7e61c"
    "01cba1bd14e4b6803e91223a65dd9993dbce1b9502260954fa45623000d1f4f0d899c6f0f50a6d7b02e7b714fae84e4ba80f3cda5508553e7cf5042a02ff537c4e2995d7ce0be764fea5b9fa5d782cf5"
    "038a58e633fd034bf62a532e81d7124b15f7c1c1042539d1ebc0240c42ab945f78583e834325377804254668feb495f6bb26d373c1c8c2a0b1b0f87904388680cf3cb2346962b220fe02b21a50b0c284"
    "049c7e9d6ab09ad4a025cee623049496c06e479204d58d44cd35532cfb07f2542c5385387331e8d50549ae0aca68d11f35c5f8dbe7ae126809f129bf054cd86e99fd3acd28340aaadd1c383236217cc7"
    "063a9a29ad4146419ce08cc0e692c72a53f2a9a5064d2af87a0b03aa65646c9a5c739f8cf0335c9406ce1f5d0ee2de871d962ed40df5e9ae81fae604070852960efdae9e49c674a16346489c6eccce97"
    "07307583c8c0c8fea1690383385707f004a977e5074931a70f8cda9a4b11af05a00f6485cc80242b079a6e4b28449a7fb89c404b28c064b2269b6bd107a1d4bb66984bb142efd435789b42e75e120281"
    "0938ec93b125fd0d7439e94d4be492a9032d1bb6094a1a06d35d1bc45366d9a28db1046060b0a3200ab49fcbdcf3d8d369d0c9e7cd620e668c98c2960b5415a8ca14116e7c6e23186cf8a1e028a6ae4c"
    "0caa435b9703e57efdd007582c4f28edaad080ad0d15fbbb88138632ad330b4dd13654d1fa6091df0d19d6fe6b0ad0a6f75181dda130ceca75cb09730d625556f0afd23ff576cdf618c374092c2a54a7"
    "0e36915d72f2a12d0347aaac5e8cbe9f4a79d41e0e513e0493a3fd240c32d5042a8aa3fd8c447de40f11261327255b93404eee527907aca061819a970f311f77782c5c5abb1cf62fef600199baaee5c2"
    "0fa4e5304c26813f049bf9792de48dfe895ad0760fd0fccf5e91fec3cf760d4c4b59a75054f5cb5110616e512db58c81333228e17ee3fe1f37fd4c2911004fc31a6baf65784837e3d33b0e89500f54a5"
    "115a2862ec9e7674d6cfb5fdeca9522823d63ab21210f3ea18ef463c162fff9084cee5b6e5ccab37129ddf9c3958d5ae6a5a61a40110beb8d7ca8e7d12c1d465368b2a7a61582b32ab3531067c5ec447"
    "12ff6e042f91d2fde0ba07431cc276b98b33b7ee1309c005cf79d93479dbfe7750a50f335f84f28c13a98a8b47038ecfb443fbcc48065681f17fb9b313cf1dbf44df39df26b96b3f3a9c5dc198da65c3"
    "1533e9a3af239c9ace027fe976dbb75c2bab061e1586d5dd403b66c8aaa61f2b293bbfdd4119193e15bec1ad2e7c0134be8daf428cb1406b8cfb3f71165b462b1445edc740cfb41abe7d6ea597f8fb31"
    "167471a1a993a3e64ecfea839e3f91a6acf1385916816841e39ca69c6a95bbfe84439aece148579917816e9a858b161c3e37016d139cf618056cacd4183f2b515fdcf52051ad542b915821b3a49c3c29"
    "18548bd6edf3dad4f48fe05291b404b6c141e88f18703d4c54d8b18816d5782bc8be2589ce4c4ed7187e4c876b55528baeabe8f48c6dc9c6d7e486c31911768fe572c0581f5b1262807041591061378d"
    "196a37946c3d93e9a5309f539ae28b774a32411f1a7ea0a39809afb97cda3fbeaae0926be17220951a909c20e89c91096311feab33773d792caf61411ab6d13882c398f23d93a46e70537d0a77665f18"
    "1ad59e9bdbdaeabc798dfad7ed7adbe9cc14c6541b4788283dbba2c1ce5028a22e631c9d6c421a891b5ecb267ddd2ce0b0cf8a05c84399b604d51ad01b8190b6981317b8c8549fb7bfb501806bb8519d"
    "1b9aee7ba237b2851a6f79981c5fdcb5e4c6db681bd3073f4394d3c73b745354a619f34e7529949f1cd4a83995baadc30ae6fbdeb41a0a6d116814631dad5ffb6b33a5804dc274d728f11311f2cf9761"
    "1ddca7e0aa89d25956a6492ed1b0948d2e775a3b1f903973dbe630ab7864cd315948658132cf08591f9d3ffb906e6df39dad9a15090f90c553e7d3412081282543ec37add388c9449b621d27a243af28"
    "20a4b39a763ccb9414df42488651f7148a97ecd120e6c3abfe1032b97cba545ea90da8e9a82162482184d5e0cbf037444f851bd1a86ebabe569477e4222189f1a09a5fc0fac93acc90dc8b49ae3a5bf3"
    "2332e3b2a405a9345d348741c65ef4d9fe46c4d9244c76c039cc412826f9e4427ce600dcfc013a6c24a4ff5273c91a47ee830b25bbbe5d7d3fe47e5d253b60b4c1765144ce037c3ae47920ce41f1bdf8"
    "25f26e862b2e469494d08df87a8eed48698542342625029f3280d759e113c9808dbe8f07f062f8ff263c3cd4abd410ed958f5a7a81c603a3a61cb0662659a21f819de1d34f9acda1d2dd6ad12f3cfac4"
    "2690381abbe2bd89ae6318fc501746f92c0eb2a826b9d86febe33efaf07d0569faf9d4f788b519b62700dc43e406d1199ab8ad1033b1b036ae743e74270b69fdc63ff3361f043a20b67fd7e851a972ab"
    "27a373bdd058e3766094c41b30f6fb8738f24bb6280782cde267bef92bb79a3135a2edf0a8d835ed2852ce37f16693b4159246d567a3a89f59511dbd28b9c33633c15acff2a44c2f4b3f2b490d32b66a"
    "28ef4d73b069edd33dc3f29b283fbfc6a57bc80b28f772497b032d531babd17a7ba5880882553a6e294d35e669b5e4fdd30cdac28e982ee127cba0bf2ad0c4884fd17d09c4f51b6f33713fd951f60c17"
    "2aee3234eaed102777688544daa54441fb3b47f52af6a6cf9a6f30c6734ae4904c9d207ed6c2fb0a2b369c27e03938ae21f320d8fe05f48967caf7aa2b8cd75d3e679531918feebb9f095a17c982baca"
    "2c2751498e98d7978c783dfee03c1949e6aaf0232c90a1a51398a0c69a73968b27cdeddec9d0d9712cbeb1697f84a3729b094cac28d86c59c55a1f002cd7c6b19f13cbefb66dde2ed8a4f834659d0f77"
    "2cdc72d9e74dead59192d03a47f5545d007b7ea42d83d50823213cdc09bc6356eea6cd7ef075310d2dc4dbe3ff63cb49c577375fa5af3c55c4fc3a2a2e0047b34d73c3db6a0bf81e5f36bdc9d1cfa9cf"
    "2e18606c4e8825f6ef2e74e9e0fd6f8b681024c12e62a19b5486d1f073b7012ed5ee90039ba401392ea985d9accca5c0f669ab5f694a9f3369d35da32f560dd671e11b752caa74e618791cbdab019d3d"
    "2f61ef8b4d71193a912ded38c569598ec039e29f302b2f6bd0136dca9f9903279fee7ec20140f5473085f25455b821eedcff10433fee6723d34c242630fe8bbe388466dad29d171b977600ed65cd4af6"
    "31923d31c5f5e8e5f77c4b40d35ccaed78f76c553267cb555f960fda9df275109c689846dada41c032957db8aea8e045a39f6e0936b920f531e0d11332a505d18666af6fa2447ab885f89e6a6dc200bb"
    "32c00dc179e2feda22fb4fcd03ccdecd426d669f32e9d4f0eaeb552520e9b3897cb378cf73645d0e33fa720bec519d477c45b614a279f0bbe4a9c17a3436b7e5131cdea213276ab1b7d6b58970e687f1"
    "3443ba97c54f3bfca7926f1f5f9f2962134e0095366e7549ab913d3fb70baa01e76549ebf719dbd9368c82b9049b8a2ba7f6af131df84423aaa1cda2380452d3e581afe5f020d1a0535da8acb71915a0"
    "3838262e07d18c2aec7c5735b1b9b8ffd30ea8a6384421fb91b129c8819a0e53df78dede2b49d540394851c0d0677b019d36efa63c0c3432d583e5cd39786c76037037fa6ad759780e501b65fc8b5b66"
    "3afa11618cd8389bbd60cb8e84271c561bb53a453b2ff08b1e2dfa50267ccd34f1d846ef0482b5bc3bd71a0303e4301a973f8218550053bff6c8075b3c3e1450cd9ea5cf4a19a963f463951cbed1c4a0"
    "3cefb490c551540f74fd67399cb3acbdb034eae73db1ad7ec9c3f1467a302a43bc217716e60a6d613f95392ad8408e780f3300513cf0d0afb50934bf3faec76484ff39fdb6871af6f356134f8c8c83e3"
    "3ffc143a07e18d5d173891342214fd14f547e9cd40024f194a953071f4ea9baa1471dc9788f5d785402677bcf0cf3fa567fff992090f2fb1a5bb815d405a6c213daea2b11e0ab1dd077d07e9cfe549c9"
    "40f7f0b89dee0a9efad1276e159fe265394a3c1c413a9c69df59288ef9a7ebe78a2033dd2f3e1af34177579139587f9b1c502e4c02ce00be1367f33d41ba3387e1a5a592e27b9ee33935957ce5f872c1"
    "41fbf33111f48a7f96b175ad81fa164077922edb4204fdd868ffe0e62f57e6a626f8c9530f7d5ad1421e7d39cfa297e4dd8df7a221435a0a479c15fb423ea747b41c83db6b903b685b252e5b19314f94"
    "42579dbee28bf63167b7aa9fc535161c8f5e074f42d29a4f6b6ac8a09d3d7c530015801aa3aa708d42fcacf18edcbbdd48adb50c45cc20eaf3626d6743954879d231d1415cb0e9b34b19124aa9352856"
    "443efbf44c737ab48ebc23430e65601b777b1f48447bf739f1c237d4383d0af3f1d859dc365ddf1e449d613ce124bc5143cbe425141d66f9b7acb5384521a16b8b01935d3698361e641068f2f94108c2"
    "452def9bb871712e81c586a2f566a81f8f38ac6c4530f1232a8dccf18453446f6fbcb86ade5e5eff459e9e7fa2631ce07a8369beeaebce0a660b9ecc4634aaa8a8948de732eb298f6bff3176697f7cc6"
    "46fcffab15e24b4a42e5ec2bb0aadd2f59c344b347ad6734ddd387596b5246a3f62f85c623594865486d25472d3729b8324e5ded76020d42d0ad7835498476296460e0f4dbfd3aca0423d3aabc6c3ddc"
    "4a77a36a8ce162121272f6f9a3c0ad72007ba35d4b0d342812b6d104a126d266037768cdbbcd86f24b718d462835755916c2720a3501a335c267d1754bd8d1765b864ee36bac5f0e6a04084ed29bdee9"
    "4ceb0f335b96b0a0582f5bb3f6a17ae8badb00754d9a30b702bae8762835e75cd92f282b30e390aa4e8d623832e7741cbe72fa1481fbbe80e48c88944ffd0a59a26cb2aa76d403215e4cc2845c053994"
    "500bea59133e20dc63b7e88913b30348494b84ba5029b6bce7f9036e90fae1dde8569ba2b7fa355950414ac6431279824df9968855181474c919a94b505367c366f9846fe0afe809fb30a4d5f537fdd9"
    "508c09d9cdf5ca5e90e4f1936dc82e74a34a5ad2526692fcd8c12a51bed8cf54ab66f825ed43f62352a3c618d47a4ce8c95eb846eed47ef3ced4bf2f52dffb1ac83dc8bec88fa45b00b893823ce797f9"
    "530afef6c288a8891bb7c11da68b9224c463a3f553a4d82284fa3bdb8fee4fc771b37760bf024742544377ff2d16edd02a31ffad93429eacda9d5ff055b29b9b98638bcf67a81d83fd578e1acc28f1c8"
    "55ba0db6445e23650c35edd49e303e2d69beae9e5690ddab0da46dc553b8e810c5ac1b90cfafdedd56fde3d36c43446892b3d19f559bd2c1381a94eb5771e621a795126f1146953b67443b76f03f16fe"
    "57aaacee2db8f5c2bcc8cbc3f28544e7b48909e757c8349f726e22748a4d93df031b7f874d8e15c2581b43859b4d8329cf8f2baab53234f2387828f0587c3b7641322206d4c3a68b7d17a0002750882d"
    "58d65c68fb2904d9e1e185042ae76e78ff0f1980594b17542005e9ba7f3b15a2a1ceaf32960a449059dfa62b1e61910b063f4851a0417422a93dd80c5a4ba9848bfa23f28eb8d4497b5ff211f5f27c3f"
    "5a8e3243a74d097741157064b85314a6bc846f0e5ab75f5e8b00e54671eab7f1a4f483fb52fc2d4e5ae6177a8c3c4c4edb66c3c671b3602eb7a06faa5b8ae948b608f6a5ec88cf4703230289c4dc2055"
    "5b9b0b9d12294aa30701d7d8285b3451ff9a96d15c1f1093947c5668b750a0b893f9561f346794bc5cc465c4fbb2b85ee113580415c8ac4a150366d25cdefeece99069363e34a804da744fd46d0027c3"
    "5d4397c7a2bc39aa22aeaef45ecdce7bd9026c5e5da68351bd082abda73e42ac981db51d9364fe695db7e398af43ae89d098ac0213df5c2ed5110e775e6fc417af4b1b4d6285d717353177899244c81a"
    "5ebb9142b5b066a9163bc50ecdac78bde20cbad45f4b3976bd80c20bae32b5db74064a9566d0b717600f50f3130e9712c55d690b925fa903b1db537a6028bcf4dd0755be8f6d6d6b4651bd0ed8a9fbbe"
    "6055493326e69a09015606f7e96acbda0a03985a6097efbc3d890e1742823a6470dc52551b940a0260b16ef25227303c993d18ee82782b8948e51cb460ff9aac39c5913b5585cbd0a06a9291292b72f0"
    "61237c50623e66b913a368ecb28319aa2d52ef4b61589e8b679231cc95cb9095b4b06cd6446c830f619e3570d67b071b249cde223d1d82dac987f13161b300e3d3acf907ad132e95ff627fe35254e7f5"
    "61bccede042444c4ec08e65dd560f5d51d6562af628a4292aebeeaecb0ed36af336e1875fe47ed9c62921459bc245ca531ab7af13afc740d34b2179063157f0c808235681fc5ad0f939961071cc6c569"
    "63da0ae600d3cfad20ab65b831a263ff945d00f264fcf145d573c480d43e4fc20721bff3adb5f76f6508e6918172835390b1d6a78f1a783f6f9cb3596671236743ca2647d5b89ae9a8bd21fc6ef86ef5"
    "667465ede6821b2065b87bbb04b883671c33b23166b844184b194eeb027745e6ad0a7482092d5a1e66cea43c129f88623ccba945b1eb53ba2d04bc8c671d86bb8a5c7309723ac85094acfed2d5aab04d"
    "67d815239aedc4c3f721b057834f4601cc50175b6856f23808eee65b96911baa1dfb4c0fe57fbc9b691a83d65260084dd9df4c20d4205579abb646f76937d89aae570e0415545f06a797dc5af40f8ed2"
    "6a1bcf7cc433c3281feeed22d9eeb517f3d170206a3b18ab6f07439b5f2715ac180d3419ab2914216a3ff7ecf306192c80cede8a5b68132ba6ae38d56a67bef6393f8424e994a69a34a11c95b87f916e"
    "6aededaf5d13b6a6b7729d42023d60c78f710d246b197a9ba6d622c54d2e7012b769205c0eefca636b9f91335f8e666214da7f28cbfe42491a449f9c6c1317a2d8d08651eaaa31bc6131cfb1b59cb806"
    "6ccbe0cea9d57d761fe95295df9d91247a1319a76d84aa109c0b8cbb7723c0cc0ac291824fb279126e5e64e9150dd4509917b78e52342d5d79bd56fa6eb735eae1a3a13a5b94cdaa7541e71fd49072e5"
    "6ec10ee53adcac58967d66e0283dd2b21688bb596eddfeb5a260cf707b62e54c36048ef5ffeb1ec06f7ba0f115d2d231d8bfccf17c32228d2296c3a16f9f62b62652745a2a98985f700a197504ef06e0"
    "6fce54a69256b313860af874a870892b989b9ec87333fe4c6e7c0f95bd55cba1fdc9be41df3f4571736e877ac8cfece9af995fc82350b0e0193c392573b6a7a6e39a2e405087164d7f407a0bd2c86dcc"
    "740cdcc1e908b04402f79ea1e84a936ea66286427476502d145a4b6f3b08527533d6626b099db0467516d337dded2bdb8724ef3b0841dbd0b48cd7a3760306a1e11a8ed021c6a6bb37b0ca5fb894c04f"
    "76ea32944349278ae9ec5153874063b3ed8f8db377dcb207ed464f17481c2fac80159b561c2c7a5878281a6a87278024ed7f2a25bef5dc1b766a58c17912b3f5f358f5761377c041168332b63084a888"
    "7935d6aceca903aa85d2382ec77e760729d2ed477aee83594419afaf8cf08c74b6fcc8cd86c410957af613f79428725f5dcc34fd91f3ce65c44ac71a7b167c2ca7a13757331b2f124eb52a46d43c416c"
    "7cccaf2c5a8166d859eb51360a07bd6f307c34107cd935397ff0478fe818998827856d13e5f852f17d20f224c7a493f3e9b62c2a3bc32fbb17d476777d21e2c2cccd21a694b35f917672e09569c97057"
    "7daacca42b6b5aa92474f9c546d71529d3ccf9bd7eec5b4c8a8abafacc4492904bcfcbc969b6b39c7f21b3e952ae82d10f66e03a9b39d198728a31e07f24ad492ea306fd909ebce4719c8d590202cd51"
    "7ffaca531c4885f407b038579e47a71f265cb6538104e88ee92e786fd2ebd9bb275e227bffb057e5814d1021b3844431811c2a7f0a015ce45509f843822a6a3151d17b88e9866c2e37948a1e69a30f7c"
    "823686fecb3d4ae471a24cc1de125a28d6ab0c20827a758935e95430c1fc95b8991311fd191656a684053879b215949f3608b0c9c2d5a188bbe8a2cf840c284c4c4531ac7ba11c147b995ad70269e01d"
    "85176834aa3cea4eec4b8b2469b195bf6289977c856b63349fb6c818ea7cd7305483ae0ef6956f6c85938484a855da1a615eca875cebb88587b70eb786d908ecb5efa72fdc56225f93ea1d0044ef1558"
    "870e3d869d89011eb6e7d1317338e12d6dde9aac8751734dfe84add769531499683485afd7fc099a884a74e75ee36aeb99195f08454280889441c71088ce14d5932b35fcb7fc0221a75bf05b61901ca7"
    "88f115779a78403d81d140cb39e815bff4253537891ae78913fbea4d3e2bdd4676b818efbea22e3f8961e4a211039cdb6afcde74f6817461b69bffe089a2ecad72eb85e1b81aa2d20d9f5adde90e6396"
    "8a3ff14035f7b2d43deee7cf4923aecb4c3b69798a880a9883164dbfd81f3dd6b00af9e48d6fa41f8bea67d814ffb834dcd2fe4b1b1f35c70bcda4208c13e7f652b84db1ea6623641f90d3d2bedb033a"
    "8c2db1258f0d3b2f1059e9e3e100cde820d2d29f8d5aa0bcf33d2269ec300fd7b1285032197f2c988dabaf9784bff097de160b1b6f0feea40683a5bd8dde9b6ed6d16f56f755e5ee7efaf9a25f6f5ec1"
    "8fc7a5380cdcf67fc78afaae2f75aa1c485472b89000f54ef18036ee6591a8a37ce59f3a8ecde995909ab25fac0d094f2e121133c4b8a7b6ce0d9bab91a75b923cd042fb2b432de30354a221f75cdec9"
    "91db98ae625232f045addf05d0dfcd45a026241b922407324e2326e86cd4eb996f72c25381f1353e93f50cde8da3be6be66f1830e68a448e20cbb0ed944b0ee56c42c11b201e7529b66278a9690131ed"
    "948104e6c65cbdcf599ffc6cd49181bafd8a446e94c1b867e153ae94607bebb7858ac0e53cf984ed956d4b572edb5ab27305a89651b391723b51d1be96421077299712f704a4b0d1564b90ccfa6c9d0e"
    "967ac53f237c4078313015c4f88f6ef9466be1fa967fb1f4261d8017e7bc58a79344e7ad14f1a43f9697da74ab0e3d71502db56bf5719fb8b862a2aa97cc2fbd82d1d7cef84d0b5d06b77ab9e005ee14"
    "97f7cf12e62cd7603231cdf1c2387329fbd9a454981b7063bb066aa55fd23235061f6e7a256f62259881a50a08b0631e686597cc85082e8fafe1d68b988e886b14a58dffa124230a489ad83f64008854"
    "99e5f58fbb54d8ef015943e930dd1f091a0fb5739aa21f3dddbc47474a4bfd9275a2de0e145e79a99b0e26a29e7da194fae535400a15bea7382468b29b5cc53f7a8437db63b2cecaaf393537e1447cb2"
    "9bdbdb4a8f7f816c87a67f5281484ed902c6b9429c43bb5122a344375a5068fe91854352a8b625939e5b04d6692a2e8f3ad87fc7d8a23194eeb569b39e6aeeb818635cf9490a34a15bcb348cb9348a1d"
    "9ea57fee5694fb74c6f134c6349e2e84a6455c1b9ecd3f09f4c6d9cf04728fc9de4feed87dfa46839edd2b78a279d1e30d8361729164e03fbe8c84c99eddbf9a23f831adb4628c6913635951d1b17072"
    "9ee6cc2daf8252960f006cd113bb47747f96fa4a9f617663e9bb99874593665d9b8c7e064823d1a09fbf73d9a5c7d991cccf782944638c4b86e4b8bfa0ba9d15defb5e4667fd14d2a65be5b4b191948e"
    "a41108b67c6572d2a214f09f6b41eb64d8f74f34a49f8907c50565c7db180c7345e4a4fe4d33c150a4e67b7760bbae6455949b3a8f03dbbb0e3318c4a567710081502907257730b21cefe38f43e96a7d"
    "a5d990a0182bd6af7e4230da16e6bf2831923295a5e4c74f9c18e1c1944f2165aa8d0db994c2a263a5f932d17aaf407cac8cfddd31372480820d67aaa6fbf557212df81921f6eff441ba9f952e0292dd"
    "a73612b2d332ec2921a53ca32af77f6b47c929aaa74fa1e57d040547cf527b7158159757792f2aafa7825cb4a9ec67483d76b592855656c69a7d7fa9a79756d989dbd834c4505c4ea60c435b92d7274f"
    "a7f6f0383598a62fa6bcff618834e7ebf6fde0afa8da86223c270a9b36608620a5719f63015ae10ba912e1b9f76339a1efaba737ce4c06e8cdb57546a9fc75f34c338f658bc0beaa57f14d675301185f"
    "aa93fafcae4921d273fa09c4e844b7fe12f7104cac19e26adf0fa9b785b4a1c0296038ac5d5ee395ac3abbf247f9d3c082cda470111cdd25cda6f386ac3fe2f10de17a52dcffef1a976c8aa9416f2158"
    "ac7cf599f2fb8499067beb469b2ee14dee7e8178ac87c73e9da50c1c0ffe44919b320f5d14e79c34ad96bf468b8697bc16ea083f884cba1dad59f583ada80a67eadec6e06c77fd596f5368e1463898b9"
    "adcc8e4661e282705710492efce1da107c7fe8cfaf09bd99633424554ad0f475aa0ae0254164b898af9ae79edb30465957c4808396bab067258fe19aafb4b6643a23c795deb7ee524e2cab6cbfd59756"
    "b0bc4dcfde1f2d6b19f412033d34ba66a0b26668b2af828a441f8cf54b6388a19ae2dc015aae69bdb421bda29de07c83af80ca20b7e8eadc1c724f74b449bcf9e0f25c79d0ea6b2cb4d64168dbdf546d"
    "b4dedb4be108c474515e9615007b65d4f3b7f3efb67ca87a135ad9bd2b27b3da3b3191e533a51e8bb68becbdae999c9c6a4b787750eb174b52be54acb6e173c69763214fae20aa878ca5cdbca3fb8bc4"
    "b7791d345ac6e68953c303ac784004e7f96e24e9b796642356e907c007d35a31c70ecf5fd1d07151b7d3c98862c21093300b7950894c974f47995ab2b8574ab78c11d8eaebe777a1b61ff815bd0ad709"
    "b96cd049e865750daadea3478b4818225330cff9b9f036930eb2622459962172ec67e15c7f1a81eeba5663443b72561e2b1ad6da5ef847577c19474fbb0f82c75965c601519e926e66d839b16e5ff60d"
    "bb3dcec73c16c893d71f0c8d6a10e49accb967e5bb458aa7974fa12d4ac2b53be7c453c4cb5207ccbbd45be5c23c5aacbc7a40d0fadd100fe3e79e36bcbe1479d1bf60a2f83bde65aa06d96437cee86b"
    "bccda75c2520f58e5f5daf26194fcc7199b7fc10be71da8fd8cfc008bfb1d9ff85d3d2c7a2b93802beb3d432cb82f3241db74cf9f0432541e7d0e867bebe6bcb0a1e19942470d04bdae401fffe142b90"
    "bed7fc5a011cb6ac5a14fb86c1ba893b40acf1e5bee95bb47bc4e28bb1fd489a2d0f873fe59172adbff4e5caa7b2f196b2445dbc6adc4f3404183c89c11cf7846ebe2a45101cb6b01f4dffb51162ab95"
    "c13ff8d4ae536dca4d57d9a3fb937ef57a80000ac149701eb565de8f94b9b7ef35e7017029cf1cb7c205198d1aa41741bf96781595e802f85a412744c2413f8c32e33f93ac1a534477fbef5ed72297c4"
    "c25e6a994b91a31c005428475d3557547dc826abc38d4a574ac53c68051d92596b60560714f3dbb5c39af4c637baf8dbc42c3330b8cb7e1448d91d2fc3bf45c0138f25374c7800a932de3446ccc74e4c"
    "c42a017447d902ae8f7a2a7e28bb8fd9bd4f7729c4810ed2df0f004f3cd1282002a99f152e4f2eb8c4db5d900ab1dc0054f845c73cbbe4c1327d826fc53abb0ce50ca2b0fb0d67ee4f58779d24fdd8ad"
    "c53e7040ce1d891d59f67cd2dff36b32d4db1f80c5d5358634ce55625c313e08a993d0340f9336c2c6302894cd030601d5e1f65c8f504c83d5361279c77e665c245a5ca17ea1594bcb232361564c3619"
    "c77ef76a939ded4186657436fc72eda829975590c7c52590eefe7bbae025a94de7e21420b0a20cfbc812b1ea7a03055632957cdbc6ca56db9c5811b1c92239c733075027526b0db6f4e37e599f656d09"
    "c9497da6f57cd2c3eb9d71f7756010bbc2c9f09dc9f12b987d1b28feb58d9f563ba7bb821a61e4e2cb1a49f90a2950fcee5975a514d0903b40cc2958cb31e22cdfe43334181af1f778fa2109b9ed5b0a"
    "cb53ca1255b3eb40cc60f3eaafa2f9b779439f81cb751a8c082d299e0520e4cb038fd04bdee6167dcb7d9cb4c1144db98f3390273bfbc1c0ff69d335cbb61f79d1235db664b51e435979220e39e7c912"
    "cbdd87862d9d40b4c8c073c6224966aaf89c18d6cc47b8d813a9f9275a1e1aea9c8c979a312f29eacc4e46f05e3a7ceece2b7349fecd2324166c3e1bcc51d14917e9024576bd5eba54f505e115670b86"
    "cce3ada5314481db76709fa69a67166e9434a3b3ce136ae6a2762ac23984ec0a4e4629e1c3637958ce2d9000d60cb03f6008446b12d4bcb91e2756bbced29ba48490c51e4348e654c313ac97762beccc"
    "ced4bd302a2fd1031c58d944a022dbbe5cab1b3acf2a29f8489cad9d193195a530e43f82a9a626d8cf6f6f818feabed6de0e7de4dafed0b53b984216d257e2011c32578d02714e2dc40ee2e7d481028c"
    "d32fbc4fb1d3a72bb3026d2ab43baf9ffc7b1362d43389f2663e2a27c023eae960a39543ba648416d436504149db1c47526fa6a0ab837758e930200dd59db999c9bacf6750ae26755e4822caddaba815"
    "d62c34a5310328fa1e33db180d1f2a894a18f293d6558cbd049dff664f303ac869f8da5ce9fc0b0dd684b7dfa5f14b0e42086e707cda6f3a37095172d716af3a7b9328430f867a1036f93560ef6a44e6"
    "d75c390badd9f97e6de2ad9883f22ff919a63c41d7b4761184c914bf96745df933f8fb9c635f5781d8669980f47452c926c9c682cf0678f4ad212d1cd874387ebb001a6b0bea98072f8de05f8965e51e"
    "d8c1cf8a81d375f2b3c9a8b8934f74603a32217fd9a1f63a0821d34fed7e28217521c907b401e4deda34f7e9d600cc06ce16580ab1b29117a52a6691daccbbca96f2cab3906dfd7bb38a2ae863266ffd"
    "db14127d21abe819786ea03e268cf36bb25f79e2dc52b2dee9145d05ab79cbddda7d5b3ad696b6c6dccdd3552ec85ad103ca6d36c2ec592383482820dd6e4cbd424fb4932eea2a31e02115dcf3ec35d4"
    "ddf2a46a9be8564121a1b34a62592eeee8bd4453de2d3cac6fcfc7666733c57dd8ba8e6451cdeb06dfd60f1e3947e21e7ae37d2d6017ec4c91ae5517e02e8ee8c388c3a1e5b4cc2fed9fecebb53b95d2"
    "e02f12246e63ae494355d4bd9325d944a8f77fede0a46a9c9c87dbf8bfce5c1c8b524cc71e90da72e0e28f8d4b5bc13d3dedfc1157760bf814c6fd65e0fa384a17b99d8f8a6d91b9237e13b9da33cb9a"
    "e1159898d2a623b16f197a600a6d5f87b7eac658e1238dbb950a802c8e6402163644816c4578b46fe123bd753ddaa8b70215de2069c9532cdc9ebc4be154fc1d2d13b232dfd833e2f339f41d7270f9a1"
    "e1dbee5b49532e0a5a84d801d4d3649d02aee75de33bfc41a921cc22f54e96cdca1fde53dca18e60e3e820116fe285369b0336429089043512a18c26e3f2aa55c11da5d42a0384208630e1362e2aca98"
    "e52f986d33ef0141c4542d773e6b414abaf19374e6b2097c2b5596281744b72ac4446234118dd835e765046f4c9c1640154da581d242b24ff93d1a80e851e9f9003772e5d73fc5557aaee3b18385b44a"
    "e9255b1e4f2396fab7894deaa9fcce691b988afeebc9c65ec1d3befe55d6e724d6e49e03e209f832ec25001feb8b1a18a47ee68bdbc91ed2171fae08ed2529fb1f1b4d1a241b3744d62b21e84f122cf0"
    "ee74102bd53599d7ba71dad9795d0a1290b3327aeeb996502e41e4cf9f6fa3ccc4deafc6d739fe3aef8797660e3eba65c28d995fb3eae40480c4e444efcbc047a461e5c652b6acb3da812a89674fbde4"
    "f01e4fe3ede9a2e75c5184acfdd0b0da112cf4d1f0b9fa804ca06fecfa71fc30b8b7e0a3f24e8448f0bbfb6b0d222e0d065538546d20302298752446f0bfb321045f8a0c5cea9ea6c4a5cbd61aff58cb"
    "f0ef09463562e3695e93f57234272a6904c3f0f7f18210b928bc3cd75966329429131a7fd6d1b667f189e20f53be5432dfb6dbcea88f59739d7d3b9bf225a18ac4256fde525874763cca60858a37e899"
    "f228a2a6b37b4d61c2a829cebedd74ba80aa992ff4dd71c241af4825a7532f421b6f74efbbdab823f5ac3b23b767f7674f2ef4cb673992729e51889ff5ce93fc2cd769192c68fac1fc4a5180d79685c9"
    "f5e9d550c3c50364d630edb4753be404cd109121f61c3f2944712fe0e035c0e64317979265ab5ce5f7ed1bb22706eb8788a130eb18eaf97388f37dd7f8fc109e54879fa3e3d57722aa2cb85a8accc05b"
    "f930d67fd42882096b0628a26475162158f6bb2dfa0e4a5eadbff1c0a15472e59c5edcfb7f566553fa193ffb6734d572d8f11ad56eae7a2c5b6bbacdfa5c23b9043a2ebd7315d9d1c3804225e4f45740"
    "faccdc66abc921a6e4e90ece2c46ab9ff6cb07f4fb5ba494c40830e24888417575c4d58a8b334aeefc3b1b3d6520f6c6c443071cc560d142d500a824fccbdf70ba3df135056d05d715ec4c7a8acda817"
    "fcfac475d92a23b7137c432af2c38a99603758bcfd157d2acb6210bae586753ecff814508ad906fdfd91d5ed28a2c06853bc9f2cdb7a5a9752c91ce4fdc1c22084bbab02a4de23f86122e866258d2da5"
    "fe36dee625234eaedbade27c15405eb482b81f1dfeef0b7a3bb05ecc8310b1814335dc346742fe4dfef7ab590f58148ce8823d6e46b560ec533fcf70ff9270aa73b1b19e69f075e4fb254d1becfb8d42"
)

# ---------- ここから下は、同じ型の単位で同じ ----------

DRY_ADDR = "0x00000000000000000000000000000000000fb1e4"      # 仮の置き場所（共有の契約が未デプロイでも試せる）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
ZERO, MAX, E18 = "0x" + "0" * 40, 2 ** 256 - 1, 10 ** 18
MIN_NET_USD = 0.02
MIN_DEBT_USD = 0.5                                           # これより小さい借金は試さない（塵）
SIM_GAS = 8_000_000
HOT_HF, HOT_MAX, SWEEP = 1.10, 300, 450                      # HOT_HF 未満は毎回、残りは 1 回 SWEEP 人ずつ順番に読む
MARKET_SEC, POOLS_SEC = 6 * 3600, 3 * 3600
SKIP_SEC, RESEND_SEC, ASK_MAX = 300, 30, 10                              # 取れなかった口座は 5 分休む（換金の値段は動くので長く休まない）
MAX_USERS, MAX_COMBOS, MAX_SIM, STEP_SEC = 6, 3, 6, 22
FRACTIONS = (1000, 700, 500, 350, 250, 180, 125, 90, 60, 45, 30, 20, 10)      # 返済額 ÷ 1 回の上限（千分率）。浅い池では一部だけが儲かる
LOG_LOOPS, BACK_LOOPS, MIN_CHUNK, LOG_LAG = 3, 3, 100, 2
SQRT_MIN, SQRT_MAX = 4295128740, 1461446703485210103287273052203988822378723970341
CHUNK = 150
SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


STEP = "(address,address,address,uint256,bytes)"
S_RUN = sel(f"run({STEP}[],address,uint256,address[])")
S_AGG = sel("aggregate3((address,bool,bytes)[])")
T_LIQ = "0x" + kec(b"LiquidationCall(address,address,address,uint256,uint256,address,bool)").hex()
T_BORROW = "0x" + kec(b"Borrow(address,address,address,uint256,uint256,uint256,uint16)").hex()
E_NOPROFIT, E_STEP, E_STR = sel("NoProfit(uint256,uint256)"), sel("StepFailed(uint256,bytes)"), sel("Error(string)")


class RpcError(RuntimeError):
    def __init__(self, err):
        self.err = err if isinstance(err, dict) else {"message": str(err)}
        super().__init__(json.dumps(self.err)[:300])

    @property
    def data(self):
        d = self.err.get("data")
        if isinstance(d, dict):
            d = d.get("data")
        if isinstance(d, str) and "0x" in d:                 # 「Reverted 0x…」と返すノードがある
            d = d[d.index("0x"):]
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
    if "connection" in m or "max retries" in m or "timed out" in m or "rate limit" in m or "capacity" in m:
        return "rpc_denied"
    if "archive" in m or "personal token" in m or "pruned" in m:
        return "provider_archive"                            # 古いログを持たない提供元（単位の誤りではないので errors に数えない）
    if "beyond" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    if "range" in m or "too many results" in m or "too large" in m or "limit" in m or "exceed" in m:
        return "rpc_range"
    return "rpc_denied"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


# ---------- 読む ----------

def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


def num(b, k=0):
    return int.from_bytes(b[32 * k:32 * k + 32], "big")


def adr(b, k=0):
    return "0x" + bytes(b[32 * k + 12:32 * k + 32]).hex()


def multi(calls):
    """[(番地, bytes)] → [戻り値。取り消し・空は b""]。"""
    out = []
    for k in range(0, len(calls), CHUNK):
        data = S_AGG + encode(["(address,bool,bytes)[]"], [[(a, True, bytes(d)) for a, d in calls[k:k + CHUNK]]])
        raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, "latest"], 30)
        out += [bytes(b) if ok else b"" for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]
    return out


def load_market(state, now):
    """資産ごとの番号・清算の線・上乗せ・預かり証・借金のトークン・桁。6 時間に 1 回。読めなかった資産は前の値のまま、10 分後に読み直す（12-27）。"""
    if state.get("reserves") and now - state.get("market_t", 0) < MARKET_SEC:
        return
    head = multi([(POOL, sel("getReservesList()")), (POOL, sel("getAddressesProvider()")), (POOL, sel("paused()")), (POOL, sel("FLASHLOAN_PREMIUM_TOTAL()"))])
    if len(head[0]) < 64 or len(head[1]) < 32:
        raise ValueError("プールの資産かアドレスの表が読めない")
    assets = [a.lower() for a in decode(["address[]"], head[0])[0]]
    o = multi([(adr(head[1]), sel("getPriceOracle()"))])[0]
    if len(o) < 32:                                          # 12-27：空の番地を 6 時間持たない（次の回に読み直す）
        raise ValueError("オラクルの番地が読めない")
    r = multi([(POOL, sel("getReserveData(address)") + pad(a)) for a in assets] + [(a, sel("decimals()")) for a in assets])
    rs, old, at = {}, state.get("reserves") or {}, now
    for i, a in enumerate(assets):
        d, dec = r[i], r[len(assets) + i]
        if len(d) < 384 or len(dec) < 32:                    # 12-27：1 回読めないだけで、6 時間その資産が無いことにしない
            at = now - MARKET_SEC + 600
            if a in old:
                rs[a] = old[a]
            continue
        c = num(d)
        rs[a] = {"id": num(d, 11), "lt": c >> 16 & 0xFFFF, "bonus": c >> 32 & 0xFFFF, "active": c >> 56 & 1, "a": adr(d, 7), "s": adr(d, 8), "v": adr(d, 9), "dec": num(dec)}
    if not rs:
        raise ValueError("資産の設定が読めない")
    prem = num(head[3]) if len(head[3]) >= 32 else 9
    srcs = []
    for kind, who in LENDERS:                                # 借りる先と手数料（1 万分率）。自分のプールがいつも最後の候補
        fee = 0
        if kind == "aave3":
            x = multi([(who, sel("FLASHLOAN_PREMIUM_TOTAL()"))])[0]
            if len(x) < 32:
                continue
            fee = num(x)
        srcs.append([kind, who, fee, {}])
    srcs.append([OWN_FLASH, POOL, prem, {a: v["a"] for a, v in rs.items()}])
    for s in srcs:
        if s[0] == "aave3":
            for a, d in zip(rs, multi([(s[1], sel("getReserveData(address)") + pad(a)) for a in rs])):
                if len(d) >= 384 and adr(d, 8) != ZERO:
                    s[3][a] = adr(d, 8)
        elif s[0] == "morpho":
            s[3] = {a: s[1] for a in rs}
    state.update({"reserves": rs, "oracle": adr(o), "paused": len(head[2]) >= 32 and num(head[2]) != 0, "lenders": srcs, "market_t": at})


def load_prices(state):
    """→ {資産: 値段}・{資産: プールに残る現金}・1 ドルあたりの値段の単位・native のドル。読めなかった資産は holes に残す（本物の 0 と分ける。12-27）。"""
    rs = state["reserves"]
    q = [(state["oracle"], sel("getAssetPrice(address)") + pad(a)) for a in list(rs) + [WNATIVE]] + [(a, sel("balanceOf(address)") + pad(v["a"])) for a, v in rs.items()]
    got, n = multi(q), len(rs)
    r = [num(b) if len(b) >= 32 else 0 for b in got]
    state["holes"] = [a for i, a in enumerate(rs) if len(got[i]) < 32 or len(got[n + 1 + i]) < 32]
    px, cash = dict(zip(rs, r)), dict(zip(rs, r[n + 1:]))
    unit = px.get(USD_REF, 0) if USD_REF else USD_UNIT       # この値が 1 ドル
    nat = r[n] / unit if unit else 0
    return px, cash, unit, nat


def usd(state, px, unit, a, raw):
    return raw / 10 ** state["reserves"][a]["dec"] * px[a] / unit if unit else 0.0


def accounts(users):
    """[口座] → {口座: (健全度, 借金（オラクルの単位）)}。読めなかった口座だけ抜ける（12-27：前は借金の無い口座も抜けて、見分けられなかった）。"""
    out = {}
    for u, d in zip(users, multi([(POOL, sel("getUserAccountData(address)") + pad(u)) for u in users])):
        if len(d) >= 192:
            out[u] = (num(d, 5) / E18, num(d, 1))
    return out


def position(state, user):
    """→ {資産: 担保}（担保に使っているものだけ）・{資産: 借金}。"""
    rs = state["reserves"]
    q = [(POOL, sel("getUserConfiguration(address)") + pad(user))]
    for v in rs.values():
        q += [(v[k], sel("balanceOf(address)") + pad(user)) for k in ("a", "v", "s")]
    got, col, debt = multi(q), {}, {}
    r = [num(b) if len(b) >= 32 else 0 for b in got]
    for i, (a, v) in enumerate(rs.items()):
        c, d = r[1 + 3 * i], r[2 + 3 * i] + r[3 + 3 * i]
        if c and v["lt"] and r[0] >> (2 * v["id"] + 1) & 1:
            col[a] = c
        if d:
            debt[a] = d
    # 12-27：残高か、持っている資産の値段・現金に読めなかったものがあるか（案が無いときに、売れる担保が無い人と分ける）
    state["unread"] = any(len(b) < 32 for b in got) or any(a in state.get("holes", ()) for a in (*col, *debt))
    return col, debt


# ---------- 換金の道 ----------

def pools(state, a, b, now):
    """a と b の池 [[型, 池, ルーター, 手数料（100 万分率）, a の残り, b の残り]]。深い順に 4 つまで。"""
    key = "|".join(sorted((a, b)))
    c = state.setdefault("pools", {}).get(key)
    if not c or now - c[0] > POOLS_SEC:
        ab = pad(a) + pad(b)
        q = [("v2", rt, fee, f, sel("getPair(address,address)") + ab) for f, rt, fee in V2]
        q += [("v3", ZERO, fee if arg == "uint24" else 500, f, sel(f"getPool(address,address,{arg})") + ab + fee.to_bytes(32, "big")) for f, arg, fees in V3 for fee in fees]
        got = multi([(x[3], x[4]) for x in q])
        found = [(k, adr(r), rt, fee) for (k, rt, fee, _, _), r in zip(q, got) if len(r) >= 32 and adr(r) != ZERO]
        # 12-27：読めなかった池があれば、次の回に読み直す（3 時間「無い」とみなさない）
        c = state["pools"][key] = [now if all(len(r) >= 32 for r in got) else now - POOLS_SEC - 1, [list(x) for x in found], 0, a, []]
    if c[2] == now and c[3] == a:                            # 残りは 1 回の中では読み直さない
        return c[4]
    r = [num(x) if len(x) >= 32 else 0 for x in multi([(t, sel("balanceOf(address)") + pad(p[1])) for p in c[1] for t in (a, b)])] if c[1] else []
    out = [p + [r[2 * i], r[2 * i + 1]] for i, p in enumerate(c[1]) if r[2 * i] and r[2 * i + 1]]
    c[2:] = [now, a, sorted(out, key=lambda p: -p[5])[:4]]
    return c[4]


def routes(state, a, b, now):
    """a → b の道の候補 [[(売る通貨, 受け取る通貨, 池), ...]]。同じ通貨なら [[]]。"""
    if a == b:
        return [[]]
    out = [[(a, b, p)] for p in pools(state, a, b, now)]
    for m in MIDS:
        if m not in (a, b):
            first = pools(state, a, m, now)[:3]
            second = pools(state, m, b, now)[:3] if first else []
            out += [[(a, m, p), (m, b, q)] for p in first for q in second if p[1] != q[1]]
    return out


def out_of(state, px, route, x):
    """道で x 枚を売った見込み。v2 型は式のとおり、v3 型はオラクルの値段から手数料を引いた額（本当の額は試算で決まる）。"""
    for a, b, p in route:
        if p[0] == "v2":
            y = x * (10 ** 6 - p[3])
            x = y * p[5] // (p[4] * 10 ** 6 + y)
        else:
            rs = state["reserves"]
            if a not in rs or b not in rs or not px.get(a) or not px.get(b):
                x = x * p[5] // (p[4] + x)
            else:
                x = min(p[5] * 9 // 10, x * px[a] * 10 ** rs[b]["dec"] // (px[b] * 10 ** rs[a]["dec"]) * (10 ** 6 - p[3]) // 10 ** 6)
    return x


# ---------- 送る取引 ----------

def call(sig, types=(), args=()):
    return sel(sig) + encode(list(types), list(args))


def leg_steps(route, me):
    """手持ちの全部を道のとおりに売る手順。"""
    st = []
    for a, b, p in route:
        if p[0] == "v2":
            st += [(a, ZERO, a, 36, call("approve(address,uint256)", ["address", "uint256"], [p[2], 0])),
                   (p[2], ZERO, a, 4, call("swapExactTokensForTokens(uint256,uint256,address[],address,uint256)",
                                           ["uint256", "uint256", "address[]", "address", "uint256"], [0, 0, [a, b], me, MAX]))]
        else:                                                # 池に直接。払うのは呼び返しの中（共有の契約が払う）
            up = int(a, 16) < int(b, 16)
            st += [(p[1], p[1], a, 68, call("swap(address,bool,int256,uint160,bytes)", ["address", "bool", "int256", "uint160", "bytes"],
                                            [me, up, 0, SQRT_MIN if up else SQRT_MAX, b""]))]
    return st


def run_data(plan, min_profit, me=DRY_ADDR):
    """共有の実行契約の run(...) の calldata。本番で送るのと同じ形：借りる → 清算 → 担保を売る → 返す →（利益が現金でなければ）現金に替える。"""
    coll, debt, user, repay, src = plan["coll"], plan["debt"], plan["user"], plan["repay"], plan["src"]
    st = [(debt, ZERO, ZERO, 0, call("approve(address,uint256)", ["address", "uint256"], [POOL, repay])),
          (POOL, ZERO, ZERO, 0, call("liquidationCall(address,address,address,uint256,bool)", ["address", "address", "address", "uint256", "bool"],
                                     [coll, debt, user, repay, False]))]
    st += leg_steps(plan["route"], me)
    kind, who = src[0], src[1]
    if kind == "pair":                                       # v2 型の組から借りて、同じ通貨で手数料ごと返す
        back = repay * 10 ** 6 // (10 ** 6 - src[2] * 100) + 2
        st.append((debt, ZERO, ZERO, 0, call("transfer(address,uint256)", ["address", "uint256"], [who, back])))
    enc = encode([STEP + "[]"], [st])
    if kind == "aave2":
        d = call("flashLoan(address,address[],uint256[],uint256[],address,bytes,uint16)",
                 ["address", "address[]", "uint256[]", "uint256[]", "address", "bytes", "uint16"], [me, [debt], [repay], [0], me, enc, 0])
    elif kind == "aave2short":                               # 返し方の種類と代理の口座が無い形
        d = call("flashLoan(address,address[],uint256[],bytes,uint16)", ["address", "address[]", "uint256[]", "bytes", "uint16"], [me, [debt], [repay], enc, 0])
    elif kind == "aave3":
        d = call("flashLoanSimple(address,address,uint256,bytes,uint16)", ["address", "address", "uint256", "bytes", "uint16"], [me, debt, repay, enc, 0])
    elif kind == "morpho":
        d = call("flashLoan(address,uint256,bytes)", ["address", "uint256", "bytes"], [debt, repay, encode(["address", STEP + "[]"], [debt, st])])
    else:
        zero = int(debt, 16) < int(src[3], 16)
        d = call("swap(uint256,uint256,address,bytes)", ["uint256", "uint256", "address", "bytes"], [repay if zero else 0, 0 if zero else repay, me, enc])
    outer = [(who, who, ZERO, 0, d)] + leg_steps(plan["exit"], me)
    cash = plan["exit"][-1][1] if plan["exit"] else debt
    return S_RUN + encode([STEP + "[]", "address", "uint256", "address[]"], [outer, cash, min_profit, sorted({coll, debt} - {cash})])


def why_of(e):
    """試算の取り消し → (理由コード, 儲け, 細かい理由)。NoProfit に出る額が儲け。"""
    d = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
    if d[:4] == E_NOPROFIT:
        return "profit", num(d[4:]), ""
    path = ""
    while d[:4] == E_STEP:                                   # 入れ子の「何番目の手順で落ちたか」をほどく
        i, d = decode(["uint256", "bytes"], d[4:])
        path += f"{i}."
    if path or d or "revert" in str(e).lower():
        try:
            txt = decode(["string"], d[4:])[0] if d[:4] == E_STR else d[:4].hex()
        except Exception:  # noqa: BLE001
            txt = d[:4].hex()
        # いちばん外（借りる手順）だけで落ちた＝中は全部通ったのに返せない＝換金が返済に足りない
        return "sim_revert_swap" if path == "0." else "sim_revert_protocol", None, f"{path}{txt}"[:60]
    return rpc_kind(e), None, "rpc"


def over():
    return {DRY_ADDR: {"code": RUNTIME}}


def simulate(plan, block="latest"):
    """案 1 つを本番と同じ形で動かす → (儲け（現金の通貨の量）, 理由コード, 細かい理由)。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(plan, 2 ** 200).hex(), "gas": hex(SIM_GAS)}
    try:
        rpc("eth_call", [tx, block, over()], 30)
        return None, "sim_revert_protocol", "no_revert"
    except RpcError as e:
        kind, got, txt = why_of(e)
        return got, None if kind == "profit" else kind, txt


def gas_of(plan):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + run_data(plan, 1).hex()}
    try:
        g = int(rpc("eth_estimateGas", [tx, "latest", over()], 30), 16)
        if g > 200_000:                                      # Astar のノードは state override を見積もりに使わず、空の番地への送金の 約 6 万を返す
            return g, 0
    except Exception:  # noqa: BLE001
        pass
    return GAS_FALLBACK, 1                                   # 見積もれないノードでは多めの値


# ---------- 案 ----------

def sources(state, debt, amount, used, cash, now):
    """amount 枚を貸せる相手 [[型, 番地, 手数料（1 万分率）, 組の相手の通貨]]。安い順。道で使う池からは借りない。"""
    out, q = [], []
    for kind, who, fee, holders in state["lenders"]:
        if debt in holders:
            q.append((kind, who, fee, holders[debt]))
    r = multi([(debt, sel("balanceOf(address)") + pad(x[3])) for x in q])
    state["unread"] = state.get("unread") or any(len(b) < 32 for b in r)
    out += [[k, w, f, ZERO] for (k, w, f, _), b in zip(q, r) if len(b) >= 32 and num(b) >= amount]
    if not out:
        for m in MIDS:
            for p in pools(state, debt, m, now) if m != debt else ():
                if p[0] == "v2" and p[1] not in used and p[4] >= 3 * amount:
                    out.append(["pair", p[1], p[3] // 100 + 1, m])
    return sorted(out, key=lambda x: x[2])


def exits(state, px, debt, raw, now):
    """利益（借りた通貨）を現金に替える道のうち、いちばん残る見込みのもの。もう現金なら []。無ければ None。"""
    if debt in CASH:
        return []
    best = None
    for c in CASH:
        for rt in routes(state, debt, c, now):
            y = out_of(state, px, rt, raw) * px.get(c, 0) / 10 ** state["reserves"][c]["dec"] if c in state["reserves"] else 0
            if y > 0 and (best is None or y > best[0]):
                best = (y, rt)
    return best and best[1]


def plans(state, px, cash, unit, user, now):
    """儲けの見込みが大きい順の案。(担保, 借金) の組ごとに、返済額と道を式で選ぶ。"""
    col, debt = position(state, user)
    rs, combos, out = state["reserves"], [], []
    for d, dv in debt.items():
        for c, cv in col.items():
            if not px[c] or not px[d] or not cash.get(c) or rs[c]["bonus"] <= 10000 or not rs[c]["active"] or not rs[d]["active"]:
                continue
            # 1 回に返せるのは借金の半分まで。担保と、プールに残る担保の現金でも頭を打つ
            fit = min(cv, cash[c] * 999 // 1000) * px[c] * 10 ** rs[d]["dec"] * 10000 // (10 ** rs[c]["dec"] * px[d] * rs[c]["bonus"])
            top = min(dv // 2, fit * 9999 // 10000)
            v = usd(state, px, unit, d, top)
            if v * (rs[c]["bonus"] - 10000) / 10000 > MIN_NET_USD / 2 and top > 0:
                combos.append((v * (rs[c]["bonus"] - 10000), c, d, top))
    for _, c, d, top in sorted(combos, reverse=True)[:MAX_COMBOS]:
        rts, best = routes(state, c, d, now), []
        for f in FRACTIONS if c != d else (1000,):
            rep = top * f // 1000
            got = rep * px[d] * 10 ** rs[c]["dec"] * rs[c]["bonus"] // (10 ** rs[d]["dec"] * px[c] * 10000)
            best += [(out_of(state, px, rt, got) - rep, rep, i) for i, rt in enumerate(rts) if rep]
        best.sort(key=lambda x: -x[0])
        for g, rep, i in best[:MAX_SIM]:
            src = sources(state, d, rep, {p[1] for _, _, p in rts[i]}, cash, now)
            if src and (g > 0 or (g, rep, i) == best[0]):    # 見込みが全部マイナスでも、いちばんましな 1 つは本物で確かめる
                g -= rep * src[0][2] // 10000
                out.append({"user": user, "coll": c, "debt": d, "repay": rep, "route": rts[i], "src": src[0], "guess_usd": usd(state, px, unit, d, g)})
        if not best:
            out.append({"user": user, "coll": c, "debt": d, "route": None, "guess_usd": -1e9})
    return sorted(out, key=lambda p: -p["guess_usd"])


def best_of(state, px, cash, unit, nat, gas_price, user, now, deadline):
    """→ (いちばん残る案, 理由コード, 細かい理由)。no_combo（売れる担保が無い）は、全部読めて案が 1 つも無いときだけ（12-27）。"""
    ps = plans(state, px, cash, unit, user, now)
    best, second, why, txt = None, None, "sim_negative", "no_time" if ps else "no_combo"
    if not ps and state.get("unread"):
        why, txt = "price_unreliable", "unread"
    for p in ps[:MAX_SIM * 2]:
        if time.time() > deadline:
            break
        if p["route"] is None:
            why, txt = "sim_revert_route", "no_pool"
            continue
        p["exit"] = exits(state, px, p["debt"], max(1, int(p["repay"] * 0.03)), now)
        if p["exit"] is None:
            why, txt = "sim_revert_route", "no_exit"
            continue
        got, w, t = simulate(p)
        if got is None:
            why, txt = w, t
            continue
        c = p["exit"][-1][1] if p["exit"] else p["debt"]
        p.update({"profit_raw": got, "cash": c, "profit_usd": usd(state, px, unit, c, got)})
        if best is None or p["profit_usd"] > best["profit_usd"]:
            best, second = p, best
            continue
        if second is None or p["profit_usd"] > second["profit_usd"]:
            second = p
        if best["profit_usd"] > 0 and p["profit_usd"] < best["profit_usd"] / 2:
            break                                            # 見込みの順に見ているので、半分まで落ちたら残りは試さない
    for p in (best, second):                                 # 12-27：粗利の上位 2 つを、ガス代を引いた後で比べる（引く前でも負けている 2 番は見積もらない）
        if p is None or p is second and p["profit_usd"] <= best["net_usd"]:
            break
        gas, guess = gas_of(p) if p["profit_raw"] else (GAS_FALLBACK, 1)
        cost = gas * gas_price / E18 * nat + L1_USD
        p.update({"gas": gas, "gas_guess": guess, "gas_usd": cost, "net_usd": p["profit_usd"] - cost})
        best = p if p["net_usd"] > best["net_usd"] else best
    return best, why, txt


def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


def min_profit_for(p):
    """契約に渡す最低利益：見込みの半分と、ガス代の 1.5 倍の大きい方（見込みは超えない）。"""
    gas_raw = int(p["profit_raw"] * 1.5 * p["gas_usd"] / p["profit_usd"]) + 1 if p["profit_usd"] > 0 else p["profit_raw"]
    return max(1, min(max(p["profit_raw"] // 2, gas_raw), p["profit_raw"]))


def brief(p):
    return {"user": p["user"], "coll": p["coll"], "debt": p["debt"], "repay": str(p["repay"]), "src": p["src"][0], "route": [[x[2][0], x[2][1]] for x in p["route"]],
            "profit_usd": round(p["profit_usd"], 4), "gas": p["gas"], "gas_usd": round(p["gas_usd"], 5), "net_usd": round(p["net_usd"], 4)}


# ---------- 借り手を足す・相手と見比べる ----------

def read_logs(state, res, key, frm, to, topics):
    """1 区切りのログ。断られたら幅を半分にして None。続けて読めたら幅を戻す。"""
    try:
        logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": POOL, "topics": [topics]}], 30) or []
    except Exception as e:  # noqa: BLE001
        kind = rpc_kind(e)
        fail(res, kind, key + ":" + str(e)[:120])
        if kind != "rpc_lag":
            state[key + "_chunk"], state[key + "_ok"] = max(MIN_CHUNK, state.get(key + "_chunk", LOG_CHUNK) // 2), 0
        return None
    state[key + "_ok"] = state.get(key + "_ok", 0) + 1
    if state[key + "_ok"] >= 10:
        state[key + "_chunk"], state[key + "_ok"] = min(LOG_CHUNK, state.get(key + "_chunk", LOG_CHUNK) * 2), 0
    return logs


def add(state, user):
    if user != ZERO and user not in state["known"]:
        state["known"][user] = 9.0
        state["fresh"] = (state.get("fresh") or [])[-200:] + [user]


def follow(state, res, head):
    """新しい側：借りた印で口座を足し、他人の清算で「先に見えていたか」を残す。古い側：BACK_FLOOR まで少しずつさかのぼる。"""
    tip = head - LOG_LAG
    state.setdefault("fwd", max(0, tip - 2 * LOG_CHUNK))
    state.setdefault("back", state["fwd"] - 1)
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    rs = state["reserves"]
    for _ in range(LOG_LOOPS):
        frm, to = state["fwd"], min(tip, state["fwd"] + state.get("fwd_chunk", LOG_CHUNK) - 1)
        if frm > to:
            break
        logs = read_logs(state, res, "fwd", frm, to, [T_LIQ, T_BORROW])
        if logs is None:
            break
        state["fwd"] = to + 1
        for lg in logs:
            tp = lg.get("topics") or []
            if len(tp) == 4 and tp[0] == T_BORROW:
                add(state, "0x" + tp[2][-40:])
            elif len(tp) == 4 and tp[0] == T_LIQ:
                user, blk, d = "0x" + tp[3][-40:], int(lg["blockNumber"], 16), bytes.fromhex(lg["data"][2:])
                debt, ep = "0x" + tp[2][-40:], (state.get("episodes") or {}).get(user)
                race = "unknown" if user not in state["known"] or blk <= state["first_block"] else "won_race" if ep and ep["block"] < blk else "lost_race"
                add(state, user)
                cum[race] += 1
                if race == "lost_race":
                    fail(res, "race_lost")
                state["takes"] = (state.get("takes") or [])[-19:] + [{"block": blk, "tx": lg["transactionHash"], "user": user, "by": adr(d, 2), "debt": debt,
                                                                       "repay": round(num(d) / 10 ** rs.get(debt, {"dec": 18})["dec"], 6), "race": race}]
    if state["back"] > BACK_FLOOR and time.time() > state.get("back_rest", 0):
        for _ in range(BACK_LOOPS):
            to, frm = state["back"], max(BACK_FLOOR, state["back"] - state.get("back_chunk", LOG_CHUNK) + 1)
            if to < frm:
                break
            logs = read_logs(state, res, "back", frm, to, [T_BORROW])
            if logs is None:
                if state.get("back_chunk", LOG_CHUNK) <= MIN_CHUNK:      # 12-27：遅れた提供元に断られた 1 回目は、まだ幅の記録が無い
                    state["back_rest"] = time.time() + 3600    # 古いログを断られ続けたら 1 時間休む
                break
            state["back"] = frm - 1
            for lg in logs:
                if len(lg.get("topics") or []) == 4:
                    add(state, "0x" + lg["topics"][2][-40:])
    res["log_behind"] = max(0, tip - state["fwd"] + 1)


# ---------- 1 回 ----------

def look(state, res, head, t0):
    """口座を読み、割れていれば試算して依頼を出す。"""
    known = state["known"]
    px, cash, unit, nat = load_prices(state)
    if not unit or not nat:
        fail(res, "price_unreliable", "ドルか native の値段が読めない")
        return
    names = list(known)
    hot = sorted((u for u in names if known[u] < HOT_HF), key=lambda u: known[u])[:HOT_MAX]
    at = state.get("sweep", 0) % max(1, len(names))
    todo = dict.fromkeys(hot + (state.pop("fresh", None) or []) + names[at:at + SWEEP])
    state["sweep"] = at + SWEEP if at + SWEEP < len(names) else 0
    acc = accounts(list(todo))
    for u in acc:                                            # 12-27：読めなかった人は前の値のまま（健全とも、終わったともみなさない）
        known[u] = round(min(acc[u][0], 9.0), 5) if acc[u][1] / unit >= MIN_DEBT_USD else 9.0
    near = sorted((h, u) for u, (h, d) in acc.items() if h >= 1 and d / unit >= 5)[:8]
    if near:
        state["nearest"] = [{"user": u, "hf": round(h, 5), "debt_usd": round(acc[u][1] / unit, 2)} for h, u in near]
    bad = {u: x for u, x in acc.items() if x[0] < 1 and x[1] / unit >= MIN_DEBT_USD}
    eps, skip = state.setdefault("episodes", {}), state.setdefault("skip", {})
    for u in [u for u in eps if u in acc and u not in bad and "gone" not in eps[u]]:
        eps[u]["gone"] = head
    for u in [u for u in eps if head - eps[u].get("gone", head) > 5000]:
        eps.pop(u)
    for u in [u for u in skip if skip[u] < t0]:
        skip.pop(u)
    res.update({"unhealthy": len(bad), "read": len(todo), "native_usd": nat})
    order = [u for u in sorted(bad, key=lambda u: -bad[u][1]) if u not in skip]
    if not order:
        fail(res, "no_opportunity")
        return
    gas_price, pos = int(rpc("eth_gasPrice", []), 16), 0
    if gas_price <= 0:                                       # 12-27：ガス単価 0 は読めていないのと同じ。費用 0 のまま黒字にも依頼にもしない
        fail(res, "price_unreliable", "ガス単価が 0")
        return
    for u in order[:MAX_USERS]:
        if time.time() - t0 > STEP_SEC:
            res["budget_cut"] = 1
            break
        p, why, txt = best_of(state, px, cash, unit, nat, gas_price, u, t0, t0 + STEP_SEC + 8)
        if p is None or p["net_usd"] < MIN_NET_USD:
            skip[u] = t0 + SKIP_SEC
            if p is None and txt == "no_time":               # 12-27：案はあるのに試す前に時間切れ。「無い」とも「赤字」とも数えない
                res["budget_cut"] = 1
            else:
                fail(res, "no_opportunity" if txt == "no_combo" and p is None else why if p is None else "sim_negative" if p["net_usd"] <= 0 else "dust_skipped")
            if p is None and txt != "no_combo":
                res["revert_detail"] = (res.get("revert_detail") or [])[-4:] + [f"{u[:10]} {txt}"]
            if p and (not res.get("candidate") or p["net_usd"] > res["candidate"]["net_usd"]):
                res["candidate"] = brief(p)
            if txt == "no_combo":                            # 売れる担保が無い口座（貸し倒れ）は長く休む
                skip[u] = t0 + 6 * 3600
            continue
        res["opportunities"] += 1
        pos += 1
        res["candidate"] = brief(p) if not res.get("candidate") or p["net_usd"] > res["candidate"]["net_usd"] else res["candidate"]
        ep = eps.get(u) if u in eps and "gone" not in eps[u] else None
        # 同じ機会は、儲けが 1 割以上増えるか RESEND_SEC たつまで出し直さない。出し直しは合わせて ASK_MAX 回まで（重なるとリバートのガス代になる）
        if ep is None or ep.get("n", 1) < ASK_MAX and (p["net_usd"] > 1.1 * ep["net_usd"] or t0 - ep["t"] >= RESEND_SEC):
            me = executor()
            if me:                                           # 共有の契約がまだ無い間は、プラスを数えるだけで依頼は出さない
                res.setdefault("intents", []).append({"chain": CHAIN, "why": f"{MARKET} の清算 {u[:10]} 純益 {p['net_usd']:.3f} ドル",
                                                      "data": "0x" + run_data(p, min_profit_for(p), me).hex()})
            if ep:
                ep.update({"t": t0, "net_usd": p["net_usd"], "n": ep.get("n", 1) + 1})
        if ep is None:                                       # 続いている同じ機会は 1 回だけ数える
            eps[u] = {"block": head, "t": t0, "net_usd": p["net_usd"]}
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + p["net_usd"], 4)
    res["sim_positive_now"] = pos


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    state.setdefault("first_block", head)
    if "known" not in state:
        state["known"] = {"0x" + SEEDS[i:i + 40]: 9.0 for i in range(0, len(SEEDS), 40)}
    try:
        load_market(state, t0)
    except ValueError as e:
        fail(res, "market_config_bad", e)
        res["errors"] += 1
        return
    if state["paused"]:
        fail(res, "market_paused")
    else:
        look(state, res, head, t0)
    if not res.get("intents"):
        follow(state, res, head)
    res.update({"head": head, "known": len(state["known"]), "hot": sum(h < HOT_HF for h in state["known"].values()), "nearest": state.get("nearest"),
                "race_cum": state.get("race_cum"), "last_takes": (state.get("takes") or [])[-5:], "scan": {k: state.get(k) for k in ("fwd", "back", "back_chunk")},
                "sec": round(time.time() - t0, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。
# tests/ のテストが、ソースをコンパイルし直した結果と一致することを確かめる。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"
