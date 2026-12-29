"""fb_liq_layerbank_rsk：Rootstock の LayerBank（Aave v3 型、担保 WRBTC・清算の上乗せ 15%）の清算を、元手なしの 1 取引で取る形で試算する paper の単位。

作り手：earner-pc（Opus 5.6、2026-12-24）。鍵なし・送信なし。
まねた相手（公開ノードの受領書で確かめた。どれも 2026-12-05 の値下がり）：
  0x2840ddba8adfde19a137c3918235dca20ad219d1 … 0x5dc539db7521766bfd77329f66a1d52cf9b0db1a3d8b8ff94c846a0cdade7256（ブロック 9468086、15,000 USDRIF を返して 1,682.206224 USDT0 が残った。
    借り手 0x1cac17fa… は 1 つ前のブロックの終わりで健全度 0.9996＝見てから次のブロックで間に合った。ガスの値段 0.051 gwei）
  0xf4e93bce08bc9c1aa3353e51128b45d48e565b3b … 0xeb3c36b0361ea1d461a12f3872755c1ee5e08e7cf4fbf1417213dafdf3ec2b35（9468084、29,680 USDT0 を返して 2,745.815263 USDT0。値段の更新も同じ取引で出す＝こちらの形では間に合わない）
  0x4412c7c8656db6e820bc8090f80721c09a733c37 … 0x4bcd868a9816c0b7f31268f392cbcfe00b9c6731572e0338662b401004e1f18e（9468658、DOC の借金を 2 回。借り手 0x6c6f0309… は 1 つ前で 0.9975）
市場（12-24 に eth_call で読んだ）：借金 約 105 万ドル（USDT0 70 万・USDRIF 31 万・DOC 4.7 万）、担保はほぼ WRBTC（76 万ドル分の預け入れ）。
やること（30 秒ごと）：
  1. 借り手を探す。Rootstock の公開ノードは eth_getLogs を出さないので、借金の合計（利息を除いた scaledTotalSupply）を過去へさかのぼって読み、
     大きく動いた区間だけを半分ずつ絞り、動いたブロックの受領書から Borrow・Repay の口座を拾う。どれだけ見つけたかは coverage_pct（見つけた借り手の借金 ÷ 全体の借金）で出す。
  2. 割れそうな借り手（健全度 1.15 未満）を 1 ブロックずつ読み、1 を割ったら contract/LbLiq.sol をそのまま「契約の作成の eth_call」で動かして、残る WRBTC とガスを測る（デプロイしない）。
  3. 速さ：最新のブロック b で見た機会が b+1 の終わりにも残っていれば won_race、借金が減っていれば lost_race（見た額は observed_contested_usd に別に数える）、ほかは unknown。est_net_usd・positive は won_race だけ（b と b+1 の小さいほう）。
正直な限界：合計が差し引き 0 になる動き・小さい借り手は見つからない。値段の更新と同じブロックで取られる分は取れない。
本番用（live/）は付けていない：送る直前の閉じ込めの確認の方法が Rootstock の公開ノードに無い（notes/proposals/2026-12-24-rsk-moc-live.md）。割り込みはしない。自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_liq_layerbank_rsk"
CHAIN = "rsk"
RELAY = "http://127.0.0.1:8545/paper/rsk"

EARNERS = ("0x2840ddba8adfde19a137c3918235dca20ad219d1", "0xf4e93bce08bc9c1aa3353e51128b45d48e565b3b", "0x4412c7c8656db6e820bc8090f80721c09a733c37")
LEND = "0x526d06c65777ea6d56d7a1dd47cd79230ddf72e9"
ORACLE = "0x2f4e2f13fd5ee376299cf1ddf9191c4d8691c0b9"
MULTICALL = "0xca11bde05977b3631167028862be2a173976ca11"
W = "0x542fda317318ebf1d3deaf76e0b632741a7e677d"
AW = "0xb87cbf55c42989fc3456d4c499ad0bb602a6c1bd"          # 預けた WRBTC の残高のトークン
USDT0 = "0x779ded0c9e1022225f8e0630b35a9b54be713736"
ZERO = "0x" + "0" * 40
# 借金の通貨：(トークン, 借金の残高のトークン, 小数, USDT0 とのプール)。どれも約 1 ドルなので、量をドルとして扱う（利益は WRBTC で数える）
DEBTS = {"usdt0": (USDT0, "0xfb94f4c9ec5fcfe9ea19b1e0c55cf987f4b773c4", 6, (ZERO,)),
         "usdrif": ("0x3a15461d8ae0f0fb5fa2629e9da7d66a794a6e37", "0xb1118d55d78c8f0c292d501c29c429b48c87b36b", 18, ("0xd845702af381f0405661747a6a20bde0401a19d6",)),
         "doc": ("0xe700691da7b9851f2f35f8b8182c69c53ccad9db", "0x1e7dbc8a2016eff9bb6e01ee6640eb57868936ab", 18,
                 ("0x92f29ba3ef9f2ee02d4b3d0efa25f16972963bfa", "0x2d934b965dacbc92e50e806699ecf54d3eb5132c"))}
SELL = ("0xaef6fabf3b0c9e5f9d6d5170afc703a633479bbd", "0x6d778c369cb386d50f4ee676c5c264374c52fd71")     # WRBTC と USDT0 のプール（工場 2 つ）
SEED = ("0x1cac17fa6a5abef072c58c97c69e05bdb1aa551e", "0x6c6f03092aceb53bb3003f29c7bc1e9a4e633f92")       # 12-05 に清算された 2 人（いまは借金 0）
CALLER = "0x00000000000000000000000000000000000fb0e2"      # 仮の口座（eth_call の from に使うだけ）

E18 = 10 ** 18
ALL = 1 << 200
SIZES = (ALL, 20_000, 15_000, 10_000, 5_000, 2_000)        # 1 回に返す量（ドル）。ALL は借金の全部。断られる量は試算が落とす
PER_CALL = 6               # Rootstock の eth_call は 1 回 約 1,000 万ガスまで。1 件 約 70 万
NEAR_HF, MIN_USD = 1.15, 20.0
MAX_BLOCKS, STEP_SEC = 6, 20
FULL_EVERY = 20            # 全員を読み直す間隔（回）
USERS_PER_CALL = 20
GAS_PAD, GAS_BID = 60_000, 1.2
KEEP = 20
# 借り手探し
HUNT_BLOCKS, HUNT_SPAN = 1_500_000, 5_760      # 約 520 日を 約 2 日ずつ
HUNT_USD = 1_000.0         # 区間の始めと終わりの差がこれより小さければ中を見ない
HUNT_SEC, LEAF_TX = 9, 45

SESSION = requests.Session()
# contract/LbLiq.sol の Probe（solc 0.8.24 --optimize --optimize-runs 200 --evm-version london）。テストがソースと同じことを確かめる
PROBE = "0x608060405234801561001057600080fd5b506040516116a03803806116a083398101604081905261002f91610397565b60003060405161003e906102e2565b6001600160a01b039091168152602001604051809103906000f08015801561006a573d6000803e3d6000fd5b509050600082516001600160401b038111156100885761008861030d565b6040519080825280602002602001820160405280156100c157816020015b6100ae6102ef565b8152602001906001900390816100a65790505b50905060005b83518110156102b55760005a9050836001600160a01b031663f0919aaa8684815181106100f6576100f66104ab565b602090810291909101810151604080516001600160e01b031960e086901b16815282516001600160a01b039081166004830152938301518416602482015290820151831660448201526060820151831660648201526080820151909216608483015260a0015160a482015260001960c482015260e4016020604051808303816000875af19250505080156101a7575060408051601f3d908101601f191682019092526101a4918101906104c1565b60015b6102aa573d8080156101d5576040519150601f19603f3d011682016040523d82523d6000602084013e6101da565b606091505b5060208101516024820151606483015183516000906004116101fc57836101ff565b60005b6040805160608101909152909150806001600160e01b0319831663c7cdcdad60e01b1461022d57600061022f565b845b81526020015a61023f90896104da565b815260200162461bcd60e51b6001600160e01b0319841614801561026557506064875110155b6102735760e083901c610280565b60e084901c640100000000175b815250888881518110610295576102956104ab565b602002602001018190525050505050506102ac565b505b506001016100c7565b506000816040516020016102c99190610501565b6040516020818303038152906040529050805160208201f35b6111348061056c83390190565b60405180606001604052806003906020820280368337509192915050565b634e487b7160e01b600052604160045260246000fd5b60405160c081016001600160401b03811182821017156103455761034561030d565b60405290565b604051601f8201601f191681016001600160401b03811182821017156103735761037361030d565b604052919050565b80516001600160a01b038116811461039257600080fd5b919050565b600060208083850312156103aa57600080fd5b82516001600160401b03808211156103c157600080fd5b818501915085601f8301126103d557600080fd5b8151818111156103e7576103e761030d565b6103f5848260051b0161034b565b818152848101925060c091820284018501918883111561041457600080fd5b938501935b8285101561049f5780858a0312156104315760008081fd5b610439610323565b6104428661037b565b815261044f87870161037b565b87820152604061046081880161037b565b90820152606061047187820161037b565b90820152608061048287820161037b565b9082015260a0868101519082015284529384019392850192610419565b50979650505050505050565b634e487b7160e01b600052603260045260246000fd5b6000602082840312156104d357600080fd5b5051919050565b818103818111156104fb57634e487b7160e01b600052601160045260246000fd5b92915050565b602080825282518282018190526000919084820190604085019084805b8281101561055e57845184835b60038110156105485782518252918801919088019060010161052b565b505050938501936060939093019260010161051e565b509197965050505050505056fe60a060405234801561001057600080fd5b5060405161113438038061113483398101604081905261002f91610040565b6001600160a01b0316608052610070565b60006020828403121561005257600080fd5b81516001600160a01b038116811461006957600080fd5b9392505050565b60805161108f6100a560003960008181606b0152818160e90152818161013e015281816101e801526105d3015261108f6000f3fe608060405234801561001057600080fd5b506004361061004c5760003560e01c80637a4e4ecf146100515780638da5cb5b14610066578063f0919aaa146100aa578063fa461e33146100cb575b600080fd5b61006461005f366004610dc9565b6100de565b005b61008d7f000000000000000000000000000000000000000000000000000000000000000081565b6040516001600160a01b0390911681526020015b60405180910390f35b6100bd6100b8366004610df5565b6101db565b6040519081526020016100a1565b6100646100d9366004610e26565b610688565b336001600160a01b037f00000000000000000000000000000000000000000000000000000000000000001614610127576040516330cd747160e01b815260040160405180910390fd5b60405163a9059cbb60e01b81526001600160a01b037f0000000000000000000000000000000000000000000000000000000000000000811660048301526024820183905283169063a9059cbb906044016020604051808303816000875af1158015610196573d6000803e3d6000fd5b505050506040513d601f19601f820116820180604052508101906101ba9190610ea6565b6101d7576040516381063e5160e01b815260040160405180910390fd5b5050565b6000336001600160a01b037f00000000000000000000000000000000000000000000000000000000000000001614610226576040516330cd747160e01b815260040160405180910390fd5b6000546001600160a01b03161561025057604051630d84beff60e31b815260040160405180910390fd5b6040516370a0823160e01b815230600482015260009073779ded0c9e1022225f8e0630b35a9b54be713736906370a0823190602401602060405180830381865afa1580156102a2573d6000803e3d6000fd5b505050506040513d601f19601f820116820180604052508101906102c69190610ecf565b905060006102da6060860160408701610ee8565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa158015610320573d6000803e3d6000fd5b505050506040513d601f19601f820116820180604052508101906103449190610ecf565b6040516370a0823160e01b815230600482015290915060009073542fda317318ebf1d3deaf76e0b632741a7e677d906370a0823190602401602060405180830381865afa158015610399573d6000803e3d6000fd5b505050506040513d601f19601f820116820180604052508101906103bd9190610ecf565b90506103c886610ad6565b600080546001600160a01b03191690556040516370a0823160e01b8152306004820152839073779ded0c9e1022225f8e0630b35a9b54be713736906370a0823190602401602060405180830381865afa158015610429573d6000803e3d6000fd5b505050506040513d601f19601f8201168201806040525081019061044d9190610ecf565b1415806104d35750816104666060880160408901610ee8565b6040516370a0823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa1580156104ac573d6000803e3d6000fd5b505050506040513d601f19601f820116820180604052508101906104d09190610ecf565b14155b156104f157604051634628b37560e01b815260040160405180910390fd5b6040516370a0823160e01b815230600482015260009073542fda317318ebf1d3deaf76e0b632741a7e677d906370a0823190602401602060405180830381865afa158015610543573d6000803e3d6000fd5b505050506040513d601f19601f820116820180604052508101906105679190610ecf565b9050818111610577576000610581565b6105818282610f1b565b945084158061058f57508585105b156105bc5760405163c7cdcdad60e01b815260048101869052602481018790526044015b60405180910390fd5b60405163a9059cbb60e01b81526001600160a01b037f00000000000000000000000000000000000000000000000000000000000000001660048201526024810182905273542fda317318ebf1d3deaf76e0b632741a7e677d9063a9059cbb906044016020604051808303816000875af115801561063d573d6000803e3d6000fd5b505050506040513d601f19601f820116820180604052508101906106619190610ea6565b61067e576040516381063e5160e01b815260040160405180910390fd5b5050505092915050565b6000546001600160a01b031633146106b357604051630d84beff60e31b815260040160405180910390fd5b6000808080806106c586880188610f34565b945094509450945094506000808a136106de57886106e0565b895b90508160008b136106f1578a6106f3565b895b6106fc90610f9e565b1461071a57604051631b2c9ea560e31b815260040160405180910390fd5b8560ff166003146108635760405163095ea7b360e01b815273526d06c65777ea6d56d7a1dd47cd79230ddf72e96004820152602481018390526001600160a01b0385169063095ea7b3906044016020604051808303816000875af1158015610786573d6000803e3d6000fd5b505050506040513d601f19601f820116820180604052508101906107aa9190610ea6565b6107c7576040516381063e5160e01b815260040160405180910390fd5b60405162a718a960e01b815273542fda317318ebf1d3deaf76e0b632741a7e677d60048201526001600160a01b03808616602483015284166044820152606481018390526000608482015273526d06c65777ea6d56d7a1dd47cd79230ddf72e99062a718a99060a401600060405180830381600087803b15801561084a57600080fd5b505af115801561085e573d6000803e3d6000fd5b505050505b8560ff1660020361098c5760408051600360208201526001600160a01b03808816928201929092528186166060820152908416608082015260a081018290526108ee90869073542fda317318ebf1d3deaf76e0b632741a7e677d9073779ded0c9e1022225f8e0630b35a9b54be71373690859060c0015b604051602081830303815290604052610ce4565b60405163a9059cbb60e01b81523360048201526024810182905273779ded0c9e1022225f8e0630b35a9b54be7137369063a9059cbb906044016020604051808303816000875af1158015610946573d6000803e3d6000fd5b505050506040513d601f19601f8201168201806040525081019061096a9190610ea6565b610987576040516381063e5160e01b815260040160405180910390fd5b610aca565b6040516370a0823160e01b815230600482015260009073542fda317318ebf1d3deaf76e0b632741a7e677d906370a0823190602401602060405180830381865afa1580156109de573d6000803e3d6000fd5b505050506040513d601f19601f82011682018060405250810190610a029190610ecf565b905081811015610a2f5760405163641518db60e11b815260048101829052602481018390526044016105b3565b60405163a9059cbb60e01b81523360048201526024810183905273542fda317318ebf1d3deaf76e0b632741a7e677d9063a9059cbb906044016020604051808303816000875af1158015610a87573d6000803e3d6000fd5b505050506040513d601f19601f82011682018060405250810190610aab9190610ea6565b610ac8576040516381063e5160e01b815260040160405180910390fd5b505b50505050505050505050565b6000610ae86080830160608401610ee8565b6001600160a01b03166370a08231610b0660a0850160808601610ee8565b6040516001600160e01b031960e084901b1681526001600160a01b039091166004820152602401602060405180830381865afa158015610b4a573d6000803e3d6000fd5b505050506040513d601f19601f82011682018060405250810190610b6e9190610ecf565b9050808260a001351015610b83575060a08101355b600080610b966040850160208601610ee8565b6001600160a01b0316149050808015610bdb575073779ded0c9e1022225f8e0630b35a9b54be713736610bcf6060850160408601610ee8565b6001600160a01b031614155b15610bf957604051631b2c9ea560e31b815260040160405180910390fd5b610cdf81610c1657610c116040850160208601610ee8565b610c23565b610c236020850185610ee8565b82610c425773779ded0c9e1022225f8e0630b35a9b54be713736610c58565b73542fda317318ebf1d3deaf76e0b632741a7e677d5b610c686060870160408801610ee8565b8585610c75576002610c78565b60015b610c8560208a018a610ee8565b610c9560608b0160408c01610ee8565b610ca560a08c0160808d01610ee8565b6040805160ff90951660208601526001600160a01b0393841690850152908216606084015216608082015260a0810188905260c0016108da565b505050565b600080546001600160a01b0319166001600160a01b03878116918217909255848216918616919091109063128acb083083610d1e87610f9e565b85610d3d5773fffd8963efd1fc6a506488495d951d5263988d25610d44565b6401000276a45b876040518663ffffffff1660e01b8152600401610d65959493929190610fba565b60408051808303816000875af1158015610d83573d6000803e3d6000fd5b505050506040513d601f19601f82011682018060405250810190610da79190611035565b5050505050505050565b6001600160a01b0381168114610dc657600080fd5b50565b60008060408385031215610ddc57600080fd5b8235610de781610db1565b946020939093013593505050565b60008082840360e0811215610e0957600080fd5b60c0811215610e1757600080fd5b50919360c08501359350915050565b60008060008060608587031215610e3c57600080fd5b8435935060208501359250604085013567ffffffffffffffff80821115610e6257600080fd5b818701915087601f830112610e7657600080fd5b813581811115610e8557600080fd5b886020828501011115610e9757600080fd5b95989497505060200194505050565b600060208284031215610eb857600080fd5b81518015158114610ec857600080fd5b9392505050565b600060208284031215610ee157600080fd5b5051919050565b600060208284031215610efa57600080fd5b8135610ec881610db1565b634e487b7160e01b600052601160045260246000fd5b81810381811115610f2e57610f2e610f05565b92915050565b600080600080600060a08688031215610f4c57600080fd5b853560ff81168114610f5d57600080fd5b94506020860135610f6d81610db1565b93506040860135610f7d81610db1565b92506060860135610f8d81610db1565b949793965091946080013592915050565b6000600160ff1b8201610fb357610fb3610f05565b5060000390565b600060018060a01b03808816835260208715156020850152866040850152818616606085015260a06080850152845191508160a085015260005b828110156110105785810182015185820160c001528101610ff4565b5050600060c0828501015260c0601f19601f8301168401019150509695505050505050565b6000806040838503121561104857600080fd5b50508051602090910151909290915056fea264697066735822122047507d765fb8f1ae517692c5f8f9713b3c3403d421320b6375793624beb1feda64736f6c63430008180033"


def sel(s):
    h = keccak.new(digest_bits=256)
    h.update(s.encode())
    return h.digest()[:4]


def topic(s):
    h = keccak.new(digest_bits=256)
    h.update(s.encode())
    return "0x" + h.hexdigest()


# 口座の入る場所（topics の番号）
USER_AT = {topic("Borrow(address,address,address,uint256,uint8,uint256,uint16)"): 2, topic("Repay(address,address,address,uint256,bool)"): 2,
           topic("LiquidationCall(address,address,address,uint256,uint256,address,bool)"): 3}
SEL_NEP = int.from_bytes(sel("NotEnoughProfit(uint256,uint256)"), "big")
REASON = {int.from_bytes(sel(s), "big"): k for s, k in (
    ("RepayShort(uint256,uint256)", "sim_negative"), ("PartialFill()", "pool_empty"), ("TokenLeft()", "over_limit"))}
S_AGG = sel("tryAggregate(bool,(address,bytes)[])")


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


def arg(a):
    return bytes.fromhex(a[2:].rjust(64, "0"))


def multi(calls, b):
    """[(宛先, calldata)] をブロック b の終わりの状態で 1 回に読む → [答え。失敗した呼び出しは None、その番地に契約が無ければ空]。"""
    data = S_AGG + encode(["bool", "(address,bytes)[]"], [False, calls])
    rows = decode(["(bool,bytes)[]"], bytes.fromhex(rpc("eth_call", [{"to": MULTICALL, "data": "0x" + data.hex()}, hex(b)])[2:]))[0]
    if len(rows) != len(calls):
        raise RpcError("答えの数が合わない")
    return [None if not ok else v if len(v) >= 32 else b"" for ok, v in rows]


def num(v, i=0):
    return int.from_bytes(v[32 * i:32 * i + 32], "big") if v else 0


def debt_totals(b):
    """借金の合計（利息を除いた量、ドル）。まだ市場が無い（契約が無い）ブロックは 0。
    12-27：1 つでも失敗したら例外（前は 0 と同じに扱い、全部失敗すると「市場ができる前」として探すのを終え、一部だけだと大きく動いたと見て無駄に絞っていた）。"""
    rows = multi([(d[1], sel("scaledTotalSupply()")) for d in DEBTS.values()], b)
    if None in rows:
        raise RpcError("借金の合計が読めない通貨がある")
    return [num(v) / 10 ** d[2] for v, d in zip(rows, DEBTS.values())]


def read_users(users, b):
    """{口座: {hf, coll, debt, usdt0, usdrif, doc（ドルの量）, w（預けた WRBTC）}}。読めない口座は入れない。"""
    out = {}
    for i in range(0, len(users), USERS_PER_CALL):
        part = users[i:i + USERS_PER_CALL]
        calls = [c for u in part for c in [(LEND, sel("getUserAccountData(address)") + arg(u)), (AW, sel("balanceOf(address)") + arg(u))]
                 + [(d[1], sel("balanceOf(address)") + arg(u)) for d in DEBTS.values()]]
        rows, n = multi(calls, b), 2 + len(DEBTS)
        for k, u in enumerate(part):
            v = rows[k * n:k * n + n]
            if not all(v):          # 12-27：残高だけ読めない人も入れない（前は担保 0・借金 0 と見ていた）
                continue
            out[u] = {"coll": num(v[0]) / 1e8, "debt": num(v[0], 1) / 1e8, "hf": min(num(v[0], 5) / 1e18, 99.0), "w": num(v[1]) / 1e18,
                      **{name: num(x) / 10 ** d[2] for x, (name, d) in zip(v[2:], DEBTS.items())}}
    return out


def probe(jobs, b):
    """[(pw, pd, 借金の名前, 口座, 量)] を本物の契約に通す → [(WRBTC の利益 wei, ガス, 理由)]。"""
    out = []
    for i in range(0, len(jobs), PER_CALL):
        rows = [(pw, pd, DEBTS[n][0], DEBTS[n][1], u, x if x == ALL else int(x * 10 ** DEBTS[n][2])) for pw, pd, n, u, x in jobs[i:i + PER_CALL]]
        data = PROBE + encode(["(address,address,address,address,address,uint256)[]"], [rows]).hex()
        r = decode(["uint256[3][]"], bytes.fromhex(rpc("eth_call", [{"from": CALLER, "data": data}, hex(b)], 25)[2:]))[0]
        if len(r) != len(rows):
            raise RpcError("試算の答えの数が合わない")
        for p, g, e in r:
            why = "ok" if p else "sim_negative" if e == SEL_NEP else REASON.get(e)
            if why is None:      # LayerBank の断りは番号の文字（45＝まだ割れていない、103＝端数を残せない など）
                why = "lend_" + (e & 0xffffffff).to_bytes(4, "big").rstrip(b"\0").decode("ascii", "replace") if e >> 32 == 1 else "sim_revert_other"
            out.append((p, g, why))
    return out


def evaluate(u, row, b, gas_price, res):
    """借り手 1 人の、借金の通貨ごとのいちばん良い取り方 → [{debt, amount, net, gross, gas}]（net > 0 だけ）。"""
    out = []
    for name, d in DEBTS.items():
        if row[name] < MIN_USD:
            continue
        sizes = [x for x in SIZES if x == ALL or x < row[name]] + ([round(row[name] / 2, 2)] if row[name] > 2 * MIN_USD else [])
        jobs = [(pw, pd, name, u, x) for x in sizes for pw in SELL for pd in d[3]]
        best = None
        res["probes"] += len(jobs)
        for j, (p, g, why) in zip(jobs, probe(jobs, b)):
            if why != "ok":
                res["fail_kind"][why] = res["fail_kind"].get(why, 0) + 1
                continue
            net = p - int((g + GAS_PAD) * gas_price * GAS_BID)
            if net > 0 and (best is None or net > best["net"]):
                best = {"debt": name, "amount": round(min(j[4], row[name]), 2), "net": net, "gross": p, "gas": g + GAS_PAD}
        if best:
            out.append(best)
    return out


def track(state, res, b, rows, found, px, is_head, held=()):
    """機会（借り手 1 人）の始まり・続き・終わりを数える。found：{口座: いちばん良い取り方}。held：この回は読めず、判断しない口座（12-27：終わりにすると、戻った時に同じ勝ちを 2 回数えた）。"""
    eps, cum = state.setdefault("eps", {}), state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    for u, f in found.items():
        v, owed = f["net"] / 1e18 * px, rows[u]["debt"]
        ep = eps.get(u)
        if not ep:
            ep = eps[u] = {"open": b, "seen": None, "race": None, "best_usd": 0.0}
            res["opportunities"] += 1
        ep["last"], ep["best_usd"], ep["debt"] = b, round(max(ep["best_usd"], v), 4), f["debt"]
        if ep["race"] is None and ep["seen"] is not None:
            # 続いていても、借金が減っていれば間でだれかが取っている
            ep["race"] = "unknown" if b != ep["seen"] + 1 else "won_race" if owed > ep["owed"] * 0.98 else "lost_race"
            cum[ep["race"]] += 1
            if ep["race"] == "won_race":
                ep["won_usd"] = round(min(v, ep["seen_usd"]), 4)
                res["positive"] += 1
                res["est_net_usd"] += ep["won_usd"]
        elif ep["race"] is None and is_head:
            ep.update(seen=b, seen_usd=v, owed=owed)
    for u in [u for u in eps if u not in found and u not in held]:
        ep = eps.pop(u)
        if ep["race"] is None:
            gone = ep["seen"] is not None and b == ep["seen"] + 1 and u in rows and rows[u]["debt"] < ep["owed"] * 0.98
            ep["race"] = "lost_race" if gone else "unknown"
            cum[ep["race"]] += 1
        row = {"user": u, "debt": ep["debt"], "open": ep["open"], "blocks": ep["last"] - ep["open"] + 1, "best_usd": ep["best_usd"], "race": ep["race"], "won_usd": ep.get("won_usd", 0)}
        if ep["race"] == "lost_race":        # 見た次のブロックの中で取られた＝同じブロックの取り合い。値段で勝てたかは分からないので、自分の成績には入れず別に数える
            state["contested_usd"] = round(state.get("contested_usd", 0.0) + ep["seen_usd"], 4)
        state["episodes"] = (state.get("episodes") or [])[-(KEEP - 1):] + [row]


def users_in_block(b):
    """ブロック b で LayerBank の借金を動かした口座。LayerBank を直接呼んだ取引から先に受領書を読む（12-27：直接の取引で 1 人見つけても、別の契約を通した借り手が残るので、LEAF_TX 件までは全部読む）。"""
    txs = [t for t in rpc("eth_getBlockByNumber", [hex(b), True]).get("transactions") or [] if t.get("to") and len(t.get("input") or "0x") > 10]
    txs.sort(key=lambda t: t["to"].lower() != LEND)
    out = set()
    for t in txs[:LEAF_TX]:
        for lg in rpc("eth_getTransactionReceipt", [t["hash"]]).get("logs") or []:
            tp = lg.get("topics") or []
            at = USER_AT.get(tp[0].lower()) if tp and lg["address"].lower() == LEND else None
            if at and len(tp) > at:
                out.add("0x" + tp[at][-40:].lower())
    return out


def hunt(state, res, head):
    """借金の合計が動いた区間を新しい方から半分ずつ絞り、動いたブロックの口座を拾う。続きは state["hunt"]。"""
    h, t0 = state.get("hunt"), time.time()
    if h is None:
        h = state["hunt"] = {"next": head, "v": debt_totals(head), "floor": max(1, head - HUNT_BLOCKS), "fwd": head, "stack": [], "leaves": 0, "empty": 0, "reads": 0, "unread": 0, "fails": 0}
        h["fv"] = list(h["v"])
    moved = lambda a, c: max(abs(x - y) for x, y in zip(a, c)) >= HUNT_USD  # noqa: E731
    try:
        if head > h["fwd"]:                                  # 新しい借り手
            v = debt_totals(head)
            if moved(v, h["fv"]):
                h["stack"].append([h["fwd"], head, h["fv"], v])
            h["fwd"], h["fv"] = head, v
        while time.time() - t0 < HUNT_SEC:
            if h["stack"]:
                lo, hi, a, c = h["stack"][-1]
                if hi - lo <= 1:
                    got = users_in_block(hi)
                    h["leaves"], h["empty"] = h["leaves"] + 1, h["empty"] + (not got)
                    state["users"] = sorted(set(state["users"]) | got)
                    h["stack"].pop()
                else:
                    mid = (lo + hi) // 2
                    m = debt_totals(mid)
                    h["stack"].pop()
                    h["stack"] += [x for x in ([lo, mid, a, m], [mid, hi, m, c]) if moved(x[2], x[3])]
            elif h["next"] > h["floor"]:
                lo = max(h["floor"], h["next"] - HUNT_SPAN)
                v = debt_totals(lo)
                if moved(v, h["v"]):
                    h["stack"].append([lo, h["next"], v, h["v"]])
                h["next"], h["v"] = lo, v
                if not any(v):
                    h["floor"] = lo                          # 市場ができる前まで来た
            elif not h.get("checked"):                       # 12-27：前の版が読み取りの失敗を「市場ができる前」と取り違えて終えていないか、終わりの 1 点を 1 回だけ確かめる
                h["checked"] = 1
                v = debt_totals(h["floor"])
                if any(v):
                    h["v"], h["floor"] = v, min(h["floor"], max(1, head - HUNT_BLOCKS))
            else:
                break
            h["reads"], h["fails"] = h["reads"] + 1, 0
    except (RpcError, requests.RequestException) as e:           # 古い状態を読めない提供元。見張りの失敗には数えず、4 回続けて同じ所で失敗したら 1 つ飛ばす
        h["fails"], res["hunt_error"] = h["fails"] + 1, str(e)[:160]
        if h["fails"] >= 4:
            h["fails"], h["unread"] = 0, h["unread"] + 1
            if h["stack"]:
                h["stack"].pop()
            else:
                h["next"] = max(h["floor"], h["next"] - HUNT_SPAN)


def step(state: dict) -> dict:
    t0 = time.time()
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "probes": 0, "fail_kind": {}}
    try:
        state.setdefault("users", sorted(SEED))
        state["n"] = state.get("n", 0) + 1
        head, last = int(rpc("eth_blockNumber", []), 16), state.get("last")
        if last is None or head > last:
            full = state["n"] % FULL_EVERY == 1 or len(state["users"]) != state.get("read_n")
            if full:
                rows = read_users(state["users"], head)
                state["read_n"] = len(state["users"])
                state["near"] = sorted({u for u, r in rows.items() if r["debt"] >= MIN_USD and r["hf"] < NEAR_HF} | (set(state.get("near") or []) - set(rows)))      # 12-27：今回読めなかった人は外さない
                total = sum(num(v) / 10 ** d[2] for v, d in zip(multi([(d[1], sel("totalSupply()")) for d in DEBTS.values()], head), DEBTS.values()))
                known = sum(r[n] for r in rows.values() for n in DEBTS)
                other = sum(r[n] for r in rows.values() if r["w"] <= 0 for n in DEBTS)      # 担保が WRBTC でない人（USDT0 を預けて USDT0 を借りる大口など）。この単位では取れない
                top = sorted((r for r in rows.items() if r[1]["debt"] >= MIN_USD), key=lambda x: x[1]["hf"])
                state["view"] = {"debt_total_usd": round(total), "debt_known_usd": round(known), "coverage_pct": round(100 * known / total, 1) if total else 0,
                                 "not_wrbtc_usd": round(other), "coverage_wrbtc_pct": round(100 * (known - other) / (total - other), 1) if total > other else 0,
                                 "borrowers": len(top), "nearest": [[u, round(r["hf"], 4), round(r["debt"]), round(r["w"], 4)] for u, r in top[:8]]}
            first = head if last is None else max(last + 1, head - MAX_BLOCKS + 1)
            if last is not None and first > last + 1:
                state["skipped_blocks"] = state.get("skipped_blocks", 0) + first - last - 1
            for b in range(first, head + 1):
                if time.time() - t0 > STEP_SEC:
                    break
                found, px, rows, held = {}, 0.0, {}, set()
                if state.get("near"):
                    rows = read_users(state["near"], b)
                    held = set(state["near"]) - set(rows)
                    under = [u for u, r in rows.items() if r["hf"] < 1 and r["w"] > 0 and r["debt"] >= MIN_USD]
                    if under:
                        px = num(multi([(ORACLE, sel("getAssetPrice(address)") + arg(W))], b)[0]) / 1e8
                        gas_price = int(rpc("eth_gasPrice", []), 16)
                        if px <= 0 or gas_price <= 0:        # 12-27：読めない値段・ガス単価で、0 ドルやガス代 0 の勝ちを数えない
                            res["fail_kind"]["price_unreliable"] = res["fail_kind"].get("price_unreliable", 0) + 1
                            held, under = held | set(under), []
                        for u in under:
                            fs = evaluate(u, rows[u], b, gas_price, res)
                            if fs:                       # 1 つ取ると健全度が戻るので、同じ人の借金を 2 つ数えない
                                found[u] = max(fs, key=lambda f: f["net"])
                        res["sim_positive_step"] += len(found)
                track(state, res, b, rows, found, px, b == head, held)
                state["last"], state["blocks_read"] = b, state.get("blocks_read", 0) + 1
                if found:
                    res["found"] = [[k, f["debt"], f["amount"], round(f["net"] / 1e18 * px, 4)] for k, f in found.items()][:8]
        else:
            res["same_block"] = 1
        if time.time() - t0 < 10:
            hunt(state, res, head)
    except Exception as e:  # noqa: BLE001
        res["errors"] += 1
        kind = "rpc_error" if isinstance(e, (RpcError, requests.RequestException)) else "bug"
        res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    h = state.get("hunt") or {}
    res["est_net_usd"] = round(res["est_net_usd"], 4)
    res.update(race_cum=dict(state.get("race_cum") or {}), episodes=(state.get("episodes") or [])[-5:], observed_contested_usd=state.get("contested_usd", 0.0), near_n=len(state.get("near") or []), users=len(state.get("users") or []),
               hunt={**{k: h.get(k) for k in ("next", "floor", "leaves", "empty", "reads", "unread")}, "stack": len(h.get("stack") or [])}, **(state.get("view") or {}))
    res.update({k: state.get(k, 0) for k in ("blocks_read", "skipped_blocks")})
    res["sec"] = round(time.time() - t0, 2)
    return res
