"""ds_repeat_call_bsc_9f84（fix）：BSC で反復して利益を出している 0x9f842adb の手口をまねる計測単位。

まねる相手：notes/earners/bsc-0x9f842adb.md（plausible、価格付き 12/14 件、中央値 +0.3558 ドル、プラス率 75%）。
earner 0x9f842adbf9c98c6bff81c8f3b8f79836df32f7e7 が 0x2fba633d7b9bfe947cfa7d2d86aef05014b41024 へ
selector 0x50e003be 等を繰り返し送っている。同じ呼び出しを paper で測り、利益が出た回を数える。

直した点（判定役 19:20、P21）：前の版は getLogs の fromBlock が toBlock より大きくなることがあり
（range [head, head-666]）、8 回で 51 エラー・ログ 0 件だった。窓は常に head-240〜head に収め、
提供元が「直近 N ブロックだけ」と断ったら窓を狭めて 1 回だけやり直す。

利益＝earner の ERC20 純増×llama 実価格＋ネイティブ増分−実測ガス（gasUsed×effectiveGasPrice）。
読み取りのみ・自己完結。
"""
import requests

INTERVAL_SEC = 300
ENABLED = True
CALLER = "ds_repeat_call_bsc_9f84"
RELAY = "http://127.0.0.1:8545"
CHAIN = "bsc"
EARNER = "0x9f842adbf9c98c6bff81c8f3b8f79836df32f7e7"
TARGETS = ["0x2fba633d7b9bfe947cfa7d2d86aef05014b41024"]
SELECTORS = ["0x50e003be", "0x4b3499cb", "0x65b0433d"]
WINDOW = 240
MAX_TX = 20
TIMEOUT = 15
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
WBNB = "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c"


def rpc(method, params):
    r = requests.post(f"{RELAY}/paper/{CHAIN}", headers={"X-QD-Caller": CALLER},
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      timeout=TIMEOUT)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j.get("result")


def head_block():
    return int(rpc("eth_blockNumber", []), 16)


def logs_window(frm, to):
    """窓を取る。提供元が直近 N ブロック制限を言ったら窓を狭めて 1 回だけやり直す。"""
    if frm > to:
        frm = to
    try:
        return rpc("eth_getLogs", [{"address": TARGETS, "fromBlock": hex(frm), "toBlock": hex(to)}]), None
    except Exception as e:  # noqa: BLE001
        msg = str(e).lower()
        if any(k in msg for k in ("latest", "limit", "range", "blocks", "too many", "exceed")):
            frm2 = max(frm, to - 100)
            return rpc("eth_getLogs", [{"address": TARGETS, "fromBlock": hex(frm2), "toBlock": hex(to)}]), "window_shrunk"
        raise


def price_coins(addrs):
    """llama の実価格（api.llama.fi だけ）。"""
    out = {}
    uniq = [a.lower() for a in dict.fromkeys(addrs) if a]
    for i in range(0, len(uniq), 20):
        keys = ",".join(f"{CHAIN}:{a}" for a in uniq[i:i + 20])
        try:
            j = requests.get(f"https://coins.llama.fi/prices/current/{keys}", timeout=TIMEOUT).json()
        except Exception:  # noqa: BLE001
            continue
        for k, v in (j.get("coins") or {}).items():
            try:
                out[k.split(":", 1)[-1].lower()] = float(v.get("price") or 0)
            except Exception:  # noqa: BLE001
                continue
    return out


def token_decimals(addr, cache):
    a = addr.lower()
    if a in cache:
        return cache[a]
    d = 18
    try:
        r = rpc("eth_call", [{"to": a, "data": "0x313ce567"}, "latest"])
        if r and r != "0x":
            v = int(r, 16)
            if 0 < v <= 36:
                d = v
    except Exception:  # noqa: BLE001
        d = 18
    cache[a] = d
    return d


def step(state):
    errors = 0
    try:
        head = head_block()
    except Exception:  # noqa: BLE001
        return {"chain": CHAIN, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1}

    frm = int(state.get("cursor") or 0)
    if frm <= 0 or frm > head or head - frm > WINDOW:
        frm = max(0, head - WINDOW)
    frm = max(0, min(frm, head))
    to = head

    logs, window_note = [], None
    try:
        logs, window_note = logs_window(frm, to)
    except Exception:  # noqa: BLE001
        errors += 1
        logs = []

    seen = set(state.get("seen") or [])
    hashes = []
    for lg in logs or []:
        h = (lg.get("transactionHash") or "").lower()
        if h and h not in seen and h not in hashes:
            hashes.append(h)
    hashes = hashes[-MAX_TX:]
    state["seen"] = list(dict.fromkeys((state.get("seen") or []) + hashes))[-400:]

    excluded = {"sender_not_earner": 0, "target_other": 0, "rpc_tx": 0}
    flows = []
    tokens = set()
    for h in hashes:
        try:
            tx = rpc("eth_getTransactionByHash", [h])
            rc = rpc("eth_getTransactionReceipt", [h])
        except Exception:  # noqa: BLE001
            excluded["rpc_tx"] += 1
            errors += 1
            continue
        if not tx or not rc:
            excluded["rpc_tx"] += 1
            continue
        if (tx.get("from") or "").lower() != EARNER:
            excluded["sender_not_earner"] += 1
            continue
        if TARGETS and (tx.get("to") or "").lower() not in TARGETS:
            excluded["target_other"] += 1
            continue

        amt = {}
        for lg in rc.get("logs") or []:
            topics = lg.get("topics") or []
            if not topics or topics[0].lower() != TRANSFER or len(topics) < 3:
                continue
            t = (lg.get("address") or "").lower()
            f = "0x" + topics[1][-40:]
            to_a = "0x" + topics[2][-40:]
            try:
                v = int(lg.get("data") or "0x0", 16)
            except Exception:  # noqa: BLE001
                continue
            if f.lower() == EARNER:
                amt[t] = amt.get(t, 0) - v
            if to_a.lower() == EARNER:
                amt[t] = amt.get(t, 0) + v

        try:
            native = int(tx.get("value") or "0x0", 16)
        except Exception:  # noqa: BLE001
            native = 0
        try:
            gas_used = int(rc.get("gasUsed") or "0x0", 16)
            gp = int(rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0", 16)
            native -= gas_used * gp
        except Exception:  # noqa: BLE001
            gas_used = 0

        tokens.update(amt.keys())
        flows.append((h, rc, amt, native, gas_used))

    prices = price_coins(sorted(tokens) + [WBNB])
    native_usd = prices.get(WBNB, 0.0)
    decimals = state.setdefault("decimals", {})

    total, pos, unpriced, per_tx = 0.0, 0, 0, []
    for h, rc, amt, native, gas_used in flows:
        val, missing = 0.0, False
        for t, v in amt.items():
            p = prices.get(t)
            if not p:
                missing = True
                continue
            val += v / (10 ** token_decimals(t, decimals)) * p
        if missing:
            unpriced += 1
            continue
        val += native / 1e18 * native_usd
        val = round(val, 6)
        total += val
        if val > 0:
            pos += 1
        per_tx.append({"tx": h, "net_usd": val,
                       "block": int(rc.get("blockNumber") or "0x0", 16), "gas_used": gas_used})

    state["cursor"] = head + 1
    return {"chain": CHAIN, "earner": EARNER, "targets": TARGETS, "selectors": SELECTORS,
            "head": head, "range": [frm, to], "window_note": window_note,
            "logs": len(logs or []), "txs_unique": len(hashes), "txs_checked": len(flows),
            "priced_txs": len(per_tx), "unpriced": unpriced, "excluded": excluded,
            "native_price_usd": native_usd, "net_usd_list": [p["net_usd"] for p in per_tx],
            "per_tx": per_tx[-10:],
            "races": [{"tx": p["tx"], "race": "unknown", "detect_block": head,
                       "winner_block": p["block"]} for p in per_tx[-10:]],
            "opportunities": len(per_tx), "est_net_usd": round(total, 6),
            "positive": pos, "errors": errors}
