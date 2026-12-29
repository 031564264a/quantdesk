"""fb_liq_comp2_old_aurora：Aurora の古い Compound v2 型の貸し借り 4 つ（Aurigami と、Bastion の小さい 3 つの部屋）の清算を、元手なしの 1 取引で試算する単位。paper だけ（live/ なし）。
Bastion の本体の部屋（0x6de54724…）は fb_liq_bastion_aurora が見ているので入れていない。

作り手：earner（tbc-3、Claude Opus 5.6、2026-12-24）。鍵なし・送信なし。送るのは live/ai_live.py だけ。
まねた相手（Aurora。元手なし。notes/earners/2026-12-18-aurora-bastion-liq.md）：
  0x8e042adcfe7519e4bad546f0fe33aec863fa4de2 → 契約 0x06981319e3aa23ce61b391f1177e03ba40cd39ea（0xc3af1c036ddd9cb2ba48ad7786ef2c407b332937ed27f0b48f3b507686059e22。Trisolaris の池から先に受け取り、+0.0996 NEAR）
  Aurigami の清算者 0x83d706df8e21c691a36e24423a9a07d8f2972004（0xc44a70b62e98892c162b03eace61fa62b46c20d73215d9be9ef3e3017209d9a4、ブロック 230300030）
Bastion の値段は、だれかが更新の関数（0x207c64fb）を呼ぶまで古いまま。相手 3 者と同じく、清算の前に同じ取引で更新を呼ぶ（notes/earners/2026-12-25-aurora-bastion-pull-price.md。値は決められた平均で、呼ぶ人は選べない）。
  12-25 の読み：AURORA・TRI の部屋は、更新すると AURORA が 0.42 倍・TRI が 0.40 倍になる（保存された値段が古い）。
live/ を付けない理由：Aurora では送る係の閉じ込めの確認（eth_simulateV1・debug_traceCall・eth_createAccessList）が通らず、CASH・NATIVE_CG にも aurora が無い。
期待値：小口が中心で 1 回 0.1〜数ドル（未実現）。Aurigami の借金 約 17 万ドルのうち約 11 万ドルはガスの通貨 ETH の借金で、この単位では返せない（native_usd に残る）。
うまくいっている印：race_cum の won_race が増える、sim_positive_step が出る。
だめな印：last_takes に lost_race だけが並ぶ、misses が no_route だけ（Aurora の池が枯れている）。
待っている出来事：NEAR・ETH・STNEAR の値下がり。最後の清算はブロック 230300030（12-22 ごろ）。
一度きり：いいえ
しくみ：Compound v2 型の清算。担保の値打ちが足りない借り手の借金を、だれでも上限（closeFactor）まで返せて、返した額 × 報奨の担保を受け取る。
  1 取引（共有の実行契約 live/shared/Executor.sol）：担保 → 借入の通貨の池から先に借入の通貨を受け取る → 返済 → 担保を引き出す → 池へ払う → 残りを現金に替える。元手なし。
やること：借り手を集める（埋め込みの種＋Borrow の印）→ 利息を足した後の不足を読む → 返す額（借金の上限・担保・担保の市場の現金の小さい方）と換金の道を選ぶ
  → 本番と同じ calldata を eth_call（契約が無い間は state override）→ ガス代の後でプラスなら依頼。他人の清算と比べて先に見えていたかを残す（race_cum）。
清算の関数が失敗しても取り消さず番号だけ返す市場があるので、そのときは「担保が 0 → 池へ払えない」で全体が取り消される。
ガスの通貨そのものの市場（underlying() なし）は共有の契約が扱えないので、取れたはずの額だけを native_usd に残す。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_liq_comp2_old_aurora"
CHAIN = "aurora"
RELAY = "http://127.0.0.1:8545/paper/aurora"

# 清算する先：(名前, Comptroller, 値段の目盛りがドルでないときの「1 ドルの通貨」の (市場, 桁)。ドルなら None、清算の前に値段の更新を呼ぶか)
COMPS = (
    ("aurigami", "0x817af6cfaf35bdc1a634d6cc94ee9e4c68369aeb", None, False),
    ("bastion_stnear", "0xa195b3d7aa34e47fb2d2e5a682df2d9efa2daf06", None, True),
    ("bastion_aurora", "0xe1cf09bda2e089c63330f0ffe3f6d6b790835973", None, True),
    ("bastion_near", "0xe550a886716241afb7ee276e647207d7667e1e79", None, True),
)
# underlying() の無い市場（ガスの通貨そのもの）。共有の契約は受け取れないので、額だけ数える（native_usd）
NATIVE_C = ("0xca9511b610ba5fc7e311fdef9ce16050ee4449e9",)
# 換金できるお金（利益はどれかで残す）：{通貨: (桁, 値段を読む市場。ドル建ては None)}
CASH = {
    "0xc42c30ac6cc15fac9bd938618bcaa1a1fae8501d": (24, "0xae4fac24dcdae0132c6d04f564dcf059616e9423"),   # wNEAR
    "0xc9bdeed33cd01541e1eed10f90519d2c06fe3feb": (18, "0xca9511b610ba5fc7e311fdef9ce16050ee4449e9"),   # WETH
    "0xb12bfca5a55806aaf64e99521918a4bf0fc40802": (6, None),   # USDC.e
    "0x4988a896b1227218e4a686fde5eabdcabd91571f": (6, None),   # USDT.e
    "0x368ebb46aca6b8d0787c96b2b20bd3cc3f2c45f7": (6, None),   # USDC
}
NATIVE_REF = "0xca9511b610ba5fc7e311fdef9ce16050ee4449e9"   # ガス代の通貨の値段を読む市場（18 桁）
# 集中流動性の工場：(番地, 呼び方, 手数料や幅の候補)
V3_FACTORIES = ()
# Uniswap v2 型の工場：(番地, 手数料 bps, ルーター, 先に受け取れるか＝呼び返しが uniswapV2Call か)
V2_FACTORIES = (("0xc66f594268041db60507f00703b152492fb176e7", 30, "0x2cb45edb4517d5947afde3beabf95a582506858b", True), ("0x7928d4fea7b2c90c732c10aff59cf403f0c38246", 30, "0xa3a1ef5ae6561572023363862e238afa84c72ef5", False))
OVERRIDE_OK = True   # eth_call で仮の置き場所（state override）が使えるか（12-24 に公開ノードで確かめた）
SUMER = False   # Sumer 型（読む関数の名前と答えの並びが違う Compound v2 の分かれ）か
L1_USD = 0.0
CHUNK, ACC_N = 100, 8   # まとめ読みの数と、利息を足して読む人数
LOG_CHUNK, FWD_START, BACK_FLOOR = 4000, 20000, 60000000
FWD_LOOPS, BACK_LOOPS = 4, 4
# いま借金のある人（2026-12-24 に Borrow の印から集めて読んだ。新しい人はログで足す）
SEEDS = {
    "aurigami": (
        "0x6a166bd5bfd36dbd3ab4b406dd09b7266394c852", "0x152d36625c363e5115d71aeaf8552429bebb2f15", "0x334256ee41a63bd7c34d97eb37252b271af0763e",
        "0xbed16caff795725fe2d252fa8c8e6d5c9df6eb1d", "0x1e0cd1b6d9ffb1743fc36ac255973fd29e857c6c", "0x7c3ad821eab5b8a4588f8787df2dad63cfb8383e",
        "0xeecc2f53b467e964c18b1583786a74a8bc5ae335", "0xae3ee144e2c7ae4336919ca199f1a3b9dc9e0bb6", "0xfa009f2f7daba807fc59dac7eebc96b44fbb7f69",
        "0x79cfdd4e52013e24e504036ae0b84940d1a679f7", "0x798953ff89c0cdde6681977c9b7321efe1e87d0e", "0x0b0f9f02d9aef778433dea88c4bec341d6c86834",
        "0x0dd8618cbb02d1fa51ca9037b6bf17cb27a37a8d", "0x89712dd9e8fba66ff5bec6b91e3e1857582e3546", "0x16b00db74167b7469dda63b674ca9a3b1b70c439",
        "0xf5341bdedd30a32e8b347de0f3852d553dd0a511", "0x08ba994f2c466ca23093ff82bc06bd479ff8d099", "0xff31aef7dab2e18950ccf63cba7b9f6c84ea116f",
        "0x9c2f3f8391e6f80c45607104b9b9c2c894689c0a", "0x52942ddc0c194440d2f6957121825fa73202ce77", "0x3b66bca9b58acb2e0894654f27edc96fa1b6b0f1",
        "0x07bf6ec7de006ffd2009f4bbd1b66559dc54ceae", "0x5b82d74307d75fde3a5da2cdfeb60ed60430f2a8", "0x9a00e9ee1f172747c1aed9d5661480ff82b7a73d",
        "0x374acc8f1b7e115b34cecb7edf84ec468e79e994", "0x34775d70485859cab99dd1f88919f458a7280e33", "0x3ea1dfe35ea2ae89231b138b0af79d21ac197b8b",
        "0x1190226a666a9dc756b4bd58fd05f65e66666666", "0xd82609aee7500ce9066a6d2a6fbb9b7721c38721", "0xe7160fd23a7c3582eee900206d06038979fc04bf",
        "0x80cbfca1c2432022746f851b490bdb89cb83916e", "0xb2e5423c1d894de122437a54347f88aa91ec6f7a",
    ),
    "bastion_stnear": (
        "0x021570ed363e1dd4714064bde2b75af5c18a7b8d", "0x79ebd6ca9f685e10ec9f9e205c4f7e685dae8c73", "0x56b808e0cc4b7e2e74a01de46bf68e08758a2b0c",
        "0x23c04d705d1c1ebb23329ecaa9c26e42d88fb902", "0x502c364d67aacd9f85c88706b56e5661efde3d42", "0xe7158e57014612eea2030cc0c19959b5fb5aef6e",
        "0xf11f3c0e0ce4ee9cd5ca0e43a00ad942a6ba231b", "0xf00491063322e51cffeca44fa778bff5452f76d7", "0x63b4436711fe7816e5cafeeeb331c3584a7ffc2c",
        "0x6d82b45e9a59fbe228cf2373c6bc50667bb4c40f", "0xb5521ceaf203a5a8b6f01b0a87ab987903991697", "0x3fb9ccb7c35a0f0d3331f03f7dea1ee57228ae29",
        "0x0a472767d714cf5893ff5f65c4b16fe4f0610939", "0x0b25c32ae6e2cb2b87af5e81cfecccb42e9530fc", "0x76cc6812a55c071b86c45bd33131fc4faeece126",
        "0xf99c8d338f4a604ea7f9f0ff658c5747b6f1fc60", "0x604cad91a4780e75e55a69f512924448d63abc1b", "0x4b33ebd86907d382a1576a496b3405663e2719a4",
        "0x5fe298de712a32c03689795746c55cc040e3f656", "0x5d6e0139b87671765e7b3f5b1c43c2dabe1fce9a", "0x3caf5b26794f5a2f528a5463553763e528e171f4",
        "0x125224f48719c4011baa7f694c6d2b3ff249b195", "0x31e6a05cd7eb69e9631bb1ed535ad9695dd60abd", "0xc1eb30255c1dde7d6bf97f86d62b81fd2a4a23f8",
        "0x7160bb2486568a7eba72e9764be11d9f3e998796", "0x130344ad01c05190b916956953ecaa1254e4124c", "0xbb05393d408540d6b7d6179595f0b81d95791262",
        "0x93f58b0085ca0f8eacf079685f3924986f790c60", "0xd2ba906f136360f82c29892824adac7ccb94d007", "0xc89d6f2022745011daccb4eec4fa4d47d1ba5137",
        "0xdf0c945290e99b5a89c6ea2f291ddafe197aff20", "0xacf6ac75e659b58e3505d52e588aa02b2704fe1d", "0xd3802dce7f7a54d59e7a64329d287624ff3f495a",
        "0xc4417ee91ec12a94cf8cbe5e8f19e7db84b8df4c", "0x14602524171f1ff792ce532bed1fb3ac6e2fa9df", "0xd874387ebb001a6b0bea98072f8de05f8965e51e",
        "0x8278d102238b5524c230f2d0b48445392a8bc5ff", "0x9fcabfaeff6c6b89abee44ebff72d2c670851585", "0x1eee89607abbcfd20fabb2c376dacb74c3f2af19",
    ),
    "bastion_aurora": (
        "0x2e96aee032b48e037aaebfa15ca7b525a919a03b", "0xefd9815f3ed45beb62a4206ab7eecf154cc031dc", "0x7ba201ad09e8bb0c45a2d57b499adb4459654908",
        "0x56b808e0cc4b7e2e74a01de46bf68e08758a2b0c", "0x88b8073739f867126c96f392512ddb34ef3a350e", "0xae8ce6bb2b95684f57c097b407f4e9b55d9ca432",
        "0x504680c453f458f2f832cf66744c211b148ba8a6", "0x11943d5f9fee8b81385d07e716a09449b31b2f86", "0x3d018173982490adbf2c501ff21fb049a5635c88",
        "0x4eb6878955d5d73209baee04c3aa2ecdab6d0a0b", "0xd3802dce7f7a54d59e7a64329d287624ff3f495a", "0xba10c358599fa3dcdf73f454cc1c29400c37aab3",
        "0xa4e9d4f5c380c95ca438ced0e3ae6f697b8c8c58", "0x130344ad01c05190b916956953ecaa1254e4124c", "0xb7f445490191d1545106a598812e1726dc34a0eb",
        "0x7a1ceee2d703a6b7c41aa68c86ba61b5b196b44d", "0x6777529d538c57d6cc6d46da4610758245470dab", "0x4b33ebd86907d382a1576a496b3405663e2719a4",
        "0x9d1170d30944f2e30664be502ac57f6096fb5366", "0x5fe298de712a32c03689795746c55cc040e3f656", "0x5d6e0139b87671765e7b3f5b1c43c2dabe1fce9a",
        "0x151aadae49b8815189aa8e7b7d9325faa202ddba", "0x3d57adfbf9691a70a46df1abeaba45cf8f1a2b7a", "0xa8811e18a7e675c2c8730c35543643b662dce9c1",
        "0x0582f21c6e07d11eb025ce31d54a8bcb360b4f36", "0xc022d3d173f04c9759756f8bbf5ff58654ca67a7", "0xe6242fe484fb2a10cbd059f61a110f59ffe6cb9e",
        "0xc4417ee91ec12a94cf8cbe5e8f19e7db84b8df4c", "0xc0a00af31636f3426b983684fcc037d350862070",
    ),
    "bastion_near": (
        "0xcb5335b879879ec4835290285d2721d01668e66a", "0xd7f3c33cdea03c9b44061076f916140aea81ac4e", "0x30e8a46f5bbf970f8eb35f9a16686e500580c213",
        "0x3ce0ce982c9abc075eddc0f62055d516dbfaff3c", "0x30bf85e1d0bc7fdedcbeeff39225d8037cb0cb7c", "0xd7d3602f2fc0e247283d810f99d5bb9db13c0d52",
        "0x005b753a8e7e2a7c24030284c20f5c3574191b72", "0x82013ff812650d3eab39837edeac149d9d691649", "0xa62b494f8ae05f74f811fda84f95929743a08db7",
        "0x523c645cd28a9dd0ea59fc1cf67433e8d840c2c6", "0xc4417ee91ec12a94cf8cbe5e8f19e7db84b8df4c", "0xb541a0da55cfe4cc8bb7fabb66ccdf90d1f717e9",
        "0x0277d07ae3e082182e45cc5a5c2c909a82d1b39c", "0xac98af692df2e43d36bd36e7d307b0b72d82c5d5", "0xbd284779d629faf156949c4b6369101d9a4c570c",
        "0xc545d9da9259e6d8c9eda371ef47490db1fe2245", "0x749d22633113cef370ed55f60ebccfc9bf33342a", "0xd42c5354b599752a2f15ebc30799ee58594d0fcd",
        "0xad2af5071aede2c160338fffad6655c1e2aed715", "0xa8bb2e8898192852a08e52f504aee6e1378d4151", "0xa5c78c3f070e4a4c14b45bfea2ddb368f89975fd",
        "0x93ea9f9b876283e4fab536eabf98b998850d2473", "0x51ed3799a355e845420f3e03c630bc9cbbb2e9a5", "0xb29287a3a27b3c27618538c445ec8966e84e3856",
        "0x410a0887cc91ccf1e8db56422b9a5d8b078c2200", "0x800498c79cc111f4c04745e0569ff275dfe0ad58", "0xa68aea175f298777aef4afad4602b37c2154a209",
        "0xb8b8633d4cfd1983ac2ffa6843d9e556414d9a2e", "0xcde509f0a36d01b8a6ac5d3da9347ed13578512e", "0x4ff3a02dcf3fbb12de18034355a03420f49cfdb8",
        "0x8ba60b93055713b86a952102239d894de4b85ab9", "0xaa8418d554c6d586ba14146d1fb0fb19255a657f", "0x0598112bb72e23b7b5976c0ad027e3dd73be5761",
        "0x5da29f0ddf1a7570ddd27dde52d5136dc167ac80", "0x0a141223648810d25fcfab675593589bb0763ddc", "0x0ccacfd855c07e6d9f314467bb3f4424cee65121",
        "0x40513d8f3838b1b6126b67d3f81d3349e42c1b8d", "0x14602524171f1ff792ce532bed1fb3ac6e2fa9df", "0x62a448d4287fdb695491f1df8f63bb87e027a31d",
        "0xae05518173461fcd3d2e8b7d02eccf724eb7468d", "0xd874387ebb001a6b0bea98072f8de05f8965e51e", "0xa5195263f09d74294ab9407f15347c39c31681b3",
        "0xca0cf77c99bd1428623b9b9a88fb41e79313028a", "0x4eb6878955d5d73209baee04c3aa2ecdab6d0a0b", "0x6fe4aced57ae0b50d14229f3d40617c8b7d2f2e1",
        "0x77c9e49073d9830723195f3788570c2c36c97688", "0x136e6c6a890b5c12be470ae7ac997beab9f22618", "0x37c3c9c8b875d244e84a516158118945797b56bc",
        "0xeab8c38edf8295e70cbc97c51b3f78a3c3d3655a", "0xfdbfef187ef4a15eb17ff11a4f05e9dfc20da46a", "0x6a9d63cbb02b6a7d5d09ce11d0a4b981bb1a221d",
        "0xdaa00b17594bfb23ff2d6c579c57e7b220d2bab1", "0xfec8e6e95aca68df76f45176c3e39e530308d6f0", "0xf8fc436256be6a179384db35e0b4f3854ec862e4",
        "0x26971b7273b67d1dff8c15697aedeaf40d38178a", "0x185edd1553735e2bd47db34b823a4cf6353e1b37", "0x318f6277e7ec3ce9f9f1cb655fef873b930b61f5",
        "0x662c45b4939cf19f3df2eb30e83b707e38f4a8dd", "0x6e7c0934b416be7d517b3bb86af645e662d8bffa", "0x36a0d5ecfaabe49c6aaf6b8ac663ad6c6af8aec7",
        "0xd2ba906f136360f82c29892824adac7ccb94d007", "0x81d32649d84f17d08241369a5f499238df52c6d8", "0x0fc594d5b4c955e86ce6342200e8ca5534e636ad",
        "0x047d2eb90f93d2791b73f7b950ba3a606dd114c6", "0x7aba767f0a28fb5840b2af0eb630d8dc7b287961", "0x1e556616494e451139b6092155c2bc0057f34d40",
        "0x8a208836018ef1c656c89653398b9f8fcda48171", "0xfb7dfd7d02e1f1db1106aa7ff2b62ab41a189f6c", "0xba10c358599fa3dcdf73f454cc1c29400c37aab3",
        "0x528bbb84385441795b466a0fd145054e51658060", "0xeefa1e51e4353f240372ab8e5a9fc3f422fa3241", "0xeecd056c08cf67f15b57848a4741d8595fc2ff9c",
        "0xe294edd742e8415a1ed4fdf926d2b43c8b651b3e", "0xd19c91e1689e1cd87dc8ebea6c35387ef6459f39", "0xe37808463821d91d6ac4762037dc4ce7f73b222d",
        "0x90dafbc82ec980630e56af37fe6696c2ed28e1c8", "0x7096f63694c1ffc338c5cbcdc81fcd53a44c4048", "0x1521110c8a48e4c270f03a61e9a95ace55647df6",
        "0x7118a6fc712b8c99a01e6d599fdd8471f18602c5", "0x1e111837326496023d7616cac244d0de83b43a6a", "0xa054479a167efa02210e393b6241cb7e9f0575a6",
        "0xb489400a5237a7cdb38da63ab3eed973a968529d", "0xbdbf2b3114909e640287bff1cf46ff30172ccece", "0x1303680cf9f60ce2368f1b22ea4f72ab6b6c1397",
        "0x5d9632037b333a80bd2695f619f599fb99cbe319", "0x7b71b087cbcdfb3eb547a5d1d35c3add595b6aef", "0xc0cd7b1b145fea4ecbec51cea8ad0c6a194d1250",
        "0x8278d102238b5524c230f2d0b48445392a8bc5ff", "0x4c74083ead11a2d19ec614b6eacab969798549ec", "0x6efbd321a847ac30513463192704543f149cc798",
        "0xc022d3d173f04c9759756f8bbf5ff58654ca67a7", "0xdcb11d6bcc98512f2ee5ea33877fa2baf0d35c70", "0x17912e202c422020e14a789c05f890c9e4eaf7ae",
        "0xc4622e81444c4e8e2e343e2ac15d44a03b312779", "0xd9e705db75fd2d91e0328c8d986532ee0f7e9092", "0xeb6a524ae54b81ca9775e55f7f2e4d1991336394",
        "0x174b5ea479ebf7cbf5992040a63a5b80df47ef12", "0x2b3188099dae25e1054ef620b76eef524516b436", "0x0d8d7d76d436a7d86235ae8e7e8368543226e727",
        "0x5651412bc177c82a5227af23884be6aaafcf9d45", "0x88529f6aa7f030c87a0cbefec7316205be1b94e5", "0x27f2850ee3abfbbbb6c5857be954b0002a6e600e",
        "0xda22ec50a81d5a7bb2f6575d2dcde481aac221e9", "0x125224f48719c4011baa7f694c6d2b3ff249b195", "0xa641475da364ec7f6e964ff6e2400cd14e13303f",
        "0x77c2401ca6ef5a13fe062102fd59ed4070a55c4d",
    ),
}
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
ZERO = "0x" + "0" * 40
DRY_ADDR = "0x00000000000000000000000000000000000fb3c2"      # 仮の置き場所（共有の契約が未デプロイでも試せる）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"
E18 = 10 ** 18
MIN_NET_USD, MIN_REPAY_USD = 0.02, 0.3    # 古い小口を拾う単位なので下限は低い（ガス代は別に引く）
GAS_FALLBACK, SIM_GAS = 1_500_000, 8_000_000
MARKETS_TTL, POOLS_TTL, FULL_EVERY_SEC, RESEND_SEC, SKIP_SEC = 6 * 3600, 3600, 600, 30, 900
UNREAD_SEC, MARKETS_RETRY_SEC = 60, 600                      # 12-27：読めなかっただけの人・部屋を読み直すまで（人の方は続くたびに倍）
HOT_N, TURN_N = 40, 40                                       # 利息を足して毎回読む人数（余裕の少ない順）と、順番に回す人数
MAX_TRY, MAX_TODO, STEP_BUDGET_SEC = 14, 5, 60
LOG_ADDRS, MIN_CHUNK = 10, 100
SUMER_CF, SUMER_INC = E18 // 2, 11 * E18 // 10
SQRT_MIN, SQRT_MAX = 4295128740, 1461446703485210103287273052203988822378723970341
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
S_LIQ = sel("liquidateBorrow(address,uint256,address)")
S_V3SWAP = sel("swap(address,bool,int256,uint160,bytes)")
S_V3FLASH = sel("flash(address,uint256,uint256,bytes)")
S_V2SWAP = sel("swap(uint256,uint256,address,bytes)")
S_PULL = bytes.fromhex("207c64fb")                          # 値段の更新（引数は cToken）
S_ROUTER = sel("swapExactTokensForTokens(uint256,uint256,address[],address,uint256)")
# Compound v2 型のログ。どちらも indexed なし（Aurora の Aurigami・Bastion で実際に返ることを 12-24 に確かめた）
T_BORROW = "0x" + kec(b"Borrow(address,uint256,uint256,uint256)").hex()
T_LIQ = "0x" + kec(b"LiquidateBorrow(address,address,uint256,address,uint256)").hex()
E_NOPROFIT, E_STEP = sel("NoProfit(uint256,uint256)"), sel("StepFailed(uint256,bytes)")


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
    if "range" in m or "too many results" in m or "response size" in m or "distance" in m or ("exceed" in m and "log" in m):
        return "rpc_range"
    if "beyond" in m or "above the latest" in m or "not found" in m or "lag" in m:
        return "rpc_lag"
    return "rpc_denied"


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if detail and (kind.startswith("rpc_") or kind == "market_config_bad"):
        res["last_error"] = str(detail)[:200]


def cd(sig, *args):
    types = [t for t in sig[sig.index("(") + 1:-1].split(",") if t]
    return sel(sig) + (encode(types, list(args)) if types else b"")


def num(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big") if b is not None and len(b) >= 32 * i + 32 else None


def addr(b):
    a = "0x" + b[12:32].hex() if b is not None and len(b) >= 32 else None
    return None if a == ZERO else a


def multicall(calls, chunk=CHUNK, oks=None):
    """[(宛先, data)] → [答え か None]。oks に一覧を渡すと、呼び出しが通ったか（答えが空でも）を足す。"""
    out = []
    for i in range(0, len(calls), chunk):
        data = S_AGG + encode(["(address,bool,bytes)[]"], [[(t, True, d) for t, d in calls[i:i + chunk]]])
        raw = bytes.fromhex(rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, "latest"], 30)[2:])
        rows = decode(["(bool,bytes)[]"], raw)[0]
        out += [r if ok and r else None for ok, r in rows]
        if oks is not None:
            oks += [ok for ok, _ in rows]
    return out


# ---------- 市場・値段・池 ----------

def load_markets(state, now):
    if state.get("mk") and now - state["mk_t"] < MARKETS_TTL:
        return state["mk"]
    out, lost, old = [], [], {m["name"]: m for m in state.get("mk") or []}
    for name, comp, usd_ref, pull in COMPS:
        allm, cf, inc, orc = multicall([(comp, cd(s)) for s in ("getAllMarkets()", "closeFactorMantissa()", "liquidationIncentiveMantissa()", "oracle()")])
        cf, inc = num(cf) or SUMER_CF, num(inc) or SUMER_INC      # Sumer 型は読む関数が無い（控えめな定数で上限を決め、儲けは試算で見る）
        if allm is None or not addr(orc):      # 12-27：読めない部屋だけを休ませる（前の一覧、無ければ市場なし。番号がずれないよう場所は残す）
            lost.append(name)
            out.append(old.get(name) or {"name": name, "comp": comp, "ref": usd_ref, "pull": pull, "cf": SUMER_CF, "inc": SUMER_INC, "oracle": ZERO, "ct": []})
            continue
        cts = [a.lower() for a in decode(["address[]"], allm)[0]]
        und = multicall([(c, cd("underlying()")) for c in cts if c not in NATIVE_C])
        it = iter(und)
        out.append({"name": name, "comp": comp, "ref": usd_ref, "pull": pull, "cf": cf, "inc": inc, "oracle": addr(orc),
                    "ct": [(c, None if c in NATIVE_C else addr(next(it))) for c in cts]})
    if not any(m["ct"] for m in out):
        raise ValueError("市場が読めない：" + "・".join(lost))
    state["mk"], state["mk_t"], state["mk_lost"] = out, now - MARKETS_TTL + MARKETS_RETRY_SEC if lost else now, lost
    return out


def pulls(m, skip=()):
    """値段を更新する呼び出し（だれでも呼べて、呼ぶ人は値を選べない。Bastion の値段の契約だけ）。清算の前に同じ取引で呼ぶ。skip の市場は除く。"""
    return [(m["oracle"], S_PULL + encode(["address"], [c])) for c, _ in m["ct"] if c not in skip] if m["pull"] else []


def before(m):
    """読む前に同じ eth_call の中で呼ぶもの：値段の更新（ある市場だけ）と、全市場の利息。"""
    return pulls(m) + [(c, cd("accrueInterest()")) for c, _ in m["ct"]]


def ask_liquidity(m, a):
    """余裕・不足を聞く呼び出し。Sumer 型の getAccountLiquidity は取り消されるので、増減 0 の getHypotheticalAccountLiquidity で聞く。"""
    if SUMER:
        return m["comp"], cd("getHypotheticalAccountLiquidity(address,address,uint256,uint256)", a, m["ct"][0][0], 0, 0)
    return m["comp"], cd("getAccountLiquidity(address)", a)


def told(g):
    """答え → (余裕, 不足)。読めなければ None。Sumer 型は 2 語、ふつうは (エラー番号, 余裕, 不足)。"""
    if SUMER:
        return (num(g), num(g, 1)) if num(g, 1) is not None else None
    return (num(g, 1), num(g, 2)) if num(g, 2) is not None and num(g) == 0 else None


def load_prices(mk):
    """{cToken: 最小単位あたりのドル}。オラクルの値は 1e36 ÷ 10^桁 の目盛り。ドルでない目盛りの市場（IOTX 建てなど）は usd_ref の値で割る。
    12-27：値段の更新を断った市場は m["no_pull"] に残す（1 つでも手順に入れると、清算の取引が丸ごと取り消しになる）。割った値は m["unit"] に残し、余裕の額の換算にも同じ値を使う。"""
    q = [x for m in mk for x in [*pulls(m), *((m["oracle"], cd("getUnderlyingPrice(address)", c)) for c, _ in m["ct"])]]
    oks, px = [], {}
    it = iter(zip(multicall(q, oks=oks), oks))
    for m in mk:
        m["no_pull"] = [c for (c, _), _p in zip(m["ct"], pulls(m)) if not next(it)[1]]
        raw = {c: num(next(it)[0]) or 0 for c, _ in m["ct"]}
        unit = 1.0
        if m["ref"]:
            ct, dec = m["ref"]
            unit = raw.get(ct, 0) * 10 ** dec / 1e36
        m["unit"] = unit or m.get("unit")                    # 読めない回は前の値（まだ 1 度も読めていなければ None＝換算できない）
        for c, v in raw.items():
            px[c] = v / 1e36 / unit if unit > 0 else 0.0
    return px


def cash_usd(px, token, raw):
    dec, ref = CASH[token]
    return raw * px.get(ref, 0.0) if ref else raw / 10 ** dec


def pools_of(state, a, b):
    """a と b の直の池 [(種類, 池, 手数料 bps, ルーター)]。残高の多い順に 3 つまで。種類 3＝集中流動性、2＝Uniswap v2 型。"""
    lo, hi = sorted((a, b))
    key = lo + "|" + hi
    c = state.setdefault("pools", {}).get(key)
    if c and "rows" in c and time.time() - c["t"] < POOLS_TTL:
        return best_pools(c["rows"], b == hi)
    q, tag = [], []
    for fac, style, keys in V3_FACTORIES:
        for k in keys:
            q.append((fac, cd("poolByPair(address,address)", a, b) if style == "alg" else cd("getPool(address,address,%s)" % style, a, b, k)))
            tag.append((3, 0, None))
    for fac, bps, router, flash in V2_FACTORIES:
        q.append((fac, cd("getPair(address,address)", a, b)))
        tag.append((2 if flash else 1, bps, router))
    found = [(t[0], addr(r), t[1], t[2]) for t, r in zip(tag, multicall(q)) if addr(r)]
    bal = multicall([(x, cd("balanceOf(address)", p[1])) for p in found for x in (lo, hi)]) if found else []
    rows = [[p, num(bal[2 * i]) or 0, num(bal[2 * i + 1]) or 0] for i, p in enumerate(found)]
    state["pools"][key] = {"t": time.time(), "rows": rows}
    return best_pools(rows, b == hi)


def best_pools(rows, to_hi):
    """12-27：覚えるのは両側の残高。上位 3 つは、呼ぶ向きの出る側の残高で選ぶ（前は最初に呼んだ向きの順を、逆向きでも 1 時間使っていた）。"""
    return [r[0] for r in sorted(rows, key=lambda r: -r[1 + to_hi]) if r[1] and r[2]][:3]


# ---------- 手順（共有の実行契約 live/shared/Executor.sol の Step） ----------

def st(to, data, cb=ZERO, bal=ZERO, pos=0):
    return (to, cb, bal, pos, data)


def enc_steps(steps):
    return encode([STEP + "[]"], [steps])


def sell(pool, tin, tout, me):
    """持っている tin を全部 tout に替える手順。量は契約が呼ぶ時の残高（端数を残さない）。v2 型はルーターを通す。"""
    kind, p, via = pool[0], pool[1], pool[3]
    z = tin < tout
    if kind == 3:
        return [st(p, S_V3SWAP + encode(["address", "bool", "int256", "uint160", "bytes"], [me, z, 0, SQRT_MIN if z else SQRT_MAX, b""]), cb=p, bal=tin, pos=68)]
    return [st(tin, cd("approve(address,uint256)", via, 0), bal=tin, pos=36),
            st(via, S_ROUTER + encode(["uint256", "uint256", "address[]", "address", "uint256"], [0, 0, [tin, tout], me, 2 ** 64]), bal=tin, pos=4)]


def v2_in(rs, zero_in, out, bps):
    rin, rout = (rs[0], rs[1]) if zero_in else (rs[1], rs[0])
    return rin * out * 10000 // ((rout - out) * (10000 - bps)) + 1 if out < rout else None


def plan(x, repay, me, rs):
    """案 x と返済額から [手順]・利益の通貨を作る。作れなければ None。
    x = {cd, cc（借入・担保の市場）, d, c（その通貨）, hops: [(池, 入る通貨, 出る通貨)...]（担保 → 借入）, tail: [同じ形]（残り → 現金）, flash: 池（同じ通貨のとき）, user}
    担保 → 借入の最後の池から先に借入の通貨を受け取り、呼び返しの中で「返済 → 担保を引き出す → 途中の交換 → 池へ払う」。残りが利益。"""
    d, c, hops = x["d"], x["c"], x["hops"]
    core = [st(d, cd("approve(address,uint256)", x["cd"], repay)), st(x["cd"], S_LIQ + encode(["address", "uint256", "address"], [x["user"], repay, x["cc"]])),
            st(x["cc"], cd("redeem(uint256)", 0), bal=x["cc"], pos=4)]
    if c == d:
        tok, (kind, p, bps, _) = d, x["flash"]
        a = (repay, 0) if x["flash0"] == d else (0, repay)
        if kind == 3:
            inner = encode(["uint256", "uint256", STEP + "[]"], [a[0], a[1], core])
            steps = [st(p, S_V3FLASH + encode(["address", "uint256", "uint256", "bytes"], [me, a[0], a[1], inner]), cb=p)]
        else:
            inner = enc_steps(core + [st(d, cd("transfer(address,uint256)", p, repay * 10000 // (10000 - bps) + 1))])
            steps = [st(p, S_V2SWAP + encode(["uint256", "uint256", "address", "bytes"], [a[0], a[1], me, inner]), cb=p)]
    else:
        for pool, tin, tout in hops[:-1]:
            core += sell(pool, tin, tout, me)
        (kind, p, bps, _), tok, tout = hops[-1]
        z = tok < tout
        if kind == 3:      # 受け取りを指定した交換：呼び返しの後で、契約が求められた分だけ払う
            steps = [st(p, S_V3SWAP + encode(["address", "bool", "int256", "uint160", "bytes"], [me, z, -repay, SQRT_MIN if z else SQRT_MAX, enc_steps(core)]), cb=p)]
        else:
            pay = v2_in(rs[p], z, repay, bps)
            if pay is None:
                return None
            inner = enc_steps(core + [st(tok, cd("transfer(address,uint256)", p, pay))])
            steps = [st(p, S_V2SWAP + encode(["uint256", "uint256", "address", "bytes"], [0 if z else repay, repay if z else 0, me, inner]), cb=p)]
    steps = [st(o, q) for o, q in x["pull"]] + steps
    for pool, tin, tout in x["tail"]:
        steps += sell(pool, tin, tout, me)
        tok = tout
    return steps, tok


def run_data(x, repay, min_profit, me, rs):
    p = plan(x, repay, me, rs)
    if p is None or p[1] not in CASH:
        return None, None
    sweep = [t for t in dict.fromkeys([x["c"], x["d"], *(h[2] for h in x["hops"] + x["tail"])]) if t != p[1]]
    return S_RUN + encode([STEP + "[]", "address", "uint256", "address[]"], [p[0], p[1], min_profit, sweep]), p[1]


def why_of(e):
    """取り消しの中身 → (理由, 見込みの利益)。最低利益を大きくして呼ぶので、成功は NoProfit(見込み, 最低) で返る。"""
    d = bytes.fromhex(e.data[2:]) if isinstance(e, RpcError) and e.data else b""
    if d[:4] == E_NOPROFIT and len(d) >= 68:
        return "profit", num(d[4:])
    if d[:4] == E_STEP:
        return "sim_revert_protocol", 0
    if d or "revert" in str(e).lower():
        return "sim_revert_protocol", 0
    return rpc_kind(e), 0


def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


# ---------- 借り手 ----------

def liquidity(m, users, acc=True):
    """(余裕, 不足)。acc なら同じ eth_call の中で先に全市場の accrueInterest を呼ぶ（利息を足した後の値）。→ {人: (余裕, 不足)}"""
    pre = before(m) if acc else []
    n = ACC_N if acc else CHUNK
    out, todo = {}, [users[i:i + n] for i in range(0, len(users), n)]
    while todo:
        part = todo.pop()
        calls = pre + [ask_liquidity(m, a) for a in part]
        try:
            got = multicall(calls, len(calls))[len(pre):]
        except RpcError:
            if len(part) == 1:
                raise
            got = None                                       # 12-27：まとめて断られたら、利息の有無によらず半分に割る（前は先頭の人を余裕 0、後ろの人を古いままにしていた）
        if got is None or acc and any(g is None for g in got) and len(part) > 1:      # 途中でガスが尽きると後ろが読めない → 半分に割る
            todo += [part[:len(part) // 2], part[len(part) // 2:]]
            continue
        for a, g in zip(part, got):
            if told(g):
                out[a] = told(g)
            elif not acc:
                out[a] = (0, 0)                                # 値段が古いなどで市場が断る人。清算も断られるので、次の全員読みまで見ない
    return out


def positions(m, user):
    """[{ct, und, bal, debt, ex, cash}]（利息を足した後）。"""
    pre = before(m)
    calls = pre + [q for c, _ in m["ct"] for q in ((c, cd("getAccountSnapshot(address)", user)), (c, cd("getCash()")))]
    got = multicall(calls, len(calls))[len(pre):]
    out = []
    for i, (c, u_) in enumerate(m["ct"]):
        s, cash = got[2 * i], got[2 * i + 1]
        if num(s, 3) is None:
            continue
        w = (0, num(s), num(s, 1), num(s, 2)) if SUMER else [num(s, j) for j in range(4)]       # Sumer 型の並びは（担保, 借金, 換算, 割引）
        if w[0] == 0 and (w[1] or w[2]):
            out.append({"ct": c, "und": u_, "bal": w[1], "debt": w[2], "ex": w[3], "cash": num(cash) or 0})
    return out


def choices(state, m, pos, px, user, res):
    """案を儲けの見込みの多い順に。返す額は「借金 × closeFactor」「担保 ÷ 報奨」「担保の市場の現金 ÷ 報奨」の小さい方。"""
    out = []
    inc = m["inc"] / E18
    for d in pos:
        for c in pos:
            if not d["debt"] or not c["bal"] or not px.get(d["ct"]) or not px.get(c["ct"]):
                continue
            coll = min(c["bal"] * c["ex"] // E18, c["cash"] if c["ct"] != d["ct"] else c["cash"] + d["debt"])
            cap = min(d["debt"] * m["cf"] / E18 * px[d["ct"]], coll * px[c["ct"]] / inc * 0.995)
            if cap < MIN_REPAY_USD:
                continue
            if d["und"] is None or c["und"] is None:           # 共有の契約はガスの通貨を受け取れない・払えない
                res["native_usd"] = round(max(res.get("native_usd", 0), cap), 2)
                continue
            out.append({"cd": d["ct"], "cc": c["ct"], "d": d["und"], "c": c["und"], "user": user, "pull": pulls(m, m.get("no_pull", ())), "cap": cap, "repay": int(cap / px[d["ct"]] * 0.999)})
    out.sort(key=lambda x: -x["cap"])
    full = []
    for x in out[:4]:
        full += routes(state, x)
    return full


def lend(ps):
    """先に受け取れる池だけ（種類 1 は呼び返しの名前が違い、売るだけに使う）。"""
    return [p for p in ps if p[0] != 1]


def routes(state, x):
    d, c, out = x["d"], x["c"], []
    if d == c:
        for h in CASH:
            if h == d:
                continue
            for p in lend(pools_of(state, d, h))[:2]:
                out += [{**x, "hops": [], "flash": p, "flash0": min(d, h), "tail": t} for t in tails(state, d)]
        return out[:4]
    ways = [[(p, c, d)] for p in lend(pools_of(state, c, d))[:2]]
    for h in CASH:
        if h in (c, d):
            continue
        b = lend(pools_of(state, h, d))[:2]
        a = pools_of(state, c, h)[:2] if b else []
        ways += [[(p, c, h), (q, h, d)] for p in a[:1] for q in b]
    for w in ways:
        out += [{**x, "hops": w, "tail": t} for t in tails(state, w[-1][1])]
    return out[:8]


def tails(state, tok):
    """残った通貨を換金できるお金に替える道。もう換金できるお金なら空。"""
    if tok in CASH:
        return [[]]
    out = []
    for h in CASH:
        out += [[(p, tok, h)] for p in pools_of(state, tok, h)[:1]]
    return out[:2]


def reserves(x):
    """最後の池が v2 型のときの残高（払う量を決めるため）。"""
    ps = [h[0][1] for h in x["hops"][-1:] if h[0][0] == 2]
    got = multicall([(p, cd("getReserves()")) for p in ps]) if ps else []
    return {p: (num(g), num(g, 1)) for p, g in zip(ps, got) if num(g, 1)}


def simulate(x, repay, px, gas_price):
    """案 1 つを本番と同じ形で動かす → (行, 理由)。"""
    rs = reserves(x)
    if any(h[0][0] == 2 and h[0][1] not in rs for h in x["hops"][-1:]):
        return None, "no_route"
    frm, me, over = DRY_OWNER, DRY_ADDR, [{DRY_ADDR: {"code": RUNTIME}}]
    if not OVERRIDE_OK:                                      # 仮の置き場所を使えないチェーン：共有の契約が置かれた後に、本物の番地と owner で試す
        me, over = executor(), []
        if not me:
            return None, "no_executor"
        frm = addr(bytes.fromhex(rpc("eth_call", [{"to": me, "data": "0x" + cd("owner()").hex()}, "latest"])[2:]))
    data, tok = run_data(x, repay, 2 ** 200, me, rs)
    if data is None:
        return None, "no_route"
    tx = {"from": frm, "to": me, "data": "0x" + data.hex(), "gas": hex(SIM_GAS)}
    try:
        rpc("eth_call", [tx, "latest"] + over, 30)
        return None, "sim_revert_protocol"
    except RpcError as e:
        kind, got = why_of(e)
        if kind != "profit":
            return None, kind
    if not px.get(NATIVE_REF) or not px.get(CASH[tok][1] or NATIVE_REF):      # 12-27：利益の通貨の値段が分からない回は、0 ドルとみなさない
        return None, "price_unreliable"
    usd = cash_usd(px, tok, got)
    gas = GAS_FALLBACK
    if usd > 0:
        try:
            t2 = {**tx, "data": "0x" + run_data(x, repay, 1, me, rs)[0].hex()}
            t2.pop("gas")
            gas = int(rpc("eth_estimateGas", [t2, "latest"] + over, 30), 16)
        except Exception:  # noqa: BLE001
            pass
    cost = gas * gas_price * px[NATIVE_REF] + L1_USD
    return {"x": x, "rs": rs, "repay": repay, "token": tok, "profit_raw": got, "profit_usd": round(usd, 4), "gas": gas, "gas_usd": round(cost, 5),
            "net_usd": round(usd - cost, 4)}, None


def best_of(state, m, x_list, px, gas_price, until):
    best, whys, n = None, {}, 0
    for x in x_list:
        for part in (1.0, 0.4, 0.1):
            if n >= MAX_TRY or time.time() > until:
                break
            repay = int(x["repay"] * part)
            if x["cap"] * part < MIN_REPAY_USD or (best and x["cap"] * part * (m["inc"] / E18 - 1) <= best["net_usd"]):
                continue
            n += 1
            row, why = simulate(x, repay, px, gas_price)
            if row and (best is None or row["net_usd"] > best["net_usd"]):
                best = row
            if why:
                whys[why] = whys.get(why, 0) + 1
    return best, max(whys, key=whys.get) if whys else "sim_negative"


def min_profit_for(row, px):
    """契約に渡す最低利益：見込みの半分と、ガス代の 1.5 倍の大きい方（見込みは超えない）。"""
    one = cash_usd(px, row["token"], 1)
    return max(1, min(max(row["profit_raw"] // 2, int(row["gas_usd"] * 1.5 / one) + 1), row["profit_raw"]))


# ---------- ログ ----------

def follow(state, res, head):
    """借入のログで借り手を足し、他人の清算で「先に見えていたか」を残す。新しい側の後で、古い側へも少しずつ。"""
    mk, tip = state["mk"], head - 1
    owner = {c: i for i, m in enumerate(mk) for c, _ in m["ct"]}
    addrs = list(owner)
    state.setdefault("fwd", max(0, head - FWD_START))
    state.setdefault("back", state["fwd"] - 1)
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})

    def read(frm, to):
        logs = []
        try:
            for j in range(0, len(addrs), LOG_ADDRS):
                logs += rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to), "address": addrs[j:j + LOG_ADDRS], "topics": [[T_BORROW, T_LIQ]]}], 20) or []
        except Exception as e:  # noqa: BLE001
            kind = rpc_kind(e)
            fail(res, kind, "logs:" + str(e)[:120])
            state["chunk"] = max(MIN_CHUNK, state.get("chunk", LOG_CHUNK) // 2)
            return None
        state["chunk"] = min(LOG_CHUNK, state.get("chunk", LOG_CHUNK) * 5 // 4 + 1)
        return logs
    for _ in range(FWD_LOOPS):
        frm, to = state["fwd"], min(tip, state["fwd"] + state.get("chunk", LOG_CHUNK) - 1)
        if frm > to:
            break
        logs = read(frm, to)
        if logs is None:
            break
        state["fwd"] = to + 1
        for lg in logs:
            i, d = owner.get(lg["address"].lower()), bytes.fromhex(lg["data"][2:])
            if i is None or len(d) < 64:
                continue
            if lg["topics"][0] == T_BORROW:
                add(state, i, addr(d))
                continue
            user, blk = addr(d[32:]), int(lg["blockNumber"], 16)
            add(state, i, user)
            seen = [e for e in state.get("episodes", []) if e["i"] == i and e["user"] == user and e["block"] < blk <= e.get("gone_block", blk)]      # 12-27：治った後の別の清算は含めない
            race = "won_race" if seen else "lost_race" if state.get("first_block", head) < blk else "unknown"
            cum[race] += 1
            if race == "lost_race":
                fail(res, "race_lost")
            state["takes"] = (state.get("takes") or [])[-19:] + [{"block": blk, "tx": lg["transactionHash"], "market": mk[i]["name"], "user": user, "by": addr(d), "race": race}]
    for _ in range(BACK_LOOPS):
        to = state["back"]
        frm = max(BACK_FLOOR, to - state.get("chunk", LOG_CHUNK) + 1)
        if to < frm:
            break
        logs = read(frm, to)
        if logs is None:
            break
        state["back"] = frm - 1
        for lg in logs:
            if lg["topics"][0] == T_BORROW:
                add(state, owner.get(lg["address"].lower()), addr(bytes.fromhex(lg["data"][2:])))
    res["log_behind"], res["log_back"] = max(0, tip - state["fwd"] + 1), max(0, state["back"] - BACK_FLOOR + 1)


def add(state, i, user):
    if i is None or not user:
        return
    d = state.setdefault("users", {}).setdefault(str(i), {})
    if user not in d:
        d[user] = None                                       # まだ余裕を読んでいない人


# ---------- 1 回 ----------

def check(state, res, full):
    """余裕を読み直す。全員は保存された値で（10 分ごと）、余裕の少ない人・新しい人・順番に回す人は利息を足した後の値で。
    戻り値＝割れている [(市場の番号, 人, 不足ドル)]（利息を足した後の値だけ）と、割れていないと読めた {(市場の番号, 人)}。"""
    short, near, well = [], [], set()
    for i, m in enumerate(state["mk"]):
        d, unit = state.setdefault("users", {}).setdefault(str(i), {}), m.get("unit")
        if not m["ct"] or not unit:                          # 12-27：一覧か換算の値が読めない部屋は、この回は見ない（前の余裕を残す）
            continue

        def put(got):
            for a, v in got.items():
                d[a] = [round(v[0] / E18 / unit, 4), round(v[1] / E18 / unit, 4)]
            res["read"] = res.get("read", 0) + len(got)
        new = [a for a, v in d.items() if v is None]
        put(liquidity(m, list(d) if full else new[:CHUNK * 4], False))
        live = sorted((a for a, v in d.items() if v and (v[0] or v[1])), key=lambda a: d[a][0] - d[a][1])
        cur = state.setdefault("cursor", {}).get(str(i), 0)
        turn = live[cur:cur + TURN_N]
        state["cursor"][str(i)] = cur + TURN_N if cur + TURN_N < len(live) else 0
        still = [e["user"] for e in state.get("episodes", []) if e["i"] == i and "gone_block" not in e and e["user"] in d]      # 12-27：開いている機会の人は必ず読み直す
        got = liquidity(m, list(dict.fromkeys(still + live[:HOT_N] + turn)))
        put(got)
        short += [(i, a, v[1] / E18 / unit) for a, v in got.items() if v[1]]      # 丸める前の値で決める（割れた直後の小さい不足を健全にしない）
        well |= {(i, a) for a, v in got.items() if not v[1]}
        near += [{"market": m["name"], "user": a, "margin_usd": d[a][0]} for a, v in got.items() if not v[1]]
    state["nearest"] = sorted(near, key=lambda x: x["margin_usd"])[:5]
    return short, well


def _step(state, res):
    t0 = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    state.setdefault("first_block", head)
    try:
        mk = load_markets(state, t0)
    except ValueError as e:
        fail(res, "market_config_bad", e)
        res["errors"] += 1
        return
    for i, m in enumerate(mk):
        for a in SEEDS.get(m["name"], ()):
            add(state, i, a)
    if state.get("mk_lost"):
        fail(res, "market_config_bad", "市場が読めない：" + "・".join(state["mk_lost"]))
    px = load_prices(mk)                                     # 余裕の額もオラクルと同じ目盛り。ドルでない市場は、この時に読んだ m["unit"] で換算する
    full = t0 - state.get("full_t", 0) > FULL_EVERY_SEC
    short, well = check(state, res, full)
    if full:
        state["full_t"] = t0
    skip = {k: v for k, v in state.get("skip", {}).items() if v > t0}
    eps = state.setdefault("episodes", [])
    ends = [e for e in eps if "gone_block" not in e and (e["i"], e["user"]) in well]      # 12-27：割れていないと読めた人だけを終わりにする（読めなかった・見る枠の外、は続き）
    end = int(rpc("eth_blockNumber", []), 16) if ends else head      # 読んだ後の高さ（head は回の始め。その間に入った清算を「治った後」にしない）
    for e in ends:
        e["gone_block"] = end
    todo = [x for x in sorted(short, key=lambda x: -x[2]) if f"{x[0]}|{x[1]}" not in skip]
    gas_price, pos, done = int(rpc("eth_gasPrice", []), 16) if todo else 0, 0, 0
    now_short = {f"{i}|{a}" for i, a, _ in short}
    lost = state["unread"] = {k: n for k, n in state.get("unread", {}).items() if k in now_short}

    def later(key, n):                                       # 12-27：値段・借金・試算が読めなかっただけの人。塵や「だめだった」とは分け、続くたびに 1・2・4… 分だけ休ませる
        lost[key], skip[key] = n + 1, t0 + min(6 * 3600, UNREAD_SEC * 2 ** n)
    for i, a, sf in todo:
        if done >= MAX_TODO or time.time() - t0 > STEP_BUDGET_SEC:
            break
        m, key = mk[i], f"{i}|{a}"
        if gas_price <= 0 or not px.get(NATIVE_REF) or not any(px.get(c) for c, _ in m["ct"]):      # 12-27：ガス代が数えられないか、部屋の値段が丸ごと読めない回。休ませず、次の回に見直す
            fail(res, "price_unreliable")
            continue
        ps, tries = positions(m, a), lost.pop(key, 0)
        xs = choices(state, m, ps, px, a, res)
        if not xs:
            if not any(p["debt"] for p in ps) or any(not px.get(p["ct"]) for p in ps):
                later(key, tries)
                fail(res, "price_unreliable")
            else:
                skip[key] = t0 + 6 * 3600                    # 担保が無い・塵・ガスの通貨・売る道なし
                fail(res, "dust_skipped")
            continue
        done += 1
        res["opportunities"] += 1
        row, why = best_of(state, m, xs, px, gas_price, t0 + STEP_BUDGET_SEC)
        if row is None or row["net_usd"] < MIN_NET_USD:
            kind = why if row is None else "sim_negative" if row["net_usd"] <= 0 else "dust_skipped"
            fail(res, kind)
            state["misses"] = (state.get("misses") or [])[-7:] + [{"market": m["name"], "user": a, "why": kind, "net_usd": row and row["net_usd"], "cap_usd": round(xs[0]["cap"], 2)}]
            if kind == "price_unreliable" or kind.startswith("rpc_"):
                later(key, tries)
            else:
                skip[key] = t0 + SKIP_SEC
            continue
        pos += 1
        seen = {"market": m["name"], "user": a, "d": row["x"]["cd"], "c": row["x"]["cc"], "repay_usd": round(row["repay"] * px[row["x"]["cd"]], 2),
                "net_usd": row["net_usd"], "profit_usd": row["profit_usd"], "gas_usd": row["gas_usd"], "token": row["token"]}
        if not res.get("candidate") or row["net_usd"] > res["candidate"]["net_usd"]:
            res["candidate"] = seen
        ep = next((e for e in eps if e["i"] == i and e["user"] == a and "gone_block" not in e), None)
        if ep is None or row["net_usd"] > 1.1 * ep["sent_net"] or t0 - ep["sent_ts"] >= RESEND_SEC:
            me = executor()
            if me:                                           # 番地が分からない間（共有の契約がまだ無い）は、プラスを数えるだけで依頼は出さない
                data, _ = run_data(row["x"], row["repay"], min_profit_for(row, px), me, row["rs"])
                res.setdefault("intents", []).append({"chain": CHAIN, "why": f"{m['name']} の清算 {a[:10]} 純益 {row['net_usd']:.3f} ドル", "data": "0x" + data.hex()})
                if ep:
                    ep.update({"sent_net": row["net_usd"], "sent_ts": t0})
        if ep is None:                                       # 続いている同じ機会は 1 回だけ数える。sent_ts は依頼を出した時だけ（12-27。契約の番地が来た回にすぐ出す）
            eps.append({"i": i, "user": a, "block": head, "net_usd": row["net_usd"], "sent_net": row["net_usd"], "sent_ts": t0 if me else 0})
            res["sim_positive_step"] += 1
            res["positive"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + row["net_usd"], 4)
    if not todo:
        fail(res, "no_opportunity")
    state["skip"] = skip
    state["episodes"] = [e for e in eps if "gone_block" not in e or head - e["gone_block"] < 50_000][-60:]
    if not res.get("intents"):
        follow(state, res, head)
    res.update({"head": head, "markets": sum(len(m["ct"]) for m in mk), "borrowers": sum(len(v) for v in state["users"].values()), "short_accounts": len(short),
                "sim_positive_now": pos, "nearest_usd": state.get("nearest"), "misses": state.get("misses"), "race_cum": state.get("race_cum"),
                "last_takes": (state.get("takes") or [])[-5:], "last_episodes": state["episodes"][-3:], "sec": round(time.time() - t0, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        fail(res, rpc_kind(e))
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"
