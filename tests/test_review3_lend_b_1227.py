"""外部レビュー（211 本）の指摘のうち、組 lend_b（清算の 16 単位）で本物だったものの直しを確かめる（12-27。ネットワークなし、偽の RPC）。"""
import importlib.util
import json
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name + "_r3b", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def helper(name):
    """既存のテストの偽のチェーンを借りる。"""
    spec = importlib.util.spec_from_file_location(name + "_r3b", ROOT / "tests" / (name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def clock(u, monkeypatch, at=1_000_000.0):
    """単位の時計を手で進める。→ [今の秒]"""
    now = [at]
    monkeypatch.setattr(u, "time", SimpleNamespace(time=lambda: now[0], sleep=lambda s: now.__setitem__(0, now[0] + s)))
    return now


# ---------- fb_liq_revert_arb・base・eth（同じ作り） ----------

REVERT = ("fb_liq_revert_arb", "fb_liq_revert_base", "fb_liq_revert_eth")
RV = helper("test_fb_liq_revert")


@pytest.fixture(params=REVERT)
def rv(request, monkeypatch):
    """→ (単位, 偽のチェーン)。6 番（借金 1000・担保 1100）と 7 番（借金 500・担保 900）が居る。"""
    u = load(request.param)
    u.RUNNER_CTX, u.IDS_SEC = {"executors": {u.CHAIN: RV.ME}}, 0
    c = RV.Chain(u)
    monkeypatch.setattr(u, "rpc", c.rpc)
    return u, c


def revert_log(u, i, block):
    d = encode(["address", "address"] + ["uint256"] * 6, [RV.BTC, RV.BTC, 1, 970 * RV.E6, 1, 1, 0, 0])
    return {"topics": [u.T_LIQ, "0x" + u.num(i)], "blockNumber": hex(block), "transactionHash": "0xaa", "data": "0x" + d.hex()}


def test_revert_eth_zero_gas_price_is_not_a_free_ride(monkeypatch):
    u = load("fb_liq_revert_eth")
    u.RUNNER_CTX, u.IDS_SEC = {"executors": {u.CHAIN: RV.ME}}, 0
    c = RV.Chain(u)
    for gas, ok in (("0x0", 0), (None, 1)):
        monkeypatch.setattr(u, "rpc", lambda m, p, *a, **k: gas if gas and m == "eth_gasPrice" else c.rpc(m, p, *a, **k))
        c.loan, st = {6: (1000.0, 1100.0, 0)}, {}
        RV.run(u, st, c, 2)
        c.loan = {6: (1000.0, 990.0, 970.0)}
        r = RV.run(u, st, c)
        assert len(r.get("intents", [])) == ok and r["fail_kind"].get("price_unreliable", 0) == 1 - ok, r


def test_revert_liquidation_is_judged_after_the_debt_is_gone(rv):
    """清算されて借金が 0 と読めた後に、2 ブロック遅れでログが届いても、見張っていた人は won / lost に数える。"""
    u, c = rv
    st = {}
    RV.run(u, st, c, 2)
    c.loan[6] = (1000.0, 990.0, 970.0)
    assert RV.run(u, st, c)["positive"] == 1                             # 6 番は先に試算できていた。7 番は見張っていただけ
    c.loan.clear()
    c.logs = [revert_log(u, i, c.head) for i in (6, 7, 99)]              # 先頭のブロックで清算された → ログは次の回に読む
    r = RV.run(u, st, c)
    assert st["loans"] == {} and st["open"] == {} and r["race_cum"] == {"won_race": 0, "lost_race": 0, "unknown": 0}
    r = RV.run(u, st, c)
    assert r["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 1} and st["gone"] == {}


def test_revert_gone_history_ends_when_the_logs_catch_up(rv):
    """返した人の記録は、その高さのログを読み終えたら消える。同じ番号で借り直した人の後の清算を、古い黒字で勝ちに数えない。"""
    u, c = rv
    st = {}
    RV.run(u, st, c, 2)
    c.loan[6] = (1000.0, 990.0, 970.0)
    RV.run(u, st, c)
    c.loan.pop(6)                                                        # 自分で返した（清算のログは無い）
    RV.run(u, st, c)
    assert list(st["gone"]) == ["6"]
    RV.run(u, st, c, 2)
    assert st["gone"] == {}
    c.loan[6] = (1000.0, 1100.0, 0)                                      # 借り直した
    RV.run(u, st, c, 2)
    c.logs = [revert_log(u, 6, c.head - 3)]
    assert RV.run(u, st, c)["race_cum"] == {"won_race": 0, "lost_race": 1, "unknown": 0}


def test_revert_scan_goes_on_while_requests_continue(rv, monkeypatch):
    """同じ候補の依頼が毎回出ても、一覧の巡回とログの照合が進む。"""
    u, c = rv
    now = clock(u, monkeypatch)
    u.IDS_SEC, u.IDS_CHUNK, u.IDS_CHUNKS = 20, 10, 2
    c.nfts, c.loan = list(range(100, 145)), {101: (1000.0, 1100.0, 0)}
    st = {}
    for _ in range(2):
        RV.run(u, st, c)
        now[0] += u.INTERVAL_SEC
    c.loan[101] = (1000.0, 990.0, 970.0)
    fwd, cursor, asked = st["fwd"], st["cursor"], 0
    for _ in range(6):
        asked += len(RV.run(u, st, c).get("intents", []))
        now[0] += u.INTERVAL_SEC
    assert asked == 6 and st["fwd"] > fwd and st["cursor"] != cursor


def test_revert_short_answer_does_not_drop_a_borrower(rv, monkeypatch):
    """loans() が成功でも中身が 32 バイト無い答えは「借金 0」ではない。"""
    u, c = rv
    st = {}
    RV.run(u, st, c, 2)
    real = c.one
    monkeypatch.setattr(c, "one", lambda to, d: (True, b"") if to == u.VAULT and "0x" + d[:4].hex() == u.S_LOANS else real(to, d))
    RV.run(u, st, c)
    assert set(st["loans"]) == {"6", "7"}


def test_revert_tries_second_routes_on_both_sides(rv):
    """片側ずつ替えても全部落ちるときだけ、両側とも 2 番目の道の組を試す（回数の上限つき）。"""
    u, c = rv
    st = {}
    RV.run(u, st, c, 2)
    c.pos[6], c.loan[6] = (u.WETH, RV.BTC), (1000.0, 990.0, 970.0)
    bad = u.sel("SwapShort(uint256,uint256)") + "00" * 64
    c.profit = lambda i, r0, r1: 20 * RV.E6 if r0[0][0] == RV.P1 and r1[0][0] == RV.P3 else bad
    r = RV.run(u, st, c)
    assert r["positive"] == 1 and r["candidates"][0]["route"][0][0][0] == RV.P1 and r["candidates"][0]["route"][1][0][0] == RV.P3 and len(c.sims) == 4
    c.sims.clear()
    c.profit = lambda *a: bad
    st["routes"][u.WETH]["r"] = [[[RV.P1, u.USDC]]] * 4
    st["routes"][RV.BTC]["r"] = [[[RV.P4, u.USDC]]] * 4
    r = RV.run(u, st, c)
    assert r["fail_kind"] == {"sim_revert_swap": 1} and len(c.sims) == 7 + u.MORE_PAIRS


def test_revert_stuck_loans_do_not_hold_all_the_slots(rv):
    """売れない大口が試算の枠の数だけ割れたままでも、次の回に小口へ順番が回る。黒字の人は前に残る。"""
    u, c = rv
    ids = list(range(10, 11 + u.MAX_CANDIDATES))
    c.nfts, c.loan = ids, {i: (1000.0, 1100.0, 0) for i in ids}
    st = {}
    RV.run(u, st, c, 2)
    c.loan = {i: (1000.0, 990.0, 970.0 - i) for i in ids}                # 番号の小さい人ほど大口
    bad = u.sel("SwapShort(uint256,uint256)") + "00" * 64
    c.profit = lambda i, r0, r1: 20 * RV.E6 if i == ids[-1] else bad
    r = RV.run(u, st, c)
    assert r["positive"] == 0 and [x["id"] for x in r["candidates"]] == [str(i) for i in ids[:-1]]
    r = RV.run(u, st, c)
    assert r["positive"] == 1 and len(r["intents"]) == 1 and len(r["candidates"]) == u.MAX_CANDIDATES
    assert RV.run(u, st, c)["candidates"][0]["id"] == str(ids[-1])
    c.loan = {i: (1000.0, 1100.0, 0) for i in ids}
    RV.run(u, st, c)
    assert st["tried"] == {}                                             # 割れていない人の印は残さない


def test_revert_eth_empty_revert_is_not_a_zero_balance(monkeypatch):
    """売りの 1 段目が理由なしで落ちた側を「届いた量 0」とみなさない（売らない形にせず、次の道を試す）。「AS」だけが量 0。"""
    u = load("fb_liq_revert_eth")
    wrap = lambda i, d: bytes.fromhex(u.sel("StepFailed(uint256,bytes)")[2:]) + encode(["uint256", "bytes"], [i, d])  # noqa: E731
    none_left = bytes.fromhex(u.sel("NoProfit(uint256,uint256)")[2:]) + encode(["uint256", "uint256"], [20 * RV.E6, 2 ** 200])
    said = []

    def rpc(method, params, timeout=20):
        raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + said.pop(0).hex()})
    monkeypatch.setattr(u, "rpc", rpc)
    r0, r1 = [(RV.P2, u.USDC)], []
    said[:] = [wrap(0, wrap(3, b"")), none_left]
    assert u.simulate(6, u.WETH, u.USDC, 1001 * RV.E6, r0, r1) == (None, "sell0:revert_no_data", r0, r1) and len(said) == 1
    said[:] = [wrap(0, wrap(3, bytes.fromhex("08c379a0") + encode(["string"], ["AS"]))), none_left]
    assert u.simulate(6, u.WETH, u.USDC, 1001 * RV.E6, r0, r1) == (20 * RV.E6, None, None, r1) and said == []
    # 1 回分：いちばん深いプールが理由なしで落ちたら、次のプールで売る
    u.RUNNER_CTX, u.IDS_SEC = {"executors": {u.CHAIN: RV.ME}}, 0
    c, st = RV.Chain(u), {}
    monkeypatch.setattr(u, "rpc", c.rpc)
    RV.run(u, st, c, 2)
    c.loan[6] = (1000.0, 990.0, 970.0)
    c.profit = lambda i, a, z: 20 * RV.E6 if a[0][0] == RV.P1 else "0x" + wrap(0, wrap(3, b"")).hex()
    r = RV.run(u, st, c)
    assert r["positive"] == 1 and RV.args(u, r["intents"][0]["data"])[4] == ((RV.P1, u.USDC),)


def test_revert_eth_first_request_right_after_the_executor_is_set(monkeypatch):
    """共有の契約の番地が無い間は依頼の時刻を進めない。番地が入ったら次の回にすぐ出す。"""
    u = load("fb_liq_revert_eth")
    now, c, st = clock(u, monkeypatch), RV.Chain(u), {}
    monkeypatch.setattr(u, "rpc", c.rpc)
    u.RUNNER_CTX = {"executors": {}}
    RV.run(u, st, c, 2)
    c.loan[6] = (1000.0, 990.0, 970.0)
    r = RV.run(u, st, c)
    assert r["positive"] == 1 and "intents" not in r
    now[0] += u.RESEND_SEC / 2
    u.RUNNER_CTX = {"executors": {u.CHAIN: RV.ME}}
    r = RV.run(u, st, c)
    assert r["positive"] == 0 and len(r["intents"]) == 1
    now[0] += u.RESEND_SEC / 2
    assert "intents" not in RV.run(u, st, c)                             # 出した後は、いままでの間隔を守る


# ---------- fb_liq_revert_base_aero ----------

AE = helper("test_fb_liq_revert_base_aero")


def aero(monkeypatch, **kw):
    u = load("fb_liq_revert_base_aero")
    c = AE.Chain(u, **kw)
    monkeypatch.setattr(u, "rpc", c.rpc)
    return u, c


def aero_log(u, c, i, block):
    d = c.words("0x355725b01ec3f499c26a8c3f39d796e1b3cc6e66", u.ZERO, 0, 60 * 10 ** 6, 0, 0, 0, 0)
    return {"topics": [u.T_LIQ, "0x" + u.num(i)], "data": "0x" + d.hex(), "blockNumber": hex(block), "transactionHash": "0x" + "ab" * 32}


def test_aero_liquidation_is_judged_after_the_debt_is_gone(monkeypatch):
    u, c = aero(monkeypatch, info={"111": AE.SAFE, "222": AE.OPEN}, liq={"222": (0, 47 * 10 ** 6)})
    st = {}
    u.step(st)
    c.head += 10
    assert u.step(st)["positive"] == 1
    c.head += 10
    c.info = {"111": (0, 0, 0, 0, 0), "222": (0, 0, 0, 0, 0)}
    c.logs = [aero_log(u, c, i, c.head) for i in (111, 222, 999)]
    monkeypatch.setattr(c, "answer", lambda to, d, real=c.answer: (True, c.words(0)) if to == u.VAULT and d[:10] == u.S_LOANS else real(to, d))
    r = u.step(st)
    assert st["loans"] == {} and r["race_cum"] == {"won_race": 0, "lost_race": 0, "unknown": 0}
    c.head += 10
    r = u.step(st)
    assert r["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 1} and st["gone"] == {}


def test_aero_gauge_set_later_is_found(monkeypatch):
    """gauge がまだ無かった（ゼロ番地）プールは、間をおいて聞き直す。毎回は聞かない。"""
    u, c = aero(monkeypatch, info={"111": AE.SAFE, "222": AE.SAFE})
    now, on, asked, real = clock(u, monkeypatch), [False], [], c.answer

    def answer(to, d):
        if d[:10] == u.S_GAUGE:
            asked.append(to)
            return (True, c.words(u.ZERO)) if to == AE.POOL and not on[0] else real(to, d)
        return real(to, d)
    monkeypatch.setattr(c, "answer", answer)
    st = {}
    u.step(st)
    assert st["pools"][AE.POOL] == u.ZERO and set(st["loans"]) == {"111"}
    on[0] = True
    n = len(asked)
    now[0] += u.INTERVAL_SEC
    u.step(st)
    assert len(asked) == n
    now[0] += getattr(u, "GAUGE_AGAIN_SEC", 6 * 3600)
    r = u.step(st)
    assert st["pools"][AE.POOL] == AE.GAUGE and set(st["loans"]) == {"111", "222"} and r["staked"] == 1


def test_aero_short_answer_does_not_drop_a_borrower(monkeypatch):
    u, c = aero(monkeypatch, info={"111": AE.SAFE, "222": AE.SAFE})
    st = {}
    u.step(st)
    monkeypatch.setattr(c, "answer", lambda to, d, real=c.answer: (True, b"") if to == u.VAULT and d[:10] == u.S_LOANS else real(to, d))
    u.step(st)
    assert set(st["loans"]) == {"111", "222"}


def test_aero_stuck_loans_do_not_hold_all_the_slots(monkeypatch):
    u, c = aero(monkeypatch, info={})
    ids = [str(301 + n) for n in range(u.MAX_CANDIDATES + 1)]
    c.held, c.info = ids, {i: (60 * 10 ** 6, 62 * 10 ** 6, 59 * 10 ** 6, (60 + u.MAX_CANDIDATES - n) * 10 ** 6, 61 * 10 ** 6) for n, i in enumerate(ids)}
    c.liq = {ids[-1]: (0, 47 * 10 ** 6)}                                 # ほかの 4 人は、清算の試算が取り消しになる
    st = {}
    u.step(st)
    r = u.step(st)
    assert r["positive"] == 0 and [x["id"] for x in r["candidates"]] == ids[:-1]
    r = u.step(st)
    assert r["positive"] == 1 and len(r["candidates"]) == u.MAX_CANDIDATES


# ---------- fb_liq_silo1_all_arb・op（同じ作り） ----------

BOB, EVE = "0x" + "b0" * 20, "0x" + "e0" * 20


class Silo1:
    """multicall と rpc の偽物。silo ごとに WETH と USDC の 2 通貨。bad＝割れた人、down＝isSolvent が読めない人。"""

    def __init__(self, u):
        self.u, self.head, self.bad, self.down, self.debt = u, 600_000_000, set(), set(), set()
        self.lost, self.px, self.gas_price, self.logs, self.asked = set(), True, 10 ** 8, [], []

    def multicall(self, calls, gas=None):
        u, w = self.u, lambda *v: b"".join(x.to_bytes(32, "big") for x in v)
        out = []
        for to, d in calls:
            d, k = bytes(d), bytes(d[:4])
            who = "0x" + d[16:36].hex()
            if to == u.PRICE_POOL:
                out.append(w(int((1600 / 1e12 if u.CHAIN == "arbitrum" else 1e12 / 1600) ** 0.5 * 2 ** 96)) if self.px else None)
            elif k == u.S_ASSETS:
                self.asked.append(to)
                out.append(None if to in self.lost else encode(["address[]"], [[u.WETH, u.USDC]]))
            elif k == u.S_STORAGE:
                out.append(None if (to, who) in self.lost else w(1, 2, int(who, 16) % 2 ** 100 + int(to, 16) % 2 ** 100, 0, 0, 0))
            elif k == u.S_BAL:
                out.append(w(int(who in self.debt)))
            elif k == u.S_SOLVENT:
                out.append(None if who in self.down else w(int(who not in self.bad)))
            else:
                raise AssertionError(d.hex())
        return out

    def rpc(self, method, params, timeout=20):
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(self.gas_price)
        if method == "eth_estimateGas":
            return hex(1_500_000)
        if method == "eth_getLogs":
            a, b = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
            return [x for x in self.logs if a <= int(x["blockNumber"], 16) <= b]
        return hex(self.profit)                                          # 試算


@pytest.fixture(params=("fb_liq_silo1_all_arb", "fb_liq_silo1_op"))
def s1(request, monkeypatch):
    u = load(request.param)
    c = Silo1(u)
    c.debt = {BOB, EVE}
    monkeypatch.setattr(u, "multicall", c.multicall)
    monkeypatch.setattr(u, "rpc", c.rpc)
    monkeypatch.setattr(u, "SEEDS", {u.SILOS[0]: (BOB,)})
    c.now = clock(u, monkeypatch)
    return u, c


def silo1_deal(u, c, monkeypatch, token, profit):
    """割れた BOB の試算が、token で profit の利益になる形。"""
    c.bad, c.profit = {BOB}, profit
    monkeypatch.setattr(u, "position", lambda info, silo, user: ({"0x" + "a0" * 20: 1}, {token: 1}))
    monkeypatch.setattr(u, "plan", lambda *a: ({"debts": [token], "pre": [], "post": [], "tokens": [], "profit": token}, ""))


@pytest.mark.parametrize("coin", ["USDCE", "WETH"])
def test_silo1_no_request_without_the_eth_price(s1, monkeypatch, coin):
    """ETH の値段（か、ガス価格）が読めない回は、ガス代 0 で黒字にしない・塵として寝かせもしない。読めたら依頼を出す。"""
    u, c = s1
    token = getattr(u, coin)
    silo1_deal(u, c, monkeypatch, token, 20 * 10 ** 6 if coin == "USDCE" else 10 ** 16)
    st, c.px = {}, False
    r = u.step(st)
    assert "intents" not in r and r["positive"] == 0 and r["parked"] == {} and r["fail_kind"] == {"price_unreliable": 1}
    c.px, c.gas_price = True, 0
    r = u.step(st)
    assert "intents" not in r and r["positive"] == 0 and r["fail_kind"] == {"price_unreliable": 1}
    c.gas_price = 10 ** 8
    r = u.step(st)
    assert r["positive"] == 1 and len(r["intents"]) == 1 and r["fail_kind"] == {}


def test_silo1_missing_markets_are_read_again(s1):
    """最初の回に読めなかった silo・通貨だけを、間をおいて読み直す（全部そろったら、もう読まない）。"""
    u, c = s1
    st = {}
    c.lost = {u.SILOS[1], (u.SILOS[2], u.USDC)}
    r = u.step(st)
    assert r["watching"] == 1 and u.SILOS[1] not in st["silos"] and list(st["silos"][u.SILOS[2]]) == [u.WETH]
    st["users"][u.SILOS[1]][EVE] = 1                                    # 読めなかった silo の借り手
    c.asked.clear()
    c.lost.clear()
    c.now[0] += u.INTERVAL_SEC
    u.step(st)
    assert c.asked == []
    c.now[0] += u.SCAN_EVERY_SEC
    r = u.step(st)
    assert sorted(c.asked) == sorted(u.SILOS[1:3]) and len(st["silos"]) == len(u.SILOS) and all(len(m) == 2 for m in st["silos"].values())
    assert r["watching"] == 2
    c.asked.clear()
    c.now[0] += u.REFRESH_EVERY_SEC
    u.step(st)
    assert c.asked == []


def test_silo1_old_partial_table_is_completed(s1):
    """前の版が覚えた欠けた表も、1 回読み直してそろえる。"""
    u, c = s1
    st = {"silos": {u.SILOS[0]: {u.WETH: ["0x1", "0x2", "0x3"]}}}
    u.step(st)
    assert len(st["silos"]) == len(u.SILOS) and set(st["silos"][u.SILOS[0]]) == {u.WETH, u.USDC}


def test_silo1_unread_is_not_healthy(s1, monkeypatch):
    """isSolvent が読めない回は、休ませている口座を起こさず、黒字の記録に終わりの印も付けない。はっきり健全と読めたら付ける。"""
    u, c = s1
    key = u.SILOS[0] + BOB
    silo1_deal(u, c, monkeypatch, u.USDC, 1)                             # 利益が塵 → 寝かせる
    st = {}
    r = u.step(st)
    assert list(r["parked"]) == [BOB[:10]]
    c.down, c.bad = {BOB}, set()
    assert list(u.step(st)["parked"]) == [BOB[:10]]
    c.down, c.bad = set(), {BOB}
    assert u.step(st)["candidates"] == []
    c.bad = set()
    assert u.step(st)["parked"] == {}
    c.bad, c.profit = {BOB}, 20 * 10 ** 6
    assert u.step(st)["positive"] == 1
    c.down, c.bad = {BOB}, set()
    u.step(st)
    assert "gone_block" not in st["episodes"][key]
    c.down = set()
    u.step(st)
    assert st["episodes"][key]["gone_block"] == c.head


def test_silo1_scan_goes_on_while_requests_continue(s1, monkeypatch):
    """黒字の依頼が毎回出ても、ログの読み取り（新しい借り手・他人の清算）は SCAN_MAX_SEC より長く止まらない。"""
    u, c = s1
    silo1_deal(u, c, monkeypatch, u.USDC, 20 * 10 ** 6)
    st = {}
    r = u.step(st)
    assert r["intents"] and "fwd" not in st                              # 出た回はすぐ渡す
    c.logs = [{"address": u.SILOS[0], "topics": [u.T_BORROW, "0x" + "0" * 64, "0x" + u.pad(EVE).hex()], "blockNumber": hex(c.head - 10), "transactionHash": "0x1"}]
    for _ in range(getattr(u, "SCAN_MAX_SEC", 300) // u.INTERVAL_SEC + 1):
        c.now[0] += u.INTERVAL_SEC
        assert u.step(st)["intents"]
    assert st["fwd"] > c.head - 10 and EVE in st["users"][u.SILOS[0]]


def test_silo1_stuck_accounts_do_not_hold_all_the_slots(s1, monkeypatch):
    """試算が落ち続ける口座が枠の数だけ居ても、残りの口座に順番が回る。黒字の口座は前に残る。"""
    u, c = s1
    who = ["0x" + f"{i:02x}" * 20 for i in range(1, u.MAX_CANDIDATES + 2)]
    monkeypatch.setattr(u, "SEEDS", {u.SILOS[0]: tuple(who)})
    silo1_deal(u, c, monkeypatch, u.USDC, 20 * 10 ** 6)
    c.debt = c.bad = set(who)
    good, seen = u.plan, []

    def position(info, silo, user):
        seen.append(user)
        return {"0x" + "a0" * 20: 1}, {u.USDC: 1}
    monkeypatch.setattr(u, "position", position)
    monkeypatch.setattr(u, "underwater", lambda *a: "")
    monkeypatch.setattr(u, "plan", lambda *a: good(*a) if seen[-1] == who[-1] else (None, "道が無い"))
    st = {}
    assert u.step(st)["positive"] == 0
    c.now[0] += u.INTERVAL_SEC
    assert u.step(st)["positive"] == 1
    c.now[0] += u.INTERVAL_SEC
    assert u.step(st)["intents"] and seen[-u.MAX_CANDIDATES] == who[-1]


# ---------- fb_liq_silo2_arb ----------

SA = helper("test_fb_liq_silo2_arb")


@pytest.fixture
def sa(monkeypatch):
    u = load("fb_liq_silo2_arb")
    u.SEED_BLOCK, u.FIRST_BLOCK = 100, 101
    u.SEED_USERS = {"115": (), "145": (SA.A,), "152": ()}
    u.RUNNER_CTX = {"executors": {"arbitrum": SA.ME}}
    c = SA.Chain(u)
    monkeypatch.setattr(u, "rpc", c.rpc)
    c.now = clock(u, monkeypatch)
    return u, c


SOON, OPEN, FAR = (939.2999999, 1010.0, 0), (939.3, 1010.0, 939.3), (930.0, 1010.0, 0)      # 健全度 1 のすぐ上・割れた・1.01


def test_silo2_arb_waiting_time_is_not_a_head_start(sa, monkeypatch):
    """割れるのを待っている間に他人が一部を清算し、その後で自分が試算できた：先に出せていた（won）には数えない。"""
    u, c = sa
    c.acct[("145", SA.A)] = SOON
    m = u.MARKETS["145"]

    def nap(sec):
        c.now[0] += sec
        c.head += 4
        if c.head == 1040:
            c.logs.append({"address": m["hook"], "topics": [u.T_LIQ, SA.topic(SA.B), SA.topic(SA.A)], "data": "0x" + "00" * 128, "blockNumber": hex(1036), "transactionHash": "0xaa"})
            c.acct[("145", SA.A)] = OPEN
    monkeypatch.setattr(u.time, "sleep", nap)
    st = {}
    r = u.step(st)
    assert r["positive"] == 1 and r["watch_looks"] == 10 and st["open"]["145:" + SA.A]["block"] == 1040
    c.head += 100
    assert u.step(st)["race_cum"] == {"won_race": 0, "lost_race": 1, "unknown": 0}


def test_silo2_arb_watches_again_after_the_borrower_came_back(sa):
    """見張りの回数は、危ない範囲を出たら数え直す（前は 1 人 40 回で、その後はずっと見張らなかった）。"""
    u, c = sa
    st, n = {}, 0
    c.acct[("145", SA.A)] = SOON
    for _ in range(u.WATCH_MAX + 3):
        n += "watch_looks" in u.step(st)
    assert n == u.WATCH_MAX
    c.acct[("145", SA.A)] = FAR
    assert "watch_looks" not in u.step(st) and st["watched"] == {}
    c.acct[("145", SA.A)] = SOON
    assert "watch_looks" in u.step(st)


def test_silo2_arb_unread_limit_keeps_the_open_record(sa, monkeypatch):
    """清算できる額が読めなかった回は「終わった」にしない：同じ機会を 2 回数えない。"""
    u, c = sa
    c.acct[("145", SA.A)] = OPEN
    st = {}
    assert u.step(st)["positive"] == 1
    real, hook = u.multicall, u.MARKETS["145"]["hook"]
    monkeypatch.setattr(u, "multicall", lambda calls: [None if a == hook else b for (a, _), b in zip(calls, real(calls))])
    r = u.step(st)
    assert r["positive"] == 0 and "145:" + SA.A in st["open"]
    monkeypatch.setattr(u, "multicall", real)
    r = u.step(st)
    assert r["positive"] == 0 and r["sim_positive_now"] == 1


def test_silo2_arb_stuck_borrowers_do_not_hold_all_the_slots(sa):
    """清算が取り消される大口が試算の枠の数だけ居ても、次の回に小口へ順番が回る。黒字の人は前に残る。"""
    u, c = sa
    who = ["0x" + f"{i:02x}" * 20 for i in range(1, u.MAX_CANDIDATES + 2)]
    u.SEED_USERS = {"115": (), "145": tuple(who), "152": ()}
    c.acct = {("145", x): (939.3, 1010.0, 930.0 - n) for n, x in enumerate(who)}
    c.profit = lambda k, amt, route: amt * 3 // 100 if c.sims[-1][1] == who[-1] else "0x05357ce0"
    st = {}
    r = u.step(st)
    assert r["positive"] == 0 and [x["user"] for x in r["candidates"]] == who[:-1]
    r = u.step(st)
    assert r["positive"] == 1 and len(r["intents"]) == 1 and len(r["candidates"]) == u.MAX_CANDIDATES
    assert u.step(st)["candidates"][0]["user"] == who[-1]


def test_silo2_arb_failed_head_and_zero_gas_price(sa, monkeypatch):
    """12-29：見張りの後の高さの読み直しが落ちても、割れた人の依頼は出す。ガス単価 0 は、ガス代 0 の黒字と数えない。"""
    u, c = sa
    c.acct[("145", SA.A)] = SOON
    rpc, down, gas = c.rpc, [], []

    def nap(sec):
        c.now[0] += sec
        c.acct[("145", SA.A)] = OPEN
        down.append(1)

    def flaky(m, p, *a, **k):
        if m == "eth_blockNumber" and down:
            raise RuntimeError("timeout")
        return "0x0" if m == "eth_gasPrice" and gas else rpc(m, p, *a, **k)
    monkeypatch.setattr(u, "rpc", flaky)
    monkeypatch.setattr(u.time, "sleep", nap)
    r = u.step({})
    assert r["positive"] == 1 and len(r["intents"]) == 1
    down.clear()
    gas.append(1)
    r = u.step({})
    assert r["positive"] == 0 and "intents" not in r and r["fail_kind"]["price_unreliable"] == 1


# ---------- fb_liq_silo2_avax・sonic（同じ作り） ----------

class Silo2:
    """借金 1000 枚の BOB が 1 人。liq＝清算できる額（None＝読めない）。"""

    def __init__(self, u, monkeypatch):
        self.u, self.liq = u, 5 * 10 ** 8
        self.k = next(k for k, m in u.MARKETS.items() if m["routes"] and m["asset"] in u.CASH)
        self.key, m = self.k + ":" + BOB, u.MARKETS[self.k]
        w = lambda *v: b"".join(x.to_bytes(32, "big") for x in v)  # noqa: E731
        ans = {u.sel("maxRepay(address)"): lambda: w(1000 * 10 ** m["dd"]), u.sel("borrowerCollateralSilo(address)"): lambda: w(int(m["coll_silo"], 16)),
               u.sel("balanceOf(address)"): lambda: w(10 ** 24), u.sel("maxLiquidation(address)"): lambda: None if self.liq is None else w(0, self.liq, 0)}
        info = {"lt": .8, "fee": .05, "irm": "", "px": 1.0, "s1": 10 ** 18, "s0": 10 ** 18, "o1": 1, "o0": 1, "own_lt": .8, "total": 1.0, "rate": .05}
        self.st = {"fwd": 1, "chunk": 1, "back": 0}
        for n, v in {"SEED_USERS": {self.k: (BOB,)}, "multicall": lambda calls: [ans[d[:4]]() for _, d in calls], "markets": lambda now: {k: dict(info) for k in u.MARKETS},
                     "prices": lambda: {t: 1.0 for t in u.PRICE}, "scan": lambda *a: [], "simulate": lambda *a: (50 * 10 ** m["dd"], "NoProfit"), "gas_of": lambda *a: 1_000_000,
                     "rpc": lambda method, p, timeout=20: hex(10 ** 9) if method == "eth_gasPrice" else hex(1000)}.items():
            monkeypatch.setattr(u, n, v)
        self.now = clock(u, monkeypatch)


@pytest.fixture(params=("fb_liq_silo2_avax", "fb_liq_silo2_sonic"))
def s2(request, monkeypatch):
    u = load(request.param)
    return u, Silo2(u, monkeypatch)


def test_silo2_waiting_for_the_executor_does_not_use_up_requests(s2):
    """共有の契約の番地が無い間は、依頼の回数も時刻も進めない。番地が入った回に 1 件目を出し、上限はそこから数える。"""
    u, c = s2
    u.RUNNER_CTX = {"executors": {}}
    for i in range(u.RESEND_MAX + 2):
        r = u.step(c.st)
        assert r["positive"] == int(i == 0) and "intents" not in r and r["errors"] == 0, r
        c.now[0] += u.INTERVAL_SEC
    u.RUNNER_CTX, n = {"executors": {u.CHAIN: "0x" + "e7" * 20}}, 0
    for _ in range(u.RESEND_MAX + 5):
        n += len(u.step(c.st).get("intents", []))
        c.now[0] += u.INTERVAL_SEC
    assert n == u.RESEND_MAX


def test_silo2_zero_gas_price_is_not_a_free_ride(s2, monkeypatch):
    u, c = s2
    u.RUNNER_CTX = {"executors": {u.CHAIN: "0x" + "e7" * 20}}
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: "0x0" if m == "eth_gasPrice" else hex(1000))
    r = u.step(c.st)
    assert r["positive"] == 0 and "intents" not in r and r["fail_kind"] == {"price_unreliable": 1}


def test_silo2_unread_limit_keeps_the_open_record(s2):
    u, c = s2
    u.RUNNER_CTX = {"executors": {u.CHAIN: "0x" + "e7" * 20}}
    assert u.step(c.st)["positive"] == 1
    c.liq = None
    r = u.step(c.st)
    assert r["broken_now"] == 0 and c.key in c.st["open"]
    c.liq = 5 * 10 ** 8
    r = u.step(c.st)
    assert r["positive"] == 0 and "intents" not in r                     # 30 秒たっていないので、出し直しもしない
    c.liq = 0
    u.step(c.st)
    assert c.st["open"] == {}


def test_silo2_every_market_has_a_way_to_sell(s2, monkeypatch):
    """担保と借金が違う通貨の口座は、どの市場でも、ファイルにある池で試算まで進む（前は stS・sAVAX を借りる市場の道が空で no_route）。"""
    u, c = s2
    for k in u.MARKETS:
        seen = []
        monkeypatch.setattr(u, "simulate", lambda k, user, amt, same, route: (seen.append(route) or (1, "NoProfit")))
        best, why = u.best_for(k, BOB, 10 ** 21, False)
        assert best and seen, (k, why)


def test_silo2_stuck_borrowers_do_not_hold_all_the_slots(s2, monkeypatch):
    """清算が取り消される大口が試算の枠の数だけ居ても、次の回に小口へ順番が回る。黒字の人は前に残る。"""
    u, c = s2
    u.RUNNER_CTX = {"executors": {u.CHAIN: "0x" + "e7" * 20}}
    who = ["0x" + f"{i:02x}" * 20 for i in range(1, u.MAX_CANDIDATES + 2)]
    u.SEED_USERS, good = {c.k: tuple(who)}, u.simulate
    monkeypatch.setattr(u, "simulate", lambda k, user, *a: good(k, user, *a) if user == who[-1] else (None, "NotEnoughLiquidity"))
    r = u.step(c.st)
    assert r["positive"] == 0 and [x["user"] for x in r["candidates"]] == who[:-1]
    r = u.step(c.st)
    assert r["positive"] == 1 and len(r["intents"]) == 1 and len(r["candidates"]) == u.MAX_CANDIDATES
    assert u.step(c.st)["candidates"][0]["user"] == who[-1]


# ---------- fb_liq_silo3_xdc ----------

@pytest.fixture
def x3(monkeypatch):
    """BOB が割れたまま。gain＝試算の儲け（None＝試算が落ちる）。"""
    u = load("fb_liq_silo3_xdc")
    c = SimpleNamespace(head=u.SEEDED_TO + 100, logs=[], gain=None, now=clock(u, monkeypatch))

    def read(state, users):
        state["hf"][BOB] = .9
        return c.head, int(.0222e24), [{"user": BOB, "debt": 10 ** 8, "coll": 1, "limit": 9 * 10 ** 7, "hf": .9, "bad": True}] if BOB in users else []

    def best_size(p, pools, price, kinds):
        p["cap"] = 1
        if c.gain is None:
            kinds["sim_revert_protocol"] = 1
            return None, 6
        return {"profit": c.gain, "legs": [], "repay": 1}, 6

    def rpc(method, params, timeout=20):
        if method == "eth_getLogs":
            a, b = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
            return [x for x in c.logs if a <= int(x["blockNumber"], 16) <= b]
        return hex({"eth_estimateGas": 900_000, "eth_gasPrice": 10 ** 10}[method])
    for n, v in {"read": read, "best_size": best_size, "rpc": rpc, "load_pools": lambda *a: [], "run_data": lambda *a: b"\x01", "SEEDS": (BOB,), "RUNNER_CTX": {"executors": {"xdc": EVE}}}.items():
        monkeypatch.setattr(u, n, v, raising=False)
    return u, c


def silo3_log(u, kind, who, block):
    t = lambda a: "0x" + "0" * 24 + a[2:]  # noqa: E731
    return {"topics": [kind, t(EVE), t(EVE), t(who)], "blockNumber": hex(block), "transactionHash": "0xab"}


@pytest.mark.parametrize("gain", [None, 10 ** 22])
def test_silo3_scan_goes_on_while_someone_stays_insolvent(x3, gain):
    """割れたままの人が居続けても（試算が落ち続ける・依頼が続く）、新しい借り手と他人の清算のログは読む。"""
    u, c = x3
    c.gain, new = gain, "0x" + "c3" * 20
    st = {}
    r = u.step(st)
    assert r["liquidatable"] == 1 and bool(r.get("intents")) == bool(gain)
    c.logs = [silo3_log(u, u.T_BORROW, new, c.head)]
    for _ in range(10):
        c.now[0] += u.INTERVAL_SEC
        c.head += 11
        u.step(st)
    assert new in st["users"] and c.head - st["fwd"] < 60


def test_silo3_older_take_keeps_our_later_record(x3):
    """他人が一部だけ取った後に残りを試算できた：前の清算のログが後から届いても、残りの記録は消さず、2 回数えない。"""
    u, c = x3
    c.gain = 10 ** 22
    st = {"first_block": 1, "watched": [BOB], "episodes": {BOB: {"block": 500, "net_usd": 1.0}}, "asked": {BOB: [1, 3]}}
    u.judge(st, [(495, "0x1", EVE, BOB)], {"fail_kind": {}, "errors": 0})
    assert st["race_cum"]["lost_race"] == 1 and BOB in st["episodes"] and st["asked"] == {BOB: [1, 3]}


def test_silo3_price_change_is_kept_as_a_range(x3):
    """値段が変わったブロックは「新しい値段を初めて見た高さ」でしかない。前の値段を最後に見た高さも残す。"""
    u, _ = x3
    st = {}
    for head, px in ((100, 7), (110, 7), (140, 8), (150, 8), (151, 9)):
        u.note_price(st, head, px)
    assert st["prices"] == [[100, "7", None], [140, "8", 110], [151, "9", 150]]


def test_silo3_stuck_borrowers_do_not_hold_all_the_slots(x3, monkeypatch):
    """清算が取り消される大口が試算の枠の数だけ居ても、次の回に小口へ順番が回る。通信の失敗は「試した」に数えない。"""
    u, c = x3
    who, down = ["0x" + f"{i:02x}" * 20 for i in range(1, u.MAX_CANDIDATES + 2)], []

    def read(state, users):
        state["hf"].update({x: .9 for x in who})
        return c.head, int(.0222e24), [{"user": x, "debt": 10 ** 8 - n, "coll": 1, "limit": 9 * 10 ** 7, "hf": .9, "bad": True} for n, x in enumerate(who)]

    def best_size(p, pools, price, kinds):
        p["cap"] = 1
        if p["user"] in down:
            raise RuntimeError("timeout")
        return ({"profit": 10 ** 22, "legs": [], "repay": 1} if p["user"] == who[-1] else None), 6
    monkeypatch.setattr(u, "read", read)
    monkeypatch.setattr(u, "best_size", best_size)
    st, down[:] = {}, who[:1]
    r = u.step(st)
    assert r["positive"] == 0 and [x["user"] for x in r["candidates"]] == who[:-1]
    down.clear()
    r = u.step(st)
    assert r["positive"] == 1 and len(r["intents"]) == 1 and [x["user"] for x in r["candidates"]][:2] == [who[0], who[-1]]


def test_silo3_zero_gas_price_is_not_a_free_ride(x3, monkeypatch):
    u, c = x3
    c.gain, rpc = 10 ** 22, u.rpc
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: "0x0" if m == "eth_gasPrice" else rpc(m, p, timeout))
    r = u.step({})
    assert r["positive"] == 0 and "intents" not in r and r["fail_kind"]["price_unreliable"] == 1


# ---------- fb_liq_abra_wavax_avax ----------

AB = helper("test_fb_liq_abra_wavax_avax")
WAD = 10 ** 18


def test_abra_scan_goes_on_while_requests_continue(monkeypatch):
    """黒字の依頼が毎回出ても、新しい借り手と他人の清算のログを読む（上限の秒数まで後回しにするだけ）。"""
    u, new = AB.u, "0x" + "cd" * 20
    logs = [{"topics": [u.T_BORROW, "0x" + new[2:].rjust(64, "0"), "0x" + new[2:].rjust(64, "0")], "blockNumber": hex(100_500), "transactionHash": "0x2"}]
    AB.fake(monkeypatch, [WAD // 1000], logs=logs)
    now, st = clock(u, monkeypatch), {}
    r = u.step(st)
    assert r["intents"] and "fwd" not in st                              # 出た回はすぐ渡す
    for _ in range(getattr(u, "SCAN_MAX_SEC", 300) // u.INTERVAL_SEC + 1):
        now[0] += u.INTERVAL_SEC
        assert u.step(st)["intents"]
    assert new in st["users"] and st["fwd"] > 100_000


def test_abra_older_take_keeps_our_later_record():
    u = AB.u
    st = {"first_block": 1, "users": [BOB], "episodes": {BOB: {"block": 500, "net_usd": 1.0}}}
    u.judge(st, [(495, "0x1", BOB)], {"fail_kind": {}, "errors": 0})
    assert st["race_cum"]["lost_race"] == 1 and BOB in st["episodes"]
    u.judge(st, [(505, "0x2", BOB)], {"fail_kind": {}, "errors": 0})
    assert st["race_cum"]["won_race"] == 1 and st["episodes"] == {}


def test_abra_stuck_accounts_do_not_hold_all_the_slots(monkeypatch):
    """借金の大きい口座の試算が落ち続けても（担保が足りず全部は返せない人など）、小さい黒字の口座に順番が回る。"""
    u = AB.u
    who = ["0x" + f"{i:02x}" * 20 for i in range(1, u.MAX_CANDIDATES + 2)]
    AB.fake(monkeypatch, [WAD // 1000])
    monkeypatch.setattr(u, "SEEDS", tuple(who))
    monkeypatch.setattr(u, "multicall", lambda c, gas=None: [((2000 - d[-1]) * WAD if d[:4] == u.S_PART else WAD).to_bytes(32, "big") for _, d in c])
    real, seen = u.rpc, []

    def rpc(m, p, timeout=0):
        if m == "eth_call":
            seen.append("0x" + p[0]["data"][34:74])
            if seen[-1] != who[-1]:
                raise u.RpcError({"code": 3, "message": "execution reverted"})
        return real(m, p, timeout)
    monkeypatch.setattr(u, "rpc", rpc)
    now, st = clock(u, monkeypatch), {}
    assert u.step(st)["positive"] == 0 and seen == who[:-1]
    for i in range(3):
        now[0] += u.INTERVAL_SEC
        r = u.step(st)
        assert r["positive"] == int(i == 0) and r["intents"], (i, r)


def test_abra_interest_is_counted_to_the_block_time(monkeypatch):
    """利息は、値段と借金を読んだブロックの時刻まで数える。手元の時計が進んでいても（答えが遅れても）、借金を多く見ない。"""
    u = load("fb_liq_abra_wavax_avax")
    clock(u, monkeypatch, 5_000.0)
    w = lambda *v: b"".join(x.to_bytes(32, "big") for x in v)  # noqa: E731
    block = [w(1_100)]
    ans = {u.S_PEEK: w(1, WAD // 1000), u.S_TOTAL: w(1000 * WAD, 900 * WAD), u.S_ACCRUE: w(1_000, 0, 10 ** 12), u.S_TOTALS: w(3 * WAD, 2 * WAD)}
    monkeypatch.setattr(u, "multicall", lambda calls, gas=None: [ans.get(bytes(d[:4]), block[0]) for _, d in calls])
    assert u.market() == (WAD // 1000, 1000 * WAD + WAD // 10, 900 * WAD, (3 * WAD, 2 * WAD))         # 1 秒に 100 万分の 1 が 100 秒ぶん
    block[0] = None                                                      # 時刻だけ読めないときは、今までどおり時計で数える
    assert u.market()[1] == 1004 * WAD


# ---------- fb_liq_dlend_frax ----------

DL = helper("test_fb_liq_dlend_frax")


@pytest.fixture
def dl(monkeypatch):
    """→ (単位, 偽のチェーン)。借り手は DL.A が 1 人。"""
    u = load("fb_liq_dlend_frax")
    u.SEED_USERS, u.SEED_BLOCK, u.FIRST_BLOCK = (DL.A,), 100, 101
    c = DL.Chain(u)
    monkeypatch.setattr(u, "rpc", c.rpc)
    return u, c


def dlend_take(u, user, block, tx):
    d = encode(["uint256", "uint256", "address", "bool"], [3 * 10 ** 6, WAD, DL.B, False]).hex()
    return {"blockNumber": hex(block), "transactionHash": tx, "logIndex": "0x0", "topics": [u.T_LIQ, DL.topic(u.SFRXUSD), DL.topic(u.DUSD), DL.topic(user)], "data": "0x" + d}


def test_dlend_unread_account_keeps_the_record(dl, monkeypatch):
    """黒字 → 1 人だけ読めない → 黒字：依頼も黒字も 1 回だけ（読めない回は、記録に触る前に終わる）。"""
    u, c = dl
    c.acct[DL.A] = (150, 100, 0.99)
    st, real = {}, u.multicall
    assert u.step(st)["positive"] == 1
    monkeypatch.setattr(u, "multicall", lambda calls: [None if d.startswith("0xbf92857c") else b for (_a, d), b in zip(calls, real(calls))])
    assert "account_unread" in u.step(st)["last_error"] and DL.A in st["open"]
    monkeypatch.setattr(u, "multicall", real)
    r = u.step(st)
    assert r["positive"] == 0 and "intents" not in r and r["sim_positive_now"] == 1


def test_dlend_take_is_judged_by_what_we_saw_before_it(dl):
    """清算のログは 2 ブロック遅れで読む。その間に健全に戻ったのを先に見ても、取られる直前の様子で勝ち負けを決める。"""
    u, c = dl
    c.acct[DL.A] = (150, 100, 0.99)
    st = {}
    assert u.step(st)["positive"] == 1
    c.head, c.acct[DL.A] = 1015, (80, 50, 1.2)                            # 先頭のブロックで取られた
    c.logs = [dlend_take(u, DL.A, 1015, "0x1")]
    assert sum(u.step(st)["race_cum"].values()) == 0
    c.head = 1030
    assert u.step(st)["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0}


def test_dlend_take_found_late_is_judged_by_its_own_block(dl):
    """提供元が空を返し、読み直し（約 30 分後）で初めて見つかった清算。A は割れる直前まで見ていた → lost。B は、その時まだ知らない人 → unknown。"""
    u, c = dl
    c.acct[DL.A] = (150, 100, 1.0002)
    st = {}
    u.step(st)
    c.head, c.acct[DL.A] = 1030, (80, 50, 1.3)
    u.step(st)
    c.acct[DL.B] = (10, 5, 1.0003)                                        # B は後から借りて、今は線の近く
    st["users"].append(DL.B)
    c.head = 1045
    u.step(st)
    c.logs = [dlend_take(u, DL.A, 1010, "0x1"), dlend_take(u, DL.B, 1011, "0x2")]
    c.head = 1000 + 1000 + u.LOG_LAG
    r = u.step(st)
    assert r["race_cum"] == {"won_race": 0, "lost_race": 1, "unknown": 1} and [x["hf_before"] for x in r["last_takes"]] == [1.0002, None]


def test_dlend_late_log_does_not_ask_twice(dl):
    """前の機会の清算が今ごろ見つかっても、いま続いている機会の記録は消さない（同じ依頼と黒字を 2 回出さない）。"""
    u, c = dl
    st = {}
    u.step(st)
    c.head, c.acct[DL.A] = 1900, (150, 100, 0.99)
    assert u.step(st)["positive"] == 1
    c.logs, c.head = [dlend_take(u, DL.A, 1010, "0x1")], 2000 + u.LOG_LAG
    r = u.step(st)
    assert sum(r["race_cum"].values()) == 1 and r["positive"] == 0 and "intents" not in r
    c.logs, c.head = [dlend_take(u, DL.A, 2010, "0x2")], 2020             # いまの機会が取られた（一部だけ。まだ割れている）→ 次は新しい機会
    r = u.step(st)
    assert r["race_cum"]["won_race"] == 1 and r["positive"] == 1


def test_dlend_history_is_dropped_after_the_second_reading(dl):
    u, c = dl
    st = {}
    for i in range(60):                                                  # 線の近くを出たり入ったりしても、記録は増え続けない
        c.head, c.acct[DL.A] = 1000 + 15 * i, (150, 100, 1.0005 if i % 2 else 1.2)
        u.step(st)
    assert 0 < len(st["hist"][DL.A]) <= 20
    c.acct[DL.A] = (150, 100, 1.2)
    for _ in range(3):
        c.head += 1000
        u.step(st)
    assert st["hist"] == {}


def test_dlend_stuck_accounts_do_not_hold_all_the_slots(dl, monkeypatch):
    """売れない大口が枠の数だけ割れたままでも、小さい黒字の人に順番が回る。"""
    u, c = dl
    who = ["0x" + f"{i:02x}" * 20 for i in range(1, u.MAX_CANDIDATES + 2)]
    u.SEED_USERS = tuple(who)
    c.acct = {a: (150, 100 - i, 0.9) for i, a in enumerate(who)}
    monkeypatch.setattr(u, "simulate", lambda coll, user, amt, path=(0, 0): 10 ** 6 if user == who[-1] else 1)
    now, st, got = clock(u, monkeypatch), {}, []
    for _ in range(4):
        r = u.step(st)
        got.append(r["positive"])
        now[0] += u.INTERVAL_SEC
    assert got == [0, 1, 0, 0] and r["opportunities"] == u.MAX_CANDIDATES


# ---------- fb_liq_euler_base_c64f ----------

def adr(n):
    return "0x" + f"{n:040x}"


def topic(a):
    return "0x" + a[2:].rjust(64, "0")


@pytest.fixture
def eb(monkeypatch):
    """→ (単位, 偽の答え)。liq：口座 → (担保, 借金) か 取り消しの data。sim：試算の利益 か 例外。"""
    u = load("fb_liq_euler_base_c64f")
    f = SimpleNamespace(liq={}, sim=10 ** 7, asked=[], old=[], head=70_000_000, now=clock(u, monkeypatch))

    def multicall(calls):
        out = []
        for _v, d in calls:
            assert d[:4] == u.S_LIQUIDITY
            who = "0x" + d[16:36].hex()
            f.asked.append(who)
            x = f.liq[who]
            out.append((False, x) if isinstance(x, bytes) else (True, encode(["uint256", "uint256"], list(x))))
        return out

    def call(to, data, frm=None, override=None, gas=None):
        if isinstance(f.sim, Exception):
            raise f.sim
        return f.sim.to_bytes(32, "big")

    def rpc(m, p, timeout=20):
        if m == "eth_getLogs":
            f.old.append((int(p[0]["fromBlock"], 16), int(p[0]["toBlock"], 16)))
            return f.logs if len(f.old) == 1 else []
        return {"eth_blockNumber": hex(f.head), "eth_gasPrice": hex(10 ** 7)}[m]
    f.logs = []
    for k, v in (("multicall", multicall), ("call", call), ("rpc", rpc), ("shape_verdict", lambda s, n: "ok"), ("scan", lambda s, h, r, n: []),
                 ("eth_price", lambda s, n: 3000.0), ("gas_of", lambda d: (10 ** 6, "estimate")), ("routes_for", lambda s, c, d, n: [[]]),
                 ("pick_collateral", lambda s, a, v, n: ({"coll_vault": adr(9), "repay": 10 ** 9, "yield": 1, "debt": u.STABLES[0], "coll": u.WETH, "dec": 6}, ""))):
        monkeypatch.setattr(u, k, v)
    return u, f


def euler_state(u, who, **kw):
    return {"accounts": {a: [u.VAULT, 1] for a in who}, "active": {u.VAULT: 0}, "back": 62_853_630, "back_floor": 62_853_630, **kw}


def test_euler_base_unread_old_borrower_is_asked_again(eb):
    """さかのぼりで見つけた 2 人のうち 1 人だけ読めなかった → 区間は先へ進めても、その人は後で聞き直して入れる。借金が無いと答えた人は聞き直さない。"""
    u, f = eb
    f.logs = [{"address": u.EVC, "blockNumber": hex(62_850_000 + i), "data": "0x" + (1).to_bytes(32, "big").hex(), "topics": [u.T_CONTROLLER, topic(adr(i)), topic(adr(50 + i))]}
              for i in (1, 2, 3)]
    f.liq = {adr(1): (0, WAD), adr(2): u.sel("PriceOracle_TooStale(uint256,uint256)") + bytes(64), adr(3): u.sel("E_NoLiability()")}
    st = euler_state(u, ())
    u.scan_old(st, f.now[0])
    assert list(st["accounts"]) == [adr(1)] and st["old"]["at"] == f.old[-1][0]
    f.liq[adr(2)] = (0, WAD)
    for _ in range(15):
        f.now[0] += u.INTERVAL_SEC
        u.scan_old(st, f.now[0])
    assert list(st["accounts"]) == [adr(1), adr(2)] and st["active"][adr(52)] == 0 and st["old"]["found"] == 2
    assert f.asked == [adr(1), adr(2), adr(3), adr(2)]                      # 読めたら、もう聞かない


def test_euler_base_unread_list_has_an_end_and_survives_an_rpc_error(eb, monkeypatch):
    u, f = eb
    n = getattr(u, "OLD_AGAIN_MAX", 150) + 20
    f.logs = [{"address": u.EVC, "blockNumber": hex(62_850_000), "data": "0x" + (1).to_bytes(32, "big").hex(), "topics": [u.T_CONTROLLER, topic(adr(i)), topic(adr(5000))]} for i in range(1, n + 1)]
    f.liq = {adr(i): b"" for i in range(1, n + 1)}
    st = euler_state(u, ())
    u.scan_old(st, f.now[0])
    assert len(st["old_again"]) == u.OLD_AGAIN_MAX and st["old"]["unread"] == u.OLD_AGAIN_MAX
    good = u.multicall

    def boom(calls):
        raise RuntimeError("timed out")
    monkeypatch.setattr(u, "multicall", boom)
    f.now[0] += u.OLD_AGAIN_SEC
    u.scan_old(st, f.now[0])
    assert len(st["old_again"]) == u.OLD_AGAIN_MAX and "timed out" in st["old"]["err"]
    monkeypatch.setattr(u, "multicall", good)
    f.liq = {adr(i): (0, WAD) for i in range(1, n + 1)}
    st["old"]["at"] = u.OLD_FLOOR                                          # さかのぼりが終わった後も聞き直す
    f.now[0] += u.OLD_AGAIN_SEC
    u.scan_old(st, f.now[0])
    assert st["old_again"] == [] and len(st["accounts"]) == u.OLD_AGAIN_MAX


def test_euler_base_old_scan_goes_on_while_someone_stays_unhealthy(eb):
    """割れたまま試算できない人（休み中）が居続けても、さかのぼりは進む。依頼を出した回は後回しにするが、最大でも OLD_WAIT_SEC。"""
    u, f = eb
    f.liq = {BOB: (90, 100)}
    st = euler_state(u, (BOB,), skip={BOB: f.now[0] + 10 ** 6})
    r = u.step(st)
    assert r["unhealthy_accounts"] == 1 and r["fail_kind"] == {"no_opportunity": 1} and len(f.old) == u.OLD_CHUNKS
    st["skip"], n = {}, []
    for _ in range(10):
        f.now[0] += u.INTERVAL_SEC
        had = len(f.old)
        assert u.step(st)["intents"]
        n.append(len(f.old) > had)
    assert n[0] is False and any(n) and sum(n) <= 2


def test_euler_base_old_scan_starts_even_if_requests_never_stop(eb):
    """一度もさかのぼっていない状態で、最初の回から依頼が途切れなくても、さかのぼりは始まる。"""
    u, f = eb
    f.liq = {BOB: (90, 100)}
    st = euler_state(u, (BOB,))
    assert "old_t" not in st
    for _ in range(3):
        assert u.step(st)["intents"]
        f.now[0] += u.INTERVAL_SEC
    assert len(f.old) == u.OLD_CHUNKS


def test_euler_base_unread_account_keeps_the_open_record(eb):
    """黒字 → その人だけ読めない → 黒字：同じ機会を 2 回数えない。健全と読めたら終わり。"""
    u, f = eb
    f.liq = {BOB: (90, 100)}
    st = euler_state(u, (BOB,))
    assert u.step(st)["positive"] == 1
    got = []
    for x in (b"", (90, 100), (200, 100), (90, 100)):
        f.now[0] += u.INTERVAL_SEC
        f.liq[BOB] = x
        got.append(u.step(st)["positive"])
    assert got == [0, 0, 0, 1]


def test_euler_base_rpc_failure_does_not_rest_for_30_minutes(eb, monkeypatch):
    """試算の通信が落ちた・ETH の値段が取れなかっただけの回は、30 分の休みを付けない。取り消しで落ちた人は今までどおり休む。"""
    u, f = eb
    f.liq = {BOB: (90, 100)}
    st = euler_state(u, (BOB,))
    f.sim = RuntimeError("timed out")
    r = u.step(st)
    assert r["fail_kind"] == {"rpc_denied": 1} and st["skip"] == {}
    price = u.eth_price
    monkeypatch.setattr(u, "eth_price", lambda s, n: 0.0)
    assert u.step(st)["fail_kind"] == {"price_unreliable": 1} and st["skip"] == {}
    monkeypatch.setattr(u, "eth_price", price)
    f.sim = u.RpcError({"code": 3, "message": "execution reverted"})
    assert u.step(st)["positive"] == 0 and list(st["skip"]) == [BOB]
    st["skip"], f.sim = {}, 10 ** 7
    assert u.step(st)["positive"] == 1


# ---------- fb_liq_euler_monad ----------

EM = helper("test_fb_liq_euler_monad")


@pytest.fixture
def em(monkeypatch):
    """→ (単位, 偽のチェーン)。empty に入れた金庫は借金の合計が 0、dead に入れた人は健全度が読めない。"""
    u, c = EM.u, EM.chain(monkeypatch)
    real, c.empty, c.dead = c.one, set(), set()

    def one(to, data):
        if to.lower() in c.empty and bytes(data[:4]) == u.S_BORROWS:
            return True, bytes(32)
        if bytes(data[:4]) == u.S_LIQUIDITY and "0x" + bytes(data[16:36]).hex() in c.dead:
            return False, b""
        return real(to, data)
    c.one = one
    return u, c


def test_euler_monad_last_liquidation_of_a_vault_is_counted(em):
    """最後の借金が清算されて借金 0 になった金庫は「借金のある金庫」から外れる。その清算のログは、外れた後でも見比べる。"""
    u, c = em
    c.logs, st = [EM.ctrl_log(EM.CAROL, EM.V_USD, c.head - 20), EM.ctrl_log(EM.BOB, EM.V_USD, c.head - 19)], {}
    assert u.step(st)["open_now"] == 1
    c.head += 100
    c.logs += [EM.liq_log(EM.V_USD, EM.LIQ, EM.CAROL, c.head - 5, tx="0x01"), EM.liq_log(EM.V_USD, EM.LIQ, EM.BOB, c.head - 4, tx="0x02"),
               EM.liq_log(adr(0x999), EM.LIQ, EM.BOB, c.head - 3, tx="0x03")]         # 工場に無い金庫の印は数えない
    c.empty.add(EM.V_USD)
    st["debt_vaults"]["t"] = 0                                             # ちょうど金庫の一覧を読み直す回
    r = u.step(st)
    assert r["debt_vault_count"] == 1 and r["race"] == {"won_race": 1, "lost_race": 1, "unknown": 0}


def test_euler_monad_vault_list_of_the_old_version_is_read_again(em):
    u, c = em
    st = {}
    u.step(st)
    st["debt_vaults"].pop("all", None)                                    # 前の版の記録には工場の全部の一覧が無い
    n = c.calls.count("eth_call")
    u.step(st)
    assert sorted(st["debt_vaults"]["all"]) == sorted([EM.V_USD, EM.V_AUSD, EM.V_EMPTY])
    assert c.calls.count("eth_call") > n


def test_euler_monad_only_dollar_vaults_are_added_as_dollars(em):
    """値打ちの単位がドルでない金庫の借金は、ドルの合計に混ぜず、単位ごとに出す。"""
    u, c = em
    c.logs = [EM.ctrl_log(EM.BOB, EM.V_USD, c.head - 50), EM.ctrl_log(EM.DAVE, EM.V_AUSD, c.head - 40)]
    r = u.step({})
    assert r["debt_usd_seen"] == 100.0 and r["debt_other_seen"] == {EM.AUSD: 100.0} and r["borrowers"] == 2
    assert r["near_count"] == 1 and r["near_debt_usd"] == 0.0               # 近いのは AUSD の人
    assert [(n["user"], n["debt_usd"], n.get("debt"), n.get("unit")) for n in r["nearest"]] == [(EM.DAVE, None, 100.0, EM.AUSD), (EM.BOB, 100.0, None, None)]


def test_euler_monad_unread_account_keeps_the_open_record(em):
    u, c = em
    c.logs, st, got = [EM.ctrl_log(EM.CAROL, EM.V_USD, c.head - 20)], {}, []
    for dead in (0, 1, 0):
        c.dead = {EM.CAROL} if dead else set()
        got.append(u.step(st)["opportunities"])
        c.head += 100
    assert got == [1, 0, 0]


def test_euler_monad_stuck_accounts_do_not_hold_all_the_slots(em):
    """割れているのに清算できない大口（待ち時間の中・焦げ付き）が枠の数だけ居ても、小さい人に順番が回る。"""
    u, c = em
    who = [adr(0x5000 + i) for i in range(u.MAX_CANDIDATES + 1)]
    c.logs = [EM.ctrl_log(a, EM.V_USD, c.head - 20) for a in who]
    c.liq = {a: (EM.V_USD, 90 * WAD, (200 - i) * WAD) for i, a in enumerate(who)}
    c.check, st, got = {who[-1]: (1, 1)}, {}, []
    for _ in range(3):
        r = u.step(st)
        got.append((r["opportunities"], r["open_now"]))
        c.head += 100
    assert got == [(0, 0), (1, 1), (0, 1)]


# ---------- fb_liq_euler_multi ----------

@pytest.fixture
def mu(monkeypatch):
    """bsc と linea だけの単位。ログと借り手の読みは空で、値段は読めている。"""
    u = load("fb_liq_euler_multi")
    monkeypatch.setattr(u, "CHAINS", {c: u.CHAINS[c] for c in ("bsc", "linea")})
    monkeypatch.setattr(u, "prices", lambda now, state: {"ethereum": 3000.0, "binancecoin": 800.0})
    monkeypatch.setattr(u, "rpc", lambda *a, **k: hex(1000))
    monkeypatch.setattr(u, "scan", lambda *a: None)
    monkeypatch.setattr(u, "read", lambda *a: [])
    return u


def multi_row(user, usd=100.0, hf=0.98):
    return {"user": user, "vault": adr(9), "hf": hf, "usd": usd}


def slow_linea(u, monkeypatch, intents):
    """linea の中継は gate が開くまで返事をしない（最長 4 秒）。intents のチェーンは、割れた人が居て毎回依頼を出す。→ gate"""
    gate = threading.Event()

    def rpc(chain, *a, **k):
        if chain == "linea":
            gate.wait(4)
        return hex(1000)

    def evaluate(chain, st, res, p, now, px):
        res.setdefault("intents", []).append({"chain": chain})
        res["positive"] += 1
        return True
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "read", lambda chain, *a: [multi_row(BOB)] if chain in intents else [])
    monkeypatch.setattr(u, "evaluate", evaluate)
    return gate


def step_until_linea(u, st):
    """linea の結果が届くまで回す → 届いた回の結果"""
    for _ in range(100):
        r = u.step(st)
        if "linea" in r["heads"]:
            return r
        time.sleep(0.02)
    raise AssertionError("linea の結果が届かない")


def test_euler_multi_slow_chain_does_not_hold_requests(mu, monkeypatch):
    """1 つのチェーンが返事をしない間も、ほかのチェーンの依頼はすぐ返る。遅い分は裏で続き、届いた回に 1 度だけ数える。"""
    u, st = mu, {}
    gate = slow_linea(u, monkeypatch, ("bsc", "linea"))
    t0 = time.time()
    r = u.step(st)
    assert time.time() - t0 < 3 and r["intents"] == [{"chain": "bsc"}] and list(r["heads"]) == ["bsc"]
    assert "n" not in st["chains"]["linea"] and json.dumps(st)            # 途中の状態は保存しない
    gate.set()
    r = step_until_linea(u, st)
    assert [i["chain"] for i in r["intents"]].count("linea") == 1 and st["chains"]["linea"]["n"] == 1


def test_euler_multi_slow_chain_without_requests_does_not_slow_the_others(mu, monkeypatch):
    """依頼が無くても、遅いチェーンを待つのは WAIT_SEC まで。続けて遅い間は、もう待たない。"""
    u, st, took = mu, {}, []
    monkeypatch.setattr(u, "WAIT_SEC", 0.5, raising=False)
    gate = slow_linea(u, monkeypatch, ())
    for _ in range(4):
        t0 = time.time()
        assert list(u.step(st)["heads"]) == ["bsc"]
        took.append(time.time() - t0)
    assert took[0] < 2 and max(took[1:]) < took[0]
    gate.set()
    assert step_until_linea(u, st)["errors"] == 0


def test_euler_multi_late_result_is_dropped_when_the_state_went_on_elsewhere(mu, monkeypatch):
    """遅れた結果が届く前に、別の runner がそのチェーンを先へ進めていたら、古い状態で上書きしない。古い依頼も出さない。"""
    u, st = mu, {}
    monkeypatch.setattr(u, "WAIT_SEC", 0.2, raising=False)
    gate = slow_linea(u, monkeypatch, ("linea",))
    u.step(st)
    st["chains"]["linea"] = {"acc": {}, "run_t": 5.0, "fwd": 777, "full_t": time.time()}
    late = u.LATE["linea"][2]
    gate.set()
    late.result(5)
    r = u.step(st)
    assert st["chains"]["linea"]["fwd"] == 777 and r["positive"] == 1 and len(r["intents"]) == 1      # この回に動かした分だけ
    gate.clear()
    u.step(st)
    late = u.LATE["linea"][2]
    gate.set()
    late.result(5)
    monkeypatch.setattr(u, "LATE_MAX_SEC", -1)                           # どの結果も古すぎることにする
    r = u.step(st)
    assert r["positive"] == 2 and r["intents"] == []                       # 遅れた分とこの回の分。数えるが、依頼は出さない


def multi_logs(u, new, user, blocks):
    """新しい金庫 new で user が借り（blocks[0]）、清算され（blocks[1]）、借りるのをやめた（blocks[2]）ログ。"""
    evc, who, v = u.CHAINS["bsc"]["evc"], topic(user), topic(new)
    row = lambda a, t, d, b, i: {"address": a, "topics": t, "data": "0x" + d.hex(), "blockNumber": hex(b), "logIndex": hex(i), "transactionHash": "0x%x" % b}  # noqa: E731
    return [row(evc, [u.T_CTRL, who, v], encode(["bool"], [True]), blocks[0], 0),
            row(new, [u.T_LIQ, topic(EVE), who], encode(["address", "uint256", "uint256"], [adr(8), 50, 60]), blocks[1], 1),
            row(evc, [u.T_CTRL, who, v], encode(["bool"], [False]), blocks[2], 2)]


@pytest.mark.parametrize("dead", [False, True])
def test_euler_multi_liquidation_of_a_vault_found_in_the_same_range_is_counted(monkeypatch, dead):
    """借りたログで初めて知った金庫の、同じ区間の清算も読む。読み直しが失敗したら、その区間は次の回にもう一度読む。"""
    u, new = load("fb_liq_euler_multi"), adr(0x7777)
    logs, asked = multi_logs(u, new, BOB, (900, 910, 910)), []

    def rpc(chain, method, params, timeout=20):
        q = params[0]
        asked.append(q["address"])
        if dead and new in q["address"]:
            raise u.requests.exceptions.ReadTimeout("timed out")
        return [x for x in logs if x["address"] in q["address"] and x["topics"][0] in q["topics"][0]
                and int(q["fromBlock"], 16) <= int(x["blockNumber"], 16) <= int(q["toBlock"], 16)]
    monkeypatch.setattr(u, "rpc", rpc)
    st, res = {"acc": {}, "fwd": 800}, {"fail_kind": {}, "errors": 0}
    u.scan("bsc", st, res, 1000)
    if dead:
        assert st["fwd"] == 800 and "race" not in st and st["acc"] == {} and res["errors"] == 1
    else:
        assert st["race"] == {"won_race": 0, "lost_race": 1, "unknown": 0} and st["takes"][0]["block"] == 910
        assert st["fwd"] == 996 and st["acc"] == {} and len(asked) == 2 and asked[1] == [new]


def test_euler_multi_older_take_keeps_our_later_record():
    u = load("fb_liq_euler_multi")
    st, res = {"acc": {BOB: adr(9)}, "episodes": {BOB: {"t": 0, "block": 110}}}, {"fail_kind": {}, "errors": 0}
    log = lambda b: {"blockNumber": hex(b), "transactionHash": "0x1", "address": adr(9)}  # noqa: E731
    u.judge("bsc", st, res, log(100), EVE, BOB, 1)                       # 記録より前の清算（ログは 2 分おきに遅れて読む）
    assert st["race"]["lost_race"] == 1 and st["episodes"][BOB]["block"] == 110
    u.judge("bsc", st, res, log(120), EVE, BOB, 1)
    assert st["race"]["won_race"] == 1 and st["episodes"] == {}


def test_euler_multi_rpc_failure_does_not_rest_for_30_minutes(mu, monkeypatch):
    """試算の通信の失敗は「利益が出ない」ではない。次の回にまた試す。"""
    u, st, tried = mu, {}, []
    answers = [u.requests.exceptions.ReadTimeout("timed out"), None, False, False]

    def evaluate(chain, st, res, p, now, px):
        tried.append(now)
        a = answers[len(tried) - 1]
        if isinstance(a, Exception):
            raise a
        return a
    monkeypatch.setattr(u, "read", lambda *a: [multi_row(BOB, hf=0.9)])
    monkeypatch.setattr(u, "evaluate", evaluate)
    for t in (100, 200, 300, 400):
        u.one_chain("bsc", st, t, {})
    assert tried == [100, 200, 300] and st["wait"] == {BOB: 300 + u.BACKOFF_SEC}


@pytest.mark.parametrize("gas,px,ok", [(10 ** 9, {"binancecoin": 800.0}, True), (0, {"binancecoin": 800.0}, None), (10 ** 9, {}, None)])
def test_euler_multi_no_request_without_the_gas_cost(monkeypatch, gas, px, ok):
    """ガス単価が 0・ガスの通貨の値段が無い時は、依頼も黒字も出さず、休みの印（False）も返さない。"""
    u = load("fb_liq_euler_multi")
    usdt, vault = "0x55d398326f99059ff775485246999027b3197955", next(iter(u.SEEDS["bsc"]))
    u.RUNNER_CTX = {"executors": {"bsc": adr(0xE0)}}
    monkeypatch.setattr(u, "rpc", lambda c, m, p, timeout=0: hex(gas) if m == "eth_gasPrice" else hex(10 ** 6))
    monkeypatch.setattr(u, "quotes", lambda *a: ([{"user": BOB, "vault": vault, "coll": adr(2), "casset": adr(3), "debt": usdt, "repay": 10 ** 20}], None))
    monkeypatch.setattr(u, "best_form", lambda *a: ({"form": {"how": "loan", "route": [], "lender": None, "out": []}, "repay": 10 ** 20, "profit": 5 * WAD, "cash": usdt, "usd": 5.0}, {}))
    monkeypatch.setattr(u, "run_data", lambda *a, **k: b"")
    res = {"candidates": [], "opportunities": 0, "positive": 0, "sim_positive_step": 0, "est_net_usd": 0.0, "fail_kind": {}, "errors": 0, "heads": {"bsc": 1000}}
    got = u.evaluate("bsc", {}, res, {"user": BOB, "vault": vault, "hf": 0.95, "usd": 100.0}, 0, px)
    assert got is ok and len(res.get("intents", [])) == res["positive"] == (1 if ok else 0)
    assert res["fail_kind"] == ({} if ok else {"price_unreliable": 1})


def test_euler_multi_failed_simulation_calls_are_not_a_verdict(monkeypatch):
    """形の試算が通信で落ちた時は、割れた人を「利益なし」で休ませない（False でなく None）。"""
    u = load("fb_liq_euler_multi")
    monkeypatch.setattr(u, "quotes", lambda *a: ([{"casset": adr(3), "debt": adr(4), "repay": 64}], None))
    res = {"candidates": [], "opportunities": 0, "fail_kind": {}, "errors": 0}
    for kinds, want in (({"rpc_denied": 1, "sim_revert_protocol": 9}, None), ({"sim_revert_protocol": 9}, False)):
        monkeypatch.setattr(u, "best_form", lambda *a: (None, dict(kinds)))
        assert u.evaluate("bsc", {}, res, multi_row(BOB), 0, {}) is want


def test_euler_multi_simulation_stops_while_the_relay_is_down(monkeypatch):
    """通信が落ちている間は、残りの形と大きさを試し続けない。取り消しは今までどおり全部試す。"""
    u, asked = load("fb_liq_euler_multi"), []
    monkeypatch.setattr(u, "forms", lambda *a: [{"how": "loan", "route": [i], "lender": None, "out": []} for i in range(4)])
    for why, want in (("rpc_denied", 3), ("sim_revert_protocol", 4 * len(u.SIZES))):
        asked.clear()
        monkeypatch.setattr(u, "simulate", lambda *a: asked.append(1) or (None, why))
        assert u.best_form("bsc", {}, {"repay": 10 ** 20}, 0, {}) == (None, {why: want}) and len(asked) == want


def test_euler_multi_stuck_accounts_do_not_hold_all_the_slots(mu, monkeypatch):
    """割れたばかり（健全度 0.97 以上）で取れない大口が枠の数だけ居ても、小さい人に順番が回る。取れる人は毎回試す。"""
    u, st, tried = mu, {}, []
    who = [adr(0x6000 + i) for i in range(u.MAX_CAND + 1)]

    def evaluate(chain, st, res, p, now, px):
        tried.append(who.index(p["user"]))
        return p["user"] == who[-1]
    monkeypatch.setattr(u, "read", lambda *a: [multi_row(a, usd=1000.0 - i) for i, a in enumerate(who)])
    monkeypatch.setattr(u, "evaluate", evaluate)
    for t in (100, 200, 300):
        u.one_chain("bsc", st, t, {})
    assert tried[:3] == [0, 1, 2] and tried[3] == 3 and tried[6] == 3 and len(tried) == 9


def test_euler_multi_unread_account_stays_on_the_watch_list(monkeypatch):
    """全員を読む回に健全度が読めなかった人（古い値段など）は、毎回見る人から外さない。借金 0 と読めた人は外す。"""
    u = load("fb_liq_euler_multi")
    good, unit = encode(["uint256", "uint256"], [101 * WAD, 100 * WAD]), "0x" + hex(840)[2:].rjust(40, "0")
    say = {BOB: good, EVE: good}
    st = {"acc": {BOB: adr(9), EVE: adr(9)}}
    monkeypatch.setattr(u, "vault_info", lambda *a: {adr(9): [adr(1), unit, 0]})
    monkeypatch.setattr(u, "multi", lambda chain, calls: [say["0x" + bytes(d[16:36]).hex()] for _, d in calls])
    u.read("bsc", st, 0, {}, True)
    assert sorted(st["hot"]) == sorted([BOB, EVE])
    say.update({BOB: b"", EVE: bytes(64)})
    u.read("bsc", st, 0, {}, True)
    assert st["hot"] == [BOB]


# ---------- fb_liq_rmm_gnosis ----------

def rmm_take(u, user, debt, block):
    d = encode(["uint256", "uint256", "address", "bool"], [5 * u.DEBTS[debt][2], 1, u.HELPER, False])
    return {"topics": [u.T_LIQ, topic(adr(1)), topic(debt), topic(user)], "data": "0x" + d.hex(), "blockNumber": hex(block), "transactionHash": "0x1"}


def test_rmm_race_needs_the_same_borrower_and_currency_while_it_was_open(monkeypatch):
    """BOB の WXDAI の依頼（ブロック 1000）の後に、だれが・いつ・どの通貨で清算されたか。"""
    u = load("fb_liq_rmm_gnosis")
    end = 1000 + 2 * u.RESEND_BLOCKS
    for user, debt, block, want in ((BOB, u.WXDAI, 1001, "won_race"), (BOB, u.WXDAI, end, "won_race"), (EVE, u.WXDAI, 1001, "unknown"), (BOB, u.USDC, 1001, "unknown"),
                                    (BOB, u.WXDAI, end + 1, "lost_race"), (EVE, u.WXDAI, end + 1, "lost_race"), (BOB, u.WXDAI, 1000, "lost_race"), (BOB, u.WXDAI, 500, "unknown")):
        monkeypatch.setattr(u, "rpc", lambda m, p, t=0: [rmm_take(u, user, debt, block)])
        st = {"first_block": 500, "fwd": 500, "episodes": [{"block": 1000, "user": BOB, "debt": u.WXDAI, "net_usd": 5.0, "bound": 6.0}]}
        u.study(st, {"fail_kind": {}, "errors": 0}, 2000)
        assert st["takes"][0]["race"] == want, (user, debt, block)
    st["episodes"][0].pop("debt")                                         # 前の版の記録には通貨が無い
    monkeypatch.setattr(u, "rpc", lambda m, p, t=0: [rmm_take(u, BOB, u.USDC, 1001)])
    u.study({**st, "fwd": 500}, {"fail_kind": {}, "errors": 0}, 2000)
    assert st["race_cum"]["won_race"] == 1


@pytest.fixture
def rmm(monkeypatch):
    """→ (単位, 偽の答え, 状態)。bad に入れた借り手の試算は取り消し。案は plans の順に見込みが多い。"""
    u = load("fb_liq_rmm_gnosis")
    f = SimpleNamespace(head=1000, plans=[BOB], bad=set(), tried=[])

    def simulate(job, gas_price, block="latest"):
        f.tried.append(job)
        if job in f.bad:
            raise u.RpcError({"message": "execution reverted", "data": "0x12345678"})
        return {"user": job, "profit_raw": 10 ** 18, "cost_raw": 10 ** 16, "net_usd": 1.0}
    for k, v in (("rpc", lambda m, p, t=0: hex(f.head) if m == "eth_blockNumber" else hex(2 * 10 ** 9)), ("reserves", lambda s: {adr(1): (100.0, 10.0, 50.0, adr(2))}),
                 ("offers_now", lambda ids: {u.WXDAI: [], u.USDC: []}), ("multi", lambda calls, *a: [encode(["uint256"], [10 ** 8])] * len(calls)),
                 ("best_plan", lambda *a: {"gain": 10.0}), ("plans_for", lambda *a: [(10.0 - i, u.WXDAI, who, {}) for i, who in enumerate(f.plans)]),
                 ("job_of", lambda plan, d, user, *a: user), ("simulate", simulate), ("take_data", lambda *a: b""), ("study", lambda *a: None)):
        monkeypatch.setattr(u, k, v)
    now = time.time()
    return u, f, {"setup_t": now, "offer_t": now, "acc_t": now, "offers": [], "unhealthy": []}


def test_rmm_open_opportunity_does_not_grow_the_state(rmm):
    """開いたままの機会の記録（約 5 分に 1 件）は 40 件まで。借金の通貨も残す。"""
    u, f, st = rmm
    for _ in range(50):
        assert u.step(st)["errors"] == 0
        f.head += u.RESEND_BLOCKS
    assert len(st["episodes"]) == 40 and st["episodes"][-1] == {"block": f.head - u.RESEND_BLOCKS, "user": BOB, "debt": u.WXDAI, "net_usd": 1.0, "bound": 10.0}


def test_rmm_failing_plans_do_not_hold_all_the_slots(rmm, monkeypatch):
    """取り消され続ける案が枠の数だけ上に居ても、次の案に順番が回る。通った案は毎回試す。"""
    u, f, st = rmm
    f.plans = [adr(0x8000 + i) for i in range(u.TRY_USERS + 1)]
    f.bad = set(f.plans[:-1])
    assert "intents" not in u.step(st) and f.tried == f.plans[:-1]
    r = u.step(st)
    assert len(r["intents"]) == 1 and r["candidate"]["user"] == f.plans[-1]
    f.tried.clear()
    u.step(st)
    assert f.tried == [f.plans[-1]]
    f.tried.clear()
    monkeypatch.setattr(u, "TRY_AGAIN_SEC", 0)                            # 5 分たてば、見込みの多い順に戻る
    u.step(st)
    assert f.tried == f.plans[:-1]


def test_rmm_unread_offer_number_is_asked_again(monkeypatch):
    """新しい注文の一部が読めなかった回に、いちばん大きい番号まで読んだことにしない。続けて読めない番号（消えた注文）は 5 回で終わり。"""
    u, asked = load("fb_liq_rmm_gnosis"), []
    row = lambda a: encode(["address"] * 4 + ["uint256"] * 2, [a, u.USDC, EVE, adr(0), 120_000, 10 ** 20])  # noqa: E731
    say = {101: row(u.A_XDAI), 102: b"", 103: b"", 104: bytes(192), 105: row(adr(7))}

    def multi(calls, *a):
        ids = [int.from_bytes(d[4:36], "big") for _, d in calls]
        asked.append(ids)
        return [say.get(i, b"") for i in ids]
    monkeypatch.setattr(u, "multi", multi)
    st, res = {"offer_top": 100, "offers": []}, {}
    u.more_offers(st, res, 0)
    assert st["offers"] == [101] and st["offer_top"] == res["offer_top"] == 105
    say[102] = row(u.A_USDC)
    u.more_offers(st, res, 0)
    assert st["offers"] == [101, 102] and st["offer_top"] == 105 and asked[1][:3] == [102, 103, 106]
    for _ in range(5):
        u.more_offers(st, res, 0)
    assert sum(103 in ids for ids in asked) == 5 and st["offer_top"] == 105 and not any(104 in ids for ids in asked[1:])
