"""ds_sonic_0c56_swap_impact: sonic の稼ぎ手 0x0c56d614 の swap が作るプールの歪みと戻し（バックラン）の推定純益を測る。

根拠: notes/earners/sonic-0x0c56d614.md（address 0x0c56d61464c626d57f5360c865c7bd1edcd09aa3、
呼び出し先 0xe4ba08712c404042b8eefc3fdf3b603c977500df、selector 0xc67fe489 / 0xf59a7099、
USDC.e 0x29219dd4 -> wS 0x039e2fb6 の swap）。型は notes/sources/nomipoyo.md の thin-pool-backrun（試験中）。
送信・署名はしない。中継の paper レーンだけを読む。自己完結。
"""
import math

import requests

INTERVAL_SEC = 600
ENABLED = True

RELAY = "http://127.0.0.1:8545/paper/sonic"
CALLER = "ds_sonic_0c56_swap_impact"

EARNER = "0x0c56d61464c626d57f5360c865c7bd1edcd09aa3"
TARGET = "0xe4ba08712c404042b8eefc3fdf3b603c977500df"
SELECTORS = ("0xc67fe489", "0xf59a7099")

WS = "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38"    # wrapped Sonic, 18 decimals
USDC = "0x29219dd400f2bf60e5a23d13be72b486d4038894"  # USDC.e on Sonic, 6 decimals
DEC = {WS: 18, USDC: 6}

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
FEE = 0.003            # V2/Solidly 系 volatile プールの片道手数料（仮定）
FLASH_FEE = 0.0005     # Aave v3 flashloan の 5bps
LOOKBACK = 600         # getLogs で見るブロック数（sonic は約 1 秒/ブロック ≒ 10 分）
FALLBACK_BLOCKS = 60   # getLogs が失敗したときのブロック走査
MAX_TXS = 8
MIN_RES_USD = 5.0
GAS_BACKRUN = 150000

_POOLMETA = {}


def _rpc(method, params, timeout=15):
    r = requests.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j.get("error"))[:140])
    return j.get("result")


def _pad(addr):
    return "0x" + "0" * 24 + addr[2:].lower()


def _prices():
    url = "https://coins.llama.fi/prices/current/sonic:%s,sonic:%s" % (WS, USDC)
    j = requests.get(url, timeout=15).json()
    c = j.get("coins") or {}
    return (c.get("sonic:%s" % WS, {}).get("price"), c.get("sonic:%s" % USDC, {}).get("price"))


def _transfer_deltas(receipt, owner):
    d = {WS: 0.0, USDC: 0.0}
    others = []
    for lg in receipt.get("logs") or []:
        topics = lg.get("topics") or []
        if not topics:
            continue
        t0 = str(topics[0]).lower()
        addr = str(lg.get("address") or "").lower()
        if t0 == TRANSFER and len(topics) >= 3:
            data = str(lg.get("data") or "0x")[2:]
            if len(data) < 64 or addr not in d:
                continue
            try:
                amt = int(data[:64], 16)
            except ValueError:
                continue
            frm = "0x" + topics[1][-40:].lower()
            to = "0x" + topics[2][-40:].lower()
            v = amt / (10 ** DEC[addr])
            if frm == owner:
                d[addr] -= v
            if to == owner:
                d[addr] += v
        else:
            if addr and addr not in (WS, USDC) and addr not in others:
                others.append(addr)
    return d, others


def _pool_pair(pool, blk):
    """(USDC 準備金, wS 準備金) をトークン単位で返す。USDC/wS 以外のペアなら None。"""
    m = _POOLMETA.get(pool)
    if m is None:
        try:
            t0 = _rpc("eth_call", [{"to": pool, "data": "0x0dfe1681"}, blk])
            t1 = _rpc("eth_call", [{"to": pool, "data": "0xd21220a7"}, blk])
        except Exception:
            return None
        if not t0 or not t1 or len(t0) < 42 or len(t1) < 42:
            return None
        m = (("0x" + t0[-40:]).lower(), ("0x" + t1[-40:]).lower())
        if set(m) != {WS, USDC}:
            return None
        if len(_POOLMETA) < 200:
            _POOLMETA[pool] = m
    elif set(m) != {WS, USDC}:
        return None
    try:
        res = _rpc("eth_call", [{"to": pool, "data": "0x0902f1ac"}, blk])
    except Exception:
        return None
    if not res or len(res) < 130:
        return None
    try:
        r0 = int(res[2:66], 16)
        r1 = int(res[66:130], 16)
    except ValueError:
        return None
    if m[0] == USDC:
        return r0 / (10 ** DEC[USDC]), r1 / (10 ** DEC[WS])
    return r1 / (10 ** DEC[USDC]), r0 / (10 ** DEC[WS])


def _eval_tx(tx, rc, p_ws, p_usdc):
    owner = str(tx.get("from") or "").lower()
    d, others = _transfer_deltas(rc, owner)
    du = d[USDC]
    dw = d[WS]
    if du == 0.0 or dw == 0.0:
        return None
    a_flow = abs(du)
    b_flow = abs(dw)
    if a_flow <= 0 or b_flow <= 0:
        return None
    p_exec = a_flow / b_flow  # USDC per wS（約定価格）
    blk = rc.get("blockNumber") or "latest"
    pool, res = None, None
    cands = []
    for c in others:
        if c not in cands and c not in (TARGET, EARNER):
            cands.append(c)
        if len(cands) >= 3:
            break
    for cand in cands:
        pr = _pool_pair(cand, blk)
        if pr:
            pool, res = cand, pr
            break
    if pool is None:
        return None
    a, b = res  # a: USDC 準備金, b: wS 準備金（トークン単位、取引直後）
    if a * p_usdc < MIN_RES_USD or b * p_ws < MIN_RES_USD:
        return None
    p_post = a / b
    if p_exec <= 0 or p_post <= 0:
        return None
    # 定積プール: 約定価格 ≒ sqrt(取引前 * 取引後)
    p_fair = p_exec * p_exec / p_post
    if not (p_fair > 0):
        return None
    ratio = p_post / p_fair
    if ratio < 0.33 or ratio > 3.0:
        return None  # 単一プール経由でない等の異常値は捨てる
    k = 1.0 - FEE
    profit_usd = 0.0
    x = (math.sqrt(a * k * b / p_fair) - b) / k
    if x > 0 and x == x and x < 1e18:
        y = b + k * x
        out_a = a * k * x / y
        profit_a = out_a - p_fair * x
        flash_a = FLASH_FEE * p_fair * x
        profit_usd = (profit_a - flash_a) * p_usdc
    if profit_usd > 0.2 * a * p_usdc:
        return None
    gas_usd = 0.0
    try:
        gu = int(rc.get("gasUsed") or "0x0", 16)
        gp = rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0"
        gpe = int(gp, 16) if isinstance(gp, str) else 0
        gas_usd = max(gu, GAS_BACKRUN) * gpe / 1e18 * p_ws
    except Exception:
        gas_usd = 0.0
    net = profit_usd - gas_usd
    earner_net = du * p_usdc + dw * p_ws - gas_usd
    return {
        "tx": tx.get("hash"),
        "block": blk,
        "pool": pool,
        "usdc_flow": round(du, 4),
        "ws_flow": round(dw, 6),
        "p_exec": round(p_exec, 8),
        "p_post": round(p_post, 8),
        "p_fair": round(p_fair, 8),
        "distortion_pct": round((ratio - 1.0) * 100.0, 3),
        "pool_usdc_usd": round(a * p_usdc, 2),
        "backrun_net_usd": round(net, 5),
        "earner_net_usd": round(earner_net, 5),
        "gas_usd": round(gas_usd, 5),
    }


def step(state):
    out = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0}
    errors = 0
    try:
        head = int(_rpc("eth_blockNumber", []), 16)
    except Exception:
        out["errors"] = 1
        return out
    state["last_block"] = head
    seen = list(state.get("seen") or [])
    seenset = set(seen)
    hashes = []
    mode = "getlogs"
    try:
        logs = _rpc("eth_getLogs", [{
            "fromBlock": hex(max(0, head - LOOKBACK)),
            "toBlock": hex(head),
            "address": USDC,
            "topics": [TRANSFER, _pad(EARNER)],
        }], timeout=25)
        for lg in logs or []:
            h = str(lg.get("transactionHash") or "").lower()
            if h and h not in seenset and h not in hashes:
                hashes.append(h)
    except Exception:
        errors += 1
        mode = "blockscan"
        lo = max(0, head - FALLBACK_BLOCKS + 1)
        fails = 0
        for n in range(lo, head + 1):
            if fails >= 5:
                break
            try:
                blk = _rpc("eth_getBlockByNumber", [hex(n), True])
                fails = 0
            except Exception:
                errors += 1
                fails += 1
                continue
            for tx in ((blk or {}).get("transactions") or []):
                frm = str(tx.get("from") or "").lower()
                to = str(tx.get("to") or "").lower()
                inp = str(tx.get("input") or "").lower()
                if frm == EARNER or (to == TARGET and inp[:10] in SELECTORS):
                    h = str(tx.get("hash") or "").lower()
                    if h and h not in seenset and h not in hashes:
                        hashes.append(h)
    p_ws, p_usdc = None, None
    details = []
    processed = []
    for h in hashes[:MAX_TXS]:
        try:
            rc = _rpc("eth_getTransactionReceipt", [h])
            tx = _rpc("eth_getTransactionByHash", [h])
        except Exception:
            errors += 1
            continue
        if not rc or not tx:
            continue
        processed.append(h)
        if p_ws is None:
            try:
                p_ws, p_usdc = _prices()
            except Exception:
                errors += 1
                p_ws, p_usdc = None, None
            if p_ws is None:
                p_ws = None
                continue
            if not p_usdc:
                p_usdc = 1.0
        try:
            d = _eval_tx(tx, rc, p_ws, p_usdc)
        except Exception:
            errors += 1
            continue
        if not d:
            continue
        out["opportunities"] += 1
        out["est_net_usd"] += d["backrun_net_usd"]
        if d["backrun_net_usd"] > 0:
            out["positive"] += 1
        details.append(d)
    out["est_net_usd"] = round(out["est_net_usd"], 5)
    out["errors"] = errors
    out["head"] = head
    out["mode"] = mode
    out["earner_txs"] = len(processed)
    out["priced"] = bool(p_ws and p_usdc)
    out["ws_usd"] = round(p_ws, 6) if p_ws else None
    out["latest_details"] = sorted(details, key=lambda x: -x["backrun_net_usd"])[:5]
    state["seen"] = (seen + processed)[-300:]
    return out
