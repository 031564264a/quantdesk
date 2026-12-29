"""live/early.py の「LP を担保にする貸し借り」：利息だけで割れる時刻に合わせて 1 本だけ送る（12-25 15:09 オーナー許可、fb_liq_impermax_base だけ）。
前半はネットワークなし。後半は anvil に、まねの貸し借り・組・Morpho と、共有の実行契約そのもの（live/shared/Executor.sol）を置き、
時計を進めるまねで見張りを最後まで動かす（anvil・solc が無ければ飛ばす）。まねの係は、送られた取引を Base と同じ決まりのブロックに本当に入れる。"""
import hashlib
import importlib.util
import json
import math
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import pytest
import requests
from eth_abi import encode

from live import ai_live
from live import early as e

ROOT = Path(__file__).resolve().parents[1]
UNIT = "fb_liq_impermax_base"
E18 = 10 ** 18
REV = json.loads((ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8"))
OWNER = ai_live.OWNER


def A(n):
    return "0x%040x" % n


WHO, EXEC = A(0xB0AB), A(0xE0E0)


def load_unit():
    spec = importlib.util.spec_from_file_location("imp_unit_early", ROOT / "bots" / UNIT / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture(autouse=True)
def clean():
    for d in (e._ROWS, e._WATCH, e._CLAIM, e._COST, e._DONE, e._LP_END):
        d.clear()


# ---------- ネットワークなし ----------

def test_only_this_unit_and_the_old_units_are_unchanged():
    assert e.LP_UNITS == {UNIT: "base"} and UNIT not in e.UNITS and len(e.UNITS) == 6 and set(e.CHAINS) == {"avalanche", "polygon"} == set(e.OFF)
    assert (e.SHARE, e.KEEP, e.GAP_SEC, e.CLAIM_SEC, e.SHORT) == (0.8, 0.97, 3600, 90, {"polygon": 0.9, "avalanche": 0.5})
    a = (2.0, 1.9, 800_000, 700_000, 250 * 10 ** 9, 10 ** 24, 0.0565, {"interest_max_usd": 10, "interest_max_gwei": {"polygon": 400000}}, "polygon", 20)
    assert e.price(*a) == (int(min(2.0 * 0.8 * 8 / 7, 1.9 * 0.97, 1.99) / 0.0565 * 1e18 / 800_000), e.price(*a)[0] - 250 * 10 ** 9, e.price(*a)[2])


def test_table_is_read_only_from_the_reviewed_version(tmp_path):
    u, t = load_unit(), e.lp_table(ai_live, UNIT, REV)
    assert t["MARKETS"] == u.MARKETS and (t["LENDER"], t["ROUTER"], t["FACTORY"]) == (u.LENDER, u.ROUTER, u.FACTORY)
    d = tmp_path / "bots" / UNIT
    d.mkdir(parents=True)
    (d / "unit.py").write_bytes((ROOT / "bots" / UNIT / "unit.py").read_bytes() + b"\n# x\n")
    api = type("X", (), {"ROOT": tmp_path})
    for rev in (REV, {}, {UNIT: "sha なし"}):
        with pytest.raises(e.NotYet, match="審査済み"):
            e.lp_table(api, UNIT, rev)


def test_calldata_is_byte_for_byte_what_the_reviewed_unit_makes():
    u, t = load_unit(), e.lp_table(ai_live, UNIT, REV)
    for i, m in enumerate(u.MARKETS):
        want = u.run_data(i, WHO, m[10], 123456789, 123456789, 77, EXEC)
        assert e.lp_data(t, m, WHO, 123456789, 77, EXEC) == "0x" + want.hex()


def test_repay_is_at_least_as_good_as_the_unit():
    u = load_unit()
    m = ("c", "b0", "b1", "v", "p", u.WETH, A(9), 18, 18, False, 0, 1414210000000000000, 1080000000000000000, 1040000000000000000, "WETH/X")
    u.MARKETS = (m,)
    k = {"xr": E18, "p": (E18, E18 // 1000), "cs": 100 * E18, "rate": (0, 0), "acc": (0, 0), "vxr": E18, "r": (50 * E18, 50_000 * E18), "ts": 100 * E18, "fee": 30}
    r = {"debt": 30 * E18, "col": 45 * E18, "xr": E18, "p": k["p"], "vxr": E18, "r": k["r"], "lp": k["ts"], "fee": 30}
    best = u.choices(0, k, (45 * E18, 30 * E18, 0), 0)[0]
    assert u.model(0, k, 0, e.lp_repay(m, r))[0] >= best[0] > 0
    assert e.lp_repay(m, {**r, "debt": 0}) == 0


LIM = {"interest_max_usd": 10, "x_per_tx_usd": 5, "interest_max_gwei": {"base": 3}, "max_gas_gwei": {"base": 2}, "n_daily_loss_usd": 20}


def bid(usd, bal=10 ** 18, gas=1_187_000, used=909_000, **kw):
    lim = {**LIM, "interest_max_usd": 5, **kw}
    return e.price(usd, usd * e.LP_FLOOR, gas, used, 5 * 10 ** 6, bal, 1556.0, lim, "base", 20, e.LP, e.LP_SHARE, 0)


def test_bid_beats_past_winners_and_always_leaves_profit():
    top, tip, worst = bid(10.76)                          # 12-25 10:17:39 と同じ大きさ。相手は 2.54 gwei
    assert 2.55e9 < tip < 3e9 and worst <= 5 and 909_000 * top / 1e18 * 1556 <= 10.76 * 0.5
    top, tip, worst = bid(3.92)                           # 09:28:59 の相手（0.40 gwei）の受け取り
    assert tip > 0.4036e9 and worst < 3.92 * e.LP_FLOOR
    with pytest.raises(e.NotYet, match="黒字にならない"):
        bid(1.0)                                          # 過去の低い方の勝者の値段を、利益の半分では出せない
    assert bid(10.76, bal=520 * 10 ** 12)[1] >= 41 * 10 ** 7      # 残高が少なければ、出せる値段で
    with pytest.raises(e.NotYet, match="残高不足"):
        bid(10.76, bal=480 * 10 ** 12)
    with pytest.raises(e.NotYet, match="上限が無い"):
        bid(10.76, max_gas_gwei={"base": 0})


def arm(now, sec, last_ok, rev=REV, to=EXEC, **kw):
    row = {"pool": "WETH/TKN", "user": WHO, "next_cross_sec": sec, "debt_usd": 2300.0, **kw}
    return e.arm_lp(ai_live, UNIT, to, {"last_ok": last_ok, "latest": {"nearest": [row]}}, lambda: 1, now, rev)


def test_arm(monkeypatch):
    monkeypatch.setattr(e.Watch, "start", lambda self: None)
    now = 1_800_000_000
    assert arm(now, None, now) == {} == arm(now, 200_000, now) == arm(now, -100, now) == arm(now, 100, now, debt_usd=4.5) == arm(now, 100, now, user="0x12")
    assert "共有の契約が無い" in arm(now, 900, now, to=None)[WHO] and "審査されていない" in arm(now, 900, now, rev={})[WHO]
    assert "審査済みの版でない" in arm(now, 900, now, rev={UNIT: "sha256:" + "0" * 64})[WHO] and not e._WATCH
    assert arm(now, 900, now)[WHO] == "割れる時刻を待っている" and len(e._WATCH) == 1
    w = e._WATCH.pop(("base", WHO))
    assert w.due == now + 900 and w.to == EXEC and w.pool == "WETH/TKN"
    e._LP_END[("base", WHO)] = now - 10
    assert "終わったばかり" in arm(now, 900, now)[WHO] and not e._WATCH


def test_normal_requests_wait_only_for_the_same_borrower():
    """いつもの依頼（割れた後）と、時刻に合わせた 1 本は、同じ人に同時に出さない。"""
    t = e.lp_table(ai_live, UNIT, REV)
    d = e.lp_data(t, t["MARKETS"][3], WHO, 5, 5, EXEC)
    assert e.claim_data(UNIT, d)[0] is True and e.claim_data(UNIT, d)[0] is True       # 見張りも送信も無ければ、何も止めない
    assert e.claim("base", WHO)
    assert e.claim_data(UNIT, d)[0] is False
    assert e.claim_data(UNIT, e.lp_data(t, t["MARKETS"][3], A(0xC0DE), 5, 5, EXEC))[0] is True
    e.release("base", WHO)
    e._WATCH[("base", WHO)] = 1
    ok, done = e.claim_data(UNIT, d)
    assert ok and not e.claim("base", WHO)                                              # いつもの依頼が先なら、時刻合わせの側が待つ
    done()
    assert e.claim("base", WHO)


# ---------- anvil ----------

def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")
# 単位の試験用のまねに、契約の accountLiquidity・動く値段・Multicall3 を足す
EXTRA = """
contract LpCollateral is MockCollateral {
    uint256 public from;            // この時刻から、値段が毎秒 1 億分の 1 ずつ動く（時間平均が動いている途中のまね）
    constructor(address u, uint256 xr) MockCollateral(u, xr) {}
    function drift(uint256 t) external { from = t; }
    function getPrices() public view override returns (uint256, uint256) {
        (uint256 a, uint256 b) = super.getPrices();
        return from == 0 || block.timestamp < from ? (a, b) : (a + a * (block.timestamp - from) / 1e8, b);
    }
    function accountLiquidity(address w) external view returns (uint256, uint256) { return short(w) ? (uint256(0), uint256(1)) : (uint256(1), uint256(0)); }
}
contract Multi {
    struct C { address a; bool f; bytes d; }
    struct R { bool ok; bytes r; }
    function getCurrentBlockTimestamp() external view returns (uint256) { return block.timestamp; }
    function aggregate3(C[] calldata c) external payable returns (R[] memory o) {
        o = new R[](c.length);
        for (uint256 i; i < c.length; i++) (o[i].ok, o[i].r) = c[i].a.call(c[i].d);
    }
}
"""


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


@pytest.fixture(scope="module")
def node(tmp_path_factory):
    if not (ANVIL and SOLC):
        pytest.skip("anvil/solc が無い")
    src = (ROOT / "bots" / UNIT / "contracts" / "test" / "Mocks.sol").read_text(encoding="utf-8").replace(
        "function getPrices() external view returns", "function getPrices() public view virtual returns")
    # 送る係はお金の出入りをログで数えるので、まねの通貨にも Transfer を出させる
    for old, new in (("    uint256 public totalSupply;\n", "    uint256 public totalSupply;\n    event Transfer(address indexed a, address indexed b, uint256 n);\n"),
                     ("totalSupply += a; }", "totalSupply += a; emit Transfer(address(0), to, a); }"), ("totalSupply -= a; }", "totalSupply -= a; emit Transfer(f, address(0), a); }"),
                     ("balanceOf[to] += a; return true; }", "balanceOf[to] += a; emit Transfer(msg.sender, to, a); return true; }"),
                     ("        balanceOf[to] += a;\n        return true;", "        balanceOf[to] += a;\n        emit Transfer(f, to, a);\n        return true;")):
        assert src.count(old) == 1
        src = src.replace(old, new)
    p = tmp_path_factory.mktemp("sol") / "M.sol"
    p.write_text(src + EXTRA, encoding="utf-8")
    arts = {**solc_json(p), "SharedExecutor": solc_json(ROOT / "live" / "shared" / "Executor.sol")["SharedExecutor"]}
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    pr = subprocess.Popen([ANVIL, "--port", str(port), "--silent", "--base-fee", "5000000"])
    url, ses = f"http://127.0.0.1:{port}", requests.Session()

    def rpc(m, *a):
        j = ses.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": list(a)}, timeout=20).json()
        if "error" in j:
            raise RuntimeError(json.dumps(j["error"]))
        return j["result"]
    for _ in range(100):
        try:
            rpc("eth_chainId")
            break
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    yield rpc, arts
    pr.terminate()


class Clock:
    def __init__(self, t):
        self.t = t

    def time(self):
        return self.t

    def sleep(self, s):
        self.t += max(0.0, s)


SEAL, REACH = 0.13, 0.09      # T と書かれる最初のブロックが出来上がる時刻（T の何秒前か。12-25 の測定）・送ってから届くまで（推定）


class World:
    """Base のまね：1 秒に 5 ブロック（ここでは 1 秒に 1 つだけ本当に掘る）。ai_live のうち early が使う分だけを、本物のお金の計算で返す。"""
    CASH, PROBE_FIRST = ai_live.CASH, ai_live.PROBE_FIRST
    jload, jload_strict, jsave, jsave_atomic = map(staticmethod, (ai_live.jload, ai_live.jload_strict, ai_live.jsave, ai_live.jsave_atomic))
    cash_delta, _net_usd, _sim_at, _retry, _reviewed = map(staticmethod, (ai_live.cash_delta, ai_live._net_usd, ai_live._sim_at, ai_live._retry, lambda: REV))
    jst = staticmethod(lambda t=None: "t")

    def __init__(self, tmp, node, monkeypatch):
        self.call, arts = node
        self.lock, self.k, self.sent, self.hook = threading.RLock(), {"npx": 1566.0, "others": 0.0, "quiet": False, "fail": ()}, [], None
        self.snap = self.call("evm_snapshot")
        self.dev = self.call("eth_accounts")[0]
        (tmp / "live").mkdir()
        self.ROOT, self.OUT, self.KILL, self.SWITCH, self.OWNER = tmp, tmp / "ai_live.json", tmp / "KILL", tmp / "SWITCH", OWNER
        self.SWITCH.write_text("")
        self.led = {"d": {"loss_usd": 0.0, "sent": 0}}
        t0 = int(self.call("eth_getBlockByNumber", "latest", False)["timestamp"], 16)
        d = lambda n, ty=(), a=(): self.tx({"data": "0x" + arts[n]["bin"] + encode(list(ty), list(a)).hex()})["contractAddress"].lower()  # noqa: E731
        self.x, morpho = d("Token"), d("MockMorpho")
        # 現金は本当の WETH の番地に置く（換金できるお金の表 CASH は本物のまま使う）
        self.w = "0x4200000000000000000000000000000000000006"
        self.call("anvil_setCode", self.w, "0x" + arts["Token"]["bin-runtime"])
        self.call("anvil_setCode", e.LP_MULTI, "0x" + arts["Multi"]["bin-runtime"])
        self.pair = d("MockPair", ["address", "address"], [self.w, self.x])
        router, fac = d("MockRouter", ["address"], [self.pair]), d("MockFactory")
        self.vault = d("MockVault", ["address", "uint256"], [self.pair, 2 * E18])
        self.coll = d("LpCollateral", ["address", "uint256"], [self.vault, 3 * E18 // 2])
        # 借金 12 → 1 秒に 100 万分の 1 ずつ増える。担保は、始めから 300 秒あまりで割れる枚数
        self.b0, self.b1 = d("MockBorrowable", ["address", "address", "uint256"], [self.w, self.coll, 10 ** 12]), d("MockBorrowable", ["address", "address", "uint256"], [self.x, self.coll, 0])
        for tok, to, n in ((self.w, morpho, 1000), (self.w, self.pair, 50), (self.x, self.pair, 50_000)):
            self.mint(tok, to, n * E18)
        self.t(self.pair, "sync()")
        for tok, to, n in ((self.pair, self.vault, 40), (self.pair, A(0xDEAD), 60), (self.vault, self.coll, 20)):
            self.mint(tok, to, n * E18)
        self.t(self.coll, "set(uint256,uint256,address,address)", E18 // 2, E18 // 2000, self.b0, self.b1)
        self.t(self.b0, "setDebt(address,uint256)", WHO, 12 * E18)
        need = 12 * E18 // 2 * 1414210000000000000 // E18 * 1080000000000000000 // E18
        t1 = int(self.call("eth_getBlockByNumber", "latest", False)["timestamp"], 16)
        self.mint(self.coll, WHO, need * (10 ** 6 + (t1 - t0) + 400) // 10 ** 6 * 2 // 3)
        self.ex = d("SharedExecutor", ["address"], [OWNER])
        self.call("anvil_setBalance", OWNER, hex(10 ** 18))
        self.call("anvil_impersonateAccount", OWNER)
        now = int(self.call("eth_getBlockByNumber", "latest", False)["timestamp"], 16)
        self.clock, self.now_stamp = Clock(now + 1.0), now
        self.m = (self.coll, self.b0, self.b1, self.vault, self.pair, self.w, self.x, 18, 18, False, 0, 1414210000000000000, 1080000000000000000, 1040000000000000000, "WETH/X")
        self.table = {"MARKETS": (self.m,), "LENDER": morpho, "ROUTER": router, "FACTORY": fac}
        monkeypatch.setattr(e, "time", self.clock)
        monkeypatch.setattr(e, "lp_table", lambda *a: self.table)
        monkeypatch.setattr(ai_live, "rpc", self.rpc)
        monkeypatch.setattr(ai_live, "native_usd", self.native_usd)
        monkeypatch.setattr(ai_live, "_llama_usd", lambda key: self.k["npx"])
        monkeypatch.setattr(ai_live, "_DEC", {("base", self.w): 18})
        look = e.lp_look                       # 答えを待つ上限は本当の時計で測るので、込み合った機械でも落ちないように延ばす
        monkeypatch.setattr(e, "lp_look", lambda *a: look(*a[:-1], a[-1] + self.k.get("wait", 20)))
        self.opens = self.true_open(now, now + 2000)

    # --- 鎖 ---
    def tx(self, d, frm=None):
        r = self.receipt(self.call("eth_sendTransaction", {"from": frm or self.dev, "gas": hex(8_000_000), **d}))
        assert r["status"] == "0x1"
        return r

    def receipt(self, h):
        """anvil は番号を返した後に掘り終えることがあるので、本当の時計で少し待つ。"""
        for _ in range(200):
            r = self.call("eth_getTransactionReceipt", h)
            if r:
                return r
            time.sleep(0.02)

    def t(self, to, sig, *args):
        return self.tx({"to": to, "data": "0x" + e._fn(sig, *args).hex()})

    def mint(self, tok, to, n):
        self.t(tok, "mint(address,uint256)", to, n)

    def bal(self, tok, who):
        return int(self.call("eth_call", {"to": tok, "data": "0x" + e._fn("balanceOf(address)", who).hex()}, "latest"), 16)

    def true_open(self, lo, hi):
        while hi - lo > 1:
            mid = (lo + hi) // 2
            lo, hi = (lo, mid) if e.lp_read(self, "base", self.table, self.m, WHO, mid)["short"] else (mid, hi)
        return hi

    def catch_up(self):
        """時計に合わせて、最新のブロックの時刻を進める。"""
        s = math.floor(self.clock.t + SEAL)
        if s > self.now_stamp:
            self.call("evm_setNextBlockTimestamp", s)
            self.call("evm_mine")
            self.now_stamp = s

    def later(self, to, sig, *args):
        """相手や借り手の取引：その時の時計のブロックに入れる。"""
        self.catch_up()
        self.call("evm_setNextBlockTimestamp", self.now_stamp)
        self.t(to, sig, *args)

    def rpc(self, chain, method, p, timeout=0):
        if method == "qd_warm":
            return 1
        with self.lock:
            if self.hook:
                self.hook(self, method, p)
            if method in self.k["fail"]:
                raise RuntimeError("timeout")
            self.catch_up()
            if method == "eth_sendRawTransaction":
                tx = p[0]
                assert self.sent == []
                self.sent.append((self.clock.t, tx))
                sealed = math.ceil((self.clock.t + REACH + SEAL) * 5 - 1e-6) / 5 - SEAL        # 届いた後に、最初に出来上がるブロック
                stamp = max(math.floor(sealed + SEAL + 1e-6), self.now_stamp)
                self.clock.t = sealed
                self.call("evm_setNextBlockTimestamp", stamp)
                h = self.call("eth_sendTransaction", {"from": OWNER, "to": tx["to"], "data": tx["data"], "gas": hex(tx["gas"]), "maxFeePerGas": hex(tx["top"]), "maxPriorityFeePerGas": hex(tx["tip"])})
                self.now_stamp, self.landed = stamp, stamp
                return h
            return self.call(method, *p)

    # --- ai_live のまね ---
    def native_usd(self, chain):
        return self.k["npx"]

    def load_limits(self):
        return LIM

    def ledger(self):
        return self.led, self.led["d"]

    def save_ledger(self, led, before):
        self.led = led

    def others_loss(self):
        return self.k["others"]

    def burst_quiet(self, chain):
        return self.k["quiet"]

    def raw_tx(self, cid, nonce, signer, to, data, gas, top, tip):
        assert cid == 8453 and signer == "signer"
        return {"to": to, "data": data, "gas": gas, "top": top, "tip": tip, "nonce": nonce}

    def wait_receipt(self, chain, h, tries):
        return self.receipt(h)

    def go(self, start=100, due=0):
        """割れる start 秒前から見張りを最後まで動かす。"""
        self.clock.t = self.opens - start + 0.2
        w = e.LpWatch(self, UNIT, "base", WHO, "WETH/X", self.ex, self.opens + due, self.table, lambda: "signer")
        w.run()
        return w.log


@pytest.fixture
def world(tmp_path, node, monkeypatch):
    w = World(tmp_path, node, monkeypatch)
    yield w
    w.call("evm_revert", w.snap)


@need_evm
@pytest.mark.parametrize("due", [0, 400, -300])
def test_lands_in_the_first_open_second_and_profits(world, due):
    """ちょうど：見込みの時刻が数分ずれていても、契約に聞き直して最初の 1 秒に入る。残るのは WETH だけ。"""
    log = world.go(due=due)
    assert log.get("status") == "0x1", log
    assert world.landed == world.opens == log["opens_at"] and len(world.sent) == 1
    assert world.sent[0][0] == pytest.approx(world.opens - 0.34, abs=0.03)
    got = world.bal(world.w, OWNER)
    assert got / E18 * 1566 == pytest.approx(log["received_usd"], abs=1e-3) == pytest.approx(log["usd"], rel=0.01) and got > 0
    for tok in (world.w, world.x, world.coll, world.vault, world.pair):
        assert world.bal(tok, world.ex) == 0
    tx = world.sent[0][1]
    assert tx["gas"] * tx["top"] / 1e18 * 1566 <= min(5, log["usd"] * e.LP_FLOOR) and log["gas_usd"] < log["received_usd"]
    assert world.led["d"]["landed"] == 1 and json.loads((world.ROOT / "live" / "ai_early.json").read_text())["fired"].keys() == {f"base|{WHO}"}
    assert not e._CLAIM and not e._COST


@need_evm
@pytest.mark.parametrize("lead,status,off", [(0.60, "0x0", -1), (0.34, "0x1", 0), (-0.75, None, None)])
def test_too_early_just_right_too_late(world, monkeypatch, lead, status, off):
    """早すぎれば取り消しでガス代だけ。遅すぎれば、もう割れているので送らない。"""
    monkeypatch.setitem(e.LP, "lead", lead)
    log = world.go()
    assert log.get("status") == status, log
    if status is None:
        assert "もう割れている" in log["skipped"] and not world.sent
        return
    assert world.landed == world.opens + off
    if status == "0x0":
        tx = world.sent[0][1]
        assert 0 < log["gas_usd"] < tx["gas"] * tx["top"] / 1e18 * 1566 / 2 and world.led["d"]["reverted"] == 1 and world.bal(world.w, OWNER) == 0


def none(world, text, **kw):
    log = world.go(**kw)
    assert not world.sent and text in log["skipped"], log
    assert world.led["d"]["sent"] == 0 and not e._CLAIM
    return log


def once(when, act):
    """時計が when を過ぎた最初の読み取りの前に act を 1 回だけ。"""
    done = []

    def hook(w, method, p):
        if not done and w.clock.t >= when:
            done.append(1)
            act()
    return hook


@need_evm
@pytest.mark.parametrize("before,up", [(30.0, 10 ** 11), (30.0, -10 ** 11), (1.5, -10 ** 6), (0.79, -10 ** 6), (0.79, 10 ** 6)])
def test_price_moved(world, before, up):
    """担保の値段が動いたら、早く割れる向きでも遅く割れる向きでも送らない（続けて同じ値でない）。最後の試算の直前（0.79 秒前）でも止まる。"""
    world.hook = once(world.opens - before, lambda: world.later(world.coll, "set(uint256,uint256,address,address)", E18 // 2 + up, E18 // 2000, world.b0, world.b1))
    log = none(world, "もう割れている")
    assert up > 0 or log.get("price_moves", 0) >= 1, log


@need_evm
def test_price_still_averaging_is_not_trusted(world):
    """時間平均が動いている途中（毎秒変わる）は、割れる時刻が読めても送らない。"""
    world.later(world.coll, "drift(uint256)", world.now_stamp - 100)
    world.opens = world.true_open(world.now_stamp, world.now_stamp + 2000)
    log = none(world, "もう割れている")
    assert log["unsteady"] and log["price_moves"] > 3


@need_evm
@pytest.mark.parametrize("before", [40.0, 0.79])
def test_repaid(world, before):
    world.hook = once(world.opens - before, lambda: world.later(world.b0, "setDebt(address,uint256)", WHO, 2 * E18))
    none(world, "まだ割れない")


@need_evm
def test_someone_else_took_it(world):
    """他人が先に取った（最後の試算の前に、借金が減って健全に戻った）。"""
    def take():
        world.later(world.b0, "setDebt(address,uint256)", WHO, 9 * E18)
    world.hook = once(world.opens - 0.79, take)
    none(world, "まだ割れない")


@need_evm
def test_lost_in_the_same_block_costs_only_gas(world):
    """同じ秒のブロックで相手が前に入ったら、取り消しでガス代だけ。"""
    def first(w, method, p):
        if method == "eth_sendRawTransaction":
            w.hook = None
            w.later(w.b0, "setDebt(address,uint256)", WHO, 9 * E18)
    world.hook = first
    log = world.go()
    assert log["status"] == "0x0" and 0 < log["gas_usd"] < log["usd"] and world.bal(world.w, OWNER) == 0
    assert world.led["d"]["loss_usd"] == pytest.approx(log["gas_usd"])
    assert e.fired_at(world, "base", WHO) > 0            # 同じ人への 2 本目は 1 時間出さない（下の試験）


@need_evm
def test_second_one_waits_an_hour(world):
    e.mark_fired(world, "base", WHO, world.opens - 600)
    none(world, "もう 1 本出した")


@need_evm
@pytest.mark.parametrize("method,text", [("eth_simulateV1", "儲けの出る返済額が無い"), ("eth_getBalance", "確かめられない"), ("eth_getTransactionCount", "確かめられない")])
def test_unreadable_is_not_sent(world, method, text):
    world.k["fail"] = (method,)
    none(world, text)


@need_evm
def test_last_look_failure_is_not_sent(world):
    """最後の試算だけが読めない：その秒は送らない。"""
    def hook(w, method, p):
        if method == "eth_call" and w.clock.t > w.opens - 0.95:
            raise RuntimeError("timeout")
    world.hook = hook
    none(world, "確かめられない")


@need_evm
def test_slow_last_look_is_not_sent(world):
    """最後の試算が遅れて、送る時刻を過ぎた。"""
    def hook(w, method, p):
        if method == "eth_call" and w.opens - 0.85 < w.clock.t < w.opens - 0.2:
            w.clock.t += 0.2
    world.hook = hook
    log = world.go()
    assert not world.sent and log["skipped"], log


@need_evm
def test_trapped_token_is_not_sent(world, monkeypatch):
    """換金できるお金でない通貨が残るなら送らない。"""
    real = world._sim_at

    def sim(chain, to, data, at, gas=None):
        logs, used = real(chain, to, data, at, gas)
        top = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
        return logs + [{"address": world.x, "topics": [ai_live.T_TRANSFER, top(A(9)), top(OWNER)], "data": "0x1"},
                       {"address": world.w, "topics": [ai_live.T_TRANSFER, top(A(9)), top(OWNER)], "data": hex(E18)}], used
    monkeypatch.setattr(world, "_sim_at", sim, raising=False)
    none(world, "閉じ込め")


@need_evm
@pytest.mark.parametrize("what", ["kill", "switch", "daily", "quiet", "balance", "reviewed"])
def test_guards(world, monkeypatch, what):
    """見張りの途中・送る直前に入った止めも効く。"""
    text = {"kill": "停止スイッチ", "switch": "停止スイッチ", "daily": "黒字にならないか、上限", "quiet": "番号を譲る", "balance": "残高不足", "reviewed": "審査済み"}[what]
    if what == "kill":
        world.hook = once(world.opens - 0.8, lambda: world.KILL.write_text(""))
    elif what == "switch":
        world.SWITCH.unlink()
    elif what == "daily":
        world.k["others"] = 19.9
    elif what == "quiet":
        world.k["quiet"] = True
    elif what == "balance":
        world.call("anvil_setBalance", OWNER, hex(10 ** 14))
    else:
        def changed(*a):
            raise e.NotYet("unit.py が審査済みの版でない")
        monkeypatch.setattr(e, "lp_table", changed)
    none(world, text)


@need_evm
def test_claimed_by_the_normal_path(world):
    e._CLAIM[("base", WHO)] = world.opens - 5
    log = world.go()
    assert not world.sent and "結果を待っている" in log["skipped"]


def test_execute_hands_the_board_to_arm(tmp_path, monkeypatch):
    """送る係の本物の execute が、成績表の nearest を渡す。止まっても他の単位は送れる。"""
    src = (ROOT / "live" / "ai_live.py").read_text(encoding="utf-8")
    a, b, c = src.index("ok, probs, cfg = gate(unit, b)\n        if not ok:\n            report[\"skipped\"][unit] = \"gate"), src.index("if unit in early.LP_UNITS:"), src.index("gap = SEND_GAP_OK.get(unit, SEND_GAP_LIQ if")
    assert a < src.index("INTENT_MAX_AGE:", a) < b < c


def test_reviewed_unit_is_untouched():
    sha = hashlib.sha256((ROOT / "bots" / UNIT / "unit.py").read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    assert sha == "fbe0934c54e265a78e7ed1e2c6f51ab1e8c0ed0405720ae147116b1879015bce" and "sha256:" + sha in REV[UNIT]
