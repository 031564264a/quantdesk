"""12-27 外部レビュー（211 本）の指摘のうち、組 comp_a（Compound v2 型・Venus・Tectonic・Benqi・Moola の清算 20 単位）で確かめて直したもの。

ネットワークなし。偽のチェーン（Chain）が、単位の出す eth_call をまとめ読みの中まで 1 つずつ答える。
"""
import importlib.util
from pathlib import Path

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
E18 = 10 ** 18
ZERO = "0x" + "0" * 40


def load(name):
    s = importlib.util.spec_from_file_location("r3a_" + name, ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def A(n):
    return "0x%040x" % n


def W(*v):
    return b"".join(int(x, 16).to_bytes(32, "big") if isinstance(x, str) else int(x).to_bytes(32, "big") for x in v)


def words(d):
    return [int.from_bytes(d[k:k + 32], "big") for k in range(0, len(d) - 31, 32)]


class Chain:
    """偽のチェーン。on[(宛先, 関数)] に答え（bytes か、引数の語の並び → bytes の関数）を置く。None ＝ その呼び出しだけ失敗。sim(data) → 儲け（取り消しなら None）。"""

    def __init__(self, u, monkeypatch, now=1_000_000.0):
        self.u, self.on, self.head, self.gas_price, self.logs, self.now, self.asked, self.sims, self.calls = u, {}, 1000, 10 ** 8, [], now, [], [], 0
        self.sim = lambda data: None
        self.refuse = lambda calls: False
        self.agg, self.tr = u.sel("aggregate3((address,bool,bytes)[])"), u.sel("tryAggregate(bool,(address,bytes)[])")
        monkeypatch.setattr(u, "rpc", self.rpc)
        monkeypatch.setattr(u.time, "time", lambda: self.now)
        monkeypatch.setattr(u.time, "sleep", lambda s: None)

    def set(self, to, sig, ans):
        self.on[(to, self.u.sel(sig))] = ans

    def one(self, to, data):
        self.asked.append((to, bytes(data[:4]), words(data[4:])))
        ans = self.on.get((to, bytes(data[:4])))
        return ans(words(data[4:])) if callable(ans) else ans

    def rpc(self, method, params, timeout=20):
        u = self.u
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(self.gas_price)
        if method == "eth_estimateGas":
            return hex(500_000)
        if method == "eth_getLogs":
            q = params[0]
            return [lg for lg in self.logs if int(q["fromBlock"], 16) <= int(lg["blockNumber"], 16) <= int(q["toBlock"], 16) and lg["address"] in q["address"]]
        assert method == "eth_call", method
        self.calls += 1
        to, data = params[0]["to"].lower(), bytes.fromhex(params[0]["data"][2:])
        if data[:4] in (self.agg, self.tr):
            calls = [(c[0], c[-1]) for c in decode(["(address,bool,bytes)[]"] if data[:4] == self.agg else ["bool", "(address,bytes)[]"], data[4:])[-1]]
            if self.refuse(calls):
                raise u.RpcError({"code": -32000, "message": "out of gas"})
            got = [self.one(t.lower(), d) for t, d in calls]
            return "0x" + encode(["(bool,bytes)[]"], [[(g is not None, g or b"") for g in got]]).hex()
        if params[0].get("from") and data[:4] == getattr(u, "S_RUN", b""):
            self.sims.append(data)
            got = self.sim(data)
            if isinstance(got, bytes):
                raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + got.hex()})
            if got is None:
                raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + (u.E_STEP + encode(["uint256", "bytes"], [0, b""])).hex()})
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + (u.E_NOPROFIT + W(got, 2 ** 200)).hex()})
        g = self.one(to, data)
        if g is None:
            raise u.RpcError({"code": 3, "message": "execution reverted"})
        return "0x" + g.hex()


# ---------- Compound v2 型の一族 A（comp2_old_*・basic_iotex・sumer_*・easyfi。本体は同じ文） ----------

FAM_A = ["fb_liq_comp2_old_arb", "fb_liq_comp2_old_poly", "fb_liq_sumer_arb", "fb_liq_comp2_old_aurora", "fb_liq_comp2_basic_iotex", "fb_liq_sumer_bera", "fb_liq_comp2_easyfi_poly"]
BOB, EVE = A(0xB0B), A(0xE7E)


class OldRoom(Chain):
    """部屋 1 つ：市場 cD（ドルの通貨 D、6 桁）・cE（ガスの通貨 E、2,000 ドル）。人は people[人] = (余裕, 不足)（ドル）、建玉は担保 1 E・借金 1,600 D。池は D/E の v3 が 1 つ。"""

    def __init__(self, u, monkeypatch, rooms=1, pull=False, ref=False):
        super().__init__(u, monkeypatch)
        self.D, self.E, self.pool, fac = A(0xD0), A(0xE0), A(0x9001), A(0xFAC)
        self.people, self.pos, self.scale = {}, {}, 1.0
        self.rooms = []
        for k in range(rooms):
            com, orc, cD, cE = (A(0xC000 + 16 * k + j) for j in range(4))
            self.rooms.append((com, orc, cD, cE))
            self.set(com, "getAllMarkets()", encode(["address[]"], [[cD, cE]]))
            self.set(com, "closeFactorMantissa()", None if u.SUMER else W(E18 // 2))
            self.set(com, "liquidationIncentiveMantissa()", None if u.SUMER else W(11 * E18 // 10))
            self.set(com, "oracle()", W(orc))
            self.px = {cD: E18 * 10 ** 12, cE: 2000 * E18, **getattr(self, "px", {})}
            self.set(orc, "getUnderlyingPrice(address)", lambda w: W(int(self.px[A(w[0])] * self.scale)) if self.px.get(A(w[0])) else None)
            self.set(com, "getAccountLiquidity(address)", lambda w, k=k: self.liq(k, A(w[0])))
            self.set(com, "getHypotheticalAccountLiquidity(address,address,uint256,uint256)", lambda w, k=k: (self.liq(k, A(w[0])) or b"")[32:] or None)
            for c, t in ((cD, self.D), (cE, self.E)):
                self.set(c, "underlying()", W(t))
                self.set(c, "accrueInterest()", W(0))
                self.set(c, "getCash()", W(10 ** 30))
                self.set(c, "getAccountSnapshot(address)", lambda w, c=c: self.snap(c, A(w[0])))
        cD, cE = self.rooms[0][2:]
        self.set(fac, "getPool(address,address,uint24)", lambda w: W(self.pool if w[2] == 500 else 0))
        self.set(self.D, "balanceOf(address)", W(10 ** 13))
        self.set(self.E, "balanceOf(address)", W(10 ** 24))
        for k, v in (("COMPS", tuple((f"room{k}", r[0], (r[2], 6) if ref else None, pull) for k, r in enumerate(self.rooms))), ("CASH", {self.D: (6, None), self.E: (18, cE)}),
                     ("NATIVE_REF", cE), ("NATIVE_C", ()), ("V3_FACTORIES", ((fac, "uint24", (500,)),)), ("V2_FACTORIES", ()), ("SEEDS", {}), ("OVERRIDE_OK", True), ("BACK_FLOOR", 1)):
            monkeypatch.setattr(u, k, v)
        self.sim = lambda data: 50 * 10 ** 6 if self.token(data) == self.D else 25 * 10 ** 15      # 50 ドル

    def token(self, data):
        return decode([self.u.STEP + "[]", "address", "uint256", "address[]"], data[4:])[1]

    def liq(self, room, who):
        v = self.people.get((room, who))
        return None if v is None else W(0, int(v[0] * E18 * self.scale), int(v[1] * E18 * self.scale))

    def snap(self, c, who):
        room = next(k for k, r in enumerate(self.rooms) if c in r)
        bal, debt = self.pos.get((room, who), (E18, 1600 * 10 ** 6))
        w = (0, 0 if c == self.rooms[room][2] else bal, debt if c == self.rooms[room][2] else 0, E18)
        return W(*(w[1:] + (E18,) if self.u.SUMER else w))

    def add(self, room, who, ok, short):
        self.people[(room, who)] = (ok, short)

    def step(self, st, sec=60):
        self.now, self.head = self.now + sec, self.head + 20
        r = self.u.step(st)
        assert "last_error" not in r or r["fail_kind"].get("market_config_bad") or r["errors"], r
        return r


def seeds(u, monkeypatch, **who):
    monkeypatch.setattr(u, "SEEDS", {k: tuple(v) for k, v in who.items()})


@pytest.mark.parametrize("name", FAM_A[:3])
def test_comp2_stored_read_splits_when_the_batch_is_refused(name, monkeypatch):
    """25[0]：全員の余裕の読み（利息なし）がまとめて断られたら、分けて読み直す。先頭の人を「余裕 0」にしない。"""
    u = load(name)
    c = OldRoom(u, monkeypatch)
    people = [A(0x100 + k) for k in range(3)]
    for k, a in enumerate(people):
        c.add(0, a, 100 + k, 0)
    c.refuse = lambda calls: len(calls) > 1
    st = {}
    c.refuse = lambda calls: False
    u.load_markets(st, 0)
    c.refuse = lambda calls: len(calls) > 1
    got = u.liquidity(st["mk"][0], people, False)
    assert got == {a: ((100 + k) * E18, 0) for k, a in enumerate(people)}


@pytest.mark.parametrize("name", FAM_A[:3])
def test_comp2_pool_order_follows_the_direction(name, monkeypatch):
    """26[0]：4 つの池の順位が向きで逆になるとき、どちらを先に聞いても、出る側の残高の多い順になる。"""
    a, b = A(0xA1), A(0xB1)
    pools = {100 * k: A(0x9000 + k) for k in range(1, 5)}
    want = {}
    for first in ((a, b), (b, a)):
        u = load(name)
        c = Chain(u, monkeypatch)
        monkeypatch.setattr(u, "V3_FACTORIES", ((A(0xFAC), "uint24", tuple(pools)),))
        monkeypatch.setattr(u, "V2_FACTORIES", ())
        c.set(A(0xFAC), "getPool(address,address,uint24)", lambda w: W(pools[w[2]]))
        c.set(a, "balanceOf(address)", lambda w: W(w[0] - 0x9000))              # a は池 4 が最多
        c.set(b, "balanceOf(address)", lambda w: W(0x9005 - w[0]))              # b は池 1 が最多
        st = {}
        for x, y in (first, first[::-1], first):
            got = [p[1] for p in u.pools_of(st, x, y)]
            assert want.setdefault((x, y), got) == got
    assert want == {(a, b): [pools[100], pools[200], pools[300]], (b, a): [pools[400], pools[300], pools[200]]}


@pytest.mark.parametrize("name,ref", [("fb_liq_comp2_old_poly", False), ("fb_liq_comp2_basic_iotex", True), ("fb_liq_comp2_old_arb", False)])
def test_comp2_missing_price_is_not_dust(name, ref, monkeypatch):
    """26[1]・166[0]：借金の通貨（IoTeX ではドルの基準）の値段が読めなかった回の人を「塵」として 6 時間外さない。値段が戻った次の回に試す。本物の塵は今までどおり 6 時間。"""
    u = load(name)
    c = OldRoom(u, monkeypatch, ref=ref)
    if ref:
        c.scale = 124.0                                    # 1 ドル ＝ 124 IOTX の目盛り
    monkeypatch.setattr(u, "RUNNER_CTX", {"executors": {u.CHAIN: A(0xABC)}}, raising=False)
    c.add(0, BOB, 500, 0)
    c.add(0, EVE, 500, 0)
    seeds(u, monkeypatch, room0=(BOB, EVE))
    st = {}
    c.step(st)                                             # 1 回目：みな健全
    c.add(0, BOB, 0, 20)
    c.add(0, EVE, 0, 10)
    c.pos[(0, EVE)] = (E18, 0)                             # 借金の読めない人（無い人）ではなく、下で塵にする
    c.pos[(0, EVE)] = (10 ** 12, 1600 * 10 ** 6)           # 担保がほぼ空の不良債権
    keep, c.px = c.px, {k: v for k, v in c.px.items() if k != c.rooms[0][2]}
    r = c.step(st)
    assert r["sim_positive_step"] == 0 and r["fail_kind"].get("price_unreliable") and f"0|{BOB}" not in {k for k, v in st["skip"].items() if v > c.now + 100}, r
    c.px = keep
    r = c.step(st, 61)
    assert r["sim_positive_step"] == 1 and r["candidate"]["user"] == BOB and len(r["intents"]) == 1, r
    r = c.step(st, 61)
    assert st["skip"][f"0|{EVE}"] > c.now + 5 * 3600 and f"0|{BOB}" not in st["skip"]


def test_comp2_market_that_never_has_a_price_backs_off(monkeypatch):
    """値段がずっと無い市場に建玉のある人は、読み直しの間を 1・2・4… 分と延ばす（毎回の読みで混ませない）。"""
    u = load("fb_liq_comp2_old_poly")
    c = OldRoom(u, monkeypatch)
    c.add(0, BOB, 0, 20)
    seeds(u, monkeypatch, room0=(BOB,))
    del c.px[c.rooms[0][2]]
    st, reads = {}, 0
    for _ in range(120):                                   # 2 時間
        c.asked.clear()
        c.step(st)
        reads += any(s == u.sel("getAccountSnapshot(address)") for _, s, _ in c.asked)
    assert 4 <= reads <= 9 and len(st["unread"]) == 1


@pytest.mark.parametrize("name", ["fb_liq_sumer_arb", "fb_liq_sumer_bera", "fb_liq_comp2_old_arb"])
def test_comp2_unread_person_does_not_end_the_episode(name, monkeypatch):
    """41[0]・211[0]：不足 → 読めない → 不足、は 1 件。健全と読めてからまた割れたら 2 件目。枠（余裕の少ない 40 人）の外でも、開いている人は読み直す。"""
    u = load(name)
    c = OldRoom(u, monkeypatch)
    monkeypatch.setattr(u, "HOT_N", 1)
    monkeypatch.setattr(u, "TURN_N", 1)
    crowd = [A(0x200 + k) for k in range(6)]
    for a in crowd:
        c.add(0, a, 0.5, 0)
    c.add(0, BOB, 0, 20)
    seeds(u, monkeypatch, room0=(BOB, *crowd))
    st, n = {}, []
    n.append(c.step(st)["sim_positive_step"])
    c.people[(0, BOB)] = None                              # この回だけ読めない
    n.append(c.step(st)["sim_positive_step"])
    c.add(0, BOB, 0, 20)
    n.append(c.step(st)["sim_positive_step"])
    assert n == [1, 0, 0] and "gone_block" not in st["episodes"][0]
    st["users"]["0"][BOB] = [900.0, 0.0]                   # 保存された値では余裕が多い（枠の外）
    n.append(c.step(st)["sim_positive_step"])
    assert n[-1] == 0 and "gone_block" not in st["episodes"][0]
    c.add(0, BOB, 30, 0)                                   # 治った
    c.step(st)
    assert st["episodes"][0]["gone_block"] >= c.head
    c.add(0, BOB, 0, 20)
    monkeypatch.setattr(u, "HOT_N", 40)
    assert c.step(st)["sim_positive_step"] == 1 and len(st["episodes"]) == 2


@pytest.mark.parametrize("name", ["fb_liq_sumer_arb", "fb_liq_comp2_old_poly"])
def test_comp2_first_intent_is_not_held_back_by_a_run_without_the_executor(name, monkeypatch):
    """41[1]：共有の契約の番地がまだ無い回は「出した時刻」を残さない。番地が来た回にすぐ依頼を出す。"""
    u = load(name)
    c = OldRoom(u, monkeypatch)
    c.add(0, BOB, 0, 20)
    seeds(u, monkeypatch, room0=(BOB,))
    st = {}
    r = c.step(st)
    assert r["sim_positive_step"] == 1 and "intents" not in r
    monkeypatch.setattr(u, "RUNNER_CTX", {"executors": {u.CHAIN: A(0xABC)}}, raising=False)
    r = c.step(st, 10)
    assert len(r["intents"]) == 1 and r["sim_positive_step"] == 0
    assert "intents" not in c.step(st, 10)                 # 出した後は、今までどおり RESEND_SEC は出し直さない


def test_aurora_refused_price_update_is_left_out_of_the_transaction(monkeypatch):
    """171[0]：値段の更新を断る市場があると、それを含む手順は丸ごと取り消しになる。通った更新だけを入れる。"""
    u = load("fb_liq_comp2_old_aurora")
    c = OldRoom(u, monkeypatch, pull=True)
    com, orc, cD, cE = c.rooms[0]
    c.on[(orc, u.S_PULL)] = lambda w: None if A(w[0]) == cD else b""      # 答えが空でも、通っていれば通ったと数える
    pay = c.sim

    def sim(data):
        steps = decode([u.STEP + "[]", "address", "uint256", "address[]"], data[4:])[0]
        pulled = [A(words(s[4][4:])[0]) for s in steps if s[0] == orc]
        return None if cD in pulled or cE not in pulled else pay(data)
    c.sim = sim
    c.add(0, BOB, 0, 20)
    seeds(u, monkeypatch, room0=(BOB,))
    r = c.step({})
    assert r["sim_positive_step"] == 1, r


def test_aurora_one_unreadable_room_does_not_stop_the_others(monkeypatch):
    """171[1]：1 つの部屋の一覧が読めなくても、ほかの部屋は続ける。番号はずれない。戻ったら読み直す。全部だめなら今までどおり止まる。"""
    u = load("fb_liq_comp2_old_aurora")
    c = OldRoom(u, monkeypatch, rooms=3)
    key = (c.rooms[1][0], u.sel("getAllMarkets()"))
    lst, c.on[key] = c.on[key], None
    c.add(2, BOB, 0, 20)
    c.add(1, EVE, 0, 30)
    seeds(u, monkeypatch, room1=(EVE,), room2=(BOB,))
    st = {}
    r = c.step(st)
    assert r["errors"] == 0 and r["fail_kind"].get("market_config_bad") == 1 and r["sim_positive_step"] == 1 and r["candidate"]["market"] == "room2", r
    assert [e["i"] for e in st["episodes"]] == [2]
    c.on[key] = lst
    r = c.step(st, u.MARKETS_RETRY_SEC + 1)
    assert "market_config_bad" not in r["fail_kind"] and [e["i"] for e in st["episodes"]] == [2, 1] and r["sim_positive_step"] == 1, r
    c.on[key] = None                                       # 一度読めた部屋は、次に読めなくても前の一覧で続ける
    r = c.step(st, u.MARKETS_TTL + 1)
    assert r["fail_kind"].get("market_config_bad") == 1 and len(st["mk"][1]["ct"]) == 2 and r["sim_positive_now"] == 2, r
    for room in c.rooms:
        c.on[(room[0], u.sel("getAllMarkets()"))] = None
    assert u.step({})["errors"] == 1


def test_iotex_margin_is_never_shown_in_iotx(monkeypatch):
    """166[1]：ドルの基準が読めない回に、1 で割って IOTX の額をドルと見ない。前の値で換算し、一度も読めていなければ見ない。"""
    u = load("fb_liq_comp2_basic_iotex")
    c = OldRoom(u, monkeypatch, ref=True)
    c.scale = 124.0
    c.add(0, BOB, 500, 0)
    seeds(u, monkeypatch, room0=(BOB,))
    keep, c.px = c.px, {}
    st = {}
    r = c.step(st)
    assert not r["nearest_usd"] and st["users"]["0"][BOB] is None, r
    c.px = keep
    assert c.step(st)["nearest_usd"][0]["margin_usd"] == 500
    c.px = {}
    assert c.step(st)["nearest_usd"][0]["margin_usd"] == 500


def liq_log(u, market, blk, who, by=A(0xFEE)):
    return {"address": market, "topics": [u.T_LIQ], "blockNumber": hex(blk), "transactionHash": hex(blk), "data": "0x" + W(by, who, 5, market, 7).hex()}


@pytest.mark.parametrize("name", ["fb_liq_comp2_old_arb", "fb_liq_sumer_arb"])
def test_comp2_old_win_does_not_count_for_a_later_liquidation(name, monkeypatch):
    """173[0] と同じ型（一族 A）：治ってから後の別の清算を、前の機会の記録で勝ちにしない。治ったと読む間に入った清算は、その機会のもの。"""
    u = load(name)
    c = OldRoom(u, monkeypatch)
    c.add(0, BOB, 0, 20)
    seeds(u, monkeypatch, room0=(BOB,))
    st = {}
    c.step(st)
    c.add(0, BOB, 30, 0)
    c.logs.append(liq_log(u, c.rooms[0][2], c.head + 15, BOB))
    c.step(st)
    assert st["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0}
    c.logs.append(liq_log(u, c.rooms[0][2], c.head + 30, BOB))
    c.step(st)
    c.step(st)
    assert st["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 0}


@pytest.mark.parametrize("what", ["gas", "native", "cash"])
def test_comp2_unknown_gas_or_profit_price_is_not_a_result(what, monkeypatch):
    """ガス単価 0・ガスの通貨や利益の通貨の値段が読めない回は、黒字にも赤字にもしない（price_unreliable、短い休み）。"""
    u = load("fb_liq_comp2_old_poly")
    c = OldRoom(u, monkeypatch)
    c.add(0, BOB, 0, 20)
    seeds(u, monkeypatch, room0=(BOB,))
    if what == "gas":
        c.gas_price = 0
    elif what == "native":
        monkeypatch.setattr(u, "NATIVE_REF", A(0x404))
    else:
        monkeypatch.setattr(u, "CASH", {c.D: (6, A(0x404)), c.E: (18, A(0x404))})
    st = {}
    r = c.step(st)
    assert r["sim_positive_step"] == 0 and r["fail_kind"] == {"price_unreliable": 1} and st["skip"].get(f"0|{BOB}", 0) <= c.now + 60, r
    assert what == "cash" or not c.sims                    # ガス代が数えられない回は、試算もしない


def test_comp2_broken_connection_is_not_a_long_rest(monkeypatch):
    """試算が通信の失敗だけで終わった人を 15 分休ませない。続くときは 1・2・4… 分と延ばし、一度通れば数え直す。"""
    u = load("fb_liq_comp2_old_arb")
    c = OldRoom(u, monkeypatch)
    c.add(0, BOB, 0, 20)
    seeds(u, monkeypatch, room0=(BOB,))
    real, down = u.why_of, [True]
    monkeypatch.setattr(u, "why_of", lambda e: ("rpc_denied", 0) if down[0] else real(e))
    st, key = {}, f"0|{BOB}"
    r = c.step(st)
    assert r["fail_kind"] == {"rpc_denied": 1} and st["skip"][key] == c.now + 60
    c.step(st, 61)
    assert st["skip"][key] == c.now + 120
    down[0] = False
    assert c.step(st, 121)["sim_positive_step"] == 1 and not st["unread"]


# ---------- Compound v2 型の一族 B（small_arb・segment_bob・wanlend_wan・filda_esc・filda_btt。本体は同じ文） ----------

FAM_B = ["fb_liq_comp2_small_arb", "fb_liq_comp2_segment_bob", "fb_liq_comp2_wanlend_wan", "fb_liq_comp2_filda_esc", "fb_liq_comp2_filda_btt"]


class Town(Chain):
    """Comptroller ごとに市場 mD（ドルの通貨 D、6 桁）・mW（ラップした native W、2,000 ドル）・mX（別の通貨 X、18 桁、1 ドル）。人は people[(町, 人)] = (余裕, 不足)、建玉は pos[(市場, 人)] = (預けの額, 借金)。"""

    def __init__(self, u, monkeypatch, towns=1):
        super().__init__(u, monkeypatch)
        self.W, self.D, self.X, fac = A(0xE0), A(0xD0), A(0xF0), A(0xFAC)
        self.people, self.pos, self.px, self.towns, self.pool = {}, {}, {}, [], {}
        k = 124.0 if u.USD_REF else 1.0                    # ドル建てでない値段の係（1 ドル ＝ 124）
        for i in range(towns):
            com, orc, mD, mW, mX = (A(0xC000 + 16 * i + j) for j in range(5))
            self.towns.append((com, orc, mD, mW, mX))
            self.set(com, "getAllMarkets()", encode(["address[]"], [[mD, mW, mX]]))
            self.set(com, "oracle()", W(orc))
            self.set(com, "closeFactorMantissa()", W(E18 // 2))
            self.set(com, "liquidationIncentiveMantissa()", W(11 * E18 // 10))
            self.set(com, "getAccountLiquidity(address)", lambda w, i=i: self.liq(i, A(w[0])))
            self.px.update({mD: int(E18 * 10 ** 12 * k), mW: int(2000 * E18 * k), mX: int(E18 * k)})
            self.set(orc, "getUnderlyingPrice(address)", lambda w: W(self.px.get(A(w[0]), 0)))
            for m, t in ((mD, self.D), (mW, self.W), (mX, self.X)):
                self.set(m, "comptroller()", W(com))
                self.set(m, "underlying()", W(t))
                self.set(m, "getCash()", W(10 ** 30))
                self.set(m, "getAccountSnapshot(address)", lambda w, m=m: self.snap(m, A(w[0])))
        for t in (self.W, self.D, self.X):
            self.set(t, "balanceOf(address)", lambda w, t=t: W(self.pool.get((t, A(w[0])), 10 ** 24)))
        self.pools = {}
        self.set(fac, "getPool(address,address,uint24)", lambda w: W(self.pools.get((A(w[0]), A(w[1]), w[2]), 0)))
        for n, (a, b) in enumerate(((self.W, self.D), (self.X, self.D), (self.W, self.X))):
            for j, fee in enumerate((500, 3000)):
                self.pools[(*sorted((a, b)), fee)] = A(0x9000 + 16 * n + j)
        for k_, v in (("COMPTROLLERS", tuple(t[0] for t in self.towns)), ("SKIP_MARKETS", ()), ("WNATIVE", self.W), ("CASH", {self.W: (18, 0), self.D: (6, 1)}), ("MIDS", (self.W, self.D)),
                      ("USD_REF", (self.towns[0][2], 6) if u.USD_REF else None), ("FACTORIES", (("v3", fac, "uint24", (500, 3000)),)), ("FLASH", ()), ("SEEDS", ()), ("BACK_FLOOR", 0), ("L1_USD", 0.0)):
            monkeypatch.setattr(u, k_, v)
        self.sim = lambda data: 50 * 10 ** 6 if self.token(data) == self.D else 25 * 10 ** 15      # 50 ドル

    def plan(self, data):
        return decode([self.u.STEP + "[]", "address", "uint256", "address[]"], data[4:])

    def token(self, data):
        return self.plan(data)[1]

    def liq(self, i, who):
        v = self.people.get((i, who), (10 ** 9, 0))
        return None if v is None else W(0, int(v[0] * E18), int(v[1] * E18))

    def snap(self, m, who):
        return W(0, *self.pos.get((m, who), (0, 0)), E18)

    def short(self, who, i=0, usd=20, debt=None, coll=(E18, 0)):
        """不足のある人：担保 1 W・借金 1,600 D（debt で市場と額を変えられる）。"""
        com, orc, mD, mW, mX = self.towns[i]
        self.people[(i, who)] = (0, usd)
        self.pos[(mW, who)] = coll
        m, n = debt or (mD, 1600 * 10 ** 6)
        self.pos[(m, who)] = (0, n)

    def step(self, st, sec=60, clean=True):
        self.now, self.head = self.now + sec, self.head + 20
        r = self.u.step(st)
        assert "last_error" not in r and (r["errors"] == 0 or not clean), r
        return r


CAPY = "fb_liq_capyfi_eth"                                 # 一族 B と同じ系統（Comptroller 1 つ。利息を足した後の余裕を読む。ETH の値段は Chainlink）


def town(name, monkeypatch, **k):
    u = load(name)
    t = Town(u, monkeypatch, **k)
    if name == CAPY:
        monkeypatch.setattr(u, "V4_KEYS", {})
        t.eth = [2000 * 10 ** 8, 60]                       # 値段と、何秒前の値か
        t.set(u.ETH_FEED, "latestRoundData()", lambda w: t.eth and W(1, t.eth[0] % 2 ** 256, 0, int(t.now) - t.eth[1], 1))
        t.set(u.ETH_FEED, "latestAnswer()", lambda w: t.eth and W(t.eth[0] % 2 ** 256))
    return u, t


def inner(u, *path):
    """StepFailed(1 つ目, StepFailed(2 つ目, …))。"""
    d = b""
    for i in reversed(path):
        d = u.E_STEP + encode(["uint256", "bytes"], [i, d])
    return d


@pytest.mark.parametrize("name", FAM_B)
@pytest.mark.parametrize("what", ["native", "gas", "ref"])
def test_comp2_town_holds_when_the_gas_cost_is_unknown(name, what, monkeypatch):
    """27[0]・172[0]・168[0]：ガスの通貨の値段・ガス単価・ドルの基準が読めない回は、黒字の記録も依頼も出さず、人を 6 時間（15 分）休ませない。戻った次の回に試す。"""
    u = load(name)
    if what == "ref" and not u.USD_REF:
        return
    t = Town(u, monkeypatch)
    monkeypatch.setattr(u, "RUNNER_CTX", {"executors": {u.CHAIN: A(0xABC)}}, raising=False)
    com, orc, mD, mW, mX = t.towns[0]
    t.short(BOB, debt=(mX, 1600 * E18), coll=(0, 0))
    t.pos[(mD, BOB)] = (2000 * 10 ** 6, 0)                 # 担保も売り先もドルの通貨（W の値段が無くても利益は数えられる形）
    st = {"users": [BOB]}
    keep, gas = dict(t.px), t.gas_price
    if what == "gas":
        t.gas_price = 0
    else:
        del t.px[mW if what == "native" else mD]
    r = t.step(st)
    assert r["positive"] == r["sim_positive_step"] == 0 and "intents" not in r and r["fail_kind"] == {"price_unreliable": 1} and not st["skip"], r
    t.px, t.gas_price = keep, gas
    r = t.step(st, 30)
    assert r["sim_positive_step"] == 1 and bool(r.get("intents")) == u.LIVE, r


def test_comp2_towns_do_not_share_rest_or_episodes(monkeypatch):
    """27[1]：同じ人が 2 つの町で割れている。片方が塵でも、もう片方は試す。両方プラスなら 2 件。"""
    u = load("fb_liq_comp2_small_arb")
    t = Town(u, monkeypatch, towns=2)
    t.short(BOB, 0, usd=50, debt=(t.towns[0][2], 10 ** 5))      # 0.1 ドルの塵。不足が大きいので先に見る
    t.short(BOB, 1, usd=20)
    st = {"users": [BOB]}
    r = t.step(st)
    assert r["sim_positive_step"] == 1 and r["fail_kind"] == {"dust_skipped": 1}, r
    r = t.step(st)
    assert r["opportunities"] == 1 and r["sim_positive_now"] == 1 and r["sim_positive_step"] == 0, r
    t.short(BOB, 0, usd=50)
    st["skip"] = {}
    r = t.step(st)
    assert r["sim_positive_now"] == 2 and r["sim_positive_step"] == 1, r


@pytest.mark.parametrize("name", FAM_B + [CAPY])
def test_comp2_town_missing_price_is_not_dust(name, monkeypatch):
    """168[0]：借金の市場の値段だけが読めない人を、売れない小口と同じ 6 時間は休ませない（1・2・4… 分）。戻れば試す。本物の塵は今までどおり 6 時間。"""
    u, t = town(name, monkeypatch)
    com, orc, mD, mW, mX = t.towns[0]
    t.short(BOB, debt=(mX, 1600 * E18))
    t.short(EVE, usd=10, coll=(10 ** 10, 0))
    st, keep = {"users": [BOB, EVE]}, dict(t.px)
    del t.px[mX]
    r = t.step(st)
    rest = lambda who: max([v - t.now for k, v in st["skip"].items() if k.endswith(who)] + [0])  # noqa: E731
    assert r["fail_kind"] == {"price_unreliable": 1, "dust_skipped": 1} and rest(BOB) == 60 and rest(EVE) == 6 * 3600, r
    t.step(st, 61)
    assert rest(BOB) == 120
    t.px = keep
    r = t.step(st, 121)
    assert r["sim_positive_step"] == 1 and rest(EVE) > 5 * 3600, r


@pytest.mark.parametrize("name", ["fb_liq_comp2_segment_bob", "fb_liq_comp2_small_arb"])
def test_comp2_town_tries_the_second_lender(name, monkeypatch):
    """172[1]：1 つ目の借り先の池が貸せない（流動性 0 など）時は 2 つ目で試す。清算の中で断られた時は、借り先を替えても同じなので試さない。"""
    u = load(name)
    t = Town(u, monkeypatch)
    t.short(BOB)
    dead = A(0x90FF)                                       # ドルの残高はいちばん多いのに、今の値段の所に流動性が無い池
    t.pools[(*sorted((t.W, t.D)), 100)] = dead
    t.pool[(t.D, dead)] = 10 ** 25
    monkeypatch.setattr(u, "FACTORIES", (("v3", A(0xFAC), "uint24", (100, 500, 3000)),))
    st, tried = {"users": [BOB]}, []

    def sim(data):
        tried.append(t.plan(data)[0][0][0])
        if tried[-1] == dead:
            return u.E_STEP + encode(["uint256", "bytes"], [0, u.sel("Error(string)") + encode(["string"], ["L"])])
        return inner(u, 0, 4) if dead[2:] in data.hex() else 50 * 10 ** 6
    t.sim = sim
    r = t.step(st)
    assert r["sim_positive_step"] == 1, (r, tried)
    st, tried = {"users": [BOB]}, []
    t.sim = lambda data: (tried.append(1), inner(u, 0, 1))[1]
    r = t.step(st)
    assert r["fail_kind"] == {"sim_revert_protocol": 1} and len(tried) == 3 * len(u.SIZES), (r, len(tried))      # 直の池 3 つ × 額。借り先は 1 つずつ


def borrow_log(u, market, blk, who):
    return {"address": market, "topics": [u.T_BORROW], "blockNumber": hex(blk), "transactionHash": hex(blk), "data": "0x" + W(who, 5, 6, 7).hex()}


@pytest.mark.parametrize("name", FAM_B + [CAPY])
def test_comp2_town_reads_a_new_borrower_on_the_next_round(name, monkeypatch):
    """167[0]：ログで見つけたばかりの人を、次の全員読み（10 分ごと）まで待たせない。割れていれば、その後も毎回見る。"""
    u, t = town(name, monkeypatch)
    monkeypatch.setattr(u, "LOG_CHUNK", 5000)
    t.logs.append(borrow_log(u, t.towns[0][2], t.head + 10, BOB))
    t.short(BOB)
    st = {}
    assert t.step(st)["opportunities"] == 0                # 名簿は空。全員読みの時刻だけ進む
    assert st["users"] == [BOB]
    r = t.step(st, 30)
    assert r["sim_positive_step"] == 1, r
    assert t.step(st, 30)["sim_positive_now"] == 1 and not st["new"]


@pytest.mark.parametrize("name", FAM_B)
def test_comp2_town_old_win_does_not_count_for_a_later_liquidation(name, monkeypatch):
    """173[0]：治った後の別の清算は、前の機会の記録で勝ちにしない。治ったと読む間に入った清算は、その機会のもの。ほかの町の清算も数えない。"""
    u = load(name)
    t = Town(u, monkeypatch, towns=2)
    t.short(BOB)
    st = {"users": [BOB]}
    assert t.step(st)["sim_positive_step"] == 1
    t.logs.append(liq_log(u, t.towns[1][2], t.head + 5, BOB))      # 別の町
    t.step(st)
    assert st["race_cum"] == {"won_race": 0, "lost_race": 1, "unknown": 0}
    t.people[(0, BOB)] = (30, 0)
    t.logs.append(liq_log(u, t.towns[0][2], t.head + 15, BOB))
    t.step(st)
    t.step(st)
    assert st["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 0}
    t.logs.append(liq_log(u, t.towns[0][2], t.head + 15, BOB))
    t.step(st)
    t.step(st)
    assert st["race_cum"] == {"won_race": 1, "lost_race": 2, "unknown": 0}


@pytest.mark.parametrize("name", FAM_B)
def test_comp2_town_cut_drops_the_oldest_borrowers(name, monkeypatch):
    """173[1]：名簿が上限を超えたら、さかのぼって見つけた古い人から外す（前は、新しい人から消えていた）。また借りた人は新しい側に戻る。"""
    u = load(name)
    t = Town(u, monkeypatch)
    monkeypatch.setattr(u, "MAX_BORROWERS", 4)
    monkeypatch.setattr(u, "LOG_CHUNK", 100)
    monkeypatch.setattr(u, "BACK_CHUNKS", 2)
    t.head, mD = 5000, t.towns[0][2]
    st = {"fwd": 4900}
    for k, blk in enumerate((4910, 4920, 4930)):
        t.logs.append(borrow_log(u, mD, blk, A(0x300 + k)))
    t.step(st)
    t.logs += [borrow_log(u, mD, blk, A(0x400 + k)) for k, blk in enumerate(range(4650, 4400, -60))]      # ずっと前に借りた人
    t.logs.append(borrow_log(u, mD, t.head + 5, A(0x300)))
    for _ in range(4):
        t.step(st)
    assert len(st["users"]) == 4 and {A(0x300), A(0x301), A(0x302)} <= set(st["users"]) and st["users"][-1] == A(0x300), st["users"]


@pytest.mark.parametrize("name", FAM_B + [CAPY])
def test_comp2_town_unread_person_does_not_end_the_episode(name, monkeypatch):
    """一族 A の 41[0] と同じ型：不足 → 読めない → 不足、は 1 件（毎回の読みでも、全員読みでも）。健全と読めてからまた割れたら 2 件目。"""
    u, t = town(name, monkeypatch)
    t.short(BOB)
    st, n = {"users": [BOB]}, []
    for sec in (60, u.FULL_EVERY_SEC + 1):
        n.append(t.step(st, sec)["sim_positive_step"])
        t.people[(0, BOB)] = None
        n.append(t.step(st, sec)["sim_positive_step"])
        t.people[(0, BOB)] = (0, 20)
        n.append(t.step(st, 30)["sim_positive_step"])
    assert n == [1, 0, 0, 0, 0, 0]
    t.people[(0, BOB)] = (1, 0)
    t.step(st, 30)
    t.people[(0, BOB)] = (0, 20)
    assert t.step(st, 30)["sim_positive_step"] == 1


@pytest.mark.parametrize("name", ["fb_liq_comp2_small_arb", CAPY])
def test_comp2_town_first_intent_waits_only_for_the_executor(name, monkeypatch):
    """一族 A の 41[1] と同じ型：共有の契約の番地がまだ無い回は「出した時刻」を残さない。"""
    u, t = town(name, monkeypatch)
    t.short(BOB)
    st = {"users": [BOB]}
    r = t.step(st)
    assert r["sim_positive_step"] == 1 and "intents" not in r
    monkeypatch.setattr(u, "RUNNER_CTX", {"executors": {u.CHAIN: A(0xABC)}}, raising=False)
    r = t.step(st, 10)
    assert len(r["intents"]) == 1 and r["sim_positive_step"] == 0
    assert "intents" not in t.step(st, 10)


@pytest.mark.parametrize("n", [1, 2, 5])
def test_capyfi_split_reads_keep_the_interest(n, monkeypatch):
    """24[0]：ノードのガスの上限で分けて読み直す時も、全部の片で先に利息を足す。利息を足して初めて割れる人（いちばん後ろの 1 人）を取り逃がさない。"""
    u, t = town(CAPY, monkeypatch)
    booked = [0]
    for m in t.towns[0][2:]:
        t.set(m, "accrueInterest()", lambda w: (booked.__setitem__(0, t.calls), W(0))[1])
    crowd = [A(0x500 + k) for k in range(5)]
    t.short(BOB)
    t.set(t.towns[0][0], "getAccountLiquidity(address)", lambda w: W(0, 0, 20 * E18) if A(w[0]) == BOB and booked[0] == t.calls else W(0, 5 * E18, 0))
    t.refuse = lambda calls: sum(len(d) == 36 and d[:4] == u.sel("getAccountLiquidity(address)") for _, d in calls) > n
    st = {"users": [*crowd, BOB]}
    r = t.step(st)
    assert r["shortfall_accounts"] == r["stale_short"] == 1 and r["sim_positive_step"] == 1, r


@pytest.mark.parametrize("bad", [(0, 60), (-1, 60), (2000 * 10 ** 8, 7201), None])
def test_capyfi_eth_price_must_be_positive_and_fresh(bad, monkeypatch):
    """24[1]：ETH の値段が 0・負・2 時間より古い・読めない回は、黒字の記録も依頼も出さず、人も休ませない。戻った次の回に試す。"""
    u, t = town(CAPY, monkeypatch)
    monkeypatch.setattr(u, "RUNNER_CTX", {"executors": {u.CHAIN: A(0xABC)}}, raising=False)
    t.short(BOB)
    keep, t.eth = t.eth, bad
    st = {"users": [BOB], "eth_usd": 2000.0}
    r = t.step(st)
    assert r["sim_positive_step"] == 0 and "intents" not in r and r["fail_kind"] == {"price_unreliable": 1} and not st["skip"], r
    t.eth = keep
    assert len(t.step(st, 30)["intents"]) == 1


def test_capyfi_old_win_does_not_count_for_a_later_liquidation(monkeypatch):
    """173[0] と同じ型：治った後の別の清算は、前の機会の記録で勝ちにしない。"""
    u, t = town(CAPY, monkeypatch)
    monkeypatch.setattr(u, "BACK_FLOOR", 0)
    t.short(BOB)
    st = {"users": [BOB]}
    t.step(st)
    t.people[(0, BOB)] = (300, 0)
    t.logs.append(liq_log(u, t.towns[0][2], t.head + 15, BOB))
    t.step(st)
    t.step(st)
    assert st["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0}
    t.logs.append(liq_log(u, t.towns[0][2], t.head + 15, BOB))
    t.step(st)
    t.step(st)
    assert st["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 0}


# ---------- 自分の契約で清算する部屋（benqi_avax・tectonic_cro・tectonic_d_cro・tectonic_l_cro） ----------

TEC = ["fb_liq_tectonic_cro", "fb_liq_tectonic_d_cro", "fb_liq_tectonic_l_cro"]
BEN = "fb_liq_benqi_avax"


class Own(Chain):
    """市場 cD（ドルの通貨 D、6 桁）・cE（native、2 ドル、underlying() なし）。人は people[人] = (余裕, 不足)（ドル）、建玉は pos[人] = (担保 E, 借金 D, 借金 E)。Tectonic の貸し手は D のプール 2 つ（lend）。"""

    def __init__(self, u, monkeypatch):
        super().__init__(u, monkeypatch)
        self.ben = hasattr(u, "QIAVAX")
        self.D, self.cD, self.cE = u.USDC, u.EVIDENCE_MARKET, u.QIAVAX if self.ben else u.TCRO
        self.core, self.orc = u.COMPTROLLER if self.ben else A(0xC0), A(0xC1)
        self.people, self.pos, self.px, self.gain = {}, {}, {self.cD: E18 * 10 ** 12, self.cE: 2 * E18}, 50 * 10 ** 6
        self.cash, self.lend = {self.cD: 10 ** 30, self.cE: 10 ** 30}, {100: [0x9100, 10 ** 13], 500: [0x9500, 10 ** 13]}
        for m in (self.cD, self.cE):
            self.set(m, "comptroller()" if self.ben else "tectonicCore()", W(self.core))
            self.set(m, "accrueInterest()", W(0))
            self.set(m, "getCash()", lambda w, m=m: W(self.cash[m]))
            self.set(m, "getAccountSnapshot(address)", lambda w, m=m: W(0, *self.snap(m, A(w[0])), E18))
            self.set(m, "borrowBalanceStored(address)", lambda w, m=m: W(self.snap(m, A(w[0]))[1]))
        self.set(self.cD, "underlying()", W(self.D))
        self.set(self.core, "getAllMarkets()", encode(["address[]"], [[self.cD, self.cE]]))
        self.set(self.core, "getAssetsIn(address)", encode(["address[]"], [[self.cD, self.cE]]))
        self.set(self.core, "closeFactorMantissa()", W(E18 // 2))
        self.set(self.core, "liquidationIncentiveMantissa()", W(11 * E18 // 10))
        self.set(self.core, "oracle()", W(self.orc))
        self.set(self.core, "getAccountLiquidity(address)", lambda w: self.liq(A(w[0])))
        self.set(self.orc, "getUnderlyingPrice(address)", lambda w: W(self.px[A(w[0])]) if A(w[0]) in self.px else None)
        self.set(self.D, "balanceOf(address)", lambda w: W(next((n for p, n in self.lend.values() if p == w[0]), 0)))
        self.set(u.V3_FACTORY, "getPool(address,address,uint24)", lambda w: W(self.lend[w[2]][0] if w[2] in self.lend and A(w[0]) == self.D else 0))
        self.on[(u.DRY_ADDR, u.S_LIQUIDATE)] = self.liquidate
        monkeypatch.setattr(u, "find_routes", lambda c, d: [[[A(0x9001), 0, 500, d]]])
        if self.ben:
            monkeypatch.setattr(u, "SEED_HEX", "")

    def liq(self, who):
        v = self.people.get(who, (10 ** 6, 0))
        return None if v is None else W(0, int(v[0] * E18), int(v[1] * E18))

    def snap(self, m, who):
        coll, d, e = (*self.pos.get(who, (1000 * E18, 1600 * 10 ** 6)), 0)[:3]
        return (0, d) if m == self.cD else (coll, e)

    def liquidate(self, w):
        """貸し手の残高が返済に足りない試算は取り消し（Benqi は Aave から借りるので見ない）。"""
        self.sims.append(w)
        return W(self.gain) if self.gain and (self.ben or w[4] <= next((n for p, n in self.lend.values() if p == w[0]), 0)) else None

    def step(self, st, sec=60):
        self.now, self.head = self.now + sec, self.head + 20
        r = self.u.step(st)
        assert "last_error" not in r and r["errors"] == 0, r
        return r


def own(name, monkeypatch, *people):
    """people は、直前に借りたログのある人（どれも担保 2,000 ドル・借金 1,600 ドル・不足 20 ドル）。"""
    u = load(name)
    c = Own(u, monkeypatch)
    for k, a in enumerate(people):
        c.people[a] = (0, 20)
        c.logs.append(borrow_log(u, c.cD, c.head - 50 + k, a))
    return u, c


@pytest.mark.parametrize("name", [BEN] + TEC)
def test_own_unread_person_does_not_end_the_episode(name, monkeypatch):
    """103[0]：不足 → 読めない → 不足、は 1 件で、依頼の回数も数え直さない。見る枠の外に出た人も、機会が開いている間は読む。健全と読めてからまた割れたら 2 件目。"""
    u, c = own(name, monkeypatch, BOB)
    st, n = {}, []
    for v in ((0, 20), None, (0, 20)):
        c.people[BOB] = v
        n.append(c.step(st)["sim_positive_step"])
    assert n == [1, 0, 0] and (c.ben or st["asked"][BOB][1] == 2)
    st.update(active={}, hot=[EVE], sweep_t=c.now + 10 ** 6)       # 枠の外
    r = c.step(st)
    assert r["sim_positive_step"] == 0 and r["sim_positive_now"] == 1, r
    c.people[BOB] = (30, 0)
    c.step(st)
    assert not st["episodes"]
    c.people[BOB], st["hot"] = (0, 20), [BOB]
    assert c.step(st)["sim_positive_step"] == 1


@pytest.mark.parametrize("what", ["cash", "price"])
@pytest.mark.parametrize("name", [BEN] + TEC)
def test_own_empty_market_or_missing_price_is_a_short_rest(name, what, monkeypatch):
    """105[0]：担保の市場の現金が 0・借りた通貨の値段が読めない、だけの人を 6 時間外さない。戻れば 5 分で試す。担保がほぼ空の人（塵）と、担保の無い人は今までどおり 6 時間。"""
    bare = A(0xBA2E)
    u, c = own(name, monkeypatch, BOB, EVE, bare)
    c.pos[EVE], c.pos[bare] = (10 ** 12, 1600 * 10 ** 6), (0, 1600 * 10 ** 6)
    keep = dict(c.px)
    if what == "cash":
        c.cash[c.cE] = 0
    else:
        del c.px[c.cD]
    st = {}
    r = c.step(st)
    assert r["fail_kind"] == ({"dust_skipped": 2, "price_unreliable": 1} if what == "cash" else {"price_unreliable": 3}) and st["skip"][BOB] <= c.now + 300, (r, st["skip"])
    c.px, c.cash[c.cE] = keep, 10 ** 30
    r = c.step(st, 301)
    assert r["sim_positive_step"] == 1 and r["candidates"][0]["borrower"] == BOB, r
    c.step(st)                                             # 依頼が出た回は、残りの人は次の回
    assert min(st["skip"][EVE], st["skip"][bare]) > c.now + 5 * 3600 and BOB not in st["skip"]


@pytest.mark.parametrize("name", TEC)
def test_tectonic_missing_price_is_not_a_zero_debt(name, monkeypatch):
    """104[0]：借りている市場の値段が読めなかった人を「借金 0」と覚えない（10 分ごとの全員の読みから外れる）。読めない人が先頭に居続けて、ほかの人の番を塞ぐこともない。"""
    u, c = own(name, monkeypatch)
    monkeypatch.setattr(u, "MC_CHUNK", 6)                          # 1 回に 2 人ずつ
    ds, es = [A(0x500 + k) for k in range(3)], [A(0x600 + k) for k in range(3)]
    for a in es:
        c.pos[a] = (E18, 0, 100 * E18)                             # E を 200 ドル
    c.pos[u.EVIDENCE_BORROWER] = (0, 0)
    keep = c.px.pop(c.cD)
    st = {"borrowers": {a: 1 for a in ds + es}}
    for _ in range(6):
        c.step(st)
    assert all(a not in st["debt"] for a in ds) and all(st["debt"][a] == 200 for a in es), st["debt"]
    c.px[c.cD] = keep
    for _ in range(u.SWEEP_SEC // 60 + 3):
        c.step(st)
    assert all(st["debt"][a] == 1600 for a in ds)
    del c.px[c.cD]
    for _ in range(6):
        c.step(st)
    assert all(st["debt"][a] == 1600 for a in ds)                  # 一度読めた人は、読めない回に前の額のまま


@pytest.mark.parametrize("name", TEC)
def test_tectonic_lender_balance_is_read_when_there_is_a_candidate(name, monkeypatch):
    """105[1]：貸し手のプールの残高は、候補が出た時に読み直す。覚えた 1 時間のうちに枯れたら次の貸し手、戻ればまた使う。"""
    u, c = own(name, monkeypatch, BOB)
    st = {}
    assert c.step(st)["candidates"][0]["flash"] == A(0x9100)
    c.lend[100][1] = 1
    c.now += 60
    assert c.step(st)["candidates"][0]["flash"] == A(0x9500)
    c.lend[100][1], c.lend[500][1] = 10 ** 13, 0
    assert c.step(st)["candidates"][0]["flash"] == A(0x9100)


def test_benqi_missing_price_is_not_a_zero_debt(monkeypatch):
    """23[0]：古い側のログで見つけた人の、借りている市場の値段が読めなければ、同じ所をもう一度見る。ずっと読めない市場では、人を借り手に残して先へ進む。"""
    u, c = own(BEN, monkeypatch)
    st = {}
    u.load_markets(st, c.now)
    st.update(back=95_000_000, back_floor=95_000_000, borrowers={})
    c.logs = [{"address": c.core, "topics": [u.T_DBR, "0x" + "0" * 64, "0x" + "0" * 64, "0x" + a[2:].rjust(64, "0")], "blockNumber": hex(b), "data": "0x"}
              for a, b in ((BOB, 94_995_000), (EVE, 94_985_000))]
    keep = c.px.pop(c.cD)
    u.scan_old(st)
    assert st["old"]["at"] == 95_000_000 and BOB not in st["old"]["seen"] and BOB not in st["borrowers"], st["old"]
    c.px[c.cD] = keep
    c.now += 61
    u.scan_old(st)
    assert st["debt"] == {BOB: 1600.0} and BOB in st["borrowers"] and st["old"]["at"] == 94_990_000, st["old"]
    del c.px[c.cD]
    for _ in range(30):
        c.now += 61
        u.scan_old(st)
    assert st["old"]["at"] < 94_980_000 and EVE in st["borrowers"] and EVE not in st["debt"], st["old"]
    c.px[c.cD] = keep
    u.refresh_debts(st)
    assert st["debt"][EVE] == 1600.0


def test_benqi_unread_debt_keeps_the_old_value(monkeypatch):
    """23[0]：値段が読めない回に、知っている借金を 0 で上書きしない（見張りから外れる）。まだ読めていない人は後ろに回り、ほかの人の番を塞がない。"""
    u, c = own(BEN, monkeypatch)
    monkeypatch.setattr(u, "DEBT_CHUNK", 1)
    monkeypatch.setattr(u, "DEBT_CHUNKS", 2)                       # 1 回に 2 人
    a, b, d, e = (A(0x500 + k) for k in range(4))
    c.pos[e] = (E18, 0, 100 * E18)                                 # E を 200 ドル
    keep = c.px.pop(c.cD)
    st = {}
    u.load_markets(st, c.now)
    st.update(borrowers={x: 1 for x in (a, b, d, e)}, debt={d: 1600.0})
    for _ in range(3):
        c.now += u.HEAVY_SEC
        u.refresh_debts(st)
    assert st["debt"] == {d: 1600.0, e: 200.0}
    c.px[c.cD] = keep
    c.now += u.DEBT_ROUND_SEC
    u.refresh_debts(st)
    assert st["debt"][a] == st["debt"][b] == 1600.0


def test_benqi_replay_of_a_past_block_keeps_the_current_order(monkeypatch):
    """23[1]：他人の清算を過去のブロックで再現しても、今の道の順位（次に比べる 3 つ）を書き換えない・消さない。"""
    u = load(BEN)
    cc, dd = A(0xCC), A(0xDD)
    routes = [[[A(0x9000 + k), 0, 500, dd]] for k in range(5)]
    monkeypatch.setattr(u, "find_routes", lambda *a: routes)
    best = {"latest": 4, "0x64": 0, "0x65": None}

    def call(to, data, frm=None, override=None, gas=None, block="latest"):
        k = int(decode(u.LIQ_TYPES, data[4:])[4][0][0], 16) - 0x9000
        if best[block] is None:
            raise u.RpcError({"code": 3, "message": "execution reverted"})
        return W(1000 - 100 * abs(k - best[block]))
    monkeypatch.setattr(u, "call", call)
    st, pair = {"markets": {cc: cc, dd: dd}}, {"t_coll": cc, "t_debt": dd, "repay": 10 ** 9}
    assert u.simulate(st, BOB, pair, 1000.0, 9e12, [])["route"] == routes[4]
    order = [list(r) for r in st["ranked_routes"][cc + "|" + dd]["r"]]
    assert u.simulate(st, BOB, pair, 1001.0, 9e12, [], "0x64")["route"] == routes[0]
    assert u.simulate(st, BOB, pair, 1002.0, 9e12, [], "0x65") is None
    assert [list(r) for r in st["ranked_routes"][cc + "|" + dd]["r"]] == order == [routes[4], routes[3], routes[2]]
    assert u.simulate(st, BOB, pair, 1003.0, 9e12, [])["route"] == routes[4]


@pytest.mark.parametrize("name", [BEN] + TEC)
def test_own_broken_connection_is_not_a_failed_try(name, monkeypatch):
    """試算が通信の失敗だけで終わった人は「試した」に数えない（前は取り消しと同じ 15 分の休み）。次の回にもう一度試す。取り消しなら今までどおり休む。"""
    u, c = own(name, monkeypatch, BOB)

    def broken(w):
        raise u.RpcError({"code": -32000, "message": "no available upstreams"})
    c.on[(u.DRY_ADDR, u.S_LIQUIDATE)] = broken
    st = {}
    c.now += 60
    r = u.step(st)
    assert r["fail_kind"] == {"rpc_denied": 1} and BOB not in st["skip"], (r, st["skip"])
    c.on[(u.DRY_ADDR, u.S_LIQUIDATE)] = c.liquidate
    assert c.step(st, 30)["sim_positive_step"] == 1
    c.gain = 0
    c.step(st, 30)
    assert st["skip"][BOB] == c.now + u.SKIP_FAIL_SEC


# ---------- Moola（moola_celo） ----------

MOO = "fb_liq_moola_celo"


class Moola:
    """関数を差し替えた Moola。人は hf[人] = 健全度（None ＝ 読めない）、値段は px、担保 44,000 CELO（2,000 ドル）・借金 debt USDm。儲けは profit(道の番号, 返済ドル)。"""

    def __init__(self, monkeypatch, debt=1600):
        u = self.u = load(MOO)
        self.now, self.debt, self.hf, self.head, self.tries, self.lost = 1_000_000.0, debt, {BOB: 0.9}, 1000, [], False
        self.px, self.profit = {u.WNATIVE: E18, u.USDM: 22 * E18}, lambda k, x: 0.02 * x
        self.routes = [[[A(0x9000 + k), 0, u.USDM]] for k in range(2)]
        tok = {"dec": 18, "off": False, "id": None, "s": ZERO}
        self.st = {"reserves": {u.WNATIVE: {**tok, "a": A(0xA1), "v": ZERO}, u.USDM: {**tok, "a": ZERO, "v": A(0xA2)}}, "unit": E18, "oracle": A(0xC1),
                   "borrowers": {BOB: 1}}
        monkeypatch.setattr(u.time, "time", lambda: self.now)
        for f in ("load_market", "timing", "timed"):
            monkeypatch.setattr(u, f, lambda *a: None)
        monkeypatch.setattr(u, "scan", lambda *a: [])
        monkeypatch.setattr(u, "rpc", lambda m, p, t=20: {"eth_blockNumber": hex(self.head), "eth_gasPrice": hex(10 ** 11), "eth_estimateGas": hex(500_000)}[m])
        monkeypatch.setattr(u, "refreshed", lambda calls: [self.read(d) for _to, d in calls])
        monkeypatch.setattr(u, "multicall", lambda calls: [(True, W({A(0xA1): 44_000 * E18, A(0xA2): self.debt * E18}.get(to, 0))) for to, _d in calls])
        monkeypatch.setattr(u, "routes_for", lambda *a: self.routes)
        monkeypatch.setattr(u, "call", self.call)

    def read(self, d):
        a = A(words(d[4:])[0])
        if d[:4] == self.u.S_ACCOUNT:
            return (False, b"") if self.hf[a] is None else (True, W(1, self.debt * E18, 0, 0, 0, int(self.hf[a] * E18)))
        return (True, W(self.px[a])) if a in self.px else (False, b"")

    def call(self, to, data, frm=None, override=None):
        a = decode(["(address,uint256,address)", "uint8", "address", "address", "address", "uint256", self.u.PATHS, "uint256"], data[4:])
        x, k = a[5] / E18, int(a[6][0][0][0], 16) - 0x9000
        self.tries.append((k, round(x, 1)))
        if self.lost:
            raise self.u.RpcError({"code": -32000, "message": "no available upstreams"})
        got = self.profit(k, x)
        if got <= 0:
            raise self.u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + self.u.sel("SwapShort(uint256,uint256)").hex()})
        return W(int(got * E18))

    def step(self, sec=60):
        self.now, self.head = self.now + sec, self.head + 60
        r = self.u.step(self.st)
        assert "last_error" not in r, r
        return r


def test_moola_small_loan_borrows_half_at_most_and_tries_smaller_sizes(monkeypatch):
    """37[0]：借金 800 ドルで 800 ドルを借りない（プールが受けるのは半分まで。手数料だけ増える）。半分でどの道もだめなら、いちばん少ない量で道を比べ直し、ほかの量も試す。"""
    c = Moola(monkeypatch, 800)
    u, pair = c.u, {"coll": c.u.WNATIVE, "debt": c.u.USDM, "amount": 800 * E18, "debt_dec": 18, "debt_usd": 800.0}

    def sim():
        c.tries = []
        b = u.simulate(c.st, BOB, pair, c.now, c.now + 60, [])
        return b and (b["route"], round(b["amount"] / E18, 1))
    assert sim() == (c.routes[0], 400.0) and max(x for _k, x in c.tries) == 400.0
    c.profit = lambda k, x: (0.05 * x - x * x / 2500) if k == 1 else -1        # 板が薄い：125 ドルで赤字、62.5 ドルが最良。道は 2 本目だけ通る
    assert sim() == (c.routes[1], 66.7) and c.tries[:4] == [(0, 400.0), (1, 400.0), (0, 40.0), (1, 40.0)] and (1, 100.0) in c.tries
    c.profit = lambda k, x: 0.05 * x - x * x / 10_000                           # 250 ドルが最良：半分（400 ドル）で黒字でも、少ない量も試す
    assert sim() == (c.routes[0], 160.0)
    c.profit = lambda k, x: -1
    assert sim() is None
    big = {**pair, "amount": 40_000 * E18, "debt_usd": 40_000.0}
    monkeypatch.setattr(u, "split_route", lambda *a: None)
    c.profit, c.tries = lambda k, x: 0.05 * x - x * x / 200_000, []
    b = u.simulate(c.st, BOB, big, c.now, c.now + 60, [])
    assert round(b["amount"] / E18) == 5000 and c.tries[:2] == [(0, 500.0), (1, 500.0)] and min(x for _k, x in c.tries) == 500.0       # 大口は今までどおり


def test_moola_timed_plan_is_made_again_when_the_pair_or_the_cap_changes(monkeypatch):
    """37[1]：更新の時刻に合わせた依頼は、担保・借入の通貨が替わったり、返済で上限（借入の半分）が前の量を下回ったら、選び直す。"""
    u = load(MOO)
    now, seen = [1_000_000.0], []
    pair = {"coll": u.WNATIVE, "debt": u.USDM, "amount": 41_000 * E18, "debt_usd": 41_000.0, "debt_dec": 18, "coll_usd": 50_000.0}
    monkeypatch.setattr(u.time, "time", lambda: now[0])
    monkeypatch.setattr(u, "unhealthy", lambda st, lim=1.0: [(BOB, 1, int(1.003 * E18))])
    monkeypatch.setattr(u, "latest_round", lambda: (4_469_000, int(now[0]) - 40))
    monkeypatch.setattr(u, "read_prices", lambda st: {u.USDM: 22 * E18, u.WNATIVE: E18})
    monkeypatch.setattr(u, "positions_of", lambda st, a: [])
    monkeypatch.setattr(u, "pick_pair", lambda *a: dict(pair))

    def sim(st, user, p, *a):
        seen.append((p["coll"], p["amount"] // E18))
        r = [["0x" + "11" * 20, 0, p["debt"]]]
        return {"src": 3, "route": r, "amount": min(6850 * E18, p["amount"] // 2), "profit": 170 * E18, "data": b"", "split": None}
    monkeypatch.setattr(u, "simulate", sim)
    monkeypatch.setattr(u, "gas_of", lambda d: (1_900_000, "estimate"))
    st = {"unit": E18}

    def ask():
        now[0] += 60
        res = {"fail_kind": {}, "errors": 0}
        u.timed(st, 100, now[0], res)
        a = decode(["(address,uint256,address)", "uint8", "address", "address", "address", "uint256", u.PATHS, "uint256"], bytes.fromhex(res["intents"][0]["data"][10:]))
        return a[2], a[5] // E18
    assert ask() == ask() == (u.WNATIVE, 6850) and len(seen) == 1                       # 同じ組なら 10 分は選び直さない
    pair["amount"] = 9_000 * E18                                                        # 大きく返した：前の 6,850 は上限 4,500 を超える
    assert ask() == (u.WNATIVE, 4500) and len(seen) == 2
    pair["coll"] = u.EURM                                                               # いちばん大きい担保が替わった
    assert ask() == (u.EURM, 4500) and len(seen) == 3 and ask() == (u.EURM, 4500) and len(seen) == 3


def test_moola_unread_person_keeps_the_episode_and_rests_are_short(monkeypatch):
    """37（追加）：健全度を読めなかった人の機会を閉じない・値段が読めない人を 6 時間外さない・通信の失敗だけの試算で 30 分休ませない。"""
    c = Moola(monkeypatch)
    got = []
    for hf in (0.9, None, 0.9):
        c.hf[BOB] = hf
        got.append(c.step()["sim_positive_step"])
    assert got == [1, 0, 0]
    c.st["borrowers"] = {}                                  # 名簿の上限で外れても、機会が開いている人は読む
    assert c.step()["sim_positive_now"] == 1
    c.st["borrowers"], c.hf[BOB] = {BOB: 1}, 1.2
    c.step()
    assert not c.st["episodes"]
    c.hf[BOB], px = 0.9, c.px.pop(c.u.EURM, None)
    c.st["reserves"][c.u.EURM] = {"dec": 18, "off": False, "id": None, "s": ZERO, "a": ZERO, "v": A(0xA2)}
    c.st["reserves"][c.u.USDM]["v"] = A(0xA3)               # 借金は EURm だけ。その値段が読めない
    r = c.step()
    assert r["fail_kind"] == {"price_unreliable": 1} and c.st["skip"][BOB] == c.now + 300, (r["fail_kind"], c.st["skip"], px)
    c.px[c.u.EURM] = 25 * E18
    assert c.step(301)["sim_positive_step"] == 1
    c.debt = 0.4
    c.step()
    assert c.st["skip"][BOB] == c.now + c.u.SKIP_DUST_SEC   # 塵は今までどおり 6 時間
    c.st["skip"], c.debt, c.lost = {}, 1600, True
    r = c.step()
    assert r["fail_kind"] == {"rpc_denied": 1} and BOB not in c.st["skip"], (r["fail_kind"], c.st["skip"])
    c.lost, c.profit = False, lambda k, x: -1
    c.step()
    assert c.st["skip"][BOB] == c.now + c.u.SKIP_FAIL_SEC


# ---------- 清算の勝ち負け（moola・venus 3 本。判定の文は同じ） ----------

VEN = ["fb_liq_venus_eth", "fb_liq_venus_arb", "fb_liq_venus_zksync"]


@pytest.mark.parametrize("name", [MOO] + VEN)
def test_races_ask_the_sender_even_without_an_earlier_simulation(name, monkeypatch):
    """106[1]：試算の記録が無い人の清算も送信者を見る（うちの取引を lost_race にしない）。送信者を読めなければ unknown。同じ清算者には 1 回しか聞かない。"""
    u, sender, asked = load(name), {}, []

    def rpc(m, p, timeout=20):
        assert m == "eth_getTransactionByHash"
        asked.append(p[0])
        if sender.get(p[0]) is None:
            raise u.RpcError({"code": -32000, "message": "no available upstreams"})
        return {"from": sender[p[0]]}
    monkeypatch.setattr(u, "rpc", rpc)
    st = {}

    def judge(tx, who, frm, user=BOB, known=(BOB,), **ep):
        sender[tx] = frm
        st["episodes"] = {user: {"block": 90, "t": 1, "net_usd": 1.0}} if ep else {}
        res = {"fail_kind": {}, "errors": 0}
        r = u.judge_races(st, [{"block": 100, "tx": tx, "liquidator": who, "user": user}], set(known), res)
        return next(k for k in ("won_race", "lost_race", "unknown") if r[k]), r["sim_first"], res["fail_kind"]
    ours, bot, other = u.OUR_SENDER, A(0xB07), A(0x07E)
    assert judge("0x1", bot, None) == ("unknown", 0, {}) and judge("0x2", bot, None, sim=1) == ("unknown", 1, {})      # 読めない → 決めない・覚えない
    assert judge("0x3", bot, ours.upper().replace("0X", "0x")) == ("won_race", 0, {})
    assert judge("0x4", other, EVE) == ("lost_race", 0, {"race_lost": 1}) and judge("0x5", other, EVE, sim=1) == ("lost_race", 1, {"race_lost": 1})
    assert judge("0x6", bot, ours, sim=1) == ("won_race", 1, {})
    assert asked == ["0x1", "0x2", "0x3", "0x4"]                                                                        # 清算者ごとに 1 回
    assert judge("0x7", A(0x5), EVE, user=EVE) == ("unknown", 0, {}) and len(asked) == 4                                # 知らなかった人は聞かない
    for k in range(300):
        judge(hex(100 + k), A(0x10000 + k), EVE)
    assert len(st["senders"]) <= 200


# ---------- Venus（venus_eth・venus_arb・venus_zksync） ----------

class Venus(Chain):
    """市場 vD（USDC、1 ドル）・vE（WETH、2,000 ドル）。人は people[人] = (余裕, 不足)（ドル）、建玉は pos[人] = (担保 WETH, 借金 USDC)。broken に入れた (関数, 市場) は読めない。儲けは gain（USDC）。"""

    def __init__(self, u, monkeypatch):
        super().__init__(u, monkeypatch)
        self.vD, self.vE, orc = A(0xD1), A(0xE1), A(0xC1)
        self.people, self.pos, self.broken, self.naps, self.gain = {}, {}, set(), [], 50 * 10 ** 6
        com = u.COMPTROLLER
        self.set(com, "getAllMarkets()", encode(["address[]"], [[self.vD, self.vE]]))
        self.set(com, "oracle()", W(orc))
        self.set(com, "getAccountLiquidity(address)", lambda w: self.liq(A(w[0])))
        self.set(com, "checkMembership(address,address)", lambda w: None if ("member", A(w[1])) in self.broken else W(1))
        self.set(orc, "getUnderlyingPrice(address)", lambda w: None if ("price", A(w[0])) in self.broken else W({self.vD: 10 ** 30, self.vE: 2000 * E18}[A(w[0])]))
        for v, t in ((self.vD, u.USDC), (self.vE, u.WNATIVE)):
            self.set(v, "underlying()", W(t))
            self.set(v, "getAccountSnapshot(address)", lambda w, v=v: self.snap(v, A(w[0])))
        self.pools = {(u.WNATIVE, u.USDC): A(0x9001)}
        if hasattr(u, "SYNC_FACTORY"):
            self.set(u.SYNC_FACTORY, "getPool(address,address)", lambda w: None if ("pool", 0) in self.broken else W(self.pools.get((A(w[0]), A(w[1])), 0)))
        self.sim = lambda data: self.gain or None
        if hasattr(u, "S_LIQUIDATE"):
            self.on[(u.DRY_ADDR, u.S_LIQUIDATE)] = lambda w: W(self.gain) if self.gain else None
        monkeypatch.setattr(u, "nap", self.nap)
        monkeypatch.setattr(u, "SEEDS", (), raising=False)
        monkeypatch.setattr(u, "RUNNER_CTX", {"executors": {"ethereum": A(0xE8EC)}}, raising=False)

    def nap(self, sec):
        self.naps.append(sec)
        self.now += sec

    def liq(self, who):
        v = self.people.get(who, (10 ** 6, 0))
        return None if v is None else W(9, 0, 0) if v == "code" else W(0, int(v[0] * E18), int(v[1] * E18))

    def snap(self, v, who):
        if ("snap", v) in self.broken:
            return None
        coll, debt = self.pos.get(who, (E18, 1600 * 10 ** 6))
        return W(0, 0, debt, E18) if v == self.vD else W(0, coll, 0, E18)

    def borrow(self, who):
        self.logs.append({"address": self.vD, "topics": [self.u.T_BORROW, "0x" + who[2:].rjust(64, "0")], "blockNumber": hex(self.head + 15), "data": "0x"})

    def step(self, st, sec=60):
        self.now, self.head, self.naps = self.now + sec, self.head + 20, []
        r = self.u.step(st)
        assert "last_error" not in r and r["errors"] == 0, r
        return r


def venus(name, monkeypatch, *people):
    """people は名簿に居る人（どれも担保 2,000 ドル・借金 1,600 ドル・不足 20 ドル）。"""
    u = load(name)
    c = Venus(u, monkeypatch)
    c.people = {a: (0, 20) for a in people}
    return u, c, {"borrowers": {a: {"liq": None, "short": 0, "t": 0} for a in people}}


@pytest.mark.parametrize("name", VEN)
def test_venus_returns_at_once_when_there_is_an_intent(name, monkeypatch):
    """106[0]：最初の試算で依頼が出たら、数秒おきの読み直し（最大 20 秒）に入らずに返す。依頼が無い回は今までどおり読み直し、途中で割れた人の依頼が出たらそこで返す。"""
    u, c, st = venus(name, monkeypatch, BOB, EVE)
    c.people[EVE] = (5, 0)
    r = c.step(st)
    assert len(r["intents"]) == 1 and c.naps == [] and r["polls"] == 0, r
    c.people[BOB] = (5, 0)
    r = c.step(st)
    assert "intents" not in r and len(c.naps) == r["polls"] >= 5
    nap = c.nap

    def moved(sec):
        nap(sec)
        c.people[BOB] = (0, 20) if len(c.naps) >= 2 else (5, 0)
    monkeypatch.setattr(u, "nap", moved)
    r = c.step(st)
    assert len(r["intents"]) == 1 and r["polls"] == 2, r


@pytest.mark.parametrize("what", ["snap", "member", "price"])
@pytest.mark.parametrize("name", VEN)
def test_venus_one_unread_market_is_not_dust(name, what, monkeypatch):
    """107[0]：建玉・担保に使う印・値段のどれかを 1 度読めなかっただけの人を、非対応や小口と決めない。次の回に読めれば試算する。"""
    u, c, st = venus(name, monkeypatch, BOB)
    c.broken = {(what, c.vD if what == "price" else c.vE)}
    r = c.step(st)
    b = st["borrowers"][BOB]
    assert r["fail_kind"] == {"price_unreliable": 1, "no_opportunity": 1} and "dust" not in b and BOB not in st["skip"] and u.hot_users(st) == [BOB], (r, b, st["skip"])
    c.broken = set()
    assert c.step(st, 30)["sim_positive_step"] == 1


@pytest.mark.parametrize("name", VEN)
def test_venus_dust_mark_runs_out_and_a_new_loan_clears_it(name, monkeypatch):
    """107[0]：小口の印は 6 時間で切れる（前はずっと）。また借りて大きくなった人は、印も休みも外してすぐ見る。"""
    u, c, st = venus(name, monkeypatch, BOB)
    c.pos[BOB] = (E18 // 100, 1600 * 10 ** 6)                      # 担保 20 ドル
    r = c.step(st)
    assert r["fail_kind"]["dust_skipped"] == 1 and u.hot_users(st) == [] and u.nearest_accounts(st["borrowers"]) == []
    c.now += 6 * 3600 + 1
    assert u.hot_users(st) == [BOB]
    assert c.step(st)["fail_kind"]["dust_skipped"] == 1 and u.hot_users(st) == []
    c.pos.clear()
    c.borrow(BOB)
    r = c.step(st)
    assert r["sim_positive_step"] == 1 and u.hot_users(st) == [BOB], r


@pytest.mark.parametrize("name", VEN)
def test_venus_near_person_with_an_unread_market_is_sized_again_soon(name, monkeypatch):
    """107[0]：余裕の小さい人の大きさを見る時も、読めない市場があれば小口と決めず、5 分後に見直す。"""
    u, c, st = venus(name, monkeypatch, BOB)
    c.people[BOB], c.broken = (5, 0), {("price", c.vD)}
    assert c.step(st)["sized_small"] == 0 and "small" not in st["borrowers"][BOB] and u.hot_users(st) == [BOB]
    c.broken = set()
    c.pos[BOB] = (E18, 10 ** 6)                                    # 借金 1 ドル
    assert c.step(st, 30)["sized_small"] == 0 and c.step(st, 300)["sized_small"] == 1 and u.hot_users(st) == []


@pytest.mark.parametrize("lost", [None, "code"])
@pytest.mark.parametrize("name", VEN)
def test_venus_unread_person_does_not_end_the_episode(name, lost, monkeypatch):
    """107（追加）：不足 → 読めない（番号つきの答えも）→ 不足、は 1 件で、依頼の回数も数え直さない。健全と読めてからまた割れたら 2 件目。"""
    u, c, st = venus(name, monkeypatch, BOB)
    n = []
    for v in ((0, 20), lost, (0, 20)):
        c.people[BOB] = v
        n.append(c.step(st)["sim_positive_step"])
    assert n == [1, 0, 0] and st["asked"][BOB][1] == 2
    c.people[BOB] = (5, 0)
    c.step(st)
    assert not st["episodes"]
    c.people[BOB] = (0, 20)
    assert c.step(st)["sim_positive_step"] == 1


@pytest.mark.parametrize("name", VEN)
def test_venus_unread_people_do_not_block_the_sweep(name, monkeypatch):
    """107（追加）：聞いても読めない人が順番の先頭に居続けて、ほかの人の番を塞がない。"""
    lost, ok = [A(0x500 + k) for k in range(2)], [A(0x600 + k) for k in range(4)]
    u, c, st = venus(name, monkeypatch, *lost, *ok)
    monkeypatch.setattr(u, "SWEEP_N", 2)
    c.people = {a: None for a in lost}
    for _ in range(4):
        c.step(st)
    assert all(st["borrowers"][a]["liq"] == 10 ** 6 for a in ok) and all(st["borrowers"][a]["liq"] is None for a in lost)


def test_venus_zksync_unread_factory_is_not_a_missing_route(monkeypatch):
    """107[1]：工場に聞けなかった組がある時は、欠けた道の一覧を 6 時間覚えない（空なら 30 分の休みも付けない）。前の道があればそれを使う。プールが無いと答えた時は今までどおり。"""
    u, c, st = venus(VEN[2], monkeypatch, BOB)
    c.broken = {("pool", 0)}
    r = c.step(st)
    assert r["candidates"][0]["result"] == "sim_revert_route" and st["skip"][BOB] == c.now - sum(c.naps) + u.SKIP_FAIL_SEC, (r, st["skip"])
    c.broken = set()
    r = c.step(st, 301)
    assert r["sim_positive_step"] == 1, r
    key = u.WNATIVE + "|" + u.USDC
    good = st["routes"][key]["r"]
    c.now += u.ROUTES_TTL
    c.broken = {("pool", 0)}
    c.step(st)
    assert st["routes"][key]["r"] == good and c.now - st["routes"][key]["t"] >= u.ROUTES_TTL - 300
    c.broken, c.pools = set(), {}
    r = c.step(st, u.ROUTES_TTL)
    assert r["candidates"][0]["result"] == "no_route" and st["skip"][BOB] >= c.now - sum(c.naps) + 1800 and st["routes"][key]["r"] == []


def plans(monkeypatch, got, gas):
    """venus_eth の try_users を 1 回動かす。got[組] は粗利（ドル）か例外、gas[組] はガス。組は sell（WETH を売る）・same（USDC のまま返す）。"""
    u = load(VEN[0])
    pos = [{"v": A(1), "asset": u.USDC, "debt": 10 ** 9, "price": 10 ** 30, "debt_usd": 1000.0, "coll_usd": 400.0, "member": True},
           {"v": A(2), "asset": u.WNATIVE, "debt": 0, "price": 2000 * E18, "debt_usd": 0.0, "coll_usd": 1000.0, "member": True}]
    kind = {A(1): "same", A(2): "sell"}
    monkeypatch.setattr(u, "read_prices", lambda st: {A(2): 2000 * E18})
    monkeypatch.setattr(u, "positions_of", lambda *a: pos)
    monkeypatch.setattr(u, "rpc", lambda *a, **k: hex(10 ** 9))                       # 1 gwei：550 万ガスで 11 ドル
    monkeypatch.setattr(u, "gas_of", lambda args: (gas[kind[args[2]]], "estimate"))
    monkeypatch.setattr(u, "RUNNER_CTX", {"executors": {"ethereum": A(0xABC)}}, raising=False)

    def sim(state, user, pair, *a):
        g = got[kind[pair["v_coll"]]]
        if isinstance(g, Exception):
            raise g
        fp = u.FLASH_POOLS[u.USDC][0]
        return g and {"profit": g * 10 ** 6, "amount": 10 ** 6, "route": [], "flash": fp, "args": (fp, pair["v_debt"], pair["v_coll"], pair["debt"], pair["coll"], user, 10 ** 6, [])}
    monkeypatch.setattr(u, "simulate", sim)
    st = {"market": {"v": [A(1), A(2)], "und": {A(1): u.USDC, A(2): u.WNATIVE}}, "borrowers": {BOB: {}}}
    res, cands = {"fail_kind": {}, "errors": 0, "opportunities": 0, "positive": 0, "sim_positive_step": 0, "est_net_usd": 0.0}, []
    u.try_users(st, res, [BOB], 1, 1000.0, 9e12, cands, {})
    return res, cands, st


@pytest.mark.parametrize("sell,same,want", [((10, 5_500_000), (9, 2_000_000), ("same", 5.0)), ((30, 5_500_000), (9, 2_000_000), ("sell", 19.0)), ((10, 2_500_000), (0, 0), ("sell", 5.0))])
def test_venus_eth_compares_the_two_plans_after_gas(sell, same, want, monkeypatch):
    """42[0]：売る案（粗利 10・費用 11）と同じ通貨で返す案（粗利 9・費用 4）では、純益 5 ドルの案が残る（前は粗利で選んで赤字、借り手ごと見送り）。"""
    res, cands, _st = plans(monkeypatch, {"sell": sell[0], "same": same[0]}, {"sell": sell[1], "same": same[1]})
    assert len(res["intents"]) == 1 and cands[0]["net_usd"] == want[1] and cands[0]["v_coll"] == {"same": A(1), "sell": A(2)}[want[0]], (res, cands)


@pytest.mark.parametrize("broken", ["sell", "same", "both"])
def test_venus_eth_keeps_the_plan_that_passed_when_the_other_breaks(broken, monkeypatch):
    """42[1]：片方の案で通信が切れても、もう片方の通った案で依頼を出す。両方切れたら今までどおり休ませずに次の回。"""
    cut = OSError("Read timed out")
    res, cands, st = plans(monkeypatch, {k: cut if broken in (k, "both") else 9 for k in ("sell", "same")}, {"sell": 2_000_000, "same": 2_000_000})
    if broken == "both":
        assert "intents" not in res and res["fail_kind"] == {"rpc_denied": 2} and not st["skip"] and cands == []
    else:
        assert len(res["intents"]) == 1 and res["fail_kind"] == {"rpc_denied": 1} and cands[0]["v_coll"] == {"sell": A(1), "same": A(2)}[broken], (res, cands)


# ---------- 12-29 の見直し ----------

@pytest.mark.parametrize("name", VEN)
def test_venus_unread_people_leave_the_slots(name, monkeypatch):
    """市場が 1 つ読めない人が枠の数だけ居ても、次の回はほかの人を試す。"""
    u = load(name)
    who = [A(0xB00 + i) for i in range(u.MAX_CANDIDATES + 1)]
    u, c, st = venus(name, monkeypatch, *who)
    real = u.positions_of
    monkeypatch.setattr(u, "positions_of", lambda s, user, prices: real(s, user, prices) if user == who[-1] else [{"unread": 1}])
    monkeypatch.setattr(u, "pick_pair", lambda pos, _p=u.pick_pair, **k: None if any(q.get("unread") for q in pos) else _p(pos, **k))
    assert sum(c.step(st, 30)["sim_positive_step"] for _ in range(2)) == 1


@pytest.mark.parametrize("name", VEN)
def test_venus_zero_gas_price_is_not_a_free_ride(name, monkeypatch):
    u, c, st = venus(name, monkeypatch, BOB)
    rpc = u.rpc
    monkeypatch.setattr(u, "rpc", lambda m, p, *a, **k: "0x0" if m == "eth_gasPrice" else rpc(m, p, *a, **k))
    r = c.step(st)
    assert r["sim_positive_step"] == 0 and "intents" not in r and r["fail_kind"]["price_unreliable"] == 1


@pytest.mark.parametrize("name", VEN)
def test_venus_people_who_keep_failing_leave_the_slots(name, monkeypatch):
    """試算が毎回取り消される人（休みは 25 秒）が枠の数だけ居ても、次の回はほかの人を試す。"""
    u = load(name)
    who = [A(0xB00 + i) for i in range(u.MAX_CANDIDATES + 1)]
    u, c, st = venus(name, monkeypatch, *who)
    real = u.simulate
    monkeypatch.setattr(u, "simulate", lambda state, user, pair, now, deadline, rv, *a: real(state, user, pair, now, deadline, rv, *a) if user == who[-1] else rv.append(("sim_revert_protocol", "x")))
    assert sum(c.step(st, 30)["sim_positive_step"] for _ in range(2)) == 1
