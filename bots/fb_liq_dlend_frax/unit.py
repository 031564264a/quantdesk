"""fb_liq_dlend_frax：Fraxtal（chainId 252）の dTRINITY dLEND（Aave v3 型、Pool 0xd76c827ee2ce1e37c37fc2ce91376812d3c9bce2）の清算を、
本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：earner-pc（Claude Opus 5.6、2026-12-24）。実資金なし・送信なし・鍵なし。
まねた相手（同じ dTRINITY dLEND の Sonic 版の清算者）：契約 0x899282abc395f959b8612c5fb03cb3cafd5c9a8a（送り主 0x9edd211b2deb6176e19e4931dda3441171bfd35a）
証拠の取引（Sonic、ブロック 77703611）：0x073e70d3b252f8a446382859d83dbd3eedd5f06fce0a1c9a79fb2c45bae62262
  dUSD 2.9475 を dUSD 自身のフラッシュ発行で出す → liquidationCall → 受け取った担保（scETH → WETH）を売る → dUSD を買い戻して燃やす → 残り 2.971363 USDC。
  この単位は同じ手順を Fraxtal の Pool・dUSD・Curve で行うだけ（Sonic の dUSD は約 3 セントに落ちているので額は比べられない。Fraxtal の dUSD は約 1 ドル）。
Fraxtal の Pool での過去の清算者：未確認（答え待ち）
なぜ速さを競わないと見るか：借入は dUSD だけで、12-24 01:42 の借入年利は 102.4%。借り手は値動きが無くても利息だけで毎日 約 0.28% ずつ近づくので、
  割れる時刻を前もって計算できる（due に出す。年利は動くので目安）。
元手：要らない。dUSD は自分自身のフラッシュ発行（ERC-3156）を手数料 0・上限なしで出す（maxFlashLoan・flashFee で確認）。
売り場（全部 Curve。12-24 01:45 の残高）：sfrxUSD → dUSD 0x5ecfa694（dUSD 23,198・sfrxUSD 16,853）、sUSDe → frxUSD 0x8b4e5263（frxUSD 1,342 と浅い）、
  frxETH・WFRAX → frxUSD 0xa0d39113、sfrxETH → frxETH 0xf2f426fe、frxUSD → dUSD 0x9ca648d2（954・1,040）、利益は dUSD → frxUSD → USDC 0xa8eb7b41（USDC 24,891）。
確かめたこと：値段の窓口（オラクル）だけを試算の中で差し替えて健全度を下げ、実在の借り手 0xdc90f04a… の清算を本物の Pool・dUSD・Curve で最後まで流した
  （返済 3 dUSD → 残り 0.867903 USDC。差し替えないと 45＝まだ割れていない）。これは動作の確認で、利益の実績ではない。
やること（1 回 = 30 秒ごと）：①Borrow・LiquidationCall のログで借り手を足す ②全員の getUserAccountData を読む ③割れた人を、担保ごと・大きさごとに試算する
  ④ガスの後プラスなら positive（同じ人の同じ機会は 1 回だけ）⑤他人の清算と見比べて won_race / lost_race / unknown を数える。
割り込みはしない。自己完結（他の bot を import しない）。他人の利益は est_net_usd に数えない。
"""
import json
import math
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_dlend_frax"
CHAIN = "frax"
RELAY = "http://127.0.0.1:8545/paper/frax"

POOL = "0xd76c827ee2ce1e37c37fc2ce91376812d3c9bce2"
ORACLE = "0x29adcba0244be0dd9220ae114f8edae5ccda87ab"
DUSD = "0x788d96f655735f52c676a133f4dfc53cec614d4a"        # 6 桁。借りられるのはこれだけ
SFRXUSD = "0xfc00000000000000000000000000000000000008"
SUSDE = "0x211cc4dd073734da055fbf44a2b4667d5e5fe5d2"
FRXETH = "0xfc00000000000000000000000000000000000006"
SFRXETH = "0xfc00000000000000000000000000000000000005"
WFRAX = "0xfc00000000000000000000000000000000000002"       # ガス代の通貨 FRAX をラップしたもの
FRXUSD = "0xfc00000000000000000000000000000000000001"
USDC = "0xdcc0f2d8f90fde85b10ac1c8ab57dc0ae946a543"        # 6 桁
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"

P_SFRX = "0x5ecfa6940a33a2dad5c473896452f018c6c04577"      # dUSD(0) / sfrxUSD(1)
P_DUSD = "0x9ca648d2f51098941688db9a0beb1dadc2d1b357"      # frxUSD(0) / dUSD(1)
P_USDC = "0xa8eb7b41fe8df7ea3de982397ad183721784d987"      # frxUSD(0) / USDC(1)
P_SUSDE = "0x8b4e5263e8d6cc0bbf31edf14491fc6077b88229"     # frxUSD(0) / sUSDe(1)
P_FRXETH = "0xf2f426fe123de7b769b2d4f8c911512f065225d3"    # frxETH(0) / sfrxETH(1)
P_TRI = "0xa0d3911349e701a1f49c1ba2dda34b4ce9636569"       # frxUSD(0) / frxETH(1) / WFRAX(2)、番号は uint256
H_FRX_DUSD = (P_DUSD, 0, 0, 1, DUSD)
ROUTES = {   # 担保 → dUSD。Hop = (プール, 種類, i, j, 受け取る通貨)
    SFRXUSD: [(P_SFRX, 0, 1, 0, DUSD)],
    SUSDE: [(P_SUSDE, 0, 1, 0, FRXUSD), H_FRX_DUSD],
    FRXETH: [(P_TRI, 1, 1, 0, FRXUSD), H_FRX_DUSD],
    SFRXETH: [(P_FRXETH, 0, 1, 0, FRXETH), (P_TRI, 1, 1, 0, FRXUSD), H_FRX_DUSD],
    WFRAX: [(P_TRI, 1, 2, 0, FRXUSD), H_FRX_DUSD],
}
EXIT = [(P_DUSD, 0, 1, 0, FRXUSD), (P_USDC, 0, 0, 1, USDC)]   # 利益：dUSD → frxUSD → USDC

SEED_BLOCK = 45616698      # ここまでの借り手は下の種に入っている（requests/rpc の earner-20261224-0145-frax-dlend-borrowers1〜3）
SEED_USERS = (
    "0xb2f97ac76b8f5857486725b7151a5243fa59d08d",
    "0xdc90f04a9d7b6cb30674007dda5dfa108ada082c",
    "0xec0bd02b8e2bbbc835e1a405e96a74d5d85086bd",
    "0xdd8936decb7baea1ca39d414aca4ab431c437f33",
    "0xf60de76791c2f09995df52aa1c6e2e7dcf1e75d7",
    "0xe170ed9d77792397271d564c7161351d69fe9300",
    "0x2d42d6bb3d18a7be35d76b599aee9d3358b22b3e",
)
LOG_CHUNK = 5000             # 公開ノードの上限
FWD_CHUNKS = 12              # 1 回に最大 6 万ブロックまで追いつく（30 秒で約 15 ブロック進む）
LOG_LAG = 2
MC_CHUNK = 100
MAX_CANDIDATES = 4
SIZES = ((1, 1), (1, 2), (1, 4), (1, 10), (1, 25), (1, 60), (1, 150))   # 借金に対する割合。取れる上限は Pool が決める
MIN_DEBT = 200_000           # 0.2 dUSD より小さい借金は見ない
GAS_USED = 1_200_000         # 12-24 に eth_estimateGas が 1,171,964、eth_simulateV1 の gasUsed が 936,692（1 段の道。受領書ではまだ測っていない）
L1_FEE_USD = 0.002           # OP 型の L1 の手数料の見積もり（未測定）
SIM_GAS = 8_000_000
DRY_ADDR = "0x00000000000000000000000000000000000fb2ae"
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"


def kec(b):
    k = keccak.new(digest_bits=256)
    k.update(b)
    return k.digest()


def sel(sig):
    return "0x" + kec(sig.encode()).hex()[:8]


HOPS = "(address,uint8,uint8,uint8,address)[]"
SEL_LIQ = sel(f"liquidate(address,address,uint256,{HOPS},{HOPS},uint256)")
T_BORROW = "0x" + kec(b"Borrow(address,address,address,uint256,uint8,uint256,uint16)").hex()
T_LIQ = "0x" + kec(b"LiquidationCall(address,address,address,uint256,uint256,address,bool)").hex()
ERRORS = {sel(x)[2:]: x.split("(")[0] for x in ("NotOwner()", "Busy()", "BadCallback()", "BadRoute()", "SwapShort(uint256,uint256)",
                                               "NotEnoughProfit(uint256,uint256)", "Leftover(address,uint256)", "TokenCallFailed()")}
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610060575f3560e01c806316f0115b1461006457806323e30c8b146100945780637a4e4ecf146100b55780638da5cb5b146100ca578063b982097e146100dc578063de1409ce146100ef575b5f80fd5b600154610077906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100a76100a2366004610deb565b610102565b60405190815260200161008b565b6100c86100c3366004610e8d565b610426565b005b5f54610077906001600160a01b031681565b6100a76100ea366004610eff565b6104b1565b600254610077906001600160a01b031681565b6002545f906001600160a01b03163314158061012757506001600160a01b0387163014155b8061014057506002546001600160a01b03878116911614155b8061014e5750600354600114155b1561016c57604051630d84beff60e31b815260040160405180910390fd5b5f808061017b8587018761108c565b6040516370a0823160e01b815230600482015292955090935091505f906001600160a01b038516906370a0823190602401602060405180830381865afa1580156101c7573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906101eb919061115d565b60025460015491925061020b916001600160a01b0391821691168b610933565b60015460025460405162a718a960e01b81526001600160a01b03878116600483015291821660248201528582166044820152606481018c90525f608482015291169062a718a99060a4015f604051808303815f87803b15801561026c575f80fd5b505af115801561027e573d5f803e3d5ffd5b505060025460015461029f93506001600160a01b039182169250165f610933565b815115610326576040516370a0823160e01b815230600482015261032490859083906001600160a01b038316906370a0823190602401602060405180830381865afa1580156102f0573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610314919061115d565b61031e9190611188565b84610965565b505b6002546040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa15801561036c573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610390919061115d565b905061039c898b6111a1565b8110156103d557806103ae8a8c6111a1565b60405163ba0e3cc360e01b8152600481019290925260248201526044015b60405180910390fd5b6002546103f5906001600160a01b0316806103f08c8e6111a1565b610933565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99b9a5050505050505050505050565b5f546001600160a01b03163314610450576040516330cd747160e01b815260040160405180910390fd5b5f546040516001600160a01b039091166024820152604481018290526104ad90839063a9059cbb906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b038381831617835250505050610d2a565b5050565b5f80546001600160a01b031633146104dc576040516330cd747160e01b815260040160405180910390fd5b600354156104fd57604051633ef3337560e01b815260040160405180910390fd5b600385118061050c5750600283115b1561052a5760405163c4c321d160e01b815260040160405180910390fd5b8415610580576002546001600160a01b03168686610549600182611188565b818110610558576105586111b4565b905060a00201608001602081019061057091906111c8565b6001600160a01b03161415610593565b6002546001600160a01b038a8116911614155b156105b15760405163c4c321d160e01b815260040160405180910390fd5b60016003556002546040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156105fc573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610620919061115d565b905060025f9054906101000a90046001600160a01b03166001600160a01b0316635cffe9de3060025f9054906101000a90046001600160a01b03168b8e8e8d8d60405160200161067394939291906111ea565b6040516020818303038152906040526040518563ffffffff1660e01b81526004016106a194939291906112c9565b6020604051808303815f875af11580156106bd573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106e1919061131c565b506002546040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610728573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061074c919061115d565b9050818110156107795760405163ba0e3cc360e01b815260048101829052602481018390526044016103cc565b6107838282611188565b6002549093506001600160a01b031685158015906107a057505f84115b1561087557600254604080516020808a028201810190925288815261080d926001600160a01b0316918791908b908b9081905f9085015b82821015610803576107f460a0830286013681900381019061133b565b815260200190600101906107d7565b5050505050610965565b9350868661081c600182611188565b81811061082b5761082b6111b4565b905060a00201608001602081019061084391906111c8565b6002549091506001600160a01b03908116908216036108755760405163c4c321d160e01b815260040160405180910390fd5b84841080610881575083155b156108a95760405163c7cdcdad60e01b815260048101859052602481018690526044016103cc565b5f6003819055546040516001600160a01b039091166024820152604481018590526108de90829063a9059cbb9060640161047c565b604080516001600160a01b038e81168252602082018790528d16917fde0aa27286f5cb3a4ed853dc4823ead62d63e92cdf13de09d6aece56970721a4910160405180910390a250505098975050505050505050565b6040516001600160a01b03831660248201526044810182905261096090849063095ea7b39060640161047c565b505050565b5f805b8251811015610d21575f838281518110610984576109846111b4565b60200260200101519050845f14806109b15750856001600160a01b031681608001516001600160a01b0316145b156109cf5760405163c4c321d160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f9086906001600160a01b038916906370a0823190602401602060405180830381865afa158015610a15573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a39919061115d565b610a439190611188565b60808301516040516370a0823160e01b81523060048201529192505f916001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a90573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ab4919061115d565b9050610ac488845f015189610933565b826020015160ff165f03610b6e57825160408085015160608601519151630f7c084960e21b815260ff918216600f90810b600483015291909216900b6024820152604481018990525f60648201526001600160a01b0390911690633df02124906084015b6020604051808303815f875af1158015610b44573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b68919061115d565b50610be7565b826020015160ff16600103610bce57825160408085015160608601519151630b68372160e31b815260ff918216600482015291166024820152604481018990525f60648201526001600160a01b0390911690635b41b90890608401610b28565b60405163c4c321d160e01b815260040160405180910390fd5b610bf588845f01515f610933565b6040516370a0823160e01b81523060048201525f906001600160a01b038a16906370a0823190602401602060405180830381865afa158015610c39573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c5d919061115d565b9050828114610c9157604051634f6f40a360e01b81526001600160a01b038a166004820152602481018290526044016103cc565b60808401516040516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015610cd9573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cfd919061115d565b610d079190611188565b975083608001519850505050508080600101915050610968565b50919392505050565b5f80836001600160a01b031683604051610d449190611355565b5f604051808303815f865af19150503d805f8114610d7d576040519150601f19603f3d011682016040523d82523d5f602084013e610d82565b606091505b5091509150811580610db05750805115801590610db0575080806020019051810190610dae919061131c565b155b15610dce57604051631fa04fcd60e11b815260040160405180910390fd5b50505050565b6001600160a01b0381168114610de8575f80fd5b50565b5f805f805f8060a08789031215610e00575f80fd5b8635610e0b81610dd4565b95506020870135610e1b81610dd4565b94506040870135935060608701359250608087013567ffffffffffffffff80821115610e45575f80fd5b818901915089601f830112610e58575f80fd5b813581811115610e66575f80fd5b8a6020828501011115610e77575f80fd5b6020830194508093505050509295509295509295565b5f8060408385031215610e9e575f80fd5b8235610ea981610dd4565b946020939093013593505050565b5f8083601f840112610ec7575f80fd5b50813567ffffffffffffffff811115610ede575f80fd5b60208301915083602060a083028501011115610ef8575f80fd5b9250929050565b5f805f805f805f8060c0898b031215610f16575f80fd5b8835610f2181610dd4565b97506020890135610f3181610dd4565b965060408901359550606089013567ffffffffffffffff80821115610f54575f80fd5b610f608c838d01610eb7565b909750955060808b0135915080821115610f78575f80fd5b50610f858b828c01610eb7565b999c989b50969995989497949560a00135949350505050565b634e487b7160e01b5f52604160045260245ffd5b604051601f8201601f1916810167ffffffffffffffff81118282101715610fdb57610fdb610f9e565b604052919050565b803560ff81168114610ff3575f80fd5b919050565b5f60a08284031215611008575f80fd5b60405160a0810181811067ffffffffffffffff8211171561102b5761102b610f9e565b604052905080823561103c81610dd4565b815261104a60208401610fe3565b602082015261105b60408401610fe3565b604082015261106c60608401610fe3565b6060820152608083013561107f81610dd4565b6080919091015292915050565b5f805f6060848603121561109e575f80fd5b83356110a981610dd4565b92506020848101356110ba81610dd4565b9250604085013567ffffffffffffffff808211156110d6575f80fd5b818701915087601f8301126110e9575f80fd5b8135818111156110fb576110fb610f9e565b611109848260051b01610fb2565b818152848101925060a091820284018501918a831115611127575f80fd5b938501935b8285101561114d5761113e8b86610ff8565b8452938401939285019261112c565b5080955050505050509250925092565b5f6020828403121561116d575f80fd5b5051919050565b634e487b7160e01b5f52601160045260245ffd5b8181038181111561119b5761119b611174565b92915050565b8082018082111561119b5761119b611174565b634e487b7160e01b5f52603260045260245ffd5b5f602082840312156111d8575f80fd5b81356111e381610dd4565b9392505050565b5f606080830160018060a01b038089168552602081891660208701526040606060408801528388855260809450608088019050895f5b8a81101561129557813561123381610dd4565b86168352611242828601610fe3565b60ff8082168786015280611257878601610fe3565b1686860152806112688b8601610fe3565b168a86015250508682013561127c81610dd4565b86168388015260a0928301929190910190600101611220565b50909c9b505050505050505050505050565b5f5b838110156112c15781810151838201526020016112a9565b50505f910152565b5f60018060a01b0380871683528086166020840152508360408301526080606083015282518060808401526113058160a08501602087016112a7565b601f01601f19169190910160a00195945050505050565b5f6020828403121561132c575f80fd5b815180151581146111e3575f80fd5b5f60a0828403121561134b575f80fd5b6111e38383610ff8565b5f82516113668184602087016112a7565b919091019291505056fea2646970667358221220587e0e1daa76acd54b8b5038001fa43f0a8ac01e5b19482f7f55cf8575f88f4364736f6c63430008180033"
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


def word(b, i):
    return int.from_bytes(b[32 * i:32 * i + 32], "big")


def multicall(calls):
    """[(番地, data)] → [bytes か None]。1 つの束が読めなければ例外（読めない人を「健全」と数えない）。"""
    out = []
    for i in range(0, len(calls), MC_CHUNK):
        arg = [(a, True, bytes.fromhex(d[2:])) for a, d in calls[i:i + MC_CHUNK]]
        r = rpc("eth_call", [{"to": MULTICALL3, "data": "0x82ad56cb" + encode(["(address,bool,bytes)[]"], [arg]).hex()}, "latest"])
        out += [b if ok and b else None for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(r[2:]))[0]]
    return out


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-4:] + [str(detail)[:160]]


def is_revert(e):
    err = getattr(e, "err", {})
    return err.get("code") == 3 or "revert" in str(err.get("message", "")).lower()


def revert_name(e):
    d = e.err.get("data")
    d = d if isinstance(d, str) else ""
    if d[2:10] in ERRORS:
        return ERRORS[d[2:10]]
    if d.startswith("0x08c379a0"):
        return "pool_" + decode(["string"], bytes.fromhex(d[10:]))[0][:20]
    return "revert_no_data" if len(d) < 10 else d[:10]


def rpc_kind(e):
    m = str(e).lower()
    return "rpc_range" if any(x in m for x in ("range", "block not found", "too many blocks", "limit exceeded")) else "rpc_denied"


# ---------- 借り手 ----------

def scan(state, head, res):
    """新しい側のログ：借り手を足し、他人の清算を見つける。断られた区間は飛ばさず、次の回に読み直す。"""
    known = set(state["users"])
    fwd, takes = state.setdefault("fwd", SEED_BLOCK + 1), []
    for _ in range(FWD_CHUNKS):
        to = min(fwd + LOG_CHUNK - 1, head - LOG_LAG)
        if to < fwd:
            break
        try:
            logs = rpc("eth_getLogs", [{"address": POOL, "fromBlock": hex(fwd), "toBlock": hex(to), "topics": [[T_BORROW, T_LIQ]]}], 30) or []
        except Exception as e:  # noqa: BLE001
            res["errors"] += 1
            fail(res, rpc_kind(e), f"logs:{e}")
            break
        for lg in logs:
            t = lg["topics"]
            if t[0].lower() == T_BORROW:
                u = "0x" + t[2][-40:].lower()
                if u not in known:
                    known.add(u)
                    state["users"].append(u)
            else:
                d = bytes.fromhex(lg["data"][2:])
                takes.append({"block": int(lg["blockNumber"], 16), "tx": lg["transactionHash"], "coll": "0x" + t[1][-40:].lower(), "user": "0x" + t[3][-40:].lower(),
                              "repay": word(d, 0) / 1e6, "by": "0x" + d[76:96].hex()})
        fwd = to + 1
    state["fwd"] = fwd
    return takes


def races(state, takes):
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for x in takes:
        mine = (state.get("open") or {}).get(x["user"])
        seen = (state.get("seen_block") or {}).get(x["user"])
        k = "won_race" if mine and mine["block"] < x["block"] else "lost_race" if seen else "unknown"
        cum[k] += 1
        state["takes"] = (state.get("takes") or [])[-19:] + [{**x, "race": k}]
        (state.get("open") or {}).pop(x["user"], None)


def accounts(users):
    """[(健全度, 借金ドル, 担保ドル, 番地)]。借金の無い人は除く。健全度の低い順。"""
    rows = []
    for u, b in zip(users, multicall([(POOL, "0xbf92857c" + pad(u)) for u in users])):
        if b is None or len(b) < 192:
            raise RuntimeError("account_unread")
        if word(b, 1) > 0:
            rows.append((word(b, 5) / 1e18, word(b, 1) / 1e8, word(b, 0) / 1e8, u))
    return sorted(rows)


def due_days(hf, rate):
    """値段も担保も動かず、借金だけが年利 rate で増えるとき、健全度 1 まで何日か。担保の利息の分だけ実際は遅い。"""
    return None if hf <= 1 or rate <= 0 else round(math.log(hf) / rate * 365, 2)


def tokens(state):
    """担保の aToken と dUSD の借入トークン（6 時間に 1 回）。"""
    m = state.get("tokens")
    if m and time.time() - m["t"] < 6 * 3600:
        return m
    ks = [*ROUTES, DUSD]
    r = multicall([(POOL, "0x35ea6a75" + pad(k)) for k in ks])
    if any(b is None or len(b) < 480 for b in r):
        raise RuntimeError("market_config_bad")
    m = {"t": time.time(), "a": {k: "0x" + b[32 * 8 + 12:32 * 9].hex() for k, b in zip(ks, r)}, "debt": "0x" + r[-1][32 * 10 + 12:32 * 11].hex()}
    state["tokens"] = m
    return m


# ---------- 試算 ----------

def liq_data(coll, user, amount, min_profit):
    return SEL_LIQ + encode(["address", "address", "uint256", HOPS, HOPS, "uint256"], [coll, user, amount, ROUTES[coll], EXIT, min_profit]).hex()


def override():
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {"0x" + hex(i)[2:].rjust(64, "0"): "0x" + pad(v) for i, v in enumerate((DRY_OWNER, POOL, DUSD))}}}


def simulate(coll, user, amount):
    """→ 利益（USDC、1e6 単位）。取り消しは RpcError。"""
    r = rpc("eth_call", [{"from": DRY_OWNER, "to": DRY_ADDR, "data": liq_data(coll, user, amount, 0), "gas": hex(SIM_GAS)}, "latest", override()])
    return int(r, 16)


def best_for(user, tok, res):
    """この人の、いちばん利益の大きい (利益, 担保, 返済額)。無ければ None。"""
    r = multicall([(tok["a"][c], "0x70a08231" + pad(user)) for c in ROUTES] + [(tok["debt"], "0x70a08231" + pad(user))])
    if any(b is None for b in r):
        raise RuntimeError("balance_unread")
    debt, best = word(r[-1], 0), None
    if debt < MIN_DEBT:
        fail(res, "dust_skipped")
        return None
    held = [c for c, b in zip(ROUTES, r) if word(b, 0) > 0]
    if not held:
        fail(res, "not_sellable")
    for c in held:
        for n, d in SIZES:
            amt = debt * n // d
            if amt < MIN_DEBT:
                break
            try:
                p = simulate(c, user, amt)
            except RpcError as e:
                if not is_revert(e):
                    raise
                why = revert_name(e)
                fail(res, "sim_revert_protocol" if why.startswith("pool_") else "sim_revert_swap", f"{user[:10]}:{why}")
                if why.startswith("pool_"):          # 割れていない・担保に使っていない：大きさを変えても同じ
                    break
                continue
            if best and best[1] == c and p < best[0]:
                break                                # 小さくして減り始めたら終わり
            if not best or p > best[0]:
                best = (p, c, amt)
    return best


def step(state: dict) -> dict:
    t0 = time.time()
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "sim_positive_now": 0, "fail_kind": {}, "candidates": []}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        fail(res, "sim_revert_protocol" if isinstance(e, RpcError) and is_revert(e) else rpc_kind(e), f"{type(e).__name__}:{e}")
        res["last_error"] = f"{type(e).__name__}: {e}"[:200]
    res["sec"] = round(time.time() - t0, 2)
    return res


def _step(state, res):
    state.setdefault("users", [u.lower() for u in SEED_USERS])
    head = int(rpc("eth_blockNumber", []), 16)
    takes = scan(state, head, res)
    races(state, takes)
    tok = tokens(state)
    r = multicall([(ORACLE, "0xb3596f07" + pad(WFRAX)), (POOL, "0x35ea6a75" + pad(DUSD))])
    if r[0] is None or r[1] is None or not word(r[0], 0):
        return fail(res, "price_unreliable")
    native, rate = word(r[0], 0) / 1e8, word(r[1], 4) / 1e27
    gas_price = int(rpc("eth_gasPrice", []), 16)
    gas_usd = GAS_USED * gas_price / 1e18 * native + L1_FEE_USD
    rows = accounts(state["users"])
    broken = [x for x in rows if x[0] < 1 and x[1] >= MIN_DEBT / 1e6]
    opened, seen = state.setdefault("open", {}), state.setdefault("seen_block", {})
    alive = {x[3] for x in broken}
    for d in (opened, seen):
        for u in [u for u in d if u not in alive]:
            d.pop(u)
    if not broken:
        fail(res, "no_opportunity")
    for hf, debt, coll, u in sorted(broken, key=lambda x: -x[1])[:MAX_CANDIDATES]:
        res["opportunities"] += 1
        seen.setdefault(u, head)
        best = best_for(u, tok, res)
        row = {"user": u, "hf": round(hf, 4), "debt_usd": round(debt, 2), "since": seen[u]}
        if best:
            net = best[0] / 1e6 - gas_usd
            row.update({"coll": best[1], "repay": best[2] / 1e6, "profit_usdc": best[0] / 1e6, "gas_usd": round(gas_usd, 5), "net_usd": round(net, 4)})
            if net > 0:
                res["sim_positive_now"] += 1
                if u not in opened:
                    opened[u] = {"block": head, "net": round(net, 4)}
                    res["positive"] += 1
                    res["sim_positive_step"] += 1
                    res["est_net_usd"] = round(res["est_net_usd"] + net, 4)
            else:
                fail(res, "sim_negative")
        res["candidates"].append(row)
    near = [x for x in rows if x[0] >= 1][:8]
    res.update({"head": head, "borrowers": len(state["users"]), "with_debt": len(rows), "debt_usd_total": round(sum(x[1] for x in rows), 2), "broken_now": len(broken),
                "borrow_rate": round(rate, 4), "native_usd": native, "gas_gwei": gas_price / 1e9, "gas_usd": round(gas_usd, 5),
                "due": [{"user": u, "hf": round(h, 4), "debt_usd": round(d, 2), "days": due_days(h, rate)} for h, d, _c, u in near],
                "scan": {"fwd": state["fwd"]}, "race_cum": state.get("race_cum"), "last_takes": (state.get("takes") or [])[-5:]})
