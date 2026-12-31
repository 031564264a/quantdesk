"""2027-01-01：Arbitrum の割引買い（bots/fb_sweep_comet_arb）を、Base の fb_sweep_comet から分けた形。ネットワークなし。
動きそのものは tests/test_fb_sweep_comet.py ほかが、同じ中身の fb_sweep_comet を全部のチェーンで確かめる。ここは「同じ中身であること」「分担が重ならないこと」「片方の外れが、もう片方を止めないこと」。"""
import importlib.util
import json
from pathlib import Path

import pytest
import yaml

import test_ai_live as T

ROOT = Path(__file__).resolve().parents[1]
BASE, ARB, OLD = "fb_sweep_comet", "fb_sweep_comet_arb", "fb_auction_comet_multi"


def load(name):
    s = importlib.util.spec_from_file_location(name + "_split", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def text(name, f):
    return (ROOT / "bots" / name / f).read_bytes().replace(b"\r\n", b"\n").decode("utf-8")


def test_the_two_units_differ_only_in_their_name():
    """直す時に片方だけ直すと、この試験で落ちる。"""
    a, b = text(BASE, "unit.py").split("\n"), text(ARB, "unit.py").split("\n")
    assert len(a) == len(b) and [(x, y) for x, y in zip(a, b) if x != y] == [(f'NAME = "{BASE}"', f'NAME = "{ARB}"')]
    assert text(BASE, "live/Contract.sol") == text(ARB, "live/Contract.sol")      # 契約は 1 文字も違わない（審査した版と同じ）


def test_every_chain_has_one_unit_that_sends():
    a, b, old = load(BASE), load(ARB), load(OLD)
    assert (a.NAME, b.NAME) == (BASE, ARB) and set(a.CHAINS) == {"base", "optimism"} and set(b.CHAINS) == {"arbitrum"}
    assert a.PLACED == {"base"} and b.PLACED == {"arbitrum"} and not old.CHAINS.keys() & (a.PLACED | b.PLACED)
    assert set(old.CHAINS) == {"optimism", "polygon", "ethereum", "linea"}
    for u, name in ((a, BASE), (b, ARB)):
        y = yaml.safe_load(text(name, "live/live.yaml"))
        m = yaml.safe_load(text(name, "manifest.yaml"))
        assert frozenset(y["chains"]) == u.PLACED and y["entry"] == "sweep" and y["contract"] == "CometSweeper" and m["name"] == name
        assert m["guarantor"] == y["guarantor"] == "atomic_revert" and m["interval_sec"] == u.INTERVAL_SEC and m["chain"] in u.PLACED
        assert [x.lower() for c in y["chains"] for x in y[f"args_{c}"]] == [u.CHAINS[c]["weth"] for c in y["chains"]]


def test_the_new_unit_passes_the_same_static_gate():
    from agents_ds.builder import check_code
    src = text(ARB, "unit.py")
    assert check_code(src) == ["使えない import: concurrent.futures"] and "8545/live" not in src and "ai_live.py" in src


def test_the_new_unit_steps_with_its_one_chain_only(monkeypatch):
    """見るのも、練習するのも Arbitrum だけ。配信（公式の並び）で起きる道は動き、Base だけの道（知らせ・予約）は何もしない。"""
    u, seen = load(ARB), []
    monkeypatch.setattr(u, "look_all", lambda state, res, t0: None)
    monkeypatch.setattr(u, "CALM_SEC", 0.0)
    monkeypatch.setattr(u, "FIRST_SEC", 0.0)
    monkeypatch.setattr(u, "practice_ready", lambda state, chain: seen.append(chain))      # None：まだ調べていない＝練習は始めない
    st = {}
    for _ in range(4):
        assert "practice_err" not in u.step(st)
    assert seen and set(seen) == {"arbitrum"}
    asked = []
    monkeypatch.setattr(u, "RUNNER_CTX", {"heads": {"arbitrum": 5, "base": 9}, "alert": False}, raising=False)
    monkeypatch.setattr(u, "rpc", lambda chain, method, params, timeout=5: asked.append((chain, method)) or {"n": 1, "hits": []})
    u.feed_tick(u.clock())
    u.head_tick(u.clock())
    u.FEED["arbitrum"]["job"].result(timeout=5)
    assert asked == [("arbitrum", "qd_feed")] and not u.WAIT_ON & set(u.CHAINS)


@pytest.fixture
def m(tmp_path, monkeypatch):
    return T._load(tmp_path, monkeypatch)


def test_a_miss_on_arbitrum_does_not_stop_base(m):
    """分けた理由：取り消しの後の休み・1 日の損 3 ドルの枠は、単位ごと。"""
    now, state, today = 1_000_000.0, {}, {"loss_usd": 0.0, "sent": 0}
    for i in range(5):      # Arbitrum で 5 本続けて外れ（1 本 0.9 ドル）
        job = {"unit": ARB, "chain": "arbitrum", "now": now + i, "gap": m.SEND_GAP_OK[ARB], "why": "純益 5.0 ドル", "hold": None}
        m.apply_result({"job": job, "used": 0.9, "ok": False, "got": None, "row": {"status": "0x0"}}, today, state)
    big = {"why": "純益 9.0 ドル"}
    assert now + 6 - m.last_send(ARB, state) < 1 and not m.worth_now(ARB, big) and m.unit_spent(today, ARB, big)      # Arbitrum は休む・枠で止まる
    assert now + 6 - m.last_send(BASE, state) > 60 and m.unit_spent(today, BASE, big) is None and BASE not in m._BAD      # Base は今までどおり送れる


def test_the_new_unit_is_listed_wherever_a_live_unit_must_be(m):
    split = json.loads((ROOT / "runner" / "fast_split.json").read_text(encoding="utf-8"))
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    assert ARB in m.PLACE_AHEAD and ARB in m.PRACTICE_STOCK and m.SEND_GAP_OK[ARB] == 1 and ARB in split["units2"] and ARB + ':' in page
    assert ARB not in m.FIRST and ARB not in m.comet_wait.WAITS and ARB not in m.EV_UNITS      # 先に確かめる印・予約の送り方は Base だけ
