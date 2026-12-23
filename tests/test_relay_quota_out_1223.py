"""P177：無料枠を使い切った・支払い待ちの提供元の名前が、中継の点検に出る。"""
from tools import relay_doctor as rd


def prov(name, msg, cool=600.0):
    return {"name": name, "calls": 1, "errors": {"plan_limited": 1}, "cooldown_sec": cool, "last_err": {"plan_limited": {"message": msg}}}


def test_quota_out_is_named():
    st = {"providers": [
        prov("drpc_linea", "User monthly free request limit has been reached"),
        prov("infura_bsc", "{'code': -32005, 'message': 'Payment Required'}"),
        prov("ankr_bsc", "message: API key disabled, json-rpc code: -32051, rest code: 403"),
        prov("pub_x_0", "method not supported"),
        prov("drpc_ink", "User monthly free request limit has been reached", cool=0)]}
    rep = rd.examine(st, [], {}, 1e9)[0]
    assert rep["quota_out"] == ["drpc_linea", "infura_bsc"]
    assert rep["key_dead"] == ["ankr_bsc"]
    assert any("drpc・infura" in a for a in rep["actions"])


def test_nothing_out():
    rep = rd.examine({"providers": [prov("pub_x_0", "method not supported")]}, [], {}, 1e9)[0]
    assert rep["quota_out"] == [] and rep["actions"] == []
