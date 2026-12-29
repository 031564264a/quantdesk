"""fb_arb_moc_rsk：Rootstock の Money on Chain で「定価で作れる・戻せる DOC」と、Uniswap v3 での DOC の値段の差を見る paper の単位。清算以外・元手なし。

作り手：earner-pc（Opus 5.6、2026-12-24）。鍵なし・送信なし。
まねた相手（notes/earners/2026-12-24-rootstock-moc-doc-arb.md。調査役が受領書で確かめた）：
  契約 0x4412c7c8656db6e820bc8090f80721c09a733c37 … 0xe210c3e6051cdcd719c54fca1f92a798ebc126550065fb978e6de8cc3951ff71・
    0x3ef3a818281b909eac61268d416d4d355d1216034cc4e2d836225e1bd2cea2c1・0x35a15e8285b3bc140633e5d355bc25a34284a51553d5fb6826037245e3664884（12-05、3 件で約 178 ドル）
  契約 0xf4497fb8a85ba70d4dec567d889ab44c2a2ec99e … 0x6370f1bbe46dbad29baa14a00fed79f89f78b1ac0839dbb81301f75540e2ccc5（12-19、2 件で約 1.7 ドル）
  関数：MoC 0xf773b590af754d597770937fa8ea7abdf2668370 の mintDocVendors(uint256,address)・redeemFreeDocVendors(uint256,address)。
やること（30 秒ごと。Rootstock のブロックは約 25〜30 秒）：
  1. 前の回の続きから 1 ブロックずつ、契約の BTC の値段と 6 つのプールの値段を 1 回の読み取りで読み、手数料の後の差を式で出す。
  2. 差があるブロックだけ、contract/MocArb.sol をそのまま「契約の作成の eth_call」で動かして、残る rBTC とガスを測る（デプロイしない）。
     式だけで決めない：プールの片側が空だと、式は黒字でも通らない（12-05 05:49 JST から後）。
  3. 速さ：こちらが最新のブロック b で見た機会が、b+1 の終わりにもまだ残っていれば won_race（b を見て出せば b+1 で取れた。b で選んだ向き・道・量のまま b+1 で試す）、
     b+1 までにプールか DOC の発行量が動いて消えていれば lost_race、値段だけ動いて消えた・見ていない間に終わったものは unknown。
     est_net_usd・positive は won_race だけ（b と b+1 の小さいほう）。
  4. 時間が余った時だけ、過去 60 日を 3 ブロックおきにさかのぼり、ガスに勝つ窓が何回あったかを数える（back。自分の成績には入れない）。
本番用（live/）は付けていない：送る直前の閉じ込めの確認に使う eth_simulateV1・debug_traceCall・eth_createAccessList が、どれも Rootstock の
  公開ノードに無い（12-24 08:06 に確かめた）。割り込みはしない（読むのは確定したブロックだけ）。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_arb_moc_rsk"
CHAIN = "rsk"
RELAY = "http://127.0.0.1:8545/paper/rsk"

EARNERS = ("0x4412c7c8656db6e820bc8090f80721c09a733c37", "0xf4497fb8a85ba70d4dec567d889ab44c2a2ec99e")
MOC = "0xf773b590af754d597770937fa8ea7abdf2668370"
STATE = "0xb9c42efc8ec54490a37ca91c423f7285fa01e257"
MULTICALL = "0xca11bde05977b3631167028862be2a173976ca11"
USDT0 = "0x779ded0c9e1022225f8e0630b35a9b54be713736"
MOCT = "0x9ac7fe28967b30e3a4e6e03286d715b42b453d10"       # MOC のトークン
# 途中のトークン → (WRBTC とのプール, DOC とのプール, 途中のトークンの桁)。並びはどれも WRBTC < 途中 < DOC（token0 → token1）。手数料は全部 0.3%
ROUTES = {"usdt0": ("0xaef6fabf3b0c9e5f9d6d5170afc703a633479bbd", "0x92f29ba3ef9f2ee02d4b3d0efa25f16972963bfa", USDT0, 6),
          "moc": ("0xbe092d38045ef7f9cdc5014278a4239e896bf5ca", "0x7cea64466aedf4d3471b13306c9cad457073713b", MOCT, 18),
          # 12-24 09:18：もう 1 つの工場（0x46b3fdf7b5cde91ac049936bf0bdb12c5d22202e）の同じ組。勝者 0x4412c7c8 が使っていた（証拠：0xd62b3fc2c2d4fa3b3f60c893671512c98badf002d44e65825b3a09e3afaf7ca5）
          "us": ("0xaef6fabf3b0c9e5f9d6d5170afc703a633479bbd", "0x2d934b965dacbc92e50e806699ecf54d3eb5132c", USDT0, 6),
          "su": ("0x6d778c369cb386d50f4ee676c5c264374c52fd71", "0x92f29ba3ef9f2ee02d4b3d0efa25f16972963bfa", USDT0, 6),
          "ss": ("0x6d778c369cb386d50f4ee676c5c264374c52fd71", "0x2d934b965dacbc92e50e806699ecf54d3eb5132c", USDT0, 6)}
MAX_WAYS = 6               # 1 ブロックで本物の契約に通す道の数（差の大きい順）
POOL_FEE, MOC_FEE = 0.003, 0.0015
CALLER = "0x00000000000000000000000000000000000fb0e1"      # 仮の口座（eth_call の from に使うだけ）

E18 = 10 ** 18
COARSE = tuple(int(x * 1e18) for x in (0.002, 0.006, 0.02, 0.05, 0.1, 0.2))      # 借りる rBTC
FINE = (0.5, 0.7, 0.85, 1.2, 1.45, 1.75, 2.1, 2.5)         # いちばん良かった量のまわり（粗い段の間は 2〜3.3 倍）
MIN_EDGE = 0.0
MAX_BLOCKS = 8             # 1 回に読むブロックの数
STEP_SEC = 22              # これを過ぎたら次のブロックは次の回に読む
GAS_PAD = 60_000           # 取引の基本 21,000 と calldata など（測ったガスに足す）
GAS_BID = 1.2              # eth_gasPrice に掛ける
KEEP = 20
# 過去の数え直し（自分の成績には入れない。observed_*）。大きい窓が月に何回あるかを、依頼の列を待たずに自分で数える
BACK_BLOCKS = 172_800      # 約 60 日
BACK_STRIDE = 3            # 12-05 の窓は 4 ブロック続いた。1〜2 ブロックで消えた窓は一部しか見えない
BACK_N, BACK_SEC = 20, 8   # 1 回に読む数と、かける秒の上限
BACK_EDGE = 0.004          # これより小さい差はガスに負ける（12-19 の 0.68% で −0.59 ドル）ので、試算しない

SESSION = requests.Session()
# contract/MocArb.sol の Probe（solc 0.8.24 --optimize --optimize-runs 200 --evm-version london）。テストがソースと同じことを確かめる
PROBE = "0x608060405234801561001057600080fd5b50604051611b4a380380611b4a83398101604081905261002f916103bc565b60003060405161003e90610307565b6001600160a01b039091168152602001604051809103906000f08015801561006a573d6000803e3d6000fd5b509050600082516001600160401b0381111561008857610088610332565b6040519080825280602002602001820160405280156100c157816020015b6100ae610314565b8152602001906001900390816100a65790505b50905060005b83518110156102da5760005a9050836001600160a01b031663439b63d88684815181106100f6576100f66104c7565b602002602001015160000151878581518110610114576101146104c7565b602002602001015160200151888681518110610132576101326104c7565b602002602001015160400151898781518110610150576101506104c7565b6020026020010151606001518a888151811061016e5761016e6104c7565b60209081029190910101516080015160405160e087901b6001600160e01b031916815294151560048601526001600160a01b03938416602486015291831660448501529091166064830152608482015260001960a482015260c4016020604051808303816000875af1925050508015610204575060408051601f3d908101601f19168201909252610201918101906104dd565b60015b6102cf573d808015610232576040519150601f19603f3d011682016040523d82523d6000602084013e610237565b606091505b506020810151602482015182516000906004116102545782610257565b60005b6040805160608101909152909150806001600160e01b0319831663c7cdcdad60e01b14610285576000610287565b835b81526020015a61029790886104f6565b81526020018260e01c63ffffffff168152508787815181106102bb576102bb6104c7565b6020026020010181905250505050506102d1565b505b506001016100c7565b506000816040516020016102ee919061051d565b6040516020818303038152906040529050805160208201f35b6115c28061058883390190565b60405180606001604052806003906020820280368337509192915050565b634e487b7160e01b600052604160045260246000fd5b60405160a081016001600160401b038111828210171561036a5761036a610332565b60405290565b604051601f8201601f191681016001600160401b038111828210171561039857610398610332565b604052919050565b80516001600160a01b03811681146103b757600080fd5b919050565b600060208083850312156103cf57600080fd5b82516001600160401b03808211156103e657600080fd5b818501915085601f8301126103fa57600080fd5b81518181111561040c5761040c610332565b61041a848260051b01610370565b818152848101925060a091820284018501918883111561043957600080fd5b938501935b828510156104bb5780858a0312156104565760008081fd5b61045e610348565b8551801515811461046f5760008081fd5b815261047c8688016103a0565b87820152604061048d8188016103a0565b90820152606061049e8782016103a0565b90820152608086810151908201528452938401939285019261043e565b50979650505050505050565b634e487b7160e01b600052603260045260246000fd5b6000602082840312156104ef57600080fd5b5051919050565b8181038181111561051757634e487b7160e01b600052601160045260246000fd5b92915050565b602080825282518282018190526000919084820190604085019084805b8281101561057a57845184835b600381101561056457825182529188019190880190600101610547565b505050938501936060939093019260010161053a565b509197965050505050505056fe60a060405234801561001057600080fd5b506040516115c23803806115c283398101604081905261002f91610040565b6001600160a01b0316608052610070565b60006020828403121561005257600080fd5b81516001600160a01b038116811461006957600080fd5b9392505050565b60805161151c6100a66000396000818160b60152818161011d0152818161058d0152818161069f01526106f4015261151c6000f3fe6080604052600436106100435760003560e01c8063439b63d81461004f5780637a4e4ecf146100825780638da5cb5b146100a4578063fa461e33146100f057600080fd5b3661004a57005b600080fd5b34801561005b57600080fd5b5061006f61006a3660046111d8565b610110565b6040519081526020015b60405180910390f35b34801561008e57600080fd5b506100a261009d366004611246565b610694565b005b3480156100b057600080fd5b506100d87f000000000000000000000000000000000000000000000000000000000000000081565b6040516001600160a01b039091168152602001610079565b3480156100fc57600080fd5b506100a261010b366004611272565b610792565b6000336001600160a01b037f0000000000000000000000000000000000000000000000000000000000000000161461015b576040516330cd747160e01b815260040160405180910390fd5b6000546001600160a01b03161561018557604051630d84beff60e31b815260040160405180910390fd5b6040516370a0823160e01b815230600482015260009073e700691da7b9851f2f35f8b8182c69c53ccad9db906370a0823190602401602060405180830381865afa1580156101d7573d6000803e3d6000fd5b505050506040513d601f19601f820116820180604052508101906101fb91906112f2565b6040516370a0823160e01b81523060048201529091506000906001600160a01b038716906370a0823190602401602060405180830381865afa158015610245573d6000803e3d6000fd5b505050506040513d601f19601f8201168201806040525081019061026991906112f2565b6040516370a0823160e01b8152306004820152909150600090479073542fda317318ebf1d3deaf76e0b632741a7e677d906370a0823190602401602060405180830381865afa1580156102c0573d6000803e3d6000fd5b505050506040513d601f19601f820116820180604052508101906102e491906112f2565b6102ee9190611321565b90506102fd8a8a8a8a8a610f20565b600080546001600160a01b03191690556040516370a0823160e01b8152306004820152839073e700691da7b9851f2f35f8b8182c69c53ccad9db906370a0823190602401602060405180830381865afa15801561035e573d6000803e3d6000fd5b505050506040513d601f19601f8201168201806040525081019061038291906112f2565b1415806103f757506040516370a0823160e01b815230600482015282906001600160a01b038916906370a0823190602401602060405180830381865afa1580156103d0573d6000803e3d6000fd5b505050506040513d601f19601f820116820180604052508101906103f491906112f2565b14155b1561041557604051634628b37560e01b815260040160405180910390fd5b6040516370a0823160e01b8152306004820152600090479073542fda317318ebf1d3deaf76e0b632741a7e677d906370a0823190602401602060405180830381865afa158015610469573d6000803e3d6000fd5b505050506040513d601f19601f8201168201806040525081019061048d91906112f2565b6104979190611321565b90508181116104a75760006104b1565b6104b1828261133a565b94508415806104bf57508585105b156104ec5760405163c7cdcdad60e01b815260048101869052602481018790526044015b60405180910390fd5b47801561055c5773542fda317318ebf1d3deaf76e0b632741a7e677d6001600160a01b031663d0e30db0826040518263ffffffff1660e01b81526004016000604051808303818588803b15801561054257600080fd5b505af1158015610556573d6000803e3d6000fd5b50505050505b6040516370a0823160e01b815230600482015273542fda317318ebf1d3deaf76e0b632741a7e677d9063a9059cbb907f00000000000000000000000000000000000000000000000000000000000000009083906370a0823190602401602060405180830381865afa1580156105d5573d6000803e3d6000fd5b505050506040513d601f19601f820116820180604052508101906105f991906112f2565b6040516001600160e01b031960e085901b1681526001600160a01b03909216600483015260248201526044016020604051808303816000875af1158015610644573d6000803e3d6000fd5b505050506040513d601f19601f82011682018060405250810190610668919061134d565b610685576040516381063e5160e01b815260040160405180910390fd5b50505050509695505050505050565b336001600160a01b037f000000000000000000000000000000000000000000000000000000000000000016146106dd576040516330cd747160e01b815260040160405180910390fd5b60405163a9059cbb60e01b81526001600160a01b037f0000000000000000000000000000000000000000000000000000000000000000811660048301526024820183905283169063a9059cbb906044015b6020604051808303816000875af115801561074d573d6000803e3d6000fd5b505050506040513d601f19601f82011682018060405250810190610771919061134d565b61078e576040516381063e5160e01b815260040160405180910390fd5b5050565b6000546001600160a01b031633146107bd57604051630d84beff60e31b815260040160405180910390fd5b60008080806107ce85870187611371565b935093509350935060008089136107e557876107e7565b885b90506000808a136107f857896107fa565b885b610803906113c8565b905073e700691da7b9851f2f35f8b8182c69c53ccad9db6001600160a01b0385161060ff8716600103610aa55783831461085057604051631b2c9ea560e31b815260040160405180910390fd5b600080546001600160a01b0319166001600160a01b0388161781556040516370a0823160e01b815230600482015273e700691da7b9851f2f35f8b8182c69c53ccad9db906370a0823190602401602060405180830381865afa1580156108ba573d6000803e3d6000fd5b505050506040513d601f19601f820116820180604052508101906108de91906112f2565b9050866001600160a01b031663128acb08308486866109115773fffd8963efd1fc6a506488495d951d5263988d25610918565b6401000276a45b60028d8d8b60405160200161093094939291906113e4565b6040516020818303038152906040526040518663ffffffff1660e01b815260040161095f95949392919061140e565b60408051808303816000875af115801561097d573d6000803e3d6000fd5b505050506040513d601f19601f820116820180604052508101906109a19190611489565b50506040516370a0823160e01b815230600482015273f773b590af754d597770937fa8ea7abdf26683709063b7aa53e790839073e700691da7b9851f2f35f8b8182c69c53ccad9db906370a0823190602401602060405180830381865afa158015610a10573d6000803e3d6000fd5b505050506040513d601f19601f82011682018060405250810190610a3491906112f2565b610a3e919061133a565b6040516001600160e01b031960e084901b168152600481019190915260006024820152604401600060405180830381600087803b158015610a7e57600080fd5b505af1158015610a92573d6000803e3d6000fd5b50505050610a9f8461104c565b50610f13565b8660ff16600203610adf57838314610ad057604051631b2c9ea560e31b815260040160405180910390fd5b610ada858461117f565b610f13565b8660ff16600303610c5c57838214610b0a57604051631b2c9ea560e31b815260040160405180910390fd5b604051632e1a7d4d60e01b81526004810183905273542fda317318ebf1d3deaf76e0b632741a7e677d90632e1a7d4d90602401600060405180830381600087803b158015610b5757600080fd5b505af1158015610b6b573d6000803e3d6000fd5b5050600080546001600160a01b0319166001600160a01b038a16908117909155915063128acb089050308315610ba0876113c8565b8515610bc05773fffd8963efd1fc6a506488495d951d5263988d25610bc7565b6401000276a45b60048c8c8b604051602001610bdf94939291906113e4565b6040516020818303038152906040526040518663ffffffff1660e01b8152600401610c0e95949392919061140e565b60408051808303816000875af1158015610c2c573d6000803e3d6000fd5b505050506040513d601f19601f82011682018060405250810190610c509190611489565b5050610ada858461117f565b838214610c7c57604051631b2c9ea560e31b815260040160405180910390fd5b6040516370a0823160e01b815230600482015260009073e700691da7b9851f2f35f8b8182c69c53ccad9db906370a0823190602401602060405180830381865afa158015610cce573d6000803e3d6000fd5b505050506040513d601f19601f82011682018060405250810190610cf291906112f2565b9050600073b9c42efc8ec54490a37ca91c423f7285fa01e2576001600160a01b0316638300df496040518163ffffffff1660e01b8152600401602060405180830381865afa158015610d48573d6000803e3d6000fd5b505050506040513d601f19601f82011682018060405250810190610d6c91906112f2565b9050600081600181610d8689670de0b6b3a76400006114ad565b610d909190611321565b610d9a919061133a565b610da491906114c4565b90504781811015610dd25760405163641518db60e11b815260048101829052602481018390526044016104e3565b604051631d98196960e11b8152600481018390526000602482015273f773b590af754d597770937fa8ea7abdf266837090633b3032d29083906044016000604051808303818588803b158015610e2757600080fd5b505af1158015610e3b573d6000803e3d6000fd5b50506040516370a0823160e01b81523060048201526000935087925073e700691da7b9851f2f35f8b8182c69c53ccad9db91506370a0823190602401602060405180830381865afa158015610e94573d6000803e3d6000fd5b505050506040513d601f19601f82011682018060405250810190610eb891906112f2565b610ec2919061133a565b905087811015610eef5760405163641518db60e11b815260048101829052602481018990526044016104e3565b610f0d73e700691da7b9851f2f35f8b8182c69c53ccad9db8261117f565b50505050505b5050505050505050505050565b600080546001600160a01b0319166001600160a01b03868116919091178255831673542fda317318ebf1d3deaf76e0b632741a7e677d10861515149086610f68576003610f6b565b60015b858585604051602001610f8194939291906113e4565b6040516020818303038152906040529050856001600160a01b031663128acb0830848a610fb657610fb1876113c8565b610fb8565b865b86610fd75773fffd8963efd1fc6a506488495d951d5263988d25610fde565b6401000276a45b866040518663ffffffff1660e01b8152600401610fff95949392919061140e565b60408051808303816000875af115801561101d573d6000803e3d6000fd5b505050506040513d601f19601f820116820180604052508101906110419190611489565b505050505050505050565b600047905073542fda317318ebf1d3deaf76e0b632741a7e677d6001600160a01b031663d0e30db0826040518263ffffffff1660e01b81526004016000604051808303818588803b1580156110a057600080fd5b505af11580156110b4573d6000803e3d6000fd5b50506040516370a0823160e01b81523060048201526000935073542fda317318ebf1d3deaf76e0b632741a7e677d92506370a082319150602401602060405180830381865afa15801561110b573d6000803e3d6000fd5b505050506040513d601f19601f8201168201806040525081019061112f91906112f2565b90508281101561115c5760405163641518db60e11b815260048101829052602481018490526044016104e3565b61117a73542fda317318ebf1d3deaf76e0b632741a7e677d8461117f565b505050565b60405163a9059cbb60e01b8152336004820152602481018290526001600160a01b0383169063a9059cbb9060440161072e565b80151581146111c057600080fd5b50565b6001600160a01b03811681146111c057600080fd5b60008060008060008060c087890312156111f157600080fd5b86356111fc816111b2565b9550602087013561120c816111c3565b9450604087013561121c816111c3565b9350606087013561122c816111c3565b9598949750929560808101359460a0909101359350915050565b6000806040838503121561125957600080fd5b8235611264816111c3565b946020939093013593505050565b6000806000806060858703121561128857600080fd5b8435935060208501359250604085013567ffffffffffffffff808211156112ae57600080fd5b818701915087601f8301126112c257600080fd5b8135818111156112d157600080fd5b8860208285010111156112e357600080fd5b95989497505060200194505050565b60006020828403121561130457600080fd5b5051919050565b634e487b7160e01b600052601160045260246000fd5b808201808211156113345761133461130b565b92915050565b818103818111156113345761133461130b565b60006020828403121561135f57600080fd5b815161136a816111b2565b9392505050565b6000806000806080858703121561138757600080fd5b843560ff8116811461139857600080fd5b935060208501356113a8816111c3565b925060408501356113b8816111c3565b9396929550929360600135925050565b6000600160ff1b82016113dd576113dd61130b565b5060000390565b60ff9490941684526001600160a01b03928316602085015291166040830152606082015260800190565b600060018060a01b03808816835260208715156020850152866040850152818616606085015260a06080850152845191508160a085015260005b828110156114645785810182015185820160c001528101611448565b5050600060c0828501015260c0601f19601f8301168401019150509695505050505050565b6000806040838503121561149c57600080fd5b505080516020909101519092909150565b80820281158282048414176113345761133461130b565b6000826114e157634e487b7160e01b600052601260045260246000fd5b50049056fea2646970667358221220b0fdca772db33f9ab99d4b9c486d03fd91a67ef8f2f72d63a6ffecb96b9fbf6364736f6c63430008180033"


def sel(s):
    h = keccak.new(digest_bits=256)
    h.update(s.encode())
    return h.digest()[:4]


S_TRY = sel("tryAggregate(bool,(address,bytes)[])")
SEL_NEP = int.from_bytes(sel("NotEnoughProfit(uint256,uint256)"), "big")
REASON = {int.from_bytes(sel(s), "big"): k for s, k in (
    ("RepayShort(uint256,uint256)", "sim_negative"), ("PartialFill()", "pool_empty"), ("TokenLeft()", "token_left"), ("Error(string)", "sim_revert_protocol"))}
READS = [(STATE, sel("getBitcoinPrice()")), (STATE, sel("docTotalSupply()"))] + [
    (p, sel("slot0()")) for r in ROUTES.values() for p in r[:2]]


class RpcError(RuntimeError):
    pass


def rpc(method, params, timeout=15):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        r = SESSION.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    except requests.exceptions.ConnectionError:
        time.sleep(0.2)          # 中継の接続切れは 1 回だけやり直す
        r = requests.post(RELAY, json=body, headers={"X-QD-Caller": NAME}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RpcError(json.dumps(j["error"])[:300])
    if j.get("result") is None:
        raise RpcError(f"{method} の答えが空")
    return j["result"]


def read_block(b):
    """ブロック b の終わりの状態：契約の BTC の値段・DOC の発行量・プールごとの sqrtPrice。"""
    data = S_TRY + encode(["bool", "(address,bytes)[]"], [False, READS])
    out = bytes.fromhex(rpc("eth_call", [{"to": MULTICALL, "data": "0x" + data.hex()}, hex(b)])[2:])
    rows = decode(["(bool,bytes)[]"], out)[0]
    if len(rows) != len(READS) or not all(ok and len(v) >= 32 for ok, v in rows):
        raise RpcError(f"ブロック {b} の状態が読めない")
    v = [int.from_bytes(x[1][:32], "big") for x in rows]
    if not v[0]:
        raise RpcError("BTC の値段が 0")
    return {"price": v[0], "doc": v[1], "sq": v[2:]}


def edges(s):
    """道ごとの、手数料の後の差（割合。ガスは引いていない）。redeem＝DOC を買って定価で戻す、mint＝定価で作って売る。"""
    out, o, keep = {}, s["price"] / 1e18, (1 - POOL_FEE) ** 2 * (1 - MOC_FEE)
    for i, name in enumerate(ROUTES):
        a, b = (s["sq"][2 * i] / 2 ** 96) ** 2, (s["sq"][2 * i + 1] / 2 ** 96) ** 2     # 途中/WRBTC、DOC/途中（どれも最小単位どうし）
        if a <= 0 or b <= 0:
            continue
        out[(True, name)] = a * b / o * keep - 1
        out[(False, name)] = o / (a * b) * keep - 1
    return out


def probe(tries, b):
    """[(redeem, 道, 量)] を、ブロック b の終わりの状態で本物の契約に通す → [(rBTC の利益 wei, ガス, 理由)]。"""
    rows = [(r, ROUTES[n][0], ROUTES[n][1], ROUTES[n][2], x) for r, n, x in tries]
    data = PROBE + encode(["(bool,address,address,address,uint256)[]"], [rows]).hex()
    out = decode(["uint256[3][]"], bytes.fromhex(rpc("eth_call", [{"from": CALLER, "data": data}, hex(b)], 25)[2:]))[0]
    if len(out) != len(tries):
        raise RpcError("試算の答えの数が合わない")
    return [(p, g, "ok" if p else "sim_negative" if e == SEL_NEP else REASON.get(e, "sim_revert_other")) for p, g, e in out]


def disjoint_best(found):
    """同じプールを 2 回使わない道の組のうち、合計がいちばん大きいもの。プールが別なら、続けて出しても互いの値段を動かさない（定価は同じブロックの中で変わらない）。"""
    top = []

    def go(i, used, picked):
        nonlocal top
        if sum(x["net"] for x in picked) > sum(x["net"] for x in top):
            top = list(picked)
        for j in range(i, len(found)):
            pools = set(ROUTES[found[j]["way"][1]][:2])
            if not pools & used:
                go(j + 1, used | pools, picked + [found[j]])
    go(0, set(), [])
    return sorted(top, key=lambda x: -x["net"])


def evaluate(b, s, gas_price, res):
    """ブロック b のいちばん良い取り方。プールが重ならない道は両方取る（net・gross・gas は合計、way・amount はいちばん大きい道）。無ければ None。"""
    ways = [k for k, v in sorted(edges(s).items(), key=lambda kv: -kv[1]) if v > MIN_EDGE]
    top, found = None, []
    for way in ways[:MAX_WAYS]:
        best = None
        for sizes in (COARSE, None):
            if sizes is None:
                if not best:
                    break
                sizes = [int(best["amount"] * f) for f in FINE]
            tries = [(way[0], way[1], x) for x in sizes]
            res["probes"] += 1
            for (_, _, x), (p, g, why) in zip(tries, probe(tries, b)):
                if why != "ok":
                    res["fail_kind"][why] = res["fail_kind"].get(why, 0) + 1
                    continue
                gas = g + GAS_PAD
                net = p - int(gas * gas_price * GAS_BID)
                if best is None or net > best["net"]:
                    best = {"way": way, "amount": x, "net": net, "gross": p, "gas": gas}
        if best and (top is None or best["net"] > top["net"]):
            top = best
        if best and best["net"] > 0:
            found.append(best)
    if not found:
        return top
    parts = disjoint_best(found)
    return {**parts[0], **{k: sum(x[k] for x in parts) for k in ("net", "gross", "gas")}, "parts": parts}


def usd(wei, s):
    return wei / 1e18 * s["price"] / 1e18


def close_race(ep, s, b):
    """消えた機会の判定。見た時の状態と比べ、だれかが取引で動かしたか、値段だけが動いたか。"""
    if ep.get("seen") is None:
        return "unknown"
    if b != ep["seen"] + 1 or len(s["sq"]) != len(ep["sq"]):      # 見るプールを足した時の前の記録とは比べない
        return "unknown"
    return "lost_race" if s["sq"] != ep["sq"] or s["doc"] != ep["doc"] else "unknown"


def replay(order, b, gas_price):
    """前のブロックで選んだ注文（向き・道・量）のまま、ブロック b で通したときの純益（wei）。落ちた道はガス代だけ引く。"""
    return sum((p if why == "ok" else 0) - int((g + GAS_PAD) * gas_price * GAS_BID) for p, g, why in probe([(bool(r), n, int(x)) for r, n, x in order], b))


def track(state, res, b, s, best, is_head, again=None):
    """1 ブロック分の機会の続き・始まり・終わりを数える。again は、前のブロックで選んだ注文のまま b で通した純益（試していなければ None）。"""
    ep, net = state.get("ep"), best["net"] if best else 0
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    if net > 0:
        if not ep:
            ep = state["ep"] = {"open": b, "seen": None, "race": None, "best_usd": 0.0}
            res["opportunities"] += 1
        ep["last"], ep["best_usd"] = b, max(ep["best_usd"], round(usd(net, s), 4))
        ep["way"] = ("redeem-" if best["way"][0] else "mint-") + best["way"][1]
        if ep["race"] is None and ep["seen"] is not None:
            same = net if again is None else again
            if b == ep["seen"] + 1 and same > 0:
                ep["race"], ep["won_usd"] = "won_race", round(min(usd(same, s), ep["seen_usd"]), 4)
                res["positive"] += 1
                res["est_net_usd"] += ep["won_usd"]
            else:                                       # 12-27：別の向き・道・量だけが黒字なら、前のブロックで出した注文は取れていない
                ep["race"] = close_race(ep, s, b)
            cum[ep["race"]] += 1
        elif ep["race"] is None and is_head:
            ep.update(seen=b, seen_usd=usd(net, s), sq=s["sq"], doc=s["doc"], order=[[*x["way"], x.get("amount")] for x in best.get("parts") or [best]])
    elif ep:
        if ep["race"] is None:
            ep["race"] = close_race(ep, s, b)
            cum[ep["race"]] += 1
        row = {"open": ep["open"], "blocks": ep["last"] - ep["open"] + 1, "best_usd": ep["best_usd"], "way": ep["way"], "race": ep["race"],
               "won_usd": ep.get("won_usd", 0)}
        state["episodes"] = (state.get("episodes") or [])[-(KEEP - 1):] + [row]
        state["ep"] = None


def look_back(state, res, head):
    """最新から過去へ BACK_STRIDE ブロックおきに読み、ガスに勝った窓を数える。続きは state に残す。"""
    if (state.get("back") or {}).get("routes", len(ROUTES)) != len(ROUTES) or "routes" not in (state.get("back") or {"routes": 0}):
        state.pop("back")                                    # 道を足したら、過去も新しい道で最初から数え直す
    bk = state.setdefault("back", {"routes": len(ROUTES), "next": head - 1, "floor": head - BACK_BLOCKS, "read": 0, "wins": [], "win_blocks": 0})
    t0, gas_price = time.time(), None
    for _ in range(BACK_N):
        b = bk["next"]
        if b < bk["floor"] or time.time() - t0 > BACK_SEC:
            break
        s = read_block(b)
        if max(edges(s).values(), default=-1.0) > BACK_EDGE:
            gas_price = gas_price or int(rpc("eth_gasPrice", []), 16)
            seen = {"probes": 0, "fail_kind": {}}               # 過去の試算の失敗は、いまの成績に混ぜない
            best = evaluate(b, s, gas_price, seen)
            res["back_probes"] = res.get("back_probes", 0) + seen["probes"]
            if best and best["net"] > 0:
                v = round(usd(best["net"], s), 4)
                bk["win_blocks"] += 1
                w = bk["wins"][-1] if bk["wins"] else None
                if w and w["first"] - b <= 2 * BACK_STRIDE:      # 過去へ進むので、同じ窓なら始まりが前へ延びる
                    w["first"], w["n"], w["usd"] = b, w["n"] + 1, max(w["usd"], v)
                else:
                    bk["wins"].append({"first": b, "last": b, "n": 1, "usd": v, "way": ("redeem-" if best["way"][0] else "mint-") + best["way"][1]})
                    if len(bk["wins"]) > 400:                       # 小さい窓から落とす。数と合計は下の observed_dropped に残る
                        small = min(bk["wins"][:-1], key=lambda x: x["usd"])
                        bk["wins"].remove(small)
                        bk["dropped"] = bk.get("dropped", 0) + 1
                        bk["dropped_usd"] = round(bk.get("dropped_usd", 0) + small["usd"], 4)      # 12-27：落とした分の額も残す（前は合計から消えていた）
        bk["next"], bk["read"] = b - BACK_STRIDE, bk["read"] + 1


def back_report(bk):
    """さかのぼりの途中経過：何日分を読んだか・窓の数・5 ドル以上の窓・大きい順の 5 つ。"""
    w = bk["wins"]
    return {"days_read": round(bk["read"] * BACK_STRIDE / 2880, 2), "left_blocks": max(0, bk["next"] - bk["floor"]), "observed_windows": len(w) + bk.get("dropped", 0),
            "observed_windows_5usd": sum(x["usd"] >= 5 for x in w), "observed_windows_2plus": sum(x["n"] >= 2 for x in w), "observed_dropped": bk.get("dropped", 0), "fails": bk.get("fails", 0), "unread": bk.get("unread", 0),
            "observed_sum_usd": round(sum(x["usd"] for x in w) + bk.get("dropped_usd", 0), 2), "top": sorted(w, key=lambda x: -x["usd"])[:5]}


def step(state: dict) -> dict:
    t0 = time.time()
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "probes": 0, "fail_kind": {}}
    try:
        head = int(rpc("eth_blockNumber", []), 16)
        last = state.get("last")
        if last is not None and head <= last:
            res["same_block"] = 1
        else:
            first = head if last is None else max(last + 1, head - MAX_BLOCKS + 1)
            if last is not None and first > last + 1:
                state["skipped_blocks"] = state.get("skipped_blocks", 0) + first - last - 1
            gas_price = None
            for b in range(first, head + 1):
                if time.time() - t0 > STEP_SEC:
                    break
                s = read_block(b)
                e = max(edges(s).values(), default=-1.0)
                best = None
                if e > MIN_EDGE:
                    state["gap_blocks"] = state.get("gap_blocks", 0) + 1
                    gas_price = gas_price or int(rpc("eth_gasPrice", []), 16)
                    best = evaluate(b, s, gas_price, res)
                ep, again = state.get("ep") or {}, None
                if best and best["net"] > 0 and ep.get("order") and ep["race"] is None and b == ep["seen"] + 1:
                    res["probes"] += 1
                    again = replay(ep["order"], b, gas_price)
                track(state, res, b, s, best, b == head, again)
                state["last"] = b
                state["blocks_read"] = state.get("blocks_read", 0) + 1
                res["latest"] = {"block": b, "btc_usd": round(s["price"] / 1e18, 1), "edge_pct": round(e * 100, 3)}
                if best:
                    res["latest"].update(way=("redeem-" if best["way"][0] else "mint-") + best["way"][1], amount=best["amount"] / 1e18,
                                         gross_usd=round(usd(best["gross"], s), 4), net_usd=round(usd(best["net"], s), 4), gas=best["gas"])
                    if len(best.get("parts") or []) > 1:
                        res["latest"]["parts"] = [[("redeem-" if x["way"][0] else "mint-") + x["way"][1], x["amount"] / 1e18, round(usd(x["net"], s), 4)] for x in best["parts"]]
                    if best["net"] > 0:
                        res["sim_positive_step"] += 1
        if time.time() - t0 < BACK_SEC:                      # 今のブロックを読み終えて、時間が余った時だけ
            try:
                look_back(state, res, head)
            except (RpcError, requests.RequestException) as e:      # 古い状態を持たない提供元。今の見張りの失敗には数えず、3 回続けば 1 つ飛ばす
                bk = state["back"]
                bk["fails"], res["back_error"] = bk.get("fails", 0) + 1, str(e)[:160]
                if bk["fails"] % 3 == 0:
                    bk["next"], bk["unread"] = bk["next"] - BACK_STRIDE, bk.get("unread", 0) + 1
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        kind = "rpc_error" if isinstance(e, (RpcError, requests.RequestException)) else "bug"
        res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    res["est_net_usd"] = round(res["est_net_usd"], 4)
    res["race_cum"] = dict(state.get("race_cum") or {})
    res["episodes"] = (state.get("episodes") or [])[-5:]
    res.update({k: state.get(k, 0) for k in ("blocks_read", "gap_blocks", "skipped_blocks")})
    if state.get("back"):
        res["back"] = back_report(state["back"])
    res["sec"] = round(time.time() - t0, 2)
    return res
