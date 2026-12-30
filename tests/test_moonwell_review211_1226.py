"""12-26 外部レビュー（211 本）の指摘のうち、動いている Moonwell の 3 単位と送る係で確かめて直したもの。"""
import importlib.util
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NAMES = ["fb_liq_moonwell_split_base", "fb_liq_moonwell_base", "fb_liq_moonwell_early_base"]
A, B = [["0x" + "1" * 40, 0, "0x" + "2" * 40]], [["0x" + "3" * 40, 0, "0x" + "2" * 40]]


def load(path, name):
    s = importlib.util.spec_from_file_location(name, ROOT / path)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


@pytest.fixture(params=NAMES)
def any_unit(request):
    return load(f"bots/{request.param}/unit.py", "r211_" + request.param)


@pytest.fixture(params=NAMES[:2])
def big_unit(request):
    return load(f"bots/{request.param}/unit.py", "r211b_" + request.param)


@pytest.fixture
def split():
    return load(f"bots/{NAMES[0]}/unit.py", "r211_s")


def test_quick_best_survives_errors_and_never_waits_forever(any_unit, monkeypatch):
    monkeypatch.setattr(any_unit, "QUICK_MAX", 0.3)

    def fn(x):
        if x == "err":
            raise ValueError("boom")
        if x == "slow":
            time.sleep(1.5)
        return {"ok": 5, "slow": 9, "bad": -1}[x]
    assert any_unit.quick_best(fn, ["err", "ok", "slow"], lambda g, x: True) == [None, 5, None]      # 1 本の失敗で、通った答えを捨てない
    t = time.time()
    assert any_unit.quick_best(fn, ["bad", "slow"], lambda g, x: True) == [-1, None] and time.time() - t < 1.0


def test_pending_survives_a_failed_price_read(split, monkeypatch):
    p = {"t": 1000, "borrower": "0xb"}
    st = {"markets": {"m": "u"}, "pending": [p, {"t": 0, "borrower": "0xold"}]}

    def down(*a, **k):
        raise TimeoutError("timed out")
    monkeypatch.setattr(split, "rpc", down)
    with pytest.raises(TimeoutError):
        split.fast_intents(st, {}, 1010)
    assert st["pending"] == [p]                                    # 期限切れだけ消える


def test_same_length_routes_are_different_intents(split):
    k = [split.intent_key("d", "c", 5, 0, r) for r in (A, B, [tuple(h) for h in A])]
    assert k[0] != k[1] and k[0] == k[2]


def test_big_goes_first_and_small_is_kept(big_unit, monkeypatch):
    u = big_unit
    small, big = {"why": "small"}, {"why": "big"}
    hit = ({"t": 1}, ("best",))
    monkeypatch.setattr(u, "watch", lambda snap, box, until: hit)
    monkeypatch.setattr(u, "drill", lambda *a, **k: None)
    monkeypatch.setattr(u, "plan_some", lambda *a, **k: None)
    monkeypatch.setattr(u, "practice_input", lambda *a, **k: None)

    def slow_step(state):
        time.sleep(0.05)
        return {"opportunities": 1, "errors": 0, "intents": [small]}
    monkeypatch.setattr(u, "_step_pinned", slow_step)
    monkeypatch.setattr(u, "big_take", lambda state, res, t0, h: res.setdefault("intents", []).append(big) or True)
    real = u.wait
    monkeypatch.setattr(u, "wait", lambda fs, **k: real(fs, timeout=5))      # 両方そろうまで待つ
    res = u.step({"markets": {"m": "x"}, "ready": {"b": {"t": time.time()}}})
    assert res["intents"] == [big, small]


def test_unread_simulation_is_not_a_reason_to_rest(big_unit):
    """中継の失敗・時間切れだけの回は、30 分休ませない（_step の中の条件そのもの）。"""
    src = Path(big_unit.__file__).read_text(encoding="utf-8")
    assert 'if any(not k.startswith("rpc_") for k, _ in reverts):\n                skip[borrower] = t0 + SKIP_FAIL_SEC' in src
    assert big_unit.classify_revert(TimeoutError("timed out"))[0].startswith("rpc_")
    assert not big_unit.classify_revert(big_unit.RpcError({"code": 3, "message": "execution reverted"}))[0].startswith("rpc_")


def test_unknown_result_is_not_counted_as_reverted():
    a = load("live/ai_live.py", "r211_live")

    def run(status, ok):
        today, job = {"loss_usd": 0.0, "sent": 0}, {"unit": "x", "now": 0, "gap": 0, "why": ""}
        a.apply_result({"job": job, "used": 0.02, "ok": ok, "got": None, "row": {"status": status}}, today, {})
        return today
    assert run(None, False) == {"loss_usd": 0.02, "sent": 1, "unknown": 1, "unit_net_usd": {"x": -0.02}}      # 損は最悪の額で数えたまま
    assert run("0x0", False)["reverted"] == 1 and run("0x1", True)["landed"] == 1
