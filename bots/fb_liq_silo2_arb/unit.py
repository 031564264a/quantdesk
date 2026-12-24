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
元手：要らない（Morpho のフラッシュローン、手数料 0）。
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
MIN_DEBT = 1_000_000         # 1 USDC より小さい借金は見ない
PAD_BPS = 10                 # 返す額の上限に足す余裕（0.1%）。読んだ額ちょうどだと、次の秒の利息で「全額に足りない」（FullLiquidationRequired）と取り消される
SIZES = ((1, 1), (1, 3), (1, 10))
GAS_USED = 1_800_000         # 証拠の取引は 1,788,057
SIM_GAS = 8_000_000
DRY_ADDR = "0x00000000000000000000000000000000000fb51a"
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"


def kec(b):
    k = keccak.new(digest_bits=256)
    k.update(b)
    return k.digest()


def sel(sig):
    return "0x" + kec(sig.encode()).hex()[:8]


HOPS = "(address,uint8,uint8,uint8,address)[]"
SEL_LIQ = sel(f"liquidate(address,address,address,uint256,{HOPS},uint256)")
S_MAXLIQ, S_MAXREPAY, S_QUOTE = sel("maxLiquidation(address)"), sel("maxRepay(address)"), sel("quote(uint256,address)")
S_PREVIEW = sel("convertToAssets(uint256,uint8)")
S_CONFIG, S_RATE = sel("getConfig(address)"), sel("getCurrentInterestRate(address,uint256)")
T_TRANSFER = "0x" + kec(b"Transfer(address,address,uint256)").hex()
T_LIQ = "0x3a84f64446e8eada995aa9da2ddbfcd9b5d5d650503b19f024096d04c05ef2a9"      # Silo v2 の清算の印（ledger/batch-20261223-1525。Aave と同じ名前だが引数が違う）
ZERO32 = "0x" + "0" * 64
ERRORS = {sel(x)[2:]: x.split("(")[0] for x in ("NotOwner()", "Busy()", "BadCallback()", "BadRoute()", "SwapShort(uint256,uint256)",
                                               "NotEnoughProfit(uint256,uint256)", "Leftover(address,uint256)", "TokenCallFailed()", "UserIsSolvent()", "FullLiquidationRequired()",
                                               "NoDebtToCover()", "NotEnoughLiquidity()")}
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610090575f3560e01c806384f6220c1161006357806384f6220c1461010d5780638da5cb5b14610120578063d8fbc83314610132578063ed20936714610145578063fa461e3314610158575f80fd5b80632207b34c1461009457806331f57072146100ba5780633a63dbc4146100cf5780637a4e4ecf146100fa575b5f80fd5b6100a76100a2366004611063565b61016b565b6040519081526020015b60405180910390f35b6100cd6100c8366004611160565b6105a0565b005b6004546100e2906001600160a01b031681565b6040516001600160a01b0390911681526020016100b1565b6100cd6101083660046111a8565b610e92565b6002546100e2906001600160a01b031681565b5f546100e2906001600160a01b031681565b6001546100e2906001600160a01b031681565b6003546100e2906001600160a01b031681565b6100cd6101663660046111d2565b610ef0565b5f80546001600160a01b03163314610196576040516330cd747160e01b815260040160405180910390fd5b600554156101b757604051633ef3337560e01b815260040160405180910390fd5b6001600160a01b038816158061020e57506002546001600160a01b038981169116148015906101f457506003546001600160a01b03898116911614155b801561020e57506004546001600160a01b03898116911614155b1561022c5760405163c4c321d160e01b815260040160405180910390fd5b8215806102395750600383115b80610294575073af88d065e77c8cc2239327c5edb3a432268e58318484610261600182611221565b81811061027057610270611246565b905060a002016080016020810190610288919061125a565b6001600160a01b031614155b806102bb57506001600160a01b03871673af88d065e77c8cc2239327c5edb3a432268e5831145b156102d95760405163c4c321d160e01b815260040160405180910390fd5b60016005556040516370a0823160e01b81523060048201525f9073af88d065e77c8cc2239327c5edb3a432268e5831906370a0823190602401602060405180830381865afa15801561032d573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610351919061127c565b6001546040519192506001600160a01b03169063e0232b429073af88d065e77c8cc2239327c5edb3a432268e5831908990610398908e908e908e908d908d906020016112a8565b6040516020818303038152906040526040518463ffffffff1660e01b81526004016103c593929190611390565b5f604051808303815f87803b1580156103dc575f80fd5b505af11580156103ee573d5f803e3d5ffd5b50506040516370a0823160e01b81523060048201525f925073af88d065e77c8cc2239327c5edb3a432268e583191506370a0823190602401602060405180830381865afa158015610441573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610465919061127c565b9050818110156104975760405163ba0e3cc360e01b815260048101829052602481018390526044015b60405180910390fd5b6104a18282611221565b9250838310806104af575082155b156104d75760405163c7cdcdad60e01b8152600481018490526024810185905260440161048e565b5f6005819055546040516001600160a01b0390911660248201526044810184905261054d9073af88d065e77c8cc2239327c5edb3a432268e58319063a9059cbb906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b038381831617835250505050610f76565b604080516001600160a01b038c81168252602082018690528a16917fde0aa27286f5cb3a4ed853dc4823ead62d63e92cdf13de09d6aece56970721a4910160405180910390a25050979650505050505050565b6001546001600160a01b0316331415806105bd5750600554600114155b156105db57604051630d84beff60e31b815260040160405180910390fd5b5f8080806105eb85870187611446565b6040516370a0823160e01b8152306004820152939750919550935091505f906001600160a01b038516906370a0823190602401602060405180830381865afa158015610639573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061065d919061127c565b905061067e73af88d065e77c8cc2239327c5edb3a432268e5831868a61101a565b60405162a718a960e01b81526001600160a01b03858116600483015273af88d065e77c8cc2239327c5edb3a432268e583160248301528481166044830152606482018a90525f608483015286169062a718a99060a40160408051808303815f875af11580156106ef573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107139190611585565b505061073473af88d065e77c8cc2239327c5edb3a432268e5831865f61101a565b6040516370a0823160e01b815230600482015281906001600160a01b038616906370a0823190602401602060405180830381865afa158015610778573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061079c919061127c565b6107a69190611221565b90505f5b8251811015610dba575f8382815181106107c6576107c6611246565b60200260200101519050825f14806107f35750856001600160a01b031681608001516001600160a01b0316145b156108115760405163c4c321d160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f9084906001600160a01b038916906370a0823190602401602060405180830381865afa158015610857573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061087b919061127c565b6108859190611221565b60808301516040516370a0823160e01b81523060048201529192505f916001600160a01b03909116906370a0823190602401602060405180830381865afa1580156108d2573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108f6919061127c565b9050826020015160ff165f03610a12578251600680546001600160a01b039283166001600160a01b03199182168117909255600780548c851692168217905560808601519092169091109063128acb08308389816109685773fffd8963efd1fc6a506488495d951d5263988d2561096f565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af11580156109d6573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109fa9190611585565b5050600680546001600160a01b031916905550610c8e565b826020015160ff16600103610ad857610a2f88845f01518761101a565b825160408085015160608601519151630f7c084960e21b815260ff918216600f90810b600483015291909216900b6024820152604481018790525f60648201526001600160a01b0390911690633df02124906084016020604051808303815f875af1158015610aa0573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ac4919061127c565b50610ad388845f01515f61101a565b610c8e565b826020015160ff16600203610c755782516040516001600160a01b03909116602482015260448101869052610b1790899063a9059cbb9060640161051c565b825160405163bcb7ea5d60e01b81523060048201525f916001600160a01b03169063bcb7ea5d906024016020604051808303815f875af1158015610b5d573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b81919061127c565b9050835f01516001600160a01b031663afd27bf56040518163ffffffff1660e01b8152600401602060405180830381865afa158015610bc2573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610be691906115a7565b608085015160405163769f8e5d60e01b8152306004820152602481018490526001600160a01b0391821660448201525f60648201819052608482015291169063769f8e5d9060a4016020604051808303815f875af1158015610c4a573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c6e919061127c565b5050610c8e565b60405163c4c321d160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f906001600160a01b038a16906370a0823190602401602060405180830381865afa158015610cd2573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cf6919061127c565b9050828114610d2a57604051634f6f40a360e01b81526001600160a01b038a1660048201526024810182905260440161048e565b60808401516040516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015610d72573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d96919061127c565b610da09190611221565b9550836080015198505050505080806001019150506107aa565b506040516370a0823160e01b81523060048201525f9073af88d065e77c8cc2239327c5edb3a432268e5831906370a0823190602401602060405180830381865afa158015610e0a573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e2e919061127c565b905088811015610e5b5760405163ba0e3cc360e01b815260048101829052602481018a905260440161048e565b600154610e879073af88d065e77c8cc2239327c5edb3a432268e5831906001600160a01b03168b61101a565b505050505050505050565b5f546001600160a01b03163314610ebc576040516330cd747160e01b815260040160405180910390fd5b5f546040516001600160a01b03909116602482015260448101829052610eec90839063a9059cbb9060640161051c565b5050565b6006546001600160a01b031633141580610f0d5750600554600114155b15610f2b57604051630d84beff60e31b815260040160405180910390fd5b600754610f70906001600160a01b031663a9059cbb335f8813610f4e5786610f50565b875b6040516001600160a01b039092166024830152604482015260640161051c565b50505050565b5f80836001600160a01b031683604051610f9091906115c2565b5f604051808303815f865af19150503d805f8114610fc9576040519150601f19603f3d011682016040523d82523d5f602084013e610fce565b606091505b5091509150811580610ffc5750805115801590610ffc575080806020019051810190610ffa91906115dd565b155b15610f7057604051631fa04fcd60e11b815260040160405180910390fd5b6040516001600160a01b03831660248201526044810182905261104790849063095ea7b39060640161051c565b505050565b6001600160a01b0381168114611060575f80fd5b50565b5f805f805f805f60c0888a031215611079575f80fd5b87356110848161104c565b965060208801356110948161104c565b955060408801356110a48161104c565b945060608801359350608088013567ffffffffffffffff808211156110c7575f80fd5b818a0191508a601f8301126110da575f80fd5b8135818111156110e8575f80fd5b8b602060a0830285010111156110fc575f80fd5b60208301955080945050505060a0880135905092959891949750929550565b5f8083601f84011261112b575f80fd5b50813567ffffffffffffffff811115611142575f80fd5b602083019150836020828501011115611159575f80fd5b9250929050565b5f805f60408486031215611172575f80fd5b83359250602084013567ffffffffffffffff81111561118f575f80fd5b61119b8682870161111b565b9497909650939450505050565b5f80604083850312156111b9575f80fd5b82356111c48161104c565b946020939093013593505050565b5f805f80606085870312156111e5575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115611209575f80fd5b6112158782880161111b565b95989497509550505050565b8181038181111561124057634e487b7160e01b5f52601160045260245ffd5b92915050565b634e487b7160e01b5f52603260045260245ffd5b5f6020828403121561126a575f80fd5b81356112758161104c565b9392505050565b5f6020828403121561128c575f80fd5b5051919050565b803560ff811681146112a3575f80fd5b919050565b5f608080830160018060a01b03808a1685526020818a1660208701526040828a1660408801526060608060608901528489865260a0955060a0890190508a5f5b8b81101561135a5781356112fb8161104c565b8716835261130a828701611293565b60ff808216888601528061131f888601611293565b168786015280611330878601611293565b16868601525050888201356113448161104c565b8716838a015291870191908701906001016112e8565b50909e9d5050505050505050505050505050565b5f5b83811015611388578181015183820152602001611370565b50505f910152565b60018060a01b0384168152826020820152606060408201525f82518060608401526113c281608085016020870161136e565b601f01601f191691909101608001949350505050565b634e487b7160e01b5f52604160045260245ffd5b60405160a0810167ffffffffffffffff8111828210171561140f5761140f6113d8565b60405290565b604051601f8201601f1916810167ffffffffffffffff8111828210171561143e5761143e6113d8565b604052919050565b5f805f8060808587031215611459575f80fd5b84356114648161104c565b93506020858101356114758161104c565b93506040868101356114868161104c565b935060608781013567ffffffffffffffff808211156114a3575f80fd5b818a0191508a601f8301126114b6575f80fd5b8135818111156114c8576114c86113d8565b6114d6868260051b01611415565b818152868101925060a091820284018701918d8311156114f4575f80fd5b938701935b828510156115735780858f03121561150f575f80fd5b6115176113ec565b85356115228161104c565b815261152f868a01611293565b8982015261153e888701611293565b8882015261154d878701611293565b87820152608086013561155f8161104c565b6080820152845293840193928701926114f9565b50999c989b5096995050505050505050565b5f8060408385031215611596575f80fd5b505080516020909101519092909150565b5f602082840312156115b7575f80fd5b81516112758161104c565b5f82516115d381846020870161136e565b9190910192915050565b5f602082840312156115ed575f80fd5b81518015158114611275575f80fdfea2646970667358221220ad80b77fd444fe2a883f968b0c510a7eabbee2440472bd4c3d482f93c94995ec64736f6c63430008180033"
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


def revert_name(e):
    d = e.err.get("data")
    d = d if isinstance(d, str) else ""
    return ERRORS.get(d[2:10]) or ("revert_no_data" if len(d) < 10 else d[:10])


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
    """番号 → {lt, fee, rate（年）, quote（担保 1 枚の USDC）, share（持ち分 → 担保）, debt_total}。番地の組が前と違えば例外。"""
    ks, calls = list(MARKETS), []
    for k in ks:
        m = MARKETS[k]
        calls += [(m["config"], S_CONFIG + pad(m["coll_silo"])), (m["config"], S_CONFIG + pad(m["silo"])), (m["oracle"], S_QUOTE + num(10 ** 18) + pad(m["coll"])),
                  (m["coll_silo"], S_PREVIEW + num(10 ** 24) + num(1)), (m["coll_silo"], S_PREVIEW + num(10 ** 24) + num(0)), (m["silo"], sel("getDebtAssets()"))]
    r, out = multicall(calls), {}
    for i, k in enumerate(ks):
        c, d, q, s1, s0, tot = r[6 * i:6 * i + 6]
        m = MARKETS[k]
        if any(b is None for b in (c, d, q, s1, s0, tot)) or len(c) < 32 * 17 or len(d) < 32 * 17:
            raise RuntimeError(f"market_config_bad：{k} が読めない")
        if "0x" + d[32 * 6 + 12:32 * 7].hex() != m["debt"] or "0x" + c[32 * 15 + 12:32 * 16].hex() != m["hook"] or "0x" + c[32 * 4 + 12:32 * 5].hex() != m["protected"]:
            raise RuntimeError(f"market_config_bad：{k} の番地が変わった")
        out[k] = {"lt": word(c, 11) / 1e18, "fee": word(c, 13) / 1e18, "irm": "0x" + d[32 * 9 + 12:32 * 10].hex(), "quote": word(q) / 1e18, "s1": word(s1), "s0": word(s0), "debt_total": word(tot) / 1e6}
    for k, b in zip(ks, multicall([(out[k]["irm"], S_RATE + pad(MARKETS[k]["silo"]) + num(int(now))) for k in ks])):
        out[k]["rate"] = word(b) / 1e18 if b else 0.0
    return out


def accounts(state, info):
    """[(健全度, 借金ドル, 市場, 番地, 清算できる額)]。健全度の低い順。1 = 清算の線。"""
    who = [(k, u) for k in MARKETS for u in state["users"][k]]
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
            rows.append((coll * m["quote"] * m["lt"] / (d / 1e6), d / 1e6, k, u, word(liq, 1) if liq and len(liq) >= 64 else 0))
    return sorted(rows)


def due_days(hf, rate):
    """担保の値段が動かず、借金だけが年率 rate で増えるとき、線まで何日か。"""
    return 0.0 if hf <= 1 else round(math.log(hf) / rate * 365, 1) if rate > 0 else None


# ---------- 試算 ----------

def liq_data(market, user, amount, route, min_profit):
    m = MARKETS[market]
    return SEL_LIQ + encode(["address", "address", "address", "uint256", HOPS, "uint256"], [m["hook"], m["coll"], user, amount, route, min_profit]).hex()


def override():
    vals = (DRY_OWNER, MORPHO, *(m["hook"] for m in MARKETS.values()))
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {"0x" + num(i): "0x" + pad(v) for i, v in enumerate(vals)}}}


def min_profit_for(profit, gas_usd):
    """本番の minProfit（USDC、1e6 単位）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    return max(1, min(profit, max(profit // 2, int(1.5 * gas_usd * 1e6) + 1)))


def simulate(market, user, amount, route):
    """→ 利益（USDC、1e6 単位）。取り消しは RpcError。"""
    r = rpc("eth_call", [{"from": DRY_OWNER, "to": DRY_ADDR, "data": liq_data(market, user, amount, route, 0), "gas": hex(SIM_GAS)}, "latest", override()])
    return int(r, 16)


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
            try:
                p = simulate(market, user, amt, route)
            except RpcError as e:
                if not is_revert(e):
                    raise
                why = revert_name(e)
                continue
            here = max(here, p)
            if best is None or p > best[0]:
                best = (p, amt, i)
        if best and here < best[0]:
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
    eth = multicall([(ETH_USD_FEED, sel("latestRoundData()"))])[0]
    if not eth or not word(eth, 1):
        return fail(res, "price_unreliable")
    gas_price = int(rpc("eth_gasPrice", []), 16)
    gas_usd = GAS_USED * gas_price / 1e18 * word(eth, 1) / 1e8
    rows = accounts(state, info)
    broken = [x for x in rows if x[4] > 0]
    opened = state.setdefault("open", {})
    for key in [key for key in opened if key not in {f"{x[2]}:{x[3]}" for x in broken}]:
        opened.pop(key)
    if not broken:
        fail(res, "no_opportunity")
    for hf, debt, k, u, amount in sorted(broken, key=lambda x: -x[4])[:MAX_CANDIDATES]:
        res["opportunities"] += 1
        row = {"market": k, "user": u, "hf": round(hf, 5), "debt_usd": round(debt, 2), "max_repay": amount / 1e6}
        best, why = best_for(k, u, amount, res)
        if best is None:
            fail(res, "sim_revert_swap" if why == "SwapShort" else "sim_revert_protocol", f"{k}:{u[:10]}:{why}")
            res["candidates"].append({**row, "why": why})
            continue
        net, key = best[0] / 1e6 - gas_usd, f"{k}:{u}"
        row.update({"repay": best[1] / 1e6, "route": best[2], "profit_usdc": best[0] / 1e6, "gas_usd": round(gas_usd, 4), "net_usd": round(net, 4)})
        res["candidates"].append(row)
        if net <= 0:
            fail(res, "sim_negative")
            continue
        res["sim_positive_now"] += 1
        if ask_ok(state, opened, key, now):
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"{k} {u[:10]} 純益 {net:.4f} ドル",
                                                  "data": liq_data(k, u, best[1], MARKETS[k]["routes"][best[2]], min_profit_for(best[0], gas_usd))})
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
