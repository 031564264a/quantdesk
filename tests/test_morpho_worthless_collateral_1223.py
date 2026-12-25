"""12-23 paper-judge：担保がほぼ 0 の貸し倒れが試算の枠（4 人）をふさぎ、割れる寸前の 1 秒ごとの読み直しも止めていた（fb_liq_morpho_katana。機会 0 → 136、全部 取り消し）。
同じ形の 5 単位で、貸し倒れを外し、担保のある人を先に試すことを確かめる。"""
import importlib.util
import time
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UNITS = ["katana", "arc", "xlayer", "unichain", "plume"]


def load(name):
    spec = importlib.util.spec_from_file_location("wc_" + name, ROOT / "bots" / ("fb_liq_morpho_" + name) / "unit.py")
    u = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(u)
    return u


def run(u, monkeypatch, people, looks=None):
    """people：{名前: (借金ドル, 担保ドル)}。→ 試算した人の順"""
    loan, lltv, asked, n = next(iter(u.DECIMALS)), 86 * 10 ** 16, [], [0]
    unit = 10 ** u.DECIMALS[loan]
    rows = [{"key": k + "m", "market": "0x" + "aa" * 32, "user": k, "mp": [loan, "0xc", "0xo", "0xi", lltv], "debt": int(d * unit), "limit": int(c * unit) * lltv // 10 ** 18,
             "hf": c * 0.86 / d, "shares": 1, "coll": 1, "tba": 1, "tbs": 1, "last": 0, "rate": 0, "raw_debt": 0} for k, (d, c) in people.items()]

    def read(state, ps, pairs=None):
        n[0] += 1
        return 1_800_000_000, [dict(r) for r in rows]
    monkeypatch.setattr(u, "rpc", lambda *a, **k: "0x64")
    monkeypatch.setattr(u, "scan", lambda *a, **k: [])
    for f, v in (("scan_back", None), ("judge", None), ("replay", None), ("load_markets", {}), ("eth_usd", 1500.0), ("plume_usd", 1.0), ("pairs_of", [("m", "x")]), ("cross_in", None)):
        if hasattr(u, f):
            monkeypatch.setattr(u, f, lambda *a, _v=v, **k: _v)
    if hasattr(u, "plume_usd"):
        monkeypatch.setattr(u, "usd", lambda token, amount: amount / unit)
    monkeypatch.setattr(u, "read", read)
    monkeypatch.setattr(u, "evaluate", lambda state, res, p, *a: asked.append(p["user"]))
    clock = [1_800_000_000.0]
    # 時計はこの単位の中だけ差し替える（time そのものを替えると、ほかのテストが残した裏のスレッドの sleep でも時計が進む。12-25 meta）
    fake = types.ModuleType("time")
    fake.__dict__.update(time.__dict__)
    fake.time, fake.sleep = (lambda: clock[0]), (lambda s: clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(u, "time", fake)
    res = u.step({})
    assert res["errors"] == 0, res
    return asked, res, n[0]


@pytest.mark.parametrize("name", UNITS)
def test_worthless_collateral_does_not_take_the_slots(name, monkeypatch):
    u = load(name)
    dead = {f"dead{i}": (18_000 - i, 0.02) for i in range(6)}
    asked, res, _ = run(u, monkeypatch, {**dead, "small": (100, 104), "big": (900, 940)})
    assert asked == ["big", "small"] and res["liquidatable"] == 2


@pytest.mark.parametrize("name", UNITS)
def test_only_worthless_is_no_opportunity_and_near_borrower_is_still_polled(name, monkeypatch):
    u = load(name)
    asked, res, looks = run(u, monkeypatch, {"dead": (18_000, 0.02), "near": (1000, 1000 * (1 + (u.NEAR_HF - 1) / 2) / 0.86)})
    assert asked == [] and res["fail_kind"] == {"no_opportunity": 1} and looks > 1      # 前は貸し倒れが 1 人居るだけで 1 回で終わっていた
