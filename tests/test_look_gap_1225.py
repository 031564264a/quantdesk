"""12-25 meta（P237）：runner が間隔を空けると決めた単位は、1 回の中で見続けるときも、その秒数より細かく見ない。"""
import importlib.util
import json
import pathlib
import types

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
UNITS = ("fb_liq_dolomite_arb", "fb_liq_dolomite_bera", "fb_liq_fluid_base", "fb_liq_fluid_arb", "fb_liq_qidao_base")


def load(name):
    spec = importlib.util.spec_from_file_location(name + "_gap", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def run(monkeypatch, name, gap):
    """時計は偽物。1 秒ごとに新しいブロックが来るチェーンで 1 回動かし、見た時刻と、聞いた回数を返す。"""
    m = load(name)
    clock, looks, calls = [1000.0], [], []
    # 単位の中の時計だけを差し替える（ほかのスレッドの時計は動かさない）
    monkeypatch.setattr(m, "time", types.SimpleNamespace(time=lambda: clock[0], sleep=lambda s: clock.__setitem__(0, clock[0] + s)))

    def rpc(method, params, timeout=20):
        calls.append(method)
        return hex(int(clock[0]))

    def once(state, res, head, full=True):
        looks.append(clock[0])
        res.update({"hot": 0, "eth_usd": 1500.0})

    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m, "once", once)
    monkeypatch.setattr(m, "eth_price", lambda *a: 1500.0)
    for f in ("scan", "study", "warm"):
        if hasattr(m, f):
            monkeypatch.setattr(m, f, lambda *a, **k: None)
    m.RUNNER_CTX = {} if gap is None else {"gap": gap}
    state = {"vaults": [], "n_all": 0, "pools": {}, "thin": [], "list_t": 1000.0, "warm_t": 1000.0, "last_warm": {}, "accts": {}, "rows": [], "n_bad": 0}
    m._step(state, {"opportunities": 0, "fail_kind": {}, "errors": 0})
    return looks, calls


@pytest.mark.parametrize("name", UNITS)
def test_gap_spaces_looks(monkeypatch, name):
    before, calls0 = run(monkeypatch, name, None)
    zero, _ = run(monkeypatch, name, 0.0)
    cool, calls1 = run(monkeypatch, name, 6.0)
    assert len(before) >= 17 and zero == before             # 間隔が無ければ、前と同じく毎ブロック見る
    assert 3 <= len(cool) <= 4
    assert all(b - a >= 6.0 for a, b in zip(cool, cool[1:]))
    assert len(calls1) * 3 < len(calls0)                    # 待っている間はブロック番号も聞かない


def test_runner_passes_gap():
    s = (ROOT / "runner" / "runner.py").read_text(encoding="utf-8")
    assert '"gap": pace.tier(name, u["mod"], fast[name], sb, t0)[1]' in s


def test_reviews_do_not_pin_these_units():
    """この 4 本は自分の契約を持つ（審査の相手は Contract.sol）。unit.py が審査の版になる共有の契約の単位ではない。"""
    rev = json.loads((ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8"))
    for n in UNITS:
        assert n in rev
        assert "shared: executor" not in (ROOT / "bots" / n / "live" / "live.yaml").read_text(encoding="utf-8")
