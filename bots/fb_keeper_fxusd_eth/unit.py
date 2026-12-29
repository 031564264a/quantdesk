"""fb_keeper_fxusd_eth：f(x) Protocol（fxUSD、Ethereum）の組み替え（rebalance）。担保を 2.5% 引きで受け取り、売って返す。元手なし・1 取引。paper。

作り手：earner-pc（2026-12-23）。実資金なし・送信なし・鍵なし。
しくみ：借入比率が 88% を超えた位置は、誰でも FxUSDBasePool.rebalance(pool, tokenIn, maxAmount, minOut) で USDC を払い、担保（wstETH・WBTC）を 2.5% 引きで受け取れる。
まねた相手：0xb7c854ed55a7bf36de3217aff276a54d6812dd20（契約 0xfa653acca123c3d4af1f5f24daf8cf57de963beb）
  0x2a9287faf6291073793b6b15019e6333a88179328cb5ac59423f18a9dfec7be3（ブロック 26560825、156,037 fxUSD を返し、残り +0.4873 ETH）
  0x8478ca7f1a5e4d4dfeaee8c0260cc888d1e42fab の 0x2408c88a867580d1f4269d9f936063019584bbeaf57182fab7d170139407b6be（ブロック 26559845、29,438 fxUSD、+0.0201 ETH）
  くわしくは notes/earners/2026-12-23-ethereum-fxusd-rebalance.md（12-05 に 41 件）。
正直な限界：値下がりの日だけ開く。41 件の多くは開いたのと同じブロックで取られ、次のブロックまで黒字が残ったのは 39 回中 6 回（最長 3 ブロック）。
  そのうちガスが今の上限（2 gwei・1 回 5 ドル）に収まるのは 2 回（26558448 の WBTC が +487.46、26559845〜847 の wstETH が +455.88・+157.34・+203.35 USDC。
  基本料金 0.51〜1.75 gwei）。残りの 4 つの窓は 14〜31 gwei で、上限を超えて送れない。
やること：
  1. 金庫ごとに、本番と同じ取引（live/Contract.sol）を大きい額で 1 回ずつ試算する。開いていなければ rebalance は担保 0 のまま成功で返り、契約の NothingReceived で取り消される＝静かなときは eth_call 2 回。
  2. 開いていれば、額と売り道を変えて並べて試し、いちばん残るものを依頼に出す。払う額が多すぎても、使われるのは要る分だけ。
  3. Rebalance のログから、だれが取ったか、先に試算でプラスを出していたか（won / lost / unknown）を残す。
割り込みはしない。未確定の取引は見ない。自己完結。
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from Crypto.Hash import keccak
from eth_abi import encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_keeper_fxusd_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"
BASE = "0x65c9a641afceb9c0e6034e558a319488fa0fa3be"            # FxUSDBasePool（rebalance の入口）
MANAGER = "0x250893ca4ba5d05626c785e8da758026928fcd24"         # PoolManager（Rebalance のログを出す）
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
WSTETH = "0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0"
WBTC = "0x2260fac5e5542a773aa44fbcfedf7c193bc2c599"
UW5 = "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640"             # Uniswap v3 USDC/WETH 0.05%（ETH の値段にも使う）
UW30 = "0x8ad599c3a0ff1de082011efddc58f1908eb6e6d8"
W1 = "0x109830a1aaad605bbf02a9dfa7b0b92ec2fb7daa"              # wstETH/WETH 0.01%
# 金庫：（名前, 金庫, 担保, [売り道]）。どれも Uniswap v3 のプール直
VAULTS = [
    ("wstETH", "0x6ecfa38fee8a5277b91efda204c235814f0122e8", WSTETH, [[(W1, WETH), (UW5, USDC)], [(W1, WETH), (UW30, USDC)]]),
    ("WBTC", "0xab709e26fa6b0a30c119d8c55b887ded24952473", WBTC,
     [[("0x4585fe77225b41b697c938b018e2ac67ac5a20c0", WETH), (UW5, USDC)], [("0xcbcdf9626bc03e24f779434178a73a0b4bad62ed", WETH), (UW5, USDC)],
      [("0x99ac8ca7087fa4a2a1fb6357269965a2014abc35", USDC)]]),
]
SIZES = [3_000, 10_000, 30_000, 60_000, 120_000, 210_000]       # 払う USDC の上限（要る分だけ使われる）
GATE = 210_000
DRY_ADDR = "0x00000000000000000000000000000000000fb1d8"        # 仮の置き場所（契約は未デプロイ）
DRY_OWNER = "0x00000000000000000000000000000000000fb0e2"       # 仮の owner（eth_call の from に使うだけ）

MIN_NET_USD = 0.5
SIM_GAS = 8_000_000
GAS_GUESS = 1_250_000                                          # 12-05 の 2 点の eth_estimateGas は 1,191,673・1,234,997
RESEND_SEC = 60
STUDY_SEC = 120
LOG_CHUNK = 900

SESSION = requests.Session()
POOL = ThreadPoolExecutor(max_workers=6)


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return kec(sig.encode())[:4]


S_TAKE = sel("rebalance(address,address,uint256,(address,address)[],uint256)")
S_SLOT0 = sel("slot0()")
T_REB = "0x" + kec(b"Rebalance(address,uint256,uint256,uint256)").hex()
REVERT_KIND = {
    "0x" + sel("NothingReceived()").hex(): ("no_opportunity", "closed"),      # 開いていない：rebalance が担保 0 で返る（12-05 の前後のブロックと 12-23 の最新）
    "0x" + sel("SwapShort(uint256,uint256)").hex(): ("sim_negative", "SwapShort"),
    "0x" + sel("NotEnoughProfit(uint256,uint256)").hex(): ("sim_negative", "NotEnoughProfit"),
    "0x" + sel("NotAllSold(uint256)").hex(): ("sim_revert_route", "NotAllSold"),
}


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


def classify(e):
    """失敗 → (理由コード, 細かい名前)。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERT_KIND:
        return REVERT_KIND[d[:10]]
    m = str(e).lower()
    if "revert" in m or d:
        return "sim_revert_protocol", d[:10] if len(d) >= 10 else "revert_no_data"
    if "range" in m or "too many results" in m:
        return "rpc_range", m[:80]
    if "beyond" in m or "not found" in m:
        return "rpc_lag", m[:80]
    return "rpc_denied", m[:80]


def fail(res, kind, detail=None):
    res["fail_kind"][kind] = res["fail_kind"].get(kind, 0) + 1
    if kind.startswith("rpc_"):
        res["errors"] += 1
    if detail:
        res["error_detail"] = (res.get("error_detail") or [])[-5:] + [str(detail)[:160]]


def take_data(v, usd, route, min_profit):
    """本番で送るのと同じ calldata。"""
    return S_TAKE + encode(["address", "address", "uint256", "(address,address)[]", "uint256"], [VAULTS[v][1], VAULTS[v][2], usd * 10 ** 6, VAULTS[v][3][route], min_profit])


def dry_override():
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {word(hex(i)): word(a) for i, a in enumerate((DRY_OWNER, MORPHO, BASE, USDC))}}}


def simulate(v, usd, route, block="latest"):
    """本番と同じ取引を試す。→ 残る USDC（6 桁の整数）"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + take_data(v, usd, route, 0).hex(), "gas": hex(SIM_GAS)}
    r = rpc("eth_call", [tx, block, dry_override()], 30)
    if len(r) != 66:
        raise RpcError({"message": "override is not applied"})      # state override を知らない提供元は空を返す
    return int(r, 16)


def gas_of(v, usd, route):
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + take_data(v, usd, route, 0).hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", dry_override()], 30), 16), 0
    except Exception:  # noqa: BLE001
        return GAS_GUESS, 1


def eth_usd():
    p = int(rpc("eth_call", [{"to": UW5, "data": "0x" + S_SLOT0.hex()}, "latest"])[2:66], 16)
    p = 1e12 / (p / 2 ** 96) ** 2 if p else 0.0
    return p if 100 < p < 100_000 else 0.0


def min_profit_for(got, cost):
    """本番の下限（USDC の 6 桁）：試算の半分と、ガス代の 1.5 倍の大きい方。届かないときは None（依頼を出さない）。"""
    return None if got < cost * 1.5 else max(1, int(got // 2), int(cost * 1.5))


def best_of(v, res):
    """開いている金庫で、額と売り道を並べて試す。→ [(残る USDC, 額, 道)]：売る段の数ごとに、いちばん残るもの（多くて 2 つ）"""
    def one(k):
        try:
            return simulate(v, *k), *k
        except Exception as e:  # noqa: BLE001
            return classify(e)
    rows = list(POOL.map(one, [(s, r) for s in SIZES for r in range(len(VAULTS[v][3]))]))
    good = [x for x in rows if len(x) == 3 and x[0] > 0]
    if good:
        best = {}                                               # 12-27：段の数が違えばガスも違うので、ここでは 1 つに絞らず、ガスを引いてから比べる
        for x in sorted(good, key=lambda x: (-x[0], x[1])):
            best.setdefault(len(VAULTS[v][3][x[2]]), x)
        return list(best.values())[:2]
    kinds = [x for x in rows if len(x) == 2]
    if kinds:
        fail(res, *next((k for k in kinds if not k[0].startswith("rpc_")), kinds[0]))
    return []


def study(state, head, res):
    """だれがいつ取ったか。先に試算でプラスを出していた → won_race、見ていたのに見えないうちに取られた → lost_race、見ていなかった → unknown。"""
    cum = state.setdefault("race_cum", {"won_race": 0, "lost_race": 0, "unknown": 0})
    lo = state.setdefault("fwd", max(0, head - LOG_CHUNK))
    to = min(head, lo + LOG_CHUNK - 1)
    if lo > to:
        return
    logs = rpc("eth_getLogs", [{"address": MANAGER, "topics": [T_REB], "fromBlock": hex(lo), "toBlock": hex(to)}], 30) or []
    state["fwd"] = to + 1
    for lg in logs:
        blk, vault = int(lg["blockNumber"], 16), "0x" + lg["topics"][1][-40:].lower()
        name = next((x[0] for x in VAULTS if x[1] == vault), vault)
        op = (state.get("open") or {}).get(name)
        k = "won_race" if op and op["block"] < blk <= op["last"] + 3 else "lost_race" if any(blk - 6 <= h < blk for h in state.get("heads") or []) else "unknown"
        cum[k] += 1
        if k == "lost_race":
            fail(res, "race_lost")
        d = lg["data"][2:]
        state["takes"] = (state.get("takes") or [])[-19:] + [{"vault": name, "block": blk, "index": int(lg["transactionIndex"], 16), "tx": lg["transactionHash"],
                                                              "debt": round(int(d[64:128], 16) / 1e18, 1), "race": k, "opened": op["block"] if op and k == "won_race" else None}]


def _step(state, res):
    t0 = time.time()
    res["sim_positive_now"] = 0
    head = int(rpc("eth_blockNumber", []), 16)
    opened, unsure, rows, state["open"] = [], [], [], state.get("open") or {}
    for v, r in enumerate(POOL.map(lambda v: _gate(v), range(len(VAULTS)))):
        kind, detail = r
        if kind == "no_opportunity":
            fail(res, kind)
        elif kind.startswith("rpc_"):
            fail(res, kind, f"{VAULTS[v][0]}:{detail}")
        elif kind == "sim_revert_protocol":
            unsure.append(v)                                    # 12-27：知らない断り方。額と道を変えて試すが、通るものが見つかるまで開いているとは数えない
        else:
            opened.append(v)                                    # 開いている（黒字か、売ると足りないか）
    state["heads"] = (state.get("heads") or [])[-59:] + [head]
    if opened or unsure:
        usd, gas_price = eth_usd(), int(rpc("eth_gasPrice", []), 16)
        res["gwei"], res["eth_usd"] = round(gas_price / 1e9, 4), round(usd, 2)
        for v in opened + unsure:
            name, best = VAULTS[v][0], best_of(v, res)
            if v in unsure:
                if not best:
                    continue
                opened.append(v)
            row = {"vault": name, "block": head}
            rows.append(row)
            new = name not in state["open"] or head - state["open"][name]["last"] > 5
            res["opportunities"] += int(new)
            if not best:
                row["result"] = "open_but_no_profit"
                continue
            if not usd:
                fail(res, "price_unreliable")
                continue
            cost_of = lambda gas: gas * gas_price / 1e18 * usd * 1e6      # noqa: E731  USDC の 6 桁
            (got, amt, route), (gas, guess) = max(zip(best, POOL.map(lambda b: gas_of(v, *b[1:]), best)), key=lambda x: x[0][0] - cost_of(x[1][0]))
            cost = cost_of(gas)
            net = (got - cost) / 1e6
            row.update({"usdc": round(got / 1e6, 2), "pay": amt, "route": route, "gas": gas, "gas_guess": guess, "gas_usd": round(cost / 1e6, 3), "net_usd": round(net, 3), "result": "sim_ok"})
            if net < MIN_NET_USD:
                fail(res, "sim_negative" if net <= 0 else "dust_skipped")
                continue
            res["sim_positive_now"] += 1
            ep = state["open"][name] if not new else {"block": head}
            state["open"][name] = {**ep, "last": head}
            if new:                                             # 続いている同じ窓は 1 回だけ数える
                res["sim_positive_step"] += 1
                res["positive"] += 1
                res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
            mp, old = min_profit_for(got, cost), (state.get("asked") or {}).get(name)
            if mp and not (old and t0 - old["t"] < RESEND_SEC and got < old["got"] * 1.2):
                state["asked"] = {**(state.get("asked") or {}), name: {"t": t0, "got": got}}
                res.setdefault("intents", []).append({"chain": CHAIN, "why": f"fxUSD の組み替え {name} 最大 {amt} USDC 純益 {net:.2f} ドル",
                                                      "data": "0x" + take_data(v, amt, route, mp).hex()})
        state["seen"] = (state.get("seen") or [])[-19:] + rows
    if opened or t0 - state.get("study_t", 0) >= STUDY_SEC:
        state["study_t"] = t0
        try:
            study(state, head, res)
        except Exception as e:  # noqa: BLE001
            fail(res, classify(e)[0], "logs:" + str(e)[:120])
    res.update({"head": head, "open_now": [VAULTS[v][0] for v in opened], "candidates": rows, "seen": (state.get("seen") or [])[-5:],
                "race_cum": state.get("race_cum"), "last_takes": (state.get("takes") or [])[-5:], "sec": round(time.time() - t0, 2)})


def _gate(v):
    try:
        simulate(v, GATE, 0)
        return "open", ""
    except Exception as e:  # noqa: BLE001
        return classify(e)


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        kind, name = classify(e)
        if not kind.startswith("rpc_"):
            res["errors"] += 1
        fail(res, kind, name)
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# FxRebalancer の実行後のコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。テストがソースと一致することを確かめる）
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610085575f3560e01c8063839006f211610058578063839006f2146101025780638da5cb5b14610115578063d8fbc83314610127578063fa461e331461013a575f80fd5b806331f57072146100895780633e413bee1461009e5780635001f3b5146100ce5780636540c484146100e1575b5f80fd5b61009c610097366004610d86565b61014d565b005b6003546100b1906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6002546100b1906001600160a01b031681565b6100f46100ef366004610de2565b610459565b6040519081526020016100c5565b61009c610110366004610e87565b6107af565b5f546100b1906001600160a01b031681565b6001546100b1906001600160a01b031681565b61009c610148366004610ea9565b610875565b6001546001600160a01b03163314158061016a5750600454600114155b1561018857604051630d84beff60e31b815260040160405180910390fd5b5f808061019784860186610f66565b6040516370a0823160e01b815230600482015292955090935091505f906001600160a01b038416906370a0823190602401602060405180830381865afa1580156101e3573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102079190611063565b600254909150610220906001600160a01b031688610918565b600254600354604051631b9276c760e21b81526001600160a01b0387811660048301529182166024820152604481018a90525f6064820152911690636e49db1c906084015f604051808303815f87803b15801561027b575f80fd5b505af115801561028d573d5f803e3d5ffd5b50506002546102a892506001600160a01b031690505f610918565b6040516370a0823160e01b81523060048201525f9082906001600160a01b038616906370a0823190602401602060405180830381865afa1580156102ee573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103129190611063565b61031c919061107a565b9050805f0361033e5760405163b5c74a2760e01b815260040160405180910390fd5b835f5b845181101561039a5761036e85828151811061035f5761035f61109f565b6020026020010151838561094d565b92508481815181106103825761038261109f565b60209081029190910181015101519150600101610341565b506003546040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa1580156103e1573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104059190611063565b9050898110156104375760405163ba0e3cc360e01b815260048101829052602481018b90526044015b60405180910390fd5b60015461044d906001600160a01b03168b610918565b50505050505050505050565b5f80546001600160a01b03163314610484576040516330cd747160e01b815260040160405180910390fd5b600454156104a557604051633ef3337560e01b815260040160405180910390fd5b8215806104b25750600383115b8061050457506003546001600160a01b031684846104d160018261107a565b8181106104e0576104e061109f565b90506040020160200160208101906104f89190610e87565b6001600160a01b031614155b8061051c57506003546001600160a01b038781169116145b1561053a5760405163c4c321d160e01b815260040160405180910390fd5b600160049081556003546040516370a0823160e01b815230928101929092525f916001600160a01b03909116906370a0823190602401602060405180830381865afa15801561058b573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105af9190611063565b6001546003546040519293506001600160a01b039182169263e0232b42929091169089906105e7908d908d908c908c906020016110b3565b6040516020818303038152906040526040518463ffffffff1660e01b815260040161061493929190611151565b5f604051808303815f87803b15801561062b575f80fd5b505af115801561063d573d5f803e3d5ffd5b50506003546040516370a0823160e01b81523060048201525f93506001600160a01b0390911691506370a0823190602401602060405180830381865afa158015610689573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906106ad9190611063565b90508181116106bc575f6106c6565b6106c6828261107a565b9250838310156106f35760405163c7cdcdad60e01b8152600481018490526024810185905260440161042e565b5f6004558015610760576003545f546040516001600160a01b0391821660248201526044810184905261076092919091169063a9059cbb906064015b6040516020818303038152906040529060e01b6020820180516001600160e01b038381831617835250505050610c97565b886001600160a01b03167f1427d1942829759938581ce754fd0f7f116bfb7a4b77f80f0cb32cd62c2138c78460405161079b91815260200190565b60405180910390a250509695505050505050565b5f546001600160a01b031633146107d9576040516330cd747160e01b815260040160405180910390fd5b5f546040516370a0823160e01b815230600482015261087291839163a9059cbb916001600160a01b0390811691908416906370a0823190602401602060405180830381865afa15801561082e573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906108529190611063565b6040516001600160a01b039092166024830152604482015260640161072f565b50565b6005546001600160a01b0316331415806108925750600454600114155b156108b057604051630d84beff60e31b815260040160405180910390fd5b5f8085136108be57836108c0565b845b90505f81136108e257604051630d84beff60e31b815260040160405180910390fd5b60065460405133602482015260448101839052610911916001600160a01b03169063a9059cbb9060640161072f565b5050505050565b6003546040516001600160a01b0384811660248301526044820184905261094992169063095ea7b39060640161072f565b5050565b5f8115806109705750826001600160a01b031684602001516001600160a01b0316145b1561098e5760405163c4c321d160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f9083906001600160a01b038616906370a0823190602401602060405180830381865afa1580156109d4573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906109f89190611063565b610a02919061107a565b60208601516040516370a0823160e01b81523060048201529192505f916001600160a01b03909116906370a0823190602401602060405180830381865afa158015610a4f573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610a739190611063565b60208701518751600580546001600160a01b03199081166001600160a01b03938416908117909255600680548b851692168217905593945091169091109063128acb0830838881610ad85773fffd8963efd1fc6a506488495d951d5263988d25610adf565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610b46573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610b6a9190611199565b5050600580546001600160a01b03199081169091556006805490911690556040516370a0823160e01b81523060048201525f906001600160a01b038816906370a0823190602401602060405180830381865afa158015610bcc573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610bf09190611063565b9050838114610c155760405163214876d360e11b81526004810182905260240161042e565b60208801516040516370a0823160e01b815230600482015284916001600160a01b0316906370a0823190602401602060405180830381865afa158015610c5d573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c819190611063565b610c8b919061107a565b98975050505050505050565b5f80836001600160a01b031683604051610cb191906111bb565b5f604051808303815f865af19150503d805f8114610cea576040519150601f19603f3d011682016040523d82523d5f602084013e610cef565b606091505b5091509150811580610d1d5750805115801590610d1d575080806020019051810190610d1b91906111d6565b155b15610d3b57604051631fa04fcd60e11b815260040160405180910390fd5b50505050565b5f8083601f840112610d51575f80fd5b50813567ffffffffffffffff811115610d68575f80fd5b602083019150836020828501011115610d7f575f80fd5b9250929050565b5f805f60408486031215610d98575f80fd5b83359250602084013567ffffffffffffffff811115610db5575f80fd5b610dc186828701610d41565b9497909650939450505050565b6001600160a01b0381168114610872575f80fd5b5f805f805f8060a08789031215610df7575f80fd5b8635610e0281610dce565b95506020870135610e1281610dce565b945060408701359350606087013567ffffffffffffffff80821115610e35575f80fd5b818901915089601f830112610e48575f80fd5b813581811115610e56575f80fd5b8a60208260061b8501011115610e6a575f80fd5b602083019550809450505050608087013590509295509295509295565b5f60208284031215610e97575f80fd5b8135610ea281610dce565b9392505050565b5f805f8060608587031215610ebc575f80fd5b8435935060208501359250604085013567ffffffffffffffff811115610ee0575f80fd5b610eec87828801610d41565b95989497509550505050565b634e487b7160e01b5f52604160045260245ffd5b6040805190810167ffffffffffffffff81118282101715610f2f57610f2f610ef8565b60405290565b604051601f8201601f1916810167ffffffffffffffff81118282101715610f5e57610f5e610ef8565b604052919050565b5f805f60608486031215610f78575f80fd5b8335610f8381610dce565b9250602084810135610f9481610dce565b925060408581013567ffffffffffffffff80821115610fb1575f80fd5b818801915088601f830112610fc4575f80fd5b813581811115610fd657610fd6610ef8565b610fe4858260051b01610f35565b818152858101925060069190911b83018501908a821115611003575f80fd5b928501925b818410156110535784848c03121561101e575f80fd5b611026610f0c565b843561103181610dce565b81528487013561104081610dce565b8188015283529284019291850191611008565b8096505050505050509250925092565b5f60208284031215611073575f80fd5b5051919050565b8181038181111561109957634e487b7160e01b5f52601160045260245ffd5b92915050565b634e487b7160e01b5f52603260045260245ffd5b5f6060820160018060a01b03808816845260208188166020860152604060606040870152838785526080870190508894505f5b888110156111205785356110f981610dce565b851682528584013561110a81610dce565b85168285015294820194908201906001016110e6565b509a9950505050505050505050565b5f5b83811015611149578181015183820152602001611131565b50505f910152565b60018060a01b0384168152826020820152606060408201525f825180606084015261118381608085016020870161112f565b601f01601f191691909101608001949350505050565b5f80604083850312156111aa575f80fd5b505080516020909101519092909150565b5f82516111cc81846020870161112f565b9190910192915050565b5f602082840312156111e6575f80fd5b81518015158114610ea2575f80fdfea26469706673582212209e96d9b8090bc630556e3693055a17e5ddf790819f092f4339d08e048e71507764736f6c63430008180033"
