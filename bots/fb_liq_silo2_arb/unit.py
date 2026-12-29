"""fb_liq_silo2_arb：Arbitrum の Silo v2 の 3 市場（115・145・152 番。借入はどれも USDC）の清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：earner-pc（Claude Opus 5.6、2026-12-24）。実資金なし・送信なし・鍵なし。
まねた相手：契約 0xa8fcef0f8959befccd10060df57e51fad3fb44cc（送り主 0xe15aa18ec20a2bd677e3dae67256f5cbe2c6f16a、関数 0x169a379e）
証拠の取引（この単位の 115 番 PENDLE／USDC、ブロック 530254001、12-05）：0xcd3283294d13cd93715e0f69b56f6a1c39ecee570613bb74db70e4fb815a2ab1
  USDC 376.297778 を返して清算 → 担保の PENDLE を 0.05% などのプールで売る → 契約に **+34.664077 USDC**、ガス 0.002055 ETH（約 3 ドル）。同じ 10 時間にほか 6 件は +0.06〜0.73 USDC。
  この単位は同じ手順（借りる → hook の liquidationCall → 担保を USDC に戻す → 返す）を、同じ形の 145・152 番にも行う。**145・152 番で清算した相手はまだ見つかっていない。**
なぜ見る値打ちがあるか（12-24 02:50 に公開 RPC で読んだ数字。健全度は市場の合計で、借り手ごとの値はまだ読めていない）：
  115 番：借金 4,358 USDC・年率 16%・担保 PENDLE 8,956・線 0.70・上乗せ 9%・合計の健全度 1.41（値動きで割れる）
  145 番：借金 7,293 USDC・年率 5%・担保 満期の過ぎた PT-sUSDai 7,901（窓口の値段は 1 に固定）・線 0.93・上乗せ 3.5%・合計の健全度 1.008 → 利息だけで 約 52 日
  152 番：借金 7,711 USDC・年率 36%・同じ形の PT 10,850・線 0.93・上乗せ 5%・合計の健全度 1.308 → 約 276 日
  145・152 番は担保の値段が動かず借金だけが増えるので、割れる日を前もって計算できる（due）。上乗せは固定なので、割れた最初の瞬間から利益になる（割引が 0 から始まる Euler と違う）。
  清算が本当に通ることは、試算の中だけで線を割った借り手を作って確かめた（同じ Silo v2 でも Ethereum の 181 番と Avalanche の 142 番は報酬の係が必ず取り消す）。
12-25 11:36 に、自分の契約（SiloArbLiquidator）をやめて、共有の実行契約（live/shared/Executor.sol）に手順を渡す形へ書き直した（置く費用が要らない。Arbitrum は審査済みの単位が同じ契約を使う）。手順は run_data。
元手：要らない（Morpho のフラッシュローン、手数料 0）。
期待値：152 番の 0x4c96fc60…（借金 87 USDC）が 2026-12-29 19:30 JST ごろに割れて 約 +2.40 USDC、145 番の 0x47ee6ce4…（借金 7,294 USDC）が 2027-02-12 16:10 JST ごろに割れて 1 回 約 +91.8 USDC（どちらもガスの前。今の利率のまま時刻だけ進めた本物の状態での試算、12-25 11:36。未実現）。115 番は PENDLE の値下がりの日に 1 件 0〜35 ドル。
うまくいっている印：due の日数が毎日 1 ずつ減る。割れた時に sim_positive_step が 1 以上になり、依頼が出る。
だめな印：割れたのに candidates の why が NoProfit 以外で続く。race_cum.lost_race だけが増える。scan.back が動かない。
待っている出来事：2026-12-29 19:30 JST ごろの 152 番（最後に起きた清算は 12-05 の 115 番、ブロック 530,254,001）。一度きり：いいえ。
やること（1 回 = 60 秒ごと）：①借金の持ち分の移動のログで借り手を集める ②全員の健全度と、線までの日数（due）を出す ③hook.maxLiquidation が 0 でない人を、道ごと・大きさごとに試算する
  ④ガスの後プラスなら positive（同じ人の同じ機会は 1 回だけ）⑤他人の清算と見比べて won_race / lost_race / unknown を数える。
割り込みはしない。自己完結（他の bot を import しない）。他人の利益は est_net_usd に数えない。
"""
import json
import math
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 60
ENABLED = True
NAME = "fb_liq_silo2_arb"
CHAIN = "arbitrum"
RELAY = "http://127.0.0.1:8545/paper/arbitrum"

USDC = "0xaf88d065e77c8cc2239327c5edb3a432268e5831"
WETH = "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"
PENDLE = "0x0c880f6761f1af8d9aa9c466984b80dab9a8c9e8"
SY = "0x30ccf4bbee313fcd19f3e295b3ba2920a24e2f62"            # Pendle の SY-sUSDai。145・152 番の YT.SY() はどちらもこれ（12-25 11:33 に読んだ）
SUSDAI = "0x0b2b2b2076d95dda7817e785989fe353fe955ef9"
MORPHO = "0x6c247b1f6182318877311737bac0844baa518f5e"
ETH_USD_FEED = "0x639fe6ab55c921f74e7fac1ee960c0b6293ba612"   # Chainlink ETH/USD（8 桁）
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
CURVE = "0xa7cf5543a27badc3a74d51ea0a02e84799140e4e"          # sUSDai(0) / USDC(1)。12-24 の残高 634,380・359,485
P_PW05, P_PW30 = "0xb08a8794a5d3ccca3725d92964696858d3201909", "0xdbaeb7f0dfe3a0aafd798ccecb5b22e708f7852c"      # PENDLE/WETH 0.05%・0.3%（証拠の取引と同じ売り場の系）
P_PU30 = "0xc6af8e73e2261264ef95466b97b13e03bd88165e"         # PENDLE/USDC 0.3%
P_WU05 = "0xc6962004f452be9203591991d15f6b388e09e8d0"         # WETH/USDC 0.05%（証拠の取引と同じ）
# Hop = (プール, 種類, i, j, 受け取る通貨)。種類 0 = Uniswap v3、1 = Curve、2 = 満期の過ぎた PT を元の通貨に戻す（プールの欄は YT）
def _pt(yt):
    return [[(yt, 2, 0, 0, SUSDAI), (CURVE, 1, 0, 1, USDC)]]


# 番号 → 番地の組。coll_silo は番地そのものが「貸し出してよい担保」の持ち分、protected は「貸し出さない担保」の持ち分
MARKETS = {
    "115": {"silo": "0x86b1c293e56cbac04d9c15a1af2ef1d2050ff6cd", "coll_silo": "0xfc1ac64e5afd67465b29d14d0dc1d1d081016394", "protected": "0x31c10c08211759d96a6dcbce390b9e8e060447bb",
            "debt": "0x4eec46ea6782dc173c04119507ac44136aa65eb5", "hook": "0x20deb7395f88a18af2eb51a0c3053f15c1781933", "oracle": "0x05b843ed02a097c242fed3d5cc40564f536b8d48",
            "config": "0x6a00c0a19b51f55c1fa8b21fe956aa1b339073cc", "coll": PENDLE,
            "routes": [[(P_PW05, 0, 0, 0, WETH), (P_WU05, 0, 0, 0, USDC)], [(P_PW30, 0, 0, 0, WETH), (P_WU05, 0, 0, 0, USDC)], [(P_PU30, 0, 0, 0, USDC)]]},
    "145": {"silo": "0xdc1ab820c92735e7a5e48f10fa3d8424ec47a93e", "coll_silo": "0xefa3b356ff48f8e234f2eb1157e43115468d191a", "protected": "0x1da318ac10556dfee85262ffb4e13cd3ebfee1d4",
            "debt": "0xa171167e3d14ca09abce1e424099422da8165e3d", "hook": "0x92ff1497bae8914057c2ffa3eb6c495d9d9812e9", "oracle": "0xc74c8d10c7db44913c03398eab054538deee8523",
            "config": "0xe6eb6926e17e504f71f46adf60443ec2f716de99", "coll": "0x936f210d277bf489a3211cef9ab4bc47a7b69c96", "routes": _pt("0x8dc95c58a25a0e0e041d5fa715a2bdcb3d74ac1a")},
    "152": {"silo": "0x84ed0f5586ba014a1e7300cd8bf5eb905d9f1b26", "coll_silo": "0x0449d2b62ca64411a3bf0364787f599071660e92", "protected": "0xa09aaf9ab1e6008554e158f7f1b843f6d7f7110d",
            "debt": "0x2ef3c48e2cae249720e694bb5a2eafbb86bdcfc7", "hook": "0xae453ac5d7d213ee38cb5f9804c21f9118277266", "oracle": "0x51ff9e921fd78b86ee59ae25ae855aa98f0b1d46",
            "config": "0xb6c4fcebf4b865a2234cd32b4d5f69a471260de3", "coll": "0x1bf1311fcf914a69dd5805c9b06b72f80539cb3f", "routes": _pt("0x214d1950027863f5e1ec6369797d9a51ef1bb66f")},
}
# 12-24 06:40：直近 約 15 日（531,160,001〜536,060,000）に一部を返した人のうち、借金が 0.8 USDC より多い 5 人（合計 約 2,436 USDC。115 番の借金 4,358 の 56%）
SEED_USERS = {"115": ("0x47e05bb20a14c9a27fa8706af83fff7a480de47f", "0x8bc6b3fd67be8d0ad383b71e6f6b1fbafe0716e8", "0x26a92d07ac9215f50171c84e48383350595090a5",
                      "0x07f616983f89734689f8e3f9d3f8c593ad53920b", "0xdedc8073e380c306627190ec146a3cbdc3a92832"), "145": (), "152": ()}
BY_DEBT = {m["debt"]: k for k, m in MARKETS.items()}
SEED_BLOCK = 536_044_000     # 新しい側はここから、古い側はここまで
FIRST_BLOCK = 320_000_000    # 古い側の底。12-24 06:31 に eth_getCode で確かめた：3 市場の借金の契約は 320,000,000 ではまだ無く、340,000,000（115）・380,000,000（145）・420,000,000（152）にはある
LOG_CHUNK, MIN_CHUNK = 5000, 100                  # 新しい側。Arbitrum の提供元は 100 まで断ることがある
BACK_CHUNK, BACK_MIN = 50_000, 1000               # 古い側は広く読む（番地で絞るので数は少ない）
FWD_CHUNKS, BACK_CHUNKS = 6, 12                  # 12-24 06:40：古い側 4 → 12（3.3 時間で 1,490 万ブロックしか進まず、借り手が 0 人のままだった）
LOG_LAG = 2
MC_CHUNK = 100
ASK_GAP, ASK_MAX = 30, 10  # 割れたままの人の依頼を出し直す間隔（秒）と、同じ機会の回数の上限（空振りのガス代を抑える）
MAX_CANDIDATES = 4
WATCH_DUE_SEC, WATCH_SEC, WATCH_GAP_SEC, WATCH_MAX = 600, 40, 1.0, 40      # 利息で割れるまで 10 分以内の人がいれば、その回の中で 1 秒おきに 40 秒まで聞き続ける。同じ人は 40 回まで（割れない理由がほかにある人で毎回止まらない）
MIN_WATCH_DEBT = 5.0         # これより小さい借金（USDC）は待たない
MIN_DEBT = 1_000_000         # 1 USDC より小さい借金は見ない
PAD_BPS = 10                 # 返す額の上限に足す余裕（0.1%）。読んだ額ちょうどだと、次の秒の利息で「全額に足りない」（FullLiquidationRequired）と取り消される
SIZES = ((1, 1), (1, 3), (1, 10))
GAS_USED = 1_800_000         # 証拠の取引は 1,788,057
SIM_GAS = 8_000_000
DRY_ADDR = "0x00000000000000000000000000000000000fb51a"
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"   # RUNTIME に埋め込んである owner
SQRT_MIN, SQRT_MAX = 4295128740, 1461446703485210103287273052203988822378723970341
Z = "0x" + "0" * 40


def kec(b):
    k = keccak.new(digest_bits=256)
    k.update(b)
    return k.digest()


def sel(sig):
    return "0x" + kec(sig.encode()).hex()[:8]


STEP = "(address,address,address,uint256,bytes)"          # 共有の実行契約の手順：(to, cb, balToken, pos, data)
SEL_RUN = sel(f"run({STEP}[],address,uint256,address[])")
S_MAXLIQ, S_MAXREPAY, S_QUOTE = sel("maxLiquidation(address)"), sel("maxRepay(address)"), sel("quote(uint256,address)")
S_PREVIEW = sel("convertToAssets(uint256,uint8)")
S_CONFIG, S_RATE = sel("getConfig(address)"), sel("getCurrentInterestRate(address,uint256)")
T_TRANSFER = "0x" + kec(b"Transfer(address,address,uint256)").hex()
T_LIQ = "0x3a84f64446e8eada995aa9da2ddbfcd9b5d5d650503b19f024096d04c05ef2a9"      # Silo v2 の清算の印（ledger/batch-20261223-1525。Aave と同じ名前だが引数が違う）
ZERO32 = "0x" + "0" * 64
E_NOPROFIT, E_STEP = sel("NoProfit(uint256,uint256)"), sel("StepFailed(uint256,bytes)")
ERRORS = {sel(x): x.split("(")[0] for x in ("NotOwner()", "BadCaller()", "BadPos()", "TokenFailed(address)", "UserIsSolvent()", "FullLiquidationRequired()", "NoDebtToCover()", "NotEnoughLiquidity()")}
FIRST_SELL = 2               # 借りた後の手順の番号：0 承認・1 清算・2 から売り
# 共有の実行契約 live/shared/Executor.sol の実行後バイトコード（solc 0.8.24・optimizer 200。owner は DRY_OWNER）。テストが、ソースと一致することを確かめる
RUNTIME = "0x608060405234801561000f575f80fd5b50600436106100f0575f3560e01c80638da5cb5b11610093578063cf7ea19611610063578063cf7ea19614610165578063e9cbafb0146101f0578063f04f270714610203578063fa461e3314610131575f80fd5b80638da5cb5b1461018b578063920f5c84146101ca5780639a3adb86146101dd578063a1d48336146101f0575f80fd5b806323e30c8b116100ce57806323e30c8b146101445780632c8958f61461013157806331f5707214610165578063839006f214610178575f80fd5b806310d1e85c146100f45780631b11d0ff1461010957806323a69e7514610131575b5f80fd5b610107610102366004610ff4565b610216565b005b61011c610117366004611058565b610271565b60405190151581526020015b60405180910390f35b61010761013f3660046110ce565b6102e2565b61015761015236600461111c565b61031e565b604051908152602001610128565b610107610173366004611174565b6103a9565b6101076101863660046111bb565b6103f9565b6101b27f00000000000000000000000000000000000000000000000000000000000fb0e481565b6040516001600160a01b039091168152602001610128565b61011c6101d836600461121d565b6104d8565b6101076101eb3660046112ed565b6105b2565b6101076101fe3660046110ce565b610898565b610107610211366004611362565b6108ce565b5f546001600160a01b03163314158061023857506001600160a01b0385163014155b156102565760405163379aa0fb60e11b815260040160405180910390fd5b61026a610265828401846115e0565b610980565b5050505050565b5f80546001600160a01b03163314158061029457506001600160a01b0384163014155b156102b25760405163379aa0fb60e11b815260040160405180910390fd5b6102c1610265838501856115e0565b6102d587336102d0888a61162d565b610c4e565b5060019695505050505050565b5f546001600160a01b0316331461030c5760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610d3c565b50505050565b5f80546001600160a01b03163314158061034157506001600160a01b0387163014155b1561035f5760405163379aa0fb60e11b815260040160405180910390fd5b61036e610265838501856115e0565b61037d86336102d0878961162d565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99695505050505050565b5f546001600160a01b031633146103d35760405163379aa0fb60e11b815260040160405180910390fd5b5f806103e183850185611646565b915091506103ee81610980565b61026a823387610c4e565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e41614610442576040516330cd747160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201526104d59082907f00000000000000000000000000000000000000000000000000000000000fb0e4906001600160a01b038316906370a0823190602401602060405180830381865afa1580156104ac573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104d09190611692565b610e32565b50565b5f80546001600160a01b0316331415806104fb57506001600160a01b0384163014155b156105195760405163379aa0fb60e11b815260040160405180910390fd5b610528610265838501856115e0565b5f5b898110156105a1576105998b8b83818110610547576105476116a9565b905060200201602081019061055c91906111bb565b3389898581811061056f5761056f6116a9565b905060200201358c8c86818110610588576105886116a9565b905060200201356102d0919061162d565b60010161052a565b5060019a9950505050505050505050565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000fb0e416146105fb576040516330cd747160e01b815260040160405180910390fd5b825f03610629576040516331708d5960e01b81525f6004820152600160248201526044015b60405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038616906370a0823190602401602060405180830381865afa15801561066d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106919190611692565b90506106a061026587896116bd565b5f80546001600160a01b03191660011781556040516370a0823160e01b81523060048201526001600160a01b038716906370a0823190602401602060405180830381865afa1580156106f4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107189190611692565b9050610724858361162d565b81101561076657818111610738575f610742565b61074282826116c9565b6040516331708d5960e01b8152600481019190915260248101869052604401610620565b610791867f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b5f5b8381101561088d575f8585838181106107ae576107ae6116a9565b90506020020160208101906107c391906111bb565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610807573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061082b9190611692565b9050801561088457610884868684818110610848576108486116a9565b905060200201602081019061085d91906111bb565b7f00000000000000000000000000000000000000000000000000000000000fb0e483610e32565b50600101610793565b505050505050505050565b5f546001600160a01b031633146108c25760405163379aa0fb60e11b815260040160405180910390fd5b61031884848484610e8b565b5f546001600160a01b031633146108f85760405163379aa0fb60e11b815260040160405180910390fd5b610907610265828401846115e0565b5f5b8781101561088d57610978898983818110610926576109266116a9565b905060200201602081019061093b91906111bb565b3387878581811061094e5761094e6116a9565b905060200201358a8a86818110610967576109676116a9565b905060200201356104d0919061162d565b600101610909565b5f5b8151811015610c4a575f82828151811061099e5761099e6116a9565b60200260200101516080015190505f6001600160a01b03168383815181106109c8576109c86116a9565b6020026020010151604001516001600160a01b031614610b21575f8383815181106109f5576109f56116a9565b602090810291909101015160409081015190516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a48573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a6c9190611692565b90505f848481518110610a8157610a816116a9565b60200260200101516060015190508251816020610a9e919061162d565b1115610abd576040516312acd44f60e31b815260040160405180910390fd5b5f5b6020811015610b1d57610ad381601f6116c9565b610ade9060086116dc565b83901c60f81b84610aef838561162d565b81518110610aff57610aff6116a9565b60200101906001600160f81b03191690815f1a905350600101610abf565b5050505b5f6001600160a01b0316838381518110610b3d57610b3d6116a9565b6020026020010151602001516001600160a01b031614610b7a57828281518110610b6957610b696116a9565b602002602001015160200151610b7d565b60015b5f806101000a8154816001600160a01b0302191690836001600160a01b031602179055505f80848481518110610bb557610bb56116a9565b60200260200101515f01516001600160a01b031683604051610bd79190611715565b5f604051808303815f865af19150503d805f8114610c10576040519150601f19603f3d011682016040523d82523d5f602084013e610c15565b606091505b509150915081610c3c578381604051636f43605f60e01b8152600401610620929190611730565b505050806001019050610982565b5050565b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663095ea7b360e01b17905251610ca79190611715565b5f604051808303815f865af19150503d805f8114610ce0576040519150601f19603f3d011682016040523d82523d5f602084013e610ce5565b606091505b5091509150811580610d1357505f8151118015610d13575080806020019051810190610d119190611769565b155b1561026a57604051631134d22160e31b81526001600160a01b0386166004820152602401610620565b338115610d5257610d52610265838501856115e0565b5f851315610dc457610dc4816001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d99573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610dbd9190611788565b8287610e32565b5f84131561026a5761026a816001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610e0b573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2f9190611788565b82865b6040516001600160a01b038381166024830152604482018390525f91829186169060640160408051601f198184030181529181526020820180516001600160e01b031663a9059cbb60e01b17905251610ca79190611715565b335f8080610e9b858701876117a3565b925092509250610eaa81610980565b8215610f1e57610f1e846001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610eef573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f139190611788565b856104d08b8761162d565b8115610f9257610f92846001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa158015610f63573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f879190611788565b856104d08a8661162d565b5050505050505050565b6001600160a01b03811681146104d5575f80fd5b5f8083601f840112610fc0575f80fd5b5081356001600160401b03811115610fd6575f80fd5b602083019150836020828501011115610fed575f80fd5b9250929050565b5f805f805f60808688031215611008575f80fd5b853561101381610f9c565b9450602086013593506040860135925060608601356001600160401b0381111561103b575f80fd5b61104788828901610fb0565b969995985093965092949392505050565b5f805f805f8060a0878903121561106d575f80fd5b863561107881610f9c565b95506020870135945060408701359350606087013561109681610f9c565b925060808701356001600160401b038111156110b0575f80fd5b6110bc89828a01610fb0565b979a9699509497509295939492505050565b5f805f80606085870312156110e1575f80fd5b843593506020850135925060408501356001600160401b03811115611104575f80fd5b61111087828801610fb0565b95989497509550505050565b5f805f805f8060a08789031215611131575f80fd5b863561113c81610f9c565b9550602087013561114c81610f9c565b9450604087013593506060870135925060808701356001600160401b038111156110b0575f80fd5b5f805f60408486031215611186575f80fd5b8335925060208401356001600160401b038111156111a2575f80fd5b6111ae86828701610fb0565b9497909650939450505050565b5f602082840312156111cb575f80fd5b81356111d681610f9c565b9392505050565b5f8083601f8401126111ed575f80fd5b5081356001600160401b03811115611203575f80fd5b6020830191508360208260051b8501011115610fed575f80fd5b5f805f805f805f805f60a08a8c031215611235575f80fd5b89356001600160401b038082111561124b575f80fd5b6112578d838e016111dd565b909b50995060208c013591508082111561126f575f80fd5b61127b8d838e016111dd565b909950975060408c0135915080821115611293575f80fd5b61129f8d838e016111dd565b909750955060608c013591506112b482610f9c565b90935060808b013590808211156112c9575f80fd5b506112d68c828d01610fb0565b915080935050809150509295985092959850929598565b5f805f805f8060808789031215611302575f80fd5b86356001600160401b0380821115611318575f80fd5b6113248a838b016111dd565b90985096506020890135915061133982610f9c565b9094506040880135935060608801359080821115611355575f80fd5b506110bc89828a016111dd565b5f805f805f805f806080898b031215611379575f80fd5b88356001600160401b038082111561138f575f80fd5b61139b8c838d016111dd565b909a50985060208b01359150808211156113b3575f80fd5b6113bf8c838d016111dd565b909850965060408b01359150808211156113d7575f80fd5b6113e38c838d016111dd565b909650945060608b01359150808211156113fb575f80fd5b506114088b828c01610fb0565b999c989b5096995094979396929594505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a081016001600160401b03811182821017156114525761145261141c565b60405290565b604051601f8201601f191681016001600160401b03811182821017156114805761148061141c565b604052919050565b5f6001600160401b03808411156114a1576114a161141c565b8360051b60206114b2818301611458565b868152935090840190808401878311156114ca575f80fd5b855b838110156115b6578035858111156114e2575f80fd5b870160a0818b0312156114f3575f80fd5b6114fb611430565b813561150681610f9c565b81528185013561151581610f9c565b8186015260408281013561152881610f9c565b908201526060828101359082015260808083013588811115611548575f80fd5b808401935050601f8c8185011261155d575f80fd5b83358981111561156f5761156f61141c565b611580818301601f19168901611458565b91508082528d88828701011115611595575f80fd5b80888601898401375f908201880152908201528352509082019082016114cc565b50505050509392505050565b5f82601f8301126115d1575f80fd5b6111d683833560208501611488565b5f602082840312156115f0575f80fd5b81356001600160401b03811115611605575f80fd5b611611848285016115c2565b949350505050565b634e487b7160e01b5f52601160045260245ffd5b8082018082111561164057611640611619565b92915050565b5f8060408385031215611657575f80fd5b823561166281610f9c565b915060208301356001600160401b0381111561167c575f80fd5b611688858286016115c2565b9150509250929050565b5f602082840312156116a2575f80fd5b5051919050565b634e487b7160e01b5f52603260045260245ffd5b5f6111d6368484611488565b8181038181111561164057611640611619565b808202811582820484141761164057611640611619565b5f5b8381101561170d5781810151838201526020016116f5565b50505f910152565b5f82516117268184602087016116f3565b9190910192915050565b828152604060208201525f82518060408401526117548160608501602087016116f3565b601f01601f1916919091016060019392505050565b5f60208284031215611779575f80fd5b815180151581146111d6575f80fd5b5f60208284031215611798575f80fd5b81516111d681610f9c565b5f805f606084860312156117b5575f80fd5b833592506020840135915060408401356001600160401b038111156117d8575f80fd5b6117e4868287016115c2565b915050925092509256fea26469706673582212202d6270fb2e68622ddce345d627082703c32165b4969ba676141f7de0e5ad45aa64736f6c63430008180033"
SESSION = requests.Session()


class RpcError(Exception):
    def __init__(self, err):
        super().__init__(json.dumps(err)[:300])
        self.err = err if isinstance(err, dict) else {"message": str(err)}


def rpc(method, params, timeout=20):
    """中継の接続切れだけ 1 回やり直す。"""
    for i in range(2):
        try:
            r = SESSION.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, headers={"X-QD-Caller": NAME}, timeout=timeout)
            j = r.json()
            break
        except requests.ConnectionError:
            if i:
                raise
            time.sleep(1)
    if j.get("error"):
        raise RpcError(j["error"])
    return j.get("result")


def pad(a):
    return a[2:].lower().rjust(64, "0")


def num(n):
    return format(n, "064x")


def word(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big")


def too_large(e):
    err = e.err if isinstance(e, RpcError) else {}
    return err.get("code") == 413 or "too large" in str(err.get("message", "")).lower()


def multicall(calls):
    """[(番地, data)] → [bytes か None]。束ごと読めなければ例外（読めない人を「健全」と数えない）。
    12-24 判定役：「要求が大きすぎる」（413）と断られた束だけ、半分ずつに分けて聞き直す（6 個以下なら分けない）。"""
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        part = calls[i:i + MC_CHUNK]
        arg = [(a, True, bytes.fromhex(d[2:])) for a, d in part]
        try:
            r = rpc("eth_call", [{"to": MULTICALL3, "data": "0x82ad56cb" + encode(["(address,bool,bytes)[]"], [arg]).hex()}, "latest"])
        except RpcError as e:
            if not too_large(e) or len(part) <= 6:
                raise
            half = len(part) // 2
            out += multicall(part[:half]) + multicall(part[half:])
            continue
        out += [b if ok and b else None for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(r[2:]))[0]]
    return out


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-4:] + [str(detail)[:160]]


def is_revert(e):
    err = e.err if isinstance(e, RpcError) else {}
    return err.get("code") == 3 or "revert" in str(err.get("message", "")).lower()


def revert_of(e):
    """取り消し → (名前, NoProfit なら増えた額, 止まった手順の番号 [外, 中])。"""
    d = e.err.get("data")
    d = bytes.fromhex(d[2:]) if isinstance(d, str) and d.startswith("0x") else b""
    where = []
    while "0x" + d[:4].hex() == E_STEP and len(d) >= 100:
        where.append(word(d[4:]))
        d = d[100:100 + word(d[4:], 2)]
    name = "0x" + d[:4].hex() if d else "revert_no_data"
    if name == E_NOPROFIT and not where:
        return "NoProfit", word(d[4:]), where
    if len(where) == 1 and not d:                          # 清算も売りも通ったが、Morpho が元本を引き取れない（足りない）。Morpho は理由の文字を返すこともある
        return "RepayShort", None, where
    if len(where) == 2 and where[1] >= FIRST_SELL:
        return "sell:" + (ERRORS.get(name) or name), None, where
    return ERRORS.get(name) or name, None, where


def rpc_kind(e):
    m = str(e).lower()
    return "rpc_range" if any(x in m for x in ("range", "block not found", "too many blocks", "limit exceeded")) else "rpc_denied"


# ---------- 借り手 ----------

def read_logs(state, logs):
    """借金の持ち分を受け取った人・減らした人（一部だけ返した人は、まだ借金が残っている）を、その市場の借り手に足す。→ 他人の清算 [{market, block, tx, ids, words}]"""
    takes, hooks = [], {m["hook"]: k for k, m in MARKETS.items()}
    for lg in logs:
        t, src = lg.get("topics") or [""], (lg.get("address") or "").lower()
        if t[0] == T_TRANSFER and len(t) >= 3 and src in BY_DEBT:
            us = state["users"][BY_DEBT[src]]
            for u in ("0x" + x[-40:].lower() for x in t[1:3] if x != ZERO32):
                if u not in us:
                    us.append(u)
        elif t[0] == T_LIQ and src in hooks:
            d = bytes.fromhex((lg.get("data") or "0x")[2:])
            takes.append({"market": hooks[src], "block": int(lg["blockNumber"], 16), "tx": lg.get("transactionHash"), "ids": ["0x" + x[-40:].lower() for x in t[1:]],
                          "words": [str(word(d, i)) for i in range(min(4, len(d) // 32))]})
    return takes


def scan(state, head, res):
    """新しい側（借り手と他人の清算）と、古い側（借り手だけ）。断られた区間は飛ばさず、次の回に読み直す。"""
    state.setdefault("fwd", SEED_BLOCK + 1)
    state.setdefault("back", SEED_BLOCK)
    state.setdefault("chunk", LOG_CHUNK)
    state.setdefault("back_chunk", BACK_CHUNK)
    takes, last = [], head - LOG_LAG
    where = [m["debt"] for m in MARKETS.values()] + [m["hook"] for m in MARKETS.values()]
    for _ in range(FWD_CHUNKS):
        frm, to = state["fwd"], min(state["fwd"] + state["chunk"] - 1, last)
        if to < frm:
            break
        try:
            takes += read_logs(state, rpc("eth_getLogs", [{"address": where, "fromBlock": hex(frm), "toBlock": hex(to), "topics": [[T_TRANSFER, T_LIQ]]}], 30) or [])
        except Exception as e:  # noqa: BLE001
            res["errors"] += 1
            k = rpc_kind(e)
            fail(res, k, f"logs:{e}")
            if k == "rpc_range":
                state["chunk"] = max(MIN_CHUNK, state["chunk"] // 2)
            break
        state["fwd"] = to + 1
    for _ in range(BACK_CHUNKS):
        to = state["back"]
        if to < FIRST_BLOCK or time.time() < state.get("back_rest", 0):
            break
        frm = max(FIRST_BLOCK, to - state["back_chunk"] + 1)
        try:
            read_logs(state, rpc("eth_getLogs", [{"address": list(BY_DEBT), "fromBlock": hex(frm), "toBlock": hex(to), "topics": [T_TRANSFER]}], 30) or [])
        except Exception as e:  # noqa: BLE001
            state["back_refused"] = state.get("back_refused", 0) + 1      # 古いログの断りはエラーに数えない。広すぎれば半分に、混んでいるだけなら次の回、それ以外は 10 分休む
            if rpc_kind(e) == "rpc_range" and state["back_chunk"] > BACK_MIN:
                state["back_chunk"] = max(BACK_MIN, state["back_chunk"] // 2)
            elif "no capacity" not in str(e):      # 中継が混んでいるだけなら次の回に続ける（12-24：3.3 時間で 11 回、10 分ずつ休んでいた）
                state["back_rest"] = time.time() + 600
            fail(res, "back_refused", f"back:{e}")
            break
        state["back"] = frm - 1
    return takes


def races(state, takes):
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for x in takes:
        user = next((a for a in x["ids"] if a in state["users"][x["market"]]), None)
        key = f'{x["market"]}:{user}'
        mine = (state.get("open") or {}).get(key)
        k = "won_race" if mine and mine["block"] < x["block"] else "lost_race" if user else "unknown"
        cum[k] += 1
        state["takes"] = (state.get("takes") or [])[-19:] + [{**x, "user": user, "race": k}]
        (state.get("open") or {}).pop(key, None)


def markets(now):
    """番号 → {lt, fee, rate（年）, quote（担保 1 枚の USDC）, share（持ち分 → 担保）, debt_total}。番地の組が前と違えば例外。値段の係が答えない市場は外す（12-25：115 番の係が古い値を断ると、値段の要らない 145・152 番まで止まっていた）。"""
    ks, calls = list(MARKETS), []
    for k in ks:
        m = MARKETS[k]
        calls += [(m["config"], S_CONFIG + pad(m["coll_silo"])), (m["config"], S_CONFIG + pad(m["silo"])), (m["oracle"], S_QUOTE + num(10 ** 18) + pad(m["coll"])),
                  (m["coll_silo"], S_PREVIEW + num(10 ** 24) + num(1)), (m["coll_silo"], S_PREVIEW + num(10 ** 24) + num(0)), (m["silo"], sel("getDebtAssets()"))]
    r, out = multicall(calls), {}
    for i, k in enumerate(ks):
        c, d, q, s1, s0, tot = r[6 * i:6 * i + 6]
        m = MARKETS[k]
        if q is None and None not in (c, d, s1, s0, tot):
            continue
        if any(b is None for b in (c, d, q, s1, s0, tot)) or len(c) < 32 * 17 or len(d) < 32 * 17:
            raise RuntimeError(f"market_config_bad：{k} が読めない")
        if "0x" + d[32 * 6 + 12:32 * 7].hex() != m["debt"] or "0x" + c[32 * 15 + 12:32 * 16].hex() != m["hook"] or "0x" + c[32 * 4 + 12:32 * 5].hex() != m["protected"]:
            raise RuntimeError(f"market_config_bad：{k} の番地が変わった")
        out[k] = {"lt": word(c, 11) / 1e18, "fee": word(c, 13) / 1e18, "irm": "0x" + d[32 * 9 + 12:32 * 10].hex(), "quote": word(q) / 1e18, "s1": word(s1), "s0": word(s0), "debt_total": word(tot) / 1e6}
    ks = list(out)
    for k, b in zip(ks, multicall([(out[k]["irm"], S_RATE + pad(MARKETS[k]["silo"]) + num(int(now))) for k in ks]) if ks else []):
        out[k]["rate"] = word(b) / 1e18 if b else 0.0
    return out


def accounts(state, info):
    """[(健全度, 借金ドル, 市場, 番地, 清算できる額（読めなければ None）)]。健全度の低い順。1 = 清算の線。"""
    who = [(k, u) for k in MARKETS if k in info for u in state["users"][k]]
    r = multicall([c for k, u in who for c in ((MARKETS[k]["silo"], S_MAXREPAY + pad(u)), (MARKETS[k]["coll_silo"], "0x70a08231" + pad(u)),
                                               (MARKETS[k]["protected"], "0x70a08231" + pad(u)), (MARKETS[k]["hook"], S_MAXLIQ + pad(u)))]) if who else []
    rows = []
    for i, (k, u) in enumerate(who):
        debt, c, p, liq = r[4 * i:4 * i + 4]
        if debt is None or c is None or p is None:
            raise RuntimeError("account_unread")
        d, m = word(debt), info[k]
        if d >= MIN_DEBT:
            coll = (word(c) * m["s1"] + word(p) * m["s0"]) / 1e24 / 1e18
            rows.append((coll * m["quote"] * m["lt"] / (d / 1e6), d / 1e6, k, u, word(liq, 1) if liq and len(liq) >= 64 else None))
    return sorted(rows)


def due_days(hf, rate):
    """担保の値段が動かず、借金だけが年率 rate で増えるとき、線まで何日か。"""
    return 0.0 if hf <= 1 else round(math.log(hf) / rate * 365, 1) if rate > 0 else None


def wait_open(state, rows, info, t0, res):
    """もうすぐ利息で割れる人だけを、割れるまで短い間隔で聞き続ける。割れたら、その人の清算できる額を入れた rows を返す（割れなければ元のまま）。
    なぜ：割れる時刻はだれでも計算できる。60 秒おきに見るだけだと、割れてから気づくまで平均 30 秒かかる。"""
    seen = state.setdefault("watched", {})
    soon = {f"{x[2]}:{x[3]}": x for x in rows if x[1] >= MIN_WATCH_DEBT and x[0] <= math.exp(info[x[2]]["rate"] * WATCH_DUE_SEC / 31_536_000)}
    for key in [key for key in seen if key.split(":")[0] in info and key not in soon]:
        seen.pop(key)                          # 12-27：危ない範囲を出た人は数え直す（前は 1 人 40 回で、その後はずっと見張らなかった）
    near = [x for key, x in soon.items() if seen.get(key, 0) < WATCH_MAX]
    for x in near:
        seen[f"{x[2]}:{x[3]}"] = seen.get(f"{x[2]}:{x[3]}", 0) + 1
    looks = 0
    while near and time.time() - t0 < WATCH_SEC:
        time.sleep(WATCH_GAP_SEC)
        looks += 1
        got = [word(b, 1) if b and len(b) >= 64 else None for b in multicall([(MARKETS[x[2]]["hook"], S_MAXLIQ + pad(x[3])) for x in near])]
        if any(got):
            new = {(x[2], x[3]): g for x, g in zip(near, got)}
            rows = [(*x[:4], new.get((x[2], x[3]), x[4])) for x in rows]
            break
    if looks:
        res["watch_looks"] = looks
    return rows


# ---------- 試算 ----------

def call_data(sig, *args):
    ts = sig[sig.index("(") + 1:-1]
    return bytes.fromhex(sel(sig)[2:]) + (encode(ts.split(","), list(args)) if ts else b"")


def sell_steps(token, hop, me):
    """1 段の売り：どれも「今持っている token の全部」。種類 0 = v3（払うのは呼び返しの中）、1 = Curve、2 = 満期の過ぎた PT を YT に送って SY に戻し、SY を元の通貨に戻す。"""
    pool, kind, i, j, out = hop
    if kind == 0:
        up = int(token, 16) < int(out, 16)
        return [(pool, pool, token, 68, call_data("swap(address,bool,int256,uint160,bytes)", me, up, 0, SQRT_MIN if up else SQRT_MAX, b""))]
    if kind == 1:
        return [(token, Z, token, 36, call_data("approve(address,uint256)", pool, 0)),
                (pool, Z, token, 68, call_data("exchange(int128,int128,uint256,uint256)", i, j, 0, 0))]
    return [(token, Z, token, 36, call_data("transfer(address,uint256)", pool, 0)), (pool, Z, Z, 0, call_data("redeemPY(address)", me)),
            (SY, Z, SY, 36, call_data("redeem(address,uint256,address,uint256,bool)", me, 0, out, 0, False))]


def run_data(market, user, amount, route, min_profit, me=DRY_ADDR):
    """共有の実行契約の run(...) の calldata。Morpho から借りる → hook を承認 → 清算 → 担保を全部 USDC に戻す → 承認を 0 に戻す（→ 契約が返済を承認し、Morpho が引き取る）。"""
    m = MARKETS[market]
    inner = [(USDC, Z, Z, 0, call_data("approve(address,uint256)", m["hook"], amount)),
             (m["hook"], Z, Z, 0, call_data("liquidationCall(address,address,address,uint256,bool)", m["coll"], USDC, user, amount, False))]
    tok, left = m["coll"], [m["coll"]]
    for h in route:
        inner += sell_steps(tok, h, me)
        left += [SY, h[4]] if h[1] == 2 else [h[4]]
        tok = h[4]
    inner.append((USDC, Z, Z, 0, call_data("approve(address,uint256)", m["hook"], 0)))
    outer = [(MORPHO, MORPHO, Z, 0, call_data("flashLoan(address,uint256,bytes)", USDC, amount, encode(["address", STEP + "[]"], [USDC, inner])))]
    return SEL_RUN + encode([STEP + "[]", "address", "uint256", "address[]"], [outer, USDC, min_profit, [x for x in dict.fromkeys(left) if x != USDC]]).hex()


def override():
    return {DRY_ADDR: {"code": RUNTIME}}


def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


def min_profit_for(profit, gas_usd):
    """本番の minProfit（USDC、1e6 単位）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    return max(1, min(profit, max(profit // 2, int(1.5 * gas_usd * 1e6) + 1)))


def simulate(market, user, amount, route):
    """本番と同じ形で動かす → (儲け（USDC、1e6 単位）か None, 理由)。最低利益を届かない額にして呼び、NoProfit に出る額を儲けとして読む。"""
    try:
        rpc("eth_call", [{"from": DRY_OWNER, "to": DRY_ADDR, "data": run_data(market, user, amount, route, 2 ** 200), "gas": hex(SIM_GAS)}, "latest", override()])
    except RpcError as e:
        if not is_revert(e):
            raise
        why, got, _ = revert_of(e)
        return got, why
    raise RuntimeError("実行契約が置けていない（取り消しにならなかった）")


def best_for(market, user, amount, res):
    """道と大きさの組のうち、いちばん利益の大きい (利益, 額, 道の番号)。→ (best か None, 最後の取り消しの名前)"""
    best, why = None, None
    for n, d in SIZES:
        amt = amount * n // d
        if amt < MIN_DEBT:
            break
        amt += amt * PAD_BPS // 10000 + 1
        here = 0
        for i, route in enumerate(MARKETS[market]["routes"]):
            p, why = simulate(market, user, amt, route)
            if p is None:
                continue
            here = max(here, p)
            if best is None or p > best[0]:
                best = (p, amt, i)
        if best and best[0] and here < best[0]:
            break                        # 小さくして減り始めたら終わり
    return best, why


def step(state: dict) -> dict:
    t0 = time.time()
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "sim_positive_now": 0, "fail_kind": {}, "candidates": []}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        fail(res, "sim_revert_protocol" if isinstance(e, RpcError) and is_revert(e) else "market_config_bad" if "market_config_bad" in str(e) else rpc_kind(e), f"{type(e).__name__}:{e}")
        res["last_error"] = f"{type(e).__name__}: {e}"[:200]
    res["sec"] = round(time.time() - t0, 2)
    return res


def ask_ok(state, eps, user, now):
    """この借り手の依頼を（もう一度）出すか。12-25：前は同じ機会に 1 回だけだった。送る係は 1 本送ると、同じチェーンの結果待ちと 60 秒の間隔で
    残りの依頼を捨てるので、同時に割れた 2 人目からは二度と送られなかった（一時的な読み取りの失敗で捨てられた依頼も同じ）。
    割れたままで試算がプラスの間だけ、ASK_GAP 秒ごとに ASK_MAX 回まで出し直す。送る直前の試算・閉じ込めの確認・間隔・金額の上限は送る係が今までどおり守る。"""
    asked = state.setdefault("asked", {})
    for u in [u for u in asked if u not in eps]:      # 終わった機会（と、初めて見る機会）は数え直す
        asked.pop(u)
    t, n = asked.get(user, (0, 0))
    if n >= ASK_MAX or now - t < ASK_GAP:
        return False
    asked[user] = [int(now), n + 1]
    return True


def _step(state, res):
    now, users = time.time(), state.setdefault("users", {})
    for k in MARKETS:
        us = users.setdefault(k, [])
        us += [u for u in (x.lower() for x in SEED_USERS[k]) if u not in us]      # 後から足した種も、動いている単位に毎回届く
    head = int(rpc("eth_blockNumber", []), 16)
    races(state, scan(state, head, res))
    info = markets(now)
    for k in [k for k in MARKETS if k not in info]:
        fail(res, "price_unreliable", f"{k} の値段の係が答えない")
    eth = multicall([(ETH_USD_FEED, sel("latestRoundData()"))])[0]
    if not eth or not word(eth, 1):
        return fail(res, "price_unreliable")
    gas_price = int(rpc("eth_gasPrice", []), 16)
    gas_usd = GAS_USED * gas_price / 1e18 * word(eth, 1) / 1e8
    rows = accounts(state, info)
    if not any(x[4] for x in rows):
        rows = wait_open(state, rows, info, now, res)
        if any(x[4] for x in rows):                # 12-27：待つ間に割れた。先に試算できていた高さは回の始めではなく今（待つ間の他人の清算を、先に出せていたと数えない）
            try:
                head = int(rpc("eth_blockNumber", []), 16)
            except Exception as e:  # noqa: BLE001 - 12-29：高さの読み直しが落ちても、割れた人の試算と依頼は止めない
                fail(res, rpc_kind(e), "head:" + str(e)[:110])
    broken = [x for x in rows if x[4]]
    opened = state.setdefault("open", {})
    for key in [key for key in opened if key.split(":")[0] in info and key not in {f"{x[2]}:{x[3]}" for x in rows if x[4] != 0}]:      # 12-27：清算できる額が読めなかった回（None）は、終わったことにしない
        opened.pop(key)
    if not broken:
        fail(res, "no_opportunity")
    # 12-27：試算が落ちた人・黒字にならない人は後ろへ回す（取り消される大口が枠を埋めると、小さい人に順番が来なかった）
    tried = state["tried"] = {key: t for key, t in (state.get("tried") or {}).items() if key in {f"{x[2]}:{x[3]}" for x in broken}}
    for hf, debt, k, u, amount in sorted(broken, key=lambda x: (tried.get(f"{x[2]}:{x[3]}", 0), -x[4]))[:MAX_CANDIDATES]:
        if gas_price <= 0:                   # 12-29：ガス単価 0 を、ガス代 0 の黒字と数えない
            fail(res, "price_unreliable", "ガス単価が 0")
            break
        res["opportunities"] += 1
        row = {"market": k, "user": u, "hf": round(hf, 5), "debt_usd": round(debt, 2), "max_repay": amount / 1e6}
        best, why = best_for(k, u, amount, res)
        tried[f"{k}:{u}"] = now
        if best is None:
            fail(res, "sim_revert_swap" if why == "RepayShort" or str(why).startswith("sell:") else "sim_revert_protocol", f"{k}:{u[:10]}:{why}")
            res["candidates"].append({**row, "why": why})
            continue
        net, key = best[0] / 1e6 - gas_usd, f"{k}:{u}"
        row.update({"repay": best[1] / 1e6, "route": best[2], "profit_usdc": best[0] / 1e6, "gas_usd": round(gas_usd, 4), "net_usd": round(net, 4)})
        res["candidates"].append(row)
        if net <= 0:
            fail(res, "sim_negative")
            continue
        tried.pop(key)
        res["sim_positive_now"] += 1
        me = executor()                            # 番地が分からない間（共有の契約がまだ無い）は、プラスを数えるだけで依頼は出さない
        if me:
            if ask_ok(state, opened, key, now):
                res.setdefault("intents", []).append({"chain": CHAIN, "why": f"{k} {u[:10]} 純益 {net:.4f} ドル",
                                                      "data": run_data(k, u, best[1], MARKETS[k]["routes"][best[2]], min_profit_for(best[0], gas_usd), me)})
        if key not in opened:                      # 同じ人の同じ機会は 1 回だけ数える
            opened[key] = {"block": head, "net": round(net, 4)}
            res["positive"] += 1
            res["sim_positive_step"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 4)
    seen = {k: round(sum(x[1] for x in rows if x[2] == k), 2) for k in MARKETS}
    res.update({"head": head, "borrowers": {k: len(v) for k, v in users.items()}, "with_debt": len(rows), "broken_now": len(broken),
                "markets": {k: {"debt_usd": round(v["debt_total"], 2), "debt_usd_seen": seen[k], "rate": round(v["rate"], 4), "quote": v["quote"], "lt": v["lt"], "fee": v["fee"]} for k, v in info.items()},
                "gas_gwei": round(gas_price / 1e9, 4), "gas_usd": round(gas_usd, 4), "eth_usd": word(eth, 1) / 1e8,
                "due": sorted(({"market": k, "user": u, "hf": round(h, 5), "debt_usd": round(d, 2), "days": due_days(h, info[k]["rate"])} for h, d, k, u, _ in rows), key=lambda x: x["days"] if x["days"] is not None else 1e9)[:8],
                "scan": {"fwd": state["fwd"], "back": state["back"], "back_floor": FIRST_BLOCK, "back_refused": state.get("back_refused", 0), "chunk": state["chunk"], "back_chunk": state["back_chunk"]},
                "race_cum": state.get("race_cum"), "last_takes": (state.get("takes") or [])[-3:]})
