"""12-26：送る前の読み取りを、速い順に 3 か所へ同時に聞いて最初の成功を使う（X-QD-Race）。"""
import time

from quantdesk.agentdesk import rpc_relay as rr


def _router(names, **kw):
    ps = [rr.Provider(name=n, url="http://x/" + n, chains=["base"], lanes=["live"], rps=50, monthly=10 ** 6, **kw) for n in names]
    return rr.Router(ps)


def _send(table, log):
    def send(p, body):
        log.append(p.name)
        sec, res = table[p.name]
        time.sleep(sec)
        if isinstance(res, Exception):
            raise res
        return dict(res), sec * 1000
    return send


OK = {"result": "0x1"}


def test_first_success_wins_and_slow_one_is_dropped_next_time():
    r, log = _router(["a", "b", "c", "d"]), []
    t = {"a": (0.5, OK), "b": (0.01, {"result": "0x2"}), "c": (0.05, OK), "d": (0.02, OK)}
    t0 = time.time()
    assert r.race("live", "base", "eth_call", [], _send(t, log))["result"] in ("0x2", "0x1")
    assert time.time() - t0 < 0.3 and len(log) == rr.RACE_N
    time.sleep(0.6)
    log.clear()
    for _ in range(2):
        r.race("live", "base", "eth_call", [], _send(t, log))
        time.sleep(0.1)
    assert "a" not in log[-3:]


def test_revert_waits_for_a_success_elsewhere():
    rev = {"error": {"code": 3, "message": "execution reverted"}}
    r, log = _router(["a", "b", "c"]), []
    assert r.race("live", "base", "eth_call", [], _send({"a": (0.0, rev), "b": (0.05, OK), "c": (0.0, rev)}, log))["result"] == "0x1"
    assert r.race("live", "base", "eth_call", [], _send({"a": (0.0, rev), "b": (0.0, rev), "c": (0.0, rev)}, log))["error"]["code"] == 3


def test_falls_back_when_nobody_answers_or_only_one_is_left():
    bad = {"error": {"code": -32601, "message": "method not found"}}
    r, log = _router(["a", "b", "c"]), []
    assert r.race("live", "base", "eth_simulateV1", [], _send({k: (0.0, bad) for k in "abc"}, log)) is None
    assert _router(["a"]).race("live", "base", "eth_call", [], _send({"a": (0.0, OK)}, log)) is None
    assert "eth_sendRawTransaction" not in rr.RACE_OK and "eth_getLogs" not in rr.RACE_OK


def _watch_router():
    P = rr.Provider
    return rr.Router([P("small", ["base"], "http://x", 50, 3_000_000, ["live", "paper"]), P("slow", ["base"], "http://x", 50, 30_000_000, ["paper"]),
                      P("quick", ["base"], "http://x", 50, 30_000_000, ["paper"]), P("flash", ["base"], "http://x", 50, 60_000_000, ["live"], pending=True)])


MS = {"small": 5.0, "slow": 300.0, "quick": 30.0, "flash": 24.0}


def _call(r, log, lane="unit", fresh=True, err=None):
    def send(p, body):
        log.append(p.name)
        return dict((err or {}).get(p.name) or OK), MS[p.name]
    return r.call(lane, "base", "eth_call", [{"to": "0x1", "data": hex(len(log) + 1000)}, "latest"], send, fresh=fresh)


def test_watch_reads_go_to_the_fastest_big_quota_provider():
    r, log = _watch_router(), []
    for _ in range(12):
        _call(r, log)
    assert set(log[-6:]) == {"flash"} and "small" not in log               # 枠の小さい所（本番の確認用）は使わない
    log.clear()
    for _ in range(6):
        _call(r, log, fresh=False)
    assert "flash" not in log                                              # ふつうの読み取りの選び方は変わらない
    log.clear()
    _call(r, log, lane="paper")
    assert log[0] != "flash"


def test_provider_that_says_it_is_behind_is_dropped():
    r, log = _watch_router(), []
    r.head_seen["base"] = 75_194_119
    late = {"flash": {"error": {"code": -32603, "message": "state at block #75193937 is not available, block has not been executed yet (latest executed: #75193194)"}}}
    for _ in range(4):
        _call(r, log, err=late)
    assert log.count("flash") == 1 and "base" in next(p for p in r.providers if p.name == "flash").behind_at


def test_pending_window_keeps_a_small_room_for_live():
    """見張りは確定前の窓口をほぼ使い切ってよいが、本番の送る前の確認（3 本）の分は必ず残す。"""
    clk = [1000.0]
    p = rr.Provider("flash", ["base"], "http://x", 30, 60_000_000, ["live"], pending=True)
    r = rr.Router([p], clock=lambda: clk[0])
    r.live_real["base"] = clk[0]
    n = 0
    while r.pick("unit", "base", "eth_call") is p and n < 40:
        p.window.append(clk[0])
        n += 1
    assert 24 <= n <= 27
    for _ in range(3):
        assert r.pick("live", "base", "eth_call") is p
        p.window.append(clk[0])


def test_late_state_is_asked_again_and_that_provider_rests():
    """12-26：見張りの答えの中のブロックの時刻が古ければ、別の提供元に聞き直す（遅れてもエラーを出さない提供元）。"""
    r, log = _watch_router(), []
    word = lambda t: {"result": "0x" + "00" * 32 + f"{int(t):064x}"}  # noqa: E731

    def send(p, body):
        log.append(p.name)
        return word(time.time() - (150 if p.name == "quick" else 0)), MS[p.name]
    ask = lambda tag, i: r.call("unit", "base", "eth_call", [{"to": "0x1", "data": hex(i)}, tag], send, fresh=True, time_at=1)      # noqa: E731
    flash = next(p for p in r.providers if p.name == "flash")
    flash.cooldown_until = r.clock() + 999                                  # 確定前の窓口が混んでいる：ふつうの提供元に戻る
    for i in range(6):
        assert time.time() - int(ask("pending", i)["result"][66:], 16) < 5
    assert log.count("quick") == 1 and next(p for p in r.providers if p.name == "quick").errors["stale"] == 1
    r2 = _watch_router()
    assert r2.call("unit", "base", "eth_call", [{"to": "0x1"}, "latest"], lambda p, b: (word(time.time() - 500), 5.0), fresh=True, time_at=1)["result"]      # 全部が古ければ、そのまま返す（単位の側で捨てる）


def test_age_of_the_watched_state_is_counted_per_provider():
    """12-26：最新を読んだ答えの古さを、提供元ごとに数える（どこがいちばん新しいかをサーバーで比べるため）。確定前は番号が 1 つ先なので混ぜない。"""
    r = _watch_router()
    send = lambda p, b: ({"result": "0x" + "00" * 32 + f"{int(time.time()) - 1:064x}"}, MS[p.name])  # noqa: E731
    for i in range(4):
        r.call("unit", "base", "eth_call", [{"to": "0x1", "data": hex(i)}, "latest"], send, fresh=True, time_at=1)
    r.call("unit", "base", "eth_call", [{"to": "0x1", "data": "0x99"}, "pending"], send, fresh=True, time_at=1)
    ages = [p["age"] for p in r.stats()["providers"]]
    assert sum(a[0] for a in ages) == 4 and all(1.0 <= a[1] <= 2.5 for a in ages if a[0]), ages


def test_watch_reads_go_to_the_freshest_provider_once_measured():
    """返事は速いが状態が 0.8 秒古い所より、返事が少し遅くても新しい所を選ぶ。測れた公開ノードは枠が小さくても先の組。"""
    P, clk = rr.Provider, [1000.0]
    ps = [P("flash", ["base"], "http://x", 4, 60_000_000, ["live"], pending=True), P("public", ["base"], "http://x", 4, 30_000_000, ["paper"]),
          P("pub_base_5", ["base"], "http://x", 4, 5_000_000, ["paper"]), P("keyed", ["base"], "http://x", 4, 3_000_000, ["live", "paper"])]
    r = rr.Router(ps, clock=lambda: clk[0])
    ages = {"flash": 0.75, "public": 0.32, "pub_base_5": 0.45, "keyed": 0.30}
    for p in ps:
        p.lat_ew = {"flash": 19.0, "public": 25.0, "pub_base_5": 90.0, "keyed": 7.0}[p.name]
    assert r.pick("unit", "base", "eth_call", fast=True).name == "flash"          # まだ測れていない：今までどおり返事の速い順
    for p in ps:
        p.ages, p.age_ew = [rr.AGE_MIN_N, 0.0], ages[p.name]
    order = []
    for _ in range(16):
        p = r.pick("unit", "base", "eth_call", fast=True)
        p.window.append(clk[0])
        order.append(p.name)
    assert list(dict.fromkeys(order)) == ["public", "pub_base_5", "flash", "keyed"], order      # 本番の確認用の小さい枠（keyed）は最後
    assert r.pick("unit", "base", "eth_call") is None and rr.Router(ps[:2]).pick("paper", "base", "eth_call").name == "public"


def test_fallback_from_pending_keeps_known_late_providers_out():
    r, log = _watch_router(), []
    for p in r.providers:
        if p.name == "flash":
            p.cooldown_until = r.clock() + 999
        if p.name == "quick":
            p.behind_at["base"] = r.clock()
    for i in range(6):
        r.call("unit", "base", "eth_call", [{"to": "0x1", "data": hex(i)}, "pending"], lambda p, b: (log.append(p.name), (dict(OK), MS[p.name]))[1], fresh=True)
    assert len(log) == 6 and "quick" not in log                             # 前は、窓口が混むと遅れた提供元まで戻していた
