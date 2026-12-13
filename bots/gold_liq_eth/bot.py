"""gold_liq_eth: Aave v3（Ethereum）で XAUT・PAXG を担保にしている借り手を監視する paper bot。
署名鍵を持たず、取引は一切送信しない。記録するもの:
  1. 過去の清算（LiquidationCall）: いつ・誰が・いくら清算したか → 曜日・時刻の偏り（週末仮説）と競争相手の数
  2. 現在のポジション: ヘルスファクター（HF）と「金価格が何%下がれば清算されるか」
  3. 金の価格（Aave のオラクル）: 週末に止まり月曜に動くかどうか
環境変数: RPC_READ（既定 /paper/ethereum）, RPC_LOGS（既定 /research/ethereum）, POLL_SEC（既定 900）,
         LOOKBACK_BLOCKS（既定 2,000,000 ≒ 9か月）, OUT_DIR"""
import json
import os
import time
from collections import Counter
from datetime import datetime, timezone

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

RPC_READ = os.environ.get("RPC_READ", "http://127.0.0.1:8545/paper/ethereum")
RPC_LOGS = os.environ.get("RPC_LOGS", "http://127.0.0.1:8545/research/ethereum")
POLL_SEC = float(os.environ.get("POLL_SEC", "900"))
LOOKBACK = int(os.environ.get("LOOKBACK_BLOCKS", "2000000"))
OUT_DIR = os.environ.get("OUT_DIR", os.path.dirname(os.path.abspath(__file__)))

POOL = "0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2"          # Aave v3 Ethereum Core Pool
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
GOLD = {"XAUT": "0x68749665FF8D2d112Fa859AA293F07A622782F38",
        "PAXG": "0x45804880De22913dAFE09f4980848ECE6EcbAf78"}


def k256(b: bytes) -> bytes:
    h = keccak.new(digest_bits=256)
    h.update(b)
    return h.digest()


def sel(sig):
    return k256(sig.encode())[:4]


def topic(sig):
    return "0x" + k256(sig.encode()).hex()


T_SUPPLY = topic("Supply(address,address,address,uint256,uint16)")
T_LIQ = topic("LiquidationCall(address,address,address,uint256,uint256,address,bool)")
assert sel("tryAggregate(bool,(address,bytes)[])").hex() == "bce38bd7"


def rpc(url, method, params):
    r = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=30)
    j = r.json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


def call(to, data):
    return bytes.fromhex(rpc(RPC_READ, "eth_call", [{"to": to, "data": "0x" + data.hex()}, "latest"])[2:])


def multicall(calls):
    data = sel("tryAggregate(bool,(address,bytes)[])") + encode(["bool", "(address,bytes)[]"], [False, calls])
    return decode(["(bool,bytes)[]"], call(MULTICALL3, data))[0]


def pad(addr):
    return "0x" + "0" * 24 + addr[2:].lower()


def get_logs(topics, frm, to, state):
    """範囲を自動で調整しながら eth_getLogs を分割取得する（公開RPCの上限に合わせる）。"""
    out, cur = [], frm
    step = state.get("log_step", 5000)
    while cur <= to:
        end = min(to, cur + step - 1)
        try:
            out += rpc(RPC_LOGS, "eth_getLogs", [{"address": POOL, "topics": topics,
                                                   "fromBlock": hex(cur), "toBlock": hex(end)}])
            cur = end + 1
            step = min(50000, int(step * 1.5))
        except Exception:  # noqa: BLE001
            if step <= 200:
                raise
            step = max(200, step // 2)
            time.sleep(1)
    state["log_step"] = step
    return out


def reserve_info():
    lst = decode(["address[]"], call(POOL, sel("getReservesList()")))[0]
    listed = {s: a for s, a in GOLD.items() if a.lower() in {x.lower() for x in lst}}
    info = {}
    for s, a in listed.items():
        cfg = decode(["uint256"], call(POOL, sel("getConfiguration(address)") + encode(["address"], [a])))[0]
        rd = call(POOL, sel("getReserveData(address)") + encode(["address"], [a]))
        atoken = decode(["address"], rd[8 * 32:9 * 32])[0]
        info[s] = {"asset": a, "atoken": atoken, "ltv": (cfg & 0xFFFF) / 1e4,
                   "liq_threshold": ((cfg >> 16) & 0xFFFF) / 1e4, "liq_bonus": ((cfg >> 32) & 0xFFFF) / 1e4 - 1}
    provider = decode(["address"], call(POOL, sel("ADDRESSES_PROVIDER()")))[0]
    oracle = decode(["address"], call(provider, sel("getPriceOracle()")))[0]
    return info, oracle


def block_time(num, cache):
    if num not in cache:
        b = rpc(RPC_READ, "eth_getBlockByNumber", [hex(num), False])
        cache[num] = int(b["timestamp"], 16)
    return cache[num]


def load(path, default):
    try:
        return json.load(open(path))
    except Exception:  # noqa: BLE001
        return default


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    sp, lp, pp, statp = (os.path.join(OUT_DIR, f) for f in ("state.json", "liquidations.jsonl", "positions.jsonl", "stats.json"))
    state = load(sp, {"users": [], "scanned_to": None, "scanned_from": None, "liq_seen": []})
    info, oracle = reserve_info()
    print(json.dumps({"event": "start", "mode": "paper", "gold_reserves": info, "oracle": oracle}), flush=True)
    if not info:
        print(json.dumps({"event": "no_gold_reserve_listed"}), flush=True)
    gold_assets = {v["asset"].lower(): s for s, v in info.items()}
    tcache, users = {}, set(state["users"])
    while True:
        try:
            head = int(rpc(RPC_READ, "eth_blockNumber", []), 16)
            # --- 1) 新しい範囲と、まだ見ていない過去の範囲を少しずつ読む
            ranges = []
            if state["scanned_to"] is None:
                state["scanned_to"] = head
                state["scanned_from"] = head + 1
            if head > state["scanned_to"]:
                ranges.append((state["scanned_to"] + 1, head))
            target_from = head - LOOKBACK
            if state["scanned_from"] > target_from:
                lo = max(target_from, state["scanned_from"] - 100_000)   # 1周期で過去10万ブロックずつ遡る
                ranges.append((lo, state["scanned_from"] - 1))
            for frm, to in ranges:
                for sym, v in info.items():
                    for lg in get_logs([T_SUPPLY, pad(v["asset"])], frm, to, state):
                        users.add("0x" + lg["topics"][2][-40:])
                    for lg in get_logs([T_LIQ, pad(v["asset"])], frm, to, state):
                        key = lg["transactionHash"] + lg["logIndex"]
                        if key in state["liq_seen"]:
                            continue
                        state["liq_seen"].append(key)
                        debt_asset = "0x" + lg["topics"][2][-40:]
                        user = "0x" + lg["topics"][3][-40:]
                        debt_to_cover, coll_amt, liquidator, _ = decode(["uint256", "uint256", "address", "bool"],
                                                                         bytes.fromhex(lg["data"][2:]))
                        bn = int(lg["blockNumber"], 16)
                        ts = block_time(bn, tcache)
                        dt = datetime.fromtimestamp(ts, timezone.utc)
                        rec = {"block": bn, "ts": ts, "utc": dt.isoformat(), "weekday_utc": dt.strftime("%a"),
                               "hour_utc": dt.hour, "collateral": sym, "debt_asset": debt_asset, "user": user,
                               "liquidator": liquidator, "debt_to_cover_raw": str(debt_to_cover),
                               "collateral_raw": str(coll_amt), "tx": lg["transactionHash"]}
                        with open(lp, "a") as f:
                            f.write(json.dumps(rec) + "\n")
                        users.add(user)
            if ranges:
                state["scanned_to"] = max(state["scanned_to"], max(t for _, t in ranges))
                state["scanned_from"] = min(state["scanned_from"], min(f for f, _ in ranges))
            state["users"] = sorted(users)
            # --- 2) 現在のポジション
            ulist = state["users"]
            prices = {}
            for s, v in info.items():
                prices[s] = decode(["uint256"], call(oracle, sel("getAssetPrice(address)") + encode(["address"], [v["asset"]])))[0] / 1e8
            calls = []
            for u in ulist:
                calls.append((POOL, sel("getUserAccountData(address)") + encode(["address"], [u])))
                for s, v in info.items():
                    calls.append((v["atoken"], sel("balanceOf(address)") + encode(["address"], [u])))
            res = []
            for i in range(0, len(calls), 300):
                res += multicall(calls[i:i + 300])
            per = 1 + len(info)
            rows, at5, at10, borrowing = [], 0, 0, 0
            for j, u in enumerate(ulist):
                ok, ret = res[j * per]
                if not ok:
                    continue
                coll, debt, _, _, _, hf = decode(["uint256"] * 6, ret)
                if debt == 0:
                    continue
                borrowing += 1
                gold_w = 0.0
                gold_usd = 0.0
                for k, (s, v) in enumerate(info.items()):
                    ok2, r2 = res[j * per + 1 + k]
                    if ok2:
                        amt = decode(["uint256"], r2)[0] / 1e6 if s == "XAUT" else decode(["uint256"], r2)[0] / 1e18
                        usd = amt * prices[s]
                        gold_usd += usd
                        gold_w += usd * v["liq_threshold"]
                hfv = hf / 1e18
                debt_usd = debt / 1e8
                drop = (hfv - 1) * debt_usd / gold_w if gold_w > 0 else None   # 金だけが動いたときの清算までの下落率
                if drop is not None and drop < 0.05:
                    at5 += 1
                if drop is not None and drop < 0.10:
                    at10 += 1
                rows.append({"user": u, "hf": round(hfv, 4), "debt_usd": round(debt_usd, 2),
                             "coll_usd": round(coll / 1e8, 2), "gold_coll_usd": round(gold_usd, 2),
                             "gold_drop_to_liq": round(drop, 4) if drop is not None else None})
            now = datetime.now(timezone.utc)
            rows.sort(key=lambda r: r["gold_drop_to_liq"] if r["gold_drop_to_liq"] is not None else 9)
            with open(pp, "a") as f:
                f.write(json.dumps({"ts": now.isoformat(), "gold_prices": prices, "borrowers": borrowing,
                                    "nearest": rows[:10]}) + "\n")
            # --- 3) 集計
            liqs = [json.loads(l) for l in open(lp)] if os.path.exists(lp) else []
            st = {"updated": now.isoformat(), "head_block": head, "scanned_from": state["scanned_from"],
                  "lookback_done": state["scanned_from"] <= head - LOOKBACK, "gold_reserves": list(info),
                  "gold_prices_usd": prices, "known_suppliers": len(ulist), "borrowers": borrowing,
                  "within_5pct": at5, "within_10pct": at10,
                  "liquidations": len(liqs), "liquidators": len({l["liquidator"] for l in liqs}),
                  "liq_by_weekday_utc": dict(Counter(l["weekday_utc"] for l in liqs)),
                  "liq_by_hour_utc": dict(sorted(Counter(l["hour_utc"] for l in liqs).items())),
                  "top_liquidators": Counter(l["liquidator"] for l in liqs).most_common(5)}
            json.dump(st, open(statp, "w"), indent=1)
            json.dump(state, open(sp, "w"))
        except Exception as e:  # noqa: BLE001
            print(json.dumps({"event": "error", "msg": str(e)[:300]}), flush=True)
            time.sleep(60)
            continue
        time.sleep(POLL_SEC)


if __name__ == "__main__":
    main()
