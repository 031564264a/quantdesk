"""12-31：Arbitrum の割引買いを早くする 3 つの部分（notes/2026-12-31-1330-arb-fast-path.md）。ネットワークなし・送信なし。
1. 中継：公式の送信の口（今までの口に足すだけ。断る・答えない・遅い時も、今までの口の結果は変わらない。読み取りには使わない）
2. 中継：公式の配信の見張り（切れる・でたらめ・巨大な 1 通・同じ番号・番号の飛び。前からある問い合わせの答えは変わらない）
3. 単位：配信で引き取りが見えたらすぐ在庫を見る。配信が無ければ今までどおり
4. 単位：練習の標本は state に残り、ファイルが読み直されても続きから数える"""
import base64
import copy
import json
import random
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

import pytest
import requests
import yaml
from Crypto.Hash import keccak

import test_arb_practice_1231 as P
import test_relay_shards_1224 as SH
from quantdesk.agentdesk import pending_feed as pf
from quantdesk.agentdesk import rpc_relay as rr

ROOT = Path(__file__).resolve().parents[1]
C, COMET = "arbitrum", P.COMET
ABSORB = "0xc3cecfd2"
RAW = "0x02c0"
HASH = "0x" + keccak.new(digest_bits=256, data=bytes.fromhex("02c0")).hexdigest()
OLD = {"error": {"code": -32000, "message": "nonce too low: old door"}}


# ---------- 1. 公式の送信の口 ----------

def router(names=("arb_public", "arb_publicnode", "pub_arbitrum_1"), door=True, chain=C, **kw):
    r = rr.Router([rr.Provider(n, [chain], "http://x/" + n, 10, 10 ** 8, ["live", "paper"]) for n in names], 0.2, 0.3, 2, **kw)
    if door:
        r.send_doors = {chain: rr.Provider("seq_" + chain, [chain], "http://x/seq", 1000, 10 ** 9, ["live"])}
    return r


def sender(asked, seq=None, old=None):
    """seq・old：その口の答え（値）か、呼ぶ関数。"""
    def send(p, body, **k):
        asked.append((p.name, body["method"]))
        v = seq if p.name.startswith("seq_") else old
        v = v() if callable(v) else v
        if isinstance(v, Exception):
            raise v
        return copy.deepcopy(v), 1.0
    return send


def push(r, send, **kw):
    return r.call("live", C, "eth_sendRawTransaction", [RAW], send, **kw)


def settle(r):
    """裏で残っている送信が終わるまで待つ。"""
    time.sleep(0.05)


def test_the_official_door_gets_the_same_transaction_together_with_the_old_doors():
    r, asked = router(), []
    assert push(r, sender(asked, {"result": HASH}, {"result": HASH}))["result"] == HASH
    settle(r)
    assert sorted(asked) == sorted((n, "eth_sendRawTransaction") for n in ("seq_arbitrum", "arb_public", "arb_publicnode", "pub_arbitrum_1"))
    st = r.stats()["live_send"][C]
    assert st["by"]["seq_arbitrum"]["sent"] == st["by"]["seq_arbitrum"]["ok"] == 1 and st["by"]["arb_public"]["ok"] == 1
    assert st["official"]["name"] == "seq_arbitrum" and st["official"]["ready"] is True and st["live_providers"] == 3      # 本番の提供元の数え方は前と同じ


@pytest.mark.parametrize("seq", [{"error": {"code": -32000, "message": "refused by seq"}}, TimeoutError(), requests.ConnectionError("reset"), ValueError("bad json"),
                                 {"result": "0x" + "11" * 32}, {"result": None}, {"result": 5}, {}, [], None, "x", {"error": "text"}])
def test_whatever_the_official_door_says_the_old_doors_decide(seq):
    """公式の口が断る・落ちる・でたらめを答えても、今までの口が受け取れば成功のまま。番号の違う「成功」は信じない。"""
    r, asked = router(), []
    slow = lambda: (time.sleep(0.03), {"result": HASH})[1]  # noqa: E731  公式の口が先に答える
    assert push(r, sender(asked, seq, slow))["result"] == HASH
    settle(r)
    assert len(asked) == 4 and all(p.cooldown_until == 0 and not p.errors for p in r.providers)


def test_a_slow_official_door_does_not_hold_the_answer():
    r, asked, gate = router(), [], threading.Event()
    t = time.time()
    out = push(r, sender(asked, lambda: (gate.wait(3), {"result": HASH})[1], {"result": HASH}))
    took = time.time() - t
    gate.set()
    assert out["result"] == HASH and took < 0.5
    assert rr.send_timeout("live", r.send_doors[C]) == rr.LIVE_PUB_TIMEOUT <= 2.0      # 全部が断った時に、返事を待つ長さの上限


def test_when_all_refuse_the_words_are_those_of_the_old_doors():
    r = router()
    out = push(r, sender([], {"error": {"code": -32000, "message": "refused by seq"}}, lambda: (time.sleep(0.03), OLD)[1]))
    assert out["error"]["message"] == "nonce too low: old door" and "data" not in out["error"]
    known = push(router(), sender([], {"error": {"code": -32000, "message": "refused"}}, {"error": {"code": -32000, "message": "already known"}}))
    assert known["result"] == HASH


def test_silence_of_the_official_door_is_told_and_never_read_as_not_sent():
    """今までの口が「番号が古い」と断っても、公式の口に届いて先に入ったせいかもしれない。返事が無ければ、届いたかもしれないと伝える（送る係は no_answer を見て、入ったかを確かめに行く）。"""
    for e in (TimeoutError(), requests.ConnectionError("reset by peer"), requests.HTTPError("503")):
        assert push(router(), sender([], e, OLD))["error"]["data"] == "no_answer", e
    from urllib3.exceptions import MaxRetryError, NewConnectionError
    refused = requests.ConnectionError(MaxRetryError(None, "/", NewConnectionError(None, "refused")))
    refused.__context__ = NewConnectionError(None, "refused")
    out = push(router(), sender([], refused, OLD))      # つながらなかった＝取引は出ていない：今までの口の断りのまま
    assert out["error"]["message"] == "nonce too low: old door" and "data" not in out["error"]


def test_the_official_door_is_not_asked_twice(monkeypatch):
    """接続が切れた時、読み取りの口は 1 回だけ出し直すが、公式の送信の口には出し直さない（1 本目が届いていると、2 本目の断りを「送れなかった」と読み違える）。"""
    n = []

    class S:
        headers = {}

        def post(self, url, **k):
            n.append(url)
            raise requests.ConnectionError("reset")
    monkeypatch.setattr(rr, "_session", lambda: S())
    monkeypatch.setattr(requests, "post", S().post)
    r = router()
    with pytest.raises(requests.ConnectionError):
        rr.http_send(r.send_doors[C], {"jsonrpc": "2.0", "id": 1, "method": "eth_sendRawTransaction", "params": [RAW]})
    assert n == ["http://x/seq"]
    n.clear()
    with pytest.raises(requests.ConnectionError):
        rr.http_send(r.providers[0], {"jsonrpc": "2.0", "id": 1, "method": "eth_chainId", "params": []})
    assert len(n) == 3                                # 今までの口は前と同じ


def stuck_door(gate, tried, old):
    """gate が開くまで答えない公式の口と、old をすぐ答える今までの口。tried：公式の口へ本当に出ていった取引。"""
    def send(p, body, **k):
        if not p.name.startswith("seq_"):
            return copy.deepcopy(old), 1.0
        tried.append(body["params"][0])
        gate.wait(20)
        return {"error": {"code": -32000, "message": "late"}}, 1.0
    return send


def test_a_stuck_official_door_only_holds_its_own_small_pool(monkeypatch):
    """答え終わらない口（時間切れにもならない）でも、つかまるのは公式の口だけの置き場 4 本。今までの口への送信は 1 本も待たない。3 回で休む。置き場に入れなかった古い取引は、口が直っても後から出ない。"""
    monkeypatch.setattr(rr, "SEND_DOOR_SEC", 0.2)
    r, gate, tried = router(), threading.Event(), []
    send, took = stuck_door(gate, tried, {"result": "0xok"}), []
    for i in range(140):                              # 今までの口と並走の置き場（96 本）より多い
        t = time.time()
        assert r.call("live", C, "eth_sendRawTransaction", ["0x02%04x" % i], send)["result"] == "0xok"
        took.append(time.time() - t)
        time.sleep(0.004)
    door = r.send_doors[C]
    assert max(took) < 0.15 and rr.SEND_POOL._work_queue.qsize() == 0
    time.sleep(0.3)
    assert door.cooldown_until > 0 and len(tried) == rr.SEND_DOOR_JOBS["send"] == 4 and r.send_n[C]["ok"] == 140
    gate.set()
    time.sleep(0.3)
    assert len(tried) == 4                            # 捨てた分は出ていかない


def test_when_all_refuse_a_stuck_door_is_waited_for_only_so_long(monkeypatch):
    """今までの口が全部断り、公式の口が答え終わらない時：待つのは SEND_DOOR_SEC まで。出ていた取引は「届いたかもしれない」、置き場に入れず出ていない取引は、今までの口の断りのまま。"""
    assert rr.LIVE_PUB_TIMEOUT < rr.SEND_DOOR_SEC <= 2.5
    monkeypatch.setattr(rr, "SEND_DOOR_SEC", 0.3)
    r, gate, tried = router(), threading.Event(), []
    send = stuck_door(gate, tried, OLD["error"] and OLD)
    with ThreadPoolExecutor(8) as ex:
        t = time.time()
        out = list(ex.map(lambda i: r.call("live", C, "eth_sendRawTransaction", ["0x02%04x" % i], send), range(6)))
        assert 0.25 < time.time() - t < 0.9
    assert sorted(x["error"].get("data") or "refused" for x in out) == ["no_answer"] * 4 + ["refused"] * 2
    assert all(x["error"]["message"] == "nonce too low: old door" for x in out if "data" not in x["error"]) and len(tried) == 4
    gate.set()


@pytest.fixture
def web():
    """本物の HTTP。/old：すぐ受ける。/drip：答えを 1 文字ずつ、いつまでも送る（GET も POST も）。/away：/moved へ転送。"""
    import http.server

    class H(http.server.BaseHTTPRequestHandler):
        protocol_version, got, end = "HTTP/1.1", [], threading.Event()

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            self.got.append((self.command, self.path))
            if self.path == "/drip":
                self.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Length: 100000\r\n\r\n")
                while not self.end.wait(0.05):
                    self.wfile.write(b" ")
                self.close_connection = True
                return
            out = b"" if self.path == "/away" else json.dumps({"jsonrpc": "2.0", "id": 1, "result": HASH}).encode()
            self.send_response(self.code if self.path == "/away" else 200)
            if self.path == "/away":
                self.send_header("Location", "/moved")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)
        do_GET = do_POST

        def log_message(self, *a):
            pass

    class Srv(http.server.ThreadingHTTPServer):
        daemon_threads, block_on_close = True, False

        def handle_error(self, *a):
            pass
    s = Srv(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    H.url = f"http://127.0.0.1:{s.server_address[1]}"
    yield H
    H.end.set()
    s.shutdown()
    s.server_close()


def real_router(web, path):
    r = router(("arb_public", "arb_publicnode"))
    for p in r.providers:
        p.url = web.url + "/old"
    r.send_doors[C].url = web.url + path
    return r


def test_a_door_that_sends_one_letter_at_a_time_is_cut_by_the_wall_clock(web, monkeypatch):
    """HTTP の時間切れは 1 回の受け取りごとなので、1 文字ずつ送り続ける口は切れない。壁の時計で切り、返事なしに数え、3 回で休む。空の GET も同じ：ほかの口の見回りと、今までの口の置き場は止まらない。"""
    monkeypatch.setattr(rr, "SEND_DOOR_SEC", 0.3)
    monkeypatch.setattr(rr, "PING_DOOR_SEC", 0.3)
    r, send = real_router(web, "/drip"), rr.send_within("live", rr.SEND_TIMEOUT)
    rr._session()                                     # 部品の読み込みは測らない
    for _ in range(rr.SEND_DOOR_TRIES):
        t = time.time()
        assert push(r, send)["result"] == HASH and time.time() - t < 0.25
        time.sleep(0.4)
    door = r.send_doors[C]
    assert door.cooldown_until > 0 and r.stats()["live_send"][C]["by"]["seq_arbitrum"]["refused"] == rr.SEND_DOOR_TRIES
    r.send_doors["base"] = rr.Provider("seq_base", ["base"], web.url + "/old", 1000, 10 ** 9, ["live"])
    for _ in range(20):                               # 送る前の温め（qd_warm）を続けても、重ねて聞かない
        assert rr.warm(r, C, 4) == 8
    assert web.got.count(("GET", "/drip")) == 4
    t = time.time()
    rr.keep_doors(r, lambda c: True, sleep=lambda s: None, rounds=2)
    assert time.time() - t < 2.0 and door.ping["up"] is False and door.ping["bad"] == 2
    assert r.send_doors["base"].ping["up"] is True and r.send_doors["base"].ping["n"] == 2 and rr.SEND_POOL._work_queue.qsize() == 0


@pytest.mark.parametrize("code", [301, 302, 307, 308])
def test_the_official_door_is_not_followed_elsewhere(web, code):
    """公式の口が転送を答えても、同じ取引を別の番地に出さない。返事が無いのと同じに扱う。今までの口の転送は、前と同じく追う。"""
    web.code = code
    r = real_router(web, "/away")
    with pytest.raises(requests.HTTPError):
        rr.http_send(r.send_doors[C], {"jsonrpc": "2.0", "id": 1, "method": "eth_sendRawTransaction", "params": [RAW]})
    assert web.got == [("POST", "/away")]
    s = requests.Session()                            # 接続を使い回す別の形（QD_RELAY_FASTHTTP=0）でも同じ
    with pytest.MonkeyPatch.context() as mp, pytest.raises(requests.HTTPError):
        mp.setattr(rr, "_session", lambda: s)
        rr.http_send(r.send_doors[C], {"jsonrpc": "2.0", "id": 1, "method": "eth_sendRawTransaction", "params": [RAW]})
    assert web.got == [("POST", "/away")] * 2
    r.providers[0].url = web.url + "/away"
    assert rr.http_send(r.providers[0], {"jsonrpc": "2.0", "id": 1, "method": "eth_chainId", "params": []})[0]["result"] == HASH
    assert web.got[2:] == [("POST", "/away"), ("POST", "/away"), ("GET" if code < 307 else "POST", "/moved")]


def test_sends_taken_by_the_official_door_alone_are_counted():
    """公式の口が中身を確かめずに受けるなら、ほかが全部断った（＝入らない）取引も「送れた」になる。その本数を数える。"""
    yes, no, know = {"result": HASH}, {"error": {"code": -32000, "message": "insufficient funds"}}, {"error": {"code": -32000, "message": "already known"}}
    only = lambda r: r.stats()["live_send"][C]["official"]["only"]  # noqa: E731
    for seq, old, n in ((yes, no, 1), (yes, TimeoutError(), 1), (know, no, 1), (yes, yes, 0), (yes, know, 0), (no, yes, 0), (no, no, 0), (TimeoutError(), no, 0)):
        r = router()
        assert only(r) == 0
        push(r, sender([], seq, old))
        settle(r)
        assert only(r) == n, (seq, old)
    r, k = router(), iter([no, no, yes])              # 今までの口の 1 つでも受けていれば数えない
    push(r, sender([], yes, lambda: next(k)))
    settle(r)
    assert only(r) == 0 and "official" not in router(door=False).stats()["live_send"][C]


def test_fan_keeps_the_official_door_and_the_second_round_does_not_send_to_it_again():
    r, asked = router(names=[f"d{i}" for i in range(6)]), []
    push(r, sender(asked, {"result": HASH}, {"result": HASH}), fan=2)
    settle(r)
    assert len(asked) == 3 and ("seq_arbitrum", "eth_sendRawTransaction") in asked
    asked.clear()
    push(r, sender(asked, {"error": {"message": "refused"}}, {"error": {"message": "busy"}}), fan=2)
    settle(r)
    assert [n for n, _ in asked].count("seq_arbitrum") == 1 and len({n for n, _ in asked}) == 7      # 残りの口には、公式の口なしで出す


def test_the_official_door_rests_when_it_keeps_silent_or_does_not_answer_the_ping():
    t = [1000.0]
    r, asked = router(clock=lambda: t[0]), []
    for _ in range(rr.SEND_DOOR_TRIES):
        push(r, sender(asked, TimeoutError(), {"result": HASH}))
        settle(r)
    asked.clear()
    push(r, sender(asked, {"result": HASH}, {"result": HASH}))
    settle(r)
    assert "seq_arbitrum" not in dict(asked) and r.stats()["live_send"][C]["official"]["ready"] is False
    t[0] += rr.SEND_DOOR_REST + 1
    push(r, sender(asked, {"result": HASH}, {"result": HASH}))
    settle(r)
    assert "seq_arbitrum" in dict(asked)
    asked.clear()
    ans = [False]
    rr.keep_doors(r, lambda c: True, ping=lambda p: ans[0], sleep=lambda s: None, rounds=1)
    push(r, sender(asked, {"result": HASH}, {"result": HASH}))
    settle(r)
    assert "seq_arbitrum" not in dict(asked)          # 空の GET に答えない間は使わない
    ans[0] = True
    rr.keep_doors(r, lambda c: True, ping=lambda p: ans[0], sleep=lambda s: None, rounds=1)
    push(r, sender(asked, {"result": HASH}, {"result": HASH}))
    settle(r)
    assert "seq_arbitrum" in dict(asked)


def test_reads_never_go_to_the_official_door():
    """どの列のどの読み取りも、公式の送信の口には行かない。送る口が 1 つも無いチェーンで、公式の口だけに出すこともしない。"""
    r, asked = router(), []
    send = sender(asked, {"result": "0x1"}, {"result": "0x1"})
    for lane in ("live", "unit", "paper", "research"):
        for m in ("eth_call", "eth_blockNumber", "eth_getLogs", "eth_getTransactionCount", "eth_getTransactionReceipt", "eth_chainId", "eth_estimateGas", "eth_gasPrice", "eth_getBalance"):
            r.call(lane, C, m, [{"to": "0x1"}, "latest"], send, fresh=True, hurry=True)
    r.race("live", C, "eth_call", [{"to": "0x2"}, "latest"], send)
    r.call("paper", C, "eth_sendRawTransaction", [RAW], send)      # paper の列の送信は、前と同じ 1 つの口へ
    settle(r)
    assert asked and not any(n.startswith("seq_") for n, _ in asked)
    assert all(not p.name.startswith("seq_") for p in r.providers) and all(not p.name.startswith("seq_") for p in r.on_chain(C))
    only = router(names=())
    asked.clear()
    assert only._broadcast(C, [RAW], send) is None and "error" in push(only, send) and asked == []
    bad = router()
    push(bad, sender(asked, {"result": "0x1"}, {"result": "0xok"})) and settle(bad)
    r.call("live", C, "eth_sendRawTransaction", ["not hex"], sender(asked := [], {"result": "0x1"}, {"result": "0xok"}))
    settle(r)
    assert "seq_arbitrum" not in dict(asked)          # 取引の形をしていないものは、公式の口に出さない


def test_the_doors_are_kept_open_with_an_empty_get_only(monkeypatch):
    got = []

    class S:
        headers = {}

        def get(self, url, **k):
            got.append(("GET", url, sorted(k)))

        def post(self, *a, **k):
            raise AssertionError("GET のほかは出さない")
    monkeypatch.setattr(rr, "_session", lambda: S())
    r = router()
    rr.keep_doors(r, lambda c: True, sleep=lambda s: None, rounds=2)
    assert got == [("GET", "http://x/seq", ["allow_redirects", "timeout"])] * 2 * rr.SEND_DOOR_LINES
    rr.keep_doors(r, lambda c: False, sleep=lambda s: None, rounds=1)      # ほかの係の担当のチェーン
    assert len(got) == 2 * rr.SEND_DOOR_LINES and r.send_doors[C].ping["n"] == 2


CFG = yaml.safe_load((ROOT / "config" / "agentdesk.yaml").read_text(encoding="utf-8"))


def test_config_names_the_documented_doors_and_one_line_turns_them_off(monkeypatch):
    rc = CFG["rpc"]
    assert rc["send_doors"] == {"arbitrum": "https://arb1-sequencer.arbitrum.io/rpc", "base": "https://mainnet-sequencer.base.org", "optimism": "https://mainnet-sequencer.optimism.io"}
    monkeypatch.setenv("QD_RELAY_KEYED", "0")
    monkeypatch.setattr(rr, "providers_from_public", lambda e: [])
    monkeypatch.setattr(rr, "providers_from_chains", lambda e: [])
    r = rr.build_router(CFG)
    assert set(r.send_doors) == {"arbitrum", "base", "optimism"} and not {p.url for p in r.providers} & set(rc["send_doors"].values())
    assert set(rr.build_router(CFG, mine=lambda c: c == "base").send_doors) == {"base"}      # 分けた係は、担当のチェーンの分だけ
    assert next(p for p in r.providers if p.name == "arb_public").lag_ms == 550 and all(p.lag_ms == 0 for p in r.providers if p.name != "arb_public")
    off = copy.deepcopy(CFG)
    del off["rpc"]["send_doors"]
    assert rr.build_router(off).send_doors == {}
    monkeypatch.setenv("QD_RELAY_SEND_DOORS", "0")
    assert rr.build_router(CFG).send_doors == {}


def test_without_a_door_the_send_is_as_before():
    r, asked = router(door=False), []
    assert push(r, sender(asked, None, {"result": "0xany"}))["result"] == "0xany"      # 今までの口の答えは、前と同じく確かめずに返す
    settle(r)
    assert len(asked) == 3 and "official" not in r.stats()["live_send"][C]


# ---------- 計画の読み取りの行き先（X-QD-Fast） ----------

def speeds(r, ms):
    for p in r.providers:
        p.lat_ew = p.any_ew = float(ms[p.name])


def test_side_reads_go_to_the_quick_public_door_and_leave_the_big_one_to_the_simulations():
    names = ("arb_public", "arb_publicnode", "pub_arbitrum_1", "pub_arbitrum_3", "pub_arbitrum_7")
    ms = dict(zip(names, (41, 51, 23, 211, 31)))
    r, asked = router(names), []
    r.providers[0].monthly, r.providers[0].lag_ms = 300_000, 550.0
    speeds(r, ms)
    send = sender(asked, None, {"result": "0x1"})
    for i in range(8):
        r.call("unit", C, "eth_getBalance", [hex(i), "latest"], send, fresh=True, hurry=True)
    assert {n for n, _ in asked} == {"pub_arbitrum_1"}
    for p in r.providers:
        if p.name in ("pub_arbitrum_1", "pub_arbitrum_7"):
            p.window.extend([r.clock()] * 99)
    asked.clear()
    r.call("unit", C, "eth_gasPrice", [], send, fresh=True, hurry=True)
    assert dict(asked) == {"pub_arbitrum_3": "eth_gasPrice"}      # 速い 2 つの枠が埋まっていれば、次の公開ノード
    asked.clear()
    r.call("unit", C, "eth_call", [{"to": "0x1"}, "latest"], send, fresh=True)
    assert dict(asked) == {"arb_publicnode": "eth_call"}          # 在庫と試算の行き先は前と同じ


def test_side_reads_change_nothing_without_the_mark_or_in_other_lanes():
    def order(**kw):
        lane = kw.pop("lane", "unit")
        r, asked = router(("arb_public", "arb_publicnode", "pub_arbitrum_1", "pub_arbitrum_3")), []
        speeds(r, {"arb_public": 41, "arb_publicnode": 51, "pub_arbitrum_1": 23, "pub_arbitrum_3": 211})
        for i in range(12):
            r.call(lane, C, "eth_getBalance", [hex(i), "latest"], sender(asked, None, {"result": "0x1"}), fresh=True, **kw)
        return [n for n, _ in asked]
    assert len(set(order())) == 4                     # 印が無ければ、前と同じく均等に散る
    assert order(lane="paper", hurry=True) == order(lane="paper")
    assert rr.HURRY_CHAINS == {"arbitrum"}


def test_a_door_that_answers_old_state_quickly_is_the_last_choice_of_the_watch():
    r, asked = router(("arb_public", "pub_arbitrum_3")), []
    for p in r.providers:
        p.monthly = 10 ** 6
    speeds(r, {"arb_public": 41, "pub_arbitrum_3": 211})
    look = lambda: r.call("unit", C, "eth_call", [{"to": hex(len(asked))}, "latest"], sender(asked, None, {"result": "0x1"}), fresh=True)  # noqa: E731
    look()
    r.providers[0].lag_ms = 550.0
    look()
    assert [n for n, _ in asked] == ["arb_public", "pub_arbitrum_3"]


def test_the_checks_before_a_send_leave_the_old_state_for_last():
    """送る直前の並走。古い口は、いちばん速くても、ほかに 3 つあれば聞かない。ほかが足りなければ、前と同じく聞く。"""
    def go(names):
        r, asked = router(names), []
        for p in r.providers:
            p.calls, p.latency_ms_sum = 10, 10.0 * {"arb_public": 5, "arb_publicnode": 50, "pub_arbitrum_1": 23, "pub_arbitrum_7": 31}[p.name]
        r.providers[0].lag_ms = lag
        assert r.race("live", C, "eth_simulateV1", [{}, "latest"], sender(asked, None, {"result": []})) == {"result": []}
        settle(r)
        return {n for n, _ in asked}
    lag = 550.0
    assert go(("arb_public", "arb_publicnode", "pub_arbitrum_1", "pub_arbitrum_7")) == {"arb_publicnode", "pub_arbitrum_1", "pub_arbitrum_7"}
    assert go(("arb_public", "pub_arbitrum_1", "pub_arbitrum_7")) == {"arb_public", "pub_arbitrum_1", "pub_arbitrum_7"}
    lag = 0.0
    assert go(("arb_public", "arb_publicnode", "pub_arbitrum_1", "pub_arbitrum_7")) == {"arb_public", "pub_arbitrum_1", "pub_arbitrum_7"}


# ---------- 2. 公式の配信 ----------

FIRST = 22207817
# 本物の 1 通（ブロック 538248562、2026-12-31 04:59:44 UTC）：まとめの中に署名済みの取引が 2 件。2 件目は Comet（USDC）あての withdraw（公開の口の受領書と、番号・宛先・関数が同じ）
REAL = ("AwAAAAAAAAF3BAL5AXKCpLGDHex7AYQdzWUAgwE2lpTlr0g1yHI6OOXwiDPSpypcKPkngYC5AQRbkLSHAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAACAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAQAAAAAAAAAAAAAAAC8qJUO3akFmVJ96qy51"
        "vvCu/FsPAAAAAAAAAAAAAAAAr4jQZed8jMIjkyfF7bOkMiaOWDEAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAButv0IcC5K08AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAG7Am1VecwkB1AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAABospBDpwAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAcABoElL4DDZsTOUjpmnJPQKgUnAJsoaOteRrUBsWnd+/PE7oEEREQACxaB3F2nKEuh+TZ4sqsZ5elm51Qk97Vdlg4vNAAAAAAAAALQEAviwgqSxggqVgIQBtI3QgwMNc5ScTsdowoUgtQhg6noVvXITqf9Yv4C4RPP+86MAAAAAAAAAAAAA"
        "AACviNBl53yMwiOTJ8Xts6QyJo5YMQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAIibvwAGgXZ2m0mYRg6SQATBnkdGbIM2lKbrScJ1k9k/JzaxMJX6geQWk4Hj3VufoNqM1rqxV15uPie4dyWYRM+ezH88PlX8=")


def msg(n, ts, body, kind=3):
    return json.dumps({"version": 1, "messages": [{"sequenceNumber": n - FIRST, "message": {"message": {"header": {"kind": kind, "sender": "0x0", "blockNumber": 1, "timestamp": ts}, "l2Msg": body}, "delayedMessagesRead": 1}, "signature": None}]})


def rlp(x):
    if isinstance(x, list):
        b, off = b"".join(map(rlp, x)), 0xc0
    else:
        b, off = (x if isinstance(x, bytes) else x.to_bytes((x.bit_length() + 7) // 8, "big")), 0x80
        if len(b) == 1 and b[0] < 0x80:
            return b
    if len(b) < 56:
        return bytes([off + len(b)]) + b
    n = len(b).to_bytes((len(b).bit_length() + 7) // 8, "big")
    return bytes([off + 55 + len(n)]) + n + b


def tx(kind, to, data):
    to, sig = bytes.fromhex(to[2:]) if to else b"", [1, 2 ** 255 - 19, 2 ** 254 + 7]
    if kind == 0:
        return rlp([7, 10 ** 7, 21000, to, 0, data, *sig])
    head = [42161, 7, 10 ** 7] + ([10 ** 9] if kind in (2, 4) else [])
    return bytes([kind]) + rlp([*head, 21000, to, 10 ** 18, data, []] + ([[]] if kind == 4 else []) + sig)


def pack(txs):
    return base64.b64encode(b"\x03" + b"".join((len(t) + 1).to_bytes(8, "big") + b"\x04" + t for t in txs)).decode()


def feed(at=1000.0):
    now = [at]
    f = pf.SeqFeed(C, "wss://x/feed", FIRST, clock=lambda: now[0])
    f.at = now
    return f


ARGS = b"\x00" * 12 + bytes.fromhex("99" * 20)
WATCH = {"addr": [COMET], "sel": [ABSORB]}
N = 538_000_000


def test_a_real_message_is_read():
    f = feed(1798689584.6)
    f.on_message(msg(538248562, 1798689584, REAL))
    q = f.wait_for(1, 0, {"addr": [COMET], "sel": []})
    assert (q["n"], q["ts"], len(f.rows[0][3])) == (538248562, 1798689584, 2)
    (h,) = q["hits"]
    assert (h["how"], h["sel"], h["i"], h["tx"]) == ("to", "0xf3fef3a3", 1, "0xf67b52300867165c780001144342d37ba5130d20a22709d6b3c02dae24621042")
    assert f.wait_for(1, 0, WATCH)["hits"] == []      # 引き取りだけを頼めば、当たらない


@pytest.mark.parametrize("kind", [0, 1, 2, 4])
def test_absorb_is_found_straight_or_through_another_contract(kind):
    f = feed()
    other = "0x" + "77" * 20
    f.on_message(msg(N, 1000, pack([tx(kind, COMET, bytes.fromhex(ABSORB[2:]) + ARGS), tx(kind, COMET, bytes.fromhex("f2b9fdb8") + ARGS), tx(kind, other, b"\x12\x34\x56\x78" + b"\x00" * 12 + bytes.fromhex(COMET[2:])),
                                    tx(kind, other, b"\x12\x34\x56\x78" + ARGS), tx(kind, None, b"\x60\x80" * 400)])))
    assert [(h["i"], h["how"], h["sel"]) for h in f.wait_for(1, 0, WATCH)["hits"]] == [(0, "to", ABSORB), (2, "data", "0x12345678")]
    assert f.count["odd_parts"] == 0


def test_garbage_is_dropped_and_counted():
    f = feed()
    f.on_message(msg(N, 1000, pack([])))
    good = tx(2, COMET, bytes.fromhex(ABSORB[2:]) + ARGS)
    for raw in ("", "x", "[]", "null", "5", '"a"', "{}", '{"messages": 5}', '{"messages": [5]}', '{"messages": [{}]}', '{"messages": [{"sequenceNumber": "a", "message": {}}]}', msg(N + 1, 1000, "").replace(str(N + 1 - FIRST), "1e999"), msg(N + 1, 777, "").replace("777", "1e999"), b"\xff\xfe", b"\x00" * 9,
                "[" * 200_000, json.dumps({"confirmedSequenceNumberMessage": {"sequenceNumber": 3}}), msg(N + 1, "soon", ""), msg(N + 1, None, ""), msg(N + 1, 10 ** 9, ""), msg(N + 1, -9000, "")):      # 最後の 2 つは、時刻がおかしい
        f.on_message(raw)
    assert f.n == N and f.count["blocks"] == 1
    body = lambda b: base64.b64encode(b).decode()  # noqa: E731
    bad = ["***", body(b""), body(b"\x07" + b"z" * 50), body(b"\x00" * 40), body(b"\x03" + (99).to_bytes(8, "big") + b"\x04abc"), body(b"\x03" + b"\xff" * 8), body(b"\x03\x00\x00"),
           body(b"\x04"), body(b"\x04" + bytes.fromhex(COMET[2:])), body(b"\x04\x02\xf8\xff" + bytes.fromhex(COMET[2:])), body(b"\x04\xc0" + bytes.fromhex(COMET[2:])), 5, ["a"], {"a": 1}]
    for i, b in enumerate(bad):
        f.on_message(msg(N + 1 + i, 1000, b))
    assert f.n == N + len(bad) and f.count["odd_parts"] >= 6 and f.wait_for(1, 0, WATCH)["hits"] == []
    f.on_message(msg(f.n + 1, 1000, body(b"\x03" + (len(good) + 1).to_bytes(8, "big") + b"\x04" + good + b"\x00\x00\x00\x00\x00\x00\x09\x99junk")))      # 前の部分だけ読めた 1 通
    assert [h["how"] for h in f.wait_for(1, 0, WATCH)["hits"]] == ["to"]


def test_a_huge_message_costs_little_and_memory_stays_bounded():
    f = feed()
    deep = b"\x04" + tx(2, COMET, bytes.fromhex(ABSORB[2:]))
    for _ in range(40):                               # まとめの中のまとめ（深すぎる）
        deep = b"\x03" + len(deep).to_bytes(8, "big") + deep
    tiny = b"\x03" + (b"\x00" * 7 + b"\x01\x04") * 330_000      # 1 バイトの部品が 33 万個（約 3 MB。配信の 1 通の上限は 4 MB）
    for i, b in enumerate((deep, tiny, b"\x04" + b"\x02" * 3_000_000)):
        t = time.process_time()
        f.on_message(msg(N + i, 1000, base64.b64encode(b).decode()))
        assert time.process_time() - t < 1.0
    assert f.wait_for(1, 0, WATCH)["hits"] == [] and f.count["odd_parts"] >= 2
    big = base64.b64encode(b"\x04" + b"\x02" * 3_000_000).decode()
    for i in range(3, 10):
        f.on_message(msg(N + i, 1000, big))
    assert f.size <= f.KEEP_BYTES and len(f.rows) <= 3
    for i in range(10, 400):
        f.on_message(msg(N + i, 1000, ""))
    assert len(f.rows) == f.KEEP_N and f.MAX_MSG == 2 ** 22


def test_repeats_gaps_and_wild_numbers():
    f = feed()
    hit = pack([tx(2, COMET, bytes.fromhex(ABSORB[2:]) + ARGS)])
    f.on_message(msg(N, 1000, ""))
    f.on_message(msg(N + 1, 1000, hit))
    for n in (N + 1, N, N - 5):                       # 同じ番号・古い番号
        f.on_message(msg(n, 1000, hit))
    assert (f.n, f.count["dups"], f.count["blocks"], len(f.wait_for(N, 0, WATCH)["hits"])) == (N + 1, 3, 2, 1)
    f.on_message(msg(N + 5, 1001, hit))               # 3 つ抜けた：数えて、進む
    assert (f.n, f.count["gaps"], f.count["missed"]) == (N + 5, 1, 3) and len(f.wait_for(N + 1, 0, WATCH)["hits"]) == 1
    f.on_message(msg(N + 10 ** 7, 1001, hit))         # でたらめに大きい番号：信じない
    assert f.n == N + 5
    f.on_message(msg(N + 6, 1001, ""))
    assert f.n == N + 6
    f.on_message(msg(N + 5000, 1001, ""))             # 長く切れた後の、本当の飛び：次の番号が続けば進む
    f.on_message(msg(N + 5001, 1001, ""))
    assert f.n == N + 5001
    f.on_message(msg(N, 1001, hit))
    assert f.n == N + 5001
    f.at[0] += f.STUCK_SEC + 1                        # 覚えた番号の方がおかしい時は、しばらくして受け取り直す
    f.on_message(msg(N + 7, 1061, hit))
    assert f.n == N + 7 and f.count["resets"] == 1


def test_waiting_ends_the_moment_the_block_comes():
    f = feed()
    f.on_message(msg(N, 1000, pack([tx(2, COMET, bytes.fromhex(ABSORB[2:]) + ARGS)])))
    with ThreadPoolExecutor(2) as ex:
        t = time.time()
        a = ex.submit(lambda: (pf.answer({C: f}, C, "qd_feed", [0, 2500, WATCH]), time.time()))      # 0＝いまより後だけ
        b = ex.submit(lambda: (pf.answer({C: f}, C, "qd_feed", [0, 2500]), time.time()))             # 頼む番地なし＝次のブロック
        time.sleep(0.1)
        f.on_message(msg(N + 1, 1000, pack([tx(2, "0x" + "77" * 20, b"")])))
        time.sleep(0.1)
        f.on_message(msg(N + 2, 1001, pack([tx(2, COMET, bytes.fromhex(ABSORB[2:]) + ARGS)])))
        (a, ta), (b, tb) = a.result(3), b.result(3)
    assert [h["n"] for h in a["result"]["hits"]] == [N + 2] and 0.19 < ta - t < 0.6
    assert b["result"]["n"] == N + 1 and b["result"]["hits"] == [] and tb - t < 0.3
    assert set(a["result"]) == {"n", "t", "ts", "now", "hits"}
    t = time.time()
    q = f.wait_for(N + 2, 60, WATCH)
    assert q["hits"] == [] and q["n"] == N + 2 and 0.05 < time.time() - t < 0.5      # 来なければ、決めた時間で返る
    assert f.wait_for(N + 999, 0, WATCH)["hits"] == [] and pf.MAX_WAIT_MS <= 3000      # 中継が入れ直されて番号が小さくなっても、止まらない


def test_other_questions_get_the_same_answers_as_before():
    """配信があるチェーンでも、前からある問い合わせには「無い」と答える（qd_newHead の意味は変えない）。ほかの受け口に qd_feed は無い。"""
    class Old(pf.Feed):
        def __init__(self):
            pass
    none = {"error": {"code": -32601, "message": "no pending feed for arbitrum"}}
    for m in ("qd_newHead", "qd_pendingUpdates", "qd_waitPending", "qd_pendingBroadcast", "qd_other"):
        assert pf.answer({C: feed()}, C, m, [0, 0]) == pf.answer({}, C, m, [0, 0]) == none
    assert pf.answer({}, C, "qd_feed", [0, 0]) == none and pf.answer({"polygon": Old()}, "polygon", "qd_feed", [0, 0])["error"]["code"] == -32601
    for bad in ([], ["a", 1], [0], None, [0, 0, {"addr": ["0x12"]}], [0, 0, {"addr": [5]}], [0, 0, 5], [0, 0, {"addr": ["zz" * 21]}], [float("inf"), 0], [0, float("inf")]):
        assert pf.answer({C: feed()}, C, "qd_feed", bad)["error"]["code"] == -32602, bad


def test_the_reader_reconnects_and_asks_for_the_next_number():
    f = feed()
    f.at[0] = 1000.0
    heads, naps = [], []

    class Conn:                                       # sec：つながっている秒数
        def __init__(self, items, sec=0):
            self.items, self.sec = list(items), sec

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def recv(self, timeout):
            assert timeout == 20
            x = self.items.pop(0) if self.items else TimeoutError("quiet")
            if isinstance(x, Exception):
                f.at[0] += self.sec
                raise x
            return x
    plan = [OSError("refused"), OSError("refused"), Conn([msg(N, 1000, ""), "junk", msg(N + 1, 1000, "")], 31), Conn([]), Conn([msg(N + 2, 1000, "")], 29), Conn([msg(N + 3, 1000, "")], 30)]

    def connect(url, **k):
        heads.append(k["additional_headers"])
        assert url == "wss://x/feed" and k["max_size"] == f.MAX_MSG and k["compression"] is None
        x = plan.pop(0)
        if isinstance(x, Exception):
            raise x
        return x
    f.listen(sleep=naps.append, connect=connect, rounds=6)
    assert naps == [1, 2, 1, 2, 4, 1] and f.n == N + 3 and f.up is False      # 間隔が 1 秒に戻るのは、30 秒以上つながっていた時だけ（1 通ごとに切れる相手に、毎秒つなぎに行かない）
    assert [h["Arbitrum-Requested-Sequence-Number"] for h in heads] == ["0", "0", "0", str(N + 2 - FIRST), str(N + 2 - FIRST), str(N + 3 - FIRST)] and all(h["Arbitrum-Feed-Client-Version"] == "2" for h in heads)
    s = f.stats()
    assert (s["connects"], s["drops"], s["head"], s["odd"]) == (4, 4, N + 3, 1) and s["sources"]["x"]["up"] is False and "TimeoutError" in s["last_error"]
    json.dumps(s)


def test_a_flood_is_cut_but_the_backlog_of_a_crash_day_is_not():
    """大きい通が全速で流れ続けたら、切って 60 秒休む。急落の日のたまり分（15 分ぶんで約 140 MB、多く見て約 200 MB の推定）は、一度に届いても切らずに読み終える。ふだんの量は何度でも通る。"""
    f, naps = feed(), []
    big, body = "x" * 3_000_000, "A" * 3_000_000

    class Conn:
        def __init__(self, items, step):
            self.items, self.step = iter(items), step

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def recv(self, timeout):
            f.at[0] += self.step
            x = next(self.items, None)
            if x is None:
                raise TimeoutError("quiet")
            return x
    run = lambda items, step: f.listen(sleep=naps.append, connect=lambda url, **k: Conn(items, step), rounds=1)  # noqa: E731
    run([msg(N, 1000, ""), *[big] * 50], 0.001)       # 追いついた後
    assert naps == [60] and f.count["msgs"] == 1 + 10 and f.count["floods"] == 1 and "too much data" in f.last_error and f.up is False
    run([msg(N + 1 + i, 500 + i, body) for i in range(66)], 0.001)      # たまり分 198 MB が一度に
    assert f.count["floods"] == 1 and f.n == N + 66 and naps == [60, 1]
    run([big] * 99, 0.001)                            # つないだ直後から、でたらめが流れ続ける：たまり分には数えない
    assert f.count["floods"] == 2 and naps[-1] == 60 and f.count["msgs"] == 11 + 66 + 11
    run([msg(N + 67, int(f.at[0]), ""), *[big] * 90], 1.2)      # 1 秒 2.5 MB が 108 秒：10 秒ごとに数え直すので通る
    assert f.count["floods"] == 2 and naps[-1] == 1 and f.STEADY_SEC == 30
    run([msg(N + 68 + i, 500 + i, body) for i in range(200)], 0.001)      # 古い番号でも、いつまでも読まされない（1 回の接続で 300 MB まで）
    assert f.count["floods"] == 3 and naps[-1] == 60 and f.n == N + 67 + 100 and "300 MB old" in f.last_error


def test_the_backlog_after_connecting_only_moves_the_number():
    f = feed()
    hit = pack([tx(2, COMET, bytes.fromhex(ABSORB[2:]) + ARGS)])
    for i in range(50):
        f.on_message(msg(N + i, 700 + 6 * i, hit))      # 300 秒前から 6 秒前まで
    assert f.n == N + 49 and f.count["old"] == 49 and f.stats()["lag_ms_p50"] is None      # 遅れの数字にも入れない
    assert [h["n"] for h in f.wait_for(1, 0, WATCH)["hits"]] == [N + 49]
    f.on_message(msg(N + 50, 1000, ""))
    f.at[0] = 1001.4
    f.on_message(msg(N + 51, 1001, ""))
    f.on_message(msg(N + 52, 1001, ""))
    assert f.stats()["lag_ms_p50"] == 400 and len(f.lag) == 1                   # 秒の最初のブロックだけ


def test_config_starts_the_feed_and_one_line_turns_it_off(monkeypatch):
    began = []
    for k in (pf.Feed, pf.Heads, pf.SeqFeed):
        monkeypatch.setattr(k, "start", lambda self: began.append((self.chain, type(self).__name__)))
    fs = CFG["rpc"]["pending_feeds"]
    (mine,) = [x for x in fs if x["chain"] == C]
    assert mine == {"chain": C, "sequencer": True, "urls": ["wss://arb1-feed.arbitrum.io/feed"], "first_block": FIRST}
    got = pf.start(fs)
    assert (C, "SeqFeed") in began and ("base", "Heads") in began and ("polygon", "Feed") in began and got[C].url == mine["urls"][0]
    assert C not in pf.start([x for x in fs if x is not mine])


def test_through_the_split_relay(monkeypatch):
    """入口 → 係の 2 段（本番の形）を、本物の HTTP で通す。X-QD-Fast は係に届いて Arbitrum だけで効き、qd_feed は入口が答える（待っている間に届いたら、すぐ）。"""
    class Fake(SH.FakeRouter):
        def call(self, lane, chain, method, params, send, fresh=False, time_at=None, **kw):
            self.seen.append((lane, chain, method, kw))
            return {"jsonrpc": "2.0", "result": self.tag}
    port, f = SH.free_port(2), feed(time.time())
    f.clock = time.time
    ts = int(time.time())
    f.on_message(msg(N, ts, ""))
    routers = {"p": Fake("p"), "w1": Fake("w1")}
    order = iter(["w1", "p"])
    monkeypatch.setattr(rr, "build_router", lambda cfg, mine=None: routers[next(order)])
    monkeypatch.setattr(rr, "start_feeds", lambda cfg: {C: f})
    monkeypatch.setattr(rr, "start_cpu_sampler", lambda: None)
    monkeypatch.setattr(rr.Shards, "_spawn", lambda self, i: type("Proc", (), {"pid": 1, "poll": lambda s: None})())
    cfg = {"rpc": {"listen": f"127.0.0.1:{port}", "relay_workers": 1, "relay_pin": {C: 1, "base": 1, "polygon": 0}, "research_max_rps": 0}}
    monkeypatch.setenv("QD_RELAY_SHARD", "1/1")
    monkeypatch.setenv("QD_RELAY_SHARD_PORT", str(port + 1))
    threading.Thread(target=rr.serve, args=(cfg,), daemon=True).start()
    assert SH.wait_for(lambda: requests.get(f"http://127.0.0.1:{port + 1}/ping", timeout=1).status_code == 200)
    monkeypatch.delenv("QD_RELAY_SHARD")
    monkeypatch.delenv("QD_RELAY_SHARD_PORT")
    threading.Thread(target=rr.serve, args=(cfg,), daemon=True).start()
    assert SH.wait_for(lambda: requests.get(f"http://127.0.0.1:{port}/", timeout=2).json()["shards"]["1"]["ready"])
    ask = lambda c, m, p, **h: SH.post(port, "/live/" + c, {"id": 3, "method": m, "params": p}, {"X-QD-Caller": "u", "X-QD-Fresh": "1", **h})  # noqa: E731
    fast = {"X-QD-Fast": "1"}
    for c, tag in ((C, "w1"), ("base", "w1"), ("polygon", "p")):
        assert ask(c, "eth_gasPrice", [], **fast)["result"] == tag
        assert routers[tag].seen[-1][3] == ({"hurry": True} if c == C else {}), c
    ask(C, "eth_gasPrice", [])
    assert routers["w1"].seen[-1][3] == {}
    with ThreadPoolExecutor(1) as ex:
        w = ex.submit(lambda: (ask(C, "qd_feed", [0, 2500, WATCH]), time.time()))
        time.sleep(0.3)
        t = time.time()
        f.on_message(msg(N + 1, ts, pack([tx(2, COMET, bytes.fromhex(ABSORB[2:]) + ARGS)])))
        r, got = w.result(5)
    assert r["id"] == 3 and [h["n"] for h in r["result"]["hits"]] == [N + 1] and got - t < 0.3
    assert ask(C, "qd_newHead", [0, 0])["error"] == {"code": -32601, "message": "no pending feed for arbitrum"} and ask("base", "qd_feed", [0, 0])["error"]["code"] == -32601
    assert len(routers["w1"].seen) == 3 and requests.get(f"http://127.0.0.1:{port}/", timeout=5).json()["pending_feeds"][C]["head"] == N + 1


# ---------- 3. 単位 ----------

UNITS = P.UNITS
MODS = {n: P.load(n, "arb_fast") for n in UNITS}
TICKS = {n: m.practice_tick for n, m in MODS.items()}      # w では止めてある（下）


class Chain(P.Chain):
    """練習のテストのにせの Arbitrum に、配信（qd_feed）と「口によってブロックが古い」を足したもの。"""

    def __init__(self, u, mp):
        super().__init__(u, mp)
        self.feed, self.head, self.heads_at, self.waits, self.first_look = None, 538_000_000, [], [], None
        mp.setattr(u, "FEED", {})
        mp.setattr(u, "WAKE", {})

    def rpc(self, chain, method, params, timeout=5):
        if method == "qd_feed":
            with self.lock:
                self.waits.append((time.time(), copy.deepcopy(params)))
            if self.feed is None:
                raise self.u.RpcError({"code": -32601, "message": "no pending feed for arbitrum"})
            return self.feed(params)
        return super().rpc(chain, method, params, timeout)

    def answer(self, to, d, over):
        if d[:4] == self.u.S_ARBBLOCK:
            h = self.heads_at.pop(0) if self.heads_at else self.head
            return P.pad(h)
        if d[:4] == self.u.S_STOCK:
            self.first_look = self.first_look or time.time()
        return super().answer(to, d, over)

    def looks(self):
        """在庫を見た回数（まとめ読み）。"""
        return sum(m == "eth_call" and self.u.S_STOCK.hex() in p[0]["data"] for m, p in self.asked)


@pytest.fixture(params=UNITS)
def w(request, monkeypatch):
    u = MODS[request.param]
    monkeypatch.setattr(u, "RUNNER_CTX", {"alert": False, "crash": False, "heads": {C: 538_000_000}}, raising=False)
    c = Chain(u, monkeypatch)
    monkeypatch.setattr(u, "LOOK", {C: (0.3, 2.5), "optimism": (0.7, 3.0)})
    monkeypatch.setattr(u, "practice_tick", lambda *a: None)
    c.ended = threading.Event()
    yield c
    c.ended.set()
    if u.TRY["job"]:
        u.TRY["job"].result()
    for f in [*u.JOBS.values(), *(f["job"] for f in u.FEED.values() if f["job"])]:
        try:
            f.result()
        except Exception:  # noqa: BLE001
            pass


def quiet_feed(c, hits=(), n=538_000_000):
    """hits：[(始まりからの秒, 番号)…]。その時刻に「並んだ」と答える配信。無い間は 0.2 秒ごとに空の答え。"""
    t0, left = time.time(), sorted(hits)

    def answer(params):
        end = time.time() + 0.2
        while time.time() < end and not c.ended.is_set():
            if left and time.time() - t0 >= left[0][0]:
                at, b = left.pop(0)
                return {"n": b, "t": time.time(), "ts": int(time.time()), "now": time.time(), "hits": [{"n": b, "t": time.time(), "ts": int(time.time()), "i": 0, "how": "data", "sel": "0x12345678", "tx": "0xaa"}]}
            time.sleep(0.005)
        return {"n": max([n] + [b for _, b in hits if b not in [x for _, x in left]]), "t": time.time(), "ts": int(time.time()), "now": time.time(), "hits": []}
    return answer


def test_a_sighting_is_followed_by_a_look_without_waiting(w, monkeypatch):
    """静かな時（2.5 秒ごと）でも、配信で並んだのが見えたらすぐ見る。見たら、また元の間隔に戻る。頼む中身は Comet の番地と absorb。"""
    u, st = w.u, w.state()
    monkeypatch.setattr(u, "LOOP_SEC", 1.0)
    w.feed = quiet_feed(w, [(0.5, 538_000_000)])
    t = time.time()
    r = u.step(st)
    assert w.looks() == 2 and 0.9 < time.time() - t < 1.6
    assert 1.5 < u.NEXT[C] - time.time() < 2.6 and u.WAKE == {}
    assert w.waits[0][1] == [0, u.FEED_WAIT_MS, {"addr": [COMET], "sel": [ABSORB]}] and w.waits[-1][1][0] == 538_000_000
    f = r["feed"][C]
    assert (f["wakes"], f["bad"]) == (1, 0) and f["last"][0]["tries"] == 1 and f["last"][0]["read"] is True and 0 <= f["last"][0]["look_ms"] < 200 and f["last"][0]["stock_usd"] == 0
    json.dumps(r)


def test_it_looks_again_until_that_block_can_be_read_but_not_for_ever(w, monkeypatch):
    u, st = w.u, w.state()
    monkeypatch.setattr(u, "LOOP_SEC", 0.6)
    u.step(st)                                        # 1 回目の見張りを済ませておく
    n0, h = w.looks(), 538_000_003
    w.heads_at = [h - 3, h - 1, h - 1]                # 3 回は前のブロックの状態
    w.head = h
    w.feed = quiet_feed(w, [(0.0, h)])
    u.FEED.clear()
    r = u.step(st)
    assert w.looks() - n0 == 4 and r["feed"][C]["last"][-1]["tries"] == 4 and r["chains"][C]["head"] == h
    n1, w.head = w.looks(), h                         # いつまでも読めない時は、決めた回数で終わる
    w.feed = quiet_feed(w, [(0.0, h + 50)])
    u.FEED.clear()
    monkeypatch.setattr(u, "WAKE_LOOKS", 5)
    r = u.step(st)
    assert w.looks() - n1 == 5 and r["feed"][C]["last"][-1]["read"] is False and u.WAKE == {} and u.NEXT[C] > time.time() + 1.5


def test_the_offer_is_the_same_as_without_the_feed(w):
    """配信で起きた時も、依頼の中身は同じ。在庫も売り買いの決め方も変えていない。"""
    u = w.u
    w.real = P.ADD
    a = u.step(w.state())
    for k in u.OWN:
        getattr(u, k).clear()
    w.feed = quiet_feed(w, [(0.0, 538_000_000)])
    st = w.state()
    u.NEXT[C] = time.time() + 99                      # 決まった間隔ではまだ見ない
    n = len(w.asked)
    b = u.step(st)
    assert a["intents"][0]["data"] == b["intents"][0]["data"] and a["intents"][0]["chain"] == b["intents"][0]["chain"] == C and b["feed"][C]["wakes"] == 1
    probes = [p for m, p in w.asked[n:] if m == "eth_call" and len(p) > 2]
    assert probes and all(u.S_ARBBLOCK.hex() in p[0]["data"] for p in probes)      # 起きた時の試算は、答えた口のブロックも確かめる
    assert not any(u.S_ARBBLOCK.hex() in p[0]["data"] for m, p in w.asked[:n] if m == "eth_call" and len(p) > 2)      # ふだんの試算の中身は前と同じ


def test_a_simulation_answered_from_before_the_block_is_asked_again(w, monkeypatch):
    u, got = w.u, []
    monkeypatch.setattr(u, "AT_GAP", 0.0)
    real = u.call
    monkeypatch.setattr(u, "call", lambda *a, **k: got.append(1) or real(*a, **k))
    calls = [(u.MULTICALL3, u.S_TIME)]
    w.heads_at = [9, 9, 10]
    assert len(u.try_at(C, 10, calls)) == 1 and len(got) == 3
    got.clear()
    w.heads_at = [9] * 99
    with pytest.raises(u.RpcError) as e:                                        # いつまでも古ければ、通信の失敗（黒字でないとは言わない）
        u.try_at(C, 10, calls)
    assert len(got) == u.AT_TRIES + 1 and u.classify_revert(e.value) == ("rpc_lag", "rpc")
    got.clear()
    assert len(u.try_at(C, 0, calls)) == 1 and len(got) == 1


@pytest.mark.parametrize("how", ["none", "off", "junk", "slow"])
def test_without_the_feed_the_watch_is_as_before(w, monkeypatch, how):
    """中継に配信が無い・切ってある・でたらめを答える・答えない：見る回数も結果も、配信なしの時と同じ。頼み直しは間を空ける。"""
    u = w.u
    monkeypatch.setattr(u, "LOOP_SEC", 1.0)
    monkeypatch.setitem(u.RUNNER_CTX, "alert", True)
    if how == "off":
        monkeypatch.setattr(u, "FEED_ON", frozenset())
        w.feed = quiet_feed(w, [(0.0, 538_000_000)] * 3)
    if how == "junk":
        rows = iter([None, 5, {}, {"n": "x", "hits": []}, {"n": 5}, {"n": 5, "hits": [{}]}, {"n": 5, "hits": 5}] * 50)
        w.feed = lambda p: next(rows)
        monkeypatch.setattr(u, "FEED_WAIT_MS", 1)
    if how == "slow":
        w.feed = lambda p: w.ended.wait(8) and {"n": 1, "hits": []}
    t = time.time()
    r = u.step(w.state())
    assert w.looks() == 4 and time.time() - t < 1.5 and u.WAKE == {}      # 0・0.3・0.6・0.9 秒
    assert len(w.waits) <= (0 if how == "off" else 2) and "intents" not in r and r["errors"] == 0
    assert ("feed" in r) == (how != "off")
    if how in ("none", "junk"):
        assert r["feed"][C]["bad"] >= 1 and u.FEED[C]["off"] > time.time()
        for bad, gap in ((1, 2), (4, 16), (9, 60)):
            u.FEED[C].update(job=ThreadPoolExecutor(1).submit(lambda: 1 / 0), bad=bad - 1)
            time.sleep(0.02)
            u.feed_tick(100.0)
            assert u.FEED[C]["off"] == 100.0 + gap


def test_the_feed_is_asked_only_where_the_contract_is_placed(w):
    """runner がそのチェーンのブロックを見ていない（契約が無い）・試算だけの回し方：頼まない。"""
    u = w.u
    w.feed = quiet_feed(w, [(0.0, 538_000_000)])
    u.RUNNER_CTX = {"alert": False, "crash": False, "heads": {}}
    assert "feed" not in u.step(w.state()) and w.waits == []


def test_wakes_are_limited_per_minute(w):
    u = w.u
    done = ThreadPoolExecutor(1)
    assert u.WAKE_MAX == 120                          # 急落の日のいちばん混んだ 1 分（引き取りと他人の買いで 122 件）でも、ほとんど止めない
    for i in range(u.WAKE_MAX + 10):
        t = 1000.0 + i * 0.4
        u.NEXT[C] = 5e9
        u.WAKE.clear()
        u.FEED.setdefault(C, {"job": None, "n": 0, "bad": 0, "off": 0.0, "at": [], "wakes": 0, "last": []})["job"] = j = done.submit(lambda: {"n": 7, "hits": [{"n": 7, "t": 1.0, "ts": 1, "how": "to", "tx": "0x"}]})
        j.result()
        u.RUNNER_CTX = {"heads": {}}
        u.feed_tick(t)
        assert (C in u.WAKE) == (i < u.WAKE_MAX) == (u.NEXT[C] == 0), i
    assert u.FEED[C]["wakes"] == u.WAKE_MAX and len(u.FEED[C]["last"]) == 5


def test_a_second_sighting_during_a_look_is_not_lost(w, monkeypatch):
    u, st = w.u, w.state()
    monkeypatch.setattr(u, "LOOP_SEC", 1.0)
    w.head = 538_000_009
    w.feed = quiet_feed(w, [(0.3, 538_000_004), (0.35, 538_000_009)])      # 2 つ目は、1 つ目で見に行っている間（0.15 秒）に来る
    real, n = u.read_stock, []

    def slow(*a, **k):
        n.append(time.time())
        time.sleep(0.15)
        return real(*a, **k)
    monkeypatch.setattr(u, "read_stock", slow)
    r = u.step(st)
    assert r["feed"][C]["wakes"] == 2 and len(n) == 3 and n[2] - n[1] < 0.3 and [x["read"] for x in r["feed"][C]["last"]] == [True, True]


def test_failed_reads_after_a_sighting_are_retried_with_a_gap(w, monkeypatch):
    u, st, n = w.u, w.state(), []
    monkeypatch.setattr(u, "LOOP_SEC", 0.5)
    monkeypatch.setattr(u, "WAKE_LOOKS", 3)
    w.feed = quiet_feed(w, [(0.0, 538_000_000)])

    def down(*a, **k):
        n.append(time.time())
        raise u.RpcError({"message": "rate limited"})
    monkeypatch.setattr(u, "read_stock", down)
    u.step(st)
    assert 3 <= len(n) <= 5 and min(b - a for a, b in zip(n[1:], n[2:])) > 0.08 and u.WAKE == {}      # 1 本目は、知らせの前からの見張り


def test_a_failure_during_the_second_looks_keeps_what_was_read(w, monkeypatch):
    """見直しの途中で読めなくても、もう読めている在庫は捨てず、少し空けて見直す。上限まで読めなければ、前の答えで進む（失敗には数えない）。"""
    u, h, n = w.u, 538_000_003, []
    monkeypatch.setattr(u, "LOOP_SEC", 0.6)
    st = w.state()
    u.step(st)                                        # 1 回目の見張りを済ませておく
    real = u.read_stock

    def flaky(*a, **k):
        n.append(time.time())
        if plan.pop(0) if plan else last:
            raise u.RpcError({"message": "busy"})
        return real(*a, **k)
    monkeypatch.setattr(u, "read_stock", flaky)
    w.head, w.feed, plan, last = h, quiet_feed(w, [(0.0, h)]), [False, True, True, False], False
    w.heads_at = [h - 3]
    u.FEED.clear()
    r = u.step(st)
    assert len(n) == 4 and set(r["fail_kind"]) <= {"no_opportunity"} and r["chains"][C]["head"] == h and r["chains"][C]["sec"] < 0.6
    assert r["feed"][C]["last"][-1]["tries"] == 4 and r["feed"][C]["last"][-1]["read"] is True and n[2] - n[1] > 0.09 < n[3] - n[2]
    n.clear()
    w.feed, plan, last = quiet_feed(w, [(0.0, h + 1)]), [False], True      # 1 回読めた後は、ずっと読めない
    u.FEED.clear()
    monkeypatch.setattr(u, "WAKE_LOOKS", 4)
    r = u.step(st)
    assert len(n) == 4 and set(r["fail_kind"]) <= {"no_opportunity"} and r["chains"][C]["head"] == h and r["feed"][C]["last"][-1]["read"] is False and u.WAKE == {}


def test_looking_again_does_not_put_the_chain_to_rest(w, monkeypatch):
    """「遅くて読めないチェーンは 30 秒休み」は、配信が無い時と同じ条件のまま：起きた後の見直しの時間は数えない。1 回の読み取りそのものが遅くて読めない時は、今までどおり休む。"""
    u, h = w.u, 538_000_009
    monkeypatch.setattr(u, "LOOP_SEC", 0.9)
    monkeypatch.setattr(u, "SLOW_SEC", 0.3)
    monkeypatch.setattr(u, "WAKE_SEC", 0.5)
    monkeypatch.setattr(u, "WAKE_LOOKS", 99)
    monkeypatch.setitem(u.CHAINS[C], "min_usd", 0.0)
    real, job, secs = u.read_stock, u.job, []

    def go(look, after, feed=True):
        st, n = w.state(), []
        secs.clear()

        def read(*a, **k):
            n.append(1)
            return look(len(n)) or real(*a, **k)

        def once(sub, chain, t0):                             # 見るのは起きた回の 1 回だけ：同じ 1 周に入ることのある次のふつうの回（PC の混み方しだい）は、空の結果にする
            if secs:
                return sub, u.blank(), False
            secs.append(0.0)
            out = job(sub, chain, t0)
            secs.append(out[1]["chains"][C]["sec"])
            return out
        monkeypatch.setattr(u, "job", once)
        monkeypatch.setattr(u, "read_stock", read)
        monkeypatch.setattr(u, "lots_of", lambda *a: after())
        w.head, w.feed = h - 5, quiet_feed(w, [(0.0, h)]) if feed else None
        for k in u.OWN:
            getattr(u, k).clear()
        u.NEXT[C] = time.time() + (9 if feed else 0)      # 配信で起きた回だけを見る
        r = u.step(st)
        while C not in r["chains"]:                       # 1 周の間に終わらなかった：終わった分が合わさる周まで回す
            r = u.step(st)
        for f in u.JOBS.values():                         # 裏で続いている分を、次の場面に持ち越さない
            f.result()
        return r, C in st["rest"]

    def busy():
        raise u.RpcError({"message": "busy"})

    def slow(sec, ok=True):
        time.sleep(sec)
        return None if ok else busy()
    r, rest = go(lambda i: slow(0.05), busy)              # 0.5 秒見直した後で失敗：休まない（前は休んだ）
    assert rest is False and r["fail_kind"] and max(secs) > 0.45
    assert go(lambda i: slow(0.05, i < 3), busy)[1] is False      # 見直しの途中の失敗が混ざっても同じ
    assert go(lambda i: slow(0.05 if i == 1 else 0.3, i == 1), lambda: slow(0.1, False))[1] is False      # 見直しが 1 回ずつ遅く失敗した後で、その先も失敗
    assert go(lambda i: slow(0.05), lambda: slow(0.4, False))[1] is True      # 見直しの後の所が遅くて失敗：休む
    assert go(lambda i: slow(0.4, False), list)[1] is True        # 1 回目の読み取りが遅くて失敗：休む
    assert go(lambda i: slow(0.4, False), list, feed=False)[1] is True      # 配信なしの時と同じ
    assert go(lambda i: slow(0.05, False), list, feed=False)[1] is False


def test_only_arbitrum_side_reads_carry_the_mark(w, monkeypatch):
    u, got = w.u, []

    class R:
        def json(self):
            return {"result": "0x1"}
    monkeypatch.undo()
    monkeypatch.setattr(u.SESSION, "post", lambda url, json, headers, timeout: got.append((url.rsplit("/", 1)[1], json["method"], headers)) or R())
    for c in (C, "optimism", "base"):
        for m in ("eth_call", "eth_estimateGas", "eth_getLogs", *sorted(u.FEE_READS)):
            u.rpc(c, m, [])
    for c, m, h in got:
        assert h == ({**u.HDR, "X-QD-Fast": "1"} if c == C and m in u.FEE_READS else u.HDR), (c, m)
    assert u.HDR == {"X-QD-Caller": u.NAME, "X-QD-Fresh": "1"} and len(got) == 21


# ---- 練習 ----

def practice(w):
    st = w.state()
    seed = {p: v for p, v in st.items() if p in w.u.SEED}
    return w.u.practice_run(C, seed)


def ticking_feed():
    """1 ブロック 0.25 秒の配信（番号と時刻だけ）。"""
    def answer(p):
        end = time.time() + p[1] / 1000
        while True:
            n = int(time.time() * 4)
            if n > p[0] or time.time() >= end:
                return {"n": n, "t": n / 4 + 0.001, "ts": n // 4, "now": time.time(), "hits": []}
            time.sleep(0.004)
    return answer


def test_practice_measures_the_way_of_the_feed_too(w):
    """2 回目：配信でその秒の最初のブロックが見えた所から依頼まで。前の項目はそのまま。本物の控えには触らない。"""
    u = w.u
    w.feed, w.head = ticking_feed(), 2 ** 40
    out = practice(w)
    assert "why" not in out and "feed_why" not in out and out["input"]["data"] and set(u.FEED_MS) <= set(out), out
    assert out["feed_all_ms"] == pytest.approx(out["feed_lag_ms"] + out["feed_look_ms"] + out["feed_plan_ms"], abs=3) and out["feed_tries"] == 1 and out["feed_lag_ms"] < 60
    assert u.FEED == {} and u.WAKE == {} and all(p[2:] == [] for _, p in w.waits)      # 何かを探すのではなく、次のブロックを待つだけ
    r = {}
    u.practice_note(r, C, out)
    ms = r["practice_ms"][C]
    assert all(ms[k]["n"] == 1 for k in u.PRACTICE_MS + u.FEED_MS) and len(r["practice"]) == 1
    json.dumps(r)


def test_practice_without_the_feed_keeps_the_old_items_and_says_why(w):
    u = w.u
    out = practice(w)
    assert "no pending feed" in out["feed_why"] and "why" not in out and "all_ms" in out and not set(u.FEED_MS) & set(out)
    r = {}
    u.practice_note(r, C, out)
    assert r["practice_ms"][C]["done"] == 1 and not set(u.FEED_MS) & set(r["practice_ms"][C])


def test_practice_of_the_feed_stops_with_the_alert(w, monkeypatch):
    u = w.u
    monkeypatch.setitem(u.TRY, "stop", False)
    tick = ticking_feed()

    def answer(p):
        u.TRY["stop"] = True                          # 1 回目が終わった後に警報が出た
        return tick(p)
    w.feed = answer
    out = practice(w)
    assert not any(k.startswith("feed_") for k in out) and "all_ms" in out and "why" not in out
    monkeypatch.setitem(u.TRY, "stop", False)


# ---- 練習の標本は state に残る ----

def sample(i, feed=False, why=None):
    """練習 1 回の結果（practice_run の答えの形）。数字は i ごとに変える。"""
    out = {"ref_ms": 10 + i % 7 / 10, "lag_ms": 500 + i * 37 % 191, "poll_ms": 30 + i % 11}
    if why:
        return {**out, "why": f"{why} {i}"}
    out.update(look_ms=60 + i % 13, plan_ms=200 + i * 53 % 170, wait_ms=180 + i % 60, rounds=1 + i % 2, calls=13, looks=1, own_ms=20 + i % 10, stock_usd=285_000.5, net_usd=9000.25, hops=2, gas_src="node", all_ms=700 + i * 71 % 300,
               input={"chain": C, "data": "0x%x" % i})
    return {**out, **({"feed_all_ms": 600 + i * 31 % 250, "feed_lag_ms": 380 + i % 40, "feed_look_ms": 60 + i % 90, "feed_plan_ms": 150 + i % 80, "feed_tries": 1 + i % 3} if feed else {"feed_why": "配信が進まない"})}


def again(name, st):
    """単位のファイルが読み直された所：中の控えは新しく、state は runner が保存した JSON から。"""
    u, now = P.load(name, "arb_again"), [1_798_700_000.0]
    u.clock = lambda: now[0]
    u.now = now
    return u, json.loads(json.dumps(st))


def ended(u, st, chain, out):
    """練習が 1 回終わった後の、本物の step の終わり。→ その回の成績"""
    f = Future()
    f.set_result(dict(out))
    u.TRY.update(job=f, chain=chain)
    r = copy.deepcopy(P.QUIET)
    u.practice_tick(st, r)
    return r


def board_before(u, since, rows):
    """直す前の式（標本を丸ごと、単位の中だけに持つ）。成績表の意味と形が変わっていないかの見本。"""
    return {"since": since, **{c: {
        "n": len(rs), "done": sum("why" not in x for x in rs), **{k: u.pct([x[k] for x in rs if k in x and "why" not in x]) for k in u.PRACTICE_MS},
        **{k: u.pct([x[k] for x in rs if k in x]) for k in u.FEED_MS if any(k in x for x in rs)},
        "fails": [x for x in rs if "why" in x][-3:], "last": rs[-1]} for c, rs in rows.items()}}


@pytest.mark.parametrize("name", UNITS)
def test_samples_go_on_after_the_file_is_read_again(name):
    """何度読み直されても、成績表は「1 度も読み直されず、標本を丸ごと持っていた時」と同じ。直近 300 件まで。state には数字だけが残り、大きくならない。"""
    rnd, mine, (u, st) = random.Random(1231), {}, again(name, {})
    since, big = None, 0
    for i in range(1500):
        chain = C if rnd.random() < 0.55 else "optimism"
        kind = 0.05 if i < 4 else 0.5 if 500 < i < 1250 else rnd.random()      # 始めは失敗だけ。途中の長い間は失敗なし＝前の失敗が、数える範囲から出ていく
        out = {"stopped": True, "why": "practice stopped"} if kind < 0.03 else sample(i, why="依頼ができない") if kind < 0.1 else sample(i, feed=chain == C and rnd.random() < 0.9)
        u.now[0] += 150
        since = since or round(u.now[0])              # 数え始め＝控えが空だった最初の回
        r = ended(u, st, chain, out)
        if "stopped" in out:
            assert "practice_ms" not in r
        else:
            keep = {k: v for k, v in out.items() if k != "input"}
            mine[chain] = [*mine.get(chain, []), {"at": time.strftime("%m-%d %H:%M", time.gmtime(u.now[0] + 9 * 3600)), **keep}][-300:]
            if i < 40 or i % 25 == 0 or i > 1450:
                assert json.dumps(r["practice_ms"]) == json.dumps(board_before(u, since, mine)), i
        big = max(big, len(json.dumps(st)))
        if rnd.random() < 0.03:                       # 読み直し（控えは空、時計は続き）
            at = u.now[0]
            u, st = again(name, st)
            u.now[0] = at
            assert u.TRY["rows"] == {}
    assert set(st) == {"practice_log"} and all(len(v) == 300 for v in mine.values()) and big < 40_000, big
    log = st["practice_log"]
    assert set(log) == {"v", "since", "rows", "fails", "last"} and set(log["rows"]) == {C, "optimism"}
    for c, text in log["rows"].items():
        rows = json.loads(text)
        assert len(rows) == 300 and {len(x) for x in rows} <= {0, len(u.PRACTICE_MS), len(u.LOG_KEYS)} and all(type(x) in (int, float) for y in rows for x in y), c
    assert all(len(v) <= 3 for v in log["fails"].values())


@pytest.mark.parametrize("name", UNITS)
def test_a_changed_mark_or_a_broken_log_starts_from_empty(name, tmp_path):
    u, st = again(name, {})
    for i in range(5):
        r = ended(u, st, C, sample(i, feed=True))
    assert r["practice_ms"][C]["n"] == 5
    src = (ROOT / "bots" / name / "unit.py").read_text(encoding="utf-8")
    for k, (a, b) in enumerate((("\nPRACTICE_VER = 1 ", "\nPRACTICE_VER = 2 "), (", 51, 200 * 10 ** 18)", ", 51, 300 * 10 ** 18)"), ('"feed_plan_ms", "feed_tries")', '"feed_tries", "feed_plan_ms")'))):      # 版・練習の中身・数字の並び
        assert src.count(a) == 1, a
        (tmp_path / f"u{k}.py").write_text(src.replace(a, b), encoding="utf-8")
        s = P.importlib.util.spec_from_file_location(f"{name}_mark{k}", tmp_path / f"u{k}.py")
        v = P.importlib.util.module_from_spec(s)
        s.loader.exec_module(v)
        got, t = json.loads(json.dumps(st)), v.clock()
        r = ended(v, got, C, sample(9))
        assert r["practice_ms"][C]["n"] == 1 and r["practice_ms"]["since"] >= round(t) and got["practice_log"]["v"] == v.LOG_MARK != u.LOG_MARK, a
    good = st["practice_log"]
    assert ended(*again(name, st), C, sample(9))["practice_ms"][C]["n"] == 6
    for bad in (None, 5, "x", [], {}, {"v": good["v"]}, {**good, "since": None}, {**good, "rows": [1]}, {**good, "fails": 5}, {**good, "last": None}, *({**good, "rows": {C: x}} for x in ("[[1,2", "5", "{}", '[["a"]]', "[5]", '"abc"', 7, None))):
        u, got = again(name, {"practice_log": bad})
        r = ended(u, got, C, sample(9))
        assert r["practice_ms"][C]["n"] == r["practice_ms"][C]["done"] == 1 and r["practice_ms"][C]["fails"] == [], bad
        assert ended(u, got, C, sample(10, why="x"))["practice_ms"][C]["n"] == 2


def test_the_real_step_keeps_the_samples_in_its_state(w, monkeypatch):
    """本物の step を runner と同じ形（state を JSON にして渡し、保存する）で回す：増えるのは practice_log だけ。練習に渡す分には入らない。読み直した後の 1 件目は 2 件目と数える。"""
    u, seeds = w.u, []
    monkeypatch.setattr(u, "practice_tick", TICKS[u.NAME])
    real = u.practice_run
    monkeypatch.setattr(u, "practice_run", lambda chain, seed: seeds.append(json.loads(json.dumps(seed))) or real(chain, seed))
    w.feed, w.head, st = ticking_feed(), 2 ** 40, w.state()
    keys = None
    for sec in (0, 61, 0):
        w.shift += sec
        st = json.loads(json.dumps(st))
        r = u.step(st)
        keys = keys or set(st)
        if u.TRY["job"]:
            u.TRY["job"].result(10)
    assert "practice_err" not in r and set(st) == keys and "practice_log" in keys and [set(x) for x in seeds] == [set(u.SEED)]
    ms = r["practice_ms"]
    assert ms[C]["n"] == ms[C]["done"] == 1 and all(ms[C][k]["n"] == 1 for k in u.LOG_KEYS) and ms["since"] == st["practice_log"]["since"]
    (row,) = json.loads(st["practice_log"]["rows"][C])
    assert row == [ms[C]["last"][k] for k in u.LOG_KEYS]
    v, st = again(u.NAME, st)
    r = ended(v, st, C, sample(3, why="読めない"))
    assert (r["practice_ms"][C]["n"], r["practice_ms"][C]["done"], r["practice_ms"]["since"]) == (2, 1, ms["since"]) and [x["why"] for x in r["practice_ms"][C]["fails"]] == ["読めない 3"]


def test_both_units_carry_the_same_text_and_stay_self_contained():
    import ast
    src = {n: (ROOT / "bots" / n / "unit.py").read_text(encoding="utf-8") for n in UNITS}
    part = {n: {f.name: ast.get_source_segment(s, f) for f in ast.parse(s).body if isinstance(f, ast.FunctionDef)} for n, s in src.items()}
    a, b = (part[n] for n in UNITS)
    for f in ("awake", "feed_tick", "practice_log", "practice_rows", "practice_note"):      # ほかの関数は、12-31 に fb_sweep_comet だけ Base の道が入って違う（test_base_fast_path_1231.py）
        assert a[f] == b[f], f
    from agents_ds import builder
    for n, s in src.items():
        assert builder.check_code(s) == ["使えない import: concurrent.futures"] and "sendRawTransaction" not in s and MODS[n].FEED_ON == {"arbitrum"}, n
        assert "0x" + MODS[n].S_ABSORB.hex() == ABSORB
