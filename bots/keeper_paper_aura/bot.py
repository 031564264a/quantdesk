"""keeper_paper_aura：Aura Finance（Balancer の上乗せ報酬）の L2 版 BoosterLite の earmarkRewards を paper で見張る。

仕組み：BoosterLite.earmarkRewards(pid, zroPaymentAddress) は誰でも呼べる。呼ぶと、そのプールのゲージに貯まった BAL を
受け取り、呼んだ人に earmarkIncentive / FEE_DENOMINATOR（既定 0.5%）を払う（keeper 報酬）。失うのはガス代だけ（gas_only）。
L2 では手数料を L1 に送るため LayerZero の手数料（msg.value）が要ることがある（Basescan の実例：約 0.0013〜0.0015 ETH）。

この bot は実資金を使わず、署名鍵を持たない。15 分ごとに：
  1) 全プールの「呼べば受け取れる BAL」＝ gauge.claimable_tokens(staker) を Multicall3 でまとめて読む
  2) 報酬（BAL × incentive × BAL 価格）− ガス代（eth_estimateGas × gasPrice）− LZ 手数料 > MIN_NET_USD のプールを
     「撃っていたら」として shot を記録する
  3) 次の周回で claimable が半分以下に減っていたら「誰かが earmark した」とみなし、shot なら taken（何秒後か）、
     そうでなくても seen として、その時に呼んだ人が受け取った報酬の推定額を数える（＝実際に稼いでいる主体の量）
価格は DefiLlama の公開 API（coins.llama.fi）。取れない時は USD を出さずトークン量だけ記録する。
自己完結（共通ライブラリを import しない）。RPC は中継（http://127.0.0.1:8545/paper/<chain>）だけを使う。
環境変数: POLL_SEC（既定 900）, MIN_NET_USD（既定 0.05）, RELAY（既定 http://127.0.0.1:8545）
"""
import json
import os
import time
from pathlib import Path

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

RELAY = os.environ.get("RELAY", "http://127.0.0.1:8545")
POLL_SEC = max(60, int(os.environ.get("POLL_SEC", "900")))
MIN_NET_USD = float(os.environ.get("MIN_NET_USD", "0.05"))
HERE = Path(__file__).resolve().parent
BOOSTER = "0x98Ef32edd24e2c92525E59afc4475C1242a30184"  # aurafinance/aura-contracts tasks/deploy/*-config.ts（全 L2 で同じ）
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
PROBE_FROM = "0x000000000000000000000000000000000000dEaD"  # eth_estimateGas の送り元（残高は使わない）
LZ_FEE_NATIVE = 0.0015       # msg.value が要る時の LZ 手数料の目安（Basescan の実例）。ETH 以外のチェーンは USD 換算で同額とみなす
L1_FEE_USD = {"base": 0.01, "optimism": 0.01}
DEFAULT_GAS = 1_200_000
CHAINS = {  # name: (DefiLlama のチェーン名, ネイティブトークンの coingecko id)
    "arbitrum": ("arbitrum", "ethereum"),
    "base": ("base", "ethereum"),
    "optimism": ("optimism", "ethereum"),
    "polygon": ("polygon", "polygon-ecosystem-token"),
    "gnosis": ("xdai", "xdai"),
    "avalanche": ("avax", "avalanche-2"),
}
PRICE_API = "https://coins.llama.fi/prices/current/"


def sel(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return k.digest()[:4]


S = {n: sel(n) for n in ["tryAggregate(bool,(address,bytes)[])", "poolLength()", "poolInfo(uint256)", "staker()",
                         "crv()", "earmarkIncentive()", "FEE_DENOMINATOR()", "claimable_tokens(address)",
                         "earmarkRewards(uint256,address)"]}
assert S["tryAggregate(bool,(address,bytes)[])"].hex() == "bce38bd7", "selector self-check failed"


def rpc(chain, method, params):
    for i in range(4):
        try:
            j = requests.post(f"{RELAY}/paper/{chain}", json={"jsonrpc": "2.0", "id": 1, "method": method,
                                                               "params": params}, timeout=60).json()
        except Exception as e:  # noqa: BLE001
            j = {"error": str(e)}
        if "error" not in j:
            return j["result"]
        if "no capacity" in str(j["error"]) and i < 3:
            time.sleep(5 * (i + 1))
            continue
        raise RuntimeError(str(j["error"])[:200])


def multicall(chain, calls):
    out = []
    for i in range(0, len(calls), 150):
        data = S["tryAggregate(bool,(address,bytes)[])"] + encode(["bool", "(address,bytes)[]"], [False, calls[i:i + 150]])
        ret = rpc(chain, "eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, "latest"])
        out += decode(["(bool,bytes)[]"], bytes.fromhex(ret[2:]))[0]
    return out


def u(ret):
    return decode(["uint256"], ret[:32])[0] if len(ret) >= 32 else None


def addr(ret):
    return decode(["address"], ret[:32])[0].lower() if len(ret) >= 32 else None


def prices(keys):
    try:
        r = requests.get(PRICE_API + ",".join(keys), timeout=30).json()["coins"]
        return {k.lower(): v["price"] for k, v in r.items()}
    except Exception:  # noqa: BLE001
        return {}


def load(path, default):
    try:
        return json.loads(path.read_text())
    except Exception:  # noqa: BLE001
        return default


def log_event(ev):
    with open(HERE / "paper.jsonl", "a") as f:
        f.write(json.dumps(ev) + "\n")


def setup(chain):
    """BoosterLite の存在確認とプール一覧。通らないチェーンは止める（stats に理由を残す）。"""
    if rpc(chain, "eth_getCode", [BOOSTER, "latest"]) in ("0x", "0x0", None):
        raise RuntimeError("no BoosterLite code")
    r = multicall(chain, [(BOOSTER, S[n]) for n in ["poolLength()", "staker()", "crv()", "earmarkIncentive()",
                                                     "FEE_DENOMINATOR()"]])
    n, staker, crv, inc, den = u(r[0][1]), addr(r[1][1]), addr(r[2][1]), u(r[3][1]), u(r[4][1])
    if not n or not staker or not crv or not den:
        raise RuntimeError(f"booster read failed n={n} staker={staker} crv={crv}")
    res = multicall(chain, [(BOOSTER, S["poolInfo(uint256)"] + encode(["uint256"], [i])) for i in range(n)])
    pools = {}
    for i, (ok, ret) in enumerate(res):
        if not ok or len(ret) < 192:
            continue
        lp, tok, gauge, rew, stash, shut = decode(["address", "address", "address", "address", "address", "bool"], ret[:192])
        if not shut:
            pools[i] = gauge.lower()
    return {"staker": staker, "crv": crv, "incentive": (inc or 0) / den, "pools": pools, "t": time.time()}


def estimate_gas(chain, pid):
    data = S["earmarkRewards(uint256,address)"] + encode(["uint256", "address"], [pid, "0x" + "00" * 20])
    try:
        g = int(rpc(chain, "eth_estimateGas", [{"from": PROBE_FROM, "to": BOOSTER, "data": "0x" + data.hex()}]), 16)
        return g, False, None
    except Exception as e:  # noqa: BLE001
        return DEFAULT_GAS, True, str(e)[:120]


def main():
    state = load(HERE / "state.json", {"claim": {}, "shots": {}})
    stats = load(HERE / "stats.json", {"chains": {}, "errors": 0})
    print(json.dumps({"event": "start", "mode": "paper", "booster": BOOSTER, "chains": list(CHAINS)}), flush=True)
    meta = {}
    while True:
        now = time.time()
        px = prices([f"coingecko:{g}" for _, g in CHAINS.values()] + [f"coingecko:balancer"])
        bal_usd = px.get("coingecko:balancer")
        for chain, (_, native) in CHAINS.items():
            cs = stats["chains"].setdefault(chain, {"pools": 0, "cycles": 0, "shots": 0, "taken": 0, "taken_lag_sec": [],
                                                    "still_open": 0, "earmarks_seen": 0, "seen_reward_usd": 0.0,
                                                    "seen_reward_bal": 0.0, "best_net_usd": None, "needs_value": 0,
                                                    "errors": 0})
            try:
                if chain not in meta or now - meta[chain]["t"] > 6 * 3600:
                    meta[chain] = setup(chain)
                    cs["pools"] = len(meta[chain]["pools"])
                    cs["incentive"] = meta[chain]["incentive"]
                    cs.pop("disabled", None)
                m = meta[chain]
                pids = list(m["pools"])
                res = multicall(chain, [(m["pools"][p], S["claimable_tokens(address)"] + encode(["address"], [m["staker"]]))
                                        for p in pids])
                claim = {p: (u(ret) or 0) / 1e18 for p, (ok, ret) in zip(pids, res) if ok}
                cs["claimable_ok"] = len(claim)  # 0 ならゲージに claimable_tokens が無い（読み方を直す）
                cs["claimable_total_bal"] = round(sum(claim.values()), 4)
                prev = state["claim"].get(chain, {})
                # 3) 減ったプール＝誰かが earmark した（または移行）。その時の報酬の推定額を数える
                for p, before in prev.items():
                    now_c = claim.get(int(p))
                    if now_c is None or before <= 0 or now_c > before * 0.5:
                        continue
                    rew_bal = before * m["incentive"]
                    cs["earmarks_seen"] += 1
                    cs["seen_reward_bal"] = round(cs["seen_reward_bal"] + rew_bal, 6)
                    if bal_usd:
                        cs["seen_reward_usd"] = round(cs["seen_reward_usd"] + rew_bal * bal_usd, 4)
                    key = f"{chain}:{p}"
                    sh = state["shots"].pop(key, None)
                    if sh:
                        cs["taken"] += 1
                        cs["taken_lag_sec"] = (cs["taken_lag_sec"] + [int(now - sh["t"])])[-200:]
                    log_event({"t": int(now), "chain": chain, "event": "taken" if sh else "seen", "pid": int(p),
                               "claimable_before_bal": round(before, 4), "reward_bal": round(rew_bal, 6),
                               "reward_usd": round(rew_bal * bal_usd, 4) if bal_usd else None,
                               "after_sec": int(now - sh["t"]) if sh else None})
                state["claim"][chain] = {str(p): v for p, v in claim.items()}
                # 2) 候補：報酬の大きい順に上位1つだけガスを見積もる（RPC の節約）
                if not claim or not bal_usd:
                    cs["cycles"] += 1
                    continue
                top = max(claim, key=claim.get)
                reward_usd = claim[top] * m["incentive"] * bal_usd
                gas, needs_value, why = estimate_gas(chain, top)
                gp = int(rpc(chain, "eth_gasPrice", []), 16)
                nat = px.get(f"coingecko:{native}") or 0
                gas_usd = gas * gp / 1e18 * nat + L1_FEE_USD.get(chain, 0.0)
                lz_usd = LZ_FEE_NATIVE * (px.get("coingecko:ethereum") or 0) if needs_value else 0.0
                net = round(reward_usd - gas_usd - lz_usd, 4)
                cs["needs_value"] += needs_value
                cs["best_net_usd"] = net if cs["best_net_usd"] is None else max(cs["best_net_usd"], net)
                cs["cycles"] += 1
                key = f"{chain}:{top}"
                if net > MIN_NET_USD and key not in state["shots"]:
                    state["shots"][key] = {"t": now, "net": net}
                    cs["shots"] += 1
                    log_event({"t": int(now), "chain": chain, "event": "shot", "pid": top, "gauge": m["pools"][top],
                               "claimable_bal": round(claim[top], 4), "reward_usd": round(reward_usd, 4),
                               "gas": gas, "gas_usd": round(gas_usd, 4), "lz_usd": round(lz_usd, 4), "est_net": net,
                               "estimate_error": why})
                elif int(now) // POLL_SEC % 4 == 0:
                    log_event({"t": int(now), "chain": chain, "event": "best", "pid": top,
                               "claimable_bal": round(claim[top], 4), "reward_usd": round(reward_usd, 4),
                               "gas_usd": round(gas_usd, 4), "lz_usd": round(lz_usd, 4), "est_net": net,
                               "estimate_error": why})
                cs["still_open"] = sum(1 for k in state["shots"] if k.startswith(chain + ":"))
                cs.pop("last_error", None)
            except Exception as e:  # noqa: BLE001
                cs["errors"] += 1
                cs["last_error"] = str(e)[:200]
                if chain not in meta:
                    cs["disabled"] = cs["last_error"]
        stats["updated"] = int(now)
        stats["bal_usd"] = bal_usd
        (HERE / "state.json").write_text(json.dumps(state))
        (HERE / "stats.json").write_text(json.dumps(stats, indent=1))
        time.sleep(POLL_SEC)


if __name__ == "__main__":
    main()
