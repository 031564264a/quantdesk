"""12-27 外部レビュー（211 本）の指摘のうち、Aave v3 の清算（組 aave3b の 9 単位）で確かめて直したもの。

9 単位は Linea の単位の写しなので、同じ直しは同じ文で入れ、同じ確かめ方で 1 本ずつ見る。通信なし（RPC は偽物）。
"""
import importlib.util
import json
from pathlib import Path

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
UNITS = ["fb_liq_aave3_" + x for x in ("celo", "main_eth", "spark_eth", "plasma", "scroll", "monad", "sei", "xlayer", "zksync")]
EXIT = ["fb_liq_aave3_" + x for x in ("main_eth", "spark_eth", "plasma", "monad", "sei", "xlayer")]      # 利益を同じ取引で USDC に替える 6 単位
GAS_PICK = ["fb_liq_aave3_" + x for x in ("celo", "main_eth", "spark_eth")]
SECOND_DEBT = ["fb_liq_aave3_" + x for x in ("spark_eth", "monad")]
SEEDED = ["fb_liq_aave3_" + x for x in ("scroll", "monad", "zksync")]
E18 = 10 ** 18


def load(name):
    spec = importlib.util.spec_from_file_location("rev3b_" + name, ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def A(n):
    return "0x%040x" % n


C1, C2, D1, D2, WHO = A(0xC1), A(0xC2), A(0xD1), A(0xD2), A(0xB0B)
PAIR = {"coll": C1, "debt": D1, "amount": 1000 * 10 ** 6, "debt_dec": 6, "debt_usd": 1000.0, "coll_usd": 1200.0}


def sim_ok(pair, profit, **more):
    return {"src": 2, "route": [[A(0x51), 0, pair["debt"]]], "amount": pair["amount"], "profit": profit, "data": encode(["address", "address"], [pair["coll"], pair["debt"]]),
            "exit": [], "paid": pair["debt"], "sendable": True, **more}


class Stage:
    """_step のうち、選ぶ所・数える所・依頼を作る所だけを本物で動かす（市場・ログ・健全度・値段は偽物）。"""

    def __init__(self, name, monkeypatch, bad, positions=(), prices=None, gas_price=10 ** 9, native=3000.0, real=(), **fakes):
        self.u, self.now, self.bad, self.head = load(name), 1_000_000.0, list(bad), 100
        self.positions, self.prices, self.gas_price = list(positions), dict(prices or {}), gas_price
        self.state = {"borrowers": {b: 1 for b, _, _ in bad}, "reserves": {}, "unit": 10 ** 8, "venues": {"t": self.now, "pools": {"x": []}}}
        put = {"load_market": lambda *a: None, "scan": lambda *a: [], "judge_races": lambda *a: {}, "unhealthy": self._unhealthy,
               "read_prices": lambda *a: dict(self.prices), "fix_unit": lambda *a: None, "base_and_native": lambda *a: (1.0, native),
               "positions_of": lambda *a: [dict(p) for p in self.positions], "gas_of": lambda d: (500_000, "estimate"),
               "rpc": lambda m, *a: {"eth_blockNumber": hex(self.head), "eth_gasPrice": hex(self.gas_price), "eth_getTransactionByHash": {"from": A(0x99)}}[m]}
        for k, v in {**put, **fakes}.items():
            if k not in real:
                monkeypatch.setattr(self.u, k, v)
        monkeypatch.setattr(self.u.time, "time", lambda: self.now)

    def _unhealthy(self, state, res):
        self.u.PIN["read"].update(state["borrowers"])
        return list(self.bad)

    def step(self, wait=30):
        self.now += wait
        r = self.u.step(self.state)
        json.dumps(r), json.dumps(self.state)
        return r

    def rest(self, user=WHO):
        """その人をあと何秒休ませるか。"""
        return self.state["skip"].get(user, self.now) - self.now


# ---------- celo f0：依頼の回数の説明 ----------

@pytest.mark.parametrize("name", UNITS)
def test_intents_are_repeated_and_the_docstring_says_so(name, monkeypatch):
    """割れたまま 11 回：機会は 1 件、依頼は 10 回。説明文も「依頼は初めの 1 回だけ」と言わない。"""
    s = Stage(name, monkeypatch, [(WHO, 1000, 99 * 10 ** 16)], [{"asset": D1, "dec": 6, "coll": 0, "debt": 10 ** 9}, {"asset": C1, "dec": 18, "coll": E18, "debt": 0}],
              {D1: 10 ** 8, C1: 1200 * 10 ** 8}, best_of=lambda *a: (dict(PAIR), sim_ok(PAIR, 50 * 10 ** 6)))
    got = [s.step() for _ in range(11)]
    assert sum(r["sim_positive_step"] for r in got) == 1 and sum(len(r.get("intents", [])) for r in got) == 10 == s.u.ASK_MAX
    doc = s.u.__doc__
    assert "依頼 intents も初めの 1 回だけ" not in doc and "依頼（intents）が 1 回だけ出る" not in doc
    assert f"{s.u.ASK_GAP} 秒おきに {s.u.ASK_MAX} 回まで" in doc


# ---------- celo f1：担保は、ガスを引いた残りで選ぶ ----------

@pytest.mark.parametrize("name", GAS_PICK)
def test_collateral_is_chosen_after_gas(name, monkeypatch):
    """粗利は 1 番目の担保（10 ドル）が大きいが、ガスが重くて残らない。2 番目（9.9 ドル）は残る。"""
    pos = [{"asset": D1, "dec": 6, "coll": 0, "debt": 10 ** 9}, {"asset": C1, "dec": 18, "coll": E18, "debt": 0}, {"asset": C2, "dec": 18, "coll": E18, "debt": 0}]
    px, profit, gas, asked = {D1: 10 ** 8, C1: 1200 * 10 ** 8, C2: 1100 * 10 ** 8}, {C1: 10 * 10 ** 6, C2: 99 * 10 ** 5}, {C1: 5_000_000, C2: 500_000}, []

    def gas_of(data):
        asked.append(decode(["address", "address"], data)[0])
        return gas[asked[-1]], "estimate"
    s = Stage(name, monkeypatch, [(WHO, 1000, 99 * 10 ** 16)], pos, px, gas_of=gas_of,
              simulate=lambda st, user, pair, *a: sim_ok(pair, profit[pair["coll"]]))      # 5M ガス × 1 gwei × 3,000 ドル ＝ 15 ドル、0.5M ＝ 1.5 ドル
    r = s.step()
    c = r["candidates"][0]
    assert r["sim_positive_step"] == 1 and c["coll"] == C2 and c["coll_usd"] == 1100 and c["net_usd"] == pytest.approx(9.9 - 1.5 - s.u.L1_FEE_USD), r
    types = ["uint8", "address", "address", "address", "uint256", s.u.HOP] + ([s.u.HOP] if name in EXIT else []) + ["uint256"]
    args = decode(types, bytes.fromhex(r["intents"][0]["data"][10:]))
    assert args[1] == C2 and args[-1] >= 99 * 10 ** 5 // 2 and asked == [C1, C2]                  # 見積もりは 2 つまで
    # 逆転しようがない時（2 番目の粗利が 1 番目の純益以下）は、見積もりを足さない
    asked.clear()
    s.state, s.gas_price = {**s.state, "episodes": {}, "asked": {}}, 10 ** 5
    assert s.step()["candidates"][0]["coll"] == C1 and asked == [C1]


# ---------- main_eth f0・xlayer f0：1 本目の「利益の道」だけが駄目なら次の道で試す ----------

def sims(name, monkeypatch, answer, exits, routes=2):
    """simulate を本物で動かし、試した（道, 返済額, 利益の道）を控える。answer は利益の量か、取り消しのデータ。"""
    u, asked = load(name), []
    monkeypatch.setattr(u, "routes_for", lambda *a: [[[A(0x51 + i), 0, D1]] for i in range(routes)])
    monkeypatch.setattr(u, "exits_for", lambda *a: [list(x) for x in exits])
    monkeypatch.setattr(u, "dry_override", lambda: {})
    if hasattr(u, "morpho_cash"):
        monkeypatch.setattr(u, "morpho_cash", lambda *a: 10 ** 30)

    def call(to, data, frm=None, override=None, block="latest"):
        a = decode(["uint8", "address", "address", "address", "uint256", u.HOP, u.HOP, "uint256"], data[4:])
        asked.append((a[5][0][0], a[4], a[6][0][0] if a[6] else ""))
        got = answer(u, *asked[-1])
        if isinstance(got, bytes):
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + got.hex()})
        return encode(["uint256"], [got])
    monkeypatch.setattr(u, "call", call)
    reverts = []
    return u, asked, reverts, lambda: u.simulate({"reserves": {}}, WHO, dict(PAIR), 0, u.time.time() + 60, reverts)


X1, X2, X3 = [[A(0x61), 0, A(0xCA)]], [[A(0x62), 0, A(0xCA)]], [[A(0x63), 0, A(0xCA)]]


@pytest.mark.parametrize("name", EXIT)
def test_next_cash_route_is_tried_when_only_the_first_one_fails(name, monkeypatch):
    left = lambda u: u.sel("Leftover(address,uint256)") + encode(["address", "uint256"], [D1, 5])  # noqa: E731
    u, asked, reverts, run = sims(name, monkeypatch, lambda u, rt, amt, ex: left(u) if ex in (A(0x61), A(0x62)) else amt // 10, [X1, X2, X3])
    best = run()
    assert best and best["exit"] == X3 and best["sendable"] and best["paid"] == u.CASH_OUT and best["profit"] == 100 * 10 ** 6, reverts
    assert len(asked) <= 2 * 2 + (1 + 2 + 1) + 2 * (len(u.SIZES) - 2) + len(u.REFINE)         # 足すのは、確かめ 1・次の利益の道 2・もう一方の売り場 1 だけ
    # いつも取り消される売り場が混じっていても、通る道で確かめる
    dead = lambda u, rt, amt, ex: b"" if rt != A(0x51) else left(u) if ex == A(0x61) else amt // 10  # noqa: E731
    u, asked, reverts, run = sims(name, monkeypatch, dead, [X1, X2], routes=3)
    best = run()
    assert best and best["exit"] == X2 and best["route"][0][0] == A(0x51) and best["amount"] == PAIR["amount"], reverts
    # 小さい借金（一部だけは返せない）でも同じ
    dust = lambda u, rt, amt, ex: bytes.fromhex("b629b0e4") if amt < PAIR["amount"] else left(u) if ex == A(0x61) else 7  # noqa: E731
    u, asked, reverts, run = sims(name, monkeypatch, dust, [X1, X2])
    best = run()
    assert best and best["exit"] == X2 and best["amount"] == PAIR["amount"]


@pytest.mark.parametrize("name", EXIT)
def test_no_extra_calls_when_the_cash_route_is_not_to_blame(name, monkeypatch):
    short = lambda u, *a: u.sel("SwapShort(uint256,uint256)") + encode(["uint256", "uint256"], [1, 2])  # noqa: E731
    u, asked, reverts, run = sims(name, monkeypatch, short, [X1, X2, X3])
    assert run() is None and len(asked) == 2 * 2 + len(u.SIZES) - 2 and all(x[2] == A(0x61) for x in asked)      # 担保が売れないだけ → 今までと同じ回数
    u, asked, reverts, run = sims(name, monkeypatch, lambda u, *a: bytes.fromhex("930bb771"), [X1, X2, X3])
    assert run() is None and sum(x[2] == "" for x in asked) <= 2 and all(x[2] in ("", A(0x61)) for x in asked)      # 清算そのものが断られた → 確かめは 2 回まで


# ---------- main_eth f1・plasma f1・spark_eth f1：受け取る通貨の値段が読めない ----------

@pytest.mark.parametrize("name", EXIT)
def test_missing_cash_price_is_not_one_dollar(name, monkeypatch):
    s = Stage(name, monkeypatch, [(WHO, 1000, 99 * 10 ** 16)], [{"asset": D1, "dec": 18, "coll": 0, "debt": 1000 * E18}, {"asset": C1, "dec": 18, "coll": E18, "debt": 0}],
              {D1: 10 ** 8, C1: 1200 * 10 ** 8}, best_of=lambda *a: (dict(PAIR), sim_ok(PAIR, 50 * 10 ** 6, paid=load(name).CASH_OUT)))
    r = s.step()
    assert r["fail_kind"] == {"price_unreliable": 1} and r["positive"] == r["sim_positive_step"] == r["sim_positive_now"] == 0 and "intents" not in r
    assert r["candidates"][0]["result"] == "price_unreliable" and s.rest() <= 0            # 休ませず、次の回に見直す
    s.prices[s.u.CASH_OUT] = 99 * 10 ** 6
    r = s.step()
    assert r["sim_positive_step"] == 1 and r["candidates"][0]["profit_usd"] == pytest.approx(49.5)
    assert s.u.CASH_OUT in {x.lower() for x in s.u.STABLES}                                 # 値段はいつも聞いている（資産の一覧に無くても）


# ---------- plasma f0：勝ちは、うちの取引が着地した時だけ ----------

@pytest.mark.parametrize("name", UNITS)
def test_a_win_needs_our_own_transaction(name, monkeypatch):
    u, res = load(name), {"fail_kind": {}, "errors": 0}
    sender = {"0x1": u.OUR_SENDER if hasattr(u, "OUR_SENDER") else "0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3", "0x2": A(0x99), "0x4": A(0x98)}
    asked = []
    monkeypatch.setattr(u, "rpc", lambda m, p, *a: asked.append(p[0]) or ({"from": sender[p[0]]} if p[0] in sender else None))
    ep = {"block": 10, "t": 0, "net_usd": 1.0}
    st = {"episodes": {A(i): dict(ep) for i in (1, 2, 3)}}
    lq = lambda i, by: {"user": A(i), "block": 12, "tx": "0x%x" % i, "liquidator": A(by), "coll": C1, "debt": D1, "amount": 1}  # noqa: E731
    known = {A(i) for i in range(1, 6)}
    race = u.judge_races(st, [lq(1, 0x501), lq(2, 0x502), lq(3, 0x503), lq(4, 0x504), lq(5, 0x502), lq(6, 0x506)], known, res)
    # 1＝うち、2＝ほかの人（先に試算できていた）、3＝送信者が読めない、4＝試算なしでほかの人、5＝同じ相手（もう聞かない）、6＝知らなかった人
    assert race == {"won_race": 1, "lost_race": 3, "unknown": 2, "sim_first": 3} and res["fail_kind"] == {"race_lost": 3}
    assert asked == ["0x1", "0x2", "0x3", "0x4"] and not st["episodes"]
    assert [x["out"] for x in st["races"]] == ["won_race", "lost_race", "unknown"]
    # 自分の着地：ログが届く前に「直った」と読めて記録が閉じていても、負けと数えない
    assert u.judge_races({}, [lq(1, 0x501)], known, res)["won_race"] == 1
    st = {"race_cum": {"won_race": 7, "lost_race": 2, "unknown": 1}, "won": [1]}            # 前の版の won_race は「先に試算できた」だけだった
    u.judge_races(st, [], known, res)
    assert st["race_cum"] == {"won_race": 0, "lost_race": 9, "unknown": 1, "sim_first": 7} and "won" not in st


@pytest.mark.parametrize("name", ["fb_liq_aave3_main_eth", "fb_liq_aave3_spark_eth"])
def test_late_log_is_matched_with_the_closed_episode(name, monkeypatch):
    """Ethereum は 1 ブロック 12 秒。ログは 2 ブロック遅れて読むので、清算の次の回はもう健全と読めるのにログがまだ無い。"""
    logs = []
    s = Stage(name, monkeypatch, [(WHO, 1000, 99 * 10 ** 16)], [{"asset": D1, "dec": 6, "coll": 0, "debt": 10 ** 9}, {"asset": C1, "dec": 18, "coll": E18, "debt": 0}],
              {D1: 10 ** 8, C1: 1200 * 10 ** 8}, real=("judge_races",), best_of=lambda *a: (dict(PAIR), sim_ok(PAIR, 50 * 10 ** 6)))

    def scan(state, head, res):
        lo, state["fwd"] = state.get("fwd", 0), head - s.u.LOG_LAG + 1
        return [x for x in logs if lo <= x["block"] < state["fwd"]]
    monkeypatch.setattr(s.u, "scan", scan)
    assert s.step()["sim_positive_step"] == 1
    logs.append({"block": 102, "tx": "0x2", "liquidator": A(0x502), "user": WHO, "coll": C1, "debt": D1, "amount": 1})
    s.head, bad, s.bad = 103, s.bad, []
    r = s.step()
    assert r["third_party_liqs"] == 0 and r["open_episodes"] == 0                            # ログはまだ。見かけの機会は閉じる
    s.head = 105
    r = s.step()
    assert r["race"] == {"won_race": 0, "lost_race": 1, "unknown": 0, "sim_first": 1} and r["race_examples"][0]["our_net_usd"] > 0, r["race"]
    assert not s.state["ended"]
    # 清算でなく返済で直った人の記録は、その時のブロックまでログを読んだら捨てる。また割れたら新しい機会
    s.head, s.bad = 110, bad
    assert s.step()["sim_positive_step"] == 1
    s.head, s.bad = 113, []
    s.step()
    assert list(s.state["ended"]) == [WHO]
    s.head = 116
    s.step()
    assert not s.state["ended"]


# ---------- monad f1・scroll f1：名簿は中身で見分ける ----------

@pytest.mark.parametrize("name", SEEDED)
def test_seed_of_the_same_length_is_taken_in(name, monkeypatch):
    u = load(name)
    st, known, old = {"back_floor": 0}, {}, u.SEED_HEX
    u.apply_seed(st, known)
    assert len(known) == len(old.split())
    known.clear()
    u.apply_seed(st, known)
    assert known == {}                                                                       # 同じ名簿は 1 回だけ
    first = old.split()[0]
    monkeypatch.setattr(u, "SEED_HEX", old.replace(first, "ab" * 20))
    assert len(u.SEED_HEX) == len(old)
    u.apply_seed(st, known)
    assert "0x" + "ab" * 20 in known                                                         # 1 人を入れ替えただけ（文字数は同じ）
    known.clear()
    monkeypatch.setattr(u, "SEED_FROM", 1)
    monkeypatch.setattr(u, "SEED_TO", 10 ** 9)
    st["back_floor"] = 5
    u.apply_seed(st, known)
    assert st["back_floor"] == 10 ** 9 and json.dumps(st)                                    # 読み終わった範囲だけが変わった時も


# ---------- monad f0：飛ばした区間は後で読む ----------

def test_skipped_blocks_are_read_later(monkeypatch):
    u = load("fb_liq_aave3_monad")
    monkeypatch.setattr(u, "SEED_HEX", "")
    head, logs, asked = [1_000_000], {}, []
    word = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731

    def get_logs(lo, hi):
        asked.append((lo, hi))
        assert hi - lo < u.LOG_CHUNK
        return [{"blockNumber": hex(b), "topics": [u.T_BORROW_V3, word(D1), word(who), word(A(0))], "data": "0x" + "00" * 128} for b, who in logs.items() if lo <= b <= hi]
    monkeypatch.setattr(u, "get_logs", get_logs)
    st = {}
    u.scan(st, head[0], {"fail_kind": {}, "errors": 0})
    fwd = st["fwd"]
    logs[fwd + 5], logs[fwd + 21_000] = A(0x777), A(0x778)                                   # 止まっている間に借りて、そのまま動かない人
    head[0] += 24_000
    asked.clear()
    res = {"fail_kind": {}, "errors": 0}
    u.scan(st, head[0], res)
    new = head[0] - u.LOG_LAG - u.FWD_START
    assert res["scan_jumped"] == 1 and asked[0][0] == new                                     # 新しい側が先
    back = st["back"]
    for _ in range(40):
        u.scan(st, head[0], res)
    assert {A(0x777), A(0x778)} <= set(st["borrowers"]) and st["borrowers"][A(0x778)] == fwd + 21_000 and not st["gaps"]
    seen = sorted(x for x in asked if fwd <= x[0] < new)
    assert seen[0][0] == fwd and seen[-1][1] == new - 1 and all(a[1] + 1 == b[0] for a, b in zip(seen, seen[1:]))      # 抜けも重なりも無い
    assert st["back"] < back                                                                  # 読み終わったら、今までの さかのぼりに戻る
    # 区間が読めない回：その区間を消さない。一覧は増え続けない
    st["gaps"] = [[10, 500]]

    def down(lo, hi):
        raise u.RpcError({"message": "timed out"})
    monkeypatch.setattr(u, "get_logs", down)
    st["fwd"], back = head[0], st["back"]
    u.scan(st, head[0], res)
    assert st["gaps"] == [[10, 500]] and st["back"] == back
    for _ in range(9):
        head[0] += 50_000
        u.scan(st, head[0], res)
    assert len(st["gaps"]) <= 5 and json.dumps(st)


# ---------- sei f0・f1：送れる組を先に選ぶ。時間切れを「道が無い」と言わない ----------

def sei(monkeypatch, result):
    u = load("fb_liq_aave3_sei")
    ps = [{"coll": C1, "debt": d, "amount": 10 ** 9, "debt_dec": 6, "debt_usd": 1000.0 - i, "coll_usd": 1200.0} for i, d in enumerate((D1, D2))]
    monkeypatch.setattr(u, "pair_list", lambda *a: [dict(p) for p in ps])
    monkeypatch.setattr(u, "routes_for", lambda *a: [[[A(0x51), 0, D1]]])
    monkeypatch.setattr(u, "simulate", lambda st, user, pair, *a: result.get(pair["debt"]))
    return u, ps


def test_sei_a_sendable_pair_beats_a_bigger_one_that_cannot_be_cashed(monkeypatch):
    px = {D1: 10 ** 8, D2: 10 ** 8}
    big, small = sim_ok({"coll": C1, "debt": D1, "amount": 1}, 90 * 10 ** 6, sendable=False), sim_ok({"coll": C1, "debt": D2, "amount": 1}, 2 * 10 ** 6)
    u, ps = sei(monkeypatch, {D1: big, D2: small})
    pair, best = u.best_of({"unit": 10 ** 8}, WHO, [], px, 1.0, 0, u.time.time() + 9, [])
    assert pair["debt"] == D2 and best is small                                              # 前は D1 が勝ち、no_cash_exit で D2 ごと捨てていた
    u, ps = sei(monkeypatch, {D1: big})
    pair, best = u.best_of({"unit": 10 ** 8}, WHO, [], px, 1.0, 0, u.time.time() + 9, [])
    assert pair["debt"] == D1 and best is big                                                # 送れる組が無ければ今までどおり（理由は no_cash_exit）


def test_sei_time_up_is_not_no_pool(monkeypatch):
    pos = [{"asset": D1, "dec": 6, "coll": 0, "debt": 10 ** 9}, {"asset": C1, "dec": 18, "coll": E18, "debt": 0}]
    s = Stage("fb_liq_aave3_sei", monkeypatch, [(WHO, 1000, 99 * 10 ** 16)], pos, {D1: 10 ** 8, C1: 1200 * 10 ** 8})
    s.state["reserves"] = {D1: {}, C1: {}}

    def slow(*a):
        s.now += 60                                                                          # 残高を読んでいる間に持ち時間が終わった
        return [dict(p) for p in pos]
    monkeypatch.setattr(s.u, "positions_of", slow)
    monkeypatch.setattr(s.u, "routes_for", lambda *a: [])
    r = s.step()
    assert r["fail_kind"] == {} and r["budget_cut"] == 1 and r["revert_detail"] == {} and s.rest() <= 0, r      # 前は no_pool として 30 分休んでいた
    monkeypatch.setattr(s.u, "positions_of", lambda *a: [dict(p) for p in pos])
    r = s.step()
    assert r["fail_kind"] == {"sim_revert_route": 1} and r["revert_detail"] == {"no_pool": 1} and s.rest() > 1000      # 本当に道が無いときは今までどおり


# ---------- spark_eth f0：いちばん大きい借入が通らない時だけ、2 番目の借入で試す ----------

@pytest.mark.parametrize("name", SECOND_DEBT)
def test_second_debt_is_tried_only_when_the_first_does_not_work(name, monkeypatch):
    pos = [{"asset": D1, "dec": 6, "coll": 0, "debt": 10 ** 9}, {"asset": D2, "dec": 6, "coll": 0, "debt": 6 * 10 ** 8}, {"asset": C1, "dec": 18, "coll": 2 * E18, "debt": 0}]
    px, say, tried = {D1: 10 ** 8, D2: 10 ** 8, C1: 1200 * 10 ** 8}, {}, []

    def simulate(st, user, pair, now, deadline, reverts, *a):
        tried.append(pair["debt"])
        got = say.get(pair["debt"])
        if not got:
            reverts.append(("sim_revert_swap", "SwapShort"))
        return got and sim_ok(pair, *got[:1], sendable=got[1])

    def once(**answers):
        tried.clear()
        say.clear()
        say.update({D1: answers.get("first"), D2: answers.get("second")})
        s = Stage(name, monkeypatch, [(WHO, 1600, 99 * 10 ** 16)], pos, px, simulate=simulate)
        return s.step()
    r = once(second=(30 * 10 ** 6, True))                                                    # 1 番目（USDS など）は売り場が浅くて全部取り消し
    assert tried == [D1, D2] and r["sim_positive_step"] == 1 and r["candidates"][0]["debt"] == D2 and r["candidates"][0]["debt_usd"] == 600, r
    args = decode(["uint8", "address", "address", "address", "uint256", "(address,uint8,address)[]", "(address,uint8,address)[]", "uint256"], bytes.fromhex(r["intents"][0]["data"][10:]))
    assert args[2] == D2 and args[4] == 6 * 10 ** 8
    assert once(first=(80 * 10 ** 6, False), second=(30 * 10 ** 6, True))["candidates"][0]["debt"] == D2      # 受け取れるお金に替えられない
    assert once(first=(10 ** 6, True), second=(30 * 10 ** 6, True))["candidates"][0]["debt"] == D2             # 1 ドルではガス代（120 万ガスで 3.6 ドル）に足りない
    r = once(first=(20 * 10 ** 6, True), second=(30 * 10 ** 6, True))
    assert tried == [D1] and r["candidates"][0]["debt"] == D1                                 # 通るなら 2 番目は試さない（RPC を増やさない）
    r = once(first=(80 * 10 ** 6, False))
    assert r["candidates"][0]["result"] == "no_cash_exit" and r["candidates"][0]["debt"] == D1


# ---------- 9 単位に同じ型があったもの（f=2） ----------

@pytest.mark.parametrize("name", UNITS)
def test_accounts_that_fail_go_to_the_back(name, monkeypatch):
    """試算が通らない上位 4 人が、毎回枠を埋めない。担保のほとんど無い不良債権と、通信の失敗は別に扱う。"""
    who, tried, why = [A(i) for i in range(1, 8)], [], [("sim_revert_swap", "SwapShort")]
    bad = [(who[6], 10 ** 6, 10 ** 11)] + [(w, 90_000 - i, 99 * 10 ** 16) for i, w in enumerate(who[:6])]       # who[6]＝借入は最大だが、担保はほぼ 0

    def best_of(st, user, positions, prices, base, now, deadline, reverts, *a):
        tried.append(user)
        reverts.extend(why)
        return dict(PAIR), None
    s = Stage(name, monkeypatch, bad, [{"asset": D1, "dec": 6, "coll": 0, "debt": 10 ** 9}, {"asset": C1, "dec": 18, "coll": E18, "debt": 0}],
              {D1: 10 ** 8, C1: 1200 * 10 ** 8}, best_of=best_of)
    s.step(), s.step()
    assert tried[:4] == who[:4] and tried[4:6] == who[4:6], tried                            # 前は 2 回目も同じ 4 人（と不良債権）
    s.bad = bad[:3]
    s.step()
    assert set(s.state["tried"]) <= {b for b, _, _ in bad[:3]}                               # 割れていない人は忘れる
    why[:], s.bad, s.state = [("rpc_denied", "rpc")], bad, {**s.state, "tried": {}, "skip": {}}
    tried.clear()
    s.step(), s.step()
    assert tried[:4] == tried[4:8] == who[:4]                                                # 通信の失敗は「試した」に数えない


@pytest.mark.parametrize("name", UNITS)
def test_time_up_without_a_try_is_not_a_revert(name, monkeypatch):
    s = Stage(name, monkeypatch, [(WHO, 1000, 99 * 10 ** 16)], [{"asset": D1, "dec": 6, "coll": 0, "debt": 10 ** 9}, {"asset": C1, "dec": 18, "coll": E18, "debt": 0}],
              {D1: 10 ** 8, C1: 1200 * 10 ** 8}, best_of=lambda *a: (dict(PAIR), None))
    r = s.step()
    assert r["fail_kind"] == {} and r["budget_cut"] == 1 and r["candidates"][0]["result"] == "budget_cut" and s.rest() <= 0
    assert s.state["tried"] == {}                                                            # 次の回が先に見る


@pytest.mark.parametrize("name", UNITS)
def test_zero_gas_price_is_not_free(name, monkeypatch):
    s = Stage(name, monkeypatch, [(WHO, 1000, 99 * 10 ** 16)], [{"asset": D1, "dec": 6, "coll": 0, "debt": 10 ** 9}, {"asset": C1, "dec": 18, "coll": E18, "debt": 0}],
              {D1: 10 ** 8, C1: 1200 * 10 ** 8}, gas_price=0, best_of=lambda *a: (dict(PAIR), sim_ok(PAIR, 50 * 10 ** 6)))
    r = s.step()
    assert r["fail_kind"] == {"price_unreliable": 1} and r["positive"] == 0 and "intents" not in r
    s.gas_price = 10 ** 9
    assert s.step()["sim_positive_step"] == 1


@pytest.mark.parametrize("name", UNITS)
def test_missing_prices_do_not_rest_for_six_hours(name, monkeypatch):
    debt, coll = {"asset": D1, "dec": 6, "coll": 0, "debt": 10 ** 9}, {"asset": C1, "dec": 18, "coll": E18, "debt": 0}
    s = Stage(name, monkeypatch, [(WHO, 1000, 99 * 10 ** 16)], [debt, coll], {D1: 10 ** 8}, best_of=lambda *a: (dict(PAIR), sim_ok(PAIR, 50 * 10 ** 6)))
    r = s.step()                                                                             # 担保の値段が読めない → 組が作れない
    assert r["fail_kind"] == {"price_unreliable": 1} and s.rest() < 30 and WHO in s.state["tried"]
    s.prices[C1] = 1200 * 10 ** 8
    assert s.step()["sim_positive_step"] == 1                                                # 前は 6 時間 見に行かなかった
    small = {"asset": D2, "dec": 6, "coll": 0, "debt": 10 ** 5}                              # 0.1 ドルの借入と、値段の読めない大きい借入
    s = Stage(name, monkeypatch, [(WHO, 1000, 99 * 10 ** 16)], [debt, small, coll], {D2: 10 ** 8, C1: 1200 * 10 ** 8})
    assert s.step()["fail_kind"] == {"price_unreliable": 1} and s.rest() < 30
    s = Stage(name, monkeypatch, [(WHO, 1000, 99 * 10 ** 16)], [small, coll], {D2: 10 ** 8, C1: 1200 * 10 ** 8})
    assert s.step()["fail_kind"] == {"dust_skipped": 1} and s.rest() > 3600                  # 本当の塵は今までどおり
