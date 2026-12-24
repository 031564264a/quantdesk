"""接続テスト（要件 3）：チェーンごとに RPC・WebSocket・gRPC・専用 API へ実際につないで、できたことだけを記録する。

EVM（HTTP）   : eth_chainId が一致／eth_blockNumber／最新ブロックの時刻（止まったチェーンを見分ける）／eth_getLogs（アドレスなし・トピックだけ）
                ／eth_call／試算の道具（eth_simulateV1・debug_traceCall）／pending ブロック。応答の中央値（ms）。
EVM（WS）     : eth_subscribe(newHeads) が購読 ID を返す。
Cosmos        : REST /cosmos/base/tendermint/v1beta1/blocks/latest、RPC /status。gRPC は chain-registry の apis.grpc に TLS(h2) でつなぐ。
その他        : seeds/nonevm.json の probe（JSON-RPC・GET・POST）。
gRPC          : grpcio を入れずに確かめられる範囲＝TCP＋TLS で ALPN が h2 になること（gRPC のメソッドまでは呼んでいない。そう書く）。
高速フィード  : 公開で確かめられるのは WS の newHeads・pending（Flashblocks 型）まで。有料の専用フィードは「未接続（契約が要る）」。

結果は data/coverage/conn.json：{chain_key: {...}}。チェーンの判定：
  rpc_ok（HTTP がつながり、ブロックが 1 時間以内）／stale（つながるが最新ブロックが古い）／no_public_endpoint（一覧に公開の接続先が無い）
  ／unreachable（載っている接続先が全部だめ）。「公開 RPC が無い」と「つながらなかった」を分ける。
"""
import asyncio
import json
import socket
import ssl
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlparse

import requests

from common import UA, load, save, now, get_json

T_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
MAX_URLS = 6          # 1 チェーンで試す HTTP の数
KEEP = 4              # 残す動く接続先の数


def rpc(url, method, params, timeout=8):
    t = time.monotonic()
    r = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=timeout,
                      headers={"Content-Type": "application/json", **UA})
    j = r.json()
    ms = round((time.monotonic() - t) * 1000)
    if isinstance(j, dict) and "result" in j and j.get("error") is None:
        return j["result"], ms, None
    return None, ms, json.dumps(j.get("error") if isinstance(j, dict) else j)[:160]


def probe_evm_url(url, cid):
    out = {"url": url, "ok": False}
    try:
        r, ms1, e = rpc(url, "eth_chainId", [])
        if r is None or int(r, 16) != cid:
            out["error"] = e or f"chainId {r}"
            return out
        r, ms2, e = rpc(url, "eth_blockNumber", [])
        if r is None:
            out["error"] = e
            return out
        out.update(ok=True, block=int(r, 16), ms=round(statistics.median([ms1, ms2])))
    except Exception as e:  # noqa: BLE001
        out["error"] = f"{type(e).__name__}: {str(e)[:80]}"
    return out


def evm_capabilities(url, block):
    """動いた接続先 1 つで、調査と本番に要る機能を実際に呼んで確かめる。"""
    cap = {}
    try:
        b, _, e = rpc(url, "eth_getBlockByNumber", ["latest", False])
        if b:
            cap["block_time"] = int(b["timestamp"], 16)
            cap["block_age_sec"] = int(time.time()) - cap["block_time"]
            cap["base_fee_wei"] = int(b["baseFeePerGas"], 16) if b.get("baseFeePerGas") else None
            n = int(b["number"], 16)
            if n > 1000:
                o, _, _ = rpc(url, "eth_getBlockByNumber", [hex(n - 1000), False])
                if o:
                    cap["block_sec"] = round((cap["block_time"] - int(o["timestamp"], 16)) / 1000, 3)
    except Exception as e:  # noqa: BLE001
        cap["block_error"] = str(e)[:80]
    try:
        g, _, _ = rpc(url, "eth_gasPrice", [])
        cap["gas_price_wei"] = int(g, 16) if g else None
    except Exception:  # noqa: BLE001
        pass
    for span in (1000, 100, 10):   # アドレスなしの getLogs が通る幅
        try:
            r, ms, e = rpc(url, "eth_getLogs", [{"fromBlock": hex(max(0, block - span)), "toBlock": hex(block), "topics": [[
                "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"]]}], timeout=15)
            if r is not None:
                cap["getlogs_no_address_span"] = span
                cap["getlogs_ms"] = ms
                break
            cap["getlogs_error"] = e
        except Exception as e:  # noqa: BLE001
            cap["getlogs_error"] = str(e)[:80]
    # 試算の道具（本番の閉じ込めの守りが使う。live/ai_live.py は eth_simulateV1、無ければ debug_traceCall）
    try:
        r, _, e = rpc(url, "eth_simulateV1", [{"blockStateCalls": [{"calls": [{"from": "0x" + "00" * 19 + "01", "to": "0x" + "00" * 19 + "02", "value": "0x0"}]}]}, "latest"])
        cap["eth_simulateV1"] = r is not None
    except Exception:  # noqa: BLE001
        cap["eth_simulateV1"] = False
    try:
        r, _, e = rpc(url, "debug_traceCall", [{"from": "0x" + "00" * 19 + "01", "to": "0x" + "00" * 19 + "02"}, "latest", {"tracer": "callTracer"}])
        cap["debug_traceCall"] = r is not None
    except Exception:  # noqa: BLE001
        cap["debug_traceCall"] = False
    try:
        r, _, e = rpc(url, "eth_getBlockByNumber", ["pending", False])
        cap["pending_block"] = bool(r)
    except Exception:  # noqa: BLE001
        cap["pending_block"] = False
    try:   # Multicall3（決まったアドレス）があるか
        r, _, _ = rpc(url, "eth_getCode", ["0xcA11bde05977b3631167028862bE2a173976CA11", "latest"])
        cap["multicall3"] = bool(r and len(r) > 4)
    except Exception:  # noqa: BLE001
        pass
    return cap


async def _ws_try(url, msg, timeout=8):
    import websockets
    t = time.monotonic()
    async with websockets.connect(url, open_timeout=timeout, close_timeout=2, max_size=2 ** 22) as ws:
        await ws.send(json.dumps(msg))
        raw = await asyncio.wait_for(ws.recv(), timeout)
        return raw[:200] if isinstance(raw, str) else "<bytes>", round((time.monotonic() - t) * 1000)


def probe_ws(url, msg=None, expect="result"):
    msg = msg or {"jsonrpc": "2.0", "id": 1, "method": "eth_subscribe", "params": ["newHeads"]}
    try:
        raw, ms = asyncio.run(_ws_try(url, msg))
        ok = (expect in raw) and ("error" not in raw.lower()[:120] or expect == "")
        return {"url": url, "ok": bool(ok), "ms": ms, "first": raw[:100]}
    except Exception as e:  # noqa: BLE001
        return {"url": url, "ok": False, "error": f"{type(e).__name__}: {str(e)[:80]}"}


def probe_grpc(hostport):
    """TCP＋TLS(ALPN h2)。gRPC のメソッドは呼んでいない（grpcio なし）。平文の gRPC（TLS なし）は TCP だけ確かめる。"""
    hp = hostport.replace("grpc://", "").replace("https://", "").replace("http://", "").strip("/")
    host, _, port = hp.partition(":")
    port = int(port or 443)
    out = {"endpoint": hp, "tcp": False, "tls_h2": False}
    try:
        t = time.monotonic()
        with socket.create_connection((host, port), timeout=6) as s:
            out["tcp"] = True
            out["ms"] = round((time.monotonic() - t) * 1000)
            try:
                ctx = ssl.create_default_context()
                ctx.set_alpn_protocols(["h2"])
                with ctx.wrap_socket(s, server_hostname=host) as t2:
                    out["tls_h2"] = t2.selected_alpn_protocol() == "h2"
            except Exception as e:  # noqa: BLE001
                out["tls_error"] = str(e)[:60]
    except Exception as e:  # noqa: BLE001
        out["error"] = f"{type(e).__name__}: {str(e)[:60]}"
    return out


def probe_evm(c):
    cid = int(c["key"].split(":")[1])
    res = {"key": c["key"], "kind": "evm", "checked_at": now(), "http_listed": len(c["rpc"]), "ws_listed": len(c["ws"])}
    if not c["rpc"] and not c["ws"]:
        res["state"] = "no_public_endpoint"
        return res
    # publicnode・drpc・公式らしいものを先に試す（順番だけ。全部同じテストを受ける）
    urls = sorted(c["rpc"], key=lambda u: (0 if any(x in u for x in ("publicnode", "drpc.org", "llamarpc")) else 1))[:MAX_URLS]
    tried = [probe_evm_url(u, cid) for u in urls]
    good = sorted([t for t in tried if t["ok"]], key=lambda t: t["ms"])[:KEEP]
    res["http_tried"] = len(tried)
    res["http_ok"] = [{"url": g["url"], "ms": g["ms"]} for g in good]
    res["http_errors"] = [{"url": urlparse(t["url"]).netloc, "error": t.get("error")} for t in tried if not t["ok"]][:4]
    if good:
        res["block"] = max(g["block"] for g in good)
        res["cap"] = evm_capabilities(good[0]["url"], res["block"])
        age = res["cap"].get("block_age_sec")
        res["state"] = "rpc_ok" if age is not None and age < 3600 else "stale"
    else:
        res["state"] = "unreachable"
    ws = []
    for u in c["ws"][:3]:
        w = probe_ws(u)
        ws.append(w)
        if w["ok"]:
            break
    res["ws_ok"] = [{"url": w["url"], "ms": w["ms"]} for w in ws if w["ok"]]
    res["ws_tried"] = len(ws)
    return res


def probe_cosmos(c):
    res = {"key": c["key"], "kind": "cosmos", "checked_at": now(), "http_ok": [], "grpc": []}
    apis = {"rest": list(c.get("rest", [])), "rpc": list(c.get("rpc", [])), "grpc": []}
    try:   # chain-registry の正本（grpc の入口はここにしか無い）
        j = get_json(f"https://raw.githubusercontent.com/cosmos/chain-registry/master/{c['registry_path']}/chain.json", timeout=20, tries=1)
        for k in ("rest", "rpc", "grpc"):
            apis[k] += [a["address"] for a in (j.get("apis") or {}).get(k, []) if a.get("address")]
    except Exception as e:  # noqa: BLE001
        res["registry_error"] = str(e)[:80]
    res["listed"] = {k: len(set(v)) for k, v in apis.items()}
    for u in list(dict.fromkeys(apis["rest"]))[:5]:
        try:
            t = time.monotonic()
            r = requests.get(u.rstrip("/") + "/cosmos/base/tendermint/v1beta1/blocks/latest", timeout=8, headers=UA)
            h = r.json()["block"]["header"]
            res["http_ok"].append({"url": u, "ms": round((time.monotonic() - t) * 1000), "type": "rest"})
            res["block"] = int(h["height"])
            res["block_time_iso"] = h["time"]
            break
        except Exception:  # noqa: BLE001
            continue
    for u in list(dict.fromkeys(apis["rpc"]))[:5]:
        try:
            t = time.monotonic()
            r = requests.get(u.rstrip("/") + "/status", timeout=8, headers=UA).json()
            si = (r.get("result") or r)["sync_info"]
            res["http_ok"].append({"url": u, "ms": round((time.monotonic() - t) * 1000), "type": "rpc"})
            res.setdefault("block", int(si["latest_block_height"]))
            res.setdefault("block_time_iso", si["latest_block_time"])
            break
        except Exception:  # noqa: BLE001
            continue
    for g in list(dict.fromkeys(apis["grpc"]))[:4]:
        p = probe_grpc(g)
        res["grpc"].append(p)
        if p["tls_h2"]:
            break
    if not any(apis.values()):
        res["state"] = "no_public_endpoint"
    elif res["http_ok"]:
        stale = False
        try:
            import datetime as dt
            ts = dt.datetime.fromisoformat(res["block_time_iso"][:19] + "+00:00").timestamp()
            res["block_age_sec"] = int(time.time() - ts)
            stale = res["block_age_sec"] > 3600
        except Exception:  # noqa: BLE001
            pass
        res["state"] = "stale" if stale else "rpc_ok"
    else:
        res["state"] = "unreachable"
    return res


def probe_seed(c):
    p = c.get("probe") or {}
    res = {"key": c["key"], "kind": c["kind"], "checked_at": now(), "http_ok": [], "grpc": [], "ws_ok": []}
    urls = [p.get("url")] + [u for u in c.get("rpc", []) if u != p.get("url")]
    for u in [x for x in urls if x][:3]:
        try:
            t = time.monotonic()
            if p["type"] == "jsonrpc":
                r, ms, e = rpc(u, p["method"], p.get("params", []), timeout=10)
                ok, first = r is not None, json.dumps(r)[:100] if r is not None else e
            elif p["type"] == "get":
                r = requests.get(u, timeout=10, headers=UA)
                ok, first = r.status_code == 200 and len(r.text) > 0, r.text[:100]
                ms = round((time.monotonic() - t) * 1000)
            else:
                r = requests.post(u, json=p.get("body", {}), timeout=10, headers={"Content-Type": "application/json", **UA})
                ok, first = r.status_code == 200 and len(r.text) > 1, r.text[:100]
                ms = round((time.monotonic() - t) * 1000)
            if ok:
                res["http_ok"].append({"url": u, "ms": ms, "first": first})
                break
            res.setdefault("http_errors", []).append({"url": urlparse(u).netloc, "error": str(first)[:100]})
        except Exception as e:  # noqa: BLE001
            res.setdefault("http_errors", []).append({"url": urlparse(u).netloc, "error": f"{type(e).__name__}: {str(e)[:60]}"})
    for u in c.get("ws", [])[:2]:
        sub = p.get("ws_sub") or {}
        msg = sub.get("raw") or {"jsonrpc": "2.0", "id": 1, "method": sub.get("method", "chain_subscribeNewHeads"), "params": sub.get("params", [])}
        w = probe_ws(u, msg, expect="" if sub.get("raw") else "result")
        if w["ok"]:
            res["ws_ok"].append({"url": w["url"], "ms": w["ms"]})
        else:
            res.setdefault("ws_errors", []).append(w)
    for g in c.get("grpc", [])[:2]:
        res["grpc"].append(probe_grpc(g))
    if res["http_ok"]:
        res["state"] = "rpc_ok"
    elif any(g.get("tls_h2") for g in res["grpc"]):
        res["state"] = "grpc_only"      # HTTP の入口は無い・終了。gRPC の入口には TLS(h2) でつながる（メソッドは未確認＝ gRPC の実装が要る）
    else:
        res["state"] = "unreachable"
    return res


def probe_chain(c):
    try:
        if c["kind"] == "evm":
            return probe_evm(c)
        if c["kind"] == "cosmos":
            return probe_cosmos(c)
        if c.get("probe"):
            return probe_seed(c)
        return {"key": c["key"], "kind": c["kind"], "state": "no_public_endpoint", "checked_at": now(),
                "note": "外部の一覧に名前だけある（接続先も種類も載っていない）。接続の仕方から調べる必要がある＝未調査"}
    except Exception as e:  # noqa: BLE001
        return {"key": c["key"], "kind": c["kind"], "state": "probe_error", "error": str(e)[:160], "checked_at": now()}


def probe_venue(v):
    """取引所：ccxt で公開 API につなぐ（鍵なし）。銘柄の一覧が取れるか、板の先頭が取れるか。"""
    import ccxt
    out = {"key": v["key"], "ccxt_id": v["ccxt_id"], "checked_at": now(), "ok": False}
    try:
        ex = getattr(ccxt, v["ccxt_id"])({"enableRateLimit": True, "timeout": 15000})
        t = time.monotonic()
        m = ex.load_markets()
        out["ms_markets"] = round((time.monotonic() - t) * 1000)
        out["markets"] = len(m)
        out["spot"] = sum(1 for x in m.values() if x.get("spot"))
        out["swap"] = sum(1 for x in m.values() if x.get("swap"))
        out["future"] = sum(1 for x in m.values() if x.get("future"))
        out["option"] = sum(1 for x in m.values() if x.get("option"))
        out["has_ws"] = bool((ex.urls.get("api") or {}).get("ws")) if isinstance(ex.urls.get("api"), dict) else None
        out["has"] = {k: bool(ex.has.get(k)) for k in ("fetchOrderBook", "fetchTickers", "createOrder", "fetchFundingRate",
                                                        "fetchLiquidations", "fetchMyLiquidations", "sandbox")}
        sym = next((s for s in ("BTC/USDT", "BTC/USD", "BTC/USDC", "BTC/JPY", "BTC/USDT:USDT", "BTC/USDC:USDC") if s in m), None)
        if sym:
            t = time.monotonic()
            ob = ex.fetch_order_book(sym, limit=5)
            out["ms_book"] = round((time.monotonic() - t) * 1000)
            out["book_symbol"] = sym
            out["book_ok"] = bool(ob.get("bids") and ob.get("asks"))
            mk = m[sym]
            out["taker_fee"] = mk.get("taker")
        out["ok"] = True
    except Exception as e:  # noqa: BLE001
        out["error"] = f"{type(e).__name__}: {str(e)[:120]}"
    return out


def main():
    chains = load("chains.json", {})
    prev = load("conn.json", {})
    only = sys.argv[1] if len(sys.argv) > 1 else "all"
    budget = int(sys.argv[2]) if len(sys.argv) > 2 else 1500
    todo = [c for c in chains.values() if not c["testnet"]]
    workers = 48
    if only == "retry":     # つながらなかったものだけ、並行を減らしてもう 1 回（混雑での見落としを減らす）。2 回だめなら unreachable のまま
        todo = [c for c in todo if (prev.get(c["key"]) or {}).get("state") in ("unreachable", "probe_error")]
        workers = 20
    elif only not in ("all", "venues"):
        todo = [c for c in todo if c["kind"] == only or c["key"] == only]
    elif only == "venues":
        todo = []
    # 古い順（未確認が先）。TVL の大きい順を二番目の鍵に
    todo.sort(key=lambda c: ((prev.get(c["key"]) or {}).get("checked_at", ""), -(c.get("tvl_usd") or 0)))
    t0 = time.time()
    done = 0
    with ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(probe_chain, c): c for c in todo}
        for f in as_completed(futs):
            r = f.result()
            if only == "retry":
                r["retried"] = True
            prev[r["key"]] = r
            done += 1
            if done % 200 == 0:
                save("conn.json", prev)
                print(f"  {done}/{len(todo)} {round(time.time() - t0)}s", flush=True)
            if time.time() - t0 > budget:
                print("budget reached; 残りは次の回", flush=True)
                for g in futs:
                    g.cancel()
                break
    save("conn.json", prev)
    if only in ("all", "venues"):
        venues = [v for v in load("venues.json", []) if v.get("ccxt_id")]
        vprev = load("conn_venues.json", {})
        with ThreadPoolExecutor(16) as ex:
            for r in ex.map(probe_venue, venues):
                vprev[r["key"]] = r
        save("conn_venues.json", vprev)
        print("venues ok", sum(1 for r in vprev.values() if r["ok"]), "/", len(vprev))
    cnt = {}
    for r in prev.values():
        cnt[(r["kind"], r["state"])] = cnt.get((r["kind"], r["state"]), 0) + 1
    for k in sorted(cnt):
        print(k, cnt[k])


if __name__ == "__main__":
    main()
