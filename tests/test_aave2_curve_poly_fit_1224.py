"""P179：fb_liq_aave2_curve_poly が毎回読むのは、担保が WBTC・WETH で借入が USDC.e・USDT・DAI の人だけ。ほかの人は順番読みで設定ごと読み直す。"""
import importlib.util
import pathlib
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
E18 = 10 ** 18


def A(n):
    return "0x" + f"{n:040x}"


@pytest.fixture
def u():
    spec = importlib.util.spec_from_file_location("curve_fit", ROOT / "bots" / "fb_liq_aave2_curve_poly" / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def reserves(u):      # 本物の並び（getReservesList、12-24）：0 DAI・1 USDC.e・2 USDT・3 WBTC・4 WETH・5 WPOL
    order = ["0x8f3cf7ad23cd3cadbd9735aff958023239c6a063", "0x2791bca1f2de4661ed88a30c99a7a9449aa84174", "0xc2132d05d31c914a87c6611c10748aeb04b58e8f",
             "0x1bfd67037b42cf73acf2047067bd4f2c47d9bfd6", "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619", u.WNATIVE.lower()]
    return {a: {"id": i} for i, a in enumerate(order)}


def bits(coll=(), debt=()):
    return sum(1 << (2 * i + 1) for i in coll) | sum(1 << (2 * i) for i in debt)


def test_fits(u):
    r = reserves(u)
    assert set(u.COLLS) | set(u.OUTS) <= set(r)
    assert u.fits(bits([4], [1]), r) and u.fits(bits([3, 5], [0, 5]), r) and u.fits(bits([4], [2]), r)
    assert not u.fits(bits([5], [1]), r)          # 担保が WPOL だけ
    assert not u.fits(bits([4], [5]), r)          # 借入が WPOL だけ
    assert not u.fits(bits([1], [4]), r)          # 担保と借入が逆
    assert u.fits(0, {**r, "0x1bfd67037b42cf73acf2047067bd4f2c47d9bfd6": {"id": None}})     # 番号が読めなければ外さない


def setup(u, monkeypatch, conf, hf=1.05):
    accts, confs = [], []

    def read(users):
        accts.append(list(users))
        return [(True, b"".join(x.to_bytes(32, "big") for x in (0, E18, 0, 0, 0, int(hf * 1e18)))) for _ in users]

    def multi(calls, n=None, gas=None):
        who = ["0x" + bytes(c[1])[-20:].hex() for c in calls]
        confs.append(who)
        return [(conf[b] is not None, (conf[b] or 0).to_bytes(32, "big")) for b in who]
    monkeypatch.setattr(u, "read_accts", read)
    monkeypatch.setattr(u, "multicall", multi)
    monkeypatch.setattr(u, "SEEDS", set())
    near = [E18, int(1.05e18)]
    st = {"unit": E18, "base_usd": 1500.0, "reserves": reserves(u), "borrowers": {b: 0 for b in conf}, "hf": {b: list(near) for b in conf},
          "rest_t": time.time()}
    return st, accts, confs


def test_only_fitting_borrowers_are_read_every_run(u, monkeypatch):
    monkeypatch.setattr(u, "VERY_NEAR_HF", 11 * 10 ** 17)
    conf = {A(1): bits([4], [1]), A(2): bits([5], [1]), A(3): None}       # 3 は設定が読めなかった人
    st, accts, confs = setup(u, monkeypatch, conf)
    u.unhealthy(st)
    assert sorted(accts[0]) == [A(1), A(2), A(3)] and st["fit"] == {A(1): 1, A(2): 0}     # 最初は全員読み、形を覚える
    u.unhealthy(st)
    assert sorted(accts[1]) == [A(1), A(3)]           # 形が違う人は外れ、読めなかった人は残る
    assert st["read_stats"]["near_all"] == 3 and st["read_stats"]["near"] == 2
    assert st["hf"][A(2)] and A(2) in st["borrowers"]     # 忘れはしない


def test_rotation_brings_back_a_borrower_who_added_weth(u, monkeypatch):
    conf = {A(1): bits([4], [1]), A(2): bits([5], [1])}
    st, accts, _ = setup(u, monkeypatch, conf)
    u.unhealthy(st)
    conf[A(2)] = bits([4, 5], [1])                    # あとから WETH を担保に足した
    st["rest_t"] = 0                                  # 20 秒たった回
    u.unhealthy(st)
    assert A(2) in accts[1] and st["fit"][A(2)] == 1


def test_config_failure_does_not_stop_health_reads(u, monkeypatch):
    st, _, _ = setup(u, monkeypatch, {A(1): bits([4], [1])}, hf=0.99)
    st["rest_t"] = 0

    def boom(*a, **k):
        raise RuntimeError("down")
    monkeypatch.setattr(u, "multicall", boom)
    assert [b for b, _, _ in u.unhealthy(st)] == [A(1)] and st["fit"] == {} and "down" in st["fit_err"]


def test_early_list_skips_borrowers_it_cannot_sell(u):
    near = [E18, int(1.0001e18)]
    st = {"unit": E18, "base_usd": 1500.0, "hf": {A(1): near, A(2): near, A(3): near}, "fit": {A(1): 1, A(2): 0}}
    assert sorted(u.early_near(st)) == [A(1), A(3)]
