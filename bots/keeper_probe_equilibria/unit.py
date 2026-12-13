"""keeper_probe_equilibria（runner の単位）：Equilibria（Pendle の Convex 型の上乗せ）の PendleBooster を見張る第1段階。

背景：Dune に equilibria_ethereum.pendleboostermainchain_call_earmarkrewards と
equilibria_multichain.pendleboostersidechain_call_earmarkrewards（Arbitrum・Optimism）の decoded テーブルがある＝
earmarkRewards を外から呼ぶ取引が実在する。Convex / Aura と同じく呼んだ人に報酬（earmarkIncentive）が出る作りなら keeper 報酬になる。
ただし報酬の割合と poolInfo の並びはまだ確かめていない（ソースを読めていない）。そこでこの単位は撃たずに測るだけ：
  1) Booster のコードの有無、poolLength()・earmarkIncentive()・FEE_DENOMINATOR() が読めるか（＝報酬の割合）
  2) Booster が出したログを取引ごとにまとめ、呼び出し元（tx.from）・回数・ガス代を数える（＝誰がどの頻度で稼いでいるか）
  3) earmarkRewards(uint256) の eth_estimateGas が通るか（pid 0〜2）
結果で「撃つ価値あり」と分かれば、次の回で claimable の読み方を足して shot を出す単位にする。
自己完結。RPC は中継の paper/<chain> だけ。署名鍵を持たず取引は送らない。
アドレス出典：https://docs.equilibria.fi/integration/deployed-contracts/{ethereum,arbitrum,sonic,plasma}
"""
import json
import time
from pathlib import Path

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545/paper/"
HERE = Path(__file__).resolve().parent
PROBE_FROM = "0x000000000000000000000000000000000000dEaD"
TARGETS = {  # chain: (pendleBooster, 1回に見るブロック数の上限)
    "ethereum": ("0x4D32C8Ff2fACC771eC7Efc70d6A8468bC30C26bF", 2000),
    "arbitrum": ("0x4D32C8Ff2fACC771eC7Efc70d6A8468bC30C26bF", 20000),
    "sonic": ("0x920873E5b302A619C54c908aDFB77a1C4256A3B8", 20000),
    "plasma": ("0xd6eCfD0d5f1Dfd3ad30f267a3a29b3E1bC4fd54f", 20000),
}
LOG_CHUNK = 2000


def sel(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return k.digest()[:4]


def rpc(chain, method, params):
    j = requests.post(RELAY + chain, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=60).json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j["result"]


def read_uint(chain, to, sig):
    try:
        r = rpc(chain, "eth_call", [{"to": to, "data": "0x" + sel(sig).hex()}, "latest"])
        return decode(["uint256"], bytes.fromhex(r[2:])[:32])[0] if len(r) >= 66 else None
    except Exception:  # noqa: BLE001
        return None


DENOM_SIGS = ("FEE_DENOMINATOR()", "DENOMINATOR()", "FEE_DENOM()", "MaxFees()", "MAX_FEES()", "BASIS_POINTS()",
              "PRECISION()")


def find_denominator(chain, booster, reader=None):
    """分母の候補を順に読み、0 より大きく earmarkIncentive の分母として妥当（100〜1e18）な最初のものを返す。"""
    reader = reader or read_uint
    for sig in DENOM_SIGS:
        v = reader(chain, booster, sig)
        if v and 100 <= v <= 10 ** 18:
            return sig, v
    return None, None


def step(state):
    out = {"opportunities": 0, "errors": 0}
    summary = {}
    for chain, (booster, max_range) in TARGETS.items():
        cs = state.setdefault(chain, {"callers": {}, "txs": 0, "gas_native": 0.0, "topics": {}})
        try:
            if ("probe" not in cs or "denominator_name" not in cs["probe"]
                    or time.time() - cs.get("probe_t", 0) > 86400):
                code = rpc(chain, "eth_getCode", [booster, "latest"])
                pr = {"has_code": code not in ("0x", "0x0", None)}
                for sig in ("poolLength()", "earmarkIncentive()"):
                    pr[sig] = read_uint(chain, booster, sig)
                # 2026-12-14 02:40：17:00Z の stats で 4 チェーンとも FEE_DENOMINATOR() が null（earmarkIncentive()=50 は読める）。
                # Equilibria の Booster は Convex と分母の名前が違う可能性があるので、候補を順に試し、読めた名前を残す。
                den_name, den = find_denominator(chain, booster)
                pr["denominator_name"], pr["denominator"] = den_name, den
                if pr.get("earmarkIncentive()") is not None and den:
                    pr["incentive"] = pr["earmarkIncentive()"] / den
                est = {}
                for pid in range(3):
                    data = sel("earmarkRewards(uint256)") + encode(["uint256"], [pid])
                    try:
                        est[pid] = int(rpc(chain, "eth_estimateGas", [{"from": PROBE_FROM, "to": booster,
                                                                       "data": "0x" + data.hex()}]), 16)
                    except Exception as e:  # noqa: BLE001
                        est[pid] = str(e)[:80]
                pr["estimate_earmark"] = est
                cs["probe"], cs["probe_t"] = pr, time.time()
            head = int(rpc(chain, "eth_blockNumber", []), 16)
            frm = max(cs.get("last", head - max_range), head - max_range) + 1
            seen = set()
            for a in range(frm, head + 1, LOG_CHUNK):
                logs = rpc(chain, "eth_getLogs", [{"fromBlock": hex(a), "toBlock": hex(min(head, a + LOG_CHUNK - 1)),
                                                   "address": booster}])
                for lg in logs:
                    t0 = lg["topics"][0][:10] if lg["topics"] else "none"
                    cs["topics"][t0] = cs["topics"].get(t0, 0) + 1
                    seen.add(lg["transactionHash"])
            for h in list(seen)[:20]:  # 呼び出し元とガス代（RPC 節約のため1回20件まで）
                rc = rpc(chain, "eth_getTransactionReceipt", [h]) or {}
                frm_a = (rc.get("from") or "?").lower()
                cs["callers"][frm_a] = cs["callers"].get(frm_a, 0) + 1
                gu, gp = int(rc.get("gasUsed", "0x0"), 16), int(rc.get("effectiveGasPrice", "0x0"), 16)
                cs["gas_native"] = round(cs["gas_native"] + gu * gp / 1e18, 8)
            cs["txs"] += len(seen)
            cs["last"] = head
            if len(cs["callers"]) > 30:
                cs["callers"] = dict(sorted(cs["callers"].items(), key=lambda kv: -kv[1])[:30])
            cs.pop("last_error", None)
        except Exception as e:  # noqa: BLE001
            cs["last_error"] = str(e)[:200]
            out["errors"] += 1
        summary[chain] = {k: cs.get(k) for k in ("probe", "txs", "gas_native", "last_error")}
        summary[chain]["top_callers"] = dict(sorted(cs["callers"].items(), key=lambda kv: -kv[1])[:5])
        summary[chain]["topics"] = cs["topics"]
    (HERE / "stats.json").write_text(json.dumps(summary, indent=1))
    out["chains"] = {c: {"txs": s.get("txs"), "incentive": (s.get("probe") or {}).get("incentive"),
                         "denominator_name": (s.get("probe") or {}).get("denominator_name")} for c, s in summary.items()}
    return out
