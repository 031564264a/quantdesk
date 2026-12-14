"""ds_copy_call_bsc（paper 単位）：BSC で実際に稼いでいる主体の「同じ呼び出しを繰り返す」手口をまねる。

根拠：notes/earners/bsc-0x0a0f9f7b.md（本物と確認済み 2026-12-14 13:10 JST）
  稼ぎ手 0x0a0f9f7b288f4e0680a5277bec5c4e9a8d119126 が 0x278d858f05b94576c1e6f73285886876ff6ef8d2 の
  selector 0x0dac3134 を 24 時間に 4 回呼び、推定 +4.98 ドル（1 回あたり約 1.2 ドル）。
  u_earner_follow の実測：12 取引・プラス率 91.7%・純益中央値 0.0348 ドル・平均ガス 0.0039 ドル。

やること（署名・送金は一切しない。paper の推定だけ）：
  1. 直近ブロックの当該契約のログから取引を拾い、from=稼ぎ手 / to=契約 / selector 一致だけ残す
  2. receipt の ERC20 増減（稼ぎ手視点の入−出）を実価格（llama→dexscreener）で評価し、
     実測ガス（gasUsed×effectiveGasPrice×BNB 実価格）と送った native を引く
  3. calldata に稼ぎ手のアドレスが埋まっている取引は横取りできないので copyable=False として機会から外す
  4. 稼ぎ手のアドレスで同じ calldata を latest に eth_call し、そのエッジがまだ生きているか（replay_ok）を測る
  5. 速さ：detect_block（こちらが気づいた head）と winner_block（実際に入ったブロック）を比べ、race を出す
     （mempool は見ない・他人の取引の前に割り込まない。気づいた後の後追いだけなので通常 lost）

推定はすべて実際の値（receipt の数量・実価格・実測ガス）。価格や小数桁が欠けたら純益にせず除外理由に数える。
"""
import time

import requests

INTERVAL_SEC = 600
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_copy_call_bsc"
CHAIN = "bsc"

FIRST_WINDOW = 900     # 初回だけ見るブロック数（BSC は約 0.75 秒/ブロック）
MAX_BLOCKS = 2000      # 取りこぼした区間を次回に持ち越す上限
MAX_TXS = 12           # 1 回に receipt まで調べる取引の上限（60 秒・中継の枠を守る）
MAX_HASHES = 400
TIME_BUDGET = 45.0

TARGETS = [
    {
        "earner": "0x0a0f9f7b288f4e0680a5277bec5c4e9a8d119126",
        "contract": "0x278d858f05b94576c1e6f73285886876ff6ef8d2",
        "selector": "0x0dac3134",
        "evidence": "notes/earners/bsc-0x0a0f9f7b.md",
    },
]

WBNB = "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
DECIMALS_SEL = "0x313ce567"


def rpc(method, params, timeout=20):
    try:
        r = requests.post(f"{RELAY}/paper/{CHAIN}",
                          json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                          headers={"X-QD-Caller": CALLER}, timeout=timeout)
        j = r.json()
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"{method}: {e}")
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError(f"{method}: {str(j['error'])[:140]}")
    return j.get("result") if isinstance(j, dict) else None


def price_of(addr, px_cache):
    """実価格。llama を優先し、無ければ dexscreener の最も深いペア。"""
    info = px_cache.get(addr)
    if info and info.get("price"):
        return info
    try:
        j = requests.get(f"https://api.llama.fi/prices/current/{CHAIN}:{addr}", timeout=12).json()
        c = (j.get("coins") or {}).get(f"{CHAIN}:{addr}")
        if c and c.get("price"):
            info = {"price": float(c["price"]), "decimals": c.get("decimals"), "src": "llama"}
            px_cache[addr] = info
            return info
    except Exception:  # noqa: BLE001
        pass
    try:
        j = requests.get(f"https://api.dexscreener.com/latest/dex/tokens/{addr}", timeout=12).json()
        best = None
        for p in (j.get("pairs") or []):
            try:
                liq = float((p.get("liquidity") or {}).get("usd") or 0.0)
                pr = float(p.get("priceUsd") or 0.0)
            except Exception:  # noqa: BLE001
                continue
            if pr > 0 and (best is None or liq > best[0]):
                best = (liq, pr)
        if best:
            info = {"price": best[1], "decimals": None, "src": "dexscreener"}
            px_cache[addr] = info
            return info
    except Exception:  # noqa: BLE001
        pass
    return None


def token_decimals(addr, dec_cache):
    if dec_cache.get(addr) is not None:
        return dec_cache[addr]
    try:
        r = rpc("eth_call", [{"to": addr, "data": DECIMALS_SEL}, "latest"], timeout=12)
        if r and r != "0x":
            d = int(r, 16)
            if 0 <= d <= 36:
                dec_cache[addr] = d
                return d
    except Exception:  # noqa: BLE001
        pass
    return None


def step(state):
    t0 = time.time()
    errors = 0
    checked = 0
    opps = 0
    pos = 0
    est = 0.0
    copyable_n = 0
    replay_ok = 0
    unpriced_n = 0
    rows = []
    seen = set(state.get("seen") or [])
    dec_cache = state.setdefault("decimals", {})
    px_cache = state.setdefault("prices", {})

    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "rows": [], "note": "中継から head が取れない"}

    prev = int(state.get("cursor") or 0)
    start = (head - FIRST_WINDOW) if not prev else max(prev + 1, head - MAX_BLOCKS)
    if start >= head:
        start = max(0, head - 20)

    bnb = price_of(WBNB, px_cache)
    bnb_px = float(bnb["price"]) if bnb and bnb.get("price") else None

    for t in TARGETS:
        if time.time() - t0 > TIME_BUDGET:
            break
        try:
            logs = rpc("eth_getLogs", [{"address": t["contract"], "fromBlock": hex(start),
                                        "toBlock": hex(head)}], timeout=25) or []
        except Exception:  # noqa: BLE001
            errors += 1
            rows.append({"contract": t["contract"], "error": "getLogs"})
            continue

        hashes = []
        for lg in logs:
            h = (lg.get("transactionHash") or "").lower()
            if h and h not in hashes:
                hashes.append(h)
        hashes = hashes[-MAX_HASHES:]
        todo = [h for h in hashes if h not in seen][-MAX_TXS:]

        for h in todo:
            if time.time() - t0 > TIME_BUDGET:
                break
            checked += 1
            seen.add(h)
            try:
                tx = rpc("eth_getTransactionByHash", [h], timeout=15)
            except Exception:  # noqa: BLE001
                errors += 1
                continue
            if not tx or not tx.get("from"):
                continue
            frm = tx["from"].lower()
            to = (tx.get("to") or "").lower()
            inp = (tx.get("input") or "0x").lower()
            if frm != t["earner"] or to != t["contract"] or not inp.startswith(t["selector"]):
                rows.append({"tx": h, "skip": "from/to/selector 不一致"})
                continue

            try:
                rc = rpc("eth_getTransactionReceipt", [h], timeout=15)
            except Exception:  # noqa: BLE001
                errors += 1
                continue
            if not rc:
                continue

            block = int(tx.get("blockNumber") or "0x0", 16)
            gas_used = int(rc.get("gasUsed") or "0x0", 16)
            gp = int(rc.get("effectiveGasPrice") or "0x0", 16)
            gas_usd = (gas_used * gp / 1e18) * bnb_px if bnb_px else None

            net_tok = {}
            for lg in rc.get("logs") or []:
                tp = lg.get("topics") or []
                if len(tp) < 3 or (tp[0] or "").lower() != TRANSFER:
                    continue
                try:
                    val = int(lg.get("data") or "0x0", 16)
                except Exception:  # noqa: BLE001
                    continue
                a_from = "0x" + (tp[1] or "")[-40:].lower()
                a_to = "0x" + (tp[2] or "")[-40:].lower()
                tok = (lg.get("address") or "").lower()
                if a_to == t["earner"]:
                    net_tok[tok] = net_tok.get(tok, 0) + val
                if a_from == t["earner"]:
                    net_tok[tok] = net_tok.get(tok, 0) - val

            gross = 0.0
            unpriced = []
            for tok, amt in net_tok.items():
                if amt == 0:
                    continue
                info = price_of(tok, px_cache)
                dec = (info or {}).get("decimals")
                if dec is None:
                    dec = token_decimals(tok, dec_cache)
                if not info or not info.get("price") or dec is None:
                    unpriced.append(tok)
                    continue
                gross += (amt / (10 ** int(dec))) * float(info["price"])
            if unpriced:
                unpriced_n += 1

            value_wei = int(tx.get("value") or "0x0", 16)
            if value_wei and bnb_px:
                gross -= value_wei / 1e18 * bnb_px

            copyable = t["earner"][2:] not in inp[10:]
            if copyable:
                copyable_n += 1

            live = None
            if copyable:
                try:
                    rpc("eth_call", [{"from": t["earner"], "to": t["contract"], "data": inp,
                                      "value": tx.get("value") or "0x0"}, "latest"], timeout=15)
                    live = True
                    replay_ok += 1
                except Exception:  # noqa: BLE001
                    live = False

            row = {"tx": h, "block": block, "copyable": copyable, "replay_ok": live,
                   "race": "lost", "detect_block": head, "winner_block": block,
                   "winner_tx_index": int(tx.get("transactionIndex") or "0x0", 16)}

            if (not copyable) or unpriced or gas_usd is None:
                row["est_net_usd"] = None
                if not copyable:
                    row["why"] = "calldata に稼ぎ手のアドレス（横取り不可）"
                elif unpriced:
                    row["why"] = "価格が取れない: " + ",".join(unpriced[:3])
                else:
                    row["why"] = "ガス価格が取れない"
                rows.append(row)
                continue

            net = round(gross - gas_usd, 6)
            row["est_net_usd"] = net
            row["gas_usd"] = round(gas_usd, 6)
            opps += 1
            est += net
            if net > 0:
                pos += 1
            rows.append(row)

    state["cursor"] = head
    state["seen"] = list(seen)[-3000:]
    return {
        "errors": errors,
        "opportunities": opps,
        "est_net_usd": round(est, 6),
        "positive": pos,
        "chain": CHAIN,
        "head": head,
        "scanned_blocks": [start, head],
        "txs_checked": checked,
        "copyable": copyable_n,
        "replay_ok": replay_ok,
        "unpriced_txs": unpriced_n,
        "targets": [t["contract"] for t in TARGETS],
        "races": [r for r in rows if r.get("race")],
        "rows": rows[-10:],
        "sec": round(time.time() - t0, 2),
    }
