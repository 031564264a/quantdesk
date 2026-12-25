"""tx_skim（常駐の係、qd-tx-skim.service）：全チェーンの全取引を流し見て、取引・呼び出し先・送り主・トークン・稼いだ取引を台帳（SQLite）にためる単位。

なぜ：2026-12-18 08:09 オーナー指示「無料でできていたときもあるので、まずは量を増やして」・08:10「まずは 90 チェーンの全取引を取得して」。あいかわさんは約 90 チェーン・1 日約 1.8 億取引を
  機械で流し見て、稼いでいるウォレットを抜き出していた（notes/sources/aikawa-hibiki.md、12/05 の記事）。
  前の u_scout_tx_earners は 2 分に 1 チェーン 3 ブロック（1 日 3 万ブロック程度）・24 時間で捨てる作りで、止めていた。
まねた相手：上の漏斗の 1 段目。利益の数え方は u_scout_tx_earners をそのまま写した（import しない）：
  送り主と呼び出し先の ERC20 の出入り（両側があるものだけ）× DeFiLlama の価格（信頼度 0.9 以上）− ガス代。値の分からないトークンを出す取引は捨てる。
やること（LLM もお金も使わない。研究用レーンの RPC と DeFiLlama の価格 API だけ）：
  1. チェーンを並行に（WORKERS 本）、前回の続きから最新まで、1 チェーン 1 回 MAX_BLOCKS ブロックまで、1 ブロック 2 回の問い合わせ
     （eth_getBlockByNumber と eth_getBlockReceipts）で全取引を読む。
  2. data/tx_skim.db に、日ごとの集計（チェーン・呼び出し先・送り主・トークン）と、稼いだ取引を 1 件ずつためる。消さない。
  3. 合計（読んだ取引・ブロック・呼び出し先・送り主・トークン）と、稼ぎ手の候補（何日も・何回も稼いでいる送り主）を export.json に出す。
読むだけで、取引は送らない。
"""
import json
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from eth_abi import decode

RELAY_ROOT = "http://127.0.0.1:8545/"
RELAY = RELAY_ROOT + "research/"
LLAMA = "https://coins.llama.fi/prices/current/"
HDR = {"X-QD-Caller": "tx_skim"}
STEP_BUDGET_SEC = 150
PACE = 2.0                         # 12-23：1 ブロック読んだら、かかった時間の 2 倍休む。読む時間の合計は前（休みなしで 50 秒）と同じで、
#                                    180 秒ごとに 50 秒間 CPU 1 個分を使い切っていた山を 150 秒にならす（本番の単位がその間 一斉に遅れていた）
CYCLE_SEC = 180                    # 12-22：1 周の間隔。集計が速くなった分、休みなく読むと 2 コアのサーバーと中継を使い切るので間を空ける（前は実質 約 610 秒に 1 周）
WORKERS = 48                       # 12-18 08:50：16 本では 1 本が 6 チェーンを順番に読み、Base（2 秒ごと・1 ブロック数百取引）に追いつかなかった
TARGET_CHAINS = 90                 # 12-18 08:10 オーナー指示「まずは 90 チェーンの全取引」：中継が知っているチェーンのうち、動いている 90 を選ぶ
MAX_BLOCKS = 120                   # 1 チェーン 1 回に読むブロックの上限。追いつけない分は最新側を優先して飛ばし、飛ばした数を数える（取りこぼし率）
MIN_PROFIT_USD = 0.0001
MAX_PROFIT_USD = 2000
EXPORT_TOP = 300
# 12-23 meta（P166）：書き出しは最短 10 分ごと。ただし前の書き出しに長くかかったら、その 3 倍は次をしない（最長 1 時間）。
# 11:24 の回は、読む 186 秒・保存 41 秒に対して書き出し 1,236 秒で、読むのは時間の 13% だけだった
EXPORT_SEC, EXPORT_MAX_SEC, EXPORT_REST = 600, 3600, 3
COUNTS_SEC = 24 * 3600             # 呼び出し先・送り主・トークンの総数（表を全部なめる）を数え直す間隔。12-23 meta（P166）6 時間 → 12-25 meta（P231）1 日（1 回 559 秒、その間は読みも止まる）
RELAY_WAITS = (0.2, 1, 3, 6, 10)   # 12-23 meta（P166）：中継の再起動（数秒〜十数秒）を待つ。前は 0.2 秒だけで、10:01 の回は 90 本中 71 本が失敗した
ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "tx_skim.db"
STATE = ROOT / "data" / "tx_skim_state.json"
EXPORT = ROOT / "data" / "tx_skim_export.json"
T_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

WRAPS = {"0x7fcf532c15f0a6db0bd6d0e038bea71d30d808c7d98cb3bf7268a95bf5081b65": -1,      # Withdrawal(address,uint256)：ほどく
         "0xe1fffcc4923d04b559f4d29a8bfc6cda04eb5b0d3c460751c2402c5c5cc9109c": 1}       # Deposit(address,uint256)：包む


def wrap_net(logs, wallet):
    """財布がほどいた（−）・包んだ（＋）ラップ native の量 {トークン: 量}（12-22、P130）。Transfer が出ないので別に数える。
    発行・焼却の Transfer も出すトークンは二重になるので数えない。"""
    dup, out = set(), {}
    for lg in logs:
        tp = lg.get("topics") or []
        if len(tp) == 3 and tp[0] == T_TRANSFER and len(lg.get("data", "")) >= 66 and 0 in (int(tp[1], 16), int(tp[2], 16)):
            s = 1 if int(tp[1], 16) == 0 else -1
            dup.add((lg["address"].lower(), (tp[2] if s == 1 else tp[1])[-40:].lower(), s, int(lg["data"][:66], 16)))
    for lg in logs:
        tp = lg.get("topics") or []
        s = WRAPS.get(tp[0]) if len(tp) == 2 else None
        if not s or len(lg.get("data", "")) != 66 or "0x" + tp[1][-40:].lower() not in wallet:
            continue
        tok, amt = lg["address"].lower(), int(lg["data"], 16)
        if (tok, tp[1][-40:].lower(), s, amt) not in dup:
            out[tok] = out.get(tok, 0) + s * amt
    return out


def unwrapped_usd(wraps, pcache, lname, nat):
    """ほどいた額（ドル、包んだ分を引く。0 未満にしない）。同じ名前のイベントはステーキングなども出すので、値段が native とほぼ同じトークンだけ数える。"""
    usd = 0.0
    for tok, amt in wraps.items():
        p, dec, _ = pcache.get(f"{lname}:{tok}", (None, None, 0))
        if p and dec is not None and nat and abs(p / nat - 1) < 0.03:
            usd -= amt / 10 ** dec * p
    return max(0.0, usd)

ETH = "coingecko:ethereum"
# 中継のチェーン名: (DeFiLlama の名前, ネイティブ通貨の価格キー)。無いチェーンは中継の一覧から足し、ETH 建てとみなさない（価格なし＝利益は数えない）
CHAINS = {
    "base": ("base", ETH), "arbitrum": ("arbitrum", ETH), "optimism": ("optimism", ETH),
    "polygon": ("polygon", "coingecko:polygon-ecosystem-token"), "bsc": ("bsc", "coingecko:binancecoin"),
    "linea": ("linea", ETH), "ethereum": ("ethereum", ETH), "avalanche": ("avax", "coingecko:avalanche-2"),
    "gnosis": ("xdai", "coingecko:xdai"), "scroll": ("scroll", ETH), "sonic": ("sonic", "coingecko:sonic-3"),
    "celo": ("celo", "coingecko:celo"), "mantle": ("mantle", "coingecko:mantle"), "blast": ("blast", ETH),
    "mode": ("mode", ETH), "unichain": ("unichain", ETH), "soneium": ("soneium", ETH), "ink": ("ink", ETH),
    "hyperevm": ("hyperliquid", "coingecko:hyperliquid"), "berachain": ("berachain", "coingecko:berachain-bera"),
    "katana": ("katana", ETH), "plasma": ("plasma", "coingecko:plasma"), "monad": ("monad", "coingecko:monad"),
    "fraxtal": ("fraxtal", "coingecko:frax-share"), "zksync": ("era", ETH), "abstract": ("abstract", ETH),
    "arbitrum-nova": ("arbitrum_nova", ETH), "apechain": ("apechain", "coingecko:apecoin"), "aurora": ("aurora", ETH),
    "bob": ("bob", ETH), "boba": ("boba", ETH), "cro": ("cronos", "coingecko:crypto-com-chain"),
    "fantom": ("fantom", "coingecko:fantom"), "flr": ("flare", "coingecko:flare-networks"), "hemi": ("hemi", ETH),
    "kava": ("kava", "coingecko:kava"), "manta": ("manta", ETH), "metis": ("metis", "coingecko:metis-token"),
    "morph": ("morph", ETH), "opbnb": ("op_bnb", "coingecko:binancecoin"), "ronin": ("ronin", "coingecko:ronin"),
    "sei": ("sei", "coingecko:sei-network"), "shape": ("shape", ETH), "taiko": ("taiko", ETH), "zircuit-mainnet": ("zircuit", ETH),
    "story": ("story", "coingecko:story-2"), "megaeth": ("megaeth", ETH), "robinhood": ("robinhood", ETH), "worldchain": ("wc", ETH),
    "lisk": ("lisk", ETH), "swellchain": ("swellchain", ETH), "corn": ("corn", "coingecko:bitcoin"), "core": ("core", "coingecko:coredaoorg"),
    "moonbeam": ("moonbeam", "coingecko:moonbeam"), "zetachain-mainnet": ("zeta", "coingecko:zetachain"), "xdc": ("xdc", "coingecko:xdce-crowd-sale"),
}
LOCK = threading.Lock()


def rpc(chain, method, params, timeout=30):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    for wait in RELAY_WAITS + (None,):
        try:
            j = requests.post(RELAY + chain, json=body, headers=HDR, timeout=timeout).json()
            break
        except requests.exceptions.ConnectionError:
            if wait is None:
                raise
            time.sleep(wait)
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j["result"]


def relay_chains():
    try:
        c = requests.get(RELAY_ROOT, timeout=5).json().get("chains")
        return sorted(n for n in (c.keys() if isinstance(c, dict) else c) if isinstance(n, str))
    except Exception:  # noqa: BLE001
        return []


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
            ok = (v.get("confidence") or 0) >= 0.9
            cache[k] = (v.get("price") if ok else None, v.get("decimals"), now)
    return cache


def db():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB, timeout=30, check_same_thread=False)
    c.executescript("""
    CREATE TABLE IF NOT EXISTS chain_day(chain TEXT, day INTEGER, blocks INTEGER, txs INTEGER, skipped INTEGER DEFAULT 0, PRIMARY KEY(chain, day));
    CREATE TABLE IF NOT EXISTS contract_day(chain TEXT, day INTEGER, addr TEXT, n INTEGER, PRIMARY KEY(chain, day, addr));
    CREATE TABLE IF NOT EXISTS actor_day(chain TEXT, day INTEGER, actor TEXT, n INTEGER, n_profit INTEGER, net_usd REAL,
        PRIMARY KEY(chain, day, actor));
    CREATE TABLE IF NOT EXISTS token(chain TEXT, addr TEXT, first INTEGER, n INTEGER, PRIMARY KEY(chain, addr));
    CREATE TABLE IF NOT EXISTS profit(chain TEXT, tx TEXT PRIMARY KEY, ts INTEGER, frm TEXT, dst TEXT, sel TEXT, net_usd REAL, gas_usd REAL);
    -- 12-22：export の「送り主ごとの一番多い呼び出し先」がこの索引なしで毎回 51 万行を 3.2 万回なめ、1 周が 60 秒でなく約 10 分になっていた
    CREATE INDEX IF NOT EXISTS profit_actor ON profit(chain, frm, dst);
    """)
    return c


UNSUPPORTED = ("not supported", "does not exist", "not available", "unknown method", "method not found", "unsupported",
               "not whitelisted", "not allowed", "-32601", "no route")
SINGLE_MAX_TXS = 400       # 1 取引ずつ読むとき、1 ブロックで読む取引の上限（超える分は読まず partial として数える）
SINGLE_WORKERS = 8
BULK_RETRY_SEC = 6 * 3600  # 1 取引ずつに切り替えたチェーンも、6 時間ごとにまとめ読みを試し直す
PRUNED = ("latest 128", "historical", "pruned", "missing trie", "header not found", "state not available", "too old", "beyond")
BLOCK_RETRIES = 3          # 同じブロックで 3 回続けて失敗したら、そのブロックは飛ばして先へ（止まらない）


def receipts_single(chain, hashes):
    """12-18 08:40 オーナー指示「対応していないチェーンも読む」：eth_getBlockReceipts の無いチェーンは、受領書を 1 取引ずつ（並行に）読む。"""
    out = {}

    def one(h):
        try:
            return h, rpc(chain, "eth_getTransactionReceipt", [h], 20)
        except Exception:  # noqa: BLE001
            return h, None
    with ThreadPoolExecutor(SINGLE_WORKERS) as ex:
        for h, r in ex.map(one, hashes):
            if r:
                out[h] = r
    return out


def read_block(chain, block, meta=None):
    """→ (時刻, 取引の一覧 [(tx, from, to, sel, value, receipt)])。meta はチェーンごとの読み方の記録（mode: bulk／single）。"""
    meta = meta if meta is not None else {}
    blk = rpc(chain, "eth_getBlockByNumber", [hex(block), True])
    if not blk:
        raise LookupError("block_not_ready")      # 12-18 08:50：まだ届いていないブロック（Base で 'NoneType' のエラー）→ 次の回に読む
    txs = [t for t in blk.get("transactions", []) if isinstance(t, dict)]
    rcs = None
    if meta.get("mode") != "single" or time.time() - meta.get("mode_at", 0) > BULK_RETRY_SEC:
        try:
            got = rpc(chain, "eth_getBlockReceipts", [hex(block)], 60)
            if got is None and txs:
                raise RuntimeError("eth_getBlockReceipts returned null (not supported)")
            rcs = {r.get("transactionHash"): r for r in got or []}
            meta["mode"] = "bulk"
        except RuntimeError as e:
            if not any(w in str(e).lower() for w in UNSUPPORTED):
                raise
            meta.update({"mode": "single", "mode_at": time.time(), "bulk_err": str(e)[:120]})
    if rcs is None:
        hs = [t["hash"] for t in txs[:SINGLE_MAX_TXS]]
        rcs = receipts_single(chain, hs)
        meta["partial"] = meta.get("partial", 0) + max(0, len(txs) - SINGLE_MAX_TXS)
    out = []
    for t in txs:
        out.append((t["hash"], (t.get("from") or "").lower(), (t.get("to") or "").lower(), (t.get("input") or "0x")[:10],
                    int(t.get("value") or "0x0", 16), rcs.get(t["hash"])))
    return int(blk["timestamp"], 16), out


def flows_of(frm, to, value, r):
    """送り主と呼び出し先を 1 つの財布とみなした ERC20 の出入り（両側があるものだけ）。→ ({token: 量}, 使ったトークン一覧) か None"""
    wallet = {frm, to}
    flows, toks = {}, set()
    for lg in r.get("logs", []):
        tp = lg.get("topics") or []
        if not tp or tp[0] != T_TRANSFER:
            continue
        toks.add(lg["address"].lower())
        if len(tp) != 3 or len(lg.get("data", "")) < 66:
            continue
        a, b = "0x" + tp[1][-40:], "0x" + tp[2][-40:]
        if (b in wallet) == (a in wallet):
            continue
        amt = decode(["uint256"], bytes.fromhex(lg["data"][2:66]))[0]
        tok = lg["address"].lower()
        flows[tok] = flows.get(tok, 0) + (amt if b in wallet else -amt)
    if not flows or not any(v > 0 for v in flows.values()) or not (any(v < 0 for v in flows.values()) or value > 0):
        return None, toks
    return flows, toks


def scan_chain(chain, cur, pcache, deadline, meta=None):
    """1 チェーンを前回の続きから読む。→ 集計（書き込みは呼び出し側がまとめて行う）"""
    lname, native = CHAINS.get(chain, (None, None))          # 価格の分からないチェーンも取引は数える（利益だけ数えない）
    meta = meta if meta is not None else {}
    res = {"chain": chain, "blocks": [], "contracts": {}, "actors": {}, "tokens": {}, "profits": [], "txs": 0, "err": None}
    try:
        head = int(rpc(chain, "eth_blockNumber", []), 16) - 2
        c = cur.get(chain) or head - 1
        frm = max(c + 1, head - MAX_BLOCKS + 1)
        skipped = max(0, frm - (c + 1))
        res["head"] = head
        cand = []
        for b in range(frm, head + 1):
            if time.time() > deadline:
                break
            t_read = time.time()
            try:
                ts, txs = read_block(chain, b, meta)
                meta["fail_n"] = 0
            except LookupError:
                raise
            except Exception as e:  # noqa: BLE001
                m = str(e).lower()
                meta["last_err"] = str(e)[:160]
                if any(w in m for w in PRUNED):
                    # 古いブロックを断る提供元（Polygon の「直近 128 ブロックまで」など）：最新の近くへ飛んで続ける
                    jump = head - 20 if head - 20 > b else head - 1      # 近くでもまだ断られるなら最新の 1 つ手前へ
                    res["cur"], res["skipped"] = jump, skipped + (jump - b)
                    meta["jumps"] = meta.get("jumps", 0) + 1
                    break
                meta["fail_n"] = meta.get("fail_n", 0) + 1 if meta.get("fail_block") == b else 1
                meta["fail_block"] = b
                if meta["fail_n"] >= BLOCK_RETRIES:
                    # 同じブロックで続けて失敗：そのブロックだけ飛ばして先へ（全体が止まらないように）
                    res["cur"], res["skipped"] = b, skipped + 1
                    meta["failed_blocks"] = meta.get("failed_blocks", 0) + 1
                    meta["fail_n"] = 0
                    continue
                raise
            day = ts // 86400
            res["blocks"].append((b, day, len(txs)))
            res["txs"] += len(txs)
            for h, f, to, sel, val, r in txs:
                if not r:
                    continue
                if to:
                    res["contracts"][(day, to)] = res["contracts"].get((day, to), 0) + 1
                a = res["actors"].setdefault((day, f), [0, 0, 0.0])
                a[0] += 1
                if int(r.get("status", "0x1"), 16) != 1 or not to:
                    continue
                flows, toks = flows_of(f, to, val, r)
                for tk in toks:
                    res["tokens"][tk] = res["tokens"].get(tk, 0) + 1
                if flows and lname:
                    gas = int(r.get("gasUsed", "0x0"), 16) * int(r.get("effectiveGasPrice", "0x0"), 16) + int(r.get("l1Fee") or "0x0", 16)
                    cand.append((h, f, to, sel, val, flows, gas, ts, day, wrap_net(r.get("logs", []), {f, to})))
            res["cur"] = b
            if b == frm:
                res["skipped"] = skipped      # 12-18 08:50：飛ばした数は、実際に先へ進めた回にだけ数える（失敗の回に同じ隙間を何度も数えていた）
            if b < head:
                time.sleep(max(0.0, min(PACE * (time.time() - t_read), deadline - time.time())))
        if cand and lname:
            keys = {f"{lname}:{tk}" for x in cand for tk in {**x[5], **x[9]}} | {native}
            with LOCK:
                prices(list(keys), pcache)
            nat = (pcache.get(native) or (None,))[0] or 0
            for h, f, to, sel, val, flows, gas, ts, day, wraps in cand:
                usd, priced = -val / 1e18 * nat, True
                for tk, amt in flows.items():
                    p, dec, _ = pcache.get(f"{lname}:{tk}", (None, None, 0))
                    if p is None or dec is None:
                        if amt < 0:
                            priced = False
                        continue
                    usd += amt / 10 ** dec * p
                net = usd - gas / 1e18 * nat
                # 12-22（P130）：ほどいた WETH は出金に数える（ETH で払った購入が丸ごと利益に見えていた）。包んだ分は、送った ETH と打ち消すときだけ効く
                unwrap = unwrapped_usd(wraps, pcache, lname, nat)
                if unwrap > 0:
                    if net >= MIN_PROFIT_USD > net - unwrap:
                        meta["native_unseen"] = meta.get("native_unseen", 0) + 1     # ETH で利益を抜いた可能性も残る。数だけ残す
                    net -= unwrap
                if nat and priced and MIN_PROFIT_USD <= net <= MAX_PROFIT_USD:
                    res["profits"].append((chain, h, ts, f, to, sel, round(net, 6), round(gas / 1e18 * nat, 6)))
                    a = res["actors"][(day, f)]
                    a[1] += 1
                    a[2] += net
    except LookupError:
        pass
    except Exception as e:  # noqa: BLE001
        res["err"] = str(e)[:160]
    return res


def save(con, r, now):
    ch = r["chain"]
    for b, day, n in r["blocks"]:
        con.execute("INSERT INTO chain_day(chain, day, blocks, txs) VALUES(?,?,1,?) ON CONFLICT(chain, day) DO UPDATE SET "
                    "blocks = blocks + 1, txs = txs + excluded.txs", (ch, day, n))
    if r.get("skipped"):
        con.execute("INSERT INTO chain_day(chain, day, blocks, txs, skipped) VALUES(?,?,0,0,?) ON CONFLICT(chain, day) DO UPDATE SET "
                    "skipped = skipped + excluded.skipped", (ch, now // 86400, r["skipped"]))
    con.executemany("INSERT INTO contract_day VALUES(?,?,?,?) ON CONFLICT(chain, day, addr) DO UPDATE SET n = n + excluded.n",
                    [(ch, d, a, n) for (d, a), n in r["contracts"].items()])
    con.executemany("INSERT INTO actor_day VALUES(?,?,?,?,?,?) ON CONFLICT(chain, day, actor) DO UPDATE SET n = n + excluded.n, "
                    "n_profit = n_profit + excluded.n_profit, net_usd = net_usd + excluded.net_usd",
                    [(ch, d, a, v[0], v[1], v[2]) for (d, a), v in r["actors"].items()])
    con.executemany("INSERT INTO token VALUES(?,?,?,?) ON CONFLICT(chain, addr) DO UPDATE SET n = n + excluded.n",
                    [(ch, a, now, n) for a, n in r["tokens"].items()])
    con.executemany("INSERT OR IGNORE INTO profit VALUES(?,?,?,?,?,?,?,?)", r["profits"])


def export(con, now, cmeta=None, state=None):
    one = lambda q, *a: con.execute(q, a).fetchone()[0] or 0   # noqa: E731
    d7 = now // 86400 - 6
    today, left = now // 86400, 1 - (now % 86400) / 86400          # left＝直近 24 時間のうち、昨日（UTC）に入る割合
    # 12-23 meta（P166）：txs_24h は日ごとの表からの見積もり＝今日の分＋昨日の分 × left。前は合計が「昨日と今日の全部」（24〜48 時間ぶん）、
    # チェーンごとが「今日の分だけ」で、毎朝 9 時（JST）に見かけだけ大きく落ちていた
    h24 = "SUM(CASE WHEN day = ? THEN txs WHEN day = ? THEN txs * ? ELSE 0 END)"
    st = state if state is not None else {}
    if now - (st.get("counts") or {}).get("at", 0) > COUNTS_SEC:
        t_counts = time.time()
        st["counts"] = {
            "at": now,
            "contracts": one("SELECT COUNT(*) FROM (SELECT DISTINCT chain, addr FROM contract_day)"),
            "actors": one("SELECT COUNT(*) FROM (SELECT DISTINCT chain, actor FROM actor_day)"),
            "tokens": one("SELECT COUNT(*) FROM token")}
        st["counts_sec"] = round(time.time() - t_counts)
    tot = {
        "txs_total": one("SELECT SUM(txs) FROM chain_day"), "blocks_total": one("SELECT SUM(blocks) FROM chain_day"),
        "txs_24h": round(one(f"SELECT {h24} FROM chain_day", today, today - 1, left)),
        "chains": one("SELECT COUNT(DISTINCT chain) FROM chain_day"),
        **{k: st["counts"][k] for k in ("contracts", "actors", "tokens")},
        "profit_txs": one("SELECT COUNT(*) FROM profit"),
        "earner_actors": one("SELECT COUNT(*) FROM (SELECT DISTINCT chain, frm FROM profit)"),
    }
    by_chain = [{"chain": c, "txs": t, "blocks": b, "skipped": k, "coverage": round(b / (b + k), 3) if b + k else None,
                 "txs_24h": round(t1 or 0)} for c, t, b, k, t1 in
                con.execute("SELECT chain, SUM(txs), SUM(blocks), SUM(skipped), " + h24 + " FROM chain_day "
                            "GROUP BY chain ORDER BY 2 DESC", (today, today - 1, left)).fetchall()]
    tot["blocks_skipped"] = sum(x["skipped"] or 0 for x in by_chain)
    tot["coverage"] = round(tot["blocks_total"] / (tot["blocks_total"] + tot["blocks_skipped"]), 3) if tot["blocks_total"] else None
    earners = []
    # 12-23 meta（P166）：先に上位 EXPORT_TOP 人を決めてから、その人だけの「一番多い呼び出し先」と「全取引の数」を引く（前は全員 3.5 万人ぶん引いていた）
    q = ("SELECT chain, frm, COUNT(*), SUM(net_usd), COUNT(DISTINCT ts / 86400), COUNT(DISTINCT dst), MAX(tx) "
         "FROM profit WHERE ts >= ? GROUP BY chain, frm ORDER BY COUNT(DISTINCT ts / 86400) DESC, COUNT(*) DESC LIMIT ?")
    # 12-25 meta（P231）：日は範囲（BETWEEN）でなく 1 日ずつ指定する。範囲だと索引 (chain, day, actor) の actor が使えず、1 人ごとにそのチェーンの 7 日ぶんの全員を読んでいた
    week = list(range(d7, today + 2))
    q_n = f"SELECT SUM(n) FROM actor_day WHERE chain = ? AND day IN ({','.join('?' * len(week))}) AND actor = ?"
    for ch, f, n, s, days, dsts, tx in con.execute(q, (d7 * 86400, EXPORT_TOP)).fetchall():
        top = con.execute("SELECT dst FROM profit WHERE chain = ? AND frm = ? GROUP BY dst ORDER BY COUNT(*) DESC LIMIT 1", (ch, f)).fetchone()[0]
        ntx = con.execute(q_n, (ch, *week, f)).fetchone()[0]
        earners.append({"chain": ch, "address": f, "contract": top, "method": "全取引の流し見（ERC20 の両側の出入り − ガス）",
                        "count_7d": n, "est_profit_usd_7d": round(s, 4), "days": days, "contracts": dsts, "txs_7d": ntx or n,
                        "hit_rate": round(n / ntx, 3) if ntx else None, "evidence_tx": [tx], "speed_race": "unknown",
                        "count_24h": n, "est_profit_usd_24h": round(s, 4)})
    cm = cmeta or {}
    for r in by_chain:                     # 12-18 08:40：チェーンごとの読み方（まとめ読み／1 取引ずつ）と失敗の理由
        m = cm.get(r["chain"]) or {}
        r.update({"mode": m.get("mode"), "failed_blocks": m.get("failed_blocks", 0), "jumps": m.get("jumps", 0),
                  "partial_txs": m.get("partial", 0), "last_err": m.get("last_err")})
    tot["chains_single_mode"] = sum(1 for m in cm.values() if m.get("mode") == "single")
    rep = {"updated": time.strftime("%Y-%m-%d %H:%M JST", time.gmtime(now + 9 * 3600)), **tot, "by_chain": by_chain, "earners": earners}
    EXPORT.write_text(json.dumps(rep, ensure_ascii=False))
    return rep


def export_due(state, t0):
    rest = min(EXPORT_MAX_SEC, max(EXPORT_SEC, EXPORT_REST * state.get("export_sec", 0)))
    return t0 - state.get("export_at", 0) > rest


def pick_chains(known, bad):
    """6 時間ごとのチェーン選び。価格の分かるチェーン（CHAINS）は必ず先に入れ、中継の残りは続けて失敗する（bad>=5）ものを後回しにして
    TARGET_CHAINS を埋める。12-20 meta（研究役の提案 notes/proposals/2026-12-20-skim-sticky-bad-chains.md）：前は CHAINS も bad で
    後ろへ回して 90 から外し、外れたチェーンは読まれないので bad が 0 に戻らず、Infura の 402 が直った後も arbitrum・bsc・polygon・
    optimism など 10 本が外れっぱなし（txs_24h 0）だった。外れたチェーンの bad は 0 に戻し、次の選び直しでもう一度試す。"""
    rest = sorted((c for c in known if c not in CHAINS), key=lambda c: bad.get(c, 0) >= 5)
    chosen = ([c for c in CHAINS if c in known] + rest)[:TARGET_CHAINS]
    for c in known:
        if c not in chosen:
            bad[c] = 0
    return chosen


def need_repick(state, t0):
    """選び直すか。12-20 21:00 meta（P121）：pick_chains を直しても、前の選び（arbitrum・bsc・polygon・optimism など価格の分かる
    チェーンが外れたもの）が最大 6 時間残り、選ばれた 90 本は失敗しないので bad==5 の選び直しも起きなかった（20:23 版で chains_ok 90・
    errors 0・その 19 本の txs_24h 0）。価格の分かるチェーンが中継にあるのに選びから外れていれば、すぐ選び直す。"""
    chains = state.get("chains")
    if not chains or t0 - state.get("chains_at", 0) > 6 * 3600 or "known" not in state:
        return True
    return any(c in state["known"] and c not in chains for c in CHAINS)


def step(state):
    t0 = time.time()
    deadline = t0 + STEP_BUDGET_SEC
    if need_repick(state, t0):
        known = relay_chains() or list(CHAINS)
        state["chains"] = pick_chains(known, state.setdefault("bad", {}))
        state["known"] = known
        state["chains_at"] = t0
    chains = state.get("chains") or list(CHAINS)
    cur, pcache = state.setdefault("cur", {}), {}
    pcache.update({k: tuple(v) for k, v in state.get("prices", {}).items()})
    order = chains
    results = []
    with ThreadPoolExecutor(WORKERS) as ex:
        cmeta = state.setdefault("cmeta", {})
        futs = [ex.submit(scan_chain, c, cur, pcache, deadline, cmeta.setdefault(c, {})) for c in order]
        for f in futs:
            try:
                results.append(f.result(timeout=STEP_BUDGET_SEC + 20))
            except Exception:  # noqa: BLE001
                pass
    now = int(time.time())
    t_read = time.time()
    con = db()
    errs = {}
    txs = blocks = profits = 0
    for r in results:
        if r.get("cur"):
            cur[r["chain"]] = r["cur"]
        if r["err"]:
            errs[r["chain"]] = r["err"]
            state.setdefault("bad", {})[r["chain"]] = state.get("bad", {}).get(r["chain"], 0) + 1
            if state["bad"][r["chain"]] == 5:
                state["chains_at"] = 0          # 5 回続けて失敗したら、次の回にチェーンを選び直す
        else:
            state.setdefault("bad", {})[r["chain"]] = 0
        save(con, r, now)
        txs += r["txs"]
        blocks += len(r["blocks"])
        profits += len(r["profits"])
    con.commit()
    t_save = time.time()
    state["prices"] = {k: list(v) for k, v in pcache.items() if now - v[2] <= 3600}
    out = {"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": len(errs), "txs_scanned": txs, "blocks_scanned": blocks,
           "profitable_txs_found": profits, "chains_ok": len(results) - len(errs), "errors_detail": dict(list(errs.items())[:8])}
    if export_due(state, t0):
        rep = export(con, now, state.get("cmeta"), state)
        state["export_at"] = time.time()         # 終わった時刻から数える（始めた時刻からだと、長い書き出しの直後にまた始まる）
        state["export_sec"] = round(state["export_at"] - t_save)
        state["summary"] = {k: rep[k] for k in ("updated", "txs_total", "txs_24h", "blocks_total", "blocks_skipped", "coverage", "chains",
                                                 "contracts", "actors", "tokens", "profit_txs", "earner_actors")}
        state["earners"] = rep["earners"][:200]
    con.close()
    # どこで時間がかかっているか（秒）と、この周までの累計の CPU 秒。tx_skim.txt に出る
    out = {"sec": {"read": round(t_read - t0), "save": round(t_save - t_read), "export": round(time.time() - t_save),
                   "counts": state.get("counts_sec"), "cpu_total": round(time.process_time())}, **out}
    out.update(state.get("summary", {}))
    out["earners"] = state.get("earners", [])
    return out


def main():
    """常駐。1 周ずつ全チェーンを並行に読み、状態を data/tx_skim_state.json に残す。"""
    import sys
    try:
        state = json.loads(STATE.read_text())
    except Exception:  # noqa: BLE001
        state = {}
    while True:
        t0 = time.time()
        try:
            out = step(state)
            out.pop("earners", None)
            print(json.dumps(out, ensure_ascii=False)[:600], flush=True)
        except Exception as e:  # noqa: BLE001
            print("step", type(e).__name__, str(e)[:200], file=sys.stderr, flush=True)
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(state))
        time.sleep(max(1.0, CYCLE_SEC - (time.time() - t0)))


if __name__ == "__main__":
    main()
