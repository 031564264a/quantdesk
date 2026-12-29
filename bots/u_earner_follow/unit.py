"""u_earner_follow（runner の単位）：見つかった稼ぎ手を追いかけ、「まねるためのデータ」を1人あたり数十件ためる。

なぜ（オーナー指示 2026-12-14 15:16「稼ぎ手の数と、まねるデータの数が圧倒的に足りない」、notes/sources/aikawa-hibiki.md）：
  これまで1人の稼ぎ手について証拠の取引が 1〜5 件しかなく、作り手（DeepSeek・Codex）は手口をまねようがなかった。
  あいかわさんの漏斗は「機械的チェック → LLM で全体把握 → 有望なものを深掘り」。これは深掘りの材料を機械的に集める段。
やり方（1 回 50 秒の予算）：
  1. 対象：u_earner_verify が plausible にした稼ぎ手を最優先、次に notes/earners の未確認のもの（no_profit・overstated は除く）。
  2. 稼ぎ手の呼び出し先（なければ稼ぎ手本人）の ERC20 Transfer（出・入）のログを直近から遡り、取引を集める。
  3. 1 取引ずつ receipt を読み、受け取り − 支払い − ガス代（DeFiLlama の価格）、使ったトークン、相手（プール等）、
     送信者、ブロック、時刻を記録する（paper.jsonl ＝ まねるデータ、wiki に末尾が出る）。
  4. 稼ぎ手ごとに集計：取引数、純益の合計・中央値、プラスの割合、よく使うトークン・相手、ガス、動く時間帯。
自己完結。読むだけで、取引は送らない。中継の research レーンと DeFiLlama の価格 API だけを使う。
"""
import json
import re
import statistics
import time
from pathlib import Path

import requests
from eth_abi import decode

INTERVAL_SEC = 300
ENABLED = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RELAY = "http://127.0.0.1:8545/research/"
LLAMA = "https://coins.llama.fi/prices/current/"
HDR = {"X-QD-Caller": "u_earner_follow"}
T_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
STEP_BUDGET_SEC = 50
TX_PER_EARNER_STEP = 12
MAX_TARGETS = 12
REST_EMPTY_SEC = 6 * 3600   # 12-23 meta（P142）：見ても新しい取引が無かった相手は、この時間は後ろへ回す
MAX_WITH_ROWS = 800         # データを持つ人数の上限（状態のファイルと成績表が大きくなりすぎないように。今は約 270 人）
THIN_PROBES = 3   # 12-15 05:20 Opus（P34）：verify が thin（確かめられた取引 1 件）にした相手を、1 回 3 人ずつ交代で追って取引を集める
LOOKBACK_BLOCKS = 20000
CHUNK = 2000
BLOCKWALK_MAX = 120   # getLogs の無いチェーンで 1 回に読む先頭ブロック数
LLAMA_CHAIN = {"avalanche": "avax", "gnosis": "xdai", "zksync": "era", "hyperevm": "hyperliquid"}
NATIVE = {"polygon": "coingecko:polygon-ecosystem-token", "bsc": "coingecko:binancecoin", "avalanche": "coingecko:avalanche-2",
          "gnosis": "coingecko:xdai", "celo": "coingecko:celo", "mantle": "coingecko:mantle", "sonic": "coingecko:sonic-3"}


def rpc(chain, method, params, timeout=30):
    j = requests.post(RELAY + chain, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers=HDR, timeout=timeout).json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j["result"]


def get_logs(chain, topics, frm, to, depth=0, address=None):
    q = {"topics": topics, "fromBlock": hex(frm), "toBlock": hex(to)}
    if address:
        q["address"] = address
    try:
        return rpc(chain, "eth_getLogs", [q])
    except RuntimeError as e:
        # 12-15 19:50 Opus（P45）：ethereum の一部の提供元は「25 ブロックまで」。中継は範囲エラーを提供元を替えずに返すので、
        # 小さい上限（200 未満）なら同じ要求を 3 回まで出し直し、別の提供元に当たるのを待つ（2000 を 25 に割ると 160 回になるため）
        m = re.search(r"must not exceed (\d+) blocks", str(e))
        if m and int(m.group(1)) < 200 and depth == 0:
            for _ in range(3):
                time.sleep(0.4)
                try:
                    return rpc(chain, "eth_getLogs", [q])
                except RuntimeError as e2:
                    if "must not exceed" not in str(e2):
                        e = e2
                        break
        if to - frm >= 20 and depth < 6 and any(w in str(e).lower() for w in ("range", "limit", "too many", "block", "large")):
            mid = (frm + to) // 2
            return (get_logs(chain, topics, frm, mid, depth + 1, address)
                    + get_logs(chain, topics, mid + 1, to, depth + 1, address))
        raise


def targets(data=None):
    """plausible を先に、次に未確認。ノートの見出しから (chain, address, contract) を読む。
    12-15 01:20 Opus（P28）：no_edge が確定した相手（価格付き 50 件以上・純益 0 以下・プラス 6 割未満）は枠の後ろへ回す。
    MAX_TARGETS 12 を no_edge 4 人が埋め、新しい plausible 4 人（avalanche・bsc×2・celo）と overstated 3 人が追われていなかった。"""
    verdicts, evented = {}, set()
    try:
        b = json.loads((ROOT / "runner" / "scoreboard.json").read_text())["board"].get("u_earner_verify", {}).get("latest", {})
        for e in b.get("earners", []):
            verdicts[e["note"]] = e["verdict"]
        verdicts.update((b.get("cumulative") or {}).get("verdicts", {}))   # 17:20 Opus：過去の回の one_sided 等も除く
        for k in (b.get("cumulative") or {}).get("plausible", []):   # これまでに本物と確かめた全ノート
            verdicts[k] = "plausible"
        evented = set((b.get("cumulative") or {}).get("plausible_evented", []))   # プロトコルのイベントで手口が裏付けられた相手
    except Exception:  # noqa: BLE001
        pass
    out = []
    for f in (ROOT / "notes" / "earners").glob("*.md"):
        t = f.read_text()
        head = re.match(r"# (\S+) (0x[0-9a-fA-F]{40})", t)
        if not head:
            continue
        v = verdicts.get(f.name, "unverified")
        # 12-15 09:20 Opus（P27）：overstated は「scout の主張が実額の10倍超」なだけで、receipt では両側・2件以上・1件0.05ドル以上・プラス
        # （verify の判定順で one_sided・thin・dust・no_profit を通過済み）。稼ぎ手としては本物なので追う。
        if v in ("no_profit", "one_sided"):   # 16:20 Opus：one_sided（引き出し・借入）は稼ぎ手ではない
            continue
        c = re.search(r"呼び出し先 (0x[0-9a-fA-F]{40})", t)
        m = re.search(r"推定利益 ([0-9.]+) ドル", t)
        ev = re.search(r"証拠の取引：(.+)", t)
        out.append({"evidence": re.findall(r"0x[0-9a-fA-F]{64}", ev.group(1)) if ev else [], "note": f.name, "chain": head.group(1).lower(), "addr": head.group(2).lower(),
                    "contract": c.group(1).lower() if c else None, "verdict": v, "claim": float(m.group(1)) if m else 0.0})
    def settled(n):
        rows = ((data or {}).get(n) or {}).get("rows") or []
        if len(rows) < 50:
            return 0
        s_ = summarize(rows)
        return 1 if (s_.get("priced_txs") or 0) >= 50 and (s_.get("net_sum_usd") or 0) <= 0 and (s_.get("positive_share") or 0) < 0.6 else 0
    # 12-15 02:20 Opus（P28 2回目）：同じ優先度の中では取引の少ない相手を先に。unichain の blockwalk（予算の 6 割）と
    # anubi・fantom が 50 秒を使い切り、新しい plausible（bsc×2・celo・avalanche）は rows 0 のままだった。
    nrows = lambda n: len(((data or {}).get(n) or {}).get("rows") or [])  # noqa: E731
    # 12-23 meta（P142）：推定額の大きい順だけだと、取引の増えない同じ 12 人が毎回先頭に残り、plausible 3,204 人のうち 2,932 人は
    # 一度も見られず、new_rows が 0 のままだった。空振りした相手は REST_EMPTY_SEC 後ろへ回し、イベントで裏付けのある相手を先にする。
    now = time.time()
    resting = lambda n: 1 if now - (((data or {}).get(n) or {}).get("empty_at") or 0) < REST_EMPTY_SEC else 0  # noqa: E731
    full = sum(1 for v in (data or {}).values() if v.get("rows")) >= MAX_WITH_ROWS
    out.sort(key=lambda x: (settled(x["note"]), resting(x["note"]), 1 if full and not nrows(x["note"]) else 0, {"plausible": 0, "understated": 0, "overstated": 1}.get(x["verdict"], 2),
                            0 if x["note"] in evented else 1,
                            0 if nrows(x["note"]) < 30 else 1, -x["claim"]))
    return out   # 呼び出し側が先頭 MAX_TARGETS だけを追う（集計は全員分）


def prices(keys, cache):
    now = time.time()
    need = [k for k in keys if k not in cache or now - cache[k][2] > 3600]
    for i in range(0, len(need), 60):
        try:
            j = requests.get(LLAMA + ",".join(need[i:i + 60]), timeout=30).json().get("coins", {})
        except Exception:  # noqa: BLE001
            j = {}
        for k in need[i:i + 60]:
            v = j.get(k) or {}
            cache[k] = (v.get("price"), v.get("decimals"), now)


def analyze(chain, tx, wallet, pcache):
    r = rpc(chain, "eth_getTransactionReceipt", [tx])
    t = rpc(chain, "eth_getTransactionByHash", [tx])
    w = set(wallet) | {(t.get("from") or "").lower()}
    flows, peers = {}, {}
    for lg in r.get("logs", []):
        tp = lg.get("topics") or []
        if len(tp) != 3 or tp[0] != T_TRANSFER or len(lg.get("data", "")) < 66:
            continue
        frm, to = "0x" + tp[1][-40:], "0x" + tp[2][-40:]
        if (to in w) == (frm in w):
            continue
        amt = decode(["uint256"], bytes.fromhex(lg["data"][2:66]))[0]
        tok = lg["address"].lower()
        flows[tok] = flows.get(tok, 0) + (amt if to in w else -amt)
        peer = frm if to in w else to
        peers[peer] = peers.get(peer, 0) + 1
    lc = LLAMA_CHAIN.get(chain, chain)
    nat = NATIVE.get(chain, "coingecko:ethereum")
    prices([f"{lc}:{k}" for k in flows] + [nat], pcache)
    usd, unpriced = 0.0, 0
    for tok, amt in flows.items():
        p, dec, _ = pcache.get(f"{lc}:{tok}", (None, None, 0))
        if p is None or dec is None:
            unpriced += 1
            continue
        usd += amt / 10 ** dec * p
    wei = int(r.get("gasUsed", "0x0"), 16) * int(r.get("effectiveGasPrice", "0x0"), 16) + int(r.get("l1Fee") or "0x0", 16)
    npx = pcache.get(nat, (0, 0, 0))[0] or 0
    unpriced += not npx     # 12-27：ガス代がドルにできない取引は、ガス 0 の黒字にせず純益の集計から外す
    gas = wei / 1e18 * npx
    # 12-27：動く時間帯は取引が成立した時刻で数える（集めた時刻 t とは別に bt）
    bt = next((lg["blockTimestamp"] for lg in r.get("logs", []) if lg.get("blockTimestamp")), None)
    if bt is None:
        try:
            bt = rpc(chain, "eth_getBlockByNumber", [r.get("blockNumber"), False])["timestamp"]
        except Exception:  # noqa: BLE001  読めなければ時間帯にだけ入れない
            bt = None
    return {"tx": tx, "bt": int(bt, 16) if bt else None, "block": int(r.get("blockNumber", "0x0"), 16), "from": (t.get("from") or "").lower(),
            "to": (t.get("to") or "").lower(), "sel": (t.get("input") or "0x")[:10], "status": int(r.get("status", "0x1"), 16),
            "net_usd": round(usd - gas, 4), "gas_usd": round(gas, 4), "tokens": sorted(flows), "unpriced": unpriced,
            "peers": sorted(peers, key=lambda k: -peers[k])[:5]}


def summarize(rows):
    nets = [r["net_usd"] for r in rows if r.get("status") == 1 and not r.get("unpriced")]
    tok, peer, sel, hours = {}, {}, {}, {}
    for r in rows:
        for x in r.get("tokens", []):
            tok[x] = tok.get(x, 0) + 1
        for x in r.get("peers", []):
            peer[x] = peer.get(x, 0) + 1
        sel[r.get("sel")] = sel.get(r.get("sel"), 0) + 1
        if r.get("bt"):
            h = time.gmtime(r["bt"] + 9 * 3600).tm_hour
            hours[h] = hours.get(h, 0) + 1
    top = lambda d: [k for k, _ in sorted(d.items(), key=lambda kv: -kv[1])[:5]]  # noqa: E731
    return {"txs": len(rows), "priced_txs": len(nets), "net_sum_usd": round(sum(nets), 2),
            "net_median_usd": round(statistics.median(nets), 4) if nets else None,
            "positive_share": round(sum(1 for x in nets if x > 0) / len(nets), 3) if nets else None,
            "failed_txs": sum(1 for r in rows if r.get("status") != 1),
            "gas_avg_usd": round(statistics.mean(r["gas_usd"] for r in rows), 4) if rows else None,
            "top_tokens": top(tok), "top_peers": top(peer), "selectors": top(sel), "active_hours_jst": top(hours)}


def step(state):
    t0 = time.time()
    pcache = state.setdefault("prices", {})
    data = state.setdefault("data", {})       # note -> {"seen": [tx...], "rows": [...]}
    errors, new_rows = 0, 0
    errs = {}
    tg_all = targets(data)
    tg = tg_all[:MAX_TARGETS]
    # 12-15 05:20 Opus（P34）：verify の累計 301 件中 thin 133 件（44%）は証拠が 1 件しか無いだけで、誰も取引を集めていなかった。
    # 主な枠の後ろに、まだ取引の少ない thin を THIN_PROBES 人ずつ足す（交代で回る。主な相手の時間を使い切ったら回らない）。
    thin = [x for x in tg_all[MAX_TARGETS:] if x["verdict"] == "thin"]
    def dead(n):   # P25 10:20：10 件で no_edge と分かった thin は交代の最後へ（まだ見ていない thin を先に）
        r = (data.get(n) or {}).get("rows") or []
        if len(r) < 10:
            return 0
        s_ = summarize(r); pt = s_.get("priced_txs") or 0
        return 1 if pt >= 10 and pt * 2 >= len(r) and (s_.get("net_sum_usd") or 0) <= 0 and (s_.get("positive_share") or 0) <= 0.3 else 0
    thin.sort(key=lambda x: (dead(x["note"]), len((data.get(x["note"]) or {}).get("rows") or []) >= 30, (data.get(x["note"]) or {}).get("probed", 0)))
    for x in thin[:THIN_PROBES]:
        data.setdefault(x["note"], {"seen": [], "rows": [], "back": None})["probed"] = int(time.time())
    tg = tg + thin[:THIN_PROBES]
    for e in tg:
        if time.time() - t0 > STEP_BUDGET_SEC:
            break
        d = data.setdefault(e["note"], {"seen": [], "rows": [], "back": None})
        chain = e["chain"]
        rows_before = new_rows
        d["empty_at"] = int(time.time())   # 新しい取引が取れたら下で消す（失敗・空振りは後ろへ）
        # 16:20 Opus：まず稼ぎ手本人を追う（呼び出し先は Aave Pool のような共有契約のことがあり、他人の取引が混ざる）。
        # 本人の Transfer が窓に無いときだけ呼び出し先も見る。
        wallet = {e["addr"]}
        try:
            head = int(rpc(chain, "eth_blockNumber", []), 16)
            hi = head if d["back"] is None or len(d["rows"]) >= 120 else d["back"]
            lo = max(head - LOOKBACK_BLOCKS, hi - CHUNK)
            if lo >= hi:
                hi, lo = head, head - CHUNK
            if d.get("head_only"):
                # 19:20 Opus（P21）：提供元が「直近 N ブロックだけ」（BSC は 250）→ 遡らず、前回の続きから先頭までを毎回見る
                lo = max(int(d.get("last_head") or 0) + 1, head - d["head_only"] + 10)
                hi = head
            def flw(watch):
                ta = "0x" + "0" * 24 + watch[2:]
                try:
                    return get_logs(chain, [T_TRANSFER, ta], lo, hi) + get_logs(chain, [T_TRANSFER, None, ta], lo, hi)
                except RuntimeError as ex:
                    if "specify an address" not in str(ex).lower():
                        raise
                    # 提供元が address 指定を求める（polygon・optimism の publicnode）→ 証拠の取引で使ったトークンに絞る
                    if not d.get("tokens"):
                        tk = set()
                        for h in e["evidence"][:3]:
                            for lg in rpc(chain, "eth_getTransactionReceipt", [h]).get("logs", []):
                                if (lg.get("topics") or [None])[0] == T_TRANSFER:
                                    tk.add(lg["address"].lower())
                        d["tokens"] = sorted(tk)[:20]
                    if not d["tokens"]:
                        raise
                    return (get_logs(chain, [T_TRANSFER, ta], lo, hi, address=d["tokens"])
                            + get_logs(chain, [T_TRANSFER, None, ta], lo, hi, address=d["tokens"]))
            if d.get("blockwalk"):
                # 23:20 Opus（H）：eth_getLogs が method_not_supported のチェーン（unichain 等）は、先頭の直近ブロックを
                # 1 つずつ読み、稼ぎ手本人が送った取引だけを拾う（1 回 BLOCKWALK_MAX ブロックまで。全部は追えない＝標本）
                lo = max(int(d.get("last_head") or 0) + 1, head - BLOCKWALK_MAX + 1)
                hi = head
                hashes = []
                read_to = lo - 1     # 12-27：古い方から読み、実際に読んだ高さまでだけを数える（残りは次の回）
                for bn in range(lo, hi + 1):
                    if time.time() - t0 > STEP_BUDGET_SEC * 0.3:   # 02:20 Opus：0.6→0.3（他の相手の時間を残す）
                        break
                    blk = rpc(chain, "eth_getBlockByNumber", [hex(bn), True])
                    if not blk:
                        break
                    read_to = bn
                    hashes += [t["hash"] for t in blk.get("transactions", [])
                               if isinstance(t, dict) and (t.get("from") or "").lower() == e["addr"]]
                d["last_head"] = read_to
                d["walked"] = int(d.get("walked") or 0) + (read_to - lo + 1)
                if read_to < lo:
                    d.pop("empty_at", None)     # 1 ブロックも読めていないので「空振り」にしない
            else:
                logs = flw(e["addr"])
                if not logs and e["contract"]:
                    logs = flw(e["contract"])
                    wallet.add(e["contract"])
                hashes = [lg["transactionHash"] for lg in logs]
            d["back"] = lo
            if not d["rows"]:
                # 12-15 02:20 Opus（P28）：まだ 1 件も無い相手は、verify が receipt で確かめた証拠の取引から始める
                hashes = list(e["evidence"][:5]) + hashes
            txs = [h for h in dict.fromkeys(hashes) if h not in d["seen"]]
            for tx in txs[:TX_PER_EARNER_STEP]:
                if time.time() - t0 > STEP_BUDGET_SEC:
                    break
                row = analyze(chain, tx, wallet, pcache)
                row.update({"t": int(time.time()), "note": e["note"], "chain": chain})
                d["rows"] = (d["rows"] + [row])[-150:]
                d["seen"] = (d["seen"] + [tx])[-1000:]
                new_rows += 1
                with open(HERE / "paper.jsonl", "a") as f:
                    f.write(json.dumps(row) + "\n")
            if new_rows > rows_before:
                d.pop("empty_at", None)
            if d.get("head_only"):
                d["last_head"] = hi
        except Exception as ex:  # noqa: BLE001
            mm = re.search(r"only the latest (\d+) blocks", str(ex))
            if "method_not_supported" in str(ex) and not d.get("blockwalk"):
                d.pop("empty_at", None)
                d["blockwalk"] = True   # 次の回からブロックを直接読む（エラーには数えない）
                continue
            if mm and not d.get("head_only"):
                d["head_only"] = min(int(mm.group(1)), 240)   # 次の回から先頭だけを見る（エラーには数えない）
                d["back"] = None
                d.pop("empty_at", None)
                continue
            errors += 1
            errs[e["note"]] = str(ex)[:160]
    now = time.time()
    state["prices"] = {k: v for k, v in pcache.items() if now - v[2] <= 3600}
    live = {x["note"]: x["verdict"] for x in tg_all}
    summary = {n: {"verdict": live[n], **summarize(v["rows"])}
               for n, v in data.items() if v["rows"] and (live.get(n) in ("plausible", "understated", "overstated")
                                                          or (live.get(n) == "thin" and len(v["rows"]) >= 10))}   # P34
    # 21:20 Opus（P22）：100 件超で見て稼いでいない相手を no_edge に（価格付き 50 件以上・純益合計 0 以下・プラス率 6 割未満）。
    # 追跡は続けるが、作り手の「まねる相手」からは外す。copyable＝価格付き 10 件以上・プラス率 7 割以上・純益合計プラス。
    for s_ in summary.values():
        pt, ns, ps = s_.get("priced_txs") or 0, s_.get("net_sum_usd") or 0, s_.get("positive_share") or 0
        # 12-15 10:20 Opus（P25）：thin の 10〜36 件で「プラス率 3 割以下・純益 0 以下」が 16 人いても 50 件に届かず unproven のまま
        # 漏斗の「unproven」を水増ししていた。価格付きが取引の半分以上なら 10 件で no_edge にする（7 割の本物がこうなる確率は 1% 未満）。
        small = pt >= 10 and pt * 2 >= (s_.get("txs") or 0) and ns <= 0 and ps <= 0.3
        s_["edge"] = ("no_edge" if (pt >= 50 and ns <= 0 and ps < 0.6) or small else
                      "copyable" if pt >= 10 and ps >= 0.7 and ns > 0 else "unproven")
    # 17:20 Opus：unverified の稼ぎ手（base で純益 −1,500 万ドル等の偽物）や one_sided 等を作り手の「まねるデータ」に出さない
    total = sum(s["txs"] for s in summary.values())
    return {"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": errors, "new_rows": new_rows,
            "earners_followed": len(summary), "rows_total": total, "dataset": summary,
            "no_edge": sorted(n for n, v in summary.items() if v["edge"] == "no_edge"),
            "copyable": sorted(n for n, v in summary.items() if v["edge"] == "copyable"), "errors_detail": errs,
            "thin_probed": sum(1 for x in tg_all if x["verdict"] == "thin" and (data.get(x["note"]) or {}).get("probed")),
            "thin_with_rows": sum(1 for x in tg_all if x["verdict"] == "thin" and (data.get(x["note"]) or {}).get("rows")),
            "note": "まねるデータ：稼ぎ手ごとの取引（受け取り − 支払い − ガス、トークン、相手、関数、時間帯）。1件ずつは bots/u_earner_follow/paper.jsonl。"}
