"""クラウドの役（偵察・作り手・判定など）の「RPC で確かめて」という依頼に、AWS のサーバーが中継の RPC で答える（12-18 オーナー指示「AWS のサーバーが RPC で取ってください。そのほか AWS のサーバーで済むことは使ってください」）。

なぜ：クラウドの実行環境からは公開 RPC にもエクスプローラーにもつながらない（12-18 14:17、作り手が Web ページの許可待ちで止まった）。
サーバーには中継（127.0.0.1:8545）があり、全チェーンを読める。

流れ：
  1. 役は requests/rpc/<id>.json を main に push する（書き方は requests/rpc/README.md）。
  2. qd-sync（15 分ごと）がこのプログラムを動かす。まだ答えていない依頼を読み、中継の research レーンで読むだけの RPC を呼ぶ。
  3. 答えを data/rpc_answers/<id>.json に書き、qd-sync が wiki の status/rpc_answers/ に写す。次の回の役がそれを読む。

守り：
  - 読むだけの method だけ（WRITE になる eth_sendRawTransaction などは受けない）。鍵に触れない。live レーンは使わない。
  - 1 回の実行の呼び出し回数と時間に上限。1 つの答えは 200KB まで。
  - 依頼は id ごとに 1 回だけ答える（同じ id は答え直さない。やり直しは別の id で出す）。
標準ライブラリだけで書く（サーバーの qd の python で動く）。
"""
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

RELAY = os.environ.get("QD_RELAY", "http://127.0.0.1:8545")
LANE = "research"
HDR = {"Content-Type": "application/json", "X-QD-Caller": "rpc_requests"}
READ_METHODS = {
    "eth_chainId", "eth_blockNumber", "eth_getBlockByNumber", "eth_getBlockByHash",
    "eth_getTransactionByHash", "eth_getTransactionReceipt", "eth_getBlockReceipts",
    "eth_getLogs", "eth_call", "eth_getCode", "eth_getBalance", "eth_getStorageAt",
    "eth_getTransactionCount", "eth_gasPrice", "eth_feeHistory", "eth_estimateGas",
    "debug_traceTransaction", "trace_transaction",
    # 12-23 18:30：試しに動かすだけの読み取り（署名も送信もしない）。送る直前の「閉じ込めの確認」がそのチェーンで動くかを確かめるため
    "eth_simulateV1", "debug_traceCall", "eth_createAccessList",
}
MAX_CALLS_PER_RUN = int(os.environ.get("RPC_REQ_MAX_CALLS", "40000"))   # 12-18 16:10 オーナー指示「1 回あたり数千件処理できるように」：600 → 40,000
DEADLINE_SEC = int(os.environ.get("RPC_REQ_DEADLINE", "780"))
MAX_ANSWER_BYTES = 10_000_000   # 200KB → 10MB（取引 3,000 件の要約が入る大きさ）
MAX_TXS_PER_REQUEST = 3000      # 50 → 3,000
MAX_CALLS_PER_REQUEST = 3000    # 100 → 3,000
PARALLEL = int(os.environ.get("RPC_REQ_PARALLEL", "16"))   # 1 つの依頼の中の取引・呼び出しを並べて読む数（中継の 1 回は約 400ms）
# 12-23 meta（P141）：12-23 の依頼の eth_getLogs は 2,193 件中 1,845 件（84%）が失敗していた。16 本で同時に古いログを取り合い、
#   中継の 1 秒の枠待ち（最大 10 秒）で「no capacity」、または 30 秒で切れる（中継は分けて読み続けるので、切った後も枠を使う）。
#   ログだけは同時に LOG_PARALLEL 本まで・長く待ち、混雑の失敗は間をあけて出し直す
LOG_PARALLEL = 3
LOG_TIMEOUT_SEC = 200
RETRY_WAITS = (5, 15)      # 混雑の失敗のあと待つ秒（この回数だけ出し直す）
MAX_ROUNDS = 3             # 読めなかった分だけを次の回に読み直す。読めた数が増えない回がこれだけ続いたら、読めた分で「済み」にする
PER_REQUEST_SEC = 300      # 1 つの依頼が 1 回に使える時間（大きな依頼 1 つが後ろの全部を止めないように）
# 12-24 稼ぎ手（P191）：依頼を 1 本ずつ順に読んでいて、15 分の 1 回で済むのは 1〜7 本、40,000 回の枠のうち使うのは 100〜300 回だった（待ち 288 本、
#   うち軽いもの 8 本）。待っているのはほとんど提供元の答えなので、チェーンの違う依頼だけを同時に進める。
#   同じチェーンは今までどおり 1 本ずつ（1 つのチェーンにかかる重さは変えない）。1 にすると前と同じ動き。
WORKERS = int(os.environ.get("RPC_REQ_WORKERS", "3"))
ID_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,100}$")
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
# ラップした native（WETH・WPOL など）の包み・ほどき。残高は変わるのに Transfer が出ない
WRAPS = {"0x7fcf532c15f0a6db0bd6d0e038bea71d30d808c7d98cb3bf7268a95bf5081b65": -1,      # Withdrawal(address,uint256)
         "0xe1fffcc4923d04b559f4d29a8bfc6cda04eb5b0d3c460751c2402c5c5cc9109c": 1}       # Deposit(address,uint256)


def jst(fmt):
    return time.strftime(fmt, time.gmtime(time.time() + 9 * 3600))


class Budget:
    def __init__(self, calls, deadline):
        import threading
        self.calls = calls
        self.until = time.time() + deadline
        self.lock = threading.Lock()

    def left(self):
        return self.until - time.time()

    def ok(self):
        return self.calls > 0 and time.time() < self.until

    def take(self):
        """1 回分を使う（並べて読むので鍵を掛ける）。使えなければ False。"""
        with self.lock:
            if self.calls <= 0 or time.time() >= self.until:
                return False
            self.calls -= 1
            return True


class Slice:
    """全体の予算のうち、1 つの依頼が使える時間だけを短くしたもの（呼び出しの数は全体の予算から引く）。"""
    def __init__(self, whole, sec):
        self.whole, self.until = whole, min(whole.until, time.time() + sec)

    def left(self):
        return min(self.until, self.whole.until) - time.time()

    def take(self):
        return self.left() > 0 and self.whole.take()


def make_rpc(chain, budget, post=None):
    """中継の research レーンへ 1 回の JSON-RPC。post は (url, body) -> dict（テストで差し替える）。"""
    url = f"{RELAY}/{LANE}/{chain}"

    import threading
    log_slots = threading.Semaphore(LOG_PARALLEL)

    def _post(u, body):
        # 締め切りを 30 秒より長く過ぎない（qd-sync は 840 秒で止める）
        timeout = max(5, min(LOG_TIMEOUT_SEC, budget.left() + 30)) if body["method"] == "eth_getLogs" else 30
        req = urllib.request.Request(u, data=json.dumps(body).encode(), headers=HDR)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())

    send = post or _post

    def rpc(method, params):
        if method not in READ_METHODS:
            return {"error": f"method_not_allowed:{method}"}
        if method != "eth_getLogs":
            return once(method, params)
        for wait in (*RETRY_WAITS, None):
            with log_slots:
                r = once(method, params)
            if wait is None or not _busy(r.get("error")) or budget.left() < wait:
                return r
            time.sleep(wait)

    def once(method, params):
        if not budget.take():
            return {"error": "budget_exhausted"}
        t0 = time.monotonic()
        try:
            j = send(url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        except Exception as e:  # 中継の接続切れなど
            return {"error": f"{type(e).__name__}: {str(e)[:200]}"}
        ms = round((time.monotonic() - t0) * 1000, 1)  # 中継＋提供元の往復（研究役 12-18：遅さの内訳を測るため）
        if "error" in j:
            return {"error": j["error"], "ms": ms}
        return {"result": j.get("result"), "ms": ms}
    return rpc


def _addr(topic):
    return "0x" + topic[-40:].lower()


def wrap_flows(logs):
    """包み（＋）・ほどき（−）による、ラップした native の残高の動き {アドレス: {トークン: 量}}。
    12-22：erc20_net は Transfer しか数えず、ほどいて ETH で払った分が見えなかった（0xa1313eb9 の 6 件は WETH +0.07〜0.85 に見えて、
    本当の残りはほぼ 0）。同じ量の発行・焼却の Transfer も出すトークン（二重になる）は数えない。"""
    minted = set()
    for lg in logs:
        tp = lg.get("topics") or []
        if len(tp) == 3 and tp[0].lower() == TRANSFER and (int(tp[1], 16) == 0 or int(tp[2], 16) == 0):
            sign, who = (1, tp[2]) if int(tp[1], 16) == 0 else (-1, tp[1])
            minted.add((lg["address"].lower(), _addr(who), sign, int(lg.get("data") or "0x0", 16) if (lg.get("data") or "0x") != "0x" else 0))
    out = {}
    for lg in logs:
        tp = lg.get("topics") or []
        sign = WRAPS.get(tp[0].lower()) if len(tp) == 2 else None
        if not sign or len(lg.get("data") or "") != 66:
            continue
        tok, who, amt = lg["address"].lower(), _addr(tp[1]), int(lg["data"], 16)
        if (tok, who, sign, amt) not in minted:
            d = out.setdefault(who, {})
            d[tok] = d.get(tok, 0) + sign * amt
    return {a: {k: str(v) for k, v in d.items() if v} for a, d in out.items() if any(d.values())}


def tx_flows(rpc, txh):
    """1 つの取引の要約：送り主・宛先・関数番号・成否・ガス代（ネイティブ）・ERC20 の出入り（アドレスごと・トークンごと）。
    「誰がいくら得たか」を受領書から確かめるためのもの（値段は付けない。トークンの量は最小単位の整数）。"""
    tx = rpc("eth_getTransactionByHash", [txh])
    rc = rpc("eth_getTransactionReceipt", [txh])
    if "error" in tx or "error" in rc or not tx.get("result") or not rc.get("result"):
        return {"tx": txh, "error": tx.get("error") or rc.get("error") or "not_found"}
    t, r = tx["result"], rc["result"]
    gas_used = int(r.get("gasUsed", "0x0"), 16)
    price = int(r.get("effectiveGasPrice") or t.get("gasPrice") or "0x0", 16)
    l1_fee = int(r.get("l1Fee", "0x0") or "0x0", 16)
    flows = {}
    for lg in r.get("logs", []):
        tp = lg.get("topics") or []
        if len(tp) == 3 and tp[0].lower() == TRANSFER:
            amt = int(lg.get("data") or "0x0", 16) if (lg.get("data") or "0x") != "0x" else 0
            tok = lg["address"].lower()
            for who, sign in ((_addr(tp[1]), -1), (_addr(tp[2]), 1)):
                d = flows.setdefault(who, {})
                d[tok] = d.get(tok, 0) + sign * amt
    flows = {a: {k: str(v) for k, v in d.items() if v} for a, d in flows.items()}
    flows = {a: d for a, d in flows.items() if d}
    inp = t.get("input") or "0x"
    return {
        "tx": txh,
        "block": int(r.get("blockNumber", "0x0"), 16),
        "status": int(r.get("status", "0x0"), 16),
        "from": (t.get("from") or "").lower(),
        "to": (t.get("to") or "").lower(),
        "selector": inp[:10],
        "value_wei": str(int(t.get("value", "0x0"), 16)),
        "gas_used": gas_used,
        "gas_cost_wei": str(gas_used * price + l1_fee),
        "n_logs": len(r.get("logs", [])),
        "erc20_net": flows,
        "wrap_net": wrap_flows(r.get("logs", [])),      # 本当に残った WETH などは erc20_net ＋ wrap_net（ほどいた ETH の行き先は受領書では見えない）
    }


LOG_CHUNK = 5000      # 12-18 15:40：10 万ブロックの eth_getLogs が、清算 92 件のある範囲でも空 [] で返った（提供元が空で答える。中継の P54 と同じ）
MAX_LOG_CHUNKS = 60   # 1 つの呼び出しを分ける上限（30 万ブロック）


MAX_LOG_CALLS = 300   # 12-19 meta（P92）：提供元の上限（例 Base の max 100）で細かく分け直すときの呼び出しの上限


RELAY_SPLIT = re.compile(r"needs more than (\d+) chunks of (\d+)")
MAX_RELAY_SPLIT_CALLS = 30   # 中継が 1 回を最大 40 に分けて読むので、こちらの回数は少なくする（30 × 40 ＝ 提供元へ 1,200 回まで）


# 12-23：断りの文の中の上限（pharos「within 1,000 blocks」、stable「blocks distance: 1024」）と、数の無い断り（monad・celo・etlk・gnosis）
RANGE_NUM = re.compile(r"(?:within|distance:|limited to|up to|at most|max(?:imum)?(?: is| of|:)?)\s+([\d,]+)(?:\s+blocks?\b|\s*$)", re.I)
RANGE_WIDE = re.compile(r"block range (?:is )?too (?:large|wide)|blocks distance|request is too complex/large", re.I)
MIN_LOG_STEP = 100


def _range_max(err, span=None):
    """「範囲が広すぎる」エラーなら提供元の 1 回の上限ブロック数を返す（分からなければ None）。
    12-19 P92：Base の research レーンは {"reason": "logs_range_too_large", "max": 100} で断る。
    12-22：中継は「log range 5000 needs more than 40 chunks of 100; ask for a smaller range」と断る（data に max が無い）。
    読み取れずにあきらめ、この日の答え 30 件・110 呼び出しが失敗していた。40 × 100 ＝ 4,000 ブロックずつなら中継が読める。
    12-23：断りの文だけに上限がある提供元と、上限を言わない提供元も読む。後者は span（いま聞いた幅）の 1/5 ずつに縮める。
    前は 1 回であきらめ、答え 441 呼び出しが失敗のまま残り、Pharos の Morpho（約 1.75 億ドル）は「清算 0 件」と読み違えられていた。"""
    if not isinstance(err, dict):
        return None
    m = RELAY_SPLIT.search(str(err.get("message", "")))
    if m:
        return int(m.group(1)) * int(m.group(2)) or None
    msg = str(err.get("message", ""))
    if RANGE_WIDE.search(msg):
        m = RANGE_NUM.search(msg)
        d = err.get("data") if isinstance(err.get("data"), dict) else {}
        n = int(m.group(1).replace(",", "")) if m else int(d["max"]) if str(d.get("max", "")).isdigit() else 0
        if n and (span is None or n < span):
            return n
        return max(MIN_LOG_STEP, span // 5) if span and span > MIN_LOG_STEP else None
    d = err.get("data") if isinstance(err.get("data"), dict) else {}
    if "range" not in str(d.get("reason", "")) + str(err.get("message", "")):
        return None
    try:
        m = int(d.get("max"))
    except Exception:  # noqa: BLE001
        return None
    return m if m > 0 else None


def get_logs_split(rpc, params, prev=None):
    """eth_getLogs の範囲が LOG_CHUNK より広ければ分けて読み、つなげて返す（chunks に分けた数）。
    提供元が「範囲が広すぎる（max N）」で断れば、その区切りから N ブロックずつに分け直す（P92）。
    prev：前の回の途中までの答え（failed_from_block と result_so_far）。あれば、その続きから読む（P145）。"""
    try:
        f = dict(params[0])
        lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
    except Exception:  # noqa: BLE001  （"latest" など。そのまま 1 回で読む）
        return rpc("eth_getLogs", params)
    at = _resume_at(prev, lo, hi)
    if at is None and hi - lo + 1 <= LOG_CHUNK:
        r = rpc("eth_getLogs", params)
        if "error" not in r or not _range_max(r["error"], hi - lo + 1):
            return r
    out, n, step, a, max_calls = [], 0, LOG_CHUNK, lo, MAX_LOG_CALLS
    if at is not None:       # 回数の上限（max_calls）も前の回からの通算で数える
        out, n, step, a = list(prev["result_so_far"]), int(prev["chunks"]), int(prev["chunk_blocks"]), at
        max_calls = int(prev.get("max_calls") or MAX_LOG_CALLS)
    while a <= hi:
        if a - lo >= MAX_LOG_CHUNKS * LOG_CHUNK or n >= max_calls:
            return {"result": out, "chunks": n, "chunk_blocks": step, "partial_to_block": hex(a - 1),
                    "note": f"範囲が広すぎるので {n} 回（{a - lo} ブロック）で打ち切った。範囲を分けて別の id で出し直す"}
        b = min(hi, a + step - 1)
        r = rpc("eth_getLogs", [{**f, "fromBlock": hex(a), "toBlock": hex(b)}])
        n += r.get("error") != "budget_exhausted"      # 呼ばなかった分は数えない
        if "error" in r:
            m = _range_max(r["error"], b - a + 1)
            if m and m < step:
                step = m  # 同じ区切りを細かく読み直す
                if RELAY_SPLIT.search(str(r["error"].get("message", ""))):
                    max_calls = MAX_RELAY_SPLIT_CALLS
                continue
            return {"error": r["error"], "result_so_far": out, "chunks": n, "chunk_blocks": step,
                    "failed_from_block": hex(a), "max_calls": max_calls}
        out += r.get("result") or []
        a = b + 1
    return {"result": out, "chunks": n, "chunk_blocks": step}


def _resume_at(prev, lo, hi):
    """前の回が途中で切れたログの読み取りなら、続きのブロック。そうでなければ None（最初から読む）。"""
    try:
        at = int(prev["failed_from_block"], 16)
        ok = lo < at <= hi and int(prev["chunk_blocks"]) > 0 and int(prev["chunks"]) > 0 and isinstance(prev["result_so_far"], list)
    except (KeyError, TypeError, ValueError):
        return None
    return at if ok else None


def _blocks_read(res):
    """途中で切れたログの読み取りが、合わせて何ブロック進んだか（件数が減らなくても進んでいることを見分ける）。"""
    n = 0
    for c in (res or {}).get("calls") or []:
        if "failed_from_block" in c:
            n += int(c["failed_from_block"], 16) - int(c["params"][0]["fromBlock"], 16)
    return n


RELAY_DOWN_MARKS = ("Connection refused", "Connection reset", "RemoteDisconnected", "Errno 111", "Errno 104")


def _relay_down(err) -> bool:
    """中継そのものにつながらなかった（提供元の答えのエラーではない）。"""
    return isinstance(err, str) and any(m in err for m in RELAY_DOWN_MARKS)


def _busy(err) -> bool:
    """混雑で読めなかった（中継の空き無し・時間切れ）。後で出し直せば読めうる。"""
    s = str(err or "")
    return "no capacity for lane" in s or "timed out" in s


def _again(err) -> bool:
    return err == "budget_exhausted" or _busy(err) or _relay_down(err)


def answer(req, rpc, prev=None):
    """1 つの依頼に答える。calls（生の JSON-RPC の並び）と txs（取引の要約）のどちらか、または両方。
    prev：前の回の途中までの答え。読めた分はそのまま使い、読めなかった分だけ読む。"""
    out = {"id": req["id"], "chain": req["chain"], "by": req.get("by", ""), "asked": req.get("why", ""),
           "answered_at": jst("%Y-%m-%d %H:%M:%S JST"), "lane": LANE}
    from concurrent.futures import ThreadPoolExecutor

    prev = prev or {}
    old_calls, old_txs = prev.get("calls") or [], {t.get("tx"): t for t in prev.get("txs") or []}

    def one_call(ic):
        i, c = ic
        m, p = c.get("method", ""), c.get("params", [])
        old = old_calls[i] if i < len(old_calls) else None
        if old and (old.get("method") != m or old.get("params") != p):
            old = None
        if old and not _again(old.get("error")):
            return old
        return {"method": m, "params": p, **(get_logs_split(rpc, p, old) if m == "eth_getLogs" else rpc(m, p))}

    def one_tx(h):
        old = old_txs.get(h)
        return old if old and not _again(old.get("error")) else tx_flows(rpc, h)
    with ThreadPoolExecutor(max_workers=PARALLEL) as ex:   # 12-18 16:10：並べて読む（順番は依頼のまま）
        calls = list(ex.map(one_call, enumerate((req.get("calls") or [])[:MAX_CALLS_PER_REQUEST])))
        txs = list(ex.map(one_tx, (req.get("txs") or [])[:MAX_TXS_PER_REQUEST]))
    if calls:
        out["calls"] = calls
    if txs:
        out["txs"] = txs
    n_left = sum(1 for x in calls + txs if x.get("error") == "budget_exhausted")
    if n_left:
        out["incomplete"] = n_left   # この回の予算が尽きた。答えは書くが「済み」にせず、次の回に残りを読む
    n_busy = sum(1 for x in calls + txs if _busy(x.get("error")))
    if n_busy:
        out["busy"] = n_busy         # 混雑で読めなかった数。次の回に読み直す
    # 12-19 live-ops：中継（127.0.0.1:8545）が再起動中などでつながらなかった呼び出し。前は全部つながらなくても「済み」にして、
    # 同じ id は二度と答えなかった（liveops-20261219-1245-moonwell-liqfailed3：5 呼び出しとも Connection refused）。
    n_down = sum(1 for x in calls + txs if _relay_down(x.get("error")))
    if n_down:
        out["relay_down"] = n_down
        out["incomplete"] = out.get("incomplete", 0) + n_down   # 済みにせず、次の回に残りを読む
    s = json.dumps(out, ensure_ascii=False)
    if len(s) > MAX_ANSWER_BYTES:
        out = {k: v for k, v in out.items() if k not in ("calls", "txs")}
        out["truncated"] = f"答えが {len(s)} バイトで上限 {MAX_ANSWER_BYTES} を超えた。呼び出しを減らして別の id で出し直す"
        out.pop("incomplete", None)   # 大きすぎる答えは続きから読めない（残すと毎回最初からになる）。済みにする
        out.pop("busy", None)
        out["calls_head"] = json.loads(s)["calls"][:3] if calls else []
    return out


def load_requests(root):
    reqs = []
    for p in sorted((root / "requests" / "rpc").glob("*.json")):
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            reqs.append({"id": p.stem, "_bad": f"json: {e}"})
            continue
        r.setdefault("id", p.stem)
        reqs.append(r)
    # 12-19 Opus：小さい依頼から先に答える。前は名前順で、偵察役の大きな依頼（1 件 3,000 取引 × 90 件）が並ぶと、
    # 数回の呼び出しで済む確認が何回もの同期のあいだ待たされた（順番は安定：同じ大きさなら名前順）
    reqs.sort(key=lambda r: len(r.get("txs") or []) + len(r.get("calls") or []) if isinstance(r, dict) else 0)
    return reqs


LIGHT_CALLS = 200     # ログを読まない、これ以下の呼び出しの依頼は「軽い」（16 本並べて 数秒）


def _light(r):
    """数秒で終わる依頼か（eth_getLogs を含まず、呼び出しが少ない）。"""
    calls = r.get("calls") or []
    return isinstance(calls, list) and all(isinstance(c, dict) and c.get("method") != "eth_getLogs" for c in calls) \
        and len(calls) + 2 * len(r.get("txs") or []) <= LIGHT_CALLS


def in_turn(reqs, done, tried):
    """答える順番：新しい依頼（小さい順）と、続きのある依頼（最後に読んだのが古い順）を 1 件ずつ交互に。
    12-23 meta（P145）：続きから読むと大きな依頼は何回もかかる。小さい順だけだと、毎回同じ依頼が時間を使い切り、後ろが始まらない。
    12-23 paper-judge（P158）：まだ読んでいない軽い依頼は、その前に全部答える。交互だけだと、1 件で最大 300 秒かかるログの依頼 2〜3 件で 1 回が終わり、
    数秒で済む依頼まで待たされた（待ち 224 件のうち軽いもの 78 件・合わせて 2,495 呼び出し。1 回に答えたのは 1〜3 件）。"""
    reqs = [r for r in reqs if str(r.get("id", "")) not in done]
    fresh = [r for r in reqs if str(r.get("id", "")) not in tried]
    more = sorted((r for r in reqs if str(r.get("id", "")) in tried), key=lambda r: tried[str(r.get("id", ""))])
    out = [r for r in fresh if _light(r)]
    fresh = [r for r in fresh if not _light(r)]
    while fresh or more:
        out += fresh[:1] + more[:1]
        fresh, more = fresh[1:], more[1:]
    return out


def step(root, post=None, budget=None, workers=None):
    import threading
    root = Path(root)
    outdir = root / "data" / "rpc_answers"
    outdir.mkdir(parents=True, exist_ok=True)
    state_p = outdir / "state.json"
    state = json.loads(state_p.read_text()) if state_p.exists() else {"done": {}}
    budget = budget or Budget(MAX_CALLS_PER_RUN, DEADLINE_SEC)
    rounds = state.setdefault("rounds", {})    # まだ済んでいない依頼 -> 読めた数が増えなかった回数
    tried = state.setdefault("tried", {})      # まだ済んでいない依頼 -> 最後に読んだ時刻
    did = []
    queue = in_turn(load_requests(root), state["done"], tried)
    active, stop = set(), threading.Event()    # いま読んでいるチェーン、中継につながらない印
    cond = threading.Condition()               # queue・active・state・did はこの鍵の中だけで触る

    def save():
        tmp = state_p.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, state_p)

    def pick():
        """次の依頼：順番は in_turn のまま、いま読んでいるチェーンのものだけ後に回す。終わりなら None。"""
        with cond:
            while queue and budget.ok() and not stop.is_set():
                for i, req in enumerate(queue):
                    if str(req.get("chain", "")) not in active:
                        active.add(str(req.get("chain", "")))
                        return queue.pop(i)
                cond.wait(1)
            return None

    def one(req):
        rid = str(req.get("id", ""))
        with cond:
            if rid in state["done"]:
                return
        prev = None
        if "_bad" in req or not ID_RE.match(rid) or not re.match(r"^[a-z0-9_\-]{2,40}$", str(req.get("chain", ""))):
            res = {"id": rid, "error": req.get("_bad") or "bad_id_or_chain（id は英数字と ._-、chain は中継のチェーン名：base・arbitrum など）"}
        else:
            with cond:
                resumed = rid in rounds
                tried[rid] = time.time()
            if resumed:
                try:
                    prev = json.loads((outdir / f"{rid}.json").read_text(encoding="utf-8"))
                except Exception:  # noqa: BLE001  （無い・壊れている：最初から読む）
                    prev = None
            res = answer(req, make_rpc(req["chain"], Slice(budget, PER_REQUEST_SEC), post), prev)
        safe = rid if ID_RE.match(rid) else re.sub(r"[^A-Za-z0-9_.\-]", "_", rid)[:100] or "bad"
        (outdir / f"{safe}.json").write_text(json.dumps(res, ensure_ascii=False, indent=None if len(res.get("txs") or []) > 50 else 1), encoding="utf-8")
        with cond:
            if res.get("relay_down"):
                rounds.setdefault(rid, 0)
                stop.set()      # 中継につながらない：この回はやめる
                return save()
            unread = res.get("incomplete", 0) + res.get("busy", 0)
            if unread:       # 時間切れ・混雑：済みにせず、次の回に続きから。ほかの依頼へ進む
                before = (prev.get("incomplete", 0) + prev.get("busy", 0)) if prev else None
                stuck = before is not None and unread >= before and _blocks_read(res) <= _blocks_read(prev)
                rounds[rid] = rounds.get(rid, 0) + (1 if stuck else 0)
                if rounds[rid] < MAX_ROUNDS:
                    return save()
            rounds.pop(rid, None)
            tried.pop(rid, None)
            state["done"][rid] = res.get("answered_at") or jst("%Y-%m-%d %H:%M:%S JST")
            did.append(rid)
            save()         # 1 件ごとに残す（途中で止められても、済んだ分を読み直さない）

    def work():
        while (req := pick()) is not None:
            try:
                one(req)
            finally:
                with cond:
                    active.discard(str(req.get("chain", "")))
                    cond.notify_all()

    from concurrent.futures import ThreadPoolExecutor
    n = max(1, workers or WORKERS)
    with ThreadPoolExecutor(max_workers=n) as ex:
        for f in [ex.submit(work) for _ in range(n)]:
            f.result()       # 中の例外は前と同じく外へ出す
    save()
    pending = [r.get("id") for r in load_requests(root) if str(r.get("id")) not in state["done"]]
    index = {"updated": jst("%Y-%m-%d %H:%M JST"), "answered_this_run": did,
             "pending": pending, "answered_total": len(state["done"]), "calls_left": budget.calls}
    (outdir / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    return index


if __name__ == "__main__":
    print(json.dumps(step(sys.argv[1] if len(sys.argv) > 1 else "."), ensure_ascii=False))
