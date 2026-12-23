"""12-23 meta（P167）：点検の記録に、詰まった所で何が・なぜ待っていたかを出す。ネットに出ない。"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _doc():
    s = importlib.util.spec_from_file_location("relay_doctor_w", ROOT / "tools/relay_doctor.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def _st(k, why):
    return {"callers": {"b:paper:optimism": 100 * k, "b:research:base": 100 * k}, "rps_wait_by": {"paper:optimism": 90 * k, "research:base": 90 * k},
            "denied_by": {}, "handler_ms": {"paper": {"n": 200 * k, "over_2s": 0}}, "providers": [], "wait_why": why}


def test_reason_is_the_increase_since_the_last_check():
    m = _doc()
    logs, call = "paper:optimism:eth_getLogs", "paper:optimism:eth_call"
    _, state, _, _ = m.examine(_st(1, {logs: {"a=old": 5, "b=rps": 5}, call: {"a=rps": 900}}), [], {}, 1e9)
    rep, state, _, _ = m.examine(_st(2, {logs: {"a=old": 65, "c=old": 20, "b=rps": 25}, call: {"a=rps": 900}}), [], state, 1e9 + 900)
    by = {c["chain"]: c["why"] for c in rep["clogged"]}
    assert by["optimism"] == {"method": "eth_getLogs", "share": 1.0, "reasons": {"old": 0.8, "rps": 0.2}}
    assert by["base"] is None                                  # research の理由は中継が数えていない


def test_state_from_before_this_change_and_other_lanes_do_not_break_it():
    m = _doc()
    _, state, _, _ = m.examine(_st(1, {}), [], {}, 1e9)
    state["snap"].pop("why")                                   # 入れ替えの直後は、前回の記録にこの欄が無い
    rep, _, _, _ = m.examine(_st(2, {"unit:optimism:eth_call": {"a=rps": 9}, "paper:optimism:eth_call": {"a=head": 3}}), [], state, 1e9 + 900)
    assert next(c for c in rep["clogged"] if c["chain"] == "optimism")["why"]["reasons"] == {"head": 1.0}
