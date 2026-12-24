"""bots/fb_liq_tectonic_d_cro・fb_liq_tectonic_l_cro のテスト。

中身は fb_liq_tectonic_cro の写しで、契約と計算は tests/test_fb_liq_tectonic_cro.py が anvil で確かめている。ここでは「違うのが設定だけ」を確かめる。
"""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
ROOMS = {"fb_liq_tectonic_d_cro": ("0xf2a4c7595a64a18158d205148a975509d969cb8d", "0xf4ff4b8ee660d4276eda17e79094a7cc519e9606"),
         "fb_liq_tectonic_l_cro": ("0x498bd0cbdf3ba43c02fe768f8e993d4bf21d011d", "0x972173afb7eefb80a0815831b318a643442ad0c1")}


def code(name):
    return (ROOT / "bots" / name / "unit.py").read_text(encoding="utf-8").split('"""', 2)[2].splitlines()


@pytest.mark.parametrize("name", ROOMS)
def test_only_the_room_differs_from_the_tested_unit(name):
    a, b = code("fb_liq_tectonic_cro"), code(name)
    assert len(a) == len(b)
    diff = [y for x, y in zip(a, b) if x != y]
    assert [d.split(" = ")[0] for d in diff] == ["INTERVAL_SEC", "NAME", "EVIDENCE_MARKET", "TCRO"]
    assert ROOMS[name][0] in diff[2] and ROOMS[name][1] in diff[3]


@pytest.mark.parametrize("name", ROOMS)
def test_gate_manifest_and_dead_relay(name, monkeypatch):
    from agents_ds.builder import check_code
    d = ROOT / "bots" / name
    src, man = ((d / f).read_text(encoding="utf-8") for f in ("unit.py", "manifest.yaml"))
    assert check_code(src) == [] and not (d / "live").exists()
    for key in ("name: " + name, "chain: cro", "earner_evidence:", "exploration_only: false", "guarantor: atomic_revert"):
        assert key in man
    for w in ("まねた相手", "期待値", "うまくいっている印", "だめな印", "待っている出来事", "一度きり"):
        assert w in src[:4000]
    spec = importlib.util.spec_from_file_location(name, d / "unit.py")
    u = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(u)
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(ConnectionError("x")))
    r = u.step({})
    assert r["errors"] == 1 and r["sim_positive_step"] == 0
