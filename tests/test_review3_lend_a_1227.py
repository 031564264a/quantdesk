"""12-27：外部レビュー（組 lend_a の 13 単位）の指摘のうち、確かめて本物だったものの直しのテスト。ネットワークなし（rpc は偽物）。"""
import importlib.util
import time
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
E18 = 10 ** 18
_MODS = {}


def load(name):
    if name not in _MODS:
        spec = importlib.util.spec_from_file_location("rv3_" + name, ROOT / "bots" / name / "unit.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        _MODS[name] = m
    return _MODS[name]


def A(n):
    return "0x%040x" % n


def T(a):
    return "0x" + a[2:].lower().rjust(64, "0")


def new_res():
    return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}


def down(*a, **k):
    raise requests.exceptions.ConnectionError("Connection reset by peer")


# ---------- 28 fb_liq_euler_arb_0a1e・30 fb_liq_euler_hyperevm_f9bb ----------

EULER = ("fb_liq_euler_arb_0a1e", "fb_liq_euler_hyperevm_f9bb")


@pytest.mark.parametrize("name", EULER)
def test_euler_decimals_outage_is_not_kept_as_zero(name, monkeypatch):
    """asset は読めたが桁の読み取りで通信が切れた → 次の回に読み直す（前は桁 0 のまま 6 時間使い、利益を 100 万倍に数えた）。"""
    u, v = load(name), A(0xD1)
    cut = {"on": True}

    def mc(calls):
        if calls[0][1] == u.S_DECIMALS:
            if cut["on"]:
                down()
            return [(True, encode(["uint8"], [6]))] * len(calls)
        return [(True, encode(["address"], [u.EVC if d == u.S_EVC else u.STABLES[0]])) for _, d in calls]
    monkeypatch.setattr(u, "multicall", mc)
    state = {}
    with pytest.raises(requests.exceptions.ConnectionError):
        u.vault_info(state, [v], 1000)
    cut["on"] = False
    info = u.vault_info(state, [v], 1060)
    assert info[v]["ok"] is True and info[v]["dec"] == 6
    # 読み直しの時（6 時間後）に切れても、前の正しい値が残る
    cut["on"] = True
    with pytest.raises(requests.exceptions.ConnectionError):
        u.vault_info(state, [v], 1060 + u.INFO_TTL + 1)
    assert state["vaults"][v]["ok"] is True and state["vaults"][v]["dec"] == 6


def test_euler_arb_closed_borrower_is_not_revived_by_the_old_side():
    """借り手が無効にした後で、さかのぼりが古い有効化・古い清算を読んでも、一覧に戻さない。"""
    u = load("fb_liq_euler_arb_0a1e")
    a, b, v = A(0x71), A(0x72), u.VAULT.lower()
    state = {"back": 900, "back_floor": 0, "vaults": {v: {"ok": True, "asset": u.STABLES[0], "dec": 6, "t": 1000}}}
    u.absorb(state, [(a, v, False, 950), (b, v, False, 960)], [], 1000, True)              # 新しい側：無効化だけが見える
    u.absorb(state, [(a, v, True, 500)], [{"vault": v, "user": b, "block": 400}], 1000, False)      # 古い側：前の有効化と清算
    assert state["accounts"] == {}
    u.absorb(state, [(a, v, True, 990)], [], 1000, True)                                    # その後にまた借りれば戻る
    assert state["accounts"] == {a: [v, 990]}
    # 古い側で先に無効化、その後（もっと古い所）で有効化を読んでも同じ
    u.absorb(state, [(A(0x73), v, False, 300)], [], 1000, False)
    u.absorb(state, [(A(0x73), v, True, 200)], [], 1000, False)
    assert A(0x73) not in state["accounts"]


def test_euler_arb_off_list_is_bounded(monkeypatch):
    u = load("fb_liq_euler_arb_0a1e")
    monkeypatch.setattr(u, "SEED_ACCOUNTS", {})
    monkeypatch.setattr(u, "MAX_ACCOUNTS", 5)
    logs = [{"address": u.EVC, "topics": [u.T_CONTROLLER, T(A(0x100 + i)), T(u.VAULT)], "data": "0x" + "0" * 64, "blockNumber": hex(1000 + i)} for i in range(20)]
    monkeypatch.setattr(u, "get_logs", lambda frm, to: [lg for lg in logs if frm <= int(lg["blockNumber"], 16) <= to])
    state = {"fwd": 1000, "back": 1000, "back_floor": 0, "chunk": 200, "seed_n": 0}
    u.scan(state, 1100, new_res(), 0)
    assert state["back"] > state["back_floor"] and sorted(state["off"]) == [A(0x100 + i) for i in range(15, 20)]      # 新しい方だけ残す
    for _ in range(10):
        u.scan(state, 1100, new_res(), 0)
    assert state["back"] == 0 and state["off"] == {}                                        # さかのぼりが終われば要らない


def euler_step(u, monkeypatch, bad, debt_of, simulate, price=3000.0):
    """_step の外側を全部偽物にして、割れている人の選び方と休ませ方だけを見る。→ 試した人の一覧"""
    tried = []
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(1000) if m == "eth_blockNumber" else hex(10 ** 7))
    monkeypatch.setattr(u, "shape_verdict", lambda s, t: "ok")
    monkeypatch.setattr(u, "scan", lambda *a: [])
    monkeypatch.setattr(u, "unhealthy", lambda *a, **k: (bad, len(bad)))
    for f in ("debt_vaults", "deep_scan"):
        if hasattr(u, f):
            monkeypatch.setattr(u, f, lambda *a: {})
    if hasattr(u, "deep_scan"):
        monkeypatch.setattr(u, "nearest", lambda *a: [])

    def pick(state, account, vault, now):
        tried.append(account)
        return {"coll_vault": A(0xC0), "repay": 10 ** 9, "yield": 10 ** 9, "debt": debt_of(account), "coll": u.WETH, "dec": 6}, ""
    monkeypatch.setattr(u, "pick_collateral", pick)
    monkeypatch.setattr(u, "simulate", simulate)
    monkeypatch.setattr(u, "gas_of", lambda d: (500_000, "estimate"))
    monkeypatch.setattr(u, "eth_price", lambda s, t: price)
    return tried


def good_sim(state, account, vault, pick, now, deadline, reverts):
    return {"route": [], "repay": pick["repay"], "profit": 5 * 10 ** 6, "data": b"\x01"}


def test_euler_hyperevm_usdt0_does_not_fill_all_the_slots(monkeypatch):
    """依頼を出せない USDT0 の大口が 4 人いても、5 人目の USDC の清算を次の回に試す。依頼の出る人は毎回先に試す。"""
    u = load("fb_liq_euler_hyperevm_f9bb")
    bad = [(A(i), u.VAULT, (1000 - i) * E18, 0.99) for i in range(1, 6)]
    tried = euler_step(u, monkeypatch, bad, lambda a: u.STABLES[0] if a == A(5) else u.USDT0, good_sim)
    state = {"deep": {"jobs": [], "chunk": 1, "refused": 0, "borrows": 0}}
    r1 = new_res()
    u._step(state, r1)
    assert tried == [A(1), A(2), A(3), A(4)] and "intents" not in r1
    for _ in range(3):                                      # 依頼の出る人は、後ろへ回さない
        del tried[:]
        r = new_res()
        u._step(state, r)
        assert tried[0] == A(5) and len(tried) == u.MAX_CANDIDATES and len(r["intents"]) == 1


def test_euler_hyperevm_repeated_refusals_do_not_fill_all_the_slots(monkeypatch):
    """毎回試す大口（借金 100 ドル以上）が 4 人とも断られ続けても、5 人目を試す。通信の失敗は「試した」に数えない。"""
    u = load("fb_liq_euler_hyperevm_f9bb")
    bad = [(A(i), u.VAULT, (1000 - i) * E18, 0.99) for i in range(1, 6)]
    kind = {"k": "rpc_denied"}

    def sim(state, account, vault, pick, now, deadline, reverts):
        reverts.append((kind["k"], "x"))
    tried = euler_step(u, monkeypatch, bad, lambda a: u.STABLES[0], sim)
    state = {"deep": {"jobs": [], "chunk": 1, "refused": 0, "borrows": 0}}
    u._step(state, new_res())
    kind["k"] = "sim_revert_swap"
    u._step(state, new_res())
    assert tried == [A(1), A(2), A(3), A(4)] * 2            # 通信の失敗の後は、同じ順のまま
    del tried[:]
    u._step(state, new_res())
    assert tried == [A(5), A(1), A(2), A(3)]


def test_euler_hyperevm_near_is_cut_by_days_not_by_ratio(monkeypatch):
    """割れるまでの日数が近い 13 人目（利率が高い）が、健全度の 12 人に押し出されない。"""
    u = load("fb_liq_euler_hyperevm_f9bb")
    slow, fast = A(0xA1), A(0xA2)
    who = {A(i): [slow, 1] for i in range(1, 13)}
    who[A(99)] = [fast, 1]
    ratio = {A(i): 1.01 + i / 1000 for i in range(1, 13)}
    ratio[A(99)] = 1.05

    def mc(calls):
        users = [decode(["address", "bool"], d[4:])[0] for _, d in calls]
        return [(True, encode(["uint256", "uint256"], [int(ratio[a] * 10 ** 6) * 10 ** 15, 10 ** 21])) for a in users]
    monkeypatch.setattr(u, "multicall", mc)
    vaults = {slow: {"rate": 1e-12}, fast: {"rate": 1e-7}}
    state = {"accounts": who, "active": {slow: 0, fast: 0}}
    u.unhealthy(state, vaults)
    assert len(state["near"]) == 12 and u.nearest(state, vaults)[0]["user"] == A(99)


@pytest.mark.parametrize("name", EULER)
def test_euler_outage_does_not_rest_the_borrower(name, monkeypatch):
    """ETH（HYPE）の価格が読めない回・試算が通信の失敗だけの回の後は、30 分休ませず次の回に試す。"""
    u = load(name)
    bad = [(A(1), u.VAULT, 1000 * E18, 0.5)]                # 0.5：hyperevm でも 30 分休む側の人
    state = {"deep": {"jobs": [], "chunk": 1, "refused": 0, "borrows": 0}}
    euler_step(u, monkeypatch, bad, lambda a: u.STABLES[0], good_sim, price=0.0)
    r = new_res()
    u._step(state, r)
    assert r["fail_kind"] == {"price_unreliable": 1} and state["skip"] == {}

    def lost(state, account, vault, pick, now, deadline, reverts):
        reverts.append(("rpc_denied", "rpc"))
    euler_step(u, monkeypatch, bad, lambda a: u.STABLES[0], lost)
    r = new_res()
    u._step(state, r)
    assert r["fail_kind"] == {"rpc_denied": 1} and state["skip"] == {}
    # 値段の分からない通貨・本物の取り消しは、今までどおり休む
    euler_step(u, monkeypatch, bad, lambda a: A(0x999), good_sim)
    u._step(state, new_res())
    assert state["skip"][A(1)] > time.time() + u.SKIP_FAIL_SEC - 60


# ---------- 29 fb_liq_euler_eth ----------

def eth_forms(u, monkeypatch, rows, native=1000.0):
    """rows＝[(形の名前, 満額での受け取りのドル, ガス)]。ガス単価 1 gwei・ETH 1000 ドルなので 100 万ガス ＝ 1 ドル。→ 見積もりを聞いた形の一覧"""
    asked, usdc = [], next(t for t, (_, k) in u.CHAINS["ethereum"]["cash"].items() if k == "usd")
    fs = [{"how": how, "route": [], "lender": None, "out": []} for how, _, _ in rows]
    q = {"user": A(1), "vault": A(9), "hf": 0.98, "usd": 100.0, "coll": A(2), "casset": A(3), "debt": usdc, "repay": 320, "yield": 330}
    pay, gas = {h: d for h, d, _ in rows}, {h: g for h, _, g in rows}
    monkeypatch.setattr(u, "quotes", lambda *a: ([dict(q)], None))
    monkeypatch.setattr(u, "forms", lambda *a: fs)
    monkeypatch.setattr(u, "plan", lambda c, q, rep, f, me: ([], usdc, []))
    monkeypatch.setattr(u, "simulate", lambda c, q, rep, f, count=None: (int(pay[f["how"]] * 10 ** 6) * rep // 320, None))
    monkeypatch.setattr(u, "run_data", lambda c, q, rep, f, mp, me=None, count=None: f["how"].encode() + b"|" + str(rep).encode())

    def rpc(chain, m, p, timeout=20):
        if m == "eth_gasPrice":
            return hex(10 ** 9)
        assert m == "eth_estimateGas"
        how = bytes.fromhex(p[0]["data"][2:]).split(b"|")[0].decode()
        asked.append(how)
        return hex(gas[how])
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "executor", lambda c: A(0xE0E0))
    return asked, {"ethereum": native}


def eth_res():
    return {**new_res(), "candidates": [], "heads": {"ethereum": 500}}


def test_euler_eth_picks_the_form_by_net_not_gross(monkeypatch):
    """受け取り 3.0 ドル・ガス 2.8 ドルの形と、受け取り 2.5 ドル・ガス 1.0 ドルの形：後の方を選ぶ（前は多い方だけを見積もり、下限 0.5 ドルを割って捨てた）。"""
    u = load("fb_liq_euler_eth")
    asked, px = eth_forms(u, monkeypatch, [("pool", 3.0, 2_800_000), ("loan", 2.5, 1_000_000), ("other", 0.9, 100_000)])
    res, vault = eth_res(), next(iter(u.SEEDS["ethereum"]))
    assert u.evaluate("ethereum", {}, res, {"user": A(1), "vault": vault, "hf": 0.98, "usd": 100.0}, 0, px) is True
    row = res["candidates"][0]
    assert row["how"] == "loan" and row["net_usd"] == pytest.approx(1.5 - u.L1_USD) and row["gas"] == 1_000_000 and "gas_guess" not in row
    assert res["intents"][0]["data"] == "0x" + b"loan|320".hex()
    assert sorted(asked) == ["loan", "pool"]                # ガスの見積もりは上位 2 案まで


def test_euler_eth_smaller_size_of_the_same_form_is_not_a_second_choice(monkeypatch):
    """同じ形の小さい額は、ガスが同じで受け取りが少ないだけ。2 案目に数えない（見積もりを無駄にしない）。"""
    u = load("fb_liq_euler_eth")
    asked, px = eth_forms(u, monkeypatch, [("pool", 3.0, 1_000_000)])
    res = eth_res()
    assert u.evaluate("ethereum", {}, res, {"user": A(1), "vault": next(iter(u.SEEDS["ethereum"])), "hf": 0.98, "usd": 100.0}, 0, px) is True
    assert asked == ["pool"] and res["candidates"][0]["repay"] == 320


def test_euler_eth_unsendable_find_is_not_a_win(monkeypatch):
    """番地を確かめていない金庫（依頼を出さない）の黒字は、他人の清算が来ても won_race にしない。依頼を出せたものは今までどおり勝ち。"""
    u = load("fb_liq_euler_eth")
    for vault, want in ((A(0xBAD), "lost_race"), (next(iter(u.SEEDS["ethereum"])), "won_race")):
        _, px = eth_forms(u, monkeypatch, [("loan", 2.5, 1_000_000)])
        st, res = {"acc": {A(1): vault}}, eth_res()
        assert u.evaluate("ethereum", st, res, {"user": A(1), "vault": vault, "hf": 0.98, "usd": 100.0}, 0, px) is True
        assert res["positive"] == 1 and bool(res.get("intents")) == (want == "won_race")
        u.judge("ethereum", st, res, {"blockNumber": hex(520), "transactionHash": "0x1", "address": vault}, A(5), A(1), 1)
        assert st["race"][want] == 1 and sum(st["race"].values()) == 1


def test_euler_eth_outage_does_not_rest_the_borrower(monkeypatch):
    """読み取りの失敗・ETH の価格の欠測だけの回の後は 30 分休ませない（間は 1 回だけ）。本物の赤字・取り消しは今までどおり休む。"""
    u = load("fb_liq_euler_eth")
    vault = next(iter(u.SEEDS["ethereum"]))
    p = {"user": A(1), "vault": vault, "hf": 0.9, "usd": 100.0}
    assert p["hf"] < u.FRESH_HF

    def turn(px):
        real = u.rpc
        monkeypatch.setattr(u, "rpc", lambda c, m, pr, timeout=20: hex(500) if m == "eth_blockNumber" else real(c, m, pr, timeout))
        monkeypatch.setattr(u, "scan", lambda *a: None)
        monkeypatch.setattr(u, "read", lambda *a: [p])
        st, now = {}, time.time()
        res = u.one_chain("ethereum", st, now, px)
        return res, st["wait"].get(A(1), now) - now
    _, px = eth_forms(u, monkeypatch, [("loan", 2.5, 1_000_000)])
    res, rest = turn({})                                    # 価格が読めない
    assert res["fail_kind"] == {"price_unreliable": 1} and rest < 60 and "intents" not in res
    monkeypatch.setattr(u, "simulate", lambda *a, **k: (None, "rpc_denied"))
    res, rest = turn(px)                                    # 試算が全部、通信の失敗
    assert res["fail_kind"] == {"rpc_denied": 1} and rest < 60
    monkeypatch.setattr(u, "quotes", down)
    res, rest = turn(px)                                    # 例外（通信の失敗）
    assert res["fail_kind"] == {"rpc_denied": 1} and rest < 60
    _, px = eth_forms(u, monkeypatch, [("loan", 0.5, 1_000_000)])
    res, rest = turn(px)                                    # 本物の赤字
    assert res["fail_kind"] == {"sim_negative": 1} and rest == u.BACKOFF_SEC


# ---------- 31 fb_liq_fluid_arb・32 fb_liq_fluid_base・33 fb_liq_fluid_eth ----------

@pytest.mark.parametrize("name", ["fb_liq_fluid_arb", "fb_liq_fluid_base", "fb_liq_fluid_eth"])
def test_fluid_short_log_does_not_drop_the_rest(name, monkeypatch):
    """ログは出来事の名前だけで集めるので、知らない契約の短いログも混ざる。それで残りの清算の記録を落とさない。"""
    u = load(name)
    v = [A(7), u.NATIVE, u.USDC, 18, 6]
    good = {"address": v[0], "blockNumber": hex(105), "transactionHash": "0x2",
            "data": "0x" + encode(["address", "uint256", "uint256", "address"], [A(5), 1, 2, A(5)]).hex()}
    logs = [dict(good, address=A(0xBAD), transactionHash="0x1", data=d) for d in ("0x", "0x" + "00" * 40)] + [good]
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: logs if m == "eth_getLogs" else down())
    monkeypatch.setattr(u, "look", lambda *a: [])
    st, res = {"vaults": [v], "first_block": 90, "fwd": 100}, new_res()
    u.study(st, res, 110, 3000.0)
    assert st["fwd"] == 110 and st["race_cum"]["lost_race"] == 1 and st["replay_cum"] == {"bad_log": 2, "same_block": 1}
    assert [t["tx"] for t in st["takes"]] == ["0x2"]


@pytest.mark.parametrize("name", ["fb_liq_fluid_arb", "fb_liq_fluid_base"])
def test_fluid_buys_the_debt_by_the_forward_quote(name, monkeypatch):
    """返す通貨を買う道：売る向きだけ値段が良く、買う向きには中身の無いプール（手数料 100）を選ばない。見込みの利益も、買えた分だけで数える。"""
    u = load(name)
    debt, col, usdc = A(0x60), u.WETH, u.USDC              # 借金は 1 ドルの通貨（6 桁。現金には数えない）、担保は ETH
    v, usd_of = [A(7), u.NATIVE, debt, 18, 6], {debt: 1e-6, usdc: 1e-6, col: 3000 / E18}
    good, bad = A(0x500), A(0x100)
    fees = {frozenset((debt, usdc)): {500: good, 100: bad}, frozenset((col, usdc)): {500: A(0x501)}}

    def swap(a, b, fee, x):
        if fee not in fees.get(frozenset((a, b)), {}):
            return None
        rate = 1.0 if fee == 100 else 0.999
        out = int(x * usd_of[a] * rate / usd_of[b])
        return min(out, 10 * 10 ** 6) if fee == 100 and b == debt else out      # 手数料 100 のプールに、返す通貨は 10 ドル分しかない

    def mc(calls, block="latest"):
        out = []
        for _, d in calls:
            if d[:4] == u.S_LIQ:
                x = decode(["uint256", "uint256", "address", "bool"], d[4:])[0]
                out.append((False, u.RESULT + encode(["uint256", "uint256"], [int(x * 1e-6 * 1.05 / 3000 * E18), x])))      # 5% の割引
                continue
            assert d[:4] == u.S_QUOTE
            p, x = decode(["bytes", "uint256"], d[4:])
            a, p = "0x" + p[:20].hex(), p[20:]
            while p and x:
                fee, b, p = int.from_bytes(p[:3], "big"), "0x" + p[3:23].hex(), p[23:]
                x, a = swap(a, b, fee, x), b
            out.append((True, encode(["uint256"], [x])) if x else (False, b""))
        return out
    monkeypatch.setattr(u, "multi", mc)
    pools = {}
    for pair, fs in fees.items():
        a, b = sorted(pair)
        for fee, addr in fs.items():
            pools.update({f"uni-{fee}-{a}-{b}": addr, f"{a}-{b}-{fee}": addr, f"{b}-{a}-{fee}": addr})
    monkeypatch.setattr(u, "rpc", down)
    plans = u.plan({"pools": pools}, v, 10_000 * 10 ** 6, 3000.0)
    top = plans[0]
    assert [h[0] for h in top[3]][-1] == good and top[2] * usd_of[top[1]] == pytest.approx(10_000, rel=0.003)
    # 満額の案の見込み：担保 10,500 ドル × 買えた割合 − 借りる額。前は買えた割合を見ずに満額の担保で数えた
    paid = top[2] * usd_of[top[1]]
    sold = 10_500 * (1 if top[1] == col else 0.999)
    assert top[0] == pytest.approx(sold * paid * 0.999 / 10_000 - paid, abs=5) and all(h[0] != bad for p in plans if p[2] * usd_of[p[1]] > 20 for h in p[3])


def test_fluid_eth_first_request_goes_out_as_soon_as_the_contract_exists(monkeypatch):
    """共有の契約がまだ無い間に見つけた黒字は「送った」と記録しない。番地が届いたら、同じ利益でもすぐ 1 回目の依頼を出す。"""
    u = load("fb_liq_fluid_eth")
    v = [A(7), u.NATIVE, u.USDC, 18, 6]
    row = {"vault": v[0], "flash": u.USDC, "amount": 1, "profit_raw": 60 * 10 ** 6, "profit_usd": 60.0, "gas": 10 ** 6, "gas_usd": 1.0, "net_usd": 59.0}
    monkeypatch.setattr(u, "look", lambda vs, block="latest": [(v, E18, 5000 * 10 ** 6)])
    monkeypatch.setattr(u, "total_borrow", lambda *a: 10 ** 13)
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(10 ** 9))
    monkeypatch.setattr(u, "best_of", lambda *a, **k: (dict(row), (59.0, u.USDC, 1, [], [], 1)))
    monkeypatch.setattr(u, "run_data", lambda *a, **k: b"\x01")
    st, on = {"vaults": [v]}, {"me": None}
    monkeypatch.setattr(u, "executor", lambda: on["me"])

    def look_at(head):
        res = {**new_res(), "eth_usd": 3000.0}
        u.once(st, res, head)
        return res
    a = look_at(100)
    assert "intents" not in a and a["positive"] == 1
    on["me"] = A(0xE0E0)
    b, c = look_at(101), look_at(102)
    assert len(b["intents"]) == 1 and b["positive"] == 0            # 数えるのは 1 回のまま
    assert "intents" not in c and len(look_at(101 + u.RESEND_BLOCKS)["intents"]) == 1      # 出した後は今までどおり間をあける


def test_fluid_eth_only_the_withdraw_limit_retries_smaller(monkeypatch):
    """小さい額を続けて試すのは「引き出せる担保の上限」（11003）のときだけ。ほかの番号の断りでは試さない。"""
    u = load("fb_liq_fluid_eth")

    def refuse(code):
        tried = []

        def sim(v, p, eth_usd, gas_price, block="latest"):
            tried.append(p)
            inner = u.LIMIT + code.to_bytes(32, "big")
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + (u.E_STEP + encode(["uint256", "bytes"], [0, u.E_STEP + encode(["uint256", "bytes"], [2, inner])])).hex()})
        monkeypatch.setattr(u, "simulate", sim)
        monkeypatch.setattr(u, "plan", lambda *a: [(50.0 - i, u.USDC, 100 - i, [], [], 1) for i in range(6)])
        res = new_res()
        assert u.best_of({}, res, [A(7)], 100, 3000.0, 1)[0] is None
        return len(tried), res
    n, res = refuse(11003)
    assert n == 6 and res["limit_hit"] == 6 and res["reverts"] == {"0.2:" + u.LIMIT.hex(): 6}
    n, res = refuse(11001)
    assert n == 3 and "limit_hit" not in res and res["reverts"] == {"0.2:" + u.LIMIT.hex() + "(11001)": 3}


# ---------- 34 fb_liq_impermax_base・35 fb_liq_impermax_op・36 fb_liq_impermax_poly（同じ作り） ----------

IMPERMAX = ("fb_liq_impermax_base", "fb_liq_impermax_op", "fb_liq_impermax_poly")
LP_K = {"xr": E18, "p": (E18, E18 // 1000), "cs": 100 * E18, "rate": (0, 0), "acc": (0, 0), "vxr": E18, "r": (50 * E18, 50_000 * E18), "ts": 100 * E18, "fee": 30}
LP_OPEN = (15 * E18, 10 * E18, 0)                # 担保 15・借金 10（必要 15.27）→ 健全度 0.98


def lp_env(u, monkeypatch):
    """偽の池 2 つ・割れた口座 1 つ → (見る関数, 動かせる値)。"""
    cash = next(iter(u.CASH))
    monkeypatch.setattr(u, "MARKETS", tuple((f"0xc{i}", A(0xB0 + 2 * i), A(0xB1 + 2 * i), "v", "p", cash, A(9), 18, 18, False, 0, 1414210000000000000, 1080000000000000000,
                                             1040000000000000000, f"CASH/X{i}") for i in (0, 1)))
    monkeypatch.setattr(u, "VENUES", {})
    w = {"ts": 1000, "acc": {(0, A(1)): LP_OPEN, (1, A(2)): (16 * E18, 10 * E18, 0)}, "no_pool": set(), "me": A(0xE0E0)}
    monkeypatch.setattr(u, "markets", lambda idx, block="latest": ({i: dict(LP_K) for i in idx if i not in w["no_pool"]}, w["ts"], 1.0))
    monkeypatch.setattr(u, "accounts", lambda rows, block="latest": [w["acc"][r] for r in rows])
    row = {"net_usd": 5.0, "profit_raw": 10 ** 6, "gas_usd": 0.1, "side": 0, "repay": 1, "pay": 1, "venue": None}
    monkeypatch.setattr(u, "best_of", lambda *a, **k: (dict(row), None))
    monkeypatch.setattr(u, "run_data", lambda *a, **k: b"\x01")
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(1))
    monkeypatch.setattr(u, "executor", lambda: w["me"])
    st = {"reh_t": time.time()}

    def see(sec, full=True):
        w["ts"] += sec
        res = new_res()
        u.look(st, res, [(0, A(1)), (1, A(2))], w["ts"] // 2, full)
        return res
    return see, w, st


@pytest.mark.parametrize("name", IMPERMAX)
@pytest.mark.parametrize("how", ["account", "pool"])
def test_impermax_unread_account_is_not_gone(name, how, monkeypatch):
    """口座か池が一度読めなかっただけで、機会が消えたことにしない：戻った時に数え直さず、出し直さず、重点の一覧にも残す。"""
    u = load(name)
    see, w, st = lp_env(u, monkeypatch)
    a = see(0)
    assert a["positive"] == 1 and len(a["intents"]) == 1 and [0, A(1)] in st["hot"] and [1, A(2)] in st["hot"]
    if how == "account":
        w["acc"][(0, A(1))] = None
    else:
        w["no_pool"] = {0}
    b = see(5)
    assert "intents" not in b and "gone_block" not in st["episodes"][0] and [0, A(1)] in st["hot"] and st["hot"].count([1, A(2)]) == 1
    w["acc"][(0, A(1))], w["no_pool"] = LP_OPEN, set()
    c = see(5)
    assert c["positive"] == 0 and "intents" not in c and c["sim_positive_now"] == 1 and st["hot"].count([0, A(1)]) == 1
    w["acc"][(0, A(1))] = (0, 0, 0)                         # 本当に無くなった時は、今までどおり終わりにする
    see(5)
    assert "gone_block" in st["episodes"][0] and [0, A(1)] not in st["hot"]


@pytest.mark.parametrize("name", IMPERMAX)
def test_impermax_first_request_goes_out_as_soon_as_the_contract_exists(name, monkeypatch):
    u = load(name)
    see, w, st = lp_env(u, monkeypatch)
    w["me"] = None
    a = see(0)
    assert a["positive"] == 1 and "intents" not in a
    w["me"] = A(0xE0E0)
    b, c = see(5), see(5)
    assert len(b["intents"]) == 1 and b["positive"] == 0 and "intents" not in c and len(see(u.RESEND_SEC)["intents"]) == 1


@pytest.mark.parametrize("name", IMPERMAX)
def test_impermax_waits_for_a_new_block(name, monkeypatch):
    """ブロックが進んでいない間は、同じ答えになる重い試算をやり直さない。"""
    u = load(name)

    class Clock:
        now = 1000.0

        def time(self):
            return self.now

        def sleep(self, s):
            self.now += s
    clock, seen = Clock(), []
    monkeypatch.setattr(u, "time", clock)
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(500 + int(clock.now - 1000) // 6))      # 6 秒に 1 ブロック
    monkeypatch.setattr(u, "look", lambda state, res, rows, head, full: seen.append(head) or 0.99)
    monkeypatch.setattr(u, "follow", lambda *a: None)
    st = {"full_t": 999, "hot": [[0, A(1)]]}
    res = new_res()
    u._step(st, res)
    assert seen == sorted(set(seen)) and seen[:3] == [500, 501, 502] and res["looks"] == len(seen)
    # 依頼が出たら、次のブロックを待たずにすぐ渡す
    t = clock.now
    monkeypatch.setattr(u, "look", lambda state, res, rows, head, full: res.setdefault("intents", [1]) and 0.99)
    st["full_t"] = t
    u._step(st, new_res())
    assert clock.now == t


def lp_log(u, topic, user, blk):
    return {"address": u.MARKETS[0][1], "topics": [topic, T(A(5)), T(user), T(A(6))], "blockNumber": hex(blk), "transactionHash": "0x%x" % blk,
            "data": "0x" + encode(["uint256"] * 5, [1, 2, 3, 4, 5]).hex()}


@pytest.mark.parametrize("name", IMPERMAX)
def test_impermax_ended_episode_is_not_a_win(name, monkeypatch):
    """同じ口座の前の機会が終わった後の、見つけていない別の清算は勝ちに数えない。続いている機会・消えた時の清算は今までどおり勝ち。"""
    u = load(name)
    logs = [lp_log(u, u.T_LIQ, A(1), 5000), lp_log(u, u.T_LIQ, A(2), 5001), lp_log(u, u.T_LIQ, A(3), 5002)]
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: [x for x in logs if x["address"] in p[0]["address"]])
    st = {"fwd": 4900, "first_block": 4000, "episodes": [{"i": 0, "user": A(1), "block": 4100, "gone_block": 4200}, {"i": 0, "user": A(2), "block": 4100},
                                                         {"i": 0, "user": A(3), "block": 4100, "gone_block": 5001}]}
    res = new_res()
    u.follow(st, res, 5100)
    assert {t["user"]: t["race"] for t in st["takes"]} == {A(1): "lost_race", A(2): "won_race", A(3): "won_race"} and res["fail_kind"] == {"race_lost": 1}


@pytest.mark.parametrize("name", IMPERMAX)
def test_impermax_new_borrower_is_watched_at_once(name, monkeypatch):
    """借りた印で見つけた人は、次の全員の読み直し（5 分後）を待たずに次の回から見る。"""
    u = load(name)
    logs = [lp_log(u, u.T_BORROW, A(0x77), 5000), lp_log(u, u.T_BORROW, A(0x77), 5001)]
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: [x for x in logs if x["address"] in p[0]["address"]])
    st = {"fwd": 4900, "first_block": 4000, "hot": [[0, A(1)]]}
    u.follow(st, new_res(), 5100)
    assert A(0x77) in st["users"]["0"] and st["hot"] == [[0, A(1)], [0, A(0x77)]]


@pytest.mark.parametrize("name", IMPERMAX)
@pytest.mark.parametrize("venue", [None, A(77)])
def test_impermax_smaller_repay_borrows_less(name, venue, monkeypatch):
    """返す額を 90・50・25% に減らした案は、借りる額・買う額も減らした額で計算し直す（前は満額のまま買い、余りをもう一度売っていた）。"""
    u = load(name)
    lp_env(u, monkeypatch)
    if venue:
        monkeypatch.setattr(u, "VENUES", {u.MARKETS[0][0]: (venue,)})
    acc = (45 * E18, 0, 30_000 * E18) if venue else (5 * E18, 0, 3000 * E18)        # 借金は現金でない側
    got = [x for x in u.choices(0, dict(LP_K), acc, 0) if x[4] == venue and x[1] == 1]
    full = max(got, key=lambda x: x[2])
    assert len(got) == (4 if venue else 2)
    for g, side, rep, pay, v in got:
        assert pay == u.model(0, dict(LP_K), side, rep, v)[1] and (rep == full[2] or pay < full[3] * 0.92)


# ---------- 43 fb_liq_abra_weth_arb ----------

def test_abra_breaking_again_is_a_new_find(monkeypatch):
    """不足 → 健全 → 再不足：2 回目も新しい機会として数え、前の終わりから 5000 ブロックたっても、続いている間は消さない。"""
    u = load("fb_liq_abra_weth_arb")
    w = {"head": 10_000, "price": 101}
    monkeypatch.setattr(u, "market", lambda: (w["price"], 0, 0, (1, 1)))
    monkeypatch.setattr(u, "break_rate", lambda p, c, m: 100)            # 値段の係の値が 100 を超えると割れる
    monkeypatch.setattr(u, "refresh", lambda st: st.setdefault("pos", {A(1): [10 ** 20, E18]}))
    monkeypatch.setattr(u, "eth_usd", lambda: 3000.0)
    monkeypatch.setattr(u, "scan", lambda *a: [])
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex({"eth_blockNumber": w["head"], "eth_call": E18 // 100, "eth_estimateGas": 10 ** 6, "eth_gasPrice": 10 ** 7}[m]))
    st, total = {"users": [A(1)]}, 0

    def turn(blocks, price):
        w["head"], w["price"] = w["head"] + blocks, price
        r = u.step(st)
        assert r["errors"] == 0, r
        return r["positive"]
    total += turn(0, 101) + turn(10, 101)
    assert total == 1 and turn(10, 90) == 0 and st["episodes"][A(1)]["gone_block"] == 10_020
    total += turn(100, 101)
    assert total == 2 and st["episodes"][A(1)]["block"] == 10_120 and "gone_block" not in st["episodes"][A(1)]
    total += turn(5001, 101) + turn(10, 101)
    assert total == 2 and A(1) in st["episodes"]


def test_abra_win_needs_the_find_to_be_open():
    """終わった機会を、その後の別の清算の勝ちに数えない。再不足の間に届いた、前の機会の清算の印は前の機会の勝ちにし、いまの機会は残す。"""
    u = load("fb_liq_abra_weth_arb")
    st = {"users": [A(1), A(2), A(3)], "first_block": 50, "episodes": {
        A(1): {"block": 100, "net_usd": 1.0, "gone_block": 200}, A(2): {"block": 1000, "net_usd": 1.0, "past": [[100, 200]]}, A(3): {"block": 100, "net_usd": 1.0}}}
    res = new_res()
    u.judge(st, [(900, "0x1", A(1)), (199, "0x2", A(2)), (900, "0x3", A(3))], res)
    assert [t["race"] for t in st["takes"]] == ["lost_race", "won_race", "won_race"] and res["fail_kind"] == {"race_lost": 1}
    assert st["episodes"][A(2)]["block"] == 1000 and A(3) not in st["episodes"]


# ---------- 44 fb_liq_dolomite_arb・45 fb_liq_dolomite_bera ----------

DOLOMITE = ("fb_liq_dolomite_arb", "fb_liq_dolomite_bera")


@pytest.mark.parametrize("name", DOLOMITE)
def test_dolomite_every_taken_liquidation_is_counted(name, monkeypatch):
    """1 ブロックに清算が 7 件：勝ち負けは 7 件とも 1 回ずつ数え、重い再現だけ 6 件にする（前は 7 件目から記録ごと消えた）。"""
    u, tried = load(name), []
    logs = [{"topics": [u.T_LIQ, T(A(5)), T(A(100 + i))], "blockNumber": hex(900), "transactionHash": f"0x{i}", "data": "0x" + encode(["uint256"] * 4, [1, i, 2, 0]).hex()} for i in range(7)]
    monkeypatch.setattr(u, "get_logs", lambda frm, to, topics: logs if frm <= 900 <= to else [])
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: {"baseFeePerGas": "0x1"})
    monkeypatch.setattr(u, "attempt", lambda a, *k: tried.append(a[0]) or {"why": "no_route"})
    st, res = {"sfwd": 800, "first_block": 700, "accts": {}, "episodes": [{"key": A(106) + ":6", "block": 850}]}, new_res()
    u.study(st, res, 1000, 1.0)
    u.study(st, res, 1000, 1.0)
    assert st["race_cum"] == {"won_race": 1, "lost_race": 6, "unknown": 0} and res["fail_kind"] == {"race_lost": 6}
    assert [t["tx"] for t in st["takes"]] == [f"0x{i}" for i in range(7)] and len(tried) == 12 and st["replay_cum"] == {"no_route_back1": 6, "no_route_back20": 6}


def dolo_env(u, monkeypatch, spread=(True, encode(["uint256"], [5 * 10 ** 16]))):
    """借金 1000 ドル・担保 1100 ドルの口座 1 つ。返す通貨は換金できる 18 桁のもの、どちらも 1 ドル。"""
    owed, held = u.WETH, A(0x9E1D)
    monkeypatch.setattr(u, "prices", lambda ms, block="latest": {m: 10 ** 18 for m in ms})
    monkeypatch.setattr(u, "positions", lambda accts, block="latest": [[(1, owed, False, 1000 * E18), (2, held, True, 1100 * E18)]])
    monkeypatch.setattr(u, "multi", lambda calls, block="latest", override=None: [spread if d[:4] == u.S_SPREAD else (False, b"") for _, d in calls])
    return (A(1), "0"), owed, held


@pytest.mark.parametrize("name", DOLOMITE)
def test_dolomite_failed_spread_read_is_not_a_number(name, monkeypatch):
    """割引率の読み取りが取り消しになり、長い断り文句が返ったとき、その中身を割引率として使わない。"""
    u = load(name)
    text = bytes.fromhex("08c379a0") + encode(["string"], ["OracleAggregator: price is stale, try again later"])
    a, _, _ = dolo_env(u, monkeypatch, (False, text))
    with pytest.raises(u.RpcError) as e:
        u.attempt(a, 1, 2, 1.0, 1)
    assert e.value.err["message"] == "割引率が読めない"


def test_dolomite_bera_new_pool_is_found_without_a_restart(monkeypatch):
    """売り場が無かった組も、時間をおいて聞き直す：後から開いた売り場が、プロセスを再起動しなくても候補に入る。ある売り場は聞き直さない。"""
    u = load("fb_liq_dolomite_bera")
    a, b, opened, asked, clock = A(0xA1), A(0xB2), {}, [], {"t": 5000.0}
    key = lambda x, y, f: (min(x, y), max(x, y), f)  # noqa: E731

    def calls(cs, size, block="latest"):
        out = []
        for _, d in cs:
            k = decode(["address", "address", "uint24"], d[4:])
            asked.append((k[0].lower(), k[1].lower(), k[2]))
            out.append((True, encode(["address"], [opened.get(asked[-1], u.ZERO)])))
        return out
    monkeypatch.setattr(u, "spread_calls", calls)
    monkeypatch.setattr(u, "PAIRS", {})
    monkeypatch.setattr(u.time, "time", lambda: clock["t"])
    opened[key(a, u.WETH, 500)] = A(0x501)
    assert u.pools_for(a, b) == []
    n = len(asked)
    opened[key(a, b, 3000)] = A(0x3000)
    clock["t"] += 60
    assert u.pools_for(a, b) == [] and len(asked) == n                  # すぐには聞き直さない
    clock["t"] += 2 * 3600
    assert ((a, 3000, b), (A(0x3000),)) in u.pools_for(a, b)
    assert asked.count(key(a, u.WETH, 500)) == 1 and asked.count(key(a, b, 3000)) == 2


@pytest.mark.parametrize("second", ["empty", "down"])
def test_dolomite_bera_keeps_the_first_plan_when_the_finer_search_fails(second, monkeypatch):
    """売り場が浅くて細かく探し直す時、2 回目が空か通信の失敗でも、1 回目に見つけた案で試す。"""
    u = load("fb_liq_dolomite_bera")
    a, owed, held = dolo_env(u, monkeypatch)
    calls, ran = [], []

    def plans(x, y, unit, worth, block="latest"):
        calls.append((unit, worth))
        if len(calls) == 1:
            return [(10 * E18, 1, [(((x, 500, y), (A(0x501),)), 1)])]
        return [] if second == "empty" else down()
    monkeypatch.setattr(u, "best_plans", plans)
    monkeypatch.setattr(u, "simulate", lambda a, o, h, repay, legs, *k: ran.append((repay, legs)) or {"net_usd": 7.0})
    r = u.attempt(a, 1, 2, 1.0, 1)
    assert len(calls) == 2 and r["net_usd"] == 7.0 and ran == [(int(calls[0][1]), [(10_000, [A(0x501)])])]


# ---------- 46 fb_liq_fraxlend_hyperevm ----------

FRAX = {30_123_456: A(1), 4_000_900: A(2), 4_000_100: A(3)}        # ブロック → 借りた人
FRAX_TIP, FRAX_BORN = 54_650_000, 3_000_000


def frax_env(u, monkeypatch, width=10 ** 9):
    """契約が FRAX_BORN にできた偽の HyperEVM。width ブロックより広い記録の問い合わせは断る。broken＝{ブロック: 返す中身}。"""
    w = {"t": 1_000_000.0, "books": [], "logs": [], "broken": {}}
    monkeypatch.setattr(u.time, "time", lambda: w["t"])

    def multi(calls, block="latest"):
        w["books"].append(block)
        if block in w["broken"]:
            return w["broken"][block]
        if block < FRAX_BORN:
            return [(True, b""), (True, b"")]
        n = sum(1 for e in FRAX if e <= block)
        return [(True, encode(["uint256", "uint256"], [5, n * 100])), (True, encode(["uint256"], [n * 7]))]

    def rpc(m, p, timeout=20):
        assert m == "eth_getLogs"
        lo, hi = int(p[0]["fromBlock"], 16), int(p[0]["toBlock"], 16)
        w["logs"].append(hi - lo + 1)
        if hi - lo + 1 > width:
            raise RuntimeError(f"query exceeds max block range {width}")
        return [{"topics": [u.T_BORROW, T(a)], "data": "0x", "blockNumber": hex(b)} for b, a in FRAX.items() if lo <= b <= hi]
    monkeypatch.setattr(u, "multi", multi)
    monkeypatch.setattr(u, "rpc", rpc)
    st = {"who": []}

    def turn(sec=30):
        w["t"] += sec
        res = new_res()
        u.look_back(st, res, FRAX_TIP)
        return res
    return st, w, turn


def test_fraxlend_empty_answer_does_not_end_the_search(monkeypatch):
    """上端の過去の残高が一度空で返っただけなら、時間をおいて同じ所を聞き直して続ける（前は「契約ができる前」とみなして二度と探さなかった）。"""
    u = load("fb_liq_fraxlend_hyperevm")
    st, w, turn = frax_env(u, monkeypatch)
    w["broken"][FRAX_TIP] = [(False, b""), (False, b"")]
    turn()
    turn()
    assert w["books"] == [FRAX_TIP] and st["who"] == []             # すぐには聞き直さない
    w["broken"].clear()
    turn(900)
    for _ in range(10):
        turn()
    assert st["who"] == [A(1), A(2), A(3)] and st["seek"]["sig"] == [0, 0] and st["seek"]["hi"] < 4_000_100
    n = len(w["books"])                                             # 本当にだれも借りていない所まで来たら、聞き直しは 10 分に 1 回だけ
    for _ in range(40):
        turn()
    assert 1 <= len(w["books"]) - n <= 3 and set(w["books"][n:]) == {st["seek"]["hi"]}


def test_fraxlend_half_answer_is_a_failure(monkeypatch):
    """借入と担保の片方だけ短い答えは、0 ではなく読み取りの失敗：状態を変えず、次の回に同じ所を聞き直す。"""
    u = load("fb_liq_fraxlend_hyperevm")
    st, w, turn = frax_env(u, monkeypatch)
    w["broken"][FRAX_TIP] = [(True, encode(["uint256", "uint256"], [5, 300])), (False, b"")]
    res = turn()
    assert res["errors"] == 1 and st["seek"]["sig"] is None and st["seek"]["hi"] == FRAX_TIP
    w["broken"].clear()
    assert sum(turn()["errors"] for _ in range(10)) == 0 and st["who"] == [A(1), A(2), A(3)]


def test_fraxlend_search_narrows_to_what_the_provider_allows(monkeypatch):
    """記録の問い合わせを 500 ブロックまでしか受けない提供元でも、断られた幅を半分にして進む（前は 1000 のまま同じ所を聞き続けた）。"""
    u = load("fb_liq_fraxlend_hyperevm")
    st, w, turn = frax_env(u, monkeypatch, width=500)
    for _ in range(12):
        turn()
    assert st["who"] == [A(1), A(2), A(3)] and st["seek"]["sig"] == [0, 0]
    assert sum(x > 500 for x in w["logs"]) == 2 and w["logs"][0] > 500      # 断られるのは初めの 2 回だけ
