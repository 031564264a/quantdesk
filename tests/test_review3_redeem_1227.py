"""12-27 外部レビューの指摘の直し（組 redeem：償還・発行・保有・計測の 13 単位）。ネットワークなし。"""
import importlib.util
import json
import math
import time
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
E18 = 10 ** 18


def load(name):
    spec = importlib.util.spec_from_file_location(name + "_review3r", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def w32(*v):
    return b"".join((int(x) % 2 ** 256).to_bytes(32, "big") for x in v)


# ---- fb_arb_moc_rsk

def moc_state(u, doc_usd):
    """BTC 48,000 ドルの市場。usdt0 の道の DOC の値段だけ doc_usd ドル。"""
    q = lambda p: int(math.sqrt(p) * 2 ** 96)  # noqa: E731
    sq = [x for r in u.ROUTES.values() for x in ((q(48000e-12), q(1e12)) if r[2] == u.USDT0 else (q(1000), q(48)))]
    return {"price": 48000 * E18, "doc": 0, "sq": [sq[0], q(1e12 / doc_usd), *sq[2:]]}


def moc_run(monkeypatch, second_doc_usd, profit):
    """ブロック 100 で DOC が 1.05 ドル（作って売る側が黒字）、101 で second_doc_usd ドル。profit(向き, 道, 量, ブロック) が契約の答え（wei）。"""
    u, head = load("fb_arb_moc_rsk"), [100]
    monkeypatch.setattr(u, "BACK_N", 0)
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=0: hex(head[0] if m == "eth_blockNumber" else 10 ** 7))
    monkeypatch.setattr(u, "read_block", lambda b: moc_state(u, 1.05 if b == 100 else second_doc_usd))

    def probe(tries, b):
        got = [profit(r, n, x, b) for r, n, x in tries]
        return [(max(p, 0), 400_000, "ok" if p > 0 else "sim_negative") for p in got]
    monkeypatch.setattr(u, "probe", probe)
    st = {}
    assert u.step(st)["race_cum"] == {"won_race": 0, "lost_race": 0, "unknown": 0} and st["ep"]["seen"] == 100
    head[0] = 101
    r = u.step(st)
    assert r["errors"] == 0, r
    json.dumps(st)
    return u, st, r


def test_moc_reversed_direction_is_not_a_win(monkeypatch):
    """発行だけ黒字のブロックの次に、償還だけ黒字：前のブロックで出した注文（発行）は取れていないので勝ちではない。"""
    _, st, r = moc_run(monkeypatch, 0.95, lambda redeem, n, x, b: x // 25 if n == "usdt0" and redeem == (b == 101) else 0)
    assert r["race_cum"] == {"won_race": 0, "lost_race": 1, "unknown": 0} and r["positive"] == 0 and r["est_net_usd"] == 0
    assert r["latest"]["way"] == "redeem-usdt0" and st["ep"]["open"] == 100          # 機会は続いている


def test_moc_win_is_measured_with_the_first_order(monkeypatch):
    """同じ向きが残っていても、勝ちの額は前のブロックで選んだ量のまま通した額（その時の最適の量ではない）。"""
    def profit(redeem, n, x, b):                       # 100 では大きい量ほど良い。101 では小さい量だけが大きく黒字
        if n != "usdt0" or redeem:
            return 0
        return x // 25 if b == 100 else E18 // 1000 if x >= E18 // 10 else E18 // 100
    u, _, r = moc_run(monkeypatch, 1.05, profit)
    assert r["race_cum"]["won_race"] == 1 and r["positive"] == 1
    assert r["est_net_usd"] == pytest.approx(48.0, abs=0.5) and r["latest"]["net_usd"] == pytest.approx(480.0, abs=0.5)     # 差は、ガス代の分


def test_moc_back_sum_keeps_dropped_windows(monkeypatch):
    """過去の窓が 401 個になって 1 つ落としても、数と合計の額は 401 個分のまま。"""
    u = load("fb_arb_moc_rsk")
    monkeypatch.setattr(u, "BACK_N", 1)
    monkeypatch.setattr(u, "read_block", lambda b: moc_state(u, 1.05))
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=0: hex(10 ** 7))
    monkeypatch.setattr(u, "evaluate", lambda b, s, g, r: {"way": (False, "usdt0"), "net": E18 // 48000 * 7})          # 7 ドル
    wins = [{"first": 10 ** 6 + 100 * i, "last": 10 ** 6 + 100 * i, "n": 1, "usd": 2.5, "way": "mint-usdt0"} for i in range(400)]
    st = {"back": {"routes": len(u.ROUTES), "next": 5000, "floor": 10, "read": 0, "wins": wins, "win_blocks": 400}}
    u.look_back(st, {"fail_kind": {}}, 9000)
    b = u.back_report(st["back"])
    assert b["observed_windows"] == 401 and b["observed_dropped"] == 1 and len(st["back"]["wins"]) == 400
    assert b["observed_sum_usd"] == pytest.approx(400 * 2.5 + 7, abs=0.01)


# ---- fb_follow_measure_bsc

def follow_rpc(u, liqs, bad, head=103):
    """liqs = [(取引, ブロックの hash, 番号)]。bad にある名前の読み取りは時間切れ（"logs" は清算のログ）。"""
    def rpc(m, p, timeout=15):
        if m == "qd_pendingTx":
            return {"seq": 1, "now": 0, "txs": []}
        if m == "eth_blockNumber":
            return hex(head)
        if m == "qd_seenAt":
            return {h: 1.0 for h in p[0]}
        name = p[0].get("blockHash", "logs")
        if name in bad:
            raise requests.exceptions.ReadTimeout("Read timed out.")
        if name != "logs":
            return [{"transactionIndex": "0x1", "transactionHash": "0xu" + name}]
        rpc.ranges.append((int(p[0]["fromBlock"], 16), int(p[0]["toBlock"], 16)))
        return [{"transactionHash": t, "blockHash": b, "transactionIndex": hex(i), "blockNumber": "0x5f", "address": u.POOLS[0]} for t, b, i in liqs]
    rpc.ranges = []
    return rpc


def test_follow_failed_read_is_counted_later_and_once(monkeypatch):
    """90～100 の 2 件のうち 2 件目の照会が時間切れ：次の回に同じ区間を読み直し、2 件目だけを数える。"""
    u, bad = load("fb_follow_measure_bsc"), {"0xb2"}
    f = follow_rpc(u, [("0xl1", "0xb1", 2), ("0xl2", "0xb2", 2)], bad)
    monkeypatch.setattr(u, "rpc", f)
    st = {"next": 90}
    r = u.step(st)
    assert r["errors"] == 1 and r["cum"]["liqs"] == 1 and st["next"] == 90
    bad.clear()
    json.dumps(st)
    r = u.step(st)
    assert r["errors"] == 0 and r["cum"]["liqs"] == 2 and r["cum"]["winner_public"] == 2 and [x["tx"] for x in r["recent"]] == ["0xl1", "0xl2"]
    assert st["next"] == 101 and st["done"] == [] and f.ranges == [(90, 100), (90, 100)]


def test_follow_skipped_blocks_are_counted_once(monkeypatch):
    """間が空いて飛ばした後、ログの読み取りが失敗しても、飛ばした数を次の回に足し直さない。"""
    u, bad = load("fb_follow_measure_bsc"), {"logs"}
    monkeypatch.setattr(u, "rpc", follow_rpc(u, [], bad, head=2003))
    st = {"next": 1000}
    u.step(st)
    bad.clear()
    r = u.step(st)
    assert r["errors"] == 0 and r["cum"]["skipped_blocks"] == 2000 - u.SPAN_MAX + 1 - 1000 and st["next"] == 2001


# ---- fb_mint_steth_pls

def test_mint_day_rate_counts_blocks_without_room(monkeypatch):
    """発行の枠があるブロックと無いブロックが半々なら、1 日あたりの見込みは、いつも枠があるときの半分。"""
    u = load("fb_mint_steth_pls")
    row = lambda b, logs: {"b": b, "base": 5 * 10 ** 14, "txs": 9, "mints": []}  # noqa: E731
    monkeypatch.setattr(u, "read_block", row)
    monkeypatch.setattr(u, "pls_usd", lambda: 5e-6)
    monkeypatch.setattr(u, "simulate", lambda b: 0 if b % 2 else 5446 * E18)
    head = [1000]
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=12: hex(head[0]) if m == "eth_blockNumber" else [])
    st = {"checked": True, "fwd": 991}
    r = u.step(st)                                          # 992～999：枠があるのは 4 ブロック、無いのは 4 ブロック
    per_block = u.net_pls(row(0, None), 10, 5446.0)
    assert r["errors"] == 0 and r["fail_kind"] == {"sim_negative": 4} and r["observed_blocks"] == 4 and r["race_cum"] == {"won_race": 4}
    m = r["model"]["10"]
    assert m["wins"] == 4 and m["net_pls"] == pytest.approx(4 * per_block, abs=2)
    assert m["usd_day"] == pytest.approx(per_block / 2 * u.DAY_BLOCKS * 5e-6, abs=0.02)
    json.dumps(st)


# ---- fb_morpho_hold_arb・fb_morpho_hold_base

HOLD = ["fb_morpho_hold_arb", "fb_morpho_hold_base"]
COLL, ORACLE, MARKET, BORROWER = "0x" + "c0" * 20, "0x" + "0a" * 20, "0x" + "ab" * 32, "0x" + "b0" * 20


class Hold:
    """Morpho の市場 1 つ・借り手 1 人（借入 90 ドル、元手 10 ドルまでの差額 0.44 ドル）。quotes = {(入れる, 受け取る): 量 → (受け取る量, ガス)}。"""
    LLTV, PRICE = 86 * 10 ** 16, 2000 * 10 ** 24

    def __init__(self, monkeypatch, name, quotes, coll=COLL):
        self.u = u = load(name)
        self.loan, self.coll, self.weth = u.USDC.lower(), coll.lower(), u.WNATIVE.lower()
        self.quotes, self.head, self.t = quotes, 50_000, 1_000_000.0
        self.price_ok, self.healthy, self.quote_error, self.fund_error, self.gas_price = True, False, None, None, 10 ** 7
        monkeypatch.setattr(u, "rpc", self.rpc)
        monkeypatch.setattr(u, "call", self.call)
        monkeypatch.setattr(u, "multicall", lambda calls: [self.one(*c) for c in calls])
        monkeypatch.setattr(u, "native_price", lambda st, now: 3000.0)
        monkeypatch.setattr(u, "refresh_watch", self.watch)
        monkeypatch.setattr(u, "scan", lambda st, head, res: [])
        monkeypatch.setattr(u.time, "time", lambda: self.t)

    def watch(self, state):
        state["watch"] = {BORROWER + ":" + MARKET: {"market": MARKET, "user": BORROWER, "ldec": 6, "lpx": 1.0}}
        return state["watch"]

    def rpc(self, method, params, timeout=20):
        return hex({"eth_blockNumber": self.head, "eth_gasPrice": self.gas_price, "eth_estimateGas": 200_000}[method])

    def one(self, to, data):
        u, s = self.u, data[:4]
        if s == u.S_PARAMS:
            return True, encode(["address"] * 4 + ["uint256"], [self.loan, self.coll, ORACLE, "0x" + "01" * 20, self.LLTV])
        if s == u.S_MKT:
            return True, w32(0, 0, 10 ** 12, 10 ** 18, 0, 0)
        if s == u.S_POS:
            return True, w32(0, 90 * 10 ** 12, (1000 if self.healthy else 100) * 10 ** 42 // self.PRICE)          # 担保 1,000 ドル分か 100 ドル分
        assert s == u.S_PRICE
        return (True, w32(self.PRICE)) if self.price_ok else (False, b"")

    def call(self, to, data, frm=None, override=None):
        u = self.u
        if to == u.QUOTER_V2:
            tin, tout, amount, fee, _ = decode(["(address,address,uint256,uint24,uint160)"], data[4:])[0]
            if self.quote_error:
                raise self.quote_error
            f = self.quotes.get((tin.lower(), tout.lower()))
            if f is None or fee != 500:
                raise u.RpcError({"code": 3, "message": "execution reverted"})
            out, gas = f(amount)
            return w32(out, 0, 0, gas)
        if data[:4] in (u.S_BALANCE, u.S_ALLOWANCE):
            if self.fund_error:
                raise self.fund_error
            return w32(u.BIG)
        assert data[:4] == u.S_LIQUIDATE
        seized, shares = decode(["(address,address,address,address,uint256)", "address", "uint256", "uint256", "bytes"], data[4:])[2:4]
        lif = u.lif_of(self.LLTV)
        if seized:
            return w32(seized, int(seized * self.PRICE // 10 ** 36 / lif))
        return w32(int(90 * 10 ** 6 * lif * 10 ** 36 / self.PRICE), 90 * 10 ** 6)

    def step(self, st, after=60):
        self.t, self.head = self.t + after, self.head + 30
        return self.u.step(st)


def usdc_for(coin, pct=100, gas=60_000):
    """担保 1 枚 ＝ 2,000 USDC（オラクルと同じ値）の pct％で売れる。"""
    return lambda a: (a * 2000 * pct // 100 // 10 ** 12, gas)


@pytest.mark.parametrize("name", HOLD)
def test_hold_weth_route_is_counted_after_the_swap_back(monkeypatch, name):
    """担保が WETH にしか売れないとき：WETH の額面ではなく、借入の資産に替え終わった量で数える。"""
    weth = load(name).WNATIVE.lower()
    to_weth = {(COLL, weth): lambda a: (a * 2 // 3, 60_000)}                            # 1 枚 ＝ 2/3 WETH ＝ 2,000 ドル（額面どおり）
    r = Hold(monkeypatch, name, to_weth).step({})                                       # WETH → USDC の道が無い
    assert r["errors"] == 0 and r["fail_kind"] == {"not_sellable": 1} and r["est_net_usd"] == 0 and r["positive"] == 0
    back = lambda pct: {**to_weth, (weth, load(name).USDC.lower()): lambda a: (a * 3000 * pct // 100 // 10 ** 12, 70_000)}  # noqa: E731
    r = Hold(monkeypatch, name, back(94)).step({})                                      # 替えると 6% 減る：差額 4.4% より大きい
    assert r["fail_kind"] == {"sell_short": 1} and r["est_net_usd"] == 0
    r = Hold(monkeypatch, name, back(100)).step({})
    c, u = r["candidates"][0], load(name)
    assert r["positive"] == 1 and c["sell_gas_usd"] == pytest.approx((60_000 + 70_000 + u.V3_OVERHEAD_GAS) * 1e-11 * 3000, abs=1e-6)
    assert r["est_net_usd"] == pytest.approx(10 * (u.lif_of(Hold.LLTV) - 1) - 0.006 - c["sell_gas_usd"] - u.L1_FEE_USD, abs=2e-4)


@pytest.mark.parametrize("name", HOLD)
def test_hold_weth_collateral_must_be_sold(monkeypatch, name):
    """担保が WETH のとき：借入の資産に売る道が無ければ、持ったままの額面では数えない。"""
    weth = load(name).WNATIVE.lower()
    monkeypatch.setattr(Hold, "PRICE", 3000 * 10 ** 24)
    r = Hold(monkeypatch, name, {}, coll=weth).step({})
    assert r["opportunities"] == 1 and r["fail_kind"] == {"not_sellable": 1} and r["positive"] == 0


@pytest.mark.parametrize("name", HOLD)
def test_hold_sale_gas_can_flip_the_result(monkeypatch, name):
    """清算のガスの後では小さい黒字でも、v3 で売るガスを引くと赤字なら数えない。base はそのとき v4 の見積もりも比べる。"""
    usdc = load(name).USDC.lower()
    h = Hold(monkeypatch, name, {(COLL, usdc): usdc_for(COLL)})
    h.gas_price = 10 ** 9                                                               # 1 gwei：清算 0.6 ドルでは差額 0.44 を超えるので、下で清算のガスだけ小さくする
    monkeypatch.setattr(h.u, "gas_of", lambda mp, data: (100_000, "estimate"))           # 清算 0.3 ドル、売る 0.54 ドル
    seen = []
    if name.endswith("base"):
        monkeypatch.setattr(h.u, "v4_quotes", lambda pairs: seen.append(pairs) or [(0, 0, 0)] * len(pairs))
    r = h.step({})
    assert r["fail_kind"] == {"sell_short": 1} and r["positive"] == 0 and r["est_net_usd"] == 0
    assert r["candidates"][0]["net_atomic_usd"] == pytest.approx(0.4384 - 0.02 * name.endswith("base") - 0.01 * name.endswith("arb") - 0.3 - 0.54, abs=2e-3)
    assert bool(seen) == name.endswith("base")
    assert "通しの試算ではない" in r["mark"] and r["mark"].startswith("atomic_sell")


@pytest.mark.parametrize("name", HOLD)
def test_hold_unread_quote_is_not_unsellable(monkeypatch, name):
    """売る見積もりが通信の失敗で読めないだけなら、売り先なしと決めず、次の回に試し直す。"""
    u = load(name)
    h = Hold(monkeypatch, name, {(COLL, u.USDC.lower()): usdc_for(COLL)})
    h.quote_error, st = h.u.RpcError({"code": -32005, "message": "no capacity for lane paper"}), {}
    r = h.step(st)
    assert r["fail_kind"] == {"rpc_denied": 1} and r["errors"] == 1 and not st["skip"] and r["positive"] == 0
    h.quote_error = None
    assert h.step(st)["positive"] == 1


@pytest.mark.parametrize("name", HOLD)
def test_hold_funded_failure_is_not_forever(monkeypatch, name):
    """仮の残高の確かめが通信の失敗で終わっても、そのトークンをずっと外さない。置けないと分かったものは 1 日後に確かめ直す。"""
    u = load(name)
    h = Hold(monkeypatch, name, {(COLL, u.USDC.lower()): usdc_for(COLL)})
    h.fund_error, st = h.u.RpcError({"code": -32005, "message": "no capacity for lane paper"}), {}
    r = h.step(st)
    assert r["fail_kind"] == {"rpc_denied": 1} and r["opportunities"] == 0 and st["funded"] == {} and not st["skip"]
    h.fund_error = h.u.RpcError({"code": 3, "message": "execution reverted"})
    assert h.step(st)["fail_kind"] == {"model_only": 1} and st["funded"] == {h.loan: False}
    h.fund_error = None
    assert h.step(st, 7 * 3600)["fail_kind"] == {"model_only": 1}                        # 6 時間の休みの後でも、1 日たつまでは確かめ直さない
    assert h.step(st, 86400)["positive"] == 1 and st["funded"] == {h.loan: True}


@pytest.mark.parametrize("name", HOLD)
def test_hold_unread_borrower_is_not_a_new_opportunity(monkeypatch, name):
    """値段が 1 回読めなかっただけの借り手を、次の回に新しい機会として二重に数えない。はっきり健全に戻った後なら数える。"""
    u = load(name)
    h, st = Hold(monkeypatch, name, {(COLL, u.USDC.lower()): usdc_for(COLL)}), {}
    assert h.step(st)["positive"] == 1
    h.price_ok = False
    assert h.step(st)["open_episodes"] == 1
    h.price_ok = True
    r = h.step(st)
    assert r["positive"] == 0 and r["sim_positive_now"] == 1
    h.healthy = True
    assert h.step(st)["open_episodes"] == 0
    h.healthy = False
    assert h.step(st)["positive"] == 1


@pytest.mark.parametrize("name", HOLD)
def test_hold_zero_gas_price_is_not_free(monkeypatch, name):
    u = load(name)
    h = Hold(monkeypatch, name, {(COLL, u.USDC.lower()): usdc_for(COLL)})
    h.gas_price = 0
    r = h.step({})
    assert r["fail_kind"] == {"price_unreliable": 1} and r["positive"] == 0 and r["est_net_usd"] == 0


def test_hold_base_v4_counts_a_reopened_opportunity(monkeypatch):
    """v4 でなら売れる借り手：健全に戻ってまた清算できるようになったら、別の機会として数える。読めなかっただけなら数え直さない。"""
    h, st = Hold(monkeypatch, "fb_morpho_hold_base", {}), {}
    monkeypatch.setattr(h.u, "v4_quotes", lambda pairs: [(a * 2000 // 10 ** 12, 100_000, 500) if t == h.loan else (0, 0, 0) for _, t, a in pairs])
    r = h.step(st)
    assert r["fail_kind"] == {"not_sellable": 1} and r["v4_cum"]["n"] == 1
    h.price_ok = False
    h.step(st)
    h.price_ok = True
    assert h.step(st, 7 * 3600)["v4_cum"]["n"] == 1                                      # 続いている同じ機会
    h.healthy = True
    h.step(st)
    h.healthy = False
    r = h.step(st, 7 * 3600)
    assert r["v4_cum"]["n"] == 2 and r["positive"] == 0
    json.dumps(st)


# ---- fb_probe_flr_pending

def test_flr_one_price_change_is_one_example():
    """同じ次のブロックを 2 回先に読めても、値段の変化 1 件は 1 例。秒数は初めて当たりを読めた回だけで、長めと短めの両方を出す。"""
    u = load("fb_probe_flr_pending")
    seq = [("latest", 10, 1, 0.0, 0.1), ("pending", 11, 2, 0.2, 0.3), ("latest", 10, 1, 0.35, 0.4), ("pending", 11, 2, 0.45, 0.5), ("latest", 11, 2, 0.55, 0.6)]
    r = u.score(seq)
    assert (r["pairs"], r["ahead"], r["moved_right"]) == (2, 2, 2)                      # 組の数は今までどおり
    assert (r["blocks"], r["blocks_right"], r["blocks_moved"], r["blocks_moved_right"]) == (1, 1, 1, 1)
    assert r["lead"] == [[0.3, 0.05]]                                                    # 0.6 − 0.3（初めて見えた）／ 0.35 − 0.3（まだ前のブロックと答えた）


def test_flr_state_from_before_is_not_mixed(monkeypatch):
    """前の数え方の秒数（読んだ組ごと）は捨て、組の数の合計は続きから足す。"""
    u, clock = load("fb_probe_flr_pending"), [0.0]
    monkeypatch.setattr(u, "GAP_SEC", 0)
    monkeypatch.setattr(u, "MAX_CALLS", 4)
    monkeypatch.setattr(u.time, "time", lambda: clock[0])
    reads = iter([(10, 1), (11, 2), (11, 2), (12, 3)])

    def read(tag):
        clock[0] += 0.1
        return (*next(reads), clock[0] - 0.1, clock[0])
    monkeypatch.setattr(u, "read", read)
    st = {"cum": {"runs": 5, "pairs": 50, "ahead": 9, "right": 9, "moved": 3, "moved_right": 3}, "leads": [9.9] * 20}
    r = u.step(st)
    assert r["cum"]["runs"] == 6 and r["cum"]["pairs"] == 52 and r["cum"]["ahead"] == 10 and r["cum"]["blocks"] == 1
    assert r["lead_sec"] == {"p50": 0.1, "p90": 0.1, "max": 0.1, "n": 1} and r["lead_low_sec"]["max"] == 0.0 and "leads" not in st
    json.dumps(st)


# ---- fb_redeem_etherfi_eth

def etherfi_back(monkeypatch, blocks, kept, fees):
    """過去の引き出しの 1 つ前のブロック blocks を通す。kept(ブロック, 次の基本料 gwei) → 手元に残るドル（None は黒字でない）。fees = {ブロック: gwei}。"""
    u = load("fb_redeem_etherfi_eth")
    fee = lambda b: int(fees.get(b, 1.0) * 1e9)  # noqa: E731
    monkeypatch.setattr(u, "base_fees", lambda head, n: {b: fee(b) for b in range(head - n + 1, head + 2)})

    def evaluate(b, base, res):
        v = kept(b, base / 1e9)
        return {}, None if v is None else {"mp": 1, "net_usd": v, "got": E18, "gwei": base / 1e9, "cost": int(base * 900_000), "usd": 1500.0, "size": 100.0}
    monkeypatch.setattr(u, "evaluate", evaluate)
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: [{"blockNumber": hex(b + 1)} for b in blocks] if m == "eth_getLogs" else pytest.fail(m))
    st = {}
    u.look_back(st, {}, u.BACK_FROM + 1000, time.time() + 60)
    json.dumps(st)
    return st["back"], u.back_report(st["back"])


def test_etherfi_window_keeps_its_sendable_moment(monkeypatch):
    """同じ窓の中で、1 gwei のとき 10 ドル・次のブロックで 3 gwei のとき 30 ドル：窓の額は 30、送れた時点は 10 ドルとして残る。"""
    a = 26_559_600 + 100
    kept = {a: 10.0, a + 1: 30.0}
    bk, r = etherfi_back(monkeypatch, [a, a + 1], lambda b, g: kept.get(b), {a + 1: 1.0, a + 2: 3.0})
    assert r["observed_windows"] == 1 and r["observed_kept_usd"] == 30.0 and bk["wins"][0]["blocks"] == 2
    assert r["observed_sendable"] == 1 and r["observed_sendable_kept_usd"] == 10.0 and r["top_sendable"][0]["gwei"] == 1.0
    _, r = etherfi_back(monkeypatch, [a, a + 1], lambda b, g: kept.get(b), {a + 1: 3.0, a + 2: 3.0})
    assert r["observed_windows"] == 1 and r["observed_sendable"] == 0 and r["top_sendable"] == []


def test_etherfi_past_blocks_use_their_own_base_fee(monkeypatch):
    """窓が何ブロック続いていたかは、それぞれのブロックの次の基本料で見る。"""
    a = 26_559_600 + 100
    bk, _ = etherfi_back(monkeypatch, [a], lambda b, g: 10.0 if g < 20 else None, {a + 1: 1.0, a: 1.0, a - 1: 50.0, a - 2: 1.0})
    assert bk["wins"][0]["blocks"] == 2                       # a と a－1。a－2 を見て出す取引は基本料 50 gwei で黒字でない


# ---- 償還の 4 単位（fb_redeem_lai_bsc・fb_redeem_musd_mezo・fb_redeem_yamato_eth・fb_redeem_zkusd_linea）

BUSY = {"code": -32005, "message": "no capacity for lane paper"}
REVERT = {"code": 3, "message": "execution reverted"}


class Redeem:
    """償還の市場 1 つのまね。open で差を開け閉めする。profit(量) が試算の答え（wei。0 以下なら取り消し）、gas(量) がガス。"""

    def __init__(self, monkeypatch):
        self.u, self.t, self.head = load(self.name), 1_000_000.0, 10_000_000
        self.open, self.trove_ok, self.sim_error, self.gas_price = True, True, None, 10 ** 6
        self.gas, self.logs, self.sims = lambda amount: 500_000, lambda frm, to: [], []
        monkeypatch.setattr(self.u, "rpc", self.rpc)
        monkeypatch.setattr(self.u, "read_many", self.read_many)
        monkeypatch.setattr(self.u.time, "time", lambda: self.t)

    def rpc(self, method, params, timeout=20):
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(self.gas_price)
        if method == "eth_getLogs":
            return self.logs(int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16))
        order = self.order(bytes.fromhex(params[0]["data"][2:])[4:])
        if method == "eth_estimateGas":
            return hex(self.gas(order[0]))
        assert method == "eth_call"
        self.sims.append(order)
        if self.sim_error:
            raise self.u.RpcError(self.sim_error)
        got = self.profit(*order) if self.open else 0
        if got <= 0:
            raise self.u.RpcError(REVERT)
        return "0x" + w32(got, 0)[:64 if self.name == "fb_redeem_yamato_eth" else 32].hex()

    def step(self, st, after=60, blocks=5):
        self.t, self.head, self.sims = self.t + after, self.head + blocks, []
        r = self.u.step(st)
        json.dumps(st)
        return r


class Lai(Redeem):
    """相手が取る直前（ブロック 139,973,698）の数字。BNB が 600 ドルなら差は無い。"""
    name = "fb_redeem_lai_bsc"

    def read_many(self, calls):
        if calls == self.u.STATE_CALLS:
            price = 43922 * 10 ** 16 if self.open else 600 * E18
            return [w32(575905046597233200, 295252667537134870000), *map(w32, (price, 5 * 10 ** 15, 1684871957267065940091, 11 * 10 ** 17, 20 * E18, 180 * E18, 0x11))]
        return [w32(0), w32(2 * E18), w32(1000 * E18, 5 * E18)] if self.trove_ok else [None] * 3

    def order(self, data):
        return (decode([self.u.PLAN, "uint256"], data)[0][5],)

    def profit(self, amount):
        return self.u.est_profit(amount, self.u.parse_state(self.read_many(self.u.STATE_CALLS)))


class Musd(Redeem):
    """12-25 の Mezo の値段。開いているときは、プールの MUSD が 0.98 ドル。末尾の Trove は余地が広い。"""
    name = "fb_redeem_musd_mezo"

    def __init__(self, monkeypatch):
        super().__init__(monkeypatch)
        self.profit = lambda amount, max_pay: amount // 10 ** 7                         # 1,000 MUSD で 0.0001 BTC（約 5 ドル）

    def read_many(self, calls):
        if calls == self.u.state_calls():
            sqrt = int(0xdf6d0792c2b86bda46ef45d8e4 * ((0.9945 / 0.98) ** 0.5 if self.open else 1))
            return [w32(sqrt), w32(4434 * E18), w32(0xa834c7d7bceea5a0000), w32(0x11)]
        return [w32(0), w32(2 * E18), w32(5 * E18, 10 ** 5 * E18, 0)] if self.trove_ok else [None] * 3

    def order(self, data):
        return decode([self.u.PLAN, "uint256"], data)[0][6:8]


class Zkusd(Redeem):
    """相手が取る直前（ブロック 32,941,384）の数字。ETH が 2,100 ドルなら差は無い。"""
    name = "fb_redeem_zkusd_linea"

    def __init__(self, monkeypatch):
        super().__init__(monkeypatch)
        self.liq, self.balance = 31284775935278655, 9_122_724_700_821_838_248 + self.u.STUCK
        self.profit = lambda amount, max_pay: self.u.est_profit(amount, self.state()) if max_pay >= self.u.pay_for(amount, self.state()) else 0

    def state(self):
        return self.u.parse_state(self.read_many(self.u.state_calls()))

    def read_many(self, calls):
        if calls == self.u.state_calls():
            return [w32(0, -75927, 0, 0, 0, 0, self.liq, 0), *map(w32, (self.balance, 155747 * 10 ** 16 if self.open else 2100 * E18, 5001968130480771, 1777766 * 10 ** 15, 0x11))]
        return [w32(0), w32(2 * E18), w32(1000 * E18, E18)] if self.trove_ok else [None] * 3

    def order(self, data):
        return decode([self.u.PLAN, "uint256"], data)[0][7:9]


class Yamato(Redeem):
    """契約は 1 ETH ＝ 22 万円、市場は 30 万 CJPY（直接・crvUSD 経由とも）。cap は「開いているか」の合図。"""
    name = "fb_redeem_yamato_eth"

    def __init__(self, monkeypatch):
        super().__init__(monkeypatch)
        self.cap, self.direct, self.via = 5000 * E18, 300_000, 300_000
        self.profit = lambda direct, via, mp: (direct + via) * 3 // 10 if direct + via < 5 * E18 else 0
        self.gas = lambda *a: 10 ** 6

    def read_many(self, calls):
        out = []
        for to, data in calls:
            if data[:4] == self.u.S_DY:
                dx = int.from_bytes(data[68:100], "big")
                out.append(dx * {self.u.POOL_DIRECT: self.direct, self.u.POOL_CRV: 1500, self.u.POOL_JPY: self.via / 1500}[to] if dx else None)
            else:
                out.append({self.u.S_BLOCK: self.head, self.u.S_CAP: self.cap if self.open else 0, self.u.S_PRICE: 220_000 * E18, self.u.S_USD: 1400 * 10 ** 8}[data[:4]])
        return [None if x is None else int(x) for x in out]

    def order(self, data):
        return decode(["uint256"] * 3, data)

    def step(self, st, after=60, blocks=5):
        if not self.open:
            self.sim_error = {**REVERT, "data": "0x08c379a0" + encode(["string"], ["No pledges are redeemed."]).hex()}
        elif self.sim_error and self.sim_error != BUSY:
            self.sim_error = None
        return super().step(st, after, blocks)


MARKETS = [Lai, Musd, Yamato, Zkusd]


@pytest.mark.parametrize("market", MARKETS)
def test_redeem_long_opening_survives_one_miss(monkeypatch, market):
    """20 分続いた差が 1 回だけ見えなくなって戻っても、同じ機会。10 分より長く消えていれば別の機会。"""
    m, st = market(monkeypatch), {}
    assert sum(m.step(st)["positive"] for _ in range(20)) == 1
    m.open = False
    assert m.step(st)["positive"] == 0 and "gone_block" in st["episodes"][-1]
    m.open = True
    r = m.step(st)
    assert r["sim_positive_now"] == 1 and r["positive"] == r["sim_positive_step"] == r["est_net_usd"] == 0 and "gone_block" not in st["episodes"][-1]
    m.open = False
    m.step(st)
    m.open = True
    assert m.step(st, 700)["positive"] == 1 and len(st["episodes"]) == 2


@pytest.mark.parametrize("market", [Lai, Musd, Zkusd])
def test_redeem_unread_does_not_end_the_opening(monkeypatch, market):
    """試算や Trove の並びが読めないだけの回は、差が消えたことにしない・余地が無いことにもしない。"""
    m, st = market(monkeypatch), {}
    assert sum(m.step(st)["positive"] for _ in range(12)) == 1
    m.sim_error = BUSY
    r = m.step(st)
    assert r["fail_kind"] == {"rpc_denied": 1} and len(r["open_episodes"]) == 1 and len(m.sims) <= 2
    m.sim_error, m.trove_ok = None, False
    r = m.step(st)
    assert r["fail_kind"] == {"rpc_denied": 1} and len(r["open_episodes"]) == 1 and not m.sims
    m.trove_ok = True
    r = m.step(st)
    assert r["positive"] == 0 and r["sim_positive_now"] == 1 and r["fail_kind"] == {}


@pytest.mark.parametrize("market", MARKETS)
def test_redeem_zero_gas_price_is_not_free(monkeypatch, market):
    m = market(monkeypatch)
    m.gas_price = 0
    r = m.step({})
    assert r["fail_kind"] == {"price_unreliable": 1} and r["positive"] == r["sim_positive_now"] == 0 and "intents" not in r
    m.gas_price = 10 ** 6
    assert m.step({})["positive"] == 1


def test_lai_log_width_recovers_and_keeps_up(monkeypatch):
    """ログの幅が 100 まで縮んでも（BSC は 60 秒に約 134 ブロック）、遅れを取り戻し、後で幅も戻る。1 件も飛ばさない。"""
    m, st, limit = Lai(monkeypatch), {}, [100]
    m.open = False

    def logs(frm, to):
        if to - frm + 1 > limit[0]:
            raise requests.exceptions.ReadTimeout("Read timed out.")
        return [{"transactionHash": hex(b), "blockNumber": hex(b)} for b in range(frm, to + 1) if b % 500 == 0]
    m.logs = logs
    first = m.head + 134 - m.u.LOG_LAG - m.u.FWD_START
    for _ in range(180):                                       # 3 時間：100 より広いと時間切れ
        r = m.step(st, 60, 134)
    assert m.head - st["fwd"] < 2_500 and r["log_behind"] < 2_500
    limit[0] = 500
    for _ in range(240):                                       # 4 時間：直った
        r = m.step(st, 60, 134)
    assert st["chunk"] == m.u.LOG_CHUNK and r["log_behind"] < 1_400
    assert r["redemptions_seen"] == sum(b % 500 == 0 for b in range(first, st["fwd"]))


def test_musd_small_size_is_tried_when_large_ones_fail(monkeypatch):
    """25 MUSD だけ通る（それより多いと、払う上限を超えて取り消し）。前は大きい 5 つだけを試していた。"""
    m = Musd(monkeypatch)
    m.profit = lambda amount, max_pay: 10 ** 14 if amount <= 25 * E18 else 0
    r = m.step({})
    assert r["positive"] == 1 and r["candidate"]["amount"] == 25.0 and len(m.sims) == 8 and r["fail_kind"] == {}
    (plan, mp), = [decode([m.u.PLAN, "uint256"], bytes.fromhex(x["data"][2:])[4:]) for x in r["intents"]]
    assert plan[6] == 25 * E18 and mp == 5 * 10 ** 13                    # 最低利益の決め方は今までどおり（試算の半分）


@pytest.mark.parametrize("closing", [2001, 1001])
def test_musd_picks_by_net_after_gas(monkeypatch, closing):
    """ガスの前の利益は大きい量ほど多いが、Trove を閉じる量（1 位だけ・1 位と 2 位）はガスで赤字。閉じない量の中でいちばん良いものを選ぶ。"""
    m = Musd(monkeypatch)
    m.profit = lambda amount, max_pay: 7 * 10 ** 12 - (4000 * E18 - amount) // 10 ** 9                     # 3,990 で 7.0、2,000 で 5.0、1,000 で 4.0（× 10^12）
    m.gas = lambda amount: 7_500_000 if amount >= closing * E18 else 600_000
    r = m.step({})
    want = 2000 if closing == 2001 else 1000
    assert r["positive"] == 1 and r["candidate"]["amount"] == want
    assert r["est_net_usd"] == pytest.approx((want * 10 ** 9 + 3 * 10 ** 12 - 6 * 10 ** 11) / E18 * r["price"], rel=1e-4)
    m.gas = lambda amount: 7_500_000
    r = m.step({})
    assert r["fail_kind"] == {"sim_negative": 1} and r["positive"] == 0 and "intents" not in r


def test_musd_stops_after_the_peak(monkeypatch):
    """量が多いほど得なら、試算は 2 回で止まる（前はいつも 5 回）。"""
    m = Musd(monkeypatch)
    r = m.step({})
    assert r["positive"] == 1 and len(m.sims) == 2 and r["candidate"]["amount"] == pytest.approx(4434 * 0.9)


def test_yamato_opening_behind_a_zero_signal_is_judged(monkeypatch):
    """合図（getRedeemablesCap）が 0 でも小さい償還が通るなら、大きさを選んで試算し、依頼まで出す。閉じたら確かめは 10 分に 1 回に戻る。"""
    m, st = Yamato(monkeypatch), {}
    m.cap = 0
    r = m.step(st, 60)
    assert r["cap_missed"] == 1 and r["positive"] == 1 and r["opportunities"] == 1 and len(r["intents"]) == 1 and r["fail_kind"] == {}
    r = m.step(st, 60)
    assert r["positive"] == 0 and r["sim_positive_now"] == 1 and "gone_block" not in st["episodes"][-1]      # 開いている間は続けて見る
    m.open = False
    assert m.step(st, 60)["probe"] == m.u.CLOSED and "gone_block" in st["episodes"][-1] and len(m.sims) == 1
    m.step(st, 60)
    assert m.sims == []


def test_yamato_unread_probe_is_retried_next_step(monkeypatch):
    m, st = Yamato(monkeypatch), {}
    m.cap, m.sim_error = 0, BUSY
    r = m.step(st, 60)
    assert r["fail_kind"].get("rpc_denied") == 1 and r["positive"] == 0
    m.sim_error = None
    assert m.step(st, 60)["positive"] == 1


def test_yamato_sees_the_crvusd_route(monkeypatch):
    """直接のプールだけ CJPY が高い（20 万）とき：crvUSD 経由（30 万）で利ざやを見て、経由だけの計画で黒字を見つける。"""
    m, st = Yamato(monkeypatch), {}
    m.direct = 200_000
    r = m.step(st)
    assert r["edge_pct"] == pytest.approx(37.73, abs=0.01) and r["positive"] == 1 and r["candidate"]["direct"] == 0 < r["candidate"]["via_crv"]
    m.cap = 0                                                          # 合図が 0 のときの確かめも、安い経路で
    r = m.step({})
    assert r["positive"] == 1 and m.sims[0][0] == 0 < m.sims[0][1]
    m.via = 200_000                                                    # どちらも高ければ、今までどおり何もしない
    m.cap = 5000 * E18
    r = m.step({})
    assert r["edge_pct"] < 0 and r["fail_kind"] == {"no_opportunity": 1} and m.sims == []


def test_zkusd_next_amount_survives_when_the_best_fails(monkeypatch):
    """いちばん良いはずの量だけが通らないとき、半分の量で黒字を見つける。ふだんの試算は 1 回のまま。"""
    m = Zkusd(monkeypatch)
    r = m.step({})
    full = m.sims[0][0]
    assert r["positive"] == 1 and len(m.sims) == 1
    m.profit = lambda amount, max_pay: m.u.est_profit(amount, m.state()) if amount <= full // 2 else 0
    r = m.step({})
    assert r["positive"] == 1 and r["fail_kind"] == {} and r["candidate"]["amount"] == pytest.approx(full / 2 / E18, abs=1e-3)
    m.profit = lambda amount, max_pay: 0
    r = m.step({})
    assert r["positive"] == 0 and r["fail_kind"] == {"sim_revert_protocol": 1} and len(m.sims) == 4


def test_zkusd_zero_liquidity_does_not_trust_the_formula(monkeypatch):
    """いまの値段の所の流動性が 0：値段がどこまで上がるか式では分からない。本当の払いが式より 5% 高くても、赤字にならない上限まで払って確かめる。"""
    m = Zkusd(monkeypatch)
    m.liq = 0

    def profit(amount, max_pay):
        s = m.state()
        real = m.u.pay_for(amount, s) * 105 // 100
        return m.u.redeem_out(amount, s) - real - max_pay * m.u.LENDER_FEE_PPM // 10 ** 6 if max_pay >= real else 0
    m.profit = profit
    r = m.step({})
    assert r["positive"] == 1 and r["candidate"]["amount"] == pytest.approx(9.1227, abs=1e-3)
    assert m.sims[0][1] < m.u.redeem_out(m.sims[0][0], m.state())      # 上限でも、受け取りより少ない


def test_zkusd_learns_that_the_stuck_part_was_collected(monkeypatch):
    """プールに残っていた 2.4 ZKUSD が引き出された（残高 0 を見た）後は、2.3 ZKUSD の売り物も数える。"""
    m, st = Zkusd(monkeypatch), {}
    m.balance = m.u.STUCK + 6
    assert m.step(st)["for_sale"] == 0
    m.balance = 0
    assert m.step(st)["fail_kind"] == {"no_opportunity": 1}
    m.balance = 23 * 10 ** 17
    r = m.step(st)
    assert r["for_sale"] == pytest.approx(2.3) and r["positive"] == 1
    assert m.step({})["for_sale"] == 0                                 # 引き出しを見ていなければ、今までどおり売り物と数えない


# ---- fb_redeem_reth_eth

class Reth:
    """分配の窓が開いた後の Rocket Pool。minipool 1 個で 0.03 ETH（1 ETH ＝ 1,500 ドル）残る。refuse があれば、依頼と同じ条件（払いつき）の試算だけがそれで落ちる。"""

    def __init__(self, monkeypatch):
        self.u, self.block, self.pools, self.coll, self.refuse, self.sims = load("fb_redeem_reth_eth"), 26_700_000, [f"0x{i:040x}" for i in (1, 2, 3)], 0, None, []
        self.t0 = int(time.time())
        sq = int(1.17 ** 0.5 * 2 ** 96)
        for name, f in {"head_block": lambda tag="latest": {"n": self.block if tag == "latest" else int(tag, 16), "t": self.t0, "fee": 10 ** 8},
                        "snapshot": lambda b: {"coll": self.coll, "rate": 1178 * 10 ** 15, "usd": 1500.0, "sq": [sq] * len(self.u.VENUES)},
                        "balances": lambda pools, b: [24 * E18] * len(pools), "window_at": lambda t: list(self.pools), "next_window": lambda t: None, "rpc": self.rpc}.items():
            monkeypatch.setattr(self.u, name, f)

    def rpc(self, method, params, timeout=20):
        assert method == "eth_call"
        _, pools, _, mp, bid = decode(self.u.TAKE_TYPES, bytes.fromhex(params[0]["data"][2:])[4:])
        self.sims.append((len(pools), mp, bid))
        if bid and self.refuse:
            raise self.u.RpcError(self.refuse)
        got = 3 * E18 // 100 * (len(pools) or 1)
        return "0x" + w32(got - (got - mp) * bid // 10_000).hex()

    def step(self, st):
        self.block, self.sims = self.block + 3, []
        st["survey"] = {"t": time.time()}
        r = self.u.step(st)
        json.dumps(st)
        assert r["errors"] == 0, r
        return r


def test_reth_same_minipool_is_won_once(monkeypatch):
    """こちらは取らないので、同じ minipool が窓の間ずっと残る。勝ちと利益は 1 回だけ。後から増えた minipool は、その分だけ足す。"""
    m, st = Reth(monkeypatch), {}
    one = m.step(st)
    assert one["positive"] == 0 and one["sim_positive_step"] == 1 and len(one["intents"]) == 1
    got = [m.step(st) for _ in range(5)]
    assert sum(r["positive"] for r in got) == 1 and st["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and all(r["sim_positive_step"] == 1 for r in got)
    three = sum(r["est_net_usd"] for r in got)
    assert three > 1
    m.pools.append(f"0x{4:040x}")
    got = [m.step(st) for _ in range(4)]
    assert sum(r["positive"] for r in got) == 1 and 0 < sum(r["est_net_usd"] for r in got) < three / 2      # 4 個のうち新しい 1 個の分
    m.pools.clear()                                                    # 窓が閉じたら忘れる
    m.step(st)
    assert st["won_src"] == []


def test_reth_leftover_outside_a_window_is_won_once(monkeypatch):
    m, st = Reth(monkeypatch), {}
    m.pools, m.coll = [], 30 * E18
    assert sum(m.step(st)["positive"] for _ in range(5)) == 1
    m.coll = 0                                                         # 取り残しが無くなり、また別の取り残しができた
    m.step(st)
    m.coll = 30 * E18
    assert sum(m.step(st)["positive"] for _ in range(3)) == 1


def test_reth_request_is_checked_with_the_bid(monkeypatch):
    """依頼と同じ最低利益・作り手への払いで試して、落ちたら依頼を出さない・黒字にも数えない。通れば、その条件のまま依頼にする。"""
    m, st = Reth(monkeypatch), {}
    m.refuse = {"code": 3, "message": "execution reverted", "data": "0x" + load("fb_redeem_reth_eth").sel("BadBid()").hex()}
    r = m.step(st)
    assert "intents" not in r and r["sim_positive_step"] == r["opportunities"] == 0 and r["fail_kind"] == {"sim_revert_protocol": 1} and "seen" not in st and "asked" not in st
    m.refuse = None
    r = m.step(st)
    _, pools, _, mp, bid = decode(m.u.TAKE_TYPES, bytes.fromhex(r["intents"][0]["data"][2:])[4:])
    assert m.sims[-1] == (len(pools), mp, bid) == (3, mp, m.u.BID_BPS) and mp > 0


# ---- fb_redeem_spectra_pt_multi

class Spectra:
    """満期を過ぎた PT が 2 本（元の通貨は USDC）。どちらも Curve のプールで 2% 安い。dead に入れた関数・番地は答えない。"""

    def __init__(self, monkeypatch):
        self.u, self.t, self.dead, self.down = load("fb_redeem_spectra_pt_multi"), 1_800_000_000.0, set(), None
        self.names = {v: k for k, v in self.u.S.items()}
        self.usdc = next(iter(self.u.USD["ethereum"]))
        self.reg, facs = self.u.CHAINS["ethereum"]
        self.facs, self.free, self.rate = {f: n for f, n in zip(facs, (1, 1))}, [10 ** 24] * 2, [1.02, 1.02]
        monkeypatch.setattr(self.u, "ORDER", ["ethereum"])
        monkeypatch.setattr(self.u, "rpc", self.rpc)
        monkeypatch.setattr(self.u.time, "time", lambda: self.t)

    def one(self, to, data):
        name, arg = self.names[data[:4]], data[4:]
        n, amount, i = int.from_bytes(arg[:32], "big"), int.from_bytes(arg[64:96], "big"), int(to, 16) & 15
        if {name, to} & self.dead:
            return False, b""
        v = {"pTCount()": 2, "getPTAt(uint256)": 0x100 + n, "maturity()": 1_799_900_000, "getIBT()": 0x200 + i, "decimals()": 6 if to == self.usdc else 18,
             "pool_count()": self.facs.get(to), "pool_list(uint256)": 0x300 + list(self.facs).index(to) if to in self.facs else None, "coins(uint256)": (0x200 + i, 0x100 + i)[n & 1],
             "balances(uint256)": 10 ** 23, "previewRedeemForIBT(uint256)": n, "convertToAssets(uint256)": n * 125 // 100 // 10 ** 12, "asset()": int(self.usdc, 16),
             "maxRedeem(address)": self.free[i & 1] if n == 0x100 + i else 0,          # IBT を持っているのは PT の契約だけ
             "get_dy(uint256,uint256,uint256)": int(amount * (self.rate[i & 1] - 0.05 * amount / 10 ** 23))}.get(name)
        return (False, b"") if v is None else (True, w32(v))

    def rpc(self, chain, method, params, timeout=25):
        calls = decode(["bool", "(address,bytes)[]"], bytes.fromhex(params[0]["data"][2:])[4:])[1]
        if self.down and any(self.names[d[:4]] == self.down for _, d in calls):
            raise self.u.RpcError(json.dumps(BUSY))
        return "0x" + encode(["(bool,bytes)[]"], [[self.one(t.lower(), d) for t, d in calls]]).hex()

    def step(self, st, after=600):
        self.t += after
        r = self.u.step(st)
        json.dumps(st)
        return r, r.get("chains", {}).get("ethereum")


def test_spectra_gap_that_cannot_be_withdrawn_is_not_counted(monkeypatch):
    """IBT から元の通貨に戻せない（maxRedeem が差より小さい・読めない）差は、機会にも利益にも数えず gaps_other に出す。"""
    m = Spectra(monkeypatch)
    r, c = m.step({})
    assert r["opportunities"] == 2 and r["est_net_usd"] == pytest.approx(499.0) and c["gaps_other"] == []
    m.free[0] = 199 * E18                                              # 差は 200 IBT
    r, c = m.step({})
    assert r["opportunities"] == 1 and r["est_net_usd"] == pytest.approx(249.5) and r["fail_kind"] == {"not_sellable": 1, "model_only": 1}
    assert [(int(x["pool"], 16), x["why"], "net_usd" in x) for x in c["gaps_other"]] == [(0x300, "maxRedeem が差より小さい", False)]
    m.dead = {"maxRedeem(address)"}
    r, c = m.step({})
    assert r["opportunities"] == r["est_net_usd"] == 0 and [x["why"] for x in c["gaps_other"]] == ["maxRedeem が読めない"] * 2 and "not_sellable" not in r["fail_kind"]


@pytest.mark.parametrize("how", ["dead", "down"])
def test_spectra_unread_factory_keeps_the_old_list(monkeypatch, how):
    """1 日たって読み直すときに工場の件数が読めない（その呼び出しだけ失敗・通信ごと失敗）：前の一覧で見張りを続け、次の回に読み直す。"""
    m, st = Spectra(monkeypatch), {}
    m.step(st)
    old = json.dumps(st["lists"])
    if how == "dead":
        m.dead = {list(m.facs)[1]}
    else:
        m.down = "pool_count()"
    r, c = m.step(st, m.u.LIST_TTL + 1)
    assert r["opportunities"] == 2 and c["pools"] == 2 and r["errors"] == 1 and r["fail_kind"]["rpc_denied"] == 1 and json.dumps(st["lists"]) == old
    m.dead, m.down = set(), None
    r, c = m.step(st)
    assert r["errors"] == 0 and c["pools"] == 2 and st["lists"]["ethereum"]["t"] == m.t


def test_spectra_partial_first_list_is_not_kept_for_a_day(monkeypatch):
    """前の一覧が無いときは、読めた工場の分だけで見張る。1 日しまわずに、次の回に全部を読み直す。"""
    m, st = Spectra(monkeypatch), {}
    m.dead = {list(m.facs)[1]}
    r, c = m.step(st)
    assert r["opportunities"] == 1 and c["pools"] == 1 and r["errors"] == 1 and st["lists"] == {}
    m.dead = set()
    r, c = m.step(st)
    assert r["opportunities"] == 2 and c["pools"] == 2 and r["errors"] == 0


def test_spectra_unread_pool_is_not_recorded_as_closed(monkeypatch):
    m, st = Spectra(monkeypatch), {}
    m.step(st)
    for name in ("balances(uint256)", "get_dy(uint256,uint256,uint256)", "convertToAssets(uint256)"):
        m.dead = {name}
        r, _ = m.step(st)
        assert r["opportunities"] == 0 and r["closed"] == [], name
    m.dead = set()
    r, c = m.step(st)
    assert [x["open_hours"] for x in c["opps"]] == [pytest.approx(4 / 6, abs=0.05)] * 2      # 最初に見た時刻のまま（600 秒 × 4）
    m.rate[0] = 0.99                                                   # 差が無くなったと読めたら、今までどおり記録する
    r, _ = m.step(st)
    assert [int(x["pool"], 16) for x in r["closed"]] == [0x300]
