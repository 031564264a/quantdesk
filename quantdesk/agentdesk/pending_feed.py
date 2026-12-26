"""まだブロックに入っていない取引（pending）の受け取り口。中継の中で動き、bot は中継に HTTP で聞く（bot が外へ直接つながない）。

12-22：Polygon の Aave の清算は、値段の更新の取引（Chainlink の forward）の 1〜3 個後ろで取られている
（notes/2026-12-22-2350-polygon-follow.md）。更新は公開の websocket に、ブロックが届く平均 約 1 秒前に流れてくる。
読むだけ。署名・送信はしない。

- qd_pendingTx [since, wait_ms] -> {"seq": 最後の番号, "now": 時刻, "txs": [{"seq", "t", "tx"}]}  設定した関数（selectors）の取引だけ
- qd_seenAt [[hash, ...]] -> {hash: 時刻}   どの取引をいつ見たか（競争相手が何ミリ秒後に出したかを測る）
- qd_newHead [since, wait_ms] -> {"n": いちばん新しいブロック番号, "t": 届いた時刻, "now": 時刻}   since より新しいブロックが届くまで待つ（heads の口だけ）
"""
import json
import re
import threading
import time
from collections import OrderedDict, deque

HASH_RE = re.compile(r'"hash":\s*"(0x[0-9a-fA-F]{64})"')
KEEP_TX, KEEP_SEEN = 500, 40_000
MAX_WAIT_MS = 3000
# 12-24（オーナー指示 Phase 2「Polygon の高速 Pending Feed を復旧する」「複数 Feed の受信時刻、欠落率、安定性を比較する」）
# 口が「回数の上限」で断ったときは、1〜60 秒おきにつなぎ直さない（つなぎ直しも回数に数えられ、上限が明けない恐れがある。
# サーバーでは quiknode の公開の口が 30〜45 分で -32003 request limit reached になり、その後は 1 分おきの試行が全部断られていた）。
# 5 分から始めて倍々、最長 30 分。上限以外の切断は前と同じ 1→60 秒
QUOTA_ERR = re.compile(r"request limit|rate limit|limit reached|limit exceeded|too many|quota|-32003|-32005|\b429\b", re.I)
QUOTA_WAIT_FIRST, QUOTA_WAIT_MAX = 300, 1800
MISS_AFTER_SEC = 5.0     # 最初の口が届けてからこの秒数たっても届けなかった口は「欠落」と数える


def next_wait(wait, err, quota_wait):
    """（次に待つ秒数, 次の上限待ちの秒数）。上限で断られたら長く待つ。"""
    if QUOTA_ERR.search(err or ""):
        return quota_wait, min(quota_wait * 2, QUOTA_WAIT_MAX)
    return wait, QUOTA_WAIT_FIRST


class Feed(threading.Thread):
    SUB = ["newPendingTransactions", True]

    def __init__(self, chain, url, selectors, clock=time.time):
        super().__init__(daemon=True)
        # 12-23：url は 1 本でも一覧でもよい。一覧なら全部を同時に聞き、先に届いたものを使う（公開の口によって 0.3 秒ほど違う）
        self.chain, self.urls, self.clock = chain, [url] if isinstance(url, str) else list(url), clock
        self.src = {u: {"msgs": 0, "first_matched": 0, "connects": 0, "last_error": "", "drops": 0, "quota_refused": 0, "up": False,
                        "up_sec": 0.0, "next_try_sec": 0} for u in self.urls}
        self.up_since = {}                                         # 口 -> つながった時刻
        self.hit_src = OrderedDict()                               # 設定した関数の取引 -> 届けた口の集まり（欠落を数える）
        self.lead = {u: deque(maxlen=200) for u in self.urls}      # 先に届いた口より何ミリ秒遅れたか（設定した関数の取引だけ）
        self.hit_at = OrderedDict()
        self.marks = [f'"input":"{s}' for s in selectors]
        self.cv = threading.Condition()
        self.seq, self.txs, self.seen = 0, deque(maxlen=KEEP_TX), OrderedDict()
        self.msgs = self.connects = self.last_msg = 0
        self.last_error = ""

    def on_message(self, raw, url=None):
        """1 件。全部を JSON として読むと重いので、先に文字列で見分ける。"""
        now, url = self.clock(), url or self.urls[0]
        self.src[url]["msgs"] += 1
        self.msgs += 1
        self.last_msg = now
        m = HASH_RE.search(raw)
        if not m:
            return
        h = m.group(1).lower()
        hit = any(x in raw.replace('": "', '":"') for x in self.marks)
        with self.cv:
            if h in self.seen:
                if h in self.hit_at and url not in self.hit_src[h]:
                    self.hit_src[h].add(url)
                    self.lead[url].append((now - self.hit_at[h]) * 1000)
                return
            self.seen[h] = now
            if len(self.seen) > KEEP_SEEN:
                self.seen.popitem(last=False)
            if hit:
                self.seq += 1
                self.src[url]["first_matched"] += 1
                self.hit_at[h] = now
                self.hit_src[h] = {url}
                if len(self.hit_at) > KEEP_TX:
                    old = self.hit_at.popitem(last=False)[0]
                    self.hit_src.pop(old, None)
                self.txs.append({"seq": self.seq, "t": now, "tx": json.loads(raw)["params"]["result"]})
                self.cv.notify_all()

    def run(self):
        for u in self.urls[1:]:
            threading.Thread(target=self.listen, args=(u,), daemon=True).start()
        self.listen(self.urls[0])

    def listen(self, url, sleep=time.sleep, connect=None, rounds=None):
        wait, quota_wait, st = 1, QUOTA_WAIT_FIRST, self.src[url]
        while rounds is None or rounds > 0:
            rounds = None if rounds is None else rounds - 1
            err = ""
            try:
                if connect is None:
                    from websockets.sync.client import connect
                # compression=None：公開の口は圧縮を使っていない（12-24 に確かめた）。交渉だけ省く
                with connect(url, max_size=2 ** 25, open_timeout=10, compression=None) as w:
                    w.send(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_subscribe", "params": self.SUB}))
                    first = json.loads(w.recv(timeout=10))
                    if "error" in first:
                        raise RuntimeError(str(first["error"])[:160])
                    self.connects += 1
                    st["connects"] += 1
                    st["up"] = True
                    self.up_since[url] = self.clock()
                    while True:
                        self.on_message(w.recv(timeout=20), url)   # 20 秒来なければ切れたとみなしてつなぎ直す
                        wait, quota_wait = 1, QUOTA_WAIT_FIRST
            except Exception as e:  # noqa: BLE001
                err = f"{type(e).__name__}: {e}"[:160]
                self.last_error = st["last_error"] = err
            if st["up"]:
                st["up"] = False
                st["drops"] += 1
                st["up_sec"] += self.clock() - self.up_since.pop(url, self.clock())
            pause, quota_wait = next_wait(wait, err, quota_wait)
            if pause > wait:
                st["quota_refused"] += 1
            st["next_try_sec"] = pause
            sleep(pause)
            wait = min(wait * 2, 60)

    def pending(self, since, wait_ms):
        end = time.monotonic() + min(max(int(wait_ms), 0), MAX_WAIT_MS) / 1000
        with self.cv:
            if since > self.seq:      # 中継が再起動して番号が戻った
                since = 0
            while self.seq <= since and (left := end - time.monotonic()) > 0:
                self.cv.wait(left)
            return {"seq": self.seq, "now": self.clock(), "txs": [x for x in self.txs if x["seq"] > since]}

    def seen_at(self, hashes):
        with self.cv:
            return {h: self.seen[h.lower()] for h in hashes[:200] if h.lower() in self.seen}

    def stats(self):
        now = self.clock()
        with self.cv:
            late = {u: sorted(v) for u, v in self.lead.items()}
            old = [srcs for h, srcs in self.hit_src.items() if now - self.hit_at[h] >= MISS_AFTER_SEC]   # 直近 最大 500 件
        src = {}
        for u, s in self.src.items():
            up_sec = s["up_sec"] + (now - self.up_since[u] if s["up"] and u in self.up_since else 0)
            src[u.split("/")[2]] = {**s, "up_sec": round(up_sec),
                                    "late_ms_p50": round(late[u][len(late[u]) // 2]) if late[u] else None,
                                    "late_ms_p90": round(late[u][int(len(late[u]) * 0.9)]) if late[u] else None,
                                    # 欠落：直近の「設定した関数の取引」のうち、ほかの口は届けたのにこの口は届けなかった数（切れている間も数える）
                                    "recent_matched": len(old), "recent_missed": sum(1 for x in old if u not in x)}
        return {"sources": src, "msgs": self.msgs, "matched": self.seq, "connects": self.connects,
                "age_sec": round(self.clock() - self.last_msg, 1) if self.last_msg else None, "last_error": self.last_error}


class Heads(Feed):
    """新しいブロックの知らせ（newHeads）。12-26 オーナー指示「ブロックに入るまでを0.4にして」：見張りが次の間隔を待たずに読めるようにする。"""
    SUB = ["newHeads"]

    def __init__(self, chain, url, clock=time.time):
        super().__init__(chain, url, [], clock)
        self.n, self.t = 0, 0.0

    def on_message(self, raw, url=None):
        now, url = self.clock(), url or self.urls[0]
        self.src[url]["msgs"] += 1
        self.msgs += 1
        self.last_msg = now
        try:
            n = int(json.loads(raw)["params"]["result"]["number"], 16)
        except (KeyError, TypeError, ValueError):
            return
        with self.cv:
            if n > self.n or n < self.n - 1000:      # 大きく戻ったときだけ、つなぎ先の作り直しとみて合わせる
                self.n, self.t, self.seq = n, now, self.seq + 1
                self.src[url]["first_matched"] += 1
                self.cv.notify_all()

    def head(self, since, wait_ms):
        end = time.monotonic() + min(max(int(wait_ms), 0), MAX_WAIT_MS) / 1000
        with self.cv:
            while self.n == since and (left := end - time.monotonic()) > 0:
                self.cv.wait(left)
            return {"n": self.n, "t": self.t, "now": self.clock()}


def start(cfgs):
    out = {}
    for c in cfgs or []:
        u = c.get("urls") or c["url"]
        out[c["chain"]] = f = Heads(c["chain"], u) if c.get("heads") else Feed(c["chain"], u, c["selectors"])
        f.start()
    return out


def answer(feeds, chain, method, params):
    f = feeds.get(chain)
    if f is None:
        return {"error": {"code": -32601, "message": f"no pending feed for {chain}"}}
    try:
        if isinstance(f, Heads) != (method == "qd_newHead"):
            return {"error": {"code": -32601, "message": f"no {method} for {chain}"}}
        if method == "qd_newHead":
            return {"result": f.head(int(params[0]), int(params[1]))}
        if method == "qd_pendingTx":
            return {"result": f.pending(int(params[0]), int(params[1]))}
        if method == "qd_seenAt":
            return {"result": f.seen_at(list(params[0]))}
    except (IndexError, TypeError, ValueError) as e:
        return {"error": {"code": -32602, "message": str(e)[:120]}}
    return {"error": {"code": -32601, "message": f"unknown method {method}"}}
