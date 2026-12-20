"""12-20 20:00：まとめ読み（Multicall3）が中継の既定のガス上限で「out of gas」になったら半分に割って読み直す。
対象：fb_liq_aave2_polygon・fb_liq_moonwell_dust_base・fb_liq_venus_bsc・fb_moonwell_hold_base（multicall）、
fb_hold_aavefork_gnosis（try_aggregate）。ネットワークなし（call を差し替える）。
"""
import importlib.util
from pathlib import Path

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(f"u_split_{name}", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def fake_call_factory(m, limit, seen):
    """1 回に limit 件より多いと out of gas。各呼び出しは (True, 中身そのまま) を返す。"""
    def fake_call(to, data, frm=None, override=None):
        part = decode(["bool", "(address,bytes)[]"], bytes(data)[4:])[1]
        seen.append(len(part))
        if len(part) > limit:
            raise m.RpcError({"code": -32003, "message": "out of gas: gas required exceeds: 10000000"})
        return encode(["(bool,bytes)[]"], [[(True, bytes(c[1])) for c in part]])
    return fake_call


@pytest.mark.parametrize("name", ["fb_liq_aave2_polygon", "fb_liq_moonwell_dust_base",
                                  "fb_liq_venus_bsc", "fb_moonwell_hold_base"])
def test_multicall_splits_on_out_of_gas(name):
    m = load(name)
    seen = []
    m.call = fake_call_factory(m, 7, seen)
    calls = [("0x" + "11" * 20, bytes([i % 256]) * 4) for i in range(m.MC_CHUNK + 5)]
    out = m.multicall(calls)
    assert [bytes(x[1]) for x in out] == [c[1] for c in calls]   # 順番どおり全部
    assert max(seen) > 7 and any(s <= 7 for s in seen)


@pytest.mark.parametrize("name", ["fb_liq_aave2_polygon", "fb_liq_venus_bsc"])
def test_multicall_other_errors_still_raise(name):
    m = load(name)

    def bad(to, data, frm=None, override=None):
        raise m.RpcError({"code": -32000, "message": "execution reverted"})
    m.call = bad
    with pytest.raises(m.RpcError):
        m.multicall([("0x" + "11" * 20, b"\x01\x02\x03\x04")] * 3)


def test_gnosis_try_aggregate_splits():
    m = load("fb_hold_aavefork_gnosis")
    seen = []
    m.call = fake_call_factory(m, 5, seen)
    calls = [("0x" + "22" * 20, bytes([i]) * 4) for i in range(23)]
    out = m.try_aggregate(calls)
    assert [bytes(x[1]) for x in out] == [c[1] for c in calls]
    assert seen[0] == 23 and max(s for s in seen[1:]) <= 23


RETRY_UNITS = [l.strip() for l in """
fb_hold_aavefork_gnosis fb_hold_comp2_sei fb_liq_aave2_avax fb_liq_aave2_eth fb_liq_aave2_polygon fb_liq_aave_mantle
fb_liq_aave_mantle_agni fb_liq_aavefork_arb fb_liq_aavefork_arb_ee40 fb_liq_aavefork_avax_b702 fb_liq_aavefork_bsc_cb06
fb_liq_aavefork_manta_2f9b fb_liq_aavefork_mantle_d9a4 fb_liq_aavefork_poly_15ec fb_liq_comp2_base_fd68 fb_liq_comp2_eth_de2a
fb_liq_hyperlend_hyperevm fb_liq_lendle_mantle fb_liq_moonwell_dust_base fb_liq_trove_eth fb_liq_venus_bsc
fb_moonwell_hold_base fb_morpho_hold_arb fb_morpho_hold_base""".split()]


class _Resp:
    def json(self):
        return {"jsonrpc": "2.0", "id": 1, "result": "0x2a"}


@pytest.mark.parametrize("name", RETRY_UNITS)
def test_rpc_retries_once_on_connection_error(name, monkeypatch):
    """12-20 20:05：中継の接続切れ（Connection reset）は 1 回だけやり直す。2 回目も切れたら上げる。"""
    m = load(name)
    tries = []

    class S:
        def post(self, *a, **k):
            tries.append("session")
            raise m.requests.exceptions.ConnectionError("Connection reset by peer")
    monkeypatch.setattr(m, "SESSION", S())
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    monkeypatch.setattr(m.requests, "post", lambda *a, **k: (tries.append("fresh"), _Resp())[1])
    assert m.rpc("eth_blockNumber", []) == "0x2a"
    assert tries == ["session", "fresh"]

    def fail(*a, **k):
        raise m.requests.exceptions.ConnectionError("again")
    monkeypatch.setattr(m.requests, "post", fail)
    with pytest.raises(m.requests.exceptions.ConnectionError):
        m.rpc("eth_blockNumber", [])
