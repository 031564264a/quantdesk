"""12-30：まとめた試算（live/bots/liq_flash_l2/batch.py）と、割れた人を全員まとめて試し、残高を分けて続けて送る見張り。
送る前の守り（最低利益・1 回と 1 日の上限・残高・番号・停止スイッチ）が前のままかも見る。"""
import importlib.util
import json
import random
import sys
import threading
import time
from pathlib import Path

import pytest

pytest.importorskip("eth_abi")
pytest.importorskip("Crypto")

ROOT = Path(__file__).resolve().parents[1]
BOT = ROOT / "live/bots/liq_flash_l2"
W, U, T = "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619", "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359", "0x85955046df4668e1dd369d2de9f3aeb98dd2a369"
A, B_, C_ = ("0x" + x * 20 for x in ("a1", "b2", "c3"))


def load():
    sys.path.insert(0, str(BOT))
    try:
        out = []
        for name in ("follow", "batch", "bot"):
            sp = importlib.util.spec_from_file_location(f"lf_batch_{name}", BOT / f"{name}.py")
            m = importlib.util.module_from_spec(sp)
            sys.modules[f"lf_batch_{name}"] = m
            sp.loader.exec_module(m)
            out.append(m)
        return out
    finally:
        sys.path.remove(str(BOT))


def word(n):
    return n.to_bytes(32, "big").hex()


class Market:
    """道ごとに、量に対する利益を返す作り物の市場。eth_simulateV1 の答えの形は公開ノードの本物と同じ。"""
    def __init__(self, b, gain, pools=None):
        self.b, self.gain, self.asked, self.bulk, self.over, self.pools = b, gain, [], [], [], pools

    def rpc(self, chain, method, params, timeout=8, bulk=False):
        assert method == "eth_simulateV1", method
        block = params[0]["blockStateCalls"][0]
        self.asked.append(block["calls"])
        self.bulk.append(bulk)
        self.over.append(block.get("stateOverrides") or {})
        sold = set()
        return [{"calls": [self.answer(c, sold) for c in block["calls"]]}]

    def answer(self, call, sold):
        """pools があれば、同じ 1 回の中で先に入れた清算（最低利益が ASK_ALL でないもの）が使った売り場では、後の人の利益が 10 分の 1 になる。"""
        coll, debt, user, amount, path, least = self.b.decode(["address", "address", "address", "uint256", "bytes", "uint256"], bytes.fromhex(call["data"][10:]))
        p = self.gain(coll, debt, user, amount, path)
        if p and self.pools and sold & self.pools(path):
            p //= 10
        if p and least <= p:
            sold.update(self.pools(path) if self.pools else ())
            return {"returnData": "0x" + word(p), "gasUsed": hex(1_000_000), "status": "0x1"}
        if p is None:
            return {"returnData": "0x", "gasUsed": hex(300_000), "status": "0x0", "error": {"code": -32000, "message": "execution reverted", "data": "0x930bb771"}}
        assert least == (1 << 256) - 1
        return {"returnData": "0x", "gasUsed": hex(1_000_000), "status": "0x0",
                "error": {"code": -32000, "message": "execution reverted", "data": "0x" + self.b.E_NOT_ENOUGH.hex() + word(p) + word(least)}}


def chain(f, bt, b, monkeypatch, tmp_path, gain, debts, cols, split=False, mode="dryrun", pools=False):
    monkeypatch.setattr(b, "MODE", mode)
    monkeypatch.setattr(b, "HERE", tmp_path)
    m = Market(b, gain, f.pools if pools else None)
    monkeypatch.setattr(b, "rpc", m.rpc)
    c = b.Chain("polygon", dict(b.CHAINS["polygon"]), {}, {"x_per_tx_usd": 5, "n_daily_loss_usd": 20, "max_gas_gwei": {"polygon": 3000}}, None, None)
    c.reserves, c.split, c.dodo, c.contract = {}, split, False, "0x" + "cc" * 20
    c.batch = bt.Batch(c, b, f)
    monkeypatch.setattr(c, "positions", lambda u: (debts, cols))
    monkeypatch.setattr(c, "held", lambda u, same=True: (debts, cols))
    monkeypatch.setattr(c, "gas_price_usd", lambda: 0.0)
    b.TAG.v = "latest"
    return c, m


def soon(cond, sec=5):
    """裏のスレッドの仕事が終わるまで待つ。"""
    end = time.time() + sec
    while not cond() and time.time() < end:
        time.sleep(0.005)
    return cond()


def row(token, usd, dec=6):
    """(番地, 量, 小数, 値段, USD)。値段は 1 ドル。"""
    return token, int(usd * 10 ** dec), dec, 10 ** 8, float(usd)


def test_sizes_never_ask_what_aave_refuses():
    _, bt, _ = load()
    d = lambda usd: int(usd * 10 ** 6)  # noqa: E731
    small = bt.sizes(d(500), 500, 800, 500)
    assert small == [("full", d(500) + d(500) // 1000 + 1)]
    big = bt.sizes(d(100_000), 100_000, 130_000, 100_000)
    assert [x for x in big if x[0] == "part"] == [("part", d(x)) for x in (1000, 3000, 8000, 20_000, 50_000)]      # 5 万ドルは半分と同じ額なので 1 回だけ
    assert big[-1][0] == "full" and [x[1] for x in big] == sorted({x[1] for x in big})
    # 残すなら、借入も担保も 1,000 ドル以上
    for k, n in bt.sizes(d(2500), 2500, 2300, 2500):
        if k == "part":
            assert 2500 - n / 1e6 >= 1000 and 2300 - n / 1e6 * bt.BONUS >= 1000
    # 担保が足りない人は、担保を全部受け取る額も試す
    assert any(k == "coll" for k, _ in bt.sizes(d(100_000), 100_000, 60_000, 100_000))
    # 借りられる在庫を超えない
    lim = bt.sizes(d(100_000), 100_000, 130_000, 100_000, stock=d(20_000))
    assert lim and max(n for _, n in lim) == d(20_000) * 99 // 100
    assert bt.sizes(0, 0, 10, 0) == []


def test_row_counts_only_the_profit_answer():
    f, bt, b = load()
    c = b.Chain("polygon", dict(b.CHAINS["polygon"]), {}, {}, None, None)
    x = bt.Batch(c, b, f)
    ok = {"gasUsed": "0x10", "error": {"data": "0x" + b.E_NOT_ENOUGH.hex() + word(77) + word(1)}}
    assert x.row(ok) == (77, 16)
    assert x.row({"gasUsed": "0x10", "error": {"data": "0x930bb771"}}) == (None, 16)      # まだ割れていない
    assert x.row({"gasUsed": "0x10", "error": {"message": "out of gas"}}) == (None, 16)
    assert x.row({"gasUsed": "0x10", "status": "0x1", "returnData": "0x" + word(5)}) == (None, 16)
    assert c.s["batch"]["revert_by"] == {"HealthFactorNotBelowThreshold": 1, "0x" + "0" * 8: 1}


def test_picks_the_best_route_and_size_with_few_questions(monkeypatch, tmp_path):
    f, bt, b = load()
    best = {}

    def gain(coll, debt, user, amount, path):      # 売り場ごとに深さが違う：利益 = 5% − 量²/深さ
        fee = int.from_bytes(path[20:23], "big")
        deep = {500: 400_000, 3000: 90_000}.get(fee, 20_000) if len(path) == 43 else 50_000
        usd = amount / 1e6
        p = usd * 0.05 - usd * usd / deep
        if p > 0:
            best[(amount, path)] = int(p * 1e6)
        return int(p * 1e6) if p > 0 else None
    c, m = chain(f, bt, b, monkeypatch, tmp_path, gain, [row(U, 100_000)], [row(W, 130_000)])
    ok, x = c.batch.simulate(A)
    assert ok and x["fee"] == "direct:500" and x["profit"] == max(best.values())
    assert x["collateral"] == W and x["debt"] == U and x["gas_used"] == 1_000_000 and x["gas_max"] == b.GAS_LIMIT_MAX
    assert abs(x["amount"] / 1e6 - 10_000) < 1000 and x["profit"] >= 248e6      # 5% ÷ (2 ÷ 40 万) ＝ 1 万ドル（利益 250 ドル）がいちばん深い売り場の最良
    first = len(m.asked)
    assert first <= 4 and all(len(q) <= bt.CALLS for q in m.asked)
    # 同じ組の 2 人目は、道を全部は試さない
    c.batch.simulate(B_)
    assert len(m.asked) - first <= 2
    routes = {bytes(b.decode(["address", "address", "address", "uint256", "bytes", "uint256"], bytes.fromhex(q["data"][10:]))[4]) for q in m.asked[first]}
    assert len(routes) <= bt.KEEP + 1


def test_a_quiet_answer_is_none_and_not_an_error(monkeypatch, tmp_path):
    f, bt, b = load()
    c, _ = chain(f, bt, b, monkeypatch, tmp_path, lambda *a: None, [row(U, 5000)], [row(W, 9000)])
    assert c.batch.simulate(A) == (True, None) and c.simulate(A) is None
    assert c.batch.good == {}
    # 利益が換金できない通貨で残る借入だけなら、聞かない
    monkeypatch.setattr(c, "positions", lambda u: ([row(T, 5000)], [row(W, 9000)]))
    assert c.batch.simulate(A) == (True, None) and c.s["skip_not_cash"] == 1


def test_splits_over_separate_pools_only(monkeypatch, tmp_path):
    f, bt, b = load()

    def gain(coll, debt, user, amount, path):
        usd = amount / 1e6

        def one(p, u):
            fee = int.from_bytes(p[20:23], "big")
            v = u * 0.05 - u * u / ({500: 100_000, 3000: 90_000}[fee] if len(p) == 43 and fee in (500, 3000) else 1000)
            return v
        if coll == W and path[:20] == bytes.fromhex(W[2:]):
            v = one(path, usd)
        else:                                      # 分けて売る形
            bps, paths = b.decode(["uint16[]", "bytes[]"], path)
            assert len(paths) == len({frozenset(f.pools(p)) for p in paths}) <= 4 and sum(bps) <= 10_000
            left, v = usd, 0.0
            for i, (k, p) in enumerate(zip(bps, paths)):
                u = left if i == len(paths) - 1 else usd * k / 10_000
                left -= u
                v += one(p, u)
        return int(v * 1e6) if v > 0 else None
    c, m = chain(f, bt, b, monkeypatch, tmp_path, gain, [row(U, 100_000)], [row(W, 130_000)], split=True)
    ok, x = c.batch.simulate(A)
    assert ok and x["fee"].startswith("split:") and x["gas_max"] == bt.GAS_SPLIT
    c.split = False                                # 分けて売れない契約では、分けた形を聞かない
    c.batch.prev.clear()
    one = c.batch.simulate(A)[1]
    assert one["fee"].startswith("direct:") and x["profit"] > one["profit"]


def pool(k, deep):
    """x·y=k の売り場：n を返して受け取る額。k は値段の良さ（1.05 = 上乗せ 5% がそのまま残る）、deep は厚さ。"""
    return lambda n: n * k / (1 + n / deep)


def test_sale_line_follows_constant_product_pools():
    _, bt, _ = load()
    out = pool(1.05, 200_000)
    ln = bt.line([(n, out(n)) for n in (10_000, 1000, 3000)])
    for n in (500, 2000, 7000, 10_000, 20_000):      # 試した額の間も、少し外も
        assert bt.sold(ln, n) == pytest.approx(out(n), rel=1e-6)
    assert ln[-1][1] == 10_000 * bt.FAR              # 試した額の FAR 倍より先は、分からないので使わない
    assert bt.amount(ln, 0.5) == 10_000 * bt.FAR
    assert bt.line([]) == [] and bt.line([(1000, 1040)]) == [(0.0, 1000.0, 1000 / 1040, 0.0)]
    # 1 本だけの線：試した額までは売ってよい。受け取りが返す額に届かなければ売らない
    assert bt.amount(bt.line([(1000, 1040)]), bt.LOAN) == 1000 and bt.amount(bt.line([(1000, 990)]), bt.LOAN) == 0


def test_sale_line_stops_before_an_amount_that_ran_out_of_gas():
    """受け取りの分からないまま落ちた額（ガス切れ）がある道は、その手前までしか使わない。"""
    _, bt, _ = load()
    out = pool(1.05, 200_000)
    pts = [(n, out(n)) for n in (1000, 3000)]
    assert bt.line(pts, 8000)[-1][1] == pytest.approx(3000 * bt.NEAR) and bt.line(pts, 3100)[-1][1] == 3100
    assert bt.line(pts, 500)[-1][1] == 3000 * bt.FAR      # 下の額だけが落ちた（たまたま）ときは、伸ばしてよい


def test_split_stays_inside_the_gas_and_the_depth(monkeypatch, tmp_path):
    f, bt, b = load()
    pools = {500: (1.05, 220_000), 3000: (1.045, 90_000), 100: (1.04, 40_000)}
    got = curve_market(f, b, pools)
    c, m = chain(f, bt, b, monkeypatch, tmp_path, None, [row(U, 2_000_000)], [row(W, 2_600_000)], split=True)
    heavy, top = [], []

    def gas(path, n):      # 売る額 100 ドルごとに 1 万ガス（値段の段をたくさんまたぐ、薄い売り場）
        return 1_100_000 + int(n / 1e6 * 100)

    def answer(call, sold):
        _, _, _, n, path, least = b.decode(["address", "address", "address", "uint256", "bytes", "uint256"], bytes.fromhex(call["data"][10:]))
        g, lim = gas(path, n), int(call["gas"], 16)
        top.append(n / 1e6)
        if g > lim:                                      # ガス切れ：中身の無い取り消し
            heavy.append((n, path))
            return {"returnData": "0x", "gasUsed": hex(lim), "status": "0x0", "error": {"code": -32000, "message": "out of gas"}}
        o, need = int(got(path, n)), n * 10_005 // 10_000
        data = bt.E_SWAP_SHORT + word(o) + word(need) if o < need else "0x" + b.E_NOT_ENOUGH.hex() + word(o - need) + word(least)
        return {"returnData": "0x", "gasUsed": hex(g), "status": "0x0", "error": {"code": -32000, "message": "execution reverted", "data": data}}
    monkeypatch.setattr(m, "answer", answer)
    ok, x = c.batch.simulate(A)
    assert ok and x["fee"].startswith("split:") and x["gas_used"] <= bt.GAS_PLAN
    assert all(path[:20] == bytes.fromhex(W[2:]) for _, path in heavy)      # 分けて売る組は、ガス切れになる額を試していない
    # 次の人は、通った一番大きい額の DEEP 倍を超える額を聞かない（担保の分だけ・いちばん小さい額は残す）
    assert max(top) > 400_000
    top.clear()
    assert c.batch.simulate(B_)[0] and max(top) <= 3 * 20_000 * 1.01
    z = [("part", 1000), ("part", 50_000), ("coll", 90_000), ("full", 100_000)]
    c.batch.deep = {(W, U): (time.time(), 2000.0)}
    assert c.batch.shallow(W, U, z, 1.0) == [("part", 1000), ("coll", 90_000)]
    c.batch.deep = {(W, U): (time.time() - bt.DEEP_SEC - 1, 2000.0)}
    assert c.batch.shallow(W, U, z, 1.0) == z
    # 借入が小さいだけの人（試した額が全部通った）の額は、深さとして覚えない。覚えてあった浅い値も忘れる
    j = lambda n, k="part": (W, k, n, "direct:500", b"x")  # noqa: E731
    c.batch.deep = {}
    c.batch.deepen(U, {j(1000): (5, 1), j(3000): (9, 1)}, 1.0)
    assert c.batch.deep == {}
    c.batch.deepen(U, {j(1000): (5, 1), j(3000): (9, 1), j(8000): (None, 1)}, 1.0)
    assert c.batch.deep[(W, U)][1] == 3000
    c.batch.deepen(U, {j(1000): (5, 1), j(2000): (None, 1)}, 1.0)
    assert c.batch.deep[(W, U)][1] == 3000      # 少しの間は、前に通った額を下げない
    c.batch.deepen(U, {j(9000): (5, 1)}, 1.0)
    assert c.batch.deep == {}


def test_allot_is_as_good_as_trying_every_split():
    _, bt, _ = load()
    outs = {"a": pool(1.050, 400_000), "b": pool(1.045, 150_000), "c": pool(1.030, 60_000)}
    lines = {k: bt.line([(n, o(n)) for n in (1000, 3000, 10_000, 30_000)]) for k, o in outs.items()}
    worth = lambda x: sum(outs[k](n) - n * bt.LOAN for k, n in x.items())  # noqa: E731
    step = 500
    best = max(worth({"a": a * step, "b": b * step, "c": c * step}) for a in range(1, 31) for b in range(12) for c in range(6))
    x = bt.allot(lines, 1e9)
    assert worth(x) >= best * 0.9999
    # 合計の上限と、決めた合計
    y = bt.allot(lines, 9000.0)
    assert sum(y.values()) == pytest.approx(9000, rel=1e-3) and y["a"] > y["b"] > y["c"] >= 0
    cap = max(worth({"a": a * 250, "b": b * 250, "c": c * 250}) for a in range(37) for b in range(37 - a) for c in range(37 - a - b))
    assert worth(y) >= cap * 0.9999
    z = bt.allot(lines, 1e9, 30_000.0)
    assert sum(z.values()) == pytest.approx(30_000, rel=1e-3)


def curve_market(f, b, pools, debt_dec=6):
    """道の最初の売り場ごとに x·y=k で受け取る市場。返す額に届かなければ、契約と同じ SwapShort（受け取り, 返す額）で取り消す。"""
    def one(p, n):
        k, deep = pools.get(int.from_bytes(p[20:23], "big") if len(p) == 43 else p[23:43].hex()[:4], (0.9, 1e12))
        return pool(k, deep * 10 ** debt_dec)(n)

    def got(path, n):
        if path[:20] == bytes.fromhex(W[2:]):
            return one(path, n)
        bps, paths = b.decode(["uint16[]", "bytes[]"], path)
        assert len(paths) <= 4 and sum(bps) <= 10_000
        parts = [n * k // 10_000 for k in bps[:-1]]
        return sum(one(p, k) for p, k in zip(paths, parts + [n - sum(parts)]))
    return got


def test_split_uses_the_missing_amount_and_reaches_the_best(monkeypatch, tmp_path):
    f, bt, b = load()
    pools = {500: (1.05, 220_000), 3000: (1.045, 90_000), 100: (1.04, 40_000)}
    got = curve_market(f, b, pools)
    c, m = chain(f, bt, b, monkeypatch, tmp_path, None, [row(U, 100_000)], [row(W, 130_000)], split=True)

    def answer(call, sold):
        _, _, _, n, path, least = b.decode(["address", "address", "address", "uint256", "bytes", "uint256"], bytes.fromhex(call["data"][10:]))
        need = n * 10_005 // 10_000
        o = int(got(path, n))
        data = bt.E_SWAP_SHORT + word(o) + word(need) if o < need else "0x" + b.E_NOT_ENOUGH.hex() + word(o - need) + word(least)
        return {"returnData": "0x", "gasUsed": hex(1_000_000), "status": "0x0", "error": {"code": -32000, "message": "execution reverted", "data": data}}
    monkeypatch.setattr(m, "answer", answer)
    ok, x = c.batch.simulate(A)
    best = max(sum(pool(k, d)(n) - n * bt.LOAN for (k, d), n in zip(pools.values(), (i * 250, j * 250, h * 250))) for i in range(1, 60) for j in range(30) for h in range(14))
    assert ok and x["fee"].startswith("split:") and x["profit"] / 1e6 >= best * 0.99
    # 通らなかった額も、足りなかった額（SwapShort の中身）が残っている
    rows = c.batch.prev[A][2]
    lost = [(j[2], r.loss) for j, r in rows.items() if r[0] is None and getattr(r, "loss", None) is not None]
    assert lost and all(v < 0 for _, v in lost)
    assert all(r.loss is None for r in rows.values() if r[0] is not None and isinstance(r, bt.Row))


def test_split_when_the_whole_collateral_is_taken(monkeypatch, tmp_path):
    """担保が借金より少ない人は、担保を全部受け取る額（名前 coll）のまま分けて売る。"""
    f, bt, b = load()
    pools = {500: (1.05, 600_000), 3000: (1.049, 500_000)}
    got, real = curve_market(f, b, pools), int(20_000 / 1.05 * 1e6)      # 担保 2 万ドル：返る額は約 19,048 ドルまで
    c, m = chain(f, bt, b, monkeypatch, tmp_path, None, [row(U, 100_000)], [row(W, 20_000)], split=True)

    def answer(call, sold):
        _, _, _, n, path, least = b.decode(["address", "address", "address", "uint256", "bytes", "uint256"], bytes.fromhex(call["data"][10:]))
        k = min(n, real)
        o, need = int(got(path, k)), k + n * 5 // 10_000      # ローンの余りは返済に戻る。手数料は借りた額の 0.05%
        data = bt.E_SWAP_SHORT + word(o + n - k) + word(need + n - k) if o < need else "0x" + b.E_NOT_ENOUGH.hex() + word(o - need) + word(least)
        return {"returnData": "0x", "gasUsed": hex(1_000_000), "status": "0x0", "error": {"code": -32000, "message": "execution reverted", "data": data}}
    monkeypatch.setattr(m, "answer", answer)
    ok, x = c.batch.simulate(A)
    one = max(pool(*p)(19_047) - 19_047 * bt.LOAN for p in pools.values())
    assert ok and x["fee"].startswith("split:") and x["size"] == "coll" and x["profit"] / 1e6 > one + 200


def test_legs_are_picked_by_what_was_measured_and_as_a_whole(monkeypatch, tmp_path):
    """分ける道は、試した額の範囲で比べて選ぶ（伸ばした先の見込みで選ばない）。同じ売り場を使う道は 1 本だけ。組の合計がいちばん大きいもの。"""
    f, bt, b = load()
    c, _ = chain(f, bt, b, monkeypatch, tmp_path, None, [row(U, 100_000)], [row(W, 130_000)], split=True)
    M1, M2, T = b.USDC["polygon"].lower(), "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270", "0xc2132d05d31c914a87c6611c10748aeb04b58e8f"
    way = lambda name, mids, fees: (name, b.v3_path([W, *mids, T], fees))  # noqa: E731
    a, a2, d, e, g = way("a", [M1], [500, 100]), way("a2", [M1], [500, 500]), way("d", [M1], [3000, 500]), way("e", [M2], [500, 3000]), way("g", [M2], [500, 500])
    rows = {}

    def put(w, *pts):      # pts：(返す額, 利益)
        for n, p in pts:
            r = bt.Row((p if p > 0 else None, 1_300_000))
            r.loss = p if p <= 0 else None
            rows[(W, "part", int(n * 1e6), *w)] = r if p <= 0 else (int(p * 1e6), 1_300_000)
    put(a, (1000, 69.5), (3000, 171.9), (4000, 191.6), (5400, 161.3))
    put(a2, (1000, 68.4), (3000, 166.2))          # a と同じ売り場。試した額が少ないので、伸ばした先は a より良く見える
    put(d, (1000, 58.6), (3000, 96.5))
    put(e, (1000, 60.6), (3000, 121.8))
    put(g, (1000, 62.0), (3000, 120.0))           # e と同じ売り場
    got = [k[0] for k in c.batch.legs_of(W, rows)]
    assert sorted(got) == ["a", "d", "e"]
    # 1 本の利益がいちばん大きい道が 2 つの売り場をふさぐなら、合計の大きい 2 本の方を選ぶ
    big = way("big", [M1, M2], [500, 500, 3000])
    monkeypatch.setattr(c.batch.follow, "pools", lambda p: {b"x", b"y"} if p == big[1] else {b"x"} if p == a[1] else {b"y"})
    rows.clear()
    put(big, (1000, 70.0), (3000, 200.0))
    put(a, (1000, 60.0), (3000, 150.0))
    put(e, (1000, 60.0), (3000, 140.0))
    assert sorted(k[0] for k in c.batch.legs_of(W, rows)) == ["a", "e"]


def test_usdce_routes_only_on_polygon():
    f, bt, b = load()
    e = "0x2791bca1f2de4661ed88a30c99a7a9449aa84174"
    T = "0xc2132d05d31c914a87c6611c10748aeb04b58e8f"
    rs = b.usdce_routes(W, T, "polygon")
    assert [r[0] for r in rs] == ["hop:usdce:500/100", "hop:usdce:3000/100", "hop:usdce:500/500", "hop:usdce:3000/500", "hop:usdc:3000/100"]
    usdc = b.USDC["polygon"].lower()
    assert all(p[23:43].hex() == (e if "usdce" in n else usdc)[2:] and p[:20].hex() == W[2:] and p[-20:].hex() == T[2:] for n, p in rs)
    assert b.usdce_routes(W, T, "optimism") == [] and [r[0] for r in b.usdce_routes(W, e, "polygon")] == ["hop:usdc:3000/100"] and len(b.usdce_routes(W, usdc, "polygon")) == 4
    assert b.usdce_routes(T, T, "polygon") == [] and rs[-1][1] not in [p for _, p in b.routes(W, T, b.CHAINS["polygon"], "polygon")]
    # ドルどうしの手数料 0.01% の売り場は、2 本の道が同じ所を通ってもよい。ほかの売り場は重ねない
    x = bt.Batch.__new__(bt.Batch)
    x.api = b
    pair = lambda a, d: frozenset((bytes.fromhex(a[2:]), bytes.fromhex(d[2:])))  # noqa: E731
    assert x.thick((pair(e, U), b"\x00\x00\x64")) and not x.thick((pair(e, U), b"\x00\x01\xf4")) and not x.thick((pair(W, U), b"\x00\x00\x64")) and not x.thick(b"p" * 20)


def test_failure_falls_back_and_then_rests(monkeypatch, tmp_path):
    f, bt, b = load()
    c, _ = chain(f, bt, b, monkeypatch, tmp_path, lambda *a: None, [row(U, 5000)], [row(W, 9000)])
    calls = []

    def bad(chain_, method, params, *a, **k):
        calls.append(method)
        raise RuntimeError("the method eth_simulateV1 does not exist")
    monkeypatch.setattr(b, "rpc", bad)
    asked = []
    monkeypatch.setattr(c, "_try", lambda *a, **k: asked.append(a) or (None, "x"))
    for _ in range(bt.OFF_AFTER):
        assert c.batch.simulate(A) == (False, None)
        c.batch.fail_at = 0.0                    # 別の段での失敗
    n = len(calls)
    assert c.simulate(A) is None and len(calls) == n and asked      # 休んでいる間は前のやり方（1 本ずつ）だけ
    assert c.s["batch"]["turned_off"] == 1 and c.batch.off > time.time()


def test_too_much_gas_is_split_in_halves(monkeypatch, tmp_path):
    f, bt, b = load()
    c, m = chain(f, bt, b, monkeypatch, tmp_path, lambda *a: 5, [row(U, 5000)], [row(W, 9000)])
    real = m.rpc

    def capped(chain_, method, params, *a, **k):
        if len(params[0]["blockStateCalls"][0]["calls"]) > 10:
            raise RuntimeError("block gas limit reached")
        return real(chain_, method, params)
    monkeypatch.setattr(b, "rpc", capped)
    ok, x = c.batch.simulate(A)
    assert ok and x and max(len(q) for q in m.asked) <= 10


def test_halves_keep_the_sends_that_were_put_in_the_first_half(monkeypatch, tmp_path):
    """「入れたことにする」本（最低利益が ASK_ALL でない）が前の半分にあれば、後ろの半分の前にも並べる。忘れると、後ろの人を売る前の値段で確かめてしまう。"""
    f, bt, b = load()
    c, m = chain(f, bt, b, monkeypatch, tmp_path, lambda *a: 5, [], [])
    j = lambda i: (W, "part", i + 1, "direct:500", b.v3_path([W, U], [500]))  # noqa: E731
    put = c.batch.call_of(A, U, j(99), 0)
    part = [c.batch.call_of(A, U, j(i)) for i in range(3)] + [put] + [c.batch.call_of(B_, U, j(i)) for i in range(4)]
    assert bt.asks(part[0]) and not bt.asks(put)
    real, n = m.rpc, []

    def capped(chain_, method, params, *a, **k):
        q = params[0]["blockStateCalls"][0]["calls"]
        n.append(len(q))
        if len(q) > 6:
            raise RuntimeError('{"code": -38013, "message": "err: intrinsic gas too low: have 9116, want 28180 (supplied gas 9116)"}')
        return real(chain_, method, params)
    monkeypatch.setattr(b, "rpc", capped)
    rows = c.batch._ask([], part)
    assert len(rows) == 8 and n[0] == 8 and sorted(n[1:]) == [4, 5] and c.s["batch"]["halved"] == 1
    back = next(q for q in m.asked if len(q) == 5)
    assert back == [put] + part[4:]


def test_own_waiting_liquidations_go_first_and_a_new_one_asks_again(monkeypatch, tmp_path):
    f, bt, b = load()
    seen = []

    def gain(coll, debt, user, amount, path):
        seen.append(user)
        if user == A and len(c.sent_calls) == 1:      # 1 人目を試している間に、別の人の清算を出した
            c.sent_calls[C_] = {"from": b.OWNER, "to": c.contract, "data": "0x" + b.liq_data(W, U, C_, 7, bytes(43), 1).hex(), "gas": hex(2_000_000)}
        return 10 ** 6 if user == A else None
    c, m = chain(f, bt, b, monkeypatch, tmp_path, gain, [row(U, 500)], [row(W, 900)])
    c.sent_calls[B_] = {"from": b.OWNER, "to": c.contract, "data": "0x" + b.liq_data(W, U, B_, 7, bytes(43), 1).hex(), "gas": hex(2_000_000)}
    ok, x = c.batch.simulate(A)
    assert ok and x and c.s["batch"]["again_after_send"] == 1
    assert all(q[0]["gas"] == hex(2_000_000) for q in m.asked)      # どの回も、待っている自分の清算が先頭
    assert len(m.asked[-1]) - len(m.asked[0]) <= 1 and seen[-1] == A


def uad(b, debt_usd, hf):
    return True, b.encode(["uint256"] * 6, [int(debt_usd * 2e8), int(debt_usd * 1e8), 0, 8000, 0, int(hf * 1e18)])


def ticking(b, c, monkeypatch, rows):
    c.watch, c.last_full, b.TAG.v = list(rows), 1e12, "latest"
    monkeypatch.setattr(b, "live_twin", lambda n: False)
    monkeypatch.setattr(b, "head_of", lambda n: 5)
    monkeypatch.setattr(c, "read_watch", lambda w: [uad(b, *rows[u]) for u in w])
    monkeypatch.setattr(c, "get_ready", lambda h: None)
    monkeypatch.setattr(c, "ask_quotes", lambda h: None)


def test_biggest_debt_first_and_untried_before_tried(monkeypatch, tmp_path):
    f, bt, b = load()
    c, _ = chain(f, bt, b, monkeypatch, tmp_path, lambda *a: None, [], [])
    us = ["0x%040x" % (i + 1) for i in range(5)]
    rows = dict(zip(us, ((100, 0.99), (90_000, 0.98), (5000, 1.2), (700, 0.9), (2_000_000, 0.999))))
    ticking(b, c, monkeypatch, rows)
    got = []
    monkeypatch.setattr(c, "_many", lambda users, h, tag, cold=False: [got.append(u) or c.busy.discard(u) for u in users])
    c.tick(None)
    assert got == [us[4], us[1], us[3], us[0]] and c.s["due_max"] == 4
    rows["0x%040x" % 9] = (50, 0.5)                 # 新しく割れた小さい人は、もう試した大きい人より先
    c.watch = list(rows)
    for u in list(c.tried):
        c.tried[u] -= 1.0
        c.fell[u] -= 1.0
    c.tick(4)
    assert got[4] == "0x%040x" % 9 and got[5] == us[4]
    # まとめて試算できない市場は、同じ順で 1 人ずつ
    c.batch, c.tried, c._hands, got[:] = None, {}, None, []
    now = [0, 0]

    def one(u, h):
        now[0] += 1
        now[1] = max(now)
        time.sleep(0.01)
        got.append(u)
        now[0] -= 1
    monkeypatch.setattr(c, "handle", one)
    c.tick(4)
    assert got == [us[4], us[1], us[3], us[0], "0x%040x" % 9] and now[1] == 1


def test_everyone_is_tried_together_and_sent_from_the_biggest_profit(monkeypatch, tmp_path):
    """12 人が同時に割れたとき、1 人ずつ聞くのではなく、段をそろえてまとめて聞く。"""
    f, bt, b = load()
    us = ["0x%040x" % (i + 1) for i in range(12)]
    c, m = chain(f, bt, b, monkeypatch, tmp_path, lambda coll, debt, user, n, path: (int(user, 16) * 10 ** 6 if int(user, 16) != 5 else None), [row(U, 900)], [row(W, 1500)])
    ticking(b, c, monkeypatch, {u: (900, 0.99) for u in us})
    got, bad = [], [1]
    monkeypatch.setattr(c, "_handle", lambda u, h, best=None, asked=False, share=None, t_detect=None: got.append((u, best, asked, share)))
    monkeypatch.setattr(c, "quotes", lambda h: bad.pop() / 0 if bad else (0.05, (10 ** 11, 23 * 10 ** 10, 3 * 10 ** 10)))      # 1 回目の値段の読みは失敗する：聞き直す
    c.tick(None)
    assert soon(lambda: not c.busy) and not bad and len(got) == 12 and len(m.asked) <= 9 and c.s["errors"] == 0
    sent = [(u, x["profit"]) for u, x, *_ in got if x]
    assert sorted(sent) == [(u, int(u, 16) * 10 ** 6) for u in us if u != us[4]]      # 取り違えない
    assert sent[0][0] == us[0] and [p for _, p in sent[1:5]] == [x * 10 ** 6 for x in (12, 11, 10, 9)]      # 道を探した 1 人目が先、ほかは利益の大きい順
    assert [x for u, x, *_ in got if u == us[4]] == [None] and all(asked for _, _, asked, _ in got)


def test_a_slow_answer_does_not_stop_the_watch_and_is_not_tried_twice(monkeypatch, tmp_path):
    f, bt, b = load()
    c, _ = chain(f, bt, b, monkeypatch, tmp_path, lambda *a: None, [], [])
    c.c["block_sec"] = 1.0
    us = ["0x%040x" % (i + 1) for i in range(3)]
    ticking(b, c, monkeypatch, {u: (9000 - i, 0.99) for i, u in enumerate(us)})
    gate, got = threading.Event(), []

    def slow(users, h, tag, cold=False):
        got.append(list(users))
        if len(got) == 1:
            gate.wait(5)
        for u in users:
            c.busy.discard(u)
    monkeypatch.setattr(c, "_many", slow)
    c.watch = us[:1]
    t = time.time()
    c.tick(None)
    assert 0.2 < time.time() - t < 0.95 and c.busy == {us[0]}
    c.watch, c.tried[us[0]] = us, 0.0
    c.tick(4)
    gate.set()
    assert got == [[us[0]], [us[1], us[2]]]


def test_new_fallers_are_retried_every_block_only_with_batch(monkeypatch, tmp_path):
    f, bt, b = load()
    c, _ = chain(f, bt, b, monkeypatch, tmp_path, lambda *a: None, [], [])
    c.fell[A] = time.time()
    c.back_off(A)
    assert c.wait_of(A) == c.c["block_sec"] * 0.5 and A not in c.wait
    c.fell[A] = time.time() - b.FRESH_SEC - 1      # 2 分たったら、前と同じ倍々の待ち
    assert c.wait_of(A) == 30
    c.back_off(A)
    assert c.wait_of(A) == 60
    c.big.add(C_)                                 # 大きい借り手は 12 秒より空けない（1 本ずつ聞くチェーンは 120 秒まで）
    for want in (b.PARTIAL_WAIT_MANY, b.PARTIAL_WAIT_MAX):
        for _ in range(9):
            c.back_off(C_)
        assert c.wait_of(C_) == want
        c.batch = None
    c.fell[B_] = time.time()
    assert c.wait_of(B_) == 30


gas_gwei = [100]      # 基本料金（試すごとに変える）
all_in = [False]       # 出した取引は全部ブロックに入った、と答えるか


def crowd(b, tip, low=None):
    """混み具合を聞く仕事の答え（mid_tip）：（目安のチップ, 下から 10% の線）。gwei で書く。"""
    return b.submit(lambda: (int(tip * 10 ** 9), int((tip / 1.5 if low is None else low) * 10 ** 9)))


def sender(b, monkeypatch, tmp_path, balance, limits=None, base=100):
    gas_gwei[0], all_in[0] = base, False
    limits = limits or {"x_per_tx_usd": 5, "n_daily_loss_usd": 20, "max_gas_gwei": {"polygon": 3000}}
    monkeypatch.setattr(b, "MODE", "send")
    monkeypatch.setattr(b, "HERE", tmp_path)
    monkeypatch.setattr(b, "KILL", tmp_path / "KILL")
    monkeypatch.setattr(b, "log_event", lambda e: events.append(e))
    monkeypatch.setattr(b, "sign_tx", lambda tx, s: tx)
    monkeypatch.setattr(b, "nonce_shared", lambda n: -1)
    monkeypatch.setattr(b, "nonce_share", lambda n, v: None)
    monkeypatch.setattr(b, "_OUT", {})
    events, sent, asked = [], [], []

    def rpc(chain_, method, params, *a, **k):
        asked.append(method)
        if method == "eth_getTransactionCount":
            return "0x7" if params[1] == "pending" or not all_in[0] else hex(7 + len({t["nonce"] for t in sent}))      # latest：もう入った番号の数。ふだんは、まだ 1 本も入っていない
        if method == "eth_sendRawTransaction":
            sent.append(params[0])
            return "0xh%d" % params[0]["nonce"]
        if method == "eth_getBlockByNumber":
            return {"baseFeePerGas": hex(gas_gwei[0] * 10 ** 9)}
        if method == "eth_getTransactionReceipt":
            return None
        raise AssertionError(method)
    monkeypatch.setattr(b, "rpc", rpc)
    c = b.Chain("polygon", dict(b.CHAINS["polygon"]), {}, limits, b.Ledger(tmp_path / "l.json"), None)
    c.contract, c.reserves = "0x" + "cc" * 20, {}
    monkeypatch.setattr(c, "native_usd", lambda: 0.05)
    monkeypatch.setattr(c, "tip_quote", lambda: 30 * 10 ** 9)
    monkeypatch.setattr(c, "balance_quote", lambda: int(balance * 1e18))
    best = {"collateral": W, "debt": U, "amount": 1, "fee": "direct:500", "path": "00", "profit": 300 * 10 ** 6, "profit_usd": 300.0, "debt_price": 10 ** 8,
            "debt_dec": 6, "size": "part", "gas_used": 1_500_000, "gas_max": 3_000_000}
    monkeypatch.setattr(c, "simulate", lambda u: dict(best))
    c.batch = object()
    return c, sent, asked, events


def test_sends_in_one_block_share_the_balance_and_the_number(monkeypatch, tmp_path):
    """1 人ずつ決まって、残高は 4 POL。1 本目が残り全部を押さえず、8 人とも出せる（1.5 倍まで上げるのは、次の大きい人の分＝1,000 万ガスを残せる間だけ）。"""
    _, _, b = load()
    c, sent, asked, events = sender(b, monkeypatch, tmp_path, 4.0)
    users = ["0x%040x" % i for i in range(1, 9)]
    for u in users:
        c.handle(u, 1)
    assert [t["nonce"] for t in sent] == [7, 8, 9, 10, 11, 12, 13, 14] and asked.count("eth_getTransactionCount") == 1      # 番号は 1 ブロックに 1 回だけ聞く
    assert all(t["gas"] == int(1_500_000 * 1.3) + 100_000 for t in sent)      # ガスの枠は、試算で実際に使った分から
    use = [t["gas"] * t["maxFeePerGas"] for t in sent]
    floor = sent[0]["gas"] * 142.5e9      # 次のブロックに入れる値段（基本料金の 1.125 倍＋標準のチップ）
    assert floor * 1.5 < use[0] <= floor * 1.6 and all(x >= floor for x in use) and sum(use) <= 4 * 10 ** 18 and use == sorted(use, reverse=True)
    assert set(c.sent_calls) == set(users) and len(c.inflight) == 8 and "skip_balance" not in c.s and "eth_estimateGas" not in asked
    c.handle(A, 1)                                # 残りは 0.8 POL：もう 1 人は出せて、その次から残高不足
    c.handle(B_, 1)
    c.handle(C_, 1)
    assert len(sent) == 10 and c.s["skip_balance"] == 1 and events[-1]["event"] == "skip_balance"


def test_the_balance_goes_to_the_biggest_first_and_numbers_follow_the_price(monkeypatch, tmp_path):
    """まず見込みの大きい人から「次のブロックに入れる値段」の分を渡し、残りで、大きい人から 1.5 倍まで上げ、50 POL を超えて余っている分だけで上限へ。値段は番号の後ろほど安いか同じ。"""
    _, _, b = load()
    c, *_ = sender(b, monkeypatch, tmp_path, 1.7)
    one = c.simulate(A)
    who = ["0x%040x" % i for i in range(1, 7)]
    gas = (int(1_500_000 * 1.3) + 100_000) * 107 // 100
    floor = 1425 * 10 ** 8                       # 基本料金 100 の 1.125 倍＋チップ 30
    price = lambda w: w / gas / floor  # noqa: E731
    rows = [(u, {**one, "profit_usd": float(p)}) for u, p in zip(who, (50, 300, 200, 90, 2, 100))] + [(C_, None)]
    out = c.shares(rows, 1)                      # 1.7 POL：入れる値段の分（1 人 0.313）で大きい 5 人まで。余りの 0.137 は次の大きい人のために残す（上げない）
    assert [u for u, _, _ in out] == [who[1], who[2], who[5], who[3], who[0], who[4], C_] and out[-1] == (C_, None, None)
    assert [round(price(w), 2) for _, _, w in out[:-1]] == [1, 1, 1, 1, 1, 0]
    # 残高が多ければ全員 1.5 倍。50 POL を超えて余っていれば、大きい人から上限（3,000 gwei）まで。小口を 1.5 倍より上げるのは、費用が利益の 1 割に収まる分だけ
    def again(pol, *who_usd):
        c._bal, c._quotes = (0.0, None), {}
        monkeypatch.setattr(c, "balance_quote", lambda: int(pol * 10 ** 18))
        return [(u, round(price(w), 2)) for u, _, w in c.shares([(u, {**one, "profit_usd": p}) for u, p in who_usd], 2)]
    assert again(12, (who[0], 0.2), (who[1], 300.0), (who[2], 40.0)) == [(who[1], 1.5), (who[2], 1.5), (who[0], 1.5)]
    assert again(60, (who[0], 0.05), (who[1], 300.0), (who[2], 40.0)) == [(who[1], round(3000 / 142.5, 2)), (who[2], 9.44), (who[0], 1.5)]
    assert again(120, (who[0], 0.05), (who[1], 300.0), (who[2], 40.0))[:2] == [(who[1], round(3000 / 142.5, 2)), (who[2], round(3000 / 142.5, 2))]
    c._bal, c._quotes = (0.0, None), {}      # ほぼ必ず入る値段（1.5 倍）のガス代 0.0234 ドルと余裕 0.01 ドルが、利益の 8 割に収まらない（0.0417 ドル未満）：送らない
    assert [(u, w == -1) for u, _, w in c.shares([(who[0], {**one, "profit_usd": 0.041}), (who[1], {**one, "profit_usd": 0.042})], 2)] == [(who[1], False), (who[0], True)]
    # 結果を待っている取引が使いうる分は配らない
    c._bal, c._quotes, b.outbox("polygon").wei = (0.0, None), {}, int(119.6 * 10 ** 18)
    assert [round(price(w), 2) for _, _, w in c.shares([(A, dict(one)), (B_, dict(one))], 3)] == [1, 0]
    # 残高が読めなければ、少し前に読めた値で分ける。それも無い・表に無いチェーンは分けない（今までどおり残り全部）
    monkeypatch.setattr(c, "balance_quote", lambda: None)
    c._quotes = {}
    assert [round(price(w), 2) for _, _, w in c.shares([(A, dict(one))], 4)] == [1]
    c._quotes, c.was = {}, {}
    assert c.shares([(A, dict(one))], 5) == [(A, one, None)]
    o = b.Chain("arbitrum", dict(b.CHAINS["arbitrum"]), {}, {}, None, None)
    assert o.shares([(A, dict(one))], 1) == [(A, one, None)]


def test_a_big_liquidation_is_not_priced_below_the_small_ones(monkeypatch, tmp_path):
    """12-03 の 98390742 の形：残高 44.8 POL で 5 人が同時に割れ、直前のブロックの真ん中のチップは 948 gwei。
    前は、見込み 2,435 ドル（枠 800 万ガス）が残高の 12 分の 1 を割って 445 gwei、2 ドルの小さい方が 1,338 gwei で、5 本とも入れなかった。"""
    _, _, b = load()
    c, *_ = sender(b, monkeypatch, tmp_path, 44.8)
    c.mids, c.mids_at = [crowd(b, 948)], time.time()
    one, who = c.simulate(A), ["0x%040x" % i for i in range(1, 6)]
    rows = [(u, {**one, "profit_usd": p, "gas_used": g, "gas_max": 12_000_000}) for u, p, g in zip(who, (1.3, 2435.0, 331.0, 2.1, 37.0), (900_000, 6_100_000, 5_500_000, 1_100_000, 3_000_000))]
    out = [(u, w / (b.gas_room(x, False) * 107 // 100) / 1e9) for u, x, w in c.shares(rows, 1)]
    assert [u for u, _ in out] == [who[1], who[2], who[4], who[3], who[0]]
    gwei = [p for _, p in out]
    assert 2700 < gwei[1] <= gwei[0] < 2800 and gwei[2:] == [0, 0, 0]      # 見込みのほとんどを占める 2 人に、残高いっぱいまで。37 ドルの 1 人を入れると、2 人の入る割合が下がる分の方が大きい


def test_small_ones_leave_the_balance_for_the_next_big_one(monkeypatch, tmp_path):
    """12-05 の 98513282 の形：入れる値段は 450 gwei。見込み 0.1〜12 ドルの清算を 20 本出して 60 POL を使い切り、すぐ後の 182・155・95 ドルを 1 本も出せなかった。"""
    _, _, b = load()
    for fills, least in ((True, 4.5), (False, 13.5)):      # 勝ったら POL が足される契約なら 1,000 万ガス分、足されない契約なら 3,000 万ガス分を残す
        c, *_ = sender(b, monkeypatch, tmp_path, 60.0)
        c.mids, c.mids_at, c.fills, pol = [crowd(b, 337.5)], time.time(), fills, [60.0]
        monkeypatch.setattr(c, "balance_quote", lambda pol=pol: int(pol[0] * 10 ** 18))
        one, n = c.simulate(A), [0, 0]

        def go(*who_usd, c=c):
            c._bal, c._quotes, c.mids_at = (0.0, None), {}, time.time()
            return [w / 1e18 for _, _, w in c.shares([(u, {**one, "profit_usd": p}) for u, p in who_usd], 1)]
        for _ in range(80):                                # 全部取り消されたとして、使ってよい分を丸ごと引く
            mid, tiny = go((A, 12.0), (B_, 0.9))
            n[0], n[1], pol[0] = n[0] + (mid > 0), n[1] + (tiny > 0), pol[0] - mid - tiny
        assert least <= pol[0] < least + 1.1 and n[0] > n[1] > 5 if fills else least <= pol[0] < least + 1.1 and n[0] >= n[1] > 5
        big = go((A, 182.0), (B_, 155.0), (C_, 95.0), ("0x" + "7a" * 20, 0.9))
        assert all(w > 0 for w in big[:3]) and big[3] == 0


def test_a_small_one_never_holds_up_the_numbers_behind_it(monkeypatch, tmp_path):
    """12-05 の 98507484 の形：基本料金 266.6・チップの目安 119.9 gwei。見込み 0.1 ドルの 1 本が 466 gwei しか払えず（次のブロックは 518 から）、8 ブロック入れなかった。
    後ろの番号の 5 本（見込み 287 ドル）も止まった。小口は、目安の 1.5 倍を払えるときだけ出し、実際に払う値段（基本料金＋チップ）もそこまで上げる。"""
    _, _, b = load()
    c, sent, _, events = sender(b, monkeypatch, tmp_path, 36.7)
    monkeypatch.setattr(c, "quotes", lambda head: (0.056, (int(266.6e9), int(119.9e9), int(119.9e9))))
    one = {**c.simulate(A), "gas_used": 1_350_000}
    c.handle(A, 1, best={**one, "profit": 95_000, "profit_usd": 0.095}, asked=True)      # 1.5 倍のガス代 0.07 ドルと余裕 0.01 ドルが、利益の 8 割に収まらない
    assert not sent and events[-1]["event"] == "skip_unprofitable" and not c.s.get("skip_balance")
    c.handle(A, 1, best={**one, "profit": 100_000, "profit_usd": 0.101}, asked=True)
    assert len(sent) == 1 and 266.6 + sent[0]["maxPriorityFeePerGas"] / 1e9 > 518 * 1.1 and sent[0]["maxFeePerGas"] / 1e9 > 1.49 * (266.6 * 1.125 + 119.9)


def test_a_price_that_cannot_enter_the_next_block_takes_no_number(monkeypatch, tmp_path):
    """混んだブロック：チップの目安が 900 gwei・下から 10% の線が 800。1 POL では入れる値段に届かないので、番号を使わずに見送る（出すと、後の番号の取引も止まる）。"""
    _, _, b = load()
    c, sent, asked, events = sender(b, monkeypatch, tmp_path, 1.0)
    c.mids, c.mids_at = [crowd(b, 900, 800), crowd(b, 300)], time.time()
    best = c.simulate(A)
    c.handle(A, 1, best=dict(best), asked=True)
    assert not sent and events[-1]["event"] == "skip_balance" and "eth_getTransactionCount" not in asked[1:] and not c.sent_calls
    monkeypatch.setattr(c, "balance_quote", lambda: 5 * 10 ** 18)
    c._quotes = {}
    c.handle(A, 2, best=dict(best), asked=True)
    assert sent[0]["maxPriorityFeePerGas"] >= 900 * 10 ** 9 and sent[0]["maxFeePerGas"] >= (112.5 + 900) * 10 ** 9


def test_the_floor_comes_from_the_tips_of_the_last_block(monkeypatch, tmp_path):
    """入れる値段の目安＝直前のブロックの「下から 30% の線」の 1.5 倍（満杯のブロック 3,461 で、次に入るのは 97〜98%）。"""
    _, _, b = load()
    c, *_ = sender(b, monkeypatch, tmp_path, 5.0)
    asked, block, naps = [], [8], []

    def rpc(chain_, method, params, *a, **k):
        asked.append((method, params))
        return {"oldestBlock": hex(block[0]), "reward": [[hex(208 * 10 ** 9), hex(400 * 10 ** 9)]]}
    monkeypatch.setattr(b, "rpc", rpc)
    monkeypatch.setattr(b.time, "sleep", naps.append)
    assert c.mid_tip() == (600 * 10 ** 9, 208 * 10 ** 9) and asked == [("eth_feeHistory", ["0x1", "latest", [10, 30]])] and not naps
    c.head_no = 9                                # 1 つ前のブロックの答え：1 回だけ聞き直す
    assert c.mid_tip() == (600 * 10 ** 9, 208 * 10 ** 9) and len(asked) == 3 and len(naps) == 1
    monkeypatch.undo()
    c, *_ = sender(b, monkeypatch, tmp_path, 5.0)
    monkeypatch.setattr(b, "rpc", lambda *a, **k: 1 / 0)
    assert c.mid_tip() == (0, 0)                 # 読めなければ、標準のチップだけで決める
    monkeypatch.setattr(b, "rpc", lambda n, m, p, *a, **k: {"baseFeePerGas": hex(10 ** 11)} if m == "eth_getBlockByNumber" else "0x7")
    c.mids = [crowd(b, 0)]
    assert c.quotes(1)[1] == (10 ** 11, 230 * 10 ** 9, 30 * 10 ** 9)
    c.mids, c.mids_at = [crowd(b, 469, 300), crowd(b, 980, 700)], time.time()      # いまのブロックで聞いた分を使う（その前のブロックは、入れるかどうかとほとんど関係が無い）
    assert c.quotes(1)[1] == (10 ** 11, 669 * 10 ** 9, 469 * 10 ** 9) and c.mid(1) == 300 * 10 ** 9
    c.mids, c.mids_at = [crowd(b, 0), crowd(b, 700)], time.time()                  # 読めなかった：1 つ前で聞いた分
    assert c.quotes(1)[1][2] == 700 * 10 ** 9
    c.mids, c.mids_at = [b.submit(b.time.sleep, 2), crowd(b, 700)], time.time()    # いまのブロックの答えが返らない：長くは待たずに、1 つ前で聞いた分で決める
    t0 = b.time.time()
    assert c.quotes(1)[1][2] == 700 * 10 ** 9 and b.time.time() - t0 < 1
    c.mids_at, t0 = time.time() - b.MID_WAIT_SEC, b.time.time()      # 待つのは、聞いた時から数えて MID_WAIT_SEC まで（後から来た人が、もう一度最初から待たない）
    assert c.quotes(1)[1][2] == 700 * 10 ** 9 and b.time.time() - t0 < 0.1


def crowded(b, monkeypatch, tmp_path, balance, base, tip, low, cap=3000):
    """混んだブロックの見張り。戻り値：配り方（名前 → 値段の gwei。送らない人は 0 か -1）を返す関数と、送る係一式。"""
    c, sent, asked, events = sender(b, monkeypatch, tmp_path, balance, {"x_per_tx_usd": 5, "n_daily_loss_usd": 20, "max_gas_gwei": {"polygon": cap}}, base=base)
    c.mids, c.mids_at = [crowd(b, tip, low)], time.time()
    one = c.simulate(A)

    def go(*usd, gas=1_500_000):
        rows = [("0x%040x" % (i + 1), {**one, "profit_usd": float(p), "gas_used": gas}) for i, p in enumerate(usd)]
        out = {int(u, 16) - 1: (b.gas_room(x, False), w, x) for u, x, w in c.shares(rows, 1)}
        return [out[i][1] if out[i][1] <= 0 else round(out[i][1] / (out[i][0] * 107 // 100) / 1e9) for i in range(len(usd))], out[0][2]
    return go, c, sent, asked, events


def test_when_the_usual_price_is_over_the_limit_it_goes_at_the_limit_if_that_can_enter(monkeypatch, tmp_path):
    """02-01 の 82382513 の形：基本料金 1,365。チップの目安は 5,214 gwei（同じ 6,000 gwei の取引が大量）で、値段の上限 3,000 を超える。下から 10% の線は 1,061 で、上限ちょうどなら 8〜9 割入れる。
    前は、このブロックで見込み 688・238・234 ドルの清算を 1 本も出さなかった。上限そのものは変えない。"""
    _, _, b = load()
    go, c, sent, asked, events = crowded(b, monkeypatch, tmp_path, 120.0, 1365, 5214, 1061)
    prices, first = go(688, 238, 234, 12)
    assert prices[:3] == [3000, 3000, 3000] and first["pay_in"] == 3000 * 10 ** 9
    best = {**c.simulate(A), "profit": 688 * 10 ** 6, "profit_usd": 688.0}
    c.handle(A, 1, best=best, asked=True)
    assert [t["maxFeePerGas"] for t in sent] == [3000 * 10 ** 9] and sent[0]["maxPriorityFeePerGas"] == (3000 - 1365) * 10 ** 9      # 残りは全部チップに
    assert events[-1]["event"] == "sent" and events[-1]["pay_in"] == 3000 * 10 ** 9


def test_at_the_limit_nothing_is_sent_when_it_would_not_enter(monkeypatch, tmp_path):
    """10% の線も高い（6,000 gwei）：上限ちょうどでは入れないので、番号を使わずに見送る。小口は、ほぼ入る値段でなければ出さない。混み具合が読めないときは、目安だけで決める（上限を超えるなら、だれも出さない）。"""
    _, _, b = load()
    go, c, sent, asked, events = crowded(b, monkeypatch, tmp_path, 60.0, 1287, 9000, 6000)
    best = {**c.simulate(A), "profit": 688 * 10 ** 6, "profit_usd": 688.0}
    c.handle(A, 1, best=best, asked=True)
    assert not sent and not c.sent_calls and events[-1]["event"] == "skip_gas_price_over_cap"
    go, c, *_ = crowded(b, monkeypatch, tmp_path, 120.0, 1331, 2046, 1500)      # 10% の線の 1.07 倍：8 割弱。大口は出すが、小口は待つ
    assert go(688, 12)[0] == [3000, 0]
    go, c, *_ = crowded(b, monkeypatch, tmp_path, 60.0, 1331, 2046, 0)         # 10% の線が読めない
    prices, first = go(688, 12)
    assert prices == [0, 0] and "pay_in" not in first


def test_the_price_and_the_number_of_people_are_worth_most_together(monkeypatch, tmp_path):
    """入る割合 × 配れる人の見込みの合計 − ガス代が、いちばん大きい人数と値段。値段は、残高と上限で払える所まで（ガス代 0.1〜0.5 ドルより、入れない 1 割の方がずっと高い）。"""
    _, _, b = load()
    gas = (int(1_500_000 * 1.3) + 100_000) * 107 // 100                        # 1 人 219 万
    pol = lambda n, gwei: n * gas * gwei / 1e9 * 1.0001  # noqa: E731
    for n, price, usd, want in (                                               # 目安は 400 × 9/8 + 900 ＝ 1,350 gwei。10% の線は 500
            (3, 3000, (300, 250, 200), [3000] * 3),                            # 残高が多い：上限まで
            (3, 1350, (300, 250, 200), [1350] * 3),
            (3, 1100, (300, 250, 200), [1100] * 3),                            # 目安なら 2 人。1,100 まで下げれば 3 人とも入れる（10% の線の 1.36 倍）
            (3, 1100, (300, 250, 31), [1650, 1650, 0]),                        # 3 人目の見込みが小さい：値段を下げず、2 人に全部
            (3, 700, (300, 250, 200), [1050, 1050, 0]),                        # 3 人には、入れない値段（10% の線の 0.56 倍）しか払えない
            (1, 600, (300, 250, 200), [0, 0, 0])):                             # 1 人にも足りない
        go, *_ = crowded(b, monkeypatch, tmp_path, pol(n, price), 400, 900, 500)
        got, first = go(*usd)
        assert got == want and first.get("pay_in") == (pytest.approx(want[0] * 10 ** 9, rel=0.001) if 0 < want[0] < 1350 else None), (n, price, usd)


def test_with_balance_to_spare_the_big_ones_are_raised_so_they_do_not_stand_behind_the_others(monkeypatch, tmp_path):
    """01-30 の 82308597 の形：基本料金 977・目安 1,309・10% の線は 104 で、入るだけなら 1,650 gwei（線の 6 倍）で足りる。その値段だと同じブロックの相手の後ろに並び、
    見込み 1,038 ドルの 1 本が取り消された（1.5 倍の 1,964 gwei なら勝てた）。次の大きい人の分（1,000 万ガス＝13 POL）を残せるときだけ、大きい人から上げる。"""
    _, _, b = load()
    go, *_ = crowded(b, monkeypatch, tmp_path, 45.0, 977, 210, 104)
    assert go(3300, 1038, 45)[0] == [1964, 1964, 1964]
    go, *_ = crowded(b, monkeypatch, tmp_path, 23.9, 977, 210, 104)            # 3 人に配ると、残りは 13 POL：上げない
    assert go(3300, 1038, 45)[0] == [1650, 1650, 1650]


def test_the_chance_to_enter_grows_with_the_tip():
    _, _, b = load()
    xs = [b.enter_odds(x / 100) for x in range(0, 701)]
    assert xs[0] == 0 and xs == sorted(xs) and xs[-1] == b.ENTER[-1][1] and b.enter_odds(1.0) == 0.69 and abs(b.enter_odds(0.875) - 0.41125) < 1e-9
    assert b.ENTER_MIN < b.enter_odds(1.0) < b.ENTER_OK < b.enter_odds(1.5)


def test_the_middle_tip_is_asked_at_every_block_only_when_someone_is_near(monkeypatch, tmp_path):
    f, bt, b = load()
    c, _ = chain(f, bt, b, monkeypatch, tmp_path, lambda *a: None, [], [])
    ticking(b, c, monkeypatch, {A: (100, 1.5)})
    n, h = [], [5]
    monkeypatch.setattr(b, "head_of", lambda x: h[0])
    monkeypatch.setattr(c, "mid_tip", lambda: n.append(1) or (7, 5))
    c.tick(4)
    assert c.hf[A] == 1.5 and not n and not c.mids      # 静かな日は聞かない
    c.hf[A] = 1.001
    c.watch = [A]
    monkeypatch.setattr(c, "read_watch", lambda w: [uad(b, 100, 1.001)])
    for h[0] in (6, 7, 8):
        c.tick(h[0] - 1)
    assert soon(lambda: len(n) == 3) and len(c.mids) == 2
    c.tick(8)                                    # 同じブロックの中では聞き直さない
    assert len(n) == 3
    # いきなり割れた（前から見えていなかった）人を試すとき：まだ聞いていないので、その場で聞く。聞いてあれば聞かない
    monkeypatch.setattr(c, "_many", lambda *a: None)
    c.mids = []
    c.work_many([B_], 8)
    assert soon(lambda: len(n) == 4) and c.mid() == 7
    c.work_many([C_], 8)
    assert len(n) == 4
    c.batch, c.mids = None, []
    h[0] = 9
    c.tick(8)
    assert len(n) == 4 and not c.mids


def test_the_least_profit_is_two_tenths_on_polygon_and_never_below_the_cost(monkeypatch, tmp_path):
    _, _, b = load()
    least = lambda tx: int(tx["data"][10 + 64 * 5:10 + 64 * 6], 16)  # noqa: E731
    c, sent, _, events = sender(b, monkeypatch, tmp_path, 50.0)
    best = c.simulate(A)
    c.handle(A, 1, best=dict(best), asked=True)
    assert least(sent[0]) == 60 * 10 ** 6         # 300 ドルの 2 割
    small = {**best, "profit": 100_000, "profit_usd": 0.1}
    c.handle(B_, 1, best=small, asked=True)      # 小口：2 割（0.02 ドル）ではガス代に届かない → ガス代の上限＋余裕
    cost = events[-1]["gas"] * sent[1]["maxFeePerGas"] / 1e18 * 0.05
    assert least(sent[1]) >= (cost + b.SAFETY_USD) * 1e6 > 20_000
    monkeypatch.setattr(b, "KEEP_TENTHS", {})    # 表に無いチェーンは 8 割のまま
    c.handle(C_, 1, best=dict(best), asked=True)
    assert least(sent[2]) == 240 * 10 ** 6


def test_price_is_lowered_to_the_share_without_an_estimate(monkeypatch, tmp_path):
    """基本料金 800 gwei・残高 4 POL：標準の値（基本料金の 2 倍）では 1 本 3.3 POL になる。入れる一番安い値段まで下げて、見積もり直さずに出す。"""
    _, _, b = load()
    c, sent, asked, events = sender(b, monkeypatch, tmp_path, 4.0, base=800)
    monkeypatch.setattr(c, "simulate", lambda u, f=c.simulate: {**f(u), "profit": 35 * 10 ** 6, "profit_usd": 35.0})
    c.handle(A, 1)
    assert len(sent) == 1 and "eth_estimateGas" not in asked
    t = sent[0]
    assert t["gas"] * t["maxFeePerGas"] <= 2.5e18 and 946 * 10 ** 9 > t["maxFeePerGas"] >= 930 * 10 ** 9 and t["maxPriorityFeePerGas"] == t["maxFeePerGas"] - 800 * 10 ** 9      # 残高が少ない：上げない
    c.handle(B_, 1)      # 残り 2.06 POL：一番安い値段（2.04 POL）で、もう 1 人出せる
    c.handle(C_, 1)      # 残り 0.1 POL：入れない
    assert len(sent) == 2 and c.s["skip_balance"] == 1 and "eth_estimateGas" not in asked


def test_balance_is_checked_again_inside_the_number_lock(monkeypatch, tmp_path):
    """同時に試した 2 人：どちらも「残高 10 POL」を見て値段を決めた後に、1 人目が先に出た。"""
    _, _, b = load()
    c, sent, _, events = sender(b, monkeypatch, tmp_path, 10.0)
    real = c.send

    def late(best, ev, *a, **k):
        if ev["user"] == B_:
            b.outbox("polygon").wei = held              # 値段を決めた後に、別の人の分が押さえられた
        return real(best, ev, *a, **k)
    monkeypatch.setattr(c, "send", late)
    held = int(9.99e18)
    c.handle(B_, 1)
    assert not sent and c.s["skip_balance"] == 1 and events[-1]["event"] == "skip_balance"
    held, b.outbox("polygon").wei = int(8.5e18), 0
    c.handle(B_, 2)
    assert len(sent) == 1 and sent[0]["gas"] * sent[0]["maxFeePerGas"] <= 1.5 * 10 ** 18
    assert sent[0]["maxFeePerGas"] >= 112 * 10 ** 9 and 0 <= sent[0]["maxPriorityFeePerGas"] <= sent[0]["maxFeePerGas"]


def test_kill_switch_and_daily_cap_still_stop_it(monkeypatch, tmp_path):
    _, _, b = load()
    c, sent, _, _ = sender(b, monkeypatch, tmp_path, 100.0, {"x_per_tx_usd": 5, "n_daily_loss_usd": 0.5, "max_gas_gwei": {"polygon": 3000}})
    for i in range(4):
        c.handle("0x%040x" % (i + 1), i)
    assert 0 < len(sent) < 4 and c.ledger.loss_today() <= 0.5      # 待っている分も 1 日の上限に数える
    c2, sent2, _, _ = sender(b, monkeypatch, tmp_path / "k", 100.0)
    (tmp_path / "k").mkdir()
    (tmp_path / "k" / "KILL").write_text("x")
    c2.handle(A, 1)
    assert not sent2


def test_receipts_are_asked_once_per_part_of_a_block():
    _, _, b = load()
    c = b.Chain("polygon", dict(b.CHAINS["polygon"]), {}, {}, None, None)
    g = c.receipt_gaps()
    assert g[0] == pytest.approx(0.9) and min(g) >= 0.6 and 60 <= sum(g) < 75
    c.batch = object()                            # 新しいブロックが見えたら起きる（nap）ので、最初は次のブロックを過ぎるまで長く
    assert c.receipt_gaps()[0] == pytest.approx(1.8)
    fast = b.Chain("arbitrum", dict(b.CHAINS["arbitrum"]), {}, {}, None, None)
    assert fast.receipt_gaps() == [0.2] * 15 + [1] * 57 and fast.receipt_gaps(True)[-1] == 5


def test_positions_read_before_are_the_same_as_one_by_one(monkeypatch):
    _, _, b = load()
    c = b.Chain("polygon", dict(b.CHAINS["polygon"]), {}, {}, None, None)
    x = ["0x" + "%02x" % i * 20 for i in range(1, 10)]
    c.reserves, c.oracle = {W: (0, x[0], x[1], 18), U: (1, x[2], x[3], 6), T: (2, x[4], x[5], 8)}, x[8]
    conf = {A: 0b000110, B_: 0b010001}              # A：W を担保・U を借入。B：W を借入・T は両方なし（ビット 4＝T の借入）
    bal = {(x[0], A): 3 * 10 ** 18, (x[3], A): 2000 * 10 ** 6, (x[1], B_): 10 ** 18, (x[5], B_): 5 * 10 ** 8}
    price = {W: 3000 * 10 ** 8, U: 10 ** 8, T: 10 * 10 ** 8}
    n = []

    def answer(to, data):
        sel, arg = data[:4], "0x" + data[16:36].hex() if len(data) >= 36 else ""
        if sel == b.S_UCONF:
            v = conf[arg]
        elif sel == b.S_PRICE:
            v = price[arg]
        else:
            v = bal.get((to, arg), 777 if to in c.reserves else 0)
        return v.to_bytes(32, "big")
    monkeypatch.setattr(b, "multicall", lambda ch, calls, par=False: n.append(len(calls)) or [(True, answer(to, d)) for to, d in calls])
    monkeypatch.setattr(b, "call", lambda ch, to, data, *a, **k: answer(to, data))
    one = {u: c.positions(u) for u in (A, B_)}
    n.clear()
    c.read_held([A, B_])
    c.take_px(b.multicall("polygon", c.px_calls()))
    assert len(n) == 3
    got = {u: c.positions(u) for u in (A, B_)}
    assert len(n) == 3 and [[list(r) for r in side] for u in (A, B_) for side in got[u]] == [[list(r) for r in side] for u in (A, B_) for side in one[u]]
    assert c.stock_of(U) == 777 and c.stock_of("0x" + "99" * 20) is None
    # 値段だけが動いたら、量は読み直さずに付いていく
    price[W] = 2700 * 10 ** 8
    c.take_px(b.multicall("polygon", c.px_calls()))
    assert c.held(A)[1][0][4] == 3 * 2700 and len(n) == 4
    # 借金の合計が見張りの値と合わない（ほかの人が一部を清算した）・どちらかが古いときは使わない
    c.uad[A] = 2000.0
    assert c.held(A)
    c.uad[A] = 1500.0
    assert c.held(A) is None and c.held(A, False)
    c.uad.pop(A)
    c._px = (time.time() - c.c["block_sec"] - 0.1, c._px[1])
    assert c.held(A) is None
    c._px = (time.time(), c._px[1])
    c._held[A] = (time.time() - b.HELD_MAX_SEC - 1, c._held[A][1])
    assert c.held(A) is None and c.held(B_)


def test_the_watch_reads_prices_and_balance_in_the_same_question(monkeypatch):
    _, _, b = load()
    c = b.Chain("polygon", dict(b.CHAINS["polygon"]), {}, {}, None, None)
    x = ["0x" + "%02x" % i * 20 for i in range(1, 10)]
    c.reserves, c.oracle, asked = {W: (0, x[0], x[1], 18), U: (1, x[2], x[3], 6)}, x[8], []

    def many(ch, calls, par=False):
        asked.append(calls)
        return [(True, (5 * 10 ** 18 if d[:4] == b.S_ETHBAL else 7).to_bytes(32, "big") * 6) for _, d in calls]
    monkeypatch.setattr(b, "multicall", many)
    assert len(c.read_watch([A, B_])) == 2 and len(asked[-1]) == 2 and c._bal[1] is None      # まとめて試算しない市場は、前と同じ問い合わせ
    c.batch, c._held = object(), {A: (0.0, [])}
    assert len(c.read_watch([A, B_])) == 2 and len(asked) == 2 and len(asked[-1]) == 2 + 1 + len(c.px_calls())
    assert c._bal[1] == 5 * 10 ** 18 and c._px[1] == {W: 7, U: 7} and c.stock_of(U) == 7


def test_nothing_is_asked_ahead_on_a_quiet_day(monkeypatch, tmp_path):
    f, bt, b = load()
    c, m = chain(f, bt, b, monkeypatch, tmp_path, lambda *a: None, [], [])
    monkeypatch.setattr(c, "new_quotes", lambda *a: 1 / 0)
    c.watch = [A, B_, C_]
    c.hf.update({A: 1.02, B_: 1.5})
    assert c.near() == [] and c.get_ready(1) is None and not m.asked
    c.hf.update({A: 1.004, B_: 0.999, C_: 1.0099})      # HF が 1 に近い順
    assert c.near() == [B_, A, C_]


def test_rehearsal_only_prepares_and_never_sends(monkeypatch, tmp_path):
    """割れる前の試算：担保の値段だけを下げた状態で、急がない列に聞く。結果は道と額の当たりだけで、送るのは割れた後に本当の状態で確かめてから。"""
    f, bt, b = load()
    c, m = chain(f, bt, b, monkeypatch, tmp_path, lambda coll, debt, user, n, path: 5 * 10 ** 6, [row(U, 900), row(T, 5)], [row(W, 1500), row(T, 9)], mode="send")
    c.reserves, c.oracle = {W: 0, U: 0, T: 0}, "0x" + "0e" * 20
    src = {W: "0x" + "51" * 20, U: "0x" + "52" * 20, T: "0x" + "53" * 20}
    monkeypatch.setattr(b, "multicall", lambda ch, calls, par=False: [(True, bytes(12) + bytes.fromhex(src["0x" + d[16:36].hex()][2:])) for _, d in calls])
    monkeypatch.setattr(c, "send", lambda *a, **k: 1 / 0)
    c.hf[A] = 1.005
    c.batch.rehearse([A])
    assert soon(lambda: not c.batch.trying) and m.asked and all(m.bulk) and c.batch.s["rehearsed"] == 1
    want = int(10 ** 8 * bt.REHEARSE_HF / 1.005)      # 借入と同じ資産（T）の値段は動かさない
    assert all(o == {src[W]: {"code": "0x7f" + word(want) + "60005260206000f3"}} for o in m.over)
    assert c.batch.ready(A)[1] == A and not c.inflight and c.s["sent"] == 0
    assert c.batch.good and "asked" not in c.batch.s and c.batch.fails == 0
    # 値段が動いていなければ、やり直さない
    n = len(m.asked)
    c.batch.tried[A] = (time.time() - 100, 1.005)
    c.batch.rehearse([A])
    assert not c.batch.trying and len(m.asked) == n
    c.hf[A] = 1.002
    c.batch.rehearse([A])
    assert soon(lambda: not c.batch.trying) and len(m.asked) > n and c.batch.tried[A][1] == 1.002
    # 割れた後の試算は、値段を変えずに急ぐ列で聞く
    n = len(m.asked)
    c.batch.simulate(A)
    assert len(m.asked) > n and not any(m.bulk[n:]) and not any(m.over[n:])


def test_failed_rehearsals_rest_without_stopping_the_real_one(monkeypatch, tmp_path):
    f, bt, b = load()
    c, m = chain(f, bt, b, monkeypatch, tmp_path, lambda *a: 5 * 10 ** 6, [row(U, 900)], [row(W, 1500)])
    c.reserves, c.oracle, n = {W: 0}, "0x" + "0e" * 20, []
    monkeypatch.setattr(b, "multicall", lambda ch, calls, par=False: [(True, bytes(12) + b"\x51" * 20) for _ in calls])
    real = m.rpc

    def rpc(chain_, method, params, timeout=8, bulk=False):
        if bulk:
            n.append(1)
            raise RuntimeError("state override is not supported")
        return real(chain_, method, params)
    monkeypatch.setattr(b, "rpc", rpc)
    c.hf[A] = 1.005
    for _ in range(bt.OFF_AFTER + 2):
        c.batch.tried.clear()
        c.batch.rehearse([A])
        assert soon(lambda: not c.batch.trying)
    assert len(n) == bt.OFF_AFTER and c.batch.re_off > time.time() and "not supported" in c.batch.s["rehearse_error"]
    assert c.batch.off == 0 and c.batch.simulate(A)[1]["profit"] == 5 * 10 ** 6


def shape(b, coll, usd, fee, path=None):
    """組 (担保, 名前, 量, 道の名前, 経路)。"""
    return coll, "part", int(usd * 1e6), f"direct:{fee}", path or b.v3_path([coll, U], [fee])


def test_people_who_share_a_pool_are_checked_in_the_order_they_are_sent(monkeypatch, tmp_path):
    """割れる前に試しておいた人たちは、続けて入れたとして 1 往復で確かめる。同じ売り場に重なる人は、別の売り場の組に替える。"""
    f, bt, b = load()
    now = {}
    c, m = chain(f, bt, b, monkeypatch, tmp_path, lambda coll, debt, user, n, path: now[user].get(path), [row(U, 9000)], [row(W, 15_000)], pools=True)
    j = {fee: shape(b, W, 1000, fee) for fee in (500, 3000, 100)}

    def before(u, gains):
        c.batch.prev[u] = (time.time(), U, {j[fee]: (int(g * 1e6), 10 ** 6) for fee, g in gains.items()})
        now[u] = {j[fee][4]: int(g * 1e6) for fee, g in gains.items()}
    before(A, {500: 100, 3000: 50})
    before(B_, {500: 90, 3000: 70})
    rows = [c.batch.ready(u) for u in (B_, A)]
    good, again, none, _ = c.batch.chain(rows)
    assert [(u, x["fee"], x["profit"]) for u, x in good] == [(A, "direct:500", 100 * 10 ** 6), (B_, "direct:3000", 70 * 10 ** 6)] and not again and not none
    assert len(m.asked) == 1 and not c.sent_calls      # 1 往復だけ。確かめただけで、まだ送っていない
    # 別の売り場が良くなければ（6 割未満）、1 人目が売った後の値段で確かめた同じ売り場のまま
    before(B_, {500: 90, 3000: 8})
    good, *_ = c.batch.chain([c.batch.ready(u) for u in (B_, A)])
    assert [(u, x["fee"], x["profit"]) for u, x in good] == [(A, "direct:500", 100 * 10 ** 6), (B_, "direct:500", 9 * 10 ** 6)]
    # 1 人目の見込みの売り場がもう使われていて、確かめに入れていない売り場に替わった：そこに重なる 2 人目は、もう一度確かめる
    before(A, {500: 100, 3000: 55})
    before(B_, {500: 20, 3000: 80})
    now[A][j[500][4]] = None
    good, again, none, _ = c.batch.chain([c.batch.ready(u) for u in (B_, A)])
    assert [(u, x["fee"]) for u, x in good] == [(A, "direct:3000")] and again == [B_] and not none
    # どの組も通らない人
    now[B_] = {}
    assert c.batch.chain([c.batch.ready(B_)]) == ([], [], [B_], [])
    # 聞けなかった人は、「取れる形が無い」と分ける
    before(A, {500: 100})
    monkeypatch.setattr(b, "rpc", lambda *a, **k: 1 / 0)
    assert c.batch.chain([c.batch.ready(A)]) == ([], [], [], [A]) and c.batch.fails == 1


def test_an_old_or_changed_rehearsal_is_not_used(monkeypatch, tmp_path):
    f, bt, b = load()
    debts = [row(U, 9000)]
    c, _ = chain(f, bt, b, monkeypatch, tmp_path, lambda *a: None, debts, [row(W, 15_000)])
    got = {shape(b, W, 1000, 500): (10 ** 7, 10 ** 6), shape(b, W, 1000, 3000): (None, 10 ** 6)}
    c.batch.prev[A] = (time.time(), U, got)
    usd, u, d, js, _ = c.batch.ready(A)
    assert (usd, u, d[0], len(js)) == (10.0, A, U, 1)
    c.batch.prev[A] = (time.time() - bt.READY_SEC - 1, U, got)
    assert c.batch.ready(A) is None
    c.batch.prev[A] = (time.time(), T, got)                    # 返す借入が替わった
    assert c.batch.ready(A) is None and c.batch.ready(B_) is None


def test_ready_people_go_out_before_the_others_are_searched(monkeypatch, tmp_path):
    f, bt, b = load()
    c, m = chain(f, bt, b, monkeypatch, tmp_path, lambda coll, debt, user, n, path: 7 * 10 ** 6, [row(U, 900)], [row(W, 1500)])
    got, gate = [], threading.Event()
    real = m.rpc

    def rpc(chain_, method, params, timeout=8, bulk=False):
        if len(params[0]["blockStateCalls"][0]["calls"]) > 5:      # 道を探す段は遅い
            gate.wait(5)
        return real(chain_, method, params)
    monkeypatch.setattr(b, "rpc", rpc)
    monkeypatch.setattr(c, "_handle", lambda u, h, best=None, asked=False, share=None, t_detect=None: got.append((u, bool(best))))
    monkeypatch.setattr(c, "shares", lambda rows, h: [(u, x, None) for u, x in rows])
    c.batch.prev[A] = (time.time(), U, {shape(b, W, 900, 500): (7 * 10 ** 6, 10 ** 6)})
    c._hands = b.ThreadPoolExecutor(8)
    c.busy.update((A, B_))
    c._many([B_, A], 1, "latest")
    assert got == [(A, True)] and c.busy == {B_}
    gate.set()
    assert soon(lambda: not c.busy) and got[1] == (B_, True)
    # 途中で壊れても、借り手を「試している」のままにしない
    c.busy.update((A, B_))
    monkeypatch.setattr(c.batch, "chain", lambda rows: 1 / 0)
    c._many([A], 1, "latest")
    assert c.busy == {B_} and c.s["errors"] == 1


def test_one_stage_never_asks_more_than_the_limit():
    _, bt, _ = load()
    want = {A: (U, list(range(300))), B_: (U, [1, 2]), C_: (T, list(range(100)))}
    got = bt.Batch.trim(want)
    n = {u: [j for x, _, j in got if x == u] for u in want}
    assert len(got) == bt.WAVE and n[B_] == [1, 2] and n[A] == list(range(len(n[A]))) and len(n[A]) >= len(n[C_]) > 90
    assert {d for u, d, _ in got if u == C_} == {T}


def test_rest_table_rests_markets_and_a_broken_table_stops_the_start(monkeypatch, tmp_path):
    _, _, b = load()
    rest = b.resting()
    known = {**b.CHAINS, **json.loads((BOT / "targets.json").read_text(encoding="utf-8"))}
    assert rest <= set(known) and "polygon" not in rest
    table = json.loads((BOT / "rest_chains.json").read_text(encoding="utf-8"))["rest"]
    assert all(len(v) >= 10 for v in table.values())      # 理由と日付を書く
    assert b.resting(part="rest_interest") == {"polygon"}      # 見張るが、時刻に合わせて送る部品は休ませる
    (tmp_path / "x.json").write_text("{")
    with pytest.raises(ValueError):
        b.resting(tmp_path / "x.json")
    with pytest.raises(OSError):
        b.resting(tmp_path / "none.json")


def test_batch_only_where_it_was_measured():
    f, bt, b = load()
    sys.modules["batch"], sys.modules["follow"] = bt, f
    try:
        for n, want in (("polygon", True), ("arbitrum", False), ("base", False)):
            c = b.Chain(n, dict(b.CHAINS[n]), {}, {}, None, None)
            c.load_batch()      # ここでは book.py を読み込めない：帳面だけ無しで、まとめた試算は使う
            assert (c.batch is not None) is want and "batch_error" not in c.s
            assert ("book_error" in c.s) is want and c.shelf() is None
    finally:
        sys.modules.pop("batch"), sys.modules.pop("follow")


def test_kms_keeps_its_connections(monkeypatch):
    pytest.importorskip("boto3")
    _, _, b = load()
    import boto3
    seen = {}
    monkeypatch.setattr(boto3, "client", lambda name, **k: seen.update(k, name=name) or object())
    b.KmsSigner("key", b.OWNER)
    c = seen["config"]
    assert seen["name"] == "kms" and c.read_timeout == 3 and c.connect_timeout == 2 and c.tcp_keepalive and c.max_pool_connections >= 8


def test_numbers_are_claimed_and_a_hole_is_filled_first(monkeypatch, tmp_path):
    """番号は鍵の中で押さえ、署名と送信は鍵の外で同時にする。断られて空いた番号は、次の人が先に埋める（空いたままだと後の番号が入らない）。"""
    _, _, b = load()
    monkeypatch.setenv("QD_NONCE_DIR", str(tmp_path))
    x = b.Outbox("polygon")
    assert [x.claim(7) for _ in range(4)] == [7, 8, 9, 10]
    x.settle(9, True)
    x.settle(7, True)                               # 順不同に終わっても、最後の番号は下がらない
    assert x.last == 9 and b.nonce_shared("polygon") == 9      # ほかのプログラムに見せる番号も
    x.settle(8, False, "insufficient funds for gas * price + value")
    assert x.holes == [8] and x.claim(7) == 8 and x.claim(7) == 11 and x.holes == []
    x.settle(8, False, "nonce too low: next nonce 9")      # もう使われていた番号は、空いた番号ではない
    assert x.holes == []
    x.settle(11, False, "underpriced")              # いちばん後ろの番号なら、そのまま次の人が使う
    assert x.holes == [] and x.claim(7) == 11
    x.settle(10, False, "x")
    assert x.holes == [10] and x.claim(11) == 12    # もうブロックに入った番号より前の穴は捨てる


def test_signing_is_done_side_by_side(monkeypatch, tmp_path):
    _, _, b = load()
    c, sent, _, _ = sender(b, monkeypatch, tmp_path, 100.0)
    monkeypatch.setattr(b, "sign_tx", lambda tx, s: time.sleep(0.2) or tx)
    best, c._hands = c.simulate(A), b.ThreadPoolExecutor(8)
    users = ["0x%040x" % i for i in range(1, 7)]
    t = time.time()
    for u in users:
        c.handle(u, 1, best=dict(best), asked=True)
    assert time.time() - t < 0.2 and soon(lambda: len(sent) == 6) and time.time() - t < 0.9      # 1 本ずつなら 1.2 秒
    assert sorted(x["nonce"] for x in sent) == [7, 8, 9, 10, 11, 12] and set(c.inflight) == set(users)


def test_a_refused_send_gives_everything_back(monkeypatch, tmp_path):
    _, _, b = load()
    c, sent, _, _ = sender(b, monkeypatch, tmp_path, 100.0)
    best, c._hands, real = c.simulate(A), b.ThreadPoolExecutor(8), b.rpc
    gate, no = threading.Event(), [7]

    def rpc(chain_, method, params, *a, **k):
        if method == "eth_sendRawTransaction" and params[0]["nonce"] in no:
            no.clear()
            gate.wait(5)
            raise RuntimeError("insufficient funds for gas * price + value")
        return real(chain_, method, params)
    monkeypatch.setattr(b, "rpc", rpc)
    for u in (A, B_):
        c.handle(u, 1, best=dict(best), asked=True)
    assert soon(lambda: len(sent) == 1)
    box, held = b.outbox("polygon"), c.ledger.loss_today()
    wei = box.wei
    gate.set()
    assert soon(lambda: A not in c.inflight) and set(c.inflight) == set(c.sent_calls) == {B_}
    assert box.wei == pytest.approx(wei / 2, rel=0.01) and c.ledger.loss_today() == pytest.approx(held / 2, rel=0.01) and box.holes == [7]
    c.handle(C_, 1, best=dict(best), asked=True)
    assert soon(lambda: len(sent) == 2) and sent[1]["nonce"] == 7


def test_signing_is_tried_again_once_so_no_number_is_left_open(monkeypatch, tmp_path):
    _, _, b = load()
    c, sent, _, _ = sender(b, monkeypatch, tmp_path, 100.0)
    n = []

    def sign(tx, s):
        n.append(tx["nonce"])
        if len(n) in (1, 3, 4):
            raise TimeoutError("kms")
        return tx
    monkeypatch.setattr(b, "sign_tx", sign)
    best = c.simulate(A)
    c.handle(A, 1, best=dict(best), asked=True)
    assert [t["nonce"] for t in sent] == [7] and n == [7, 7] and c.s["sign_again"] == 1
    with pytest.raises(TimeoutError):            # 2 回とも駄目：出ていないので、番号も残高も戻す
        c.handle(B_, 1, best=dict(best), asked=True)
    c.handle(C_, 1, best=dict(best), asked=True)
    assert [t["nonce"] for t in sent] == [7, 8] and B_ not in c.inflight and B_ not in c.sent_calls


def test_a_person_whose_send_was_cancelled_waits_longer_each_time(monkeypatch, tmp_path):
    f, bt, b = load()
    c, _ = chain(f, bt, b, monkeypatch, tmp_path, lambda *a: None, [], [])
    gap = lambda: round(c.lost[A][1] - time.time())  # noqa: E731
    for _ in range(2):                           # 続けて 2 回までは待たない（大きい借り手は、次のブロックでまた取れることが多い）
        c.note_lost(A, True)
        assert c.lost[A][1] == 0.0
    c.note_lost(A, True)
    assert gap() == 2
    c.note_lost(A, True)
    assert gap() == 4
    for _ in range(9):
        c.note_lost(A, True)
    assert gap() == b.LOST_MAX_SEC
    ticking(b, c, monkeypatch, {A: (5000, 0.99), B_: (5000, 0.99)})
    got = []
    monkeypatch.setattr(c, "work", lambda us, h: got.append(us))
    c.tick(None)
    assert got == [[B_]]
    c.note_lost(A, False)                        # 取れたら忘れる
    c.tick(None)
    assert A not in c.lost and set(got[1]) == {A, B_}
    c.batch = None                               # まとめて試算できないチェーンは、今までの待ち方だけ
    c.note_lost(A, True)
    assert not c.lost


def test_transactions_that_do_not_land_are_sent_again_every_block_from_the_smallest_number(monkeypatch, tmp_path):
    """12-30：待っている 12 本を同時に全部の口へ出し直すと、中継の枠を使い切り、そのブロックの試算が 1 秒遅れていた。その後の「先頭の 1 本を 2 回だけ」では、3 本以上失ったときに番号の穴が約 1 分残った。"""
    _, _, b = load()
    c, sent, _, _ = sender(b, monkeypatch, tmp_path, 100.0)
    box, seen, says = b.outbox("polygon"), [], {}

    def rpc(n, m, p, *a, fan=0, **k):
        seen.append((p[0], fan))
        if p[0] in says:
            raise says[p[0]]
        return "0xh"
    monkeypatch.setattr(b, "rpc", rpc)
    old = time.time() - b.STUCK * c.c["block_sec"] - 0.1
    box.out = {9: ("r9", old), 7: ("r7", old), 8: ("r8", old), 10: ("r10", old), 6: ("r6", time.time())}      # 6 は、いま出したばかり
    go = lambda head: (seen.clear(), c.push_stuck(head), soon(lambda: False, 0.1), sorted(seen))[3]  # noqa: E731
    assert go(100) == [("r7", 0), ("r8", b.FAN), ("r9", b.FAN)] and c.s["resent"] == 3      # 先頭は全部の口に、続きは絞って
    assert go(100) == []                          # 同じブロックでは 1 回だけ
    with box.lock:
        box.mined(8)                              # 8 までは入った
    assert set(box.out) == {9, 10} and go(101) == [("r10", b.FAN), ("r9", 0)]
    says["r9"] = RuntimeError("nonce too low: next nonce 10, tx nonce 9")
    go(102)
    assert set(box.out) == {10}                   # 「もう入った」と言われた番号は外す
    says["r10"] = RuntimeError("already known")
    assert go(103) == [("r10", 0)] and set(box.out) == {10}
    b.KILL.write_text("")
    assert go(104) == []                          # 停止スイッチの後は、前に署名した分も出さない


def test_no_answer_is_sent_again_until_the_stop_switch_even_while_waiting(monkeypatch, tmp_path):
    """返事の無かった送信の出し直し：届いた・断られた・返事が無い、の 3 つを分ける。待っている間に停止スイッチが置かれたら、もう出さない。"""
    _, _, b = load()
    sender(b, monkeypatch, tmp_path, 100.0)
    seen, says = [], []

    def rpc(n, m, p, *a, fan=0, **k):
        seen.append(p[0])
        if says and says[0]:
            raise says[0]
        return "0xh"
    monkeypatch.setattr(b, "rpc", rpc)
    monkeypatch.setattr(b, "AGAIN_SEC", 0.05)
    monkeypatch.setattr(b, "AGAIN_FOR", 0.3)
    assert b.send_again("polygon", "r7", 7) is True and seen == ["r7"]
    says[:] = [RuntimeError("already known")]
    assert b.send_again("polygon", "r7", 7) is True and len(seen) == 2
    says[:] = [RuntimeError("no_answer")]
    seen.clear()
    assert b.send_again("polygon", "r7", 7) is None and len(seen) >= 3
    seen.clear()
    threading.Timer(0.02, lambda: b.KILL.write_text("")).start()      # 1 回目を出す前の待ちの間に、停止スイッチ
    assert b.send_again("polygon", "r7", 7) is None and seen == []


def test_a_new_block_sends_the_stuck_ones_again_and_a_receipt_clears_them(monkeypatch, tmp_path):
    _, _, b = load()
    c, sent, _, _ = sender(b, monkeypatch, tmp_path, 100.0)
    real, ok, pushed = b.rpc, [], []
    monkeypatch.setattr(b, "rpc", lambda n, m, p, *a, **k: ({"status": "0x1", "gasUsed": hex(10 ** 6), "effectiveGasPrice": hex(10 ** 11), "logs": []} if ok else None)
                        if m == "eth_getTransactionReceipt" else real(n, m, p, *a, **k))
    monkeypatch.setattr(c, "receipt_gaps", lambda private=False: [0.01] * 300)
    c.handle(A, 1, best=c.simulate(A), asked=True)
    assert soon(lambda: 7 in b.outbox("polygon").out)
    ticking(b, c, monkeypatch, {A: (5000, 1.2)})
    monkeypatch.setattr(c, "push_stuck", pushed.append)
    last = c.tick(None)
    assert pushed == [last]
    ok.append(1)
    assert soon(lambda: A not in c.inflight) and not b.outbox("polygon").out


def lost_answers(b, c, monkeypatch, answer):
    """送信だけ answer(取引, 何回目) に任せる（例外は投げる）。受領書は、届いた番号が出そろうまで無い。"""
    real, n, arrived = b.rpc, {}, []

    def rpc(name, m, p, *a, **k):
        if m == "eth_getTransactionReceipt":
            return None
        if m != "eth_sendRawTransaction":
            return real(name, m, p, *a, **k)
        n[p[0]] = n.get(p[0], 0) + 1
        got = answer(p[0], n[p[0]])
        if isinstance(got, Exception):
            raise got
        arrived.append(p[0])
        return got
    monkeypatch.setattr(b, "rpc", rpc)
    monkeypatch.setattr(b, "sign_tx", lambda tx, s: "0x%08x" % tx["nonce"])
    monkeypatch.setattr(b, "AGAIN_SEC", 0.05)
    return n, arrived


def test_a_short_break_of_the_relay_loses_no_number(monkeypatch, tmp_path):
    """12-30 の確認：中継が 0.3 秒つながらないだけで、続けて出した 12 本が 1 本も届かず、番号の穴が約 1 分埋まらなかった（後の 10 人・見込み 1,172 ドルを全部逃した）。"""
    _, _, b = load()
    c, _, _, _ = sender(b, monkeypatch, tmp_path, 500.0)
    n, arrived = lost_answers(b, c, monkeypatch, lambda raw, k: ConnectionError("refused") if k < 3 else "0xh")
    monkeypatch.setattr(c, "receipt_gaps", lambda private=False: [0.05] * 60)
    us = ["0x%040x" % (i + 1) for i in range(6)]
    for u in us:
        c.handle(u, 1, best=c.simulate(u), asked=True)
    assert soon(lambda: len(arrived) == 6, 2.0) and set(n.values()) == {3} and c.s["send_unknown"] == 6
    assert len(b.outbox("polygon").out) == 6 and not b.outbox("polygon").holes and c.ledger.held > 0
    assert soon(lambda: not c.inflight, 10.0) and not b.outbox("polygon").out      # 受領書が出ないまま終わったら、もう出し直さない


def test_a_send_refused_on_the_second_try_gives_everything_back(monkeypatch, tmp_path):
    """返事の無かった送信を出し直したら、どの口にも断られた：出ていないので、番号・残高・損の枠・借り手を返す。損には数えない。「番号が古い」なら入ったかもしれないので、受領書を待つ。"""
    _, _, b = load()
    c, _, _, _ = sender(b, monkeypatch, tmp_path, 500.0)
    n, _ = lost_answers(b, c, monkeypatch, lambda raw, k: TimeoutError("t") if k == 1 else RuntimeError("insufficient funds"))
    monkeypatch.setattr(c, "receipt_gaps", lambda private=False: [0.02] * 100)
    c.handle(A, 1, best=c.simulate(A), asked=True)
    box = b.outbox("polygon")
    assert soon(lambda: A not in c.inflight) and n == {"0x00000007": 2} and box.holes == [7] and not box.out and box.wei == 0
    assert c.ledger.held == 0 and c.ledger.loss_today() == 0 and A not in c.lost
    n, _ = lost_answers(b, c, monkeypatch, lambda raw, k: TimeoutError("t") if k == 1 else RuntimeError("nonce too low"))
    c.handle(A, 1, best=c.simulate(A), asked=True)
    time.sleep(0.3)
    assert n == {"0x00000007": 2} and A in c.inflight and not box.holes      # 空いていた 7 を先に使う


def test_only_the_live_reads_of_the_listed_chains_carry_the_time_limit(monkeypatch):
    b = load()[2]
    seen = []

    class S:
        def post(self, url, json, headers, timeout):
            seen.append(headers.get("X-QD-Cut"))
            return type("R", (), {"json": lambda s: {"result": "0x1"}})()
    monkeypatch.setattr(b, "_session", lambda: S())
    monkeypatch.setattr(b, "MODE", "send")
    for a, k in ((("polygon", "eth_blockNumber", []), {}), (("polygon@m", "eth_call", []), {}), (("polygon", "eth_sendRawTransaction", ["0x"]), {"fan": 3}),
                 (("polygon", "eth_getLogs", []), {}), (("polygon", "eth_call", []), {"bulk": True}), (("base", "eth_call", []), {})):
        b.rpc(*a, **k)
    monkeypatch.setattr(b, "MODE", "dryrun")
    b.rpc("polygon", "eth_call", [])
    assert seen == ["0.4", "0.8", "1.5", None, None, None, None]
    assert all(0.3 <= v <= 1.5 for v in b.CUT_SEC.values())      # 中継が受け付けるのは 0.3 秒から。送信は 1 秒より長く（届いたのに返事だけ遅いものを、早く見切らない）


def test_a_number_that_was_too_big_is_forgotten_after_a_while(monkeypatch):
    """遅れた口の小さい番号では戻らないが、大きすぎる番号を 1 回受け取っただけなら、数秒で本当の番号に戻る（前は追いつくまで最大 64 ブロック気づかなかった）。"""
    b = load()[2]
    t, said = [1000.0], [100]
    monkeypatch.setattr(b.time, "monotonic", lambda: t[0])
    monkeypatch.setattr(b, "rpc", lambda *a, **k: hex(said[0]))
    b._HEADS.clear(), b._HEAD_NEW.clear()

    def at(sec, n):
        t[0], said[0] = 1000.0 + sec, n
        return b.head_of("polygon")
    assert [at(0, 100), at(1.5, 101), at(3.0, 160), at(4.5, 102), at(6.0, 103)] == [100, 101, 160, 160, 160]
    assert at(9.1, 106) == 106 and at(10.6, 107) == 107


def test_a_cancelled_receipt_makes_the_person_wait_and_a_good_one_does_not(monkeypatch, tmp_path):
    _, _, b = load()
    c, sent, _, _ = sender(b, monkeypatch, tmp_path, 100.0)
    real, ok, all_in[0] = b.rpc, ["0x0"], True
    monkeypatch.setattr(b, "rpc", lambda n, m, p, *a, **k: {"status": ok[0], "gasUsed": hex(10 ** 6), "effectiveGasPrice": hex(10 ** 11), "logs": []}
                        if m == "eth_getTransactionReceipt" else real(n, m, p, *a, **k))
    monkeypatch.setattr(c, "receipt_gaps", lambda private=False: [0.0] * 3)
    c.handle(A, 1, best=c.simulate(A), asked=True)
    assert soon(lambda: A not in c.inflight) and c.lost[A][0] == 1 and c.s["reverted"] == 1
    ok[0], c.s["blocks"] = "0x1", c.s["blocks"] + 1
    c.handle(A, 1, best=c.simulate(A), asked=True)
    assert soon(lambda: A not in c.inflight) and A not in c.lost and c.s["landed"] == 1


def test_only_the_sends_that_follow_ask_for_fewer_doors(monkeypatch, tmp_path):
    f, bt, b = load()
    c, _ = chain(f, bt, b, monkeypatch, tmp_path, lambda *a: None, [], [])
    assert [c.fan() for _ in range(3)] == [{}, {"fan": b.FAN}, {"fan": b.FAN}]
    c.fired = [time.time() - 2]
    assert c.fan() == {}
    c.batch = None
    assert c.fan() == c.fan() == {}
    b = load()[2]
    seen = []

    class S:
        def post(self, url, json, headers, timeout):
            seen.append(headers.get("X-QD-Fan"))
            return type("R", (), {"json": lambda s: {"result": "0x1"}})()
    monkeypatch.setattr(b, "_session", lambda: S())
    b.rpc("polygon", "eth_sendRawTransaction", ["0x"], fan=3)
    b.rpc("polygon", "eth_sendRawTransaction", ["0x"])
    assert seen == ["3", None]


def test_questions_are_cut_by_the_gas_they_use(monkeypatch, tmp_path):
    f, bt, b = load()
    c, m = chain(f, bt, b, monkeypatch, tmp_path, lambda *a: 1, [], [])
    js = [(W, "part", i + 1, "direct:500", b.v3_path([W, U], [500])) for i in range(200)]
    c.batch.prev[A] = (0.0, U, {j: (1, 3_000_000) for j in js[:60]})      # 前に試した組は、そのときのガスで数える
    rows = c.batch.ask([(A, U, j) for j in js])
    assert len(rows) == 200 and all(r for r in rows)
    n = sorted(len(q) for q in m.asked)
    assert max(n) <= bt.CALLS and sum(n) == 200 and n[0] <= 30 and len(n) == 4      # 300 万ガスの組は 30 本で 1 回
    assert abs(c.batch.gas_avg - 1_000_000) < 1000


def test_many_failures_in_one_stage_count_once_and_only_two_are_tried_alone(monkeypatch, tmp_path):
    """口が一瞬止まると、並べて聞いた数だけ失敗する。1 回と数え、休みは数秒。前のやり方（1 人 20〜40 回）で試すのは 2 人まで。"""
    f, bt, b = load()
    c, _ = chain(f, bt, b, monkeypatch, tmp_path, lambda *a: None, [row(U, 900)], [row(W, 1500)])
    for _ in range(5):
        c.batch.failed(RuntimeError("x"))
    assert c.batch.fails == 1 and c.batch.off == 0
    c.batch.fail_at = 0
    c.batch.failed(RuntimeError("x"))
    c.batch.fail_at = 0
    c.batch.failed(RuntimeError("x"))
    assert 0 < c.batch.off - time.time() <= bt.OFF_SEC <= 10
    alone = []
    monkeypatch.setattr(c, "_handle_one", lambda u, h, tag, **k: alone.append(u) or c.busy.discard(u))
    c._hands = b.ThreadPoolExecutor(8)
    us = ["0x%040x" % (i + 1) for i in range(9)]
    c.uad = {u: i for i, u in enumerate(us)}
    c.busy.update(us)
    c._many(us, 1, "latest")
    assert soon(lambda: not c.busy) and sorted(alone) == sorted(us[-b.ALONE_MAX:])      # 借金の大きい 2 人だけ。残りは次のブロックで


def test_rehearsal_goes_on_while_others_are_busy_and_stops_while_the_doors_are_down(monkeypatch, tmp_path):
    """割れたまま黒字にならない人がいつもいる日でも、割れる前の試算は進む。口が止まっている間は聞かず、試したことにもしない。"""
    f, bt, b = load()
    c, m = chain(f, bt, b, monkeypatch, tmp_path, lambda *a: 5 * 10 ** 6, [row(U, 900)], [row(W, 1500)])
    monkeypatch.setattr(c.batch, "lower", lambda pos, k: {"0x" + "ab" * 20: {"code": "0x00"}})
    c.hf[A], c.head_at, c.busy = 1.001, time.time() - 0.3, {B_, C_}
    c.batch.off = time.time() + 5
    c.batch.rehearse([A])
    assert not c.batch.trying and not m.asked and A not in c.batch.tried
    c.batch.off = 0.0
    c.batch.rehearse([A])
    assert soon(lambda: A in c.batch.tried and not c.batch.trying) and m.asked and all(m.bulk)


def test_a_part_taken_by_someone_starts_the_count_again(monkeypatch, tmp_path):
    """割れたまま、誰かが一部を清算した（借金が減った）：残りも続けて取られるので、割れたばかりの人と同じに毎ブロック試す。"""
    f, bt, b = load()
    c, _ = chain(f, bt, b, monkeypatch, tmp_path, lambda *a: None, [], [])
    rows = {A: (50_000, 0.99)}
    ticking(b, c, monkeypatch, rows)
    got = []
    monkeypatch.setattr(c, "work", lambda us, h: got.append(us) or [c.busy.discard(u) for u in us])
    c.tick(None)
    old = c.fell[A] = time.time() - b.FRESH_SEC - 60
    c.wait[A], c.tried[A] = 12, time.time()
    rows[A] = (49_950, 0.99)                     # 利息や値段で少し動いただけでは、数え直さない
    c.tick(4)
    assert c.fell[A] == old and c.wait[A] == 12 and len(got) == 1
    rows[A] = (45_000, 0.99)
    c.tried[A] -= 1.0
    c.tick(4)
    assert c.fell[A] > old + 60 and A not in c.wait and got[1:] == [[A]]


def test_a_sent_person_can_be_tried_again_in_the_block_it_landed(monkeypatch, tmp_path):
    """新しいブロックが見えたら、受領書を待つ仕事はすぐ起きて聞き、見張りはその答えを少しだけ待ってから試す人を決める。"""
    f, bt, b = load()
    c, _ = chain(f, bt, b, monkeypatch, tmp_path, lambda *a: None, [], [])
    c.s["blocks"] = 5
    done = []
    b.submit(lambda: (c.nap(3, 5), done.append(time.time())))
    time.sleep(0.1)
    assert not done
    c.s["blocks"], t0 = 6, time.time()
    assert soon(lambda: done) and done[0] - t0 < 0.5
    t0 = time.time()
    c.nap(0.1, None)                             # 9 回目からは起こさない（出し直しの後は、決まった間隔で聞く）
    c.batch = None
    c.nap(0.1, 5)                                # 1 本ずつ聞くチェーンは今までどおり
    assert time.time() - t0 >= 0.2
    c.batch = object()
    # 見張り：前のブロックまでしか聞き終わっていない受領書を、RECEIPT_WAIT_SEC だけ待つ
    c.asked["0xh7"], t0 = 5, time.time()
    c.await_receipts()
    assert b.RECEIPT_WAIT_SEC <= time.time() - t0 < b.RECEIPT_WAIT_SEC + 0.3
    c.asked["0xh7"], t0 = 6, time.time()
    c.await_receipts()
    assert time.time() - t0 < 0.05
    ticking(b, c, monkeypatch, {A: (5000, 0.99)})
    got = []
    monkeypatch.setattr(c, "work", lambda us, h: got.append(us))
    c.inflight[A] = 1
    b.submit(lambda: (time.sleep(0.03), c.inflight.pop(A), c.asked.pop("0xh7")))      # 受領書が着いた：最後に asked から外れる
    c.asked["0xh7"] = 0
    c.tick(None)
    assert got == [[A]]


def test_a_door_that_hangs_does_not_stop_the_sends(monkeypatch, tmp_path):
    """先に聞いた答え（基本料金・チップ・値段・残高・番号）が返らないとき、聞いた時から QUOTE_WAIT_SEC で、前に読めた値に切り替える。"""
    _, _, b = load()
    c, sent, *_ = sender(b, monkeypatch, tmp_path, 60.0)
    real = b.rpc
    c.quotes(1)
    assert soon(lambda: set(c.was) == {"native", "tip", "blk", "bal", "nonce"})      # 使われなくても、読めた値は残る
    hung = threading.Event()

    def slow(n, m, p, *a, **k):
        if m != "eth_sendRawTransaction":
            hung.wait(8)
        return real(n, m, p, *a, **k)
    monkeypatch.setattr(b, "rpc", slow)
    monkeypatch.setattr(c, "tip_quote", lambda: hung.wait(8) or 1 / 0)
    monkeypatch.setattr(c, "balance_quote", lambda: hung.wait(8) or None)
    c._quotes, best, t0 = {}, c.simulate(A), time.time()
    c.handle(A, 2, best=best, asked=True)
    assert [t["nonce"] for t in sent] == [7] and time.time() - t0 < b.QUOTE_WAIT_SEC + 0.3 and c.s["quote_late"] >= 4
    # 前の値が古い・無いときは、今までどおり返るまで待つ（古い番号や残高で送らない）
    for k in c.was:
        c.was[k] = (time.time() - b.QUOTE_OLD_SEC[k] - 1, c.was[k][1])
    c._quotes = c.new_quotes(3)
    with pytest.raises(TimeoutError):
        c.answer(c._quotes, "nonce", 0.1)
    hung.set()
    assert b.QUOTE_OLD_SEC["nonce"] < b.NONCE_KEEP_SEC      # 前の番号の後に自分やほかのプログラムが出した分は、この間だけ手元と共有の記録で足せる
    # 1 本ずつ聞くチェーンは、前の値を使わない
    c.batch, c.was = None, {"tip": (time.time(), 5)}
    assert c.answer({"tip": b.submit(lambda: 9)}, "tip") == 9


def test_the_watch_does_not_wait_for_the_preparation(monkeypatch, tmp_path):
    f, bt, b = load()
    c, _ = chain(f, bt, b, monkeypatch, tmp_path, lambda *a: None, [], [])
    c.watch, n, stop = [A], [], threading.Event()
    c.hf[A] = 1.004
    monkeypatch.setattr(c, "new_quotes", lambda *a: {})
    monkeypatch.setattr(c, "read_held", lambda us: (n.append(b.TAG.v), stop.wait(5)))
    b.TAG.v, t0 = "pending", time.time()
    c.get_ready(1)
    c.get_ready(2)                               # 前の準備が続いている間は、1 ブロックまで重ねない
    assert time.time() - t0 < 0.5 and soon(lambda: n == ["pending"])
    c._prep = c._prep[0], time.time() - 2
    c.get_ready(3)
    assert soon(lambda: len(n) == 2)
    stop.set()
    b.TAG.v = "latest"


def test_open_numbers_are_filled_from_the_smallest(monkeypatch, tmp_path):
    _, _, b = load()
    monkeypatch.setenv("QD_NONCE_DIR", str(tmp_path))
    x = b.Outbox("polygon")
    assert [x.claim(7) for _ in range(6)] == list(range(7, 13))
    for n in (9, 10, 11, 12):
        x.settle(n, True)
    x.settle(8, False, "insufficient funds")
    x.settle(7, False, "nonce too high")          # 前の番号がまだ届いていない口の断り：この番号も出ていない
    assert [x.claim(7) for _ in range(3)] == [7, 8, 13]


def test_a_reused_number_keeps_the_new_copy(monkeypatch, tmp_path):
    """断られて空いた番号をほかの人が使った後、前の人の後始末は、その人の控え（入らないとき出し直す分）を消さない。"""
    _, _, b = load()
    monkeypatch.setenv("QD_NONCE_DIR", str(tmp_path))
    x = b.Outbox("polygon")
    x.settle(x.claim(7), True, raw="0xold")
    x.refused(7, "insufficient funds")
    x.settle(x.claim(7), True, raw="0xnew")
    x.drop(7, "0xold")
    assert x.out[7][0] == "0xnew"
    x.drop(7, "0xnew")
    x.drop(9, "0xnone")
    assert not x.out


def test_the_quick_parity_is_the_same_as_the_slow_one(monkeypatch):
    pytest.importorskip("boto3")
    _, _, b = load()
    import boto3
    from eth_keys import keys
    key, other = keys.PrivateKey(b"\x11" * 32), keys.PrivateKey(b"\x22" * 32)
    monkeypatch.setattr(boto3, "client", lambda name, **k: type("K", (), {"get_public_key": lambda s, KeyId: 1 / 0})())
    s = b.KmsSigner("key", key.public_key.to_checksum_address())
    slow, n = b.recover_v, []
    monkeypatch.setattr(b, "recover_v", lambda *a: n.append(1) or slow(*a))
    sys.path.insert(0, str(BOT))
    try:
        for i in range(60):
            d = b.kec(b"%d" % i)
            g = key.sign_msg_hash(d)
            for r, x, v in ((g.r, g.s, g.v), (g.r, b.SECP_N - g.s, 1 - g.v)):
                assert s.parity(d, r, x) == v
            assert soon(lambda: s.fast is not None)      # 公開鍵が読めなくても、最初の署名で分かった公開鍵から表を作る
        assert len(n) <= 2                       # 表ができた後は、遅い計算をしない
    finally:
        sys.path.remove(str(BOT))
    d = b.kec(b"x")
    g = other.sign_msg_hash(d)
    with pytest.raises(ValueError):              # 別の鍵の署名は、どちらの方法でも通らない
        s.parity(d, g.r, g.s)
    t = b.KmsSigner("key", other.public_key.to_checksum_address())
    t.learn(key.public_key.to_bytes())
    assert t.fast is None                        # 番地と合わない公開鍵からは作らない


def test_the_dry_run_rests_the_same_markets(monkeypatch):
    src = (BOT / "bot.py").read_text(encoding="utf-8")
    main = src[src.index("\n    rest = resting()\n"):]      # send の中ではなく、その前で読む
    assert main.index("if n not in rest") < main.index('if MODE == "send":')


def test_an_old_answer_is_asked_again_and_the_watch_reads_once_more(monkeypatch, tmp_path):
    """番号が見えた直後の口は、5 回に 1 回、1 つ前のブロックの状態で答える（12-30 の実測）。少し待って聞き直し、それでも古ければ次の周でもう一度読む。"""
    f, bt, b = load()
    now, asked = [[4, 5]], []

    def rpc(chain_, method, params, *a, **k):
        asked.append(params[0]["data"][:10])
        n = now[0].pop(0) if len(now[0]) > 1 else now[0][0]
        return "0x" + b.encode(["uint256", "bytes32", "(bool,bytes)[]"], [n, bytes(32), [(True, n.to_bytes(32, "big"))]]).hex()
    monkeypatch.setattr(b, "rpc", rpc)
    monkeypatch.setattr(b, "BEHIND_WAIT", (0.001,) * 3)
    for d in (b.BEHIND, b.STILL):
        d.clear()
    b.TAG.v = "latest"
    assert int.from_bytes(b.read_many("polygon", [(A, b"")], 5)[0][1], "big") == 5 and len(asked) == 2 and b.BEHIND["polygon"] == 1 and not b.STILL
    now[0] = [4]                                  # ずっと古いまま：3 回で待つのをやめて、古いと書いておく
    assert int.from_bytes(b.read_many("polygon", [(A, b"")], 5)[0][1], "big") == 4 and len(asked) == 6 and b.STILL == {"polygon": 5}
    # 見張り：同じブロックのうちに、2 回まで読み直す
    c, _ = chain(f, bt, b, monkeypatch, tmp_path, lambda *a: None, [], [])
    ticking(b, c, monkeypatch, {A: (5000, 1.2)})
    reads, stale = [], [True, True, True, True]

    def read(w):
        reads.append(1)
        if stale.pop(0):
            b.STILL["polygon"] = 5
        return [uad(b, 5000, 1.2 if len(reads) < 3 else 0.99) for _ in w]
    b.STILL.clear()
    got = []
    monkeypatch.setattr(c, "read_watch", read)
    monkeypatch.setattr(c, "work", lambda us, h: got.append((us, h)))
    last = c.tick(None)
    assert len(reads) == 1 and not got
    for _ in range(4):
        last = c.tick(last)
    assert len(reads) == 3 and got == [([A], 5)]


def test_an_old_transaction_does_not_hold_up_the_watch(monkeypatch, tmp_path):
    """9 回聞いても受領書が無い取引は、1 秒おきに聞く。見張りは、その答えを毎ブロック 0.12 秒待たない。"""
    _, _, b = load()
    c, sent, _, _ = sender(b, monkeypatch, tmp_path, 100.0)
    monkeypatch.setattr(c, "receipt_gaps", lambda private=False: [0.0] * 10 + [0.4])
    c.handle(A, 1, best=c.simulate(A), asked=True)
    assert soon(lambda: not c.asked) and A in c.inflight and set(b.outbox("polygon").out) == {7}
    c.s["blocks"] += 1
    t0 = time.time()
    c.await_receipts()
    assert time.time() - t0 < 0.05 and soon(lambda: A not in c.inflight) and not b.outbox("polygon").out and not c.asked


def test_the_mark_of_the_follower_stays_until_its_time(monkeypatch, tmp_path):
    """値段の更新のすぐ後ろに並ぶ部品（follow.py）が出した直後：更新が入る前の HF（1 以上）を読んでも印を消さず、割れても 2 本目を出さない。"""
    f, bt, b = load()
    c, _ = chain(f, bt, b, monkeypatch, tmp_path, lambda *a: None, [], [])
    rows = {A: (9000, 1.0005), B_: (9000, 1.0005)}
    ticking(b, c, monkeypatch, rows)
    head, got = [5], []
    monkeypatch.setattr(b, "head_of", lambda n: head[0])
    monkeypatch.setattr(c, "work", lambda us, h: got.append((h, us)))
    c.lost = {A: (0, time.time() + 3), B_: (4, time.time() + 3)}      # A：follow の印。B_：見張りの側で続けて取り消された人（HF が戻ったら忘れてよい）
    last = c.tick(None)
    assert set(c.lost) == {A}
    rows[A] = rows[B_] = (9000, 0.999)
    head[0] = 6
    last = c.tick(last)
    assert got == [(6, [B_])]
    c.lost[A], head[0] = (0, time.time() - 0.1), 7
    c.tick(last)
    assert got[-1][0] == 7 and A in got[-1][1]


def test_halving_does_not_wait_for_a_seat_in_the_shared_pool(monkeypatch, tmp_path):
    """12-30：同時の試算が全部「ガスが多すぎる」と断られて半分に割られると、共有の 32 本の中から同じ 32 本に頼んで待ち、全員が止まったままになった。"""
    f, bt, b = load()
    c, _ = chain(f, bt, b, monkeypatch, tmp_path, lambda *a: None, [], [])
    monkeypatch.setattr(b, "POOL", b.ThreadPoolExecutor(3))

    def rpc(chain_, method, params, *a, **k):
        calls = params[0]["blockStateCalls"][0]["calls"]
        time.sleep(0.01)
        if len(calls) > 2 * bt.CALLS_MIN:
            raise RuntimeError("gas limit exceeded")
        return [{"calls": [{"gasUsed": "0x1", "returnData": "0x"} for _ in calls]}]
    monkeypatch.setattr(b, "rpc", rpc)
    call = {"from": A, "to": B_, "data": "0x" + "ff" * (4 + 32 * 6), "gas": hex(10 ** 6)}
    jobs = [b.submit(c.batch._ask, [], [dict(call) for _ in range(4 * bt.CALLS_MIN)]) for _ in range(9)]
    assert soon(lambda: all(j.done() for j in jobs), 8) and all(len(j.result()) == 4 * bt.CALLS_MIN for j in jobs)


def test_the_near_list_survives_a_full_look_over(monkeypatch, tmp_path):
    """全員の見直し（別のスレッド）が HF の表を入れ替えた瞬間に当たっても、見張りは落ちない。"""
    f, bt, b = load()
    c, _ = chain(f, bt, b, monkeypatch, tmp_path, lambda *a: None, [], [])

    class Swapped(dict):
        def get(self, k, d=None):
            c.hf = {}
            return dict.get(self, k, d)
    c.watch, c.hf = [A], Swapped({A: 1.001})
    assert c.near() == [A] and c.hf == {}


class Node:
    """作り物のノード：番号ごとにいちばん新しい取引を持つ。同じ番号は、値段もチップも 1 割以上高くないと断る。待っている分の費用の合計が残高を超えても断る。"""
    def __init__(self, b, c, monkeypatch, balance):
        self.pool, self.all, self.rec, self.balance, self.refuse = {}, [], {}, int(balance * 1e18), None
        before = b.rpc

        def rpc(chain_, method, params, *a, **k):
            if method == "eth_sendRawTransaction":
                return self.take(params[0])
            if method == "eth_getTransactionReceipt":
                return self.rec.get(params[0])
            if method == "eth_getTransactionCount":
                n = max((int(h[3:].split("_")[0]) for h in self.rec), default=6) + 1
                while params[1] == "pending" and n in self.pool:      # 続いている番号の次（途中が空いていれば、そこ）
                    n += 1
                return hex(n)
            return before(chain_, method, params, *a, **k)
        monkeypatch.setattr(b, "rpc", rpc)
        monkeypatch.setattr(c, "receipt_gaps", lambda private=False: [0.02] * 400)
        monkeypatch.setattr(c, "nap", lambda sec, seen: time.sleep(sec))

    def take(self, t):
        if self.refuse:
            raise RuntimeError(self.refuse)
        old = self.pool.get(t["nonce"])
        if old == t:
            raise RuntimeError("already known")
        if old and (t["maxFeePerGas"] * 10 < old["maxFeePerGas"] * 11 or t["maxPriorityFeePerGas"] * 10 < old["maxPriorityFeePerGas"] * 11):
            raise RuntimeError("replacement transaction underpriced")
        if sum(x["gas"] * x["maxFeePerGas"] for n, x in self.pool.items() if n != t["nonce"]) + t["gas"] * t["maxFeePerGas"] > self.balance:
            raise RuntimeError("insufficient funds for gas * price + value")
        assert t["maxPriorityFeePerGas"] <= t["maxFeePerGas"]
        self.pool[t["nonce"]] = t
        self.all.append(t)
        return "0xh%d_%d" % (t["nonce"], len(self.all))

    def mine(self, h, ok=True, gas=1_500_000):
        self.rec[h] = {"status": "0x1" if ok else "0x0", "gasUsed": hex(gas), "effectiveGasPrice": hex(self.all[int(h.split("_")[1]) - 1]["maxFeePerGas"]), "logs": []}


def stuck(b, monkeypatch, tmp_path, tip=300, now=900, balance=9.05, users=(A, B_), cap=3000, late=1.5):
    """users の清算を、チップの目安 tip（gwei）で出した後、新しいブロックが来て、目安が now になった。まだ 1 本も入っていない。残高 9.05 POL：値段は目安のまま（余りで上げない）。"""
    c, _, asked, events = sender(b, monkeypatch, tmp_path, balance, {"x_per_tx_usd": 5, "n_daily_loss_usd": 20, "max_gas_gwei": {"polygon": cap}}, base=400)
    node = Node(b, c, monkeypatch, balance)
    c.mids, c.mids_at = [crowd(b, tip, 0)], time.time()      # 10% の線が読めない：目安の値段ちょうどで出す
    for u in users:
        c.handle(u, 1)
    c._quotes, c.head_no, c.head_at, c.s["blocks"] = {}, 2, time.time() + late, c.s["blocks"] + 1
    c.mids, c.mids_at = [crowd(b, now)], time.time()
    return c, node, asked, events


def test_a_number_that_did_not_enter_is_taken_over_by_a_dearer_transaction(monkeypatch, tmp_path):
    """番号 7・8 が、混み具合が上がって入れない：次に出す人がその番号を 1 割以上高い値段で使う。前は後ろに並ぶだけで、先頭が入るまで全部止まっていた。残高・損の枠は、番号ごとに 1 本分だけ。"""
    _, _, b = load()
    c, node, asked, events = stuck(b, monkeypatch, tmp_path, balance=9.4, cap=1500)
    box, low = b.outbox("polygon"), [node.pool[n]["maxFeePerGas"] for n in (7, 8)]
    assert set(c.inflight) == {A, B_} and box.wei == sum(t["gas"] * t["maxFeePerGas"] for t in node.pool.values())
    c.loosen(2)
    assert not c.inflight and not c.sent_calls and c.s["loosened"] == 2 and not c.asked      # 借り手は、もう一度試せる
    assert len(node.all) == 2                                                               # ここでは何も送らない
    for u in (C_, A, B_):
        c.handle(u, 2)
    assert [t["nonce"] for t in node.all] == [7, 8, 7, 8, 9] and all(node.pool[n]["maxFeePerGas"] * 10 >= x * 11 for n, x in zip((7, 8), low))
    assert all(t["maxFeePerGas"] >= (450 + 900) * 10 ** 9 for t in node.all[2:])            # いまの混み具合で入れる値段
    assert box.wei == sum(t["gas"] * t["maxFeePerGas"] for t in node.pool.values()) <= node.balance
    assert set(c.inflight) == set(c.live) == {A, B_, C_} and c.s["swapped"] == 2
    assert c.ledger.held == pytest.approx(sum(t["gas"] * t["maxFeePerGas"] / 1e18 * 0.05 for t in node.pool.values()), rel=0.01)
    assert soon(lambda: sum(e["event"] == "replaced" for e in events) == 0)                 # 前の 2 本は、しばらく受領書を見続ける
    for i in (3, 4, 5):
        node.mine("0xh%d_%d" % (node.all[i - 1]["nonce"], i))
    assert soon(lambda: not c.inflight and c.ledger.held == 0 and box.wei == 0 and not box.recs and not box.out)
    assert sum(e["event"] == "landed" for e in events) == 3 and soon(lambda: sum(e["event"] == "replaced" and e["loss_usd"] == 0 for e in events) == 2)
    assert not any(e["event"] == "no_receipt" for e in events) and box.next_nonce(10) == 10


def test_numbers_are_left_alone_when_the_price_is_enough_or_cannot_be_raised(monkeypatch, tmp_path):
    _, _, b = load()
    c, node, *_ = stuck(b, monkeypatch, tmp_path, tip=900, now=880)           # いまの値段で足りる：次のブロックを待つ
    c.loosen(2)
    assert set(c.inflight) == {A, B_} and not c.s.get("loosened")
    c, node, *_ = stuck(b, monkeypatch, tmp_path, late=0.1)                   # 新しいブロックが見える直前に出した：まだ入るはずがない
    c.loosen(2)
    assert set(c.inflight) == {A, B_}
    c, node, *_ = stuck(b, monkeypatch, tmp_path, tip=2400, now=4000, balance=60.0)         # もう上限の近く：1 割上げられない
    c.loosen(2)
    assert set(c.inflight) == {A, B_}
    c, node, *_ = stuck(b, monkeypatch, tmp_path)                             # 表に無いチェーン・まとめた試算が使えないとき：前と同じ
    c.batch = None
    c.loosen(2)
    assert set(c.inflight) == {A, B_}
    c.batch = object()
    monkeypatch.setattr(b, "SHARED", set())
    c.loosen(2)
    assert set(c.inflight) == {A, B_}


def test_a_refused_takeover_leaves_the_old_one_in_place(monkeypatch, tmp_path):
    _, _, b = load()
    c, node, asked, events = stuck(b, monkeypatch, tmp_path)
    box = b.outbox("polygon")
    wei, held = box.wei, c.ledger.held
    c.loosen(2)
    node.refuse = "replacement transaction underpriced"
    with pytest.raises(RuntimeError):
        c.handle(C_, 2)
    assert box.wei == wei and c.ledger.held == pytest.approx(held) and not box.holes and C_ not in c.inflight and C_ not in c.live
    node.refuse = None
    c.handle(C_, 2)                               # 次は、同じ番号でもう一度
    assert [t["nonce"] for t in node.all] == [7, 8, 7] and [r["nonce"] for r in box.loose()] == [8]


def test_when_the_old_one_landed_after_all_only_that_one_is_counted(monkeypatch, tmp_path):
    """置き換えた直後に、前の取引の方がブロックに入った：損益は、その 1 本の分だけ。後の取引は 0 で終わる。"""
    _, _, b = load()
    c, node, asked, events = stuck(b, monkeypatch, tmp_path, users=(A,))
    box = b.outbox("polygon")
    c.loosen(2)
    c.handle(A, 2)                                # 同じ借り手を、同じ番号で出し直す
    assert [t["nonce"] for t in node.all] == [7, 7]
    node.mine("0xh7_1", ok=False)
    assert soon(lambda: A not in c.inflight and c.ledger.held == 0)
    fee = 1_500_000 * node.all[0]["maxFeePerGas"] / 1e18 * 0.05
    assert [e["event"] for e in events if e["event"] in ("reverted", "replaced", "landed", "no_receipt")] == ["reverted", "replaced"]
    assert c.ledger.loss_today() == pytest.approx(fee, rel=0.02) and box.wei == 0 and not box.recs


def test_the_first_watcher_does_not_touch_the_new_transaction_of_the_same_person(monkeypatch, tmp_path):
    """B の前の取引（番号 8）が残ったまま、B を番号 7 で出し直した：前の取引が後から終わっても、新しい取引の印は消えない。"""
    _, _, b = load()
    c, node, asked, events = stuck(b, monkeypatch, tmp_path)
    c.loosen(2)
    c.handle(B_, 2)
    assert [t["nonce"] for t in node.all] == [7, 8, 7]
    node.mine("0xh8_2", ok=False)
    assert soon(lambda: any(e["event"] == "reverted" for e in events)) and soon(lambda: b.outbox("polygon").recs.keys() <= {7})
    time.sleep(0.1)
    assert B_ in c.inflight and B_ in c.sent_calls and B_ not in c.lost


def test_an_empty_transaction_clears_the_way_only_when_nobody_takes_the_number(monkeypatch, tmp_path):
    """番号 7 は入れない値段、8 は入れる値段で、7 を使う人がいない：自分あての 0 円（21,000 ガス）で 7 を空ける。"""
    _, _, b = load()
    c, node, asked, events = stuck(b, monkeypatch, tmp_path, users=(A,))
    box = b.outbox("polygon")
    c.loosen(2)
    c.clear_way(False)
    time.sleep(0.05)
    assert len(node.all) == 1                     # 後ろに何も無い：空けない
    c.tried[A] = time.time()
    box.recs[7]["loose"] = 0                      # A が 7 で待っている間に、B を高い値段で 8 に出した
    c.handle(B_, 2)
    c.loosen(2)
    c.clear_way(True)
    time.sleep(0.05)
    assert len(node.all) == 2 and not box.recs[7]["taken"]       # これから試す人がいる：その人が先に使う
    c.s["blocks"] += 1
    (tmp_path / "KILL").write_text("")
    c.clear_way(True)
    assert soon(lambda: not box.recs[7]["taken"]) and len(node.all) == 2 and box.wei == sum(t["gas"] * t["maxFeePerGas"] for t in node.pool.values())
    (tmp_path / "KILL").unlink()
    c.clear_way(True)
    assert soon(lambda: len(node.all) == 3)
    t = node.all[-1]
    assert (t["nonce"], t["gas"], t["to"], t["value"], t["data"], t["maxFeePerGas"]) == (7, 21_000, b.OWNER, 0, "0x", 3000 * 10 ** 9)
    assert soon(lambda: c.s.get("cleared") == 1) and c.s["sent"] == 2
    node.mine("0xh7_3", gas=21_000)
    node.mine("0xh8_2")
    assert soon(lambda: not c.inflight and c.ledger.held == 0 and box.wei == 0 and not box.recs)
    done = [e for e in events if e["event"] == "cleared"]
    assert len(done) == 1 and done[0]["fee_usd"] == pytest.approx(21_000 * 3e12 / 1e18 * 0.05, rel=0.01) and done[0]["fee_usd"] < 0.004 and sum(e["event"] == "landed" for e in events) == 1


def test_the_balance_held_by_stuck_numbers_is_used_again(monkeypatch, tmp_path):
    """残高は 2 人分だけ。前は、入れない 2 本が押さえたままで、次の人は「残高不足」だった。"""
    _, _, b = load()
    gas = int(1_500_000 * 1.3) + 100_000
    c, node, asked, events = stuck(b, monkeypatch, tmp_path, balance=2 * gas * 1450 / 1e9 * 1.08)
    people = [(u, c.simulate(u)) for u in (C_, A, B_)]
    assert [x[2] > 0 for x in c.shares(people, 2)] == [True, False, False]      # 押さえたまま：残りは 1 人分
    c.loosen(2)
    rows = c.shares(people, 2)
    assert [x[2] > 0 for x in rows] == [True, True, False]
    for u, x, wei in rows:
        c.handle(u, 2, best=x, asked=True, share=wei)
    assert [t["nonce"] for t in node.all] == [7, 8, 7, 8] and sum(t["gas"] * t["maxFeePerGas"] for t in node.pool.values()) <= node.balance
    assert b.outbox("polygon").wei == sum(t["gas"] * t["maxFeePerGas"] for t in node.pool.values())


def test_the_watch_frees_stuck_people_and_tries_them_in_the_same_block(monkeypatch, tmp_path):
    """見張りの 1 周の中で：新しいブロックが見えたら、入れなかった人を同じ周でもう一度試す。値段が読めなくても、見張りは止まらない。"""
    _, _, b = load()
    c, node, asked, events = stuck(b, monkeypatch, tmp_path, users=(A,), late=0.0)
    got = []
    monkeypatch.setattr(c, "work", lambda users, head: got.append((head, users)))
    monkeypatch.setattr(b, "live_twin", lambda n: False)
    monkeypatch.setattr(b, "head_of", lambda n: 2)
    monkeypatch.setattr(c, "read_watch", lambda watch: [(True, b"".join(x.to_bytes(32, "big") for x in (10 ** 11, 9 * 10 ** 10, 0, 0, 0, 98 * 10 ** 16))) for _ in watch])
    monkeypatch.setattr(c, "mid_tip", lambda: (900 * 10 ** 9, 600 * 10 ** 9))
    monkeypatch.setattr(c, "push_stuck", lambda head: None)
    monkeypatch.setattr(c, "get_ready", lambda head: None)
    c.watch, c.last_full, c.hf = [A], time.time() + 1e6, {A: 0.99}
    c._bal = (time.time(), node.balance)
    box = b.outbox("polygon")
    box.recs[7]["t"] -= 1.4
    c.tick(1)
    assert got == [(2, [A])] and c.s["loosened"] == 1
    c, node, asked, events = stuck(b, monkeypatch, tmp_path, users=(A,), late=0.0)
    monkeypatch.setattr(c, "loosen", lambda head: 1 / 0)
    monkeypatch.setattr(c, "get_ready", lambda head: None)
    monkeypatch.setattr(c, "read_watch", lambda watch: [(True, bytes(192)) for _ in watch])
    c.watch, c.last_full = [A], time.time() + 1e6
    n = c.s["errors"]
    assert c.tick(1) == 2 and c.s["errors"] == n + 1, c.s.get("last_error")


def test_receipts_are_not_asked_before_the_number_is_in(monkeypatch, tmp_path):
    """入れないまま待つ取引が何本あっても、1 ブロックに聞くのは「もう入った番号の数」1 回（1 つも入っていなければ、1 つ前のブロックの答えかもしれないので 2 回）と、次に入る大口 3 本の受領書だけ。
    前は、待っている全員が新しいブロックのたびに受領書を聞き、いちばん急ぐ見張りの読み取りが遅い口に回っていた。"""
    _, _, b = load()
    c, node, asked, events = stuck(b, monkeypatch, tmp_path, balance=90.0, users=())
    seen, before = [], b.rpc

    def rpc(chain_, method, params, *a, **k):
        if method in ("eth_getTransactionReceipt", "eth_getTransactionCount"):
            seen.append((method[7:], params[0] if method.endswith("Receipt") else params[1], bool(a[1:] and a[1])))
        return before(chain_, method, params, *a, **k)
    monkeypatch.setattr(b, "rpc", rpc)
    monkeypatch.setattr(b, "BEHIND_WAIT", (0.0, 0.0, 0.0))
    monkeypatch.setattr(c, "receipt_gaps", lambda private=False: [30.0] * 7)      # 新しいブロックが見えるまで待つ
    monkeypatch.setattr(c, "nap", b.Chain.nap.__get__(c))
    small = {**c.simulate(C_), "profit": 5 * 10 ** 6, "profit_usd": 5.0}
    big = ["0x%040x" % (i + 1) for i in range(4)]
    for u, best in [(u, c.simulate(u)) for u in big] + [(C_, small)]:
        c.handle(u, 2, best=best, asked=True)
    assert [t["nonce"] for t in node.all] == [7, 8, 9, 10, 11]
    count, first = ("TransactionCount", "latest", False), [("TransactionReceipt", h, False) for h in ("0xh7_1", "0xh8_2", "0xh9_3")]
    seen.clear()
    c.s["blocks"] += 1                            # 1 本も入らなかった：10 番と、小口の 11 番の受領書は聞かない
    assert soon(lambda: len(seen) == 5)
    time.sleep(0.1)
    assert sorted(seen) == [count] * 2 + first and len(c.inflight) == 5
    seen.clear()
    node.mine("0xh7_1")
    node.mine("0xh8_2")
    c.s["blocks"] += 1                            # 7 と 8 が入った
    assert soon(lambda: not c.inflight.keys() & set(big[:2]))
    time.sleep(0.1)
    assert sorted(x for x in seen if "0xh9_3" not in x and "0xh10_4" not in x) == [count] + first[:2] and not any("0xh11_5" in x for x in seen)
    seen.clear()
    for h in ("0xh9_3", "0xh10_4", "0xh11_5"):
        node.mine(h)
    c.s["blocks"] += 1
    assert soon(lambda: not c.inflight) and seen.count(("TransactionReceipt", "0xh11_5", True)) == 1      # 小口の受領書は、急がない列で
    assert c.s["landed"] == 5 and c.s["errors"] == 0


def test_a_broken_count_falls_back_to_the_receipt(monkeypatch, tmp_path):
    _, _, b = load()
    c, node, asked, events = stuck(b, monkeypatch, tmp_path, users=())
    before = b.rpc
    monkeypatch.setattr(b, "rpc", lambda ch, m, p, *a, **k: 1 / 0 if m == "eth_getTransactionCount" and p[1] == "latest" else before(ch, m, p, *a, **k))
    c.handle(A, 2)
    node.mine("0xh7_1")
    assert soon(lambda: not c.inflight) and c.s["landed"] == 1


def test_questions_that_can_wait_use_the_other_lane(monkeypatch, tmp_path):
    """新しいブロックの直後に速い口の枠を空けておく：もう次のブロックに間に合わない時刻の小口・前に取れる形が無かった人の試し直しは、急がない列で聞く。大口かもしれない人は、いつも急ぐ列。"""
    f, bt, b = load()
    c, m = chain(f, bt, b, monkeypatch, tmp_path, lambda *a: 5 * 10 ** 6, [row(U, 400)], [row(W, 600)])
    out = []

    def go(late, *users):
        m.bulk.clear()
        c.head_at = time.time() - late
        c.batch.good.clear()
        c.batch.prev.clear()
        c.batch.wave(list(users), lambda done, waiting: out.extend(done))
        assert m.bulk and len(set(m.bulk)) == 1
        return m.bulk[0]
    c.uad = {A: 400.0, B_: 400.0, C_: 9000.0}      # 借金の 6% が 30 ドル以上なら、大口かもしれない
    assert go(0.1, A, B_) is False                 # ブロックの直後：小口も急ぐ
    assert go(0.9, A, B_) is True                  # 後半：小口だけなら急がない
    assert go(0.9, A, C_) is False                 # 大口かもしれない人が 1 人でもいれば急ぐ
    c.wait = {A: 30.0, B_: 30.0}
    assert go(0.1, A, B_) is True                  # 前に試して、取れる形が無かった人だけ
    assert go(0.1, A, C_) is False
    c.wait[C_] = 30.0
    assert go(0.1, A, C_) is True
    assert all(ok and x for _, ok, x in out) and c.batch.urgent([C_], b.BIG_USD) and not c.batch.urgent([C_], b.BIG_USD - 1)
    n = len(out)
    c.wait.clear()
    monkeypatch.setattr(b, "rpc", lambda *a, **k: 1 / 0)
    c.head_at = time.time() - 0.9
    for _ in range(bt.OFF_AFTER + 1):              # 急がない列が混んでいて聞けない：その人は次のブロックで。本番の試算は止めない・1 人ずつの試し直しもしない
        c.batch.fail_at = 0.0
        c.batch.wave([A], lambda done, waiting: out.extend(done))
    assert len(out) == n and c.batch.off == 0 and c.batch.fails == 0 and c.batch.s["slow_failed"] == bt.OFF_AFTER + 1


def test_a_price_over_the_usual_but_unlikely_to_enter_is_let_go(monkeypatch, tmp_path):
    """目安の値段は足りていても、10% の線から見て入りそうにない（1.0 倍＝7 割）なら、置き換えてよいことにする。入りそうなら（1.6 倍＝9 割弱）そのまま待つ。"""
    _, _, b = load()
    for low, let_go in ((930, True), (580, False)):
        c, node, *_ = stuck(b, monkeypatch, tmp_path, tip=900, now=880)      # 出した値段は 1,350 gwei
        c.mids, c.mids_at = [crowd(b, 880, low)], time.time()
        c.loosen(2)
        assert bool(c.s.get("loosened")) is let_go and (set(c.inflight) == set()) is let_go


def test_each_number_only_uses_the_balance_it_held_itself(monkeypatch, tmp_path):
    """置き換える番号が押さえている残高は、その番号の人だけが使える。まとめて使うと、ノードが「待っている分の費用の合計が残高を超える」と断る。"""
    _, _, b = load()
    gas = int(1_500_000 * 1.3) + 100_000
    for pol in (4.2, 5.0, 6.5, 8.0, 12.0, 30.0):
        c, node, asked, events = stuck(b, monkeypatch, tmp_path, balance=pol)
        assert [t["nonce"] for t in node.all] == [7, 8]
        c.loosen(2)
        rows = c.shares([(u, c.simulate(u)) for u in (C_, A, B_)], 2)
        for u, x, wei in rows:
            c.handle(u, 2, best=x, asked=True, share=wei)      # 残高が足りなければ、ノードがここで断る
        now = [t for t in node.all[2:]]
        assert now and [t["nonce"] for t in now] == list(range(7, 7 + len(now)))
        assert sum(t["gas"] * t["maxFeePerGas"] for t in node.pool.values()) <= node.balance
        assert [t["maxFeePerGas"] for t in now] == sorted((t["maxFeePerGas"] for t in now), reverse=True) and now[0]["maxFeePerGas"] <= 3000 * 10 ** 9
    assert len(now) == 3 and gas == now[0]["gas"]


# ---- 12-30：確かめる役の指摘。入れない番号が後ろを止める・番号や残高の控えがずれる道をふさぐ ----
def rich(b, monkeypatch, tmp_path, pol=60.0, **kw):
    """入れない値段で 2 本を出した後（stuck）、残高は十分ある：次の人は、いまの混み具合で入れる値段を払える。"""
    c, node, asked, events = stuck(b, monkeypatch, tmp_path, **kw)
    node.balance = int(pol * 1e18)
    monkeypatch.setattr(c, "balance_quote", lambda: node.balance)
    c._bal = (time.time(), node.balance)
    return c, node, asked, events


def test_a_number_that_already_landed_is_not_replaced(monkeypatch, tmp_path):
    """もうブロックに入った番号（受領書がまだ読めないだけ）は、置き換えない。前は、混み具合が上がるとその番号で出し直し、「番号が古い」と断られ続けて、その間の人を逃していた。"""
    _, _, b = load()
    c, node, asked, events = rich(b, monkeypatch, tmp_path)
    box, before = b.outbox("polygon"), b.rpc
    monkeypatch.setattr(b, "rpc", lambda ch, m, p, *a, **k: "0x8" if m == "eth_getTransactionCount" and p[1] == "latest" else before(ch, m, p, *a, **k))
    c.s["blocks"] += 1                            # 7 は入った。受領書はまだ読めない
    c.loosen(2)
    assert box.done == 7 and set(box.recs) == set(box.out) == {8} and [r["nonce"] for r in box.loose()] == [8] and A in c.inflight
    c.handle(C_, 2)
    c.handle(B_, 2)
    assert [t["nonce"] for t in node.all] == [7, 8, 8, 9]
    for h in ("0xh7_1", "0xh8_3", "0xh9_4"):
        node.mine(h)
    monkeypatch.setattr(b, "rpc", before)
    c.s["blocks"] += 1
    assert soon(lambda: not c.inflight and box.wei == 0 and c.ledger.held == 0 and not box.recs) and c.s["landed"] == 3 and box.next_nonce(7) == 10


def test_a_refusal_that_says_too_low_moves_on_to_the_next_number(monkeypatch, tmp_path):
    """「番号が古い」という断り＝その番号までは、もう入っている。次の人は次の番号で出す（同じ番号で何度も断られない）。残高は、前の取引の受領書が読めるまで押さえておく。"""
    _, _, b = load()
    c, node, asked, events = rich(b, monkeypatch, tmp_path)
    box = b.outbox("polygon")
    wei, held = box.wei, c.ledger.held
    c.loosen(2)
    node.refuse = "nonce too low: next nonce 8, tx nonce 7"
    with pytest.raises(RuntimeError):
        c.handle(C_, 2)
    node.refuse = None
    assert box.done == 7 and set(box.recs) == {8} and not box.holes and box.wei == wei and c.ledger.held == pytest.approx(held)
    c.handle(C_, 2)
    assert [t["nonce"] for t in node.all] == [7, 8, 8]


def test_an_empty_number_comes_before_the_ones_that_wait(monkeypatch, tmp_path):
    """送れずに空いた番号 7 の後ろで、8 が入れないまま待っている：次の人は、8 を置き換えずに 7 を埋める（7 が空いたままでは、8 をいくら高くしても入らない）。"""
    _, _, b = load()
    c, node, asked, events = rich(b, monkeypatch, tmp_path)
    box, D_ = b.outbox("polygon"), "0x" + "d1" * 20
    with box.lock:
        box.refused(7, "insufficient funds for gas", box.out[7][0])
    del node.pool[7]
    c.loosen(2)
    assert box.holes == [7] and [n for n, _ in box.turns()] == [7, 8] and [w > 0 for _, w in c.loosened()] == [False, True]
    c.handle(C_, 2)
    c.handle(D_, 2)
    assert [t["nonce"] for t in node.all] == [7, 8, 7, 8] and not box.holes and c.s["swapped"] == 1


def test_an_empty_number_is_filled_when_nobody_uses_it(monkeypatch, tmp_path):
    """空いた番号 7 の後ろに、入れる値段の 8 がある：使う人がいなければ、自分あての 0 円で 7 を埋める。送れなければ、空いた番号のまま残す。"""
    _, _, b = load()
    c, node, asked, events = stuck(b, monkeypatch, tmp_path, tip=900, now=880, balance=60.0)
    box = b.outbox("polygon")
    with box.lock:
        box.refused(7, "insufficient funds for gas", box.out[7][0])
    del node.pool[7]
    c.clear_way(True)                             # これから試す人がいる：その人が使う
    time.sleep(0.05)
    assert len(node.all) == 2 and box.holes == [7]
    (tmp_path / "KILL").write_text("")
    c.clear_way(False)
    assert soon(lambda: box.holes == [7]) and len(node.all) == 2 and not box.claimed
    (tmp_path / "KILL").unlink()
    c.clear_way(False)
    assert soon(lambda: len(node.all) == 3) and (node.all[-1]["nonce"], node.all[-1]["gas"], node.all[-1]["to"], node.all[-1]["value"]) == (7, 21_000, b.OWNER, 0)
    assert soon(lambda: not box.claimed) and not box.holes and set(box.recs) == {7, 8}
    c.clear_way(False)                            # もう埋まっている
    time.sleep(0.05)
    assert len(node.all) == 3


def test_the_way_is_cleared_for_the_follower_too(monkeypatch, tmp_path):
    """後ろで待っているのが follow.py の取引でも、入れない番号を空ける。"""
    _, _, b = load()
    c, node, asked, events = rich(b, monkeypatch, tmp_path)
    c.loosen(2)
    c.clear_way(False)
    time.sleep(0.05)
    assert len(node.all) == 2                     # 後ろに何も無い
    b.outbox("polygon").out[9] = ("0xfollow", time.time())
    c.clear_way(False)
    assert soon(lambda: len(node.all) == 4) and sorted(t["nonce"] for t in node.all[2:]) == [7, 8] and all(t["gas"] == 21_000 for t in node.all[2:])


def test_a_clearing_that_the_node_would_refuse_is_not_sent(monkeypatch, tmp_path):
    """上限 3,000 gwei で出しても、チップが前の 1.1 倍に届かない（基本料金 400・前のチップ 2,400）：断られるだけなので出さない。基本料金が下がれば出す。"""
    _, _, b = load()
    c, node, asked, events = rich(b, monkeypatch, tmp_path)
    box = b.outbox("polygon")
    r = box.recs[7]
    r["loose"], r["taken"], r["fee"], r["tip"] = 1, True, 2_600 * 10 ** 9, 2_400 * 10 ** 9
    wei = box.wei
    c._clear(7, r)
    assert len(node.all) == 2 and not r["taken"] and box.wei == wei
    r["taken"], r["tip"] = True, 2_300 * 10 ** 9
    c._clear(7, r)
    assert len(node.all) == 3 and box.recs[7]["fee"] == 3000 * 10 ** 9


def test_the_larger_of_the_two_is_held_until_the_takeover_is_accepted():
    """置き換えが届くまで、ノードは前の取引の費用を数えている：小さい取引で置き換えるときも、受け付けられるまでは大きい方の残高を押さえておく。"""
    b = load()[2]
    box, old = b.Outbox(), {"wei": 100, "taken": False, "over": False}
    box.wei = 100
    box.take(old, 40)
    assert box.wei == 100 and old["taken"]
    box.took(old, 40)
    assert box.wei == 40
    box.wei, old["taken"] = 100, False
    box.take(old, 150)
    assert box.wei == 150
    box.untake(old, 150)
    assert box.wei == 100 and not old["taken"]
    box.take(old, 150)
    old["over"] = True                            # 断られるまでの間に、前の取引の方が終わった：その分も放す
    box.untake(old, 150)
    assert box.wei == 0


def test_a_takeover_with_no_answer_that_is_refused_later_gives_the_old_one_back(monkeypatch, tmp_path):
    """置き換えの返事が無く、出し直したら断られた：前の取引がノードに残っているので、前の控え（値段・残高・損の枠）に戻す。前は、その番号に何も無いことになり、空いた番号として使おうとして断られ続けた。"""
    _, _, b = load()
    c, node, asked, events = rich(b, monkeypatch, tmp_path)
    box, before, n = b.outbox("polygon"), b.rpc, [0]
    wei, held, raw = box.wei, c.ledger.held, box.out[7][0]

    def rpc(ch, m, p, *a, **k):
        if m != "eth_sendRawTransaction":
            return before(ch, m, p, *a, **k)
        n[0] += 1
        raise TimeoutError("t") if n[0] == 1 else RuntimeError("insufficient funds for gas * price + value")
    monkeypatch.setattr(b, "rpc", rpc)
    monkeypatch.setattr(b, "AGAIN_SEC", 0.02)
    monkeypatch.setattr(b, "sign_tx", lambda tx, s: "0x%064x" % tx["nonce"])
    c.loosen(2)
    c.handle(C_, 2)
    assert soon(lambda: C_ not in c.inflight) and n[0] == 2 and C_ not in c.lost
    assert soon(lambda: box.wei == wei) and c.ledger.held == pytest.approx(held) == c.ledger.loss_today()      # 損は、まだ待っている前の 2 本の分を押さえているだけ
    assert box.recs[7]["raw"] == box.out[7][0] == raw and not box.holes and [r["nonce"] for r in box.loose()] == [7, 8]
    monkeypatch.setattr(b, "rpc", before)
    monkeypatch.setattr(b, "sign_tx", lambda tx, s: tx)
    c.handle(C_, 2)                               # 次は、同じ番号をもう一度置き換える
    assert [t["nonce"] for t in node.all] == [7, 8, 7]
    # 断りの文が、もう別の取引の番号になった後の古い返事なら、何も変えない
    with box.lock:
        box.refused(7, "insufficient funds", raw)
    assert box.recs[7]["raw"] == node.all[-1] and not box.holes


def test_a_number_that_still_waits_is_never_handed_out():
    """10 秒より長く置き換えだけが続くと、最後に出した番号の覚えが切れる：待っている番号をもう一度配らない。"""
    b = load()[2]
    box = b.Outbox()
    box.last, box.at, box.recs, box.out = 8, time.time() - 60, {7: {}, 8: {}}, {7: ("a", 0), 8: ("b", 0), 9: ("follow", 0)}
    assert box.next_nonce(7) == 10
    box.mined(8)
    assert (box.next_nonce(7), set(box.recs), set(box.out)) == (10, set(), {9})
    box.mined(9)
    assert box.next_nonce(7) == 10 and box.claim(7) == 10      # 遅れた口が 7 と答えても、入った番号には戻らない


def test_a_replaced_transaction_does_not_change_the_count_of_failures(monkeypatch, tmp_path):
    """続けて取り消された回数（多い人ほど待つ）：置き換えられて入らなかった取引を、「取れた」「取り消された」のどちらにも数えない。"""
    _, _, b = load()
    c, node, asked, events = rich(b, monkeypatch, tmp_path, users=(A,))
    c.lost[A] = (2, 0.0)
    c.loosen(2)
    c.handle(A, 2)
    node.mine("0xh7_1", ok=False)                 # 置き換えたつもりの前の方が入った
    assert soon(lambda: sum(e["event"] in ("reverted", "replaced") for e in events) == 2 and A not in c.inflight) and c.lost[A][0] == 2


def test_receipts_are_waited_for_about_ten_minutes_only_where_the_block_wakes_us(monkeypatch, tmp_path):
    """入れない番号の後ろで待つ取引は、何分もたってから入ることがある。前は約 1 分で「届いたか分からない」と最悪の額を損に数え、その番号も忘れていた。"""
    _, _, b = load()
    c, *_ = sender(b, monkeypatch, tmp_path, 9.0)
    assert 590 < sum(c.receipt_gaps()) < 640 and 300 < sum(c.receipt_gaps(True)) < 400
    c.batch = None
    assert sum(c.receipt_gaps()) < 70 and 300 < sum(c.receipt_gaps(True)) < 400


def test_a_small_receipt_the_slow_lane_cannot_read_is_asked_on_the_fast_one(monkeypatch, tmp_path):
    """急がない列が混んでいて受領書を読めない：すぐ本番の列で聞き直す（前は、読めないまま 1 分たって最悪の額を損に数えた）。"""
    _, _, b = load()
    c, node, asked, events = stuck(b, monkeypatch, tmp_path, balance=60.0, users=())
    before, lanes = b.rpc, []

    def rpc(ch, m, p, *a, **k):
        if m == "eth_getTransactionReceipt":
            lanes.append(bool(a[1:] and a[1]))
            if lanes[-1]:
                raise RuntimeError("busy")
        return before(ch, m, p, *a, **k)
    monkeypatch.setattr(b, "rpc", rpc)
    c.handle(A, 2, best={**c.simulate(A), "profit": 5 * 10 ** 6, "profit_usd": 5.0}, asked=True)
    time.sleep(0.1)
    assert len(node.all) == 1 and len(lanes) <= 2      # まだ入っていない：聞くのは 8 回に 1 回だけ
    node.mine("0xh7_1")
    lanes.clear()
    c.s["blocks"] += 1
    assert soon(lambda: not c.inflight) and lanes == [True, False] and c.s["landed"] == 1 and c.ledger.loss_today() < 0.3


def test_looking_over_the_stuck_ones_never_holds_the_watch_for_long(monkeypatch, tmp_path):
    """混み具合や基本料金の答えが遅い：見張りの本体は LOOK_SEC（0.25 秒）までしか待たず、前の値で決めるか、次のブロックに回す。"""
    _, _, b = load()
    for slow in ("eth_getBlockByNumber", "mid"):
        c, node, asked, events = rich(b, monkeypatch, tmp_path)
        before = b.rpc
        monkeypatch.setattr(b, "rpc", lambda ch, m, p, *a, **k: (m == slow and time.sleep(0.8), before(ch, m, p, *a, **k))[1])  # noqa: B023
        if slow == "mid":
            c.mids = [b.submit(lambda: (time.sleep(0.8), (9 * 10 ** 11, 6 * 10 ** 11))[1])]
        for r in b.outbox("polygon").recs.values():
            r["t"] -= 5
        c._quotes, c.was, c.head_at = {}, {}, time.time()
        t = time.time()
        c.loosen(2)
        assert time.time() - t < 0.55, slow
        time.sleep(0.7)


def test_the_watch_asks_the_price_while_something_waits_and_clears_twice(monkeypatch, tmp_path):
    """割れそうな人がいなくても、入れないままの番号があれば混み具合を聞く。試した人がその番号を使わなかったら、同じ周の終わりにもう一度空ける。"""
    _, _, b = load()
    c, node, asked, events = stuck(b, monkeypatch, tmp_path, users=(A,), late=0.0)
    calls, seen = [], []
    monkeypatch.setattr(c, "work", lambda users, head: seen.append(users))
    monkeypatch.setattr(c, "clear_way", lambda wave: calls.append(wave))
    monkeypatch.setattr(c, "near", lambda: False)
    monkeypatch.setattr(c, "mid_tip", lambda: (asked.append("mid"), (900 * 10 ** 9, 600 * 10 ** 9))[1])
    monkeypatch.setattr(b, "live_twin", lambda n: False)
    monkeypatch.setattr(b, "head_of", lambda n: 2)
    monkeypatch.setattr(c, "read_watch", lambda watch: [(True, b"".join(x.to_bytes(32, "big") for x in (10 ** 11, 9 * 10 ** 10, 0, 0, 0, 98 * 10 ** 16))) for _ in watch])
    monkeypatch.setattr(c, "push_stuck", lambda head: None)
    monkeypatch.setattr(c, "get_ready", lambda head: None)
    c.watch, c.last_full, c.hf = [B_], time.time() + 1e6, {B_: 0.99}
    c._bal = (time.time(), node.balance)
    c.tick(1)
    assert "mid" in asked and seen == [[B_]] and calls == [True, False]
    calls.clear()
    c.busy.add(B_)                                # まだ試している人がいる：その人が使うかもしれない
    b.outbox("polygon").recs.clear()
    monkeypatch.setattr(b, "head_of", lambda n: 3)
    asked.clear()
    c.watch = [B_, A]
    c.inflight.clear()
    c.tick(2)
    assert calls == [True] and "mid" not in asked      # 待っている番号が無ければ、混み具合は割れそうな人がいるときだけ


def test_the_highest_price_everyone_can_pay_uses_each_number_only_for_its_owner():
    """top_price：人 i の枠 g・番号の前の取引が押さえている分 h のとき、足りない分 max(0, g × 値段 − h) の合計が free に収まる、いちばん高い値段。"""
    b, rnd = load()[2], random.Random(5)
    for _ in range(3000):
        n = rnd.randint(1, 6)
        gas = [rnd.randint(1, 30) for _ in range(n)]
        held = [rnd.randint(0, 400) for _ in range(rnd.randint(0, n))]
        free = rnd.randint(0, 2000)
        need = lambda p: sum(max(0, g * p - h) for g, h in zip(gas, held + [0] * n))  # noqa: B023,E731
        p = b.top_price(free, gas, held)
        assert need(p) <= free < need(p + 1), (free, gas, held, p)


def test_the_higher_cap_changes_nothing_until_the_owner_writes_it():
    """crash_max_gwei：limits.yaml に行が無い・ふつうの上限以下・そのチェーンを止めてある（0）なら、上限の表は同じもの。いまの limits.yaml には無い。"""
    b = load()[2]
    usual = {"x_per_tx_usd": 5, "n_daily_loss_usd": 20, "max_gas_gwei": {"polygon": 3000.0, "scroll": 0.0, "base": 2.0}}
    assert b.big_caps(usual, "polygon") is usual and "crash_max_gwei" not in b.load_limits(ROOT / "live/limits.yaml")
    for up in ({"polygon": 3000.0}, {"polygon": 100.0}, {"base": 9.0}, {}):
        x = {**usual, "crash_max_gwei": up}
        assert b.big_caps(x, "polygon") is x
    x = {**usual, "crash_max_gwei": {"polygon": 20000.0, "scroll": 5.0}}
    y = b.big_caps(x, "polygon")
    assert y == {**x, "max_gas_gwei": {"polygon": 20000.0, "scroll": 0.0, "base": 2.0}} and x["max_gas_gwei"]["polygon"] == 3000.0
    assert b.big_caps(x, "scroll") is x and b.big_caps(x, "base") is x


def test_the_higher_cap_is_only_for_the_big_ones(monkeypatch, tmp_path):
    """混み具合が 6,000 gwei：ふつうの上限（3,000）では 1 本も入れない。crash_max_gwei があれば、大口だけがその値段まで払う。小口は今までどおり 3,000 まで。"""
    _, _, b = load()
    go, c, sent, asked, events = crowded(b, monkeypatch, tmp_path, 120.0, 1287, 9000, 6000)
    assert go(688, 238, 12)[0] == [0, 0, 0]
    c.limits = {**c.limits, "crash_max_gwei": {"polygon": 20000.0}}
    prices, _ = go(688, 238, 12)
    assert prices[2] == 0 and 20000 >= prices[0] >= prices[1] > 1287 * 1.05 + 6000 and c.cap_wei() == 3000 * 10 ** 9 and c.cap_wei(True) == 20000 * 10 ** 9
    best = {**c.simulate(A), "profit": 688 * 10 ** 6, "profit_usd": 688.0}
    c.handle(A, 1, best=best, asked=True)
    assert len(sent) == 1 and 7300 < sent[0]["maxFeePerGas"] / 1e9 <= 20000 and sent[0]["gas"] * sent[0]["maxFeePerGas"] / 1e18 * 0.05 <= 5
    small = {**c.simulate(A), "profit": 12 * 10 ** 6, "profit_usd": 12.0}
    c.handle(B_, 1, best=small, asked=True)
    assert len(sent) == 1 and events[-1]["event"] == "skip_gas_price_over_cap"
    c.mids, c.mids_at = [crowd(b, 500, 300)], time.time()      # 空いているブロック：小口は、大口がいくら払っていても 3,000 まで
    c._quotes = {}
    prices, _ = go(688, 238, 12, 5)
    assert prices[0] > 3000 >= prices[2] >= prices[3] > 0


def test_one_and_daily_limits_still_hold_under_the_higher_cap(monkeypatch, tmp_path):
    """値段の上限が無いに等しくても、1 本は 5 ドルまで・押さえる合計は 1 日 20 ドルまで。配る所で先に数えるので、後の人の値段が前の人より高くなることも無い。"""
    _, _, b = load()
    for lost in (0.0, 12.0):
        go, c, sent, asked, events = crowded(b, monkeypatch, tmp_path, 500.0, 1287, 9000, 6000)
        c.limits = {**c.limits, "crash_max_gwei": {"polygon": 1e6}}
        monkeypatch.setattr(c, "native_usd", lambda: 0.25)
        c.ledger.d = {}
        c.ledger.held = lost                         # 12 ドルは、もう押さえてある
        rows = [("0x%040x" % (i + 1), {**c.simulate(A), "profit": int(p * 1e6), "profit_usd": float(p), "gas_used": g}) for i, (p, g) in enumerate(((900, 3_000_000), (700, 1_500_000), (500, 1_500_000), (300, 5_000_000), (200, 1_500_000), (90, 1_500_000)))]
        for u, x, w in c.shares(rows, 1):
            c.handle(u, 1, best=x, asked=True, share=w)
        cost = [t["gas"] * t["maxFeePerGas"] / 1e18 * 0.25 for t in sent]
        fees = [t["maxFeePerGas"] for t in sent]
        assert sent and max(cost) <= 5 and sum(cost) + lost <= 20 and fees == sorted(fees, reverse=True) and min(fees) > (1287 * 1.05 + 0.95 * 6000) * 1e9
        assert [t["nonce"] for t in sent] == list(range(7, 7 + len(sent))) and not any(e["event"] == "skip_daily_loss_limit" for e in events)


def test_a_small_one_never_takes_over_a_number_above_the_usual_cap(monkeypatch, tmp_path):
    """大口が 2,900 gwei で待っている番号：置き換えには 3,190 が要る。小口はふつうの上限（3,000）を超えられない。大口なら置き換える。空ける取引は、入れる値段まで（上限いっぱいにはしない）。"""
    _, _, b = load()
    c, node, asked, events = stuck(b, monkeypatch, tmp_path, tip=2450, now=5000, balance=30.0, users=(A,))
    first = node.pool[7]["maxFeePerGas"]
    assert 3000e9 / 1.1 < first <= 3000e9
    c.loosen(2)
    assert not c.s.get("loosened")                   # ふつうの上限だけなら、もう 1 割上げられない：待つ
    c.limits = {**c.limits, "crash_max_gwei": {"polygon": 20000.0}}
    c.loosen(2)
    assert c.s["loosened"] == 1
    one = c.simulate(A)
    assert [w for _, _, w in c.shares([(C_, {**one, "profit_usd": 12.0})], 2)] == [0]
    c.handle(B_, 2)                                  # 見込み 300 ドル
    assert [t["nonce"] for t in node.all] == [7, 7] and node.pool[7]["maxFeePerGas"] > 1.1 * first and node.pool[7]["maxFeePerGas"] > (400 * 1.05 + 5000 / 1.5) * 1e9
    # 7 をまた入れない値段にして、後ろに入れる 1 本：空ける取引の値段
    box = b.outbox("polygon")
    c._quotes, c.head_no, c.head_at, c.s["blocks"] = {}, 3, time.time() + 3, c.s["blocks"] + 1
    c.mids, c.mids_at = [crowd(b, 9000, 4000)], time.time()
    with box.lock:
        box.recs[7]["loose"] = 1
        box.claimed.add(8)
    c.clear_way(True)
    assert soon(lambda: len(node.all) == 3)
    t = node.all[-1]
    assert (t["nonce"], t["gas"], t["to"]) == (7, 21_000, b.OWNER) and node.all[1]["maxFeePerGas"] * 1.1 < t["maxFeePerGas"] <= 20000e9
    assert t["maxFeePerGas"] == max(3000 * 10 ** 9, node.all[1]["maxFeePerGas"] * 11 // 10 + 1, 420 * 10 ** 9 + 4 * 4000 * 10 ** 9)


def test_small_ones_leave_most_of_the_daily_loss_room_to_the_big_ones(monkeypatch, tmp_path):
    """12-30：外れのガス代は大口も小口も同じくらい。前は、急落の日に小口の外れが 1 日の上限（20 ドル）を先に使い切り、その後の大口を出せなくなっていた。"""
    _, _, b = load()
    limits = {"x_per_tx_usd": 5, "n_daily_loss_usd": 20, "max_gas_gwei": {"polygon": 3000}}
    assert [b.day_caps(limits, x)["n_daily_loss_usd"] for x in (0.5, 29.9, 30, 99.9, 100, 5000)] == [5, 5, 15, 15, 20, 20] and limits["n_daily_loss_usd"] == 20
    c, sent, _, events = sender(b, monkeypatch, tmp_path, 100.0, limits)
    best = c.simulate(A)
    monkeypatch.setattr(c, "simulate", lambda u: {**best, "profit_usd": usd[0], "profit": int(usd[0] * 1e6)})
    usd, n = [0.0], 0
    for lost, goes in ((4.0, (10, 50, 300)), (4.99, (50, 300)), (14.99, (300,)), (19.99, ())):
        for usd[0] in (10, 50, 300):
            c.ledger.held, before = lost, len(sent)
            n += 1
            c.handle("0x%040x" % n, 1)
            assert (len(sent) > before) == (usd[0] in goes), (lost, usd[0])
            assert c.ledger.loss_today() <= 20 and (usd[0] in goes or events[-1]["event"] == "skip_daily_loss_limit")
    assert [t["nonce"] for t in sent] == list(range(7, 7 + len(sent)))      # 見送った人は番号を使わない（空いた番号があると、後ろの人が止まる）


def test_freeing_a_number_may_use_the_whole_daily_cap(monkeypatch, tmp_path):
    """入れない番号を空ける 21,000 ガスの取引は、後ろの全員のため。小口の枠（4 分の 1）ではなく、1 日の上限の満額まで使える。"""
    _, _, b = load()
    c, node, asked, events = stuck(b, monkeypatch, tmp_path, users=(A,))
    c.loosen(2)
    c.tried[A], b.outbox("polygon").recs[7]["loose"] = time.time(), 0      # A が番号 7 で待っている間に、B を高い値段で 8 に出した
    c.handle(B_, 2)
    c.loosen(2)
    c.ledger.held = 15.0
    c.clear_way(False)
    assert soon(lambda: len(node.all) == 3) and node.all[-1]["gas"] == b.CLEAR_GAS and c.ledger.loss_today() == 15      # 前の取引が押さえた分に収まるので、新しくは押さえない
