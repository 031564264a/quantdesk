"""12-23 meta（P176）：点検が、鍵の止められた提供元の名前を出す。中継の側のテストは test_relay_key_disabled_1223.py。"""
import importlib.util
from pathlib import Path

DEAD = "message: API key disabled, json-rpc code: -32051, rest code: 403"


def test_doctor_names_dead_keys_only_while_resting():
    s = importlib.util.spec_from_file_location("relay_doctor_k", Path(__file__).resolve().parents[1] / "tools/relay_doctor.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)

    def p(name, cd, msg):
        return {"name": name, "calls": 1, "errors": {}, "cooldown_sec": cd, "last_err": {"plan_limited": {"message": msg}}}
    st = {"providers": [p("ankr_bsc", 900.0, DEAD), p("ankr_base", 0.0, DEAD), p("infura_bsc", 900.0, "Payment Required")]}
    rep = m.examine(st, [], {}, 1e9)[0]
    assert rep["key_dead"] == ["ankr_bsc"] and any("オーナー" in a for a in rep["actions"])
