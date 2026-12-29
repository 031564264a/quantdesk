"""fb_keeper_usdn_eth：Ethereum の USDN（SmarDex）で、割れた建玉を清算すると呼んだ人に出る wstETH の報酬を試算する単位。paper だけ。

作り手：earner（2026-12-23）。この単位は鍵を持たず、送信しない。
まねた相手（notes/earners/2026-12-23-ethereum-usdn-liquidate.md。本体 0x656cb8c6…、関数 liquidate(bytes)＝0x1721539b）：
  0x7cb812e80a1c9ece5abb40fbf963a26003e8fbfa（契約 0x4b732061846242398ab9497f31f914dd660ea142、45 日で 20 件あまり）
    0x70314d54d6c05215c41ead81d147c76c0efc8ae73c40e2a384247b5e4c086cf7
  0x1687aadba64e9158b271597c840848acbee05542（契約なし、Pyth を直接）
    0x8d355fb0376059c05673df7f1f5ca3f293169ef1468a69a7b5ed46e7c13e4ff6（+0.0182 ETH、11 ブロック＝約 2 分 残っていた）
手口：元手なし。清算 → 報酬の wstETH を同じ取引で WETH に売る → owner へ。下限に届かなければ取り消し（contracts/Contract.sol）。
**試算の値段は本物ではない**：清算には Pyth の署名つきの更新データが要るが、その公開 API はこの単位の接続先として許可されていない。
  そこで eth_call の中だけ、Pyth の契約を身代わり（contracts/FakePyth.sol）に差し替え、Uniswap v3 の WETH/USDC の値段を返させる。
  本体・報酬の計算・売り場・ガスは本物。だから数えるのは「更新データさえあれば、いつ・いくら取れたか」。依頼（intents）は出さない。live/ も付けない。
確かめたこと（2026-12-23、公開 RPC。相手の取引の 1 ブロック前の状態）：
  26460820 は試算 0.0136〜0.0263 ETH（値段を 0〜1% 下げたとき）、実際の報酬は 0.01635 wstETH＝約 0.0205 ETH。26373016 は 0.0039〜0.0065、実際は約 0.0059。
割り込みはしない。自己完結。
"""
import json
import time

import requests
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_keeper_usdn_eth"
CHAIN = "ethereum"
RELAY = "http://127.0.0.1:8545/paper/ethereum"

USDN = "0x656cb8c6d154aad29d8771384089be5b5141f01a"
WSTETH = "0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
ROUTER = "0x68b3465833fb72a70ecdf485e0e4c7bd8665fc45"            # Uniswap SwapRouter02
PYTH = "0x4305fb66699c3b2702d4d05cf36551390a4c69c6"              # 値段の読み取り 0xc1459fcf… の getPyth()
PRICE_POOL = "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640"        # Uniswap v3 USDC/WETH 0.05%
MULTICALL3 = "0xca11bde05977b3631167028862be2a173976ca11"
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"
DRY_ADDR = "0x00000000000000000000000000000000000fb0e2"

S_AGG = bytes.fromhex("82ad56cb")          # aggregate3((address,bool,bytes)[])
S_TOP = bytes.fromhex("9cb752cd")          # getHighestPopulatedTick()
S_TICK_PRICE = bytes.fromhex("81ebaa8a")   # getEffectivePriceForTick(int24)
S_RATE = bytes.fromhex("035faf82")         # stEthPerToken()
S_SLOT0 = bytes.fromhex("3850c7bd")
S_RUN = bytes.fromhex("194e10ce")          # UsdnLiquidator.run(bytes,uint256)
T_REWARD = "0xae40228879ae46643c23b1e3f706a1bab8d094bab16d66bb268ec596eebc900e"   # LiquidatorRewarded(address,uint256)
FAKE_DATA = bytes.fromhex("504e4155") + b"\0" * 60   # Pyth の更新データの目印（PNAU）だけ。中身は身代わりが見ない
REVERT_KIND = {"0x6e992686": ("no_opportunity", "NoReward"), "0x8b29af59": ("sim_negative", "NotEnough"), "0x30cd7471": ("sim_revert_route", "NotOwner")}

SIM_GAS = 5_000_000                        # 実際は 約 49〜103 万
GAS_FALLBACK = 1_040_000
TIP = 2_100_000_000                        # 常連の優先手数料は 2.1 gwei で固定
MIN_NET_USD = 0.5
LINE_MARGIN = 0.999                        # 割れる値段より 0.1% 下
MAX_LOG_RANGE = 900

# contracts/ の 2 つを solc 0.8.24（--optimize --optimize-runs 200）で作った実行コード。テストが元のコードと同じかを確かめる
RUNTIME = (
    "0x608060405234801561000f575f80fd5b506004361061007a575f3560e01c80638da5cb5b116100585780638da5cb5b146100e4578063c596d83c146100f6578063d1d8bce71461010957"
    "8063f887ea401461011c575f80fd5b8063194e10ce1461007e5780633fc8cef3146100a45780637a4e4ecf146100cf575b5f80fd5b61009161008c3660046105c2565b61012f565b604051"
    "9081526020015b60405180910390f35b6003546100b7906001600160a01b031681565b6040516001600160a01b03909116815260200161009b565b6100e26100dd366004610633565b6105"
    "04565b005b5f546100b7906001600160a01b031681565b6001546100b7906001600160a01b031681565b6002546100b7906001600160a01b031681565b6004546100b7906001600160a01b"
    "031681565b5f80546001600160a01b0316331461015a576040516330cd747160e01b815260040160405180910390fd5b600154604051631721539b60e01b81526001600160a01b03909116"
    "90631721539b9061018c9087908790600401610668565b5f604051808303815f87803b1580156101a3575f80fd5b505af11580156101b5573d5f803e3d5ffd5b50506002546040516370a0"
    "823160e01b81523060048201525f93506001600160a01b0390911691506370a0823190602401602060405180830381865afa158015610201573d5f803e3d5ffd5b505050506040513d601f"
    "19601f820116820180604052508101906102259190610696565b9050805f036102475760405163374c934360e11b815260040160405180910390fd5b6002546004805460405163095ea7b3"
    "60e01b81526001600160a01b0391821692810192909252602482018490529091169063095ea7b3906044016020604051808303815f875af115801561029d573d5f803e3d5ffd5b50505050"
    "6040513d601f19601f820116820180604052508101906102c191906106ad565b6102de57604051631fa04fcd60e11b815260040160405180910390fd5b600480546040805160e081018252"
    "6002546001600160a01b03908116825260035481166020830190815260648385018181523060608601908152608086018a8152600160a088019081525f60c0890190815298516304e45aaf"
    "60e01b8152975187169a88019a909a52935185166024870152905162ffffff16604486015251831690840152516084830152935160a48201529051831660c48201529116906304e45aaf90"
    "60e4016020604051808303815f875af11580156103a1573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906103c59190610696565b5060035460405163"
    "70a0823160e01b81523060048201526001600160a01b03909116906370a0823190602401602060405180830381865afa15801561040c573d5f803e3d5ffd5b505050506040513d601f1960"
    "1f820116820180604052508101906104309190610696565b91508282108061043e575081155b1561046a57604051638b29af5960e01b815260048101839052602481018490526044016040"
    "5180910390fd5b6003545f5460405163a9059cbb60e01b81526001600160a01b0391821660048201526024810185905291169063a9059cbb906044016020604051808303815f875af11580"
    "156104bb573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104df91906106ad565b6104fc57604051631fa04fcd60e11b8152600401604051809103"
    "90fd5b509392505050565b5f546001600160a01b0316331461052e576040516330cd747160e01b815260040160405180910390fd5b5f5460405163a9059cbb60e01b81526001600160a01b"
    "039182166004820152602481018390529083169063a9059cbb906044016020604051808303815f875af115801561057d573d5f803e3d5ffd5b505050506040513d601f19601f8201168201"
    "80604052508101906105a191906106ad565b6105be57604051631fa04fcd60e11b815260040160405180910390fd5b5050565b5f805f604084860312156105d4575f80fd5b833567ffffff"
    "ffffffffff808211156105eb575f80fd5b818601915086601f8301126105fe575f80fd5b81358181111561060c575f80fd5b87602082850101111561061d575f80fd5b6020928301989097"
    "509590910135949350505050565b5f8060408385031215610644575f80fd5b82356001600160a01b038116811461065a575f80fd5b946020939093013593505050565b6020815281602082"
    "0152818360408301375f818301604090810191909152601f909201601f19160101919050565b5f602082840312156106a6575f80fd5b5051919050565b5f602082840312156106bd575f80"
    "fd5b815180151581146106cc575f80fd5b939250505056fea2646970667358221220d6699b90e690284ae7aeb736dd0a464e254ff8fe5baa7c02a3af89de5ad386cf64736f6c6343000818"
    "0033")
FAKE_PYTH = (
    "0x60806040526004361061006e575f3560e01c8063a4ae35e01161004c578063a4ae35e0146100f2578063accca7f914610072578063d47eed4514610111578063ef9e5e2814610140575f"
    "80fd5b80634716e9c51461007257806396834ad31461009b578063a035b1fe146100c7575b5f80fd5b6100856100803660046103c6565b610154565b6040516100929190610486565b6040"
    "5180910390f35b3480156100a6575f80fd5b506100ba6100b53660046104f3565b61016b565b604051610092919061050a565b3480156100d2575f80fd5b505f546100df9060070b81565b"
    "60405160079190910b8152602001610092565b3480156100fd575f80fd5b506100ba61010c366004610518565b61019c565b34801561011c575f80fd5b5061013261012b36600461053856"
    "5b5f92915050565b604051908152602001610092565b61015261014e366004610538565b5050565b005b606061016085856101ce565b979650505050505050565b60408051608081018252"
    "5f8082526020820181905291810182905260608101919091526101966102f1565b92915050565b604080516080810182525f80825260208201819052918101829052606081019190915261"
    "01c76102f1565b9392505050565b60608167ffffffffffffffff8111156101e9576101e9610577565b60405190808252806020026020018201604052801561027757816020015b61026460"
    "408051606080820183525f808352835160808101855281815260208181018390529481018290529182015290918201908152604080516080810182525f8082526020828101829052928201"
    "819052606082015291015290565b8152602001906001900390816102075790505b5090505f5b828110156102ea5760405180606001604052808585848181106102a1576102a161058b565b"
    "9050602002013581526020016102b56102f1565b81526020016102c26102f1565b8152508282815181106102d7576102d761058b565b602090810291909101015260010161027c565b5092"
    "915050565b604080516080810182525f80825260208201819052918101829052606081019190915260408051608081019091525f5460070b808252602082019061033990611388906105b3"
    "565b67ffffffffffffffff168152600719602082015260400161035b6002426105fc565b9052919050565b5f8083601f840112610372575f80fd5b50813567ffffffffffffffff81111561"
    "0389575f80fd5b6020830191508360208260051b85010111156103a3575f80fd5b9250929050565b803567ffffffffffffffff811681146103c1575f80fd5b919050565b5f805f805f8060"
    "8087890312156103db575f80fd5b863567ffffffffffffffff808211156103f2575f80fd5b6103fe8a838b01610362565b90985096506020890135915080821115610416575f80fd5b5061"
    "042389828a01610362565b90955093506104369050604088016103aa565b9150610444606088016103aa565b90509295509295509295565b805160070b825267ffffffffffffffff602082"
    "0151166020830152604081015160030b6040830152606081015160608301525050565b602080825282518282018190525f919060409081850190868401855b828110156104e65781518051"
    "8552868101516104c088870182610450565b508501516104d160a0860182610450565b506101209390930192908501906001016104a2565b5091979650505050505050565b5f6020828403"
    "1215610503575f80fd5b5035919050565b608081016101968284610450565b5f8060408385031215610529575f80fd5b50508035926020909101359150565b5f8060208385031215610549"
    "575f80fd5b823567ffffffffffffffff81111561055f575f80fd5b61056b85828601610362565b90969095509350505050565b634e487b7160e01b5f52604160045260245ffd5b634e487b"
    "7160e01b5f52603260045260245ffd5b634e487b7160e01b5f52601160045260245ffd5b5f8160070b8360070b806105d557634e487b7160e01b5f52601260045260245ffd5b677fffffff"
    "ffffffff1982145f19821416156105f3576105f361059f565b90059392505050565b818103818111156101965761019661059f56fea264697066735822122079ed0574c326568e6dbd7fb3"
    "318e5436cc1e73dcc2ca532e7e42b76d54b42bb264736f6c63430008180033")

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

def read_state(tag):
    """1 回の読み取りで：いちばん先に割れる建玉の値段と、いまの wstETH の値段（Uniswap の ETH × stEthPerToken）。"""
    top = int.from_bytes(bytes.fromhex(rpc("eth_call", [{"to": USDN, "data": "0x" + S_TOP.hex()}, tag])[2:])[:32], "big", signed=True)
    calls = [(USDN, True, S_TICK_PRICE + encode(["int24"], [top])), (WSTETH, True, S_RATE), (PRICE_POOL, True, S_SLOT0)]
    out = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + (S_AGG + encode(["(address,bool,bytes)[]"], [calls])).hex()}, tag])
    r = decode(["(bool,bytes)[]"], bytes.fromhex(out[2:]))[0]
    if len(r) != 3 or not all(ok and len(b) >= 32 for ok, b in r):
        raise RuntimeError("state_unread")
    v = [int.from_bytes(b[:32], "big") for _, b in r]
    eth = 1e12 / (v[2] / 2 ** 96) ** 2 if v[2] else 0.0
    if not 100 < eth < 100_000:
        raise RuntimeError("price_unread")
    return {"tick": top, "line": v[0] / 1e18, "eth": eth, "wsteth": eth * v[1] / 1e18}


# ---------- 試算 ----------

def word(x):
    return "0x" + (x[2:].lower() if isinstance(x, str) else "%x" % x).rjust(64, "0")


def run_data(min_out):
    """本番なら priceData に Pyth の署名つきの更新データが入る。"""
    return "0x" + (S_RUN + encode(["bytes", "uint256"], [FAKE_DATA, min_out])).hex()


def override(eth):
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {word(i): word(a) for i, a in enumerate((DRY_OWNER, USDN, WSTETH, WETH, ROUTER))}},
            PYTH: {"code": FAKE_PYTH, "stateDiff": {word(0): word(int(eth * 1e8))}},
            DRY_OWNER: {"balance": hex(10 ** 20)}}            # 報酬はガス価格でも変わるので、ガス価格を付けて試す


def attempt(s, gas_price, tag):
    """いまの Uniswap の値段と、ちょうど割れた所の値段の 2 つで試し、少ない方を返す（報酬は深く割れているほど増え、Pyth の値段は分からないため）。"""
    at_line = s["eth"] * s["line"] / s["wsteth"] * LINE_MARGIN
    rows = [attempt_at(e, gas_price, tag) for e in (s["eth"], max(at_line, s["eth"]))]
    low = min(rows, key=lambda x: x["net_eth"])
    return dict(low, net_usd=round(low["net_eth"] * s["eth"], 4), weth_market=rows[0]["weth"], weth_at_line=rows[1]["weth"])


def attempt_at(eth, gas_price, tag):
    """→ 行。例外は呼んだ側で理由に直す。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": run_data(1), "gasPrice": hex(gas_price)}
    got = int(rpc("eth_call", [dict(tx, gas=hex(SIM_GAS)), tag, override(eth)], 30), 16)
    try:
        gas, guess = int(rpc("eth_estimateGas", [tx, tag, override(eth)], 30), 16), 0      # 12-27：報酬がガス価格で変わるので、試算と同じガス価格で見積もる
    except Exception:  # noqa: BLE001
        gas, guess = GAS_FALLBACK, 1
    net = got - gas * gas_price
    return {"weth": round(got / 1e18, 6), "gas": gas, "gas_guess": guess, "gwei": round(gas_price / 1e9, 3), "net_eth": round(net / 1e18, 6), "net_usd": round(net / 1e18 * eth, 4)}


# ---------- 相手 ----------

def race_of(first_ok, block):
    """first_ok：試算が初めて黒字で通ったブロック。次のブロックに入れるとして、それより後に取られていれば先に出せていた。"""
    if first_ok is None or block <= first_ok:
        return "lost_race"
    return "won_race" if block > first_ok + 1 else "unknown"


def follow(state, res, lo, hi):
    """払われた報酬を読み、こちらの試算が先に通っていたかを残す。"""
    logs = rpc("eth_getLogs", [{"address": USDN, "topics": [T_REWARD], "fromBlock": hex(lo), "toBlock": hex(hi)}], 30) or []
    done = {t["tx"] for t in state["takes"]}
    for lg in logs:
        b = int(lg["blockNumber"], 16)
        if lg["transactionHash"] in done or len(lg["topics"]) < 2:
            continue
        w = state.get("open") or {}
        row = {"tx": lg["transactionHash"], "block": b, "by": "0x" + lg["topics"][1][-40:].lower(), "wsteth": round(int(lg["data"][2:66], 16) / 1e18, 6),
               "first_ok": w.get("first_ok"), "our_net_usd": w.get("net_usd"), "race": race_of(w.get("first_ok"), b)}
        if row["race"] == "lost_race":
            fail(res, "race_lost")
        cum = state["race_cum"]
        cum[row["race"]] = cum.get(row["race"], 0) + 1
        state["takes"] = state["takes"][-29:] + [row]
        state["open"] = None                                  # 取られた後にまだ割れていれば、新しい機会として数える


# ---------- 1 回 ----------

def _step(state, res):
    t0 = time.time()
    state.setdefault("takes", [])
    state.setdefault("race_cum", {})
    head = int(rpc("eth_blockNumber", []), 16)
    lo = state.get("seen", head) + 1
    if head - lo > MAX_LOG_RANGE:                              # 長く止まっていた間は読まない（読まなかった数を残す）
        state["skipped_blocks"] = state.get("skipped_blocks", 0) + head - MAX_LOG_RANGE - lo
        lo = head - MAX_LOG_RANGE
    if lo <= head:
        follow(state, res, lo, head)
    state["seen"] = max(head, state.get("seen", 0))
    s = read_state(hex(head))
    drop = (1 - s["line"] / s["wsteth"]) * 100
    if drop < (state.get("nearest") or {}).get("drop_pct", 1e9):
        state["nearest"] = {"drop_pct": round(drop, 3), "at": round(t0)}
    if drop > 0:
        state["open"] = None
        fail(res, "no_opportunity")
    else:
        w = state["open"] = state.get("open") or {"from": head}
        if "counted" not in w:
            w["counted"] = 1
            res["opportunities"] += 1
        try:
            row = attempt(s, int(rpc("eth_gasPrice", []), 16) + TIP, hex(head))
        except Exception as e:  # noqa: BLE001
            kind, name = classify(e)
            w["why"] = name
            fail(res, kind, name if kind != "rpc_denied" else e)
        else:
            w.update(row, why="ok", last=head)
            if row["net_usd"] < MIN_NET_USD:
                fail(res, "sim_negative" if row["net_usd"] <= 0 else "dust_skipped")
            elif "first_ok" not in w:                          # 続いている同じ機会は 1 回だけ数える
                w["first_ok"] = head
                res["positive"] += 1
                fail(res, "model_only")                        # 12-27：Pyth の値段が身代わりなので、本番と同じ取引の試算ではない。sim_positive_step（昇格に使う数）には数えない
                res["est_net_usd"] = round(row["net_usd"], 4)
    res.update(head=head, eth_usd=round(s["eth"], 2), wsteth_usd=round(s["wsteth"], 2), line_usd=round(s["line"], 2), drop_pct=round(drop, 3), nearest=state["nearest"],
               open=state["open"], race_cum=state["race_cum"], last_takes=state["takes"][-5:], skipped_blocks=state.get("skipped_blocks", 0),
               price_is="uniswap_not_pyth", sec=round(time.time() - t0, 2))


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, "rpc_denied")
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res
