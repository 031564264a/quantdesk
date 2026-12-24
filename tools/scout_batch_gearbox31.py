"""偵察役：Gearbox v3.1 の credit account を登録簿からたどって、借金・健全度を状態だけで並べる（12-24 scout-fable-pc）。

なぜ：調査の表（llama_survey）の番地からは v3.1 の credit manager に着かない。古い登録簿は空。
道：AddressProvider 0xF7f0a609…（全チェーン同じ番地）→ getAddressOrRevert("MARKET_CONFIGURATOR_FACTORY", 0)
    → getMarketConfigurators() → contractsRegister().getCreditManagers() → creditAccounts()
    → calcDebtAndCollateral(口座, 3)（twvUSD ÷ totalDebtUSD＝健全度）。
読むだけ。tools/rpc_quick.py（公開 RPC）を 1 チェーン 6〜12 回呼ぶ。読めなかったチェーンは「読めない」と出す。
使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_gearbox31.py ethereum,arbitrum,optimism
"""
import json
import os
import subprocess
import sys

from eth_abi import decode, encode
from eth_utils import keccak

HERE = os.path.dirname(os.path.abspath(__file__))
AP = "0xF7f0a609BfAb9a0A98786951ef10e5FE26cC1E38"
MC = "0xcA11bde05977b3631167028862bE2a173976CA11"


def sel(s):
    return keccak(text=s)[:4]


def quick(chain, calls):
    p = subprocess.run([sys.executable, os.path.join(HERE, "rpc_quick.py"), chain, "--file", "-"],
                       input=json.dumps({"calls": [{"method": m, "params": a} for m, a in calls]}).encode(),
                       capture_output=True, env=dict(os.environ, PYTHONUTF8="1"))
    try:
        return json.loads(p.stdout)["calls"]
    except Exception:  # noqa: BLE001
        return [{}] * len(calls)


def agg(chain, calls):
    if not calls:
        return []
    data = sel("aggregate3((address,bool,bytes)[])") + encode(["(address,bool,bytes)[]"], [[(t, True, d) for t, d in calls]])
    r = quick(chain, [("eth_call", [{"to": MC, "data": "0x" + data.hex()}, "latest"])])[0].get("result")
    if not r or len(r) < 10:
        return None
    return [(b if ok else None) for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(r[2:]))[0]]


def addr(b):
    return "0x" + b[-20:].hex() if b and len(b) >= 32 else None


def survey(chain):
    key = b"MARKET_CONFIGURATOR_FACTORY".ljust(32, b"\0")
    r = agg(chain, [(AP, sel("getAddressOrRevert(bytes32,uint256)") + key + (0).to_bytes(32, "big"))])
    if r is None:
        return {"chain": chain, "error": "読めない"}
    if not r[0]:
        return {"chain": chain, "error": "AddressProvider が無い・答えない"}
    f = addr(r[0])
    r = agg(chain, [(f, sel("getMarketConfigurators()"))])
    if not r or not r[0]:
        return {"chain": chain, "error": "工場が答えない"}
    mcs = list(decode(["address[]"], r[0])[0])
    r = agg(chain, [(m, sel("contractsRegister()")) for m in mcs]) or []
    crs = [addr(b) for b in r if b]
    r = agg(chain, [(c, sel("getCreditManagers()")) for c in crs]) or []
    cms = [x for b in r if b for x in decode(["address[]"], b)[0]]
    rows = []
    for i in range(0, len(cms), 40):
        ch = cms[i:i + 40]
        r = agg(chain, [x for cm in ch for x in ((cm, sel("creditFacade()")), (cm, sel("underlying()")), (cm, sel("creditAccounts()")))])
        if r is None:
            return {"chain": chain, "error": "credit manager が読めない", "cms": len(cms)}
        for j, cm in enumerate(ch):
            accs = list(decode(["address[]"], r[3 * j + 2])[0]) if r[3 * j + 2] else []
            rows.append({"cm": cm, "facade": addr(r[3 * j]), "underlying": addr(r[3 * j + 1]), "accounts": accs})
    pairs = [(row, a) for row in rows for a in row["accounts"]]
    out, fail = [], 0
    for i in range(0, len(pairs), 30):
        ch = pairs[i:i + 30]
        r = agg(chain, [(row["cm"], sel("calcDebtAndCollateral(address,uint8)") + encode(["address", "uint8"], [a, 3])) for row, a in ch])
        if r is None:
            fail += len(ch)
            continue
        for (row, a), b in zip(ch, r):
            if not b or len(b) < 384:
                fail += 1
                continue
            base = 32 if int.from_bytes(b[:32], "big") == 32 else 0
            w = [int.from_bytes(b[base + 32 * k:base + 32 * k + 32], "big") for k in range(11)]
            if w[6] > 0:
                out.append({"hf": w[9] / w[6], "cm": row["cm"], "facade": row["facade"], "account": a,
                            "debt_usd": w[6] / 1e8, "value_usd": w[8] / 1e8})
    out.sort(key=lambda o: o["hf"])
    return {"chain": chain, "configurators": len(mcs), "cms": len(cms), "accounts": len(pairs), "unread": fail,
            "with_debt": len(out), "debt_usd": round(sum(o["debt_usd"] for o in out)),
            "hf_lt_1": sum(1 for o in out if o["hf"] < 1), "hf_lt_1_with_value": sum(1 for o in out if o["hf"] < 1 and o["value_usd"] > 1),
            "hf_lt_1_02": sum(1 for o in out if o["hf"] < 1.02), "lowest": out[:6]}


if __name__ == "__main__":
    for c in (sys.argv[1] if len(sys.argv) > 1 else "ethereum").split(","):
        s = survey(c)
        low = s.pop("lowest", [])
        print(json.dumps(s, ensure_ascii=False))
        for o in low:
            print("   hf %.4f cm %s 口座 %s 借金 %.0f ドル 担保 %.0f ドル" % (o["hf"], o["cm"], o["account"], o["debt_usd"], o["value_usd"]))
