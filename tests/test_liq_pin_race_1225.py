"""12-25：fb_liq_aave_mantle_agni の直しを写した清算の単位（自己完結なので、同じ関数を 1 本ずつ持つ）を、同じ条件でまとめて確かめる。
見るもの：同じブロックで読む・持ち時間を超えて待たない・読めなかった人の古い健全度を使わない・won_race は着地だけ。"""
import importlib.util
import json
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SRC = {p.parent.name: p.read_text(encoding="utf-8") for p in sorted(ROOT.glob("bots/fb_liq_*/unit.py")) if not (p.parent / "DISABLED").exists()}
PINNED = [n for n, s in SRC.items() if "PIN_GRACE_SEC = " in s]
READS = [n for n in PINNED if "\ndef _read(got)" in SRC[n]]
RACES = [n for n, s in SRC.items() if "\ndef ours(tx)" in s and "sim_first は、清算より前" in s]


def load(name):
    spec = importlib.util.spec_from_file_location("pin_" + name, ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_units_are_found():
    assert len(PINNED) >= 35 and len(READS) >= 20 and len(RACES) >= 20


@pytest.mark.parametrize("name", PINNED)
def test_reads_and_sims_use_one_block_and_never_wait_past_the_budget(name, monkeypatch):
    u, sent = load(name), []

    class Reply:
        def __init__(self, j):
            self.j = j

        def json(self):
            return self.j

    gone = []

    def post(url, json=None, headers=None, timeout=None):
        sent.append((json["method"], json["params"], timeout))
        if gone and json["method"] == "eth_call" and json["params"][1] != "latest":
            return Reply({"error": {"code": -32000, "message": gone[0]}})
        return Reply({"result": "0x01"})
    monkeypatch.setattr(u.SESSION, "post", post)
    u.PIN.update(block="0x64", until=time.time() + 5)
    u.rpc("eth_call", [{"to": "0x0"}, "latest", {"a": 1}])
    u.rpc("eth_estimateGas", [{"to": "0x0"}, "latest"])
    u.rpc("eth_call", [{"to": "0x0"}, "0x10"])                     # 番号を決めた読み取りは変えない
    assert [p[1] for _, p, _ in sent] == ["0x64", "0x64", "0x10"] and sent[0][1][2] == {"a": 1}
    assert all(0 < t <= 5 for _, _, t in sent)
    monkeypatch.setattr(u.time, "sleep", lambda s: None)
    gone.append("no available upstreams to process a request")                                # 中継のノードがそのブロックを持っていない → 最新で読み直し、数える
    assert u.rpc("eth_call", [{"to": "0x0"}, "latest"]) == "0x01" and u.PIN["lost"] == 1 and u.PIN["block"] is None
    gone[0], n = "execution reverted", len(sent)                   # ふつうの取り消しは読み直さない
    u.PIN["block"] = "0x64"
    with pytest.raises(u.RpcError):
        u.rpc("eth_call", [{"to": "0x0"}, "latest"])
    assert len(sent) == n + 1
    u.PIN["until"] = time.time() - 1
    with pytest.raises(u.requests.exceptions.ReadTimeout):
        u.rpc("eth_blockNumber", [])
    assert len(sent) == n + 1                                      # 時間切れの後は 1 回も送らない


@pytest.mark.parametrize("name", PINNED)
def test_the_pin_is_cleared_after_every_step(name, monkeypatch):
    u, seen = load(name), []

    def boom(state):
        seen.append(u.PIN["until"] - time.time())
        u.PIN["block"] = "0x64"
        raise KeyError("x")
    monkeypatch.setattr(u, "_step_run", boom)
    with pytest.raises(KeyError):
        u.step({})
    assert 0 < seen[0] <= u.STEP_BUDGET_SEC + u.PIN_GRACE_SEC and u.PIN["block"] is None and u.PIN["until"] is None


@pytest.mark.parametrize("name", READS)
def test_an_unread_borrower_is_not_judged_by_the_old_health(name, monkeypatch):
    u = load(name)
    a, b = "0x" + "a1" * 20, "0x" + "b2" * 20
    probe = []
    monkeypatch.setattr(u, "read_accounts", lambda *x: probe.append(x) or {})
    one = 1 if "v[1] * 1e18" in SRC[name] else 10 ** 18            # 健全度の持ち方（1.0 か 1e18）は単位ごとに違う
    row = (5000 if one == 1 else 5000 * 10 ** 8, 0.99 if one == 1 else 99 * 10 ** 16)
    st = {"borrowers": {a: 1, b: 1}, "acct": {a: row, b: row}, "unit": 10 ** 8, "heavy": True}
    u.PIN["read"] = set()
    assert u.unhealthy(st, {"fail_kind": {}}) == [] and probe        # 1 人も読めなかった → 誰も「割れている」と言わない
    monkeypatch.setattr(u, "read_accounts", lambda *x: {a: row})
    assert [x[0] for x in u.unhealthy(st, {"fail_kind": {}})] == [a] and u.PIN["read"] == {a}


@pytest.mark.parametrize("name", RACES)
def test_won_race_needs_our_own_landed_transaction(name, monkeypatch):
    u, a, b = load(name), "0x" + "a1" * 20, "0x" + "b2" * 20
    who = {"0x1": u.OUR_SENDER.upper().replace("0X", "0x"), "0x2": "0x" + "99" * 20}
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: {"from": who[p[0]]})
    ep = {"block": 10, "t": 0, "net_usd": 1.0}
    st = {"episodes": {a: dict(ep), b: dict(ep)}, "race_cum": {"won_race": 7, "lost_race": 2, "unknown": 1}}
    lq = [{"user": a, "block": 12, "tx": "0x1", "liquidator": "0xx"}, {"user": b, "block": 12, "tx": "0x2", "liquidator": "0xy"}]
    r = u.judge_races(st, lq, {a, b}, {"fail_kind": {}})
    assert r == {"won_race": 1, "lost_race": 1, "unknown": 0, "sim_first": 2} and not st["episodes"]
    assert st["race_cum"] == {"won_race": 1, "lost_race": 10, "unknown": 1, "sim_first": 9}      # 前の won_race 7 は「先に試算できた」だけだった
    u.judge_races(st, [], set(), {"fail_kind": {}})
    assert st["race_cum"]["sim_first"] == 9 and json.dumps(st)


@pytest.mark.parametrize("name", ["fb_liq_aavefork_bsc_cb06", "fb_liq_aave2_eth"])
def test_every_lender_is_compared_and_the_best_after_gas_is_taken(name, monkeypatch):
    u, d = load(name), "0x" + "d1" * 20
    pair = {"coll": "0x" + "c1" * 20, "debt": d, "amount": 100 * 10 ** 6, "debt_dec": 6}
    r1, r2 = (("0x" + "01" * 20, 0, d),), (("0x" + "02" * 20, 0, d),)
    profit = {(u.SRCS[0], r1): 1_000_000, (u.SRCS[0], r2): 990_000, (u.SRCS[1], r1): 1_300_000, (u.SRCS[1], r2): 1_290_000}
    gas = {r1: 900_000, r2: 300_000}
    asked = []
    monkeypatch.setattr(u, "routes_for", lambda *a: [r1, r2])
    monkeypatch.setattr(u, "dry_override", lambda: {})
    monkeypatch.setattr(u, "liq_data", lambda src, c, de, us, am, route, *m: (src, route, am))

    def call(to, data, **k):
        asked.append(data)
        return (profit[data[:2]] * data[2] // pair["amount"]).to_bytes(32, "big")
    monkeypatch.setattr(u, "call", call)
    monkeypatch.setattr(u, "gas_of", lambda data: (gas[data[1]], "estimate"))
    monkeypatch.setattr(u, "net_usd", lambda p, g, gp, nat: (g * gp / 1e18 * nat, p - g * gp / 1e18 * nat))
    monkeypatch.setattr(u, "value_usd", lambda raw, dec, *a: raw / 10 ** dec)

    def best(gas_price):
        u.ECON.update(prices={d: 1}, unit=1, base=1.0, native=3000.0, gas=gas_price)
        return u.simulate({}, "0xu", pair, 0, time.time() + 9, [])
    b = best(10 ** 6)                                   # ガスがほぼ無料 → 2 番目の貸し手の、利益が大きい道
    assert (b["src"], b["route"]) == (u.SRCS[1], r1)
    assert len([x for x in asked if x[0] == u.SRCS[1]]) == 2      # 2 番目の貸し手は良い 2 本だけ
    b = best(10 ** 9)                                   # 1 gwei：60 万ガスの差 1.8 ドル ＞ 利益の差 0.01 ドル → 軽い道
    assert (b["src"], b["route"]) == (u.SRCS[1], r2)


def test_blocks_are_pinned_right_after_the_head_except_on_hyperevm():
    for n in PINNED:
        s = SRC[n]
        assert ('PIN["block"] = hex(head)' in s) == ('CHAIN = "hyperevm"' not in s), n      # HyperEVM の公式ノードは番号を指定しても今の状態で答える
