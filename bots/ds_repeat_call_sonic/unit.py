"""ds_repeat_call_sonic（paper）: Sonic の反復稼ぎ手 0x0bf708b9… の呼び出しを latest で再生し、まだ通るか（won/lost/unknown）を測る。

根拠: notes/earners/sonic-0x0bf708b9.md（scout ds_scout_earners_newchains、2026-12-14 17:50 JST）
  稼ぎ手 0x0bf708b9ed1565fc23769b7e34fc8d2f9c45314a / 呼び出し先 0xaa52bb8110fe38d0d2d2af0b85c3a3ee622ca455
  24 時間 120 回・推定 9.39 USD・平均ガス 0.000244 USD。証拠取引 2 件を毎回の固定対照にする。
手口（まねる）: 同じ送信者が同じ契約へ繰り返し呼び、receipt の送信者視点 ERC20 純増がプラス。
  同じ calldata を latest で eth_call して、まだスロットが残っていた（won）ものだけを純益に数える。
  ds_repeat_call_copy は polygon/bsc で回っているので、同じ手口を別チェーン（Sonic）へ広げる。
  - 何も支払っていない受け取り（pure_receipt）はまねできないので機会にしない。
  - 清算（LiquidationCall / LiquidateBorrow を含む取引）は対象外（オーナー: 清算の新規単位は作らない）。
自己完結。取引は送らない・署名しない・鍵を持たない。RPC は中継の paper レーンだけ。
"""
import time

import requests

INTERVAL_SEC = 300
ENABLED = True

CALLER = "ds_repeat_call_sonic"
CHAIN = "sonic"
RELAY = "http://127.0.0.1:8545/paper/sonic"
EARNER = "0x0bf708b9ed1565fc23769b7e34fc8d2f9c45314a"
TARGET = "0xaa52bb8110fe38d0d2d2af0b85c3a3ee622ca455"
CONTROL_TXS = [
    "0x11e09e96af7c1429474a5655c01709e1f662b0926a9d31bee1667d1f219f4819",
    "0xaf81770e20190b80a1b2d6a9a1e4786166594576b0560141266bfdc86bd65eff",
]

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
LIQ_TOPICS = (
    "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286",
    "0x298637f684da70674f26509b10f07ec2fbc77a335ab1e7d6215a4b2484d8bb52",
)
NATIVE_IDS = (
    "sonic:0x0000000000000000000000000000000000000000",
    "sonic:0x039e2fb66102314ce7b64ce5ce409bc8e48c32428",
)
LLAMA = "https://coins.llama.fi/prices/current/"

MAX_BLOCKS = 600
MAX_TX = 20
MAX_REPLAY = 6
SLEEP = 0.12
MIN_CONF = 0.9


def hx(n):
    return hex(int(n))


def as_int(x, default=None):
    try:
        return int(x, 16)
    except (TypeError, ValueError):
        return default


def rpc(method, params, errs):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        resp = requests.post(RELAY, json=body, headers={"X-QD-Caller": CALLER}, timeout=25)
        data = resp.json()
    except Exception as exc:  # noqa: BLE001
        errs.append(method + ":" + type(exc).__name__)
        return None
    if not isinstance(data, dict):
        errs.append(method + ":bad_json")
        return None
    if data.get("error"):
        err = data["error"]
        msg = err.get("message", "error") if isinstance(err, dict) else str(err)
        errs.append(method + ":" + str(msg)[:90])
        return None
    return data.get("result")


def llama_prices(ids):
    out = {}
    if not ids:
        return out
    try:
        data = requests.get(LLAMA + ",".join(sorted(ids)), timeout=20).json()
    except Exception:  # noqa: BLE001
        return out
    coins = (data or {}).get("coins") or {}
    for key, val in coins.items():
        try:
            if float(val.get("confidence", 0)) < MIN_CONF:
                continue
            price = float(val["price"])
        except (TypeError, ValueError, KeyError):
            continue
        if price <= 0:
            continue
        out[str(key).lower()] = (price, val.get("decimals"))
    return out


def token_decimals(token, prices, cache, errs):
    hit = prices.get((CHAIN + ":" + token).lower())
    if hit and hit[1] is not None:
        try:
            return int(hit[1])
        except (TypeError, ValueError):
            pass
    if token in cache:
        return int(cache[token])
    raw = rpc("eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], errs)
    dec = as_int(raw)
    if dec is None or dec < 0 or dec > 36:
        return None
    cache[token] = dec
    return dec


def sender_view(rcpt, earner):
    """送信者視点の ERC20 増減（生の値）、支払った ERC20 量、清算イベントの有無。"""
    deltas = {}
    paid = 0
    liquidation = False
    for lg in rcpt.get("logs") or []:
        topics = lg.get("topics") or []
        t0 = str(topics[0]).lower() if topics else ""
        if t0 in LIQ_TOPICS:
            liquidation = True
        if t0 != TRANSFER or len(topics) != 3:
            continue
        token = str(lg.get("address") or "").lower()
        if not token:
            continue
        src = "0x" + str(topics[1])[-40:].lower()
        dst = "0x" + str(topics[2])[-40:].lower()
        val = as_int(lg.get("data") or "0x0", 0) or 0
        if val == 0:
            continue
        if dst == earner:
            deltas[token] = deltas.get(token, 0) + val
        elif src == earner:
            deltas[token] = deltas.get(token, 0) - val
            paid += val
    return deltas, paid, liquidation


def load(hashes, errs):
    loaded = []
    for h in hashes:
        rc = rpc("eth_getTransactionReceipt", [h], errs)
        time.sleep(SLEEP)
        loaded.append((h, rc if isinstance(rc, dict) else None))
    return loaded


def replay(data, value_raw, errs):
    call = {"from": EARNER, "to": TARGET, "data": data or "0x"}
    if value_raw:
        call["value"] = hx(value_raw)
    try:
        resp = requests.post(
            RELAY,
            json={"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [call, "latest"]},
            headers={"X-QD-Caller": CALLER},
            timeout=25,
        )
        out = resp.json()
    except Exception as exc:  # noqa: BLE001
        errs.append("eth_call:" + type(exc).__name__)
        return "unknown"
    if isinstance(out, dict) and out.get("error"):
        err = out["error"]
        msg = str(err.get("message", "") if isinstance(err, dict) else err).lower()
        if "revert" in msg or "execution" in msg:
            return "lost"
        errs.append("eth_call:" + msg[:80])
        return "unknown"
    return "won"


def evaluate(state, loaded, prices, native, errs, do_replay, races, detect_block, prefix=""):
    exc = {}
    cache = state.setdefault("decimals", {})
    opps = 0
    pos = 0
    net_sum = 0.0
    replayed = 0
    rows = []
    earner = EARNER.lower()
    for h, rc in loaded:
        row = {"tx": h}
        if rc is None:
            exc[prefix + "receipt_fail"] = exc.get(prefix + "receipt_fail", 0) + 1
            row["stage"] = "receipt_fail"
            rows.append(row)
            continue
        row["block"] = as_int(rc.get("blockNumber"))
        row["to"] = str(rc.get("to") or "").lower()
        if as_int(rc.get("status") or "0x0", 0) != 1:
            exc[prefix + "reverted"] = exc.get(prefix + "reverted", 0) + 1
            row["stage"] = "reverted"
            rows.append(row)
            continue
        if str(rc.get("from") or "").lower() != earner:
            exc[prefix + "not_earner"] = exc.get(prefix + "not_earner", 0) + 1
            row["stage"] = "not_earner"
            rows.append(row)
            continue
        if row["to"] != TARGET.lower():
            exc[prefix + "not_target"] = exc.get(prefix + "not_target", 0) + 1
            row["stage"] = "not_target"
            rows.append(row)
            continue
        deltas, paid, liquidation = sender_view(rc, earner)
        if liquidation:
            exc[prefix + "liquidation"] = exc.get(prefix + "liquidation", 0) + 1
            row["stage"] = "liquidation"
            rows.append(row)
            continue
        if not deltas:
            exc[prefix + "no_transfer"] = exc.get(prefix + "no_transfer", 0) + 1
            row["stage"] = "no_transfer"
            rows.append(row)
            continue
        in_usd = 0.0
        out_usd = 0.0
        stage = "priced"
        bad = ""
        for token, delta in deltas.items():
            if delta == 0:
                continue
            hit = prices.get((CHAIN + ":" + token).lower())
            if not hit:
                stage, bad = "no_price", token
                break
            dec = token_decimals(token, prices, cache, errs)
            if dec is None:
                stage, bad = "no_decimals", token
                break
            usd = abs(delta) / (10.0 ** dec) * hit[0]
            if delta > 0:
                in_usd += usd
            else:
                out_usd += usd
        if stage != "priced":
            exc[prefix + stage] = exc.get(prefix + stage, 0) + 1
            row.update({"stage": stage, "token": bad})
            rows.append(row)
            continue
        row.update({"in_usd": round(in_usd, 6), "out_usd": round(out_usd, 6)})
        if native is None:
            exc[prefix + "no_native_price"] = exc.get(prefix + "no_native_price", 0) + 1
            row["stage"] = "no_native_price"
            rows.append(row)
            continue
        tx = rpc("eth_getTransactionByHash", [h], errs)
        time.sleep(SLEEP)
        if not isinstance(tx, dict):
            exc[prefix + "tx_fail"] = exc.get(prefix + "tx_fail", 0) + 1
            row["stage"] = "tx_fail"
            rows.append(row)
            continue
        value_raw = as_int(tx.get("value") or "0x0", 0) or 0
        if paid <= 0 and value_raw == 0:
            exc[prefix + "pure_receipt"] = exc.get(prefix + "pure_receipt", 0) + 1
            row["stage"] = "pure_receipt"
            rows.append(row)
            continue
        gas_used = as_int(rc.get("gasUsed") or "0x0", 0) or 0
        gas_price = as_int(rc.get("effectiveGasPrice") or "0x0", 0) or 0
        gas_usd = gas_used * gas_price / 1e18 * native
        value_usd = value_raw / 1e18 * native
        net = in_usd - out_usd - value_usd - gas_usd
        row.update({"gas_usd": round(gas_usd, 6), "net_usd": round(net, 6)})
        if net <= 0:
            exc[prefix + "net_not_positive"] = exc.get(prefix + "net_not_positive", 0) + 1
            row["stage"] = "net_not_positive"
            rows.append(row)
            continue
        row["stage"] = "copyable"
        if not do_replay:
            row["race"] = "control"
            rows.append(row)
            continue
        opps += 1
        if replayed >= MAX_REPLAY:
            row["race"] = "unknown"
            row["skipped_replay"] = True
            races.append({"tx": h, "detect_block": detect_block, "winner_block": row.get("block"),
                          "race": "unknown", "est_net_usd": 0.0})
            rows.append(row)
            continue
        replayed += 1
        race = replay(tx.get("input") or tx.get("data") or "0x", value_raw, errs)
        row["race"] = race
        if race == "won":
            pos += 1
            net_sum += net
        races.append({"tx": h, "detect_block": detect_block, "winner_block": row.get("block"),
                      "race": race, "est_net_usd": round(net, 6) if race == "won" else 0.0})
        rows.append(row)
    return {"rows": rows, "excluded": exc, "opportunities": opps, "positive": pos,
            "est_net_usd": round(net_sum, 6)}


def step(state):
    errs = []
    started = time.time()
    out = {
        "chain": CHAIN,
        "earner": EARNER,
        "target": TARGET,
        "races": [],
        "controls": [],
        "excluded": {},
        "opportunities": 0,
        "est_net_usd": 0.0,
        "positive": 0,
        "errors": 0,
    }
    head = as_int(rpc("eth_blockNumber", [], errs))
    if head is None:
        out["errors"] = len(errs)
        out["error_tail"] = errs[-3:]
        out["cum"] = state.get("cum", {})
        return out
    out["head"] = head

    last = int(state.get("last") or 0)
    from_block = max(head - MAX_BLOCKS + 1, last + 1)
    new_hashes = []
    if from_block <= head:
        topic_to = "0x000000000000000000000000" + EARNER[2:]
        params = {"fromBlock": hx(from_block), "toBlock": hx(head), "topics": [TRANSFER, None, topic_to]}
        logs = rpc("eth_getLogs", [params], errs)
        if logs is None and head - from_block > 60:
            mid = (from_block + head) // 2
            params = {"fromBlock": hx(mid), "toBlock": hx(head), "topics": [TRANSFER, None, topic_to]}
            logs = rpc("eth_getLogs", [params], errs)
            if logs is not None:
                from_block = mid
        if logs is None:
            out["logs_error"] = 1
        else:
            out["range"] = [from_block, head]
            out["logs"] = len(logs)
            if last:
                skipped = max(0, from_block - (last + 1))
                if skipped:
                    out["skipped_blocks"] = skipped
            for lg in logs:
                txh = str(lg.get("transactionHash") or "").lower()
                if txh and txh not in new_hashes:
                    new_hashes.append(txh)
            state["last"] = head
    else:
        out["note"] = "no new blocks"

    new_hashes = [h for h in new_hashes if h not in CONTROL_TXS][-MAX_TX:]
    out["txs_unique"] = len(new_hashes)

    ctrl_loaded = load(CONTROL_TXS, errs)
    new_loaded = load(new_hashes, errs)

    tokens = set()
    for _, rc in ctrl_loaded + new_loaded:
        if not isinstance(rc, dict):
            continue
        if str(rc.get("from") or "").lower() != EARNER.lower():
            continue
        if str(rc.get("to") or "").lower() != TARGET.lower():
            continue
        deltas, _, _ = sender_view(rc, EARNER.lower())
        for token, delta in deltas.items():
            if delta:
                tokens.add(token)
    ids = {(CHAIN + ":" + t).lower() for t in tokens} | set(NATIVE_IDS)
    prices = llama_prices(ids)
    native = None
    for nid in NATIVE_IDS:
        hit = prices.get(nid)
        if hit:
            native = hit[0]
            break
    out["priced_tokens"] = len([t for t in tokens if (CHAIN + ":" + t).lower() in prices])
    out["tokens_seen"] = len(tokens)
    out["native_price_usd"] = native

    ctrl = evaluate(state, ctrl_loaded, prices, native, errs, False, out["races"], head, "control_")
    new = evaluate(state, new_loaded, prices, native, errs, True, out["races"], head, "")

    out["controls"] = ctrl["rows"]
    out["control_copyable"] = len([r for r in ctrl["rows"] if r.get("stage") == "copyable"])
    merged = dict(ctrl["excluded"])
    for k, v in new["excluded"].items():
        merged[k] = merged.get(k, 0) + v
    out["excluded"] = merged
    out["opportunities"] = new["opportunities"]
    out["est_net_usd"] = new["est_net_usd"]
    out["positive"] = new["positive"]
    out["won"] = len([r for r in out["races"] if r.get("race") == "won"])
    out["lost"] = len([r for r in out["races"] if r.get("race") == "lost"])
    out["unknown"] = len([r for r in out["races"] if r.get("race") == "unknown"])
    out["errors"] = len(errs)
    if errs:
        out["error_tail"] = errs[-3:]

    cum = state.setdefault("cum", {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0})
    cum["opportunities"] = int(cum.get("opportunities", 0)) + new["opportunities"]
    cum["est_net_usd"] = round(float(cum.get("est_net_usd", 0.0)) + new["est_net_usd"], 6)
    cum["positive"] = int(cum.get("positive", 0)) + new["positive"]
    cum["errors"] = int(cum.get("errors", 0)) + len(errs)
    out["cum"] = cum
    out["sec"] = round(time.time() - started, 2)
    return out
