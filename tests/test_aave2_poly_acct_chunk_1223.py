"""P179：Polygon の Aave v2 の 3 単位は、口座の読みだけ 60 人ずつ。中の失敗は狭い幅で読み直す。ほかの読みは 30 件のまま。"""
import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
UNITS = ["fb_liq_aave2_poly_3f4a", "fb_liq_aave2_curve_poly", "fb_liq_aave2_loop_poly"]


def load(name):
    spec = importlib.util.spec_from_file_location("acct_" + name, ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.mark.parametrize("name", UNITS)
def test_accounts_60_and_reread(name, monkeypatch):
    from eth_abi import decode, encode
    u = load(name)
    seen, short = [], {7, 70}          # この 2 人は、広い幅のときだけ中で失敗する

    def call(to, data, frm=None, override=None, gas=None, **kw):
        part = decode(["bool", "(address,bytes)[]"], bytes(data)[4:])[1]
        ids = [int.from_bytes(c[1][-20:], "big") for c in part]
        seen.append((len(part), gas))
        return encode(["(bool,bytes)[]"], [[(not (len(part) > 30 and i in short), i.to_bytes(32, "big")) for i in ids]])

    monkeypatch.setattr(u, "call", call)
    users = ["0x" + f"{i:040x}" for i in range(1, 151)]
    res = u.read_accts(users)
    assert [(ok, int.from_bytes(r, "big")) for ok, r in res] == [(True, i) for i in range(1, 151)]      # 並びも値も同じ
    assert sorted(seen) == sorted([(60, 20_000_000), (60, 20_000_000), (30, 20_000_000), (2, 10_000_000)])
    seen.clear()
    u.multicall([(u.POOL, u.S_ACCOUNT + u.addr_word(b)) for b in users[:60]])
    assert seen == [(30, 10_000_000)] * 2          # 口座の順番読み以外は今までどおり
