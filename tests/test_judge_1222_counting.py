"""12-22 paper-judge：同じ価格のずれを何度も数えない・取り消しの理由を残す（ネットワークなし）。"""
import importlib.util
from pathlib import Path

from eth_abi import encode

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name + "_judge1222", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_aave2_eth_keeps_revert_reason():
    u = load("fb_liq_aave2_eth")
    e = u.RpcError({"code": 3, "message": "execution reverted", "data": "0x08c379a0" + encode(["string"], ["45"]).hex()})
    assert u.classify_revert(e) == ("sim_revert_protocol", "Error:45")
    bad = u.RpcError({"code": 3, "message": "execution reverted", "data": "0x08c379a0"})
    assert u.classify_revert(bad) == ("sim_revert_protocol", "Error:?")


def test_lag_measure_counts_open_gap_once(monkeypatch):
    u = load("ds_bridged_lag_measure")
    monkeypatch.setattr(u, "POOLS", u.POOLS[:1])
    t0, t1 = "0x" + "11" * 20, "0x" + "22" * 20
    word = lambda v: "0x" + format(v, "064x")  # noqa: E731
    price = {"gap": 1.05, "down": False}

    def rpc(chain, method, params, timeout=25):
        if price["down"]:
            raise RuntimeError("down")
        if method == "eth_gasPrice":
            return "0x1"
        if method == "eth_blockNumber":
            return "0x100"
        if method == "eth_getLogs":
            return []
        s = {v: k for k, v in u.SEL.items()}[params[0]["data"]]
        return {"token0": word(int(t0, 16)), "token1": word(int(t1, 16)), "decimals": word(18), "fee": word(500),
                "liquidity": word(10 ** 30), "slot0": word(int(price["gap"] ** 0.5 * 2 ** 96))}[s]

    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "llama_prices", lambda coins: {c.lower(): 1.0 for c in coins})
    st = {}
    a = u.step(st)
    assert a["positive"] == 1 and a["est_net_usd"] > 0
    b = u.step(st)
    assert b["positive"] == 0 and b["est_net_usd"] == 0 and b["gaps_now"] == 1      # 開いたままの割れは足さない
    price["down"] = True
    u.step(st)
    price["down"] = False
    assert u.step(st)["positive"] == 0                                             # 読めない回をはさんでも数え直さない
    price["gap"] = 1.0
    assert u.step(st)["gaps_now"] == 0
    price["gap"] = 1.05
    assert u.step(st)["positive"] == 1                                             # 閉じてからまた開いたら新しい 1 件


def test_bsc_cb06_extends_running_state(monkeypatch):
    u = load("fb_liq_aavefork_bsc_cb06")
    asked = []
    monkeypatch.setattr(u, "get_logs", lambda a, b: asked.append((a, b)) or [])
    head, floor = 140_827_057, 136_357_198
    st = {"fwd": head - 1, "back": floor, "back_floor": floor, "chunk": 125, "borrowers": {}}
    res = {"fail_kind": {}, "errors": 0}
    u.scan(st, head, res)
    assert st["back_floor"] == head - u.LOG_LAG - u.BACK_MAX and st["back"] == floor - 125 * u.BACK_CHUNKS
    assert (floor - 125, floor - 1) in asked                     # 前に読み終えた所の続きから
    keep = st["back_floor"]
    u.scan(st, head + 100, res)
    assert st["back_floor"] == keep                               # 毎回は動かさない
