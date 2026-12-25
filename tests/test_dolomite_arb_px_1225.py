"""fb_liq_dolomite_arb：値段が動いていないブロックでは、割れていない口座を試し直さない（P226 を Arbitrum にも）。"""
import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("dolo_arb_px", ROOT / "bots" / "fb_liq_dolomite_arb" / "unit.py")
u = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)


def row(n, ratio):
    return [["0x" + f"{n:040x}", str(n)], 1, 2, ratio]


@pytest.fixture
def world(monkeypatch):
    w = {"px": {1: 10 ** 18, 2: 5 * 10 ** 18}, "open": set(), "asked": [], "gas": 0}

    def probe(items, block="latest"):
        w["asked"].append([a[1] for a, *_ in items])
        return [i for i in items if i[0][1] in w["open"]]

    def rpc(method, params, timeout=20):
        w["gas"] += method == "eth_gasPrice"
        return "0x1"

    def prices(ms, block="latest"):
        if w["px"] is None:
            raise RuntimeError("no capacity")
        return {m: w["px"][m] for m in ms if m in w["px"]}
    monkeypatch.setattr(u, "probe", probe)
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "prices", prices)
    monkeypatch.setattr(u, "attempt", lambda *a, **k: {"why": "dust_skipped"})
    w["st"] = {"hot": [row(1, 1.1), row(2, 1.2), row(3, 1.4)]}
    w["res"] = {"eth_usd": 1.0, "opportunities": 0, "errors": 0, "fail_kind": {}}
    return w


def look(w, head, full=False):
    n = len(w["asked"])
    u.once(w["st"], w["res"], head, full)
    return w["asked"][n] if len(w["asked"]) > n else []


def test_still_prices_skip_then_a_move_probes(world):
    assert look(world, 1, True) == ["1", "2", "3"]
    assert look(world, 2) == [] and look(world, 3) == []
    assert world["gas"] == 1 and world["res"]["px_still"] == 2
    world["px"][2] = int(world["px"][2] * 0.99)
    assert look(world, 4) == ["1", "2"]
    assert look(world, 5) == []


def test_first_block_always_probes_everything(world):
    look(world, 1, True)
    assert look(world, 2, True) == ["1", "2", "3"]


def test_slow_drift_adds_up(world):
    look(world, 1, True)
    seen = 0
    for i in range(10):
        world["px"][1] = int(world["px"][1] * 1.0001)
        seen += bool(look(world, 2 + i))
    assert seen >= 3


def test_open_account_is_followed_while_prices_are_still(world):
    world["open"] = {"2"}
    look(world, 1, True)
    assert look(world, 2) == ["2"] and world["st"]["open_keys"]
    world["open"] = set()
    assert look(world, 3) == ["2"] and world["st"]["open_keys"] == []


@pytest.mark.parametrize("px", [None, {1: 10 ** 18}, {1: 10 ** 18, 2: 0}])
def test_unreadable_price_probes(world, px):
    look(world, 1, True)
    world["px"] = px
    assert look(world, 2) == ["1", "2"] and look(world, 3) == ["1", "2"]
