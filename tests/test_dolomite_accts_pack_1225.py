"""Dolomite の 2 単位：口座の一覧の持ち方と、動いた口座をすぐ読み直すこと（P232）。"""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
A, B = "0x" + "aa" * 20, "0x" + "bb" * 20


@pytest.fixture(params=["fb_liq_dolomite_arb", "fb_liq_dolomite_bera"])
def u(request):
    spec = importlib.util.spec_from_file_location(request.param + "_pack", ROOT / "bots" / request.param / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def transfer(u, n1, n2):
    pad = "0x" + "0" * 24
    return {"topics": [u.T_TRANSFER, pad + A[2:], pad + B[2:]], "data": "0x" + n1.to_bytes(32, "big").hex() + n2.to_bytes(32, "big").hex()}


def disk(state):
    return json.loads(json.dumps(state))      # runner が回ごとにすること


def test_old_state_moves_over_and_comes_back(u, monkeypatch):
    accts = {A + ":7": 0, B + ":" + str(2 ** 255): 1798200000.75}
    monkeypatch.setattr(u, "_step", lambda st, res: None)
    st = {"accts": dict(accts), "fwd": 5}
    u.step(st)
    assert "accts" not in st and "accts_new" not in st and st["fwd"] == 5
    st = disk(st)
    seen = []
    monkeypatch.setattr(u, "_step", lambda s, res: seen.append(dict(s["accts"])))
    u.step(st)                                 # 同じプロセス：前の回の一覧を使う
    u.KEPT["tag"] = None
    u.step(st)                                 # 入れ直した後：文字列から読む
    assert seen == [{A + ":7": 0, B + ":" + str(2 ** 255): 1798200000}] * 2


def test_pack_is_rebuilt_only_when_changed_and_other_owner_wins(u, monkeypatch):
    monkeypatch.setattr(u, "_step", lambda st, res: None)
    st = {"accts": {A + ":1": 0}}
    u.step(st)
    tag = st["accts_tag"]
    u.step(st)
    assert st["accts_tag"] == tag
    other = dict(st, accts_pack=B + ":2 0", accts_tag="別のプロセスが書いた")
    monkeypatch.setattr(u, "_step", lambda s, res: seen.update(s["accts"]))
    seen = {}
    u.step(other)
    assert seen == {B + ":2": 0}


def test_unsaved_run_is_not_kept(u, monkeypatch):
    """回の途中でプロセスの外へ落ちた・状態が書かれなかった時は、書かれている一覧から続ける。"""
    monkeypatch.setattr(u, "_step", lambda st, res: None)
    st = {"accts": {A + ":1": 0}}
    u.step(st)
    saved = disk(st)
    monkeypatch.setattr(u, "_step", lambda s, res: u.absorb_logs(s, [transfer(u, 1, 3)]))
    u.step(disk(saved))                        # この結果は書かれなかった
    seen = {}
    monkeypatch.setattr(u, "_step", lambda s, res: seen.update(s["accts"]))
    u.step(saved)
    assert seen == {A + ":1": 0}


def test_new_activity_wakes_a_sleeping_account(u):
    later = 4_000_000_000
    st = {"accts": {A + ":1": later}}
    assert u.absorb_logs(st, [transfer(u, 1, 2)]) == 0 and st["accts"][A + ":1"] == later      # さかのぼる側の古いログでは起こさない
    assert u.absorb_logs(st, [transfer(u, 1, 2)], fresh=True) == 1
    assert st["accts"] == {A + ":1": 0, B + ":2": 0}


def test_scan_wakes_only_from_the_new_side(u, monkeypatch):
    st, res = {"accts": {A + ":1": 4_000_000_000}, "fwd": 101, "back": u.FIRST_BLOCK}, {"fail_kind": {}, "errors": 0}
    monkeypatch.setattr(u, "get_logs", lambda f, t, tp: [transfer(u, 1, 2)])
    u.scan(st, res, 200)
    assert st["accts"][A + ":1"] == 0 and res["woken"] == 1 and st["accts_new"] == 1
