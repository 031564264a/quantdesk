"""fb_liq_revert_arb：Revert Lend（Uniswap v3 の LP を担保に USDC を貸す金庫）の清算を、本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：earner-pc（Claude Opus 5.6、2026-12-24）。実資金なし・送信なし・鍵なし。同じ中身を fb_liq_revert_base・fb_liq_revert_arb・fb_liq_revert_eth に置く（違うのは「チェーンごとの値」だけ。テストで確かめる）。
根拠：notes/earners/2026-12-24-revert-lend-liquidation.md（scout-pc。件数・受領書・残っていた長さ）。
まねた相手：送り主 0x862a6d56013c803d3a07b180882898bbf60aceaa → 契約 0xe9e8489181c13d5b4c5471de0fc540ef5dad38fc（Base 34 件）・0x1eaf2060ca863556f9c2773c750574c831fcc22c（Arbitrum 49 件）。
証拠の取引：Base 0xd3a9ef9bfb12c9a56447bd6e31fca693dd65429aa77b4b33e417c5b03a7235e5（12-05、USDC 7,641.80 を返して +150.39 USDC、ガス 0.000384 ETH。割れてから 12〜15 秒残っていた）
          Arbitrum 0xde2554ec16adc57379a11bb0ead61c110d22f2c36c7584b744f4f97765ca0580（USDC 12,059.83 を返して +294.35 USDC、ガス 0.000367 ETH）
          Ethereum 0xae72fd3ebe714d523268b6c5fc21ad77bfe51496fc1ee59b48be39ca10f3558d（12-05、USDC 2,053.63 を返して +0.0314 WETH、ガス 0.0018 ETH。割れてから 約 48 秒残っていた）
なぜ取れる見込みがあるか：金庫の値段の係は、プールの値段と Chainlink が 2% より離れると止まる（PriceDifferenceExceeded）。急落の間は清算できず、追いついた時にまとめて開く。
  その後に数秒〜26 秒残っていた例がある（Base の大きい 18 件のうち 5 件）。静かな日の大きい件は同じブロックの速さ勝負で、負ける見込みが高い（race_cum で測る）。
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
NAME = "fb_liq_revert_arb"
CHAIN = "arbitrum"
VAULT = "0x74e6afef5705beb126c6d3bf46f8fad8f3e07825"          # Revert Lend の USDC の金庫（asset() で確認）
NFT = "0xc36442b4a4522e871399cd717abdd847ab11fe88"            # Uniswap v3 の LP の NFT の係
USDC = "0xaf88d065e77c8cc2239327c5edb3a432268e5831"
WETH = "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"
MORPHO = "0x6c247b1f6182318877311737bac0844baa518f5e"         # 12-24 06:52 の USDC の残高 311,490（これより大きい返済は借りられない）
ETH_USD_FEED = "0x639fe6ab55c921f74e7fac1ee960c0b6293ba612"   # Chainlink ETH/USD（8 桁）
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
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"
ZERO = "0x" + "0" * 40


def kec(b):
    k = keccak.new(digest_bits=256)
    k.update(b)
    return k.digest()


def sel(sig):
    return "0x" + kec(sig.encode()).hex()[:8]


HOPS = "(address,address)[]"
SEL_LIQ = sel(f"liquidate(uint256,address,address,uint256,{HOPS},{HOPS},uint256)")
S_BAL, S_IDX, S_LOANS, S_INFO = sel("balanceOf(address)"), sel("tokenOfOwnerByIndex(address,uint256)"), sel("loans(uint256)"), sel("loanInfo(uint256)")
S_POS, S_POOL, S_VINFO = sel("positions(uint256)"), sel("getPool(address,address,uint24)"), sel("vaultInfo()")
T_LIQ = "0x" + kec(b"Liquidate(uint256,address,address,uint256,uint256,uint256,uint256,uint256,uint256)").hex()
ERRORS = {sel(x)[2:]: x.split("(")[0] for x in ("NotOwner()", "Busy()", "BadCallback()", "BadRoute()", "WrongTokens(uint256,uint256)", "SwapShort(uint256,uint256)",
                                               "NotEnoughProfit(uint256,uint256)", "Leftover(address,uint256)", "TokenCallFailed()", "PriceDifferenceExceeded()", "NotLiquidatable()")}
HALTED = "PriceDifferenceExceeded"
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610090575f3560e01c80637a4e4ecf116100635780637a4e4ecf1461010d5780638da5cb5b14610120578063d8fbc83314610132578063fa461e33146100ba578063fbfa77cf14610145575f80fd5b806307bddf171461009457806323a69e75146100ba57806331f57072146100cf5780633e413bee146100e2575b5f80fd5b6100a76100a2366004611152565b610158565b6040519081526020015b60405180910390f35b6100cd6100c8366004611238565b6104a4565b005b6100cd6100dd366004611287565b6104ef565b6003546100f5906001600160a01b031681565b6040516001600160a01b0390911681526020016100b1565b6100cd61011b3660046112cf565b61062e565b5f546100f5906001600160a01b031681565b6001546100f5906001600160a01b031681565b6002546100f5906001600160a01b031681565b5f80546001600160a01b03163314610183576040516330cd747160e01b815260040160405180910390fd5b600454156101a457604051633ef3337560e01b815260040160405180910390fd5b876001600160a01b0316896001600160a01b031614806101c45750600285115b806101cf5750600283115b156101ed5760405163c4c321d160e01b815260040160405180910390fd5b600160049081556003546040516370a0823160e01b815230928101929092525f916001600160a01b03909116906370a0823190602401602060405180830381865afa15801561023e573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061026291906112f9565b905060015f9054906101000a90046001600160a01b03166001600160a01b031663e0232b4260035f9054906101000a90046001600160a01b03168a8e8e8e8d8d8d8d6040516020016102ba979695949392919061136f565b6040516020818303038152906040526040518463ffffffff1660e01b81526004016102e79392919061140f565b5f604051808303815f87803b1580156102fe575f80fd5b505af1158015610310573d5f803e3d5ffd5b50506003546040516370a0823160e01b81523060048201525f93506001600160a01b0390911691506370a0823190602401602060405180830381865afa15801561035c573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061038091906112f9565b9050818110156103b25760405163ba0e3cc360e01b815260048101829052602481018390526044015b60405180910390fd5b6103bc8282611452565b9250838310806103ca575082155b156103f25760405163c7cdcdad60e01b815260048101849052602481018590526044016103a9565b5f600481905560035490546040516001600160a01b0391821660248201526044810186905261045b92919091169063a9059cbb906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b03838183161783525050505061068c565b8b7fa7c1efbe8c264edbfd86d7edf1a6b82896995680f966de445fc3b6e0531bf41a8460405161048d91815260200190565b60405180910390a250509998505050505050505050565b6005546001600160a01b0316331415806104c15750600454600114155b156104df57604051630d84beff60e31b815260040160405180910390fd5b6104e98484610730565b50505050565b6001546001600160a01b03163314158061050c5750600454600114155b1561052a57604051630d84beff60e31b815260040160405180910390fd5b5f8080808061053b8688018861158a565b945094509450945094505f806105538787878d61077c565b91509150610562868386610caa565b61056d858285610caa565b6003546040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156105b3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105d791906112f9565b90508a8110156106045760405163ba0e3cc360e01b815260048101829052602481018c90526044016103a9565b600354600154610621916001600160a01b0390811691168d6110c1565b5050505050505050505050565b5f546001600160a01b03163314610658576040516330cd747160e01b815260040160405180910390fd5b5f546040516001600160a01b0390911660248201526044810182905261068890839063a9059cbb9060640161042a565b5050565b5f80836001600160a01b0316836040516106a69190611617565b5f604051808303815f865af19150503d805f81146106df576040519150601f19603f3d011682016040523d82523d5f602084013e6106e4565b606091505b509150915081158061071257508051158015906107125750808060200190518101906107109190611632565b155b156104e957604051631fa04fcd60e11b815260040160405180910390fd5b600654600554610688916001600160a01b039081169163a9059cbb91165f861361075a578461075c565b855b6040516001600160a01b039092166024830152604482015260640161042a565b6040516370a0823160e01b81523060048201525f90819081906001600160a01b038716906370a0823190602401602060405180830381865afa1580156107c4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906107e891906112f9565b6040516370a0823160e01b81523060048201529091505f906001600160a01b038716906370a0823190602401602060405180830381865afa15801561082f573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061085391906112f9565b6003546040516370a0823160e01b81523060048201529192505f916001600160a01b03909116906370a0823190602401602060405180830381865afa15801561089e573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108c291906112f9565b6003546002549192506108e2916001600160a01b039182169116886110c1565b6002546040805160c0810182528b81525f60208083018290528284018290523060608401528351908101845290815260808201524260a082015290516325908dc360e21b81526001600160a01b0390921691639642370c9161094691600401611658565b60408051808303815f875af1158015610961573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061098591906116b9565b6003546002549297509095506109a8916001600160a01b0391821691165f6110c1565b6003546001600160a01b0390811690891603610ae7576040516370a0823160e01b8152306004820152849083906001600160a01b038a16906370a0823190602401602060405180830381865afa158015610a04573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a2891906112f9565b610a329190611452565b141580610aba5750610a4485826116db565b6003546040516370a0823160e01b815230600482015288916001600160a01b0316906370a0823190602401602060405180830381865afa158015610a8a573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610aae91906112f9565b610ab891906116db565b105b15610ae257604051635a2f732b60e01b815260048101869052602481018590526044016103a9565b610c9e565b6003546001600160a01b0390811690881603610b83576040516370a0823160e01b8152306004820152859084906001600160a01b038b16906370a0823190602401602060405180830381865afa158015610b43573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b6791906112f9565b610b719190611452565b141580610aba5750610a4484826116db565b6040516370a0823160e01b8152306004820152859084906001600160a01b038b16906370a0823190602401602060405180830381865afa158015610bc9573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610bed91906112f9565b610bf79190611452565b141580610c7657506040516370a0823160e01b8152306004820152849083906001600160a01b038a16906370a0823190602401602060405180830381865afa158015610c45573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c6991906112f9565b610c739190611452565b14155b15610c9e57604051635a2f732b60e01b815260048101869052602481018590526044016103a9565b50505094509492505050565b6003546001600160a01b0384811691161480610cc4575081155b15610cce57505050565b80511580610d1e575060035481516001600160a01b03909116908290610cf690600190611452565b81518110610d0657610d066116ee565b6020026020010151602001516001600160a01b031614155b15610d3c5760405163c4c321d160e01b815260040160405180910390fd5b5f5b81518110156104e9575f828281518110610d5a57610d5a6116ee565b60200260200101519050835f1480610d875750846001600160a01b031681602001516001600160a01b0316145b15610da55760405163c4c321d160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f9085906001600160a01b038816906370a0823190602401602060405180830381865afa158015610deb573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e0f91906112f9565b610e199190611452565b60208301516040516370a0823160e01b81523060048201529192505f916001600160a01b03909116906370a0823190602401602060405180830381865afa158015610e66573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e8a91906112f9565b8351600580546001600160a01b039283166001600160a01b03199182168117909255600680548c85169216821790556020870151939450929091169091109063128acb0830838a81610ef05773fffd8963efd1fc6a506488495d951d5263988d25610ef7565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610f5e573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610f8291906116b9565b5050600580546001600160a01b03191690556040516370a0823160e01b81523060048201525f906001600160a01b038a16906370a0823190602401602060405180830381865afa158015610fd8573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ffc91906112f9565b905083811461103057604051634f6f40a360e01b81526001600160a01b038a166004820152602481018290526044016103a9565b60208501516040516370a0823160e01b815230600482015284916001600160a01b0316906370a0823190602401602060405180830381865afa158015611078573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061109c91906112f9565b6110a69190611452565b97508460200151985050505050508080600101915050610d3e565b6040516001600160a01b0383166024820152604481018290526110ee90849063095ea7b39060640161042a565b505050565b6001600160a01b0381168114611107575f80fd5b50565b5f8083601f84011261111a575f80fd5b50813567ffffffffffffffff811115611131575f80fd5b6020830191508360208260061b850101111561114b575f80fd5b9250929050565b5f805f805f805f805f60e08a8c03121561116a575f80fd5b8935985060208a013561117c816110f3565b975060408a013561118c816110f3565b965060608a0135955060808a013567ffffffffffffffff808211156111af575f80fd5b6111bb8d838e0161110a565b909750955060a08c01359150808211156111d3575f80fd5b506111e08c828d0161110a565b9a9d999c50979a9699959894979660c00135949350505050565b5f8083601f84011261120a575f80fd5b50813567ffffffffffffffff811115611221575f80fd5b60208301915083602082850101111561114b575f80fd5b5f805f806060858703121561124b575f80fd5b8435935060208501359250604085013567ffffffffffffffff81111561126f575f80fd5b61127b878288016111fa565b95989497509550505050565b5f805f60408486031215611299575f80fd5b83359250602084013567ffffffffffffffff8111156112b6575f80fd5b6112c2868287016111fa565b9497909650939450505050565b5f80604083850312156112e0575f80fd5b82356112eb816110f3565b946020939093013593505050565b5f60208284031215611309575f80fd5b5051919050565b8183525f60208085019450825f5b85811015611364578135611331816110f3565b6001600160a01b039081168852828401359061134c826110f3565b1687840152604096870196919091019060010161131e565b509495945050505050565b8781526001600160a01b0387811660208301528616604082015260a0606082018190525f906113a19083018688611310565b82810360808401526113b4818587611310565b9a9950505050505050505050565b5f5b838110156113dc5781810151838201526020016113c4565b50505f910152565b5f81518084526113fb8160208601602086016113c2565b601f01601f19169290920160200192915050565b60018060a01b0384168152826020820152606060408201525f61143560608301846113e4565b95945050505050565b634e487b7160e01b5f52601160045260245ffd5b818103818111156114655761146561143e565b92915050565b634e487b7160e01b5f52604160045260245ffd5b6040805190810167ffffffffffffffff811182821017156114a2576114a261146b565b60405290565b604051601f8201601f1916810167ffffffffffffffff811182821017156114d1576114d161146b565b604052919050565b5f82601f8301126114e8575f80fd5b8135602067ffffffffffffffff8211156115045761150461146b565b611512818360051b016114a8565b82815260069290921b84018101918181019086841115611530575f80fd5b8286015b8481101561157f576040818903121561154b575f80fd5b61155361147f565b813561155e816110f3565b81528185013561156d816110f3565b81860152835291830191604001611534565b509695505050505050565b5f805f805f60a0868803121561159e575f80fd5b8535945060208601356115b0816110f3565b935060408601356115c0816110f3565b9250606086013567ffffffffffffffff808211156115dc575f80fd5b6115e889838a016114d9565b935060808801359150808211156115fd575f80fd5b5061160a888289016114d9565b9150509295509295909350565b5f82516116288184602087016113c2565b9190910192915050565b5f60208284031215611642575f80fd5b81518015158114611651575f80fd5b9392505050565b6020815281516020820152602082015160408201526040820151606082015260018060a01b0360608301511660808201525f608083015160c060a08401526116a360e08401826113e4565b905060a084015160c08401528091505092915050565b5f80604083850312156116ca575f80fd5b505080516020909101519092909150565b808201808211156114655761146561143e565b634e487b7160e01b5f52603260045260245ffdfea2646970667358221220f1f7bdcc81dce7d41387782fbc1c3518449c92d2c1ffeab21df9aaaf7237bfe364736f6c63430008180033"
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

def liq_data(i, t0, t1, repay, r0, r1, min_profit):
    return SEL_LIQ + encode(["uint256", "address", "address", "uint256", HOPS, HOPS, "uint256"],
                            [int(i), t0, t1, repay, [tuple(h) for h in r0], [tuple(h) for h in r1], min_profit]).hex()


def override():
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {"0x" + num(i): "0x" + pad(v) for i, v in enumerate((DRY_OWNER, MORPHO, VAULT, USDC))}}}


def simulate(data):
    """→ 利益（USDC、1e6 単位）。取り消しは RpcError。"""
    return int(rpc("eth_call", [{"from": DRY_OWNER, "to": DRY_ADDR, "data": data, "gas": hex(SIM_GAS)}, "latest", override()]), 16)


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
        try:
            p = simulate(liq_data(i, t0, t1, repay, a[x], z[y], 0))
        except RpcError as e:
            if not is_revert(e):
                raise
            why = error_name(e.err.get("data"))
            if why in (HALTED, "NotLiquidatable"):
                break                                  # 道を替えても同じ
            continue
        if best is None or p > best[0]:
            best = (p, repay, a[x], z[y], t0, t1, x, y)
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
            fail(res, "no_route" if why == "no_route" else "sim_revert_swap" if why == "SwapShort" else "sim_revert_protocol", f"{i}:{why}")
            continue
        gas_usd = gas_of(liq_data(i, best[4], best[5], best[1], best[2], best[3], 0)) * gas_price / 1e18 * eth
        net = best[0] / 1e6 - gas_usd
        row.update({"profit_usdc": best[0] / 1e6, "gas_usd": round(gas_usd, 4), "net_usd": round(net, 4), "route": [best[2], best[3]]})
        if net <= 0:
            fail(res, "sim_negative")
            continue
        tried.pop(i)
        res["sim_positive_now"] += 1
        new = i not in opened
        if new or now - opened[i]["t"] >= RESEND_SEC:
            opened[i] = {"block": head if new else opened[i]["block"], "net": round(net, 4), "t": now}
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"LP {i} 純益 {net:.4f} ドル",
                                                  "data": liq_data(i, best[4], best[5], best[1], best[2], best[3], min_profit_for(best[0], gas_usd))})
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
