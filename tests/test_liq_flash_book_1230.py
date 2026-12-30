"""12-30：売り場の帳面（live/bots/liq_flash_l2/book.py）。担保をどの売り場でいくら売るかを手元で決める計算と、割れた人の試算（batch.chain）へのつなぎ。
送る前の守り（本当の状態での試算・最低利益・金額の上限）は test_liq_flash_batch_1230.py が見る。ここは、計算が正しいか・読めないとき／足りないときに前のやり方へ戻るか。"""
import importlib.util
import json
import math
import sys
import threading
import time
from pathlib import Path

import pytest

pytest.importorskip("eth_abi")
pytest.importorskip("Crypto")
from eth_abi import decode, encode  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BOT = ROOT / "live/bots/liq_flash_l2"
A, B, C, D = ("0x" + x * 20 for x in ("a1", "b2", "c3", "d4"))
P = ["0x" + f"{i:040x}" for i in range(1, 30)]
USER, USER2 = "0x" + "e1" * 20, "0x" + "e2" * 20


def load():
    sys.path.insert(0, str(BOT))
    try:
        out = []
        for name in ("follow", "batch", "book", "bot"):
            sp = importlib.util.spec_from_file_location(f"lf_book_{name}", BOT / f"{name}.py")
            m = importlib.util.module_from_spec(sp)
            sys.modules[f"lf_book_{name}"] = m
            sp.loader.exec_module(m)
            out.append(m)
        return out
    finally:
        sys.path.remove(str(BOT))


F, BT, K, BOTM = load()


def v2_out(n, r_in, r_out, fee=30):
    f = n * (10_000 - fee)
    return f * r_out // (r_in * 10_000 + f)


# ---- 1 つの売り場の計算 ----
def test_v2_curve_is_the_real_formula():
    c = K.v2_curve(5_000_000, 9_000_000, 30)
    for n in (10, 1000, 500_000, 4_000_000):
        assert abs(c.out(n) - v2_out(n, 5_000_000, 9_000_000)) <= 1
    c.add(500_000)      # 続けて売ると、合計を 1 回で売ったのと同じ
    assert abs(c.more(700_000) + c.y - v2_out(1_200_000, 5_000_000, 9_000_000)) <= 1
    x = c.save()
    c.add(1)
    c.load(x)
    assert c.x == 500_000
    assert K.v2_curve(0, 5, 30) is None


def walk(sq, liq, marks, n, fee, zero):
    """Uniswap v3 の売り方を、段ごとにそのまま計算したもの（帳面とは別に書いた、答え合わせ用）。"""
    left, got = n * (1 - fee / 1e6), 0.0
    side = sorted((m for m in marks if (m[0] <= sq if zero else m[0] > sq)), reverse=zero)
    for to, d in side + [(sq * 1e-3 if zero else sq * 1e3, 0)]:
        need = liq * (1 / to - 1 / sq) if zero else liq * (to - sq)
        if left <= need:
            nsq = 1 / (1 / sq + left / liq) if zero else sq + left / liq
            return got + (liq * (sq - nsq) if zero else liq * (1 / sq - 1 / nsq))
        got += liq * (sq - to) if zero else liq * (1 / sq - 1 / to)
        left, sq, liq = left - need, to, liq + (-d if zero else d)
    raise AssertionError("段が足りない")


@pytest.mark.parametrize("zero", [True, False])
def test_v3_curve_walks_the_ticks(zero):
    sq, liq = 1.5, 1e9
    marks = [(1.42, 4e8), (1.47, 3e8), (1.52, -2e8), (1.56, -5e8)]
    c = K.v3_curve(sq, liq, marks, 500, zero, 0.5)
    for n in (1e4, 1e6, 2e7, 5e7):      # 5e7 は、下へも上へも段を 2 つまたぐ
        assert c.out(n) == pytest.approx(walk(sq, liq, marks, n, 500, zero), rel=1e-9)
    assert c.out(c.end * 5) == c.out(c.end)      # 読んだ範囲の先は、売っても増えない
    side = K.v3_curve(sq, liq, marks, 500, zero, 0.02)      # 値段が 2% 動く所で打ち切る
    assert side.end < c.end and side.out(1e6) == pytest.approx(c.out(1e6), rel=1e-12)


def test_v3_curve_without_depth():
    assert K.v3_curve(1.0, 0, [], 500, True) is None
    c = K.v3_curve(1.0, 0, [(0.98, -5e8)], 500, True)      # いまの所は空でも、下の段に厚さがある
    assert c.out(1e6) == pytest.approx(5e8 * (0.98 - 1 / (1 / 0.98 + 1e6 * (1 - 5e-4) / 5e8)), rel=1e-9)


def test_points_curve_never_promises_more_than_asked():
    c = K.points_curve([(100, 200), (300, 500), (900, 900), (1000, 880)])
    assert c.out(100) == pytest.approx(200) and c.out(300) == pytest.approx(500) and c.out(900) == pytest.approx(900)
    assert c.out(200) == pytest.approx(350)
    assert c.end == 900                       # 増えなくなった先は使わない
    assert K.points_curve([(100, 0)]) is None


def test_balancer_shares_its_balances_between_directions():
    bal = {A: 1000.0, B: 4000.0, C: 9000.0}
    w = {A: 0.5, B: 0.25, C: 0.25}
    ab, bc = K.Weighted(bal, A, B, w, 2500), K.Weighted(bal, B, C, w, 2500)
    want = 4000 * (1 - (1000 / (1000 + 50 * 0.9975)) ** 2)
    assert ab.more(50) == pytest.approx(want)
    before = bc.more(100)
    s = [x.save() for x in (ab, bc)]
    ab.add(50)
    assert bal[A] == 1050 and bal[B] == pytest.approx(4000 - want)
    assert bc.more(100) > before              # B が減ったので、B を売る方は良くなる
    for x, v in zip((ab, bc), s):
        x.load(v)
    assert bal == {A: 1000.0, B: 4000.0, C: 9000.0}
    assert ab.more(10_000) == pytest.approx(ab.more(290))      # 1 回に売れるのは残高の約 3 割まで


# ---- 割り当て ----
def net(edges, px=None, rank=None):
    return K.Net([(a, b, c, i) for i, (a, b, c) in enumerate(edges)], px or {A: 1.0, B: 1.0, C: 1.0, D: 1.0}, rank or {A: 0, B: 1, C: 2, D: 3})


def test_split_evens_out_the_last_price():
    big, small = K.v2_curve(3e6, 3e6, 30), K.v2_curve(1e6, 1e6, 30)
    n = net([(A, D, big), (A, D, small)])
    used, total, got, _ = n.plan(A, D, 1e9, 1.0 / 1.05)
    assert used[0][0] / used[1][0] == pytest.approx(3, rel=0.1)      # 深さの割合に分かれる
    last = lambda c, x: (c.out(x + 1) - c.out(x))  # noqa: E731
    assert last(big, used[0][0]) == pytest.approx(1 / 1.05, rel=0.01)      # 最後の 1 単位が、返す額にちょうど届く所で止まる
    assert (big.x, small.x, big.y) == (0.0, 0.0, 0.0)      # 計算の後は元に戻る
    assert got == pytest.approx(big.out(used[0][0]) + small.out(used[1][0]), rel=1e-9) and total == pytest.approx(used[0][0] + used[1][0])
    alone = max(net([(A, D, K.v2_curve(3e6, 3e6, 30))]).plan(A, D, 1e9, 1 / 1.05)[k] * s for k, s in ((2, 1),))
    assert got - total / 1.05 > alone - net([(A, D, K.v2_curve(3e6, 3e6, 30))]).plan(A, D, 1e9, 1 / 1.05)[1] / 1.05      # 1 か所だけより良い


def test_plan_goes_through_other_tokens_and_stops_at_the_limit():
    n = net([(A, B, K.v2_curve(1e6, 1e6, 0)), (B, D, K.v2_curve(1e8, 1e8, 0)), (A, D, K.v2_curve(1e5, 1e5, 0))])
    used, total, got, off = n.plan(A, D, 2000, 0.0)
    assert set(used) == {0, 1, 2} and total == pytest.approx(2000)
    assert used[1][0] == pytest.approx(used[0][1])      # 途中の通貨は、受け取った分を全部売る
    assert n.plan(A, D, 1e9, 1.5) is None               # どこでも返す額に届かない
    assert net([(B, D, K.v2_curve(1e6, 1e6, 0))]).plan(A, D, 1e9, 0.5) is None      # 担保から出る道が無い


def test_plan_keeps_within_the_number_of_venues_and_never_cuts_a_path_in_two():
    edges = [(A, B, K.v2_curve(1e6 * (1 + i), 1e6 * (1 + i), 30)) for i in range(6)] + [(B, D, K.v2_curve(1e9, 1e9, 5)), (B, C, K.v2_curve(5e8, 5e8, 5)), (C, D, K.v2_curve(5e8, 5e8, 5))]
    n = net(edges)
    full = n.plan(A, D, 1e9, 1 / 1.05, 20)
    for most in (8, 5, 3, 2):
        used, total, got, off = n.plan(A, D, 1e9, 1 / 1.05, most)
        assert len(used) <= most and got - total / 1.05 > 0      # B → D の最後の 1 本を外すと、どの道も使えなくなる
        assert got - total / 1.05 <= full[2] - full[1] / 1.05 + 1e-6
    # 使っても利益がほとんど増えない売り場は、数に余裕があっても使わない（1 か所ごとにガスがかかる）
    tiny = net([(A, D, K.v2_curve(1e6, 1e6, 30)), (A, D, K.v2_curve(20.0, 20.0, 30))])
    assert set(tiny.plan(A, D, 1e9, 1 / 1.05, 20)[0]) == {0}


def test_steps_sell_the_planned_amounts():
    n = net([(A, B, K.v2_curve(1e6, 1e6, 30)), (A, B, K.v2_curve(2e6, 2e6, 30)), (A, D, K.v2_curve(7e5, 7e5, 30)), (B, D, K.v2_curve(4e6, 4e6, 5)), (B, C, K.v2_curve(3e6, 3e6, 5)), (C, D, K.v2_curve(3e6, 3e6, 5))])
    used, total, got, _ = n.plan(A, D, 1e9, 1 / 1.05)
    have = {A: total, B: 0.0, C: 0.0, D: 0.0}      # 契約と同じ動き：手順の順に、その通貨の残りの bps 分を売る
    for i, bps in n.steps(used):
        a, b = n.edges[i][0], n.edges[i][1]
        sell = have[a] * bps / 10_000
        have[a] -= sell
        have[b] += n.edges[i][2].out(sell)
    assert have[D] == pytest.approx(got, rel=1e-3) and max(have[A], have[B], have[C]) < 1e-6      # 途中の通貨は 1 つも残らない
    order = [n.rank[n.edges[i][0]] for i, _ in n.steps(used)]
    assert order == sorted(order)


def test_next_user_is_planned_after_the_first_one_sold():
    n = net([(A, D, K.v2_curve(1e6, 1e6, 30))])
    first = n.plan(A, D, 1e9, 1 / 1.05)
    k = n.apply(first[0])
    assert k == {(0, A, D): first[0][0][0]}
    second = n.plan(A, D, 1e9, 1 / 1.05)
    assert second is None or second[1] < first[1] * 0.05      # もう深さは残っていない


# ---- 売り場を読む ----
class Pools:
    """作り物の売り場。(番地, 呼び出し) に、本物の契約と同じ形で答える。"""
    def __init__(self):
        self.q96, self.no, self.n = 2 ** 96, set(), 0
        self.tick = {-120: 5 * 10 ** 17, 60: -2 * 10 ** 17, 6000: 7}

    def book(self, venues):
        self.b = K.Book(json.loads(json.dumps(venues)), self.read)
        return self.b

    def read(self, calls):
        self.n += 1
        return [self.one(to.lower(), d) for to, d in calls]

    def one(self, to, d):
        u = lambda *x: (True, b"".join((v % 2 ** 256).to_bytes(32, "big") for v in x))  # noqa: E731
        s, arg = d[:4], d[4:]
        if to in self.no:
            return False, b""
        if s in (K.S_SLOT0, K.S_GLOBAL):
            return u(self.q96, 0, 900)
        if s == K.S_LIQ:
            return u(10 ** 18)
        if s in (K.S_BMP, K.S_TTAB):
            w = K.signed(K.word(arg), 256)
            return u(sum(1 << (t // 60 % 256) for t in self.tick if t // 60 >> 8 == w))
        if s == K.S_TICKS:
            return u(1, self.tick[K.signed(K.word(arg), 256)], 0)
        if s == K.S_RES:
            return u(10 ** 18, 2 * 10 ** 18, 0)
        if s == K.S_TOKENS:
            return True, encode(["address[]", "uint256[]", "uint256"], [[A, B, C], [10 ** 18, 10 ** 18, 10 ** 18], 0])
        if s in (K.S_SELLB, K.S_SELLQ):
            n = K.word(arg, 1)
            return u(n * 98 // 100, 0)
        if s == K.S_EXT:                       # Uniswap v4：PoolManager の保存場所をそのまま読む
            x = next(x for x in self.b.v if x["k"] == K.V4)
            at, key = x["at"], int.from_bytes(arg, "big")
            if key == at:
                return u(self.q96 | (3000 << 208) | ((1000 | 1000 << 12) << 184))
            if key == at + 3:
                return u(10 ** 18)
            for w in range(-6, 6):
                if key == int.from_bytes(K.keccak(encode(["int16", "uint256"], [w, at + 5])), "big"):
                    return u(sum(1 << (t // 60 % 256) for t in self.tick if t // 60 >> 8 == w))
            for t, net_ in self.tick.items():
                if key == int.from_bytes(K.keccak(encode(["int24", "uint256"], [t, at + 4])), "big"):
                    return u((net_ % 2 ** 128) << 128 | 1)
        raise AssertionError((to, d.hex()))


VENUES = [{"k": K.V3, "q": "uni", "a": A, "b": B, "p": P[0], "fee": 500, "sp": 60}, {"k": K.V3, "q": "alg", "a": A, "b": B, "p": P[1], "fee": 0, "sp": 60},
          {"k": K.V4, "q": "v4", "a": A, "b": B, "fee": 3000, "sp": 60}, {"k": K.V2, "q": "quick2", "a": A, "b": B, "p": P[2]},
          {"k": K.BAL, "q": "bal", "p": "0x" + "77" * 32, "w": {A: 0.4, B: 0.3, C: 0.3}, "fee": 2500},
          {"k": K.DODO, "q": "dodo", "a": A, "b": B, "p": P[3], "base": A, "quote": B, "base_pts": [1000, 5000], "quote_pts": [2000, 9000]}]


def test_book_reads_every_kind_of_venue():
    p = Pools()
    b = p.book(VENUES)
    assert b.load() == (3, 9) and p.n == 3                 # 値段 → 目次 → 段 の 3 往復
    for i in (0, 1, 2):
        marks, (lo, hi) = b.ticks[i]
        assert [round(math.log(x[0] ** 2) / math.log(1.0001)) for x in marks] == [-120, 60, 6000] and [x[1] for x in marks] == [5 * 10 ** 17, -2 * 10 ** 17, 7]
        assert lo < 1 < hi
    b.take(p.read(b.calls()))
    e = b.curves()
    by = {(i, a, z): c for a, z, c, i in e}
    assert len(e) == 2 * 5 + 6                             # Balancer は 3 つの通貨どうしの 6 通り
    n = 10 ** 14
    fee = lambda f: n * (1 - f / 1e6)  # noqa: E731
    assert by[0, A, B].out(n) == pytest.approx(fee(500), rel=1e-3) and by[1, B, A].out(n) == pytest.approx(fee(900), rel=1e-3)
    assert by[2, A, B].out(n) == pytest.approx(n * (1 - .003) * (1 - .001), rel=1e-3)      # v4 は、売り場の手数料と PoolManager の側の手数料
    assert by[3, A, B].out(n) == pytest.approx(v2_out(n, 10 ** 18, 2 * 10 ** 18), rel=1e-6)
    assert by[4, A, B].more(n) == pytest.approx(n * 4 / 3 * 0.9975, rel=1e-3)
    assert by[5, A, B].out(1000) == pytest.approx(980) and by[5, B, A].end == 9000
    only = b.curves({B, C})
    assert {(a, z) for a, z, _, _ in only} == {(B, C), (C, B)}


def test_book_leaves_out_what_it_could_not_read():
    p = Pools()
    b = p.book(VENUES)
    b.load()
    p.no = {P[0], P[2]}
    b.take(p.read(b.calls()))
    assert {i for *_, i in b.curves()} == {1, 2, 4, 5}
    p.no, old = {P[1]}, dict(b.ticks)
    b.load()                                               # 段を読み直せなかった売り場は、前に読んだものを残す
    assert b.ticks[1] is old[1] and b.ticks[0] is not old[0]
    p.no, p.q96 = set(), int(2 ** 96 * 3)                  # 値段が、読んである段の外まで動いた：次に読むまで使わない
    b.take(p.read(b.calls()))
    assert {i for *_, i in b.curves()} == {3, 4, 5}


def test_steps_are_encoded_as_the_contract_reads_them():
    b = Pools().book(VENUES)
    got = decode(K.STEP_ABI, encode(K.STEP_ABI, [[b.step(i, A, B, 10_000 - i) for i in range(6)]]))[0]
    assert [x[0] for x in got] == [K.V3, K.V3, K.V4, K.V2, K.BAL, K.DODO] and [x[1] for x in got] == [10_000 - i for i in range(6)]
    assert got[0][4] == bytes.fromhex(P[0][2:]).rjust(32, b"\0") and got[4][4] == bytes.fromhex("77" * 32)
    assert int.from_bytes(got[2][4], "big") == 3000 << 24 | 60
    src = (BOT / "contracts/src/FlashLiquidatorWide.sol").read_text(encoding="utf-8")
    assert "uint8 kind" in src and '"step"' in src


def test_the_table_of_venues_is_complete():
    t = json.loads((BOT / "venues_polygon.json").read_text(encoding="utf-8"))
    order, hub = [a.lower() for a in t["order"]], {a.lower() for a in t["hub"]}
    assert hub <= set(order) and len(set(order)) == len(order)
    seen = set()
    for x in t["venues"]:
        if x["k"] == K.BAL:
            assert set(x["w"]) <= set(order) and abs(sum(x["w"].values()) - 1) < 1e-9
            continue
        assert {x["a"], x["b"]} <= set(order) and int(x["a"], 16) < int(x["b"], 16)
        assert x["k"] != K.V2 or x.get("fee", 30) == 30 or x["q"] != "b2"      # 契約の v2 は手数料 0.3% の計算だけ：それより高い所（1%）は必ず取り消しになる
        key = (x["k"], x.get("p"), x["a"], x["b"], x.get("fee"), x.get("sp"))
        assert key not in seen
        seen.add(key)
    assert not any(x["q"] == "b2" for x in t["venues"])


# ---- bot とのつなぎ ----
def shelf(monkeypatch, tmp_path, debts, cols, reserves=1e13, venues=None, api=None):
    """作り物のチェーンに、A（担保）→ B（借入）の v2 の売り場 2 つの帳面を付ける。"""
    b = BOTM
    monkeypatch.setattr(b, "MODE", "dryrun")
    monkeypatch.setattr(b, "HERE", tmp_path)
    ch = b.Chain("polygon", dict(b.CHAINS["polygon"]), {}, {"x_per_tx_usd": 5, "n_daily_loss_usd": 20, "max_gas_gwei": {"polygon": 3000}}, None, None)
    ch.reserves, ch.contract = {A: (0, P[0], P[1], 6), B: (1, P[0], P[1], 6), C: (2, P[0], P[1], 6)}, P[9]
    ch.batch = BT.Batch(ch, b, F)
    venues = venues or [{"k": K.V2, "q": "x", "a": A, "b": B, "p": P[2]}, {"k": K.V2, "q": "y", "a": A, "b": B, "p": P[3]}]
    s = K.Shelf(ch.batch, {"hub": [B, C], "order": [A, C, B], "venues": venues})
    ch.batch.book = s
    s.read = 0

    def read(part, bulk=False):
        s.read += 1
        return [(True, encode(["uint112", "uint112", "uint32"], [int(reserves), int(reserves), 0])) for _ in part]
    monkeypatch.setattr(s, "_read", read)
    monkeypatch.setattr(b, "CASH_TOKENS", {"polygon": {B}})
    s.at, ch._px = time.time(), (time.time(), {A: 10 ** 8, B: 10 ** 8, C: 10 ** 8})
    ch.bonus = {A: (1.05, 0.1), B: (1.05, 0.1)}
    ch.hf = {USER: 0.99, USER2: 0.99}
    held = {USER: (debts, cols)}
    monkeypatch.setattr(ch, "held", lambda u, same=True: held.get(u))
    ch.pos = held
    return ch, s


def row(token, usd, px=10 ** 8, dec=6):
    return token, int(usd * 10 ** dec), dec, px, float(usd)


def test_rows_plans_the_best_amount(monkeypatch, tmp_path):
    ch, s = shelf(monkeypatch, tmp_path, [row(B, 5_000_000)], [row(A, 6_000_000)])
    rows, none = s.rows([USER])
    assert not none and len(rows) == 1
    usd, u, d, js, res = rows[0]
    assert u == USER and d[0] == B and js[0][0] == A and js[0][1] == "part" and js[0][3] == "step:2" and js[0][4][:4] == b"step"
    # 答え合わせ：返す額を細かく動かした中で、いちばん良い額とほぼ同じ利益
    per = 1.05 - 0.05 * 0.1
    gain = lambda x: 2 * v2_out(int(x * per / 2), 10 ** 13, 10 ** 13) - x * K.LOAN  # noqa: E731
    best = max(gain(x) for x in range(10 ** 9, 4 * 10 ** 11, 10 ** 9))
    assert gain(js[0][2]) == pytest.approx(best, rel=0.01) and usd == pytest.approx(best / 1e6, rel=0.01)
    assert res[js[0]][0] == pytest.approx(best, rel=0.01)
    steps = decode(K.STEP_ABI, js[0][4][4:])[0]
    assert [x[1] for x in steps] == [pytest.approx(5000, abs=150), 10_000]
    # 半分まで：深い売り場なら、返してよい上限（借入の半分）で止まる
    ch, s = shelf(monkeypatch, tmp_path, [row(B, 100_000)], [row(A, 130_000)], 1e18)
    j = s.rows([USER])[0][0][3][0]
    assert j[1] == "part" and 49_900 * 10 ** 6 < j[2] <= 50_000 * 10 ** 6


def test_sizes_follow_the_rules_of_aave(monkeypatch, tmp_path):
    for debt, coll, kind, n in ((1_500, 1_900, "full", 1_500), (900, 1_000, "full", 900), (5_000, 1_900, "coll", 1_810), (1_900, 1_500, "coll", 1_429),
                                (5_000, 3_000, "part", 1_900), (3_000, 20_000, "part", 1_500)):      # 5,000/3,000：半分（2,500）返すと担保が 375 ドル残るので、1,000 ドル残る額まで
        ch, s = shelf(monkeypatch, tmp_path, [row(B, debt)], [row(A, coll)], 1e18)
        rows, none = s.rows([USER])
        j = rows[0][3][0]
        assert j[1] == kind and n * 0.99 < j[2] / 1e6 < n * 1.02 and not none, (debt, coll)
    assert K.pick_sizes(500, 9000, 10_000, 12_000, 1.05) == [500]
    assert K.pick_sizes(9_500, 10_000, 10_000, 12_000, 1.05) == [8_997.0, 10_000]      # 1,000 ドル未満を残すとことわられる：残す額まで減らすか、全部返すか
    assert K.pick_sizes(300, 1_000, 1_000, 1_100, 1.05) == [1_000]                      # 小さい借入は、全部返すしかない
    assert K.pick_sizes(300, 200, 1_000, 1_100, 1.05) == []                             # 在庫が足りない


def test_rows_says_none_when_no_way_pays(monkeypatch, tmp_path):
    ch, s = shelf(monkeypatch, tmp_path, [row(B, 5000)], [row(A, 6000)], 100)
    assert s.rows([USER]) == ([], [USER])
    # 前の試算に良い組があれば、それは確かめる（帳面に無い売り場かもしれない）
    old = (A, "full", 5, "3000", b"\x01" * 43)
    ch.batch.prev[USER] = (time.time(), B, {old: (7_000_000, 900_000), (A, "part", 5, "step:2", b"step"): (9_000_000, 1)})
    rows, none = s.rows([USER])
    assert not none and rows[0][3] == [old] and rows[0][0] == pytest.approx(7.0)      # 前のブロックの手順は使い回さない


def test_rows_leaves_the_rest_to_the_old_way(monkeypatch, tmp_path):
    ch, s = shelf(monkeypatch, tmp_path, [row(B, 5_000)], [row(D, 6_000)])      # 担保が表に無い
    assert s.rows([USER]) == ([], [])
    ch, s = shelf(monkeypatch, tmp_path, [row(D, 5_000)], [row(A, 6_000)])      # 換金できる借入が無い
    assert s.rows([USER]) == ([], [])
    ch, s = shelf(monkeypatch, tmp_path, [row(B, 5_000)], [row(A, 6_000)])
    ch.pos[USER] = None                                                        # 持ち高が分からない
    assert s.rows([USER]) == ([], [])
    ch.pos[USER], s.at = ([row(B, 5_000)], [row(A, 6_000)]), time.time() - K.STALE_SEC - 1      # 段が古い
    assert s.rows([USER]) == ([], []) and s.read == 0
    s.at = time.time()
    monkeypatch.setattr(s, "_read", lambda part, bulk=False: (_ for _ in ()).throw(TimeoutError("口が答えない")))
    s.now = (0.0, [])
    assert s.rows([USER]) == ([], []) and s.s["late"] == 1


def test_the_main_collateral_outside_the_table_goes_to_the_old_way(monkeypatch, tmp_path):
    """12-30：いちばん大きい担保が表に無いのに、一緒に持っている小さい担保だけで「取れる形が無い」と決め、大きい清算を試さないまま次のブロックに進んでいた。"""
    ch, s = shelf(monkeypatch, tmp_path, [row(B, 100_000)], [row(D, 120_000), row(A, 300)])
    ch.bonus[D] = (1.05, 0.1)
    assert s.rows([USER]) == ([], [])                                          # どちらにも入らない＝前のやり方（全部の道）で試す
    ch.pos[USER] = ([row(B, 100_000)], [row(A, 120_000), row(D, 90_000)])      # いちばん大きい担保は表にある
    s.now = (0.0, [])
    assert [r[1] for r in s.rows([USER])[0]] == [USER]
    ch.pos[USER] = ([row(B, 500)], [row(D, 900), row(A, 600)])                 # 1,000 ドルに届かない担保のために、口の枠を使わない
    s.now = (0.0, [])
    rows, none = s.rows([USER])
    assert [r[1] for r in rows] + none == [USER]


def test_big_debts_wait_less(monkeypatch, tmp_path):
    """大口（借入 5,000 ドル以上）の待ちは 12 秒まで。帳面の道で試した人にも印を付ける（付けないと 1 時間まで延びていた）。"""
    ch, s = shelf(monkeypatch, tmp_path, [row(B, 6_000)], [row(A, 7_000)])
    s.rows([USER])
    ch.fell[USER] = 0
    for _ in range(12):
        ch.back_off(USER)
    assert USER in ch.big and ch.wait[USER] == BOTM.PARTIAL_WAIT_MANY
    ch.pos[USER], s.now = ([row(B, 4_000)], [row(A, 7_000)]), (0.0, [])
    s.rows([USER])
    assert USER not in ch.big


def test_second_user_gets_what_is_left(monkeypatch, tmp_path):
    ch, s = shelf(monkeypatch, tmp_path, [row(B, 5_000_000)], [row(A, 6_000_000)])
    ch.pos[USER2] = ([row(B, 3_000_000)], [row(A, 4_000_000)])
    one = s.rows([USER2])[0][0][0]
    s.now = (0.0, [])
    rows, none = s.rows([USER, USER2])
    got = {r[1]: r[0] for r in rows}
    assert got[USER] > 100 and got.get(USER2, 0) < one * 0.1                 # 同じ売り場を先の人が使った後の値段
    # 結果を待っている自分の清算が売った分も、先に入れて考える
    j = next(r for r in rows if r[1] == USER)[3][0]
    ch.sent_calls[USER] = {"data": "0x" + j[4].hex()}
    s.now = (0.0, [])
    rows, none = s.rows([USER2])
    assert none == [USER2] or rows[0][0] < one * 0.1


def test_few_venues_when_the_balance_is_small(monkeypatch, tmp_path):
    venues = [{"k": K.V2, "q": str(i), "a": A, "b": B, "p": P[2 + i]} for i in range(15)]
    ch, s = shelf(monkeypatch, tmp_path, [row(B, 50_000_000)], [row(A, 60_000_000)], venues=venues)

    def legs(gas):
        r = s.rows([USER], gas)[0][0]
        j = r[3][0]
        return int(j[3][5:]), r[4][j][1]                 # 売り場の数・ガスの見込み
    assert legs(None) == legs(10 ** 9) == (15, K.GAS_LIQ + 15 * K.GAS_KIND[K.V2])
    n, g = legs(3_000_000)                               # 300 万 ÷ 余裕 1.35 ＝ 222 万ガスに収まる数
    assert n == 11 and g <= 3_000_000 / K.GAS_SPARE < g + K.GAS_KIND[K.V2]
    assert legs(0) == legs(1_000_000) and legs(0)[1] <= K.GAS_LEAST      # 残高が少なくても、GAS_LEAST で作れる形は試す


def test_prices_are_read_with_the_watch_only_when_someone_is_close(monkeypatch, tmp_path):
    ch, s = shelf(monkeypatch, tmp_path, [row(B, 5_000)], [row(A, 6_000)])
    ch.watch, ch.fell = [USER], {}
    ch.hf[USER] = 1.02
    assert not s.hot()
    ch.hf[USER] = 1.001
    assert s.hot()
    ch.hf[USER] = 0.99                       # 割れたまま時間がたった人のために、読み続けない
    assert not s.hot()
    ch.fell[USER] = time.time()
    assert s.hot()
    s.at = 0.0                               # 段をまだ読んでいない
    assert not s.hot()
    s.begin()
    assert s.read == 0
    s.at = time.time()
    s.begin()
    s.begin()                                # 同じブロックでは 1 回だけ
    for j in s.now[1]:
        j.result(5)
    assert s.read == 1


def test_ticks_are_read_in_the_background(monkeypatch, tmp_path):
    ch, s = shelf(monkeypatch, tmp_path, [row(B, 5_000)], [row(A, 6_000)])
    gate, n = threading.Event(), []

    def slow():
        n.append(1)
        gate.wait(5)
        return 3, 30
    monkeypatch.setattr(s.book, "load", slow)
    s.at = 0.0
    s.tend([USER])
    s.tend([USER])                           # 読んでいる途中：重ねて始めない
    assert s.busy and s.at == 0.0
    gate.set()
    for _ in range(500):
        if not s.busy:
            break
        time.sleep(0.01)
    assert n == [1] and s.at > 0 and s.s["ticks"] == 30
    s.tend([USER])
    assert not s.busy                        # まだ新しい
    s.tried = time.time() - K.LOAD_SEC - 1
    s.tend([])
    assert not s.busy                        # 割れそうな人がいない間は、間を空ける
    monkeypatch.setattr(s.book, "load", lambda: (_ for _ in ()).throw(RuntimeError("だめ")))
    s.tend([USER])
    for _ in range(500):
        if not s.busy:
            break
        time.sleep(0.01)
    assert "だめ" in s.s["load_error"] and s.at > 0


def test_no_table_no_shelf(monkeypatch, tmp_path):
    ch, s = shelf(monkeypatch, tmp_path, [], [])
    assert K.shelf_of(ch.batch, tmp_path) is None
    assert isinstance(K.shelf_of(ch.batch, BOT), K.Shelf)


# ---- 本体（bot.py）の流れ ----
class Fake:
    """まとめた試算（batch.py）の代わり。book：帳面の代わり（rows の答えを決めておく）。"""

    def __init__(self, ch, rows=(), none=(), ok=(), ready=(), deaf=()):
        self.ch, self.ok, self.old, self.deaf, self.calls, self.book, self.s = ch, set(ok), set(ready), set(deaf), [], self, {}
        self.answer = (list(rows), list(none))

    def begin(self):
        self.calls.append("begin")

    def rows(self, users, gas=None):
        self.calls.append(("rows", tuple(users), gas))
        if self.answer is None:
            raise RuntimeError("壊れた帳面")
        return self.answer

    def ready(self, u):
        return (1.0, u, ("d",), ["old"], {"old": (1, 1)}) if u in self.old else None

    def chain(self, rows):
        self.calls.append(("chain", tuple((x[1], x[3][0]) for x in rows)))
        return [(x[1], {"profit_usd": x[0], "how": x[3][0]}) for x in rows if x[1] in self.ok], [], [x[1] for x in rows if x[1] not in {*self.ok, *self.deaf}], [x[1] for x in rows if x[1] in self.deaf]

    def wave(self, users, fire):
        self.calls.append(("wave", tuple(users)))
        fire([(u, True, {"profit_usd": 0.5, "how": "wave"}) for u in users], [])


def wired(monkeypatch, tmp_path, wide=True, **kw):
    b = BOTM
    monkeypatch.setattr(b, "MODE", "dryrun")
    monkeypatch.setattr(b, "HERE", tmp_path)
    ch = b.Chain("polygon", dict(b.CHAINS["polygon"]), {}, {"max_gas_gwei": {"polygon": 3000}}, None, None)
    ch.wide, ch.head_at, got = wide, time.time(), []
    ch.batch = Fake(ch, **kw)
    ch._hands = b.ThreadPoolExecutor(4)
    monkeypatch.setattr(ch, "reread", lambda us: ch.batch.calls.append("reread"))
    monkeypatch.setattr(ch, "gas_free", lambda: 7)
    monkeypatch.setattr(ch, "shares", lambda rows, h: [(u, x, 9 if x else None) for u, x in rows])
    monkeypatch.setattr(ch, "_handle", lambda u, h, best=None, asked=False, share=None, t_detect=None: got.append((u, best and best["how"], share)))
    return ch, got


def many(ch, users):
    ch.busy.update(users)
    ch._many(list(users), 1, "latest")
    end = time.time() + 5
    while ch.busy and time.time() < end:
        time.sleep(0.005)
    assert not ch.busy


def plan_row(u, usd):
    return usd, u, ("d",), ["step"], {"step": (1, 1)}


U = ["0x%040x" % i for i in range(1, 6)]


def test_the_book_decides_first_and_the_rest_go_the_old_way(monkeypatch, tmp_path):
    ch, got = wired(monkeypatch, tmp_path, rows=[plan_row(U[0], 5.0), plan_row(U[1], 3.0)], none=[U[2]], ok=U, ready=[U[3]])
    many(ch, U)
    c = ch.batch.calls
    assert c[:3] == ["begin", "reread", ("rows", tuple(U), 7)]                              # 売り場の値段は、持ち高を読み直す前に読み始める
    assert ("chain", ((U[0], "step"), (U[1], "step"))) in c                                  # 帳面で決めた人は、続けて入れたとして 1 回で確かめる
    assert sorted(got) == sorted([(U[0], "step", 9), (U[1], "step", 9), (U[2], None, None), (U[3], "old", 9), (U[4], "wave", 9)])
    assert sum(1 for x in c if x[0] == "rows") == 1 and ("chain", ((U[3], "old"),)) in c      # 残りの人に、帳面をもう一度使わない
    assert ch.s["errors"] == 0


def test_a_plan_that_fails_the_check_is_searched_again_only_in_time(monkeypatch, tmp_path):
    ch, got = wired(monkeypatch, tmp_path, rows=[plan_row(U[0], 5.0), plan_row(U[1], 3.0)], ok=[U[0]])
    many(ch, U[:2])
    assert got == [(U[0], "step", 9), (U[1], "wave", 9)]
    ch, got = wired(monkeypatch, tmp_path, rows=[plan_row(U[0], 5.0), plan_row(U[1], 3.0)], ok=[U[0]])
    ch.head_at = time.time() - 5                                                            # 次のブロックに間に合わない：探し直さず、新しいブロックで入り直す
    many(ch, U[:2])
    assert got == [(U[0], "step", 9), (U[1], None, None)] and not any(x[0] == "wave" for x in ch.batch.calls)


def test_a_person_whose_question_got_no_answer_is_not_counted_as_hopeless(monkeypatch, tmp_path):
    """続けて入れた確かめを聞けなかった（急がない列が混んでいた）だけの人：間に合う間は道と額を探す段へ。間に合わなければ何もせず次のブロックで試す（「取れる形が無い」と数えて待ちを倍にしない）。"""
    ch, got = wired(monkeypatch, tmp_path, rows=[plan_row(U[0], 5.0), plan_row(U[1], 3.0)], ok=[U[0]], deaf=[U[1]])
    many(ch, U[:2])
    assert got == [(U[0], "step", 9), (U[1], "wave", 9)]
    ch, got = wired(monkeypatch, tmp_path, rows=[plan_row(U[0], 5.0), plan_row(U[1], 3.0)], ok=[U[0]], deaf=[U[1]])
    ch.head_at = time.time() - 5
    many(ch, U[:2])
    assert got == [(U[0], "step", 9)] and not ch.busy


@pytest.mark.parametrize("how", ["前の契約", "帳面が無い", "帳面が壊れた", "決められない"])
def test_without_the_book_nothing_changes(monkeypatch, tmp_path, how):
    ch, got = wired(monkeypatch, tmp_path, wide=how != "前の契約", ok=U, ready=[U[0]])
    if how == "帳面が無い":
        ch.batch.book = None
    if how == "帳面が壊れた":
        ch.batch.answer = None
    many(ch, U[:2])
    assert sorted(got) == [(U[0], "old", 9), (U[1], "wave", 9)] and ch.s["errors"] == (how == "帳面が壊れた")
    assert ("rows" in str(ch.batch.calls)) is (how in ("帳面が壊れた", "決められない"))


def test_the_book_is_used_only_with_the_wide_contract(monkeypatch):
    b = BOTM
    monkeypatch.setattr(b, "MODE", "send")
    for art, want in (("ART_WIDE", (True, True, True, True)), ("ART_GAS", (True, True, True, False)), ("ART_DODO", (True, True, False, False)), ("ART_SPLIT", (True, False, False, False))):
        monkeypatch.setattr(b, "rpc", lambda *a, **k: getattr(b, art)["deployedBytecode"])
        ch = b.Chain("polygon", dict(b.CHAINS["polygon"]), {}, {}, None, None)
        ch.contract, ch.batch = P[9], type("B", (), {"book": "帳面"})()
        assert ch.shelf() is None                      # 契約を確かめるまでは使わない
        ch.check_contract()
        assert (ch.split, ch.dodo, ch.fills, ch.wide) == want and ch.shelf() == ("帳面" if want[3] else None)
        assert ch.s["contract_wide"] is want[3] and ch.s["contract_outdated"] is not want[3] and "contract_check_error" not in ch.s


def test_gas_that_the_balance_can_pay(monkeypatch, tmp_path):
    b = BOTM
    ch = b.Chain("polygon", dict(b.CHAINS["polygon"]), {}, {}, None, None)
    monkeypatch.setattr(b, "_OUT", {})
    val = {"blk": {"baseFeePerGas": hex(80 * 10 ** 9)}, "tip": 30 * 10 ** 9}
    monkeypatch.setattr(ch, "answer", lambda q, k, t: val[k])
    monkeypatch.setattr(ch, "mid", lambda: 50 * 10 ** 9)
    monkeypatch.setattr(ch, "balance", lambda q: 10 * 10 ** 18)
    b.outbox("polygon").wei = 2 * 10 ** 18
    assert ch.gas_free() == 8 * 10 ** 18 * 100 // (140 * 10 ** 9 * 107)      # 基本料金 80 × 9/8 ＋ チップ 50（自分の見立てが高ければそちら）。結果待ちの分は引く
    monkeypatch.setattr(ch, "balance", lambda q: None)
    assert ch.gas_free() is None
    monkeypatch.setattr(ch, "answer", lambda q, k, t: 1 / 0)
    assert ch.gas_free() is None


def test_gas_ceilings():
    assert [BT.gas_max(x) for x in ("direct:500", "dodo", "split:3", "step:12")] == [3_000_000, 3_000_000, 6_000_000, BT.GAS_STEP]
    assert K.MAX_GAS * 1.3 + 100_000 <= BT.GAS_STEP < 2 ** 24      # 見込みの上限いっぱいでも、枠（使う数の 1.3 倍）が上限で切られない。1 本の取引のガスの決まり（1,677 万）も超えない
