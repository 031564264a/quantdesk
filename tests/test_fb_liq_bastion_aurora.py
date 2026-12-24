"""bots/fb_liq_bastion_aurora のテスト（ネットワークなし）。中継のかわりに、Multicall3・Bastion・Trisolaris のまねを python で置く。"""
import importlib.util
from pathlib import Path

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
NAME = "fb_liq_bastion_aurora"
E18 = 10 ** 18
BIG = "0xf7fcdb7663519e40a4d0dd2eb60870d4daf96f8e"      # 担保 WBTC・借金 USDT
SAME = "0xd68f38033011175619a81c18147e1d6e130c74c5"     # 担保も借金も USDC
NEW = "0x00000000000000000000000000000000000000aa"
LIQR = "0x00000000000000000000000000000000000000bb"


@pytest.fixture
def u():
    spec = importlib.util.spec_from_file_location(NAME + "_unit", ROOT / "bots" / NAME / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class Chain:
    """まねのチェーン。値段は「保存された値」と「更新後の値」を別に持ち、同じ aggregate3 の中で更新が先に呼ばれた市場だけ更新後の値を返す。"""

    def __init__(self, u):
        self.u = u
        self.head = 100_000_000
        self.gas_price = 70_000_000        # 0.07 gwei
        self.stored = {"ETH": 1300.0, "NEAR": 2.2, "USDC": 1.0, "USDT": 1.0, "WBTC": 48_000.0}
        self.fresh = dict(self.stored)
        self.exch = {m[1]: 2 * 10 ** (8 + m[3]) for m in u.MARKETS}                 # cToken 1 枚（8 桁）＝中身 0.02 枚
        self.pos = {}                                                                # {借り手: {名前: (担保の中身の枚数, 借金の枚数)}}
        self.cf = 0.75
        self.depth = {"WBTC": 2.0, "USDC": 1e9, "ETH": 1e9, "NEAR": 1e9, "USDT": 1e9}   # 売り場の深さ（枚）。小さいほど値がずれる
        self.logs = []
        self.log_limit = None
        self.router_ok = True
        self.update_ok = True
        self.calls = []

    def sym(self, ctoken):
        return next(m for m in self.u.MARKETS if m[0] == ctoken)

    def mant(self, name, updated):
        dec = next(m[3] for m in self.u.MARKETS if m[1] == name)
        return int((self.fresh if updated else self.stored)[name] * 10 ** (36 - dec))

    def liquidity(self, who, updated):
        px = self.fresh if updated else self.stored
        coll = sum(c * px[n] * self.cf for n, (c, _) in self.pos.get(who, {}).items())
        debt = sum(d * px[n] for n, (_, d) in self.pos.get(who, {}).items())
        return (0, int(max(coll - debt, 0) * E18), int(max(debt - coll, 0) * E18))

    def sub(self, target, data, updated):
        sel, arg = "0x" + data[:4].hex(), data[4:]
        u = self.u
        if target == u.ORACLE and sel == u.S_UPDATE:
            if not self.update_ok:
                return False, b""
            updated.add("0x" + arg[12:32].hex())
            return True, encode(["uint256"], [1])
        if target == u.ORACLE and sel == u.S_PRICE:
            c = "0x" + arg[12:32].hex()
            return True, encode(["uint256"], [self.mant(self.sym(c)[1], c in updated)])
        if sel == u.S_BORROWS:
            n, dec = self.sym(target)[1], self.sym(target)[3]
            return True, encode(["uint256"], [int(sum(p.get(n, (0, 0))[1] for p in self.pos.values()) * 10 ** dec)])
        if target == u.COMPTROLLER and sel == u.S_LIQUIDITY:
            return True, encode(["uint256"] * 3, list(self.liquidity("0x" + arg[12:32].hex(), len(updated) == 5)))
        if sel == u.S_SNAPSHOT:
            _, n, _, dec = self.sym(target)
            c, d = self.pos.get("0x" + arg[12:32].hex(), {}).get(n, (0, 0))
            under = int(c * 10 ** dec)
            return True, encode(["uint256"] * 4, [0, under * E18 // self.exch[n], int(d * 10 ** dec), self.exch[n]])
        if target == u.ROUTER and sel == u.S_AMOUNTS_OUT:
            amt, path = decode(["uint256", "address[]"], arg)
            if not self.router_ok or len(path) != 3 or path[1].lower() != u.WNEAR:      # まね：wNEAR を通る道だけがある
                return False, b""
            src = next(m for m in u.MARKETS if m[2] == path[0].lower())
            dst = next(m for m in u.MARKETS if m[2] == path[-1].lower())
            x = amt / 10 ** src[3]
            out = x * self.fresh[src[1]] / self.fresh[dst[1]] * 0.994 * self.depth[src[1]] / (self.depth[src[1]] + x)
            return True, encode(["uint256[]"], [[amt, 1, int(out * 10 ** dst[3])]])
        return False, b""

    def rpc(self, method, params, timeout=20):
        self.calls.append(method)
        u = self.u
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(self.gas_price)
        if method == "eth_getLogs":
            f = params[0]
            lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            assert f["address"] == u.CTOKENS and f["topics"] == [[u.T_BORROW, u.T_LIQ]]
            if self.log_limit and hi - lo + 1 > self.log_limit:
                raise u.RpcError("block range too large")
            return [lg for lg in self.logs if lo <= int(lg["blockNumber"], 16) <= hi]
        if method == "eth_call":
            tx = params[0]
            assert tx["to"] == u.MULTICALL3 and tx["data"].startswith(u.S_AGG3) and "gas" in tx and "value" not in tx
            calls = decode(["(address,bool,bytes)[]"], bytes.fromhex(tx["data"][10:]))[0]
            updated, out = set(), []
            for target, allow, data in calls:
                assert allow
                out.append(self.sub(target.lower(), data, updated))
            return "0x" + encode(["(bool,bytes)[]"], [out]).hex()
        raise AssertionError(method)

    def borrow_log(self, block, who, ctoken=None):
        self.logs.append({"address": ctoken or self.u.CTOKENS[3], "topics": [self.u.T_BORROW], "blockNumber": hex(block), "transactionHash": "0x" + "11" * 32,
                          "data": "0x" + encode(["address", "uint256", "uint256", "uint256"], [who, 1, 1, 1]).hex()})

    def liq_log(self, block, who, liquidator=LIQR):
        self.logs.append({"address": self.u.CTOKENS[3], "topics": [self.u.T_LIQ], "blockNumber": hex(block), "transactionHash": "0x" + "22" * 32,
                          "data": "0x" + encode(["address", "address", "uint256", "address", "uint256"], [liquidator, who, 1, self.u.CTOKENS[4], 1]).hex()})


@pytest.fixture
def ch(u, monkeypatch):
    c = Chain(u)
    c.pos[BIG] = {"WBTC": (0.16, 0), "USDT": (0, 4866.0)}          # 担保 7,680 ドル × 0.75 ＝ 5,760 ＞ 借金 4,866
    c.pos[SAME] = {"USDC": (668.0, 54.5)}
    monkeypatch.setattr(u, "rpc", c.rpc)
    monkeypatch.setattr(u.time, "sleep", lambda s: None)
    return c


def test_healthy_reads_all_and_reports_nearest(u, ch):
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["opportunities"] == 0 and r["fail_kind"] == {"no_opportunity": 1}
    assert r["borrowers"] == len(u.SEED) and r["with_debt"] == 2 and r["unhealthy_accounts"] == 0
    assert r["nearest"][0]["user"] == BIG and r["nearest"][0]["hf"] == pytest.approx(5760 / 4866, abs=1e-3)
    assert r["debt_total_usd"] == pytest.approx(4920.5) and r["covered_pct"] == 100.0
    assert r["price_gap_pct"]["WBTC"] == 0.0 and r["est_kind"] == "quote"
    assert st["scan"]["fwd"] == ch.head and st["scan"]["back"] == ch.head - u.BACK_CALLS * u.BACK_CHUNK


def test_hidden_open_only_after_update(u, ch):
    """保存された値段では健全、更新すると割れている人を見つけ、返す額は売り場の深さで選ぶ。"""
    ch.fresh["WBTC"] = 40_000.0                                    # 更新後：担保 6,400 × 0.75 ＝ 4,800 ＜ 4,866
    ch.depth["WBTC"] = 0.3                                         # 浅い売り場
    st = {}
    r = u.step(st)
    assert r["unhealthy_accounts"] == 1 and r["hidden_open"] == 1 and r["opportunities"] == 1
    assert r["price_gap_pct"]["WBTC"] == pytest.approx(-16.67, abs=0.01)
    p = r["candidates"][0]
    assert p["user"] == BIG and p["debt"] == "USDT" and p["coll"] == "WBTC" and p["via"] == "NEAR"
    assert p["shortfall_usd"] == pytest.approx(66.0, abs=0.01)
    # 上限（借金の半分 2,433 USDT）まで返すと、深さ 0.3 枚の売り場では値がずれて赤字。小さく返すほうが残る
    assert p["repay"] < int(4866e6 * 0.5) and p["net_usd"] > 0
    full = 2433.0
    seize = full * 1.1 / 40_000
    out_full = seize * 40_000 * 0.994 * 0.3 / (0.3 + seize)
    assert out_full - full < 0 < p["net_usd"]
    # 見積もりの中身：受け取り − 返す額 − ガス代（売る道の最後のプールから借りるので、別の借り賃は無い）
    gas_usd = 70_000_000 * u.GAS_UNITS / 1e18 * 1300.0
    assert p["net_usd"] == pytest.approx((p["got"] - p["repay"]) / 1e6 - gas_usd, abs=1e-3)
    assert p["seize"] == int(p["repay"] * 1.1 * ch.mant("USDT", True) / ch.mant("WBTC", True))
    assert r["positive"] == 1 and r["est_net_usd"] == pytest.approx(p["net_usd"]) and "positive_verified" not in r
    assert st["open"][BIG]["since_block"] == ch.head


def test_stored_view_alone_would_miss_it(u, ch):
    ch.fresh["WBTC"] = 40_000.0
    _, _, _, acc0 = u.read_accounts([BIG], False)
    _, _, _, acc1 = u.read_accounts([BIG], True)
    assert acc0[BIG][1] == 0 and acc0[BIG][0] > 0
    assert acc1[BIG][1] == pytest.approx(66.0) and acc1[BIG][0] == 0


def test_same_token_needs_no_swap_and_seize_is_capped(u, ch):
    ch.pos[SAME] = {"USDC": (55.0, 54.5)}                          # 55 × 0.75 ＜ 54.5 ＝ 割れている。担保は 55 枚しか無い
    r = u.step({})
    p = next(c for c in r["candidates"] if c["user"] == SAME)
    assert p["via"] == "same" and p["got"] == p["seize"] and p["seize"] <= int(55e6)
    assert p["repay"] == int(54.5e6 * 0.5) and p["net_usd"] == pytest.approx(27.25 * 1.1 - 27.25 * 1.003 - 0.1092, abs=0.01)
    ch.pos[SAME] = {"USDC": (20.0, 54.5)}                          # 担保が返す額より少ない → 返す額を担保に合わせる
    p = next(c for c in u.step({})["candidates"] if c["user"] == SAME)
    assert p["seize"] == int(20e6) and p["repay"] == int(20e6 / 1.1)


def test_dust_is_skipped_and_no_route_is_counted(u, ch):
    ch.pos[NEW] = {"USDC": (1.0, 2.0)}                             # 借金 2 ドル
    ch.fresh["WBTC"] = 40_000.0
    ch.router_ok = False
    st = {"b": {NEW: {}}}
    r = u.step(st)
    assert r["fail_kind"].get("dust_skipped") == 1 and r["fail_kind"].get("no_route") == 1
    assert r["opportunities"] == 0 and r["positive"] == 0 and r["candidates"][0]["why"] == "quote_fail"
    assert BIG not in st["open"]


def test_race_won_lost_unknown(u, ch, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(u.time, "time", lambda: now[0])
    ch.fresh["WBTC"] = 40_000.0
    st = {}
    assert u.step(st)["positive"] == 1
    # 3 ブロック後に別の人が清算した：先にプラスを出していた → won_race。見ていただけの人 → lost_race。見ていなかった人 → unknown
    ch.head += 3
    ch.liq_log(ch.head, BIG)
    ch.liq_log(ch.head, SAME)
    ch.liq_log(ch.head, NEW)
    now[0] += 30
    r = u.step(st)
    assert r["third_party_liqs"] == 3 and r["race"] == {"won_race": 1, "lost_race": 1, "unknown": 1}
    ex = r["won_examples"][0]
    assert ex["borrower"] == BIG and ex["open_since_block"] == ch.head - 3 and ex["open_sec"] == 30 and ex["best_net_usd"] > 0
    assert r["top_liquidators"] == [(LIQR, 3)] and NEW in st["b"]
    ch.logs.clear()
    now[0] += 30
    r = u.step(st)
    assert r["race"] == {"won_race": 0, "lost_race": 0, "unknown": 0} and r["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 1}


def test_old_logs_do_not_count_as_race(u, ch):
    ch.liq_log(ch.head - 5_000, BIG)                               # 後ろへの読みで見つかる古い清算
    ch.borrow_log(ch.head - 9_000, NEW)
    st = {}
    r = u.step(st)
    assert r["third_party_liqs"] == 0 and r["race_cum"] == {"won_race": 0, "lost_race": 0, "unknown": 0}
    assert NEW in st["b"] and r["borrowers"] == len(u.SEED) + 1


def test_scan_shrinks_chunk_and_fills_gap(u, ch):
    st = {}
    u.step(st)
    back = st["scan"]["back"]
    ch.log_limit = 3_000
    r = u.step(st)
    assert r["fail_kind"].get("rpc_range") == 1 and r["errors"] == 1 and st["scan"]["chunk"] == u.BACK_CHUNK // 2 and st["scan"]["back"] == back
    r = u.step(st)
    assert r["errors"] == 0 and st["scan"]["back"] == back - u.BACK_CALLS * (u.BACK_CHUNK // 2)
    # 長く止まっていた：新しい 3,000 ブロックだけ先に読み、間は「空白」に積んで後ろへの読みが埋める
    ch.log_limit = None
    old_fwd = st["scan"]["fwd"]
    ch.head += 6_000
    ch.borrow_log(old_fwd + 100, NEW)
    back = st["scan"]["back"]
    u.step(st)
    # 後ろへの読み 3 回のうち 2 回（2,000 ＋ 1,000 ブロック）が空白を埋め、残りの 1 回がいつもの続きを読む
    assert st["scan"]["fwd"] == ch.head and st["scan"]["back"] == back - st["scan"]["chunk"]
    assert st["scan"]["gaps"] == [] and NEW in st["b"]
    # 新しい分の読みが断られ続けても、空白は 1 回しか積まれない
    ch.head += 9_000
    ch.log_limit = 1
    u.step(st)
    u.step(st)
    assert len(st["scan"]["gaps"]) == 1


def test_scan_stops_at_floor(u, ch):
    st = {"scan": {"fwd": ch.head, "back": u.BACK_FLOOR + 9_000, "chunk": u.BACK_CHUNK}}
    u.step(st)
    assert st["scan"]["back"] == u.BACK_FLOOR
    n = ch.calls.count("eth_getLogs")
    u.step(st)
    assert st["scan"]["back"] == u.BACK_FLOOR and ch.calls.count("eth_getLogs") == n      # 下まで読んだら、後ろへは読まない（新しい分は head が同じなので 0 回）


def test_update_failure_and_rpc_error_are_visible(u, ch, monkeypatch):
    ch.update_ok = False
    r = u.step({})
    assert r["update_fail"] == 5 and r["errors"] == 0

    def boom(method, params, timeout=20):
        raise u.RpcError("connection refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and "last_error" in r


def test_rotation_reads_hot_first(u, ch):
    st = {"b": {f"0x{i:040x}": {"t": 1.0, "debt": 0.0, "hf": 9.0} for i in range(1, 101)}}
    r = u.step(st)
    assert r["read_now"] == len(u.SEED) + u.ROTATE                 # まだ読んでいない 10 人 ＋ 小口を 20 人ずつ
    assert r["borrowers"] == 110
    # 借金のある人が 60 人を超えても、近い順の 60 人に入らなかった人は古い順に読み直す
    st = {"b": {f"0x{i:040x}": {"t": float(i), "debt": 50.0, "hf": 1.0 + i / 1000} for i in range(1, 91)}}
    for a in u.SEED:
        st["b"][a] = {"t": 500.0, "debt": 0.0, "hf": 9.0}
    u.step(st)
    read = {a for a, v in st["b"].items() if v["t"] > 600}
    assert len(read) == u.MAX_READ + u.ROTATE and f"0x{61:040x}" in read and f"0x{80:040x}" in read and f"0x{81:040x}" not in read


def test_helpers_and_rules(u):
    assert u.price_usd(430750120910000000000000000000000, 8) == pytest.approx(43075.012091)
    assert u.price_usd(2166572000000, 24) == pytest.approx(2.166572)
    assert u.paths(u.WNEAR, u.MARKETS[3][2])[0] == [u.WNEAR, u.MARKETS[3][2]] and all(u.WNEAR not in p[1:-1] for p in u.paths(u.WNEAR, u.MARKETS[3][2]))
    assert u.INTERVAL_SEC >= 30 and u.ENABLED is True and u.RELAY == "http://127.0.0.1:8545/paper/aurora"
    src = (ROOT / "bots" / NAME / "unit.py").read_text(encoding="utf-8")
    for w in ("private" + "_key", "sec" + "ret", "mnemo" + "nic", "8545/li" + "ve", "eth_send"):
        assert w not in src.lower()
    assert "import quantdesk" not in src and "from bots" not in src
    assert not (ROOT / "bots" / NAME / "live").exists()            # 閉じ込めの確認が通らないチェーンなので、本番用のファイルは付けない
    man = (ROOT / "bots" / NAME / "manifest.yaml").read_text(encoding="utf-8")
    assert "0xf88bcd4151941293adb60a8f6508ace31af6d3237f4202d94ed10e1a0fc7d510" in man and "0xf88bcd4151941293adb60a8f6508ace31af6d3237f4202d94ed10e1a0fc7d510" in src
