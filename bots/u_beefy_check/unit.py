"""u_beefy_check（runner の単位）：keeper_paper_beefy の「Base で callReward 100 ドル超が放置」が本物かを、送信せずに確かめる。

DeepSeek の promote（2026-12-14 01:24 JST、Base の best_net 114 ドル）と objective の 02:05 の指示への対応。読むだけで、取引は送らない。
1) 今の上位：Base の active な strategy（keeper_paper_beefy が保存した strategies.json）の callReward() を読み、上位 TOP_N 件について
   eth_simulateV1 で [WETH.balanceOf(R), harvest(R), WETH.balanceOf(R)] を試算する（R は鍵の無いアドレス、署名なし）。
   → 呼んだ人に実際に入る WETH（call_fee_weth_sim）、ガス、revert の理由、harvest 中の Transfer。callReward() と比べて過大かが分かる。
   eth_simulateV1 が使えない提供元なら debug_traceCall（callTracer, withLog）、それも無理なら eth_call で revert かどうかだけ。
2) 過去の実績：同じ strategy の StratHarvest ログ（直近 BACK_BLOCKS）から取引ごとに receipt を読み、strategy から出た WETH のうち
   呼んだ人（tx.from、または harvester 契約の tx.to）に入った額＝実際の呼び出し報酬、ガス代（L2＋L1）、呼んだ人を集計する。
   → 実際に稼いでいる主体（Beefy の harvester 群か、外部か）と 1 回いくらかが分かる。
結果は wiki/status/beefy_check.json（qd-sync が wiki ブランチへ送る）。自己完結。RPC は中継の paper レーンだけ。
"""
import json
import time
from pathlib import Path

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

INTERVAL_SEC = 3600
ENABLED = True
RELAY = "http://127.0.0.1:8545/paper/base"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
STRATS_FILE = ROOT / "bots" / "keeper_paper_beefy" / "strategies.json"
WETH = "0x4200000000000000000000000000000000000006"
MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
PROBE = "0x00000000000000000000000000000000000c0FFE"   # 鍵の無いアドレス（試算の呼び出し元・報酬の受け取り先）
SUSPECTS = ["0xb5c2dfcdb21f8fadf8b933b8483d0a8ce32dae22", "0xe2f0dfb9cb845c56d24606f1ac9910fb73e0232d",
            "0x37d8e5c30868536de667a37224e5365f6399cde4"]
TOP_N = 6
BACK_BLOCKS = 43200        # Base は 2 秒／ブロック → 約 24 時間
LOG_WINDOW = 1000
MAX_RECEIPTS = 40
PRICE_API = "https://coins.llama.fi/prices/current/coingecko:ethereum"


def keccak_hex(s):
    k = keccak.new(digest_bits=256)
    k.update(s.encode())
    return k.digest()


def sel(sig):
    return keccak_hex(sig)[:4]


S = {n: sel(n) for n in ["tryAggregate(bool,(address,bytes)[])", "callReward()", "lastHarvest()", "harvest(address)",
                         "balanceOf(address)", "paused()", "native()", "vault()", "keeper()", "harvestOnDeposit()"]}
assert S["tryAggregate(bool,(address,bytes)[])"].hex() == "bce38bd7", "selector self-check failed"
T_TRANSFER = "0x" + keccak_hex("Transfer(address,address,uint256)").hex()
T_STRAT_HARVEST = "0x" + keccak_hex("StratHarvest(address,uint256,uint256)").hex()


def rpc(method, params):
    for i in range(3):
        try:
            j = requests.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                              timeout=60).json()
        except Exception as e:  # noqa: BLE001
            j = {"error": str(e)}
        if "error" not in j:
            return j["result"]
        if "no capacity" in str(j["error"]) and i < 2:
            time.sleep(5 * (i + 1))
            continue
        raise RuntimeError(str(j["error"])[:200])


def multicall(calls, batch=100):
    out = []
    for i in range(0, len(calls), batch):
        data = S["tryAggregate(bool,(address,bytes)[])"] + encode(["bool", "(address,bytes)[]"], [False, calls[i:i + batch]])
        ret = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, "latest"])
        out += decode(["(bool,bytes)[]"], bytes.fromhex(ret[2:]))[0]
    return out


def u(ret):
    return decode(["uint256"], ret[:32])[0] if ret and len(ret) >= 32 else None


def addr(ret):
    return ("0x" + ret[12:32].hex()) if ret and len(ret) >= 32 else None


def hexint(x):
    return int(x, 16) if isinstance(x, str) and len(x) > 2 else 0


def topic_addr(t):
    return "0x" + t[-40:].lower()


def transfers(logs, token=None, frm=None):
    """Transfer ログ → [(token, from, to, amount)]。"""
    out = []
    for lg in logs or []:
        tp = lg.get("topics") or []
        if len(tp) < 3 or tp[0].lower() != T_TRANSFER:
            continue
        tok, f, t = lg["address"].lower(), topic_addr(tp[1]), topic_addr(tp[2])
        if (token and tok != token.lower()) or (frm and f != frm.lower()):
            continue
        d = lg.get("data") or "0x"
        out.append((tok, f, t, int(d[2:66], 16) if len(d) >= 66 else 0))
    return out


def sim_calls(strat):
    bal = "0x" + (S["balanceOf(address)"] + encode(["address"], [PROBE])).hex()
    hv = "0x" + (S["harvest(address)"] + encode(["address"], [PROBE])).hex()
    return [{"from": PROBE, "to": WETH, "data": bal},
            {"from": PROBE, "to": strat, "data": hv, "gas": hex(20_000_000)},
            {"from": PROBE, "to": WETH, "data": bal}]


def parse_sim(res, strat):
    """eth_simulateV1 の結果 → 呼んだ人に入った WETH、ガス、成否、strategy から出た Transfer。"""
    calls = res[0]["calls"]
    b0, hv, b1 = calls[0], calls[1], calls[2]
    ok = hv.get("status") in ("0x1", 1, True)
    w0, w1 = hexint(b0.get("returnData")), hexint(b1.get("returnData"))
    outs = transfers(hv.get("logs"), frm=strat)
    return {"method": "simulateV1", "ok": ok, "error": (hv.get("error") or {}).get("message") if not ok else None,
            "gas_used": hexint(hv.get("gasUsed")), "call_fee_weth": (w1 - w0) / 1e18,
            "out_transfers": [{"token": t, "to": to, "amount": a} for t, _, to, a in outs[:12]]}


def flatten_trace(node, acc):
    acc += node.get("logs") or []
    for c in node.get("calls") or []:
        flatten_trace(c, acc)
    return acc


def parse_trace(tr, strat):
    logs = flatten_trace(tr, [])
    outs = transfers(logs, frm=strat)
    fee = sum(a for t, _, to, a in outs if t == WETH.lower() and to == PROBE.lower())
    return {"method": "debug_traceCall", "ok": not tr.get("error"), "error": tr.get("error"),
            "gas_used": hexint(tr.get("gasUsed")), "call_fee_weth": fee / 1e18,
            "out_transfers": [{"token": t, "to": to, "amount": a} for t, _, to, a in outs[:12]]}


def simulate(strat):
    errs = []
    try:
        res = rpc("eth_simulateV1", [{"blockStateCalls": [{"calls": sim_calls(strat)}], "traceTransfers": True,
                                      "validation": False}, "latest"])
        return parse_sim(res, strat)
    except Exception as e:  # noqa: BLE001
        errs.append("simulateV1: " + str(e)[:100])
    hv = sim_calls(strat)[1]
    try:
        tr = rpc("debug_traceCall", [hv, "latest", {"tracer": "callTracer", "tracerConfig": {"withLog": True}}])
        return dict(parse_trace(tr, strat), fallback_errors=errs)
    except Exception as e:  # noqa: BLE001
        errs.append("traceCall: " + str(e)[:100])
    try:
        rpc("eth_call", [hv, "latest"])
        return {"method": "eth_call", "ok": True, "call_fee_weth": None, "fallback_errors": errs}
    except Exception as e:  # noqa: BLE001
        return {"method": "eth_call", "ok": False, "error": str(e)[:200], "call_fee_weth": None, "fallback_errors": errs}


def strategy_info(strats):
    fields = ["callReward()", "lastHarvest()", "paused()", "native()", "vault()", "keeper()", "harvestOnDeposit()"]
    res = multicall([(s, S[f]) for s in strats for f in fields])
    out = {}
    for i, s in enumerate(strats):
        r = dict(zip(fields, res[i * len(fields):(i + 1) * len(fields)]))
        g = lambda f, fn: fn(r[f][1]) if r[f][0] else None  # noqa: E731
        out[s] = {"call_reward_weth": (g("callReward()", u) or 0) / 1e18, "last_harvest": g("lastHarvest()", u),
                  "paused": bool(g("paused()", u)) if r["paused()"][0] else None, "native": g("native()", addr),
                  "vault": g("vault()", addr), "keeper": g("keeper()", addr),
                  "harvest_on_deposit": bool(g("harvestOnDeposit()", u)) if r["harvestOnDeposit()"][0] else None}
    return out


def harvest_logs(strats, head):
    logs = []
    for b in range(head - BACK_BLOCKS, head + 1, LOG_WINDOW):
        logs += rpc("eth_getLogs", [{"fromBlock": hex(b), "toBlock": hex(min(head, b + LOG_WINDOW - 1)),
                                     "address": strats[:10], "topics": [T_STRAT_HARVEST]}])
    return logs


def parse_receipt(rc, tx, strat):
    """1 回の harvest の取引 → 呼んだ人、呼び出し報酬（WETH）、ガス代（ETH）。"""
    sender, to = (tx.get("from") or "").lower(), (tx.get("to") or "").lower()
    outs = transfers(rc.get("logs"), token=WETH, frm=strat)
    mine = {sender} | ({to} if to and to != strat.lower() else set())
    fee = sum(a for _, _, t, a in outs if t in mine)
    gas_eth = hexint(rc.get("gasUsed")) * hexint(rc.get("effectiveGasPrice")) / 1e18 + hexint(rc.get("l1Fee")) / 1e18
    return {"tx": rc.get("transactionHash"), "block": hexint(rc.get("blockNumber")), "strategy": strat,
            "from": sender, "to": to, "call_fee_weth": fee / 1e18, "gas_eth": gas_eth,
            "weth_out": [{"to": t, "amount": a / 1e18} for _, _, t, a in outs[:8]]}


def aggregate(rows):
    by, paid = {}, set()
    for r in rows:
        a = by.setdefault(r["from"], {"n": 0, "call_fee_weth": 0.0, "gas_eth": 0.0, "via": {}})
        a["n"] += 1
        a["call_fee_weth"] += r["call_fee_weth"]
        if not r.get("tx") or r["tx"] not in paid:      # 12-27：ガス代は取引ごとに 1 回（1 取引で複数の収穫がある）
            a["gas_eth"] += r["gas_eth"]
            paid.add(r.get("tx"))
        a["via"][r["to"]] = a["via"].get(r["to"], 0) + 1
    return dict(sorted(by.items(), key=lambda kv: -kv[1]["n"]))


def step(state):
    now = time.time()
    out = {"checked_at": time.strftime("%Y-%m-%d %H:%M JST", time.gmtime(now + 9 * 3600)), "chain": "base"}
    errors = 0
    try:
        eth_usd = requests.get(PRICE_API, timeout=30).json()["coins"]["coingecko:ethereum"]["price"]
    except Exception:  # noqa: BLE001
        eth_usd = None
    out["eth_usd"] = eth_usd
    try:
        strats = json.loads(STRATS_FILE.read_text())["chains"].get("base") or []
    except Exception:  # noqa: BLE001
        strats = []
    strats = list(dict.fromkeys([s.lower() for s in strats] + SUSPECTS))
    try:
        info = strategy_info(strats)
        top = sorted(info, key=lambda s: -info[s]["call_reward_weth"])[:TOP_N]
        head = int(rpc("eth_blockNumber", []), 16)
        blk = rpc("eth_getBlockByNumber", [hex(head), False])
        ts = int(blk["timestamp"], 16)
        sims = []
        for s in top:
            i = info[s]
            sim = simulate(s)
            fee = sim.get("call_fee_weth")
            sims.append({"strategy": s, **i, "call_reward_usd": eth_usd and round(i["call_reward_weth"] * eth_usd, 2),
                         "hours_since_harvest": round((ts - i["last_harvest"]) / 3600, 1) if i["last_harvest"] else None,
                         "sim": sim, "sim_fee_usd": round(fee * eth_usd, 2) if fee is not None and eth_usd else None,
                         "sim_vs_callreward": round(fee / i["call_reward_weth"], 3) if fee is not None and i["call_reward_weth"] else None})
        out["now_top"] = sims
    except Exception as e:  # noqa: BLE001
        errors += 1
        out["now_error"] = str(e)[:200]
        top, head = [], None
    try:
        if head:
            watch = list(dict.fromkeys(SUSPECTS + top))[:10]
            logs = harvest_logs(watch, head)
            rows, seen, unread = [], set(), 0
            for lg in logs[-MAX_RECEIPTS:]:
                h = lg["transactionHash"]
                if (h, lg["address"].lower()) in seen:       # 12-27：同じ取引の同じ strategy の 2 つ目のログは数えない
                    continue
                seen.add((h, lg["address"].lower()))
                rc = rpc("eth_getTransactionReceipt", [h])
                tx = rpc("eth_getTransactionByHash", [h])
                if not rc or not tx:                          # 12-27：読めない取引を報酬 0・ガス 0 にしない
                    unread += 1
                    continue
                r = parse_receipt(rc, tx, lg["address"].lower())
                r["harvester_topic"] = topic_addr(lg["topics"][1]) if len(lg.get("topics", [])) > 1 else None
                rows.append(r)
            out["past_harvests"] = {"strategies": watch, "blocks": BACK_BLOCKS, "logs": len(logs), "read": len(rows), "unread": unread,
                                    "by_sender": aggregate(rows), "rows": rows[-25:]}
    except Exception as e:  # noqa: BLE001
        errors += 1
        out["past_error"] = str(e)[:200]
    dest = ROOT / "wiki" / "status"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "beefy_check.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    sims = out.get("now_top") or []
    return {"errors": errors, "checked": len(sims),
            "sim_ok": sum(1 for x in sims if x["sim"].get("ok")),
            "max_sim_fee_usd": max([x["sim_fee_usd"] for x in sims if x.get("sim_fee_usd") is not None], default=None),
            "past_harvests": (out.get("past_harvests") or {}).get("read")}
