"""liq_monitor_eth: Aave v3（Ethereum）の全通貨の清算を監視する paper bot。署名鍵を持たず、取引は送信しない。
目的: どの担保通貨なら「競争が少なく、ガス代を引いても利益が残る」かをデータで見つける。
記録するもの:
  1. 過去・新規の清算（LiquidationCall）: 担保・借入通貨、清算者、受け取った担保、ボーナス相当額、ガス代
     → 通貨ごとの件数・清算者の人数・1件あたりの推定純益、曜日・時刻（ゴールドの週末仮説も含む）
  2. 借り手のヘルスファクター（HF）: 清算に近い借り手の一覧（HF < 1.05）
環境変数: RPC_READ（既定 /paper/ethereum）, RPC_LOGS（既定 /research/ethereum）, POLL_SEC（既定 900）,
         LOOKBACK_BLOCKS（既定 2,000,000 ≒ 9か月）, OUT_DIR
注意: 清算の USD 換算は「現在の」オラクル価格で行う近似。入札（builder への支払い）はレシートに出ないので含まない。"""
import json
import os
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

RPC_READ = os.environ.get("RPC_READ", "http://127.0.0.1:8545/paper/ethereum")
RPC_LOGS = os.environ.get("RPC_LOGS", "http://127.0.0.1:8545/research/ethereum")
POLL_SEC = float(os.environ.get("POLL_SEC", "900"))
LOOKBACK = int(os.environ.get("LOOKBACK_BLOCKS", "2000000"))
BACKFILL_PER_CYCLE = int(os.environ.get("BACKFILL_PER_CYCLE", "100000"))
OUT_DIR = os.environ.get("OUT_DIR", os.path.dirname(os.path.abspath(__file__)))

POOL = "0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2"          # Aave v3 Ethereum Core Pool
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
WETH = "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"
GOLD = {"0x68749665ff8d2d112fa859aa293f07a622782f38", "0x45804880de22913dafe09f4980848ece6ecbaf78"}


def k256(b: bytes) -> bytes:
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return k256(sig.encode())[:4]


def topic(sig):
    return "0x" + k256(sig.encode()).hex()


T_BORROW = topic("Borrow(address,address,address,uint256,uint8,uint256,uint16)")
T_LIQ = topic("LiquidationCall(address,address,address,uint256,uint256,address,bool)")
assert sel("tryAggregate(bool,(address,bytes)[])").hex() == "bce38bd7"


def rpc(url, method, params, tries=4):
    for i in range(tries):
        r = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=60)
        j = r.json()
        if "error" not in j:
            return j["result"]
        if "no capacity" in str(j["error"]) and i < tries - 1:
            time.sleep(2 * (i + 1))
            continue
        raise RuntimeError(j["error"])


def call(to, data):
    return bytes.fromhex(rpc(RPC_READ, "eth_call", [{"to": to, "data": "0x" + data.hex()}, "latest"])[2:])


def multicall(calls):
    out = []
    for i in range(0, len(calls), 250):
        data = sel("tryAggregate(bool,(address,bytes)[])") + encode(["bool", "(address,bytes)[]"], [False, calls[i:i + 250]])
        out += decode(["(bool,bytes)[]"], call(MULTICALL3, data))[0]
    return out


def get_logs(topics, frm, to, state):
    """範囲を自動調整しながら eth_getLogs を分割取得する。"""
    out, cur, busy = [], frm, 0
    step = state.get("log_step", 5000)
    while cur <= to:
        end = min(to, cur + step - 1)
        try:
            out += rpc(RPC_LOGS, "eth_getLogs", [{"address": POOL, "topics": topics,
                                                   "fromBlock": hex(cur), "toBlock": hex(end)}])
            cur = end + 1
            busy = 0
            step = min(20000, int(step * 1.3))
        except Exception as e:  # noqa: BLE001
            if "no capacity" in str(e) and busy < 2:   # 一時的な混雑は待つ。続くなら範囲を縮める
                busy += 1
                time.sleep(5)
                continue
            busy = 0
            if step <= 200:
                raise
            step = max(200, step // 2)
    state["log_step"] = step
    return out


def text_or_bytes32(ret):
    try:
        return decode(["string"], ret)[0]
    except Exception:  # noqa: BLE001
        return ret[:32].rstrip(b"\0").decode(errors="ignore")


def reserves():
    lst = decode(["address[]"], call(POOL, sel("getReservesList()")))[0]
    calls = []
    for a in lst:
        calls += [(a, sel("symbol()")), (a, sel("decimals()")), (POOL, sel("getConfiguration(address)") + encode(["address"], [a]))]
    res = multicall(calls)
    info = {}
    for i, a in enumerate(lst):
        (ok1, r1), (ok2, r2), (ok3, r3) = res[3 * i:3 * i + 3]
        cfg = decode(["uint256"], r3)[0] if ok3 else 0
        info[a.lower()] = {"symbol": text_or_bytes32(r1) if ok1 else a[:8], "decimals": decode(["uint8"], r2)[0] if ok2 else 18,
                           "liq_threshold": ((cfg >> 16) & 0xFFFF) / 1e4, "liq_bonus": max(0, ((cfg >> 32) & 0xFFFF) / 1e4 - 1)}
    provider = decode(["address"], call(POOL, sel("ADDRESSES_PROVIDER()")))[0]
    oracle = decode(["address"], call(provider, sel("getPriceOracle()")))[0]
    return info, oracle


def prices(oracle, info):
    assets = list(info)
    p = decode(["uint256[]"], call(oracle, sel("getAssetsPrices(address[])") + encode(["address[]"], [assets])))[0]
    return {a: v / 1e8 for a, v in zip(assets, p)}


def load(path, default):
    try:
        return json.load(open(path))
    except Exception:  # noqa: BLE001
        return default


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    sp, lp, np_, statp = (os.path.join(OUT_DIR, f) for f in ("state.json", "liquidations.jsonl", "near.jsonl", "stats.json"))
    state = load(sp, {"users": [], "scanned_to": None, "scanned_from": None})
    seen = set()
    if os.path.exists(lp):
        seen = {json.loads(l)["key"] for l in open(lp)}
    info, oracle = reserves()
    print(json.dumps({"event": "start", "mode": "paper", "reserves": len(info), "oracle": oracle}), flush=True)
    users, tcache = set(state["users"]), {}
    while True:
        try:
            head = int(rpc(RPC_READ, "eth_blockNumber", []), 16)
            px = prices(oracle, info)
            eth_usd = px.get(WETH.lower(), 3000.0)
            ranges = []
            if state["scanned_to"] is None:
                state["scanned_to"], state["scanned_from"] = head, head + 1
            if head > state["scanned_to"]:
                ranges.append((state["scanned_to"] + 1, head))
            if state["scanned_from"] > head - LOOKBACK:
                ranges.append((max(head - LOOKBACK, state["scanned_from"] - BACKFILL_PER_CYCLE), state["scanned_from"] - 1))
            for frm, to in ranges:
                for lg in get_logs([T_BORROW], frm, to, state):
                    users.add("0x" + lg["topics"][2][-40:])
                for lg in get_logs([T_LIQ], frm, to, state):
                    key = lg["transactionHash"] + lg["logIndex"]
                    if key in seen:
                        continue
                    seen.add(key)
                    coll = "0x" + lg["topics"][1][-40:]
                    debt = "0x" + lg["topics"][2][-40:]
                    user = "0x" + lg["topics"][3][-40:]
                    d_amt, c_amt, liquidator, _ = decode(["uint256", "uint256", "address", "bool"], bytes.fromhex(lg["data"][2:]))
                    bn = int(lg["blockNumber"], 16)
                    if bn not in tcache:
                        tcache[bn] = int(rpc(RPC_READ, "eth_getBlockByNumber", [hex(bn), False])["timestamp"], 16)
                    rc = rpc(RPC_READ, "eth_getTransactionReceipt", [lg["transactionHash"]])
                    gas_eth = int(rc["gasUsed"], 16) * int(rc.get("effectiveGasPrice", "0x0"), 16) / 1e18
                    ci, di = info.get(coll, {}), info.get(debt, {})
                    c_usd = c_amt / 10 ** ci.get("decimals", 18) * px.get(coll, 0)
                    d_usd = d_amt / 10 ** di.get("decimals", 18) * px.get(debt, 0)
                    dt = datetime.fromtimestamp(tcache[bn], timezone.utc)
                    rec = {"key": key, "block": bn, "utc": dt.isoformat(), "weekday_utc": dt.strftime("%a"), "hour_utc": dt.hour,
                           "collateral": ci.get("symbol", coll), "debt": di.get("symbol", debt), "user": user,
                           "liquidator": liquidator.lower(), "collateral_usd_now": round(c_usd, 2),
                           "debt_usd_now": round(d_usd, 2), "gross_usd_now": round(c_usd - d_usd, 2),
                           "gas_usd_now": round(gas_eth * eth_usd, 2),
                           "net_usd_now": round(c_usd - d_usd - gas_eth * eth_usd, 2), "tx": lg["transactionHash"]}
                    with open(lp, "a") as f:
                        f.write(json.dumps(rec) + "\n")
                    users.add(user)
                state["scanned_to"] = max(state["scanned_to"], to)
                state["scanned_from"] = min(state["scanned_from"], frm)
                state["users"] = sorted(users)
                json.dump(state, open(sp, "w"))
            # --- 借り手の HF
            ulist = state["users"]
            res = multicall([(POOL, sel("getUserAccountData(address)") + encode(["address"], [u])) for u in ulist])
            near, borrowing = [], 0
            for u, (ok, ret) in zip(ulist, res):
                if not ok:
                    continue
                coll, debt, _, _, _, hf = decode(["uint256"] * 6, ret)
                if debt == 0:
                    continue
                borrowing += 1
                if hf / 1e18 < 1.05:
                    near.append({"user": u, "hf": round(hf / 1e18, 4), "debt_usd": round(debt / 1e8, 2), "coll_usd": round(coll / 1e8, 2)})
            near.sort(key=lambda r: r["hf"])
            now = datetime.now(timezone.utc)
            with open(np_, "a") as f:
                f.write(json.dumps({"ts": now.isoformat(), "borrowers": borrowing, "near": near[:30]}) + "\n")
            # --- 集計（通貨ごと）
            liqs = [json.loads(l) for l in open(lp)] if os.path.exists(lp) else []
            by = defaultdict(list)
            for l in liqs:
                by[l["collateral"]].append(l)
            per_asset = []
            for sym, ls in by.items():
                nets = sorted(l["net_usd_now"] for l in ls)
                per_asset.append({"collateral": sym, "liquidations": len(ls), "liquidators": len({l["liquidator"] for l in ls}),
                                  "top_share": round(Counter(l["liquidator"] for l in ls).most_common(1)[0][1] / len(ls), 2),
                                  "median_net_usd": nets[len(nets) // 2], "sum_net_usd": round(sum(nets), 0)})
            per_asset.sort(key=lambda r: -r["sum_net_usd"])
            gold = [l for l in liqs if l["collateral"].upper() in ("XAUT", "XAUT0", "PAXG")]
            st = {"updated": now.isoformat(), "head_block": head, "lookback_done": state["scanned_from"] <= head - LOOKBACK,
                  "scanned_days": round((state["scanned_to"] - state["scanned_from"]) * 12 / 86400, 1),
                  "reserves": len(info), "known_borrowers": len(ulist), "active_borrowers": borrowing,
                  "near_liquidation_hf_lt_1_05": len(near), "liquidations": len(liqs),
                  "liquidators": len({l["liquidator"] for l in liqs}),
                  "per_collateral": per_asset[:15],
                  "gold_liq_by_weekday_utc": dict(Counter(l["weekday_utc"] for l in gold)),
                  "gold_liq_by_hour_utc": dict(sorted(Counter(l["hour_utc"] for l in gold).items()))}
            json.dump(st, open(statp, "w"), indent=1, ensure_ascii=False)
        except Exception as e:  # noqa: BLE001
            print(json.dumps({"event": "error", "msg": str(e)[:300]}), flush=True)
            time.sleep(60)
            continue
        time.sleep(POLL_SEC)


if __name__ == "__main__":
    main()
