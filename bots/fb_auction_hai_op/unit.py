"""fb_auction_hai_op：HAI（Optimism）の清算の担保の競売を、元手なしの 1 取引で落札する単位（WETH と wstETH の 2 市場）。

作り手：earner（2026-12-23）。この単位は鍵を持たず、送信しない。
まねた相手（notes/earners/2026-12-23-optimism-hai-collateral-auction.md。どちらも 2026-12-05、1 取引で WETH だけが増える）：
  0x665f18d5d3f0b92e5c26c01b4230e6584d52c953（契約 0x7ee74b18fd37e9efc7182deae1c6abcfbc2c5935、関数 0x485e7da0）
    0xa9702eee9314dd39ab1839cd39468402d3a901020e84c87a988c2eba1911bc78（+0.001696 WETH、開始から 約 79 分後）
  0x4bd355458b34ff51a80f3b21e40cf006f162b355（契約 0xf910ab1e56eb62c0ae863bc4f6463218ddbd0fe2、関数 0x40993b26）
    0xec09fdf4e070e0dcc17d783684a6c4bdfe4d7f0a439844ef12d6225fe7e39c41（+0.004244 WETH、開始から 約 122 分後）
手口：HAI/WETH のプールから HAI を先に受け取る → 競売で担保を買う → 引き出す →（wstETH は WETH に売る）→ プールに WETH を後払い → 残りを owner へ。
  割引は時間で大きくなり、HAI はプールに少ししか無いので、1 回 100〜数百 HAI ずつ、何時間も続く。値下がりの日にだけ開く。
  競売は何時間も続くが、黒字の窓は 1 回 2〜15 秒で、何度も開き直す（読めた 10 件：1 ブロック前は 9 件が黒字、3 ブロック前は 4 件、8 ブロック前は 8 件中 0 件）。速さは要る。
やること（30 秒ごと）：開いている競売を 1 回の読み取りで探す。あれば、払う HAI の量を変えて本番と同じ取引を eth_call し、ガス代の後に残る額がいちばん多いものを依頼に出す。
  ほかの人の落札を見つけたら、こちらの試算が先に黒字だったか（won_race / lost_race / unknown）を残す。
割り込みはしない（ほかの人の取引を見て前に入らない）。自己完結。
"""
import json
import time

import requests
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_auction_hai_op"
CHAIN = "optimism"
RELAY = "http://127.0.0.1:8545/paper/optimism"

HAI = "0x10398abc267496e49106b07dd6be13364d10dc71"
WETH = "0x4200000000000000000000000000000000000006"
WSTETH = "0x1f32b1c2345538c0c6f582fcb022739c4a194ebb"
SAFE_ENGINE = "0x9ff826860689483181c5fac9628fd2f70275a700"
COIN_JOIN = "0x30ce72230a47a0967b7e52a1bae0178dbd7c6ea3"
HAI_POOL = "0x146b020399769339509c98b7b353d19130c150ec"      # Uniswap v3 HAI/WETH 0.3%（相手 2 者とも同じ）
ZERO = "0x" + "0" * 40
# 名前 → (競売の契約, 担保を引き出す口, 担保, 担保 → WETH のプール)
MARKETS = {
    "WETH": ("0x2c6c978b3e707482236de7d23e3a375270f41175", "0xbe57d71e81f83a536937f07e0b3f48dd6f55376b", WETH, ZERO),
    "WSTETH": ("0x375686a4cd77dd8e86dd06353e0b42bc53cb3704", "0x77a82b65f8fa7da357a047b897c0339bd0b0b361", WSTETH, "0x04f6c85a1b00f6d9b75f91fd23835974cc07e65c"),
}
ETH_FEED = "0x13e3ee699d1909e989722e753853ae30b17e08c5"      # Chainlink ETH/USD
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"
DRY_ADDR = "0x00000000000000000000000000000000000fb0e2"

S_AGG = bytes.fromhex("82ad56cb")          # aggregate3((address,bool,bytes)[])
S_COUNT = bytes.fromhex("551cb3b1")        # auctionsStarted()
S_AUCTION = bytes.fromhex("571a26a0")  # auctions(uint256)
S_ANSWER = bytes.fromhex("50d25bcd")       # latestAnswer()
S_TAKE = bytes.fromhex("e4b315d0")       # take((address,address,address,address,uint256),uint256,uint256)
T_BUY = "0x3863cd386fc3724e4a2a503e086d66a44f7bf877e30ff90e183129671281aa39"   # BuyCollateral(uint256,address,uint256,uint256,uint256)
REVERT_KIND = {"0xb2f53681": ("no_opportunity", "NothingToBuy"),
               "0x8b29af59": ("sim_negative", "NotEnough"),
               "0x3f409f9a": ("sim_negative", "TokenCallFailed"),
               "0x2a93688c": ("sim_revert_protocol", "Leftover"),
               "0x6c25f7f8": ("sim_revert_route", "BadCallback"),
               "0x30cd7471": ("sim_revert_route", "NotOwner")}

LAST_IDS = 12                              # 市場ごとに新しい方から何件の競売を見るか（12-05 は 1 日で最大 4 件）
OLD_IDS = 12                               # そこから外れても、前の回に担保が残っていた競売を何件まで見続けるか（市場ごと）
BIDS = (100, 150, 200, 300, 450, 700, 1000, 1500, 2500, 5000)   # 払う HAI。競売の最低は 100
SIM_GAS = 1_500_000                        # 相手の実際は 35〜37 万
GAS_FALLBACK = 450_000
L1_FEE_USD = 0.0005                        # 相手の受領書の合計（L1 込み）は 0.0000001 ETH から
MIN_NET_USD = 0.02
MAX_LOG_RANGE = 900
RESEND_BLOCKS = 15                         # 同じ競売の依頼を出し直すまで（約 30 秒）

# live/Contract.sol を solc 0.8.24（--optimize --optimize-runs 200）で作った実行コード。テストが元のコードと同じかを確かめる
RUNTIME = (
    "0x608060405234801561000f575f80fd5b5060043610610090575f3560e01c80637a4e4ecf116100635780637a4e4ecf146100fd5780638da5cb5b14610112578063994f2ab41461012457"
    "8063e4b315d014610137578063fa461e3314610158575f80fd5b80631992cc701461009457806330413a2a146100c45780633fc8cef3146100d757806367aea313146100ea575b5f80fd5b"
    "6005546100a7906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6004546100a7906001600160a01b031681565b6002546100a79060"
    "01600160a01b031681565b6003546100a7906001600160a01b031681565b61011061010b366004610edc565b61016b565b005b5f546100a7906001600160a01b031681565b6001546100a7"
    "906001600160a01b031681565b61014a610145366004610f06565b610229565b6040519081526020016100bb565b610110610166366004610f3c565b61073c565b5f546001600160a01b03"
    "163314610195576040516330cd747160e01b815260040160405180910390fd5b5f5460405163a9059cbb60e01b81526001600160a01b039182166004820152602481018390529083169063"
    "a9059cbb906044016020604051808303815f875af11580156101e4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102089190610fb5565b610225"
    "57604051631fa04fcd60e11b815260040160405180910390fd5b5050565b5f80546001600160a01b03163314610254576040516330cd747160e01b815260040160405180910390fd5b6006"
    "546001600160a01b03161561027e57604051630d84beff60e31b815260040160405180910390fd5b5f8061028d6020870187610fdb565b60405163394e954d60e01b815260808801356004"
    "820152602481018790526001600160a01b03919091169063394e954d9060440160408051808303815f875af11580156102dc573d5f803e3d5ffd5b505050506040513d601f19601f820116"
    "820180604052508101906103009190610ff6565b91509150815f1480610310575080155b1561032e5760405163b2f5368160e01b815260040160405180910390fd5b600154600254600554"
    "600680546001600160a01b0319166001600160a01b039283169081179091559281169116109063128acb08308361036d86611018565b8561038c5773fffd8963efd1fc6a506488495d951d"
    "5263988d25610393565b6401000276a45b8c886040516020016103a692919061103e565b6040516020818303038152906040526040518663ffffffff1660e01b81526004016103d5959493"
    "9291906110b1565b60408051808303815f875af11580156103f0573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104149190610ff6565b50506006"
    "80546001600160a01b03191690556001546040516370a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa15801561046c"
    "573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104909190611129565b15158061054157506104a86060880160408901610fdb565b6040516370a0"
    "823160e01b81523060048201526001600160a01b0391909116906370a0823190602401602060405180830381865afa1580156104ec573d5f803e3d5ffd5b505050506040513d601f19601f"
    "820116820180604052508101906105109190611129565b1580159061054157506002546001600160a01b03166105356060890160408a01610fdb565b6001600160a01b031614155b156105"
    "5f57604051630aa4da2360e21b815260040160405180910390fd5b600354604051633eaf7a0360e21b8152306004820152722cd76fe086b93ce2f768a00b22a00000000000916001600160"
    "a01b03169063fabde80c90602401602060405180830381865afa1580156105b8573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105dc9190611129"
    "565b11156105fb57604051630aa4da2360e21b815260040160405180910390fd5b6002546040516370a0823160e01b81523060048201526001600160a01b03909116906370a08231906024"
    "01602060405180830381865afa158015610641573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106659190611129565b9350848410806106735750"
    "83155b156106a057604051638b29af5960e01b815260048101859052602481018690526044015b60405180910390fd5b6002545f5460405163a9059cbb60e01b81526001600160a01b0391"
    "821660048201526024810187905291169063a9059cbb906044016020604051808303815f875af11580156106f1573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040"
    "52508101906107159190610fb5565b61073257604051631fa04fcd60e11b815260040160405180910390fd5b5050509392505050565b6006546001600160a01b03163314158061075f5750"
    "6006546001600160a01b0316155b1561077d57604051630d84beff60e31b815260040160405180910390fd5b5f80851361078b578361078d565b845b90505f829003610928575f33600160"
    "0160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa1580156107d4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180"
    "604052508101906107f89190611140565b90505f861361086457336001600160a01b031663d21220a76040518163ffffffff1660e01b8152600401602060405180830381865afa15801561"
    "083d573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108619190611140565b90505b6002546001600160a01b038281169116148061088d57506001"
    "546001600160a01b038281169116145b80610903575060405163a9059cbb60e01b8152336004820152602481018390526001600160a01b0382169063a9059cbb9060440160206040518083"
    "03815f875af11580156108dd573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109019190610fb5565b155b1561092157604051631fa04fcd60e11b"
    "815260040160405180910390fd5b5050610eaf565b5f806109368486018661115b565b6001546040516370a0823160e01b815230600482015292945090925082916001600160a01b039091"
    "16906370a0823190602401602060405180830381865afa158015610984573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109a89190611129565b10"
    "156109c75760405163b2f5368160e01b815260040160405180910390fd5b6001546004805460405163095ea7b360e01b81526001600160a01b039182169281019290925260248201849052"
    "9091169063095ea7b3906044016020604051808303815f875af1158015610a1d573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a419190610fb5"
    "565b610a5e57604051631fa04fcd60e11b815260040160405180910390fd5b60048054604051633b4da69f60e01b81523092810192909252602482018390526001600160a01b031690633b"
    "4da69f906044015f604051808303815f87803b158015610aa8575f80fd5b505af1158015610aba573d5f803e3d5ffd5b50506003548451604051631b29a84160e31b81526001600160a01b"
    "0391821660048201529116925063d94d420891506024015f604051808303815f87803b158015610b03575f80fd5b505af1158015610b15573d5f803e3d5ffd5b5050835160808501516040"
    "516354ece2d360e01b81526004810191909152602481018590525f93506001600160a01b0390911691506354ece2d39060440160408051808303815f875af1158015610b6e573d5f803e3d"
    "5ffd5b505050506040513d601f19601f82011682018060405250810190610b929190610ff6565b50600354845160405163d49d786760e01b81526001600160a01b03918216600482015292"
    "9350169063d49d7867906024015f604051808303815f87803b158015610bda575f80fd5b505af1158015610bec573d5f803e3d5ffd5b505050602084015160405163ef693bed60e01b8152"
    "306004820152602481018490526001600160a01b03909116915063ef693bed906044015f604051808303815f87803b158015610c3b575f80fd5b505af1158015610c4d573d5f803e3d5ffd"
    "5b505060025460408601516001600160a01b039081169116149150610d7f90505760025460408401516060850151600680546001600160a01b0319166001600160a01b0392831690811790"
    "91559281169116109063128acb0830838581610cc75773fffd8963efd1fc6a506488495d951d5263988d25610cce565b6401000276a45b60405160e086901b6001600160e01b0319168152"
    "6001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610d3557"
    "3d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d599190610ff6565b5050600554600680546001600160a01b0319166001600160a01b0390921691"
    "9091179055505b6002546040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610dc5573d5f803e3d5f"
    "fd5b505050506040513d601f19601f82011682018060405250810190610de99190611129565b905084811015610e1657604051638b29af5960e01b81526004810182905260248101869052"
    "604401610697565b60025460055460405163a9059cbb60e01b81526001600160a01b0391821660048201526024810188905291169063a9059cbb906044016020604051808303815f875af1"
    "158015610e68573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e8c9190610fb5565b610ea957604051631fa04fcd60e11b815260040160405180"
    "910390fd5b50505050505b50505050565b6001600160a01b0381168114610ec9575f80fd5b50565b8035610ed781610eb5565b919050565b5f8060408385031215610eed575f80fd5b8235"
    "610ef881610eb5565b946020939093013593505050565b5f805f83850360e0811215610f19575f80fd5b60a0811215610f26575f80fd5b50929460a0860135945060c08601359350915050"
    "565b5f805f8060608587031215610f4f575f80fd5b8435935060208501359250604085013567ffffffffffffffff80821115610f74575f80fd5b818701915087601f830112610f87575f80"
    "fd5b813581811115610f95575f80fd5b886020828501011115610fa6575f80fd5b95989497505060200194505050565b5f60208284031215610fc5575f80fd5b81518015158114610fd457"
    "5f80fd5b9392505050565b5f60208284031215610feb575f80fd5b8135610fd481610eb5565b5f8060408385031215611007575f80fd5b505080516020909101519092909150565b5f6001"
    "60ff1b820161103857634e487b7160e01b5f52601160045260245ffd5b505f0390565b60c08101833561104d81610eb5565b6001600160a01b03908116835260208501359061106982610e"
    "b5565b908116602084015260408501359061108082610eb5565b908116604084015260608501359061109782610eb5565b1660608301526080938401359382019390935260a0015290565b"
    "5f60018060a01b03808816835260208715156020850152866040850152818616606085015260a06080850152845191508160a08501525f5b828110156111055785810182015185820160c0"
    "015281016110e9565b50505f60c0828501015260c0601f19601f8301168401019150509695505050505050565b5f60208284031215611139575f80fd5b5051919050565b5f602082840312"
    "15611150575f80fd5b8151610fd481610eb5565b5f8082840360c081121561116d575f80fd5b60a081121561117a575f80fd5b5060405160a0810181811067ffffffffffffffff82111715"
    "6111aa57634e487b7160e01b5f52604160045260245ffd5b6040526111b684610ecc565b81526111c460208501610ecc565b60208201526111d560408501610ecc565b60408201526111e6"
    "60608501610ecc565b6060820152608084810135908201529460a0909301359350505056fea2646970667358221220304074b3c511dd229e3dd7b0f3e0146c2c58e15f6eae96d70d17295f"
    "4a95726964736f6c63430008180033")

SESSION = requests.Session()


class RpcError(RuntimeError):
    def __init__(self, err):
        self.err = err if isinstance(err, dict) else {"message": str(err)}
        super().__init__(json.dumps(self.err)[:300])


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


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


def classify(e):
    """試算の失敗 → (理由コード, 細かい名前)。"""
    d = e.err.get("data") if isinstance(e, RpcError) else None
    if isinstance(d, dict):
        d = d.get("data")
    d = d if isinstance(d, str) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    if len(d) >= 10 or "revert" in str(e).lower():
        return "sim_revert_protocol", d[:10] or "revert_no_data"
    return "rpc_denied", "rpc"


# ---------- 読む ----------

def aggregate(calls, tag):
    out = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + (S_AGG + encode(["(address,bool,bytes)[]"], [[(a, True, d) for a, d in calls]])).hex()}, tag])
    return decode(["(bool,bytes)[]"], bytes.fromhex(out[2:]))[0]


def word(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big")


def read_open(state, tag):
    """→ (開いている競売 [(市場, id, 残りの担保)], ETH の値段)。件数は前の回の値で当たりを付け、増えていれば読み直す。"""
    counts = state.setdefault("counts", {})
    for _ in range(2):
        head = [(MARKETS[m][0], S_COUNT) for m in MARKETS] + [(ETH_FEED, S_ANSWER)]
        ids = [(m, i) for m in MARKETS for i in range(max(1, counts.get(m, 0) - LAST_IDS + 1), counts.get(m, 0) + 1)]
        for m in MARKETS:                          # 12-27：新しい競売が増えて外れただけの競売を「終わった」にしない
            old = sorted((int(k.split(":")[1]) for k in state.get("open", {}) if k.startswith(m + ":")), reverse=True)
            ids += [(m, i) for i in old if i <= counts.get(m, 0) - LAST_IDS][:OLD_IDS]
        r = aggregate(head + [(MARKETS[m][0], S_AUCTION + encode(["uint256"], [i])) for m, i in ids], tag)
        if not all(ok and len(b) >= 32 for ok, b in r):
            raise RuntimeError("state_unread")
        now = {m: word(r[k][1]) for k, m in enumerate(MARKETS)}
        eth = word(r[len(MARKETS)][1]) / 1e8
        if now == counts:
            break
        counts.update(now)
    if not 100 < eth < 100_000:
        raise RuntimeError("price_unread")
    return [(m, i, word(b)) for (m, i), (_, b) in zip(ids, r[len(head):]) if word(b) > 0], eth


# ---------- 試算 ----------

def take_data(market, auction, bid_wei, min_out):
    """本番で送るのと同じ中身。"""
    h, join, token, pool = MARKETS[market]
    return "0x" + (S_TAKE + encode(["(address,address,address,address,uint256)", "uint256", "uint256"], [(h, join, token, pool, auction), bid_wei, min_out])).hex()


def override():
    slot = lambda x: "0x" + (x[2:].lower() if isinstance(x, str) else "%x" % x).rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {slot(i): slot(a) for i, a in enumerate((DRY_OWNER, HAI, WETH, SAFE_ENGINE, COIN_JOIN, HAI_POOL))}}}


def attempt(market, auction, gas_price, eth, tag):
    """払う量を変えて試し、いちばん残る行を返す。全部だめなら最後の理由の例外。"""
    best, err = None, None
    for bid in BIDS:
        tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": take_data(market, auction, bid * 10 ** 18, 1)}
        try:
            got = int(rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), tag, override()], 30), 16)
        except Exception as e:  # noqa: BLE001
            err = e
            if classify(e)[0] == "rpc_denied":
                break
            if best:                                  # 増やして返済できなくなったら、それより大きい額も同じ
                break
            continue
        if best and got <= best["wei"]:
            break                                     # 増やすとプールの値段が上がって減りはじめた
        best = {"wei": got, "bid": bid, "tx": tx}
    if best is None:
        raise err
    try:
        gas, guess = int(rpc("eth_estimateGas", [best["tx"], tag, override()], 30), 16), 0
    except Exception:  # noqa: BLE001
        gas, guess = GAS_FALLBACK, 1
    cost = gas * gas_price / 1e18 * eth + L1_FEE_USD
    usd = best["wei"] / 1e18 * eth
    return {"bid": best["bid"], "weth": round(best["wei"] / 1e18, 8), "wei": best["wei"], "gas": gas, "gas_guess": guess, "cost_usd": round(cost, 5), "net_usd": round(usd - cost, 4)}


def min_out(row, eth):
    """契約に渡す下限：ガス代の 1.5 倍と、試算の半分の大きい方（試算は超えない）。"""
    return max(1, min(row["wei"], max(row["wei"] // 2, int(1.5 * row["cost_usd"] / eth * 1e18) + 1)))


# ---------- 相手 ----------

def race_of(first_ok, block):
    """first_ok：試算が初めて黒字で通ったブロック。次のブロックに入れるとして、それより後に買われていれば先に出せていた。"""
    if first_ok is None or block <= first_ok:
        return "lost_race"
    return "won_race" if block > first_ok + 1 else "unknown"


def follow(state, res, lo, hi):
    """ほかの人の落札を読み、こちらの試算が先に黒字だったかを残す。"""
    logs = rpc("eth_getLogs", [{"address": [v[0] for v in MARKETS.values()], "topics": [T_BUY], "fromBlock": hex(lo), "toBlock": hex(hi)}], 30) or []
    names = {v[0]: m for m, v in MARKETS.items()}
    for lg in logs:
        b, key = int(lg["blockNumber"], 16), names.get(lg["address"].lower(), "?") + ":" + str(int(lg["topics"][1], 16))
        w = bytes.fromhex(lg["data"][2:])
        o = state["open"].get(key) or {}
        row = {"tx": lg["transactionHash"], "block": b, "lot": key, "hai": round(word(w, len(w) // 32 - 2) / 1e18, 2), "coll": round(word(w, len(w) // 32 - 1) / 1e18, 6),
               "first_ok": o.get("ok_since"), "our_net_usd": o.get("net_usd"), "race": race_of(o.get("ok_since"), b)}
        if row["race"] == "lost_race":
            fail(res, "race_lost")
        state["race_cum"][row["race"]] = state["race_cum"].get(row["race"], 0) + 1
        state["takes"] = state["takes"][-29:] + [row]
        if o:
            o["ok_since"] = None                  # 買われるとプールの値段が動く：次の黒字は新しい機会として数える


# ---------- 1 回 ----------

def _step(state, res):
    t0 = time.time()
    for k, v in (("takes", []), ("race_cum", {}), ("open", {})):
        state.setdefault(k, v)
    head = int(rpc("eth_blockNumber", []), 16)
    tag = hex(head)
    lo = state.setdefault("seen", head) + 1        # 最初の回は、ここから先を読むと決めるだけ
    if head - lo >= MAX_LOG_RANGE:                 # 長く止まっていた間は読まない（読まなかった数を残す）。12-27：両端を含めて 900 ブロックまで（901 だった）
        state["skipped_blocks"] = state.get("skipped_blocks", 0) + head - MAX_LOG_RANGE + 1 - lo
        lo = head - MAX_LOG_RANGE + 1
    if lo <= head:
        try:
            follow(state, res, lo, head)
            state["seen"] = max(head, state.get("seen", 0))
        except Exception as e:  # noqa: BLE001
            fail(res, "rpc_range", "logs:" + str(e)[:120])      # 相手の記録が読めなくても、機会の試算は続ける
    lots, eth = read_open(state, tag)
    live = {f"{m}:{i}": (m, i, amt) for m, i, amt in lots}
    for k in [k for k in state["open"] if k not in live]:
        state["last_closed"] = (state.get("last_closed") or [])[-4:] + [dict(state["open"].pop(k), lot=k, closed=head)]
    if not live:
        fail(res, "no_opportunity")
    gas_price = int(rpc("eth_gasPrice", []), 16) if live else 0
    for key, (m, i, amt) in live.items():
        o = state["open"].setdefault(key, {"from": head})
        if "counted" not in o:
            o["counted"] = 1
            res["opportunities"] += 1
        o["left"] = round(amt / 1e18, 4)
        try:
            row = attempt(m, i, gas_price, eth, tag)
        except Exception as e:  # noqa: BLE001
            kind, name = classify(e)
            o.update(why=name, ok_since=None)
            fail(res, kind, None if kind != "rpc_denied" else e)
            continue
        o.update({k: v for k, v in row.items() if k != "wei"}, why="ok", last=head)
        if row["net_usd"] < MIN_NET_USD:
            o["ok_since"] = None
            fail(res, "sim_negative" if row["net_usd"] <= 0 else "dust_skipped")
            continue
        if o.get("ok_since") is None:              # 続いている同じ機会は 1 回だけ数える
            o["ok_since"] = head
            res["positive"] += 1
            res["sim_positive_step"] += 1
            res["est_net_usd"] = round(res["est_net_usd"] + row["net_usd"], 4)
        if head - o.get("sent_at", -10 ** 9) >= RESEND_BLOCKS:
            o["sent_at"] = head
            res.setdefault("intents", []).append({"chain": CHAIN, "why": f"HAI の競売 {key} を {row['bid']} HAI で 純益 {row['net_usd']:.4f} ドル",
                                                  "data": take_data(m, i, row["bid"] * 10 ** 18, min_out(row, eth))})
    res.update(head=head, eth_usd=round(eth, 2), auctions=dict(state["counts"]), open=state["open"], race_cum=state["race_cum"], last_takes=state["takes"][-5:],
               last_closed=state.get("last_closed", []), skipped_blocks=state.get("skipped_blocks", 0), sec=round(time.time() - t0, 2))


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, "rpc_denied")
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res
