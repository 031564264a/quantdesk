"""u_event_ledger：稼ぎにつながるイベント（清算・オークション・harvest）を、署名だけで全チェーンから集めて台帳にためる単位。

なぜ：2026-12-18 04:11 オーナー指示「調査する数がまず少ない。データが蓄積されていない。もっと効率的にデータを取得する仕組みを。
  あいかわのまねを」。それまでは u_liq_missed が 5 種類の署名を直近 3 時間だけ見て 24 時間の集計しか残さず、DefiLlama の調査表は
  LLM が 1 件ずつ深掘りするので 11,754 件中 53 件（0.5%）しか進んでいなかった。
まねた相手：あいかわさんの漏斗「機械的チェック → LLM で全体把握 → 有望なものを深掘り」（notes/sources/aikawa-hibiki.md、12/05 の記事）と
  「誰がこのプロトコルから、どうやって稼いでいるかを台帳で確かめる」。機械でできる部分（どの契約で・何回・誰が）を LLM 抜きで全部ためる。

やること（LLM もお金も使わない。研究用レーンの RPC だけ）：
  1. SIGS（清算・オークション・harvest の署名 20 余り）ごとに、アドレスを絞らず eth_getLogs。チェーンは中継が知っているもの全部を順番に。
  2. 前へ（最新まで）と後ろへ（過去 BACKFILL_DAYS 日まで）の両方に進み、SQLite（data/event_ledger.db）に 1 行ずつためる。消さない。
  3. 取引の送り主（稼ぎ手の候補）と呼び出し先を、契約ごとに少しずつ調べて足す（1 回 ENRICH_PER_STEP 件、標本の少ない契約から）。
  4. 契約ごとの集計（回数・7 日の回数・動いている日数・送り主の数・一番多い送り主の割合・証拠の取引）を export.json に書く。
     qd-sync が wiki の status/event_ledger.json に送り、調査役（Opus）は「回数が多く送り主が少ない」順に深掘りする。
注意：署名の一部（confidence が mid）は資料からの写しで、まだ自分で 1 件も拾えていないものがある。拾えた件数が証拠になる（by_sig）。
"""
import json
import sqlite3
import time
from pathlib import Path

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 60
ENABLED = True
RELAY_ROOT = "http://127.0.0.1:8545/"
RELAY = RELAY_ROOT + "research/"
HDR = {"X-QD-Caller": "u_event_ledger"}
STEP_BUDGET_SEC = 45
CHAINS_PER_STEP = 5
# 12-18 05:00：最初の 22 回で 152 チェーンを均等に回したら 11 件しか集まらなかった（1 回に進めるのは 2 チェーンほど）。
# 清算の多い主なチェーンを毎回 3 つ、それ以外を 1〜2 つずつ回す
PRIORITY = ["base", "ethereum", "arbitrum", "polygon", "optimism", "bsc", "avalanche", "gnosis", "linea", "scroll", "mantle", "sonic",
            "hyperevm", "unichain", "ink", "berachain", "sei", "celo", "blast", "mode", "fantom", "metis", "zksync", "katana", "worldchain",
            "flr", "kaia-mainnet", "plume-mainnet"]      # 12-23：Flare の Morpho は 100 日で約 382 万ドルあったのに、ここに無く 3 件しか読めていなかった
PRIORITY_PER_STEP = 3
BACKFILL_DAYS = 60          # 12-23：30 → 60。大きい清算は値下がりの日に固まり、静かな 7 日や 30 日では見えない（1 回に使う時間の上限は同じ）
CHUNK_MIN, CHUNK_START, CHUNK_MAX = 200, 2000, 50000
ENRICH_PER_STEP = 60
ENRICH_PER_SOURCE = 12           # 契約ごとに送り主を調べる取引の数（標本）
EXPORT_TOP = 600
FLASH_TOP = 400
ROOT = Path(__file__).resolve().parents[2]
DB = ROOT / "data" / "event_ledger.db"
EXPORT = Path(__file__).resolve().parent / "export.json"

# (名前, 種類, 署名, 確かさ)。名前は契約の型の目安。同じ署名を複数のプロトコルが使うことがある。
SIGS = [
    ("aave", "liquidation", "LiquidationCall(address,address,address,uint256,uint256,address,bool)", "high"),
    ("morpho_blue", "liquidation", "Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)", "high"),
    # 12-23：Morpho の早期清算。Liquidate とは別の契約・別の印で、12-05 に Ethereum・Base で数百件あったのに 1 件も数えていなかった
    ("morpho_pre", "liquidation", "PreLiquidate(bytes32,address,address,uint256,uint256,uint256)", "high"),
    # 12-24：Revert Lend（Uniswap v3 の LP が担保）。Arbitrum 142 件・Base 62 件あったのに 1 件も数えていなかった
    ("revert_lend", "liquidation", "Liquidate(uint256,address,address,uint256,uint256,uint256,uint256,uint256,uint256)", "high"),
    ("compound_v2", "liquidation", "LiquidateBorrow(address,address,uint256,address,uint256)", "high"),
    ("comet_absorb", "liquidation", "AbsorbCollateral(address,address,address,uint256,uint256)", "high"),
    ("comet_buy", "auction", "BuyCollateral(address,address,uint256,uint256)", "high"),
    ("euler_v2", "liquidation", "Liquidate(address,address,address,uint256,uint256)", "high"),
    ("liquity_v1", "liquidation", "TroveLiquidated(address,uint256,uint256,uint8)", "high"),
    ("liquity_v1_batch", "liquidation", "Liquidation(uint256,uint256,uint256,uint256)", "high"),
    ("maker_bark", "liquidation", "Bark(bytes32,address,uint256,uint256,uint256,address,uint256)", "high"),
    ("maker_clip_take", "auction", "Take(uint256,uint256,uint256,uint256,uint256,uint256,address)", "high"),
    ("llamalend", "liquidation", "Liquidate(address,address,uint256,uint256,uint256)", "high"),
    ("yearn_v2_harvest", "harvest", "Harvested(uint256,uint256,uint256,uint256)", "high"),
    ("beefy_harvest", "harvest", "StratHarvest(address,uint256,uint256)", "high"),
    ("fraxlend", "liquidation", "Liquidate(address,uint256,uint256,uint256,uint256,uint256,uint256)", "mid"),
    ("silo_or_firm", "liquidation", "Liquidate(address,address,uint256,uint256)", "mid"),
    ("exactly", "liquidation", "Liquidate(address,address,uint256,uint256,address,uint256)", "mid"),
    ("morpho_optimizer", "liquidation", "Liquidated(address,address,address,uint256,address,uint256)", "mid"),
    ("gearbox_v3", "liquidation", "LiquidateCreditAccount(address,address,address,uint256)", "mid"),
    ("geb", "liquidation", "Liquidate(bytes32,address,uint256,uint256,uint256,address,uint256)", "mid"),
    ("ajna_kick", "auction", "Kick(address,uint256,uint256,uint256,uint256)", "mid"),
    ("ajna_take", "auction", "Take(address,uint256,uint256,uint256,uint256,bool)", "mid"),
    ("ajna_bucket_take", "auction", "BucketTake(address,uint256,uint256,uint256,uint256,bool)", "mid"),
    # 12-18 05:15 オーナー指示「清算だけでなく裁定など自由に」：フラッシュローンの借り手＝1 取引で稼ぐ bot（裁定・清算・その他）の名簿になる。
    # 借り手の契約は topics[1] に入っているので、追加の問い合わせなしで分かる（who の列）。
    ("flash_aave_v3", "flash", "FlashLoan(address,address,address,uint256,uint8,uint256,uint16)", "high"),
    ("flash_balancer_v2", "flash", "FlashLoan(address,address,uint256,uint256)", "high"),
    ("flash_morpho", "flash", "FlashLoan(address,address,uint256)", "high"),
    ("flash_uniswap_v3", "flash", "Flash(address,address,uint256,uint256,uint256,uint256)", "high"),
    ("liquity_v1_redemption", "redemption", "Redemption(uint256,uint256,uint256,uint256)", "high"),
    ("yearn_v3_report", "harvest", "Reported(address,uint256,uint256,uint256,uint256,uint256,uint256)", "mid"),
    ("liquity_v2", "liquidation", "Liquidation(uint256,uint256,uint256,uint256,uint256,uint256,uint256,uint256,uint256,uint256)", "mid"),
]


def kec(s):
    h = keccak.new(digest_bits=256)
    h.update(s.encode())
    return "0x" + h.hexdigest()


TOPIC = {kec(sig): (name, kind, conf) for name, kind, sig, conf in SIGS}
FALLBACK_CHAINS = ["ethereum", "arbitrum", "base", "optimism", "polygon", "bsc", "avalanche", "gnosis", "scroll", "linea", "mantle",
                   "sonic", "celo", "zksync", "ink", "unichain", "hyperevm", "berachain", "mode", "blast", "metis", "fantom", "sei"]


def rpc(chain, method, params, timeout=25):
    j = requests.post(RELAY + chain, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers=HDR, timeout=timeout).json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j["result"]


def relay_chains():
    try:
        c = requests.get(RELAY_ROOT, timeout=5).json().get("chains")
        names = sorted(c.keys() if isinstance(c, dict) else c)
        return [n for n in names if isinstance(n, str)] or FALLBACK_CHAINS
    except Exception:  # noqa: BLE001
        return FALLBACK_CHAINS


def db():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB, timeout=10)
    c.execute("CREATE TABLE IF NOT EXISTS ev(chain TEXT, addr TEXT, sig TEXT, block INTEGER, ts INTEGER, tx TEXT, li INTEGER,"
              " PRIMARY KEY(chain, tx, li))")
    c.execute("CREATE INDEX IF NOT EXISTS ev_src ON ev(chain, addr, sig)")
    if "who" not in [r[1] for r in c.execute("PRAGMA table_info(ev)")]:
        c.execute("ALTER TABLE ev ADD COLUMN who TEXT")
    c.execute("CREATE INDEX IF NOT EXISTS ev_who ON ev(chain, who)")
    if "amt" not in [r[1] for r in c.execute("PRAGMA table_info(ev)")]:      # 12-23：1 回の大きさ（返済の量・生の単位）と、その通貨か市場
        c.execute("ALTER TABLE ev ADD COLUMN amt REAL")
        c.execute("ALTER TABLE ev ADD COLUMN tok TEXT")
    # 12-18 07:20：フラッシュローンは 2.5 時間で 19 万行（1 日 160 万行・240MB 相当）になり、ディスクと集計が重くなっていた。
    # 1 件ずつではなく「チェーン・借り手・日・貸し手」ごとの回数と証拠の取引 1 件にまとめる
    c.execute("CREATE TABLE IF NOT EXISTS flash(chain TEXT, who TEXT, day INTEGER, sig TEXT, n INTEGER, tx TEXT, first INTEGER, last INTEGER,"
              " PRIMARY KEY(chain, who, day, sig))")
    if c.execute("SELECT 1 FROM ev WHERE who IS NOT NULL LIMIT 1").fetchone():
        c.execute("INSERT INTO flash SELECT chain, who, ts / 86400, sig, COUNT(*), MAX(tx), MIN(ts), MAX(ts) FROM ev WHERE who IS NOT NULL "
                  "GROUP BY chain, who, ts / 86400, sig ON CONFLICT(chain, who, day, sig) DO UPDATE SET n = n + excluded.n")
        c.execute("DELETE FROM ev WHERE who IS NOT NULL")
        c.commit()
        c.execute("VACUUM")
    c.execute("CREATE TABLE IF NOT EXISTS txs(chain TEXT, tx TEXT, frm TEXT, dst TEXT, PRIMARY KEY(chain, tx))")
    c.execute("CREATE TABLE IF NOT EXISTS txfail(chain TEXT, tx TEXT, n INTEGER, at INTEGER, PRIMARY KEY(chain, tx))")   # 12-27：送り主が読めなかった取引
    return c


def head_info(chain, meta):
    """(最新のブロック, その時刻, ブロック間隔の秒)。間隔は 1 日 1 回測る。"""
    head = int(rpc(chain, "eth_blockNumber", []), 16)
    m = meta.setdefault(chain, {})
    if time.time() - m.get("bs_at", 0) > 86400 or not m.get("bs"):
        t1 = int(rpc(chain, "eth_getBlockByNumber", [hex(head), False])["timestamp"], 16)
        t0 = int(rpc(chain, "eth_getBlockByNumber", [hex(max(1, head - 1000)), False])["timestamp"], 16)
        m.update({"bs": max(0.05, (t1 - t0) / 1000), "bs_at": time.time(), "head_ts": t1, "head": head})
    return head, m["bs"]


RARE = [tp for tp, v in TOPIC.items() if v[1] != "flash"]


def scan(chain, frm, to, c=None, topics=None):
    """[frm, to] の全署名のログ。範囲が大きすぎて断られたら例外（呼び出し側が chunk を半分にする）。
    署名を OR でまとめた 1 回の問い合わせは 23 倍速いが、正しく扱わない提供元がある（12-16、Base で 0 件）。
    そこでチェーンごとに 1 度、署名ごとの結果と件数を見比べ、合っていたチェーンだけ OR を使う（c["or"]）。"""
    c = c if c is not None else {}
    topics = topics or list(TOPIC)
    if c.get("or") is True:
        return rpc(chain, "eth_getLogs", [{"topics": [topics], "fromBlock": hex(frm), "toBlock": hex(to)}])
    out = []
    for topic in topics:
        out += rpc(chain, "eth_getLogs", [{"topics": [topic], "fromBlock": hex(frm), "toBlock": hex(to)}])
    if out and c.get("or") is None:
        try:
            got = rpc(chain, "eth_getLogs", [{"topics": [topics], "fromBlock": hex(frm), "toBlock": hex(to)}])
            c["or"] = len(got) == len(out)
        except Exception:  # noqa: BLE001
            c["or"] = False
    return out


def size_of(sig, lg):
    """清算 1 件の返済の量（生の単位）と、数える単位（Aave は借入の通貨、Compound は市場、Morpho は市場の番号）。ほかの型は (None, None)。"""
    try:
        tps, d = lg["topics"], lg.get("data", "0x")[2:]
        w = lambda i: int(d[64 * i:64 * i + 64], 16)  # noqa: E731
        if sig == "aave":
            return float(w(0)), "0x" + tps[2][-40:].lower()
        if sig == "morpho_blue":
            return float(w(0)), tps[1].lower()
        if sig == "compound_v2":
            return float(w(2)), lg["address"].lower()
    except (KeyError, IndexError, ValueError):
        pass
    return None, None


def store(con, chain, logs, head, bs, now):
    n = 0
    for lg in logs:
        t = TOPIC.get((lg.get("topics") or [""])[0])
        if not t:
            continue
        blk = int(lg["blockNumber"], 16)
        ts = int(now - (head - blk) * bs)
        tps = lg.get("topics") or []
        if t[1] == "flash":
            if len(tps) > 1:
                con.execute("INSERT INTO flash VALUES(?,?,?,?,1,?,?,?) ON CONFLICT(chain, who, day, sig) DO UPDATE SET "
                            "n = n + 1, tx = excluded.tx, first = MIN(first, excluded.first), last = MAX(last, excluded.last)",
                            (chain, ("0x" + tps[1][-40:]).lower(), ts // 86400, t[0], lg["transactionHash"], ts, ts))
                n += 1
            continue
        cur = con.execute("INSERT OR IGNORE INTO ev(chain, addr, sig, block, ts, tx, li, amt, tok) VALUES(?,?,?,?,?,?,?,?,?)",
                          (chain, lg["address"].lower(), t[0], blk, ts, lg["transactionHash"], int(lg.get("logIndex", "0x0"), 16), *size_of(t[0], lg)))
        n += cur.rowcount
    return n


def advance(con, chain, cur, meta, now, res):
    """1 チェーンを前へ 1 区間、後ろへ 1 区間進める。cur＝{"hi","lo","chunk","done"}。"""
    head, bs = head_info(chain, meta)
    c = cur.setdefault(chain, {})
    chunk = c.get("chunk", CHUNK_START)
    if "hi" not in c:
        c["hi"] = c["lo"] = head - int(600 / bs)          # 初回は直近 10 分から
    floor = head - int(BACKFILL_DAYS * 86400 / bs)
    try:
        if c["hi"] <= head:                                # 前へ
            to = min(head, c["hi"] + chunk - 1)
            res["new"] += store(con, chain, scan(chain, c["hi"], to, c), head, bs, now)
            res["blocks"] += to - c["hi"] + 1
            c["hi"] = to + 1
        if c["lo"] > floor and c["lo"] > 1:                # 後ろへ（過去の蓄積）
            frm = max(floor, 1, c["lo"] - chunk)
            res["new"] += store(con, chain, scan(chain, frm, c["lo"] - 1, c, RARE), head, bs, now)   # 過去へは清算などの珍しいイベントだけ（フラッシュは量が多く範囲が縮むため）
            res["blocks"] += c["lo"] - frm
            c["lo"] = frm
        c["chunk"] = min(CHUNK_MAX, chunk * 2)
        c["days_back"] = round((head - c["lo"]) * bs / 86400, 2)
        c.pop("err", None)
    except Exception as e:  # noqa: BLE001
        c["chunk"] = max(CHUNK_MIN, chunk // 2)            # 断られたら区間を半分に
        c["err"] = str(e)[:120]
        c["fails"] = c.get("fails", 0) + 1
        res["errors"] += 1
    con.commit()


def enrich(con, deadline):
    """送り主をまだ調べていない取引を、標本の少ない契約から調べる。"""
    rows = con.execute(
        # 12-22：前は 1 件ごとに同じ契約の全件を数え直し、45 秒の予算が 241 秒になって送り主の確認が 0 件だった。先に 1 回だけ数える
        "WITH d AS MATERIALIZED (SELECT e2.chain c, e2.addr a, e2.sig s, COUNT(*) n FROM ev e2 JOIN txs t2 ON t2.chain=e2.chain AND t2.tx=e2.tx WHERE t2.frm<>'' "
        " GROUP BY e2.chain, e2.addr, e2.sig) "
        "SELECT e.chain, e.tx FROM ev e LEFT JOIN txs t ON t.chain=e.chain AND t.tx=e.tx "
        "LEFT JOIN d ON d.c=e.chain AND d.a=e.addr AND d.s=e.sig LEFT JOIN txfail f ON f.chain=e.chain AND f.tx=e.tx "
        # 12-27：読めなかった取引（前の版の空の送り主を含む）は 1 時間×回数だけ間をおいて 5 回まで。標本の数には入れない
        "WHERE (t.tx IS NULL OR t.frm='') AND COALESCE(d.n, 0) < ? AND (f.tx IS NULL OR (f.n < 5 AND f.at < ? - 3600 * f.n)) "
        "GROUP BY e.chain, e.tx ORDER BY e.ts DESC LIMIT ?",
        (ENRICH_PER_SOURCE, int(time.time()), ENRICH_PER_STEP)).fetchall()
    n = 0
    for chain, tx in rows:
        if time.time() > deadline:
            break
        try:
            t = rpc(chain, "eth_getTransactionByHash", [tx], timeout=10)
            if not t.get("from"):
                raise ValueError("no sender")
            con.execute("INSERT OR REPLACE INTO txs VALUES(?,?,?,?)", (chain, tx, t["from"].lower(), (t.get("to") or "").lower()))
            con.execute("DELETE FROM txfail WHERE chain=? AND tx=?", (chain, tx))
            n += 1
        except Exception:  # noqa: BLE001
            con.execute("INSERT INTO txfail VALUES(?,?,1,?) ON CONFLICT(chain, tx) DO UPDATE SET n = n + 1, at = excluded.at", (chain, tx, int(time.time())))
    con.commit()
    return n


def export(con, now):
    """契約ごとの集計。並びは「7 日の回数が多く、送り主が少ない」順（＝速さ勝負でなく、まねしやすい候補が上）。"""
    out = []
    q = ("SELECT chain, addr, sig, COUNT(*), SUM(ts > ?), SUM(ts > ?), MIN(ts), MAX(ts), COUNT(DISTINCT ts / 86400) "
         "FROM ev GROUP BY chain, addr, sig")
    for chain, addr, sig, n, n7, n1, t0, t1, days in con.execute(q, (now - 7 * 86400, now - 86400)).fetchall():
        acts = con.execute("SELECT t.frm, t.dst, COUNT(*), MAX(e.tx) FROM ev e JOIN txs t ON t.chain=e.chain AND t.tx=e.tx "
                           "WHERE e.chain=? AND e.addr=? AND e.sig=? AND t.frm<>'' GROUP BY t.frm ORDER BY 3 DESC", (chain, addr, sig)).fetchall()
        sampled = sum(a[2] for a in acts)
        kind = next(k for nm, k, _s, _c in SIGS if nm == sig)
        out.append({"chain": chain, "addr": addr, "sig": sig, "kind": kind, "n": n, "n_7d": n7 or 0, "n_24h": n1 or 0,
                    "first": t0, "last": t1, "active_days": days, "actors": len(acts), "sampled": sampled,
                    "top_share": round(acts[0][2] / sampled, 2) if sampled else None,
                    "top": [{"from": a[0], "to": a[1], "n": a[2], "tx": a[3]} for a in acts[:3]]})
    # 12-23：件数では見えない「1 回の大きさ」。通貨（市場）ごとに合計・最大・その取引を、合計の大きい順に 3 つ
    big = {}
    for chain, addr, sig, tok, n, tot, mx, tx in con.execute("SELECT chain, addr, sig, tok, COUNT(*), SUM(amt), MAX(amt), tx FROM ev WHERE amt IS NOT NULL "
                                                              "GROUP BY chain, addr, sig, tok ORDER BY 6 DESC").fetchall():
        big.setdefault((chain, addr, sig), []).append({"tok": tok, "n": n, "sum_raw": tot, "max_raw": mx, "max_tx": tx})
    for r in out:
        r["size"] = big.get((r["chain"], r["addr"], r["sig"]), [])[:3]
    out.sort(key=lambda r: -(r["n_7d"] / (1 + r["actors"])))
    by_sig, by_chain = {}, {}
    for r in out:
        by_sig[r["sig"]] = by_sig.get(r["sig"], 0) + r["n"]
        by_chain[r["chain"]] = by_chain.get(r["chain"], 0) + r["n"]
    total = sum(by_sig.values())
    # フラッシュローンの借り手（＝1 取引で稼ぐ bot）の名簿。動いている日数が多く、回数が中くらいのものがまねやすい
    fl = []
    fq = ("SELECT chain, who, SUM(n), SUM(CASE WHEN day >= ? THEN n ELSE 0 END), SUM(CASE WHEN day >= ? THEN n ELSE 0 END), "
          "COUNT(DISTINCT day), COUNT(DISTINCT sig), MAX(tx), MIN(first), MAX(last), GROUP_CONCAT(DISTINCT sig) FROM flash "
          "GROUP BY chain, who ORDER BY 4 DESC LIMIT ?")
    for chain, who, n, n7, n1, days, lenders, tx, t0, t1, sigs in con.execute(fq, ((now - 7 * 86400) // 86400, now // 86400, FLASH_TOP)).fetchall():
        fl.append({"chain": chain, "borrower": who, "n": n, "n_7d": n7 or 0, "n_24h": n1 or 0, "active_days": days, "lenders": lenders,
                   "via": sigs, "tx": tx, "first": t0, "last": t1})
    n_fl = con.execute("SELECT COALESCE(SUM(n), 0), COUNT(DISTINCT chain || who) FROM flash").fetchone()
    # 12-27：flash は日ごとのまとめなので、n_24h は直近 24 時間ではなく UTC の当日分
    rep = {"flash_n_24h_means": "UTC の当日分（直近 24 時間ではない）", "flash_events": n_fl[0], "flash_borrowers_total": n_fl[1], "flash_borrowers": fl, "updated": time.strftime("%Y-%m-%d %H:%M JST", time.gmtime(now + 9 * 3600)), "events": total, "sources": len(out),
           "chains_with_events": len(by_chain), "by_sig": by_sig, "by_chain": dict(sorted(by_chain.items(), key=lambda x: -x[1])),
           "top": out[:EXPORT_TOP]}
    EXPORT.write_text(json.dumps(rep, ensure_ascii=False))
    return rep


def step(state):
    t0 = time.time()
    now = int(t0)
    res = {"new": 0, "blocks": 0, "errors": 0}
    if t0 - state.get("chains_at", 0) > 6 * 3600 or not state.get("chains"):
        state["chains"], state["chains_at"] = relay_chains(), t0
    chains = state["chains"]
    cur, meta = state.setdefault("cur", {}), state.setdefault("meta", {})
    con = db()
    pri = [c for c in PRIORITY if c in chains] or chains
    rest = [c for c in chains if c not in pri] or chains
    ps, rs = state.get("rrp", 0) % len(pri), state.get("rr", 0) % len(rest)
    todo = (pri[ps:] + pri[:ps])[:PRIORITY_PER_STEP] + (rest[rs:] + rest[:rs])[:CHAINS_PER_STEP - PRIORITY_PER_STEP]
    todo = list(dict.fromkeys(todo))
    for i, chain in enumerate(todo):
        if time.time() - t0 > STEP_BUDGET_SEC * 0.55:      # 残りは送り主の確認に回す（12-18：送り主の分かった契約が 393 中 103）
            break
        try:
            advance(con, chain, cur, meta, now, res)
        except Exception as e:  # noqa: BLE001
            res["errors"] += 1
            cur.setdefault(chain, {})["err"] = str(e)[:120]
        if chain in pri and i < PRIORITY_PER_STEP:
            state["rrp"] = (state.get("rrp", 0) + 1) % len(pri)
        else:
            state["rr"] = (state.get("rr", 0) + 1) % len(rest)
    enriched = enrich(con, t0 + STEP_BUDGET_SEC)
    out = {"opportunities": res["new"], "est_net_usd": 0.0, "positive": 0, "errors": res["errors"], "new_events": res["new"],
           "blocks_scanned": res["blocks"], "enriched": enriched, "chains": len(chains)}
    if t0 - state.get("export_at", 0) > 600:
        rep = export(con, now)
        state["export_at"] = t0
        state["summary"] = {k: rep[k] for k in ("updated", "events", "sources", "chains_with_events", "by_sig", "flash_events", "flash_borrowers_total")}
        state["summary"]["top10"] = [{k: r[k] for k in ("chain", "addr", "sig", "n_7d", "actors", "top_share")} for r in rep["top"][:10]]
    con.close()
    back = [c.get("days_back", 0) for c in cur.values()]
    out.update(state.get("summary", {}))
    out["chains_started"] = len(cur)
    out["chains_failing"] = sum(1 for c in cur.values() if c.get("err"))
    out["chains_fast_query"] = sum(1 for c in cur.values() if c.get("or") is True)
    out["backfill_days_median"] = sorted(back)[len(back) // 2] if back else 0
    return out
