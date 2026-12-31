"""まだブロックに入っていない取引（pending）の受け取り口。中継の中で動き、bot は中継に HTTP で聞く（bot が外へ直接つながない）。

12-22：Polygon の Aave の清算は、値段の更新の取引（Chainlink の forward）の 1〜3 個後ろで取られている
（notes/2026-12-22-2350-polygon-follow.md）。更新は公開の websocket に、ブロックが届く平均 約 1 秒前に流れてくる。
読むだけ。署名・送信はしない。

- qd_pendingTx [since, wait_ms] -> {"seq": 最後の番号, "now": 時刻, "txs": [{"seq", "t", "tx"}]}  設定した関数（selectors）の取引だけ
- qd_seenAt [[hash, ...]] -> {hash: 時刻}   どの取引をいつ見たか（競争相手が何ミリ秒後に出したかを測る）
- qd_newHead [since, wait_ms] -> {"n": いちばん新しいブロック番号, "t": 届いた時刻, "now": 時刻, "fee": そのブロックの基本料金（wei）, "ts": ブロックの時刻}   since より新しいブロックが届くまで待つ（heads の口だけ）。fee・ts は、知らせに無ければ null
- qd_feed [since, wait_ms, {"addr": [番地, …], "sel": [関数の 4 バイト, …]}] -> {"n": いちばん新しいブロック番号, "t": 見えた時刻, "ts": ブロックの時刻, "now": 時刻, "hits": [{"n", "t", "ts", "i", "how", "sel", "tx"}]}
    Arbitrum の公式の配信（sequencer の口だけ。SeqFeed の説明）。since より後のブロックに、addr の番地が出てくる取引が並ぶまで待つ。3 つ目が無ければ、新しいブロックが見えるまで待つ
"""
import base64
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
        self.fee, self.ts = None, None      # 12-31：そのブロックの基本料金（wei）と時刻。送る係と単位が、外の口に聞かずに使う

    def on_message(self, raw, url=None):
        now, url = self.clock(), url or self.urls[0]
        self.src[url]["msgs"] += 1
        self.msgs += 1
        self.last_msg = now
        try:
            h = json.loads(raw)["params"]["result"]
            n = int(h["number"], 16)
        except (KeyError, TypeError, ValueError):
            return
        try:
            fee, ts = int(h["baseFeePerGas"], 16), int(h["timestamp"], 16)
        except (KeyError, TypeError, ValueError):
            fee = ts = None                 # 無い・読めない時は、使う側が今までどおり口に聞く
        with self.cv:
            if n > self.n or n < self.n - 1000:      # 大きく戻ったときだけ、つなぎ先の作り直しとみて合わせる
                self.n, self.t, self.seq = n, now, self.seq + 1
                self.fee, self.ts = fee, ts
                self.src[url]["first_matched"] += 1
                self.cv.notify_all()

    def head(self, since, wait_ms):
        end = time.monotonic() + min(max(int(wait_ms), 0), MAX_WAIT_MS) / 1000
        with self.cv:
            while self.n == since and (left := end - time.monotonic()) > 0:
                self.cv.wait(left)
            return {"n": self.n, "t": self.t, "now": self.clock(), "fee": self.fee, "ts": self.ts}


L2_DEPTH, L2_PARTS = 16, 20_000      # まとめの深さと、1 ブロックで読む部分の数の上限（本物は 12-31 の 2,045 ブロックで平均 3 件。でたらめな巨大な 1 通に、中継の時間を使わない）


def l2_txs(body):
    """配信の 1 ブロックの中身（l2Msg を base64 から戻したもの）→ (取引の一覧, 読めなかった部分の数)。
    1 バイト目が種類（https://github.com/OffchainLabs/nitro の arbos/parse_l2.go）：4＝署名済みの取引、3＝まとめ（8 バイトの長さ＋中身、の並び。中にまたまとめが入ることもある）。
    ほかの種類・途中で切れたもの・上限を超えた分は、捨てて数える。"""
    out, bad, parts, todo = [], 0, 0, [(0, len(body), 0)]      # (始まり, 終わり, 深さ)。後ろから取り出すので、まとめの中身は逆順に積む
    while todo:
        i, end, depth = todo.pop()
        if i >= end:
            continue
        kind, i = body[i], i + 1
        if kind == 4:
            out.append(body[i:end])
        elif kind != 3 or depth >= L2_DEPTH:
            bad += 1
        else:
            inner = []
            while i < end:
                n, i, parts = int.from_bytes(body[i:i + 8], "big"), i + 8, parts + 1
                if i + n > end or parts > L2_PARTS:
                    bad += 1
                    break
                inner.append((i, i + n, depth + 1))
                i += n
            todo += reversed(inner)
    return out, bad


def rlp_next(b, i):
    """b の i 番目から始まる RLP の 1 つ → (中身の始まり, 中身の終わり)。形が違えば ValueError。"""
    x = b[i]
    if x < 0x80:
        return i, i + 1
    k = x - 0xb7 if 0xb8 <= x < 0xc0 else x - 0xf7 if x >= 0xf8 else 0      # 長さそのものの長さ
    s = i + 1 + k
    e = s + (int.from_bytes(b[i + 1:s], "big") if k else x - (0x80 if x < 0xc0 else 0xc0))
    if e > len(b):
        raise ValueError("rlp")
    return s, e


def tx_call(tx):
    """署名済みの取引 → (宛先 20 バイト。契約を置く取引は b"", 渡すデータ)。読めない形は ValueError。"""
    old = tx[0] >= 0xc0
    at = 3 if old else {1: 4, 2: 5, 4: 5}.get(tx[0])      # 宛先が何番目か。値を 1 つはさんで、次がデータ
    if at is None:
        raise ValueError("tx type")
    i, end = rlp_next(tx, 0 if old else 1)
    got = []
    for _ in range(at + 3):
        s, e = rlp_next(tx, i)
        got.append(tx[s:e])
        i = e
    if i > end or len(got[at]) not in (0, 20):
        raise ValueError("rlp")
    return got[at], got[at + 2]


def tx_hash(tx):
    from Crypto.Hash import keccak
    return "0x" + keccak.new(digest_bits=256, data=tx).hexdigest()


class SeqFeed(threading.Thread):
    """Arbitrum の公式の配信（sequencer feed）を 1 本だけ読む。12-31：公開の口（publicnode）が状態を持つのと、ほぼ同時に届く。得は、早く分かることではなく、こちらから聞かなくても、並んだ瞬間に起こしてもらえること（notes/2026-12-31-1330-arb-fast-path.md）。
    見るのは、もう順番の決まった（ブロックに入った）取引だけ。まだ入っていない取引は流れてこないので、割り込みには使えない。
    1 通の形：{"messages": [{"sequenceNumber", "message": {"message": {"header": {"timestamp", …}, "l2Msg": base64}}}]}。sequenceNumber ＋ first_block ＝ ブロック番号。
    新しい番号だけを受け取り、同じ番号・古い番号・時刻がおかしいものは捨てる。JUMP より大きく飛んだ番号は、次の番号が続いた時に信じる。STUCK_SEC の間 1 つも受け取れなければ、番号を忘れて受け取り直す。
    切れたら 1→60 秒でつなぎ直し、続きの番号から頼む（STEADY_SEC 以上つながっていた時だけ 1 秒に戻す。1 通ごとに切れる相手に、毎秒つなぎに行かない）。覚えるのは KEEP_N ブロック・KEEP_BYTES まで。
    つないだ直後に届く古い分（OLD_SEC より前のブロック）は、番号だけ見て中身は捨てる。
    量の上限：FLOOD_SEC の間に FLOOD_BYTES、古い分は別に 1 回の接続で BACKLOG_BYTES。超えたら切って 60 秒休む（大きい通が全速で流れ続けると、入口を通る全部の読み取りが遅くなる）。
    古い分を分けるのは、いちばん要る時に自分で切らないため：ふだんは約 3.7 MB だが、急落の日（12-05 12:50 UTC）は 15 分ぶんで約 140 MB、多く見て約 200 MB（ブロックの大きさからの推定）が一度に届きうる。"""
    KEEP_N, KEEP_BYTES, OLD_SEC, JUMP, STUCK_SEC, MAX_MSG = 64, 8_000_000, 10.0, 1000, 60.0, 2 ** 22
    STEADY_SEC, FLOOD_SEC, FLOOD_BYTES, BACKLOG_BYTES = 30.0, 10.0, 30_000_000, 300_000_000

    def __init__(self, chain, url, first_block, clock=time.time):
        super().__init__(daemon=True)
        self.chain, self.url, self.first, self.clock = chain, url, int(first_block), clock
        self.cv = threading.Condition()
        self.n, self.t, self.ts = 0, 0.0, 0
        self.rows, self.size = deque(), 0            # (番号, 見えた時刻, ブロックの時刻, 取引の一覧, 大きさ)
        self.maybe, self.ok_at, self.behind = 0, clock(), True      # behind：つないだ直後の、まだ古い分を受け取っている間
        self.lag = deque(maxlen=200)                 # ブロックの時刻 → 見えた時刻（ms）。その秒の最初のブロックだけ（時刻は秒までしか無い）
        self.count = dict.fromkeys(("msgs", "blocks", "old", "dups", "gaps", "missed", "odd", "odd_parts", "resets", "connects", "drops", "floods", "asks", "matched"), 0)
        self.last_msg, self.last_error, self.up = 0.0, "", False

    def on_message(self, raw):
        now, c = self.clock(), self.count
        c["msgs"] += 1
        self.last_msg = now
        try:
            ms = json.loads(raw).get("messages") or []
            rows = [(int(m["sequenceNumber"]) + self.first, int(m["message"]["message"]["header"]["timestamp"]), m["message"]["message"].get("l2Msg") or "") for m in ms]
        except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError, RecursionError):      # ArithmeticError：1e999 のような無限大の番号
            c["odd"] += 1
            return
        for n, ts, body in rows:
            self.take(n, ts, body, now)

    def take(self, n, ts, body, now):
        c = self.count
        if self.n and now - self.ok_at > self.STUCK_SEC:      # 届いてはいるのに受け取れていない：覚えた番号の方が間違っている
            c["resets"] += 1
            self.n, self.maybe = 0, 0
        if self.n and n <= self.n:
            c["dups"] += 1
            return
        if not now - 3600 < ts < now + 60 or (self.n and n > self.n + self.JUMP and n != self.maybe + 1):
            self.maybe = n
            c["odd"] += 1
            return
        txs, bad, size = [], 0, 0
        if now - ts > self.OLD_SEC:
            c["old"] += 1
        else:
            try:
                data = base64.b64decode(body, validate=True)
                txs, bad = l2_txs(data)
                size = len(data)
            except (TypeError, ValueError):
                bad = 1
        with self.cv:
            if self.n and n > self.n + 1:
                c["gaps"] += 1
                c["missed"] += n - self.n - 1
            if self.behind:
                self.behind = now - ts > 1.5
            elif ts > self.ts:
                self.lag.append((now - ts) * 1000)
            self.n, self.t, self.ts, self.ok_at = n, now, ts, now
            c["blocks"] += 1
            c["odd_parts"] += bad
            self.rows.append((n, now, ts, txs, size))
            self.size += size
            while len(self.rows) > self.KEEP_N or self.size > self.KEEP_BYTES:
                self.size -= self.rows.popleft()[4]
            self.cv.notify_all()

    @staticmethod
    def match(rows, addrs, sels):
        """addrs の番地が出てくる取引：宛先（how "to"。sels があれば、その関数だけ）か、渡すデータの中（how "data"。間の契約から呼ぶ形。関数は分からない）。"""
        out = []
        for n, t, ts, txs, _ in rows:
            for i, tx in enumerate(txs):
                if not any(a in tx for a in addrs):
                    continue
                try:
                    to, data = tx_call(tx)
                except (IndexError, ValueError):
                    continue
                how = "to" if to in addrs and (not sels or data[:4] in sels) else "data" if any(a in data for a in addrs) else None
                if how:
                    out.append({"n": n, "t": t, "ts": ts, "i": i, "how": how, "sel": "0x" + data[:4].hex(), "tx": tx_hash(tx)})
        return out[-20:]

    def wait_for(self, since, wait_ms, watch=None):
        end = time.monotonic() + min(max(int(wait_ms), 0), MAX_WAIT_MS) / 1000
        addrs = [bytes.fromhex(a[2:]) for a in (watch or {}).get("addr") or []][:40]
        sels = {bytes.fromhex(x[2:]) for x in (watch or {}).get("sel") or []}
        if any(len(a) != 20 for a in addrs):
            raise ValueError("addr")
        hits = []
        with self.cv:
            self.count["asks"] += 1
            at = since = since if 0 < since <= self.n else self.n      # はじめて・中継が入れ直された：いまより後だけ
            while True:
                if self.n > at:
                    hits, at = self.match([r for r in self.rows if r[0] > at], addrs, sels) if addrs else [], self.n
                    if hits or not addrs:
                        break
                if (left := end - time.monotonic()) <= 0:
                    break
                self.cv.wait(left)
            self.count["matched"] += len(hits)
            return {"n": self.n, "t": self.t, "ts": self.ts, "now": self.clock(), "hits": hits}

    def run(self):
        try:
            tx_hash(b"")                             # 初めての 1 件が、部品の読み込み（約 60 ms）を待たないように
        except ImportError as e:
            self.last_error = str(e)[:160]
        self.listen()

    def listen(self, sleep=time.sleep, connect=None, rounds=None):
        wait = 1
        while rounds is None or rounds > 0:
            rounds, began = None if rounds is None else rounds - 1, None
            try:
                if connect is None:
                    from websockets.sync.client import connect
                head = {"Arbitrum-Feed-Client-Version": "2", "Arbitrum-Requested-Sequence-Number": str(max(0, self.n + 1 - self.first) if self.n else 0)}
                with connect(self.url, max_size=self.MAX_MSG, open_timeout=10, compression=None, additional_headers=head) as w:
                    self.count["connects"] += 1
                    self.up = self.behind = True
                    began, at, got, late = self.clock(), self.clock(), 0, 0      # at・got：いまの FLOOD_SEC の区切りの始めと、届いた量。late：この接続で届いた古い分の量
                    while True:
                        raw, old = w.recv(timeout=20), self.count["old"]      # 20 秒来なければ切れたとみなしてつなぎ直す（ふだんは 1 秒に約 3.3 通）
                        self.on_message(raw)
                        if not 0 <= self.clock() - at < self.FLOOD_SEC:
                            at, got = self.clock(), 0
                        if self.count["old"] > old:
                            late += len(raw)
                        else:
                            got += len(raw)
                        if got > self.FLOOD_BYTES or late > self.BACKLOG_BYTES:
                            self.count["floods"] += 1
                            began, wait = None, 60
                            raise ValueError(f"too much data: {got / 1e6:.0f} MB in {self.FLOOD_SEC:.0f} s, {late / 1e6:.0f} MB old")
            except Exception as e:  # noqa: BLE001
                self.last_error = f"{type(e).__name__}: {e}"[:160]
            if self.up:
                self.up = False
                self.count["drops"] += 1
            if began is not None and self.clock() - began >= self.STEADY_SEC:
                wait = 1
            sleep(wait)
            wait = min(wait * 2, 60)

    def stats(self):
        with self.cv:
            lag, c = sorted(self.lag), dict(self.count)
        return {"sources": {self.url.split("/")[2]: {"up": self.up, "connects": c["connects"], "drops": c["drops"], "last_error": self.last_error}}, **c,
                "age_sec": round(self.clock() - self.last_msg, 1) if self.last_msg else None, "last_error": self.last_error, "head": self.n,
                "lag_ms_p50": round(lag[len(lag) // 2]) if lag else None, "lag_ms_p90": round(lag[int(len(lag) * 0.9)]) if lag else None}


def start(cfgs):
    out = {}
    for c in cfgs or []:
        u = c.get("urls") or c["url"]
        if c.get("sequencer"):
            f = SeqFeed(c["chain"], u if isinstance(u, str) else u[0], c["first_block"])
        else:
            f = Heads(c["chain"], u) if c.get("heads") else Feed(c["chain"], u, c["selectors"])
        out[c["chain"]] = f
        f.start()
    return out


def answer(feeds, chain, method, params):
    f = feeds.get(chain)
    if f is None or isinstance(f, SeqFeed) != (method == "qd_feed"):      # 公式の配信のチェーンも、ほかの問い合わせには「無い」と答える（前と同じ）
        return {"error": {"code": -32601, "message": f"no pending feed for {chain}"}}
    try:
        if method == "qd_feed":
            return {"result": f.wait_for(int(params[0]), int(params[1]), params[2] if len(params) > 2 else None)}
        if isinstance(f, Heads) != (method == "qd_newHead"):
            return {"error": {"code": -32601, "message": f"no {method} for {chain}"}}
        if method == "qd_newHead":
            return {"result": f.head(int(params[0]), int(params[1]))}
        if method == "qd_pendingTx":
            return {"result": f.pending(int(params[0]), int(params[1]))}
        if method == "qd_seenAt":
            return {"result": f.seen_at(list(params[0]))}
    except (ArithmeticError, AttributeError, IndexError, TypeError, ValueError) as e:
        return {"error": {"code": -32602, "message": str(e)[:120]}}
    return {"error": {"code": -32601, "message": f"unknown method {method}"}}
