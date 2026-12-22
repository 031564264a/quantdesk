"""bots/fb_liq_moola_celo：Celo の Moola の清算の paper（12-22 オーナー依頼）。後半は anvil でバイトコードそのものを動かす。"""
import importlib.util
import json
import shutil
import socket
import subprocess
import time
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "bots/fb_liq_moola_celo"
E18 = 10 ** 18


def load():
    s = importlib.util.spec_from_file_location("moola_unit", D / "unit.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


u = load()
tool = lambda n: next((str(p) for p in (Path("/opt/tools") / n, Path.home() / ".foundry/bin" / n) if p.exists()), None) or shutil.which(n)  # noqa: E731
ANVIL, SOLC = tool("anvil"), tool("solc")


def solc(path):
    o = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(o)["contracts"].items()}


def test_gate_and_paper_only():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (D / "unit.py").read_text(encoding="utf-8")
    man = (D / "manifest.yaml").read_text(encoding="utf-8")
    assert check_code(src) == [] and u.NAME == D.name and u.RELAY.endswith("/paper/celo")
    assert u.EARNER in man and u.EVIDENCE_TX in man and u.POOL in man
    sol = (D / "contracts/Contract.sol").read_text(encoding="utf-8")
    assert sol == (D / "live/Contract.sol").read_text(encoding="utf-8")
    y = (D / "live/live.yaml").read_text(encoding="utf-8")
    assert f"[{u.POOL}, {u.MORPHO}, {u.VAULT}, {u.AAVE}, {u.CASH_POOL}, {u.CASH_FROM}, {u.CASH_TO}]" in y
    assert ai_live.static_check(sol, "liquidateAfterRelay") == []


def test_profit_ends_in_money_the_sender_accepts():
    """残るお金（USDT）が、送る係の換金できるお金の一覧にある。USDm は無い。"""
    from live import ai_live
    assert u.CASH_TO in ai_live.CASH["celo"] and u.CASH_FROM == u.USDM and u.USDM not in ai_live.CASH["celo"]
    assert {u.CASH_FROM, u.CASH_TO} <= set(u.CURVE_POOLS[u.CASH_POOL])


def test_celo_priced_oracle():
    base, native = u.base_and_native({u.USDM: int(22.4547 * E18), u.WNATIVE: E18}, E18)     # 12-22 の実際の値
    assert abs(base - 0.044534) < 1e-5 and native == pytest.approx(base)
    assert u.value_usd(100 * E18, 18, int(22.4547 * E18), E18, base) == pytest.approx(100)


def run_update(monkeypatch, gap, armed, net, taken):
    B = 1_000_000
    st = {"fwd": B + 5, "feed_last": B - gap}
    monkeypatch.setattr(u, "feed_updates", lambda s, r: [(B, 4469000, 1)])
    monkeypatch.setattr(u, "unhealthy", lambda s, limit=1.0: [("0xaa", 1, 1)] if armed else [])
    monkeypatch.setattr(u, "at_update", lambda *a: [{"user": "0xaa", "net_usd": net}])
    r = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
    u.timing(st, [{"block": B, "user": "0xaa"}] if taken else [], B + 5, 0.0, r)
    return r


def test_update_timing_is_kept_out_of_the_verified_profit(monkeypatch):
    r = run_update(monkeypatch, 270, True, 126.5, taken=False)
    assert r["est_net_usd"] == 0 and r["sim_positive_step"] == 0 and r["positive"] == 0 and r["timing"]["free_usd"] == 126.5 and r["timing"]["spray_usd"] > 0
    r = run_update(monkeypatch, 270, True, 126.5, taken=True)              # 同じブロックで他人が取った → 利益に数えない
    assert r["est_net_usd"] == 0 and r["sim_positive_step"] == 0 and r["timing"]["contested_usd"] == 126.5
    for gap, armed in ((150, True), (270, False)):                         # 時刻が外れた・準備できていなかった
        r = run_update(monkeypatch, gap, armed, 126.5, taken=False)
        assert r["est_net_usd"] == 0 and r["timing"]["ready"] == 0 and r["timing"]["liquidatable"] == 1


def test_reads_go_to_the_block_before_and_come_back():
    with u.at(16, {"0x1": {}}):
        assert u.AT == {"block": "0x10", "ov": {"0x1": {}}}
    assert u.AT == {"block": "latest", "ov": {}}


def test_curve_pool_is_used_as_second_hop(monkeypatch):
    ad = lambda a: encode(["address"], [a])  # noqa: E731

    def mc(calls):
        out = []
        for to, d in calls:
            if to == u.EVIDENCE_POOLS[0]:
                out.append((True, {u.S_FACTORY: ad("0x" + "fa" * 20), u.S_TOKEN0: ad(u.WNATIVE), u.S_TOKEN1: ad(u.USDT), u.S_FEE: encode(["uint256"], [100])}[d[:4]]))
            else:
                out.append((False, b""))
        return out
    monkeypatch.setattr(u, "multicall", mc)
    r = u.find_routes(u.WNATIVE, u.USDM, u.load_venues({}, 1.0))
    assert [[u.EVIDENCE_POOLS[0], 0, u.USDT], [next(iter(u.CURVE_POOLS)), 5, u.USDM]] in r


def fake_market(monkeypatch, split_gain):
    """返済 r・割合 b で利益が決まる偽の市場。試した (返済, 割合) を記録する。"""
    tried = []

    def call(to, data, frm=None, override=None):
        a = decode(["(address,uint256,address)", "uint8", "address", "address", "address", "uint256", u.PATHS, "uint256"], data[4:])
        r, bps = a[5] / E18, a[6][2]
        assert bool(a[6][1]) == bool(bps)
        best = 6850 if bps else 5500
        p = 0.05 * r * (1 - r / best / 2) + ((split_gain - abs(bps - 2000) / 100) if bps else 0)
        tried.append((round(r), bps))
        if p <= 0:
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + u.sel("SwapShort(uint256,uint256)").hex() + "00" * 64})
        return encode(["uint256"], [int(p * E18)])
    monkeypatch.setattr(u, "call", call)
    return tried


MAIN = [[u.EVIDENCE_POOLS[0], 0, u.USDT], [next(iter(u.CURVE_POOLS)), 5, u.USDM]]


def sim_big(debt=41168, route=None, coll=u.WNATIVE):
    st = {"routes": {f"{coll}|{u.USDM}": {"t": 0, "r": [route or MAIN]}}}
    return u.simulate(st, "0x" + "aa" * 20, {"coll": coll, "debt": u.USDM, "amount": debt * E18, "debt_dec": 18, "debt_usd": float(debt)}, 0, time.time() + 60, [])


def test_simulate_picks_the_better_of_one_and_two_paths(monkeypatch):
    fake_market(monkeypatch, 30)
    b = sim_big()
    assert b["split"][1] == 2000 and round(b["amount"] / E18) == 6850 and b["profit"] > b["one_path_profit"]
    info = u.split_info(b, {"debt_dec": 18})
    assert info["split_bps"] == 2000 and info["repay"] == 6850 and info["one_path_profit"] == pytest.approx(137.5)
    fake_market(monkeypatch, -200)                              # 分けると損なら 1 本のまま
    b = sim_big()
    assert b["split"] is None and round(b["amount"] / E18) == 5500 and u.split_info(b, {"debt_dec": 18})["split_bps"] == 0


def test_two_paths_only_for_large_celo_and_disjoint_pools(monkeypatch):
    tried = fake_market(monkeypatch, 30)
    assert sim_big(debt=900)["split"] is None and all(bps == 0 for _r, bps in tried)       # 小口
    assert sim_big(coll=u.EURM)["split"] is None                                             # 測っていない担保
    shared = [[u.EVIDENCE_POOLS[1], 0, u.WETH], [u.EVIDENCE_POOLS[2], 0, u.USDT], [next(iter(u.CURVE_POOLS)), 5, u.USDM]]
    assert sim_big(route=shared)["split"] is None                                            # 1 本目と同じプール
    assert max(u.sizes_for({"amount": 9000 * E18, "debt_usd": 9000.0})) == 4500 * E18        # 借入の半分を超えて借りない


def test_rpc_down_keeps_required_keys(monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("refused")))
    r = u.step({})
    assert r["errors"] == 1 and r["sim_positive_step"] == 0 and r["fail_kind"] == {"rpc_denied": 1}


@pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")
def test_bytecode_swaps_through_curve_and_reverts_when_short(monkeypatch):
    art = solc(D / "contracts/Contract.sol")["AaveForkLiquidator"]
    assert "0x" + art["bin-runtime"] == u.RUNTIME
    m = solc(D / "contracts/test/Mocks.sol")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"

    def rpc(method, params, timeout=20):
        j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=timeout).json()
        if "error" in j:
            raise u.RpcError(j["error"])
        return j["result"]
    try:
        for _ in range(100):
            try:
                me = rpc("eth_accounts", [])[0]
                break
            except requests.ConnectionError:
                time.sleep(0.1)

        def tx(data, to=None):
            r = None
            h = rpc("eth_sendTransaction", [{"from": me, "data": data, "gas": hex(8_000_000), **({"to": to} if to else {})}])
            while r is None:
                r = rpc("eth_getTransactionReceipt", [h])
            assert r["status"] == "0x1"
            return r["contractAddress"]
        new = lambda n, t=(), v=(): tx("0x" + m[n]["bin"] + encode(list(t), list(v)).hex())  # noqa: E731
        do = lambda to, sig, t, v: tx("0x" + (u.sel(sig) + encode(t, v)).hex(), to)  # noqa: E731
        coll, debt, atok, vtok = (new("Token", ("uint8",), (18,)) for _ in range(4))
        curve, pool = new("MockCurvePool", ("address", "address", "uint256"), (coll, debt, 10)), new("MockPool")
        for t, to in ((debt, curve), (debt, pool), (coll, pool)):
            do(t, "mint(address,uint256)", ["address", "uint256"], [to, 1000 * E18])
        do(vtok, "mint(address,uint256)", ["address", "uint256"], [me, 500 * E18])
        for t in (coll, debt):
            do(pool, "addReserve(address,uint256,address,address)", ["address", "uint256", "address", "address"], [t, 10 ** 8, atok, vtok])
        do(pool, "setUnhealthy(address,bool)", ["address", "bool"], [me, True])
        monkeypatch.setattr(u, "rpc", rpc)
        monkeypatch.setattr(u, "POOL", pool)
        monkeypatch.setattr(u, "AAVE", pool)
        rpc("anvil_setCode", [u.FEED, u.feed_stub(4469000, 1000)[u.FEED_AGG]["code"]])
        rpc("anvil_setCode", [u.RELAYER, "0x60006000fd"])          # relay() が失敗しても清算に進む
        go = lambda amt, mp=0: decode(["uint256"], u.call(u.DRY_ADDR, u.liq_data(3, coll, debt, me, amt, [[curve, 5, debt]], mp), frm=u.DRY_OWNER, override=u.dry_override()))[0]  # noqa: E731
        got = go(100 * E18)
        assert got == 110 * E18 * 9990 // 10000 - 100 * E18 - 100 * E18 * 5 // 10000          # 担保 1.1 倍 − Curve 0.1% − 貸し手 0.05%
        with pytest.raises(u.RpcError) as e:
            go(100 * E18, got + 1)
        assert u.classify_revert(e.value) == ("sim_negative", "NotEnoughProfit")
        with pytest.raises(u.RpcError) as e:                       # 更新がまだなら先頭で取り消す
            u.call(u.DRY_ADDR, u.liq_data(3, coll, debt, me, 100 * E18, [[curve, 5, debt]], 0, 1001), frm=u.DRY_OWNER, override=u.dry_override())
        assert u.classify_revert(e.value)[1] == "NotUpdatedYet"

        # ---- 担保を 2 本に分けて売る（12-23）。1 本目は v2 型の浅いペア、2 本目は 中継の通貨 → 集中流動性 → Curve の 3 段
        mid, mid2 = (new("Token", ("uint8",), (18,)) for _ in range(2))
        pair = new("MockPair", ("address", "address"), (coll, debt))
        cl1 = new("MockCLPool", ("address", "address", "uint256"), (coll, mid, E18 * 97 // 100))
        cl2 = new("MockCLPool", ("address", "address", "uint256"), (mid, mid2, E18))
        curve2 = new("MockCurvePool", ("address", "address", "uint256"), (mid2, debt, 10))
        for t, to in ((coll, pair), (debt, pair), (mid, cl1), (mid2, cl2), (debt, curve2)):
            do(t, "mint(address,uint256)", ["address", "uint256"], [to, 1000 * E18])
        do(pair, "sync()", [], [])
        one, two = [[pair, 3, debt]], ([cl1, 0, mid], [cl2, 0, mid2], [curve2, 5, debt])
        sim = lambda split, mp=0, route=one: decode(["uint256"], u.call(u.DRY_ADDR, u.liq_data(3, coll, debt, me, 100 * E18, route, mp, split=split), frm=u.DRY_OWNER, override=u.dry_override()))[0]  # noqa: E731

        def by_hand(bps):                                          # 契約と別に計算した利益
            allc = 110 * E18
            b = allc * bps // 10000
            x = (allc - b) * 997
            rate = lambda a, r: a * r // E18  # noqa: E731
            t0_is_coll = int(coll, 16) < int(mid, 16)
            m1 = rate(b, E18 * 97 // 100) if t0_is_coll else b * E18 // (10 ** 36 // (E18 * 97 // 100))
            return x * 1000 * E18 // (1000 * E18 * 1000 + x) + m1 * 9990 // 10000 - 100 * E18 - 100 * E18 * 5 // 10000
        single, split = by_hand(0), by_hand(6000)
        assert split > 0 and split > single
        with pytest.raises(u.RpcError) as e:                       # 1 本だと浅いペアで足りず、返済できずに取り消し
            sim(None)
        assert single < 0 and u.classify_revert(e.value) == ("sim_revert_swap", "SwapShort")
        assert sim((two, 6000)) == split
        with pytest.raises(u.RpcError) as e:                       # 最低利益に 1 足りないと取り消し
            sim((two, 6000), split + 1)
        assert u.classify_revert(e.value) == ("sim_negative", "NotEnoughProfit")
        for bad in ((two, 0), (two, 10000), ((), 6000), (two[:2], 6000), (two + ([curve2, 5, mid2],), 6000)):       # 割合・道の形の誤り
            with pytest.raises(u.RpcError) as e:
                sim(bad)
            assert u.classify_revert(e.value)[1] == "BadRoute"

        # 本物の取引として送る：利益は全部 owner へ、貸し手には手数料つきで返り、契約には何も残らない
        c = tx("0x" + art["bin"] + encode(["address"] * 8, [me, pool, u.ZERO, u.ZERO, pool] + [u.ZERO] * 3).hex())
        bal = lambda t, who: decode(["uint256"], u.call(t, u.S_BALANCE + u.addr_word(who)))[0]  # noqa: E731
        b_me, b_pool = bal(debt, me), bal(debt, pool)
        tx("0x" + u.liq_data(3, coll, debt, me, 100 * E18, one, split, split=(two, 6000)).hex(), c)
        assert bal(debt, me) - b_me == split
        assert bal(debt, pool) - b_pool == 100 * E18 + 100 * E18 * 5 // 10000          # 清算の返済 100 ＋ 借りた分の手数料
        assert [bal(t, c) for t in (coll, debt, mid, mid2)] == [0, 0, 0, 0]

        # ---- 残った利益を USDT（6 桁）に替えて受け取る（12-23）。利益は替えた後の額で数える
        usdt = new("Token", ("uint8",), (6,))
        cash, bad_cash = (new("MockCurvePool", ("address", "address", "uint256"), (debt, usdt, fee)) for fee in (10, 300))
        for t in (cash, bad_cash):
            do(usdt, "mint(address,uint256)", ["address", "uint256"], [t, 1000 * 10 ** 6])
        plain = sim((two, 6000))                                    # 替えないときの利益（上の取引でペアの残高が動いた後の値）
        monkeypatch.setattr(u, "CASH_FROM", debt)
        monkeypatch.setattr(u, "CASH_TO", usdt)
        monkeypatch.setattr(u, "CASH_POOL", cash)
        got6 = plain * 10 ** 6 // E18 * 9990 // 10000               # Curve 0.1%、6 桁に切り捨て
        after = got6 * 10 ** 12
        assert sim((two, 6000)) == after and 0 < after < plain
        with pytest.raises(u.RpcError) as e:                       # 替えた後の額で最低利益に届かなければ取り消し
            sim((two, 6000), after + 1)
        assert u.classify_revert(e.value) == ("sim_negative", "NotEnoughProfit")
        c = tx("0x" + art["bin"] + encode(["address"] * 8, [me, pool, u.ZERO, u.ZERO, pool, cash, debt, usdt]).hex())
        b_me = bal(debt, me)
        tx("0x" + u.liq_data(3, coll, debt, me, 100 * E18, one, after, split=(two, 6000)).hex(), c)
        assert bal(usdt, me) == got6 and bal(debt, me) == b_me      # USDT だけが増え、USDm は増えない
        assert [bal(t, c) for t in (coll, debt, mid, mid2, usdt)] == [0] * 5
        # 送る係の試し方（値段の口の中身と時刻だけを仮に替える）が、本物の契約で動く。更新がまだなら取り消し
        from live import feed_burst as fb
        api = type("A", (), {"OWNER": me, "rpc": staticmethod(lambda ch, m, p, timeout=0: rpc(m, p))})
        cfg = dict(fb.FEED_BURST[u.NAME], agg=u.FEED)
        now = int(rpc("eth_getBlockByNumber", ["latest", False])["timestamp"], 16)
        rpc("anvil_setCode", [u.FEED, fb.feed_stub(4469000, now)])
        ask = "0x" + u.liq_data(3, coll, debt, me, 10 * E18, one, 1, now + 1, (two, 6000)).hex()
        with pytest.raises(u.RpcError) as e:
            u.call(c, bytes.fromhex(ask[2:]), frm=me)
        assert u.classify_revert(e.value)[1] == "NotUpdatedYet"
        logs, gas = fb.simulate(api, cfg, c, ask, 4400000, now + 270)
        assert 100_000 < gas < fb.MAX_GAS and any(lg["address"] == c for lg in logs)          # 契約の Liquidated の印（偽のトークンは移動の印を出さない）
        fb.check_data(type("K", (), {"kec": staticmethod(u.kec)}), cfg, ask, now)
        with pytest.raises(RuntimeError, match="次の更新"):
            fb.check_data(type("K", (), {"kec": staticmethod(u.kec)}), cfg, ask, now + 180)
        monkeypatch.setattr(u, "CASH_POOL", bad_cash)               # 替えると 3% 減るプール：98% を割るので取り消し
        with pytest.raises(u.RpcError) as e:
            sim((two, 6000))
        assert u.classify_revert(e.value) == ("sim_revert_swap", "SwapShort")
    finally:
        p.terminate()
        p.wait()


def timed_world(monkeypatch, hf, debt=41000, plan=True, age=40):
    now = int(time.time())
    monkeypatch.setattr(u, "unhealthy", lambda st, lim=1.0: [(a, 1, int(h * E18)) for a, h in hf.items() if h < lim])
    monkeypatch.setattr(u, "call", lambda to, data, **k: b"".join(x.to_bytes(32, "big") for x in (8, 4469000, now - age, now - age, 8)))
    monkeypatch.setattr(u, "read_prices", lambda st: {u.USDM: 22 * E18, u.WNATIVE: E18})
    monkeypatch.setattr(u, "positions_of", lambda st, a: a)
    monkeypatch.setattr(u, "pick_pair", lambda pos, *a: {"coll": u.WNATIVE, "debt": u.USDM, "amount": debt * E18, "debt_usd": debt, "debt_dec": 18, "coll_usd": debt * 1.2})
    stubs, sims = [], []

    def sim(st, user, pair, *a):
        stubs.append(u.AT["ov"])
        sims.append(user)
        r = [["0x" + "11" * 20, 0, u.USDM]]
        return {"src": 3, "route": r, "amount": 6850 * E18, "profit": 170 * E18, "data": b"", "split": (r, 2000)} if plan else None
    monkeypatch.setattr(u, "simulate", sim)
    monkeypatch.setattr(u, "gas_of", lambda d: (1_900_000, "estimate"))
    return now - age, stubs, sims


def test_timed_request_waits_for_the_next_update(monkeypatch):
    A, B = "0x" + "aa" * 20, "0x" + "bb" * 20
    up, stubs, sims = timed_world(monkeypatch, {A: 1.0033, B: 0.8})             # B はもう割れているのに残っている口座：いつもの道が見る
    st, res = {"unit": E18}, {"fail_kind": {}, "errors": 0}
    u.timed(st, 100, time.time(), res)
    it = res["intents"][0]
    assert sims == [A] and it["opens_at"] == up + 270 and it["chain"] == "celo" and res["timed"]["near"] == 1
    from live import ai_live
    from live import feed_burst as fb
    assert it["data"][:10] == ai_live.selector_of((D / "live/Contract.sol").read_text(encoding="utf-8"), "liquidateAfterRelay")
    fb.check_data(ai_live, fb.FEED_BURST[u.NAME], it["data"], up)                # 送る係の確かめを通る中身
    price = int(4469000 * 0.9995 / 1.0033)
    assert abs(int(stubs[0][u.FEED_AGG]["code"][2:].split("7f")[2][:64], 16) - price) <= 1       # ちょうど割れる値段で選ぶ
    res2 = {"fail_kind": {}, "errors": 0}
    u.timed(st, 160, time.time() + 60, res2)
    assert len(sims) == 1 and res2["intents"][0]["opens_at"] == up + 270         # 10 分は選び直さない


def test_timed_request_is_not_made_for_dust_or_hopeless(monkeypatch):
    A = "0x" + "aa" * 20
    for kw, why in (({"hf": {A: 1.02}}, None), ({"hf": {A: 1.001}, "debt": 900}, None), ({"hf": {A: 1.001}, "plan": False}, "no_plan"), ({"hf": {A: 1.001}, "age": 265}, None)):
        timed_world(monkeypatch, **kw)
        res = {"fail_kind": {}, "errors": 0}
        u.timed({"unit": E18}, 100, time.time(), res)
        assert "intents" not in res and res["timed"].get("why") == why, kw
