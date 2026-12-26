"""12-26 オーナー指示「0.2秒後に取られた5件を全部取れるようにして」：知らせのブロックより古い答えを使わない（X-QD-Head）。"""
import importlib.util
from pathlib import Path

import pytest

from quantdesk.agentdesk import rpc_relay as rr

ROOT = Path(__file__).resolve().parents[1]
W = lambda n: {"result": "0x" + f"{7:064x}" + f"{n:064x}"}      # noqa: E731


def router(n=2):
    ps = [rr.Provider(name=f"p{i}", url=f"http://x/{i}", chains=["base"], lanes=["live", "paper"], rps=50, monthly=10 ** 8) for i in range(n)]
    for i, p in enumerate(ps):
        p.lat_ew = 10.0 + i
    return rr.Router(ps)


def ask(r, table, i=0, head=(-1, 100), log=None):
    def send(p, body):
        if log is not None:
            log.append(p.name)
        return W(table[p.name]), 5.0
    return rr.word_at(r.call("unit", "base", "eth_call", [{"to": "0x1", "data": hex(i)}, "latest"], send, fresh=True, head=head), -1)


def test_header():
    assert rr.head_of("-1,51234567") == (-1, 51234567) and rr.head_of("12,5") == (12, 5)
    assert [rr.head_of(x) for x in (None, "", "-1,0", "-2,5", "1,2,3", "x")] == [None] * 6
    assert rr.word_at(W(9), 0) == 7 and rr.word_at({"error": {}}, 0) is None


def test_older_answer_is_asked_again_once():
    r, log = router(), []
    assert ask(r, {"p0": 98, "p1": 100}, log=log) == 100 and log == ["p0", "p1"]
    log.clear()
    assert ask(r, {"p0": 100, "p1": 100}, i=1, log=log) == 100 and len(log) == 1        # 新しければ 1 回だけ
    assert ask(router(), {"p0": 99, "p1": 97}) == 99                                    # どちらも古ければ新しい方
    assert ask(router(1), {"p0": 97}) == 97                                             # 聞く先が無ければそのまま


def test_provider_that_lags_goes_last():
    r, log = router(), []
    for p in r.providers:
        p.rps = 500                         # 枠のあふれで別の窓口に回る分を混ぜない
    for i in range(80):
        ask(r, {"p0": 97, "p1": 100}, i=i, log=log)
    log.clear()
    for i in range(80, 90):
        ask(r, {"p0": 97, "p1": 100}, i=i, log=log)
    assert log == ["p1"] * 10
    assert {p["name"]: p["late"][1] > 0.5 for p in r.stats()["providers"]} == {"p0": True, "p1": False}


def test_full_provider_does_not_make_the_late_answer_wait():
    r = router()
    r.sleep = lambda s: pytest.fail("待たない")
    p1 = r.providers[1]
    p1.window.extend([r.clock()] * 60)
    assert ask(r, {"p0": 98, "p1": 100}) == 98


@pytest.mark.parametrize("name,at", [("fb_liq_moonwell_base", -1), ("fb_liq_moonwell_split_base", -1), ("fb_liq_moonwell_early_base", None)])
def test_units_ask_with_the_head(name, at, monkeypatch):
    s = importlib.util.spec_from_file_location("h_" + name, ROOT / "bots" / name / "unit.py")
    u = importlib.util.module_from_spec(s)
    s.loader.exec_module(u)
    calls = [("0x" + "11" * 20, b"\x01\x02\x03\x04")] * 3
    if at is None:
        calls = [(u.MULTICALL3, u.S_TIME), (u.MULTICALL3, u.S_BLOCK)] + calls
    else:
        calls += [(u.MULTICALL3, u.S_BLOCKNO)]
    ans = [(True, (100 + i).to_bytes(32, "big")) for i in range(len(calls))]
    out = "0x" + u.encode(["(bool,bytes)[]"], [ans]).hex()
    seen = []

    class S:
        def post(self, url, json=None, headers=None, timeout=None):
            seen.append(headers.get("X-QD-Head"))
            return type("R", (), {"json": lambda self: {"result": out}})()
    monkeypatch.setattr(u, "WATCH_SESSION", S())
    tx = {"to": u.MULTICALL3, "gas": "0x100", "data": "0x" + (u.S_TRY + u.encode(["bool", "(address,bytes)[]"], [False, calls])).hex()}
    for n in (0, 555):
        u.HEAD["n"] = n
        assert (u.read_first("eth_call", [tx, "latest"]) if at is None else u.read_first(tx)) == out
    assert seen[0] is None
    where, n = rr.head_of(seen[1])
    assert n == 555 and rr.word_at({"result": out}, where) == (101 if at is None else 103)      # ブロックの番号の場所


@pytest.mark.parametrize("name", ["base", "split_base", "early_base"])
def test_one_read_per_block_while_heads_arrive(name, monkeypatch):
    """知らせが届いている間は次のブロックまで待つ。1 秒来なければ、今までどおり 0.1 秒ごと。"""
    s = importlib.util.spec_from_file_location("w_" + name, ROOT / f"bots/fb_liq_moonwell_{name}/unit.py")
    u = importlib.util.module_from_spec(s)
    s.loader.exec_module(u)
    asked, box = [], {"n": 7}

    class S:
        def post(self, url, json=None, headers=None, timeout=None):
            asked.append(json["params"][1])
            return type("R", (), {"json": lambda self: {"result": {"n": box["n"]}}})()
    monkeypatch.setattr(u, "HEAD_SESSION", S())
    monkeypatch.setattr(u.time, "sleep", lambda s: None)
    u.wait_head(0.1)
    u.wait_head(0.1)
    u.wait_head(-0.05)                      # 読み取りが長引いたあとも、同じブロックは読み直さない
    assert asked == [100, 300, 300]
    u.HEAD["at"] -= 5
    u.wait_head(0.1)
    u.wait_head(-0.05)
    assert asked[3:] == [100]


def test_order_is_time_plus_the_cost_of_asking_again():
    """古い割合が少し増えただけで、4 倍遅い所に負けない。ほとんど古い所は、遅くても新しい所の後。枠の小さい所は最後（送る前の確認に残す）。"""
    r = router(4)
    for p, (late, ms, month) in zip(r.providers, ((0.06, 29, 10 ** 8), (0.0, 128, 10 ** 8), (0.87, 24, 10 ** 8), (0.0, 10, 10 ** 6))):
        p.lates, p.late_ew, p.lat_ew, p.monthly = 50, late, ms, month
    got, skip = [], set()
    for _ in range(4):
        got.append(r.pick("unit", "base", "eth_call", skip, fast=True).name)
        skip.add(got[-1])
    assert got == ["p0", "p1", "p2", "p3"]


def test_spare_provider_is_kept_for_the_watch():
    """急がない読み取りは、空けておく提供元をよそが埋まっているときだけ使う。見張りと本番の確認は今までどおり。"""
    r = router()
    p0, p1 = r.providers
    p0.spare = True
    assert r.pick("unit", "base", "eth_call", fast=True).name == "p0"
    assert r.pick("live", "base", "eth_call").name == "p0"
    assert {r.pick(x, "base", "eth_call").name for x in ("unit", "paper")} == {"p1"}
    p1.window.extend([r.clock()] * 60)
    assert r.pick("unit", "base", "eth_call").name == "p0"


def test_config_keeps_two_base_providers_spare():
    import yaml
    ps = yaml.safe_load((ROOT / "config" / "agentdesk.yaml").read_text(encoding="utf-8"))["rpc"]["providers"]
    assert {p["name"] for p in ps if p.get("spare")} == {"base_public", "chainstack_base"}
