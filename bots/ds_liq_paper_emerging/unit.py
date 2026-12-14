"""ds_liq_paper_emerging（paper 単位）: 新興 L2 の Aave v3 互換プールの清算を、読むだけで見積もる。

まねた相手: notes/earners/mode-0x96fc3ca1.md の清算人（LiquidationCall を繰り返す）。
手口: Borrow ログ（topic0 のみ・アドレス絞り込みなし）でプールと借り手を見つけ、
      getUserAccountData で HF<1 を判定し、実測ボーナス(pool.getConfiguration の bits 32..47)と
      実測ガス(eth_gasPrice)で純益を見積もる。
送信・署名・鍵・ファイル書き込みはしない。runner が渡す state(dict) にだけ保存する。
"""
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_liq_paper_emerging"
LANE = "research"
CHAINS = ["linea", "zksync", "metis", "mode", "scroll"]
WINDOW = 400
CHUNK = 200
CHAINS_PER_STEP = 2
MAX_USERS_PER_CHAIN = 8
WATCH_MAX = 250
GAS_LIMIT = 500000
SWAP_COST = 0.003
DEDUPE_SEC = 3600
OPPS_MAX = 40


def _keccak(b):
    k = keccak.new(digest_bits=256)
    k.update(b)
    return k.hexdigest()


def topic0(sig):
    return "0x" + _keccak(sig.encode())


def selector(sig):
    return "0x" + _keccak(sig.encode())[:8]


T_LIQ = topic0("LiquidationCall(address,address,address,uint256,uint256,address,bool)")
T_BORROW = topic0("Borrow(address,address,address,uint256,uint8,uint256,uint16)")
SEL_UAD = selector("getUserAccountData(address)")
SEL_UCONF = selector("getUserConfiguration(address)")
SEL_RESERVES = selector("getReservesList()")
SEL_CONF = selector("getConfiguration(address)")


def rpc(chain, method, params, timeout=12):
    r = requests.post(RELAY + "/" + LANE + "/" + chain,
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j.get("result")


def eth_call(chain, to, data):
    return rpc(chain, "eth_call", [{"to": to, "data": data}, "latest"]) or "0x"


def words(hexdata, n=None):
    s = hexdata[2:] if hexdata.startswith("0x") else hexdata
    if len(s) % 64:
        s = s[:len(s) - (len(s) % 64)]
    out = [s[i:i + 64] for i in range(0, len(s), 64)]
    if n is not None:
        out = out + ["0" * 64] * max(0, n - len(out))
        out = out[:n]
    return out


def addr_arg(a):
    return a.lower().replace("0x", "")[-40:].rjust(64, "0")


def eth_price():
    try:
        r = requests.get("https://coins.llama.fi/prices/current/coingecko:ethereum", timeout=10)
        return float(r.json()["coins"]["coingecko:ethereum"]["price"])
    except Exception:  # noqa: BLE001
        return 3000.0


def get_logs(chain, topics, frm, to, deadline):
    """getLogs を分割して読む。上限エラーが出たら分割幅を半分にして同じ範囲をやり直す。"""
    out, chunk, errs, b = [], CHUNK, 0, frm
    while b <= to and time.time() < deadline:
        e = min(b + chunk - 1, to)
        try:
            res = rpc(chain, "eth_getLogs",
                      [{"fromBlock": hex(b), "toBlock": hex(e), "topics": topics}], timeout=20)
            out.extend(res or [])
            b = e + 1
        except Exception:  # noqa: BLE001
            errs += 1
            chunk = max(25, chunk // 2)
            if errs > 4:
                break
    return out, errs


def resolve_races(opps, chain, liq_logs):
    """既に記録した機会が実際に清算されたかを見て、先に出せたか(won/lost)を決める。"""
    seen = {}
    for lg in liq_logs:
        try:
            topics = lg.get("topics") or []
            if len(topics) < 4:
                continue
            pool = lg["address"].lower()
            user = "0x" + topics[3][-40:].lower()
            seen[(pool, user)] = (int(lg["blockNumber"], 16), lg.get("transactionHash"))
        except Exception:  # noqa: BLE001
            continue
    for o in opps:
        if o.get("chain") != chain or o.get("race") != "unknown":
            continue
        hit = seen.get((o.get("pool"), o.get("user")))
        if hit:
            o["winner_block"] = hit[0]
            o["winner_tx"] = hit[1]
            o["race"] = "won" if hit[0] > int(o.get("detect_block") or 0) else "lost"


def step(state):
    t_start = time.time()
    deadline = t_start + 45
    errors = 0
    opps = state.setdefault("opps", [])
    seen = state.setdefault("seen", {})
    res_cache = state.setdefault("reserves", {})
    watch_all = state.setdefault("watch", {})
    rot = int(state.get("rot", 0) or 0)
    chains = [CHAINS[(rot + i) % len(CHAINS)] for i in range(min(CHAINS_PER_STEP, len(CHAINS)))]
    state["rot"] = (rot + CHAINS_PER_STEP) % len(CHAINS)

    eth_usd = eth_price()
    new_opps, net_sum, positive = [], 0.0, 0
    scanned, gwei = {}, {}
    now = int(time.time())

    for chain in chains:
        if time.time() > deadline:
            break
        info = {"from": 0, "to": 0, "borrow_logs": 0, "liq_logs": 0, "watch": 0,
                "checked": 0, "hf_below_1": 0}
        try:
            latest = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception:  # noqa: BLE001
            errors += 1
            info["error"] = "blockNumber"
            scanned[chain] = info
            continue
        frm = max(0, latest - WINDOW)
        info["from"], info["to"] = frm, latest
        try:
            gp = int(rpc(chain, "eth_gasPrice", []), 16)
        except Exception:  # noqa: BLE001
            gp = 10 ** 9
            errors += 1
        gwei[chain] = round(gp / 1e9, 6)
        gas_usd = GAS_LIMIT * gp * eth_usd / 1e18

        bl, e1 = get_logs(chain, [T_BORROW], frm, latest, deadline)
        ll, e2 = get_logs(chain, [T_LIQ], frm, latest, deadline)
        errors += e1 + e2
        info["borrow_logs"] = len(bl)
        info["liq_logs"] = len(ll)

        resolve_races(opps, chain, ll)

        cand = {}
        for lg in bl:
            try:
                pool = lg["address"].lower()
                topics = lg.get("topics") or []
                if len(topics) >= 4:
                    user = "0x" + topics[3][-40:].lower()
                else:
                    data = (lg.get("data") or "0x")[2:]
                    user = "0x" + data[24:64].lower()
                cand[(pool, user)] = {"pool": pool, "user": user,
                                     "block": int(lg["blockNumber"], 16)}
            except Exception:  # noqa: BLE001
                continue

        watch = watch_all.setdefault(chain, {})
        for it in cand.values():
            watch[it["pool"] + ":" + it["user"]] = {"pool": it["pool"], "user": it["user"],
                                                     "ts": now}
        if len(watch) > WATCH_MAX:
            keep = sorted(watch.items(), key=lambda kv: -int(kv[1].get("ts", 0)))[:WATCH_MAX]
            watch_all[chain] = dict(keep)
            watch = watch_all[chain]
        info["watch"] = len(watch)

        fresh = sorted(cand.values(), key=lambda v: -v["block"])[:MAX_USERS_PER_CHAIN]
        fresh_keys = {(v["pool"], v["user"]) for v in fresh}
        olds = [v for v in sorted(watch.values(), key=lambda v: -int(v.get("ts", 0)))
                if (v["pool"], v["user"]) not in fresh_keys][:MAX_USERS_PER_CHAIN]
        check = (fresh + [{"pool": v["pool"], "user": v["user"], "block": latest} for v in olds])[:MAX_USERS_PER_CHAIN]

        for it in check:
            if time.time() > deadline:
                break
            pool, user = it["pool"], it["user"]
            info["checked"] += 1
            try:
                w = words(eth_call(chain, pool, SEL_UAD + addr_arg(user)), 6)
                coll = int(w[0], 16) / 1e8
                debt = int(w[1], 16) / 1e8
                hf = int(w[5], 16) / 1e18
            except Exception:  # noqa: BLE001
                errors += 1
                continue
            if debt <= 0 or hf >= 1e18:
                continue
            info["hf_below_1"] += 1

            bonus = 1.05
            try:
                uconf = int(eth_call(chain, pool, SEL_UCONF + addr_arg(user)), 16)
                idx = None
                for i in range(255, 127, -1):
                    if (uconf >> i) & 1:
                        idx = i - 128
                        break
                rkey = chain + ":" + pool
                rl = res_cache.get(rkey)
                if rl is None:
                    rw = words(eth_call(chain, pool, SEL_RESERVES))
                    n = int(rw[0], 16) if rw else 0
                    rl = ["0x" + x[-40:] for x in rw[1:1 + min(n, max(0, len(rw) - 1))]]
                    res_cache[rkey] = rl
                if idx is not None and idx < len(rl):
                    conf = int(eth_call(chain, pool, SEL_CONF + addr_arg(rl[idx])), 16)
                    b = ((conf >> 32) & 0xFFFF) / 10000.0
                    if 1.0 < b < 1.5:
                        bonus = b
            except Exception:  # noqa: BLE001
                errors += 1

            repay = min(debt * 0.5, (coll / bonus) if bonus > 0 else 0.0)
            seized = repay * bonus
            swap_cost = seized * SWAP_COST
            net = seized - repay - swap_cost - gas_usd

            rec = {"chain": chain, "pool": pool, "user": user, "hf": round(hf, 6),
                   "collateral_usd": round(coll, 4), "debt_usd": round(debt, 4),
                   "repay_usd": round(repay, 4), "bonus": round(bonus, 4),
                   "gas_usd": round(gas_usd, 6), "net_usd": round(net, 6),
                   "detect_block": int(it.get("block") or latest), "winner_block": None,
                   "winner_tx": None, "race": "unknown", "ts": now}

            dkey = chain + ":" + pool + ":" + user
            is_new = (now - int(seen.get(dkey, 0))) >= DEDUPE_SEC
            seen[dkey] = now
            if is_new:
                new_opps.append(rec)
                net_sum += net
                if net > 0:
                    positive += 1
                opps.append(rec)

        scanned[chain] = info

    if len(opps) > OPPS_MAX:
        state["opps"] = opps[-OPPS_MAX:]
        opps = state["opps"]
    if len(seen) > 4000:
        keep = sorted(seen.items(), key=lambda kv: -int(kv[1]))[:4000]
        state["seen"] = dict(keep)

    races = {"won": 0, "lost": 0, "unknown": 0}
    for o in opps:
        r = o.get("race", "unknown")
        races[r] = races.get(r, 0) + 1

    return {"errors": errors,
            "opportunities": len(new_opps),
            "est_net_usd": round(net_sum, 6),
            "positive": positive,
            "chains": scanned,
            "gas_gwei": gwei,
            "eth_usd": eth_usd,
            "races": races,
            "opportunities_detail": opps[-12:],
            "note": "新興チェーンの Aave v3 互換プールの清算を、Borrow ログ(topic0 のみ)から見つけた借り手の "
                    "getUserAccountData(HF<1)で拾う。純益=min(債務×50%,担保/ボーナス)×(ボーナス−1)−売却コスト30bps"
                    "−実測ガス(500k gas×eth_gasPrice×ETH価格)。ボーナスは pool.getConfiguration の bits32..47 の実測、"
                    "価格は coins.llama.fi。割り込み(サンドイッチ/フロントラン)はしない。race は同じ user の "
                    "LiquidationCall が検出ブロックより後に出たら won、同じ以前なら lost。"}
