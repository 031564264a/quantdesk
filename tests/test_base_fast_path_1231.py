"""12-31：Base を「見えてから入るまで 1.2 秒 → 0.4〜0.6 秒」にする部分（notes/2026-12-31-2100-base-fast-path.md）。ネットワークなし・送信なし。
1. 中継：新しいブロックの知らせ（qd_newHead）に基本料金と時刻が付く
2. 中継：急ぎの印（X-QD-Hot）が来ている間だけ、Base のほかの単位は、いちばん新しい口を最後に回し、公開ノードの枠を残す
3. 送る係：Base では、基本料金を知らせから、残高を裏で読んだ値から取る。無い・古い・送った後は、今までどおり聞く
4. 単位：値段が動いている間は知らせごとに見る。大きい在庫があれば売り場も 1 回で一緒に読み、手元の見込みがある時だけ試す。知らせが無ければ今までどおり"""
import copy
import json
import threading
import time
from pathlib import Path

import pytest
from eth_abi import decode, encode

import test_ai_live as T
import test_arb_fast_path_1231 as A
import test_arb_practice_1231 as P
from quantdesk.agentdesk import pending_feed as pf
from quantdesk.agentdesk import rpc_relay as rr

B, E18 = "base", 10 ** 18
u = P.load("fb_sweep_comet", "base_fast")
COMET, WETH, USDC = "0xb125e6687d4313864e53df431d5425969c15eb2f", "0x4200000000000000000000000000000000000006", "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
POOL, FEED = "0x" + "c5" * 20, "0x" + "fe" * 20
AA, BB = "0x" + "a1" * 20, "0x" + "b2" * 20


# ---------- 1. 知らせ ----------

def head_msg(n, fee="0x4c4b40", ts="0x6955b0a0"):
    h = {"number": hex(n), "baseFeePerGas": fee, "timestamp": ts}
    return json.dumps({"params": {"result": {k: v for k, v in h.items() if v is not None}}})


def test_the_head_carries_its_fee_and_time():
    f = pf.Heads(B, ["wss://a", "wss://b"], clock=lambda: 100.0)
    assert f.head(0, 0) == {"n": 0, "t": 0.0, "now": 100.0, "fee": None, "ts": None}
    f.on_message(head_msg(10))
    assert f.head(0, 0) == {"n": 10, "t": 100.0, "now": 100.0, "fee": 5_000_000, "ts": 0x6955b0a0}
    f.on_message(head_msg(10, "0x1"), "wss://b")                      # 同じブロックが別の口から遅れて来ても、変えない
    f.on_message(head_msg(9, "0x2"), "wss://b")
    assert f.head(0, 0)["fee"] == 5_000_000
    for n, k in ((11, {"fee": None}), (12, {"ts": None}), (13, {"fee": "x"}), (14, {"fee": 7})):
        f.on_message(head_msg(n, **k))                                # 料金の無い・読めない知らせ：番号は進み、料金は「無い」（前の値を残さない）
        assert (f.n, f.fee, f.ts) == (n, None, None)


# ---------- 2. 急ぎの印 ----------

def relay(now, chain=B):
    names = ("base_public", "pub_base_0", "pub_base_1", "base_flashblocks")
    r = rr.Router([rr.Provider(n, [chain], "http://x/" + n, 9 if n == "base_public" else 30 if n == "base_flashblocks" else 4, 6 * 10 ** 7, ["live"] if n == "base_flashblocks" else ["live", "paper"],
                               pending=n == "base_flashblocks", spare=n == "base_public") for n in names], 0.2, 0.3, 2, clock=lambda: now[0])
    r.live_real[chain] = r.live_seen[chain] = 1e9
    return r


def spread(r, now, n, hot=False, lane=rr.UNIT_LANE, chain=B):
    """1 秒のうちに n 回読む。→ {口: 回数}（空いた口が無ければ None）"""
    out = {}
    r.hot_now.on = hot
    for _ in range(n):
        p = r.pick(lane, chain, "eth_call", (), fast=True)
        out[p and p.name] = out.get(p and p.name, 0) + 1
        if p:
            p.window.append(now[0])
    return out


def test_others_leave_the_freshest_door_and_two_places_while_somebody_is_in_a_hurry():
    now = [1000.0]
    before = spread(relay(now), now, 60)
    assert before["base_public"] == 7 and before["pub_base_0"] == before["pub_base_1"] == 4 and before["base_flashblocks"] == 26      # 印が来ていない間は、前と同じ配り方
    r = relay(now)
    r.hot_seen[B] = now[0] - rr.HOT_SEC + 0.1
    got = spread(r, now, 60)
    assert got == {"base_flashblocks": 26, "pub_base_0": 2, "pub_base_1": 2, "base_public": 3, None: 27}      # いちばん新しい口は、ほかに空きが無くなってから、3 割まで
    assert spread(r, now, 4, hot=True) == {"base_public": 4}          # 急ぎの読み取りは、残してある新しい口へ
    assert r.pick("live", B, "eth_call", ()).name == "base_public"    # 送る直前の確かめの分も残っている（急ぎの読み取りも、本番の列の 3 割は使わない）
    now[0] += 1.2
    r.hot_seen[B] = now[0]
    assert "base_public" not in spread(r, now, 30)                    # ほかに空きがある間は、使わない
    now[0] += 1.2
    assert spread(r, now, 9, hot=True)["base_public"] == 7
    now[0] += rr.HOT_SEC
    assert spread(r, now, 60) == before                               # 印が来なくなれば、元に戻る


def test_the_hurry_changes_nothing_elsewhere():
    now = [1000.0]
    for chain, lane in ((B, "paper"), (B, "live"), ("optimism", rr.UNIT_LANE)):
        a, b = relay(now, chain), relay(now, chain)
        b.hot_seen[chain] = now[0]
        assert spread(a, now, 40, lane=lane, chain=chain) == spread(b, now, 40, lane=lane, chain=chain), (chain, lane)


def test_the_mark_arrives_through_the_split_relay(monkeypatch):
    """入口 → 係の 2 段（本番の形）を、本物の HTTP で通す。印は、本番に出ている単位の列の、Base の読み取りだけで効く。知らせの料金も、そのまま届く。"""
    seen = []

    class Fake(A.SH.FakeRouter):
        clock = staticmethod(time.time)

        def __init__(self, tag):
            super().__init__(tag)
            self.hot_seen, self.hot_now = {}, threading.local()

        def call(self, lane, chain, method, params, send, **kw):
            seen.append((lane, chain, bool(getattr(self.hot_now, "on", None)), chain in self.hot_seen))
            return {"jsonrpc": "2.0", "result": self.tag}
    port, f = A.SH.free_port(2), pf.Heads(B, "wss://a")
    f.on_message(head_msg(77))
    order = iter([Fake("w1"), Fake("p")])
    monkeypatch.setattr(rr, "build_router", lambda cfg, mine=None: next(order))
    monkeypatch.setattr(rr, "start_feeds", lambda cfg: {B: f})
    monkeypatch.setattr(rr, "start_cpu_sampler", lambda: None)
    monkeypatch.setattr(rr, "deployed_units", lambda now=None: frozenset({"placed"}))
    monkeypatch.setattr(rr.Shards, "_spawn", lambda self, i: type("Proc", (), {"pid": 1, "poll": lambda s: None})())
    cfg = {"rpc": {"listen": f"127.0.0.1:{port}", "relay_workers": 1, "relay_pin": {B: 1, "optimism": 1}, "research_max_rps": 0}}
    monkeypatch.setenv("QD_RELAY_SHARD", "1/1")
    monkeypatch.setenv("QD_RELAY_SHARD_PORT", str(port + 1))
    threading.Thread(target=rr.serve, args=(cfg,), daemon=True).start()
    assert A.SH.wait_for(lambda: A.requests.get(f"http://127.0.0.1:{port + 1}/ping", timeout=1).status_code == 200)
    monkeypatch.delenv("QD_RELAY_SHARD")
    monkeypatch.delenv("QD_RELAY_SHARD_PORT")
    threading.Thread(target=rr.serve, args=(cfg,), daemon=True).start()
    assert A.SH.wait_for(lambda: A.requests.get(f"http://127.0.0.1:{port}/", timeout=2).json()["shards"]["1"]["ready"])
    for who, lane, chain, mark in (("placed", "paper", B, None), ("other", "paper", B, "1"), ("placed", "paper", "optimism", "1"), ("placed", "paper", B, "1"), ("placed", "paper", B, None)):
        r = A.SH.post(port, f"/{lane}/{chain}", {"id": 1, "method": "eth_call", "params": []}, {"X-QD-Caller": who, "X-QD-Fresh": "1", **({"X-QD-Hot": mark} if mark else {})})
        assert r["result"] == "w1"
    assert seen == [("unit", B, False, False), ("paper", B, False, False), ("unit", "optimism", False, False), ("unit", B, True, True), ("unit", B, False, True)]
    r = A.SH.post(port, "/live/base", {"id": 1, "method": "qd_newHead", "params": [0, 0]}, {})["result"]
    assert (r["n"], r["fee"], r["ts"]) == (77, 5_000_000, 0x6955b0a0)


@pytest.mark.parametrize("raw", [False, True])
def test_a_failed_trial_from_an_old_state_waits_for_the_others(raw):
    """eth_simulateV1 の「中で取り消し」は、ほかの口の成功を待ってから返す（古い状態の口が先に答えただけかもしれない）。全部が取り消しなら、それを返す。"""
    body = lambda ok: {"jsonrpc": "2.0", "id": 1, "result": [{"calls": [{"status": "0x1" if ok else "0x0", "logs": []}]}]}  # noqa: E731
    shape = lambda ok: {"_raw": json.dumps(body(ok)).encode()} if raw else body(ok)  # noqa: E731
    for oks, want in ((("old", False, 0.0), ("new", True, 0.08)), True), ((("old", False, 0.0), ("new", False, 0.02)), False):
        r = rr.Router([rr.Provider(n, [B], "http://x/" + n, 10, 10 ** 8, ["live"]) for n, _, _ in oks], 0.2, 0.3, 2)
        ans = {n: (ok, s) for n, ok, s in oks}

        def send(p, payload):
            time.sleep(ans[p.name][1])
            return shape(ans[p.name][0]), 1.0
        res = r.race("live", B, "eth_simulateV1", [{}, "latest"], send)
        assert rr.sim_failed(res) is not want
    assert not rr.sim_failed({"result": None}) and not rr.sim_failed({"error": {"code": 3}})


@pytest.mark.parametrize("chain", [B, "optimism"])
def test_the_wait_after_a_failed_trial_has_an_end(chain):
    """「中で取り消し」の後に待つのは SIM_WAIT 秒まで（固まった口を待ち続けない）。表に無いチェーンは、前と同じく最初の答えをすぐ返す。"""
    r = rr.Router([rr.Provider(n, [chain], "http://x/" + n, 10, 10 ** 8, ["live"]) for n in ("old", "stuck")], 0.2, 0.3, 2)
    free = threading.Event()

    def send(p, payload):
        if p.name == "stuck":
            free.wait(5)
        return {"jsonrpc": "2.0", "id": 1, "result": [{"calls": [{"status": "0x0", "logs": []}]}]}, 1.0
    t = time.monotonic()
    res, took = r.race("live", chain, "eth_simulateV1", [{}, "latest"], send), time.monotonic() - t
    free.set()
    assert rr.sim_failed(res) and ((0.25 < took < 1.5) if chain in rr.SIM_WAIT else took < 0.2), took


# ---------- 3. 送る係 ----------

@pytest.fixture()
def m(tmp_path, monkeypatch):
    mod = T.load(tmp_path, monkeypatch) if hasattr(T, "load") else __import__("live.ai_live", fromlist=["x"])
    for k in ("_HOT", "_SENT", "_TIP"):
        monkeypatch.setattr(mod, k, {})
    return mod


def wire(m, monkeypatch, head=None, base=9_000_000):
    asked = []

    def rpc(chain, method, params, timeout=15):
        asked.append(method)
        if method == "qd_newHead":
            if isinstance(head, Exception) or head is None:
                raise head or RuntimeError("no pending feed")
            return {**head, "now": time.time()}
        return {"eth_getBlockByNumber": {"baseFeePerGas": hex(base)}, "eth_maxPriorityFeePerGas": hex(1_000_000), "eth_getBalance": hex(5 * E18), "eth_getTransactionCount": "0x7"}[method]
    monkeypatch.setattr(m, "rpc", rpc)
    return asked


def test_the_fee_comes_from_the_head_only_on_base_and_only_when_it_is_new(m, monkeypatch):
    lim = {"max_gas_gwei": {"base": 2, "optimism": 2}}
    want = lambda b: (b * 2 + 1_000_000, 1_000_000, 2 * 10 ** 9)  # noqa: E731  上限の数え方は変わらない
    asked = wire(m, monkeypatch, {"n": 5, "t": time.time() - 0.2, "fee": 5_000_000, "ts": int(time.time())})
    assert m.fees(B, lim) == want(5_000_000) and "eth_getBlockByNumber" not in asked
    assert m.fees("optimism", lim) == want(9_000_000) and "qd_newHead" not in asked[asked.index("eth_getBlockByNumber"):]
    now = {"ts": int(time.time())}
    for bad in (None, RuntimeError("x"), {"n": 5, "t": time.time() - 1.1, "fee": 5_000_000, **now}, {"n": 5, "t": time.time(), "fee": None, "ts": None}, {"n": 5, "t": time.time() + 5, "fee": 5_000_000, **now}, {"n": 5},
                {"n": 5, "t": time.time(), "fee": 5_000_000, "ts": int(time.time()) - 5}):      # 最後：遅れて届いた、古いブロックの知らせ
        asked = wire(m, monkeypatch, bad)
        assert m.fees(B, lim) == want(9_000_000) and "eth_getBlockByNumber" in asked, bad      # 知らせが無い・古い・料金が無い・時計が合わない：今までどおり聞く
    monkeypatch.setattr(m, "HEAD_FEE", frozenset())
    asked = wire(m, monkeypatch, {"n": 5, "t": time.time(), "fee": 5_000_000, "ts": int(time.time())})
    assert m.fees(B, lim) == want(9_000_000) and "qd_newHead" not in asked


def test_the_purse_is_read_again_after_a_send_or_when_the_note_is_old(m, monkeypatch):
    lim = {"max_gas_gwei": {"base": 2}}
    asked = wire(m, monkeypatch, {"n": 5, "t": time.time(), "fee": 5_000_000, "ts": int(time.time())})
    assert int(m.balance(B), 16) == 5 * E18 and asked == ["eth_getBalance"]      # 控えが無い
    m.warm_hot(B, lim)
    del asked[:]
    assert int(m.balance(B), 16) == 5 * E18 and asked == []                       # 裏で読んだばかり
    assert int(m.balance("optimism"), 16) == 5 * E18 and asked == ["eth_getBalance"]
    for change in ({"at": time.time() - 4.1}, {"at": time.time() + 9}):
        with monkeypatch.context() as mp:
            mp.setitem(m._HOT, B, {**m._HOT[B], **change})
            del asked[:]
            m.balance(B)
            assert asked == ["eth_getBalance"], change
    m.nonce_note(B, 7)                                                            # ほかの道（直前から送る・時刻に合わせる）で送った時も、ここを通る
    del asked[:]
    m.balance(B)
    assert asked == ["eth_getBalance"]
    m._SENT[B] -= m.BAL_QUIET + 0.1
    del asked[:]
    m.balance(B)
    assert asked == [] and m.BAL_QUIET >= 2 * m.BAL_FRESH                         # 送る前に読み始めた残高は、使えるようになる前に古くなる


def test_a_send_marks_the_time_even_when_nobody_answers(m, monkeypatch):
    class Signer:
        def sign_digest(self, d):
            return 0, 1, 1
    m._HOT[B] = {"t": time.time(), "at": time.time(), "bal": 1, "fee": (1, 1, 1), "nonce": "0x7"}

    def rpc(chain, method, params, timeout=15):
        if method == "eth_sendRawTransaction":
            raise TimeoutError("timed out")
        return {"eth_getTransactionCount": "0x7", "eth_chainId": "0x2105", "eth_getBalance": hex(3)}[method]
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m, "burst_quiet", lambda *a: False)
    try:
        m.send_tx(B, Signer(), "0x" + "11" * 20, "0x12345678", 100_000, 10, 1)
    except Exception:  # noqa: BLE001
        pass
    assert time.time() - m._SENT[B] < 5 and m.balance(B) == "0x3"


def test_the_trials_the_estimate_and_the_number_are_always_asked(m, monkeypatch):
    """省いたのは、基本料金と残高だけ。試算（eth_call・simulateV1）・ガスの見積もり・番号は、毎回聞く。"""
    asked = wire(m, monkeypatch, {"n": 5, "t": time.time(), "fee": 5_000_000, "ts": int(time.time())})
    real = m.rpc
    monkeypatch.setattr(m, "rpc", lambda c, meth, p, timeout=15: real(c, meth, p, timeout) if meth in ("qd_newHead", "eth_getTransactionCount", "eth_maxPriorityFeePerGas", "eth_getBalance", "eth_getBlockByNumber")
                        else asked.append(meth) or "0x5208")
    monkeypatch.setattr(m, "native_usd", lambda c: 1650.0)
    m.warm_hot(B, {"max_gas_gwei": {"base": 2}})
    del asked[:]
    for f in m.ask_all(B, "0x" + "11" * 20, "0x12345678", {"max_gas_gwei": {"base": 2}}, {}):
        try:
            f.result(5)
        except Exception:  # noqa: BLE001
            pass
    assert sorted(x for x in asked if x.startswith("eth_")) == ["eth_call", "eth_estimateGas", "eth_getTransactionCount", "eth_simulateV1"] and asked.count("qd_newHead") == 1


# ---------- 4. 単位 ----------

def raw(price):
    """WETH 1 枚が price USDC の時の、√値段（WETH の番地の方が小さい）。"""
    return int((price * 1e6 / 1e18) ** 0.5 * 2 ** 96)


class World:
    """にせの Base：Comet が 1 つ（WETH を 1,425 ドルで売る）、売り場が 1 つ。0.2 秒ごとではなく、テストが tick() するとブロックが進む。"""

    def __init__(self, mp, shake=True, alert=False, crash=False, placed=True, stock=0):
        self.lock, self.cv, self.asked, self.marks = threading.Lock(), threading.Condition(), [], []
        self.head, self.at, self.stock, self.price, self.value, self.behind, self.no_heads, self.closed = 1000, time.time(), stock, 1400.0, 500.0, [], False, False
        self.big_fails = 0      # 在庫と売り場を一緒に読む大きい読み取りを、あと何回失敗させるか
        for k in u.OWN:
            mp.setattr(u, k, {})
        mp.setattr(u, "rpc", self.rpc)
        mp.setattr(u, "CHAINS", {B: {**u.CHAINS[B], "comets": (COMET,)}})
        mp.setattr(u, "LOOP_SEC", 0.5)
        mp.setattr(u, "TRY", {**copy.deepcopy({k: v for k, v in u.TRY.items() if k != "job"}), "job": None})
        mp.setattr(u, "warm", lambda *a: (1, 1))
        mp.setattr(u, "practice_tick", lambda *a: None)
        mp.setattr(u, "NET", {(B, *p): (time.time(), [(POOL, 0, 500)] if set(p) == {WETH, USDC} else []) for p in u.pairs_of(B, WETH, USDC)})
        mp.setattr(u, "RUNNER_CTX", {"alert": alert, "crash": crash, "heads": {B: 1000} if placed else {}}, raising=False)
        if shake:
            u.SEEN[B] = [(time.time() - 100, 1480.0)]      # 100 秒前は 1,480 ドル、いまは 1,500 ドル：自分が読んだ値段が動いている

    def state(self):
        return {"market": {B: {"t": time.time(), "comets": {COMET: {"base": USDC, "scale": 10 ** 6, "assets": {WETH: {"feed": FEED, "scale": E18}}}}}}}

    def tick(self, n=1, **change):
        with self.cv:
            for k, v in change.items():
                setattr(self, k, v)
            self.head, self.at = self.head + n, time.time()
            self.cv.notify_all()

    def rpc(self, chain, method, params, timeout=5):
        with self.lock:
            self.asked.append((time.time(), method, copy.deepcopy(params)))
            self.marks.append(max(u.HOT.get(chain, 0), u.TRY["hot"]) > u.clock())
        if method == "qd_newHead":
            if self.no_heads:
                raise u.RpcError({"code": -32601, "message": "no pending feed for base"})
            with self.cv:
                self.cv.wait_for(lambda: self.head != params[0] or self.closed, params[1] / 1000)
                return {"n": self.head, "t": self.at, "now": time.time(), "fee": 5_000_000, "ts": int(self.at)}
        if method == "eth_call":
            if self.big_fails and u.S_STOCK.hex() in params[0]["data"] and u.S_LIQ.hex() in params[0]["data"]:
                self.big_fails -= 1
                raise u.RpcError({"code": -32000, "message": "out of gas"})
            return "0x" + self.answer(params[0]["to"].lower(), bytes.fromhex(params[0]["data"][2:]), self.behind.pop(0) if self.behind else 0).hex()
        return {"eth_gasPrice": hex(6 * 10 ** 6), "eth_getBlockByNumber": {"baseFeePerGas": hex(5 * 10 ** 6)}, "eth_maxPriorityFeePerGas": hex(10 ** 6), "eth_getBalance": hex(6 * 10 ** 15), "eth_estimateGas": hex(900_000)}[method]

    def answer(self, to, d, late):
        s = d[:4]
        if s == u.S_TRY:
            return encode(["(bool,bytes)[]"], [[(t.lower() != u.DRY_ADDR, self.answer(t.lower(), x, late)) for t, x in decode(["bool", "(address,bytes)[]"], d[4:])[1]]])
        if to == u.DRY_ADDR:
            return u.S_NEP + P.pad(int(self.value * 1e6), 2 ** 255, 700_000)
        if s == u.S_QUOTE:
            return P.pad(int.from_bytes(d[36:68], "big") * E18 // (1425 * 10 ** 6))
        if s == u.S_BALANCE:
            return P.pad(5000 * E18 if to == WETH else 7 * 10 ** 12)
        return {u.S_STOCK: P.pad(self.stock), u.S_PRICE: P.pad(1500 * 10 ** 8), u.S_BLOCK: P.pad(self.head - late), u.S_NOW[0]: P.pad(raw(self.price), 0, 0, 0, 0, 0, 1),
                u.S_LIQ: P.pad(2 * 10 ** 17)}.get(s, P.pad(0))

    def kinds(self, since=0):
        """読み取りの種類の並び：look（在庫だけ）・both（在庫と売り場を一緒に）・pools・try・ほかはメソッドの名前"""
        out = []
        for _, m_, p in self.asked[since:]:
            d = p[0]["data"] if m_ == "eth_call" else ""
            st, pl = u.S_STOCK.hex() in d, u.S_LIQ.hex() in d
            out.append(m_ if not d else "try" if u.DRY_ADDR[2:].lower() in d.lower() else "both" if st and pl else "look" if st else "pools" if pl else "call")
        return out


@pytest.fixture()
def world(monkeypatch):
    made = []

    def make(**k):
        made.append(World(monkeypatch, **k))
        return made[-1]
    yield make
    for w in made:
        with w.cv:
            w.closed = True
            w.cv.notify_all()
    for f in [*u.JOBS.values(), *(f["job"] for f in u.FEED.values() if f["job"]), *(j for _, j in u.FEE_JOB.values())]:
        try:
            f.result(3)
        except Exception:  # noqa: BLE001
            pass


def run(st, n=1):
    out = [u.step(st) for _ in range(n)]
    json.dumps(out[-1]), json.dumps(st)
    return out[-1]


def settle(*jobs):
    """前の回が残した見張りの仕事（と、渡した仕事）が終わるまで待つ。"""
    for f in [*u.JOBS.values(), *jobs]:
        f.result(3)


def pump(w, sec=0.05):
    """裏でブロックを進め続ける。"""
    stop = threading.Event()

    def go():
        while not stop.wait(sec):
            w.tick()
    threading.Thread(target=go, daemon=True).start()
    return stop


def test_quiet_base_is_watched_as_before(world):
    w = world(shake=False)
    st = w.state()
    run(st, 2)
    assert set(w.kinds()) == {"look"} and not any(w.marks) and u.HOT == {} and u.LOOK[B] == (0.5, 3.0)      # 知らせも頼まず、印も付けない


def test_only_our_own_prices_or_a_crash_make_it_hurry(world):
    """runner の警報は、ほかの単位に機会が出ただけの時も 10 分続く。その時は、前と同じ「警報の間」の間隔で見るだけ（知らせごとに見て、ほかの単位の読み取りを後回しにしない）。"""
    for k, hurry in (({"shake": False, "alert": True}, False), ({"shake": False, "crash": True}, True), ({}, True)):
        w = world(**k)
        st = w.state()
        run(st, 2)
        assert (u.HOT.get(B, 0) > time.time()) == hurry and ("qd_newHead" in w.kinds()) == hurry and any(w.marks) == hurry, k
        with w.cv:
            w.closed = True
            w.cv.notify_all()


def test_every_new_block_is_looked_at_once_with_the_pools(world):
    w = world(stock=300 * E18)
    st = w.state()
    stop = pump(w, 0.06)
    try:
        run(st, 2)
    finally:
        stop.set()
    ks = w.kinds()
    assert ks.count("both") >= 8 and ks.count("look") <= 3 and ks.count("pools") <= 2 and "try" not in ks      # pools：初めて見た時と、知らせの前の 1 回だけ
    heads = u.FEED[B]
    assert heads["wakes"] >= 8 and heads["last"][-1]["tries"] == 1 and heads["last"][-1]["read"] and heads["last"][-1]["look_ms"] < 60
    assert w.marks[-1] and u.HOT[B] > time.time()
    held = sum(u.S_BALANCE.hex() in p[0]["data"] and u.S_STOCK.hex() in p[0]["data"] for _, m_, p in w.asked if m_ == "eth_call")
    assert held == 1                                                  # 売り場が持っている額は、10 秒に 1 回だけ読む


def test_without_a_big_stock_the_look_stays_small(world):
    """売り物が無い（小さい）間は、知らせごとに在庫だけを読む。売り場まで毎回読むと、1 回 61 KB を外へ送る。大きい在庫が出たら、その回は売り場を別に読み、次の知らせから一緒に読む。"""
    w = world()
    st = w.state()
    stop = pump(w, 0.06)
    try:
        run(st, 2)
        assert set(w.kinds()) <= {"look", "qd_newHead", "eth_gasPrice", "eth_getBlockByNumber", "eth_maxPriorityFeePerGas", "eth_getBalance", "call"} and w.kinds().count("look") >= 8 and u.HAVE[B] == set()
        n, w.stock = len(w.asked), 300 * E18
        run(st)
        ks = [k for k in w.kinds(n) if k in ("look", "pools", "both")]
        assert "pools" in ks and "both" in ks and ks.index("pools") < ks.index("both") and u.HAVE[B] == {f"{COMET}|{WETH}"}
        w.stock = E18 // 100                                          # 14 ドル分：小さい在庫の売り場は、毎回は読まない
        run(st)
        n = len(w.asked)
        run(st)
        assert "both" not in w.kinds(n) and u.HAVE[B] == set()
    finally:
        stop.set()


def test_the_offer_is_two_round_trips_after_the_block(world):
    """在庫があって、売り場の値段が割引の値段まで戻ったブロック：1 往復で気づき、もう 1 往復の試算で依頼。費用は、裏で読んである。"""
    w = world(stock=300 * E18)
    st = w.state()
    stop = pump(w, 0.12)
    try:
        run(st, 2)
        assert "try" not in w.kinds()                                 # 線の下（1,400 ドル）では、何ブロック見ても試さない
        shot = []
        threading.Timer(0.1, lambda: (w.tick(price=1460.0), shot.append(w.at))).start()
        r = run(st)
        out = time.time()
    finally:
        stop.set()
    (it,), t = r["intents"], shot[0]
    n = next(i for i, (a, m_, p) in enumerate(w.asked) if m_ == "eth_call" and a >= t)
    assert [k for k in w.kinds(n) if k not in ("qd_newHead", "both")] == ["try"] and it["chain"] == B and it["data"].startswith("0x" + u.S_SWEEP.hex())
    assert w.asked[n][0] - t < 0.05 and out - t < 0.25
    lots, need, min_gas, fill = decode(u.SWEEP_T, bytes.fromhex(it["data"][10:]))
    assert [x[1] for x in lots] == [WETH] and 0 < need < 500 * 10 ** 6 and r["candidates"][-1]["net_usd"] > 400


def test_a_trial_that_lost_money_is_repeated_only_when_the_hope_grows(world):
    w = world()
    st = w.state()
    w.stock, w.price, w.value = 300 * E18, 1440.0, 0.0
    stop = pump(w, 0.05)
    try:
        run(st)
        k = f"{B}|{COMET}|{WETH}"
        one = w.kinds().count("try")
        assert one >= 1 and st["dull"][k]["est"] > 100
        st["dull"][k] = {**st["dull"][k], "next": time.time() + 60}
        n = len(w.asked)
        run(st)
        assert w.kinds(n).count("both") >= 5 and w.kinds(n).count("try") == 0      # 同じ見込みのままなら、休みの間は試さない
        w.price = 1441.0                                                            # 見込みが 1 割より増えた
        n = len(w.asked)
        run(st)
        assert w.kinds(n).count("try") >= 1
        st["dull"][k] = {**st["dull"][k], "next": time.time() + 60}
        w.price, n = 1400.0, len(w.asked)
        run(st)
        assert w.kinds(n).count("try") == 0 and st["dull"][k]["est"] == 0.0
        w.price, w.value = 1440.0, 300.0                                            # いったん消えて、また出た：すぐ試す
        assert run(st)["intents"]
    finally:
        stop.set()


def wake_up(w, **change):
    """前の回の仕事が全部終わってから 1 ブロック進め、知らせが届くのを待つ（次の回は、必ず知らせで起きる）。"""
    settle()
    w.tick(**change)
    settle(u.FEED[B]["job"])


def test_an_answer_from_before_the_block_is_asked_again(world):
    w = world(stock=300 * E18)
    st = w.state()
    run(st)
    wake_up(w, price=1460.0, behind=[1, 1, 0, 1, 0])                  # 見る 2 回と、試す 1 回が、1 つ前のブロックの答え
    n = len(w.asked)
    r = run(st)
    ks = [k for k in w.kinds(n) if k in ("look", "pools", "both", "try")]
    assert r["intents"] and ks[:5] == ["both", "both", "both", "try", "try"], ks


def test_trials_that_only_see_an_old_state_are_not_a_no(world):
    """どの口も 1 つ前のブロックで答え続けた時は「黒字でない」とは言えない：休ませず、次の知らせでまた試す。"""
    w = world(stock=300 * E18)
    st = w.state()
    run(st)
    wake_up(w, price=1460.0, behind=[0] + [1] * (u.AT_TRIES + 1))
    n, k = len(w.asked), f"{B}|{COMET}|{WETH}"
    rest = copy.deepcopy(st["dull"].get(k))
    r = run(st)
    assert w.kinds(n).count("try") >= u.AT_TRIES + 1 and r["fail_kind"].get("rpc_lag") and st["dull"].get(k) == rest and not r["fail_kind"].get("sim_negative")
    if not r.get("intents"):                                          # 同じ回のうちに見直して出すこともある
        w.tick()
        settle(*(f for f in [u.FEED[B]["job"]] if f))
        assert run(st).get("intents")


def test_a_failed_second_look_does_not_throw_away_the_first(monkeypatch):
    got = []

    def read(*a, **k):
        r = got.pop(0)
        if isinstance(r, Exception):
            raise r
        return r
    monkeypatch.setattr(u, "read_stock", read)
    monkeypatch.setattr(u, "WAKE", {})
    w = lambda left: {"n": 10, "t": time.time(), "left": left, "until": time.time() + 1, "fee": 1}  # noqa: E731
    got[:], one = [(9, "a"), RuntimeError("x"), (10, "b")], w(3)
    assert u.look_stock(B, {}, one, {}) == (10, "b") and one["read"] and one["tries"] == 3      # 途中の 1 回の失敗では、見直しをやめない
    got[:], one = [(9, "a"), RuntimeError("x"), (10, "b")], w(2)
    assert u.look_stock(B, {}, one, {}) == (9, "a") and not one["read"] and len(got) == 1       # 回数を使い切ったら、読めた分で進む
    got[:] = [RuntimeError("x"), (10, "b")]
    with pytest.raises(RuntimeError):                                 # 1 回目から読めない時は、今までどおり失敗
        u.look_stock(B, {}, w(3), {})


def test_when_the_big_read_fails_the_stock_is_still_seen(world):
    """在庫と売り場を一緒に読む大きい読み取りだけが失敗し続けても、在庫は見え、依頼も出る。続けて失敗する間は 1・2・4…30 秒と空けて試し、読めたら元に戻る。"""
    w = world(stock=300 * E18)
    st = w.state()
    run(st)
    wake_up(w, price=1460.0, big_fails=99)
    n = len(w.asked)
    r = run(st)
    ks = [k for k in w.kinds(n) if k in ("look", "pools", "both", "try")]
    assert r["intents"] and ks[:4] == ["both", "look", "pools", "try"] and u.WIDE[B][0] == 1 and B not in st["rest"], ks
    w.price, stop = 1400.0, pump(w, 0.05)
    try:
        n = len(w.asked)
        run(st)
        assert w.kinds(n).count("both") <= 1 and w.kinds(n).count("look") >= 4      # 休む間は、在庫だけ
        u.WIDE[B] = (7, time.time() - 1)
        run(st)
        assert u.WIDE[B][0] == 8 and 25 < u.WIDE[B][1] - time.time() <= 30          # 空けるのは 30 秒まで
        w.big_fails, u.WIDE[B] = 0, (8, 0.0)
        n = len(w.asked)
        run(st)
        assert B not in u.WIDE and w.kinds(n).count("both") >= 4
    finally:
        stop.set()


def test_a_slow_failure_of_the_big_read_does_not_rest_the_chain(world, monkeypatch):
    w = world(stock=300 * E18)
    st = w.state()
    run(st)
    real = u.read_stock

    def slow(chain, m_, block="latest", pools=None):
        if pools:
            time.sleep(u.HEAD_SEC + 0.05)
            raise u.RpcError({"message": "timed out"})
        return real(chain, m_, block)
    monkeypatch.setattr(u, "SLOW_SEC", 0.3)
    wake_up(w)
    monkeypatch.setattr(u, "read_stock", slow)
    n = len(w.asked)
    run(st, 2)
    assert u.WIDE[B][0] == 1 and not st["rest"].get(B) and "look" in w.kinds(n)      # 待たせたのは大きい読み取りだけ：30 秒の休みに入らず、次は在庫だけで見る


@pytest.mark.parametrize("back", [0, 5])
def test_a_number_that_went_back_is_not_asked_in_a_tight_loop(world, back):
    """中継の入れ直しで番号が 0 に戻った時・変に大きい番号が 1 回来た後：待たずに聞き続けず、次のブロックで起きる。"""
    w = world(stock=300 * E18)
    st = w.state()
    run(st)
    settle()
    if back:
        w.tick(n=10 ** 9)                                             # 変に大きい番号
        run(st)
        w.tick(n=-10 ** 9)
    else:
        w.tick(n=-w.head)                                             # つなぎ直したばかりで、まだ知らせが来ていない
    n = len(w.asked)
    run(st, 2)
    assert w.kinds(n).count("qd_newHead") <= 4
    wakes = u.FEED[B]["wakes"]
    w.tick(n=2000)
    run(st)
    assert u.FEED[B]["wakes"] == wakes + 1 and u.FEED[B]["n"] == w.head


def lots_for(n, **k):
    return [{"key": f"0xc|0x{i}", "comet": "0xc", "asset": f"0x{i}", "usd": 1000.0 - i, "stock": 10, "head": 5, "fee": 7, **k} for i in range(n)]


def test_the_ninth_lot_is_counted_too(monkeypatch):
    """大きい 8 つに見込みが無ければ、残りも手元で計算する。それでも無ければ、売り場をまだ読んでいない在庫を、いつもどおり試す。"""
    tried, planned, good_ = [], [], {"0xc|0x8"}
    monkeypatch.setattr(u, "GAPS", {})

    def plan(chain, lots, block="latest"):
        planned.append(len(lots))
        return [({**x, "est": 50.0} if x["key"] in good_ else {**x, "est": 0.0}, [["道"]] if x["key"] in good_ else []) for x in lots]
    monkeypatch.setattr(u, "plan", plan)
    monkeypatch.setattr(u, "fee_soon", lambda c, base: (base, 1, 2, 3, 4))
    monkeypatch.setattr(u, "simulate", lambda chain, lots, *a, **k: tried.append(([x["key"] for x in lots], "plans" in k)) or ({}, None))
    st = lambda: {"episodes": {}, "stock": {B: {"b": 5}}}  # noqa: E731
    hot, cold = lots_for(12, shot={"p"}), [{**x, "key": x["key"] + "c"} for x in lots_for(5)]
    res = u.blank()
    u.try_lots(st(), B, time.time(), res, hot + cold, 1500.0, True, True)
    assert tried == [(["0xc|0x8"], True)] and planned == [8, 4] and res["left"] == 5          # 5 つは、売り場をまだ読んでいない分（すぐ続けて見る）
    good_.clear()
    del tried[:], planned[:]
    res = u.blank()
    u.try_lots(st(), B, time.time(), res, hot + cold, 1500.0, True, True)
    assert tried == [([x["key"] for x in cold[:u.MAX_LOTS]], False)] and planned == [8, 4] and res["left"] == 5 - u.MAX_LOTS
    good_.add("0xc|0x2")
    del tried[:], planned[:]
    u.try_lots(st(), B, time.time(), u.blank(), hot, 1500.0, True, True)
    assert tried == [(["0xc|0x2"], True)] and planned == [8]                                  # 大きい方に見込みがあれば、残りの計算は待たない


def test_the_unit_loads_when_both_fast_ways_are_off(tmp_path):
    import importlib.util
    s = Path(u.__file__).read_text(encoding="utf-8")
    for a in ('FEED_ON = frozenset({"arbitrum"})', 'HEAD_ON = frozenset({"base"})'):
        assert s.count("\n" + a) == 1
        s = s.replace("\n" + a, "\n" + a.split(" = ")[0] + " = frozenset()")
    (tmp_path / "unit.py").write_text(s, encoding="utf-8")
    sp = importlib.util.spec_from_file_location("off", tmp_path / "unit.py")
    m_ = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m_)
    assert m_.FEED_ON == m_.HEAD_ON == frozenset()


def test_without_heads_it_is_the_old_watch(world):
    w = world()
    w.no_heads, w.stock = True, 300 * E18
    st = w.state()
    run(st)
    w.price = 1460.0
    st["dull"] = {}
    r = run(st)
    assert r["intents"]
    assert {"look", "pools", "try"} <= set(w.kinds()) and "both" not in w.kinds() and u.FEED[B]["bad"] >= 1 and u.FEED[B]["off"] > time.time()


def test_nothing_is_marked_where_the_contract_is_not_placed(world):
    w = world(placed=False)
    w.stock = 300 * E18
    run(w.state(), 2)
    assert "qd_newHead" not in w.kinds() and not any(w.marks) and u.HOT == {}


def test_the_hurry_ends_when_the_stock_is_far_from_the_line(world):
    """警報が無い時：線の近く（2% まで）の大きい在庫だけ、知らせごとに見る。遠い・小さい在庫は、今までの間隔。"""
    for price, stock, hot in ((1400.0, 300 * E18, True), (1390.0, 300 * E18, False), (1400.0, E18 // 2, False)):
        w = world(shake=False)
        st = w.state()
        w.stock, w.price = stock, price
        run(st)
        u.HOT.pop(B, None)                                            # 1 回目は、まだ差が分からないので急ぐことがある
        u.NEXT.clear()
        st["dull"] = {}
        run(st)
        assert (u.HOT.get(B, 0) > time.time()) == hot, (price, stock, u.GAPS)
        gap = u.GAPS[f"{B}|{COMET}|{WETH}"]
        assert gap == pytest.approx(price * 0.9995 / 1425 - 1, abs=1e-4)
        with w.cv:
            w.closed = True
            w.cv.notify_all()


def test_known_and_unknown_pools(world):
    w = world()
    m_ = w.state()["market"][B]
    assert u.known_pools(B, m_) == {POOL: (WETH, USDC, 0, 500)} == u.pools_of(B, [{"asset": WETH, "base": USDC}])
    assert u.known_pools(B, m_, {f"{COMET}|{WETH}"}) == u.known_pools(B, m_) and u.known_pools(B, m_, {f"{COMET}|{USDC}"}) == {}      # 在庫のある資産の分だけ
    u.NET.clear()
    assert u.known_pools(B, m_) == {} and w.asked == []               # まだ調べていない売り場は、ここでは調べない
    w.stock = 300 * E18
    st = w.state()
    w.tick()
    run(st)
    assert "both" not in w.kinds()                                    # 売り場を知らない間は、今までの形


def test_the_hope_is_the_profit_of_the_best_set():
    """手元の見込み（est）は、いちばん良い組を売った時のもうけ。線の下では 0 で、差（gap）がマイナスの割合になる。"""
    now, ways, keep = {"0xp": (1.0, 1e6, 1e9, 1e9, 500)}, [[("0xp", 0, BB)]], 0.9995
    seen = []
    u.best_paths(now, ways, AA, 0.9, 1e12, 8, seen)
    gain = keep / 0.9 - 1
    assert seen == [pytest.approx(0.9 * gain ** 2 / (4 * keep * 1e-6), rel=1e-9), 0.0]
    for cost, want in ((1.0, -0.0005), (1.25, keep / 1.25 - 1)):
        seen = []
        assert u.best_paths(now, ways, AA, cost, 1e12, 8, seen) == [] and seen == [0.0, pytest.approx(want)]
    seen = []
    assert u.best_paths(now, [], AA, 0.9, 1e12, 8, seen) == [] and seen == [0.0, -1.0]


def test_the_cost_is_kept_warm_and_falls_back(world):
    w = world()
    assert u.fee_soon(B, 5) is None                                   # まだ何も無い：裏で読み始めるだけ
    u.FEE_JOB[B][1].result(3)
    v = u.fee_soon(B, 5_100_000)
    assert v[0] == 5_100_000 and v[1:] == u.FEES[B][1][1:] and v[3] == 6 * 10 ** 15
    assert u.fee_soon(B, None) is None                                # 知らせに料金が無い
    n = len(w.asked)
    u.FEES[B], u.FEE_JOB[B] = (time.time() - 6, u.FEES[B][1]), (time.time() - 6, u.FEE_JOB[B][1])
    assert u.fee_soon(B, 1)[0] == 1                                   # 5 秒を過ぎたら、いまの値を使いながら裏で読み直す
    u.FEE_JOB[B][1].result(3)
    assert len(w.asked) > n and time.time() - u.FEES[B][0] < 1
    u.FEES[B], u.FEE_JOB[B] = (time.time() - 16, u.FEES[B][1]), (time.time() - 16, u.FEE_JOB[B][1])
    assert u.fee_soon(B, 1) is None
    u.FEE_JOB[B][1].result(3)


def test_the_cost_that_cannot_be_read_is_not_asked_without_a_break(world, monkeypatch):
    world()
    n = []
    monkeypatch.setattr(u, "read_fee", lambda c: n.append(1) or 1 / 0)
    end = time.time() + 0.4
    while time.time() < end:
        assert u.fee_soon(B, 5) is None
        time.sleep(0.005)
    assert len(n) == 1
    u.FEE_JOB[B] = (time.time() - u.FEE_HOT[2] - 0.1, u.FEE_JOB[B][1])
    u.fee_soon(B, 5)
    with pytest.raises(ZeroDivisionError):
        u.FEE_JOB[B][1].result(3)
    assert len(n) == 2                                                # 1 秒空けて、また聞く


def test_a_late_head_wakes_but_its_fee_is_not_used(world):
    w = world(stock=300 * E18)
    st = w.state()
    run(st)
    settle()
    real = w.rpc
    late = lambda c, m_, p, timeout=5: {**real(c, m_, p, timeout), **({"ts": int(time.time()) - 9} if m_ == "qd_newHead" else {})} if m_ == "qd_newHead" else real(c, m_, p, timeout)  # noqa: E731
    u.rpc = late
    w.tick()
    settle(u.FEED[B]["job"])
    run(st)
    w.tick()
    settle(*(f for f in [u.FEED[B]["job"]] if f))
    run(st)
    assert u.FEED[B]["last"][-1]["fee"] is None and u.FEED[B]["wakes"] >= 2


def test_only_the_reads_of_base_in_a_hurry_carry_the_mark(monkeypatch):
    seen = []

    class Sess:
        def post(self, url, json=None, headers=None, timeout=None):  # noqa: A002
            seen.append((url.rsplit("/", 1)[1], json["method"], headers.get("X-QD-Hot"), headers.get("X-QD-Fast")))
            return type("R", (), {"json": lambda s: {"result": "0x1"}, "status_code": 200})()
    monkeypatch.setattr(u, "SESSION", Sess())
    monkeypatch.setattr(u, "HOT", {})
    ask = lambda: [u.rpc(c, m_, []) for c in (B, "arbitrum", "optimism") for m_ in ("eth_call", "eth_getBalance")]  # noqa: E731
    ask()
    assert [x[2] for x in seen] == [None] * 6
    u.HOT.update({c: time.time() + 5 for c in (B, "arbitrum", "optimism")})
    del seen[:]
    ask()
    assert [(c, m_) for c, m_, hot, _ in seen if hot] == [(B, "eth_call")] and [(c, m_) for c, m_, _, fast in seen if fast] == [("arbitrum", "eth_getBalance")]
    monkeypatch.setattr(u, "HEAD_ON", frozenset())
    del seen[:]
    ask()
    assert not any(hot for *_, hot, _ in seen)


def test_practice_measures_the_way_of_the_head(world, monkeypatch):
    """練習の 2 回目：その秒の最初のブロックの知らせから、依頼まで。急ぎの印は、その間だけ付く。本物の控えには触らない。"""
    w = world(alert=False)
    monkeypatch.setitem(u.PRACTICE, B, (COMET, WETH, 3, 200 * E18))
    monkeypatch.setattr(u, "LOOK", {B: (0.02, 3.0)})
    w.price, base_rpc = 1460.0, w.rpc
    key = P.slot_key(COMET, 3)

    def rpc(chain, method, params, timeout=5):
        if method == "eth_getStorageAt":
            return "0x%064x" % (5000 * E18)
        if method == "eth_call" and params[0]["data"].startswith("0x" + u.S_TIME.hex()):
            return "0x" + P.pad(int(time.time())).hex()
        over = params[2] if method == "eth_call" and len(params) > 2 else {}
        w.stock = int(over[WETH]["stateDiff"][key], 16) - 5000 * E18 if WETH in over else 0
        return base_rpc(chain, method, params, timeout)
    monkeypatch.setattr(u, "rpc", rpc)
    stop = pump(w, 0.1)
    try:
        out = u.practice_run(B, {"market": w.state()["market"]})
    finally:
        stop.set()
    assert "why" not in out and "feed_why" not in out and set(u.FEED_MS) <= set(out) and out["input"]["chain"] == B, out
    assert out["feed_all_ms"] == pytest.approx(out["feed_lag_ms"] + out["feed_look_ms"] + out["feed_plan_ms"], abs=3) and out["feed_tries"] >= 1
    assert w.kinds().count("both") >= 1 and u.TRY["hot"] == 0.0 and any(w.marks) and u.HOT == {} and u.WAKE == {} and u.FEES == {}
    assert u.PRACTICE.keys() == {"arbitrum", "optimism", B}


def test_the_way_back_is_one_line_each():
    """戻し方：HEAD_ON・HEAD_FEE・HOT_CHAINS を空に、BAL_FRESH を 0 にすると、それぞれ前の形。"""
    from live import ai_live, comet_wait
    assert u.HEAD_ON == ai_live.HEAD_FEE == rr.HOT_CHAINS == {B} and u.OWN[-10:] == ("HOT", "GAPS", "HAVE", "WIDE", "HELD", "SHOT", "FEE_JOB", "WAIT", "WAIT_SEEN", "WAIT_SCORE")
    assert u.WAIT_ON == set(comet_wait.WAITS.values()) == {B} and set(comet_wait.WAITS) == {u.NAME}      # 01-01 の予約：どちらかを空にすれば止まる
    text = (Path(__file__).resolve().parents[1] / "config" / "agentdesk.yaml").read_text(encoding="utf-8")
    assert "{chain: base, heads: true" in text                        # 知らせは、もう中継にある


# ---------- 5. 観測の読み取り ----------

def test_the_observer_gets_one_wide_log_read_every_two_seconds():
    """見張りが空きを待ち続けていても、Base の観測のログは 2 秒に 1 本だけ、いちばん新しい口を使える。ほかの読み取り・ほかのチェーン・1 秒の枠がいっぱいの時は、前と同じく後回し。"""
    ask = lambda r, chain=B, method="eth_getLogs", lane="research": (r.pick(lane, chain, method, (), span=45_000) or type("N", (), {"name": None})).name  # noqa: E731
    for chain, want in ((B, "base_public"), ("optimism", None)):
        now = [1000.0]
        r = relay(now, chain)
        for p in r.providers:
            p.lanes = ["live", "paper", "research"]
            p.log_range[chain] = 0 if p.spare else 2000
            if p.spare:
                p.log_range.pop(chain)
        r.unit_waiting[chain] = 3
        assert ask(r, chain, "eth_call") is None
        assert [ask(r, chain) for _ in range(3)] == [want, None, None]
        now[0] += 1.9
        assert ask(r, chain) is None
        now[0] += 0.2
        assert ask(r, chain, lane="paper") is None and ask(r, chain) == want
        now[0] += 5
        spare = next(p for p in r.providers if p.spare)
        spare.window.extend([now[0]] * 9)
        assert ask(r, chain) is None                                  # 1 秒の枠（9 本）は超えない
        r.unit_waiting[chain] = 0
        now[0] += 5
        assert ask(r, chain) == "base_public"                         # 見張りが待っていなければ、どのチェーンも前と同じく使える


@pytest.mark.parametrize("bad, kind", [(TimeoutError(), "timeout"), (RuntimeError("503"), "server_error"), ({"jsonrpc": "2.0", "id": 1}, "bad_response"),
                                       ({"jsonrpc": "2.0", "id": 1, "error": {"code": 429, "message": "too many requests"}}, "rate_limited")])
def test_a_failed_log_read_of_the_observer_does_not_rest_the_freshest_door(bad, kind):
    """観測の重いログが 1 本失敗しても、休むのはその口のログの読み取りだけ。本番の見張りと送る直前の確かめは、同じ口を使い続ける。ほかの列・ほかのチェーンは前と同じ（口ごと休む）。"""
    logs = [{"address": "0x" + "1" * 40, "fromBlock": "0x1", "toBlock": hex(45_000)}]

    def send(p, body):
        if isinstance(bad, Exception):
            raise bad
        return bad, 1.0

    for chain, lane, whole in ((B, "research", False), (B, "paper", True), ("optimism", "research", True)):
        now = [1000.0]
        r = relay(now, chain)
        r.sleep, r.providers = lambda s: None, [p for p in r.providers if p.spare]
        door, = r.providers
        door.lanes = ["live", "paper", "research"]
        r.live_real[chain] = r.live_seen[chain] = -1e9
        assert r.call(lane, chain, "eth_getLogs", logs, send)["error"]["message"].startswith("no capacity") and door.errors[kind] == 1
        assert (door.cooldown_until > now[0]) is whole and ("eth_getLogs" in door.bad_methods) is not whole
        assert (r.pick("live", chain, "eth_call", ()) is None) is whole
        if not whole:                                        # ログの読み取りは、休みの後にまた使う
            assert r.pick("research", chain, "eth_getLogs", (), span=45_000) is None
            now[0] += rr.COOLDOWN[kind] + 1
            assert r.pick("research", chain, "eth_getLogs", (), span=45_000) is door
