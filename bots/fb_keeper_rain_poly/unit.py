"""fb_keeper_rain_poly：Polygon の RAIN の 1 日 1 回の処理を呼び、同じ取引でプール 3 個の余りを WPOL・USDT0・USDC に替える。毎日 00:00 UTC（09:00 JST）。

作り手：オーナーのセッション（2026-12-23、オーナー指示「RAINのbot本体と契約もあなたが作って」）。この単位は鍵を持たず、送信しない。
許可：12-23 オーナー決定（この 1 件だけ。ほかの「プールの余りの受け取り」には広げない）。
まねた相手（notes/earners/2026-12-23-polygon-rain-daily-epoch.md）：0xad5a4c80b4814b06f66065f0a6346336a7199e86（契約 0x51e86f4169e60a4342643298c0c24d65e0556f03）の
  0x5b08261c6f204d331bf5298fdd6a2bd1e0358a7dfe3c60fbbc076e5d9582f7f9。epoch.0xad8f5008() → 各プールの swap（支払いは増えた RAIN）→ 受け取りは呼び手へ。
難しさ：毎回、開いた最初のブロックで取り切られる。成功する試算を見てから送る道では間に合わないので、live/ai_live.py の BURST が時刻に合わせて送る。
やること：
  1. 1 時間に 1 回、時刻だけを次の 00:00 UTC に進めた eth_call で、本番と同じ取引を試す（予行）。
  2. 開く PRE_SEC 秒前から、毎回 opens_at つきの依頼を出す（依頼のファイルは回ごとに書き直されるため）。送る前の本当の確認は、送る係が自分でやり直す。
  3. 開いた後、だれが・何番目で・いくらのガスで取ったかを 1 日 1 件残す。
自己完結。
"""
import json
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 30
ENABLED = True
NAME = "fb_keeper_rain_poly"
CHAIN = "polygon"
RELAY = "http://127.0.0.1:8545/paper/polygon"

EPOCH = "0xa487554e59228245edc645f05190060f8a85bbf4"
RAIN = "0x8e677ca17065ed74675bc27bcabadb7eef10a292"
POOLS = ("0xb152a8c94e0e22d23fea613bc2132c1cbeb5a51d", "0x53527d5f806002168a44d7890155398a15d53990", "0xc9a64bd7996190057e6a5b38b3808a968a21b717")  # WPOL・USDT0・USDC
POL_USD = "0xab594600376ec9fd91f8e885dadf0ce036862de0"     # Chainlink POL/USD（ドル換算だけ）
DAY = 86400
T_TAKEN = "0x7366bfd0"                                     # 処理が呼ばれたときの epoch のログ（頭の 4 バイト）。topics[1] が呼んだ契約

DRY_ADDR = "0x00000000000000000000000000000000000fb1d6"    # 仮の置き場所
DRY_OWNER = "0x00000000000000000000000000000000000fb0e1"   # 仮の owner（eth_call の from に使うだけ）
SIM_GAS = 3_000_000
REHEARSE_SEC = 3600
PRE_SEC, PRE_SIM_SEC = 330, 60                             # 送る係が受けるのは開く 300〜5 秒前
FALLBACK_MIN = 20 * 10 ** 18                               # 予行が一度も通っていないときの下限（ふだんは約 63 WPOL）
LATE_SEC = 3 * 3600                                        # 開いた後、取った人を調べる長さ

SESSION = requests.Session()


def kec(b):
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


S_TAKE = kec(b"take(uint256)")[:4]
REVERTS = {"0x" + kec(s.encode())[:4].hex(): s.split("(")[0] for s in ("NotOwner()", "EpochFailed()", "NotEnough(uint256,uint256)", "TokenCallFailed()")}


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


def rpc(method, params, timeout=15):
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


def why(e):
    """試算の失敗 → (理由コード, 名前)。"""
    d = e.data if isinstance(e, RpcError) else ""
    if d[:10] in REVERTS:
        return "sim_revert_protocol", REVERTS[d[:10]]
    if d or "revert" in str(e).lower():
        return "sim_revert_protocol", d[:10] or "revert_no_data"
    return "rpc_denied", (type(e).__name__ + ":" + str(e))[:80]


def take_data(min_out):
    """本番で送るのと同じ calldata。"""
    return "0x" + (S_TAKE + encode(["uint256"], [min_out])).hex()


def dry_override():
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    return {DRY_ADDR: {"code": RUNTIME, "stateDiff": {word(hex(i)): word(a) for i, a in enumerate((DRY_OWNER, EPOCH, RAIN, *POOLS))}}}


def rehearse(at):
    """ブロックの時刻だけを at に進めて、本番と同じ取引を試す。→ (WPOL, USDT0, USDC) の最小単位。"""
    tx = {"from": DRY_OWNER, "to": DRY_ADDR, "data": take_data(1), "gas": hex(SIM_GAS)}
    return decode(["uint256"] * 3, bytes.fromhex(rpc("eth_call", [tx, "latest", dry_override(), {"time": hex(at)}])[2:]))


def pol_usd():
    p = int(rpc("eth_call", [{"to": POL_USD, "data": "0x50d25bcd"}, "latest"]), 16) / 1e8
    return p if 0.001 < p < 100 else 0.0


def try_rehearsal(state, res, nxt):
    state["rehearse_t"] = time.time()
    row = {"for": nxt, "at": round(time.time())}
    try:
        a, b, c = rehearse(nxt)
        row.update(result="sim_ok", wpol=round(a / 1e18, 4), usdt=round(b / 1e6, 4), usdc=round(c / 1e6, 4))
        state["wpol_wei"] = str(a)
        row["usd"] = round(row["wpol"] * pol_usd() + row["usdt"] + row["usdc"], 3)
    except Exception as e:  # noqa: BLE001
        kind, name = why(e)
        fail(res, kind, "rehearsal:" + name)
        row.setdefault("result", name)
    state["rehearsal"] = row


def study(state, res, opened, now):
    """開いた回を取った人（1 日 1 件）。自分のものかは送る係の記録（ai_live_burst.json）で見る。"""
    head = int(rpc("eth_blockNumber", []), 16)
    lo = max(0, head - int((now - opened) / 1.5) - 60)
    logs = rpc("eth_getLogs", [{"address": EPOCH, "fromBlock": hex(lo), "toBlock": hex(min(head, lo + 400))}]) or []
    for lg in logs:
        if lg["topics"][0][:10] != T_TAKEN or int(lg["data"][2:66], 16) != opened:
            continue
        r = rpc("eth_getTransactionReceipt", [lg["transactionHash"]])
        row = {"day": time.strftime("%Y-%m-%d", time.gmtime(opened)), "block": int(lg["blockNumber"], 16), "tx": lg["transactionHash"], "by": "0x" + lg["topics"][1][-40:],
               "index": int(r["transactionIndex"], 16), "gwei": round(int(r["effectiveGasPrice"], 16) / 1e9), "gas": int(r["gasUsed"], 16)}
        state["takes"] = (state.get("takes") or [])[-29:] + [row]
        state["studied"] = opened
        return
    fail(res, "no_opportunity")


def _step(state, res):
    now = time.time()
    opened = int(now) // DAY * DAY
    nxt = opened + DAY
    left = nxt - now
    if left <= PRE_SEC:
        if left > 25 and now - state.get("rehearse_t", 0) >= PRE_SIM_SEC:
            try_rehearsal(state, res, nxt)
        res["intents"] = [{"chain": CHAIN, "opens_at": nxt, "why": "RAIN の 1 日 1 回の処理（開く前）",
                           "data": take_data(int(state["wpol_wei"]) // 2 if state.get("wpol_wei") else FALLBACK_MIN)}]
    else:
        fail(res, "no_opportunity")
        if now - state.get("rehearse_t", 0) >= REHEARSE_SEC:
            try_rehearsal(state, res, nxt)
        if 30 < now - opened < LATE_SEC and state.get("studied") != opened and now - state.get("study_t", 0) >= 60:
            state["study_t"] = now
            study(state, res, opened, now)
    res.update({"opens_at": nxt, "opens_in_sec": int(left), "rehearsal": state.get("rehearsal"), "takes": (state.get("takes") or [])[-7:], "sec": round(time.time() - now, 2)})


def step(state: dict) -> dict:
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    try:
        _step(state, res)
    except Exception as e:  # noqa: BLE001
        fail(res, "rpc_denied")
        res["last_error"] = (type(e).__name__ + ": " + str(e))[:200]
    return res


# RainEpochTaker の実行後のコード（live/Contract.sol を solc 0.8.24・optimizer 200 で作ったもの。テストがソースと一致することを確かめる）
RUNTIME = "0x608060405234801561000f575f80fd5b5060043610610085575f3560e01c8063900cf0cf11610058578063900cf0cf1461010e578063c39111d414610121578063cbbf425f14610134578063d4a2aa3314610147575f80fd5b806343def26e146100895780634fd9efc4146100b95780637a4e4ecf146100e75780638da5cb5b146100fc575b5f80fd5b60025461009c906001600160a01b031681565b6040516001600160a01b0390911681526020015b60405180910390f35b6100cc6100c73660046106fa565b61015a565b604080519384526020840192909252908201526060016100b0565b6100fa6100f5366004610728565b610398565b005b5f5461009c906001600160a01b031681565b60015461009c906001600160a01b031681565b60055461009c906001600160a01b031681565b60035461009c906001600160a01b031681565b60045461009c906001600160a01b031681565b5f8054819081906001600160a01b03163314610189576040516330cd747160e01b815260040160405180910390fd5b6001546040516315b1ea0160e31b81525f916001600160a01b0316906004015f604051808303815f865af19150503d805f81146101e1576040519150601f19603f3d011682016040523d82523d5f602084013e6101e6565b606091505b5050905080610208576040516332ba885160e01b815260040160405180910390fd5b6002546003546040516370a0823160e01b81523060048201526001600160a01b0392831692909116905f9083906370a0823190602401602060405180830381865afa158015610259573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061027d9190610752565b90505f811180156102fb575060405163a9059cbb60e01b81526001600160a01b0383811660048301526024820183905284169063a9059cbb906044016020604051808303815f875af11580156102d5573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906102f99190610769565b155b1561031957604051631fa04fcd60e11b815260040160405180910390fd5b6103238284610456565b965087871080610331575086155b1561035d57604051638b29af5960e01b8152600481018890526024810189905260440160405180910390fd5b600454610373906001600160a01b031684610456565b60055490965061038c906001600160a01b031684610456565b96989597505050505050565b5f546001600160a01b031633146103c2576040516330cd747160e01b815260040160405180910390fd5b5f5460405163a9059cbb60e01b81526001600160a01b039182166004820152602481018390529083169063a9059cbb906044016020604051808303815f875af1158015610411573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104359190610769565b61045257604051631fa04fcd60e11b815260040160405180910390fd5b5050565b5f805f846001600160a01b0316630902f1ac6040518163ffffffff1660e01b8152600401606060405180830381865afa158015610495573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906104b991906107aa565b50915091505f846001600160a01b0316866001600160a01b0316630dfe16816040518163ffffffff1660e01b8152600401602060405180830381865afa158015610505573d5f803e3d5ffd5b505050506040513d601f19601f8201168201806040525081019061052991906107f6565b6001600160a01b03161490505f808261055557836001600160701b0316856001600160701b031661056a565b846001600160701b0316846001600160701b03165b6040516370a0823160e01b81526001600160a01b038b811660048301529294509092505f918916906370a0823190602401602060405180830381865afa1580156105b6573d5f803e3d5ffd5b505050506040513d601f19601f820116820180604052508101906105da9190610752565b90508281116105f1575f96505050505050506106f4565b5f6105fc8483610825565b610608906103e5610838565b905080610617856103e8610838565b610621919061084f565b61062b8483610838565b6106359190610862565b9750875f0361064d575f9750505050505050506106f4565b896001600160a01b031663022c0d9f866106675789610669565b5f5b87610674575f610676565b8a5b5f805460405160e086901b6001600160e01b0319168152600481019490945260248401929092526001600160a01b03909116604483015260806064830152608482015260a4015f604051808303815f87803b1580156106d3575f80fd5b505af19250505080156106e4575060015b6106ec575f97505b505050505050505b92915050565b5f6020828403121561070a575f80fd5b5035919050565b6001600160a01b0381168114610725575f80fd5b50565b5f8060408385031215610739575f80fd5b823561074481610711565b946020939093013593505050565b5f60208284031215610762575f80fd5b5051919050565b5f60208284031215610779575f80fd5b81518015158114610788575f80fd5b9392505050565b80516001600160701b03811681146107a5575f80fd5b919050565b5f805f606084860312156107bc575f80fd5b6107c58461078f565b92506107d36020850161078f565b9150604084015163ffffffff811681146107eb575f80fd5b809150509250925092565b5f60208284031215610806575f80fd5b815161078881610711565b634e487b7160e01b5f52601160045260245ffd5b818103818111156106f4576106f4610811565b80820281158282048414176106f4576106f4610811565b808201808211156106f4576106f4610811565b5f8261087c57634e487b7160e01b5f52601260045260245ffd5b50049056fea2646970667358221220d0c87e353aa7522782575bfcd6b559fb9ea2f0bf18e524c5327ca58ca333ed6864736f6c63430008180033"
