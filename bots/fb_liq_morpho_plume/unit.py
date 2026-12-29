"""fb_liq_morpho_plume：Plume の Morpho（0x42b18785…0bb5）の清算を、元手なし・同じ取引の中で担保を売って返す形で試算する paper の単位。

純益は paper（試算）だけ。本番の送信はまだ 1 回も無い。作り手：builder-pc（2026-12-23）。この単位は鍵を持たず送信もしない。土台は bots/fb_liq_morpho_flr（写し。import はしない）。
まねた相手（公開 RPC の受領書で確認。notes/earners/2026-12-23-plume-morpho-liquidation.md）：
  契約 0x1d9c569a6e3f28a72a6522821fe0127240d15441：0x1f2f9ba9e565b3ef873872bf78a5c0988df8a880d937163132a8b913be31df60（返済 20.00 pUSD。担保の WPLUME をプール 0x05acf221 で売り、残り +3.346824 pUSD）
  契約 0xdf6d80d107cec542076555dc48aff45dc2818f47：0xa549f72f1581f3f334a85fc628ebaf71edde2bfcac3b6248d6a17884a3eb1594（返済 10.09。残りを native で +137.18 PLUME）
  契約 0x35dcb3d085156620d063ee773f868ea9877a26cc：0xf9482fc02dd69f54fe822ce0540e0f19912a80246ec75047599bd92a863211f6（返済 12.65。nALPHA を発行元 0x9bb98100 の instantRedeem で pUSD に替える。残り +0.313787 pUSD）
  契約 0xe6ce05adec6f865b7f392e6796d2a929ea57f438：0x3cf5766dc25ced74e7bea100fa9d51f04d63958972390516af16a703d368155e（返済 3.11。nTBILL を発行元 0xd26367e2 で替える。残り +0.077046 pUSD）
再現（12-23、この契約のコードを仮の番地に置き、相手の 1 つ前のブロックの状態で、相手と同じ返済の eth_call。利益は WPLUME をその時のプールの値段でドルにした）：
  0x1f2f9ba9 → 3.67 ドル、0xa549f72f → 1.10 ドル（相手 約 1.11 ドル）、0x3cf5766d → 0.077 ドル（相手 0.077）。0xf9482fc0 は 1 つ前では健全（同じブロックで割れた）。
  間引いた 50 件（2026-11 末〜12-21、返済 1.5 pUSD 以上）：WPLUME の 30 件は、3,000 pUSD の 1 件を除いて売って残りが出る（ガス前 0.02〜11.5 ドル、多くは 0.1〜0.6 ドル）。
  nALPHA・nTBILL の 20 件は 6 件が黒字（0.05〜0.27 ドル）、11 件は 1 つ前では健全、3 件は発行元の現金が足りず取り消し。
見込みは小さい：WPLUME の借金は実質 1 人（0xd6a94381、8,131 pUSD）で、新しい借り入れはほとんど無い。黒字で残るのは値下がりの日でも数秒〜30 秒ほどが多く、30 秒ごとの見張りでは一部しか届かない。
12-24 に足した市場 0x7a96549c（nALPHA 担保・86%。前は見ていなかった）：借金 171,705 pUSD。過去の清算 549 件（まねる相手は同じ形の 0x35dcb3d0。この市場の取り手は notes/fb/2026-12-24-0755-plume-missed-market.md）。
  いまのブロックで担保だけを減らして割れた形を作り、この契約の eth_call を流すと 1 回 約 742・340・263 ドル（借金 129,443・16,946・11,683 の人。未実現）。
  担保の値段は年 約 10%、利息は年 約 7〜8% で、いまは線から遠ざかる。使用率が 90% を超えて利息が跳ねると近づく（直近 46〜95 日は利息が年 12〜14%）。
健全度は、市場の前の更新からの利息を足して見る（notes/fb/2026-12-22-2345-morpho-interest.md）。
割り込み（サンドイッチ・フロントラン）はしない。自己完結（他の bot を import しない）。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_morpho_plume"
CHAIN = "plume-mainnet"                                    # 中継のチェーン名
RELAY = "http://127.0.0.1:8545/paper/plume-mainnet"

MORPHO = "0x42b18785ce0aed7bf7ca43a39471ed4c0a3e0bb5"
PUSD = "0xdddd73f5df1f0dc31373357beac77545dc5a6f3f"
WPLUME = "0xea237441c92cae6fc17caaf9a7acb3f953be4bd1"
NALPHA = "0x593ccca4c4bf58b7526a4c164ceef4003c6388db"
NTBILL = "0xe72fe64840f4ef80e3ec73a1c749491b5c938cb9"
DECIMALS = {PUSD: 6}                                       # 借入の通貨
PRICE_POOL = "0x05acf22149bb67a682e652674b6901f02cb57731"  # pUSD/WPLUME（token0 = pUSD。Algebra 型：globalState と algebraSwapCallback）。相手が売ったプール。ドル換算にも使う
# 利益の pUSD は送る係の「換金できるお金」の表に無いので、同じ取引の中で WPLUME（ラップした native）に替えてから受け取る（相手 0xdf6d80d1 も残りを native で持つ）
EXIT = (PRICE_POOL, 0, WPLUME)
# 担保 → 借入の通貨の道 [(相手の契約, 種類, 受け取る通貨)]。種類 0 = 集中流動性のプール、4 = Nest の発行元で現金に替える（instantRedeem。手数料 0.15%）
PATHS = {
    WPLUME: ((PRICE_POOL, 0, PUSD),),
    NALPHA: (("0x9bb98100f20d8ab02dd5b2995237c099ed99f4f0", 4, PUSD),),
    NTBILL: (("0xd26367e2a6da822b26ea9fde1167ca221534baed", 4, PUSD),),
}
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
# 全期間の Borrow の印 125,107 + 26,560 件から借り手を集め、position() の借金の合計が市場の合計と一致する（取りこぼし 0）ことを確かめた。そのうち借金 1.5 pUSD 以上の人
SEEDS = {
    "0x785c9611983be32f4f7b1d1b46351cafba708e7640abad97cf4da63161ab0743": (
        "0xd6a9438156a97dac217812e5db6e0df79fc2714d",
    ),
    "0xe70dd0172a62a91b8e9d67bf4815a2f72120b7f92dacac5448c2f075cd6f1079": (
        "0x173355414220bb0529809c6a7639ae0b8c099feb",
        "0x26de3b22b8ac7a45f75efbb678a9b060774b0ba0",
        "0x3b0547002e64995c7d263ece1013a1ea992cc6b5",
        "0x4319a9b67f68473770a35b138ed65d20c16cc3d3",
        "0x4df2b7e10d336e2a8e84e98f06e6fad8591ab97d",
        "0x503a990f3b7c5bf70d52d2f5e2416ca6e9a76ba0",
        "0x5318c1852cb487d94169cc6cbf58b16fd1de0428",
        "0x535b158734acd94149d788c888a38ccda962ca43",
        "0x5c116a9c14dccf1b1b271394a89baf4d76c04222",
        "0x6083859b40cea1a98682a50296c6b647b21a9e2b",
        "0x60cb3a0173aba6bfbd4c5b6d182529af101fed9e",
        "0x67051c055909c0e315603c25b91d404a8063e690",
        "0x6bf3f879540245a285975d058c42387da173e67e",
        "0x6c568b173c88421d7a888049e8bb7b076f8d2265",
        "0x6e910eba4ecb511a2033f0b2b9daa57afefb69e7",
        "0x7029eca4110f6b1c700e38b9afcb8bdf7eb073ee",
        "0x70ce9cba2211b4d270e1d89c141ea3b705771bef",
        "0x77059a202bffa20847f924bac7c94fb386247147",
        "0x78eccb7273f6ea5ccb138272deb47281489d8302",
        "0x796fc163c70ff4f417a3506894c63837a90c3ac4",
        "0x8ac24157356dbabb0e184d37520eaa09a238c5e4",
        "0x8bf21fe92a13e5b7ce2073b955ecb8e832b783de",
        "0x8ffa83e5414e6f81b3814ddd919926588d40df67",
        "0x9b6b68094b3b28093cc306b2aef3917038789406",
        "0x9c92c1ef6606396b8de0d0620a4dd37f7c0a7527",
        "0x9d0cbdc023b5d3499ac3680801d31b587a53b2c3",
        "0xa948904104348b00e85e779c365d922dedf65df0",
        "0xb065b14d260e445dee644bc9ae8a008b6542ca1b",
        "0xb9ceca639675cfdd216a2461d0bef4aff3b4825d",
        "0xbff4d62fb8045813568c287628a8f5cae68aa0b7",
        "0xc33f87697ef41e0e95e7a55d1ec8180f04088578",
        "0xce10c23561dce134ae20b32f8166a131c741f463",
        "0xd0821ff1692431f2e6bf2c23da7b068e33389423",
        "0xd50377af63db4060ddfb3f4c286f18db1ae60e93",
        "0xd628c79a538452949d0eb0e6dff6834b91055b4b",
        "0xe3648f28d5b7f965be89e6b92fbb1634a78b6ea7",
        "0xe3a2a53e6bc71bc5ec34313b5aa783f4733bc419",
        "0xe53085d26544daf3ba8f66b2d1b108e285cc51f9",
        "0xeb285b90410373544be8b5abd517bbf8520c13fe",
        "0xf8f15c037746e38c3508d3343d094d6ff6dbf773",
        "0xfd705f070d21fd3a55fdc58289a3046dfa0e2fa4",
        "0xfd9ca9e6bd8dd7b1a2bf2e464696e8061c639290",
    ),
    "0xcf3bb7b9935f60d79da7b7bc6405328e6f990b6894895f1df7acfb4c82bc4c5a": (
        "0x00d11548b375b757c2faf9fa43affb31ee53e49c",
        "0x068748648de1aff79f8045a3e0b74b6f227f5837",
        "0x08525d00ab133721eaa4259c7285fb1a98ecd8c8",
        "0x0beece393204842971fea699d3ccf87a984d0c74",
        "0x109934dabdd6cee21e57464092b49448f5f0826b",
        "0x13c5dc21be92d96c69b154eb1beb24dd8fe8d15c",
        "0x21554f917cf9fd887aefe8702c5d7b1625d5c5f4",
        "0x2584d326d3a0d3d47565af66b799cf8d71d17daf",
        "0x29fb076ba52cc8b2b12618198218d640864b7f0d",
        "0x2f225f8a538e7fd613e8ba79dcddc7d1422aed1c",
        "0x423496e6fc7920d4a4dcd5a63b81976e413bf11a",
        "0x46e9160598fdc4901c2a48c144a89cbfad50ef0f",
        "0x5904783234889e691259a03e04704bcad2560e66",
        "0x61c4bbf63623f5a71ecd84f5badaa5da6b7d1922",
        "0x77059a202bffa20847f924bac7c94fb386247147",
        "0x79f6e9595f4aa1ee17347d4b62c89181dc814bfd",
        "0x7bd82dccc584e2d5f7bbaf59d0e8e6c727910d78",
        "0x810fd51a53c6d865d885e7c6556c815e1787baf4",
        "0x823f50af7b3cd924a7f78fa6adc7ec7ae8c1b4c4",
        "0x84e2bb2c2c40a918197c2659ac460eea8ab89724",
        "0x8aaff2acd763196c650610b2389434e5efb036d9",
        "0x929cd0b5b03df44200a2f77291b886ae40cb9c63",
        "0xa58bd7878e58c8047a32265ee43db521b85ec4db",
        "0xa8a787877d66b559e207c804e09594059d1df270",
        "0xaaa5f23db6d8839f844d5900d2012ae62369f048",
        "0xad510c7675aa3caa99e498e41763d5a2be024ecb",
        "0xae4b11a47abd8249e9766d723be6f10de514d54c",
        "0xb312665792d45a3884e605e8b7626ad5b09d66a1",
        "0xb5e3eeace403c6564b8dec1c3e99410ee890d4a5",
        "0xbd804fb122c95158f3c5f653de33c65f2bdbaa29",
        "0xc8cf09777866522011df9f76c8ca34ca96749608",
        "0xd6d11e1a197bc3472d3933fc633d741206ddcf35",
        "0xd8d3cff5e864731f1e3ede1186b61454b0fef028",
        "0xdfe6bd4e20b23276d0a6f988c4db482edade6e61",
        "0xe9c3ba9c7009a82d78e081543461c88d4e7bd1c3",
        "0xeec754cd14ac0a1e4c8d550d1e94c3f166691f46",
        "0xefa848558b4db6159bf88a8bf7b68cce24c11d7a",
        "0xfc05c068187e230802114cc082765354c349c0b6",
        "0xfcb513588617256285cb6a863230cafae78dc680",
        "0xfe35624159f8c9cf3a94095ac186523c244475b5",
    ),
    # 12-24 稼ぎ手：抜けていた市場（nALPHA 担保・86%）。作られた市場の一覧（CreateMarket）と突き合わせて見つけた。借金 171,705 pUSD で、上の 3 つの合計の 約 19 倍。
    # 全期間の Borrow から 23,449 人、借金の合計が市場の合計と一致（取りこぼし 0）。そのうち借金 1.5 pUSD 以上の 228 人
    "0x7a96549cae736c913d12c78ee4c155c2d2f874031fce5acdd07bdbf23d7644c7": (
        "0x0026543aa15b4e569c1d9fd9398faa6d789cde65",
        "0x0042c7d5574a93c7929413a15e61b391c76e5577",
        "0x018923cf7bec398d51d90d41decba688bb89508b",
        "0x03d41527bf8d7ea4d7e2a1e57463026447c2f4d9",
        "0x05d41274057a0ed09e4b65f8ba8fe3d452932925",
        "0x06b090f3714d8a62086f9afc689ce843f3fe858a",
        "0x06b9421f67bd1d010788bce32ce65182a36b9e9e",
        "0x0788ae794b15958cf75cd7fb471b7116ebb443d9",
        "0x09370e3196ace56525ca6ca414ff5e3f55ba54cc",
        "0x0b64277b46002f7789879858577d1dffff8f1f99",
        "0x0c37e00addeca4c47b2088dcff8b83502d0a975e",
        "0x0dd2ed53e36a6736a988fc63efe7e0f4ddce25a1",
        "0x0f49047b5f14dfa9492e89d0c8f1381b528cc9be",
        "0x0fea1758b2e66ff01dd34dfd244b15a87b6c97ce",
        "0x1063912c9fe5ee878f58e231191bdd655c2d980c",
        "0x1132ff1fc18b8e30c05dfc7bf00d36417ffba4ef",
        "0x1567029cbe430e21475b03b3d58231d3c624d2c4",
        "0x15b79985c6da13c234aa2db02561639517465dea",
        "0x197da6348ec7542c3b349292da0a088f6d3dff80",
        "0x1b393a7b263dba1fac38ade4b69768e67aa875c4",
        "0x1e399d937cce0b52a22cbfd11190a2a2c8ee3f8c",
        "0x1e9d50c65d6377d46179726332627f0bc0e2fbca",
        "0x1ffc958bc75d6a7d7fc673f8de6bc3a580d1522e",
        "0x203e3d269d377b3af02cc9844e72c7afdd429c97",
        "0x20f5f056c440cc262ca76cd0f23002974f3be0b7",
        "0x21f57e91266b7dbf0c4972d0d681488734dcd840",
        "0x2381a4d63fccb0f8f22e646681fc0defc63a839b",
        "0x23885f54a9dc7ffddde1fd0022a214fd7e8ccf9c",
        "0x2459f023a8eab4e430037ff7bafd5f427b35ad2c",
        "0x24e0359708b11991ccf93671e5f1e25ae9920462",
        "0x25a494fe26206d136d0fe6919e46c1e108badaf0",
        "0x2633db70412687bbd773da7be3f0b398a9605848",
        "0x27b23da0f235d1cd5ab7c8e92751158fa17a40cd",
        "0x28487b2104925ab645ce6ad651545acc5042e1c3",
        "0x28c0b3642930c1448594d4b97056efb78ab15643",
        "0x2946f4d798b6addee6214552de62fa56eced5408",
        "0x29650680af0980fa429fd78f59ec32d512ef023a",
        "0x2b2795dce4c690dea71b4e840655682bc2878d34",
        "0x2d172c8e153acf012e4af151f24b08e32ab3d5fa",
        "0x2e3bfb7f724cb0c9b8bf32dd20dc96eed0da8206",
        "0x2ee1b0c2a7db6801ba1c4ad4cdf603e6a1d7cef4",
        "0x2ef909b1005641423b365de4fb38a4823c230d13",
        "0x2f4ffebd54827788b6932000682d41035bf52b6f",
        "0x3142575eb8239fe47f6f007da7eee06647167061",
        "0x3207e324a34a79fe5a68a61d0f78a37621007533",
        "0x3325ca8f3f3ef5f3c40a5158d30c9672130d5069",
        "0x352486d7786856f6304383704eff87b0d1fb9384",
        "0x3545261d54f9a4b16c3211c12b13d8e7d4460e32",
        "0x35d2e6b016654eb855b81ebe9520e07f874e8fe0",
        "0x365dc448e69ad32671426627a26bb4d5ed28de3f",
        "0x3889e903ac79adf0e9c0a75be64852d8bc1fe92c",
        "0x3972d5fd96c69b9e5fdfcb459d48adcf22506392",
        "0x3b5b246d0170fa26361b0617d998e13b47997864",
        "0x3bb5f55a7c4675185f69a0c02897a15c74f34ea9",
        "0x3d504c7da62d48ba8dc88dd86e7905601fa2effd",
        "0x3ea0c588eb5d204ddbeb3e59fdaec17490acc5e7",
        "0x40de3299bd8a10d8ac3f32c1a55de40640cf9b75",
        "0x41f219c81722f3d2244f6f381e725e1f4875e796",
        "0x4231be547904b34fb104b10da28f60a413094bdb",
        "0x423496e6fc7920d4a4dcd5a63b81976e413bf11a",
        "0x42392e46a5ef600d36782f69edd02d4e41d45e3d",
        "0x425eadb34e3794acad5a9acc013d15594a44de07",
        "0x427d1d9139155a973db1468eda8688e8c51a032c",
        "0x4504da8a3457d5a5b253645b537bbad561154b43",
        "0x48660cdfdb8a02e5d961e347aa45eba2c4c763cc",
        "0x498e0564c9f551a4e58ea7d78778735b4cc9c1f6",
        "0x49996d1142958b5c861d9d4f13e5317c449f1def",
        "0x49c8bd6c7a9093926186e174c34518b219d4e909",
        "0x4aaad8436f2e14a51f7c5a024ae6162f1f501ea4",
        "0x4c9aa39fde4d8bb7ce5eda04bf3eb09e722acba4",
        "0x4d424ba70f1db14b103353d50df410c44966f657",
        "0x4d4e64cf8fe289664d4afe1115725b3fb3e53199",
        "0x4dfacbc69ae32208aeb1048a9bfb414d52d469ca",
        "0x4f0c91c28070e1fa8f0e14c2c558d8667ae74e25",
        "0x4f6b5e278fe62bd012d2b349b998061ff90ae684",
        "0x4fe0683696b5e952c982f4b9493afcd1176abd10",
        "0x508f4ef6e40753f3f291079cbc7f635f08d2b55b",
        "0x5839eaaadbe168d18ea3907ad9f5627e8428f2c4",
        "0x58542a9715b4514569e4276b700e360851dafed1",
        "0x5945333eb12bbf3314532fce17b85b94fd2c5983",
        "0x596f47fb51babd16f3e6f3f06b7c096b1afb6f38",
        "0x59e05f5edb076b09f2e9060e8ee906ff22d28657",
        "0x5a577c20bb0dc93bd97fc1ca15a4101ef7da3f21",
        "0x5b5899d59abffe6ea007fea1ee0ae41f70a024c0",
        "0x5ba5e30b05aa61cc6114292c1abaf9929d591965",
        "0x5d591090591399ade1a488ff2f3e73a15ea24a4d",
        "0x5ef1c4fb1f1bf45e5ad77a0e78d30874241f2049",
        "0x61b1581cf97107266d8f53106859898e6121dc3a",
        "0x61c4bbf63623f5a71ecd84f5badaa5da6b7d1922",
        "0x625ff4abba2470ef705b07d6c8165ec7fde7db01",
        "0x6390e556da9f5957c5f948729660eac2e792b12f",
        "0x65e55af16a66fd205c9c1eea12fac92511e5d9a3",
        "0x662a6c961a9aa15f3572cea5e22e3fc7ac8f5638",
        "0x66c30dd6f294b4b0c68013661feb6af8a16953b8",
        "0x6838f3bd1d8757559870bc81a11d6931450e906b",
        "0x68c4a71eb55c22cb37f7faef389dd7b094214eae",
        "0x6a3904c0ac7d4ee1a80e4993bb712714c61ae149",
        "0x6aace09b6d7ce67416d4867750725b88cee48028",
        "0x6b242dda99709b7818bc0855be84414861057f0d",
        "0x6f085da4250931bbc77f2307bc06ed27b2810006",
        "0x6f9e905a65ba7c91b862cc65648c96863f1e81c0",
        "0x7029eca4110f6b1c700e38b9afcb8bdf7eb073ee",
        "0x74a7a1eec3b6f6d039f32eb8b6fbfcc0359beaee",
        "0x7979562972996ca4ccca1776218b6374d1b7065e",
        "0x798aee219d71e9010432aabe9c7d53d54009c8a3",
        "0x79febc73a9e6e6307676a8a2685344e6383b2dc0",
        "0x7ada054bcc7e5e5e7bd4385e619074255c3160e5",
        "0x7b096f53a911b9a9ebdadf2380c6012ceaa0acfc",
        "0x7c4b7c74fc51fb683881cd16dc137dd370d165d7",
        "0x7e252184f9a6159912cfcc5cc84256762048498f",
        "0x8099f3aae9957904149431e035186cdcd78e5a1c",
        "0x812e079b3eab6c1a0701f0af1e9c92725dc394e0",
        "0x8156644b4740c87e1c4f2980c2f405f979adba61",
        "0x816e417d9b7fa58ca28b606504cc4677020f9fcd",
        "0x81f03d513b2b5bb14d324cb9479b5b35c933a398",
        "0x823f50af7b3cd924a7f78fa6adc7ec7ae8c1b4c4",
        "0x84c522e92bd2b4cf16d6768255b5e35e1a6cf0ee",
        "0x864519dfaa3f0c6b52fa8bca02c5bf64cc0ed76b",
        "0x86527921274e237b2cc73477027418d8fcb2cb54",
        "0x88fb689146b3c635b0621ad67f9bb9a7ea8becc9",
        "0x890a476c05baf126603daff5f578b39dbd67bb23",
        "0x8a9d390803cba3bc1294d38b6d62495a3a112b69",
        "0x8ba896d461dfb36efce9c889d697032df296cf7d",
        "0x8cd1acc2816d415a2d6c5938a6d7ec8b4023add7",
        "0x8df14160e71d98b178200f26913a7413f10142fc",
        "0x8ed180c567916afd09ab7b9c54e7ba576a4976be",
        "0x8fbcc6c4aca42d561dcea160e66e8c773b59596e",
        "0x9406315a3c334e5136f622e2e9ce0056a43740a0",
        "0x9502b418e04eb7be82b851a7dc39238b3e504e32",
        "0x95d24a01be24ad882face701e41ee51f125daa60",
        "0x96886fb915b845631f491ce74872f01814bd6e57",
        "0x98892c30f1855e031d0cb58dfd166440a8648147",
        "0x98b910b6ea1cd01ccc7d1e98c46ed735fdc09821",
        "0x99020692bd7c0a1a1f271b57541f07ccc4c16d2e",
        "0x99855b6091df7e4d35fc5ae4aefcd469f9ecb769",
        "0x9a608d9f416518b5f11acf3dc5594c90d6998e2c",
        "0x9a8b92de12d95a8d0dd84f829d6e21eca0ab9583",
        "0x9bbce2aac0a98b8e4ffcb0ae3d96a723624e0bb6",
        "0x9fa54c72beedd33eaf5232b88c3c2a70af982bc3",
        "0xa072fb8fb0f8efb7357d80e6d4e82b6eda9974db",
        "0xa19f361c809cbc391d067d3043c71298737bcc5b",
        "0xa222b652f39bc6fbabc4db6f55c31419628f0c22",
        "0xa2dff5378ec7dd60fda1fe6b77f554a5829cc38b",
        "0xa4b00e932f576af7031568964c8008d09c94f0ab",
        "0xa4ca8b0b9e37f41a1fce199851f34feb851150b0",
        "0xa5707a093bc555211f70c9b34f0fbf66450caf83",
        "0xa58bd7878e58c8047a32265ee43db521b85ec4db",
        "0xa683d0fccdf082da42f1b257100635953bb06a65",
        "0xa700d0074b3caf11469cee188f495cc494e9347e",
        "0xa7e68a71b05922db9b30ff858e5755538e7f9136",
        "0xa8adc0a00ca052eaa0cc24cfc45306baec5eba89",
        "0xa9132d645f9362296f49ca9d6a073d80bb92a5d2",
        "0xa9389b94805a2c9f2040ab454e4b1b94782bcc99",
        "0xac7e3eba90527a610981e204740bddb81d63ac22",
        "0xad49baf45923e40d5a22db539cd5c062263d6def",
        "0xae4b11a47abd8249e9766d723be6f10de514d54c",
        "0xaf1d37f3e2bfcf454cb063a6e406c456346be87a",
        "0xb351a0a1173d66966d72d65038ac9d34316a6415",
        "0xb38de3ab2c0041c108eedd147001f68796c28ae2",
        "0xb4fd729d6a8b87cf06ccbbbc99d9f937a73b6712",
        "0xb6a03e8942fa78873ea7e94c38e9fa8fd1e63b4b",
        "0xb782396dbbdf9f037e48dd1000de9bef1dcd36f8",
        "0xb7b6b588e1562f8cae501681678dcd3a40ccf7e2",
        "0xb7d61b5dda231d05d0fe6654aa9be94ebd547ce0",
        "0xb811a6cbd5826f4bef2a3bea70f38c89cffc6aa3",
        "0xb905f9ff6ff58fe5d056c137ca6b6b19de425518",
        "0xbb4c44cd1cd582c4a3dbb60c956e96f903f6a7ff",
        "0xbb95086948514d8b3906519e539896c153bd1ce3",
        "0xbdaf5f1fbfe04717c5f639311ffa942d96e0dccd",
        "0xbe837ff72f22ee92931b87db449dca9ca7432906",
        "0xbede3d4affed615d5280d5f0e7912edfc357af83",
        "0xbf3b2afcca202b0a8fe6e6a9d70e3934de8fa83b",
        "0xbfd651fa5b629297f12fb416cbb818dbe6fa0dcf",
        "0xc2c5fa25bfb5b4ae8b6b37079bf48e363b308e75",
        "0xc3a53920f023e9d78e3a99637e636f5be3ca6cc0",
        "0xc533a62a8f201faf765784657757203067cb4253",
        "0xc5b75321af555a553d1d508ae8ec5e0cc8ec385c",
        "0xc77b208fe17b7d0a679e38e4530b2b5d2bd61898",
        "0xc872c31cd6ff75f08207d39515940a460f6c1b1a",
        "0xc8b4528ec9bbd20ae81a3eb324aae7d32d6fb0c1",
        "0xca3c211b75b050030477a0c6f27ec8190dce3e12",
        "0xcbacc1f1162e746abfd9994323fec25bd98a3102",
        "0xcc5066ceb1da6514cdd20be4079459fadcbf3f62",
        "0xcd755eec287672a0c530fac768cd5313ec07d067",
        "0xce055bd8fff65886267fd9afbfaef37da9ecd2e9",
        "0xce32a90cdc4735149d46d98fbb4ea3f29ec8724f",
        "0xcef915ec8e04f602d25cd6e30050d66ee8ac0d09",
        "0xd0b95240c92fef5815fb2770c778704d4712aed2",
        "0xd1771dbd4df7752a3047c62b2fb32541d549d3ff",
        "0xd2fcbd1553bdd6f0af9e980d35b1a249b2b0188f",
        "0xd3b34dd52ca4c7c33d278208f8391c4fba887e00",
        "0xd3df7d623670fa60aa63f97c877c9af6bd176ca0",
        "0xd4597b22f928f837eef80d7919b27a4ec7cc0705",
        "0xd4f880f7f05230c59dd9959cc69d6df8dcc9bb41",
        "0xd50c49c23be0ddafa17e9a24a10fca834d6a569c",
        "0xd53846ede0f0e0fdc7cf4428c6f19da0cfe1ce88",
        "0xd5aa00c371572b0fe7e5b60dc945c3f055211030",
        "0xd5fbc14f5eb35486627627cc1d4c2657429e23e9",
        "0xd659455470de6f95d9c562a8d6c0d2e3ecb6f218",
        "0xd8d3cff5e864731f1e3ede1186b61454b0fef028",
        "0xd942fadab3fedbec4650497982ac15d594c46ec7",
        "0xd94d849cf023724d708e3ebf571e2d4065a4ac73",
        "0xd9f40fa5d2efa34d28b076cdf099a7c755121153",
        "0xdb77d93a976081cd2c97914b72d27f9b053c843f",
        "0xdc0a3174a83f73df6b0ae931be1167eb6059f251",
        "0xdce5ee05fe710b6f18bc3541d0f3079ba6a2e7b0",
        "0xdfd24c2668bf6bca35b8697f066f4c84a403ae86",
        "0xe01a27f04f60828fd99c3720e9f943d06289e1e7",
        "0xe02109890ba9254caafc40fc59e8fcf7991aebd3",
        "0xe05fb2b4de323e3a2e72ec6781a1224ec9a7cbaa",
        "0xe5a43bf9ab2e494c6c95a0b821ed6b58cb67a890",
        "0xe619be3d89bbe3959eb26efc995ea2074929a9f0",
        "0xe76d4f0b98755b704053940cb035ce0a1ad36160",
        "0xebe3c3aefe9d2cd6963ba8c0a21f376b78094ce3",
        "0xece697c9cc7324059e895d379ef280b344896274",
        "0xef41421593f0211154665670ffb925c63243c3c6",
        "0xef939da66a710a86110a895c0c45df96c774146f",
        "0xf01057a583e1e5939ebfa7805380f1f412e88d7c",
        "0xf161303ce915f6c60255aaa7f418dafc53b0f4ae",
        "0xf1d9236cf239c58384405cd79ba8775a242b420d",
        "0xf257099a47d5f68a6ec62280ab543c2011f3989b",
        "0xf498fa9d68d20dc6975dafedce7c3650b051b8b3",
        "0xf4bc5d8a1c336b804ee3ec4c1a2a3e1c0dafeb17",
        "0xf6a32f7cc5c85e3f620bda0f09221e01fd8eb765",
        "0xf754198ce40dfc6b532db9637d9c757d0298bb78",
        "0xfaa4552d93aa4c3ea13422055a8088354af2531c",
        "0xfafe51d643304f9aea90314995c31a880ccf2cff",
        "0xff351dce2d8b81d141735c16ecf261f5187e33cd",
    ),
}
SEEDED_TO = 114216127       # ここまでの Borrow は全部読んである（公開 RPC、12-23）。単位はここから先を読む

DRY_ADDR = "0x00000000000000000000000000000000000fb0e2"    # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
ZERO = "0x" + "0" * 40
E18, E36 = 10 ** 18, 10 ** 36
MIN_NET_USD = 0.03             # ガスは 1 回 約 0.007 ドル
MIN_DEBT_USD = 1.5             # これより小さい借金は見張らない（塵。預かり証の市場の残りは返済の 2.5% なので、2 ドルで約 0.05 ドル）
NEAR_HF = 1.0005               # これ未満の借り手が居る間は、1 回の中で 1 秒ごとに読み直す
NEAR_SEC, NEAR_GAP = 24, 1.0
SIM_GAS, GAS_FALLBACK = 5_000_000, 2_000_000     # 1 通り分の上限・見積もれないとき（12-23 の再現は 120 万〜176 万ガス）
PX_MIN, PX_MAX = 0.0005, 0.2  # PLUME の値段（12-23 は約 0.008 ドル）がこの外なら読み違いとして数えない
REPLAY_MAX = 3                 # 1 回に再現する他人の清算の数
RESEND_SEC = 300               # 12-27：同じ借り手・同じ状況の依頼は、この秒数は出し直さない（前は同じ依頼を 30 秒ごとに毎回出していた）
SIM_BATCH = 6                  # 1 回の eth_call でまとめて試す数
BLOCK = ["latest"]             # 読むブロック。replay の間だけ過去にする
LOG_CHUNK, MIN_CHUNK, LOG_LAG, FWD_CHUNKS = 10_000, 100, 3, 8
SCAN_EVERY_SEC = 60
MC_CHUNK = 200
# 売り場が浅い（12-23 に pUSD は 277 だけ）ので、借金のこの分の 1 だけ返す形を細かく試す。相手も 8,000 pUSD の借金を 1 回 5〜30 pUSD ずつ返している
SIZE_DIVS = (2, 4, 8, 16, 32, 64, 128, 256, 512, 1024, 2048, 4096)
FINE = (0.6, 0.75, 0.87, 1.15, 1.33, 1.6)        # いちばん良かった大きさの前後
MAX_CANDIDATES = 4

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


MP = "(address,address,address,address,uint256)"
MK = "(uint128,uint128,uint128,uint128,uint128,uint128)"
HOP = "(address,uint8,address)"
S_RUN = sel("liquidate(" + MP + ",address,uint256,uint256," + HOP + "[]," + HOP + ",uint256)")
S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
S_PARAMS, S_MKT, S_POS = sel("idToMarketParams(bytes32)"), sel("market(bytes32)"), sel("position(bytes32,address)")
S_PRICE, S_RATE, S_TS = sel("price()"), sel("borrowRateView(" + MP + "," + MK + ")"), sel("getCurrentBlockTimestamp()")
S_STATE, S_BAL = sel("globalState()"), sel("balanceOf(address)")
T_BORROW = "0x" + kec(b"Borrow(bytes32,address,address,address,uint256,uint256)").hex()
T_LIQ = "0x" + kec(b"Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)").hex()
NOT_ENOUGH = sel("NotEnoughProfit(uint256,uint256)")
REVERTS = {"0x" + sel(s).hex(): k for s, k in (("SwapShort(uint256,uint256)", "sim_revert_swap"), ("NotEnoughProfit(uint256,uint256)", "sim_negative"),
                                               ("Leftover(address,uint256)", "sim_revert_swap"), ("BadRoute()", "sim_revert_swap"), ("TokenCallFailed()", "sim_revert_swap"))}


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
    if "range" in m or "too many results" in m or "limit" in m or "too complex" in m:
        return "rpc_range"
    if "beyond" in m or "not found" in m or "does not exist" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


def multicall(calls):
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, [(a, bytes(d)) for a, d in calls[i:i + MC_CHUNK]]])
        raw = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, BLOCK[0]])
        out += [bytes(b) if ok and len(b) >= 32 else None for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]]
    return out


def word(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big")


def pad(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


# ---------- Morpho の計算 ----------

def with_interest(total, rate, dt):
    """前の更新から dt 秒たった今の借入の合計（Morpho の _accrueInterest・wTaylorCompounded と同じ）。"""
    if rate <= 0 or dt <= 0:
        return total
    a = rate * dt
    b = a * a // (2 * E18)
    return total + total * (a + b + b * a // (3 * E18)) // E18


def debt_of(shares, total, total_shares):
    """Morpho の toAssetsUp。"""
    return (shares * (total + 1) + total_shares + 10 ** 6 - 1) // (total_shares + 10 ** 6)


def limit_of(coll, price, lltv):
    """借りてよい上限（借入の通貨）。借金がこれを超えると清算できる。"""
    return coll * price // E36 * lltv // E18


def cross_in(p, ts, horizon=90 * 86400):
    """値段が動かないとき、あと何秒で利息だけで割れるか。割れていれば 0、horizon までに割れなければ None。"""
    def over(t):
        return debt_of(p["shares"], with_interest(p["tba"], p["rate"], ts + t - p["last"]), p["tbs"]) > p["limit"]
    if over(0):
        return 0
    if not over(horizon):
        return None
    lo, hi = 0, horizon
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if over(mid) else (mid, hi)
    return hi


def min_profit_for(profit, cost_units):
    """本番の minProfit：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    return max(1, min(profit, max(profit // 2, cost_units * 3 // 2)))


# ---------- 読む ----------

def seed_id():
    """名簿の中身の印。12-30：文字数で見分けると、同じ長さのまま中身だけ直した時に、動いている状態へ入らない。"""
    return kec(json.dumps({m: sorted(xs) for m, xs in sorted(SEEDS.items())}).encode()).hex()[:16]


def known(state):
    """借り手の一覧。12-24：前は種を最初の 1 回しか入れず、後から足した市場が動いている単位に届かなかった。種の版が変わったら足す（前からの人は残す）。"""
    users, n = state.setdefault("users", {}), seed_id()
    if state.get("seed_n") != n:
        for m, us in SEEDS.items():
            users[m] = sorted(set(users.get(m, [])) | set(us))
        state["seed_n"] = n
    return users


def load_markets(state, now):
    """市場の中身（変わらない）を、知らない市場の分だけ読む。"""
    ps = state.setdefault("params", {})
    need = [m for m in known(state) if m not in ps]
    for m, b in zip(need, multicall([(MORPHO, S_PARAMS + bytes.fromhex(m[2:])) for m in need]) if need else []):
        if b and len(b) >= 160:
            v = decode(["address", "address", "address", "address", "uint256"], b[:160])
            ps[m] = [v[0].lower(), v[1].lower(), v[2].lower(), v[3].lower(), v[4]]
    return ps


def plume_usd(state, now):
    """1 PLUME のドル。token0 = pUSD（6 桁）・token1 = WPLUME（18 桁）なので、プールの値段は pUSD 1 単位あたりの WPLUME。"""
    c = state.get("px")
    if c and now - c["t"] < 60:
        return c["p"]
    b = multicall([(PRICE_POOL, S_STATE)])[0]
    p = 1e12 / (word(b) / 2 ** 96) ** 2 if b and word(b) else 0.0
    p = p if PX_MIN < p < PX_MAX else 0.0
    if p:
        state["px"] = {"t": now, "p": p}
    return p


def usd(token, amount):
    return amount / 10 ** DECIMALS[token]                   # pUSD = 1 ドルとして数える（見張りの大きさだけに使う。利益は WPLUME で数える）


def read(state, ps, only=None):
    """見張りの借り手を全部読む。→ (ブロックの時刻, [{key, market, user, debt, limit, hf, …}])"""
    pairs = only or [(m, x) for m in known(state) if m in ps and ps[m][0] in DECIMALS and ps[m][1] in PATHS for x in known(state)[m]]
    ms = list(dict.fromkeys(m for m, _ in pairs))
    r = multicall([(MULTICALL3, S_TS)] + [(MORPHO, S_MKT + bytes.fromhex(m[2:])) for m in ms] + [(ps[m][2], S_PRICE) for m in ms]
                  + [(MORPHO, S_POS + bytes.fromhex(m[2:]) + pad(x)) for m, x in pairs])
    ts, n = word(r[0]) if r[0] else int(time.time()), len(ms)
    mk = {m: decode(["uint256"] * 6, b[:192]) for m, b in zip(ms, r[1:1 + n]) if b and len(b) >= 192}
    px = {m: word(b) for m, b in zip(ms, r[1 + n:1 + 2 * n]) if b}
    live = [m for m in mk if mk[m][2] and ps[m][3] != ZERO]
    rate = {m: word(b) for m, b in zip(live, multicall([(ps[m][3], S_RATE + encode([MP, MK], [tuple(ps[m]), tuple(mk[m])])) for m in live]) if live else []) if b}
    kept = state.setdefault("rate", {})                      # 12-27：金利が読めない回は 0 でなく前に読めた値を使う（0 だと、利息で割れた人を見落とす）
    kept.update(rate)
    out = []
    for (m, x), b in zip(pairs, r[1 + 2 * n:]):
        if not b or len(b) < 96 or m not in mk or not px.get(m):
            continue
        shares, coll = word(b, 1), word(b, 2)
        if not shares or not coll:
            continue
        p = {"key": x + m, "market": m, "user": x, "mp": ps[m], "shares": shares, "coll": coll, "tba": mk[m][2], "tbs": mk[m][3], "last": mk[m][4],
             "rate": kept.get(m, 0), "limit": limit_of(coll, px[m], ps[m][4])}
        p["debt"] = debt_of(shares, with_interest(p["tba"], p["rate"], ts - p["last"]), p["tbs"])
        p["raw_debt"] = debt_of(shares, p["tba"], p["tbs"])
        p["hf"] = p["limit"] / max(p["debt"], 1)
        out.append(p)
    return ts, out


# ---------- 試算 ----------

def liq_data(p, seized, shares, min_profit):
    """本番で送るのと同じ calldata（live/Contract.sol の liquidate）。利益は WPLUME。"""
    return S_RUN + encode([MP, "address", "uint256", "uint256", HOP + "[]", HOP, "uint256"],
                          [tuple(p["mp"]), p["user"], seized, shares, list(PATHS[p["mp"][1]]), EXIT, min_profit])


def dry_override(owner=DRY_OWNER):
    """仮のアドレスに本番用の契約のコードを置く。slot 0 = owner、slot 1 = Morpho。"""
    slot = lambda i: "0x" + i.to_bytes(32, "big").hex()  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(0): "0x" + pad(owner).hex(), slot(1): "0x" + pad(MORPHO).hex()}}}


def simulate(p, seized, shares):
    """本番と同じ形の 1 本の eth_call。→ 利益（WPLUME）。取り消しは理由の文字列。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(p, seized, shares, 1).hex(), "gas": hex(SIM_GAS)}
    try:
        return int(rpc("eth_call", [tx, BLOCK[0], dry_override()]), 16)
    except RpcError as e:
        if not (e.data or "revert" in str(e).lower()):
            raise
        return REVERTS.get(e.data[:10], "sim_revert_protocol")


def simulate_many(p, jobs):
    """[(seized, shares)] をまとめて試す。最低利益をわざと届かない値にすると、契約は NotEnoughProfit(利益, 最低) で取り消し、状態は元に戻る。
    だから 1 回の eth_call（Multicall3 が仮の owner）で何通りも、互いに影響なく試せる。→ [利益 か 理由の文字列]"""
    out, size, i = [], SIM_BATCH, 0
    while i < len(jobs):
        calls = [(DRY_ADDR, liq_data(p, a, b, 2 ** 255)) for a, b in jobs[i:i + size]]
        tx = {"to": MULTICALL3, "data": "0x" + (S_TRY + encode(["bool", "(address,bytes)[]"], [False, calls])).hex(), "gas": hex(SIM_GAS * len(calls) + 1_000_000)}
        try:
            raw = rpc("eth_call", [tx, BLOCK[0], dry_override(MULTICALL3)], 40)
        except Exception:  # noqa: BLE001
            if size == 1:
                raise
            size = 1                                         # 重すぎて断られたら、1 つずつに落として続ける
            continue
        i += len(calls)
        for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(raw[2:]))[0]:
            b = bytes(b)
            v = word(b[4:]) if not ok and b[:4] == NOT_ENOUGH and len(b) >= 68 else 0
            out.append(v or REVERTS.get("0x" + b[:4].hex(), "sim_revert_protocol"))
    return out


def best_plan(p):
    """返す額を変えて試し、いちばん残る形。→ ((利益 WPLUME, seized, shares, 割合の名前) か None, 取り消しの理由の数)"""
    kinds = {}

    def run(jobs, best):
        for (part, seized, shares), v in zip(jobs, simulate_many(p, [j[1:] for j in jobs])):
            if isinstance(v, str):
                kinds[v] = kinds.get(v, 0) + 1
            elif best is None or v > best[0]:
                best = (v, seized, shares, part)
        return best
    best = run([("full", 0, p["shares"]), ("coll", p["coll"], 0)] + [("1/%d" % d, 0, p["shares"] // d) for d in SIZE_DIVS if p["shares"] // d], None)
    if best and best[3] not in ("full", "coll"):
        base = best[2]
        best = run([(f"{base * f / p['shares']:.5f}", 0, int(base * f)) for f in FINE if 0 < int(base * f) <= p["shares"]], best)
    return best, kinds


def evaluate(state, res, p, head, now, plume):
    row = {"user": p["user"], "market": p["market"][:10], "hf": round(p["hf"], 6), "debt_usd": round(usd(p["mp"][0], p["debt"]), 2), "by_interest": int(p["raw_debt"] <= p["limit"])}
    res["candidates"].append(row)
    res["opportunities"] += 1
    if not plume:                                           # 12-27：ドルに直せない回は、黒字の判定を止める
        row["result"] = "price_unreliable"
        return fail(res, "price_unreliable")
    best, kinds = best_plan(p)
    if not best:
        k = max(kinds, key=kinds.get)
        row["result"] = k
        return fail(res, k)
    _, seized, shares, part = best
    profit = simulate(p, seized, shares)                    # 選んだ形を、本番と同じ送り方でもう 1 回確かめる
    if isinstance(profit, str):
        row["result"] = profit
        return fail(res, profit)
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(p, seized, shares, 1).hex()}
    try:
        gas = int(rpc("eth_estimateGas", [tx, "latest", dry_override()]), 16)
    except Exception:  # noqa: BLE001
        gas, row["gas_guess"] = GAS_FALLBACK, 1
    gas_wei = gas * int(rpc("eth_gasPrice", []), 16)         # ガスも利益も PLUME なので、そのまま比べられる
    cost = gas_wei / E18 * plume
    net = profit / E18 * plume - cost
    row.update({"result": "sim_ok", "profit": profit, "gas": gas, "gas_usd": round(cost, 5), "net_usd": round(net, 5), "part": part})
    if net < MIN_NET_USD:
        return fail(res, "sim_negative" if net <= 0 else "dust_skipped")
    res["sim_positive_now"] += 1
    sent, last = state.setdefault("sent", {}), state.setdefault("sent", {}).get(p["key"])
    same = last and last["shares"] == p["shares"] and last["coll"] == p["coll"] and abs(profit - last["profit"]) * 5 <= last["profit"] and now - last["t"] < RESEND_SEC
    if not same:
        sent[p["key"]] = {"shares": p["shares"], "coll": p["coll"], "profit": profit, "t": now}
        res.setdefault("intents", []).append({"chain": CHAIN, "why": f"Plume の Morpho の清算 {p['user'][:10]} 純益 {net:.3f} ドル",
                                              "data": "0x" + liq_data(p, seized, shares, min_profit_for(profit, gas_wei)).hex()})
    eps = state.setdefault("episodes", {})
    if p["key"] not in eps:                                 # 同じ機会は 1 回だけ数える
        eps[p["key"]] = {"block": head, "net_usd": round(net, 5)}
        res["sim_positive_step"] += 1
        res["positive"] += 1
        res["est_net_usd"] = round(res["est_net_usd"] + net, 6)


def fee_at(block):
    """再現するブロックのガス単価（baseFee）。読めなければ今の単価。"""
    try:
        fee = int((rpc("eth_getBlockByNumber", [block, False]) or {}).get("baseFeePerGas") or "0x0", 16)
    except Exception:  # noqa: BLE001
        fee = 0
    return fee or int(rpc("eth_gasPrice", []), 16)


def replay(state, liqs, ps, plume, res):
    """他人の清算を、その 1 つ前のブロックの状態で自分の契約でも試算する。自分の利益（est_net_usd）には入れない。
    healthy_before ＝ 1 つ前ではまだ割れていない（見えてから動く形では届かない）。positive ＝ 1 つ前で割れていて、純益が MIN_NET_USD 以上。
    12-27：前はガス代を引かず、今の値段でドルにして positive と数えていた。そのブロックの値段とガス単価で純益（net_usd）を出し、通常の道と同じ線で分ける。"""
    cum, last = state.setdefault("replay_cum", {}), state.setdefault("replay", [])
    for b, tx, by, key in liqs[-REPLAY_MAX:]:
        who, m = key[:42], key[42:]
        e = {"block": b, "tx": tx, "by": by}
        if m not in ps or ps[m][0] not in DECIMALS:
            continue
        BLOCK[0] = hex(b - 1)
        try:
            rows = read(state, ps, [(m, who)])[1]
            p = rows[0] if rows else None
            e["hf"] = round(p["hf"], 6) if p else None
            if not p or p["debt"] <= p["limit"]:
                e["result"] = "healthy_before" if p else "unread"
            else:
                best, kinds = best_plan(p)
                px = (plume_usd({}, 0) or plume) if best else 0.0
                e.update({"debt_usd": round(p["debt"] / 1e6, 2), "profit_usd": round(best[0] / E18 * px, 4) if px else None, "result": "price_unreliable" if best else max(kinds, key=kinds.get)})
                if px:
                    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + liq_data(p, best[1], best[2], 1).hex()}
                    try:
                        gas = int(rpc("eth_estimateGas", [tx, BLOCK[0], dry_override()]), 16)
                    except Exception:  # noqa: BLE001
                        gas = GAS_FALLBACK
                    net = (best[0] - gas * fee_at(BLOCK[0])) / E18 * px
                    e.update({"net_usd": round(net, 4), "result": "positive" if net >= MIN_NET_USD else "sim_negative" if net <= 0 else "dust_skipped"})
        except Exception as ex:  # noqa: BLE001
            e["result"], e["error"] = rpc_kind(ex), str(ex)[:120]
        finally:
            BLOCK[0] = "latest"
        c = cum.setdefault(e["result"], [0, 0.0])
        c[0] += 1
        c[1] = round(c[1] + (e.get("profit_usd") or 0), 4)
        last.append(e)
    state["replay"] = last[-10:]
    res["replay_cum"], res["replay_last"] = cum, state["replay"][-5:]


# ---------- 他人の清算と新しい借り手 ----------

def scan(state, head, res):
    """新しい側の Borrow・Liquidate を読む。→ 他人の清算 [(ブロック, 取引, 清算者, 借り手 + 市場)]"""
    users, tip, liqs = known(state), head - LOG_LAG, []
    state.setdefault("fwd", SEEDED_TO)
    for _ in range(FWD_CHUNKS):
        chunk = max(MIN_CHUNK, min(LOG_CHUNK, state.get("chunk", LOG_CHUNK)))
        frm, to = state["fwd"], min(state["fwd"] + chunk - 1, tip)
        if frm > to:
            break
        try:
            logs = rpc("eth_getLogs", [{"address": MORPHO, "fromBlock": hex(frm), "toBlock": hex(to), "topics": [[T_BORROW, T_LIQ], list(SEEDS)]}]) or []
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "logs:" + str(e)[:110])
            state["chunk"] = max(MIN_CHUNK, chunk // 4)
            break
        state["chunk"] = min(LOG_CHUNK, chunk * 2)
        for lg in logs:
            t, m = lg["topics"], lg["topics"][1].lower()
            who = "0x" + (t[2] if t[0] == T_BORROW else t[3])[-40:].lower()
            if who not in users.setdefault(m, []):
                users[m].append(who)
            if t[0] == T_LIQ:
                liqs.append((int(lg["blockNumber"], 16), lg["transactionHash"], "0x" + t[2][-40:].lower(), who + m))
        state["fwd"] = to + 1
    return liqs


def judge(state, liqs, res):
    """先に依頼を出せる試算をしていた → won、見張っていたのに出せていなかった → lost、見張りの外 → unknown。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    eps = state.setdefault("episodes", {})
    for b, tx, by, key in liqs:
        e = eps.get(key)
        if e and e["block"] < b:
            r = "won_race"
        elif key in state.get("watched", []) and b > state.get("first_block", b):
            r = "lost_race"
            fail(res, "race_lost")
        else:
            r = "unknown"
        cum[r] += 1
        eps.pop(key, None)
        state.get("sent", {}).pop(key, None)                # 状況が変わった：次に黒字なら依頼を出し直してよい
        state["takes"] = (state.get("takes") or [])[-14:] + [{"block": b, "tx": tx, "by": by, "user": key[:42], "race": r, "ours": e}]


def worth_usd(p):
    """清算で動かせる額（ドル）＝借金と担保の値段の小さい方。担保の値段は、借りてよい上限（limit）を lltv で割り戻す。
    担保がほぼ 0 の貸し倒れは、借金が大きくても取るものが無い（12-23 paper-judge。Katana で 4 人が試算の枠を毎回ふさぎ、割れる寸前の 1 秒ごとの読み直しも止めていた）。"""
    return usd(p["mp"][0], min(p["debt"], p["limit"] * E18 // max(p["mp"][4], 1)))


def _step(state, res):
    now = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    res.update({"head": head, "sim_positive_now": 0, "candidates": []})
    state.setdefault("first_block", head)
    liqs = []
    if now - state.get("scan_t", 0) >= SCAN_EVERY_SEC:
        state["scan_t"] = now
        liqs = scan(state, head, res)
        judge(state, liqs, res)
    ps = load_markets(state, now)
    plume = plume_usd(state, now)                            # 12-27：読めない（0）回も健全度の見張りは続け、黒字の判定だけ止める（evaluate）。前はここで回ごと終わっていた
    looks = 0
    while True:
        ts, rows = read(state, ps)
        looks += 1
        rows = [p for p in rows if worth_usd(p) >= MIN_DEBT_USD]
        bad = sorted((p for p in rows if p["debt"] > p["limit"]), key=lambda p: -worth_usd(p))
        near = min((p["hf"] for p in rows), default=9.0)
        # 割れる寸前の人が居る間は、次の回を待たずに 1 秒ごとに読み直す
        if bad or near >= NEAR_HF or time.time() - now > NEAR_SEC:
            break
        time.sleep(NEAR_GAP)
    if looks > 1 or bad:                                     # 12-27：割れた人が居る回は試算の直前に読む（ログを読む間に進んだ分だけ、黒字を見つけた高さが早く記録されていた）
        head = res["head"] = int(rpc("eth_blockNumber", []), 16)
    state["watched"] = [p["key"] for p in rows]
    for p in bad[:MAX_CANDIDATES]:
        try:
            evaluate(state, res, p, head, now, plume)
        except Exception as e:  # noqa: BLE001
            fail(res, rpc_kind(e), "simulate:" + str(e)[:110])
    if not bad:
        fail(res, "no_opportunity")
    eps, keys = state.setdefault("episodes", {}), {p["key"] for p in bad}
    for k in list(eps):
        if k in keys:
            eps[k].pop("gone_block", None)
        elif "gone_block" not in eps[k]:
            eps[k]["gone_block"] = head                     # 健全に戻った・取られた（取られた分は次のログ読みで数える）
        elif head - eps[k]["gone_block"] > 5000:
            del eps[k]
    for k in [k for k, v in state.get("sent", {}).items() if now - v["t"] > 6 * RESEND_SEC]:
        del state["sent"][k]
    replay(state, liqs, ps, plume, res)
    close = sorted(rows, key=lambda p: p["hf"])[:5]
    res.update({"watching": len(rows), "liquidatable": len(bad), "looks": looks, "plume_usd": round(plume, 6), "race_cum": state.get("race_cum"),
                "last_takes": (state.get("takes") or [])[-5:], "episodes": dict(list(eps.items())[-5:]), "n_known": sum(len(x) for x in known(state).values()),
                "nearest": [{"user": p["user"], "market": p["market"][:10], "hf": round(p["hf"], 5), "debt_usd": round(usd(p["mp"][0], p["debt"]), 2),
                             "next_cross_sec": cross_in(p, ts)} for p in close],
                "scan": {"fwd": state.get("fwd"), "chunk": state.get("chunk")}, "sec": round(time.time() - now, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# live/Contract.sol の実行後のコード（solc 0.8.24・optimizer 200。テストがソースと一致することを確かめる）
RUNTIME = "0x608060405234801561000f575f80fd5b506004361061007a575f3560e01c80638da5cb5b116100585780638da5cb5b146100cc578063cf7ea196146100f6578063d8fbc83314610109578063fa461e331461007e575f80fd5b80632c8958f61461007e5780632e3efdcf146100935780637a4e4ecf146100b9575b5f80fd5b61009161008c366004610cec565b61011c565b005b6100a66100a1366004610d68565b61019c565b6040519081526020015b60405180910390f35b6100916100c7366004610e31565b6104ed565b5f546100de906001600160a01b031681565b6040516001600160a01b0390911681526020016100b0565b610091610104366004610e5b565b610532565b6001546100de906001600160a01b031681565b6003546001600160a01b03163314158061013f57506003546001600160a01b0316155b8061014d5750600254600114155b1561016b57604051630d84beff60e31b815260040160405180910390fd5b5f808513610179578361017b565b845b600454909150610195906001600160a01b03163383610644565b5050505050565b5f80546001600160a01b031633146101c7576040516330cd747160e01b815260040160405180910390fd5b600254156101e857604051633ef3337560e01b815260040160405180910390fd5b8315806101f55750600384115b80610251575061020860208a018a610ea3565b6001600160a01b0316858561021e600182610ec5565b81811061022d5761022d610ee4565b90506060020160400160208101906102459190610ea3565b6001600160a01b031614155b1561026f5760405163c4c321d160e01b815260040160405180910390fd5b60016002555f806102836020860186610ea3565b6001600160a01b0316146102a6576102a16060850160408601610ea3565b6102b3565b6102b360208b018b610ea3565b90505f60405180606001604052806102ca84610729565b81526020908101906102e7906102e2908f018f610ea3565b610729565b81526020016103028d60200160208101906102e29190610ea3565b905290506103148b8b8b8b8b8b610797565b61032160208c018c610ea3565b6001600160a01b0316826001600160a01b0316146103ae575f61034a6102e260208e018e610ea3565b602083015190915081111561038e5761038c61036b36889003880188610fc4565b61037860208f018f610ea3565b60208501516103879085610ec5565b61084c565b505b6103ac61039e60208e018e610ea3565b8360015b6020020151610aa6565b505b6103be60408c0160208d01610ea3565b6001600160a01b0316826001600160a01b0316146103f1576103f16103e960408d0160208e01610ea3565b8260026103a2565b6103fa82610729565b8151909350831161040b575f610417565b80516104179084610ec5565b9250838310156104495760405163c7cdcdad60e01b815260048101849052602481018590526044015b60405180910390fd5b8215610466575f546104669083906001600160a01b031685610644565b5f6002556001600160a01b038a167fa98cdf85495941fc3fee7f350b000897f77368ee1a39e7ab44323e1ceb4fd2b36104a260208e018e610ea3565b8d60200160208101906104b59190610ea3565b604080516001600160a01b039384168152929091166020830152810186905260600160405180910390a2505098975050505050505050565b5f546001600160a01b03163314610517576040516330cd747160e01b815260040160405180910390fd5b5f5461052e9083906001600160a01b031683610644565b5050565b6001546001600160a01b03163314158061054f5750600254600114155b1561056d57604051630d84beff60e31b815260040160405180910390fd5b5f808061057c84860186610fde565b9250925092505f61058c84610729565b90505f5b82518110156105ea576105bd8382815181106105ae576105ae610ee4565b6020026020010151868461084c565b91508281815181106105d1576105d1610ee4565b6020908102919091010151604001519450600101610590565b505f6105f584610729565b9050878110156106225760405163ba0e3cc360e01b81526004810182905260248101899052604401610440565b60015461063a9085906001600160a01b03168a610af4565b5050505050505050565b604080516001600160a01b038481166024830152604480830185905283518084039091018152606490920183526020820180516001600160e01b031663a9059cbb60e01b17905291515f9283929087169161069f91906110d2565b5f604051808303815f865af19150503d805f81146106d8576040519150601f19603f3d011682016040523d82523d5f602084013e6106dd565b606091505b509150915081158061070b575080511580159061070b57508080602001905181019061070991906110ed565b155b1561019557604051631fa04fcd60e11b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038316906370a0823190602401602060405180830381865afa15801561076d573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610791919061110c565b92915050565b6001546001600160a01b031663d8eabcb8878787876107bc6040850160208601610ea3565b6107c960208e018e610ea3565b89896040516020016107de9493929190611123565b6040516020818303038152906040526040518663ffffffff1660e01b815260040161080d9594939291906111de565b60408051808303815f875af1158015610828573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061063a9190611281565b5f81158061086f5750826001600160a01b031684604001516001600160a01b0316145b1561088d5760405163c4c321d160e01b815260040160405180910390fd5b5f61089b8560400151610729565b9050846020015160ff165f036109c35760408501518551600380546001600160a01b03199081166001600160a01b039384169081179092556004805489851692168217905591909216119063128acb083083878161090d5773fffd8963efd1fc6a506488495d951d5263988d25610914565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af115801561097b573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061099f9190611281565b5050600380546001600160a01b031990811690915560048054909116905550610a85565b846020015160ff16600403610a6c576109e084865f015185610af4565b84516040516377a8431760e01b815260048101859052306024820181905260448201526001600160a01b03909116906377a84317906064016020604051808303815f875af1158015610a34573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a58919061110c565b50610a6784865f01515f610af4565b610a85565b60405163c4c321d160e01b815260040160405180910390fd5b80610a938660400151610729565b610a9d9190610ec5565b95945050505050565b5f610ab083610729565b905081811115610aef5782610ac58383610ec5565b604051634f6f40a360e01b81526001600160a01b0390921660048301526024820152604401610440565b505050565b604080516001600160a01b0384811660248301525f604480840182905284518085039091018152606490930184526020830180516001600160e01b031663095ea7b360e01b1790529251839291871691610b4d916110d2565b5f604051808303815f865af19150503d805f8114610b86576040519150601f19603f3d011682016040523d82523d5f602084013e610b8b565b606091505b5091509150811580610bb95750805115801590610bb9575080806020019051810190610bb791906110ed565b155b15610bd757604051631fa04fcd60e11b815260040160405180910390fd5b825f03610be5575050505050565b604080516001600160a01b038681166024830152604480830187905283518084039091018152606490920183526020820180516001600160e01b031663095ea7b360e01b179052915191871691610c3c91906110d2565b5f604051808303815f865af19150503d805f8114610c75576040519150601f19603f3d011682016040523d82523d5f602084013e610c7a565b606091505b50909250905081158061070b575080511580159061070b57508080602001905181019061070991906110ed565b5f8083601f840112610cb7575f80fd5b50813567ffffffffffffffff811115610cce575f80fd5b602083019150836020828501011115610ce5575f80fd5b9250929050565b5f805f8060608587031215610cff575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115610d23575f80fd5b610d2f87828801610ca7565b95989497509550505050565b6001600160a01b0381168114610d4f575f80fd5b50565b5f60608284031215610d62575f80fd5b50919050565b5f805f805f805f80888a036101a0811215610d81575f80fd5b60a0811215610d8e575f80fd5b5088975060a0890135610da081610d3b565b965060c0890135955060e0890135945061010089013567ffffffffffffffff80821115610dcb575f80fd5b818b0191508b601f830112610dde575f80fd5b813581811115610dec575f80fd5b8c6020606083028501011115610e00575f80fd5b602083019650809550505050610e1a8a6101208b01610d52565b915061018089013590509295985092959890939650565b5f8060408385031215610e42575f80fd5b8235610e4d81610d3b565b946020939093013593505050565b5f805f60408486031215610e6d575f80fd5b83359250602084013567ffffffffffffffff811115610e8a575f80fd5b610e9686828701610ca7565b9497909650939450505050565b5f60208284031215610eb3575f80fd5b8135610ebe81610d3b565b9392505050565b8181038181111561079157634e487b7160e01b5f52601160045260245ffd5b634e487b7160e01b5f52603260045260245ffd5b634e487b7160e01b5f52604160045260245ffd5b604051601f8201601f1916810167ffffffffffffffff81118282101715610f3557610f35610ef8565b604052919050565b803560ff81168114610f4d575f80fd5b919050565b5f60608284031215610f62575f80fd5b6040516060810181811067ffffffffffffffff82111715610f8557610f85610ef8565b6040529050808235610f9681610d3b565b8152610fa460208401610f3d565b60208201526040830135610fb781610d3b565b6040919091015292915050565b5f60608284031215610fd4575f80fd5b610ebe8383610f52565b5f805f6060808587031215610ff1575f80fd5b8435610ffc81610d3b565b935060208581013561100d81610d3b565b9350604086013567ffffffffffffffff80821115611029575f80fd5b818801915088601f83011261103c575f80fd5b81358181111561104e5761104e610ef8565b61105c848260051b01610f0c565b8181528481019250606090910283018401908a82111561107a575f80fd5b928401925b818410156110a0576110918b85610f52565b8352928501929184019161107f565b8096505050505050509250925092565b5f5b838110156110ca5781810151838201526020016110b2565b50505f910152565b5f82516110e38184602087016110b0565b9190910192915050565b5f602082840312156110fd575f80fd5b81518015158114610ebe575f80fd5b5f6020828403121561111c575f80fd5b5051919050565b5f606080830160018060a01b03808916855260208189166020870152604060606040880152838885526080880190508994505f5b898110156111a357853561116a81610d3b565b8516825260ff61117b878601610f3d565b16848301528286013561118d81610d3b565b8516828401529486019490860190600101611157565b509b9a5050505050505050505050565b5f81518084526111ca8160208601602086016110b0565b601f01601f19169290920160200192915050565b5f61012087356111ed81610d3b565b6001600160a01b03908116845260208901359061120982610d3b565b908116602085015260408901359061122082610d3b565b908116604085015260608901359061123782610d3b565b166060840152608088810135908401526001600160a01b03871660a08401528560c08401528460e084015280610100840152611275818401856111b3565b98975050505050505050565b5f8060408385031215611292575f80fd5b50508051602090910151909290915056fea26469706673582212209f455d9453133ac5492e0152202ed5a8390792ff59d6bc85490c5eb3c47b91f464736f6c63430008180033"
