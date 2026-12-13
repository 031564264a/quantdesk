"""keeper_paper_convex（runner の単位）：Ethereum の Convex Booster の earmarkRewards を paper で見張る（Aura は 2026-12-13 に外した）。

仕組み：Booster.earmarkRewards(pid) は誰でも呼べる。呼ぶと、そのプールのゲージに貯まった報酬（Convex は CRV、Aura は BAL）を
受け取り、呼んだ人（msg.sender）に earmarkIncentive / FEE_DENOMINATOR を払う（keeper 報酬）。失うのはガス代だけ（gas_only）。
keeper_paper_aura（L2 の BoosterLite）と同じ手口を、Ethereum 本体と別プロトコル（Convex）に広げたもの。
Ethereum のガスが安い時（数 gwei 以下）に、報酬の大きいプールで報酬 > ガス代 になるかを測る。

この単位は実資金を使わず、署名鍵を持たない。30 分ごとに：
  1) 全プールの「呼べば受け取れる報酬」＝ gauge.claimable_tokens(staker) を Multicall3 で読む（非 view だが eth_call で読める）
  2) 報酬 × incentive × 価格 − ガス代（eth_estimateGas × gasPrice）> MIN_NET_USD のプールを shot として記録
  3) 次の周回で claimable が半分以下に減っていたら「誰かが earmark した」とみなし、shot なら taken（何秒後か）、
     そうでなくても seen として、呼んだ人の推定報酬を数える（＝実際に稼いでいる主体の量と頻度）
価格は DefiLlama の公開 API（coins.llama.fi）。自己完結（共通ライブラリを import しない）。RPC は中継の paper/ethereum だけ。
出典：Convex Booster 0xF403…AE31・VoterProxy 0x989A…AD80（docs.convexfinance.com contract-addresses）、
Aura Booster 0xA57b…B234（Aura 公式。オンチェーンで poolLength・staker が読めない時はその対象を止める）。
"""
import json
import time
from pathlib import Path

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545/paper/ethereum"
HERE = Path(__file__).resolve().parent
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
PROBE_FROM = "0x000000000000000000000000000000000000dEaD"
MIN_NET_USD = 0.5
DEFAULT_GAS = 900_000
TARGETS = {  # name: (Booster, 報酬トークンの coingecko id)
    "convex": ("0xF403C135812408BFbE8713b5A23a04b3D48AAE31", "curve-dao-token"),
    # aura は外した（2026-12-13）：Aura は AIP-78（2026-04-12 可決）で引き出しのみのモードに入り、earmark の対象が無い
    # （L2 の keeper_paper_aura も同じ理由で停止。notes/2026-12-13-2230-loop-relay-failover-liquity-gold.md）。
}
# claimable_tokens は非 view（ゲージの checkpoint を走らせる）で 1 件 10〜30 万ガス。50 件まとめると公開 RPC の
# eth_call のガス上限を超えて "out of gas"・切断になった（2026-12-13 13:30Z、cycles=0・errors=5）。10 件ずつ読む。
CLAIM_BATCH = 10
PRICE_API = "https://coins.llama.fi/prices/current/"


def sel(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return k.digest()[:4]


S = {n: sel(n) for n in ["tryAggregate(bool,(address,bytes)[])", "poolLength()", "poolInfo(uint256)", "staker()",
                         "earmarkIncentive()", "FEE_DENOMINATOR()", "claimable_tokens(address)", "earmarkRewards(uint256)"]}
assert S["tryAggregate(bool,(address,bytes)[])"].hex() == "bce38bd7", "selector self-check failed"
_meta = {}


def rpc(method, params):
    for i in range(4):
        try:
            j = requests.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=60).json()
        except Exception as e:  # noqa: BLE001
            j = {"error": str(e)}
        if "error" not in j:
            return j["result"]
        if "no capacity" in str(j["error"]) and i < 3:
            time.sleep(5 * (i + 1))
            continue
        raise RuntimeError(str(j["error"])[:200])


def multicall(calls, batch=50):
    out = []
    for i in range(0, len(calls), batch):
        data = S["tryAggregate(bool,(address,bytes)[])"] + encode(["bool", "(address,bytes)[]"], [False, calls[i:i + batch]])
        ret = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, "latest"])
        out += decode(["(bool,bytes)[]"], bytes.fromhex(ret[2:]))[0]
    return out


def u(ret):
    return decode(["uint256"], ret[:32])[0] if len(ret) >= 32 else None


def prices(keys):
    try:
        r = requests.get(PRICE_API + ",".join(keys), timeout=30).json()["coins"]
        return {k.lower(): v["price"] for k, v in r.items()}
    except Exception:  # noqa: BLE001
        return {}


def log_event(ev):
    with open(HERE / "paper.jsonl", "a") as f:
        f.write(json.dumps(ev) + "\n")


def setup(booster):
    if rpc("eth_getCode", [booster, "latest"]) in ("0x", "0x0", None):
        raise RuntimeError("no Booster code")
    r = multicall([(booster, S[n]) for n in ["poolLength()", "staker()", "earmarkIncentive()", "FEE_DENOMINATOR()"]])
    n, inc, den = u(r[0][1]), u(r[2][1]), u(r[3][1])
    staker = decode(["address"], r[1][1][:32])[0].lower() if len(r[1][1]) >= 32 else None
    if not n or not staker or not den:
        raise RuntimeError(f"booster read failed n={n} staker={staker} den={den}")
    res = multicall([(booster, S["poolInfo(uint256)"] + encode(["uint256"], [i])) for i in range(n)], batch=150)
    pools = {}
    for i, (ok, ret) in enumerate(res):
        if not ok or len(ret) < 192:
            continue
        _lp, _tok, gauge, _rew, _stash, shut = decode(["address", "address", "address", "address", "address", "bool"],
                                                       ret[:192])
        if not shut:
            pools[i] = gauge.lower()
    return {"staker": staker, "incentive": (inc or 0) / den, "pools": pools, "t": time.time()}


def estimate_gas(booster, pid):
    data = S["earmarkRewards(uint256)"] + encode(["uint256"], [pid])
    try:
        return int(rpc("eth_estimateGas", [{"from": PROBE_FROM, "to": booster, "data": "0x" + data.hex()}]), 16), None
    except Exception as e:  # noqa: BLE001
        return DEFAULT_GAS, str(e)[:120]


def step(state):
    now = time.time()
    state.setdefault("claim", {})
    state.setdefault("shots", {})
    stats = state.setdefault("stats", {})
    for gone in [k for k, v in stats.items() if isinstance(v, dict) and k not in TARGETS]:
        stats.pop(gone)   # 外した対象（aura）の古い成績を残さない
        state["claim"].pop(gone, None)
    px = prices([f"coingecko:{g}" for _, g in TARGETS.values()] + ["coingecko:ethereum"])
    eth = px.get("coingecko:ethereum")
    gp = int(rpc("eth_gasPrice", []), 16)
    out = {"opportunities": 0, "errors": 0, "gas_gwei": round(gp / 1e9, 3)}
    for name, (booster, gid) in TARGETS.items():
        cs = stats.setdefault(name, {"pools": 0, "cycles": 0, "shots": 0, "taken": 0, "taken_lag_sec": [], "still_open": 0,
                                     "earmarks_seen": 0, "seen_reward_usd": 0.0, "best_net_usd": None, "errors": 0})
        try:
            if name not in _meta or now - _meta[name]["t"] > 6 * 3600:
                _meta[name] = setup(booster)
                cs["pools"] = len(_meta[name]["pools"])
                cs["incentive"] = _meta[name]["incentive"]
                cs.pop("disabled", None)
            m = _meta[name]
            tok_usd = px.get(f"coingecko:{gid}")
            pids = list(m["pools"])
            res = multicall([(m["pools"][p], S["claimable_tokens(address)"] + encode(["address"], [m["staker"]])) for p in pids],
                            batch=CLAIM_BATCH)
            claim = {p: (u(ret) or 0) / 1e18 for p, (ok, ret) in zip(pids, res) if ok}
            cs["claimable_ok"] = len(claim)
            cs["claimable_total"] = round(sum(claim.values()), 2)
            prev = state["claim"].get(name, {})
            for p, before in prev.items():
                now_c = claim.get(int(p))
                if now_c is None or before <= 0 or now_c > before * 0.5:
                    continue
                rew = before * m["incentive"]
                cs["earmarks_seen"] += 1
                if tok_usd:
                    cs["seen_reward_usd"] = round(cs["seen_reward_usd"] + rew * tok_usd, 4)
                sh = state["shots"].pop(f"{name}:{p}", None)
                if sh:
                    cs["taken"] += 1
                    cs["taken_lag_sec"] = (cs["taken_lag_sec"] + [int(now - sh["t"])])[-200:]
                log_event({"t": int(now), "target": name, "event": "taken" if sh else "seen", "pid": int(p),
                           "claimable_before": round(before, 4), "reward_tok": round(rew, 6),
                           "reward_usd": round(rew * tok_usd, 4) if tok_usd else None,
                           "after_sec": int(now - sh["t"]) if sh else None})
            state["claim"][name] = {str(p): v for p, v in claim.items()}
            cs["cycles"] += 1
            if not claim or not tok_usd or not eth:
                continue
            # 報酬の大きい上位3プールだけガスを見積もる（RPC の節約）
            for top in sorted(claim, key=claim.get, reverse=True)[:3]:
                reward_usd = claim[top] * m["incentive"] * tok_usd
                gas, why = estimate_gas(booster, top)
                gas_usd = gas * gp / 1e18 * eth
                net = round(reward_usd - gas_usd, 4)
                cs["best_net_usd"] = net if cs["best_net_usd"] is None else max(cs["best_net_usd"], net)
                key = f"{name}:{top}"
                if net > MIN_NET_USD and key not in state["shots"] and why is None:
                    state["shots"][key] = {"t": now, "net": net}
                    cs["shots"] += 1
                    out["opportunities"] += 1
                    log_event({"t": int(now), "target": name, "event": "shot", "pid": top, "gauge": m["pools"][top],
                               "claimable": round(claim[top], 4), "reward_usd": round(reward_usd, 4), "gas": gas,
                               "gas_gwei": round(gp / 1e9, 3), "gas_usd": round(gas_usd, 4), "est_net": net})
                elif int(now) // INTERVAL_SEC % 4 == 0:
                    log_event({"t": int(now), "target": name, "event": "best", "pid": top, "claimable": round(claim[top], 4),
                               "reward_usd": round(reward_usd, 4), "gas_usd": round(gas_usd, 4), "est_net": net,
                               "estimate_error": why})
            cs["still_open"] = sum(1 for k in state["shots"] if k.startswith(name + ":"))
            cs.pop("last_error", None)
        except Exception as e:  # noqa: BLE001
            cs["errors"] += 1
            out["errors"] += 1
            cs["last_error"] = str(e)[:200]
            if name not in _meta:
                cs["disabled"] = cs["last_error"]
    stats["updated"] = int(now)
    (HERE / "stats.json").write_text(json.dumps(stats, indent=1))
    out["best_net_usd"] = {k: v.get("best_net_usd") for k, v in stats.items() if isinstance(v, dict)}
    out["still_open"] = sum(v.get("still_open", 0) for v in stats.values() if isinstance(v, dict))
    out["earmarks_seen"] = sum(v.get("earmarks_seen", 0) for v in stats.values() if isinstance(v, dict))
    return out
