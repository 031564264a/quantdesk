"""12-27 外部レビュー（211 本）の指摘のうち、組 aave4_fork（Aave V4 の 6 単位・Avalon／Kinza／Vena・Kaskad（Igra）・Sake）で確かめて直したもの。

通信なし（RPC は偽物、時計も偽物）。anvil の 1 本だけは tests/test_fb_liq_aave3_shared_1224.py のまねの市場を借りる（anvil・solc が無ければ飛ばす）。
Aave V4 の「共通の直し 2026-12-25」の塊は、ここでは見ない（tests/test_fb_liq_aave4_common_1225.py が見る）。
"""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]


def load(name, where="bots/{}/unit.py"):
    spec = importlib.util.spec_from_file_location("rev3fork_" + name, ROOT / where.format(name))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def A(n):
    return "0x%040x" % n


fake = load("fake_aave4_1225", "tests/{}.py")
T0, DAY = 1_800_000_000, 86_400


# ---------- Aave V4：割れる時刻の見込み（forecast） ----------

DRIFT = {"fb_liq_aave4_ethena_eth": None, "fb_liq_aave4_weeth_eth": "WETH", "fb_liq_aave4_savax_avax": "WNATIVE"}


@pytest.fixture(params=DRIFT)
def drift(request):
    """見込みを 1 回進める関数。read＝その回に読めたか、px＝ETH・AVAX の値段（ドル）。"""
    u, coin = load(request.param), DRIFT[request.param]
    st = {"reserves": {"0": {"t": A(0xC0), "asset": A(0xC0), "dec": 18}, "1": {"t": getattr(u, coin or "WETH").lower(), "asset": getattr(u, coin or "WETH").lower(), "dec": 18}}}

    def go(at, hf, debt, read=True, px=30.0):
        if read:
            st["acct"] = {A(1): [debt, hf, int(at)]}
        u.READ.clear()
        u.READ.update(ok={A(1)} if read else set(), px={"0": int(px * 1.2 * 1e8), "1": int(px * 1e8)})
        res = {}
        u.forecast(st, res, at)
        json.dumps(st)
        return res["timed"]
    return SimpleNamespace(go=go, st=st, coin=coin)


def test_forecast_stands_still_while_the_account_cannot_be_read(drift):
    """読めなかった回に、前の健全度を今の観測として使わない（使うと、割れる見込みが読めない間ずっと後ろへずれる）。"""
    drift.go(T0, 1.0100, 5000.0)
    eta = drift.go(T0 + 30 * 3600, 1.0098, 5000.0)[0]["eta"]
    for h in (31, 40, 60):
        assert drift.go(T0 + h * 3600, 0, 0, read=False)[0]["eta"] == eta
    assert drift.go(T0 + 60 * 3600, 1.0096, 5000.0)[0]["eta"] == pytest.approx(eta, abs=2)      # 読めたら、読めた時刻で続きを測る
    drift.go(T0 + 11 * DAY, 0, 0, read=False)
    assert drift.st["drift"][A(1)]["t"] == T0                                                    # 測り直す期限も、読めた時刻で見る


def test_forecast_ignores_the_price_of_the_coin_itself(drift):
    """担保も借金も同じ通貨に連動する入口で、AVAX・ETH の値段だけが 3% 動いても測り直さない。枚数が動いたら測り直す。"""
    if not drift.coin:
        pytest.skip("ドルに連動する入口（借金の額は値段で動かない）")
    drift.go(T0, 1.0100, 5000.0, px=30.0)
    drift.go(T0 + 12 * 3600, 1.00992, 5150.0, px=30.9)
    rows = drift.go(T0 + 26 * 3600, 1.0098, 4850.0, px=29.1)
    assert len(rows) == 1 and rows[0]["debt_usd"] == 4850.0 and drift.st["drift"][A(1)]["t"] == T0
    drift.go(T0 + 27 * 3600, 1.0098, 4850.0 * 0.98, px=29.1)                                      # 2% 返した
    assert drift.st["drift"][A(1)]["t"] == T0 + 27 * 3600
    drift.go(T0 + 28 * 3600, 0, 0, read=False, px=20.0)                                           # 値段だけ読めて、その人は読めなかった回
    assert drift.st["drift"][A(1)]["t"] == T0 + 27 * 3600


# ---------- Aave V4：値段・持ち高が読めない回を「売れる担保が無い」としない ----------

class Blind(fake.Chain):
    """担保（番号 0）の値段だけ、または持ち高だけが読めない回を作る。"""
    no_price = no_position = False

    def one(self, to, data, block):
        if data[:4] == self.u.S_PRICE and self.no_price and decode(["uint256"], data[4:])[0] == 0:
            return encode(["uint256"], [0])
        if data[:4] == self.u.S_STATUS and self.no_position:
            raise self.u.RpcError({"code": -32000, "message": "out of gas"})
        return super().one(to, data, block)


SPOKES = ("fb_liq_aave4_xaut_eth", "fb_liq_aave4_arc", "fb_liq_aave4_ethena_eth", "fb_liq_aave4_weeth_eth", "fb_liq_aave4_savax_avax")


@pytest.mark.parametrize("name", SPOKES)
@pytest.mark.parametrize("what", ["no_price", "no_position"])
def test_spoke_missing_reading_is_retried_at_once(name, what):
    u = load(name)
    c = Blind(u, {A(1): {"debt": 5000, "hf": 0.99}})
    st = c.state()
    setattr(c, what, True)
    r = c.run(st, 1)[0]
    kinds = r["fail_kind"]
    assert "not_sellable" not in kinds and kinds.get("price_unreliable" if what == "no_price" else "rpc_denied"), kinds
    setattr(c, what, False)
    c.clock.now += 30
    assert c.run(st, 1)[0]["sim_positive_step"] == 1                   # 次の回に試す（前は 600 秒休んだ）


@pytest.mark.parametrize("name", SPOKES)
def test_spoke_without_sellable_collateral_still_rests(name, monkeypatch):
    """値段も持ち高も読めて、売れる担保が無い人は、今までどおり長く休む。"""
    u = load(name)
    c = fake.Chain(u, {A(1): {"debt": 5000, "hf": 0.99}})
    one = c.one
    monkeypatch.setattr(c, "one", lambda to, data, block: encode(["uint256", "uint256"], [0, 1]) if data[:4] == u.S_STATUS else one(to, data, block))
    st = c.state()
    assert c.run(st, 1)[0]["fail_kind"].get("not_sellable") == 1 and st["skip"][A(1)]["until"] - c.clock.now > 500


@pytest.mark.parametrize("name", ["fb_liq_aave4_savax_avax", "fb_liq_aave4_split_avax"])
def test_small_pair_beside_an_unpriced_position_is_not_dust(name, monkeypatch):
    u = load(name)
    big, small, debt = A(0xC1), A(0xC2), A(0xD1)
    pos = [{"id": 0, "asset": big, "dec": 18, "coll": 9 * 10 ** 20, "debt": 0}, {"id": 1, "asset": small, "dec": 18, "coll": 10 ** 17, "debt": 0},
           {"id": 2, "asset": debt, "dec": 18, "coll": 0, "debt": 7 * 10 ** 20}]
    monkeypatch.setattr(u, "positions_of", lambda *a: pos)
    ask = lambda px: u.evaluate({"prices": px}, A(1), 700.0, 0.99, T0, T0 + 60, [], "0x1", 10 ** 9, 30.0)  # noqa: E731
    assert ask({big: 0, small: 10 ** 8, debt: 10 ** 8}) == ("price_unreliable", None)
    assert ask({small: 10 ** 8, big: 10 ** 8, debt: 0}) == ("price_unreliable", None)
    pos.pop(0)
    assert ask({big: 0, small: 10 ** 8, debt: 10 ** 8}) == ("dust_skipped", None)      # 値段の無い資産を持っていない人の塵は、塵のまま
    pos.pop(0)
    assert ask({big: 0, small: 10 ** 8, debt: 10 ** 8}) == ("not_sellable", None)


# ---------- Aave V4：savax（首位の再確認に落ちたら次点）・split（v2 だけの配り方） ----------

def test_savax_runner_up_wins_when_the_leader_fails_alone(monkeypatch):
    """まとめて試した首位が、1 本だけでは落ちる → 次点を選ぶ（pick_net のガスの確かめが先に落とす。直していない）。"""
    u = load("fb_liq_aave4_savax_avax")
    c = fake.Chain(u, {A(1): {"debt": 5000, "hf": 0.99}})
    lead, second = [[A(0xF001), 0, c.debt]], [[A(0xF002), 0, c.debt]]
    st = c.state()
    st["routes"][c.coll + "|" + c.debt]["r"] = [lead, second]
    sim = c.sim

    def split(data, block):
        hops, need = decode(["address", "address", "uint256", "address", "uint256", u.HOP, "uint256"], data[4:])[5:]
        if hops[0][0] == A(0xF001):
            if need < u.NO_PROFIT:                                     # 本番と同じ形（1 本だけ）では通らない
                raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + u.sel("SwapShort(uint256,uint256)").hex() + "00" * 64})
            c.users[A(1)]["gain"] = 0.02
        else:
            c.users[A(1)]["gain"] = 0.01
        return sim(data, block)
    monkeypatch.setattr(c, "sim", split)
    r = c.run(st, 1)[0]
    assert r["sim_positive_step"] == 1 and r["candidates"][0]["result"] == "sim_ok" and len(r["intents"]) == 1
    hops = decode(["address", "address", "uint256", "address", "uint256", u.HOP, "uint256"], bytes.fromhex(r["intents"][0]["data"][2:])[4:])[5]
    assert hops[0][0] == A(0xF002)


def test_split_keeps_a_route_when_v2_alone_quotes_best(monkeypatch):
    """v2 の池だけの配り方は、最後の「残り全部」を売れないので使えない → 選ぶ前に外し、次に良い池を残す。"""
    u = load("fb_liq_aave4_split_avax")
    coll, debt, v2, v3 = u.WNATIVE, u.USDT, A(0xF2), A(0xF3)
    monkeypatch.setattr(u, "POOLS", ((v2, "v2", coll, debt), (v3, "v3", coll, debt)))
    monkeypatch.setattr(u, "MIDS", ())
    monkeypatch.setattr(u, "quotes", lambda jobs, *a: [j[5] * (30 if j[0] == v2 else 29) // 10 ** 12 for j in jobs])      # v2 の方が少し高く買う
    st = {"prices": {coll: 30 * 10 ** 8, debt: 10 ** 8}, "reserves": {"0": {"asset": coll, "dec": 18}, "1": {"asset": debt, "dec": 6}}}
    pair = {"coll": coll, "debt": debt, "coll_id": 0, "debt_id": 1, "amount": 5000 * 10 ** 6, "debt_usd": 5000.0, "coll_usd": 6000.0}
    seized = [(0.0, 0), (0.5, 90 * 10 ** 18), (1.0, 180 * 10 ** 18)]
    rv = []
    plans, _ = u.make_plans(st, pair, seized, 10 ** 9, 30.0, rv, "0x1", T0 * 9)
    assert plans and rv == [] and {legs[-1][0] for _, _, legs in plans} == {v3}
    assert any(len(legs) == 1 for _, _, legs in plans)
    # v2 しか無ければ、今までどおり道なし
    monkeypatch.setattr(u, "POOLS", ((v2, "v2", coll, debt),))
    assert u.make_plans(st, pair, seized, 10 ** 9, 30.0, rv, "0x1", T0 * 9)[0] == [] and rv == [("sim_revert_route", "no_pool")]


# ---------- Avalon（Kaia）・Kinza（opBNB）・Vena（Fluent）：同じ文の 3 単位 ----------

THREE = ("fb_liq_aavefork_avalon_kaia", "fb_liq_aavefork_kinza_opbnb", "fb_liq_aavefork_vena_fluent")
WHO = [A(0xB0 + i) for i in range(6)]


class Market:
    """Aave v3 型の市場を multicall・rpc の高さでまねる。資産は native（W）・担保（C）・借入（D）。1 枚の値段は px、量は「枚」。
    lost：失敗させる読み取り {(関数の名前, 番地か人)}。gain(案, 担保, 借入, 人, 額) → 利益（None なら取り消し）。"""

    def __init__(self, u, monkeypatch, users):
        self.u, self.users, self.lost, self.now = u, users, set(), [float(T0)]
        self.W, self.C, self.D = u.WNATIVE.lower(), A(0xC0), next(c for c in list(u.CASH)[::-1])
        if self.D == self.W:                        # CASH が native だけの市場（Vena）では、native を借りる形にする
            self.D = self.W
        self.assets = list(dict.fromkeys([self.C, A(0xC1), self.D, self.W]))
        self.px = {a: 1.0 for a in self.assets}
        self.pools = {}                             # {(1 つ目, 2 つ目): [[番地, 種類, {通貨: 枚}]]}
        self.gas_price, self.built, self.asked = 10 ** 9, [], []
        self.gain = lambda plan, c, d, who, amount: amount // 20
        self.name, self.pool = u.POOLS[0]
        monkeypatch.setattr(u, "time", SimpleNamespace(time=lambda: self.now[0], sleep=lambda s: None))
        monkeypatch.setattr(u, "SEED_USERS", {self.name: " ".join(users)})
        monkeypatch.setattr(u, "CASH", {**u.CASH, self.D: 18})
        monkeypatch.setattr(u, "MIDS", ())
        monkeypatch.setattr(u, "multicall", lambda calls, block="latest": [self.one(to.lower(), bytes(d)) for to, d in calls])
        monkeypatch.setattr(u, "rpc", self.rpc)
        monkeypatch.setattr(u, "build", self.build)
        monkeypatch.setattr(u, "ask_profit", self.ask_profit)
        monkeypatch.setattr(u, "gas_of", lambda data, me: 10 ** 6)
        self.names = {u.sel(s): s.split("(")[0] for s in (
            "getReservesList()", "ADDRESSES_PROVIDER()", "getPriceOracle()", "BASE_CURRENCY_UNIT()", "FLASHLOAN_PREMIUM_TOTAL()", "getReserveData(address)", "decimals()",
            "getAssetPrice(address)", "getUserAccountData(address)", "getUserConfiguration(address)", "balanceOf(address)", "getPool(address,address,uint24)", "getPair(address,address)")}
        self.count = {}

    def rpc(self, method, params, timeout=20):
        return {"eth_blockNumber": hex(1000 + int(self.now[0] - T0)), "eth_gasPrice": hex(self.gas_price), "eth_getLogs": []}[method]

    def one(self, to, data):
        name = self.names[data[:4]]
        arg = "0x" + data[16:36].hex() if len(data) >= 36 else ""
        self.count[name] = self.count.get(name, 0) + 1
        if (name, arg) in self.lost or (name, to) in self.lost or (name, to, arg) in self.lost:
            return None
        n = lambda *v: encode(["uint256"] * len(v), [int(x) for x in v])  # noqa: E731
        ids = {a: i for i, a in enumerate(self.assets)}
        if name == "getReservesList":
            return encode(["address[]"], [self.assets])
        if name in ("ADDRESSES_PROVIDER", "getPriceOracle"):
            return n(0xAD)
        if name == "BASE_CURRENCY_UNIT":
            return n(10 ** 8)
        if name == "FLASHLOAN_PREMIUM_TOTAL":
            return n(5)
        if name == "getReserveData":
            i = ids[arg]
            return n(11000 << 32, 0, 0, 0, 0, 0, 0, i, 0xA00 + i, 0x500 + i, 0xD00 + i, 0, 0, 0, 0)
        if name == "decimals":
            return n(18)
        if name == "getAssetPrice":
            return n(self.px.get(arg, 0) * 10 ** 8)
        if name == "getUserAccountData":
            x = self.users[arg]
            return n(0, sum(q * self.px[self.at(a)] for a, q in x["debt"].items()) * 10 ** 8 or x.get("owed", 0) * 10 ** 8, 0, 0, 0, x["hf"] * 10 ** 18)
        if name == "getUserConfiguration":
            x = self.users[arg]
            return n(sum(1 << (2 * ids[self.at(a)] + 1) for a in x["coll"]) + sum(1 << (2 * ids[self.at(a)]) for a in x["debt"]))
        if name == "balanceOf":
            for p in (p for ps in self.pools.values() for p in ps):
                if p[0] == arg:
                    return n(p[2][to] * 10 ** 18)
            i, x = int(to, 16), self.users[arg]
            side = "coll" if 0xA00 <= i < 0xA10 else "debt"
            return n(sum(q for a, q in x[side].items() if ids[self.at(a)] == i % 16) * 10 ** 18)
        a, b = ("0x" + data[16 + 32 * k:36 + 32 * k].hex() for k in (0, 1))
        hits = [p for key, ps in self.pools.items() if set(key) == {a, b} for p in ps if (p[1] == "v2") == (name == "getPair")]
        fee = int.from_bytes(data[68:100], "big") if name == "getPool" else 0
        fees = self.u.V3_FACTORIES[0][2]
        k = fees.index(fee) if name == "getPool" else 0
        return n(int(hits[k][0], 16) if k < len(hits) else 0)

    def at(self, a):
        return {"C": self.C, "C2": A(0xC1), "D": self.D, "W": self.W}[a]

    def build(self, state, pool, plan, coll, debt, user, amount, least, me):
        self.built.append((plan, coll, debt, user, amount))
        return str(len(self.built) - 1).encode()

    def ask_profit(self, data, me, block="latest"):
        plan, coll, debt, user, amount = self.built[int(data)]
        self.asked.append(user)
        got = self.gain(plan, coll, debt, user, amount) if self.users[user]["hf"] < 1 else None
        return got, ("sim_negative", "NoProfit") if got is not None else ("sim_revert_protocol", "step1.2:45")

    def step(self, st, sec=0):
        self.now[0] += sec
        self.asked.clear()
        r = self.u.step(st)
        json.dumps(st), json.dumps(r)
        return r


@pytest.fixture(params=THREE)
def three(request):
    return load(request.param)


def owes(coll=6000, debt=5000, hf=0.99):
    return {"coll": {"C": coll}, "debt": {"D": debt}, "hf": hf}


def deep(m, *more):
    """担保 → 借入の v3 のプール（深い）を 1 つ置く。"""
    m.pools[(m.C, m.D)] = [[A(0xF1), "v3", {m.C: 10 ** 6, m.D: 10 ** 6}], *more]
    return m


def test_three_missing_reading_is_not_dust(three, monkeypatch):
    """値段・担保の残高・借入の残高のどれかが 1 回だけ読めない → 6 時間休ませず、次の回に試す。"""
    for lost in (("getAssetPrice", "C"), ("getAssetPrice", "D"), ("balanceOf", A(0xA00)), ("balanceOf", None)):
        m = deep(Market(three, monkeypatch, {WHO[0]: owes()}))
        what = {"C": m.C, "D": m.D, None: "0x%040x" % (0xD00 + m.assets.index(m.D))}.get(lost[1], lost[1])
        if what == m.W and lost[0] == "getAssetPrice":
            continue                                                  # 借入が native の市場では、ガスの通貨の値段が無い回（今までも休ませない）
        st, m.lost = {}, {(lost[0], what)}
        r = m.step(st)
        assert r["fail_kind"] == {"price_unreliable": 1, "no_opportunity": 1}, (lost, r)
        m.lost = set()
        assert m.step(st, 40)["sim_positive_step"] == 1, lost


def test_three_true_dust_still_rests_for_hours(three, monkeypatch):
    m = deep(Market(three, monkeypatch, {WHO[0]: {"coll": {}, "debt": {"D": 5000}, "hf": 0.0}}))      # 担保 0 の焦げ付き
    st = {}
    assert m.step(st)["fail_kind"] == {"dust_skipped": 1, "no_opportunity": 1}
    assert min(st["skip"].values()) - m.now[0] > 5 * 3600


def test_three_row_names_the_pair_that_won(three, monkeypatch):
    """2 番目の担保の方が儲かるとき、記録の担保・借金の額もその組にする。"""
    m = Market(three, monkeypatch, {WHO[0]: {"coll": {"C": 4000, "C2": 3000}, "debt": {"D": 5000}, "hf": 0.99}})
    m.pools = {(c, m.D): [[A(0xF1 + i), "v3", {c: 10 ** 6, m.D: 10 ** 6}]] for i, c in enumerate((m.C, A(0xC1)))}
    m.gain = lambda plan, c, d, who, amount: 10 ** 18 * (9 if c == A(0xC1) else 2)
    row = m.step({})["candidates"][0]
    assert row["result"] == "sim_ok" and (row["coll"], row["debt"], row["debt_usd"]) == (A(0xC1), m.D, 5000.0) and row["profit_usd"] == pytest.approx(9)


def test_three_flash_lender_is_the_best_v3_pool(three, monkeypatch):
    """担保と借金が同じ通貨：残高の首位が v2（flash に使えない）でも、2 番目の v3 から借りる。"""
    m = Market(three, monkeypatch, {WHO[0]: {"coll": {"D": 6000}, "debt": {"D": 5000}, "hf": 0.99}})
    other = next((c for c in three.CASH if c != m.D), None)
    if other is None:                                                 # CASH が 1 つの市場は、中継の通貨の側のプール
        other = A(0xC1)
        monkeypatch.setattr(three, "MIDS", (other,))
    monkeypatch.setattr(three, "V2_FACTORIES", ((A(0xFA2), A(0xFB2), False),))
    m.pools = {(other, m.D): [[A(0xF2), "v2", {other: 9 * 10 ** 6, m.D: 9 * 10 ** 6}], [A(0xF1), "v3", {other: 10 ** 6, m.D: 10 ** 6}]]}
    r = m.step({})
    assert r["sim_positive_step"] == 1 and {p["lender"] for p, *_ in m.built if p["how"] == "flash"} == {A(0xF1)}


def test_three_unusable_v2_does_not_take_a_lender_slot(three, monkeypatch):
    """借り先は 2 つまで。先に受け取れない v2 が残高の首位でも、v3 を 2 つ試す。"""
    monkeypatch.setattr(three, "V2_FACTORIES", ((A(0xFA2), A(0xFB2), False),))
    m = deep(Market(three, monkeypatch, {WHO[0]: owes()}))
    side = lambda q: {m.C: q, m.D: q}  # noqa: E731
    m.pools[(m.C, m.D)] += [[A(0xF3), "v3", side(10 ** 5)], [A(0xF2), "v2", side(9 * 10 ** 6)]]
    m.gain = lambda plan, c, d, who, amount: amount // 20 if plan["lender"] == A(0xF3) else None
    assert m.step({})["sim_positive_step"] == 1


def test_three_unread_account_is_neither_tried_nor_closed(three, monkeypatch):
    """健全度が読めなかった回：前の値で割れているとみなして試さない。機会も閉じない（次に読めたときに 2 回数えない）。"""
    m = deep(Market(three, monkeypatch, {WHO[0]: owes()}))
    st = {}
    assert m.step(st)["sim_positive_step"] == 1
    m.lost = {("getUserAccountData", WHO[0])}
    r = m.step(st, 70)
    assert not m.asked and r["opportunities"] == 0 and r["acct_unreadable"] == 1 and r["open_episodes"] == 1
    m.lost = set()
    assert m.step(st, 70)["sim_positive_step"] == 0                    # 同じ機会のまま
    m.users[WHO[0]]["hf"] = 1.2                                        # 戻ったと読めた → 閉じる
    assert m.step(st, 70)["open_episodes"] == 0
    m.users[WHO[0]]["hf"] = 0.98
    assert m.step(st, 70)["sim_positive_step"] == 1                    # 次は新しい機会


def test_three_borrow_cap_follows_the_pool(three, monkeypatch):
    """浅かったプールに流動性が戻ったら、次の回の額に出る（前は 6 時間前の残高の 9 割で止まった）。プールの番地は聞き直さない。"""
    m = Market(three, monkeypatch, {WHO[0]: owes()})
    m.pools[(m.C, m.D)] = [[A(0xF1), "v3", {m.C: 100, m.D: 100}]]
    st = {}
    m.step(st)
    asked = m.count.get("getPool")
    assert max(b[4] for b in m.built) <= 90 * 10 ** 18
    m.pools[(m.C, m.D)][0][2] = {m.C: 10 ** 6, m.D: 10 ** 6}
    m.built.clear()
    m.step(st, 70)
    assert max(b[4] for b in m.built) > 4900 * 10 ** 18 and m.count.get("getPool") == asked
    m.pools[(m.C, m.D)][0][2] = {m.C: 50, m.D: 50}                      # 逆に抜けたら、残っている分までに下げる
    m.built.clear()
    m.step(st, 70)
    assert max(b[4] for b in m.built) <= 45 * 10 ** 18


def test_three_half_read_market_is_read_again_soon(three, monkeypatch):
    m = deep(Market(three, monkeypatch, {WHO[0]: owes()}))
    st, m.lost = {}, {("getReserveData", m.C)}
    r = m.step(st)
    assert r["markets"][m.name]["reserves"] == len(m.assets) - 1 and r["fail_kind"] == {"price_unreliable": 1, "no_opportunity": 1}      # 担保の資産が欠けている → 塵と決めない
    m.lost = set()
    for _ in range(12):
        r = m.step(st, 60)
        if r["sim_positive_step"]:
            break
    assert r["sim_positive_step"] == 1 and r["markets"][m.name]["reserves"] == len(m.assets) and m.now[0] - T0 <= 720      # 6 時間待たない
    # 読み直しで一部だけ読めなかったら、前に読めた設定を残す
    m.lost = {("decimals", m.C)}
    r = m.step(st, three.MARKET_TTL + 60)
    assert r["markets"][m.name]["reserves"] == len(m.assets) and st["m"][m.name]["reserves"][m.C]["dec"] == 18
    # 全部読めたら、次は 6 時間後
    m.lost = set()
    m.step(st, 600)
    n = m.count["getReservesList"]
    m.step(st, three.MARKET_TTL - 60)
    assert m.count["getReservesList"] == n


def test_three_zero_gas_price_is_not_a_free_ride(three, monkeypatch):
    m = deep(Market(three, monkeypatch, {WHO[0]: owes()}))
    m.gas_price = 0
    r = m.step({})
    assert r["sim_positive_step"] == 0 and r["fail_kind"].get("price_unreliable") == 1


def test_three_fifth_borrower_gets_a_turn(three, monkeypatch):
    """通らない大きい 4 人がいても、次の回に 5 人目を試す（前は 25 秒の休みが毎回切れ、同じ 4 人が枠を占めた）。"""
    m = deep(Market(three, monkeypatch, {w: owes(debt=5000 - i, hf=0.99) for i, w in enumerate(WHO)}))
    m.gain = lambda plan, c, d, who, amount: amount // 20 if who in WHO[4:] else None
    st = {}
    m.step(st)
    assert set(m.asked) == set(WHO[:4])
    r = m.step(st, 60)
    assert WHO[4] in m.asked and WHO[5] in m.asked and r["sim_positive_step"] == 2
    m.step(st, 60)
    assert set(WHO[2:4]) <= set(m.asked)                               # 試していない時間の長い人から順に回る
    for w in WHO:
        m.users[w]["hf"] = 1.5
    m.step(st, 700)
    assert not st["skip"] and not st["ep"]                             # 控えは残り続けない


# ---------- Kaskad（Igra）・Sake（Soneium）：土台が同じ 2 単位の、1 回の流れ ----------

class Desk:
    """借り手の読み・値段・持ち高・試算だけを差し替えて step を流す。who：{人: (担保 {資産: ドル}, 借入 {資産: ドル})}（全員 健全度 0.99）。
    lost：値段が読めない資産。gain(人, 担保) → 利益（ドル。None なら取り消し、"rpc" なら通信の失敗）。"""

    def __init__(self, u, monkeypatch):
        self.u, self.who, self.lost, self.now, self.asked, self.gas_price = u, {}, set(), [float(T0)], [], 10 ** 9
        self.big = A(0xC1) if u.CHAIN == "soneium" else u.WETH            # 主な担保（換金できるお金）
        self.dec = {u.WNATIVE: 18, u.USDC: 6, u.USDT: 6, self.big: 18, getattr(u, "CBBTC", A(0xC8)): 8}
        self.px = {**{a: 1.0 for a in self.dec}, u.WNATIVE: 3000.0}
        self.gain = lambda user, coll: 5.0
        reserves = {a: {"dec": d, "a": A(0xA0 + i), "s": u.ZERO, "v": A(0xD0 + i), "id": i, "off": False} for i, (a, d) in enumerate(self.dec.items())}
        for name, f in {
            "time": SimpleNamespace(time=lambda: self.now[0], sleep=lambda s: None),
            "rpc": lambda method, params, timeout=20: {"eth_blockNumber": hex(1000 + int(self.now[0] - T0)), "eth_gasPrice": hex(self.gas_price)}[method],
            "load_market": lambda st, now: st.update(reserves=reserves, unit=10 ** 8),
            "scan": lambda st, head, res: st.update(borrowers={b: 0 for b in self.who}) or [],
            "unhealthy": self.unhealthy,
            "read_prices": lambda st: {a: 0 if a in self.lost else int(p * 1e8) for a, p in self.px.items()},
            "positions_of": lambda st, b: [{"asset": a, "dec": self.dec[a], "coll": self.raw(a, self.who[b][0].get(a, 0)), "debt": self.raw(a, self.who[b][1].get(a, 0))}
                                           for a in dict.fromkeys([*self.who[b][0], *self.who[b][1]])],
            "simulate": self.simulate, "gas_of": lambda data: (10 ** 6, "estimate"),
        }.items():
            monkeypatch.setattr(u, name, f)

    def raw(self, a, usd):
        return int(usd / self.px[a] * 10 ** self.dec[a])

    def unhealthy(self, st, res):
        if hasattr(self.u, "PIN"):
            self.u.PIN["read"].update(self.who)
        return sorted(((b, sum(d.values()), 99 * 10 ** 16) for b, (_, d) in self.who.items()), key=lambda x: -x[1])

    def simulate(self, state, user, pair, now, deadline, reverts, block="latest"):
        self.asked.append((user, pair["coll"]))
        g = self.gain(user, pair["coll"])
        if g is None or g == "rpc":
            reverts.append(("rpc_denied", "rpc") if g else ("sim_revert_swap", "repay_short"))
            return None
        paid = pair["coll"] if hasattr(self.u, "V2_FACTORY") else self.u.WNATIVE
        return {"src": "pool", "lender": A(1), "route": [], "exit": [], "paid": paid, "venue": A(1), "amount": 1, "pay_in": 1, "data": b"", "profit": self.raw(paid, g),
                "sendable": pair["coll"] in getattr(self.u, "CASH_OK", (pair["coll"],))}

    def step(self, st, sec=0):
        self.now[0] += sec
        self.asked.clear()
        r = self.u.step(st)
        assert "last_error" not in r, r
        json.dumps(st), json.dumps(r)
        return r


@pytest.fixture(params=["fb_liq_aavefork_kaskad_igra", "fb_liq_aavefork_sake_soneium"])
def desk(request, monkeypatch):
    return Desk(load(request.param), monkeypatch)


def test_desk_missing_price_is_not_dust(desk):
    """主な担保の値段だけが 1 回読めない → 残りの小さい担保を見て「塵」「担保なし」と決めて 6 時間休まず、次の回に試す。"""
    for coll in ({desk.big: 3000, desk.u.USDT: 0.1}, {desk.big: 3000}):
        desk.who, st, desk.lost = {WHO[0]: (coll, {desk.u.USDC: 2000})}, {}, {desk.big}
        r = desk.step(st)
        assert r["fail_kind"] == {"price_unreliable": 1} and r["opportunities"] == 0
        desk.lost = set()
        assert desk.step(st, 40)["sim_positive_step"] == 1


def test_desk_true_dust_still_rests_for_hours(desk):
    desk.who, st = {WHO[0]: ({desk.u.USDT: 0.1}, {desk.u.USDC: 2000})}, {}
    assert desk.step(st)["fail_kind"] == {"dust_skipped": 1} and st["skip"][WHO[0]] - desk.now[0] > 5 * 3600
    assert desk.step(st, 60)["fail_kind"] == {"no_opportunity": 1}


def test_desk_zero_gas_price_is_not_a_free_ride(desk):
    desk.who, st, desk.gas_price = {WHO[0]: ({desk.big: 3000}, {desk.u.USDC: 2000})}, {}, 0
    r = desk.step(st)
    assert r["sim_positive_step"] == 0 and r["fail_kind"] == {"price_unreliable": 1} and "intents" not in r
    desk.gas_price = 10 ** 9
    assert desk.step(st, 40)["sim_positive_step"] == 1


def test_desk_the_next_borrower_gets_a_turn(desk):
    """通らない大きい人が枠（MAX_CANDIDATES）いっぱいにいても、次の回に残りの人を試す。通信の失敗だけの回は「試した」に数えない。"""
    n = desk.u.MAX_CANDIDATES
    who = [A(0xB0 + i) for i in range(n + 2)]
    desk.who = {w: ({desk.big: 3000}, {desk.u.USDC: 2000 - i}) for i, w in enumerate(who)}
    desk.gain, st = lambda user, coll: "rpc", {}
    desk.step(st)
    desk.gain = lambda user, coll: 5.0 if user in who[n:] else None
    desk.step(st, 60)
    assert [w for w, _ in desk.asked] == who[:n]                       # 前の回は通信の失敗だけ → 同じ人をもう一度
    r = desk.step(st, 60)
    assert {w for w, _ in desk.asked} >= set(who[n:]) and r["sim_positive_step"] == 2
    desk.who = {}
    desk.step(st, 60)
    assert not st.get("tried") and not st["skip"]                      # 控えは、割れている人の分だけ


# ---------- Kaskad：換金できない担保・売り場が無いという答え ----------

@pytest.fixture
def igra(monkeypatch):
    return Desk(load("fb_liq_aavefork_kaskad_igra"), monkeypatch)


def test_igra_sendable_collateral_wins_over_a_richer_unsellable_one(igra):
    """cbBTC（換金できるお金の外）の担保がいちばん大きく、利益も大きい → 依頼にできる WiKAS の案を選ぶ（前は cbBTC を選んだ後で全部捨てた）。"""
    u = igra.u
    igra.gain = lambda user, coll: 50.0 if coll == u.CBBTC else 5.0
    for wikas in (1000, 100):                                          # 100 は cbBTC の 1 割に満たない
        igra.who = {WHO[0]: ({u.CBBTC: 3000, u.WNATIVE: wikas}, {u.USDC: 2000})}
        r = igra.step({})
        row = r["candidates"][0]
        assert r["sim_positive_step"] == 1 and (row["result"], row["coll"], row["paid"]) == ("sim_ok", u.WNATIVE, u.WNATIVE) and row["profit_usd"] == pytest.approx(5, abs=1e-3)
    igra.gain = lambda user, coll: 50.0 if coll == u.CBBTC else None      # WiKAS が通らなければ、今までどおり数えない
    r = igra.step({})
    assert r["sim_positive_step"] == 0 and r["candidates"][0]["result"] == "no_cash_exit"


def test_igra_between_sendable_ones_the_richer_wins(igra):
    """どちらも換金できる担保なら、今までどおりドルで比べ、1 割に満たない 2 番目は試さない。"""
    u = igra.u
    igra.gain = lambda user, coll: 5.0 if coll == u.WETH else 9.0
    igra.who = {WHO[0]: ({u.WETH: 3000, u.WNATIVE: 1000}, {u.USDC: 2000})}
    assert igra.step({})["candidates"][0]["paid"] == u.WNATIVE
    igra.who = {WHO[0]: ({u.WETH: 3000, u.WNATIVE: 100}, {u.USDC: 2000})}
    assert igra.step({})["candidates"][0]["paid"] == u.WETH and len(igra.asked) == 1
    igra.who = {WHO[0]: ({u.CBBTC: 3000, u.WNATIVE: 0.1}, {u.USDC: 2000})}      # 主な担保が換金できなくても、塵の担保は試さない
    assert igra.step({})["candidates"][0]["result"] == "no_cash_exit" and len(igra.asked) == 1


def test_igra_no_pair_is_asked_again_in_ten_minutes(monkeypatch):
    """売り場が無いという答えは 10 分だけ覚える（前は 6 時間）。見つかった売り場は 6 時間のまま。空の返事を売り場の番地にしない。"""
    u = load("fb_liq_aavefork_kaskad_igra")
    said, asked, st = [encode(["address"], [u.ZERO])], [], {}
    monkeypatch.setattr(u, "call", lambda to, data, **k: asked.append(to) or said[0])
    ask = lambda sec: u.venue_for(st, u.WETH, u.USDC, T0 + sec)  # noqa: E731
    assert ask(0) is None and ask(300) is None and len(asked) == 1
    said[0] = b""
    assert ask(700) is None and len(asked) == 2
    said[0] = encode(["address"], [A(0x77)])
    assert ask(1400) == A(0x77) and ask(1400 + u.PAIRS_TTL - 60) == A(0x77) and len(asked) == 3
    assert u.venue_for(st, u.WNATIVE, u.USDC, T0) == u.EVIDENCE_PAIR and len(asked) == 3


# ---------- Sake：借りられない借金の通貨（SONE）を、窓口の道・プールの道のどちらで受け取るか ----------

shared = load("test_fb_liq_aave3_shared_1224", "tests/{}.py")
chain, sone = shared.chain, shared.sone                               # anvil に置いたまねの市場と、共有の実行契約そのもの


@pytest.fixture
def paths(monkeypatch):
    """窓口の道・プールの道それぞれの答えを決めて simulate を流す。said[道](額) → 利益 か、取り消しの中身（バイト列）。"""
    u = load("fb_liq_aavefork_sake_soneium")
    window, pool = u.BUY_FIRST[u.SONE][:2]
    m = SimpleNamespace(u=u, calls=[], said={"window": lambda n: 10 ** 15, "pool": lambda n: 10 ** 15}, routes=[[[A(0xF0 + i), 0, u.USDC]] for i in range(5)])
    m.pair = {"coll": u.WETH, "debt": u.SONE, "amount": 1000 * 10 ** 18, "debt_dec": 18, "debt_usd": 1000.0, "coll_usd": 1300.0}

    def call(to, data, frm=None, override=None, block="latest"):
        assert to == u.DRY_ADDR
        steps, paid, least, sweep = decode([u.STEP, "address", "uint256", "address[]"], data[4:])
        way = {u.POOL: "window", pool: "pool"}[steps[0][0]]
        raw = steps[0][4]
        amount = decode(["address", "address", "uint256", "bytes", "uint16"], raw[4:])[2] * 10 ** 12 if way == "window" else -decode(["address", "bool", "int256", "uint160", "bytes"], raw[4:])[2]
        m.calls.append((way, amount))
        got = m.said[way](amount)
        raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + (got if isinstance(got, bytes) else u.E_NOPROFIT + encode(["uint256", "uint256"], [got, least])).hex()})
    monkeypatch.setattr(u, "call", call)
    monkeypatch.setattr(u, "buy_first_cap", lambda pair, user, block: pair["amount"])
    monkeypatch.setattr(u, "routes_for", lambda st, a, b, now: m.routes if a == u.WETH else [[[A(0xE1), 0, u.WETH]]])
    m.at = lambda *path, inner=b"\x08\xc3\x79\xa0": inner if not path else u.E_STEP + encode(["uint256", "bytes"], [path[0], m.at(*path[1:], inner=inner)])

    def go():
        m.calls.clear()
        rv = []
        import time
        return u.simulate({}, A(1), m.pair, time.time(), time.time() + 60, rv), rv
    m.go = go
    return m


def test_sake_pool_path_is_tried_whatever_the_window_path_said(paths):
    """窓口の道がどの大きさでも通らない（貸し手に USDC.e が無い・返すのに足りない）→ 断りの種類に関わらず、プールから先に受け取る道を試す。"""
    for why in (paths.at(0), paths.at(0, 4), paths.at(0, 1)):          # 借りる所・返す所／担保を売る所／窓口の断り（これだけは前から試していた）
        paths.said = {"window": lambda n: why, "pool": lambda n: n // 10 ** 6}
        best, rv = paths.go()
        assert best and best["src"] == "buy_first" and best["lender"] == paths.u.BUY_FIRST[paths.u.SONE][1], rv
        assert best["amount"] == paths.pair["amount"]                  # 大きさも比べ直す（利益は額に比例させてある）
        assert decode([paths.u.STEP, "address", "uint256", "address[]"], best["data"][4:])[0][0][0] == best["lender"]


def test_sake_window_path_alone_is_used_when_it_works(paths):
    """窓口の道が通る大きさが 1 つでもあれば今までと同じ：プールの道は呼ばない。"""
    paths.said["window"] = lambda n: 10 ** 15 if n <= 50 * 10 ** 18 else paths.at(0)
    best, _ = paths.go()
    assert best["src"] == "gsm" and best["amount"] <= 50 * 10 ** 18 and {w for w, _ in paths.calls} == {"window"}


def test_sake_both_paths_failing_costs_few_more_calls(paths):
    paths.said = {"window": lambda n: paths.at(0), "pool": lambda n: paths.at(0, 2)}
    best, rv = paths.go()
    ways = [w for w, _ in paths.calls]
    assert best is None and {k for k, _ in rv} == {"sim_revert_swap"} and 0 < ways.count("pool") <= len(paths.routes) + 2 < ways.count("window") // 2


@shared.need_evm
def test_sake_pool_path_really_pays_when_the_market_has_no_usdc_left(sone):
    """貸し手（Pool）の USDC.e が借りられきっていて窓口の道を始められない → プールの道の試算が、本物の共有契約でも同じ額になる。契約には何も残らない。"""
    env, u = sone, sone["u"]
    left = env["bal"](env["x"], env["pool"])
    for m, p in (("anvil_impersonateAccount", [env["pool"]]), ("anvil_setBalance", [env["pool"], hex(10 ** 18)])):
        shared._rpc(env["url"], m, p)
    data = u.sel("transfer(address,uint256)") + encode(["address", "uint256"], [A(0xDEAD), left])
    r = shared._receipt(env["url"], shared._rpc(env["url"], "eth_sendTransaction", [{"from": env["pool"], "to": env["x"], "data": "0x" + data.hex()}]))
    assert r["status"] == "0x1" and env["bal"](env["x"], env["pool"]) == 0
    best, rv = shared.go(env)
    assert best and best["src"] == "buy_first" and best["amount"] == 1000 * 10 ** 18 and best["sendable"], rv
    ex = env["d"]("SharedExecutor", ["address"], [env["me"]])
    before, held = env["bal"](env["k"], env["me"]), env["bal"](env["sone"], env["me"])
    r = shared.send(env, ex, u.run_data(ex, best["lender"], env["c"], env["sone"], env["who"], best["amount"], best["route"], best["profit"], best["exit"]))
    assert r["status"] == "0x1" and env["bal"](env["k"], env["me"]) - before == best["profit"] > 0
    assert env["bal"](env["sone"], env["me"]) == held and all(env["bal"](tok, ex) == 0 for tok in env["tokens"])
