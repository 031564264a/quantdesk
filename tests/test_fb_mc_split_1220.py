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
