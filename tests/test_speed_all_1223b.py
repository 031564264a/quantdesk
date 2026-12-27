"""12-23 13:00 オーナー指示「速度を全体的に早くして」：速くしても、確かめる中身と結果が変わらないこと。"""
import importlib.util
import json
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "live"))
import ai_live as al  # noqa: E402

SOL = ('contract C { address owner; constructor(address o) { owner = o; } modifier onlyOwner() { require(msg.sender == owner); _; }\n'
       ' function take() external onlyOwner { require(gasleft() > 1); } }')


def load(p, name):
    s = importlib.util.spec_from_file_location(name, ROOT / p)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def unit(tmp_path, monkeypatch):
    d = tmp_path / "bots" / "fb_x" / "live"
    d.mkdir(parents=True)
    (tmp_path / "live").mkdir()
    (d / "Contract.sol").write_text(SOL)
    (d / "live.yaml").write_text("entry: take\nguarantor: atomic_revert\nchains: [base]\n")
    monkeypatch.setattr(al, "ROOT", tmp_path)
    return d


PLUS = {"fb_x": {"totals": {"positive_verified": 1}}}


def test_the_gate_sees_every_change_right_away(tmp_path, monkeypatch):
    d = unit(tmp_path, monkeypatch)
    assert al.gate("fb_x", PLUS)[0]
    assert al.gate("fb_x", PLUS)[0]
    (d / "Contract.sol").write_text(SOL.replace("external onlyOwner", "external"))      # 誰でも呼べる契約に変わった
    ok, probs, _ = al.gate("fb_x", PLUS)
    assert not ok and any("owner 以外" in p for p in probs)
    (d / "Contract.sol").write_text(SOL)
    assert al.gate("fb_x", PLUS)[0]
    (d / "live.yaml").write_text("entry: take\nguarantor: nothing\nchains: [base]\n")
    assert not al.gate("fb_x", PLUS)[0]


def test_the_gate_still_reads_the_stop_mark_and_the_score_each_time(tmp_path, monkeypatch):
    d = unit(tmp_path, monkeypatch)
    assert al.gate("fb_x", PLUS)[0]
    assert not al.gate("fb_x", {"fb_x": {"totals": {}}})[0]
    (tmp_path / "live" / "ai_reviewed.json").write_text(json.dumps({"fb_x": "seen"}))
    assert al.gate("fb_x", {"fb_x": {"totals": {}}})[0]
    (tmp_path / "live" / "ai_reviewed.json").write_text(json.dumps({}))
    assert not al.gate("fb_x", {"fb_x": {"totals": {}}})[0]
    (d.parent / "DISABLED").write_text("")
    assert not al.gate("fb_x", PLUS)[0]


def test_unchanged_contracts_are_checked_once(tmp_path, monkeypatch):
    unit(tmp_path, monkeypatch)
    n = []
    real = al.static_check
    monkeypatch.setattr(al, "static_check", lambda *a: n.append(1) or real(*a))
    al._static_cached.cache_clear()
    for _ in range(5):
        al.gate("fb_x", PLUS)
    assert len(n) == 1


def test_only_files_with_an_intent_wake_the_sender(tmp_path, monkeypatch):
    monkeypatch.setattr(al, "INTENTS_DIR", tmp_path)
    f = tmp_path / "fb_x.json"
    f.write_text(json.dumps({"t": 1, "intents": []}))
    a = al.intents_signature()
    assert not al.fresh_intents(None, a)
    f.write_text(json.dumps({"t": 2, "intents": [{"chain": "base"}]}))
    b = tuple((n, t + 1) for n, t in al.intents_signature())
    assert al.fresh_intents(a, b)
    assert not al.fresh_intents(b, b)
    f.write_text("{")                                    # 読めない：見逃さない側
    assert al.fresh_intents(b, tuple((n, t + 2) for n, t in b))


def test_a_slow_chain_does_not_hold_the_others(monkeypatch):
    r = load("runner/runner.py", "runner_speed")
    n = {"fast": 0}

    def ask(c):
        if c == "slow":
            time.sleep(5)
        n["fast"] += 1
        return n["fast"]

    monkeypatch.setattr(r, "ask_head", ask)
    monkeypatch.setattr(r, "HEAD_POLL_SEC", 0.01)
    monkeypatch.setattr(r, "head_wait", lambda *a: 0.01)
    h = r.Heads()
    h.chains = {"slow", "fast"}
    h.start()
    time.sleep(0.6)
    assert h.h["fast"] >= 5 and "slow" not in h.h
    h.chains = {"slow"}                                   # 受け持ちから外れたら止まる
    time.sleep(0.2)
    was = n["fast"]
    time.sleep(0.2)
    assert n["fast"] == was


def test_a_lagging_answer_does_not_move_the_head_back(monkeypatch):
    r = load("runner/runner.py", "runner_speed2")
    seq = iter([100, 101, 99, 102] + [102] * 10000)
    monkeypatch.setattr(r, "ask_head", lambda c: next(seq))
    monkeypatch.setattr(r, "head_wait", lambda *a: 0.02)
    h, seen = r.Heads(), []
    h.chains = {"x"}
    h.start()
    for _ in range(60):
        seen.append(h.h.get("x", 0))
        time.sleep(0.01)
    assert seen == sorted(seen) and seen[-1] == 102


def test_how_often_a_head_is_asked():
    r = load("runner/runner.py", "runner_speed3")
    assert r.head_wait(None, 0) == r.HEAD_POLL_SEC
    assert r.head_wait(0.25, 0) == r.HEAD_MIN_SEC
    # 12-24：来そうな時刻の 75% から 0.25 秒おき → 90% まで待って 0.5 秒だけ 0.1 秒おき、その後は 0.25 秒おき（聞く回数は同じ。tests/test_engine_fast_1224.py）
    assert abs(r.head_wait(2.0, 0) - 1.8) < 1e-9 and r.head_wait(2.0, 1.8) == r.HEAD_NEAR_SEC and r.head_wait(2.0, 2.4) == r.HEAD_POLL_SEC
    assert r.head_wait(12.0, 0) == r.HEAD_MAX_SEC and r.head_wait(12.0, 11.4) == r.HEAD_POLL_SEC


def test_parallel_reads_keep_the_order(monkeypatch):
    u = load("bots/fb_liq_aave2_poly_3f4a/unit.py", "poly_speed")
    seen = set()

    def part(p, gas=None):
        seen.add(threading.get_ident())
        time.sleep(0.02 if p[0][0] == 0 else 0.005)      # 0 だと、混んだ PC では 1 本のスレッドが全部片づけてしまい落ちることがある
        return [(True, c[0]) for c in p]

    monkeypatch.setattr(u, "_multicall_part", part)
    assert u.multicall([(i, b"") for i in range(100)]) == [(True, i) for i in range(100)]
    assert u.multicall([]) == [] and 1 < len(seen) <= u.MC_PAR


def test_the_morpho_bot_checks_its_contract_again_after_a_failed_start(monkeypatch):
    m = load("live/bots/liq_morpho_base/bot.py", "morpho_check")
    monkeypatch.setattr(m, "MODE", "send")
    b = type("B", (), {"s": {}, "outdated": False})()

    def down(*a, **k):
        raise RuntimeError("connection refused")

    monkeypatch.setattr(m, "rpc", down)
    m_check = next(v for v in vars(m).values() if isinstance(v, type) and "check_contract" in vars(v)).check_contract
    m_check(b)
    assert "refused" in b.s["contract_check_error"]
    monkeypatch.setattr(m, "rpc", lambda *a, **k: "0x00")
    m_check(b)
    assert "contract_check_error" not in b.s and b.outdated is True
    src = (ROOT / "live/bots/liq_morpho_base/bot.py").read_text(encoding="utf-8")
    loop = src[src.index("        while True:\n            now = time.time()", src.index("    def run(self):")):]      # 12-27：前は 30 秒後の記録の確認のついでに読み直していた
    assert loop.index("if not self.checked:") < loop.index("self.check_contract()") < loop.index("self.fetch_watch") < loop.index("self.on_block(")


def test_polygon_units_leave_room_for_the_live_bot(monkeypatch):
    r = load("runner/runner.py", "runner_speed4")
    waits = []

    class Stop(BaseException):
        pass

    def sleep(x):
        waits.append(x)
        raise Stop

    monkeypatch.setattr(r, "ask_head", lambda c: 5)
    monkeypatch.setattr(r.time, "sleep", sleep)
    for c in ("polygon", "base"):
        h = r.Heads()
        h.chains = {c}
        try:
            h.watch(c)
        except Stop:
            pass
    assert waits == [4.0, r.HEAD_POLL_SEC]
