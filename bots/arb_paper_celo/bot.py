"""arb_paper_celo：atomic_arb_arb1 の循環裁定を Celo（OP Stack L2、chain id 42220）の Uniswap V3 に移した paper bot。

署名鍵を持たず、取引は一切送らない。2つのことを測る：
  A) 自分の機会：Celo の Uniswap V3（公式 deployments ページの Factory / QuoterV2）の活発なプールから 2〜3 ホップの循環を作り、
     ガス控除後にプラスになる瞬間を記録する（arb1 と同じ近似、QuoterV2 で検算）。ガスは CELO（ネイティブ、ERC20 としても 0x471E…a438）で払う。
  B) 実際に稼いでいる主体：見ているプールの Swap ログを取引ごとにまとめ、手元のトークンが減らずに増えた取引を「他者の循環裁定」として数える。
Celo の Uniswap V3 には V2 の allPairs が無いので、プール探索は「直近のブロックの V3 Swap ログを出したアドレス」→ factory() が
Uniswap V3 Factory のものだけを残す（＝実際に取引されているプールだけを見る）。1 時間ごと。
未対応：Velodrome V3・Ubeswap V3・Carbon DeFi（Bancor ArbFastLane が Celo で月数千件の裁定をしているとされる場所）・Mento。B で見えない取引が多ければ足す。
自己完結（共通ライブラリを import しない）。RPC は中継（http://127.0.0.1:8545/paper/celo）だけを使う。runner の単位（unit.py）として動く。
環境変数: POLL_SEC（既定 60）, RPC_URL
"""
import json
import math
import os
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

RPC_URL = os.environ.get("RPC_URL", "http://127.0.0.1:8545/paper/celo")
POLL_SEC = max(60, int(os.environ.get("POLL_SEC", "60")))
OUT_DIR = os.environ.get("OUT_DIR", os.path.dirname(os.path.abspath(__file__)))
# https://developers.uniswap.org/docs/protocols/v3/deployments/v3-celo-deployments（CELO mainnet）
V3_FACTORY = "0xafe208a311b21f13ef87e33a90049fc17a7acdec"
QUOTER_V2 = "0x82825d0554fa07f7fc52ab63c961f330fdefa8e8"
CELO = "0x471ece3750da237f93b8e339c536989b8978a438"  # ネイティブ CELO の ERC20 表現（ガス代の単位）
DISCOVER_BLOCKS, DISCOVER_CHUNK, MAX_POOLS = 3000, 1000, 120
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
V3_FEES = [100, 500, 3000, 10000]
CAP = 0.003
GAS_BASE, GAS_HOP = 120_000, 90_000
L1_FEE_WEI = 1 * 10**15  # OP Stack の L1 データ手数料の目安（CELO 建て、0.001 CELO）
MAX_V2_PAIRS = 400
TOP_TOKENS = 10
MAX_LOG_RANGE = 5000
LOG_WINDOW = 1000          # 1 回の eth_getLogs の範囲（公開 RPC の「block range greater than 1000」に合わせる。両端を含めて 1,000）
ZERO = "0x" + "00" * 20


def keccak_hex(s):
    k = keccak.new(digest_bits=256)
    k.update(s.encode())
    return k.digest()


def sel(sig):
    return keccak_hex(sig)[:4]


S = {n: sel(n) for n in ["tryAggregate(bool,(address,bytes)[])", "allPairsLength()", "allPairs(uint256)", "token0()",
                         "token1()", "getReserves()", "getPool(address,address,uint24)", "slot0()", "liquidity()",
                         "symbol()", "decimals()", "factory()", "fee()", "quoteExactInputSingle((address,address,uint256,uint24,uint160))"]}
assert S["tryAggregate(bool,(address,bytes)[])"].hex() == "bce38bd7", "selector self-check failed"
T_V2_SWAP = "0x" + keccak_hex("Swap(address,uint256,uint256,uint256,uint256,address)").hex()
T_V3_SWAP = "0x" + keccak_hex("Swap(address,address,int256,int256,uint160,uint128,int24)").hex()
HAS_MC = None


def rpc(method, params):
    for i in range(4):
        try:
            j = requests.post(RPC_URL, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                              timeout=30).json()
        except Exception as e:  # noqa: BLE001
            j = {"error": str(e)}
        if "error" not in j:
            return j["result"]
        if "no capacity" in str(j["error"]) and i < 3:
            time.sleep(3 * (i + 1))
            continue
        raise RuntimeError(str(j["error"])[:200])


def calls(cs):
    """[(to, data)] → [(ok, bytes)]。Multicall3 が無いチェーンなら 1 件ずつ eth_call する。"""
    global HAS_MC
    if HAS_MC is None:
        HAS_MC = rpc("eth_getCode", [MULTICALL3, "latest"]) not in ("0x", "0x0")
    out = []
    if HAS_MC:
        for i in range(0, len(cs), 200):
            data = S["tryAggregate(bool,(address,bytes)[])"] + encode(["bool", "(address,bytes)[]"], [False, cs[i:i + 200]])
            ret = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, "latest"])
            out += decode(["(bool,bytes)[]"], bytes.fromhex(ret[2:]))[0]
        return out
    for to, d in cs:
        try:
            out.append((True, bytes.fromhex(rpc("eth_call", [{"to": to, "data": "0x" + d.hex()}, "latest"])[2:])))
        except Exception:  # noqa: BLE001
            out.append((False, b""))
    return out


def a32(r):
    return decode(["address"], r[:32])[0].lower() if len(r) >= 32 else None


def u32(r):
    return decode(["uint256"], r[:32])[0] if len(r) >= 32 else None


def sym(r):
    try:
        return decode(["string"], r)[0][:16]
    except Exception:  # noqa: BLE001
        return r[:32].rstrip(b"\0").decode("latin1", "ignore")[:16] if r else "?"


def discover():
    """直近 DISCOVER_BLOCKS ブロックの V3 Swap ログから活発なプールを集め、Uniswap V3 Factory のものだけ残す。"""
    head = int(rpc("eth_blockNumber", []), 16)
    cnt = {}
    for frm in range(head - DISCOVER_BLOCKS + 1, head + 1, DISCOVER_CHUNK):
        try:
            logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(min(head, frm + DISCOVER_CHUNK - 1)),
                                        "topics": [T_V3_SWAP]}])
        except Exception:  # noqa: BLE001
            continue
        for lg in logs:
            a_ = lg["address"].lower()
            cnt[a_] = cnt.get(a_, 0) + 1
    cand = sorted(cnt, key=cnt.get, reverse=True)[:MAX_POOLS * 2]
    res = calls([(p, S[f]) for p in cand for f in ("factory()", "token0()", "token1()", "fee()")])
    pools, freq = [], {}
    for i, p in enumerate(cand):
        (okf, rf), (ok0, r0), (ok1, r1), (okfee, rfee) = res[4 * i:4 * i + 4]
        if not (okf and ok0 and ok1 and okfee) or a32(rf) != V3_FACTORY:
            continue
        t0, t1, f = a32(r0), a32(r1), u32(rfee)
        if not t0 or not t1 or not f:
            continue
        pools.append({"addr": p, "kind": "v3", "dex": f"univ3_{f}", "t0": t0, "t1": t1, "fee": f / 1e6})
        freq[t0] = freq.get(t0, 0) + cnt[p]
        freq[t1] = freq.get(t1, 0) + cnt[p]
        if len(pools) >= MAX_POOLS:
            break
    top = sorted(freq, key=freq.get, reverse=True)[:TOP_TOKENS]
    if CELO in freq and CELO not in top:
        top = [CELO] + top[:-1]
    toks = sorted({p["t0"] for p in pools} | {p["t1"] for p in pools})
    res = calls([(t, S[f]) for t in toks for f in ("symbol()", "decimals()")])
    meta = {}
    for i, t in enumerate(toks):
        meta[t] = {"sym": sym(res[2 * i][1]) if res[2 * i][0] else "?",
                   "dec": (u32(res[2 * i + 1][1]) if res[2 * i + 1][0] else None) or 18}
    return pools, meta, top, len(cnt)


def read_state(pools):
    cs = []
    for p in pools:
        cs += [(p["addr"], S["slot0()"]), (p["addr"], S["liquidity()"])] if p["kind"] == "v3" else \
              [(p["addr"], S["getReserves()"])]
    res = calls(cs)
    live, i = [], 0
    for p in pools:
        if p["kind"] == "v3":
            (ok1, r1), (ok2, r2) = res[i], res[i + 1]
            i += 2
            if not (ok1 and ok2) or len(r1) < 32:
                continue
            sq = decode(["uint160"], r1[:32])[0] / 2**96
            liq = decode(["uint128"], r2[:32])[0]
            if liq == 0 or sq == 0:
                continue
            r0, rr1 = liq / sq, liq * sq
        else:
            ok, r = res[i]
            i += 1
            if not ok or len(r) < 64:
                continue
            r0, rr1 = decode(["uint112", "uint112"], r[:64])
        if r0 > 0 and rr1 > 0:
            live.append({**p, "r0": float(r0), "r1": float(rr1)})
    return live


def out_amt(p, tin, x):
    rin, rout = (p["r0"], p["r1"]) if tin == p["t0"] else (p["r1"], p["r0"])
    if x > rin * CAP:
        return None
    xf = x * (1 - p["fee"])
    return xf * rout / (rin + xf)


def best_in(route, toks):
    rin = route[0]["r0"] if toks[0] == route[0]["t0"] else route[0]["r1"]
    lo, hi = 0.0, rin * CAP

    def f(x):
        y = x
        for p, t in zip(route, toks[:-1]):
            y = out_amt(p, t, y)
            if y is None:
                return -math.inf
        return y - x
    for _ in range(60):
        m1, m2 = lo + (hi - lo) / 3, hi - (hi - lo) / 3
        if f(m1) < f(m2):
            lo = m1
        else:
            hi = m2
    x = (lo + hi) / 2
    return x, f(x)


def cycles(pools, base):
    by = {}
    for p in pools:
        by.setdefault(p["t0"], []).append(p)
        by.setdefault(p["t1"], []).append(p)
    oth = lambda p, t: p["t1"] if t == p["t0"] else p["t0"]  # noqa: E731
    for p1 in by.get(base, []):
        x = oth(p1, base)
        for p2 in by.get(x, []):
            if p2 is p1:
                continue
            y = oth(p2, x)
            if y == base:
                yield (p1, p2), (base, x, base)
                continue
            for p3 in by.get(y, []):
                if p3 in (p1, p2) or oth(p3, y) != base:
                    continue
                yield (p1, p2, p3), (base, x, y, base)


def verify(route, toks, x):
    amt = int(x)
    for p, t in zip(route, toks[:-1]):
        tout = p["t1"] if t == p["t0"] else p["t0"]
        if p["kind"] == "v3":
            data = S["quoteExactInputSingle((address,address,uint256,uint24,uint160))"] + encode(
                ["(address,address,uint256,uint24,uint160)"], [(t, tout, amt, int(round(p["fee"] * 1e6)), 0)])
            amt = u32(bytes.fromhex(rpc("eth_call", [{"to": QUOTER_V2, "data": "0x" + data.hex()}, "latest"])[2:]))
        else:
            rin, rout = (p["r0"], p["r1"]) if t == p["t0"] else (p["r1"], p["r0"])
            amt = int(amt * 997 * rout // (rin * 1000 + amt * 997))
        if not amt:
            return 0
    return amt


def base_and_usd(live, meta, top):
    """基準トークン（CELO があればそれ、無ければ最も多く出るもの）と、その USD 価格（USD 系トークンとのプールから）。"""
    base = CELO if CELO in top else (top[0] if top else None)
    best = None
    for p in live:
        if base not in (p["t0"], p["t1"]):
            continue
        q = p["t1"] if p["t0"] == base else p["t0"]
        if "USD" not in meta.get(q, {}).get("sym", "").upper():
            continue
        rb, rq = (p["r0"], p["r1"]) if p["t0"] == base else (p["r1"], p["r0"])
        depth = rq / 10 ** meta[q]["dec"]
        px = (rq / 10 ** meta[q]["dec"]) / (rb / 10 ** meta[base]["dec"])
        if best is None or depth > best[0]:
            best = (depth, px)
    return base, (best[1] if best else None)


def get_logs(q, addrs, depth=0):
    """eth_getLogs を中継の各プロバイダの制限に合わせて取る（2026-12-13 の DeepSeek 判定 fix への対応）。
    - address 無しを拒むもの（allnodes/publicnode の -32701「Please specify an address」）→ address を 10 個ずつに分けて取る
    - address の数を 10 個までに制限するもの（-32602）→ 同じく 10 個ずつ
    - 範囲を制限するもの（drpc 無料枠「ranges over 100 blocks」など）→ 範囲を半分に割って取り直す（最小 100 ブロック）
    取れなかった区間は例外にする（呼び出し側が errors に数える）。"""
    try:
        return rpc("eth_getLogs", [q])
    except RuntimeError as e:
        msg = str(e).lower()
        frm, to = int(q["fromBlock"], 16), int(q["toBlock"], 16)
        if ("range" in msg or ("block" in msg and "limit" in msg)) and to - frm >= 100 and depth < 8:
            mid = (frm + to) // 2
            a = dict(q, toBlock=hex(mid))
            b = dict(q, fromBlock=hex(mid + 1))
            return get_logs(a, addrs, depth + 1) + get_logs(b, addrs, depth + 1)
        if ("address" in msg or "-32701" in msg or "-32602" in msg) and "address" not in q and addrs:
            out = []
            al = list(addrs)
            for i in range(0, len(al), 10):
                out += get_logs(dict(q, address=al[i:i + 10]), None, depth + 1)
            return out
        raise


def others_arbs(pools_by_addr, frm, to):
    """Swap ログを取引ごとにまとめ、手元のトークンが減らずにどれかが増えた取引（＝循環裁定）を返す。"""
    # 公開 RPC（publicnode）は address を 10 個までしか受け付けない（2026-12-13 13:15Z、全周回が -32602 で失敗）。
    # 小さいチェーンは Swap ログ自体が少ないので、address で絞らずに取り、下で手元のプールだけ残す。
    q = {"fromBlock": hex(frm), "toBlock": hex(to), "topics": [[T_V2_SWAP, T_V3_SWAP]]}
    if len(pools_by_addr) <= 10:
        q["address"] = list(pools_by_addr)
    logs = get_logs(q, list(pools_by_addr))
    by_tx = {}
    for lg in logs:
        p = pools_by_addr.get(lg["address"].lower())
        if not p:
            continue
        d = bytes.fromhex(lg["data"][2:])
        if lg["topics"][0] == T_V2_SWAP and len(d) >= 128:
            a0i, a1i, a0o, a1o = decode(["uint256"] * 4, d[:128])
            d0, d1 = a0o - a0i, a1o - a1i
        elif lg["topics"][0] == T_V3_SWAP and len(d) >= 64:
            x0, x1 = decode(["int256", "int256"], d[:64])
            d0, d1 = -x0, -x1
        else:
            continue
        t = by_tx.setdefault(lg["transactionHash"], {"n": 0, "delta": {}})
        t["n"] += 1
        t["delta"][p["t0"]] = t["delta"].get(p["t0"], 0) + d0
        t["delta"][p["t1"]] = t["delta"].get(p["t1"], 0) + d1
    out = []
    for h, t in by_tx.items():
        if t["n"] < 2:
            continue
        vals = t["delta"].values()
        if all(v >= 0 for v in vals) and any(v > 0 for v in vals):
            out.append((h, {k: v for k, v in t["delta"].items() if v > 0}, t["n"]))
    return out, len(logs)


def _count_kind(st, key, msg, keep=10):
    """エラーの種類（先頭 60 字）ごとに数える。種類が多すぎたら多い順に keep 個だけ残す。"""
    k = str(msg)[:60]
    ek = st.setdefault(key, {})
    ek[k] = ek.get(k, 0) + 1
    if len(ek) > keep:
        st[key] = dict(sorted(ek.items(), key=lambda kv: -kv[1])[:keep])


def new_ctx():
    """状態の初期化（runner の単位からも使う）。"""
    os.makedirs(OUT_DIR, exist_ok=True)
    log_path, stat_path = os.path.join(OUT_DIR, "paper.jsonl"), os.path.join(OUT_DIR, "stats.json")

    def log(rec):
        with open(log_path, "a") as f:
            f.write(json.dumps(rec) + "\n")
    st = {"started": time.time(), "chain": "celo", "polls": 0, "errors": 0, "polls_with_opp": 0, "opps": 0,
          "sum_best_usd": 0.0, "max_best_usd": 0.0, "verified_polls": 0, "verified_sum_usd": 0.0,
          "verified_max_usd": 0.0, "model_only_polls": 0, "pools": 0, "active_v3_addrs": 0,
          "others_arb_tx": 0, "others_profit_usd": 0.0, "others_bots": {}, "swap_logs": 0, "log_blocks_skipped": 0}
    return {"st": st, "log": log, "stat_path": stat_path, "pools": [], "meta": {}, "top": [], "t_disc": 0,
            "last_log_block": None}


def tick(c):
    """1周分（runner の単位からも呼ぶ）。"""
    st, log, stat_path = c["st"], c["log"], c["stat_path"]
    pools, meta, top, t_disc, last_log_block = c["pools"], c["meta"], c["top"], c["t_disc"], c["last_log_block"]
    try:
        c["stage"] = "discover"
        if time.time() - t_disc > 3600:
            pools, meta, top, n2 = discover()
            t_disc = time.time()
            st.update({"pools": len(pools), "active_v3_addrs": n2, "multicall3": HAS_MC,
                       "top_tokens": [meta.get(t, {}).get("sym") for t in top]})
            log({"ts": time.time(), "event": "discover", "pools": len(pools), "active_v3_addrs": n2,
                 "v3_pools": sum(p["kind"] == "v3" for p in pools), "top_tokens": st["top_tokens"]})
        c["stage"] = "read_state"
        live = read_state(pools)
        c["stage"] = "head_gas"
        head = int(rpc("eth_blockNumber", []), 16)
        gas_price = int(rpc("eth_gasPrice", []), 16)
        base, usd = base_and_usd(live, meta, top)
        unit_usd = (usd / 10 ** meta[base]["dec"]) if (base and usd) else None
        c["stage"] = "cycles"
        # A) 自分の機会
        best, pos = None, 0
        for route, toks in (cycles(live, base) if base else []):
            x, gross = best_in(route, toks)
            gas_wei = (GAS_BASE + GAS_HOP * len(route)) * gas_price * 1.1 + L1_FEE_WEI
            gas_base = gas_wei / 1e18 * 10 ** meta[base]["dec"] if base == CELO else 0.0
            net = gross - gas_base
            pos += net > 0
            if best is None or net > best[0]:
                best = (net, gross, gas_base, x, route, toks)
        st["polls"] += 1
        st["last_block"] = head
        vnet = None
        if pos and best:
            st["polls_with_opp"] += 1
            st["opps"] += pos
            bu = best[0] * unit_usd if unit_usd else 0.0
            st["sum_best_usd"] += bu
            st["max_best_usd"] = max(st["max_best_usd"], bu)
            try:
                vnet = verify(best[4], best[5], best[3]) - best[3] - best[2]
            except Exception as e:  # noqa: BLE001
                log({"ts": time.time(), "event": "verify_error", "msg": str(e)[:200]})
            if vnet is not None and vnet > 0:
                st["verified_polls"] += 1
                v = vnet * unit_usd if unit_usd else 0.0
                st["verified_sum_usd"] += v
                st["verified_max_usd"] = max(st["verified_max_usd"], v)
            else:
                st["model_only_polls"] += 1
        c["stage"] = "others"
        # B) 他者の循環裁定（実際に稼いでいる主体）
        if last_log_block is None:
            last_log_block = max(0, head - 1000)
        frm = last_log_block + 1
        if head - frm > MAX_LOG_RANGE:
            st["log_blocks_skipped"] += head - MAX_LOG_RANGE - frm
            frm = head - MAX_LOG_RANGE
        # 1,000 ブロックずつ取り、取れた窓まで last_log_block を進める（2026-12-14 02:40、ink と同じ修正）。
        # B の失敗は周回全体のエラーにせず log_errors に分ける（A の機会の測定を止めない）。
        arbs = []
        if pools and head >= frm:
            pba = {p["addr"]: p for p in pools}
            for w in range(frm, head + 1, LOG_WINDOW):
                wto = min(head, w + LOG_WINDOW - 1)
                try:
                    a, nlogs = others_arbs(pba, w, wto)
                except Exception as e:  # noqa: BLE001
                    st["log_errors"] = st.get("log_errors", 0) + 1
                    _count_kind(st, "log_error_kinds", str(e))
                    st["last_log_error"] = str(e)[:300]
                    break
                arbs += a
                st["swap_logs"] += nlogs
                last_log_block = wto
        for i, (h, gains, nswap) in enumerate(arbs):
            g_usd = 0.0
            for tok, v in gains.items():
                m = meta.get(tok, {})
                if tok == base and unit_usd:
                    g_usd += v * unit_usd
                elif "USD" in m.get("sym", "").upper():
                    g_usd += v / 10 ** m.get("dec", 18)
            tx_to = None
            if i < 5:
                try:
                    tx = rpc("eth_getTransactionByHash", [h]) or {}
                    tx_to = (tx.get("to") or "").lower()
                except Exception:  # noqa: BLE001
                    pass
            st["others_arb_tx"] += 1
            st["others_profit_usd"] = round(st["others_profit_usd"] + g_usd, 4)
            if tx_to:
                st["others_bots"][tx_to] = st["others_bots"].get(tx_to, 0) + 1
            log({"ts": time.time(), "event": "others_arb", "tx": h, "to": tx_to, "swaps": nswap,
                 "gain_usd": round(g_usd, 4), "gains": {meta.get(k, {}).get("sym", k): str(v) for k, v in gains.items()}})
        if len(st["others_bots"]) > 50:
            st["others_bots"] = dict(sorted(st["others_bots"].items(), key=lambda kv: -kv[1])[:50])
        if pos or st["polls"] % 30 == 0:
            log({"ts": time.time(), "block": head, "gas_price_gwei": round(gas_price / 1e9, 5),
                 "base": meta.get(base, {}).get("sym"), "base_usd": round(usd, 2) if usd else None,
                 "pools_live": len(live), "positive_cycles": pos,
                 "best_net_usd": round(best[0] * unit_usd, 4) if best and unit_usd else None,
                 "best_path": [f"{p['dex']}:{meta.get(p['t0'], {}).get('sym')}/{meta.get(p['t1'], {}).get('sym')}"
                               for p in best[4]] if best else None,
                 "verified_net_usd": round(vnet * unit_usd, 4) if vnet is not None and unit_usd else None})
        st.pop("last_error", None)
    except Exception as e:  # noqa: BLE001
        # 2026-12-14 02:40：17:15Z の stats で 111 周回中 63 エラーだが、成功した周回で last_error を消すため原因が見えなかった。
        # どの段階で何が起きたかを error_kinds（段階:先頭60字 → 回数）と last_error_at に残す。
        st["errors"] += 1
        st["last_error"] = str(e)[:300]
        st["last_error_at"] = int(time.time())
        _count_kind(st, "error_kinds", f"{c.get('stage', '?')}:{e}")
    with open(stat_path, "w") as f:
        json.dump(st, f, indent=1)
    c.update(pools=pools, meta=meta, top=top, t_disc=t_disc, last_log_block=last_log_block)
    return st


def main():
    c = new_ctx()
    while True:
        tick(c)
        time.sleep(POLL_SEC)


if __name__ == "__main__":
    main()
