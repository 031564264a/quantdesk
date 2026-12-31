#!/usr/bin/env python3
"""公開 RPC の一覧（chainlist.org の rpcs.json）から、メインネットの公開ノードを集めて動作を確かめ、
config/public_rpcs.json に書く。中継（rpc_relay）はこれを読み、チェーンごとに複数の公開ノードへ振り分ける。

- 対象：テストネットを除き、TVL の大きい順に上位 MAX_CHAINS チェーン。鍵の要る URL（${...} を含む）と追跡ありのものは除く。
- 確認：eth_chainId がそのチェーン ID と一致し、eth_blockNumber が返ること（1件ずつ、10秒で打ち切り）。
- 12-31：先頭のブロックが、同じチェーンのいちばん新しい口より STALE_SEC より古い口は入れない。番号が返るかだけを見ていて、何日も前で止まった口が
  479 のうち 7 つ入っていた（Mantle 88 日前・Monad 28 日前・Metis 11 日前・Story 142 日前など）。そこに当たった読み取りは、古い値か空の返事になる。
- 1チェーンにつき最大 MAX_PER_CHAIN 個の動く接続先を残す。順番は (1) ログ（eth_getLogs）を読めるもの (2) いま中継で実績のあるもの (3) 速い順。
  12-24 paper-judge（P200）：前は 1 回の速さだけで決めていて、6 時間ごとの作り直しで、失敗のほぼ無い Base の 2 本がログを読めない口に入れ替わった。
- チェーン名：中継で使っている名前（arbitrum など）に合わせる。それ以外は chainlist の shortName を小文字にしたもの。
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
MAX_CHAINS = int(sys.argv[1]) if len(sys.argv) > 1 else 150
MAX_PER_CHAIN = 10   # 16:40 オーナー「RPC を増やせるなら増やして」：1 チェーン 4→10 の公開ノード
KNOWN = {1: "ethereum", 42161: "arbitrum", 8453: "base", 10: "optimism", 137: "polygon", 43114: "avalanche", 56: "bsc",
         100: "gnosis", 534352: "scroll", 324: "zksync", 146: "sonic", 42220: "celo", 59144: "linea", 5000: "mantle",
         1088: "metis", 1868: "soneium", 9745: "plasma", 57073: "ink", 250: "fantom", 130: "unichain", 80094: "berachain",
         999: "hyperevm", 747474: "katana", 480: "worldchain", 143: "monad", 4326: "megaeth", 1301: "unichain-sepolia",
         81457: "blast", 1284: "moonbeam"}
# 12-31：chainlist の預かり資産が 0 と出て上位から落ちるが、清算の市場を見ているチェーン（観測の道具 tools/observe_liq.py が使う）
ALSO = {480, 81457, 1135, 1284, 1923, 21000000}


STALE_SEC = 300                          # いちばん新しい口より先頭ブロックの時刻がこれより古い口は入れない（秒）
LOG_SPAN = 1000                          # ログの読みを確かめる幅（ブロック）
LOG_ADDR = "0x000000000000000000000000000000000000dead"   # 番地の指定が要る提供元があるので付ける（答えは 0 件でよい）
PROVEN_CALLS, PROVEN_FAIL = 100, 0.10    # 実績：100 回以上呼ばれて、失敗が 1 割未満
FAIL_KINDS = ("timeout", "server_error", "rate_limited", "bad_response")   # tools/relay_doctor.py と同じ


def proven_urls(public, stats):
    """いまの一覧と中継の成績（wiki/status/relay_stats.json）から、実績のある公開ノードの URL。"""
    url = {f"pub_{c['name']}_{i}": e["url"] for c in public for i, e in enumerate(c.get("endpoints") or [])}
    out = set()
    for p in stats.get("providers") or []:
        n = p.get("calls") or 0
        bad = sum((p.get("errors") or {}).get(k, 0) for k in FAIL_KINDS)
        if p.get("name") in url and n >= PROVEN_CALLS and bad / n < PROVEN_FAIL:
            out.add(url[p["name"]])
    return out


def pick(found, proven, n=MAX_PER_CHAIN):
    """found = [(ms, url, ログを読めるか)] から n 個。ログを読める → 実績がある → 速い、の順。"""
    return sorted(found, key=lambda f: (not f[2], f[1] not in proven, f[0]))[:n]


def fresh(found):
    """found = [(ms, url, ログを読めるか, 先頭の古さ〔秒〕)] から、止まっている口を外す。古さが読めなかった口（None）は残す。比べるのは「今」でなく
    同じチェーンのいちばん新しい口（ブロックがめったに出来ないチェーンを、まるごと落とさないため）。"""
    ages = [f[3] for f in found if f[3] is not None]
    return [f[:3] for f in found if f[3] is None or f[3] <= min(ages) + STALE_SEC]


def load(p, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def probe(url, cid):
    """(ミリ秒, ログを読めるか, 先頭ブロックの古さ〔秒。読めなければ None〕)。動かなければ None。"""
    t0 = time.monotonic()
    try:
        a = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": "eth_chainId", "params": []}, timeout=10).json()
        if int(a["result"], 16) != cid:
            return None
        b = requests.post(url, json={"jsonrpc": "2.0", "id": 2, "method": "eth_blockNumber", "params": []}, timeout=10).json()
        head = int(b["result"], 16)
        ms = round((time.monotonic() - t0) * 1000)
    except Exception:  # noqa: BLE001
        return None
    try:
        h = requests.post(url, json={"jsonrpc": "2.0", "id": 4, "method": "eth_getBlockByNumber", "params": [hex(head), False]}, timeout=10).json()["result"]
        age = round(time.time() - int(h["timestamp"], 16))
    except Exception:  # noqa: BLE001
        age = None
    try:
        flt = {"fromBlock": hex(max(0, head - LOG_SPAN)), "toBlock": hex(max(0, head - 1)), "address": LOG_ADDR}
        c = requests.post(url, json={"jsonrpc": "2.0", "id": 3, "method": "eth_getLogs", "params": [flt]}, timeout=10).json()
        return ms, isinstance(c.get("result"), list), age
    except Exception:  # noqa: BLE001
        return ms, False, age


def main():
    data = requests.get("https://chainlist.org/rpcs.json", timeout=60).json()
    chains = [c for c in data if not c.get("isTestnet") and "test" not in c.get("name", "").lower()
              and c.get("chainId") and c.get("rpc")]
    chains.sort(key=lambda c: -(c.get("tvl") or 0))
    chains = chains[:MAX_CHAINS] + [c for c in chains[MAX_CHAINS:] if c["chainId"] in ALSO]
    try:   # 12-22：点検（tools/relay_doctor.py）が外した公開ノードは、期限まで入れない（代わりに次に速いノードが入る）
        bad = {u for u, t in json.loads((ROOT / "config/rpc_bad.json").read_text()).items() if t > time.time()}
    except (OSError, ValueError):
        bad = set()
    jobs = []
    for c in chains:
        for r in c["rpc"]:
            url = r["url"] if isinstance(r, dict) else r
            track = r.get("tracking") if isinstance(r, dict) else None
            if url not in bad and url.startswith("https://") and "${" not in url and "{" not in url and track in (None, "none", "limited"):
                jobs.append((c["chainId"], url))
    with ThreadPoolExecutor(32) as ex:
        ms = list(ex.map(lambda j: probe(j[1], j[0]), jobs))
    proven = proven_urls(load(ROOT / "config/public_rpcs.json", []), load(ROOT / "wiki/status/relay_stats.json", {}))
    ok = {}
    for (cid, url), m in zip(jobs, ms):
        if m is not None:
            ok.setdefault(cid, []).append((m[0], url, m[1], m[2]))
    alive, ok = sum(map(len, ok.values())), {cid: fresh(v) for cid, v in ok.items()}
    out = []
    for c in chains:
        eps = pick(ok.get(c["chainId"], []), proven)
        if not eps:
            continue
        name = KNOWN.get(c["chainId"]) or (c.get("shortName") or c["name"]).lower().replace(" ", "-")
        out.append({"name": name, "chain_id": c["chainId"], "title": c["name"], "tvl": round(c.get("tvl") or 0),
                    "endpoints": [{"url": u, "ms": m, "logs": lg} for m, u, lg in eps]})
    (ROOT / "config/public_rpcs.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(json.dumps({"chains_tried": len(chains), "endpoints_tried": len(jobs), "chains_ok": len(out),
                      "stale_dropped": alive - sum(map(len, ok.values())),
                      "endpoints_ok": sum(len(c["endpoints"]) for c in out),
                      "logs_ok": sum(e["logs"] for c in out for e in c["endpoints"]), "proven": len(proven),
                      "proven_kept": sum(e["url"] in proven for c in out for e in c["endpoints"]),
                      "sample": [c["name"] for c in out[:120]]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
