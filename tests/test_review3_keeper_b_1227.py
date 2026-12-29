"""12-27 外部レビューの指摘の直し（組 keeper_b：清算・没収・償還などを「呼ぶと報酬が出る」13 単位）。ネットワークなし（RPC は全部偽物）。"""
import importlib.util
import json
from pathlib import Path

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
E18 = 10 ** 18


def load(name):
    spec = importlib.util.spec_from_file_location(name + "_review3kb", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def A(n):
    return "0x%040x" % n


def W(*xs):
    """32 バイトの語を並べる。"""
    return b"".join(int(x).to_bytes(32, "big") for x in xs)


def new_res():
    return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}


def down(*a, **k):
    raise RuntimeError("timed out")


# ---------- 89 fb_keeper_cooler_eth ----------

def cooler(monkeypatch, gas_price, hours, loans):
    """期限から hours 時間たった貸付（[(担保 gOHM, 貸し手の番号)]）だけの表で due を 1 回動かす。gOHM は 2.332 WETH で売れる。"""
    u = load("fb_keeper_cooler_eth")
    ts = 10 ** 9
    table = {f"{A(n + 1)}:0": [str(int(c * E18)), ts - int(hours * 3600), ln] for n, (c, ln) in enumerate(loans)}
    monkeypatch.setattr(u, "eth_usd", lambda: 1547.0)
    monkeypatch.setattr(u, "quote", lambda amount: (amount * 2332 // 1000, 3000))
    monkeypatch.setattr(u, "rpc", lambda me, p, timeout=20: hex(450_000 + 90_000 * len(decode(["address", "address[]", "uint256[]", "uint24", "uint256"], bytes.fromhex(p[0]["data"][10:]))[1])))

    def eth_call(tx, at=None, override=None):
        ks = decode(["address", "address[]", "uint256[]", "uint24", "uint256"], bytes.fromhex(tx["data"][10:]))[1]
        return W(sum(u.reward(int(table[f"{a}:0"][0]), ts - table[f"{a}:0"][1]) for a in ks) * 2332 // 1000)
    monkeypatch.setattr(u, "eth_call", eth_call)
    st, res = {}, new_res()
    u.due(st, res, table, {"timestamp": hex(ts), "number": hex(100)}, gas_price)
    sent = [decode(["address", "address[]", "uint256[]", "uint24", "uint256"], bytes.fromhex(i["data"][10:])) for i in res.get("intents") or []]
    return u, st, res, sent


def test_cooler_bundles_loans_that_are_red_alone(monkeypatch):
    """1 件ずつではガス 54 万に届かない 2 件（報酬は 1 件 約 40 万ガス分）も、同じ貸し手ならまとめて 63 万で済むので取る。"""
    u, st, res, sent = cooler(monkeypatch, 10 ** 10, 57.6, [(.1, 0), (.1, 0)])
    assert not u.ripe(E18 // 10, int(57.6 * 3600), 2.332, 1547.0, 10 ** 10)
    assert len(sent) == 1 and len(sent[0][1]) == 2 and res["positive"] == 1 and res["est_net_usd"] == pytest.approx(2.62, abs=.02) and res["waiting"] == [], res
    assert len(st["sent"]) == 2


@pytest.mark.parametrize("gas_price,hours,loans", [(10 ** 10, 57.6, [(.1, 0)]),                  # 1 件だけなら赤字のまま待つ
                                                   (10 ** 10, 57.6, [(.1, 0), (.1, 1)]),         # 貸し手が違えばまとめられない
                                                   (4 * 10 ** 9, 24, [(.1, 0), (.1, 0)]),        # まとめれば黒字でも、報酬の上限の 2 割にまだ届いていない（待つ決まりは変えない）
                                                   (3 * 10 ** 10, 57.6, [(.1, 0), (.1, 0)])])    # まとめても赤字
def test_cooler_small_loans_still_wait(monkeypatch, gas_price, hours, loans):
    _, _, res, sent = cooler(monkeypatch, gas_price, hours, loans)
    assert sent == [] and res["positive"] == 0 and res["opportunities"] == 0 and len(res["waiting"]) == len(loans)


def test_cooler_ripe_group_is_not_mixed_with_small_ones(monkeypatch):
    """取る時が来た組には、1 件では赤字の貸付を混ぜない（1 件でも先に取られると取引の全部が取り消しになる）。"""
    _, _, res, sent = cooler(monkeypatch, 10 ** 10, 57.6, [(2.0, 0), (.1, 0), (.1, 0)])
    assert len(sent) == 1 and [int(a, 16) for a in sent[0][1]] == [1] and len(res["waiting"]) == 2


def cooler_logs(monkeypatch, u, pays, stamp):
    """貸し手 1 番からの gOHM の送金 [(ブロック, 相手, 額)]。stamp：ブロックの時刻（None は読めない）。"""
    topic = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731

    def rpc(me, p, timeout=20):
        if me == "eth_getLogs":
            return [{"blockNumber": hex(b), "transactionHash": hex(b), "topics": [u.T_TRANSFER, topic(u.LENDERS[1]), topic(to)], "data": hex(amt)} for b, to, amt in pays]
        assert me == "eth_getBlockByNumber"
        if stamp.get(int(p[0], 16)) is None:
            raise u.RpcError({"message": "timed out"})
        return {"timestamp": hex(stamp[int(p[0], 16)])}
    monkeypatch.setattr(u, "rpc", rpc)


def test_cooler_payout_is_matched_to_the_loan(monkeypatch):
    """同じ貸し手の貸付 2 件が、別の相手に別の取引で取られた：額（担保と経過時間で決まる）で見分ける。いちばん早い送金を全部の貸付の勝者にしない。"""
    u = load("fb_keeper_cooler_eth")
    big, small = [str(2 * E18), 5000, 1], [str(E18), 40000, 1]
    pay = lambda row, t: u.reward(int(row[0]), t - row[1])  # noqa: E731
    cooler_logs(monkeypatch, u, [(950, A(0xAA), pay(small, 90000)), (952, A(0xBB), pay(big, 90024))], {950: 90000, 952: 90024})
    st, res = {"head": 940}, new_res()
    u.study(st, res, [("a:0", big), ("b:0", small)], 90100, 960)
    assert [(t["loan"], t["by"], t["block"]) for t in st["takes"]] == [("a:0", A(0xBB), 952), ("b:0", A(0xAA), 950)]
    assert st["race_cum"] == {"won_race": 0, "lost_race": 2, "unknown": 0}


def test_cooler_bundle_payout_belongs_to_every_loan_in_it(monkeypatch):
    """2 件を 1 つの取引で取られた：額は 2 件の合計。別の貸付（まだ表にある）への送金が先にあっても、合計に合う方を選ぶ。"""
    u = load("fb_keeper_cooler_eth")
    rows = [[str(2 * E18), 5000, 1], [str(E18), 40000, 1]]
    both = sum(u.reward(int(r[0]), 90000 - r[1]) for r in rows)
    cooler_logs(monkeypatch, u, [(949, A(0xAA), 7 * 10 ** 15), (950, A(0xBB), both)], {949: 89988, 950: 90000})
    st, res = {"head": 940}, new_res()
    u.study(st, res, [("a:0", rows[0]), ("b:0", rows[1])], 90100, 960)
    assert [t["by"] for t in st["takes"]] == [A(0xBB)] * 2 and st["takes"][0]["gohm"] == round(both / 1e18, 6)


def test_cooler_unclear_payout_is_unknown(monkeypatch):
    """額が合わない送金が 2 つ以上ある・時刻が読めない → だれが取ったか決めない（unknown）。"""
    u = load("fb_keeper_cooler_eth")
    row = [str(2 * E18), 5000, 1]
    for pays, stamp in (([(950, A(0xAA), 60 * 10 ** 15), (951, A(0xBB), 70 * 10 ** 15)], {950: 90000, 951: 90012}), ([(950, A(0xAA), 10 ** 15)], {})):
        cooler_logs(monkeypatch, u, pays, stamp)
        st, res = {"head": 940, "sent": {"a:0": {"t": 1, "block": 930}}}, new_res()
        u.study(st, res, [("a:0", row)], 90100, 960)
        assert st["race_cum"] == {"won_race": 0, "lost_race": 0, "unknown": 1} and "by" not in st["takes"][0] and res["fail_kind"] == {}


# ---------- 90 fb_keeper_curve_fees_eth ----------

def curve(monkeypatch):
    """集める時期（割合 1%）の FeeCollector。w["pool"]・w["held"]：溜まった手数料（None は読めない）。w["sim"]：試算の通信（"down" は時間切れ）。"""
    u = load("fb_keeper_curve_fees_eth")
    w = {"head": 1000, "epoch": 2, "fee": E18 // 100, "pool": {u.POOLS[0][0]: 60 * 10 ** 6}, "held": {}, "sim": "ok", "gas": 300_000, "logs": [], "receipts": {}}
    bad = (False, b"")

    def one(a, d):
        a, s = a.lower(), bytes(d[:4])
        x = {u.S_EPOCH: w["epoch"], u.S_FEE: w["fee"], u.S_SLOT0: int((1e12 / 1500) ** 0.5 * 2 ** 96), u.S_BAL: w["held"].get(a, 0), u.S_ADMIN: w["pool"].get(a, 0)}[s]
        return bad if x is None else (True, W(x))

    def rpc(me, p, timeout=20):
        if me == "eth_blockNumber":
            return hex(w["head"])
        if me == "eth_gasPrice":
            return hex(2 * 10 ** 8)
        if me == "eth_estimateGas":
            return hex(w["gas"]) if w["gas"] else down()
        if me == "eth_getLogs":
            return [x for x in w["logs"] if int(p[0]["fromBlock"], 16) <= int(x["blockNumber"], 16) <= int(p[0]["toBlock"], 16)]
        if me == "eth_getTransactionReceipt":
            return w["receipts"][p[0]]
        data = bytes.fromhex(p[0]["data"][10:])
        if p[0]["to"] == u.MULTICALL3:
            return "0x" + encode(["(bool,bytes)[]"], [[one(a, d) for a, d in decode(["bool", "(address,bytes)[]"], data)[1]]]).hex()
        if w["sim"] == "down":
            raise u.RpcError({"message": "timed out"})
        pools, coins, _ = decode(["address[]", "address[]", "uint256[]"], data)
        of = dict(u.POOLS)
        return "0x" + encode(["uint256[]"], [[sum(w["pool"].get(p, 0) or 0 for p in pools if c in of[p]) // 100 + (w["held"].get(c) or 0) // 100 for c in coins]]).hex()
    monkeypatch.setattr(u, "rpc", rpc)
    return u, w


@pytest.mark.parametrize("broken", [{"sim": "down"}, {"pool": None}, {"fee": None}])
def test_curve_unread_step_does_not_end_the_opportunity(monkeypatch, broken):
    """成功 → 読めない回（試算の時間切れ・プールの残高・割合）→ 成功：同じ機会なので計上は 1 回だけ。本当に無くなったら終わりにし、次に出たら新しく数える。"""
    u, w = curve(monkeypatch)
    keep, st, r = dict(w), {}, [None] * 5
    r[0] = u.step(st)
    w.update({k: ({u.POOLS[0][0]: None} if k == "pool" else v) for k, v in broken.items()}, head=1003)
    r[1] = u.step(st)
    assert "gone_block" not in st["episodes"][0] and "intents" not in r[1]
    w.update(keep, head=1006)
    r[2] = u.step(st)
    assert [x["positive"] for x in r[:3]] == [1, 0, 0] and r[2]["intents"] and len(st["episodes"]) == 1
    w.update({"pool": {}}, head=1009)                                          # 読めて 0 ＝だれかが集めた
    r[3] = u.step(st)
    assert st["episodes"][0]["gone_block"] == 1009
    w.update(keep, head=1012)
    r[4] = u.step(st)
    assert r[4]["positive"] == 1 and len(st["episodes"]) == 2 and json.dumps(st)


def test_curve_guessed_gas_does_not_end_the_opportunity(monkeypatch):
    """見積もりだけが読めず、目安のガス（45 万）で下限を割った回も、終わったとは決めない。"""
    u, w = curve(monkeypatch)
    w["pool"], st = {u.POOLS[0][0]: 15 * 10 ** 6}, {}
    r = [u.step(st)]
    for gas in (None, 300_000):
        w["gas"] = gas
        r.append(u.step(st))
    assert [x["positive"] for x in r] == [1, 0, 0] and r[1]["fail_kind"] == {"dust_skipped": 1} and "intents" not in r[1] and len(st["episodes"]) == 1


def test_curve_epoch_end_closes_even_if_a_pool_is_unread(monkeypatch):
    u, w = curve(monkeypatch)
    st = {}
    u.step(st)
    w.update({"epoch": 4, "fee": None, "pool": {u.POOLS[0][0]: None}}, head=1003)     # 時期の外では割合の関数が取り消しになる
    r = u.step(st)
    assert st["episodes"][0]["gone_block"] == 1003 and r["fail_kind"] == {"no_opportunity": 1}


@pytest.mark.parametrize("what", ["epoch", "fee"])
def test_curve_unread_collector_is_an_error(monkeypatch, what):
    """時期・割合が読めない回は「機会なし」ではなく読み取りの失敗と数える（月曜にずっと見えていないことに気づけるように）。"""
    u, w = curve(monkeypatch)
    w[what] = None
    r = u.step({})
    assert r["fail_kind"] == {"rpc_denied": 1} and r["errors"] == 1 and "intents" not in r


def curve_take(u, w, blk, coin, pool):
    """相手が pool の手数料を移して（None なら先に移してあった分だけを）集めた取引を足す。"""
    pad, tx = lambda a: "0x" + a[2:].rjust(64, "0"), hex(blk)
    move = [{"address": coin, "topics": [u.T_TRANSFER, pad(pool), pad(u.COLLECTOR)], "data": hex(10 ** 8)}] if pool else []
    for to, amt in ((A(0xAA), 500_000), (u.BURNER, 49_500_000)):
        w["logs"].append({"blockNumber": hex(blk), "transactionIndex": "0x1", "transactionHash": tx, "address": coin, "topics": [u.T_TRANSFER, pad(u.COLLECTOR), pad(to)], "data": hex(amt)})
    w["receipts"][tx] = {"logs": move + [{"address": coin, "topics": [], "data": "0x"}] + w["logs"][-2:]}


def test_curve_same_coin_from_another_pool_is_not_ours(monkeypatch):
    """USDC の依頼をプール 0 の分で出していた：同じ USDC でもプール 1 の分を取られたのは lost。プール 0 の分と、先に移してあった USDC は won。受領書が読めなければ unknown。"""
    u, w = curve(monkeypatch)
    st = {}
    u.step(st)
    assert st["episodes"][0]["block"] == 1000
    for blk, pool in ((1001, u.POOLS[1][0]), (1002, u.POOLS[0][0]), (1003, None), (1004, u.POOLS[0][0])):
        curve_take(u, w, blk, u.USDC, pool)
    w["receipts"]["0x3ec"] = None                                               # ブロック 1004 の受領書は読めない
    res = new_res()
    u.study(st, 1010, res, 1500.0)
    assert [t["race"] for t in st["takes"]] == ["lost_race", "won_race", "won_race", "unknown"] and res["fail_kind"] == {"race_lost": 1}
    assert st["race_cum"] == {"won_race": 2, "lost_race": 1, "unknown": 1}


def test_curve_pool_added_later_counts_from_its_own_block(monkeypatch):
    """続いている機会に後から足したプールは、足した後に取られた分だけが won。"""
    u, w = curve(monkeypatch)
    p0, p4 = u.POOLS[0][0], u.POOLS[4][0]                                       # USDC・USDT
    st = {}
    u.step(st)
    w.update({"head": 1005, "pool": {p0: 60 * 10 ** 6, p4: 60 * 10 ** 6}})
    assert u.step(st)["positive"] == 0 and len(st["episodes"]) == 1
    curve_take(u, w, 1003, u.USDT, p4)
    curve_take(u, w, 1007, u.USDT, p4)
    u.study(st, 1010, new_res(), 1500.0)
    assert [t["race"] for t in st["takes"]] == ["lost_race", "won_race"]


# ---------- 91 fb_keeper_fxusd_bid_eth ----------

def fxusd(monkeypatch, got, gas, gwei):
    """WBTC の金庫だけが開いている。got：道 → 残る USDC（最小単位）、gas：道 → 見積もり（"revert" は取り消し、None は通信の失敗）。"""
    u = load("fb_keeper_fxusd_bid_eth")
    asked = []

    def rpc(me, p, timeout=20):
        if me == "eth_blockNumber":
            return hex(1000)
        if me == "eth_gasPrice":
            return hex(int(gwei * 1e9))
        if me == "eth_getLogs":
            return []
        if len(p) == 2:
            return "0x" + W(int((1e12 / 1500) ** 0.5 * 2 ** 96)).hex()
        vault, _, amt, hops, _, _ = decode(u.TAKE_TYPES, bytes.fromhex(p[0]["data"][10:]))
        if vault != u.VAULTS[1][1]:
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + u.sel("NothingReceived()").hex()})
        route = next(i for i, x in enumerate(u.VAULTS[1][3]) if [list(h) for h in x] == [list(h) for h in hops])
        if me == "eth_estimateGas":
            asked.append(route)
            if gas[route] == "revert":
                raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + u.sel("SwapShort(uint256,uint256)").hex() + "0" * 128})
            return hex(gas[route]) if gas[route] else down()
        return "0x" + W(got[route]).hex()
    monkeypatch.setattr(u, "rpc", rpc)
    st = {"study_t": 9e18}
    return u, u.step(st), st, asked


def test_fxusd_below_the_floor_is_not_counted(monkeypatch):
    """受取 1.60・費用 1.10 ドル：ガス代の 1.5 倍（1.65）に届かず依頼は出せないので、黒字の実績にも入れない。"""
    u, r, st, _ = fxusd(monkeypatch, [1_600_000] * 3, [1_200_000] * 3, 1.1 / 1.8)
    c = next(x for x in r["candidates"] if x["vault"] == "WBTC")
    assert c["gas_usd"] == pytest.approx(1.1, abs=.001) and c["net_usd"] == pytest.approx(.5, abs=.001) and c["result"] == "under_floor"
    assert r["positive"] == r["sim_positive_step"] == r["sim_positive_now"] == 0 and r["est_net_usd"] == 0 and "intents" not in r and st["open"] == {}
    assert r["fail_kind"] == {"no_opportunity": 1, "dust_skipped": 1}
    r = fxusd(monkeypatch, [1_660_000] * 3, [1_200_000] * 3, 1.1 / 1.8)[1]       # 1.5 倍を越えれば、これまでどおり数えて頼む
    assert r["positive"] == len(r["intents"]) == 1


def test_fxusd_floor_never_exceeds_what_is_received():
    u = load("fb_keeper_fxusd_bid_eth")
    assert [u.min_profit_for(g, 100) for g in (149, 150, 151, 152)] == [None, None, 151, 151]     # 150 のとき下限 151 では必ず取り消しになる
    assert u.min_profit_for(0, 0) is None and u.min_profit_for(1, 0) == 1


def test_fxusd_picks_by_net_after_gas(monkeypatch):
    """受取がいちばん多い道（600、ガス 300 万）より、ガスを引いて多く残る道（595、120 万）を頼む。見積もりは上位 2 つの道まで。"""
    u, r, _, asked = fxusd(monkeypatch, [600 * 10 ** 6, 100 * 10 ** 6, 595 * 10 ** 6], [3_000_000, 1_200_000, 1_200_000], 10)
    c = next(x for x in r["candidates"] if x["vault"] == "WBTC")
    assert (c["route"], c["usdc"], c["gas"]) == (2, 595.0, 1_200_000) and sorted(asked) == [0, 2]
    hops = decode(u.TAKE_TYPES, bytes.fromhex(r["intents"][0]["data"][10:]))[3]
    assert [list(h) for h in hops] == [list(h) for h in u.VAULTS[1][3][2]]


def test_fxusd_falls_back_to_the_next_route(monkeypatch):
    """1 案目が見積もりで取り消されたら次の案。どちらも取り消しなら、黒字に数えず頼まない。通信の失敗だけなら、これまでどおり目安のガスで数える。"""
    got = [600 * 10 ** 6, 590 * 10 ** 6, 100 * 10 ** 6]
    _, r, _, _ = fxusd(monkeypatch, got, ["revert", 1_200_000, 1_200_000], 1)
    assert r["positive"] == 1 and next(x for x in r["candidates"] if x["vault"] == "WBTC")["route"] == 1
    _, r, _, asked = fxusd(monkeypatch, got, ["revert", "revert", 1_200_000], 1)
    assert r["positive"] == 0 and "intents" not in r and r["fail_kind"]["sim_negative"] == 1 and len(asked) == 2
    u, r, _, _ = fxusd(monkeypatch, got, [None] * 3, 1)
    c = next(x for x in r["candidates"] if x["vault"] == "WBTC")
    assert r["positive"] == 1 and (c["route"], c["gas"], c["gas_guess"]) == (0, u.GAS_GUESS, 1)


# ---------- 92 fb_keeper_liquidloans_pls ----------

def test_liquidloans_better_order_is_asked_again(monkeypatch):
    """同じ Vault の集まりでも、順番が変われば別の依頼（リカバリーモードでは順番で報酬が変わる）。同じ順番なら 60 秒か、報酬が 2 割増えるまで出し直さない。"""
    u = load("fb_keeper_liquidloans_pls")
    a, b, plan = A(1), A(2), [None]
    monkeypatch.setattr(u, "plan", lambda cands: plan[0])
    monkeypatch.setattr(u, "gas_of", lambda ids: (700_000, 0))
    monkeypatch.setattr(u, "rpc", lambda me, p, timeout=20: hex(10 ** 12))
    st, now, asked = {"open": {}}, {"cands": [a, b], "price": E18, "tcr": 14 * 10 ** 17}, []
    for t, ids, got in ((1000, [a, b], 1000), (1010, [a, b], 1000), (1020, [b, a], 1500), (1030, [b, a], 1600), (1040, [b, a], 1900), (1050, [b, a], 1900), (1101, [b, a], 1900)):
        plan[0], res = (ids, got * E18), new_res()
        u.take(st, res, now, 500, float(t))
        if "intents" in res:
            asked.append((t, [int(x, 16) for x in decode(["address[]", "uint256"], bytes.fromhex(res["intents"][0]["data"][10:]))[0]]))
    assert asked == [(1000, [1, 2]), (1020, [2, 1]), (1040, [2, 1]), (1101, [2, 1])]


def test_liquidloans_past_candidates_are_read_once(monkeypatch):
    """1 つ前のブロックで開いていた数は、清算された Vault の数だけ読み直さず、1 回読んだ候補と見比べる。"""
    u = load("fb_keeper_liquidloans_pls")
    ids, seen = [A(n) for n in range(1, 9)], []

    def look(vs, block="latest", at=None):
        seen.append((int(block, 16), at))
        return {"cands": ids[:5] if at is None else []}
    monkeypatch.setattr(u, "look", look)
    monkeypatch.setattr(u, "rpc", lambda me, p, timeout=20: {"timestamp": hex(7000)})
    assert u.known_since(ids, 100) == {"open_1_before": 5, "seen_ahead": 0} and seen == [(99, None), (99, 7000)]


def test_liquidloans_below_the_floor_is_not_counted(monkeypatch):
    """ガス代の 1.5 倍に届かず依頼を出せない分は、黒字の実績に入れない（1.5 倍に届けば、これまでどおり数えて頼む）。"""
    u = load("fb_keeper_liquidloans_pls")
    monkeypatch.setattr(u, "gas_of", lambda ids: (1_000_000, 0))
    monkeypatch.setattr(u, "rpc", lambda me, p, timeout=20: hex(10 ** 15))              # 払うのは 1.2 倍の 1,200 PLS
    now = {"cands": [A(1)], "price": E18, "tcr": 14 * 10 ** 17}
    for got, n in ((1790, 0), (1810, 1)):
        monkeypatch.setattr(u, "plan", lambda cands, got=got: (cands, got * E18))
        st, res = {"open": {}}, new_res()
        u.take(st, res, now, 500, 1000.0)
        assert res["positive"] == res["sim_positive_step"] == len(res.get("intents") or []) == len(st["open"]) == n
        assert res["fail_kind"] == ({} if n else {"dust_skipped": 1}) and res["candidates"][0]["net_usd"] > 500


# ---------- 93 fb_keeper_liquity2_eth ----------

def test_liquity2_unread_market_keeps_its_old_list(monkeypatch):
    """3 市場のうち 1 つの件数だけ読めない：空とみなさず前の一覧で見張り続け、60 秒後に読み直す。読めて 0 件なら 0 件にする。"""
    u = load("fb_keeper_liquity2_eth")
    count = {m[1]: n for m, n in zip(u.MARKETS, (2, 3, 1))}

    def multicall(calls, block="latest"):
        out = []
        for a, d in calls:
            if d[:4] == u.S_COUNT:
                out.append((False, b"") if count[a] is None else (True, W(count[a])))
            else:
                out.append((True, W(int(a, 16) % 10 ** 6 * 100 + int.from_bytes(d[4:36], "big") if d[:4] == u.S_ID_AT else 2 ** 96)))
        return out
    monkeypatch.setattr(u, "multicall", multicall)
    monkeypatch.setattr(u, "eth_usd", lambda: 1500.0)
    st, tm = {}, [m[1] for m in u.MARKETS]
    u.load_ids(st, 10_000)
    first = st["ids"]
    assert [len(p) for p in first] == [2, 3, 1]
    count[tm[1]] = None
    u.load_ids(st, 10_700)
    assert st["ids"] == first and st["nearest"]["wstETH"]["lowest_icr_pct"] is not None
    count[tm[1]], count[tm[2]] = 4, 0
    u.load_ids(st, 10_730)
    assert st["ids"] == first                                                          # まだ 60 秒たっていない
    u.load_ids(st, 10_761)
    assert [len(p) for p in st["ids"]] == [2, 4, 0]
    count[tm[1]] = 5
    u.load_ids(st, 10_900)
    assert [len(p) for p in st["ids"]] == [2, 4, 0]                                    # 全部読めた後は、これまでどおり 10 分ごと


def liquity2_step(monkeypatch, broken, weth, gas_price=10 ** 9):
    """broken：市場ごとの割れた id。weth：(市場, 頭の id) → owner に届く WETH。"""
    u = load("fb_keeper_liquity2_eth")
    monkeypatch.setattr(u, "load_ids", lambda st, now: st.update(ids=broken))
    monkeypatch.setattr(u, "find_broken", lambda ids, block="latest": (broken, ["", "", ""]))
    monkeypatch.setattr(u, "eth_usd", lambda: 1500.0)
    monkeypatch.setattr(u, "simulate", lambda i, ids, block="latest": int(weth[(i, ids[0])] * E18))
    monkeypatch.setattr(u, "gas_of", lambda i, ids: (1_000_000, 0))
    monkeypatch.setattr(u, "study", lambda *a: None)
    monkeypatch.setattr(u, "rpc", lambda me, p, timeout=20: hex(gas_price if me == "eth_gasPrice" else 1000))
    st = {}
    return u, u.step(st), st


def test_liquity2_asks_the_most_profitable_first(monkeypatch):
    """依頼は 3 件まで。市場の並び順ではなく、純益の大きい順に出す（4 件目がいちばん大きい例）。"""
    ids = [str(n) for n in range(1, 38)]
    u, r, _ = liquity2_step(monkeypatch, [ids[:36], ids[36:], []], {(0, "1"): .1, (0, "13"): .2, (0, "25"): .3, (1, "37"): 1.0})
    asked = [decode(["uint256", "uint256[]", "uint256"], bytes.fromhex(i["data"][10:])) for i in r["intents"]]
    assert [(a[0], a[1][0]) for a in asked] == [(1, 37), (0, 25), (0, 13)] and r["positive"] == r["sim_positive_now"] == 4


def test_liquity2_below_the_floor_is_not_counted(monkeypatch):
    """ガス代 0.001 WETH の 1.5 倍に届かない 0.0014 は、依頼を出せないので黒字に数えない。"""
    for got, n in ((.0014, 0), (.0016, 1)):
        _, r, st = liquity2_step(monkeypatch, [["1"], [], []], {(0, "1"): got})
        assert r["positive"] == r["sim_positive_now"] == len(r.get("intents") or []) == len(st["open"]) == n
        assert r["fail_kind"] == ({} if n else {"dust_skipped": 1})


def test_liquity2_already_taken_trove_is_not_broken(monkeypatch):
    """一覧（10 分ごと）には、先にほかの人に清算されて閉じた Trove が残っていることがある。同じ市場でほかの Trove が割れていても、閉じた方は割れたと数えない。"""
    u = load("fb_keeper_liquity2_eth")
    status = {"1": 3, "2": 1, "3": 1, "4": 1, "5": 3}                                  # 1・5 は清算済み。いま割れているのは 2 だけ

    def multicall(calls, block="latest"):
        now, out = dict(status), []
        for a, d in calls:
            if d[:4] == u.S_BATCH:
                hit = [t for t in decode(["uint256[]"], d[4:])[0] if t == 2]
                now.update({str(t): 3 for t in hit})
                out.append((True, b"") if hit else (False, u.NOTHING))
            else:
                assert d[:4] == u.S_STATUS
                out.append((True, W(now[str(int.from_bytes(d[4:36], "big"))])))
        return out
    monkeypatch.setattr(u, "multicall", multicall)
    assert u.find_broken([["1", "2", "3"], ["4", "5"], []]) == ([["2"], [], []], ["", "", ""])


# ---------- 90〜93 の 4 単位：依頼が先、相手の記録は後 ----------

CURVE, FXUSD, LOANS, TROVES2 = "fb_keeper_curve_fees_eth", "fb_keeper_fxusd_bid_eth", "fb_keeper_liquidloans_pls", "fb_keeper_liquity2_eth"


def with_request(monkeypatch, name):
    """黒字の機会がずっと続く状態の単位。→ (u, 相手の記録を読む間隔)"""
    if name == CURVE:
        u = curve(monkeypatch)[0]
        return u, u.STUDY_EVERY_SEC
    if name == FXUSD:
        u = fxusd(monkeypatch, [600 * 10 ** 6] * 3, [1_200_000] * 3, 1)[0]
    elif name == TROVES2:
        u = liquity2_step(monkeypatch, [["1"], [], []], {(0, "1"): 1.0})[0]
    else:
        u = load(LOANS)
        monkeypatch.setattr(u, "load_ids", lambda st, now: st.update(ids=[A(1)]))
        monkeypatch.setattr(u, "look", lambda ids, block="latest", at=None: {"ts": 1, "price": E18, "tcr": 14 * 10 ** 17, "lowest": 10 ** 18, "cands": [A(1)]})
        monkeypatch.setattr(u, "plan", lambda cands: (cands, 10 ** 6 * E18))
        monkeypatch.setattr(u, "gas_of", lambda ids: (700_000, 0))
        monkeypatch.setattr(u, "rpc", lambda me, p, timeout=20: hex(10 ** 12 if me == "eth_gasPrice" else 1000))
    return u, u.STUDY_SEC


@pytest.mark.parametrize("name", [CURVE, FXUSD, LOANS, TROVES2])
def test_request_is_returned_before_the_takers_history(monkeypatch, name):
    """依頼が出た回は、相手の記録（取られた 1 件ごとに過去のブロックを何度も試す単位もある）を後に回して先に返す。依頼が無い回か、最後に読んでから間隔の 2 倍で読む。"""
    u, every = with_request(monkeypatch, name)
    now, read = [2 * 10 ** 9], []
    monkeypatch.setattr(u, "study", lambda *a: read.append(now[0]))
    monkeypatch.setattr(u.time, "time", lambda: float(now[0]))
    t0, st, asked = now[0], {"study_t": now[0] - every, "fwd": 1}, []
    while now[0] < t0 + 4 * every:
        r = u.step(st)
        assert r["errors"] == 0 and r["sim_positive_now"] == 1, r
        if "intents" in r:
            asked.append(now[0])
        now[0] += 30
    assert asked[0] == t0 and t0 not in read, read
    assert read and max(b - a for a, b in zip([t0 - every, *read], read)) <= 2 * every
    assert all(t not in asked or t - max([t0 - every, *[x for x in read if x < t]]) >= 2 * every for t in read)


# ---------- 94 fb_keeper_lusd_eth・96 fb_keeper_musd_mezo（どちらも Liquity v1 型。コードは単位ごとに別） ----------

LUSD, MUSD = "fb_keeper_lusd_eth", "fb_keeper_musd_mezo"


def troves(monkeypatch, name, cr):
    """偽の Trove の市場（値段 1,000 ドル・負債は全部 2,000）。cr：番地 → 健全度（%。None は閉じた）。bad：残高だけ読めない番地。status：getTroveStatus の答え（既定は 1 か 3）。"""
    u = load(name)
    w = {"head": 100, "now": 50_000.0, "cr": dict(cr), "bad": set(), "status": {}, "gas_price": 10 ** 9, "weth": E18 // 5, "out": 200 * 10 ** 6, "down": False, "blind": False}

    def read_many(calls):
        rank, out = sorted((a for a, x in w["cr"].items() if x), key=lambda a: w["cr"][a]), []
        for _, d in calls:
            s, a = bytes(d[:4]), "0x" + bytes(d[16:36]).hex()
            x, coll = w["cr"].get(a), 2000 * E18 * (w["cr"].get(a) or 0) // 100 // 1000
            if s == u.S_FETCH:
                out.append(None if w["blind"] else W(1000 * E18))
            elif s in (u.S_GETLAST, u.S_GETPREV):
                i = 0 if s == u.S_GETLAST else rank.index(a) + 1
                out.append(W(int(rank[i], 16) if i < len(rank) else 0))
            elif s == u.S_ICR:
                out.append(W(x * 10 ** 16 if x else 2 ** 256 - 1))
            elif s == u.S_DEBTCOLL:
                debt = 2000 * E18 if x else 0
                out.append(None if a in w["bad"] else W(debt, coll, 0, 0) if name == LUSD else W(coll, debt, 0, 0, 0, 0))
            else:
                assert s == u.sel("getTroveStatus(address)")
                out.append(W(w["status"].get(a, 1 if x else 3)))
        if w["down"] and s == u.sel("getTroveStatus(address)"):
            raise u.RpcError({"message": "timed out"})
        return out
    monkeypatch.setattr(u, "read_many", read_many)
    monkeypatch.setattr(u, "simulate", lambda a, feed_price=None: (w["weth"], w["out"], {}) if name == LUSD else (w["weth"], {}))
    monkeypatch.setattr(u, "rpc", lambda me, p, timeout=20: hex({"eth_blockNumber": w["head"], "eth_estimateGas": 700_000, "eth_gasPrice": w["gas_price"]}[me]))
    monkeypatch.setattr(u.time, "time", lambda: w["now"])
    st = {}

    def go(**kw):
        w.update({"head": w["head"] + 5, "now": w["now"] + 60, **kw})
        return u.step(st)
    return u, w, st, go


@pytest.mark.parametrize("name", [LUSD, MUSD])
def test_trove_unread_once_is_not_gone(monkeypatch, name):
    """割れた 3 人のうち 2 人目の残高だけ読めない：消えたとみなさず見張りを続け、次に読めても機会・黒字を数え直さない。3 人目の試算も続ける。清算された時だけ勝敗を付ける。"""
    a, b, c = A(1), A(2), A(3)
    u, w, st, go = troves(monkeypatch, name, {a: 103, b: 105, c: 107, A(4): 200})
    r = go()
    assert (r["opportunities"], r["positive"]) == (3, 3)
    none = {"won_race": 0, "lost_race": 0, "unknown": 0}
    for kw in ({"bad": {b}}, {"bad": {b}, "down": True}):                      # 読み直しの通信ごと落ちても同じ
        r = go(**kw)
        assert r["race_cum"] == none and r["sim_positive_now"] == 2 and "gone" not in st and set(st["watch"]) == {a, b, c, A(4)} and r["errors"] == 0, r
    r = go(bad=set(), down=False)
    assert (r["opportunities"], r["positive"], r["sim_positive_now"]) == (0, 0, 3) and r["race_cum"] == none
    r = go(cr={a: 103, b: None, c: 107, A(4): 200})
    assert r["race_cum"] == {**none, "won_race": 1} and st["gone"][-1]["trove"] == b and b not in st["watch"]


@pytest.mark.parametrize("name", [LUSD, MUSD])
def test_trove_pushed_out_of_the_six_is_not_gone(monkeypatch, name):
    """見るのは下から 6 人だけ：健全なまま順位が上がった人は黙って外す（unknown に数えない）。割れたまま押し出された人は見張りを続け、戻っても数え直さない。"""
    u, w, st, go = troves(monkeypatch, name, {A(n): 100 + 10 * n for n in range(2, 8)})
    go()
    r = go(cr={A(n): 100 + 10 * n for n in range(2, 8)} | {A(1): 115}, now=w["now"] + 700)
    assert r["race_cum"] == {"won_race": 0, "lost_race": 0, "unknown": 0} and "gone" not in st and A(7) not in st["watch"] and A(1) in st["watch"]
    r = go(cr={A(1): 108, **{A(n): 200 for n in range(2, 8)}})
    assert (r["opportunities"], r["positive"]) == (1, 1)
    r = go(cr={A(1): 108, **{A(n): 101 for n in range(11, 17)}}, now=w["now"] + 700)
    assert r["positive"] == 6 and r["race_cum"]["won_race"] == 0 and st["watch"][A(1)]["positive_block"]
    r = go(cr={A(1): 108, A(2): 200}, now=w["now"] + 700)
    assert r["positive"] == r["opportunities"] == 0 and r["sim_positive_now"] == 1 and r["race_cum"]["won_race"] == 6


@pytest.mark.parametrize("name", [LUSD, MUSD])
@pytest.mark.parametrize("how,race", [(2, "unknown"), (4, "unknown"), (3, "won_race")])
def test_trove_closed_by_its_owner_is_not_a_race(monkeypatch, name, how, race):
    """割れて黒字を見ていた Trove でも、持ち主の返済（2）・償還（4）で閉じたなら競争の勝敗に数えない。清算（3）だけ数える。"""
    u, w, st, go = troves(monkeypatch, name, {A(1): 105, A(2): 200})
    go()
    r = go(cr={A(1): None, A(2): 200}, status={A(1): how})
    assert r["race_cum"] == {**{"won_race": 0, "lost_race": 0, "unknown": 0}, race: 1} and list(st["watch"]) == [A(2)]


@pytest.mark.parametrize("name", [LUSD, MUSD])
def test_trove_unread_price_is_an_error(monkeypatch, name):
    """係の値段が読めない回は「機会なし」ではなく読み取りの失敗と数える（ずっと見えていないことに気づけるように）。見張りの記録はそのまま。"""
    u, w, st, go = troves(monkeypatch, name, {A(1): 105, A(2): 200})
    go()
    was = json.dumps(st["watch"])
    r = go(blind=True)
    assert r["fail_kind"] == {"rpc_denied": 1} and r["errors"] == 1 and json.dumps(st["watch"]) == was and "race_cum" not in r


def test_lusd_two_floors_together_cover_the_gas(monkeypatch):
    """WETH 0.01（10 ドル）＋ 200 USDC、ガス代 160 ドル：9 割の 180 USDC では 2 つの下限の合計が 190 ドルで、ガス代の 1.5 倍（240 → 受取の 210 で頭打ち）に届かない。USDC の下限を上げて補う。"""
    for gas_usd, want in ((160, 200), (133, 189.5), (100, 180)):
        _, _, _, go = troves(monkeypatch, LUSD, {A(1): 105, A(2): 200})
        r = go(weth=E18 // 100, gas_price=gas_usd * 10 ** 15 // 700_000)
        weth, out = decode(["address"] * 4 + ["uint256"] * 2, bytes.fromhex(r["intents"][0]["data"][10:]))[4:]
        assert weth == E18 // 100 and out / 10 ** 6 == pytest.approx(want, abs=.01)
        assert weth / 1e18 * 1000 + out / 1e6 >= min(gas_usd * 1.5, 210) - .01
    assert [load(LUSD).min_out_for(200, s) for s in (-5, 170, 195, 500)] == [180, 180, 195, 200]      # 9 割より下げず、試算の額も超えない


# ---------- 95 fb_keeper_mento_cdp_celo ----------

def mento(monkeypatch):
    """w["logs"]：相手の補充 [(ブロック, プール, 取引)]。w["bad"]：受領書が読めない取引。w["gross"]：プール → 見積もりの差（ドル）。w["calls"]：呼んだ順。"""
    u = load("fb_keeper_mento_cdp_celo")
    w = {"head": 1000, "now": 50_000.0, "logs": [], "bad": set(), "gross": {}, "calls": []}
    pad = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731

    def rpc(me, p, timeout=15):
        w["calls"].append(me)
        if me == "eth_getLogs":
            lo, hi = (int(p[0][k], 16) for k in ("fromBlock", "toBlock"))
            return [{"blockNumber": hex(b), "transactionHash": tx, "topics": [u.T_MOVED + "0" * 56, pad(u.POOLS[n][0])], "data": "0x" + W(1, 10 * E18, 2, 3).hex()} for b, n, tx in w["logs"] if lo <= b <= hi]
        if me == "eth_getTransactionReceipt":
            if p[0] in w["bad"]:
                raise RuntimeError("timeout")
            return {"from": A(0xF0), "to": u.EARNER, "gasUsed": "0x1", "effectiveGasPrice": "0x1", "logs": []}
        return hex({"eth_blockNumber": w["head"], "eth_gasPrice": 10 ** 9, "eth_call": 6000 * E18}[me])

    def read(block):
        w["calls"].append("read")
        row = {"diff_bps": 1, "threshold_bps": 1, "oracle": 1.0, "have": 0, "after": E18, "last": 0, "sp": 0, "rebalance": True, "why": None}
        return {n: dict(row) for n in u.POOLS}, 0.05
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "read", read)
    monkeypatch.setattr(u, "plans", lambda rows, block: {n: {"gross_usd": g, "cost": 1} for n, g in w["gross"].items()})
    monkeypatch.setattr(u, "simulate", lambda n, refill, pay, block: (int(w["gross"][n] * 1e6), 900_000))
    monkeypatch.setattr(u.time, "time", lambda: w["now"])
    st = {"started": 900, "seen": 900}

    def go(**kw):
        w["calls"].clear()
        w.update({"head": w["head"] + 6, "now": w["now"] + 30, **kw})
        return u.step(st)
    return u, w, st, go


def test_mento_half_read_chunk_is_counted_once(monkeypatch):
    """同じ区間の 2 件目の受領書が読めない回が 2 回続いても、1 件目を何度も足さない。読めた回に 1 度だけ全部足す。"""
    u, w, st, go = mento(monkeypatch)
    w["logs"], w["bad"] = [(950, "GBPm", "0xa"), (960, "GBPm", "0xb")], {"0xb"}
    for _ in range(2):
        r = go()
        assert r["race_cum"] == {} and r["earner_seen"] == 0 and r["errors"] == 1 and st["seen"] == 900
    r = go(bad=set())
    assert r["race_cum"] == {"lost_race": 2} and r["earner_seen"] == 2 and [t["tx"] for t in st["takes"]] == ["0xa", "0xb"] and r["scan_left"] == 0
    assert go()["race_cum"] == {"lost_race": 2}


def test_mento_one_tx_two_pools_keeps_both_rows(monkeypatch):
    u, w, st, go = mento(monkeypatch)
    w["logs"] = [(950, "GBPm", "0xa"), (950, "EURm", "0xa")]
    assert go()["race_cum"] == {"lost_race": 2} and [t["pool"] for t in st["takes"]] == ["GBPm", "EURm"]


def test_mento_history_comes_after_the_live_check(monkeypatch):
    """先に今の試算をしてから、相手の記録を読む。依頼が出た回は記録を次の回へ回して（続けて 2 回までは回さない）、先に返す。後回しにしても勝敗の判定は変わらない。"""
    u, w, st, go = mento(monkeypatch)
    go()
    assert w["calls"].index("read") < w["calls"].index("eth_getLogs")
    r = go(gross={"GBPm": 5.0})
    first = w["head"]
    assert len(r["intents"]) == 1 and "eth_getLogs" not in w["calls"]
    w["logs"] = [(first + 3, "GBPm", "0xa")]
    r = go(gross={"EURm": 5.0})                                                 # GBPm は取られて消え、別のプールの依頼が続く：2 回目は後回しにしない
    assert len(r["intents"]) == 1 and "eth_getLogs" in w["calls"] and r["race_cum"] == {"won_race": 1} and r["scan_left"] == 0
    r = go(gross={})
    assert r["race_cum"] == {"won_race": 1} and "eth_getLogs" in w["calls"] and json.dumps(st)


def test_mento_full_run_plus_is_counted_as_verified(monkeypatch):
    """契約を通しで試して黒字だった機会を sim_positive_step（runner が positive_verified に足す数）にも入れる。続いている間は 1 回だけ。"""
    u, w, st, go = mento(monkeypatch)
    assert go()["sim_positive_step"] == 0
    r = go(gross={"GBPm": 5.0, "EURm": 5.0})
    assert (r["positive"], r["sim_positive_step"], r["sim_positive_now"]) == (2, 2, 2)
    r = go()
    assert (r["positive"], r["sim_positive_step"], r["sim_positive_now"]) == (0, 0, 2)
    assert go(gross={"GBPm": 0.05})["sim_positive_step"] == 0                   # ガスを引くと届かない


def test_mento_denied_sim_does_not_end_the_opportunity(monkeypatch):
    """通しの試算が通信で断られただけの回は、機会を終わりにしない（次の成功を新しい機会と数えず、いつから見えていたかも残す）。取り消しなら終わり。"""
    u, w, st, go = mento(monkeypatch)
    sim = u.simulate
    r = go(gross={"GBPm": 5.0})
    first = w["head"]
    assert r["positive"] == 1

    def broken(msg):
        def f(*a):
            raise u.RpcError({"message": msg})
        return f
    monkeypatch.setattr(u, "simulate", broken("no capacity for lane paper"))
    r = go()
    assert r["fail_kind"]["rpc_denied"] == 1 and st["open"]["GBPm"]["first_ok"] == first and r["sim_positive_now"] == 0
    monkeypatch.setattr(u, "simulate", sim)
    r = go()
    assert (r["opportunities"], r["positive"], r["sim_positive_now"]) == (0, 0, 1) and st["open"]["GBPm"]["first_ok"] == first
    monkeypatch.setattr(u, "simulate", broken("execution reverted"))
    assert go()["open"] == {}


# ---------- 98 fb_keeper_ripcord ----------

def ripcord(monkeypatch):
    """Ethereum の先頭は 12 秒に 1 つ進む。ETH3x は線のすぐ手前で、報酬が出ているのは w["open"] のブロックだけ。w["revert"]：試算が断られるブロック。"""
    u = load("fb_keeper_ripcord")
    eth3x = "0x1434f1eae027b0f30071e0b858449a522a5c4b25"
    w = {"now": 1_000_000.0, "open": set(), "revert": set()}
    head = lambda: 1000 + int((w["now"] - 1_000_000) // 12)  # noqa: E731

    def one_chain(chain, newer_than=None):
        h = head() if chain == "ethereum" else 1
        row = {"lev": 3.52, "reward": 10 ** 17 if chain == "ethereum" and h in w["open"] else 0, "full": 10 ** 17, "line": 3.5355, "bal": E18, "venues": ["v"]}
        return None if newer_than is not None and h <= newer_than else (h, {eth3x if chain == "ethereum" else next(iter(u.TARGETS[chain])): row}, 1500.0)
    monkeypatch.setattr(u, "TARGETS", {c: dict(list(t.items())[:1]) for c, t in u.TARGETS.items()})
    monkeypatch.setattr(u, "one_chain", one_chain)
    monkeypatch.setattr(u, "follow", lambda *a: None)
    monkeypatch.setattr(u, "simulate", lambda chain, addr, venues: ("Too little received", 0, None) if head() in w["revert"] else (None, 800_000, "0xda"))
    monkeypatch.setattr(u, "rpc", lambda chain, me, p, timeout=12: hex(10 ** 9))
    monkeypatch.setattr(u.time, "time", lambda: w["now"])
    monkeypatch.setattr(u.time, "sleep", lambda s: w.update(now=w["now"] + s))
    return u, w


@pytest.mark.parametrize("how", ["closed", "revert", "open"])
def test_ripcord_ready_shows_only_the_last_look(monkeypatch, how):
    """同じ回の中で、1001 で通ったあと 1002 で閉じた・試算が落ちたら、ready（いま出せる取引）には残さない。開いていれば新しい試算の 1 件だけ。"""
    u, w = ripcord(monkeypatch)
    w["open"], w["revert"] = {1001} if how == "closed" else {1001, 1002}, {1002} if how == "revert" else set()
    r = u.step({})
    assert r["watched"] == 2 and (r["opportunities"], r["positive"]) == (1, 1)
    assert [x["chain"] for x in r["ready"]] == (["ethereum"] if how == "open" else [])


def test_ripcord_open_seconds_come_from_block_times(monkeypatch):
    """何秒前から開いていたかは、ブロックの時刻の差で出す（1 ブロックの秒数はチェーンの更新で変わる）。時刻が読めないときだけ目安の秒数。"""
    u, w = load("fb_keeper_ripcord"), {"per": 0.25, "from": 1000, "asked": []}

    def rpc(chain, me, p, timeout=12):
        w["asked"].append(me)
        if me == "eth_call":
            return hex(10 ** 17 if int(p[1], 16) >= w["from"] else 0)
        assert me == "eth_getBlockByNumber" and w["per"]
        return {"timestamp": hex(int(int(p[0], 16) * w["per"]))}
    monkeypatch.setattr(u, "rpc", rpc)
    assert u.open_before("base", A(1), 4000) == (375, "still_open") and w["asked"].count("eth_getBlockByNumber") == 2      # 1,500 ブロック前＝0.25 秒なら 375 秒
    w["from"] = 3700
    assert u.open_before("base", A(1), 4000) == (75, "closed")
    w["per"] = 2
    assert u.open_before("base", A(1), 4000) == (600, "closed")
    w["per"] = 0
    assert u.open_before("base", A(1), 4000) == (60, "closed")
    w.update({"from": 4000, "asked": []})
    assert u.open_before("base", A(1), 4000) == (0, "closed") and w["asked"] == ["eth_call"]


# ---------- 99 fb_keeper_sovryn_rsk ----------

def sovryn(monkeypatch, loans):
    """loans：[(番号, 期限までの秒数, 数える担保か)]。一覧は本物と同じく「始め・件数」どおりに返す。w["sims"]：試算した（番号, 時刻）。"""
    u = load("fb_keeper_sovryn_rsk")
    w = {"now": 1_800_000_000.0, "head": 1000, "sims": [], "lists": 0, "gone": set()}
    lid = lambda n: n.to_bytes(32, "big")  # noqa: E731
    w["order"] = [(n, int(w["now"]) + d, ok) for n, d, ok in loans]

    def row(n, end, ok):
        x = [0] * 15
        x[0], x[1], x[2], x[4], x[12] = lid(n), u.DOC, u.WRBTC if ok else u.DOC, 10 ** 18 - n, end
        return tuple(x)

    def rpc(me, p, timeout=15):
        if me == "eth_gasPrice":
            return hex(26_000_000)
        d = bytes.fromhex(p[0]["data"][2:])
        assert me == "eth_call" and d[:4] == u.S_LIST
        start, count, unsafe = decode(["uint256", "uint256", "bool"], d[4:])
        w["lists"] += 1
        return "0x" + encode([u.LOAN + "[]"], [[row(*x) for x in w["order"] if x[0] not in w["gone"]][start:start + count]]).hex()

    def simulate(i):
        w["sims"].append((int(i, 16), w["now"]))
        return None, 1_260_028
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "simulate", simulate)
    monkeypatch.setattr(u, "ends", lambda ids, tag="latest": {i: next(e for n, e, _ in w["order"] if n == int(i, 16)) for i in ids})
    monkeypatch.setattr(u, "status", lambda: {"paused": False, "ts": int(w["now"]), "next_block": w["head"] + 1, "reward": 3 * 10 ** 14, "usd": 45_000.0})
    monkeypatch.setattr(u.time, "time", lambda: w["now"])
    monkeypatch.setattr(u.time, "sleep", lambda s: w.update(now=w["now"] + s))
    st = {}

    def go(sec=30):
        w.update(now=w["now"] + sec, head=w["head"] + 1)
        return u.step(st)
    return u, w, st, go, lid


def test_sovryn_loan_past_the_first_page_is_kept(monkeypatch):
    """借りが 401 件：400 件を越えた分も同じブロックで続きを読む。一覧の順番が入れ替わっても、数えた記録を消さない（数え直さない）。閉じた借りは消す。"""
    u, w, st, go, lid = sovryn(monkeypatch, [(n, -86400, n in (1, 401)) for n in range(1, 402)])
    r = go()
    assert (r["positive"], r["loans"], w["lists"], r["errors"]) == (2, 401, 2, 0), r.get("last_error")
    for _ in range(2):
        w["order"][0], w["order"][-1] = w["order"][-1], w["order"][0]
        r = go(u.LIST_SEC)
        assert (r["positive"], r["loans"]) == (0, 401) and st["book"][lid(1).hex()]["first_ok"] == 1002
    w["gone"] = {1}
    assert go(u.LIST_SEC)["loans"] == 400 and lid(1).hex() not in st["book"]
    monkeypatch.setattr(u, "LIST_PAGES", 1)                                     # 最後まで読めなかった一覧では、無い借りを消さない
    w["order"].insert(0, (999, int(w["now"]), False))
    assert go(u.LIST_SEC)["loans"] == 401


def test_sovryn_open_loans_do_not_wait_for_a_later_one(monkeypatch):
    """もう延ばせる借りは、20 秒後に開く別の借りを待たずに試す。後の借りも同じ回の中で、開いてから試す。"""
    u, w, st, go, lid = sovryn(monkeypatch, [(1, 3600 + 58, True), (2, 3600 + 80, True)])
    assert go()["fail_kind"] == {"no_opportunity": 1} and not w["sims"]
    t0 = w["now"] + 30                                                          # 1 は 2 秒前に開いた。2 は 20 秒後に開く
    r = go()
    assert w["sims"] == [(1, t0), (2, t0 + 21)] and (r["positive"], r["ready_n"], len(r["ready"])) == (2, 2, 2) and r["fail_kind"] == {}
    assert st["book"][lid(2).hex()]["first_ok"] == w["head"] + 1


# ---------- 101 fb_keeper_usdn_eth ----------

def usdn(monkeypatch):
    """割れる値段 1790 ドル・いま 1750 ドル。w["tx"]：呼んだ取引。報酬はガス価格で決まる（ガス価格なしで呼ぶと 0 ＝ NoReward で取り消し）。"""
    u, w = load("fb_keeper_usdn_eth"), {"tx": []}
    no_reward = next(k for k, v in u.REVERT_KIND.items() if v[1] == "NoReward")

    def rpc(me, p, timeout=20):
        if me in ("eth_blockNumber", "eth_gasPrice"):
            return hex({"eth_blockNumber": 1000, "eth_gasPrice": 10 ** 9}[me])
        w["tx"].append((me, p[0]))
        if "gasPrice" not in p[0]:
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": no_reward})
        return hex(800_000 if me == "eth_estimateGas" else E18 // 50)
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "read_state", lambda tag: {"tick": 1, "line": 1790.0, "eth": 1400.0, "wsteth": 1750.0})
    return u, w


def test_usdn_stand_in_price_is_not_a_verified_plus(monkeypatch):
    """Pyth の値段が身代わりなので、推定の黒字（positive）には数えても、昇格に使う sim_positive_step（本番と同じ取引の試算）には入れない。"""
    u, _ = usdn(monkeypatch)
    st = {}
    r = u.step(st)
    assert (r["opportunities"], r["positive"], r["sim_positive_step"]) == (1, 1, 0) and r["est_net_usd"] > 0 and r["fail_kind"] == {"model_only": 1}
    assert r["price_is"] == "uniswap_not_pyth" and "intents" not in r
    r = u.step(st)
    assert (r["positive"], r["sim_positive_step"], r["fail_kind"]) == (0, 0, {})


def test_usdn_gas_is_estimated_on_the_same_tx(monkeypatch):
    u, w = usdn(monkeypatch)
    row = u.attempt_at(1400.0, 3 * 10 ** 9, "latest")
    (_, call), (_, est) = w["tx"]
    assert (row["gas"], row["gas_guess"]) == (800_000, 0) and est == {k: v for k, v in call.items() if k != "gas"}


# ---------- 102 fb_keeper_vlcvx_lean_eth ----------

OPEN = 1798675200                          # 2026-12-31 00:00 UTC（木曜）


def lean(monkeypatch, now):
    """w["plus"]：開いた後の試算が黒字か。w["did"]：後回しにできる仕事（予行・相手の記録）を始めた時刻。どれも 20 秒かかる。"""
    u, w = load("fb_keeper_vlcvx_lean_eth"), {"now": now, "head": 1000, "plus": True, "did": []}

    def slow(what):
        def f(*a, **k):
            w["did"].append((what, w["now"]))
            w["now"] += 20
        return f

    def attempt(rows, at, gas_price, usd, opens_at):
        if at is not None:
            slow("rehearsal")()
        if not w["plus"] or at is not None:
            return {"can_kick": 0, "n": 0, "net_usd": 0.0, "result": "no_opportunity"}
        return {"can_kick": 1, "n": 1, "who": [(A(1), E18)], "net_usd": 5.0, "got": E18, "cost": 1, "result": "sim_ok"}
    monkeypatch.setattr(u, "attempt", attempt)
    monkeypatch.setattr(u, "study", slow("study"))
    monkeypatch.setattr(u, "rivals", slow("rivals"))
    monkeypatch.setattr(u, "eth_usd", lambda: 1500.0)
    monkeypatch.setattr(u, "rpc", lambda me, p, timeout=20: hex(w["head"] if me == "eth_blockNumber" else 10 ** 8))
    monkeypatch.setattr(u.time, "time", lambda: w["now"])
    monkeypatch.setattr(u.time, "sleep", lambda s: w.update(now=w["now"] + s))
    st = {}

    def go(sec=30, **kw):
        w.update({"now": w["now"] + sec, "head": w["head"] + 3, **kw})
        w["did"].clear()
        return u.step(st)
    return u, w, st, go


def test_lean_request_is_returned_before_the_history(monkeypatch):
    """依頼が出た回は、予行と相手の記録を待たずに返す。依頼が続くときも 2 分で 1 回は読む。依頼が無い回はいつもどおり読む。"""
    u, w, st, go = lean(monkeypatch, OPEN + 70)
    t0 = w["now"] + 30
    r = go()
    assert len(r["intents"]) == 1 and w["now"] == t0 and not w["did"], (w["now"] - t0, w["did"])
    assert r["head"] == w["head"] and r["live_log"] and r["sec"] == 0
    for _ in range(3):
        assert go()["intents"] and not w["did"]
    r = go()
    assert r["intents"] and [x for x, _ in w["did"]] == ["rehearsal", "study", "rivals"] and w["did"][0][1] == t0 + 120
    assert go()["intents"] and not w["did"]
    r = go(plus=False)
    assert "intents" not in r and [x for x, _ in w["did"]] == ["study", "rivals"]


@pytest.mark.parametrize("alive,sizes", [(1, [1]), (3, [3]), (4, [4, 3]), (9, [5, 3])])
def test_lean_same_people_are_asked_once(monkeypatch, alive, sizes):
    """開く前の依頼：追い出せる人が 3 人以下だと、5 人の案と 3 人の案が同じ中身になる。1 件だけ出す。"""
    u, w, st, go = lean(monkeypatch, OPEN - 100)
    monkeypatch.setattr(u, "alive", lambda rows, at: [(v, a, v * E18) for v, a in rows[:alive]])
    monkeypatch.setattr(u, "eth_call", lambda tx, at=None, ov=None: W(E18))
    r = go()
    who = [decode(["address[]", "uint256[]", "uint256", "uint256"], bytes.fromhex(x["data"][10:]))[0] for x in r["intents"]]
    assert [len(x) for x in who] == sizes and st["pre"]["n"] == len(sizes)


def test_lean_says_when_the_table_runs_out(monkeypatch):
    """期限の表（LOCKS）の最後の週が開いた後は、次の週の人が居ないのではなく表が古いと分かるように出す。"""
    u, w, st, go = lean(monkeypatch, max(load("fb_keeper_vlcvx_lean_eth").LOCKS) + 4 * 7 * 86400 - 3 * 86400)
    r = go()
    assert "market_config_bad" not in r["fail_kind"] and u.locks_for(u.next_open(w["now"]))
    r = go(4 * 86400)
    assert r["fail_kind"]["market_config_bad"] == 1 and "LOCKS" in r["error_detail"][-1]
