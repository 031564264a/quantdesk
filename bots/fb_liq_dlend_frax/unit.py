"""fb_liq_dlend_frax：Fraxtal（chainId 252）の dTRINITY dLEND（Aave v3 型、Pool 0xd76c827ee2ce1e37c37fc2ce91376812d3c9bce2）の清算を、
本番で送るのと同じ取引の eth_call で試算する paper の単位。

作り手：earner-pc（Claude Opus 5.6、2026-12-24）。実資金なし・送信なし・鍵なし。
まねた相手（同じ dTRINITY dLEND の Sonic 版の清算者）：契約 0x899282abc395f959b8612c5fb03cb3cafd5c9a8a（送り主 0x9edd211b2deb6176e19e4931dda3441171bfd35a）
証拠の取引（Sonic、ブロック 77703611）：0x073e70d3b252f8a446382859d83dbd3eedd5f06fce0a1c9a79fb2c45bae62262
  dUSD 2.9475 を dUSD 自身のフラッシュ発行で出す → liquidationCall → 受け取った担保（scETH → WETH）を売る → dUSD を買い戻して燃やす → 残り 2.971363 USDC。
  この単位は同じ手順を Fraxtal の Pool・dUSD・Curve で行うだけ（Sonic の dUSD は約 3 セントに落ちているので額は比べられない。Fraxtal の dUSD は約 1 ドル）。
Fraxtal の同じ Pool での清算（wiki status/event_ledger.json：12-12〜12-18 に 22 件・送り主 7 人・dUSD の返済は合計 1,103.87。受領書は 4 件読んだ）：
  契約 0x2840ddba8adfde19a137c3918235dca20ad219d1（送り主 0x287a382d8cb23eb33f9dbcd86182a0252423b08c）
    0x0bfe3b0d735181c1c84e0546afae23997b3cc22d3cec3bf2314cd4e6d3728bb4（ブロック 45245961、12-15）：dUSD 997.640288 を返し、sfrxUSD 854.9089 を Curve 0x5ecfa694 で売って **+50.211005 dUSD**。
      ガス 0.2457 FRAX（340 gwei。約 0.08 ドル）、ブロックの 1 番目（取引 6 件）。
    0xdd4c9e5d7fdb342188bc78cc0e3cd3afc34fa2b5e4241ec17e24b48c41977ef7（ブロック 44434009）：dUSD 71.869926 を返して +3.565323 dUSD。300 gwei。
    どちらも 1 つ前のブロックの健全度は 1.00000004・1.00000002＝**利息でちょうど割れた最初のブロック**で取っている（値動きではない）。
  0xf0ab950ce2dbc6af4bff3d9bdcb82e634aafd6e0 の 0xc9bdc8c4cad4a41672e7a419e52d2ae435884e08db49852e1a6dfa87480f024f（ブロック 39330827）：割れてから 300〜600 ブロック（10〜20 分）残っていた。
**注意**：直近の相手は割れる最初のブロックに合わせて送っている。割れたのを見てから送るこの単位は、その相手がいる間は 1 ブロック負ける（時刻合わせの送信は
  live/early.py にあるが、オーナーの許可は Aave v2 の 6 単位だけ。広げるかはオーナーが決める）。まず race_cum で、相手が毎回来るかを数える。
なぜ見る値打ちがあるか：借入は dUSD だけで、12-24 01:42 の借入年利は 102.4%。借り手は値動きが無くても利息だけで毎日 約 0.28% ずつ近づくので、
  割れる時刻を前もって計算できる（due に出す。年利は動くので目安）。
元手：要らない。dUSD は自分自身のフラッシュ発行（ERC-3156）を手数料 0・上限なしで出す（maxFlashLoan・flashFee で確認）。
売り場（12-24 01:55 の残高）：sfrxUSD → dUSD は Curve 0x5ecfa694（dUSD 23,198・sfrxUSD 16,853）、frxUSD ⇔ sfrxUSD は窓口 0xbfc4d34d（frxUSD 146,808）、
  sUSDe → frxUSD 0x8b4e5263（frxUSD 1,342 と浅い）、frxETH・WFRAX → frxUSD 0xa0d39113、sfrxETH → frxETH 0xf2f426fe、frxUSD → USDC 0xa8eb7b41（USDC 24,891）。道は 2 × 2 通りを試算で比べる。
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
P_MINT = "0xbfc4d34db83553725ec6c768da71d2d9c1456b55"      # frxUSD ⇔ sfrxUSD の両替の窓口（ERC-4626 の deposit・redeem。手数料 0.00001%、frxUSD の在庫 146,808）
NARROW = [(P_DUSD, 0, 0, 1, DUSD)]                                          # frxUSD → dUSD（浅いが 1 段）
WIDE = [(P_MINT, 2, 0, 0, SFRXUSD), (P_SFRX, 0, 1, 0, DUSD)]                # frxUSD → sfrxUSD → dUSD（深い）
TO_FRXUSD = {   # 担保 → frxUSD。Hop = (プール, 種類, i, j, 受け取る通貨)
    SUSDE: [(P_SUSDE, 0, 1, 0, FRXUSD)],
    FRXETH: [(P_TRI, 1, 1, 0, FRXUSD)],
    SFRXETH: [(P_FRXETH, 0, 1, 0, FRXETH), (P_TRI, 1, 1, 0, FRXUSD)],
    WFRAX: [(P_TRI, 1, 2, 0, FRXUSD)],
}
ROUTES = {SFRXUSD: [[(P_SFRX, 0, 1, 0, DUSD)], [(P_MINT, 3, 0, 0, FRXUSD), *NARROW]], **{c: [h + WIDE, h + NARROW] for c, h in TO_FRXUSD.items()}}
EXITS = [[(P_SFRX, 0, 0, 1, SFRXUSD), (P_MINT, 3, 0, 0, FRXUSD), (P_USDC, 0, 0, 1, USDC)],     # 利益：dUSD → sfrxUSD → frxUSD → USDC（深い）
         [(P_DUSD, 0, 1, 0, FRXUSD), (P_USDC, 0, 0, 1, USDC)]]                               # dUSD → frxUSD → USDC（浅い）
PATHS = [(0, 0), (0, 1), (1, 0), (1, 1)]     # (route の番号, exit の番号)

SEED_BLOCK = 45616698      # 新しい側はここから。下の種は、これより前のログを一部だけ読んで見つけた人（全員ではない：12-24 02:06 に、借金 80,090 のうち見えていたのは 1,552）
SEED_USERS = (
    "0x3035e1d5baee7ec3b4f69883b8b13a28b90bb20a",
    "0x3a652f60622d22cde49de3d9b5e9d0dcd4d6c32a",
    "0xb0ad65e4725d298123e1bdd4c899267fc49f1c8f",
    "0xd3b2f039a8c03e1320e7c0a374b8f63947cb3f8b",
    "0x01364de2447805727204d872c9f39857ddfd3d65",
    "0xa734288da3ace7f9a5e5caa6df929126f2e67d52",
    "0x837cdfacb71e3d561801296d31eaa78d3f961612",
    "0xb2f97ac76b8f5857486725b7151a5243fa59d08d",
    "0xdc90f04a9d7b6cb30674007dda5dfa108ada082c",
    "0xec0bd02b8e2bbbc835e1a405e96a74d5d85086bd",
    "0x9f643a408f3a287ca0d019176c288e2c5a8da7c4",
    "0x8dc6f16e36fc44bc213eb8415ca1cb9b27675739",
    "0xdd8936decb7baea1ca39d414aca4ab431c437f33",
    "0x9f27616c076bd643d86946a50c6657d977d441b4",
    "0x24a072ec5110081dc7b495fee0d7b99557bf787e",
    "0x342ae0cfdc62063d166fc34cc577213c206b757a",
    "0xe32e647a120f05062a7bc849864b9ad9d481ff3b",
    "0xf56f98be601c5f795627b86046d5798bdf2f0e5f",
    "0x36dc260fe7e1c681ca3ec4749ca88b8a2b688eed",
    "0xf60de76791c2f09995df52aa1c6e2e7dcf1e75d7",
    "0x8700e7004f70661bc9d794cb2209c053bfb7d798",
    "0x388947110a5ab3d1d85481c9616ed62b47b0bfff",
    "0xe170ed9d77792397271d564c7161351d69fe9300",
    "0x932bdd2d5e21475e62d2fea8158fc5974507cb1a",
    "0x2d42d6bb3d18a7be35d76b599aee9d3358b22b3e",
    "0x4e680a0b4bd303347bca1576306fe6c909dc14bb",
    "0xd37dfc0f67ad030f7cd7474c8a8c6a9cf4351adf",
    "0xc6320ebe5da5161c4fdeed05022cf24ef1fee365",
)
LOG_CHUNK = 5000             # 公開ノードの上限
FWD_CHUNKS = 12              # 1 回に最大 6 万ブロックまで追いつく（30 秒で約 15 ブロック進む）
LOG_LAG = 2
FIRST_BLOCK = 11_404_174     # この時点で Pool はまだ無い（12-24 に eth_getCode で確認。作られたのはここから 14,255,218 の間）
BACK_CHUNKS = 6              # 古い側へ 1 回に 3 万ブロック（約 10 時間で全部）
AGAIN_LAG = 900              # 30 分遅れでもう 1 度読む
NEAR_HF, HIST_MAX = 1.001, 20    # ここより下で取られたら「見ていて負けた」（利息だけで約 8 時間の近さ）／1 人ぶんの記録の上限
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
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610060575f3560e01c806316f0115b1461006457806323e30c8b146100945780637a4e4ecf146100b55780638da5cb5b146100ca578063b982097e146100dc578063de1409ce146100ef575b5f80fd5b600154610077906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100a76100a2366004610e7c565b610102565b60405190815260200161008b565b6100c86100c3366004610f1e565b610426565b005b5f54610077906001600160a01b031681565b6100a76100ea366004610f90565b6104b1565b600254610077906001600160a01b031681565b6002545f906001600160a01b03163314158061012757506001600160a01b0387163014155b8061014057506002546001600160a01b03878116911614155b8061014e5750600354600114155b1561016c57604051630d84beff60e31b815260040160405180910390fd5b5f808061017b8587018761111d565b6040516370a0823160e01b815230600482015292955090935091505f906001600160a01b038516906370a0823190602401602060405180830381865afa1580156101c7573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906101eb91906111ee565b60025460015491925061020b916001600160a01b0391821691168b610933565b60015460025460405162a718a960e01b81526001600160a01b03878116600483015291821660248201528582166044820152606481018c90525f608482015291169062a718a99060a4015f604051808303815f87803b15801561026c575f80fd5b505af115801561027e573d5f803e3d5ffd5b505060025460015461029f93506001600160a01b039182169250165f610933565b815115610326576040516370a0823160e01b815230600482015261032490859083906001600160a01b038316906370a0823190602401602060405180830381865afa1580156102f0573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061031491906111ee565b61031e9190611219565b84610965565b505b6002546040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa15801561036c573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061039091906111ee565b905061039c898b611232565b8110156103d557806103ae8a8c611232565b60405163ba0e3cc360e01b8152600481019290925260248201526044015b60405180910390fd5b6002546103f5906001600160a01b0316806103f08c8e611232565b610933565b507f439148f0bbc682ca079e46d6e2c2f0c1e3b820f1a291b069d8882abf8cf18dd99b9a5050505050505050505050565b5f546001600160a01b03163314610450576040516330cd747160e01b815260040160405180910390fd5b5f546040516001600160a01b039091166024820152604481018290526104ad90839063a9059cbb906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b038381831617835250505050610dbb565b5050565b5f80546001600160a01b031633146104dc576040516330cd747160e01b815260040160405180910390fd5b600354156104fd57604051633ef3337560e01b815260040160405180910390fd5b600485118061050c5750600383115b1561052a5760405163c4c321d160e01b815260040160405180910390fd5b8415610580576002546001600160a01b03168686610549600182611219565b81811061055857610558611245565b905060a0020160800160208101906105709190611259565b6001600160a01b03161415610593565b6002546001600160a01b038a8116911614155b156105b15760405163c4c321d160e01b815260040160405180910390fd5b60016003556002546040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156105fc573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061062091906111ee565b905060025f9054906101000a90046001600160a01b03166001600160a01b0316635cffe9de3060025f9054906101000a90046001600160a01b03168b8e8e8d8d604051602001610673949392919061127b565b6040516020818303038152906040526040518563ffffffff1660e01b81526004016106a1949392919061135a565b6020604051808303815f875af11580156106bd573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106e191906113ad565b506002546040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610728573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061074c91906111ee565b9050818110156107795760405163ba0e3cc360e01b815260048101829052602481018390526044016103cc565b6107838282611219565b6002549093506001600160a01b031685158015906107a057505f84115b1561087557600254604080516020808a028201810190925288815261080d926001600160a01b0316918791908b908b9081905f9085015b82821015610803576107f460a083028601368190038101906113cc565b815260200190600101906107d7565b5050505050610965565b9350868661081c600182611219565b81811061082b5761082b611245565b905060a0020160800160208101906108439190611259565b6002549091506001600160a01b03908116908216036108755760405163c4c321d160e01b815260040160405180910390fd5b84841080610881575083155b156108a95760405163c7cdcdad60e01b815260048101859052602481018690526044016103cc565b5f6003819055546040516001600160a01b039091166024820152604481018590526108de90829063a9059cbb9060640161047c565b604080516001600160a01b038e81168252602082018790528d16917fde0aa27286f5cb3a4ed853dc4823ead62d63e92cdf13de09d6aece56970721a4910160405180910390a250505098975050505050505050565b6040516001600160a01b03831660248201526044810182905261096090849063095ea7b39060640161047c565b505050565b5f805b8251811015610db2575f83828151811061098457610984611245565b60200260200101519050845f14806109b15750856001600160a01b031681608001516001600160a01b0316145b156109cf5760405163c4c321d160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f9086906001600160a01b038916906370a0823190602401602060405180830381865afa158015610a15573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a3991906111ee565b610a439190611219565b60808301516040516370a0823160e01b81523060048201529192505f916001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a90573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610ab491906111ee565b9050610ac488845f015189610933565b826020015160ff165f03610b6e57825160408085015160608601519151630f7c084960e21b815260ff918216600f90810b600483015291909216900b6024820152604481018990525f60648201526001600160a01b0390911690633df02124906084015b6020604051808303815f875af1158015610b44573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b6891906111ee565b50610c78565b826020015160ff16600103610bce57825160408085015160608601519151630b68372160e31b815260ff918216600482015291166024820152604481018990525f60648201526001600160a01b0390911690635b41b90890608401610b28565b826020015160ff16600203610c13578251604051636e553f6560e01b8152600481018990523060248201526001600160a01b0390911690636e553f6590604401610b28565b826020015160ff16600303610c5f578251604051635d043b2960e11b815260048101899052306024820181905260448201526001600160a01b039091169063ba08765290606401610b28565b60405163c4c321d160e01b815260040160405180910390fd5b610c8688845f01515f610933565b6040516370a0823160e01b81523060048201525f906001600160a01b038a16906370a0823190602401602060405180830381865afa158015610cca573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610cee91906111ee565b9050828114610d2257604051634f6f40a360e01b81526001600160a01b038a166004820152602481018290526044016103cc565b60808401516040516370a0823160e01b815230600482015283916001600160a01b0316906370a0823190602401602060405180830381865afa158015610d6a573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d8e91906111ee565b610d989190611219565b975083608001519850505050508080600101915050610968565b50919392505050565b5f80836001600160a01b031683604051610dd591906113e6565b5f604051808303815f865af19150503d805f8114610e0e576040519150601f19603f3d011682016040523d82523d5f602084013e610e13565b606091505b5091509150811580610e415750805115801590610e41575080806020019051810190610e3f91906113ad565b155b15610e5f57604051631fa04fcd60e11b815260040160405180910390fd5b50505050565b6001600160a01b0381168114610e79575f80fd5b50565b5f805f805f8060a08789031215610e91575f80fd5b8635610e9c81610e65565b95506020870135610eac81610e65565b94506040870135935060608701359250608087013567ffffffffffffffff80821115610ed6575f80fd5b818901915089601f830112610ee9575f80fd5b813581811115610ef7575f80fd5b8a6020828501011115610f08575f80fd5b6020830194508093505050509295509295509295565b5f8060408385031215610f2f575f80fd5b8235610f3a81610e65565b946020939093013593505050565b5f8083601f840112610f58575f80fd5b50813567ffffffffffffffff811115610f6f575f80fd5b60208301915083602060a083028501011115610f89575f80fd5b9250929050565b5f805f805f805f8060c0898b031215610fa7575f80fd5b8835610fb281610e65565b97506020890135610fc281610e65565b965060408901359550606089013567ffffffffffffffff80821115610fe5575f80fd5b610ff18c838d01610f48565b909750955060808b0135915080821115611009575f80fd5b506110168b828c01610f48565b999c989b50969995989497949560a00135949350505050565b634e487b7160e01b5f52604160045260245ffd5b604051601f8201601f1916810167ffffffffffffffff8111828210171561106c5761106c61102f565b604052919050565b803560ff81168114611084575f80fd5b919050565b5f60a08284031215611099575f80fd5b60405160a0810181811067ffffffffffffffff821117156110bc576110bc61102f565b60405290508082356110cd81610e65565b81526110db60208401611074565b60208201526110ec60408401611074565b60408201526110fd60608401611074565b6060820152608083013561111081610e65565b6080919091015292915050565b5f805f6060848603121561112f575f80fd5b833561113a81610e65565b925060208481013561114b81610e65565b9250604085013567ffffffffffffffff80821115611167575f80fd5b818701915087601f83011261117a575f80fd5b81358181111561118c5761118c61102f565b61119a848260051b01611043565b818152848101925060a091820284018501918a8311156111b8575f80fd5b938501935b828510156111de576111cf8b86611089565b845293840193928501926111bd565b5080955050505050509250925092565b5f602082840312156111fe575f80fd5b5051919050565b634e487b7160e01b5f52601160045260245ffd5b8181038181111561122c5761122c611205565b92915050565b8082018082111561122c5761122c611205565b634e487b7160e01b5f52603260045260245ffd5b5f60208284031215611269575f80fd5b813561127481610e65565b9392505050565b5f606080830160018060a01b038089168552602081891660208701526040606060408801528388855260809450608088019050895f5b8a8110156113265781356112c481610e65565b861683526112d3828601611074565b60ff80821687860152806112e8878601611074565b1686860152806112f98b8601611074565b168a86015250508682013561130d81610e65565b86168388015260a09283019291909101906001016112b1565b50909c9b505050505050505050505050565b5f5b8381101561135257818101518382015260200161133a565b50505f910152565b5f60018060a01b0380871683528086166020840152508360408301526080606083015282518060808401526113968160a0850160208701611338565b601f01601f19169190910160a00195945050505050565b5f602082840312156113bd575f80fd5b81518015158114611274575f80fd5b5f60a082840312156113dc575f80fd5b6112748383611089565b5f82516113f7818460208701611338565b919091019291505056fea26469706673582212205c3adfb0596bcc25f1e17cb9109869576e7538625434a76bac4ab731a3df03e764736f6c63430008180033"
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
    """新しい側のログ：借り手を足し、他人の清算を見つける。断られた区間は飛ばさず、次の回に読み直す。
    空の答えを返す提供元がある（12-24：同じ区間を 1 回読んだだけの依頼は、12 日で 22 件ある清算を 1 件しか返さなかった）ので、同じ区間を AGAIN_LAG ブロック遅れでもう 1 度読む。"""
    takes, last = [], head - LOG_LAG
    state.setdefault("fwd", SEED_BLOCK + 1)
    state.setdefault("again", SEED_BLOCK + 1)
    for key, end in (("fwd", last), ("again", last - AGAIN_LAG)):
        for _ in range(FWD_CHUNKS):
            frm = state[key]
            to = min(frm + LOG_CHUNK - 1, end)
            if to < frm or (key == "again" and to - frm + 1 < min(LOG_CHUNK, AGAIN_LAG)):      # 読み直しは、たまってから 1 回で読む
                break
            try:
                logs = rpc("eth_getLogs", [{"address": POOL, "fromBlock": hex(frm), "toBlock": hex(to), "topics": [[T_BORROW, T_LIQ]]}], 30) or []
            except Exception as e:  # noqa: BLE001
                res["errors"] += 1
                fail(res, rpc_kind(e), f"logs:{e}")
                break
            takes += read_logs(state, logs, key == "again")
            state[key] = to + 1
    back_scan(state, res)
    return takes


def back_scan(state, res):
    """古い側の借り手を集める。昔の清算は勝ち負けに数えない。断られたら、その区間から次の回に続ける。"""
    state.setdefault("back", SEED_BLOCK)
    for _ in range(BACK_CHUNKS):
        to = state["back"]
        if to < FIRST_BLOCK:
            return
        frm = max(to - LOG_CHUNK + 1, FIRST_BLOCK)
        try:
            logs = rpc("eth_getLogs", [{"address": POOL, "fromBlock": hex(frm), "toBlock": hex(to), "topics": [[T_BORROW, T_LIQ]]}], 30) or []
        except Exception as e:  # noqa: BLE001
            state["back_refused"] = state.get("back_refused", 0) + 1
            fail(res, rpc_kind(e), f"back:{e}")
            return
        read_logs(state, logs, False)
        state["back"] = frm - 1


def read_logs(state, logs, again):
    known, done, takes = set(state["users"]), state.setdefault("done", []), []
    for lg in logs:
        t, key = lg["topics"], f'{lg.get("transactionHash")}:{lg.get("logIndex")}'
        if t[0].lower() == T_BORROW:
            u = "0x" + t[2][-40:].lower()
            if u not in known:
                known.add(u)
                state["users"].append(u)
                state["found_again"] = state.get("found_again", 0) + again
        elif key not in done:
            d = bytes.fromhex(lg["data"][2:])
            takes.append({"block": int(lg["blockNumber"], 16), "tx": lg["transactionHash"], "coll": "0x" + t[1][-40:].lower(), "user": "0x" + t[3][-40:].lower(),
                          "repay": word(d, 0) / 1e6, "by": "0x" + d[76:96].hex()})
            done.append(key)
            state["found_again"] = state.get("found_again", 0) + again
            if takes[-1]["user"] not in known:
                known.add(takes[-1]["user"])
                state["users"].append(takes[-1]["user"])
    state["done"] = done[-300:]
    return takes


def races(state, takes):
    """勝ち負けは、取られる直前に見ていた様子（watch の記録）で決める。ログは LOG_LAG か AGAIN_LAG だけ遅れて届くので、今の値とは比べない（12-27）。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for x in takes:
        h, opened = (state.get("hist") or {}).get(x["user"]) or [], state.get("open") or {}
        e = next((v for v in reversed(h) if v[0] < x["block"]), [0, None, None])
        k = "won_race" if e[2] else "lost_race" if e[1] is not None else "unknown"      # 健全度 1.001 未満なら「割れる最初のブロックで取られた」＝見ていて負けた
        if e[2]:
            h.insert(h.index(e) + 1, [x["block"], e[1], None])      # 取られた後は、また試算がプラスになるまで勝ちに数えない
        cum[k] += 1
        state["takes"] = (state.get("takes") or [])[-19:] + [{**x, "race": k, "hf_before": e[1]}]
        if x["user"] in opened and opened[x["user"]]["block"] < x["block"]:      # 今の機会より前の清算では、今の記録を消さない
            opened.pop(x["user"])


def watch(state, low, at):
    """線の近くの人の様子が変わるたびに [高さ, 健全度（近くに居なければ None）, 試算がプラスになった高さ] を残す。読み直しまで終わった高さの分は捨てる。"""
    hist = state.setdefault("hist", {})
    for u in {**low, **hist}:
        h, sim = hist.setdefault(u, []), (state["open"].get(u) or {}).get("block")
        if h and (h[-1][1] is None) == (u not in low) and h[-1][2] == sim:
            h[-1][1] = low.get(u)
        else:
            h.append([at, low.get(u), sim])
        while len(h) > HIST_MAX or len(h) > 1 and h[1][0] < state["again"]:
            h.pop(0)
        if len(h) == 1 and h[0][1] is None:
            del hist[u]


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

def liq_data(coll, user, amount, min_profit, path=(0, 0)):
    return SEL_LIQ + encode(["address", "address", "uint256", HOPS, HOPS, "uint256"], [coll, user, amount, ROUTES[coll][path[0]], EXITS[path[1]], min_profit]).hex()


def override():
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {"0x" + hex(i)[2:].rjust(64, "0"): "0x" + pad(v) for i, v in enumerate((DRY_OWNER, POOL, DUSD))}}}


def min_profit_for(profit, gas_usd):
    """本番の minProfit（USDC、1e6 単位）：試算の利益の半分と、ガス代の 1.5 倍の大きい方。試算の利益は超えない。"""
    return max(1, min(profit, max(profit // 2, int(1.5 * gas_usd * 1e6) + 1)))


def simulate(coll, user, amount, path=(0, 0)):
    """→ 利益（USDC、1e6 単位）。取り消しは RpcError。"""
    r = rpc("eth_call", [{"from": DRY_OWNER, "to": DRY_ADDR, "data": liq_data(coll, user, amount, 0, path), "gas": hex(SIM_GAS)}, "latest", override()])
    return int(r, 16)


def best_for(user, tok, res):
    """この人の、いちばん利益の大きい (利益, 担保, 返済額, 道)。無ければ None。"""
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
        top, closed = 0, False
        for n, d in SIZES:
            amt = debt * n // d
            if amt < MIN_DEBT or closed:
                break
            here = 0
            for path in PATHS:
                try:
                    p = simulate(c, user, amt, path)
                except RpcError as e:
                    if not is_revert(e):
                        raise
                    why = revert_name(e)
                    closed = why.startswith("pool_")     # 割れていない・担保に使っていない：道や大きさを変えても同じ
                    fail(res, "sim_revert_protocol" if closed else "sim_revert_swap", f"{user[:10]}:{why}")
                    if closed:
                        break
                    continue
                here = max(here, p)
                if not best or p > best[0]:
                    best = (p, c, amt, path)
            if here < top:
                break                                    # 小さくして減り始めたら終わり
            top = max(top, here)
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
    users = state.setdefault("users", [])
    users += [u for u in (x.lower() for x in SEED_USERS) if u not in set(users)]      # 後から足した種も、動いている単位に届くように毎回足す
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
    low = {x[3]: round(x[0], 8) for x in rows if x[0] < NEAR_HF and x[1] >= MIN_DEBT / 1e6}
    at = int(rpc("eth_blockNumber", []), 16) if low or state.get("hist") else head      # 読んだ後の高さ（回の始めの高さだと、ログを読む間の清算を取り違える）
    watch(state, low, at)
    if not broken:
        fail(res, "no_opportunity")
    tried = state["tried"] = {u: t for u, t in (state.get("tried") or {}).items() if u in alive}      # 12-27：試した人は後ろへ回す（売れない大口が枠を埋めると、小口に順番が来なかった）
    for hf, debt, coll, u in sorted(broken, key=lambda x: (tried.get(x[3], 0), -x[1]))[:MAX_CANDIDATES]:
        res["opportunities"] += 1
        seen.setdefault(u, head)
        best = best_for(u, tok, res)
        tried[u] = time.time()
        row = {"user": u, "hf": round(hf, 4), "debt_usd": round(debt, 2), "since": seen[u]}
        if best:
            net = best[0] / 1e6 - gas_usd
            row.update({"coll": best[1], "repay": best[2] / 1e6, "path": best[3], "profit_usdc": best[0] / 1e6, "gas_usd": round(gas_usd, 5), "net_usd": round(net, 4)})
            if net > 0:
                res["sim_positive_now"] += 1
                if u not in opened:
                    opened[u] = {"block": at, "net": round(net, 4)}
                    state["hist"][u].append([at, low[u], at])
                    # 本番の依頼（同じ機会は 1 回だけ）。送り先は送る係がデプロイした契約に決まる
                    res.setdefault("intents", []).append({"chain": CHAIN, "why": f"{u[:10]} 純益 {net:.4f} ドル",
                                                          "data": liq_data(best[1], u, best[2], min_profit_for(best[0], gas_usd), best[3])})
                    res["positive"] += 1
                    res["sim_positive_step"] += 1
                    res["est_net_usd"] = round(res["est_net_usd"] + net, 4)
            else:
                fail(res, "sim_negative")
        res["candidates"].append(row)
    sup = multicall([(tok["debt"], "0x18160ddd")])           # 市場全体の借金。上の合計との差が「まだ見えていない借り手」
    near = [x for x in rows if x[0] >= 1][:8]
    res.update({"head": head, "borrowers": len(state["users"]), "with_debt": len(rows), "debt_usd_total": round(sum(x[1] for x in rows), 2), "debt_usd_market": round(word(sup[0], 0) / 1e6, 2) if sup[0] else None, "broken_now": len(broken),
                "borrow_rate": round(rate, 4), "native_usd": native, "gas_gwei": gas_price / 1e9, "gas_usd": round(gas_usd, 5),
                "due": [{"user": u, "hf": round(h, 4), "debt_usd": round(d, 2), "days": due_days(h, rate)} for h, d, _c, u in near],
                "scan": {"fwd": state["fwd"], "again": state["again"], "back": state.get("back"), "back_refused": state.get("back_refused", 0), "found_again": state.get("found_again", 0)}, "race_cum": state.get("race_cum"), "last_takes": (state.get("takes") or [])[-5:]})
