"""fb_liq_revert_eth：Revert Lend（Uniswap v3 の LP を担保に USDC を貸す金庫）の清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：earner-pc（Claude Opus 5.6、2026-12-24）。実資金なし・送信なし・鍵なし。中身は fb_liq_revert_base・fb_liq_revert_arb の写し。12-25 11:49 に、この単位だけ、自分の契約（RevertLiquidator）をやめて
  共有の実行契約（live/shared/Executor.sol）に手順を渡す形へ書き直した（Ethereum に契約を置く費用が要らなくなる）。違うのは「試算」の節だけ。
根拠：notes/earners/2026-12-24-revert-lend-liquidation.md（scout-pc。件数・受領書・残っていた長さ）。
まねた相手：送り主 0x862a6d56013c803d3a07b180882898bbf60aceaa → 契約 0xe9e8489181c13d5b4c5471de0fc540ef5dad38fc（Base 34 件）・0x1eaf2060ca863556f9c2773c750574c831fcc22c（Arbitrum 49 件）。
証拠の取引：Base 0xd3a9ef9bfb12c9a56447bd6e31fca693dd65429aa77b4b33e417c5b03a7235e5（12-05、USDC 7,641.80 を返して +150.39 USDC、ガス 0.000384 ETH。割れてから 12〜15 秒残っていた）
          Arbitrum 0xde2554ec16adc57379a11bb0ead61c110d22f2c36c7584b744f4f97765ca0580（USDC 12,059.83 を返して +294.35 USDC、ガス 0.000367 ETH）
          Ethereum 0xae72fd3ebe714d523268b6c5fc21ad77bfe51496fc1ee59b48be39ca10f3558d（12-05、USDC 2,053.63 を返して +0.0314 WETH、ガス 0.0018 ETH。割れてから 約 48 秒残っていた）
なぜ取れる見込みがあるか：金庫の値段の係は、プールの値段と Chainlink が 2% より離れると止まる（PriceDifferenceExceeded）。急落の間は清算できず、追いついた時にまとめて開く。
  その後に数秒〜26 秒残っていた例がある（Base の大きい 18 件のうち 5 件）。静かな日の大きい件は同じブロックの速さ勝負で、負ける見込みが高い（race_cum で測る）。
期待値：ふだんは 0。値動きの日に 1 件 50〜470 ドル（12-05 の 2 件の受領書は +0.0314・+0.3013 WETH。ガスの前）。勝率は未測定。
うまくいっている印：値下がりの日に halted_now が増え、そのあと sim_positive_step が出る。race_cum.won_race が増える。
だめな印：race_cum が lost_race・unknown だけ増える。candidates の why が sell0・sell1 で続く。
待っている出来事：ETH などの急な値動き（最後に起きたのは 12-05、ブロック 26,559,849・26,560,123）。前の方の 1 件はガス価格 2.2 gwei＝今の上限 5 gwei の中。一度きり：いいえ。
元手：要らない（Morpho のフラッシュローン、手数料 0）。受け取った LP の中身は同じ取引の中で全部 USDC に戻す。
やること（1 回）：①借金のある LP の一覧を、金庫が持つ NFT の番号順に少しずつ読み直す（ログは要らない）②線に近い人は毎回、全員は 2 分おきか値段が 1% 動いた時に loanInfo を読む
  ③清算できる人を、道ごとに試算する ④ガスの後プラスなら positive（同じ人の同じ機会は 1 回だけ）と依頼 ⑤他人の清算と見比べて won_race / lost_race / unknown を数える。
割り込みはしない。未確定の取引は見ない。自己完結（他の bot を import しない）。他人の利益は est_net_usd に数えない。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True

# ---- チェーンごとの値（ここだけが 3 つの単位で違う）----
NAME = "fb_liq_revert_eth"
CHAIN = "ethereum"
VAULT = "0xa2754543f69dc036764bbfad16d2a74f5cd15667"          # Revert Lend の USDC の金庫（asset() で確認）
NFT = "0xc36442b4a4522e871399cd717abdd847ab11fe88"            # Uniswap v3 の LP の NFT の係
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"         # Morpho Blue（手数料なし）
ETH_USD_FEED = "0x5f4ec3df9cbd43714fe2740f5e3616155c5b8419"   # Chainlink ETH/USD（8 桁）
FACTORIES = ("0x1f98431c8ad98523631ae4a59f267346ea31f984", "0x0bfbcf9fa4f9c56b0f40a671ad40e0805a091865")   # Uniswap v3・PancakeSwap v3
LOG_CHUNK = 2000                                              # 新しい側のログの 1 回の幅
# ---- ここまで ----

RELAY = "http://127.0.0.1:8545/paper/" + CHAIN
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
FEES = (100, 500, 2500, 3000, 10000)
MIN_CHUNK, FWD_CHUNKS, LOG_LAG = 100, 4, 2
IDS_CHUNK, IDS_CHUNKS = 400, 4           # 一覧の読み直し：1 回に 400 個 × 4（Base の 12,102 個で 約 8 回、Arbitrum の 37,687 個で 約 24 回で 1 周）
IDS_SEC = 20                             # 一覧の読み直しの間隔。本番の速い回（毎ブロック）では、間の回を loanInfo だけにして短くする（12-24 07:00 のサーバーでは 1 回 5.8〜11.2 秒のほとんどがこれ）
INFO_CHUNK, INFO_GAS = 12, 8_000_000     # loanInfo は 1 人 約 30〜41 万ガス（eth_estimateGas で測った）
HOT_RATIO = 1.25                         # 担保 ÷ 借金がこれより低い人は毎回読む
SWEEP_SEC, SWEEP_MOVE = 120, 0.01        # 全員を読み直す間隔・値動き
ROUTES_TTL = 1800
MIN_DEBT = 20 * 10 ** 6                  # 20 USDC より小さい借金は試算しない（取り分は最低 2% ＝ 0.4 ドル）
MAX_CANDIDATES = 4
MAX_ROUTES = 3
MORE_PAIRS = 4                           # 片側ずつの道が全部落ちたときに足して試す組の数
RESEND_SEC = 10                          # まだ開いたままなら、この間隔で依頼を出し直す（残るのは数秒〜26 秒。取れた後なら送る係の直前の試算が止める）
QUICK_SEC = 4                            # 依頼が 1 つでも出来て、始めからこの秒数を過ぎたら、残りの人は次の回に回して先に渡す
SCAN_MAX_SEC = 120                       # 12-27：依頼が続いても、ログの照合と一覧の読み直しはこの秒数より長く後回しにしない（1 回 30 秒 > RESEND_SEC なので、同じ候補が残る間ずっと止まっていた）
GONE_MAX = 300
SIM_GAS = 8_000_000
GAS_FALLBACK = 900_000                   # 証拠の取引は 667,095・699,980
DRY_ADDR = "0x00000000000000000000000000000000000fb7e1"
DRY_OWNER = "0x00000000000000000000000000000000000fb0e4"   # RUNTIME に埋め込んである owner
SQRT_MIN, SQRT_MAX = 4295128740, 1461446703485210103287273052203988822378723970341
DEADLINE = 2 ** 40                       # 金庫に渡す期限（秒）。値段の守りは minProfit なので、十分に先の値でよい
ZERO = "0x" + "0" * 40


def kec(b):
    k = keccak.new(digest_bits=256)
    k.update(b)
    return k.digest()


def sel(sig):
    return "0x" + kec(sig.encode()).hex()[:8]


STEP = "(address,address,address,uint256,bytes)"          # 共有の実行契約の手順：(to, cb, balToken, pos, data)
SEL_RUN = sel(f"run({STEP}[],address,uint256,address[])")
S_BAL, S_IDX, S_LOANS, S_INFO = sel("balanceOf(address)"), sel("tokenOfOwnerByIndex(address,uint256)"), sel("loans(uint256)"), sel("loanInfo(uint256)")
S_POS, S_POOL, S_VINFO = sel("positions(uint256)"), sel("getPool(address,address,uint24)"), sel("vaultInfo()")
T_LIQ = "0x" + kec(b"Liquidate(uint256,address,address,uint256,uint256,uint256,uint256,uint256,uint256)").hex()
ERRORS = {sel(x)[2:]: x.split("(")[0] for x in ("NotOwner()", "BadCaller()", "BadPos()", "TokenFailed(address)", "PriceDifferenceExceeded()", "NotLiquidatable()")}
E_NOPROFIT, E_STEP = sel("NoProfit(uint256,uint256)")[2:], sel("StepFailed(uint256,bytes)")[2:]
FIRST_SELL = 3                           # 借りた後の手順の番号：0 承認・1 清算・2 承認を 0 に戻す・3 から売り
HALTED = "PriceDifferenceExceeded"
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


def num(n):
    return format(n, "064x")


def pad(a):
    return a[2:].lower().rjust(64, "0")


def word(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big")


def adr(b, i=0):
    return "0x" + b[32 * i + 12:32 * i + 32].hex()


def multicall(calls, size=100):
    """[(番地, data)] → [(成功したか, 返り値)]。束ごと読めなければ例外（読めない人を「健全」と数えない）。"""
    out = []
    for i in range(0, len(calls), size):
        arg = [(a, True, bytes.fromhex(d[2:])) for a, d in calls[i:i + size]]
        r = rpc("eth_call", [{"to": MULTICALL3, "data": "0x82ad56cb" + encode(["(address,bool,bytes)[]"], [arg]).hex(), "gas": hex(INFO_GAS)}, "latest"])
        out += [(ok, b) for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(r[2:]))[0]]
    return out


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-4:] + [str(detail)[:160]]


def is_revert(e):
    err = e.err if isinstance(e, RpcError) else {}
    return err.get("code") == 3 or "revert" in str(err.get("message", "")).lower()


def error_name(data):
    """取り消しの data（0x… か bytes）→ 名前。"""
    d = data.hex() if isinstance(data, (bytes, bytearray)) else (data[2:] if isinstance(data, str) else "")
    return ERRORS.get(d[:8]) or ("revert_no_data" if len(d) < 8 else "0x" + d[:8])


def unwrap(data):
    """取り消しの data → (止まった手順の番号 [外, 中], いちばん中の data（16 進、0x なし）)。"""
    d, where = data[2:] if isinstance(data, str) else "", []
    while d[:8] == E_STEP and len(d) >= 8 + 64 * 3:
        n = int(d[8 + 128:8 + 192], 16)
        where.append(int(d[8:72], 16))
        d = d[200:200 + 2 * n]
    return where, d


def rpc_kind(e):
    m = str(e).lower()
    return "rpc_range" if any(x in m for x in ("range", "block not found", "too many blocks", "limit exceeded")) else "rpc_denied"


# ---------- 借金のある LP の一覧 ----------

def close_loan(state, i):
    """借金が 0 になった LP を一覧から外す。12-27：清算のログは LOG_LAG ブロック遅れて読むので、見張っていたこと・先に試算できていたブロックは、その高さを読み終えるまで gone に残す
    （前は先に消えて、見張っていた人の清算も unknown になっていた）。"""
    state["loans"].pop(i, None)
    mine = (state.get("open") or {}).pop(i, None)
    state.setdefault("gone", {})[i] = {"block": mine["block"] if mine else None, "end": None}      # end：清算があり得る最後のブロック（次の回の先頭）


def refresh_ids(state, res):
    """金庫が持つ NFT を番号順に少しずつ読み、借金のあるものを loans に入れる。毎回いちばん後ろの 1 区切り（新しく預けた人）も読む。"""
    loans = state.setdefault("loans", {})
    ok, b = multicall([(NFT, S_BAL + pad(VAULT))])[0]
    if not ok or len(b) < 32:
        raise RuntimeError("market_config_bad：NFT の数が読めない")
    total, at = word(b), state.get("cursor", 0)
    spans = [(max(0, total - IDS_CHUNK), total)] if total else []
    for _ in range(IDS_CHUNKS - 1):
        if at >= total:
            at = 0
            state["laps"] = state.get("laps", 0) + 1
        spans.append((at, min(total, at + IDS_CHUNK)))
        at += IDS_CHUNK
    ids = set()
    for a, z in spans:
        ids |= {str(word(b)) for ok, b in multicall([(NFT, S_IDX + pad(VAULT) + num(i)) for i in range(a, z)], IDS_CHUNK) if ok and len(b) >= 32}
    state["cursor"], state["nfts"] = at, total
    ids = sorted(ids)
    for i, (ok, b) in zip(ids, multicall([(VAULT, S_LOANS + num(int(i))) for i in ids], IDS_CHUNK)):
        if ok and len(b) >= 32 and word(b):
            loans.setdefault(i, {"ratio": 0, "debt": 0})         # 0 ＝ まだ読んでいない → 次に毎回の側で読む
        elif ok and len(b) >= 32 and i in loans:                 # 12-27：成功でも中身の無い答えは「借金 0」ではない
            close_loan(state, i)


def read_loans(state, ids):
    """loanInfo を読んで loans を直す。→ [(番号, 払う額)]（清算できる人だけ）と、値段の係が止まっている人数。"""
    loans, open_, halted = state["loans"], [], 0
    rows = multicall([(VAULT, S_INFO + num(int(i))) for i in ids], INFO_CHUNK) if ids else []
    for i, (ok, b) in zip(ids, rows):
        x = loans[i]
        if not ok or len(b) < 160:
            x["halted"] = error_name(b)          # 止まっている人は健全と数えない。前の割合のまま残し、毎回の側で見続ける
            halted += x["halted"] == HALTED
            continue
        x.pop("halted", None)
        debt, coll, cost = word(b, 0), word(b, 2), word(b, 3)
        if not debt:
            close_loan(state, i)
            continue
        x["debt"], x["ratio"] = debt / 1e6, round(coll / debt, 5)
        if cost and debt >= MIN_DEBT:
            open_.append((i, cost))
    return open_, halted


# ---------- 他人の清算 ----------

def takes_since(state, head, res):
    state.setdefault("fwd", head)
    chunk, takes = state.setdefault("chunk", LOG_CHUNK), []
    for _ in range(FWD_CHUNKS):
        frm, to = state["fwd"], min(state["fwd"] + chunk - 1, head - LOG_LAG)
        if to < frm:
            break
        try:
            logs = rpc("eth_getLogs", [{"address": VAULT, "fromBlock": hex(frm), "toBlock": hex(to), "topics": [T_LIQ]}], 30) or []
        except Exception as e:  # noqa: BLE001
            res["errors"] += 1
            k = rpc_kind(e)
            fail(res, k, f"logs:{e}")
            if k == "rpc_range":
                state["chunk"] = max(MIN_CHUNK, chunk // 2)
            break
        for lg in logs:
            d = bytes.fromhex((lg.get("data") or "0x")[2:])
            takes.append({"id": str(int(lg["topics"][1], 16)), "block": int(lg["blockNumber"], 16), "tx": lg.get("transactionHash"),
                          "by": adr(d) if len(d) >= 32 else None, "paid_usd": round(word(d, 3) / 1e6, 2) if len(d) >= 128 else None})
        state["fwd"] = to + 1
    return takes


def races(state, takes):
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for x in takes:
        mine, gone = (state.get("open") or {}).get(x["id"]), (state.get("gone") or {}).get(x["id"])
        if gone and gone["end"] and x["block"] > gone["end"]:
            gone = None                              # 終わった後に借り直した人の、別の清算
        seen = [o["block"] for o in (mine, gone) if o and o["block"]]
        k = "won_race" if seen and min(seen) < x["block"] else "lost_race" if gone or x["id"] in state["loans"] else "unknown"
        cum[k] += 1
        state["takes"] = (state.get("takes") or [])[-19:] + [{**x, "race": k}]
        if x["by"]:
            state.setdefault("liquidators", {})[x["by"]] = state.get("liquidators", {}).get(x["by"], 0) + 1
        (state.get("open") or {}).pop(x["id"], None)
        if gone:
            state["gone"].pop(x["id"])
    # その高さのログを読み終えた人は忘れる
    state["gone"] = {i: g for i, g in list((state.get("gone") or {}).items())[-GONE_MAX:] if not g["end"] or state.get("fwd", 0) <= g["end"]}


# ---------- 売り道 ----------

def pools(a, b):
    """a と b のプール（b の残高の多い順）。"""
    seen = []
    for ok, r in multicall([(f, S_POOL + pad(a) + pad(b) + num(fee)) for f in FACTORIES for fee in FEES]):
        if ok and len(r) >= 32 and adr(r) not in (ZERO, *seen):
            seen.append(adr(r))
    deep = multicall([(b, S_BAL + pad(p)) for p in seen]) if seen else []
    return [p for d, p in sorted(((word(r) if ok and len(r) >= 32 else 0, p) for (ok, r), p in zip(deep, seen)), reverse=True) if d]


def routes_for(state, token, now):
    """token を USDC に戻す道 [[(プール, 受け取る通貨), …], …]。USDC そのものは空の道 1 つ。30 分おきに深い順を読み直す。"""
    if token == USDC:
        return [[]]
    c = state.setdefault("routes", {}).get(token)
    if c and now - c["t"] < ROUTES_TTL:
        return c["r"]
    r = [[[p, USDC]] for p in pools(token, USDC)[:MAX_ROUTES]]
    if token != WETH:
        first, last = pools(token, WETH), pools(WETH, USDC)
        if first and last:
            r.append([[first[0], WETH], [last[0], USDC]])
    if r:
        state["routes"][token] = {"t": now, "r": r}
    return r


# ---------- 試算 ----------

def enc(sig, *args):
    ts = sig[sig.index("(") + 1:-1]
    return bytes.fromhex(sel(sig)[2:]) + (encode(ts.split(","), list(args)) if ts else b"")


def liq_data(i, t0, t1, repay, r0, r1, min_profit, me=DRY_ADDR):
    """共有の実行契約の run(...) の calldata。Morpho から USDC を借りる → 金庫に清算させる（LP の中身が届く）→ token0・token1 を今持っている全部 USDC に売る → 返す。
    道が None の側は売らない（LP が片側だけで、届く量が 0 の時。0 を売るとプールが断る）。残りは sweep で owner に送り、換金できない残りは送る係の確認が断る。"""
    head = bytes.fromhex(sel("liquidate((uint256,uint256,uint256,address,bytes,uint256))")[2:])
    inner = [(USDC, ZERO, ZERO, 0, enc("approve(address,uint256)", VAULT, repay)),
             (VAULT, ZERO, ZERO, 0, head + encode(["(uint256,uint256,uint256,address,bytes,uint256)"], [(int(i), 0, 0, me, b"", DEADLINE)])),
             (USDC, ZERO, ZERO, 0, enc("approve(address,uint256)", VAULT, 0))]
    left = [t0, t1]
    for tok, route in ((t0, r0), (t1, r1)):
        for pool, out in route or ():
            up = int(tok, 16) < int(out, 16)
            inner.append((pool, pool, tok, 68, enc("swap(address,bool,int256,uint160,bytes)", me, up, 0, SQRT_MIN if up else SQRT_MAX, b"")))
            left.append(out)
            tok = out
    outer = [(MORPHO, MORPHO, ZERO, 0, enc("flashLoan(address,uint256,bytes)", USDC, repay, encode(["address", STEP + "[]"], [USDC, inner])))]
    return SEL_RUN + encode([STEP + "[]", "address", "uint256", "address[]"], [outer, USDC, min_profit, [x for x in dict.fromkeys(left) if x != USDC]]).hex()


def override():
    return {DRY_ADDR: {"code": RUNTIME}}


def executor():
    """このチェーンの共有の実行契約の番地。runner が RUNNER_CTX で渡す（live/ai_shared.json）。まだ無ければ None。"""
    a = ((globals().get("RUNNER_CTX") or {}).get("executors") or {}).get(CHAIN)
    return a.lower() if a else None


def simulate(i, t0, t1, repay, r0, r1):
    """本番と同じ形で動かす → (利益（USDC、1e6 単位）か None, 理由, 使った道0, 道1)。最低利益を届かない額にして呼び、NoProfit に出る額を利益として読む。
    売りの 1 段目が「AS」（売る量が 0）で止まった側は、売らない形で 1 度だけやり直す。12-27：理由なしの取り消しは残高があっても起きるので、残高 0 とみなさない（売れなかった道として数え、次の道を試す）。"""
    for _ in range(3):
        try:
            rpc("eth_call", [{"from": DRY_OWNER, "to": DRY_ADDR, "data": liq_data(i, t0, t1, repay, r0, r1, 2 ** 200), "gas": hex(SIM_GAS)}, "latest", override()])
        except RpcError as e:
            if not is_revert(e):
                raise
            where, d = unwrap(e.err.get("data"))
        else:
            raise RuntimeError("実行契約が置けていない（取り消しにならなかった）")
        if d[:8] == E_NOPROFIT and not where:
            return int(d[8:72], 16), None, r0, r1
        if len(where) < 2:                                # 清算も売りも通ったが、借りた分を返せない
            return None, "RepayShort" if where else error_name("0x" + d), r0, r1
        k = where[1] - FIRST_SELL
        if k < 0:
            return None, error_name("0x" + d), r0, r1
        side = 0 if k < len(r0 or ()) else 1
        empty = bytes.fromhex(d[136:140]) == b"AS"
        if empty and k == (0 if side == 0 else len(r0 or ())):
            r0, r1 = (None, r1) if side == 0 else (r0, None)
            continue
        return None, f"sell{side}:" + error_name("0x" + d), r0, r1
    return None, "sell_empty", r0, r1


def gas_of(data):
    try:
        return int(rpc("eth_estimateGas", [{"from": DRY_OWNER, "to": DRY_ADDR, "data": data}, "latest", override()]), 16)
    except Exception:  # noqa: BLE001
        return GAS_FALLBACK


def min_profit_for(profit, gas_usd):
    """本番の minProfit（USDC、1e6 単位）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    return max(1, min(profit, max(profit // 2, int(1.5 * gas_usd * 1e6) + 1)))


def best_for(state, i, cost, now):
    """いちばん利益の大きい (利益, 返す額, 道0, 道1, token0, token1)。→ (best か None, 理由)。片側ずつ道を替えて比べる。"""
    ok, b = multicall([(NFT, S_POS + num(int(i)))])[0]
    if not ok or len(b) < 160:
        return None, "position_unread"
    t0, t1 = adr(b, 2), adr(b, 3)
    a, z = routes_for(state, t0, now), routes_for(state, t1, now)
    if not a or not z:
        return None, "no_route"
    repay, best, why, tried = cost + cost // 1000 + 1, None, None, set()       # 0.1% 多く借りる（次の秒の利息と値動きの分。余りはそのまま返す）
    one = [(0, 0)] + [(x, None) for x in range(1, len(a))] + [(None, y) for y in range(1, len(z))]
    # 12-27：片側ずつ替えて全部落ちたときだけ、両側とも 2 番目より後の組を MORE_PAIRS 個まで試す（両側の 1 番目の道が同時に使えないと、通る組を見落としていた）
    more = sorted(((x, y) for x in range(1, len(a)) for y in range(1, len(z))), key=sum)[:MORE_PAIRS]
    for n, pair in enumerate(one + more):
        if n >= len(one) and best:
            break
        x = pair[0] if pair[0] is not None else (best[6] if best else 0)
        y = pair[1] if pair[1] is not None else (best[7] if best else 0)
        if (x, y) in tried:
            continue
        tried.add((x, y))
        p, why_now, r0, r1 = simulate(i, t0, t1, repay, a[x], z[y])
        if p is None:
            why = why_now
            if why in (HALTED, "NotLiquidatable"):
                break                                  # 道を替えても同じ
            continue
        if best is None or p > best[0]:
            best = (p, repay, r0, r1, t0, t1, x, y)
    return best, why


# ---------- 1 回分 ----------

def step(state: dict) -> dict:
    t0 = time.time()
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "sim_positive_now": 0, "fail_kind": {}, "candidates": []}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        fail(res, "market_config_bad" if "market_config_bad" in str(e) else "sim_revert_protocol" if is_revert(e) else rpc_kind(e), f"{type(e).__name__}:{e}")
        res["last_error"] = f"{type(e).__name__}: {e}"[:200]
    res["sec"] = round(time.time() - t0, 2)
    return res


def _step(state, res):
    now = time.time()
    head = int(rpc("eth_blockNumber", []), 16)
    loans = state.setdefault("loans", {})
    for g in state.setdefault("gone", {}).values():
        g["end"] = g["end"] or head
    (ok, feed), (ok2, vinfo) = multicall([(ETH_USD_FEED, sel("latestRoundData()")), (VAULT, S_VINFO)])
    if not ok or len(feed) < 64 or not word(feed, 1):
        return fail(res, "price_unreliable")
    eth = word(feed, 1) / 1e8
    last = state.get("sweep") or {"t": 0, "px": eth}
    sweep = now - last["t"] >= SWEEP_SEC or abs(eth / last["px"] - 1) >= SWEEP_MOVE
    # 急いでいる人から：毎回の側を先に読み、一覧の読み直しは最後にする
    ids = list(loans) if sweep else [i for i, x in loans.items() if x["ratio"] < HOT_RATIO or x.get("halted")]
    open_, halted = read_loans(state, sorted(ids, key=lambda i: loans[i]["ratio"]))
    if sweep:
        state["sweep"] = {"t": now, "px": eth}
    opened, broken = state.setdefault("open", {}), {i for i, _ in open_}
    for i in [i for i in opened if i not in broken and not (loans.get(i) or {}).get("halted")]:
        opened.pop(i)
    if not open_:
        fail(res, "no_opportunity")
    gas_price = int(rpc("eth_gasPrice", []), 16)
    # 12-27：試算が落ちた人・黒字にならない人は後ろへ回す（売れない大口が枠を埋めると、小さい人に順番が来なかった）
    tried = state["tried"] = {i: t for i, t in (state.get("tried") or {}).items() if i in broken}
    for i, cost in sorted(open_, key=lambda x: (tried.get(x[0], 0), -x[1]))[:MAX_CANDIDATES]:
        if gas_price <= 0:                   # 12-29：ガス単価 0 を、ガス代 0 の黒字と数えない
            fail(res, "price_unreliable", "ガス単価が 0")
            break
        if res.get("intents") and time.time() - now > QUICK_SEC:
            res["budget_cut"] = 1
            break
        res["opportunities"] += 1
        row = {"id": i, "ratio": loans[i]["ratio"], "debt_usd": round(loans[i]["debt"], 2), "cost_usd": cost / 1e6, "block": head}
        res["candidates"].append(row)
        best, why = best_for(state, i, cost, now)
        tried[i] = now
        if best is None:
            row["why"] = why
            fail(res, "no_route" if why == "no_route" else "sim_revert_swap" if why == "RepayShort" or why.startswith("sell") else "sim_revert_protocol", f"{i}:{why}")
            continue
        gas_usd = gas_of(liq_data(i, best[4], best[5], best[1], best[2], best[3], 1)) * gas_price / 1e18 * eth
        net = best[0] / 1e6 - gas_usd
        row.update({"profit_usdc": best[0] / 1e6, "gas_usd": round(gas_usd, 4), "net_usd": round(net, 4), "route": [best[2], best[3]]})
        if net <= 0:
            fail(res, "sim_negative")
            continue
        tried.pop(i)
        res["sim_positive_now"] += 1
        new = i not in opened
        if new or now - opened[i]["t"] >= RESEND_SEC:
            me = executor()                      # 番地が分からない間（共有の契約がまだ無い）は、プラスを数えるだけで依頼は出さない
            opened[i] = {"block": head if new else opened[i]["block"], "net": round(net, 4), "t": now if me else 0}      # t＝依頼を出した時刻（12-27：番地が入ったらすぐ 1 件目を出す）
            if me:
                res.setdefault("intents", []).append({"chain": CHAIN, "why": f"LP {i} 純益 {net:.4f} ドル",
                                                      "data": liq_data(i, best[4], best[5], best[1], best[2], best[3], min_profit_for(best[0], gas_usd), me)})
        if new:                                  # 同じ人の同じ機会は 1 回だけ数える
            res["positive"] += 1
            res["sim_positive_step"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + net, 4)
    # 依頼が出来た回は、ほかの読み取りを待たせずにすぐ渡す（他人の清算の見比べと一覧は次の回。ただし SCAN_MAX_SEC まで）
    if not res.get("intents") or now - state.setdefault("scan_t", now) >= SCAN_MAX_SEC:
        state["scan_t"] = now
        races(state, takes_since(state, head, res))
        if now - state.get("ids_t", 0) >= IDS_SEC:
            refresh_ids(state, res)
            state["ids_t"] = now
    seen = sum(x["debt"] for x in loans.values())
    res.update({"head": head, "eth_usd": eth, "gas_gwei": round(gas_price / 1e9, 5), "nfts": state.get("nfts"), "laps": state.get("laps", 0), "with_debt": len(loans),
                "debt_usd_market": round(word(vinfo) / 1e6, 2) if ok2 and len(vinfo) >= 32 else None, "debt_usd_seen": round(seen, 2), "read_now": len(ids), "halted_now": halted,
                "broken_now": len(open_), "nearest": [{"id": i, "hf": x["ratio"], "debt_usd": round(x["debt"], 2)} for i, x in sorted(loans.items(), key=lambda kv: kv[1]["ratio"]) if x["ratio"] and x["debt"] >= 20][:8],
                "scan": {"fwd": state.get("fwd"), "chunk": state.get("chunk")}, "race_cum": state.get("race_cum"), "last_takes": (state.get("takes") or [])[-3:],
                "top_liquidators": sorted((state.get("liquidators") or {}).items(), key=lambda kv: -kv[1])[:5]})
