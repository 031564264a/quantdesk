"""12-23 13:00 paper-judge：担保として使われていない預け入れ（清算すると Error 43）を、担保に選ばない。Aave 型の動いている単位すべて。"""
import importlib.util
from pathlib import Path

import pytest
from eth_abi import encode

ROOT = Path(__file__).resolve().parents[1]
UNITS = sorted(p.parent.name for p in ROOT.glob("bots/fb_*/unit.py") if "def reserve_use(" in p.read_text(encoding="utf-8"))
A = lambda n: "0x" + f"{n:040x}"  # noqa: E731
BIG = lambda n: A(n << 140)  # noqa: E731
USDT, WETH, DEBT = A(1), A(2), A(3)


def load(name):
    spec = importlib.util.spec_from_file_location("ce_" + name, ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def v2(cfg, rid):
    return encode(["uint256"] * 7 + ["address"] * 4 + ["uint256"], [cfg, 1, 2, 3, 4, 5, 6, BIG(1), BIG(2), BIG(3), A(9), rid])


def v3(cfg, rid):
    return encode(["uint256"] * 8 + ["address"] * 4 + ["uint256"] * 3, [cfg, 1, 2, 3, 4, 5, 6, rid, BIG(1), BIG(2), BIG(3), A(9), 0, 0, 0])


def test_units_covered():
    assert len(UNITS) >= 15


@pytest.mark.parametrize("name", UNITS)
def test_only_enabled_collateral(name, monkeypatch):
    u = load(name)
    on = 8250 << 16 | 8000
    use = lambda ret: {k: v for k, v in u.reserve_use(ret).items() if k in ("id", "off")}  # noqa: E731（報奨の率など、足した項目は見ない）
    assert use(v2(0, 5)) == {"id": 5, "off": True} and use(v2(on, 5)) == {"id": 5, "off": False}
    assert use(v3(0, 5)) == {"id": 5, "off": False}          # v3 は eMode だけの担保があるので、線では外さない
    rs = {a: {"a": BIG(10 + i), "s": u.ZERO, "v": BIG(20 + i), "dec": 6, "id": i, "off": a == USDT} for i, a in enumerate((USDT, WETH, DEBT))}
    bal = {BIG(10): 121, BIG(11): 7, BIG(12): 50, BIG(22): 9}          # 3 つとも預けていて、借入は DEBT だけ

    def run(conf):
        def multicall(calls, *_a):
            assert calls[-1] == (u.POOL, u.S_USERCONF + u.addr_word(A(77)))
            return [(True, encode(["uint256"], [bal.get(t, 0)])) for t, _d in calls[:-1]] + [conf]
        monkeypatch.setattr(u, "multicall", multicall)
        return {p["asset"]: (p["coll"], p["debt"]) for p in u.positions_of({"reserves": rs}, A(77))}
    # 担保の印は 2*id+1 ビット。USDT は印があっても線が 0、DEBT は印が無い
    assert run((True, encode(["uint256"], [0b001010]))) == {WETH: (7, 0), DEBT: (0, 9)}
    assert run((False, b"")) == {WETH: (7, 0), DEBT: (50, 9)}          # 設定が読めなければ、線だけで決める
    for r in rs.values():                                              # 前の版が覚えた市場の記憶（id・off が無い）でも落ちない
        r.pop("id"), r.pop("off")
    assert run((True, encode(["uint256"], [0])))[USDT] == (121, 0)


@pytest.mark.parametrize("name", UNITS)
def test_old_market_memory_is_reread(name, monkeypatch):
    """12-23 15:00：直しの前に覚えた一覧（off が無い）は、期限の内でも読み直す。印があれば読み直さない。"""
    u = load(name)

    def boom(*_a, **_k):
        raise RuntimeError("read")
    monkeypatch.setattr(u, "call", boom)
    monkeypatch.setattr(u, "multicall", boom)
    row = {"a": BIG(1), "s": u.ZERO, "v": BIG(2), "dec": 6}
    with pytest.raises((ValueError, RuntimeError)):
        u.load_market({"reserves": {USDT: dict(row)}, "market_t": 1000}, 1001)
    # bonus は fb_liq_aave_mantle_agni が 12-25 に足した印（無い記憶は読み直す）。ほかの単位は見ない
    u.load_market({"reserves": {USDT: {**row, "id": 2, "off": True, "bonus": 0.05}}, "market_t": 1000}, 1001)
