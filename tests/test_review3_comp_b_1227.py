"""12-27：外部レビュー（組 comp_b の 9 単位）の指摘のうち、確かめて本物だったものの直しのテスト。ネットワークなし（rpc は偽物）。
偽のチェーンは、その単位の前からのテスト（tests/test_fb_liq_*.py）のものを読み込んで使う。"""
import importlib.util
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
E18 = 10 ** 18


def _mod(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def unit(name):
    return _mod(ROOT / "bots" / name / "unit.py", name + "_r3cb")


def fakes(name):
    """前からのテストのファイル（偽のチェーンだけ借りる）。"""
    return _mod(ROOT / "tests" / (name + ".py"), name + "_r3cb_t")


def A(n):
    return "0x%040x" % n


def new_res():
    return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}


# ---------- 164 fb_liq_amply_zkcro ----------

@pytest.fixture
def amply():
    return unit("fb_liq_amply_zkcro"), fakes("test_fb_liq_amply_zkcro")


def test_amply_log_outage_is_not_a_complete_view(amply):
    """借り手を全部読めて過去の再現も済んでいても、新しい借入のログを読めていない回は「無い」と言わない（前は ok）。"""
    u, t = amply
    c, st = t.start(u, {t.BAD: {"c": 100, "d": 50, "hf": 1.5}})
    assert u.step(st)["view"] == "ok"
    good = c.rpc

    def no_logs(m, p, timeout=0):
        if m == "eth_getLogs":
            raise u.RpcError("connection reset")
        return good(m, p)
    u.rpc, c.head = no_logs, c.head + 50
    r = u.step(st)
    assert (r["unread"], r["bad_reads"], r["fail_kind"].get("rpc_denied")) == (0, 0, 1) and r["view"] == "incomplete"
    u.rpc = good
    assert u.step(st)["view"] == "ok"                                    # 追いついたら戻る
    c.head += u.LOG_CHUNK * u.LOG_CHUNKS + 10                            # 失敗は無くても、まだ途中までしか読んでいない回
    assert u.step(st)["view"] == "incomplete" and u.step(st)["view"] == "ok"


def test_amply_liquidation_only_check_is_an_estimate(amply):
    """確かめたのは清算の 1 手だけ（売る所・借りる所は計算）→ 見積もりの黒字には数え、全部の手順を確かめた数には入れない。"""
    u, t = amply
    _, st = t.start(u, t.bad_user(u))
    r = u.step(st)
    assert r["positive"] == 1 and r["est_net_usd"] > 0 and r["candidates"][0]["liquidation_call"] is True
    assert r["sim_positive_step"] == 0 and r["fail_kind"] == {"model_only": 1}


def test_amply_zero_gas_price_is_not_a_profit(amply):
    u, t = amply
    c, st = t.start(u, t.bad_user(u))
    good, gas = c.rpc, ["0x0"]
    u.rpc = lambda m, p, timeout=0: gas[0] if m == "eth_gasPrice" else good(m, p)
    r = u.step(st)
    assert r["positive"] == 0 and r["est_net_usd"] == 0 and r["fail_kind"] == {"price_unreliable": 1} and not st["episodes"]
    gas[0] = hex(1250 * 10 ** 9)
    assert u.step(st)["positive"] == 1                                   # 次の回に読めれば数える


# ---------- 165 fb_liq_bastion_aurora ----------

@pytest.fixture
def bastion(monkeypatch):
    u, t = unit("fb_liq_bastion_aurora"), fakes("test_fb_liq_bastion_aurora")
    c = t.Chain(u)
    c.pos[t.BIG] = {"WBTC": (0.16, 0), "USDT": (0, 4866.0)}
    monkeypatch.setattr(u, "rpc", c.rpc)
    monkeypatch.setattr(u.time, "sleep", lambda s: None)
    return u, t, c


def test_bastion_both_views_are_read_at_the_same_block(bastion, monkeypatch):
    """更新ありの読みと更新なしの読みの間に借り手が返済しても、その差を hidden_open（値段の更新で割れる人）に数えない。"""
    u, t, c = bastion
    before = {t.BIG: {"WBTC": (0.16, 0), "USDT": (0, 6000.0)}}           # 保存された値段でも割れている（5,760 ＜ 6,000）
    after = {t.BIG: {"WBTC": (0.16, 0), "USDT": (0, 4000.0)}}            # 1 回目の読みの後のブロックで返済
    asked = []

    def rpc(method, params, timeout=20):
        if method == "eth_call":
            asked.append(params[1])
            c.pos = after if params[1] == "latest" and len(asked) > 1 else before
        return c.rpc(method, params, timeout)
    monkeypatch.setattr(u, "rpc", rpc)
    r = u.step({})
    assert r["unhealthy_accounts"] == 1 and r["hidden_open"] == 0
    assert asked[0] == asked[1] == hex(c.head) and "pin_lost" not in r


def test_bastion_reads_the_latest_when_no_node_has_the_block(bastion, monkeypatch):
    """回の先頭のブロックを持つノードに当たらない回も、前と同じく最新で読んで回を続ける（同じブロックに揃える直しで、回を落とさない）。"""
    u, t, c = bastion
    asked = []

    def rpc(method, params, timeout=20):
        if method == "eth_call":
            asked.append(params[1])
            if params[1] != "latest":
                raise u.RpcError("header not found")
        return c.rpc(method, params, timeout)
    monkeypatch.setattr(u, "rpc", rpc)
    r = u.step({})
    assert r["errors"] == 0 and r["pin_lost"] == 1 and r["nearest"][0]["user"] == t.BIG and r["price_gap_pct"]
    assert asked[:3] == [hex(c.head), "latest", "latest"]                 # 断られたら、その回の 2 つ目の読みは初めから最新


def test_bastion_unread_market_debt_leaves_the_ratio_blank(bastion, monkeypatch):
    """市場の借金が 1 つでも読めない回は、合計も率も出さない（前は 0 と数えて分母が縮み、率が高く出た）。"""
    u, t, c = bastion
    c.pos[t.SAME] = {"USDC": (668.0, 54.5)}
    real = c.sub
    bad = u.CTOKENS[3]                                                   # USDT の市場
    monkeypatch.setattr(c, "sub", lambda to, data, upd: (False, b"") if to == bad and "0x" + data[:4].hex() == u.S_BORROWS else real(to, data, upd))
    r = u.step({})
    assert r["covered_pct"] is None and r["debt_total_usd"] is None and r["debt_known_usd"] == pytest.approx(4920.5)
    monkeypatch.setattr(c, "sub", real)
    assert u.step({})["covered_pct"] == 100.0


def test_bastion_quotes_are_an_estimate_and_counted_once(bastion):
    """純益は売り場の見積もり。全手順を確かめた数には入れず、割れたままの同じ機会は 1 回だけ数える（前は 30 秒ごとに足した）。"""
    u, t, c = bastion
    c.fresh["WBTC"] = 40_000.0
    st = {}
    r = u.step(st)
    assert r["positive"] == 1 and r["est_net_usd"] > 0 and r["sim_positive_step"] == 0 and r["fail_kind"].get("model_only") == 1
    r = u.step(st)
    assert r["opportunities"] == 1 and r["candidates"][0]["net_usd"] > 0 and (r["positive"], r["est_net_usd"]) == (0, 0)
    c.fresh["WBTC"] = 48_000.0
    assert u.step(st)["unhealthy_accounts"] == 0 and not st["open"]
    c.fresh["WBTC"] = 40_000.0
    assert u.step(st)["positive"] == 1                                   # いったん健全に戻った後は、新しい機会


def test_bastion_unread_balance_is_not_zero_debt(bastion, monkeypatch):
    """1 つの市場の残高が読めなかった回は、その人の前の記録を残す（前は借金 0・健全と書き、近い人の一覧から外れた）。"""
    u, t, c = bastion
    st = {}
    u.step(st)
    kept = dict(st["b"][t.BIG])
    real, bad = c.sub, u.CTOKENS[3]
    monkeypatch.setattr(c, "sub", lambda to, data, upd: (False, b"") if to == bad and "0x" + data[:4].hex() == u.S_SNAPSHOT else real(to, data, upd))
    u.step(st)
    assert st["b"][t.BIG] == kept and kept["debt"] == 4866.0


def test_bastion_zero_gas_price_is_not_a_profit(bastion):
    u, t, c = bastion
    c.fresh["WBTC"], c.gas_price = 40_000.0, 0
    st = {}
    r = u.step(st)
    assert r["positive"] == 0 and r["est_net_usd"] == 0 and r["fail_kind"].get("price_unreliable") == 1 and not st["open"]
    c.gas_price = 70_000_000
    assert u.step(st)["positive"] == 1


# ---------- Compound 型の 3 単位（169 comp2_main_eth・187 mendi_linea・189 moonwell_op。同じ骨組み） ----------

@pytest.fixture(params=["fb_liq_comp2_main_eth", "fb_liq_mendi_linea", "fb_liq_moonwell_op"])
def comp(request):
    t = fakes("test_" + request.param)
    ch = t.FakeChain()
    t.u.rpc = ch.rpc
    return t.u, t, ch


def test_comp_rpc_only_failures_do_not_rest_the_borrower(comp):
    """試算の答えが 1 本も出なかった（中継の失敗だけ）借り手を 30 分休ませない。"""
    u, t, ch = comp
    down = [True]

    def rpc(m, p, timeout=20):
        if down[0] and m == "eth_call" and p[0]["to"].lower() == u.DRY_ADDR.lower():
            raise u.RpcError({"code": -32000, "message": "upstream denied"})
        return ch.rpc(m, p, timeout)
    u.rpc = rpc
    st = t._state_with_route(ch)
    r = u.step(st)
    assert r["opportunities"] == 1 and r["positive"] == 0 and r["fail_kind"] == {"rpc_denied": 1} and not st["skip"]
    down[0] = False
    assert u.step(st)["sim_positive_step"] == 1


def test_comp_unread_health_does_not_close_the_episode(comp):
    """健全度を 1 回読めなかっただけの人を「終わった機会」にしない（前は同じ利益を二度数え、依頼の回数も数え直した）。"""
    u, t, ch = comp
    st = t._state_with_route(ch)
    r = u.step(st)
    assert r["sim_positive_step"] == 1 and len(r["intents"]) == 1
    good = ch.one

    def one(to, data):
        if bytes(data)[:4] == u.S_LIQUIDITY:
            raise u.RpcError({"code": 3, "message": "execution reverted"})
        return good(to, data)
    ch.one = one
    r = u.step(st)
    assert r["shortfall_accounts"] == 0 and r["open_episodes"] == 1
    ch.one = good
    r = u.step(st)
    assert r["sim_positive_now"] == 1 and (r["sim_positive_step"], r["est_net_usd"]) == (0, 0.0) and not r.get("intents")
    ch.liquidatable = False
    assert u.step(st)["open_episodes"] == 0                              # 健全と読めたら終わり


def test_comp_zero_gas_price_is_not_a_profit(comp):
    u, t, ch = comp
    gas = ["0x0"]
    u.rpc = lambda m, p, timeout=20: gas[0] if m == "eth_gasPrice" else ch.rpc(m, p, timeout)
    st = t._state_with_route(ch)
    r = u.step(st)
    assert r["positive"] == 0 and not r.get("intents") and r["fail_kind"] == {"price_unreliable": 1} and not st["skip"]
    gas[0] = hex(10 ** 7)
    assert u.step(st)["sim_positive_step"] == 1


def debt_world(u, px, owed):
    """値段 px[市場] と、借りている額 owed[人][市場] を答えるまとめ読み（None は読めない）。→ 聞いた人の一覧"""
    asked = []

    def one(to, data):
        who = "0x" + bytes(data)[-20:].hex()
        if bytes(data)[:4] == u.S_PRICE:
            v = px[who]
        else:
            asked.append(who)
            v = owed[who][to]
        return v is not None, b"" if v is None else v.to_bytes(32, "big")
    u.multicall = lambda calls: [one(*c) for c in calls]
    return asked


def debt_state(people, block=99_999):
    return {"markets": {A(1): A(9), A(2): A(9)}, "oracle": "oracle", "fwd": 100_000, "borrowers": dict.fromkeys(people, block)}


def test_comp_missing_price_does_not_shrink_a_known_debt(comp):
    """100 万ドルを借りている市場の値段だけが読めない回：前に数えた額を残す（前は 5 ドルに書き換え、毎回読む組から外れた）。"""
    u = comp[0]
    big, new = A(100), A(101)
    px, owed = {A(1): E18, A(2): E18}, {big: {A(1): 10 ** 6 * E18, A(2): 5 * E18}, new: {A(1): 2 * 10 ** 6 * E18, A(2): 0}}
    debt_world(u, px, owed)
    st, now = debt_state([big]), time.time()
    u.note_debts(st, {}, now)
    assert st["debt"] == {big: 1_000_005.0}
    px[A(1)] = None
    st["borrowers"][new] = 99_999
    for i in range(1, 4):
        u.note_debts(st, {}, now + 100 * i)
    assert st["debt"] == {big: 1_000_005.0}                               # 初めての人は 0 ドルと書かず「まだ分からない」のまま
    px[A(1)] = 2 * E18
    for i in range(3):
        u.note_debts(st, {}, now + 1000 + u.DEBT_WAIT_SEC + 100 * i)
    assert st["debt"] == {big: 2_000_005.0, new: 4_000_000.0}             # 読めたら新しい額


def test_comp_unreadable_people_do_not_block_the_debt_queue(comp):
    """借金を読めない人が先頭に固まっていても、後ろの人へ進む（前は同じ先頭の組を毎回聞き直した）。"""
    u = comp[0]
    bad, ok = [A(1000 + i) for i in range(u.MC_CHUNK // 2 - 1)], [A(5000 + i) for i in range(3)]
    asked = debt_world(u, {A(1): E18, A(2): E18}, {**{b: {A(1): None, A(2): 0} for b in bad}, **{b: {A(1): 50 * E18, A(2): 0} for b in ok}})
    st, now = debt_state(bad + ok), time.time()
    u.note_debts(st, {}, now)
    u.note_debts(st, {}, now + 100)
    assert st["debt"] == dict.fromkeys(ok, 50.0) and set(st["borrowers"]) == set(bad + ok)
    asked.clear()
    for i in range(3):
        u.note_debts(st, {}, now + 200 + 100 * i)
    assert set(asked) == set(ok)                                          # 待っている間は、読める人の数え直しへ回る
    asked.clear()
    u.note_debts(st, {}, now + 1000 + u.DEBT_WAIT_SEC)
    assert set(asked) == set(bad)                                         # 時間がたったら聞き直す


def borrow_logs(u, found):
    """found（人 → ブロック）の借入のログを、聞かれた区間に入っているものだけ返す getLogs。"""
    def logs(markets, frm, to, *a):
        return [{"address": markets[0], "blockNumber": hex(k), "topics": [u.T_BORROW], "data": "0x" + b[2:].rjust(64, "0") + "00" * 96}
                for b, k in found.items() if frm <= k <= to]
    u.get_logs = logs


@pytest.mark.parametrize("name", ["fb_liq_comp2_main_eth", "fb_liq_moonwell_op"])
def test_comp_full_list_keeps_big_and_unread_borrowers(name):
    """一覧があふれたら、何も無い人・借金の小さい人から外す（前は新しい順で、種の大口と、さかのぼりで見つけたばかりの古い人を読む前に捨てた）。"""
    u = fakes("test_" + name).u
    u.MAX_BORROWERS = 10
    whale, old, late = A(50), A(60), A(70)
    small = [A(100 + i) for i in range(9)]
    st = {"markets": {A(1): A(2)}, "fwd": 100_001, "back": 50_000, "back_floor": 0, "borrowers": {whale: 0, **{b: 90_000 + i for i, b in enumerate(small)}},
          "debt": {whale: 10 ** 6, **dict.fromkeys(small, 30.0)}, "room": {whale: 5e4, **dict.fromkeys(small, 100.0)}}
    found = {old: 45_000}
    borrow_logs(u, found)
    u.scan(st, 100_000, new_res())
    assert set(st["borrowers"]) == {whale, old, *small[1:]}               # 外れたのは、小さい人のうち一番古い人
    assert list(st["borrowers"])[:2] == [whale, small[1]]                 # 並びは変えない（順ぐりに読む位置がずれない）
    u.multicall = lambda calls: [(True, b"".join(x.to_bytes(32, "big") for x in (0, 60_000 * E18, 0)))] * len(calls)
    u.shortfalls(st)
    assert st["room"][old] == 60_000.0                                    # 見張りに入って、その回のうちに読まれる
    st["debt"][old], st["room"][small[8]] = 900_000.0, 0.0
    del st["debt"][small[8]]                                              # 借金は未読でも、余裕が 0 ＝担保も借金も無い人が先に外れる
    found[late] = 100_001
    u.scan(st, 100_001, new_res())
    assert {whale, old, late} <= set(st["borrowers"]) and small[8] not in st["borrowers"] and len(st["borrowers"]) == 10


# ---------- 169 fb_liq_comp2_main_eth ----------

def test_comp2_main_seed_swap_of_the_same_size_is_applied():
    """種を同じ人数で差し替えた版でも入れる（前は人数だけを比べ、差し替えた人が入らなかった）。同じ種は 1 回だけ。"""
    u = fakes("test_fb_liq_comp2_main_eth").u
    borrow_logs(u, {})
    st = {"markets": {A(1): A(2)}, "fwd": 101, "back": 100, "back_floor": 0}
    u.SEED = (A(1), A(2))
    u.scan(st, 100, new_res())
    u.SEED = (A(1), A(3))
    u.scan(st, 100, new_res())
    assert set(st["borrowers"]) == {A(1), A(2), A(3)}
    del st["borrowers"][A(3)]
    u.scan(st, 100, new_res())
    assert A(3) not in st["borrowers"]


# ---------- 170 fb_liq_comp2_manta_033f ----------

@pytest.fixture
def manta(monkeypatch):
    t = fakes("test_fb_liq_comp2_manta_033f")
    u, c, clock = t.u, t.Chain(), {"t": 1000.0}
    c.clock, c.gas = clock, 1_181_118
    u.rpc = lambda m, p, timeout=20: hex(c.gas) if m == "eth_gasPrice" else c.rpc(m, p, timeout)
    u.nap = lambda s: clock.__setitem__("t", clock["t"] + s)
    monkeypatch.setattr(u.time, "time", lambda: clock["t"])
    return u, t, c


SAFE = [117 * E18, 0, 864840184, 202150774486946018]
BROKEN = [0, 5 * 10 ** 15, 1390103891, 404148852192970986]
DEAR = 1000 * 10 ** 9                 # 1,000 gwei：ガス代 約 1,000 ドル


def test_manta_loss_is_tried_again_and_counted_when_gas_falls(manta):
    """初回が赤字でも、同じ機会を毎回計算し直す。黒字になったら 1 回だけ数える（前は already_counted で打ち切り、黒字に気づかなかった）。"""
    u, t, c = manta
    c.acct[t.BORROWER], c.profit[t.BORROWER], c.gas, st = list(BROKEN), 10031320203128173, DEAR, {}
    r = t.run(c, st)
    assert (r["opportunities"], r["positive"], r["fail_kind"]) == (1, 0, {"sim_negative": 1})
    r = t.run(c, st)
    assert (r["opportunities"], r["positive"]) == (0, 0) and r["candidates"][0]["net_usd"] < 0
    c.gas = 1_181_118
    r = t.run(c, st)
    assert (r["opportunities"], r["positive"], r["sim_positive_step"]) == (0, 1, 1) and 23.8 < r["est_net_usd"] < 23.93
    r = t.run(c, st)
    assert r["candidates"][0]["result"] == "already_counted" and (r["positive"], r["est_net_usd"]) == (0, 0)


def test_manta_race_is_judged_from_the_first_profitable_sighting(manta):
    """見比べるのは黒字の試算が出たブロックから（前は赤字で見た最初のブロックから数え、取り合いを won_race にした）。"""
    u, t, c = manta
    c.acct[t.BORROWER], c.profit[t.BORROWER], c.gas, st = list(BROKEN), 10031320203128173, DEAR, {}
    t.run(c, st)
    t.run(c, st)
    c.gas = 1_181_118
    seen = t.run(c, st)["candidates"][0]["block"]
    c.logs.append(t.liq_log(u.EARNERS[0], t.BORROWER, 202 * 10 ** 15, seen + 1))
    c.acct[t.BORROWER] = list(SAFE)
    assert t.run(c, st)["race_cum"] == {"won_race": 0, "lost_race": 0, "unknown": 1}      # 黒字と見たブロックの次＝同じブロックの取り合い


def test_manta_loss_only_sighting_is_not_a_won_race(manta):
    """赤字の試算しかできていない機会を他人が取っても won_race にしない（出していないので勝っていない）。"""
    u, t, c = manta
    c.acct[t.BORROWER], c.profit[t.BORROWER], c.gas, st = list(BROKEN), 10031320203128173, DEAR, {}
    seen = t.run(c, st)["candidates"][0]["block"]
    t.run(c, st)
    c.logs.append(t.liq_log(u.EARNERS[0], t.BORROWER, 202 * 10 ** 15, seen + 4))
    c.acct[t.BORROWER] = list(SAFE)
    assert t.run(c, st)["race_cum"] == {"won_race": 0, "lost_race": 1, "unknown": 0}


def test_manta_gas_price_is_read_when_the_profit_is_judged(manta):
    """ガスの単価は、市場の表（600 秒持つ）ではなく、純益を決める時に読む。0・読めないときは黒字にせず、次の回にまた見る。"""
    u, t, c = manta
    c.acct[t.BORROWER], st = list(SAFE), {}
    t.run(c, st)                                                          # 安いときに市場の表を読む
    c.acct[t.BORROWER], c.profit[t.BORROWER], c.gas = list(BROKEN), 10031320203128173, 0
    r = t.run(c, st)
    assert (r["opportunities"], r["positive"]) == (0, 0) and set(r["fail_kind"]) == {"price_unreliable"} and r["open"] == 0
    c.gas = DEAR
    r = t.run(c, st)
    assert (r["opportunities"], r["positive"], r["est_net_usd"]) == (1, 0, 0) and r["fail_kind"] == {"sim_negative": 1}
    assert r["gas_gwei"] == 1000.0


def test_manta_dust_does_not_fill_the_slots(manta):
    """割れたままの塵が 4 人以上いても、次のブロックで割れる本物を試算する（前は余裕の小さい順だけで、塵が 4 つの枠を埋めた）。"""
    u, t, c = manta
    st = {}
    for i in range(u.MAX_CANDIDATES + 1):
        c.acct[A(500 + i)] = [0, 10 ** 12, 1404, 528464854556]
        st.setdefault("borrowers", {})[A(500 + i)] = {}
    c.acct[t.BORROWER] = [10 ** 16, 0, 1390103891, 404148852192970986]
    t.run(c, st, blocks=1)
    c.acct[t.BORROWER][0] = 857384254677225                               # あと 1 秒足らずで割れる
    c.profit_ahead[t.BORROWER] = 10031320203128173
    r = t.run(c, st, blocks=1)
    assert r["opportunities"] == 1 and r["candidates"][0]["user"] == t.BORROWER


# ---------- 187 fb_liq_mendi_linea ----------

def test_mendi_unreadable_group_does_not_stop_the_search_for_old_borrowers():
    """先頭の 1 組が読めなくても、次の回は後ろの組を読み、読み残しが減ってさかのぼりが動く（前は同じ組で止まったまま）。"""
    u = fakes("test_fb_liq_mendi_linea").u
    n = u.MC_CHUNK // 2 - 1
    people = [A(1000 + i) for i in range(u.UNREAD_MAX + 100)]
    owed = {b: {A(1): None if i < n else 50 * E18, A(2): 0} for i, b in enumerate(people)}
    debt_world(u, {A(1): E18, A(2): E18}, owed)
    borrow_logs(u, {})
    st, now, res = {**debt_state(people), "back": 90_000}, time.time(), {}
    for i in range(3):
        u.note_debts(st, res, now + 100 * i)
    assert res["debts_unread"] == n
    u.scan(st, 99_999, new_res())
    assert st["back"] == 90_000 - u.BACK_CHUNKS * u.LOG_CHUNK
    # 読めない人だけが UNREAD_MAX を超えていても、聞いた後は待たない
    st.update(borrowers=dict.fromkeys(people, 99_999), debt={}, debt_miss=dict.fromkeys(people, now + 9e9), back_t=0)
    u.scan(st, 99_999, new_res())
    assert st["back"] == 90_000 - 2 * u.BACK_CHUNKS * u.LOG_CHUNK


def test_mendi_price_gap_elsewhere_does_not_keep_small_debts():
    """借りていない市場の値段が 0 でも、小さい借金の人は見張りから外れる。値段の無い市場に借金がある人は外さない。"""
    u = fakes("test_fb_liq_mendi_linea").u
    small, hidden = A(100), A(101)
    debt_world(u, {A(1): E18, A(2): 0}, {small: {A(1): E18, A(2): 0}, hidden: {A(1): E18, A(2): 5000 * E18}})
    st, res = debt_state([small, hidden], block=1), {}
    u.note_debts(st, res, time.time())
    assert set(st["borrowers"]) == {hidden} and res["small_dropped"] == 1


# ---------- 189 fb_liq_moonwell_op ----------

def test_moonwell_op_back_width_recovers_after_a_refusal():
    """断られて狭めた幅は、続けて読めたら倍に戻して試す（前は 1 度の断りのあと、ずっと狭いまま）。まだ断られるなら狭い幅で進み続ける。"""
    u = fakes("test_fb_liq_moonwell_op").u
    limit, asked = [10_000], []

    def logs(markets, frm, to):
        asked.append(to - frm + 1)
        if asked[-1] > limit[0]:
            raise u.RpcError({"code": -32602, "message": "request is too complex/large, try lesser input"})
        return []
    u.get_logs = logs
    st = {"markets": {A(1): A(2)}, "borrowers": {}, "fwd": 10_000_010, "back": 10_000_000, "back_floor": 0}

    def rounds(k):
        for _ in range(k):
            st["back_t"], before = 0, st["back"]
            u.scan(st, 10_000_009, new_res())
            assert st["back"] < before                                    # どの回も進む
    rounds(8)
    assert set(asked) == {20_000, 10_000} and 2 <= asked.count(20_000) <= 4      # たまに広い幅を試し、断られたら戻る
    limit[0] = 20_000
    rounds(4)
    assert st["back_chunk"] == u.BACK_CHUNK and asked[-1] == 20_000


# ---------- 208 fb_liq_sio2_astr・209 fb_liq_starlay_astr（区切りの線から下は同じコード） ----------

class AstrWorld:
    """Aave v2 型の貸し借り（WASTR・USDC・だれも持たない X）と WASTR/USDC の v2 の池 1 つ。lost に入れた (番地, 関数[, 相手]) の読みだけ失敗を返す。"""

    def __init__(self, u):
        self.u, self.w, self.usd, self.x = u, u.CASH[0], u.CASH[1], A(0x77)
        self.head, self.gas_price, self.logs, self.lost, self.log_error, self.log_spans = 16_100_000, 10 ** 12, [], set(), None, []
        self.px = {self.w: 240_000, self.usd: 10 ** 8, self.x: 2 * 10 ** 8}      # 0.0024 ドル・1 ドル・2 ドル
        self.cash = {self.w: 10 ** 7 * E18, self.usd: 50_000 * E18, self.x: 0}
        self.hf, self.owed = {A(0xB1): 0.95}, {A(0xB1): 1000}            # 担保 WASTR・借金 USDC
        self.book, self.oracle, self.pair, self.sims, self.gain = A(0x501), A(0x502), A(0x503), 0, 5 * E18       # 試算の儲けは 5 ドル
        self.tok = {t: (A(0x11 + 16 * i), A(0x12 + 16 * i), A(0x13 + 16 * i)) for i, t in enumerate(self.px)}      # 預かり証・固定と変動の借金

    def one(self, to, data):
        u, s, arg = self.u, bytes(data[:4]), "0x" + bytes(data[16:36]).hex()
        w32 = lambda *x: b"".join((int(v, 16) if isinstance(v, str) else v).to_bytes(32, "big") for v in x)  # noqa: E731
        name = {u.sel(k): k.split("(")[0] for k in (
            "getReservesList()", "getAddressesProvider()", "paused()", "FLASHLOAN_PREMIUM_TOTAL()", "getPriceOracle()", "getReserveData(address)", "decimals()",
            "getAssetPrice(address)", "balanceOf(address)", "getUserAccountData(address)", "getUserConfiguration(address)", "getPair(address,address)")}[s]
        if (to, name) in self.lost or (to, name, arg) in self.lost:
            return b""
        if name == "getReservesList":
            return w32(32, 3, *self.px)
        if name in ("getAddressesProvider", "getPriceOracle", "getPair"):
            pair = self.pair if {arg, "0x" + bytes(data[48:68]).hex()} == {self.w, self.usd} else A(0)
            return w32({"getAddressesProvider": self.book, "getPriceOracle": self.oracle, "getPair": pair}[name])
        if name in ("paused", "FLASHLOAN_PREMIUM_TOTAL", "decimals"):
            return w32({"paused": 0, "FLASHLOAN_PREMIUM_TOTAL": 9, "decimals": 18}[name])
        if name == "getReserveData":
            return w32(1 << 56 | 10500 << 32 | 8000 << 16, *[0] * 6, *self.tok[arg], 0, list(self.px).index(arg))
        if name == "getAssetPrice":
            return w32(self.px[arg])
        if name == "getUserAccountData":
            d = self.owed.get(arg, 0) * 10 ** 8
            return w32(d * 5 // 4, d, 0, 8000, 7500, int(self.hf[arg] * E18) if d else 2 ** 256 - 1)
        if name == "getUserConfiguration":
            return w32(0b0110)                                           # 資産 0（WASTR）を担保、資産 1（USDC）を借金
        if to in self.tok:                                               # 現金と池の残り
            return w32({self.pair: {self.w: 25 * 10 ** 6 * E18, self.usd: 60_000 * E18}.get(to), self.tok[to][0]: self.cash[to]}[arg])
        return w32({self.tok[self.w][0]: 520_000, self.tok[self.usd][2]: self.owed.get(arg, 0)}.get(to, 0) * E18)

    def rpc(self, m, p, timeout=20):
        u = self.u
        if m == "eth_blockNumber":
            return hex(self.head)
        if m == "eth_gasPrice":
            return hex(self.gas_price)
        if m == "eth_estimateGas":
            return hex(60_000)                                           # Astar のノードの返事（見積もりにならない）
        if m == "eth_getLogs":
            f = p[0]
            if self.log_error:
                raise u.RpcError({"code": -32000, "message": self.log_error})
            self.log_spans.append((int(f["fromBlock"], 16), int(f["toBlock"], 16)))
            return [x for x in self.logs if self.log_spans[-1][0] <= int(x["blockNumber"], 16) <= self.log_spans[-1][1] and x["topics"][0] in f["topics"][0]]
        assert m == "eth_call", m
        if p[0]["to"] == u.DRY_ADDR:
            self.sims += 1
            raise u.RpcError({"code": 3, "message": "reverted", "data": "0x" + (u.E_NOPROFIT + self.gain.to_bytes(32, "big") + b"\0" * 32).hex()})
        calls = u.decode(["(address,bool,bytes)[]"], bytes.fromhex(p[0]["data"][10:]))[0]
        return "0x" + u.encode(["(bool,bytes)[]"], [[(bool(b), b) for b in (self.one(to, d) for to, _, d in calls)]]).hex()


@pytest.fixture(params=["fb_liq_sio2_astr", "fb_liq_starlay_astr"])
def astr(request, monkeypatch):
    u = unit(request.param)
    w = AstrWorld(u)
    monkeypatch.setattr(u, "rpc", w.rpc)
    monkeypatch.setattr(u, "SEEDS", A(0xB1)[2:])
    u.RUNNER_CTX = {"executors": {u.CHAIN: A(0xABC)}}
    return u, w


def later(st, sec):
    """時計を進める代わりに、休みの終わりを早める。"""
    st["skip"] = {k: v - sec for k, v in st["skip"].items()}


def test_astr_world_gives_one_request(astr):
    u, w = astr
    r = u.step({})
    assert r["sim_positive_step"] == r["opportunities"] == len(r["intents"]) == 1 and r["fail_kind"] == {} and r["candidate"]["profit_usd"] == 5.0


def test_astr_borrowers_between_the_seed_read_and_the_start_are_found(astr):
    """種（12-24 に読んだ）の後、起動の 2 万ブロックより前に借りて動かない人も一覧に入る（前はさかのぼらず、ずっと知らないまま）。"""
    u, w = astr
    w.hf[A(0xB1)], quiet, old = 1.5, A(0xC1), A(0xC2)
    w.hf.update({quiet: 0.9, old: 2.0})
    w.owed.update({quiet: 800, old: 5})
    for who, blk in ((quiet, 16_050_000), (old, 15_000_000)):
        w.logs.append({"blockNumber": hex(blk), "topics": [u.T_BORROW, "0x" + "00" * 32, "0x" + who[2:].rjust(64, "0"), "0x" + "00" * 32], "data": "0x" + "00" * 128})
    st = {}
    for _ in range(4):
        r = u.step(st)
    assert quiet in st["known"] and r["unhealthy"] == 1                   # 見つけた人は、その後の回で健全度も読まれる
    assert u.BACK_FLOOR <= 16_000_761 and min(f for f, _ in w.log_spans) == u.BACK_FLOOR and old not in st["known"]      # 種を読む前までで止まる
    n = len(w.log_spans)
    u.step(st)
    assert len(w.log_spans) == n                                          # 埋め終わったら、もう読まない


def test_astr_back_scan_survives_a_lagging_node(astr, monkeypatch):
    """さかのぼりの 1 回目が「そのブロックはまだ無い」で断られても、回を最後まで終える（前は幅の記録が無くて KeyError）。"""
    u, w = astr
    monkeypatch.setattr(u, "BACK_FLOOR", 16_000_000)
    w.hf[A(0xB1)], st = 1.5, {"fwd": 16_100_000, "back": 16_080_000}
    w.log_error = "header not found"
    r = u.step(st)
    assert "last_error" not in r and r["fail_kind"] == {"no_opportunity": 1, "rpc_lag": 1} and r["head"] == w.head


def test_astr_unread_health_keeps_the_last_value_and_the_episode(astr):
    """健全度を 1 回読めなかっただけの人を、健全（9.0）とも「終わった機会」ともみなさない（前は同じ利益を二度数え、依頼の回数も数え直した）。"""
    u, w = astr
    st, b = {}, A(0xB1)
    assert u.step(st)["sim_positive_step"] == 1
    w.lost.add((u.POOL, "getUserAccountData", b))
    r = u.step(st)
    assert r["unhealthy"] == 0 and st["known"][b] == 0.95 and "gone" not in st["episodes"][b]
    w.lost.clear()
    r = u.step(st)
    assert r["sim_positive_now"] == 1 and (r["sim_positive_step"], r["est_net_usd"]) == (0, 0.0) and not r.get("intents")
    w.owed[b] = 0                                                        # 借金が無いと読めたら終わり
    u.step(st)
    assert st["known"][b] == 9.0 and st["episodes"][b]["gone"] == w.head


@pytest.mark.parametrize("what", ["collateral", "debt", "cash", "price", "lender"])
def test_astr_unread_balance_is_not_a_bad_debt(astr, monkeypatch, what):
    """担保・借金・現金・値段・貸し手の残りのどれかを読めずに案が無い回は、短く休んで見直す（前は「売れる担保が無い」と同じ 6 時間）。"""
    u, w = astr
    b, st, miss = A(0xB1), {}, []
    if what == "lender":                                                 # 借りる通貨の残りは 2 回読む（現金の表と、貸し手の確認）。2 回目だけ読めない
        real = u.sources
        miss.append((w.usd, "balanceOf", w.tok[w.usd][0]))
        monkeypatch.setattr(u, "MIDS", ())                               # 組から借りる代わりの道も無い
        monkeypatch.setattr(u, "sources", lambda *a: (w.lost.update(miss), real(*a))[1])
    else:
        w.lost.add({"collateral": (w.tok[w.w][0], "balanceOf", b), "debt": (w.tok[w.usd][2], "balanceOf", b), "cash": (w.w, "balanceOf", w.tok[w.w][0]),
                    "price": (w.oracle, "getAssetPrice", w.usd)}[what])
    r = u.step(st)
    assert r["unhealthy"] == 1 and r["opportunities"] == 0 and r["fail_kind"] == {"price_unreliable": 1}, r
    assert st["skip"][b] <= time.time() + u.SKIP_SEC
    miss.clear()
    w.lost.clear()
    later(st, u.SKIP_SEC + 1)
    assert u.step(st)["sim_positive_step"] == 1


@pytest.mark.parametrize("other_price", [True, False])
def test_astr_real_zero_cash_still_rests_long(astr, other_price):
    """本当に現金が 0 の担保（貸し倒れ）は、今までどおり 6 時間休む。その人が持っていない資産の値段が読めなくても同じ。"""
    u, w = astr
    w.cash[w.w], st = 0, {}
    if not other_price:
        w.lost.add((w.oracle, "getAssetPrice", w.x))
    r = u.step(st)
    assert r["fail_kind"] == {"no_opportunity": 1} and st["skip"][A(0xB1)] > time.time() + 5 * 3600


def test_astr_small_profit_rests_only_a_few_minutes(astr):
    """試算は通ったがガス代に負けた人の休みは 5 分（前は、試算が 1 つも落ちなければ「売れる担保が無い」と同じ 6 時間だった）。"""
    u, w = astr
    w.gain, st = E18 // 500, {}                                          # 儲け 0.002 ドル・ガス代 約 0.003 ドル
    assert u.step(st)["fail_kind"] == {"sim_negative": 1} and st["skip"][A(0xB1)] <= time.time() + u.SKIP_SEC
    w.gain = 5 * E18
    later(st, u.SKIP_SEC + 1)
    assert u.step(st)["sim_positive_step"] == 1


def test_astr_time_out_before_the_first_try_is_not_a_bad_debt(astr, monkeypatch):
    """案はあるのに試す前に時間切れになった人を、「売れる担保が無い」と同じ 6 時間休ませない。"""
    u, w = astr
    clock, real, slow, st = [time.time()], u.plans, [True], {}
    monkeypatch.setattr(u.time, "time", lambda: clock[0])

    def plans(*a):
        clock[0] += 40 if slow[0] else 0
        return real(*a)
    monkeypatch.setattr(u, "plans", plans)
    r = u.step(st)
    assert w.sims == 0 and r["budget_cut"] == 1 and r["fail_kind"] == {} and st["skip"][A(0xB1)] <= clock[0] + u.SKIP_SEC
    slow[0] = False
    clock[0] += u.SKIP_SEC + 1
    assert u.step(st)["sim_positive_step"] == 1


def test_astr_plan_is_chosen_after_gas(astr, monkeypatch):
    """粗利の 1 番より、ガス代を引いて多く残る 2 番を選ぶ。ガスの見積もりは多くても 2 回、引いても勝てない 2 番は見積もらない。"""
    u, w = astr
    st = {}
    u.step(st)
    mk = lambda k: {"user": A(0xB1), "coll": w.w, "debt": w.usd, "repay": 10 ** 18 + k, "route": [], "src": ["aave2", u.POOL, 9, A(0)], "guess_usd": 1.0}  # noqa: E731
    gross, gas, asked = {}, {}, []
    monkeypatch.setattr(u, "plans", lambda *a: [mk(k) for k in sorted(gross)])
    monkeypatch.setattr(u, "simulate", lambda p, *a: (int(gross[p["repay"] - 10 ** 18] * E18), None, ""))

    def gas_of(p):
        asked.append(p["repay"] - 10 ** 18)
        return gas[asked[-1]], 0
    monkeypatch.setattr(u, "gas_of", gas_of)

    def best():
        asked.clear()
        px, cash, unit_, nat = u.load_prices(st)
        p = u.best_of(st, px, cash, unit_, nat, 10 ** 12, A(0xB1), time.time(), time.time() + 60)[0]
        return p["repay"] - 10 ** 18, round(p["net_usd"], 4)
    # native 0.0024 ドル × 1,000 gwei：100 万ガス ＝ 0.0024 ドル
    gross.update({0: 1.00, 1: 0.90, 2: 0.80})
    gas.update({0: 300_000_000, 1: 100_000_000, 2: 1})                   # ガス代 0.72・0.24・0
    assert best() == (1, 0.66) and asked == [0, 1]
    gas.update({0: 10_000_000})                                          # 1 番の純益 0.976 ＞ 2 番の粗利
    assert best() == (0, 0.976) and asked == [0]


def test_astr_zero_gas_price_is_not_a_profit(astr):
    u, w = astr
    w.gas_price, st = 0, {}
    r = u.step(st)
    assert r["positive"] == 0 and not r.get("intents") and r["fail_kind"] == {"price_unreliable": 1} and not st["episodes"] and not st["skip"]
    w.gas_price = 10 ** 12
    assert u.step(st)["sim_positive_step"] == 1


def test_astr_one_missed_read_does_not_erase_a_market_for_hours(astr):
    """資産の設定・オラクルの番地・池の番地が 1 回読めなくても、6 時間（池は 3 時間）消えたままにしない。"""
    u, w = astr
    st = {}
    w.lost.add((w.u.V2[0][0], "getPair"))                                # 池の番地が読めない → 次に見る時に読み直す
    assert u.step(st)["fail_kind"] == {"sim_revert_route": 1}
    w.lost.clear()
    later(st, u.SKIP_SEC + 1)
    assert u.step(st)["sim_positive_step"] == 1
    st["market_t"] -= u.MARKET_SEC                                       # 6 時間後の読み直しで、担保の資産の設定だけが読めない
    w.lost.add((u.POOL, "getReserveData", w.w))
    r = u.step(st)
    assert set(st["reserves"]) == set(w.px) and r["sim_positive_now"] == 1
    assert st["market_t"] <= time.time() - u.MARKET_SEC + 600            # 10 分後に読み直す
    w.lost = {(w.book, "getPriceOracle")}
    st["market_t"] = 0
    r = u.step(st)
    assert r["fail_kind"] == {"market_config_bad": 1} and st["oracle"] == w.oracle and st["market_t"] == 0
    w.lost.clear()
    assert u.step(st)["sim_positive_now"] == 1


# ---------- 210 fb_liq_sumer_base ----------

@pytest.fixture
def sumer(monkeypatch):
    t = fakes("test_fb_liq_sumer_base")
    ch, asked, real = t.setup(monkeypatch), [], t.u.simulate_batch

    def simulate_batch(pairs):
        asked.extend(usr for usr, _ in pairs)
        return real(pairs)
    monkeypatch.setattr(t.u, "simulate_batch", simulate_batch)
    return t.u, ch, asked


def test_sumer_base_passing_borrowers_do_not_lock_out_the_33rd(sumer):
    """32 人が続けて通っていても、新しい借り手を試算し、続いている黒字 6 人の後ろの人も最後まで見る（前は 33 人目も 7 人目も、ずっと順番が来なかった）。"""
    u, ch, asked = sumer
    old, new, st, counted = [A(0x1000 + i) for i in range(u.MAX_SIM_USERS)], A(0x9999), {}, 0
    for usr in old:
        ch.add(usr, 2 * E18, 3 * E18, True)
    counted += u.step(st)["sim_positive_step"]
    assert set(asked) == set(old) and counted == u.MAX_CANDIDATES
    ch.head += 60
    ch.add(new, 2 * E18, 3 * E18, True, block=ch.head - 40)
    for i in range(8):
        asked.clear()
        r = u.step(st)
        counted += r["sim_positive_step"]
        assert len(asked) == len(set(asked)) <= u.MAX_SIM_USERS and r["race_cum"]["lost_race"] == 0
        if i == 1:
            assert new in st["hot"]                                       # 2 回のうちに試算まで来る
    assert counted == u.MAX_SIM_USERS + 1 == r["open_episodes"]           # 全員を 1 回ずつ数えた


def test_sumer_base_resting_borrowers_leave_the_priority_slots(sumer):
    """清算は通るが戻りが足りず休んでいる人は、優先の枠を使わない（前は 30 分の休みの間も 32 枠を占めた）。休みが明けたら、また見る。"""
    u, ch, asked = sumer
    old, new, st = [A(0x1000 + i) for i in range(u.MAX_SIM_USERS)], [A(0x9000 + i) for i in range(u.MAX_SIM_USERS)], {}
    ch.bonus = 0.999                                                      # 上乗せより損が大きい → 30 分休み
    for usr in old:
        ch.add(usr, 2 * E18, 3 * E18, True)
    for _ in range(6):
        u.step(st)
    assert len(st["skip"]) == u.MAX_SIM_USERS
    ch.head += 60
    for usr in new:
        ch.add(usr, 2 * E18, 3 * E18, False, block=ch.head - 40)
    asked.clear()
    for _ in range(2):
        u.step(st)
    assert set(new) <= set(asked)                                         # 2 回で全員に順番が回る
    ch.bonus, st["skip"] = 1.0175, {}
    assert sum(u.step(st)["sim_positive_step"] for _ in range(8)) == len(old)


def test_sumer_base_failed_batch_does_not_close_episodes(sumer, monkeypatch):
    """まとめた試算が通信で失敗した回に、開いている機会と休みの記録を消さない（前は同じ利益を次の回に数え直した）。健全と分かったら閉じる。"""
    u, ch, asked = sumer
    good, bad, st = A(0x22), A(0x23), {}
    ch.add(good, 2 * E18, 3 * E18, True)
    assert u.step(st)["sim_positive_step"] == 1
    st["skip"], ch.pos[bad] = {bad: time.time() + 900}, [2 * E18, 3 * E18, True]
    st["users"][bad] = 1
    real, down = u.simulate_batch, [True]

    def batch(pairs):
        if down[0]:
            raise u.RpcError("connection reset")
        return real(pairs)
    monkeypatch.setattr(u, "simulate_batch", batch)
    r = u.step(st)
    assert r["open_episodes"] == 1 and bad in st["skip"] and st["hot"] == [good]
    down[0] = False
    r = u.step(st)
    assert r["sim_positive_now"] == 1 and (r["sim_positive_step"], r["est_net_usd"]) == (0, 0.0) and bad in st["skip"]
    ch.pos[good][2] = ch.pos[bad][2] = False
    r = u.step(st)
    assert r["open_episodes"] == 0 and not st["skip"] and not st["hot"]


def test_sumer_base_unread_debt_does_not_close_the_episode(sumer, monkeypatch):
    """借金か担保を 1 回読めなかっただけの人の機会を閉じない。返し終えた（借金 0 と読めた）ら閉じる。"""
    u, ch, asked = sumer
    usr, st = A(0x22), {}
    ch.add(usr, 2 * E18, 3 * E18, True)
    assert u.step(st)["sim_positive_step"] == 1
    view = ch.view
    ch.view = lambda to, data, tok=None: (False, b"") if data[:4] == u.S_BALANCE and data[4:] == u.addr_word(usr) else view(to, data, tok)
    r = u.step(st)
    assert r["debtors"] == 0 and r["open_episodes"] == 1
    ch.view = view
    assert u.step(st)["sim_positive_step"] == 0
    ch.pos[usr][0] = 0
    assert u.step(st)["open_episodes"] == 0


def test_sumer_base_zero_gas_price_is_not_a_profit(sumer):
    u, ch, asked = sumer
    st, ch.gas_price = {}, 0
    ch.add(A(0x22), 2 * E18, 3 * E18, True)
    r = u.step(st)
    assert r["positive"] == 0 and r["fail_kind"] == {"price_unreliable": 1} and r["open_episodes"] == 0
    st["skip"], ch.gas_price = {}, 10 ** 7
    assert u.step(st)["sim_positive_step"] == 1
