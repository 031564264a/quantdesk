"""12-31：Arbitrum・Optimism の練習（作り物の在庫で、ブロックが見えてから署名の直前まで）。ネットワークなし。
送らない・署名しない・本物の依頼や成績に混ざらない・書き換えは残高だけ・警報の間は休む・通らなかった理由が残る（notes/2026-12-31-0930-arb-practice.md）。"""
import copy
import hashlib
import importlib.util
import json
import re
import shutil
import threading
import time
from pathlib import Path

import pytest
from Crypto.Hash import keccak
from eth_abi import decode, encode

import test_ai_live as T

ROOT = Path(__file__).resolve().parents[1]
UNITS = ("fb_auction_comet_multi", "fb_sweep_comet")
LIVE, CTR = "fb_auction_comet_multi", "0xd5303b2c646e3476d44e8c7cb11c20d1e2ff86d4"
C, E18 = "arbitrum", 10 ** 18
COMET, WETH, USDC = "0x9c4ec768c28520b50860ea7a15bd7213a9ff58bf", "0x82af49447d8a07e3bd95bd0d56f35241523fbab1", "0xaf88d065e77c8cc2239327c5edb3a432268e5831"
POOL, FEED = "0x" + "c5" * 20, "0x" + "fe" * 20
HAVE, ADD = 1852 * E18, 200 * E18              # Comet が持つ WETH（全部だれかの担保＝在庫 0）と、練習で足す量


def pad(*xs):
    return b"".join((int(x, 16) if isinstance(x, str) else x).to_bytes(32, "big") for x in xs)


def slot_key(holder, slot):
    """mapping(address => uint256) の番地。単位・送る係の計算とは別に、ここで計算する。"""
    h = keccak.new(digest_bits=256)
    h.update(pad(holder, slot))
    return "0x" + h.hexdigest()


KEY = slot_key(COMET, 51)


def load(name, tag):
    s = importlib.util.spec_from_file_location(f"{name}_{tag}", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    m.REAL = frozenset(m.CHAINS)      # 本物が見るチェーン。ほかの単位が見る分（MOVED）も戻して、動きは全部のチェーンで確かめる
    m.CHAINS.update(m.MOVED)
    if hasattr(m, "PLACED"):      # 本物の範囲は test_fb_sweep_comet.py
        m.PLACED = frozenset(m.CHAINS)
    return m


MODS = {n: load(n, "arb_practice") for n in UNITS}


# ---------- 単位の側 ----------

class Chain:
    """にせの Arbitrum。買える在庫は、本物の Comet と同じ「担保トークンの Comet の残高 − 帳簿の担保の合計」。
    残高は、読み取りに付いた書き換え（state override）があればその値。どの読み取りに何が付いていたかを全部覚える。"""

    def __init__(self, u, mp):
        self.u, self.asked, self.stored, self.sec, self.real, self.lose, self.hold = u, [], HAVE, 0, 0, False, None
        self.lock = threading.Lock()
        mp.setattr(u, "rpc", self.rpc)
        mp.setattr(u, "CHAINS", {C: {**u.CHAINS[C], "comets": (COMET,)}})
        mp.setattr(u, "LOOK", {C: (0.01, 2.5), "optimism": (0.01, 3.0)})
        mp.setattr(u, "LOOP_SEC", 0.1)
        mp.setattr(u, "TRY", {**copy.deepcopy({k: v for k, v in u.TRY.items() if k != "job"}), "job": None})
        for k in u.OWN:
            mp.setattr(u, k, {})
        mp.setattr(u, "warm", lambda *a: (1, 1))
        self.shift = 0.0
        mp.setattr(u, "clock", lambda: time.time() + self.shift)
        if hasattr(u, "NET"):       # 新しい形：売り場の網は調べてあることにし、道は 1 本に決める
            mp.setattr(u, "NET", {(C, *p): (time.time(), [(POOL, 0, 500)]) for p in u.pairs_of(C, WETH, USDC)})
            mp.setattr(u, "plan", lambda ch, lots, block="latest": [(x, [[([(POOL, 0, USDC)], 0, 999_990, 1_000_000, 1_000_000)]]) for x in lots])

    def state(self):
        st = {"market": {C: {"t": time.time(), "comets": {COMET: {"base": USDC, "scale": 10 ** 6, "assets": {WETH: {"feed": FEED, "scale": E18}}}}}}}
        if hasattr(self.u, "find_routes"):
            st["routes"], st["good"] = {f"{C}|{WETH}|{USDC}": {"t": time.time(), "r": [[[POOL, 0, USDC]]]}}, {}
        return st

    def rpc(self, chain, method, params, timeout=5):
        with self.lock:
            self.asked.append((method, copy.deepcopy(params)))
        assert chain == C and method in ("eth_call", "eth_estimateGas", "eth_getStorageAt", "eth_gasPrice", "eth_getBlockByNumber", "eth_maxPriorityFeePerGas", "eth_getBalance"), method
        if method == "eth_call":
            r = self.answer(params[0]["to"].lower(), bytes.fromhex(params[0]["data"][2:]), params[2] if len(params) > 2 else {})
            return "0x" + r.hex()
        return {"eth_getStorageAt": "0x%064x" % self.stored, "eth_estimateGas": hex(1_100_000), "eth_gasPrice": hex(2 * 10 ** 7), "eth_getBlockByNumber": {"baseFeePerGas": hex(2 * 10 ** 7)},
                "eth_maxPriorityFeePerGas": "0x0", "eth_getBalance": hex(2 * 10 ** 16)}[method]

    def answer(self, to, d, over):
        u, s = self.u, d[:4]
        if s == u.S_TRY:
            return encode(["(bool,bytes)[]"], [[(to2.lower() != u.DRY_ADDR, self.answer(to2.lower(), x, over)) for to2, x in decode(["bool", "(address,bytes)[]"], d[4:])[1]]])
        if to == u.DRY_ADDR:                                       # 契約の試算：届かない最低利益なので取り消し。中に本当の利益（買った額の 3%）
            return u.S_NEP + pad(0 if self.lose else 9000 * 10 ** 6, 2 ** 255, 700_000)
        if s == u.S_TIME:
            self.sec += 1
            return pad(int(time.time()) + self.sec)
        have = int(over[WETH]["stateDiff"][KEY], 16) if WETH in over else HAVE + self.real
        if s == u.S_BALANCE:
            assert to == WETH and d[4:] == pad(COMET)
            return pad(have)
        if s == u.S_STOCK:
            if self.hold:
                self.hold.wait(5)
            return pad(have - HAVE)
        if s == u.S_QUOTE:
            return pad(int.from_bytes(d[36:68], "big") * E18 // (1425 * 10 ** 6))      # 1,425 ドルで 1 枚
        return {u.S_PRICE: pad(1500 * 10 ** 8), u.S_BLOCK: pad(538_000_000), u.S_ARBBLOCK: pad(538_000_000)}.get(s, pad(10 ** 9, 10 ** 9, 10 ** 9))


@pytest.fixture(params=UNITS)
def w(request, monkeypatch):
    u = MODS[request.param]
    monkeypatch.setattr(u, "RUNNER_CTX", {"alert": False, "crash": False, "heads": {}}, raising=False)
    c = Chain(u, monkeypatch)
    yield c
    if u.TRY["job"]:
        u.TRY["job"].result()
    for f in list(getattr(u, "JOBS").values()):
        f.result()


QUIET = {"chains": {C: {"lots": 0, "again": 2.5}}}


def tick(c, st, res=None, sec=0.0):
    c.shift += sec
    r = copy.deepcopy(res or QUIET)
    c.u.practice_tick(st, r)
    return r


def ready(c):
    """静かな時が 1 分続いて、練習が 1 回始まった所。→ (state, 仕事)"""
    st = c.state()
    tick(c, st)
    tick(c, st, sec=61)
    assert c.u.TRY["job"] is not None
    return st, c.u.TRY["job"]


def test_practice_goes_from_the_block_to_the_same_calldata(w):
    """作り物の在庫で、本番と同じ依頼（calldata）までできる。工程ごとの ms と往復の数が成績表に残る。"""
    st, f = ready(w)
    f.result(10)
    r = tick(w, st)
    (p,), ms = r["practice"], r["practice_ms"][C]
    entry = w.u.S_BUY if hasattr(w.u, "S_BUY") else w.u.S_SWEEP
    assert p["chain"] == C and p["data"].startswith("0x" + entry.hex()) and WETH[2:] in p["data"] and COMET[2:] in p["data"]
    assert p["stock"] == {"token": WETH, "holder": COMET, "slot": 51, "add": str(ADD)} and abs(p["t"] - w.u.clock()) < 30
    assert ms["n"] == ms["done"] == 1 and ms["fails"] == [] and all(ms[k]["n"] == 1 for k in w.u.PRACTICE_MS), ms
    last = ms["last"]
    assert last["rounds"] >= 1 and last["calls"] >= last["rounds"] and last["looks"] == 1 and 280_000 < last["stock_usd"] < 290_000 and last["net_usd"] > 0
    assert last["all_ms"] == last["lag_ms"] - last["poll_ms"] + last["look_ms"] + last["plan_ms"] and last["plan_ms"] == last["wait_ms"] + last["own_ms"]
    json.dumps(r)


def test_only_the_balance_is_rewritten_and_only_in_the_practice(w):
    """書き換えは、担保トークンの「Comet の残高」の 1 か所だけ。値は、いまの残高 ＋ 足す量。番地を確かめる読み取りには付かない。"""
    st, f = ready(w)
    f.result(10)
    seen = [(m, p[2] if len(p) > 2 and m != "eth_getStorageAt" else None) for m, p in w.asked]
    at = next(i for i, (m, o) in enumerate(seen) if o)
    assert ("eth_getStorageAt", [WETH, KEY, "latest"]) in w.asked[:at] and all(o is None for _, o in seen[:at])      # 確かめるまでは付けない
    with_over = [(m, o) for m, o in seen[at:] if m in ("eth_call", "eth_estimateGas")]
    assert with_over and all(o[WETH] == {"stateDiff": {KEY: "0x%064x" % (HAVE + ADD)}} for _, o in with_over)
    assert {a for _, o in with_over for a in o} == {WETH, w.u.DRY_ADDR} and COMET not in {a for _, o in with_over for a in o}      # 契約を仮に置く分は、消えずに一緒に渡る
    n = len(w.asked)
    r = w.u.step(st)                                              # 本物の見張りの読み取りには、書き換えは付かない（在庫は 0 のまま）
    assert "intents" not in r and all(len(p) < 3 for m, p in w.asked[n:] if m == "eth_call")


def test_real_watch_is_the_same_with_and_without_practice(w, monkeypatch):
    """練習の後も、本物の控え・state・成績・依頼は、練習が無い時と同じ。"""
    u, st0 = w.u, w.state()
    skip = ("sec", "practice", "practice_ms", "practice_rest")
    clean = lambda r: {k: v for k, v in json.loads(json.dumps(r)).items() if k not in skip}  # noqa: E731
    same = lambda d: {k: ({x: {**y, "sec": 0} for x, y in v.items()} if k == "chains" else v) for k, v in clean(d).items()}  # noqa: E731
    keep = {k: getattr(u, k) for k in u.OWN}
    a, b = copy.deepcopy(st0), copy.deepcopy(st0)
    with monkeypatch.context() as mp:
        mp.setattr(u, "practice_tick", lambda *x: None)
        first = u.step(a)
        for k in u.OWN:
            keep[k].clear()
    st, f = ready(w)
    before = copy.deepcopy(st)
    f.result(10)
    assert st == before and all(getattr(u, k) is keep[k] and not keep[k] for k in u.OWN)      # 練習は本物の控えと state を触らない
    r = tick(w, st)
    assert r["practice"] and "intents" not in r and "opportunities" not in r
    second = u.step(b)
    assert same(first) == same(second) and first["opportunities"] == second["opportunities"] == 0 and "intents" not in second
    assert u.TRY["input"] and not any(p["data"] in json.dumps({k: v for k, v in second.items() if k != "practice"}) for p in u.TRY["input"].values())


def test_real_stock_makes_the_same_offer_and_stops_practice(w):
    """本物の在庫が出たら、依頼は今までどおり出る。同じ回で練習は止まり、古い入力は消える（送る係が在庫の間に練習しない）。"""
    st, f = ready(w)
    f.result(10)
    tick(w, st)
    w.u.TRY["at"] = 0.0
    w.real = ADD
    r = w.u.step(st)
    assert len(r["intents"]) == 1 and r["intents"][0]["chain"] == C and r["opportunities"] == 1
    assert r["practice"] == [] and r["practice_rest"]["在庫"] == 1 and w.u.TRY["stop"] and w.u.TRY["job"] is None and "practice_err" not in r


def test_rests_while_alert_stock_or_price_moves_and_waits_a_calm_minute(w):
    """警報・暴落・在庫・値動きの間は始めない。静かになって 1 分たってから、2.5 分ごとに 1 回。"""
    u, st = w.u, w.state()
    ran = []
    u.practice_run, real = (lambda chain, seed: ran.append((chain, sorted(seed))) or {"why": "x"}), u.practice_run
    try:
        for name, ctx, row, why in (("alert", {"alert": True}, {"lots": 0, "again": 2.5}, "警報"), ("crash", {"crash": True}, {"lots": 0, "again": 2.5}, "警報"),
                                    ("lots", {}, {"lots": 1, "again": 2.5}, "在庫"), ("move", {}, {"lots": 0, "again": 0.01}, "値動き")):
            u.RUNNER_CTX = ctx
            n = u.TRY["rest"].get(why, 0)
            for _ in range(3):
                r = tick(w, st, {"chains": {C: row}}, sec=100)
            assert not ran and u.TRY["job"] is None and r["practice"] == [] and r["practice_rest"][why] == n + 3, name
        u.RUNNER_CTX = {}
        tick(w, st, {"chains": {C: {"lots": 0, "again": 2.5}}, "intents": [{"chain": C}]}, sec=1)
        tick(w, st, sec=1)                                        # ここから静か
        tick(w, st, sec=58)
        assert not ran
        tick(w, st, sec=3)
        u.TRY["job"].result(5)
        assert [c for c, _ in ran] == [C]
        tick(w, st, sec=1)                                        # 結果を受け取る
        for _ in range(3):
            tick(w, st, sec=40)
        assert len(ran) == 1                                      # 前の回から 150 秒たつまで始めない
        tick(w, st, sec=40)                                       # 次は Optimism の番。ここでは道が調べてないので飛ばす
        assert len(ran) == 1
        tick(w, st, sec=1)
        u.TRY["job"].result(5)
        assert [c for c, _ in ran] == [C, C]
    finally:
        u.practice_run = real


def test_alert_in_the_middle_stops_the_reads(w):
    """練習の途中で警報が出たら、続きの読み取りを出さない。道の故障とは数えない。"""
    w.hold = threading.Event()
    st, f = ready(w)
    while not any(m == "eth_call" and len(p) > 2 for m, p in w.asked):
        time.sleep(0.01)
    w.u.RUNNER_CTX = {"alert": True}
    tick(w, st)
    n = len(w.asked)
    w.hold.set()
    out = f.result(10)
    assert out["stopped"] and "input" not in out and len(w.asked) == n
    r = tick(w, st)
    assert r["practice_rest"]["途中で止めた"] == 1 and "practice_ms" not in r and w.u.TRY["rows"] == {}


def test_reasons_are_kept_when_it_does_not_work(w):
    """番地が違う・黒字の道が無い・読めない：依頼は置かず、理由を残す。"""
    u = w.u
    seed = lambda: {p: v for p, v in w.state().items() if p in u.SEED}      # noqa: E731  練習 1 回ごとに新しい写し（practice_tick と同じ）
    w.stored = HAVE + 1                                           # 番地が違う（残高の場所でない）
    a = u.practice_run(C, seed())
    assert "残高の番地が合わない" in a["why"] and "input" not in a and not any(m == "eth_call" and len(p) > 2 for m, p in w.asked)
    w.stored, w.lose = HAVE, True                                 # 黒字の道が無い
    b = u.practice_run(C, seed())
    assert "依頼ができない" in b["why"] and "input" not in b and "all_ms" not in b and b["plan_ms"] >= 0
    w.lose = False

    def down(*x, **k):
        raise u.RpcError({"message": "timed out"})
    u.rpc, real = down, u.rpc
    try:
        c = u.practice_run(C, seed())
    finally:
        u.rpc = real
    assert c["why"].startswith("RpcError") and "ref_ms" in c
    r = {}
    for x in (a, b, c, u.practice_run(C, seed())):
        u.practice_note(r, C, x)
    ms = r["practice_ms"][C]
    assert ms["n"] == 4 and ms["done"] == 1 and len(ms["fails"]) == 3 and all(x["why"] and x["at"] for x in ms["fails"]) and ms["all_ms"]["n"] == 1 and len(r["practice"]) == 1


def test_a_broken_practice_does_not_stop_the_real_watch(w, monkeypatch):
    monkeypatch.setattr(w.u, "practice_tick", lambda *a: (_ for _ in ()).throw(KeyError("x")))
    w.real = ADD
    r = w.u.step(w.state())
    assert len(r["intents"]) == 1 and "x" in r["practice_err"]


def test_rounds_count_only_what_was_waited_in_turn(w):
    assert w.u.waits_of([(0, 1), (2, 3), (2.1, 3.5), (3.2, 4.0), (4.0, 4.5)], 1.5) == (2, 2.5)      # 同時に出した分は 1 往復
    assert w.u.waits_of([(0, 1)], 1.5) == (0, 0.0)


def test_units_still_pass_the_static_gate_and_never_name_the_sender():
    from agents_ds import builder
    for n in UNITS:
        src = (ROOT / "bots" / n / "unit.py").read_text(encoding="utf-8")
        assert builder.check_code(src) == ["使えない import: concurrent.futures"], n
        assert not re.search(r"sendRawTransaction|eth_sign|\bkms\b|8545/live", src), n


# ---------- 新しい単位は測るだけ ----------

def runner():
    s = importlib.util.spec_from_file_location("runner_arb_practice", ROOT / "runner" / "runner.py")
    r = importlib.util.module_from_spec(s)
    s.loader.exec_module(r)
    return r


@pytest.mark.parametrize("u,chain", [("fb_sweep_comet", "base"), ("fb_sweep_comet_arb", "arbitrum")])
def test_new_unit_goes_live_on_one_chain(tmp_path, monkeypatch, u, chain):
    """12-31：見込みの票が通ったので、fb_sweep_comet を本番に（契約を置くのも依頼を出すのも Base だけ。前からの単位は Base から外した）。2027-01-01：Arbitrum は、同じ中身の fb_sweep_comet_arb。"""
    d = ROOT / "bots" / u
    t = json.loads((d / "prospect.json").read_text(encoding="utf-8"))
    assert t["kind"] == "crash" and t["decision"] == "build" and t["chain"] == chain
    s = importlib.util.spec_from_file_location("prospect_arb_practice", ROOT / "tools" / "prospect.py")
    P = importlib.util.module_from_spec(s)
    s.loader.exec_module(P)
    assert u not in P.problems()
    lines = [ln.split("#")[0].strip() for ln in (ROOT / "live" / "only_units.txt").read_text(encoding="utf-8").splitlines()]
    assert lines.count(u) == 1 and "paper:" + u not in lines
    m = T._load(tmp_path, monkeypatch)
    shutil.copy(ROOT / "live" / "only_units.txt", tmp_path / "live" / "only_units.txt")
    assert {u, LIVE} <= m.only_units() and u in m.PLACE_AHEAD and set(m.PRACTICE_STOCK) == {"fb_sweep_comet", "fb_sweep_comet_arb", LIVE}
    y = m.load_yaml_flat(d / "live" / "live.yaml")
    sha = hashlib.sha256((d / "live" / "Contract.sol").read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    assert y["chains"] == [chain] and f"sha256:{sha}" in json.loads((ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8"))[u]
    assert set(MODS[LIVE].MOVED) == {"base", "arbitrum"} and chain not in MODS[LIVE].REAL      # 同じチェーンで両方は送らない
    split = json.loads((ROOT / "runner" / "fast_split.json").read_text(encoding="utf-8"))
    assert {u, LIVE} <= set(split["units2"]) and not runner().is_exploration(u, d)


# ---------- 送る係の側 ----------

def deny(name):
    def f(*a, **k):
        raise AssertionError(name + " に触れた")
    return f


class Send:
    """送る係を、にせの成績表と読み取りで動かす。署名・送信・番号の取り置き・帳簿に触れたら落ちる。"""
    FORBID = ("send_tx", "cached_signer", "presign", "start_presign", "nonce_pick", "nonce_note", "save_ledger", "hold_add", "ledger", "gas_keep_check")

    def __init__(self, tmp, mp):
        self.m = m = T._load(tmp, mp)
        self.tmp, self.asked, self.over = tmp, [], {}
        d = tmp / "bots" / LIVE / "live"
        d.mkdir(parents=True)
        for f in ("Contract.sol", "live.yaml"):
            shutil.copy(ROOT / "bots" / LIVE / "live" / f, d / f)
        mp.setattr(m, "SB", [tmp / "sb.json"])
        mp.setattr(m, "INTENTS_DIR", tmp / "intents")
        m.REG.write_text(json.dumps({LIVE: {C: CTR, "optimism": CTR}}))
        (tmp / "live" / "ai_reviewed.json").write_text(json.dumps({LIVE: "ok"}))
        (tmp / "live" / "limits.yaml").write_text("x_per_tx_usd: 5\nn_daily_loss_usd: 20\nmax_gas_gwei: {arbitrum: 5, optimism: 2, base: 2}\n")
        for k in self.FORBID:
            assert callable(getattr(m, k)), k
            mp.setattr(m, k, deny(k))
        mp.setattr(m, "rpc", self.rpc)
        mp.setattr(m, "native_usd", lambda c: 1500.0)
        self.sel = m.selector_of((d / "Contract.sol").read_text(encoding="utf-8"), "buy")
        self.t = time.time() - 20
        self.put([self.input()])

    def input(self, chain=C, **k):
        return {"chain": chain, "data": self.sel + "00" * 256, "stock": {"token": WETH, "holder": COMET, "slot": 51, "add": str(ADD)}, "t": self.t, **k}

    def put(self, practice, intents=None, unit=LIVE):
        b = json.loads((self.tmp / "sb.json").read_text())["board"] if (self.tmp / "sb.json").exists() else {}
        b[unit] = {"last_ok": time.time() - 1, "totals": {}, "latest": {"practice": practice, "intents": intents or []}}
        (self.tmp / "sb.json").write_text(json.dumps({"board": b}))
        self.m._BOARD_CACHE.clear()

    def rpc(self, chain, method, params, timeout=15):
        self.asked.append((chain, method, copy.deepcopy(params)))
        usdc = USDC if chain == C else "0x0b2c639c533813f4aa9d7837caf62653d097ff85"
        got = {"address": usdc, "topics": [self.m.T_TRANSFER, "0x" + pad("0x" + "99" * 20).hex(), "0x" + pad(self.m.OWNER).hex()], "data": hex(9000 * 10 ** 6)}
        ans = {"eth_estimateGas": hex(1_100_000), "eth_getBlockByNumber": {"baseFeePerGas": hex(2 * 10 ** 7), "gasLimit": hex(6 * 10 ** 7)}, "eth_maxPriorityFeePerGas": "0x0", "eth_getBalance": hex(2 * 10 ** 15),
               "eth_getTransactionCount": "0x14", "eth_chainId": "0xa4b1", "eth_simulateV1": [{"calls": [{"status": "0x1", "logs": [got]}]}],
               "eth_feeHistory": {"gasUsedRatio": [0.3], "baseFeePerGas": [hex(2 * 10 ** 7)] * 2, "reward": [["0x0"] * 6]}, **self.over}
        if method == "eth_call":
            d = params[0]["data"]
            v = "0x" + pad(HAVE).hex() if d.startswith("0x70a08231") else self.over.get("eth_call") if d.startswith(self.sel) and "eth_call" in self.over else hex(6) if d == "0x313ce567" else "0x" + pad(9000 * 10 ** 6).hex()
        else:
            v = ans[method]
        if isinstance(v, Exception):
            raise v
        return v

    def saved(self):
        f = self.tmp / "ai_live_practice.json"
        return json.loads(f.read_text()) if f.exists() else {}


@pytest.fixture()
def s(tmp_path, monkeypatch):
    return Send(tmp_path, monkeypatch)


def test_sender_goes_up_to_the_signature_and_records_each_stage(s):
    assert s.m.practice_stock_once() == 1
    d = s.saved()
    v = d["units"][f"{LIVE}@{C}"]
    assert (v["n"], v["done"], v["safe"]) == (1, 1, 1) and v["fails"] == [] and "rest" not in d, v
    last = v["last"]
    assert {"r_call_ms", "r_gas_ms", "r_fee_ms", "r_px_ms", "r_bal_ms", "r_nonce_ms", "r_sim_ms", "quote_ms", "trap_ms", "build_ms", "total_ms"} <= set(last) and last["safe"] is True and "r_crowd_ms" not in last
    assert 8999 < last["net_usd"] < 9000 and last["cost_usd"] < 0.1 and last["bal_usd"] == 3.0 and 15 <= last["input_age_sec"] <= 40 and last["at"]
    # 本物の契約あてに、書き換えは残高の 1 か所だけ（市場の帳簿の 20 番は触らない）。練習の直前に読んだ残高 ＋ 足す量
    want = {WETH: {"stateDiff": {KEY: "0x%064x" % (HAVE + ADD)}}}
    by = {me: p for ch, me, p in s.asked if me in ("eth_estimateGas", "eth_simulateV1")}
    calls = [p for _, me, p in s.asked if me == "eth_call" and p[0]["data"].startswith(s.sel)]
    assert calls == [[{"from": s.m.OWNER, "to": CTR, "data": s.input()["data"]}, "latest", want]] and by["eth_estimateGas"][2] == want
    assert json.dumps(want)[1:-1] in json.dumps(by["eth_simulateV1"])
    assert {ch for ch, _, _ in s.asked} == {C} and not any("send" in me.lower() or "sign" in me.lower() for _, me, _ in s.asked)
    assert not s.m.LEDGER.exists() and not (s.tmp / "live" / "ai_pending.json").exists() and not s.m._INFLIGHT


def test_from_the_unit_through_the_board_to_the_sender(s, monkeypatch):
    """単位が置いた練習の入力は、成績表（runner の足し方）を通って、そのまま送る係の練習に使える。本物の依頼と累計には何も足されない。"""
    u, r, sb = MODS[LIVE], runner(), {"totals": {}, "latest": {}}
    monkeypatch.setattr(u, "RUNNER_CTX", {"alert": False}, raising=False)
    w = Chain(u, monkeypatch)
    st, f = ready(w)
    f.result(10)
    for _ in range(2):                                            # 結果を置く回と、その次の回（置いた物は残る）
        r.merge(sb, r.sanitize(LIVE, ROOT / "bots" / LIVE, json.loads(json.dumps(u.step(st)))))
    assert "intents" not in sb["latest"] and not any(sb["totals"].get(k) for k in ("opportunities", "positive", "positive_verified", "est_net_usd", "errors")), sb["totals"]
    s.put(sb["latest"]["practice"])
    assert s.m.practice_stock_once() == 1
    v = s.saved()["units"][f"{LIVE}@{C}"]
    assert v["safe"] == 1, v["last"]
    call = next(p for _, me, p in s.asked if me == "eth_call" and p[0]["data"].startswith(s.sel))
    assert call[0]["to"] == CTR and call[0]["data"] == sb["latest"]["practice"][0]["data"] and call[2] == {WETH: {"stateDiff": {KEY: "0x%064x" % (HAVE + ADD)}}}


def test_chains_where_no_contract_is_planned_are_skipped(s):
    """契約を置くのは live.yaml に書いたチェーンだけ。ほかのチェーンの練習は単位が速さを測っているだけなので、送る係は順番を使わず、失敗にも数えない。"""
    u, d = "fb_sweep_comet", s.tmp / "bots" / "fb_sweep_comet" / "live"
    d.mkdir(parents=True)
    for f in ("Contract.sol", "live.yaml"):
        shutil.copy(ROOT / "bots" / u / "live" / f, d / f)
    (s.tmp / "live" / "ai_reviewed.json").write_text(json.dumps({LIVE: "ok", u: "ok"}))
    s.m.REG.write_text(json.dumps({LIVE: {C: CTR}, u: {"base": CTR}}))
    data = s.m.selector_of((d / "Contract.sol").read_text(encoding="utf-8"), "sweep") + "00" * 256
    s.put([])
    s.put([s.input(data=data), s.input("optimism", data=data), s.input("base", data=data)], unit=u)
    assert s.m.yaml_chains(u) == ["base"] and s.m.yaml_chains("fb_none") == []
    assert s.m.practice_stock_once() == 1 and s.m.practice_stock_once() == 0 and {c for c, _, _ in s.asked} == {"base"}
    assert set(s.saved()["units"]) == {f"{u}@base"} and "rest" not in s.saved()


def test_each_input_is_used_once(s):
    assert s.m.practice_stock_once() == 1
    n = len(s.asked)
    assert s.m.practice_stock_once() == 0 and len(s.asked) == n      # 同じ入力は 2 度流さない（読み取りも出さない）
    s.t += 5
    s.put([s.input(), s.input("optimism")])
    assert s.m.practice_stock_once() == 1 and s.m.practice_stock_once() == 1 and s.m.practice_stock_once() == 0      # 1 回に 1 つずつ
    u = s.saved()["units"]
    assert u[f"{LIVE}@{C}"]["n"] == 2 and u[f"{LIVE}@optimism"]["n"] == 1


def test_optimism_also_reads_the_crowd_like_a_real_send(s):
    s.put([s.input("optimism")])
    assert s.m.practice_stock_once() == 1
    v = s.saved()["units"][f"{LIVE}@optimism"]
    assert v["done"] == v["safe"] == 1 and v["r_crowd_ms"]["n"] == 1 and "eth_feeHistory" in [me for _, me, _ in s.asked]
    s.t += 5
    s.over["eth_feeHistory"] = RuntimeError("no such method")
    s.put([s.input("optimism")])
    s.m.practice_stock_once()
    last = s.saved()["units"][f"{LIVE}@optimism"]["last"]
    assert last["safe"] and "no such method" in last["crowd_err"]      # 本番と同じ：混み具合が読めなくても、今までの値段のまま進む


def test_rests_when_anything_real_is_going_on(s, monkeypatch):
    m, key = s.m, f"{LIVE}@{C}"
    s.put([s.input()], [{"chain": "base", "data": "0x12", "why": "x"}])
    assert m.practice_stock_once() == 0
    s.put([s.input()])
    m.REG.write_text(json.dumps({LIVE: {C: CTR}, "fb_liq_moonwell_base": {"base": CTR}}))
    s.put({}, [{"chain": "base", "data": "0x12", "why": "x"}], "fb_liq_moonwell_base")      # ほかの単位の本物の依頼でも休む
    assert m.practice_stock_once() == 0 and "本物の依頼がある" in m._PRACTICE_REST[key]
    s.put({}, [], "fb_liq_moonwell_base")
    for name, ret in (("chain_busy", lambda c: c == C), ("burst_quiet", lambda c, now=None: c == C)):
        with monkeypatch.context() as mp:
            mp.setattr(m, name, ret)
            assert m.practice_stock_once() == 0 and "番号を使っている" in m._PRACTICE_REST[key], name
    with monkeypatch.context() as mp:
        mp.setattr(m, "only_units", lambda: frozenset({"fb_other"}))
        assert m.practice_stock_once() == 0 and "動かす一覧に無い" in m._PRACTICE_REST[key]
    s.put([s.input(t=time.time() - 1000)])
    assert m.practice_stock_once() == 0 and "入力が古い" in m._PRACTICE_REST[key]
    for bad in ({}, [], [None, 3], "x"):
        s.put(bad)
        assert m.practice_stock_once() == 0
    assert not s.asked and s.saved() == {}      # 休んでいる間は 1 回も読まない
    s.put([s.input()])
    assert m.practice_stock_once() == 1 and "rest" not in s.saved()


def test_failures_keep_the_reason_and_the_stage(s, monkeypatch):
    m, key = s.m, f"{LIVE}@{C}"

    def go(**k):
        s.t += 1
        s.put([s.input(**k)])
        assert m.practice_stock_once() == 1
        v = s.saved()["units"][key]
        assert v["fails"][-1] == v["last"] and v["last"]["why"], v["last"]
        return v["last"]
    s.over["eth_call"] = RuntimeError("execution reverted: SwapShort")
    x = go()
    assert x["at_stage"] == "試算" and "SwapShort" in x["why"] and x["fail_ms"] >= 0 and "total_ms" not in x
    s.over = {"eth_estimateGas": RuntimeError("state overrides are not served")}
    assert go()["at_stage"] == "ガスの見積もり"
    s.over = {"eth_getBlockByNumber": RuntimeError("timed out")}
    assert go()["at_stage"] == "手数料・値段・残高"
    # 換金できないトークンが残る：閉じ込めの確認が断る（守りはゆるめない）
    stuck = {"address": "0x" + "77" * 20, "topics": [m.T_TRANSFER, "0x" + pad("0x" + "99" * 20).hex(), "0x" + pad(m.OWNER).hex()], "data": hex(E18)}
    s.over = {"eth_simulateV1": [{"calls": [{"status": "0x1", "logs": [stuck]}]}]}
    x = go()
    assert x["safe"] is False and "77" * 4 in x["why"] and "total_ms" in x
    s.over = {"eth_getBlockByNumber": {"baseFeePerGas": hex(3 * 10 ** 9)}}      # 急落の日の値段：1 回の上限を超える
    x = go()
    assert x["at_stage"] == "上限と払う値段" and "ガス代の上限" in x["why"] and x["cost_usd"] > 5
    s.over = {}
    assert "entry でない" in go(data="0xdeadbeef" + "00" * 32)["why"]
    assert "在庫の書き方" in go(stock={"token": "0x12", "holder": COMET, "slot": 51, "add": "1"})["why"]
    with monkeypatch.context() as mp:
        mp.setattr(m, "gate", lambda unit, b=None: (False, ["単位が止まっている"], None))
        assert "単位が止まっている" in go()["why"]
    m.REG.write_text(json.dumps({LIVE: {"base": CTR}}))
    assert "契約が無い" in go()["why"]
    v = s.saved()["units"][key]
    assert v["n"] == 9 and v["safe"] == 0 and len(v["fails"]) == 5


def test_stock_override_is_only_the_balance(s):
    over = s.m.stock_over(C, s.input()["stock"])
    assert over == {WETH: {"stateDiff": {KEY: "0x%064x" % (HAVE + ADD)}}}
    for bad in ({"token": "x"}, {"holder": COMET + "00"}, {"slot": -1}, {"add": "0"}, {"add": str(2 ** 200)}):
        with pytest.raises(ValueError):
            s.m.stock_over(C, {**s.input()["stock"], **bad})
    # Moonwell の形（残高と、市場の帳簿の現金）は前のまま
    cash = {"token": WETH, "holder": COMET, "slot": 51, "amount": "5"}
    assert s.m.practice_over(cash) == {WETH: {"stateDiff": {KEY: "0x%064x" % 5}}, COMET: {"stateDiff": {"0x%064x" % 20: "0x%064x" % 5}}}


def test_moonwell_practice_and_its_record_are_unchanged(s, monkeypatch):
    """Moonwell の練習は、前と同じ道（混み具合・払う値段の決め直しは通さない）・同じ項目のまま。"""
    m, u = s.m, "fb_liq_moonwell_base"
    m.REG.write_text(json.dumps({u: {"base": CTR}}))
    s.put({"chain": "base", "data": "0x1234", "cash": {"token": WETH, "holder": COMET, "slot": 51, "amount": "5"}}, unit=u)
    monkeypatch.setattr(m, "fee_plan", deny("fee_plan"))
    monkeypatch.setattr(m, "crowd_read", deny("crowd_read"))
    monkeypatch.setattr(m, "no_trap_check", lambda *a: (True, "", 1.0))
    monkeypatch.setattr(m, "sim_early", lambda *a: None)
    assert m.practice_once() == 1
    d = s.saved()
    assert set(d) == {"updated", "v", "recover_ms", "price_site_ms", "kms_ping_ms", "fast_v", "hot_age_ms", "units"} and set(d["units"]) == {u}
    assert set(d["units"][u]) == {"n", "done", "safe", "total_ms", "quote_ms", "trap_ms", "build_ms", "r_call_ms", "r_gas_ms", "r_fee_ms", "r_px_ms", "r_bal_ms", "r_nonce_ms", "r_sim_ms", "last"}
    assert set(d["units"][u]["last"]) == {"r_call_ms", "r_gas_ms", "r_fee_ms", "r_px_ms", "r_bal_ms", "r_nonce_ms", "quote_ms", "trap_ms", "build_ms", "total_ms", "safe", "net_usd"}
    s.put([])                                                     # 割引買いの入力が無ければ、Moonwell のほうには何も足されない
    assert m.practice_stock_once() == 0 and set(s.saved()["units"]) == {u}


def test_the_two_practices_keep_apart(s, monkeypatch):
    """Moonwell は 45 秒ごとのまま。割引買いは、そのちょうど間。直前から送る道の練習は、Moonwell の後に始めるだけ。停止スイッチ・番号を使っている間は、どれも休む。"""
    m = s.m
    now, log, stop = [1000.0], [], {"n": 0}

    class Clock:
        @staticmethod
        def time():
            return now[0]

        @staticmethod
        def sleep(x):
            stop["n"] += 1
            if stop["n"] > 16:                                    # 1 回りで 4 つ × 4 回り
                raise SystemExit
            now[0] += x
    monkeypatch.setattr(m, "time", Clock)
    monkeypatch.setattr(m, "burst_quiet", lambda c, t=None: 1100 < now[0] < 1150)
    monkeypatch.setattr(m, "practice_once", lambda: log.append(("moonwell", now[0])))

    def stock():
        log.append(("stock", now[0]))
        now[0] += 1.5                                             # 割引買いの練習にかかった時間は、Moonwell の間隔に足されない
        raise RuntimeError("x")                                   # 失敗しても続く
    monkeypatch.setattr(m, "practice_stock_once", stock)
    monkeypatch.setattr(m, "moon_practice_start", lambda: log.append(("直前から", now[0])))
    monkeypatch.setattr(m, "wait_practice", lambda: log.append(("予約", now[0])))      # 01-01：Base の予約の練習も、Moonwell の後に始めるだけ
    with pytest.raises(SystemExit):
        m._practice_loop()
    want = [("stock", 22.5), ("moonwell", 45.0), ("直前から", 45.0), ("予約", 45.0)]      # 2 回り目の終わり（1100〜1150）は休む
    assert log == [(k, 1000 + t) for t0 in (0, 45, 135) for k, t in ((k, t0 + t) for k, t in want)]
    log.clear()
    stop["n"] = 0
    m.KILL.write_text("")
    with pytest.raises(SystemExit):
        m._practice_loop()
    assert log == []


def test_it_rests_while_the_moonwell_volley_practice_is_still_running(s, monkeypatch):
    """直前から送る道の練習は別の糸で動く。口が遅くて 22.5 秒後もまだ動いていれば、割引買いはその回だけ休む（同じ時に読むと、読み取りの枠を取り合って両方が遅く出る）。"""
    m, key, go = s.m, f"{LIVE}@{C}", threading.Event()
    th = threading.Thread(target=go.wait, args=(20,), daemon=True)
    th.start()
    monkeypatch.setattr(m, "_MOON", {"th": th, "go": time.time() - m.PRACTICE_SEC / 2, "at": 0.0, "why": "", "why_at": 0.0})
    s.put([s.input()])
    assert m.practice_stock_once() == 0 and "直前から送る道の練習" in m._PRACTICE_REST[key] and not s.asked and s.saved() == {}
    m._MOON["go"] = time.time() - m.PRACTICE_SEC - 1              # 止まったままの糸は、いつまでも待たない
    assert m.practice_stock_once() == 1 and key not in m._PRACTICE_REST
    s.t += 5
    s.put([s.input()])
    m._MOON["go"] = time.time()
    assert m.practice_stock_once() == 0
    go.set()
    th.join(5)
    assert m.practice_stock_once() == 1 and s.saved()["units"][key]["safe"] == 2 and "rest" not in s.saved()      # 休んだ入力は、終わった後に通す


def test_landing_for_arbitrum_and_optimism(s, monkeypatch):
    """送ってからブロックに入るまで（計測だけ）：Arbitrum は 0.25 秒刻み、Optimism は時刻のまま。知らないチェーンは空。"""
    ts = {100: 50, 101: 50, 102: 51, 103: 51, 104: 51, 105: 51}
    monkeypatch.setattr(s.m, "rpc", lambda c, me, p: {"timestamp": hex(ts[int(p[0], 16)])})
    rec = {"blockNumber": hex(105), "transactionIndex": "0x1"}
    assert s.m.landing(C, rec, 50.0, 51.0) == {"land_after_send_ms": 750, "land_after_intent_ms": 1750, "tx_index": 1}
    ts = {100 + i: 50 + 2 * i for i in range(6)}
    assert s.m.landing("optimism", rec, 59.0, 59.4)["land_after_send_ms"] == 600
    assert s.m.landing("polygon", rec, 0, 0) == {}
