"""12-24 meta（P207）：点検が、本番に出た単位の列（unit）の遅れを出す。ネットに出ない。"""
from pathlib import Path

import yaml

from tests.test_relay_doctor import _doc, _st


def _by(n, slow, few=10):
    return {"unit:polygon": {"n": n, "sum": n * 400.0, "over_500ms": slow, "over_2s": 0},
            "unit:base": {"n": n, "sum": n * 90.0, "over_500ms": 0, "over_2s": 0},
            "unit:flr": {"n": few, "sum": 9e3, "over_500ms": few, "over_2s": 0}}


def test_unit_lane_is_reported_with_streak():
    m = _doc()
    _, state, _, _ = m.examine({**_st(1), "handler_by": _by(1000, 200)}, [], {}, 1e9)
    rep, state, _, _ = m.examine({**_st(2), "handler_by": _by(2000, 430, 20)}, [], state, 1e9 + 900)
    assert rep["unit_slow"] == {"polygon": 0.23} and rep["history"][-1]["unit_slow"] == {"polygon": 0.23}
    assert rep["unit_ms"]["base"]["avg_ms"] == 90.0 and "flr" not in rep["unit_ms"]      # 100 回未満は数えない
    assert any("polygon 23%（2 回続けて）" in a for a in rep["actions"])
    rep, state, _, _ = m.examine({**_st(3), "handler_by": _by(3000, 440, 30)}, [], state, 1e9 + 1800)
    assert rep["unit_slow"] == {} and state["unit_slow"] == {} and not any("単位の列" in a for a in rep["actions"])


def test_old_relay_without_the_numbers():
    m = _doc()
    _, state, _, _ = m.examine(_st(1), [], {}, 1e9)
    state.pop("unit_slow")
    rep, _, _, _ = m.examine(_st(2), [], state, 1e9 + 900)
    assert rep["unit_slow"] == {} and rep["unit_ms"] == {}


def test_publicnode_rates():
    text = (Path(__file__).resolve().parents[1] / "config/agentdesk.yaml").read_text(encoding="utf-8")
    ps = {}

    def walk(x):
        if isinstance(x, dict):
            if "url" in x and "rps" in x:
                ps[x["name"]] = x
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(yaml.safe_load(text))
    assert ps["polygon_public"]["rps"] >= 12 and (ps["avax_public"]["rps"], ps["hyperevm_pn1"]["rps"]) == (12, 8)      # polygon は 12 より下げない（12-31）。上は、base・gnosis と合わせて 24 まで（test_relay_live_wait_1222.py）。avax は 12-24 20:00 に 10 → 12（P214。429 が増えたら 10 に戻す）
    assert ps["hyperevm_pn1"]["monthly"] >= 8 * 86400 * 31
