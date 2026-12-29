"""12-27 外部レビューの指摘のうち、組 morpho_b の 14 本（crvUSD の発行市場・Monolith・Morpho の清算）で、コードで確かめて直したもの。ネットワークなし（RPC は偽物）。"""
import importlib.util
import json
import time
import types
from pathlib import Path

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
E18 = 10 ** 18


def A(n):
    return "0x%040x" % n


def w(*v):
    return b"".join(x.to_bytes(32, "big") for x in v)


def load_file(name, path):
    s = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def load(name):
    return load_file("r3b_" + name, ROOT / "bots" / name / "unit.py")


def new_res(**kw):
    return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "sim_positive_now": 0, "fail_kind": {}, "candidates": [], **kw}


# ---------- 174 fb_liq_crvusd_mint_eth ----------

@pytest.fixture
def crv(monkeypatch):
    """既存のテストの偽のチェーン（市場 2 つ・借り手 4 人）をそのまま使う。down に入れた読み取りだけ失敗させる。"""
    t = load_file("r3b_crv_chain", ROOT / "tests" / "test_fb_liq_crvusd_mint_eth.py")
    c, down, one = t.Chain(), set(), None

    def rpc(method, params, timeout=25):
        if method in down:
            raise t.u.RpcError({"message": "timed out"})
        return c.rpc(method, params, timeout)
    one = c.one

    def read(to, data):
        s = bytes(data[:4])
        weth_quote = s == t.u.S_QUOTE and decode(["bytes", "uint256"], bytes(data[4:]))[0][:20].hex() == t.u.WETH[2:]
        return None if (to, s) in down or ("eth_usd" in down and weth_quote) else one(to, data)
    c.one = read
    monkeypatch.setattr(t.u, "rpc", rpc)
    return t, c, down


@pytest.mark.parametrize("missing", ["eth_gasPrice", "eth_usd"])
def test_crvusd_unknown_gas_cost_is_not_zero_cost(crv, missing):
    """ガス単価か ETH の値段の片方だけ読めない回は、ガス代 0 の黒字にせず、依頼も出さない。読めた次の回に出す。"""
    t, chain, down = crv
    st = {}
    t.break_a(chain, st)
    chain.sim = t.contract()
    down.add(missing)
    r = t.u.step(st)
    assert "intents" not in r and r["positive"] == 0 and r["est_net_usd"] == 0.0 and r["sim_positive_step"] == 0 and r["quote_positive_now"] == 0
    assert r["fail_kind"] == {"price_unreliable": 1} and r["candidates"][0]["result"] == "price_unreliable" and r["opportunities"] == 1
    assert "quote_positive_block" not in st["watch"]["0:" + t.A]                     # 先に見つけていた印にもしない
    down.clear()
    r = t.u.step(st)
    assert len(r["intents"]) == 1 and r["positive"] == 1 and r["est_net_usd"] > 0


def test_crvusd_gas_price_is_read_again_for_the_next_borrower(crv, monkeypatch):
    """1 人目でガス単価の読みが失敗しても、2 人目では読み直す（前は 0 を覚えて、その回の全員をガス代 0 で数えた）。"""
    t, chain, _ = crv
    u, st, n = t.u, {}, []
    t.break_a(chain, st)
    chain.users[(0, t.B)]["health"] = -10 ** 15
    chain.users[(0, t.B)]["stable"] = 40_000 * E18
    chain.sim = t.contract()
    st["roster"]["0:" + t.B]["h"] = -10 ** 15
    real = u.rpc

    def rpc(method, params, timeout=25):
        if method == "eth_gasPrice":
            n.append(1)
            if len(n) == 1:
                raise u.RpcError({"message": "timed out"})
        return real(method, params, timeout)
    monkeypatch.setattr(u, "rpc", rpc)
    r = u.step(st)
    assert len(n) == 2 and sorted(c["result"] for c in r["candidates"]) == ["price_unreliable", "quoted"] and len(r["intents"]) == 1
    assert [c.get("gas_usd") for c in r["candidates"] if c["result"] == "quoted"] == [0.15]


def test_crvusd_unread_count_does_not_drop_the_borrowers(crv, monkeypatch):
    """n_loans・借金・health が読めない回に、その市場の借り手を「居ない」とみなさない（前は次の名簿まで 30 分見えなくなった）。"""
    t, chain, down = crv
    u, st, key = t.u, {}, "0:" + t.A
    u.step(st)
    for s in (u.S_NLOANS, u.S_LOANS, u.S_DEBT, u.S_HEALTH):
        st["roster_t"], st["roster_miss"] = 0, 0
        down.add((t.CTRL[0], s))
        u.step(st)
        assert key in st["roster"] and len(st["roster"]) == 3, s.hex()
        assert u.ROSTER_EVERY_SEC - 400 < time.time() - st["roster_t"] < u.ROSTER_EVERY_SEC        # 30 分待たずに読み直す
        down.clear()
    st["roster_t"] = 0
    down.add((t.CTRL[0], u.S_NLOANS))
    u.step(st)
    assert time.time() - st["roster_t"] < 60                                          # 続けて読めない間は、いつもの間隔（呼び出しを増やさない）
    down.clear()
    st["roster_t"] = 0
    chain.users[(0, t.A)]["debt"] = 5 * E18                                           # 読めて、ほんとうに小さくなった人は外す
    u.step(st)
    assert key not in st["roster"]


def test_crvusd_unread_market_is_kept_for_the_day(crv):
    """市場の番地が 1 つ読めない回に、その市場を 1 日外さない。工場が読めない回も、前の一覧で見張りを続ける。"""
    t, chain, down = crv
    u, st = t.u, {}
    u.step(st)
    one = chain.one
    chain.one = lambda to, data: None if to == u.FACTORY and bytes(data[:4]) == u.S_AMM and data[-1] == 0 else one(to, data)
    st["markets_t"] = 0
    r = u.step(st)
    assert [m["i"] for m in st["markets"]] == [0, 1] and st["markets"][0]["controller"] == t.CTRL[0] and r["watched"] == 3
    assert time.time() - st["markets_t"] > u.MARKETS_EVERY_SEC - 1000
    chain.one, st["markets_t"] = one, 0
    down.add((u.FACTORY, u.S_NCOLL))
    r = u.step(st)
    assert r["markets"] == 2 and r["watched"] == 3 and "工場が読めない" not in str(r.get("error_detail"))


# ---------- 188 fb_liq_monolith_eth ----------

def test_monolith_a_different_sixth_borrower_is_a_new_request(monkeypatch):
    """依頼の重複の鍵は、貸し手と借り手の番地の全部。前は先頭 200 文字（約 4 人半）だけで、6 人目だけ違う組を「もう出した」とみなした。"""
    u = load("fb_liq_monolith_eth")
    lender, five, st = next(iter(u.SEED_USERS)), [A(i) for i in range(1, 6)], {}
    pick = []
    monkeypatch.setattr(u, "prices_eth", lambda: (2000.0, 10 ** 9))
    monkeypatch.setattr(u, "search", lambda state, l_, rows, now, gp, extra=None: (
        {"rank": 1, "profit": E18, "lender": l_, "users": list(pick), "repays": [E18] * len(pick), "borrow": len(pick) * 10 ** 6, "route": []}, {}))
    monkeypatch.setattr(u, "measure_gas", lambda b, gp: (10 ** 6, "estimate"))
    monkeypatch.setattr(u, "call", lambda *a, **k: b"")

    def ask(last, t):
        pick[:] = five + [A(last)]
        res = new_res(head=5)
        u.look(st, lender, [(x, E18) for x in pick], t, res)
        return len(res.get("intents", []))
    assert ask(6, 1000.0) == 1 and ask(7, 1000.0) == 1
    assert ask(6, 1000.0 + u.RESEND_SEC + 1) == 0                                    # まったく同じ組は、状況が変わるまで出し直さない
    for i in range(300):
        ask(100 + i, 2000.0)
    assert len(st["sent"]) <= 200                                                    # 鍵が長くなった分、覚える数に上限
    json.dumps(st)


def test_monolith_unread_factory_does_not_drop_its_lenders_for_a_day(monkeypatch):
    """工場の件数・番地が片方だけ読めない回は、前の一覧を残し、早めに読み直す（前はその工場の貸し手が 1 日消えた）。"""
    u = load("fb_liq_monolith_eth")
    f0, f1 = u.FACTORIES
    lend, down, n = {f0: [A(0xA1)], f1: [A(0xB1), A(0xB2)]}, set(), []
    conf = {u.S_COIN: 0xC0, u.S_COLLATERAL: 0xC1, u.S_ASSET: int(u.USDC, 16), u.S_CF: 8500, u.S_MINLIQ: E18, u.S_FEED: 0xFE}

    def mc(calls):
        n.append(1)
        out = []
        for to, data in calls:
            s = bytes(data[:4])
            v = None if (to, s) in down else len(lend[to]) if s == u.S_LEN else int(lend[to][int.from_bytes(data[4:36], "big")], 16) if s == u.S_DEPLOYMENTS else conf[s]
            out.append((v is not None, w(v or 0)))
        return out
    monkeypatch.setattr(u, "multicall", mc)
    st, t = {}, 10 ** 6
    u.load_lenders(st, t)
    assert sorted(st["lenders"]) == [A(0xA1), A(0xB1), A(0xB2)]
    for s in (u.S_LEN, u.S_DEPLOYMENTS):
        t += u.LENDERS_TTL + 1
        down.add((f1, s))
        u.load_lenders(st, t)
        assert sorted(st["lenders"]) == sorted(lend[f0] + lend[f1]), s.hex()
        down.clear()
        lend[f1].append(A(0xB3 + len(lend[f1])))
        t += 900
        u.load_lenders(st, t)                                                         # 15 分後には読み直していて、新しい貸し手も見える
        assert lend[f1][-1] in st["lenders"]
    k = len(n)
    u.load_lenders(st, t + 3600)
    assert len(n) == k                                                                # 全部読めた後は、いつもの 1 日 1 回
    down.update({(f0, u.S_LEN), (f1, u.S_LEN)})
    with pytest.raises(ValueError):
        u.load_lenders({}, t)                                                         # 1 つも知らないときだけ「工場が読めない」


# ---------- Morpho の清算の 8 本（arc の家族）に共通の偽のチェーン ----------

USER, USER2, BY = A(0x11), A(0x22), A(0x33)
MID, MID2 = "0x" + "aa" * 32, "0x" + "bb" * 32
COLL, COLL2, POOL, POOL2 = A(0xC0), A(0xC1), A(0xF0), A(0xF1)
M6, Q96 = 10 ** 6, 2 ** 96


class Blue:
    """Morpho Blue・値段の係・Uniswap v3 型の工場・金庫の読み取りに、表から答える中継のまね。down に入れた読み取り（(番地, selector)・selector・method の名前）だけ失敗する。
    借入の通貨は 6 桁、担保は 18 桁で 1 枚 2,000 ドル、lltv 0.86 ＝ 担保 1 枚で 1,720 ドルまで。持分は最小単位の 100 万倍。"""

    def __init__(self, u, loan, slot0=0, coll=COLL):
        self.u, self.loan, self.slot0, self.head, self.ts = u, loan, slot0, u.SEEDED_TO + 100, int(time.time())
        self.mk, self.pos, self.bal, self.pools, self.price, self.view = {}, {}, {}, {}, {}, {}
        self.logs, self.down, self.n, self.asked, self.on_logs = [], set(), {}, [], None
        self.gas, self.gas_price, self.rate, self.block, self.slot0_at = 600_000, 10 ** 9, 0, "latest", {}
        self.profit = lambda user, seized, shares, route: 50 * M6
        self.api = types.SimpleNamespace(n=0, err=None, reply={"data": {"marketPositions": {"items": []}}}, on=None)
        self.market(MID, coll)

    def market(self, mid, coll, ora=None, irm=None):
        ora, irm = ora or A(0x0A00 + len(self.mk)), irm or A(0x0B00 + len(self.mk))
        self.mk[mid] = {"mp": (self.loan, coll, ora, irm, 86 * 10 ** 16), "tba": 10 ** 13, "tbs": 10 ** 19, "last": self.ts}
        self.price[ora] = 2000 * 10 ** 24
        self.pool(coll, self.loan, 500, POOL)

    def pool(self, a, b, fee, addr, amount=10 ** 12):
        self.pools[(a, b, fee)] = self.pools[(b, a, fee)] = addr
        self.bal[(b, addr)] = amount

    def borrow(self, user, usd, coll=1.0, mid=MID):
        self.pos[(mid, user)] = (int(usd * M6) * M6, int(coll * E18))

    def liq(self, block, user, mid=MID, tx="0xbeef"):
        t = lambda x: "0x" + x[2:].rjust(64, "0")  # noqa: E731
        self.logs.append({"topics": [self.u.T_LIQ, mid, t(BY), t(user)], "blockNumber": hex(block), "transactionHash": tx, "data": "0x"})

    def one(self, to, data):
        u, s, a = self.u, bytes(data[:4]), bytes(data[4:])
        if s in self.down or (to, s) in self.down:
            return None
        mid, who = "0x" + a[:32].hex(), "0x" + a[-20:].hex()
        if s == u.S_TS:
            return w(self.ts)
        if s == u.S_PARAMS:
            return encode([u.MP], [self.mk[mid]["mp"]])
        if s == u.S_MKT:
            m = self.mk[mid]
            return w(2 * m["tba"], 2 * m["tbs"], m["tba"], m["tbs"], m["last"], 0)
        if s == u.S_PRICE:
            return w(self.price[to])
        if s == u.S_RATE:
            return w(self.rate)
        if s == u.S_POS:
            return w(0, *self.pos.get((mid, who), (0, 0)))
        if s == getattr(u, "S_BAL", None):
            return w(self.bal.get((to, who), 0))
        if s == u.sel("getPool(address,address,uint24)"):
            return w(int(self.pools.get(decode(["address", "address", "uint24"], a), "0x0"), 16))
        if s in (u.sel("slot0()"), u.sel("globalState()")):
            return w(self.slot0_at.get(self.block, self.slot0), 0, 0, 0, 0, 0, 1)
        v = self.view[(to, s)]                                                        # 金庫の asset()・maxRedeem() など
        return w(int(v, 16) if isinstance(v, str) else v)

    def run(self, data):
        """清算の契約のまね。利益は profit(借り手, seized, shares, 道) が決める（None なら売り切れずに取り消し）。"""
        u = self.u
        hop = getattr(u, "HOP", None)
        types_ = [u.MP, "address", "uint256", "uint256", hop + "[]" if hop else "address"] + ([hop] if hasattr(u, "EXIT") else []) + ["uint256"]
        x = decode(types_, bytes(data[4:]))
        self.asked.append((x[1], x[2], x[3], x[4]))
        v, low = self.profit(*self.asked[-1]), x[-1]
        if v is None:
            return False, u.sel("SwapShort(uint256,uint256)") + w(1, 2)
        return (True, w(v)) if v >= low else (False, u.sel("NotEnoughProfit(uint256,uint256)") + w(v, low))

    def rpc(self, method, params, timeout=20):
        u = self.u
        self.n[method] = self.n.get(method, 0) + 1
        if method in self.down:
            raise u.RpcError({"message": "timed out"})
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(self.gas_price)
        if method == "eth_estimateGas":
            return hex(self.gas)
        if method == "eth_getBlockByNumber":
            return {"number": params[0], "baseFeePerGas": hex(self.base_fee(int(params[0], 16)))}
        if method == "eth_getLogs":
            if self.on_logs:
                self.on_logs()
            lo, hi, first = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16), params[0]["topics"][0]
            return [x for x in self.logs if lo <= int(x["blockNumber"], 16) <= hi and x["topics"][0] in first]
        to, data, self.block = params[0]["to"], bytes.fromhex(params[0]["data"][2:]), params[1]
        if data[:4] == u.S_TRY:
            out = []
            for a, d in decode(["bool", "(address,bytes)[]"], data[4:])[1]:
                r = self.run(d) if a == u.DRY_ADDR else self.one(a, d)
                out.append(r if isinstance(r, tuple) else (r is not None, r or b""))
            return "0x" + encode(["(bool,bytes)[]"], [out]).hex()
        if to == u.DRY_ADDR:
            ok, b = self.run(data)
            if not ok:
                raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + b.hex()})
            return "0x" + b.hex()
        r = self.one(to, data)
        if r is None:
            raise u.RpcError({"message": "timed out"})
        return "0x" + r.hex()

    def base_fee(self, block):
        return self.gas_price

    def post(self, url, json=None, **k):
        self.api.n += 1
        if self.api.on:
            self.api.on(json)
        if self.api.err:
            raise self.api.err
        return types.SimpleNamespace(json=lambda: self.api.reply)


PLUME = 8 * 10 ** 15                                                                   # 1 PLUME = 0.008 ドル
FAMILY = {"fb_liq_morpho_arc": ("USDC", 0), "fb_liq_morpho_katana": ("VBUSDC", 20_000 * Q96), "fb_liq_morpho_plume": ("PUSD", int(1.25e14 ** 0.5 * Q96)),
          "fb_liq_morpho_robinhood": ("USDG", int(2e-9 ** 0.5 * Q96)), "fb_liq_morpho_sp_xlayer": ("USDC", 10 ** 5 * Q96), "fb_liq_morpho_unichain": ("USDC", 0),
          "fb_liq_morpho_xlayer": ("USDC", 10 ** 5 * Q96), "fb_liq_morpho_yv_katana": ("VBUSDC", 20_000 * Q96)}
VAULTS = ("fb_liq_morpho_sp_xlayer", "fb_liq_morpho_yv_katana")                        # 担保が金庫の株の 2 本


def vault(u, c, share, asset, cash, shares=None):
    """担保 share を金庫にする。中身は asset、手元の現金は cash。払い戻せる株の上限を読む単位（yv）には shares も。"""
    c.view[(share, u.S_ASSET)], c.bal[(asset, share)] = asset, cash
    if hasattr(u, "S_MAXR"):
        c.view[(share, u.S_MAXW)], c.view[(share, u.S_MAXR)] = cash, shares


def requests_of(r):
    """依頼。robinhood は live/ を付けていないので、名前が would_send（記録だけ）。"""
    return r.get("intents") or r.get("would_send") or []


def blue(name, **kw):
    """単位と偽のチェーン。市場は MID の 1 つ、借り手は USER の 1 人。1 回の読みは 1 度だけ（NEAR_SEC）、ログは毎回読む。"""
    u = load(name)
    loan, slot0 = FAMILY[name]
    c = Blue(u, getattr(u, loan), slot0, u.WPLUME if name.endswith("_plume") else COLL)
    if name.endswith("_plume"):
        c.profit = lambda *a: 50 * E18 * E18 // PLUME                                  # 利益は WPLUME（50 ドル分）
    if name.endswith("_unichain"):
        c.price[u.PRICE_ORACLE] = 2500 * 10 ** 24
    if name in VAULTS:
        vault(u, c, COLL, c.loan, 10 ** 12, 600 * E18)
    for k, v in {"SEEDS": {MID: (USER,)}, "NEAR_SEC": -1, "SCAN_EVERY_SEC": 0, "rpc": c.rpc, "SESSION": c, **kw}.items():
        setattr(u, k, v)
    return u, c


@pytest.mark.parametrize("name", list(FAMILY))
def test_profit_is_dated_at_the_block_of_the_simulation(name):
    """ログを読む間に 10 ブロック進む。黒字の試算は進んだ後の状態で通っているので、間の 5 ブロック目の（一部だけの）清算に「先に見つけていた」とは言えない。"""
    u, c = blue(name)
    c.borrow(USER, 1800)
    st, h0 = {"back": 0}, c.head
    c.on_logs = lambda: c.__dict__.update(head=h0 + 10, on_logs=None)
    r = u.step(st)
    assert r["positive"] == 1 and len(requests_of(r)) == 1 and r["errors"] == 0, r
    assert r["head"] == st["episodes"][USER + MID]["block"] == h0 + 10
    c.liq(h0 + 5, USER)
    c.head = h0 + 40
    r = u.step(st)
    assert r["race_cum"] == {"won_race": 0, "lost_race": 1, "unknown": 0}
    c.liq(h0 + 45, USER, tx="0xcafe")                                                 # 試算の後の清算は、これまでどおり勝ち
    c.head = h0 + 60
    assert u.step(st)["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 0}
    c.pos[(MID, USER)] = (0, 0)
    n = c.n["eth_blockNumber"]
    u.step(st)
    assert c.n["eth_blockNumber"] == n + 1                                            # 割れた人が居ない回の呼び出しは増えない


@pytest.mark.parametrize("name", list(FAMILY))
def test_unread_rate_keeps_the_last_one(name):
    """利息を足して初めて割れる人は、金利が 1 回読めなくても割れたまま（前は利息 0 とみなして消えた）。"""
    u, c = blue(name)
    c.mk[MID]["last"] -= 100_000
    c.rate = 10 ** 10                                                                 # 10 万秒で +0.1%
    c.borrow(USER, 1719.5)                                                            # 上限は 1,720 ドル
    st = {"back": 0}
    r = u.step(st)
    assert r["liquidatable"] == 1 and r["candidates"][0]["by_interest"] == 1, r
    c.down.add(u.S_RATE)
    r = u.step(st)
    assert r["liquidatable"] == 1 and r["candidates"][0]["by_interest"] == 1, r
    c.down.clear()
    c.rate = 0                                                                        # 読めた値は、0 でもそのまま使う
    assert u.step(st)["liquidatable"] == 0
    json.dumps(st)


GATED = ["fb_liq_morpho_katana", "fb_liq_morpho_plume", "fb_liq_morpho_unichain"]      # ほかの単位は、読めないとき高めの値を置く（黒字にならない側）


@pytest.mark.parametrize("name", GATED)
def test_unread_gas_token_price_does_not_stop_the_watch(name):
    """ガスの通貨のドルの値段だけ読めない回：健全度・割れた人は更新し、黒字かどうかの判定（依頼）だけ止める。"""
    u, c = blue(name)
    c.borrow(USER, 1800)
    st = {"back": 0}
    c.down.add({"katana": u.sel("slot0()"), "plume": u.sel("globalState()"), "unichain": (getattr(u, "PRICE_ORACLE", ""), u.S_PRICE)}[name.split("_")[-1]])
    r = u.step(st)
    assert r["liquidatable"] == 1 and r["watching"] == 1 and r["nearest"][0]["user"] == USER, r
    assert r["fail_kind"] == {"price_unreliable": 1} and r["candidates"][0]["result"] == "price_unreliable" and r["opportunities"] == 1
    assert "intents" not in r and r["positive"] == 0 and r["est_net_usd"] == 0.0 and not st["episodes"] and c.asked == []
    c.down.clear()
    r = u.step(st)
    assert len(r["intents"]) == 1 and r["positive"] == 1 and r["est_net_usd"] > 0


ROUTED = ["fb_liq_morpho_arc", "fb_liq_morpho_katana", "fb_liq_morpho_robinhood", "fb_liq_morpho_xlayer"]      # プールを工場から探す単位（unichain は決まった道の表・plume は固定の道）


@pytest.mark.parametrize("name", ROUTED)
def test_unread_pool_is_not_remembered_as_missing(name):
    """プールの番地か残高が読めなかった回の道は 6 時間覚えない。前の道があればそれを使い、1 分後に読み直す。"""
    u, c = blue(name)
    loan = c.loan
    c.pool(COLL, loan, 3000, POOL2, 10 ** 11)                                          # 深い POOL と、浅い POOL2
    st, full = {}, u.routes({}, 1000.0, COLL, loan)
    assert [r[0][0] for r in full] == [POOL, POOL2]
    c.down.add((loan, u.S_BAL))
    assert u.routes(st, 1000.0, COLL, loan) == []                                      # 残高が 1 つも読めない
    c.down.clear()
    assert u.routes(st, 1061.0, COLL, loan) == full                                    # 1 分後には読み直している（前は 6 時間「道が無い」のまま）
    n = c.n["eth_call"]
    assert u.routes(st, 1061.0 + u.POOL_TTL - 1, COLL, loan) == full and c.n["eth_call"] == n      # 全部読めた道は、これまでどおり 6 時間
    c.down.add(u.sel("getPool(address,address,uint24)"))
    assert u.routes(st, 1062.0 + u.POOL_TTL, COLL, loan) == full                       # 読み直しに失敗しても、前の道を使う
    c.down.clear()
    del c.pools[(COLL, loan, 3000)]
    assert [r[0][0] for r in u.routes(st, 1130.0 + u.POOL_TTL, COLL, loan)] == [POOL]  # 読めて「無い」なら外す


# ---------- 194 fb_liq_morpho_plume ----------

def test_plume_replay_counts_the_gas_and_the_price_of_that_block():
    """他人の清算の再現も、純益（そのブロックの値段・ガス単価）で分ける。前はガス代を引かず、今の値段でドルにして全部 positive だった。"""
    u, c = blue("fb_liq_morpho_plume")
    c.borrow(USER, 1800)
    b, st = c.head - 10, {}
    ps = u.load_markets(st, 0)
    c.gas, c.gas_price = 2_000_000, 125 * 10 ** 12                                     # 今のガス単価は、そのときの 100 倍
    c.base_fee = lambda n: 125 * 10 ** 10 if n == b - 1 else c.gas_price               # そのとき：200 万ガスで 2.5 PLUME ＝ 0.02 ドル
    c.slot0_at[hex(b - 1)], c.slot0 = c.slot0, int(6.25e13 ** 0.5 * Q96)               # 今の PLUME の値段は 2 倍（0.016 ドル）

    def replay(gross, now_px=0.016):
        c.profit = lambda *a: int(gross * E18 * E18 / PLUME)
        res = new_res()
        u.replay(st, [(b, "0x1", BY, USER + MID)], ps, now_px, res)
        return res["replay_last"][-1]
    for gross, want, net in ((0.01, "sim_negative", -0.01), (0.04, "dust_skipped", 0.02), (0.10, "positive", 0.08)):
        e = replay(gross)
        assert (e["result"], e["profit_usd"], e["net_usd"]) == (want, pytest.approx(gross, abs=2e-4), pytest.approx(net, abs=2e-4))
    assert {k: v[0] for k, v in st["replay_cum"].items()} == {"sim_negative": 1, "dust_skipped": 1, "positive": 1} and u.BLOCK == ["latest"]
    c.down.add(u.S_STATE)
    assert replay(0.10, 0.0)["result"] == "price_unreliable"                            # 値段が今も過去も読めなければ、黒字とも赤字とも言わない


def test_plume_same_request_is_not_repeated_every_step():
    """同じ借り手・同じ状況の依頼は RESEND_SEC の間は 1 回だけ（前は 30 秒ごとに毎回）。状況が変わればすぐ出す。"""
    u, c = blue("fb_liq_morpho_plume")
    c.borrow(USER, 1800)
    st = {}
    p = u.read(st, u.load_markets(st, 0))[1][0]

    def ask(t, **kw):
        res = new_res()
        u.evaluate(st, res, {**p, **kw}, c.head, t, 0.008)
        return len(res.get("intents", [])), res["sim_positive_now"]
    assert ask(1000.0) == (1, 1) and ask(1030.0) == (0, 1)                              # 黒字の数はこれまでどおり数える
    assert ask(1000.0 + u.RESEND_SEC) == (1, 1)
    assert ask(1310.0, shares=p["shares"] // 2) == (1, 1) and ask(1320.0, shares=p["shares"] // 2) == (0, 1)
    u.judge(st, [(c.head + 1, "0x1", BY, USER + MID)], new_res())
    assert ask(1330.0, shares=p["shares"] // 2) == (1, 1)                               # 他人が一部を清算した後は、出し直してよい
    st["sent"][USER + MID]["t"] = 0
    c.pos[(MID, USER)] = (0, 0)
    u.step(st)
    assert st["sent"] == {}                                                            # 古い記録は残さない


# ---------- 191 fb_liq_morpho_eth ----------

@pytest.fixture
def eth(monkeypatch):
    """既存のテストの偽のチェーン（借金 90 USDC・担保 0.05 枚・直のプールはオラクルと同じ値）。清算されたブロックの単価 fee と、読めない読み取り down を足す。"""
    t = load_file("r3b_eth_chain", ROOT / "tests" / "test_fb_liq_morpho_eth.py")
    c, down, fee = t.FakeChain(), set(), [0]
    one = c.one

    def read(to, data):
        if (to.lower(), bytes(data[:4])) in down:
            raise t.u.RpcError({"code": 3, "message": "execution reverted"})
        return one(to, data)

    def rpc(method, params, timeout=20):
        if method == "eth_getBlockByNumber":
            assert params == [hex(c.head - 4), False] and t.u.BLOCK == [params[0]]     # 清算の 1 つ前のブロック
            return {"baseFeePerGas": hex(fee[0])}
        return c.rpc(method, params, timeout)
    c.one = read
    monkeypatch.setattr(t.u, "rpc", rpc)
    monkeypatch.setattr(t.u, "api", c.api)

    def replay(**st):
        r = {}
        t.u.replay({"loan_px": {c.loan: [6, 1.0]}, **st}, t.u.parse_liqs([t._liq_log(c.head - 3, c.market, c.user, A(0x51))]), r)
        return r["replay_last"][0]
    return t, c, down, fee, replay


def test_eth_replay_has_the_same_costs_as_the_real_path(eth):
    """他人の清算の再現も、作り手への払い・その分のガス・そのブロックのガス単価で数える（前は払う前の額を、今のガス単価で黒字と数えた）。"""
    t, c, down, fee, replay = eth
    u = t.u
    gross, cost = 90 * (u.lif_of(c.LLTV) - 1), lambda gas, wei: gas * wei / 1e18 * 3000
    fee[0] = 10 ** 9                                                                   # 1 gwei：いまの単価（0.01 gwei）の 100 倍
    e, spent = replay(), cost(400_000 + u.BID_GAS, 10 ** 9)
    assert e["result"] == "positive" and e["net_usd"] == pytest.approx(t.after_bid(gross, spent) - spent, abs=1e-3)
    fee[0] = 25 * 10 ** 8                                                              # 払いの分のガスまで入れると赤字
    assert gross - cost(400_000, fee[0]) > 0.9
    e = replay()
    assert e["result"] == "negative" and e["net_usd"] == pytest.approx(gross - cost(570_000, fee[0]), abs=1e-3)
    fee[0] = 0                                                                         # そのときの単価が分からなければ、今の単価
    assert replay()["net_usd"] == pytest.approx(t.after_bid(gross, cost(570_000, 10 ** 7)) - cost(570_000, 10 ** 7), abs=1e-3)
    run = c.run

    def no_bid(tx, params):
        if tx["data"][2:10] == u.S_BID.hex():
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + u.sel("TokenCallFailed()").hex()})
        return run(tx, params)
    c.run = no_bid
    assert replay()["result"] == "sim_revert_swap"                                     # 払う形だけ通らないときは、その理由（黒字にも通信の失敗にもしない）
    c.run = run
    down.add((A(0x9001), u.S_SLOT0))                                                   # ETH の値段が読めない：ガス代 0 の黒字にしない
    e = replay()
    assert e["result"] == "sim_ok_unpriced" and "net_usd" not in e


def test_eth_unreadable_position_is_not_called_healthy(eth):
    """値段・残高・市場が読めなかった人を healthy_before（1 つ前では健全）に入れない。"""
    t, c, down, fee, replay = eth
    u = t.u
    for k in ((c.oracle, u.S_PRICE), (u.MORPHO.lower(), u.S_POS), (u.MORPHO.lower(), u.S_MKT), (u.MORPHO.lower(), u.S_PARAMS)):
        down.add(k)
        assert replay()["result"] == "unread", k
        r = u.step({})
        assert r["unread"] == 1 and r["liquidatable"] == 0 and r["watching"] == 1, k
        down.clear()
    c.borrowed = 0
    assert replay()["result"] == "healthy_before" and u.step({})["unread"] == 0


def test_eth_unread_rate_keeps_the_last_one(eth, monkeypatch):
    """金利が 1 回読めなくても、利息だけで割れた人を見落とさない（前は利息 0 とみなした）。読めた 0 はそのまま使う。"""
    t, c, down, fee, replay = eth
    u, rate, day = t.u, [10 ** 10], 1_000_000
    one = c.one
    c.borrowed = 85_990_000                                                            # 上限 86 ドルの 1 セント下。10 万秒の利息は 0.1%
    c.one = lambda to, data: {u.S_RATE: lambda: w(rate[0]), u.S_MC_TS: lambda: w(day + 100_000),
                              u.S_MKT: lambda: w(0, 0, 10 ** 12, 10 ** 18, day, 0)}.get(bytes(data[:4]), lambda: one(to, data))()
    st, who = {}, {"k": {"market": c.market, "user": c.user, "ldec": 6, "lpx": 1.0}}
    n = lambda: (len(u.read_positions(st, who)), st["interest"]["rates"])  # noqa: E731
    assert n() == (1, 1)
    rate[0] = None
    monkeypatch.setattr(u, "multicall", lambda calls, f=u.multicall: [(False, b"") if rate[0] is None and bytes(d[:4]) == u.S_RATE else f([(a, d)])[0] for a, d in calls])
    assert n() == (1, 0)                                                              # 読めなかったことは、これまでどおり rates の数で分かる
    rate[0] = 0
    assert n() == (0, 1)
    rate[0] = None
    assert n() == (0, 0)
    json.dumps(st)


# ---------- 193 fb_liq_morpho_monad ----------

@pytest.fixture
def monad(monkeypatch):
    """既存のテストの偽のチェーン。M1 ＝ USDC 建て・担保 WMON（売る道あり）、M2 ＝ AUSD 建て（道なし）。担保 1 枚 = 1 ドル、借金 1 ドル = 持分 10^12。試算は 5 ドルの利益。"""
    t = load_file("r3b_monad_chain", ROOT / "tests" / "test_fb_liq_morpho_monad.py")
    u, c = t.u, t.chain(monkeypatch)
    c.params = {t.M1: (u.USDC, u.WMON, t.ORACLE, 77 * 10 ** 16), t.M2: (u.AUSD, t.COLL, t.ORACLE, 86 * 10 ** 16)}
    c.pos, c.sims, c.slot0, c.gas_price, c.down = {}, [], int((0.008 / 10 ** 12) ** 0.5 * Q96), 100 * 10 ** 9, set()
    base, one = c.rpc, c.one

    def rpc(method, params, timeout=20):
        if method == "eth_estimateGas":
            return hex(600_000)
        if method == "eth_gasPrice":
            return hex(c.gas_price)
        if method == "eth_call" and params[0]["to"] == u.MON_POOL:
            return "0x" + w(c.slot0, 0).hex()
        return base(method, params, timeout)
    c.one = lambda to, data: (False, b"") if bytes(data[:4]) in c.down else one(to, data)
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "try_sim", lambda mp, user, seized, shares, route, kinds: c.sims.append(user) or 5 * M6)

    def put(mid, user, debt, units):
        """借金（ドル）と担保（ドルの 100 万分の 1）。"""
        c.pos[(mid, user)] = (debt * 10 ** 12, units * 10 ** 12)
        c.logs.append(t.borrow_log(mid, user, c.head - 50))
    return t, u, c, put


def test_monad_unsellable_markets_do_not_use_up_the_slots(monad):
    """売る道の無い大口が 4 人居ても、その下の試せる借り手を試す。試す人数の上限（4 人）はそのまま。"""
    t, u, c, put = monad
    for i in range(4):
        put(t.M2, A(0x900 + i), 5000 + i, 5000 * M6)
    put(t.M1, t.BOB, 100, 120 * M6)
    r = u.step({})
    assert c.sims == [t.BOB] and len(r["intents"]) == 1 and r["positive"] == 1, r
    assert r["candidates"][0]["user"] == t.BOB and r["candidates"][0]["result"] == "sim_ok" and r["fail_kind"] == {"no_route": 4} and r["opportunities"] == 5
    for i in range(5):
        put(t.M1, A(0xA00 + i), 200 + i, 210 * M6)
    c.sims.clear()
    u.step({})
    assert c.sims == [A(0xA04), A(0xA03), A(0xA02), A(0xA01)]                          # 借金の大きい順に 4 人まで


def test_monad_underwater_is_decided_before_rounding(monad):
    """健全度 0.999999 は割れている（前は小数 5 桁に丸めて 1.0 になり漏れた）。上限ちょうどは健全。"""
    t, u, c, put = monad
    debt = u.debt_of(100 * 10 ** 12, 1000 * M6, 1000 * 10 ** 12)
    under, equal = 129_870_000, 129_870_130
    assert debt > under * 77 // 100 > debt - 200 and equal * 77 // 100 == debt         # 上限が借金より 0.0001 ドル少ない人と、ちょうど同じ人
    put(t.M1, t.BOB, 100, under)
    put(t.M1, t.CAROL, 100, equal)
    r = u.step({})
    assert r["unhealthy"] == 1 and c.sims == [t.BOB] and r["candidates"][0]["hf"] == 0.99999, r
    assert {x["user"]: x["hf"] for x in r["nearest"]} == {t.BOB: 0.99999, t.CAROL: 1.0}


def test_monad_unknown_cost_or_position_is_not_a_profit_or_a_missing_route(monad):
    """MON の値段・ガス単価が 0 の回は費用 0 の黒字にしない。値段が読めなかった回は「道が無い」に数えない。"""
    t, u, c, put = monad
    put(t.M1, t.BOB, 100, 120 * M6)
    slot0, st = c.slot0, {}
    for k, v in (("slot0", 0), ("gas_price", 0)):
        old = getattr(c, k)
        setattr(c, k, v)
        r = u.step(st)
        assert "intents" not in r and r["positive"] == 0 and r["fail_kind"] == {"price_unreliable": 1} and r["candidates"][0]["result"] == "price_unreliable", k
        setattr(c, k, old)
    assert c.slot0 == slot0 and len(u.step(st)["intents"]) == 1
    c.down.add(u.S_PRICE)
    r = u.step(st)
    assert r["fail_kind"] == {"price_unreliable": 1} and r["candidates"][0]["result"] == "unread" and r["open_episodes"] == 1 and "intents" not in r


# ---------- 200 fb_liq_morpho_xlayer と、同じ best_size を持つ単位 ----------

@pytest.mark.parametrize("name", ["fb_liq_morpho_katana", "fb_liq_morpho_robinhood", "fb_liq_morpho_unichain", "fb_liq_morpho_xlayer"])
def test_other_route_is_grown_when_the_first_one_stalls(name, monkeypatch):
    """いちばん小さい返済で首位の道が次の大きさで失速しても、別の道がもっと大きく取れるなら、そちらを大きくする（前は最小の返済で終わった）。"""
    u, c = blue(name)
    mp, usd = (c.loan, COLL, A(1), A(2), 86 * 10 ** 16), 10 ** 12                       # 持分 10^12 ＝ 1 ドル
    p = {"mp": mp, "shares": 100_000 * usd, "debt": 100_000 * M6, "coll": 7}
    sizes, asked = [x[1] // usd for x in u.ladder(p)[:-1]], []
    assert len(sizes) >= 5

    def run(*tables):
        """道ごとの {返済のドル: 利益}。表に無い大きさは売り切れずに取り消し。"""
        asked.clear()
        monkeypatch.setattr(u, "try_sim", lambda p_, seized, shares, r, kinds: asked.append((r, shares // usd)) or tables[r].get(shares // usd))
        return u.best_size(p, list(range(len(tables))), {})
    a, b, c_, d = sizes[:4]
    assert run({a: 10}, {a: 9, b: 40, c_: 90, d: 80}) == (90, 0, c_ * usd, 1, 6)          # 浅い首位（a だけ売れる）→ 2 番目の道で c まで
    assert asked == [(0, a), (1, a), (0, b), (1, b), (1, c_), (1, d)]
    assert run({a: 10, b: 12}, {a: 1, b: 9, c_: 30}) == (12, 0, b * usd, 0, 5)           # 首位が大きくなれた回は、同じ大きさで比べるだけ（これまでどおり）
    assert run({a: 10, b: 12}, {a: 1, b: 20, c_: 30}) == (30, 0, c_ * usd, 1, 7)         # 比べて別の道が勝ったら、その道で続きを大きくする
    assert run({a: 10}, {a: 9, b: 9}) == (10, 0, a * usd, 0, 4)                          # 2 番目も増えなければ 1 回で止める
    assert run({a: 10}, {a: 2, b: 8, c_: 25}) == (25, 0, c_ * usd, 1, 6)                 # 2 番目の道は、その道の前の大きさと比べて増えている間は続ける
    assert run({a: 10}) == (10, 0, a * usd, 0, 2) and run({}, {}) is None
    small = {**p, "shares": 40 * usd, "debt": 40 * M6}
    monkeypatch.setattr(u, "try_sim", lambda p_, seized, shares, r, kinds: 5 - r)
    assert u.best_size(small, [0, 1], {}) == (5, 0, 40 * usd, 0, 2)                      # 全部を 1 回で返す小口は、呼び出しが増えない


# ---------- 195 fb_liq_morpho_robinhood・198 fb_liq_morpho_unichain ----------

def test_robinhood_skipped_blocks_are_recorded():
    """長く止まって新しい側を飛ばしたら、飛ばした区間を成績に出す（その間の清算は勝ち負けの数に入らない）。"""
    u, c = blue("fb_liq_morpho_robinhood")
    st = {"back": 0}
    assert u.step(st)["scan"]["skipped"] is None
    old = st["fwd"]
    c.head += u.FWD_MAX_LAG + 1000
    r = u.step(st)
    first = c.head - u.LOG_LAG - u.FWD_MAX_LAG
    assert r["scan"]["skipped"] == {"times": 1, "blocks": first - old, "last": [old, first - 1]} and first > old
    assert u.step(st)["scan"]["skipped"]["times"] == 1                                 # 追いついている間は増えない
    json.dumps(st)


@pytest.mark.parametrize("reply", [{}, {"data": None}, {"data": {"marketPositions": None}}, {"data": {"marketPositions": {}}}])
def test_robinhood_answer_without_a_list_is_a_failure(reply):
    """一覧の無い応答は「借り手 0 人」ではなく失敗に数え、5 分でなく 1 分後に引き直す。空の一覧は 0 人。"""
    u, c = blue("fb_liq_morpho_robinhood")
    ok, st, res = c.api.reply, {}, new_res()
    c.api.reply = reply
    u.refresh_roster(st, res, 1000.0)
    assert res["fail_kind"] == {"api_failed": 1} and res["errors"] == 0
    u.refresh_roster(st, res, 1030.0)
    assert c.api.n == 1
    c.api.reply = {"data": {"marketPositions": {"items": [
        {"user": {"address": USER2}, "market": {"marketId": MID, "loanAsset": {"address": c.loan}}, "state": {"borrowAssets": "5"}}]}}}
    u.refresh_roster(st, res, 1061.0)
    assert c.api.n == 2 and st["users"][MID] == [USER, USER2] and res["fail_kind"] == {"api_failed": 1}
    c.api.reply = ok
    u.refresh_roster(st, res, 1061.0 + u.API_EVERY_SEC - 1)
    assert c.api.n == 2
    u.refresh_roster(st, res, 1061.0 + u.API_EVERY_SEC)
    assert c.api.n == 3 and res["fail_kind"] == {"api_failed": 1}


@pytest.mark.parametrize("name", ["fb_liq_morpho_robinhood", "fb_liq_morpho_unichain"])
def test_roster_api_does_not_delay_the_simulation(name):
    """名簿の API（1 回 20 秒まで待つ × 3 ページ）は、知っている借り手の試算の後に聞く。足した人は次の回に読む。"""
    u, c = blue(name)
    c.borrow(USER, 1800)
    c.borrow(USER2, 1800)
    seen, st = [], {"back": 0}
    c.api.on = lambda q: seen.append(len(c.asked))
    c.api.reply = {"data": {"marketPositions": {"items": [
        {"user": {"address": USER2}, "market": {"marketId": MID, "loanAsset": {"address": c.loan}}, "state": {"borrowAssets": "5"}}]}}}
    r = u.step(st)
    assert len(seen) == 1 and seen[0] > 0 and [x["user"] for x in r["candidates"]] == [USER], (seen, r)
    assert r["positive"] == 1 and len(requests_of(r)) == 1
    r = u.step(st)
    assert [x["user"] for x in r["candidates"]] == [USER, USER2] and r["positive"] == 1 and len(seen) == 1


def test_robinhood_empty_roster_is_filled_before_the_first_read():
    """借り手を 1 人も知らない初回だけは、先に API を聞く（種に借り手が入っていないため）。落ちていても同じ回に 2 度は聞かない。"""
    u, c = blue("fb_liq_morpho_robinhood", SEEDS={MID: ()})
    c.borrow(USER, 1800)
    c.api.err = RuntimeError("down")
    st = {"back": 0}
    assert u.step(st)["fail_kind"] == {"api_failed": 1, "no_opportunity": 1} and c.api.n == 1
    st["api_t"], c.api.err = 0, None
    c.api.reply = {"data": {"marketPositions": {"items": [
        {"user": {"address": USER}, "market": {"marketId": MID, "loanAsset": {"address": c.loan}}, "state": {"borrowAssets": "5"}}]}}}
    r = u.step(st)
    assert r["liquidatable"] == 1 and r["positive"] == 1 and c.api.n == 2


def test_unichain_malformed_api_rows_are_not_saved():
    """形の違う市場・借り手の番地は覚えない（前は 1 つ混ざると、次の回から市場の読み取りが毎回例外になり、見張り全体が止まった）。"""
    u, c = blue("fb_liq_morpho_unichain")
    c.borrow(USER, 1800)
    row = lambda m, x: {"user": {"address": x}, "market": {"marketId": m}}  # noqa: E731
    c.api.reply = {"data": {"marketPositions": {"items": [row("0x" + "zz" * 32, USER2), row("0x12", USER2), row(MID, "0x12"), row(MID, "0x" + "zz" * 20), row(MID[2:], USER2),
                                                          row(MID.upper().replace("0X", "0x"), USER2)]}}}
    st = {"back": 0}
    u.step(st)
    assert st["users"] == {MID: [USER, USER2]} and st["api_added"] == 1
    r = u.step(st)
    assert r["errors"] == 0 and r["liquidatable"] == 1 and "last_error" not in r, r


# ---------- 196 fb_liq_morpho_sp_xlayer・201 fb_liq_morpho_yv_katana（担保が金庫の株） ----------

@pytest.mark.parametrize("name", VAULTS)
def test_vault_cash_that_was_not_read_is_not_zero(name):
    """2 つの金庫の片方は現金 0、もう片方は読めない。読めない方を「払い戻せない」に数えない。入れ替えても同じ。"""
    u, c = blue(name, SEEDS={MID: (USER,), MID2: (USER2,)})
    c.market(MID2, COLL2)
    c.borrow(USER, 1800)
    c.borrow(USER2, 1800, mid=MID2)
    share = {USER: COLL, USER2: COLL2}
    for zero, unread in ((USER, USER2), (USER2, USER)):
        c.down.clear()
        c.bal[(c.loan, share[unread])] = 10 ** 12
        vault(u, c, share[unread], c.loan, 10 ** 12, 600 * E18)
        vault(u, c, share[zero], c.loan, 0, 0)
        st = {"back": 0}
        u.load_markets(st, 0)                                                         # 市場の中身（asset()）は先に読めている
        u.known(st)
        fails = [(share[unread], s) for s in (getattr(u, "S_MAXW", None), getattr(u, "S_MAXR", None)) if s]
        c.down.update(fails)
        one, c.one = c.one, lambda to, d, one=c.one: None if to == c.loan and bytes(d[:4]) == u.S_BAL and "0x" + d[-20:].hex() == share[unread] and c.down else one(to, d)
        c.down.add("on")
        r = u.step(st)
        got = {x["user"]: x["result"] for x in r["candidates"]}
        assert got == {zero: "vault_no_cash", unread: "cash_unread"}, r
        assert r["fail_kind"] == {"vault_no_cash": 1, "rpc_denied": 1} and r["errors"] == 1 and "intents" not in r and c.asked == []
        c.down.clear()
        r = u.step(st)                                                                # 読めた次の回には試算する
        assert {x["user"]: x["result"] for x in r["candidates"]} == {zero: "vault_no_cash", unread: "sim_ok"} and len(r["intents"]) == 1
        c.one = one
        c.asked.clear()


@pytest.mark.parametrize("name", VAULTS)
def test_vault_cash_is_read_once_more_before_giving_up(name):
    """金庫の現金の読み取りが 1 度だけ失敗した回は、その場で読み直して試算まで進む。"""
    u, c = blue(name)
    c.borrow(USER, 1800)
    st, n, real = {"back": 0}, [], u.vault_cash

    def flaky(state, ps):
        n.append(1)
        return {} if len(n) == 1 else real(state, ps)
    u.vault_cash = flaky
    r = u.step(st)
    assert r["candidates"][0]["result"] == "sim_ok" and len(r["intents"]) == 1 and r["errors"] == 0 and len(n) == 2, r


@pytest.mark.parametrize("name", VAULTS)
def test_vault_pool_that_was_not_read_is_not_remembered(name):
    """金庫の中身を替えるプールの読み取りに失敗した回を、6 時間「道が無い」と覚えない。"""
    u, c = blue(name)
    asset, loan = getattr(u, "USDG", None) or u.VBUSDT, c.loan
    c.pool(asset, loan, 100, POOL2)
    get, st = u.sel("getPool(address,address,uint24)"), {}
    for down in (get, (loan, u.S_BAL)):
        st.clear()
        c.down.add(down)
        assert u.pool_for(st, 1000.0, asset, loan) is None
        c.down.clear()
        assert u.pool_for(st, 1061.0, asset, loan) == POOL2                            # 1 分後には読み直している
    n = c.n["eth_call"]
    assert u.pool_for(st, 1061.0 + u.POOL_TTL - 1, asset, loan) == POOL2 and c.n["eth_call"] == n
    c.down.add(get)
    assert u.pool_for(st, 1062.0 + u.POOL_TTL, asset, loan) == POOL2                   # 読み直しに失敗しても、前のプールを使う
    c.down.clear()
    c.pools.clear()
    assert u.pool_for(st, 1130.0 + u.POOL_TTL, asset, loan) is None                    # 読めて「無い」なら、無い


def test_yv_repay_is_capped_by_the_shares_read_just_now():
    """払い戻せる株の上限は、試算の直前に読んだ値を使う（前は 1 つ前の回の値。0 から戻った回に試せず、初回は ETH の金庫も「1 枚 ＝ 1 ドル」で数えた）。"""
    u, c = blue("fb_liq_morpho_yv_katana")
    c.borrow(USER, 1800)
    c.profit = lambda user, seized, shares, route: shares // 10 ** 8                  # 返済の 1%
    vault(u, c, COLL, u.VBETH, 5 * E18, 3 * E18)                                       # 中身が ETH の金庫：5 ETH・3 株（1 株 2,000 ドル）まで
    c.pool(u.VBETH, c.loan, 500, POOL2)
    st = {"back": 0}
    r = u.step(st)
    assert r["candidates"][0]["result"] == "sim_ok" and r["candidates"][0]["part"] == 1.0 and len(r["intents"]) == 1, r      # 初回から全額（1,800 ドル）
    vault(u, c, COLL, u.VBETH, 0, 0)
    r = u.step(st)
    assert r["candidates"][0]["result"] == "vault_no_cash" and r["fail_kind"] == {"vault_no_cash": 1}, r                      # 上限が 0 になった回は、すぐ止める
    vault(u, c, COLL, u.VBETH, 5 * E18, 3 * E18)
    st["sent"].clear()
    r = u.step(st)
    assert r["candidates"][0]["result"] == "sim_ok" and r["candidates"][0]["part"] == 1.0 and len(r["intents"]) == 1, r      # 0 から戻った回も、すぐ試す


def test_yv_idle_zero_is_not_an_empty_vault_when_the_limit_was_not_read():
    """Yearn の金庫は手元の現金 0 がふつう（運用先から払う）。払い戻せる量だけ読めない回を「払い戻せない」に数えない。"""
    u, c = blue("fb_liq_morpho_yv_katana")
    c.borrow(USER, 1800)
    c.bal[(c.loan, COLL)] = 0
    c.down.add((COLL, u.S_MAXR))
    st = {"back": 0}
    r = u.step(st)
    assert r["candidates"][0]["result"] == "cash_unread" and r["fail_kind"] == {"rpc_denied": 1} and "intents" not in r, r
    c.down.clear()
    assert u.step(st)["candidates"][0]["result"] == "sim_ok"


# ---------- 197 fb_liq_morpho_stable_pharos ----------

PA, PB = "0x" + "a1" * 20, "0x" + "b2" * 20

@pytest.fixture
def pharos(monkeypatch):
    """チェーン 1 つ（t）。市場は MID の 1 つ、借り手は USER（借金 1,000 ドル・担保 0.55 枚 ＝ 上限 946 ドル）。売り場は PA と PB で、試算の答えは gross（番地 → 儲けか、失敗の理由）。"""
    u = load("fb_liq_morpho_stable_pharos")
    u.SEEDED_TO, u.S_TS, loan = 0, b"none", A(0xCA)                                    # Blue が読む名前だけ足す
    c = Blue(u, loan)
    c.pool(COLL, loan, 500, PA)
    c.pool(COLL, loan, 3000, PB, 10 ** 11)
    c.borrow(USER, 1000, 0.55)
    c.gross, c.gas_of, c.px, c.estimated, c.left, c.miss = {PA: 30 * M6, PB: 29 * M6}, {PA: 600_000, PB: 600_000}, {"eth": 1500.0}, [], 0, "-"

    def rpc(chain, method, params, timeout=20):
        if method in c.down:
            raise u.RpcError({"message": "timed out"})
        if method == "eth_getBlockByNumber":
            return {"number": hex(c.head), "timestamp": hex(c.ts)}
        if method == "eth_estimateGas":
            c.estimated.append(next(x for x in (PA, PB) if x[2:] in params[0]["data"]))
            return hex(c.gas_of[c.estimated[-1]])
        return {"eth_getLogs": [], "eth_gasPrice": hex(c.gas_price)}[method]

    def simulate(chain, p, size, form, count=None):
        v = c.left if count else c.gross[form[0][0][1]]                               # count ＝ 換金できない通貨がいくら残るか
        return (v, None) if isinstance(v, int) else (None, v)
    for k, v in {"CHAINS": {"t": {"morpho": A(0x40), "mc": A(0x41), "native": "eth", "send": True, "cash": {loan: (6, "usd")}, "mids": (loan,),
                                  "facs": {A(0xFA): ("uint24", (500, 3000))}, "venues": []}},
                 "SEEDS": {"t": {MID: (USER,)}}, "rpc": rpc, "simulate": simulate, "prices": lambda now, state: dict(c.px),
                 "multi": lambda chain, calls: [b"" if c.miss[2:] and c.miss[2:] in bytes(d).hex() else c.one(a, d) or b"" for a, d in calls]}.items():
        monkeypatch.setattr(u, k, v)
    u.RUNNER_CTX = {"executors": {"t": A(0xEE)}}
    return u, c


def test_pharos_picks_the_route_with_the_best_net_not_the_best_gross(pharos):
    """売り場ごとのガスが違うとき、ガスを引いた後の順で選ぶ（前は粗利 1 位の道だけガスを引き、もう一方が黒字でも赤字と数えた）。"""
    u, c = pharos
    c.gas_price = 2 * 10 ** 9                                                         # 100 万ガス ＝ 3 ドル
    c.gas_of = {PA: 10_000_000, PB: 600_000}
    r = u.step({})                                                                    # PA：30 − 30 ドル、PB：29 − 1.8 ドル
    row = r["candidates"][0]
    assert row["result"] == "sim_ok" and row["via"] == [PB[:10]] and row["net_usd"] == 27.2 and r["positive"] == 1 and c.estimated == [PA, PB], r
    assert len(r["intents"]) == 1 and PB[2:] in r["intents"][0]["data"] and PA[2:] not in r["intents"][0]["data"]
    c.gas_of[PA] = 600_000                                                          # 粗利も純益も PA：これまでと同じ答え
    r = u.step({})
    assert r["candidates"][0]["via"] == [PA[:10]] and r["candidates"][0]["net_usd"] == 28.2
    c.estimated.clear()
    c.gross[PB] = 28 * M6                                                          # 2 位の粗利が 1 位の純益に届かなければ、ガスを聞かない
    assert u.step({})["candidates"][0]["via"] == [PA[:10]] and c.estimated == [PA]
    c.gross = {PA: 30 * M6, PB: "sim_revert_protocol"}
    assert u.step({})["candidates"][0]["via"] == [PA[:10]]


def test_pharos_short_failures_do_not_rest_for_half_an_hour(pharos):
    """中継の失敗・値段の欠測の後は 2 分で試し直す。不採算と「売り場なし」は、これまでどおり 30 分。"""
    u, c = pharos
    key, ok = USER + MID, dict(c.gross)

    def wait_after(**kw):
        st, t0 = {}, time.time()
        old = {k: getattr(c, k) for k in kw}
        for k, v in kw.items():
            setattr(c, k, v)
        r = u.step(st)
        for k, v in old.items():
            setattr(c, k, v)
        w_ = st["chains"]["t"].get("wait", {}).get(key)
        return r["candidates"][0].get("result"), None if w_ is None else round((w_ - t0) / 10) * 10
    assert wait_after() == ("sim_ok", None)
    assert wait_after(gross={PA: "rpc_denied", PB: "rpc_denied"}) == ("rpc_denied", 120)
    assert wait_after(gross={PA: "sim_revert_protocol", PB: "rpc_lag"})[1] == 120       # 片方だけ聞けなかった：不採算とは言い切れない
    assert wait_after(left="rpc_denied") == ("rpc_denied", 120) and wait_after(left=5) == ("unsold", 1800)      # 残りを確かめられない形は使わない。理由は分ける
    assert wait_after(down={"eth_gasPrice"})[1] == 120                                  # 試算の後でガス単価が読めない
    assert wait_after(px={}) == ("price_unreliable", 120)
    assert wait_after(gross={PA: "sim_revert_protocol", PB: "sim_revert_protocol"}) == ("sim_revert_protocol", 1800)
    assert wait_after(gross={PA: 100, PB: 90}, gas_price=10 ** 9) == ("sim_ok", 1800)      # ガスで赤字
    assert wait_after(gross={PA: 100, PB: "rpc_lag"}, gas_price=10 ** 9) == ("sim_ok", 120)      # 聞けなかった形・売り場がある回の赤字も、不採算とは言い切れない
    assert wait_after(gross={PA: 100, PB: 90}, gas_price=10 ** 9, miss=PB) == ("sim_ok", 120)
    assert wait_after(pools={}) == ("no_route", 1800)
    assert wait_after(down={u.sel("getPool(address,address,uint24)")}) == ("rpc_denied", 120)      # 売り場を聞けなかった回は「売り場なし」ではない
    assert c.gross == ok


def test_pharos_unread_venue_and_rate_are_not_remembered_as_zero(pharos):
    """プールが読めなかった回を 6 時間「売り場なし」と覚えない。金利が読めない回は、前に読めた金利を使う。"""
    u, c = pharos
    st, loan, get = {}, c.loan, u.sel("getPool(address,address,uint24)")
    for down in (get, (loan, u.S_BAL)):
        st.clear()
        c.down.add(down)
        assert u.legs("t", st, COLL, loan, 1000.0) == []
        c.down.clear()
        assert [x[1] for x in u.legs("t", st, COLL, loan, 1061.0)] == [PA, PB]
    c.down.add(get)
    assert [x[1] for x in u.legs("t", st, COLL, loan, 1062.0 + u.INFO_TTL)] == [PA, PB]       # 読み直しに失敗しても、前の売り場を使う
    c.down.clear()
    c.pools.clear()
    assert u.legs("t", st, COLL, loan, 1130.0 + u.INFO_TTL) == []                       # 読めて「無い」なら、無い
    c.mk[MID]["last"] -= 100_000
    c.rate = 10 ** 10                                                                 # 10 万秒で +0.1%
    c.borrow(USER, 1719.5)                                                            # 上限 1,720 ドル
    st = {"mk": {MID: [USER]}}
    u.params("t", st)
    hf = [u.read("t", st, c.ts, c.px, [MID])[0]["hf"]]
    c.down.add(u.S_RATE)
    hf.append(u.read("t", st, c.ts, c.px, [MID])[0]["hf"])
    assert hf[0] < 1 and hf[1] == hf[0]


def test_pharos_borrowers_stay_visible_when_the_loan_price_is_missing(pharos):
    """借入の通貨のドルの値段が無い回に、借金を 0 ドル（塵）とみなして見張りから落とさない。"""
    u, c = pharos
    u.CHAINS["t"]["cash"][c.loan] = (6, "eth")
    c.px = {}
    r = u.step({})
    assert r["opportunities"] == 1 and r["candidates"][0]["result"] == "price_unreliable" and r["candidates"][0]["debt_usd"] is None and r["positive"] == 0
    c.px = {"eth": 1.0}
    assert u.step({})["candidates"][0]["debt_usd"] == 1000.0
    c.px = {"eth": 0.001}                                                             # 値段が読めて、ほんとうに塵なら外す
    assert u.step({})["opportunities"] == 0


# ---------- 199 fb_liq_morpho_xdc ----------

def test_xdc_logs_are_read_even_while_someone_stays_underwater(monkeypatch):
    """割れたままの人が居る間も、5 分に 1 回はログを読む（前は、その人が居る限り、新しい借り手も他人の清算も読まなかった）。依頼を作るのが先なのは変わらない。"""
    u, clock, done, stuck, new = load("fb_liq_morpho_xdc"), [1_000_000.0], [], A(0x51), A(0x52)
    t = lambda x: "0x" + x[2:].rjust(64, "0")  # noqa: E731
    log = lambda topic, a, b, at: {"topics": [topic, u.MARKET, t(a), t(b)], "blockNumber": hex(u.SEEDED_TO + at), "transactionHash": "0x1", "data": "0x"}  # noqa: E731
    logs = [log(u.T_BORROW, new, new, 20), log(u.T_LIQ, BY, stuck, 60)]
    row = {"user": stuck, "shares": 10 ** 14, "coll": E18, "tba": 10 ** 12, "tbs": 10 ** 18, "last": 0, "rate": 0, "limit": 90 * M6, "debt": 100 * M6, "raw_debt": 100 * M6, "hf": 0.9}
    bad = [row]

    def rpc(method, params, timeout=20):
        assert method == "eth_getLogs"
        done.append("logs")
        return [x for x in logs if int(params[0]["fromBlock"], 16) <= int(x["blockNumber"], 16) <= int(params[0]["toBlock"], 16)]

    def evaluate(state, res, p, head, price, now):
        done.append("evaluate")
        res["candidates"].append({"user": p["user"], "result": "sim_negative"})
        res.setdefault("intents", []).append({"chain": u.CHAIN})
        u.fail(res, "sim_negative")
    for k, v in {"rpc": rpc, "evaluate": evaluate, "read": lambda state, users: (u.SEEDED_TO + int(clock[0] - 1_000_000) // 2 + 30, int(clock[0]), 10 ** 24, [dict(x) for x in bad])}.items():
        monkeypatch.setattr(u, k, v)
    monkeypatch.setattr(u.time, "time", lambda: clock[0])
    st = {"users": [stuck]}

    def run(sec):
        """30 秒ごとに sec 秒ぶん動かす → ログを読んだ回数。"""
        done.clear()
        for _ in range(sec // 30):
            r = u.step(st)
            assert r["errors"] == 0 and len(r.get("intents", [])) == len(bad), r
            clock[0] += 30
        return done.count("logs")
    assert run(300) == 0 and "logs" not in done                                        # 初めての回から割れていても、依頼が先
    assert run(300) == 1 and done[:2] == ["evaluate", "logs"]                           # 5 分たったら、同じ回の依頼を作り終えた後に読む
    assert st["users"] == [stuck, new] and st["race_cum"] == {"won_race": 0, "lost_race": 1, "unknown": 0} and st["fwd"] > u.SEEDED_TO + 100
    assert run(600) == 2
    bad.clear()
    assert run(300) == 5                                                              # 割れた人が居ない間は、これまでどおり 1 分ごと
