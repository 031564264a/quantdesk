"""bots/fb_auction_comet_multi の本番の回し方（runner が RUNNER_CTX を置いた時）。ネットワークなし：在庫と「額 → 利益」だけを決めたにせのチェーンで確かめる
（12-30、notes/2026-12-30-2330-comet-discount.md）。"""
import importlib.util
import json
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_s = importlib.util.spec_from_file_location("comet_multi_live_unit", ROOT / "bots" / "fb_auction_comet_multi" / "unit.py")
u = importlib.util.module_from_spec(_s)
_s.loader.exec_module(u)
u.CHAINS.update(u.MOVED)      # Base の分は 12-31 に fb_sweep_comet へ移した。動きは同じなので、ここでは一緒に確かめる
USDC, G = 10 ** 6, 10 ** 9
A, B = "0x" + "a1" * 20, "0x" + "b2" * 20
# 02-05 の Arbitrum（Comet USDT の WBTC、ブロック 429006680）の本物の値：買う額 → 利益（ドル）
REAL = {3000: 196, 10000: 651, 25000: 1613, 50000: 3178, 75000: 4694, 100000: 6162, 150000: 8951, 200000: 11545, 300000: 16120, 400000: 19754, 600000: 23974, 714411: 24352}


def curve(x):
    """本物の値を直線でつないだもの。"""
    ks = [0, *REAL]
    for a, b in zip(ks, ks[1:]):
        if x <= b:
            return REAL.get(a, 0) + (REAL[b] - REAL.get(a, 0)) * (x - a) / (b - a)
    return REAL[714411]


def rt_no(rt):
    return int(rt[0][0], 16)


class World:
    def __init__(self, mp, chains):
        self.stock, self.slow, self.profit, self.block = {}, {}, lambda ch, asset, rt, x: curve(x), 1000
        self.price, self.probes, self.looks, self.fee, self.out = 1335.0, [], [], (2 * 10 ** 7, 0, 5 * G, 10 ** 18), set()
        self.down = False                                             # 試算の口が断っている
        mp.setattr(u, "CHAINS", {c: u.CHAINS[c] for c in chains})
        mp.setattr(u, "load_market", lambda st, ch, now: st.setdefault("market", {}).setdefault(ch, {"t": now, "comets": {self.comet(ch): {
            "base": u.CHAINS[ch]["usdc"], "scale": USDC, "assets": {A: {"feed": u.ZERO, "scale": USDC}, B: {"feed": u.ZERO, "scale": USDC}}}}}))
        mp.setattr(u, "read_stock", self.read)
        mp.setattr(u, "routes_for", lambda st, ch, lot, now: [[[f"0x{i:040x}", 0, lot["base"]]] for i in range(1, 7)])
        mp.setattr(u, "probe", self.probe)
        mp.setattr(u, "read_fee", lambda ch: (self.fee[0], self.fee))
        mp.setattr(u, "gas_of", lambda ch, data, block="latest": (1_000_000, "estimate"))
        mp.setattr(u, "warm", lambda st, ch, m, now: (1, 1))
        self.races = []
        mp.setattr(u, "judge_races", lambda st, ch, gone, hi, res: self.races.append((ch, sorted(gone))))

    @staticmethod
    def comet(ch):
        return u.CHAINS[ch]["comets"][0]

    def read(self, ch, m, block="latest"):
        self.looks.append((ch, time.time()))
        time.sleep(self.slow.get(ch, 0))
        self.block += 1
        s = {f"{self.comet(ch)}|{a}": int(x * USDC) for (c, a), x in self.stock.items() if c == ch and x}
        return self.block, self.price, self.price, s, {k: 1000 * USDC for k in s}, set()      # 1 ドルで 1 個

    def probe(self, ch, lot, jobs, reverts, block="latest", deadline=None, near=None):
        self.probes.append((ch, lot["asset"], sorted({x // USDC for _, x in jobs}), len({json.dumps(r) for r, _ in jobs})))
        got = []
        for rt, x in jobs:
            if (ch, lot["asset"]) in self.out:
                reverts.append(("sim_revert_protocol", "InsufficientReserves"))
                continue
            if self.down:
                reverts.append(("rpc_rate_limit", "429"))
                continue
            p = self.profit(ch, lot["asset"], rt_no(rt), x / USDC)
            if p > 0:
                got.append({"route": rt, "amount": x, "profit": int(p * USDC)})
            else:
                near.append((0.9 - rt_no(rt) / 100, rt, x))
                reverts.append(("sim_revert_swap", "SwapShort"))
        return got


@pytest.fixture()
def live(monkeypatch):
    def make(chains=("arbitrum",), alert=True):
        monkeypatch.setattr(u, "RUNNER_CTX", {"alert": alert, "crash": False, "heads": {}}, raising=False)
        monkeypatch.setattr(u, "LOOP_SEC", 0.6)
        return World(monkeypatch, chains)
    clean = lambda: [d.clear() for d in (u.JOBS, u.NEXT, u.ROWS, u.GASES, u.FEES, u.BOOK, u.SEEN)]  # noqa: E731
    clean()
    yield make
    for f in list(u.JOBS.values()):
        f.result()
    clean()


def _amount(it):
    return int(it["data"][2 + 8 + 128:2 + 8 + 192], 16) / USDC


def _asset(it):
    return "0x" + it["data"][2 + 8 + 64 + 24:2 + 8 + 128]


def test_reads_are_always_fresh():
    assert u.HDR == {"X-QD-Caller": u.NAME, "X-QD-Fresh": "1"} and u.NO_COOL is True


def test_offer_comes_back_at_once_and_the_slow_chain_is_taken_next_time(live):
    w, st = live(("arbitrum", "base", "optimism")), {}
    w.stock[("arbitrum", A)], w.stock[("base", A)] = 714411, 5000
    w.slow["base"], w.slow["optimism"] = 0.8, 0.3
    t = time.time()
    r = u.step(st)
    assert time.time() - t < 0.3 and [i["chain"] for i in r["intents"]] == ["arbitrum"]      # Base と Optimism の答えは待たない
    assert "base" not in st["stock"] and set(u.JOBS) == {"base", "optimism"}
    w.stock[("arbitrum", A)] = 0
    seen = []
    for _ in range(3):
        r = u.step(st)
        json.dumps(r), json.dumps(st)
        seen += [i["chain"] for i in r.get("intents", [])]
    assert "base" in seen and set(st["stock"]) == {"arbitrum", "base", "optimism"}
    assert all(k.split("|")[0] == "base" for k in st["episodes"])                            # 売り切れた Arbitrum の機会は消え、混ざらない


def test_the_first_buy_leaves_a_part_for_the_next_one(live):
    """売り場が浅いと、1 回で全部買うより分けて買う方が残る：714,411 ドル分の在庫は、まず 400,000 ドル。"""
    w = live()
    w.stock[("arbitrum", A)] = 714411
    r = u.step({})
    assert [_amount(i) for i in r["intents"]] == [400000] and r["over_limit_now"] == 0
    got = [{"route": [[u.ZERO, 0, u.ZERO]], "amount": x * USDC, "profit": REAL[x] * USDC} for x in REAL]
    lot = {"comet": u.ZERO, "asset": u.ZERO, "scale": USDC, "base_usd": 1.0, "need": 714411 * USDC}
    fee = (2 * 10 ** 7, 0, 5 * G, 10 ** 18)
    assert u.choose("arbitrum", lot, got, fee, 1335.0, quick=True)[0]["amount"] == 400000 * USDC
    assert u.choose("arbitrum", {**lot, "need": 0}, got, fee, 1335.0, quick=True)[0]["amount"] == 714411 * USDC      # 残りを見込まなければ、全部


def test_after_someone_bought_a_smaller_part_is_taken():
    """だれかが買った直後は、届くまでにさらに減る：在庫の全部ではなく、少なめに。"""
    xs = {10000: 650, 8000: 540, 5000: 345, 2000: 140}
    got = [{"route": [[u.ZERO, 0, u.ZERO]], "amount": x * USDC, "profit": p * USDC} for x, p in xs.items()]
    lot = {"comet": u.ZERO, "asset": u.ZERO, "scale": USDC, "base_usd": 1.0, "need": 10000 * USDC}
    fee = (10 ** 6, 0, 2 * G, 10 ** 18)
    pick = lambda ch, **k: u.choose(ch, {**lot, **k}, got, fee, 1335.0, quick=True)[0]["amount"] // USDC  # noqa: E731
    assert pick("optimism") == pick("arbitrum") == 10000 and pick("optimism", moved=True) == 5000 and pick("arbitrum", moved=True) == 8000


def test_known_routes_need_one_round_trip(live):
    w, st = live(), {}
    w.stock[("arbitrum", A)] = 50000
    w.profit = lambda ch, a, rt, x: curve(x) - 40 * rt                # 道 1 がいちばん良い
    u.step(st)
    assert len(w.probes) == 2 and w.probes[0][3] == 6                 # はじめて：全部の道を比べ、良い道だけ残りの額を試す
    w.probes.clear()
    w.stock[("arbitrum", A)] = 40000
    time.sleep(0.05)
    r = u.step(st)
    assert r["intents"] and len(w.probes) == 1 and w.probes[0][3] <= u.TOP_ROUTES and len(w.probes[0][2]) >= 8


def test_unprofitable_lot_is_watched_with_the_smallest_amount(live):
    w, st = live(), {}
    w.stock[("arbitrum", A)] = 20000
    w.profit = lambda ch, a, rt, x: -1
    r = u.step(st)
    k = f"arbitrum|{w.comet('arbitrum')}|{A}"
    assert "intents" not in r and st["dull"][k]["n"] >= 0
    w.probes.clear()
    st["dull"][k]["next"] = 0
    u.step(st)
    assert w.probes and all(len(p[2]) == 1 for p in w.probes)         # 見張りは、いちばん小さい額 1 つだけ
    st["dull"][k].update(next=time.time() + 60, n=3)
    n = len(w.probes)
    u.step(st)
    assert len(w.probes) == n                                         # 決めた時刻まで試さない
    w.stock[("arbitrum", A)] = 20100                                  # 在庫が 0.2% 以上動いた：すぐ試す
    w.profit = lambda ch, a, rt, x: curve(x)
    u.NEXT.clear()
    assert u.step(st)["intents"]


def test_wait_after_an_unprofitable_try_doubles():
    st, lot = {}, {"usd": 1000.0}
    gaps = []
    for i in range(9):
        u.note_dull(st, "k", lot, 100.0, True)
        gaps.append(st["dull"]["k"]["next"] - 100)
    assert gaps == [0.5, 1, 2, 4, 8, 16, 30, 30, 30]
    big = {"usd": 50000.0}
    for i in range(5):
        u.note_dull(st, "b", big, 100.0, True)
    assert st["dull"]["b"]["next"] == 101                             # 大きい在庫は、警報の間 1 秒より空けない
    u.note_dull(st, "b", big, 100.0, False)
    assert st["dull"]["b"]["next"] == 116


def test_the_second_lot_goes_while_the_first_waits(live):
    """頼んだばかりの大きい在庫の後ろに、次の在庫が隠れない。動いていない前の依頼も一緒に渡す（送る係が、見込みの大きい順に 1 本ずつ出す）。"""
    w, st, out = live(), {}, []
    w.stock[("arbitrum", A)], w.stock[("arbitrum", B)] = 50000, 20000
    for _ in range(2):
        r = u.step(st)
        out.append(([_amount(i) for i in r["intents"]], r["sec"], dict(st["asked"])))
    a, b = pytest.approx(50000 * u.ALL_PART), pytest.approx(20000 * u.ALL_PART)
    assert [x for x, _, _ in out] == [[a], [a, b]] and out[1][1] < 0.3
    ka = f"arbitrum|{w.comet('arbitrum')}|{A}"
    assert out[0][2][ka] == out[1][2][ka]                             # 一緒に渡し直しただけの依頼は、頼んだ時刻を進めない
    t = time.time()
    while True:                                                       # 在庫が動かなければ、1 秒たってから試し直して出す
        r = u.step(st)
        if r.get("intents"):
            break
    assert 0.5 < time.time() - t < 2.5 and _amount(r["intents"][0]) > 40000


def test_a_small_lot_waits_while_a_big_one_is_fought_over(live, monkeypatch):
    """大きい在庫を取り合っている間は、その 4 分の 1 より小さい在庫に、試す時間も送る番も使わない。大きい方が消えたらすぐ試す。"""
    monkeypatch.setattr(u, "HOLD_SEC", 1.2)
    for gone_at in (None, 0.4):
        w, st, seen = live(), {}, []
        [d.clear() for d in (u.JOBS, u.NEXT, u.ROWS, u.BOOK)]
        w.stock[("arbitrum", A)], w.stock[("arbitrum", B)] = 50000, 9000
        t = time.time()
        while time.time() - t < 2.2:
            seen += [(time.time() - t, _asset(i)) for i in u.step(st).get("intents", [])]
            if gone_at and time.time() - t > gone_at:
                w.stock[("arbitrum", A)] = 0
        first = min(x for x, a in seen if a == B)
        assert seen[0][1] == A and (0.4 < first < 1.2 if gone_at else 1.2 <= first < 2.2)


def test_offers_of_two_chains_are_passed_together(live):
    """依頼のファイルは毎回書き直されるので、少し前に出したほかのチェーンの依頼も一緒に渡す。在庫が消えたものは渡さない。"""
    w, st = live(("arbitrum", "base")), {}
    w.stock[("arbitrum", A)], w.stock[("base", A)], w.slow["base"] = 50000, 20000, 0.1
    assert [i["chain"] for i in u.step(st)["intents"]] == ["arbitrum"]
    assert [i["chain"] for i in u.step(st)["intents"]] == ["arbitrum", "base"]
    w.stock[("arbitrum", A)] = 0
    t, late = time.time(), []
    while time.time() - t < 1.5:
        late.append([i["chain"] for i in u.step(st).get("intents", [])])
    assert ["base"] in late and not any("arbitrum" in x for x in late[1:])


def test_a_refusing_endpoint_is_not_asked_without_a_pause(live):
    """試算の口が断っている間は、続けて聞かない（在庫がいくつ残っていても、見る間隔のまま）。"""
    w, st = live(), {}
    w.stock[("arbitrum", A)], w.stock[("arbitrum", B)], w.down = 50000, 20000, True
    u.step(st)
    assert 2 <= sum(1 for _ in w.looks) <= 4 and st["dull"] == {}


def test_a_price_move_it_saw_itself_shortens_the_interval(live):
    """runner の警報（600 秒に 1%）を待たずに、自分が読んだ値段が 0.6% 動いたら、急ぎの間隔で見る。"""
    w, st = live(alert=False), {}
    for price, want in ((1335.0, 2.5), (1335.0 * 1.005, 2.5), (1335.0 * 1.007, 0.3), (0.0, 2.5)):
        w.price = price
        u.NEXT.clear()
        w.looks.clear()
        u.step(st)
        assert u.ROWS["arbitrum"]["again"] == want and (len(w.looks) >= 2) == (want < 1)


def test_stock_taken_between_the_look_and_the_try_is_looked_at_again(live):
    w, st = live(), {}
    w.stock[("arbitrum", A)] = 50000
    w.out.add(("arbitrum", A))
    u.step(st)
    assert st["dull"][f"arbitrum|{w.comet('arbitrum')}|{A}"]["n"] == -1 and len(w.probes) >= 3      # 0.6 秒の間に何度も見直す
    w.out.clear()
    w.stock[("arbitrum", A)] = 30000
    assert u.step(st)["intents"]


def test_polygon_is_only_watched(live):
    w, st = live(("polygon",)), {}
    w.stock[("polygon", A)] = 50000
    r = u.step(st)
    assert "intents" not in r and r["sim_positive_step"] == 1 and st["episodes"]


def test_too_expensive_for_the_limit_or_the_balance_is_not_offered(live):
    w, st = live(), {}
    w.stock[("arbitrum", A)] = 50000
    w.fee = (4 * G, 0, 5 * G, 10 ** 18)                               # 1 回 5 ドルに収まらない
    r = u.step(st)
    assert "intents" not in r and r["over_limit_now"] >= 1
    w.fee = (10 ** 8, 0, 5 * G, 10 ** 13)                             # 財布の残高（0.00001 ETH）に収まらない
    assert "intents" not in u.step(st)
    w.fee = (10 ** 8, 0, 5 * G, 10 ** 18)
    assert u.step(st)["intents"]


def test_what_was_taken_by_others_is_remembered_until_the_log_is_read(live):
    w, st = live(), {}
    k = f"{w.comet('arbitrum')}|{A}"
    w.stock[("arbitrum", A)] = 50000
    u.step(st)
    w.stock[("arbitrum", A)], w.price = 20000, 0.0                    # ほかの人が買った。その回は値段が読めない
    u.step(st)
    assert w.races == [] and k in st["gone"]["arbitrum"] and st["gone"]["arbitrum"][k][1]["net_usd"] > 0
    w.stock[("arbitrum", A)], w.price = 0, 1335.0
    u.step(st)
    assert ("arbitrum", [k]) in w.races and st["gone"]["arbitrum"] == {}


def test_quiet_time_uses_the_long_interval(live):
    w, st = live(("arbitrum", "linea"), alert=False), {}
    t = time.time()
    u.step(st)
    assert len(w.looks) == 2 and 2.0 < u.NEXT["arbitrum"] - t < 3.0 and 29 < u.NEXT["linea"] - t < 31
    u.RUNNER_CTX["alert"] = True
    u.NEXT.clear()
    w.looks.clear()
    u.step(st)
    assert 2 <= sum(c == "arbitrum" for c, _ in w.looks) <= 4


def test_without_the_runner_context_every_chain_is_read_once(live, monkeypatch):
    w, st = live(("arbitrum", "base")), {}
    monkeypatch.delattr(u, "RUNNER_CTX")
    monkeypatch.setattr(u, "confirm", lambda ch, data, block="latest": 5 * USDC)
    w.stock[("arbitrum", A)], w.stock[("arbitrum", B)], w.slow["base"] = 50000, 9000, 0.2
    r = u.step(st)
    assert sorted(c for c, _ in w.looks) == ["arbitrum", "base"] and len(r["intents"]) == 2 and r["sec"] >= 0.2 and not u.JOBS
    assert "intents" not in u.step(st)                                # 45 秒は出し直さない
