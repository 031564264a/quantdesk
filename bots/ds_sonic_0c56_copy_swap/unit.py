"""ds_sonic_0c56_copy_swap（fix_unit）：sonic-0x0c56d614 の手口を当方アドレスの eth_call で測る。

根拠：notes/earners/sonic-0x0c56d614.md
  - 稼ぎ手 0x0c56d61464c626d57f5360c865c7bd1edcd09aa3
  - 呼び出し先 0xe4ba08712c404042b8eefc3fdf3b603c977500df
  - selector 0xc67fe489（swap 系、USDC.e 0x29219dd4 → wS 0x039e2fb6）

直したこと：
  1. eth_getLogs が失敗して読めなかったので、eth_getBlockByNumber(full=True) の
     block scan（cursor 付き・45 秒で打ち切り）に一本化した。
  2. 推定純益は本人の受領を数えるのをやめ、当方アドレス（from 未指定）の eth_call の
     成否だけを数える。sim が通っても当方の利益は未確認なので est_net_usd は 0。
自己完結。署名・送金はしない。
"""
import time

import requests

INTERVAL_SEC = 300
ENABLED = True

RELAY = "http://127.0.0.1:8545/paper/sonic"
CALLER = "ds_sonic_0c56_copy_swap"
HEADERS = {"X-QD-Caller": CALLER, "Content-Type": "application/json"}

EARNER = "0x0c56d61464c626d57f5360c865c7bd1edcd09aa3"
ROUTER = "0xe4ba08712c404042b8eefc3fdf3b603c977500df"
SELECTOR = "0xc67fe489"

WINDOW_CAP = 600          # 1 回で遡る最大ブロック数（sonic は約 1 秒/ブロック）
MAX_SCAN_SEC = 45         # ブロック読み取りに使う上限秒
MAX_SIM = 20              # 1 回で eth_call する最大本数

_id = [0]


def rpc(method, params, timeout=15):
    _id[0] += 1
    r = requests.post(RELAY, json={"jsonrpc": "2.0", "id": _id[0], "method": method, "params": params},
                      headers=HEADERS, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j.get("result")


def step(state):
    t0 = time.time()
    errors = 0

    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "note": "head_failed"}

    last = state.get("cursor")
    if not isinstance(last, int) or last <= 0 or last > head:
        last = max(0, head - WINDOW_CAP)
    start = max(last, head - WINDOW_CAP)

    seen = state.setdefault("seen", [])
    seen_set = set(seen)

    found = []
    blocks = 0
    cursor = start

    for b in range(start + 1, head + 1):
        if time.time() - t0 > MAX_SCAN_SEC:
            break
        try:
            blk = rpc("eth_getBlockByNumber", [hex(b), True], timeout=20)
        except Exception:
            errors += 1
            cursor = b
            continue
        blocks += 1
        for tx in (blk or {}).get("transactions", []) or []:
            if not isinstance(tx, dict):
                continue
            frm = (tx.get("from") or "").lower()
            if frm != EARNER:
                continue
            to = (tx.get("to") or "").lower()
            inp = (tx.get("input") or tx.get("data") or "0x").lower()
            sel = inp[:10]
            if not (sel == SELECTOR or to == ROUTER):
                continue
            h = tx.get("hash")
            if not h or h in seen_set:
                continue
            seen_set.add(h)
            seen.append(h)
            found.append({"hash": h, "to": to, "input": inp, "block": b})
        cursor = b

    state["cursor"] = cursor
    state["seen"] = seen[-500:]

    sim_ok = 0
    sim_revert = 0
    revert_samples = []
    sim_details = []

    for it in found[-MAX_SIM:]:
        if not it["to"]:
            continue
        payload = {"to": it["to"], "data": it["input"], "value": "0x0"}
        try:
            res = rpc("eth_call", [payload, "latest"], timeout=20)
            sim_ok += 1
            sim_details.append({"hash": it["hash"], "ok": True, "ret": (res or "0x")[:66]})
        except Exception as e:
            sim_revert += 1
            msg = str(e)[:180]
            if len(revert_samples) < 5:
                revert_samples.append({"hash": it["hash"], "err": msg})
            sim_details.append({"hash": it["hash"], "ok": False, "err": msg})

    return {
        "errors": errors,
        "opportunities": len(found),
        "est_net_usd": 0.0,
        "positive": 0,
        "blocks_scanned": blocks,
        "head": head,
        "cursor": cursor,
        "head_minus_cursor": head - cursor,
        "earner_txs": len(found),
        "sim_ok": sim_ok,
        "sim_revert": sim_revert,
        "revert_samples": revert_samples,
        "sim_details": sim_details[-5:],
    }
