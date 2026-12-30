"""12-23：中継は、本番の送信を提供元の全部に同時に出す（毎秒の上限の空きを待たない）。"""
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quantdesk.agentdesk import rpc_relay as rr  # noqa: E402

RAW = "0x02c0"


def _router(**kw):
    ps = [rr.Provider(name=n, chains=["polygon"], url="http://x", rps=1, monthly=10 ** 6, lanes=lanes) for n, lanes in
          (("a", ["live", "paper"]), ("b", ["live"]), ("c", ["paper"]))]
    return rr.Router(ps, **kw)


def _call(r, send, lane="live", method="eth_sendRawTransaction"):
    return r.call(lane, "polygon", method, [RAW], send)


def test_goes_to_every_live_provider_and_returns_the_first():
    r, asked = _router(), []

    def send(p, body):
        asked.append(p.name)
        time.sleep(0.3 if p.name == "a" else 0)
        return {"result": "0x" + p.name}, 1.0
    for p in r.providers:                      # 毎秒の上限を使い切っていても待たない
        p.window.append(r.clock())
    t = time.time()
    assert _call(r, send)["result"] == "0xb" and time.time() - t < 0.25
    time.sleep(0.35)
    assert sorted(asked) == ["a", "b"] and r.stats()["sent_first"] == {"b": 1} and r.rps_wait_by == {}


def test_one_failure_is_hidden_and_all_failures_are_reported():
    r = _router()

    def half(p, body):
        if p.name == "b":
            raise TimeoutError
        time.sleep(0.05)
        return {"result": "0xok"}, 1.0
    assert _call(r, half)["result"] == "0xok"
    assert "nonce too low" in _call(r, lambda p, b: ({"error": {"code": -32000, "message": "nonce too low"}}, 1.0))["error"]["message"]


def test_already_known_means_sent():
    from Crypto.Hash import keccak
    out = _call(_router(), lambda p, b: ({"error": {"code": -32000, "message": "already known"}}, 1.0))
    assert out["result"] == "0x" + keccak.new(digest_bits=256, data=bytes.fromhex("02c0")).hexdigest()


def test_reads_and_paper_are_unchanged():
    r, asked = _router(), []
    send = lambda p, b: asked.append(p.name) or ({"result": "0x1"}, 1.0)  # noqa: E731
    _call(r, send, method="eth_gasPrice")
    assert len(asked) == 1
    r2, asked[:] = _router(), []
    _call(r2, send, lane="paper")
    assert len(asked) == 1


# ---- 12-30：続けて何本も出すとき（X-QD-Fan）は、枠の空いている口だけに出す ----
def _five(**kw):
    ps = [rr.Provider(name=n, chains=["polygon"], url="http://x", rps=r, monthly=10 ** 6, lanes=["live"]) for n, r in
          (("a", 12), ("b", 4), ("c", 4), ("d", 4), ("e", 4))]
    return rr.Router(ps, **kw)


def test_fan_uses_the_emptiest_doors_only():
    r, asked = _five(), []
    send = lambda p, b: asked.append(p.name) or ({"result": "0xok"}, 1.0)  # noqa: E731
    now = r.clock()
    use = {"a": 9, "b": 0, "c": 3, "d": 1, "e": 2}      # この 1 秒に使った数（a は 12 のうち 9）
    for p in r.providers:
        p.window.extend([now - 5.0] * 3 + [now] * use[p.name])      # 1 秒より前の分は数えない
    assert r.call("live", "polygon", "eth_sendRawTransaction", [RAW], send, fan=3)["result"] == "0xok"
    time.sleep(0.05)
    assert sorted(asked) == ["b", "d", "e"]
    assert {p.name: len(p.window) for p in r.providers}["a"] == 9      # 出さなかった口の枠は減らない
    asked.clear()
    r.call("live", "polygon", "eth_sendRawTransaction", [RAW], send)      # 印の無い送信（送る係など）は、今までどおり全部の口
    time.sleep(0.05)
    assert sorted(asked) == ["a", "b", "c", "d", "e"]


def test_fan_goes_to_the_rest_when_the_chosen_doors_refuse():
    r, asked = _five(), []

    def send(p, b):
        asked.append(p.name)
        return ({"result": "0xok"} if p.name == "a" else {"error": {"code": -32000, "message": "busy"}}), 1.0
    now = r.clock()
    r.providers[0].window.extend([now] * 11)
    assert r.call("live", "polygon", "eth_sendRawTransaction", [RAW], send, fan=2)["result"] == "0xok"
    assert "a" in asked and len(asked) > 3
    known = r.call("live", "polygon", "eth_sendRawTransaction", [RAW], lambda p, b: ({"error": {"message": "already known"}}, 1.0), fan=2)
    assert "result" in known                     # もう届いている：残りの口には出し直さない


def test_the_sends_that_follow_go_to_the_same_doors():
    """番号の続く取引が別々の口に散ると、前の番号が届くまで、その口は後の番号を隣に配らない。続きは、枠を超えても同じ口へ。"""
    t, r, asked = [100.0], _five(clock=lambda: t[0]), []
    send = lambda p, b: (asked.append(p.name), ({"result": "0xok"}, 1.0))[1]  # noqa: E731

    def go(fn=send, fan=3):
        asked.clear()
        res = r.call("live", "polygon", "eth_sendRawTransaction", [RAW], fn, fan=fan)
        time.sleep(0.03)
        return res, sorted(asked)
    r.providers[0].window.extend([t[0]] * 11)      # 速い口は、読み取りで埋まっている
    for i in range(12):
        assert go()[1] == ["b", "c", "d"], i
        t[0] += 0.02
    t[0] += rr.FAN_KEEP_SEC + 0.1                # 間が空けば、また空いている口から選ぶ
    r.providers[1].window.extend([t[0]] * 4)
    assert "b" not in go()[1]
    # 断った口には、その番号が無い：続きを出す先から外す（もう届いていた、という断りなら外さない）
    kept = r.fan_last["polygon"][1]
    bad, known = kept[0], kept[1]

    def some(p, b):
        asked.append(p.name)
        time.sleep(0.01 if p.name in (bad, known) else 0)
        return {bad: {"error": {"code": 429, "message": "too many requests"}}, known: {"error": {"code": -32000, "message": "already known"}}}.get(p.name, {"result": "0xok"}), 1.0
    assert go(some)[0]["result"] == "0xok"
    assert set(r.fan_last["polygon"][1]) == set(kept) - {bad}
    assert bad not in go()[1] and known in asked


def test_doors_that_are_behind_or_stale_come_last():
    r, asked = _five(), []
    now = r.clock()
    for p in r.providers:
        if p.name in ("c", "d"):
            (p.behind_at if p.name == "c" else p.stale_at)["polygon"] = now      # 使っていないので、枠はいちばん空いている
        else:
            p.window.append(now)
    r.call("live", "polygon", "eth_sendRawTransaction", [RAW], lambda p, b: (asked.append(p.name), ({"result": "0xok"}, 1.0))[1], fan=3)
    time.sleep(0.03)
    assert sorted(asked) == ["a", "b", "e"]


def test_no_answer_from_a_chosen_door_is_not_hidden_by_the_refusals_of_the_rest():
    """絞った口の 1 つが返事をしないまま受け取っていて、残りに出し直した答えが「番号はもう使われた」でも、断りとは伝えない（送る側が、送れなかったことにしてガス代を数え漏らさないように）。"""
    r, lock, n = _five(), threading.Lock(), []

    def send(p, b):
        with lock:
            n.append(p.name)
            if len(n) == 1:
                raise TimeoutError
            return {"error": {"code": -32000, "message": "busy" if len(n) <= 3 else "nonce too low: next nonce 8, tx nonce 7"}}, 1.0
    res = r.call("live", "polygon", "eth_sendRawTransaction", [RAW], send, fan=3)
    assert len(n) > 3 and res["error"]["data"] == "no_answer"


def test_fan_prefers_the_doors_that_usually_answer_fast():
    """12-30：枠の空いた順だけだと、空いているのは遅い口ばかりだった。速い口が足りないときだけ、遅い口にも出す。"""
    ps = [rr.Provider(name=n, chains=["polygon"], url="http://x", rps=4, monthly=10 ** 6, lanes=["live"]) for n in "abcde"]
    r, asked, now = rr.Router(ps), [], None
    now = r.clock()
    for p, ms, used in zip(ps, (40.0, 90.0, 99.0, 220.0, 0.0), (3, 2, 1, 0, 0)):      # e はまだ測っていない
        p.lat_ew = ms
        for _ in range(used):
            p.window.append(now)
    send = lambda p, b: (asked.append(p.name), ({"result": "0xok"}, 1.0))[1]  # noqa: E731
    r.call("live", "polygon", "eth_sendRawTransaction", [RAW], send, fan=3)
    time.sleep(0.05)
    assert sorted(asked) == ["a", "b", "c"] and set(r.fan_last["polygon"][1]) == {"a", "b", "c"}
    ps[0].lat_ew = 400.0                              # 続きの番号は、速さが変わっても同じ口へ（番号が散ると配られない）
    asked.clear()
    r.call("live", "polygon", "eth_sendRawTransaction", [RAW], send, fan=3)
    time.sleep(0.05)
    assert sorted(asked) == ["a", "b", "c"]
    r.fan_last.clear()                                # 間が空いた後は、速い 2 つと、残りは空いている所
    asked.clear()
    r.call("live", "polygon", "eth_sendRawTransaction", [RAW], send, fan=3)
    time.sleep(0.05)
    assert sorted(asked)[:2] == ["b", "c"] and sorted(asked)[2] in ("d", "e")


def test_fan_mark_is_read_and_passed_on():
    src = (Path(__file__).resolve().parents[1] / "quantdesk/agentdesk/rpc_relay.py").read_text(encoding="utf-8")
    assert '"X-QD-Head", "X-QD-Fan", "X-QD-Cut")' in src and 'self.headers.get("X-QD-Fan")' in src and 'cut_of(self.headers.get("X-QD-Cut"))' in src      # 係に分けて渡すときも消えない


# ---- 12-30：1 つの口を待つ長さを、呼び出し元が決める（X-QD-Cut） ----
def _cut_relay(slow, names=(("main", 10 ** 9), ("pub_a", 10 ** 6))):
    """slow(名前, 何本目) が True なら、その 1 本は待っても答えが無い。数なら、答えるまでの秒。"""
    now, asked, count = [100.0], [], {}

    def http(p, body, timeout):
        count[p.name] = n = count.get(p.name, 0) + 1
        asked.append((p.name, round(timeout, 3)))
        d = slow(p.name, n)
        d = d if type(d) is float else timeout if d else 0.02
        now[0] += min(d, timeout)
        if d >= timeout:
            raise TimeoutError
        return {"result": "0x1"}, d * 1000
    ps = [rr.Provider(name=n, chains=["polygon"], url="http://x", rps=50, monthly=m, lanes=["live"]) for n, m in names]
    r = rr.Router(ps, clock=lambda: now[0], sleep=lambda s: now.__setitem__(0, now[0] + s))
    ask = lambda cut, method="eth_blockNumber": r.call("live", "polygon", method, [], rr.send_within("live", cut, http), fresh=True)  # noqa: E731
    return r, {p.name: p for p in ps}, now, asked, ask


def test_one_slow_answer_is_asked_again_at_the_same_door():
    """最初の版は 1 本遅いだけで口ごと 3 秒休ませた。その口だけがまとめた試算に答えるとき、割れた 12 人のうち 2 人にしか出せなかった（手元の再現）。"""
    assert [rr.cut_of(v) for v in ("1.5", "2", "0", None, "", "-1", "1.25", "abc", "12")] == [1.5, 2.0, 0.3] + [rr.SEND_TIMEOUT] * 6
    r, p, now, asked, ask = _cut_relay(lambda name, n: name == "main" and n == 1)
    assert ask(0.8)["result"] == "0x1" and asked == [("main", 0.8), ("main", 1.2)]      # 同じ口に、少し長めに 1 回だけ
    m = p["main"]
    assert (m.errors["cut"], m.cuts, m.cooldown_until, m.fail) == (1, 0, 0.0, 0.0) and round(now[0], 2) == 100.82      # 休ませない・失敗に数えない


def test_a_hanging_door_is_left_after_the_callers_limit():
    """前：公開ノードでない口は live でも 8 秒待ち、急落のブロックで最初の送信が約 11 秒遅れた（手元の再現）。"""
    r, p, now, asked, ask = _cut_relay(lambda name, n: name == "main")
    m = p["main"]
    assert ask(0.4)["result"] == "0x1" and asked == [("main", 0.4), ("main", 0.6), ("pub_a", 0.4)]      # 続けて 2 回答えが無い → 次の口へ
    assert m.errors["cut"] == 2 and m.cooldown_until == 104.0 and m.fail > 0      # 3 秒休ませる
    asked.clear()
    assert ask(0.4)["result"] == "0x1" and asked == [("pub_a", 0.4)]
    now[0], asked[:] = 105.0, []
    assert ask(0.4)["result"] == "0x1" and asked == [("main", 0.4), ("pub_a", 0.4)] and round(m.cooldown_until, 2) == 111.4      # 休み明けも答えなければ、聞き直さずに倍休ませる
    now[0], asked[:] = 120.0, []
    assert ask(rr.SEND_TIMEOUT)["result"] == "0x1" and asked == [("main", 8.0), ("pub_a", rr.LIVE_PUB_TIMEOUT)] and m.errors["timeout"] == 1      # 合図が無ければ、今までどおり
    assert m.cooldown_until == 128.0 + 20 * 4


def test_requests_waiting_in_the_same_jam_count_once():
    r, p, now, _, _ = _cut_relay(lambda name, n: False)
    m = p["main"]
    now[0] = 100.4
    assert r.report_cut(m, 100.0) is True and (m.cuts, m.cut_at) == (1, 100.4)      # 1 本目：同じ口に聞き直す
    now[0] = 100.8
    assert r.report_cut(m, 100.0) is False and m.cuts == 1 and m.cooldown_until == 0.0      # 一緒に待っていた分：数えない。1 本が様子を見ている間は、ほかの口へ
    m.cuts = 0
    assert r.report_cut(m, 100.1) is True and m.cuts == 0      # その後に答えが返っていれば、同じ口へ
    now[0] = 101.5
    assert r.report_cut(m, 100.9) is True and r.report_cut(m, 101.5) is False and m.cuts == 2 and m.cooldown_until == 104.5      # 答えの無いまま、後から聞いた分も切れた
    assert r.report_cut(m, 100.9) is False      # 休んでいる間は聞き直さない


def test_the_only_door_is_asked_again():
    """ほかに答えられる口が無ければ、公開ノードでも、見切った所に 1 回だけ聞き直す（2 回目も切れたら、断りを返す）。"""
    r, p, now, asked, ask = _cut_relay(lambda name, n: n == 1, names=(("pub_a", 10 ** 6),))
    assert ask(0.8)["result"] == "0x1" and asked == [("pub_a", 0.8), ("pub_a", 1.2)]
    r, p, now, asked, ask = _cut_relay(lambda name, n: True, names=(("pub_a", 10 ** 6),))
    assert "no capacity" in ask(0.8)["error"]["message"] and asked == [("pub_a", 0.8), ("pub_a", 1.2)]
    # ほかの公開ノードがあれば、そちらを先に
    r, p, now, asked, ask = _cut_relay(lambda name, n: name == "pub_a", names=(("pub_a", 10 ** 7), ("pub_b", 10 ** 6)))
    p["pub_a"].lat_ew, p["pub_b"].lat_ew = 20.0, 90.0
    assert ask(0.8)["result"] == "0x1" and asked == [("pub_a", 0.8), ("pub_b", 0.8)]


def test_a_door_that_is_always_slow_for_one_method_goes_last_for_a_while():
    """「まとめた試算」だけが毎回 0.9 秒かかると、毎回「見切り 0.8 ＋ 聞き直し 0.9 秒」をくり返し、割れた 12 人の 1 人にも間に合わなかった（手元の再現で 0 → 1,241 ドル）。"""
    late = [0.9]
    r, p, now, asked, ask = _cut_relay(lambda name, n: late[0] if name == "main" else 0.02)

    def go(cut=0.8, method="eth_simulateV1"):
        asked.clear()
        assert ask(cut, method)["result"] == "0x1"
        return asked
    assert go() == [("main", 0.8), ("main", 1.2)]      # 聞き直しても 0.8 秒を超えた：たまたまではない
    assert go() == [("pub_a", 0.8)] and p["main"].cooldown_until == 0.0      # 30 秒は、ほかの口から（休ませない）
    late[0] = 0.02
    assert go(method="eth_call") == [("main", 0.8)] and go(rr.SEND_TIMEOUT) == [("main", 8.0)]      # ほかの方法・急がない呼び出しは今までどおり
    late[0], p["pub_a"].cooldown_until = 0.9, now[0] + 5
    assert go() == [("main", 1.2)]                # ほかに空いた口が無い：はじめから長く待つ
    now[0] += 31
    assert go() == [("main", 0.8), ("main", 1.2)] and go() == [("pub_a", 0.8)]      # 30 秒たったら確かめ直す
    late[0], p["pub_a"].cooldown_until = 0.02, now[0] + 5
    assert go() == [("main", 1.2)] and go() == [("main", 0.8)]      # 速く答えたら、印を消す


def test_a_hurried_caller_gets_the_fastest_public_door():
    r, p, now, asked, ask = _cut_relay(lambda name, n: False, names=(("pub_a", 10 ** 6), ("pub_b", 10 ** 6), ("pub_c", 10 ** 6)))
    p["pub_a"].lat_ew, p["pub_b"].lat_ew, p["pub_c"].lat_ew = 400.0, 110.0, 150.0
    p["pub_b"].used_month, p["pub_c"].used_month = 5 * 10 ** 5, 10 ** 5
    assert ask(0.8)["result"] == "0x1" and ask(rr.SEND_TIMEOUT)["result"] == "0x1" and [x[0] for x in asked] == ["pub_b", "pub_a"]      # 合図が無ければ、今までどおり残りの枠の多い所から
    # 主な口があれば、速さに関わらずそちらが先
    r, p, now, asked, ask = _cut_relay(lambda name, n: False)
    p["main"].lat_ew, p["pub_a"].lat_ew = 300.0, 10.0
    assert ask(0.8)["result"] == "0x1" and [x[0] for x in asked] == ["main"]


# ---- 12-30：1 回に使えるガスの合計を超えた試算の断り ----
GAS_ERR = {"error": {"code": -38013, "message": "err: intrinsic gas too low: have 9116, want 28180 (supplied gas 9116)"}}


def test_a_simulation_over_the_gas_cap_goes_to_another_door_and_is_remembered():
    ps = [rr.Provider(name=n, chains=["polygon"], url="http://x", rps=50, monthly=m, lanes=["live"]) for n, m in (("small", 10 ** 9), ("big", 10 ** 6))]
    r, asked = rr.Router(ps), []

    def send(p, body):
        asked.append(p.name)
        n = len(body["params"][0]["blockStateCalls"][0]["calls"])
        return (GAS_ERR if p.name == "small" and n > 60 else {"result": [n]}), 1.0

    def ask(n):
        asked.clear()
        return r.call("live", "polygon", "eth_simulateV1", [{"blockStateCalls": [{"calls": ["x" * 50] * n}]}, "latest"], send)
    ps[1].used_month = 10 ** 5                   # 残りの枠が多い small が、いつも先に選ばれる
    assert ask(10)["result"] == [10] and asked == ["small"]
    assert ask(80)["result"] == [80] and asked == ["small", "big"]      # 断られたので、ほかの口へ
    assert ask(90)["result"] == [90] and asked == ["big"]      # 覚えたので、その大きさからは聞かない
    assert ask(11)["result"] == [11] and asked == ["small"]      # 小さい試算は今までどおり
    assert not r._known_refusers("polygon", None, False, "eth_call", 10 ** 6)      # ほかの方法の大きな要求は避けない
    # どの口も断るなら、断りをそのまま返す（bot が半分ずつ聞き直す）
    r2 = rr.Router([rr.Provider(name="s", chains=["polygon"], url="http://x", rps=50, monthly=10 ** 6, lanes=["live"])])
    assert "supplied gas" in r2.call("live", "polygon", "eth_simulateV1", [{"blockStateCalls": []}], lambda p, b: (GAS_ERR, 1.0))["error"]["message"]
    # ほかの方法・ほかの「intrinsic gas too low」（呼び出し側の誤り）は回さない
    assert not rr.is_slow_error(GAS_ERR["error"], "eth_call")
    assert not rr.is_slow_error({"code": -38013, "message": "err: intrinsic gas too low: have 5, want 21000 (supplied gas 3000000)"}, "eth_simulateV1")
