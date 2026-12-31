"""bots/fb_liq_moonwell_early_base のテスト。

前半はネットワークなし（rpc を手元のにせチェーンに差し替える）。後半は anvil に入口・市場・貸し手・プールのまねを置き、
live/Contract.sol の守り（owner だけ・利益不足・売れ残り・approve の残り・市場の一覧）を確かめる（anvil・solc が無ければ飛ばす）。
"""
import importlib.util
import json
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / "fb_liq_moonwell_early_base"
sys.path.insert(0, str(ROOT))


def load():
    spec = importlib.util.spec_from_file_location("fb_liq_moonwell_early_base_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


u = load()
E18 = 10 ** 18
REQUIRED = ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind")


def A(n):
    return "0x%040x" % n


@pytest.fixture(autouse=True)
def _quick(monkeypatch):
    monkeypatch.setattr(u, "WATCH_SEC", 0.0)
    monkeypatch.setattr(u, "WATCH_GAP", 0.01)
    monkeypatch.setattr(u, "SEED_DEBTS", "")
    u.LATE["job"] = None
    u.FORE.update(jobs=[], seen={})


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    # concurrent.futures は fb_liq_moonwell_base と同じ（見張りを用意の仕事と並べる）。外の値段は、12-29 にオーナーが許可した直前からの送信のためだけ（公開・鍵なし・読むだけ）
    assert check_code(src) == ["使えない import: concurrent.futures", "許可されていない URL: " + u.SPOT_URL] and u.SPOT_URL.startswith("https://api.exchange.coinbase.com/products/")
    assert u.INTERVAL_SEC >= 30 and u.ENABLED is True and u.NAME == "fb_liq_moonwell_early_base"
    assert u.RELAY == "http://127.0.0.1:8545/paper/base"
    assert not re.search(r"private_key|sendRaw|/live/base", src)
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: fb_liq_moonwell_early_base", "earner_evidence:", "chain: base", "guarantor: atomic_revert", *u.EARNERS):
        assert key in man
    assert all(e in src for e in u.EARNERS)


def test_live_contract_passes_the_static_checks_and_waits_for_review():
    from live import ai_live
    src = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    assert ai_live.static_check(src, "liquidateEarly") == []
    ok, probs, _cfg = ai_live.gate("fb_liq_moonwell_early_base", {})
    if "fb_liq_moonwell_early_base" not in json.loads((ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8")):
        assert not ok and probs == ["paper の試算でプラスが 1 回も無い"]      # 審査を通るまでは置かれない
    assert "liquidateBorrow" not in ai_live.strip_comments(src)                # 清算の入口は 1 つだけ
    assert set(u.LIVE_CASH) <= set(ai_live.CASH["base"])
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert [a.lower() for a in cfg["args_base"]] == [x.lower() for x in (u.MORPHO, u.AAVE_POOL, u.WETH, u.COMPTROLLER)]


def test_step_returns_required_keys_when_rpc_is_down(monkeypatch):
    def boom(method, params, timeout=20, time_at=None):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(u, "rpc", boom)
    monkeypatch.setattr(u, "rpc_now", boom)
    r = u.step({})
    assert all(k in r for k in REQUIRED)
    assert r["fail_kind"] == {"rpc_denied": 1} and r["errors"] == 1 and "intents" not in r
    json.dumps(r)


def test_calldata_and_override():
    route = [[A(0x11), 0, A(0x22)], [A(0x33), 1, A(0x44)]]
    data = u.liq_data(0, A(1), A(2), A(3), 12345, route, 7)
    assert data[:4] == u.sel("liquidateEarly(uint8,address,address,address,uint256,(address,uint8,address)[],uint256)")
    got = decode(["uint8", "address", "address", "address", "uint256", "(address,uint8,address)[]", "uint256"], data[4:])
    assert got[:5] == (0, A(1), A(2), A(3), 12345) and [list(h) for h in got[5]] == route and got[6] == 7
    o = u.dry_override()[u.DRY_ADDR]
    assert o["code"] == u.RUNTIME and [o["stateDiff"]["0x%064x" % i][-40:] for i in range(5)] == \
        [x[2:].lower() for x in (u.DRY_OWNER, u.MORPHO, u.AAVE_POOL, u.WETH, u.COMPTROLLER)]


class Fake:
    """にせの Moonwell：WETH（入口あり）・USDC（入口あり）・cbETH（ETH の口をもとにした合成の値段）。値段は 1 ETH = 2000 → 1900 ドル。"""

    def __init__(self):
        self.t, self.head = int(time.time()), 5000      # いまの時刻（古い状態は使わないため）
        self.comp, self.oracle, self.mc = u.COMPTROLLER.lower(), A(0x0AC1E), u.MULTICALL3.lower()
        self.mw, self.mu, self.mc_eth = A(0xE1), A(0xD1), A(0xC1)
        self.fw, self.fu, self.fc = A(0xF1), A(0xF2), A(0xF3)
        self.pw, self.pu = A(0xA1), A(0xA2)
        self.under = {self.mw: u.WETH.lower(), self.mu: u.USDC.lower(), self.mc_eth: A(0xCB)}
        self.sym = {u.WETH.lower(): "WETH", u.USDC.lower(): "USDC", A(0xCB): "cbETH"}
        self.dec = {u.WETH.lower(): 18, u.USDC.lower(): 6, A(0xCB): 18}
        self.cf = {self.mw: 80 * E18 // 100, self.mu: 80 * E18 // 100, self.mc_eth: 80 * E18 // 100}
        self.price = {self.mw: 2000 * E18, self.mu: 10 ** 30, self.mc_eth: 2200 * E18}      # おくれた値段
        self.new = {self.pw: 1900 * 10 ** 8, self.pu: 10 ** 8}
        self.rid = {self.pw: 11, self.pu: 5}
        self.cached = {self.fw: 10, self.fu: 5}
        self.upd = {self.pw: self.t - 1, self.pu: self.t - 500}
        self.cash = {self.mw: 100 * E18, self.mu: 10 ** 12, self.mc_eth: 0}
        self.bob = A(0xB0B)
        # 1 ETH（枠 1600 → 1520）・借金 1550 USDC：新しい値でだけ割れる
        self.snap = {self.bob: {self.mw: (E18, 0), self.mu: (0, 1550 * 10 ** 6)}}
        self.sims, self.logs, self.profit_bps, self.err = [], [], 200, None
        self.agg, self.stubs = A(0xA66), []      # 値段の口の集計の番地

    def one(self, to, d):
        to, s, arg = to.lower(), d[:4], d[4:]
        w = lambda *x: encode(["uint256"] * len(x), x)  # noqa: E731
        ad = lambda a: encode(["address"], [a])  # noqa: E731
        who = lambda: decode(["address"], arg)[0].lower()  # noqa: E731
        if to == self.mc:
            return w(self.t) if s == u.S_TIME else w(self.head)
        if to == self.comp:
            return {u.S_ALL: lambda: encode(["address[]"], [list(self.under)]), u.S_CF: lambda: w(E18 // 2), u.S_INC: lambda: w(11 * E18 // 10),
                    u.S_ORACLE: lambda: ad(self.oracle), u.S_MARKET: lambda: w(1, self.cf[who()]),
                    u.S_ASSETS: lambda: encode(["address[]"], [list(self.snap.get(who(), {}))])}[s]()
        if to == self.oracle:
            if s == u.S_PRICE:
                return w(self.price[who()])
            return ad({"WETH": self.fw, "USDC": self.fu, "cbETH": self.fc}[decode(["string"], arg)[0]])
        if to in self.under:
            if s == u.S_SNAP:
                c, b = self.snap[who()][to]
                return w(0, c, b, E18)
            return {u.S_COMPTROLLER: lambda: ad(u.COMPTROLLER), u.S_UNDERLYING: lambda: ad(self.under[to]), u.S_CASH: lambda: w(self.cash[to])}[s]()
        if to in self.sym:
            return encode(["string"], [self.sym[to]]) if s == u.S_SYMBOL else w(self.dec[to])
        if to in (self.fw, self.fu):
            pf = self.pw if to == self.fw else self.pu
            return {u.S_BPS: lambda: w(3000), u.S_PRICEFEED: lambda: ad(pf), u.S_DELAY: lambda: w(10), u.S_DECIMALS: lambda: w(8),
                    u.S_CACHED: lambda: w(self.cached[to])}[s]()
        if to == self.fc:
            return {u.S_DECIMALS: lambda: w(18), u.S_FOLLOW: lambda: ad(self.fw)}[s]()
        if to == self.pw and s == u.S_AGG:
            return ad(self.agg)
        if to in (self.pw, self.pu):
            return w(self.rid[to], self.new[to], self.upd[to], self.upd[to], self.rid[to])
        raise KeyError(to)

    def rpc(self, method, params, timeout=20, time_at=None):
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(10 ** 7)
        if method == "eth_getLogs":
            f = params[0]
            return [x for x in self.logs if int(f["fromBlock"], 16) <= int(x["blockNumber"], 16) <= int(f["toBlock"], 16) and x["topics"][0] in f["topics"][0]
                    and x["address"] in f["address"]]
        assert method == "eth_call", method      # この単位は送信しない
        tx, d = params[0], bytes.fromhex(params[0]["data"][2:])
        if tx["to"].lower() == u.DRY_ADDR:
            assert tx["from"] == u.DRY_OWNER and {k: v for k, v in params[2].items() if k != self.agg} == u.dry_override() and int(tx["gas"], 16) == u.SIM_GAS
            self.stubs.append(params[2].get(self.agg))
            a = decode(["uint8", "address", "address", "address", "uint256", "(address,uint8,address)[]", "uint256"], d[4:])
            self.sims.append(a)
            if self.err:
                raise u.RpcError(self.err)
            return "0x" + encode(["uint256"], [a[4] * self.profit_bps // 10_000]).hex()
        if d[:4] == u.S_TRY:
            rows = []
            for to, x in decode(["bool", "(address,bytes)[]"], d[4:])[1]:
                try:
                    rows.append((True, self.one(to, x)))
                except KeyError:
                    rows.append((False, b""))
            return "0x" + encode(["(bool,bytes)[]"], [rows]).hex()
        return "0x" + self.one(tx["to"], d).hex()


@pytest.fixture
def chain(monkeypatch):
    c = Fake()
    monkeypatch.setattr(u, "rpc", c.rpc)
    monkeypatch.setattr(u, "rpc_now", c.rpc)
    monkeypatch.setattr(u, "find_routes", lambda a, b: [[[A(0x9001), 0, b]], [[A(0x9002), 1, b]]])
    c.logs = [{"address": c.mu, "blockNumber": hex(4000), "topics": [u.T_BORROW], "data": "0x" + encode(["address"] + ["uint256"] * 3, [c.bob, 1, 1, 1]).hex()}]
    return c


def ready(chain):
    """借り手の一覧 → 建玉 → 道、の順に用意が進むまで回す（値の更新はまだ来ていない）。"""
    chain.cached[chain.fw], st = chain.rid[chain.pw], {}
    for _ in range(3):
        st["scan_t"] = 0
        for s in st.get("seen", {}).values():
            s[0] = 0
        r = u.step(st)
        assert "intents" not in r and r["fail_kind"] == {"no_opportunity": 1}, r
    chain.cached[chain.fw] = 10
    return st


def test_markets_and_entrances_are_read_from_chain(chain):
    st = {}
    u.load_markets(st, 0)
    mk = st["markets"]
    assert mk[chain.mw]["entry"] and mk[chain.mw]["pf"] == chain.pw and mk[chain.mw]["bps"] == 3000 and mk[chain.mw]["delay"] == 10
    assert "entry" not in mk[chain.mc_eth] and mk[chain.mc_eth]["follow"] == chain.fw
    now = u.read_all(st, chain.rpc)
    assert now["in"][chain.mw]["new"] == 1900 * E18 and now["in"][chain.mu]["new"] == 10 ** 30      # 値段の桁は Compound 型と同じ


def test_new_price_opens_the_entrance_and_one_intent_is_made(chain):
    st = ready(chain)
    chain.sims.clear()
    r = u.step(st)
    assert r["sim_positive_step"] == 1 and len(r["intents"]) == 1 and r["intents"][0]["chain"] == "base", r
    assert re.fullmatch(r"0x[0-9a-f]{40}", r["intents"][0]["ptoken"]) and r["intents"][0]["ptoken"] in {x["u"] for x in st["markets"].values()}      # 署名の先回しの見込みに使う
    a = decode(["uint8", "address", "address", "address", "uint256", "(address,uint8,address)[]", "uint256"], bytes.fromhex(r["intents"][0]["data"][10:]))
    assert a[:4] == (0, chain.mu, chain.mw, chain.bob)
    assert a[4] == int(775 * 1e6) * 9995 // 10000                       # 借金の半分（closeFactor）
    profit = a[4] * chain.profit_bps // 10_000
    assert profit // 2 <= a[6] <= profit                                 # minProfit は半分以上（ガス代の 1.5 倍以上）
    assert {x[6] for x in chain.sims} == {1} and len(chain.sims) <= u.TRY_MAX
    json.dumps(st)
    # 同じ値の回には 2 本目を出さない。次の値の回なら、また出す
    assert "intents" not in u.step(st)
    chain.rid[chain.pw] = 12
    assert len(u.step(st)["intents"]) == 1


@pytest.mark.parametrize("why", ["already_broken", "window_closing", "used", "price_up", "healthy", "no_cash", "debt_not_cash"])
def test_no_intent(chain, why):
    st = ready(chain)
    if why == "already_broken":
        chain.price[chain.mw] = 1930 * E18              # おくれた値でもう割れている → ほかの 2 単位の仕事
    if why == "window_closing":
        chain.upd[chain.pw] = chain.t - 8               # 残り 2 秒
    if why == "used":
        chain.cached[chain.fw] = 11                     # だれかが値を反映させた
    if why == "price_up":
        chain.new[chain.pw] = 2100 * 10 ** 8
    if why == "healthy":
        chain.new[chain.pw] = 1950 * 10 ** 8
    if why == "no_cash":
        chain.cash[chain.mw] = 0                        # 担保を引き出せない
    if why == "debt_not_cash":
        st["markets"][chain.mu]["u"] = A(0xBAD)          # 利益が換金できるお金で残らない
    chain.sims.clear()
    r = u.step(st)
    assert "intents" not in r and r["est_net_usd"] == 0 and not chain.sims, r


def test_refused_intent_is_made_again_in_the_same_round(chain):
    """12-26：依頼を出しただけでは送信済みにしない。入口が開いたままなら 2 秒後に出し直す（同じ回に 3 回まで）。機会は 1 回だけ数える。"""
    st = ready(chain)
    r = u.step(st)
    b = chain.bob + "|" + chain.fw + ":11"      # 12-27：枠は（人, 値段の口, 回）ごと
    assert len(r["intents"]) == 1 and r["opportunities"] == 1 and "intents" not in u.step(st)
    for n in (2, 3):
        st["sent"][b][0] -= u.RESEND_SEC + 0.1
        r = u.step(st)
        assert len(r["intents"]) == 1 and r["opportunities"] == 0 and st["sent"][b][1] == n
    st["sent"][b][0] -= u.RESEND_SEC + 0.1
    assert "intents" not in u.step(st)


def test_only_borrowers_that_were_tried_are_given_up(chain, monkeypatch):
    st = ready(chain)
    now = u.read_all(st, chain.rpc)
    c = u.broken(st, now)[0]
    many = [(c[0] - i, A(0x500 + i), *c[2:]) for i in range(8)]
    dead = {}
    monkeypatch.setattr(u, "live_now", lambda *a, **k: (None, u.RpcError({"code": 3, "message": "execution reverted"})))
    log, hit = u.attempt(st, now, many, dead)
    assert hit is None and {k[0] for k in dead} == {A(0x500 + i) for i in range(5)} and set(dead.values()) == {1} and log["tries"] <= u.TRY_MAX
    dead.clear()
    monkeypatch.setattr(u, "live_now", lambda *a, **k: (None, u.RpcError({"code": -32005, "message": "no capacity"})))
    u.attempt(st, now, many, dead)
    assert not dead                                                      # 読めなかっただけの人は数えない


def test_late_state_is_not_used_and_one_round_is_logged_once(chain):
    """12-26：遅れた提供元の状態（90〜280 秒前）を使わない。同じ更新は、回をまたいでも 1 回だけ数える。"""
    st = ready(chain)
    t, chain.t = chain.t, chain.t - 100
    n = st["rounds_n"]
    r = u.step(st)
    assert "intents" not in r and r["rounds_seen"] == n and r["watch"]["stale"] == r["watch"]["n"] and r["watch"]["age_max"] > 90
    chain.t = t
    chain.err = {"code": 3, "message": "execution reverted", "data": "0x"}
    assert u.step(st)["rounds_seen"] == n + 1 and u.step(st)["rounds_seen"] == n + 1


def test_slow_read_does_not_blind_the_watch(chain, monkeypatch):
    seen = []

    def slow_first(method, params, timeout=20, time_at=None):
        seen.append(time_at)
        if len(seen) == 1:
            time.sleep(1.5)
        return chain.rpc(method, params)
    st = ready(chain)
    monkeypatch.setattr(u, "rpc_now", slow_first)
    t = time.time()
    now = u.read_all(st, u.read_first, u.EYE_TAG)
    assert time.time() - t < 1.0 and len(seen) == 2
    out = chain.rpc("eth_call", [{"to": u.MULTICALL3, "gas": "0x1", "data": "0x" + (u.S_TRY + encode(["bool", "(address,bytes)[]"], [False, [
        (u.MULTICALL3, u.S_TIME)] * (seen[0] - 5)])).hex()}, "latest"])
    assert int(out[2 + 64 * seen[0]:2 + 64 * (seen[0] + 1)], 16) == now["t"]      # 中継に渡す場所に、本当にブロックの時刻がある


def test_expected_profit_must_beat_gas(chain):
    st = ready(chain)
    st["gas_price"], st["gas_t"] = 5 * 10 ** 9, time.time()               # 220 万 gas × 5 gwei × 2000 ドル ＝ 22 ドル ＞ 15.5 ドル × 見込み
    r = u.step(st)
    assert chain.sims and "intents" not in r and r["sim_positive_step"] == 0


def test_revert_is_reported_and_given_up_for_this_round(chain, monkeypatch):
    st = ready(chain)
    chain.err = {"code": 3, "message": "execution reverted", "data": "0x" + u.sel("Leftover()").hex()}
    monkeypatch.setattr(u, "WATCH_SEC", 0.5)
    chain.sims.clear()
    r = u.step(st)
    assert "intents" not in r and r["fail_kind"].get("sim_revert_swap")
    assert len(chain.sims) == 3 * 6                                      # 1 回 6 本（道 2 × 額 3）を 3 回まで


# ---------- 次の更新を待たずに出す（12-29） ----------

def _next(chain, monkeypatch, spot=1895.0, lead=15, bob=1550):
    """次の刻みまで lead ブロック。いまの値 1900（反映済み）、取引所の値段 spot。1 ETH の枠は 0.8 × 値段。"""
    st = ready(chain)
    chain.price[chain.mw], chain.new[chain.pw], chain.cached[chain.fw] = 2000 * E18, 2000 * 10 ** 8, chain.rid[chain.pw]
    chain.snap[chain.bob][chain.mu] = (0, bob * 10 ** 6)
    st["pos"][chain.bob][chain.mu] = [0, bob * 10 ** 6]
    st["ticks"] = {chain.agg: [round(chain.head + lead - u.TICK_BLOCKS * k) for k in (40, 31, 22, 14, 9, 5, 2, 1)]}
    asked = []
    monkeypatch.setattr(u, "spot", lambda s: asked.append(s) or spot)
    monkeypatch.setattr(u, "WATCH_SEC", 0.3)
    chain.sims.clear()
    chain.stubs.clear()
    return st, asked


def test_next_tick_is_predicted_from_the_last_updates():
    bs = [round(1000 + u.TICK_BLOCKS * k) for k in (0, 3, 4, 9, 20, 33, 41)]
    assert abs(u.next_tick(bs, bs[-1] + 10) - (1000 + u.TICK_BLOCKS * 42)) <= 1
    assert abs(u.next_tick(bs, round(1000 + u.TICK_BLOCKS * 50.5)) - (1000 + u.TICK_BLOCKS * 51)) <= 1
    assert u.next_tick(bs[:5], bs[-1]) is None                               # 数が少ない
    assert u.next_tick(bs[:-1] + [bs[-1] + 40], bs[-1] + 50) is None        # 刻みがずれた
    assert u.next_tick(bs, bs[-1] + u.TICK_OLD + 1) is None                  # 古すぎる


def test_intent_is_made_before_the_update_and_not_counted(chain, monkeypatch):
    st, asked = _next(chain, monkeypatch, spot=1930.0)
    r = u.step(st)
    assert asked == ["WETH"] and len(r["intents"]) == 1, r
    it = r["intents"][0]
    assert it["timed"] == {"kind": "tick", "proxy": chain.pw, "block": it["timed"]["block"], "answer": 1930 * 10 ** 8, "after_round": chain.rid[chain.pw], "p": 0.7}      # 線（0.15%）の 23 倍
    assert abs(it["timed"]["block"] - chain.head - 15) <= 1
    pf, after, jobs = decode(["address", "uint256", u.JOBS], bytes.fromhex(it["data"][10:]))
    assert it["data"][:10] == "0x8e846e23" and (pf, after, len(jobs)) == (chain.pw, chain.rid[chain.pw], 1)
    a = jobs[0]
    assert a[:4] == (0, chain.mu, chain.mw, chain.bob) and a[4] == int(775 * 1e6) * 9995 // 10000 * 995 // 1000 and a[6] > 1 and a[7:] == (1550 * 10 ** 6 * 999 // 1000, u.JOB_GAS)
    assert {x["code"] for x in chain.stubs} == {u.feed_stub(chain.rid[chain.pw] + 1, 1930 * 10 ** 8, chain.t, 8)}      # 試算は「更新の後」の状態
    assert (r["opportunities"], r["positive"], r["est_net_usd"]) == (0, 0, 0.0) and not st.get("sent")                 # まだ起きていないので数えない
    assert "intents" not in u.step(st)                                       # 同じ刻みに 2 度出さない
    json.dumps(st)


@pytest.mark.parametrize("kw,look", [({"spot": 1998.0}, True), ({"spot": 2100.0}, True), ({"lead": 40}, False), ({"lead": 5}, False), ({"bob": 1500}, False), ({"spot": 1994.0}, True)])
def test_no_early_intent(chain, monkeypatch, kw, look):
    """線を越えていない・値上がり・まだ遠い・もう近すぎる・3% 下がっても割れる人がいない・その値段では割れない。"""
    st, asked = _next(chain, monkeypatch, **{"spot": 1930.0, **kw})
    r = u.step(st)
    assert "intents" not in r and bool(asked) == look and not chain.sims, (r, asked)


def test_early_intent_needs_positive_expected_profit_and_survives_errors(chain, monkeypatch):
    st, _ = _next(chain, monkeypatch, spot=1930.0)
    st["gas_price"], st["gas_t"] = 2 * 10 ** 9, time.time() + 99
    r = u.step(st)
    assert "intents" not in r and r["fore_log"][-1]["broken"] == 1
    st, _ = _next(chain, monkeypatch, spot=1930.0)
    u.FORE["seen"] = {}
    monkeypatch.setattr(u, "spot", lambda s: 1 / 0)
    r = u.step(st)
    assert "intents" not in r and r["errors"] == 0 and "ZeroDivisionError" in r["fore_log"][-1]["err"]      # 外の値段が読めなくても、いつもの見張りは続く


def _just_under_the_line(chain, monkeypatch, breaks_at, ratio=0.92):
    """12-30 02:49 の AERO のまね：取引所のずれは線（WETH は 0.15%）の 0.92 倍で、線をまだ越えていない。
    にせの入口は本物と同じで、試算に置かれた値段で割れない人の清算を断る。breaks_at：値段がこの割合だけ下がると割れる。"""
    st, _ = _next(chain, monkeypatch, spot=2000 * (1 - ratio * 0.0015))
    debt = int(0.8 * 2000 * (1 - breaks_at) * 10 ** 6) + 1
    chain.snap[chain.bob][chain.mu], st["pos"][chain.bob][chain.mu] = (0, debt), [0, debt]
    tried, raw = [], chain.rpc

    def rpc(method, params, timeout=20, time_at=None):
        code = params[2].get(chain.agg) if method == "eth_call" and len(params) > 2 else None
        if code:
            tried.append(int.from_bytes(bytes.fromhex(code["code"][2:])[53:85], "big"))      # feed_stub の 2 つ目の数＝値段
            if 0.8 * tried[-1] / 100 >= debt:
                raise u.RpcError({"code": 3, "message": "execution reverted: ChainlinkOEVWrapper: liquidation failed", "data": "0x08c379a0"})
        return raw(method, params, timeout, time_at)
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "rpc_now", rpc)
    return st, tried


def test_near_the_line_is_tried_at_the_price_an_update_would_bring(chain, monkeypatch):
    """12-30 02:49（ブロック 76880978）：今のずれ（0.46% 安）のまま試して 12 本とも割れず、見送った。更新は線を越えた時しか来ない：実際は 0.51% 安で、166 USDC を取られた。"""
    st, tried = _just_under_the_line(chain, monkeypatch, breaks_at=0.00151)
    r = u.step(st)
    assert r.get("intents"), r["fore_log"][-1]
    ans = int(2000 * 10 ** 8 * (1 - 0.0015 * u.LINE_OVER))
    assert set(tried) == {ans} and r["fore_log"][-1]["ratio"] == 0.92 and r["fore_log"][-1]["asked"], (r["fore_log"], tried)
    assert r["intents"][0]["timed"]["answer"] == ans and r["intents"][0]["timed"]["p"] == 0.1      # 送る係も、同じ値段で試算する。見込みは今のずれ（0.92 倍）のもの
    from live import moon_timed as mt
    assert 1.0 < (1 - ans / (2000 * 10 ** 8)) / 0.0015 < 1.1 and (mt.SCENE_USD, mt.DAY_USD, mt.STOP_USD) == (1.0, 3.0, 3.0)      # 上限は変えない


def test_people_an_update_would_not_break_are_still_left_alone(chain, monkeypatch):
    """線を少し越えただけでは割れない人は、今までどおり試算で断られて、依頼にならない（12-30 03:22〜06:20 の 5 回）。"""
    st, tried = _just_under_the_line(chain, monkeypatch, breaks_at=0.0030)
    r = u.step(st)
    assert tried and "intents" not in r and r["fore_log"][-1]["passed"] == 0 and r["fore_log"][-1]["broken"] == 1, r["fore_log"]


@pytest.mark.parametrize("ratio,sims", [(0.89, 0), (0.92, 1), (1.05, 1)])
def test_the_chance_is_still_read_from_the_real_gap(chain, monkeypatch, ratio, sims):
    """試算の値段を深くしても、更新が来る見込みは今のずれのまま（0.9 倍未満は調べない・0.9〜1.0 倍は 0.1）。見込みが小さい分、期待純利益の確かめは厳しいまま。"""
    st, tried = _just_under_the_line(chain, monkeypatch, breaks_at=0.0014, ratio=ratio)
    now, m = u.read_all(st, u.read_first), chain.mw
    log, hit = u.foresee(st, now, m, chain.head + 15)
    assert bool(tried) == bool(sims) and (hit or {}).get("p") == ({0.89: None, 0.92: 0.1, 1.05: 0.4}[ratio]) and (not hit or hit["timed"]["p"] == hit["p"])
    if ratio == 0.92:      # 空振りの費用が、見込み 0.1 では負け・0.4 なら勝ちになるガス価格
        st["gas_price"] = int(st["gas_price"] * hit["usd"] * u.WIN_PRIOR * 0.2 / log["miss_usd"])
        log, hit = u.foresee(st, now, m, chain.head + 15)
        assert log["passed"] and hit is None and "asked" not in log


def test_update_logs_are_kept_for_the_prediction(chain):
    st = ready(chain)
    chain.logs += [{"address": chain.agg, "blockNumber": hex(b), "topics": [u.T_ANSWER], "data": "0x"} for b in (4100, 4250, 4400)]
    st.update(tick_t=0, tick_aggs=[chain.agg], tick_fwd=4990, tick_back=4990, tick_floor=0, ticks={})
    u.step(st)
    assert st["ticks"][chain.agg] == [4100, 4250, 4400] and st["tick_fwd"] == 5001


def test_state_left_by_the_old_version_is_read_again(chain):
    """12-29 の本番：前の版の表には agg が無く、さかのぼりが空のまま終わっていた。表を読み直し、さかのぼり直す。"""
    st = ready(chain)
    chain.logs += [{"address": chain.agg, "blockNumber": hex(b), "topics": [u.T_ANSWER], "data": "0x"} for b in (4100, 4250, 4400)]
    for m in st["markets"].values():
        m.pop("agg", None)
    st.pop("markets_v")
    st.update(tick_t=0, tick_fwd=5001, tick_back=0, tick_floor=0, ticks={})
    st.pop("tick_aggs", None)
    assert u.scan_ticks(st, 5000) == {}                                     # 番地が無い間は、読み終えたことにしない
    for _ in range(4):
        st["tick_t"] = 0
        u.step(st)
    assert st["ticks"][chain.agg] == [4100, 4250, 4400] and st["tick_aggs"] == [chain.agg]


def test_table_matches_the_sender():
    from live import moon_timed as mt
    assert u.p_move(1.05) == mt.p_move(1.05) and u.p_move(0.95) == mt.p_move(0.95) and u.p_move(2) == mt.p_move(2) and u.WIN_PRIOR == mt.WIN
    assert u.feed_stub(5, 7, 9, 8) == mt.feed_stub(5, 7, 9, 8) and sorted(x[1] for x in u.SPOT.values()) == sorted(mt.FEEDS.values())
    assert u.TIMED_N == sum(mt.SHOTS[0].values()) and u.JOBS == mt.JOBS and "0x" + u.S_AFTER.hex() == mt.ENTRY and u.JOBS_MAX == mt.JOBS_MAX and u.JOB_GAS <= mt.JOB_GAS_MAX and u.TIMED_MORE == mt.GONE_GAS


def test_several_people_go_into_one_intent_biggest_first(chain, monkeypatch):
    """1 回の更新で割れる人が何人もいれば、1 本にまとめる（12-29 20:03 は同じブロックで 3 人）。自分のガス代も残らない人は入れない。"""
    st, _ = _next(chain, monkeypatch, spot=1930.0)
    who = {A(0x70 + i): usdc for i, usdc in enumerate((1546, 1548, 1549, 1551, 1547))}
    for b, usdc in who.items():
        chain.snap[b] = {chain.mw: chain.snap[chain.bob][chain.mw], chain.mu: (0, usdc * 10 ** 6)}
        st["pos"][b] = {chain.mw: list(st["pos"][chain.bob][chain.mw]), chain.mu: [0, usdc * 10 ** 6]}
    r = u.step(st)
    jobs = decode(["address", "uint256", u.JOBS], bytes.fromhex(r["intents"][0]["data"][10:]))[2]
    assert len(jobs) == u.JOBS_MAX and len({j[3] for j in jobs}) == 4 and "ほか 3 人" in r["intents"][0]["why"], r["intents"]
    assert r["fore_log"][-1]["people"] == 4 and len(chain.sims) <= u.TRY_MAX
    y = lambda v: (v, 9, (1.0, "0x" + "11" * 20, "m", "d", 5, [], "r"))  # noqa: E731
    monkeypatch.setattr(u, "attempt", lambda *a: ({}, {"usd": 5.0, "g": 9, "x": y(5.0)[2], "cost": 0.05, "each": [y(5.0), y(0.07), y(0.08)]}))
    monkeypatch.setattr(u, "timed_data", lambda st_, pf, rid, who_, cost: [w[0] for w in who_])
    now = u.read_all(st, u.read_first)
    assert u.foresee(st, now, chain.mw, 9)[1]["data"] == [5.0, 0.08]


def test_collateral_priced_from_eth_moves_together(chain):
    """cbETH の担保も、ETH の入口が開くと一緒に安くなる（合成の値段）。"""
    chain.snap[chain.bob] = {chain.mw: (E18 // 10, 0), chain.mc_eth: (E18, 0), chain.mu: (0, 1870 * 10 ** 6)}      # 枠 160 + 1760 → 152 + 1672
    st = ready(chain)
    r = u.step(st)
    a = decode(["uint8", "address", "address", "address", "uint256", "(address,uint8,address)[]", "uint256"], bytes.fromhex(r["intents"][0]["data"][10:]))
    assert a[2] == chain.mw and a[4] / 1e6 == pytest.approx(190 / 1.1, rel=0.01)      # 返済は WETH の担保で足りる分まで


def test_race_is_judged_from_the_entrance_logs(chain):
    st = ready(chain)
    r = u.step(st)
    assert r["intents"]
    u.LATE["job"].result()                                               # 依頼を先に返した回の、残りの読み取り
    their = {"address": chain.fw, "transactionHash": "0x77", "topics": [u.T_EARLY, "0x" + "0" * 24 + chain.bob[2:]],
             "data": "0x" + encode(["uint256", "address", "address", "uint256", "uint256"], [1, chain.mw, chain.mu, 1, 1]).hex()}
    chain.logs = [{**their, "blockNumber": hex(5003)}]
    chain.head, st["scan_t"] = 5010, 0
    r = u.step(st)
    assert r["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0}, r
    chain.logs = [{**their, "blockNumber": hex(5400)}, {**their, "blockNumber": hex(5401), "topics": [u.T_EARLY, "0x" + "0" * 24 + A(0x55)[2:]]}]
    chain.head, st["scan_t"] = 5410, 0
    assert u.step(st)["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 1}


def test_watch_does_not_wait_for_slow_chores(chain, monkeypatch):
    st = ready(chain)
    monkeypatch.setattr(u, "chores", lambda s: time.sleep(1.5) or {"errs": []})
    t = time.time()
    r = u.step(st)
    assert r["intents"] and time.time() - t < 1.0
    u.LATE["job"].result()


# ---------- anvil：契約の守り ----------

def _solc():
    try:
        import solcx
        return "0.8.24" in [str(v) for v in solcx.get_installed_solc_versions()]
    except Exception:  # noqa: BLE001
        return False


ANVIL = shutil.which("anvil")
need_solc = pytest.mark.skipif(not _solc(), reason="solc 0.8.24 が無い")
need_evm = pytest.mark.skipif(not (ANVIL and _solc()), reason="anvil・solc が無い")

MOCKS = """
pragma solidity 0.8.24;
contract Tok {
    string public symbol; mapping(address=>uint) public balanceOf; mapping(address=>mapping(address=>uint)) public allowance;
    constructor(string memory s) { symbol = s; }
    function mint(address a, uint n) external { balanceOf[a] += n; }
    function approve(address s, uint n) external returns (bool) { allowance[msg.sender][s] = n; return true; }
    function transfer(address a, uint n) external returns (bool) { balanceOf[msg.sender] -= n; balanceOf[a] += n; return true; }
    function transferFrom(address f, address a, uint n) external returns (bool) { allowance[f][msg.sender] -= n; balanceOf[f] -= n; balanceOf[a] += n; return true; }
    function deposit() external payable { balanceOf[msg.sender] += msg.value; }
}
contract MTok {
    address public underlying; bool native; mapping(address=>uint) public balanceOf;
    constructor(address un, bool n) payable { underlying = un; native = n; }
    function mint(address a, uint n) external { balanceOf[a] += n; }
    function redeem(uint n) external returns (uint) {
        balanceOf[msg.sender] -= n;
        if (native) { (bool ok,) = msg.sender.call{value: n}(""); require(ok); } else Tok(underlying).transfer(msg.sender, n);
        return 0;
    }
}
contract Comp {
    mapping(address=>bool) listed; address public oracle; mapping(string=>address) feed;
    constructor() { oracle = address(this); }
    function list(address m) external { listed[m] = true; }
    function setFeed(string calldata s, address f) external { feed[s] = f; }
    function markets(address m) external view returns (bool, uint) { return (listed[m], 0); }
    function getFeed(string calldata s) external view returns (address) { return feed[s]; }
}
contract Entrance {
    uint public mode; uint public pct = 102;
    function set(uint m, uint p) external { mode = m; pct = p; }
    function updatePriceEarlyAndLiquidate(address b, uint repay, address mColl, address mDebt) external {
        if (mode == 1) revert("ChainlinkOEVWrapper: liquidation failed");
        if (mode == 2) return;                                   // 引き取らず、担保も渡さない
        address debt = MTok(mDebt).underlying();
        Tok(debt).transferFrom(msg.sender, address(this), mode == 3 ? repay / 2 : repay);      // 3：半分だけ引き取る
        MTok(mColl).mint(msg.sender, repay * pct / 100);
        if (mode == 4) {                                          // 呼ばれている間に、owner のふり・貸し手のふりで呼び返す
            (bool a,) = msg.sender.call(abi.encodeWithSignature("rescue(address,uint256)", debt, 1));
            (bool c,) = msg.sender.call(abi.encodeWithSignature("onMorphoFlashLoan(uint256,bytes)", 1, ""));
            (bool d,) = msg.sender.call(abi.encodeWithSignature("uniswapV3SwapCallback(int256,int256,bytes)", int(1), int(1), ""));
            require(!a && !c && !d, "reentered");
        }
        b;
    }
}
contract Morpho {
    function flashLoan(address t, uint n, bytes calldata d) external {
        Tok(t).transfer(msg.sender, n);
        (bool ok, bytes memory r) = msg.sender.call(abi.encodeWithSignature("onMorphoFlashLoan(uint256,bytes)", n, d));
        if (!ok) assembly { revert(add(r, 32), mload(r)) }
        Tok(t).transferFrom(msg.sender, address(this), n);
    }
    function poke(address c) external { (bool ok,) = c.call(abi.encodeWithSignature("onMorphoFlashLoan(uint256,bytes)", 1, "")); require(ok); }
}
contract Pool {
    address t0; address t1; uint public fill = 100;
    constructor(address a, address b) { (t0, t1) = a < b ? (a, b) : (b, a); }
    function setFill(uint f) external { fill = f; }
    function swap(address to, bool z, int256 amt, uint160, bytes calldata) external returns (int256 a, int256 b) {
        int256 x = amt * int256(fill) / 100;                      // fill が 100 未満なら途中で止まる（流動性切れのまね）
        Tok(z ? t1 : t0).transfer(to, uint(x));
        (a, b) = z ? (x, -x) : (-x, x);
        (bool ok,) = msg.sender.call(abi.encodeWithSignature("uniswapV3SwapCallback(int256,int256,bytes)", a, b, ""));
        require(ok);
    }
}
"""


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise u.RpcError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        import solcx
        from live.ai_live import compile_src
        self.url, self.me = url, _rpc(url, "eth_accounts", [])[0]
        self.other = _rpc(url, "eth_accounts", [])[1]
        mocks = {k.split(":")[-1]: v["bin"] for k, v in solcx.compile_source(MOCKS, output_values=["bin"], solc_version="0.8.24").items()}
        d = lambda n, ty=(), a=(), val=0: self.deploy(mocks[n] + encode(ty, a).hex(), val)  # noqa: E731
        self.debt, self.coll, self.weth = d("Tok", ["string"], ["USDC"]), d("Tok", ["string"], ["cbXRP"]), d("Tok", ["string"], ["WETH"])
        self.m_debt, self.m_coll = d("MTok", ["address", "bool"], [self.debt, False]), d("MTok", ["address", "bool"], [self.coll, False])
        self.m_weth, self.m_bad = d("MTok", ["address", "bool"], [self.weth, True], 10 ** 19), d("MTok", ["address", "bool"], [self.coll, False])
        self.comp, self.gate, self.morpho = d("Comp"), d("Entrance"), d("Morpho")
        self.p_cd, self.p_wd = d("Pool", ["address", "address"], [self.coll, self.debt]), d("Pool", ["address", "address"], [self.weth, self.debt])
        for m in (self.m_debt, self.m_coll, self.m_weth):
            self.tx(self.comp, "list(address)", ["address"], [m])
        for s in ("cbXRP", "WETH"):
            self.tx(self.comp, "setFeed(string,address)", ["string", "address"], [s, self.gate])
        for t, a in ((self.debt, self.morpho), (self.debt, self.p_cd), (self.debt, self.p_wd), (self.coll, self.m_coll), (self.coll, self.m_bad)):
            self.tx(t, "mint(address,uint256)", ["address", "uint256"], [a, 10 ** 24])
        code, _ = compile_src((UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8"), "CForkEarlyLiquidator")
        self.c = self.deploy(code + encode(["address"] * 5, [self.me, self.morpho, A(0xAA), self.weth, self.comp]).hex())

    def wait(self, h):
        for _ in range(200):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.03)
        raise TimeoutError

    def deploy(self, code, val=0):
        return self.wait(_rpc(self.url, "eth_sendTransaction", [{"from": self.me, "data": "0x" + code, "gas": hex(8_000_000), "value": hex(val)}]))["contractAddress"]

    def tx(self, to, sig, ty=(), a=()):
        r = self.wait(_rpc(self.url, "eth_sendTransaction", [{"from": self.me, "to": to, "data": "0x" + (u.sel(sig) + encode(ty, a)).hex(), "gas": hex(3_000_000)}]))
        assert r["status"] == "0x1"
        return r

    def view(self, to, sig, ty=(), a=()):
        return int(_rpc(self.url, "eth_call", [{"to": to, "data": "0x" + (u.sel(sig) + encode(ty, a)).hex()}, "latest"]), 16)

    def bal(self, t, a):
        return self.view(t, "balanceOf(address)", ["address"], [a])

    def data(self, m_coll=None, route=None, need=1, repay=10 ** 18, src=0, m_debt=None):
        route = [[self.p_cd, 0, self.debt]] if route is None else route
        return "0x" + u.liq_data(src, m_debt or self.m_debt, m_coll or self.m_coll, A(0xB0B), repay, route, need).hex()

    def run(self, frm=None, **k):
        return int(_rpc(self.url, "eth_call", [{"from": frm or self.me, "to": self.c, "data": self.data(**k), "gas": hex(3_000_000)}, "latest"]), 16)

    def fails(self, sig, **k):
        with pytest.raises(u.RpcError) as e:
            self.run(**k)
        assert e.value.data[:10] == "0x" + u.sel(sig).hex(), e.value


@pytest.fixture(scope="module")
def env():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"])
    try:
        for _ in range(100):
            try:
                _rpc(f"http://127.0.0.1:{port}", "eth_chainId", [])
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.1)
        yield Env(f"http://127.0.0.1:{port}")
    finally:
        p.terminate()


@pytest.fixture(autouse=True)
def _reset(request):
    yield
    if "env" in request.fixturenames and ANVIL and _solc():
        e = request.getfixturevalue("env")
        e.tx(e.gate, "set(uint256,uint256)", ["uint256", "uint256"], [0, 102])
        e.tx(e.p_cd, "setFill(uint256)", ["uint256"], [100])


@need_solc
def test_embedded_runtime_matches_the_source():
    import solcx
    out = solcx.compile_source((UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8"), output_values=["bin-runtime"], solc_version="0.8.24",
                               optimize=True, optimize_runs=200)
    code = next(v["bin-runtime"] for k, v in out.items() if k.endswith(":CForkEarlyLiquidator"))
    strip = lambda x: x.removeprefix("0x")[:-106]  # noqa: E731  末尾の目印（ソースの名前で変わる）は比べない
    assert strip(u.RUNTIME) == strip(code)


@need_evm
@pytest.mark.parametrize("native", [False, True])
def test_profit_goes_to_owner_and_nothing_is_left(env, native):
    m, t, pool = (env.m_weth, env.weth, env.p_wd) if native else (env.m_coll, env.coll, env.p_cd)
    k = {"m_coll": m, "route": [[pool, 0, env.debt]], "need": 2 * 10 ** 16}
    assert env.run(**k) == 2 * 10 ** 16
    before = env.bal(env.debt, env.me)
    env.wait(_rpc(env.url, "eth_sendTransaction", [{"from": env.me, "to": env.c, "data": env.data(**k), "gas": hex(3_000_000)}]))
    assert env.bal(env.debt, env.me) - before == 2 * 10 ** 16
    assert [env.bal(x, env.c) for x in (env.debt, t, m)] == [0, 0, 0] and int(_rpc(env.url, "eth_getBalance", [env.c, "latest"]), 16) == 0
    for who in (env.gate, env.morpho, pool):
        assert env.view(env.debt, "allowance(address,address)", ["address", "address"], [env.c, who]) == 0


@need_evm
def test_guards_of_the_contract(env):
    env.fails("NotOwner()", frm=env.other)
    env.fails("NotEnoughProfit(uint256,uint256)", need=2 * 10 ** 16 + 1)
    env.fails("BadMarket()", m_coll=env.m_bad)                              # Moonwell に載っていない市場
    env.fails("BadMarket()", m_debt=env.m_bad)
    env.fails("BadSource()", src=2)
    env.fails("BadRoute()", route=[])                                        # 担保を売らずに持つことはできない
    env.fails("BadRoute()", route=[[env.p_cd, 0, env.coll]])
    with pytest.raises(u.RpcError):                                          # 貸し手でも、清算の外からの呼び返しは断る
        env.view(env.morpho, "poke(address)", ["address"], [env.c])


@need_evm
def test_partial_sale_is_undone(env):
    """プールが途中で止まり担保が残る形は、残りが利益に見えても取り消す。"""
    env.tx(env.gate, "set(uint256,uint256)", ["uint256", "uint256"], [0, 200])
    env.tx(env.p_cd, "setFill(uint256)", ["uint256"], [90])
    env.fails("Leftover()")


@need_evm
@pytest.mark.parametrize("mode, sig", [(1, "Error(string)"), (2, "NoCollateral()"), (0, "SwapShort(uint256,uint256)")])
def test_bad_entrance_results_are_undone(env, mode, sig):
    env.tx(env.gate, "set(uint256,uint256)", ["uint256", "uint256"], [mode, 95])
    env.fails(sig)


@need_evm
def test_entrance_cannot_call_back_or_keep_an_allowance(env):
    env.tx(env.gate, "set(uint256,uint256)", ["uint256", "uint256"], [4, 102])
    assert env.run() == 2 * 10 ** 16
    env.tx(env.gate, "set(uint256,uint256)", ["uint256", "uint256"], [3, 102])
    env.wait(_rpc(env.url, "eth_sendTransaction", [{"from": env.me, "to": env.c, "data": env.data(), "gas": hex(3_000_000)}]))
    assert env.view(env.debt, "allowance(address,address)", ["address", "address"], [env.c, env.gate]) == 0
