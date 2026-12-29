"""fb_keeper_fxusd_bid_eth：f(x) Protocol（fxUSD、Ethereum）の組み替え（rebalance）。担保を 2.5% 引きで受け取り、売って返す。元手なし・1 取引。paper。

作り手：earner-pc（2026-12-23）。実資金なし・送信なし・鍵なし。
fb_keeper_fxusd_eth（審査済み・12-23 19:04 にデプロイ済み）との違い：契約の中で、利益の一部をブロックの作り手に直接払う（BID_BPS）。探し方は同じ。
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
  4. 依頼には、作り手への払い（BID_BPS）を付ける。純益は、払った後に残る見込みで数える。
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
NAME = "fb_keeper_fxusd_bid_eth"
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
# 12-23 19:10：利益のうち minProfit を越えた分の何割を、ブロックの作り手に直接払うか（1 万分率）。まねた相手 2 件の取引の中身（debug_traceTransaction）：
#   0x2a9287fa… は 1.5708 ETH のうち 1.0563（67%）、0x2408c88a… は 0.5734 のうち 0.5513（96%）。
# 前は払えるのがガスのチップだけで、KMS の残高（0.0029 ETH）が天井＝並んだら必ず負けた。7 割なら 67% の相手に勝ち、3 割が残る。
BID_BPS = 7_000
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


TAKE_TYPES = ["address", "address", "uint256", "(address,address)[]", "uint256", "uint256"]
S_TAKE = sel("rebalance(address,address,uint256,(address,address)[],uint256,uint256)")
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


def take_data(v, usd, route, min_profit, bid=0):
    """本番で送るのと同じ calldata（探すときは min_profit 0・払い 0＝払う前の利益が返る）。"""
    return S_TAKE + encode(TAKE_TYPES, [VAULTS[v][1], VAULTS[v][2], usd * 10 ** 6, VAULTS[v][3][route], min_profit, bid])


def dry_override():
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {word(hex(i)): word(a) for i, a in enumerate((DRY_OWNER, MORPHO, BASE, USDC, WETH, UW5))}}}


def simulate(v, usd, route, block="latest", min_profit=0, bid=0):
    """本番と同じ取引を試す。→ owner に残る USDC（6 桁の整数。bid が 0 なら払う前の利益）"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + take_data(v, usd, route, min_profit, bid).hex(), "gas": hex(SIM_GAS)}
    r = rpc("eth_call", [tx, block, dry_override()], 30)
    if len(r) != 66:
        raise RpcError({"message": "override is not applied"})      # state override を知らない提供元は空を返す
    return int(r, 16)


def gas_of(v, usd, route):
    """→ (ガス, 目安なら 1)。見積もりが取り消しになった案は (None, 理由)＝頼んでも通らない。通信の失敗は目安の値（12-27）。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": "0x" + take_data(v, usd, route, 1, BID_BPS).hex()}
    try:
        return int(rpc("eth_estimateGas", [tx, "latest", dry_override()], 30), 16), 0
    except Exception as e:  # noqa: BLE001
        why = classify(e)
        return (GAS_GUESS, 1) if why[0].startswith("rpc_") else (None, why)


def eth_usd():
    p = int(rpc("eth_call", [{"to": UW5, "data": "0x" + S_SLOT0.hex()}, "latest"])[2:66], 16)
    p = 1e12 / (p / 2 ** 96) ** 2 if p else 0.0
    return p if 100 < p < 100_000 else 0.0


def min_profit_for(got, cost):
    """本番の下限（USDC の 6 桁、作り手に払った後に owner に残る額）：ガス代の 1.5 倍。届かないときは None（依頼を出さない）。
    前は「試算の半分」も下限に入れていたが、下限を越えた分からしか作り手に払えないので外した。ガス代は必ず上回る。"""
    floor = max(1, int(cost * 1.5) + 1)
    return None if got < floor else floor                       # 12-27：下限が受取を越える依頼は必ず取り消しになるので出さない


def kept_after_bid(got, mp):
    """作り手に払った後に owner に残る見込み（USDC の 6 桁）。"""
    return got - (got - mp) * BID_BPS // 10_000 if mp and got >= mp else got


def best_of(v, res):
    """開いている金庫で、額と売り道を並べて試す。→ [(残る USDC, 額, 道)]（多く残る順に、道ごとに 1 つ・2 つの道まで。ガスは道で違うので、どちらにするかは呼ぶ側がガスを引いて決める。12-27）か None"""
    def one(k):
        try:
            return simulate(v, *k), *k
        except Exception as e:  # noqa: BLE001
            return classify(e)
    rows = list(POOL.map(one, [(s, r) for s in SIZES for r in range(len(VAULTS[v][3]))]))
    good = [x for x in rows if len(x) == 3 and x[0] > 0]
    if good:
        good.sort(key=lambda x: (-x[0], x[1]))
        return [next(x for x in good if x[2] == r) for r in dict.fromkeys(x[2] for x in good)][:2]
    kinds = [x for x in rows if len(x) == 2]
    if kinds:
        fail(res, *next((k for k in kinds if not k[0].startswith("rpc_")), kinds[0]))
    return None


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
    opened, rows, state["open"] = [], [], state.get("open") or {}
    for v, r in enumerate(POOL.map(lambda v: _gate(v), range(len(VAULTS)))):
        kind, detail = r
        if kind == "no_opportunity":
            fail(res, kind)
        elif kind.startswith("rpc_"):
            fail(res, kind, f"{VAULTS[v][0]}:{detail}")
        else:
            opened.append(v)                                    # 開いている（黒字か、売ると足りないか）
    state["heads"] = (state.get("heads") or [])[-59:] + [head]
    if opened:
        usd, gas_price = eth_usd(), int(rpc("eth_gasPrice", []), 16)
        res["gwei"], res["eth_usd"] = round(gas_price / 1e9, 4), round(usd, 2)
        for v in opened:
            name = VAULTS[v][0]
            row = {"vault": name, "block": head}
            rows.append(row)
            new = name not in state["open"] or head - state["open"][name]["last"] > 5
            res["opportunities"] += int(new)
            b = best_of(v, res)
            if not b:
                row["result"] = "open_but_no_profit"
                continue
            if not usd:
                fail(res, "price_unreliable")
                continue
            best = bad = None
            for got, amt, route in b:
                gas, guess = gas_of(v, amt, route)
                if gas is None:
                    bad = guess
                    continue
                cost = gas * gas_price / 1e18 * usd * 1e6       # USDC の 6 桁
                mp = min_profit_for(got, cost)
                if best is None or (mp is not None, got - cost) > best[0]:
                    best = (mp is not None, got - cost), got, amt, route, gas, guess, cost, mp
            if best is None:
                fail(res, *bad)
                row["result"] = bad[1]
                continue
            _, got, amt, route, gas, guess, cost, mp = best
            kept = kept_after_bid(got, mp)
            net = (kept - cost) / 1e6                           # 作り手への払いとガスの後
            row.update({"usdc": round(got / 1e6, 2), "kept_usdc": round(kept / 1e6, 2), "bid_usdc": round((got - kept) / 1e6, 2), "pay": amt, "route": route, "gas": gas, "gas_guess": guess, "gas_usd": round(cost / 1e6, 3), "net_usd": round(net, 3), "result": "sim_ok"})
            if mp is None or net < MIN_NET_USD:                 # 12-27：下限（ガス代の 1.5 倍）に届かず依頼を出せない分は、黒字の実績に入れない
                fail(res, "sim_negative" if net <= 0 else "dust_skipped")
                row["result"] = "under_floor" if mp is None else "sim_ok"
                continue
            res["sim_positive_now"] += 1
            ep = state["open"][name] if not new else {"block": head}
            state["open"][name] = {**ep, "last": head}
            if new:                                             # 続いている同じ窓は 1 回だけ数える
                res["sim_positive_step"] += 1
                res["positive"] += 1
                res["est_net_usd"] = round(res["est_net_usd"] + net, 6)
            old = (state.get("asked") or {}).get(name)
            if not (old and t0 - old["t"] < RESEND_SEC and got < old["got"] * 1.2):
                state["asked"] = {**(state.get("asked") or {}), name: {"t": t0, "got": got}}
                res.setdefault("intents", []).append({"chain": CHAIN, "why": f"fxUSD の組み替え {name} 最大 {amt} USDC 純益 {net:.2f} ドル（作り手へ {(got - kept) / 1e6:.2f} 払った後）",
                                                      "data": "0x" + take_data(v, amt, route, mp, BID_BPS).hex()})
        state["seen"] = (state.get("seen") or [])[-19:] + rows
    # 12-27：依頼が出た回は、相手の記録を後に回して先に返す（送る係へ渡るのは回の終わり）。依頼が続くときも、間隔の 2 倍までには読む
    if t0 - state.get("study_t", 0) >= (STUDY_SEC * 2 if res.get("intents") else 0 if opened else STUDY_SEC):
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
RUNTIME = "0x608060405260043610610092575f3560e01c8063839006f211610057578063839006f2146101575780638da5cb5b14610176578063d8fbc83314610194578063ece7f30e146101b3578063fa461e33146101e0575f80fd5b806331f570721461009d5780633e413bee146100be5780633fc8cef3146100fa5780635001f3b51461011957806366fe1add14610138575f80fd5b3661009957005b5f80fd5b3480156100a8575f80fd5b506100bc6100b7366004610f99565b6101ff565b005b3480156100c9575f80fd5b506003546100dd906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b348015610105575f80fd5b506004546100dd906001600160a01b031681565b348015610124575f80fd5b506002546100dd906001600160a01b031681565b348015610143575f80fd5b506005546100dd906001600160a01b031681565b348015610162575f80fd5b506100bc610171366004610ff5565b61050b565b348015610181575f80fd5b505f546100dd906001600160a01b031681565b34801561019f575f80fd5b506001546100dd906001600160a01b031681565b3480156101be575f80fd5b506101d26101cd366004611017565b6105fe565b6040519081526020016100f1565b3480156101eb575f80fd5b506100bc6101fa3660046110c4565b610a88565b6001546001600160a01b03163314158061021c5750600654600114155b1561023a57604051630d84beff60e31b815260040160405180910390fd5b5f808061024984860186611181565b6040516370a0823160e01b815230600482015292955090935091505f906001600160a01b038416906370a0823190602401602060405180830381865afa158015610295573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102b9919061127e565b6002549091506102d2906001600160a01b031688610b2b565b600254600354604051631b9276c760e21b81526001600160a01b0387811660048301529182166024820152604481018a90525f6064820152911690636e49db1c906084015f604051808303815f87803b15801561032d575f80fd5b505af115801561033f573d5f803e3d5ffd5b505060025461035a92506001600160a01b031690505f610b2b565b6040516370a0823160e01b81523060048201525f9082906001600160a01b038616906370a0823190602401602060405180830381865afa1580156103a0573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103c4919061127e565b6103ce91906112a9565b9050805f036103f05760405163b5c74a2760e01b815260040160405180910390fd5b835f5b845181101561044c57610420858281518110610411576104116112c2565b60200260200101518385610b60565b9250848181518110610434576104346112c2565b602090810291909101810151015191506001016103f3565b506003546040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa158015610493573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104b7919061127e565b9050898110156104e95760405163ba0e3cc360e01b815260048101829052602481018b90526044015b60405180910390fd5b6001546104ff906001600160a01b03168b610b2b565b50505050505050505050565b5f546001600160a01b03163314610535576040516330cd747160e01b815260040160405180910390fd5b5f546040516370a0823160e01b81523060048201526105fb91839163a9059cbb916001600160a01b0390811691908416906370a0823190602401602060405180830381865afa15801561058a573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105ae919061127e565b6040516001600160a01b03909216602483015260448201526064015b6040516020818303038152906040529060e01b6020820180516001600160e01b038381831617835250505050610eaa565b50565b5f80546001600160a01b03163314610629576040516330cd747160e01b815260040160405180910390fd5b6006541561064a57604051633ef3337560e01b815260040160405180910390fd5b8315806106575750600384115b806106a957506003546001600160a01b031685856106766001826112a9565b818110610685576106856112c2565b905060400201602001602081019061069d9190610ff5565b6001600160a01b031614155b806106c157506003546001600160a01b038881169116145b156106df5760405163c4c321d160e01b815260040160405180910390fd5b6126ac82111561070257604051632121f3dd60e01b815260040160405180910390fd5b60016006556003546040516370a0823160e01b81523060048201525f916001600160a01b0316906370a0823190602401602060405180830381865afa15801561074d573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610771919061127e565b6001546003546040519293506001600160a01b039182169263e0232b4292909116908a906107a9908e908e908d908d906020016112d6565b6040516020818303038152906040526040518463ffffffff1660e01b81526004016107d693929190611374565b5f604051808303815f87803b1580156107ed575f80fd5b505af11580156107ff573d5f803e3d5ffd5b50506003546040516370a0823160e01b81523060048201525f93506001600160a01b0390911691506370a0823190602401602060405180830381865afa15801561084b573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061086f919061127e565b905081811161087e575f610888565b61088882826112a9565b9250848310156108b55760405163c7cdcdad60e01b815260048101849052602481018690526044016104e0565b5f612710856108c488876112a9565b6108ce91906113bc565b6108d891906113d3565b90505f81156109f557604080518082019091526005546001600160a01b0390811682526004548116602083015260035461091492911684610b60565b60048054604051632e1a7d4d60e01b81529293506001600160a01b031691632e1a7d4d916109489185910190815260200190565b5f604051808303815f87803b15801561095f575f80fd5b505af1158015610971573d5f803e3d5ffd5b50506040515f925041915083908381818185875af1925050503d805f81146109b4576040519150601f19603f3d011682016040523d82523d5f602084013e6109b9565b606091505b50509050806109db57604051632121f3dd60e01b815260040160405180910390fd5b6109e583876112a9565b95506109f183856112a9565b9350505b5f6006558215610a35576003545f546040516001600160a01b03918216602482015260448101869052610a3592919091169063a9059cbb906064016105ca565b60408051868152602081018390526001600160a01b038e16917f3645b7cfbb41ac8e6dcc3c4877ede2c60b467a0374b7a7fc7563f0a09580999e910160405180910390a250505050979650505050505050565b6007546001600160a01b031633141580610aa55750600654600114155b15610ac357604051630d84beff60e31b815260040160405180910390fd5b5f808513610ad15783610ad3565b845b90505f8113610af557604051630d84beff60e31b815260040160405180910390fd5b60085460405133602482015260448101839052610b24916001600160a01b03169063a9059cbb906064016105ca565b5050505050565b6003546040516001600160a01b03848116602483015260448201849052610b5c92169063095ea7b3906064016105ca565b5050565b5f811580610b835750826001600160a01b031684602001516001600160a01b0316145b15610ba15760405163c4c321d160e01b815260040160405180910390fd5b6040516370a0823160e01b81523060048201525f9083906001600160a01b038616906370a0823190602401602060405180830381865afa158015610be7573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c0b919061127e565b610c1591906112a9565b60208601516040516370a0823160e01b81523060048201529192505f916001600160a01b03909116906370a0823190602401602060405180830381865afa158015610c62573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610c86919061127e565b60208701518751600780546001600160a01b03199081166001600160a01b03938416908117909255600880548b851692168217905593945091169091109063128acb0830838881610ceb5773fffd8963efd1fc6a506488495d951d5263988d25610cf2565b6401000276a45b60405160e086901b6001600160e01b03191681526001600160a01b03948516600482015292151560248401526044830191909152909116606482015260a060848201525f60a482015260c40160408051808303815f875af1158015610d59573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610d7d91906113f2565b5050600780546001600160a01b03199081169091556008805490911690556040516370a0823160e01b81523060048201525f906001600160a01b038816906370a0823190602401602060405180830381865afa158015610ddf573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e03919061127e565b9050838114610e285760405163214876d360e11b8152600481018290526024016104e0565b60208801516040516370a0823160e01b815230600482015284916001600160a01b0316906370a0823190602401602060405180830381865afa158015610e70573d5f803e3d5ffd5b505050506040513d601f19601f82011682018060405250810190610e94919061127e565b610e9e91906112a9565b98975050505050505050565b5f80836001600160a01b031683604051610ec49190611414565b5f604051808303815f865af19150503d805f8114610efd576040519150601f19603f3d011682016040523d82523d5f602084013e610f02565b606091505b5091509150811580610f305750805115801590610f30575080806020019051810190610f2e919061142f565b155b15610f4e57604051631fa04fcd60e11b815260040160405180910390fd5b50505050565b5f8083601f840112610f64575f80fd5b50813567ffffffffffffffff811115610f7b575f80fd5b602083019150836020828501011115610f92575f80fd5b9250929050565b5f805f60408486031215610fab575f80fd5b83359250602084013567ffffffffffffffff811115610fc8575f80fd5b610fd486828701610f54565b9497909650939450505050565b6001600160a01b03811681146105fb575f80fd5b5f60208284031215611005575f80fd5b813561101081610fe1565b9392505050565b5f805f805f805f60c0888a03121561102d575f80fd5b873561103881610fe1565b9650602088013561104881610fe1565b955060408801359450606088013567ffffffffffffffff8082111561106b575f80fd5b818a0191508a601f83011261107e575f80fd5b81358181111561108c575f80fd5b8b60208260061b85010111156110a0575f80fd5b989b979a50959860209190910197966080820135965060a090910135945092505050565b5f805f80606085870312156110d7575f80fd5b8435935060208501359250604085013567ffffffffffffffff8111156110fb575f80fd5b61110787828801610f54565b95989497509550505050565b634e487b7160e01b5f52604160045260245ffd5b6040805190810167ffffffffffffffff8111828210171561114a5761114a611113565b60405290565b604051601f8201601f1916810167ffffffffffffffff8111828210171561117957611179611113565b604052919050565b5f805f60608486031215611193575f80fd5b833561119e81610fe1565b92506020848101356111af81610fe1565b925060408581013567ffffffffffffffff808211156111cc575f80fd5b818801915088601f8301126111df575f80fd5b8135818111156111f1576111f1611113565b6111ff858260051b01611150565b818152858101925060069190911b83018501908a82111561121e575f80fd5b928501925b8184101561126e5784848c031215611239575f80fd5b611241611127565b843561124c81610fe1565b81528487013561125b81610fe1565b8188015283529284019291850191611223565b8096505050505050509250925092565b5f6020828403121561128e575f80fd5b5051919050565b634e487b7160e01b5f52601160045260245ffd5b818103818111156112bc576112bc611295565b92915050565b634e487b7160e01b5f52603260045260245ffd5b5f6060820160018060a01b03808816845260208188166020860152604060606040870152838785526080870190508894505f5b8881101561134357853561131c81610fe1565b851682528584013561132d81610fe1565b8516828501529482019490820190600101611309565b509a9950505050505050505050565b5f5b8381101561136c578181015183820152602001611354565b50505f910152565b60018060a01b0384168152826020820152606060408201525f82518060608401526113a6816080850160208701611352565b601f01601f191691909101608001949350505050565b80820281158282048414176112bc576112bc611295565b5f826113ed57634e487b7160e01b5f52601260045260245ffd5b500490565b5f8060408385031215611403575f80fd5b505080516020909101519092909150565b5f8251611425818460208701611352565b9190910192915050565b5f6020828403121561143f575f80fd5b81518015158114611010575f80fdfea26469706673582212208d41c23f75f04cf862af19279809358b37cc8bdea1be9b732c423161c637af6964736f6c63430008180033"
