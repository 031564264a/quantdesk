"""ds_scout_liq_newchains（runner の単位）：新興チェーンの清算イベントを「同じ回・同じ窓」で検証する。

判定役の指示（2026-12-14 の判定「DeepSeek への指示」6）への修正：
- 自然発生が 0 件でも「署名の検証が終わった」ことにしない。
  (1) 署名は keccak でローカルに作り、既知の topic0 と突き合わせる（selftest）。
  (2) 既知の公開清算イベント（notes/earners の証拠取引）を同じ回に receipt で読み、
      matched / shape_ok / shape_mismatch / receipt_ok を数える（control）。
  (3) 直近 25 ブロックの窓でも同じ 4 つの数を出す（window）。前回との差分を prev/now/delta で残す。
- 利益は receipt の ERC20 増減 × llama の実価格（confidence 0.9 以上）− 実測ガス
  （gasUsed × effectiveGasPrice × native 実価格）。価格が取れない取引は unpriced として positive に数えない。
- 新規の清算単位は作らない（計測だけ）。送信・署名・鍵・ファイル操作はしない。自己完結。
"""
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545"
LANE = "research"
CALLER = "ds_scout_liq_newchains"

CHAINS = ["mantle", "linea", "scroll", "zksync", "metis", "soneium", "ink", "sonic"]
WINDOW = 25
MAX_RECEIPTS = 6
MAX_PER_CHAIN = 3
DEADLINE_SEC = 45

TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

# shapes = (topics の本数, data のバイト数) の組。ABI の取り違えをここで検出する。
SIGS = [
    {"event": "LiquidationCall",
     "sig": "LiquidationCall(address,address,address,uint256,uint256,address,bool)",
     "known_topic0": "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286",
     "shapes": ((4, 96),)},
    {"event": "LiquidateBorrow",
     "sig": "LiquidateBorrow(address,address,uint256,address,uint256)",
     "known_topic0": "0x298637f684da70674f26509b10f07ec2fbc77a335ab1e7d6215a4b2484d8bb52",
     "shapes": ((3, 96), (1, 160))},
]

# notes/earners に記録された既知の公開清算イベント（同じ回に receipt で読む対照）
CONTROL_TXS = [
    ("mantle", "0x85c72ab7a05ffaa1aeb92ebb5a4dc815e3848d06744668a26a9921d4652ddb2b"),
    ("mantle", "0xdac04908ef761899e39918a78c8f9e2ca373b507684655c481364ce8706b519a"),
]

# ガス代を USD にするための native（wrapped）トークン。無いチェーンは gas 不明＝unpriced。
NATIVE = {
    "mantle": "0x78c1b0c915c4faa5fffa6cabf0219da63d7f4cb8",
    "linea": "0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f",
    "scroll": "0x5300000000000000000000000000000000000004",
    "zksync": "0x5aea5775959fbc2557cc8789bc1bf90a239d9a91",
    "metis": "0x420000000000000000000000000000000000000a",
    "soneium": "0x4200000000000000000000000000000000000006",
    "ink": "0x4200000000000000000000000000000000000006",
    "sonic": "0x039e2fb66102314ce7b64ce5ce3e48bc01915524",
}
LLAMA_CHAIN = {"zksync": "era"}


def _rpc(chain, method, params, timeout=15):
    r = requests.post("%s/%s/%s" % (RELAY, LANE, chain),
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result") if isinstance(j, dict) else None


def _shape_of(log, spec):
    tp = log.get("topics") or []
    data = str(log.get("data") or "")
    if not data.startswith("0x"):
        return "shape_mismatch"
    nbytes = (len(data) - 2) // 2
    for ntopics, nbytes_ok in spec["shapes"]:
        if len(tp) == ntopics and nbytes == nbytes_ok:
            ok = all(isinstance(t, str) and len(t) == 66 and t.startswith("0x") for t in tp)
            return "shape_ok" if ok else "shape_mismatch"
    return "shape_mismatch"


def _transfers(rc):
    out = []
    for log in rc.get("logs") or []:
        tp = log.get("topics") or []
        if len(tp) != 3 or str(tp[0]).lower() != TRANSFER_TOPIC:
            continue
        data = str(log.get("data") or "")
        if not data.startswith("0x") or len(data) < 66:
            continue
        try:
            raw = int(data[2:66], 16)
        except Exception:
            continue
        out.append((str(log.get("address") or "").lower(),
                    "0x" + str(tp[1])[-40:].lower(),
                    "0x" + str(tp[2])[-40:].lower(),
                    raw))
    return out


def _prices(pairs):
    pairs = [p for p in dict.fromkeys(pairs) if p and p[1]]
    if not pairs:
        return {}
    ids = ",".join("%s:%s" % (LLAMA_CHAIN.get(c, c), a) for c, a in pairs)
    try:
        j = requests.get("https://coins.llama.fi/prices/current/" + ids, timeout=15).json()
    except Exception:
        return {}
    out = {}
    for k, v in (j.get("coins") or {}).items():
        try:
            chain_key = str(k).split(":")[0]
            addr = str(k).split(":")[-1].lower()
            conf = v.get("confidence")
            if conf is not None and float(conf) < 0.9:
                continue
            out[(chain_key, addr)] = {"price": float(v["price"]), "decimals": int(v.get("decimals", 18))}
        except Exception:
            continue
    return out


def _gas_usd(chain, rc, prices):
    try:
        used = int(str(rc.get("gasUsed") or "0x0"), 16)
        price = int(str(rc.get("effectiveGasPrice") or "0x0"), 16)
    except Exception:
        return None
    if used <= 0:
        return 0.0
    if price <= 0:
        return None
    native = NATIVE.get(chain)
    if not native:
        return None
    p = prices.get((LLAMA_CHAIN.get(chain, chain), native))
    if not p:
        return None
    return used * price / 1e18 * p["price"]


def step(state):
    t0 = time.time()
    errors = 0

    # 1) 署名の自己検証：keccak で作った topic0 と既知の定数を突き合わせる
    selftest = []
    topic_list = []
    for spec in SIGS:
        h = "0x" + keccak.new(digest_bits=256, data=spec["sig"].encode()).hexdigest()
        spec["topic0"] = h
        ok = h.lower() == spec["known_topic0"].lower()
        selftest.append({"event": spec["event"], "topic0": h, "selftest_ok": ok})
        topic_list.append(h)
    by_topic = {s["topic0"].lower(): s for s in SIGS}
    selftest_ok = sum(1 for s in selftest if s["selftest_ok"])

    # 2) 対照：既知の公開清算イベントを同じ回に receipt で読む
    ctl = {"tried": 0, "receipt_ok": 0, "matched": 0, "shape_ok": 0, "shape_mismatch": 0, "detail": []}
    for chain, tx in CONTROL_TXS:
        if time.time() - t0 > DEADLINE_SEC:
            break
        ctl["tried"] += 1
        try:
            rc = _rpc(chain, "eth_getTransactionReceipt", [tx])
        except Exception:
            errors += 1
            continue
        if not rc:
            continue
        ctl["receipt_ok"] += 1
        for log in rc.get("logs") or []:
            tp = log.get("topics") or []
            if not tp:
                continue
            spec = by_topic.get(str(tp[0]).lower())
            if not spec:
                continue
            ctl["matched"] += 1
            sh = _shape_of(log, spec)
            ctl[sh] += 1
            ctl["detail"].append({"chain": chain, "tx": tx, "event": spec["event"], "shape": sh})

    # 3) 直近 WINDOW ブロックの窓（同じ 4 つの数）
    win = {"chains_ok": 0, "chains_failed": [], "blocks": 0, "matched": 0,
           "shape_ok": 0, "shape_mismatch": 0, "receipt_ok": 0, "heads": {}}
    events = []
    for chain in CHAINS:
        if time.time() - t0 > DEADLINE_SEC:
            break
        try:
            head = int(_rpc(chain, "eth_blockNumber", []), 16)
        except Exception:
            errors += 1
            win["chains_failed"].append(chain)
            continue
        win["heads"][chain] = head
        frm = head - WINDOW + 1 if head >= WINDOW else 0
        try:
            logs = _rpc(chain, "eth_getLogs",
                        [{"fromBlock": hex(frm), "toBlock": hex(head), "topics": [topic_list]}], timeout=20)
            win["chains_ok"] += 1
            win["blocks"] += WINDOW
        except Exception:
            errors += 1
            win["chains_failed"].append(chain)
            continue
        for log in logs or []:
            tp = log.get("topics") or []
            if not tp:
                continue
            spec = by_topic.get(str(tp[0]).lower())
            if not spec:
                continue
            win["matched"] += 1
            sh = _shape_of(log, spec)
            win[sh] += 1
            if sh == "shape_ok":
                events.append({"chain": chain, "log": log,
                               "tx": str(log.get("transactionHash") or "").lower()})

    # 4) 窓で見つかった清算の receipt（上限つき）
    picked, per_chain = [], {}
    for ev in events:
        if len(picked) >= MAX_RECEIPTS or time.time() - t0 > DEADLINE_SEC:
            break
        if not ev["tx"]:
            continue
        c = ev["chain"]
        if per_chain.get(c, 0) >= MAX_PER_CHAIN:
            continue
        per_chain[c] = per_chain.get(c, 0) + 1
        picked.append(ev)

    checked = []
    for ev in picked:
        try:
            rc = _rpc(ev["chain"], "eth_getTransactionReceipt", [ev["tx"]])
        except Exception:
            errors += 1
            continue
        if not rc:
            continue
        win["receipt_ok"] += 1
        sender = str(rc.get("from") or "").lower()
        to_addr = str(rc.get("to") or "").lower()
        cands = {a for a in (sender, to_addr) if a and a != "0x"}
        net_raw = {}
        for token, f, t, raw in _transfers(rc):
            if t in cands:
                net_raw[token] = net_raw.get(token, 0) + raw
            if f in cands:
                net_raw[token] = net_raw.get(token, 0) - raw
        net_raw = {k: v for k, v in net_raw.items() if v}
        checked.append({"chain": ev["chain"], "tx": ev["tx"], "rc": rc, "sender": sender,
                        "contract": str(ev["log"].get("address") or "").lower(), "net_raw": net_raw})

    pairs = []
    for c in checked:
        for tok in c["net_raw"]:
            pairs.append((c["chain"], tok))
        n = NATIVE.get(c["chain"])
        if n:
            pairs.append((c["chain"], n))
    prices = _prices(pairs)

    # 5) 実測の純益（価格が取れない取引は unpriced として positive に数えない）
    total_net, positive, unpriced = 0.0, 0, 0
    earn = {}
    for c in checked:
        chain = c["chain"]
        lk = LLAMA_CHAIN.get(chain, chain)
        gross, ok = 0.0, True
        for tok, raw in c["net_raw"].items():
            p = prices.get((lk, tok))
            if not p:
                ok = False
                continue
            gross += raw / float(10 ** p["decimals"]) * p["price"]
        gas = _gas_usd(chain, c["rc"], prices)
        if gas is None:
            ok = False
        if not ok:
            unpriced += 1
            continue
        net = gross - gas
        total_net += net
        if net > 0:
            positive += 1
        key = (chain, c["sender"])
        e = earn.setdefault(key, {"n": 0, "net": 0.0, "gas": 0.0, "txs": [], "contract": c["contract"]})
        e["n"] += 1
        e["net"] += net
        e["gas"] += gas
        e["txs"].append(c["tx"])

    earners = []
    for (chain, addr), v in sorted(earn.items(), key=lambda kv: -kv[1]["net"])[:10]:
        earners.append({
            "chain": chain,
            "address": addr,
            "contract": v["contract"],
            "method": "清算(LiquidationCall/LiquidateBorrow)を実行して担保を受け取る清算人（25ブロック窓の実測。24h外挿はしない）",
            "count_24h": v["n"],
            "est_profit_usd_24h": round(v["net"], 4),
            "gas_usd_avg": round(v["gas"] / v["n"], 6) if v["n"] else None,
            "speed_race": "unknown",
            "evidence_tx": v["txs"][:5],
        })

    # 6) 変更前後の比較（同じ 4 つの数を前回と突き合わせる）
    counts_now = {"matched": ctl["matched"] + win["matched"],
                  "shape_ok": ctl["shape_ok"] + win["shape_ok"],
                  "shape_mismatch": ctl["shape_mismatch"] + win["shape_mismatch"],
                  "receipt_ok": ctl["receipt_ok"] + win["receipt_ok"]}
    prev = state.get("counts") or {"matched": 0, "shape_ok": 0, "shape_mismatch": 0, "receipt_ok": 0}
    delta = {k: counts_now[k] - int(prev.get(k, 0)) for k in counts_now}
    state["counts"] = counts_now
    state["runs"] = int(state.get("runs", 0)) + 1

    return {
        "opportunities": counts_now["matched"],
        "est_net_usd": round(total_net, 4),
        "positive": positive,
        "errors": errors,
        "earners": earners,
        "latest": {
            "selftest_ok": selftest_ok,
            "selftest": selftest,
            "control": {k: ctl[k] for k in ("tried", "receipt_ok", "matched", "shape_ok", "shape_mismatch")},
            "control_detail": ctl["detail"],
            "window": win,
            "receipts_checked": len(checked),
            "unpriced": unpriced,
            "compare": {"prev": prev, "now": counts_now, "delta": delta},
            "runs": state["runs"],
        },
    }
