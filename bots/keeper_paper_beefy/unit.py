"""keeper_paper_beefy（runner の単位）：Beefy の strategy.harvest(callFeeRecipient) の呼び出し報酬を、L2 を中心に 13 チェーンで paper で見張る。

仕組み（docs.beefy.finance developer-documentation/strategy-contract）：
  harvest() / harvest(address callFeeRecipient) は誰でも呼べる。呼ぶと貯まった報酬を売って複利に回し、手数料のうち
  call 分（収益の 0.01〜0.5%。標準は 0.05%）をネイティブトークンで呼んだ人に払う。いくら払われるかは
  view の callReward()（ネイティブ建て）で事前に読める。利益が無ければ払われないだけで、失うのはガス代だけ（gas_only）。
稼いでいる主体（2026-12-13 確認）：Sonic の StrategyMerkl 0x669e…AEf4 は Harvest 24 件が全部 0x03d9…8557 から約 1 日 1 回
  （sonicscan）。Polygon の StrategyCompoundV3 0xB19e…B14b も Harvest が続く（呼び出し元は未確認）。
  ＝主に Beefy 自身の harvester が 1 日 1 回程度呼ぶ。間が空く小さいチェーンの strategy で callReward がガス代を超える時間があるかを測る。

この単位は実資金を使わず、署名鍵を持たない。15 分ごとに、チェーンごとに：
  1) Beefy API（/vaults、12 時間ごと）の status=active の strategy の callReward()・lastHarvest() を Multicall3 で読む
  2) callReward の大きい上位 2 件だけ eth_estimateGas(harvest(0xdead)) でガスを見積もり、
     報酬 − ガス代 − L1 手数料 > MIN_NET_USD かつ ガス代 ≤ MAX_GAS_USD（live/limits.yaml の 1 回 0.50 ドル）なら shot
  3) lastHarvest が進んだ strategy＝誰かが harvest した。前回の callReward を「その人が受け取った額」として数え、
     StratHarvest(address indexed harvester, …) のログから呼んだ人を数える（＝実際に稼いでいる主体）。shot なら taken（何秒後か）
価格は DefiLlama の公開 API（coins.llama.fi）。自己完結（共通ライブラリを import しない）。RPC は中継の paper レーンだけ。
"""
import gc
import json
import time
from pathlib import Path

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545/paper/"
HERE = Path(__file__).resolve().parent
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
PROBE_FROM = "0x000000000000000000000000000000000000dEaD"
VAULTS_API = "https://api.beefy.finance/vaults"
PRICE_API = "https://coins.llama.fi/prices/current/"
MIN_NET_USD = 0.02
# 1 回の報酬がこれを超えたら「疑わしい」として shot に数えない（2026-12-14 の修正）。
# Beefy の call 手数料は収益の 0.05% が標準なので、報酬 5 ドル＝1 回の収益 1 万ドル。Base で 112 ドル（＝収益 22 万ドル）が
# 30 分以上誰にも取られずに残っていたのは、単位の読み違い（callReward が native 建てでない等）の可能性が高い。
SUSPECT_USD = 5.0
MAX_GAS_USD = 0.5          # live/limits.yaml の 1 回の上限（0.50 ドル）を超えるガスの機会は数えない
DEFAULT_GAS = 1_500_000
VAULT_REFRESH_SEC = 12 * 3600
MAX_STRATS = 400           # 1 チェーンで見る strategy の上限（RPC の節約）
LOG_CHUNK = 1000
MAX_HARVESTER_LOOKUPS = 3  # 1 チェーン 1 周回で呼んだ人を調べる件数
CHAINS = {  # Beefy の chain 名: (中継のチェーン名, ネイティブの coingecko id, L1 手数料の目安 USD)
    "arbitrum": ("arbitrum", "ethereum", 0.0),
    "base": ("base", "ethereum", 0.003),
    "optimism": ("optimism", "ethereum", 0.003),
    "polygon": ("polygon", "polygon-ecosystem-token", 0.0),
    "sonic": ("sonic", "sonic-3", 0.0),
    "linea": ("linea", "ethereum", 0.003),
    "avax": ("avalanche", "avalanche-2", 0.0),
    "mantle": ("mantle", "mantle", 0.003),
    "scroll": ("scroll", "ethereum", 0.003),
    "zksync": ("zksync", "ethereum", 0.0),
    "gnosis": ("gnosis", "xdai", 0.0),
    "bsc": ("bsc", "binancecoin", 0.0),
    "metis": ("metis", "metis-token", 0.003),
}


def keccak_hex(s):
    k = keccak.new(digest_bits=256)
    k.update(s.encode())
    return k.digest()


def sel(sig):
    return keccak_hex(sig)[:4]


S = {n: sel(n) for n in ["tryAggregate(bool,(address,bytes)[])", "callReward()", "lastHarvest()", "harvest(address)",
                         "native()", "balanceOf(address)"]}
assert S["tryAggregate(bool,(address,bytes)[])"].hex() == "bce38bd7", "selector self-check failed"
T_STRAT_HARVEST = "0x" + keccak_hex("StratHarvest(address,uint256,uint256)").hex()


def rpc(chain, method, params):
    for i in range(4):
        try:
            j = requests.post(RELAY + chain, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                              timeout=60).json()
        except Exception as e:  # noqa: BLE001
            j = {"error": str(e)}
        if "error" not in j:
            return j["result"]
        if "no capacity" in str(j["error"]) and i < 3:
            time.sleep(5 * (i + 1))
            continue
        raise RuntimeError(str(j["error"])[:200])


def multicall(chain, calls, batch=100):
    out = []
    for i in range(0, len(calls), batch):
        data = S["tryAggregate(bool,(address,bytes)[])"] + encode(["bool", "(address,bytes)[]"], [False, calls[i:i + batch]])
        ret = rpc(chain, "eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, "latest"])
        out += decode(["(bool,bytes)[]"], bytes.fromhex(ret[2:]))[0]
    return out


def u(ret):
    return decode(["uint256"], ret[:32])[0] if ret and len(ret) >= 32 else None


def prices(keys):
    try:
        r = requests.get(PRICE_API + ",".join(keys), timeout=30).json()["coins"]
        return {k.lower(): v["price"] for k, v in r.items()}
    except Exception:  # noqa: BLE001
        return {}


def pick_strategies(vaults):
    """Beefy API の /vaults から、見るチェーンの active な strategy を chain ごとに返す（TVL の順は API に無いので重複除去のみ）。"""
    out = {c: [] for c in CHAINS}
    for v in vaults if isinstance(vaults, list) else []:
        c, s = v.get("chain") or v.get("network"), (v.get("strategy") or "").lower()
        if c in out and v.get("status") == "active" and s.startswith("0x") and len(s) == 42 and s not in out[c]:
            out[c].append(s)
    return {c: lst[:MAX_STRATS] for c, lst in out.items()}


def load_strategies(now):
    f = HERE / "strategies.json"
    try:
        cached = json.loads(f.read_text())
        if now - cached.get("t", 0) < VAULT_REFRESH_SEC:
            return cached["chains"]
    except Exception:  # noqa: BLE001
        cached = None
    try:
        vaults = requests.get(VAULTS_API, timeout=60).json()
        chains = pick_strategies(vaults)
        del vaults
        gc.collect()   # /vaults は大きいので、必要な列だけ残してすぐ捨てる（サーバーのメモリ）
        f.write_text(json.dumps({"t": now, "chains": chains}))
        return chains
    except Exception:  # noqa: BLE001
        return cached["chains"] if cached else {}


def evaluate(call_reward_wei, native_usd, gas, gas_price_wei, l1_usd):
    """(報酬 USD, ガス代 USD, 純益 USD)。"""
    reward = call_reward_wei / 1e18 * native_usd
    gas_usd = gas * gas_price_wei / 1e18 * native_usd + l1_usd
    return reward, gas_usd, reward - gas_usd


def estimate_gas(chain, strat):
    data = S["harvest(address)"] + encode(["address"], [PROBE_FROM])
    try:
        return int(rpc(chain, "eth_estimateGas", [{"from": PROBE_FROM, "to": strat, "data": "0x" + data.hex()}]), 16), None
    except Exception as e:  # noqa: BLE001
        return DEFAULT_GAS, str(e)[:120]


def hexint(x):
    return int(x, 16) if isinstance(x, str) and len(x) > 2 else 0


def sim_fee(chain, strat):
    """eth_simulateV1 で [native.balanceOf(R), harvest(R), native.balanceOf(R)] を試算し、呼んだ人に実際に入る額（wei）を返す。
    2026-12-14 02:30 の u_beefy_check：Base の StrategyMerkl は callReward() が 0.083 WETH（122 ドル）なのに、試算で入るのは
    0.0000192 WETH（0.03 ドル、約 4,300 分の 1）。過去の実際の harvest（0x03d9964f…）も 0.0000102 WETH でガス代 0.0000197 ETH 未満。
    ＝ callReward() は当てにならないので、shot はこの試算の額で判定する。使えない提供元なら None（その場合は shot にしない）。"""
    try:
        nat = "0x" + multicall(chain, [(strat, S["native()"])])[0][1][12:32].hex()
        bal = "0x" + (S["balanceOf(address)"] + encode(["address"], [PROBE_FROM])).hex()
        hv = "0x" + (S["harvest(address)"] + encode(["address"], [PROBE_FROM])).hex()
        res = rpc(chain, "eth_simulateV1", [{"blockStateCalls": [{"calls": [
            {"from": PROBE_FROM, "to": nat, "data": bal},
            {"from": PROBE_FROM, "to": strat, "data": hv, "gas": hex(20_000_000)},
            {"from": PROBE_FROM, "to": nat, "data": bal}]}], "validation": False}, "latest"])
        c = res[0]["calls"]
        if c[1].get("status") not in ("0x1", 1, True):
            return None
        for x in (c[0], c[2]):   # 12-27：前後の残高が読めていないと差が全残高や 0 になる → 未確認
            if x.get("status", "0x1") not in ("0x1", 1, True) or len(x.get("returnData") or "") < 66:
                return None
        return max(0, hexint(c[2].get("returnData")) - hexint(c[0].get("returnData")))
    except Exception:  # noqa: BLE001
        return None


def harvesters(chain, strat, frm, to):
    out = []
    for b in range(frm, to + 1, LOG_CHUNK):
        logs = rpc(chain, "eth_getLogs", [{"fromBlock": hex(b), "toBlock": hex(min(to, b + LOG_CHUNK - 1)),
                                           "address": strat, "topics": [T_STRAT_HARVEST]}])
        out += ["0x" + lg["topics"][1][-40:] for lg in logs if len(lg.get("topics", [])) > 1]
    return out


def log_event(ev):
    with open(HERE / "paper.jsonl", "a") as f:
        f.write(json.dumps(ev) + "\n")


def step(state, now=None):
    now = now or time.time()
    strats = load_strategies(now)
    px = prices(sorted({f"coingecko:{g}" for _, g, _ in CHAINS.values()}))
    stats = state.setdefault("stats", {})
    last = state.setdefault("last", {})      # chain → {strat: [lastHarvest, callReward_usd]}
    shots = state.setdefault("shots", {})    # "chain:strat" → {t, net}
    heads = state.setdefault("heads", {})
    out = {"opportunities": 0, "positive": 0, "est_net_usd": 0.0, "errors": 0}
    for bc, (chain, gid, l1) in CHAINS.items():
        cs = stats.setdefault(bc, {"strategies": 0, "callreward_ok": 0, "cycles": 0, "shots": 0, "taken": 0,
                                   "taken_lag_sec": [], "still_open": 0, "harvests_seen": 0, "seen_reward_usd": 0.0,
                                   "best_net_usd": None, "harvesters": {}, "errors": 0})
        if "best_net_usd_unverified" not in cs:   # 12-27：前の best_net_usd は未確認の callReward が混ざるので、そちらへ移す
            cs["best_net_usd_unverified"], cs["best_net_usd"] = cs.get("best_net_usd"), None
        lst = strats.get(bc) or []
        cs["strategies"] = len(lst)
        nat = px.get(f"coingecko:{gid}")
        if not lst or not nat:
            continue
        try:
            head = int(rpc(chain, "eth_blockNumber", []), 16)
            gp = int(rpc(chain, "eth_gasPrice", []), 16)
            res = multicall(chain, [(s, S[f]) for s in lst for f in ("callReward()", "lastHarvest()")])
            cur = {}
            for i, s in enumerate(lst):
                (ok1, r1), (ok2, r2) = res[2 * i], res[2 * i + 1]
                if ok1 and u(r1) is not None:
                    cur[s] = [u(r2) if ok2 else None, u(r1)]
            cs["callreward_ok"] = len(cur)   # 0 なら callReward() の無い型ばかり（読み方を直す）
            prev = last.get(bc, {})
            # 3) harvest された strategy（lastHarvest が進んだ／無ければ callReward が半分以下に減った）
            lookups = 0
            for s, (lh, cr) in cur.items():
                if s not in prev:
                    continue
                plh, pcr_usd = prev[s]
                done = (lh is not None and plh is not None and lh > plh) or \
                       (lh is None and pcr_usd > 0 and cr / 1e18 * nat < pcr_usd * 0.5)
                if not done:
                    continue
                cs["harvests_seen"] += 1
                cs["seen_reward_usd"] = round(cs["seen_reward_usd"] + pcr_usd, 4)
                who = []
                if lookups < MAX_HARVESTER_LOOKUPS and heads.get(bc):
                    lookups += 1
                    try:
                        who = harvesters(chain, s, max(heads[bc] - 10, head - 20000), head)
                    except Exception:  # noqa: BLE001
                        who = []
                for w in who:
                    cs["harvesters"][w] = cs["harvesters"].get(w, 0) + 1
                sh = shots.pop(f"{bc}:{s}", None)
                if sh:
                    cs["taken"] += 1
                    cs["taken_lag_sec"] = (cs["taken_lag_sec"] + [int(now - sh["t"])])[-200:]
                log_event({"t": int(now), "chain": bc, "event": "taken" if sh else "seen", "strategy": s,
                           "reward_usd_before": round(pcr_usd, 4), "harvesters": who[:3],
                           "after_sec": int(now - sh["t"]) if sh else None})
            if len(cs["harvesters"]) > 20:
                cs["harvesters"] = dict(sorted(cs["harvesters"].items(), key=lambda kv: -kv[1])[:20])
            last[bc] = {s: [lh, round(cr / 1e18 * nat, 6)] for s, (lh, cr) in cur.items()}
            heads[bc] = head
            cs["cycles"] += 1
            # 2) 候補：callReward の大きい上位 2 件だけガスを見積もる
            for s in sorted(cur, key=lambda k: cur[k][1], reverse=True)[:2]:
                if cur[s][1] <= 0:
                    continue
                gas, why = estimate_gas(chain, s)
                sf = sim_fee(chain, s) if why is None else None
                cs["sim_ok"] = cs.get("sim_ok", 0) + (sf is not None)
                if sf is not None and cur[s][1] > 0:
                    cs["sim_ratio_last"] = round(sf / cur[s][1], 6)   # 試算の額 ÷ callReward()
                reward, gas_usd, net = evaluate(sf if sf is not None else cur[s][1], nat, gas, gp, l1)
                net = round(net, 4)
                key = f"{bc}:{s}"
                if reward > SUSPECT_USD and why is None:
                    cs["suspect"] = cs.get("suspect", 0) + 1
                    try:   # 報酬の建て（native()）を記録して、次の回に読み違いかどうか確かめる
                        nr = multicall(chain, [(s, S["native()"])])[0]
                        native = ("0x" + nr[1][12:32].hex()) if nr[0] and len(nr[1]) >= 32 else None
                    except Exception:  # noqa: BLE001
                        native = None
                    log_event({"t": int(now), "chain": bc, "event": "suspect", "strategy": s, "reward_usd": round(reward, 4),
                               "call_reward_raw": str(cur[s][1]), "native": native, "gas": gas, "est_net": net})
                    continue
                # 12-27：最高純益は、実際に入る額とガスを試算できたものだけ。試算できないものは別の欄
                k = "best_net_usd" if sf is not None and why is None else "best_net_usd_unverified"
                cs[k] = net if cs[k] is None else max(cs[k], net)
                if net > MIN_NET_USD and gas_usd <= MAX_GAS_USD and why is None and sf is not None and key not in shots:
                    shots[key] = {"t": now, "net": net}
                    cs["shots"] += 1
                    out["opportunities"] += 1
                    out["positive"] += 1
                    out["est_net_usd"] = round(out["est_net_usd"] + net, 4)
                    log_event({"t": int(now), "chain": bc, "event": "shot", "strategy": s, "reward_usd": round(reward, 4),
                               "call_reward_usd": round(cur[s][1] / 1e18 * nat, 4),
                               "gas": gas, "gas_usd": round(gas_usd, 4), "est_net": net})
                elif int(now) // INTERVAL_SEC % 4 == 0:
                    log_event({"t": int(now), "chain": bc, "event": "best", "strategy": s, "reward_usd": round(reward, 4),
                               "gas_usd": round(gas_usd, 4), "est_net": net, "estimate_error": why})
            cs["still_open"] = sum(1 for k in shots if k.startswith(bc + ":"))
            cs.pop("last_error", None)
        except Exception as e:  # noqa: BLE001
            cs["errors"] += 1
            out["errors"] += 1
            cs["last_error"] = str(e)[:200]
    stats["updated"] = int(now)
    (HERE / "stats.json").write_text(json.dumps(stats, indent=1))
    ch = {k: v for k, v in stats.items() if isinstance(v, dict)}
    out["best_net_usd"] = {k: v.get("best_net_usd") for k, v in ch.items()}
    out["best_net_usd_unverified"] = {k: v.get("best_net_usd_unverified") for k, v in ch.items()}
    out["still_open"] = sum(v.get("still_open", 0) for v in ch.values())
    out["harvests_seen"] = sum(v.get("harvests_seen", 0) for v in ch.values())
    out["strategies"] = sum(v.get("strategies", 0) for v in ch.values())
    return out
