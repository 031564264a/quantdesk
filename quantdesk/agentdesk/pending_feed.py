"""まだブロックに入っていない取引（pending）の受け取り口。中継の中で動き、bot は中継に HTTP で聞く（bot が外へ直接つながない）。

12-22：Polygon の Aave の清算は、値段の更新の取引（Chainlink の forward）の 1〜3 個後ろで取られている
（notes/2026-12-22-2350-polygon-follow.md）。更新は公開の websocket に、ブロックが届く平均 約 1 秒前に流れてくる。
読むだけ。署名・送信はしない。

- qd_pendingTx [since, wait_ms] -> {"seq": 最後の番号, "now": 時刻, "txs": [{"seq", "t", "tx"}]}  設定した関数（selectors）の取引だけ
- qd_seenAt [[hash, ...]] -> {hash: 時刻}   どの取引をいつ見たか（競争相手が何ミリ秒後に出したかを測る）
"""
import json
import re
import threading
import time
from collections import OrderedDict, deque

HASH_RE = re.compile(r'"hash":\s*"(0x[0-9a-fA-F]{64})"')
KEEP_TX, KEEP_SEEN = 500, 40_000
MAX_WAIT_MS = 3000


class Feed(threading.Thread):
    def __init__(self, chain, url, selectors, clock=time.time):
        super().__init__(daemon=True)
        self.chain, self.url, self.clock = chain, url, clock
        self.marks = [f'"input":"{s}' for s in selectors]
        self.cv = threading.Condition()
        self.seq, self.txs, self.seen = 0, deque(maxlen=KEEP_TX), OrderedDict()
        self.msgs = self.connects = self.last_msg = 0
        self.last_error = ""

    def on_message(self, raw):
        """1 件。全部を JSON として読むと重いので、先に文字列で見分ける。"""
        now = self.clock()
        self.msgs += 1
        self.last_msg = now
        m = HASH_RE.search(raw)
        if not m:
            return
        h = m.group(1).lower()
        hit = any(x in raw.replace('": "', '":"') for x in self.marks)
        with self.cv:
            if h in self.seen:
                return
            self.seen[h] = now
            if len(self.seen) > KEEP_SEEN:
                self.seen.popitem(last=False)
            if hit:
                self.seq += 1
                self.txs.append({"seq": self.seq, "t": now, "tx": json.loads(raw)["params"]["result"]})
                self.cv.notify_all()

    def run(self):
        wait = 1
        while True:
            try:
                from websockets.sync.client import connect
                with connect(self.url, max_size=2 ** 25, open_timeout=10) as w:
                    w.send(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_subscribe", "params": ["newPendingTransactions", True]}))
                    first = json.loads(w.recv(timeout=10))
                    if "error" in first:
                        raise RuntimeError(str(first["error"])[:160])
                    self.connects += 1
                    while True:
                        self.on_message(w.recv(timeout=20))   # 20 秒来なければ切れたとみなしてつなぎ直す
                        wait = 1
            except Exception as e:  # noqa: BLE001
                self.last_error = f"{type(e).__name__}: {e}"[:160]
            time.sleep(wait)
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
        return {"msgs": self.msgs, "matched": self.seq, "connects": self.connects,
                "age_sec": round(self.clock() - self.last_msg, 1) if self.last_msg else None, "last_error": self.last_error}


def start(cfgs):
    out = {}
    for c in cfgs or []:
        out[c["chain"]] = f = Feed(c["chain"], c["url"], c["selectors"])
        f.start()
    return out


def answer(feeds, chain, method, params):
    f = feeds.get(chain)
    if f is None:
        return {"error": {"code": -32601, "message": f"no pending feed for {chain}"}}
    try:
        if method == "qd_pendingTx":
            return {"result": f.pending(int(params[0]), int(params[1]))}
        if method == "qd_seenAt":
            return {"result": f.seen_at(list(params[0]))}
    except (IndexError, TypeError, ValueError) as e:
        return {"error": {"code": -32602, "message": str(e)[:120]}}
    return {"error": {"code": -32601, "message": f"unknown method {method}"}}
