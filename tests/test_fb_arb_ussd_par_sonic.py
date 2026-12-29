"""bots/fb_arb_ussd_par_sonic のテスト。前半はネットワークなし。後半は anvil に、本物の共有の実行契約（live/shared/Executor.sol）と、
関数・お金の動く順番が本物と同じ窓口・池（contracts/test/Mocks.sol）を置き、単位の step と、単位が作った依頼の両方を実際に動かす（anvil・solc が無ければ飛ばす）。"""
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
import yaml
from eth_abi import decode, encode

UNIT = "fb_arb_ussd_par_sonic"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18, E6 = 10 ** 18, 10 ** 6
HTTP = requests.Session()


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")


@pytest.fixture
def u():
    spec = importlib.util.spec_from_file_location(UNIT + "_t", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.LOOP_SEC = m.LOOK_GAP = 0          # 1 回の step で 1 度だけ見る
    return m


def new_res():
    return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "sim_positive_now": 0, "fail_kind": {}}


def all_plans(u):
    return [(k, v, f, x, h, y) for k in ("burn", "mint") for v, f in u.WAYS for x, h in u.EXITS for y in u.SC_POOLS]


def flat(u, steps):
    """手順を、呼び返しの中の手順まで全部並べる。"""
    for s in steps:
        yield s
        if s[1] != u.Z:
            inner = decode(["address", "bool", "int256", "uint160", "bytes"], s[4][4:])[4]
            if inner:
                yield from flat(u, decode([u.STEP + "[]"], inner)[0])


# ---------- ネットワークなし ----------

def test_gate_and_manifest(u):
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert u.INTERVAL_SEC == 30 and u.ENABLED is True and u.NAME == UNIT and u.RELAY == "http://127.0.0.1:8545/paper/sonic"
    assert re.findall(r"https?://[^\s\"'）]+", src) == [u.RELAY]                       # 中継の paper のほかに、つなぐ先を持たない
    assert yaml.safe_load((UNITDIR / "live" / "live.yaml").read_text(encoding="utf-8")) == {"guarantor": "atomic_revert", "entry": "run", "shared": "executor", "chains": ["sonic"]}
    assert not (UNITDIR / "live" / "Contract.sol").exists()
    m = yaml.safe_load((UNITDIR / "manifest.yaml").read_text(encoding="utf-8"))
    assert m["name"] == UNIT and m["chain"] == u.CHAIN == "sonic" and m["enabled"] is True and m["interval_sec"] == u.INTERVAL_SEC and m["balance_usd"] == 0
    assert "0x3ed0f3f7b5c2bb6e5d0613ecf1efa0c35da9ad2e8478101ab9e8e321aedb4e11" in m["earner_evidence"]
    assert u.USDC in ai_live.CASH["sonic"] and set(ai_live.CASH["sonic"]) <= {u.USDC, u.WS, u.WETH}
    assert ai_live.selector_of((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()


def test_only_reads_mined_blocks(u):
    """使う読み取りは 6 種類だけ（eth_getBlockByNumber は、相手の取引が入ったブロックの時刻を読むだけ）。待っている取引（pending・mempool）は読まない。送信の口も無い。"""
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert set(re.findall(r'"(eth_\w+)"', src)) == {"eth_call", "eth_gasPrice", "eth_estimateGas", "eth_getLogs", "eth_getTransactionReceipt", "eth_getBlockByNumber"}
    assert not re.search(r'"pending"|newPending|txpool', src)


def test_every_cycle_only_touches_fixed_addresses(u):
    """全部の道で：呼ぶ先は固定の番地だけ／呼び返してよいのは、その手順で呼ぶ v3 型の池だけ／承認は今持っている額ちょうどだけ・相手は窓口と Curve だけ。"""
    me = "0x" + "c1" * 20
    v3s = {f for _, _, _, fs in u.VENUES.values() for f in fs} | set(u.SC_POOLS) | {u.FS} | {p for k, p, *_ in u.VENUES.values() if k == "v3"}
    lbs = {p for k, p, *_ in u.VENUES.values() if k == "lb"}
    toks = {u.USDC, *u.SWEEP}
    assert not v3s & lbs and all(re.fullmatch(r"0x[0-9a-f]{40}", a) for a in v3s | lbs | toks | {u.WIN, u.CRV})
    for p in all_plans(u):
        d = u.run_data(u.cycle(p, 100, me), 7)
        steps, out, low, sweep = decode([u.STEP + "[]", "address", "uint256", "address[]"], d[4:])
        assert d[:4].hex() == "9a3adb86" and out == u.USDC and low == 7 and list(sweep) == [u.USSD, u.FRX, u.SC, u.WS, u.WETH]
        for to, cb, bal, pos, data in flat(u, steps):
            assert to in v3s | lbs | toks | {u.WIN, u.CRV} and cb == (to if to in v3s else u.Z)
            if to in v3s:
                assert decode(["address"], data[4:36])[0] == me                         # 受け取るのは契約だけ
            elif to in toks:
                name = {u.sel("approve(address,uint256)"): "approve", u.sel("transfer(address,uint256)"): "transfer"}[data[:4]]
                who, amt = decode(["address", "uint256"], data[4:])
                assert (bal, pos, amt) == (to, 36, 0) and who in ({u.WIN, u.CRV} if name == "approve" else lbs)


def test_first_leg_and_amount(u):
    me = "0x" + "c1" * 20
    x, y = u.SC_POOLS
    f = u.VENUES["WETH"][3][1]
    for plan, pool, amt, n in ((("burn", "WETH", f, x, u.CRV, y), f, 150 * E6, 1), (("mint", "wS", u.VENUES["wS"][3][0], y, u.FS, x), y, 150 * E6, 1), (("burn", "USDC", None, x, u.CRV, y), x, -150 * E6, 2)):
        steps = u.cycle(plan, 150, me)
        assert steps[0][0] == pool and len(steps) == n and decode(["address", "bool", "int256"], steps[0][4][4:100])[2] == amt
    assert steps[1][0] == y and steps[1][2] == u.SC and steps[1][3] == 68                 # USDC の売り場で焼く時の残りの scUSD


def test_min_profit(u):
    assert u.min_profit_for(2 * E6, 1200) == E6                  # 利益の半分
    assert u.min_profit_for(25_000, 10_000) == 15_001            # ガス代の 1.5 倍
    assert u.min_profit_for(9_000, 10_000) == 9_000 and u.min_profit_for(0, 10) == 1       # 利益は超えない


def test_peak(u):
    x = (0,) + u.SIZES
    f = lambda a: 100 * a - a * a / 4                            # 頂は 200  # noqa: E731
    y = [f(a) for a in x]
    k = max(range(1, len(y)), key=lambda j: y[j])
    assert u.peak(x, y, k) == 200
    assert u.peak(x, [0, 1, 2, 3, 4, 5, 6], 6) == 600 and u.peak(x, [0, 9, 0, 0, 0, 0, 0], 1) == 20        # 端・隣が通らない：試した量のまま


def test_price_limit_stops_stable_swaps_near_par(u):
    for a, b in ((u.USDC, u.SC), (u.FRX, u.SC), (u.USSD, u.USDC)):
        par = (2 ** 96) * 10 ** ((u.DOLLAR[max(a, b)] - u.DOLLAR[min(a, b)]) / 2)
        lo, hi = sorted((u.price_limit(a, b) / par, u.price_limit(b, a) / par))
        assert lo ** 2 == pytest.approx(0.70, abs=0.01) and hi ** 2 == pytest.approx(1.30, abs=0.01) and u.price_limit(min(a, b), max(a, b)) < par
    assert {u.price_limit(u.USDC, u.WETH), u.price_limit(u.WETH, u.USDC)} == {u.SQRT_MIN, u.SQRT_MAX}


def test_plans_cover_other_venues_and_the_second_exit(u):
    x, y = u.SC_POOLS
    c05, s6f = u.VENUES["WETH"][3]
    b1b = u.VENUES["wS"][3][0]
    rows = [(.03, "wS", b1b, y, u.CRV), (.029, "wS", b1b, x, u.CRV), (.028, "wS", b1b, y, u.FS), (.02, "WETH", c05, y, u.CRV), (.01, "WETH", s6f, y, u.CRV), (.009, "USDC", None, x, u.CRV)]
    assert u.plans_of("burn", rows) == [("burn", "wS", b1b, y, u.CRV, x), ("burn", "wS", b1b, x, u.CRV, y), ("burn", "WETH", c05, y, u.CRV, x), ("burn", "WETH", s6f, y, u.CRV, x)]
    rows = [(.03, "USDC3", None, y, u.CRV), (.029, "USDC", None, y, u.CRV), (.01, "USDC3", None, x, u.CRV), (.009, "USDC", None, x, u.FS)]
    assert {p[1:4] for p in u.plans_of("burn", rows)} == {(v, None, z) for v in ("USDC", "USDC3") for z in (x, y)}


def test_win_needs_time_to_compute_and_send(u):
    """12-29 オーナー指摘：見たブロックが先なだけでは勝ちにしない。"""
    assert u.judge_take(1000.0, 1002) == "won_race"                       # 1000 + 1.5 秒より後
    assert u.judge_take(1000.0, 1001) == u.judge_take(1000.0, 1000) == u.judge_take(1000.5, 1000) == "unknown"      # 並んだかもしれない
    assert u.judge_take(1000.0, 999) == "lost_race" and u.judge_take(None, 5000) == "unknown"


def test_takes_compare_with_what_we_saw(u, monkeypatch):
    pad = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731
    me, bot = "0x" + "aa" * 20, "0x" + "bb" * 20
    logs = [{"transactionHash": h, "blockNumber": hex(b), "topics": [next(t for t, k in u.T_KIND.items() if k == kind)]} for h, b, kind in
            (("0x1", 120, "burn"), ("0x2", 121, "mint"), ("0x3", 101, "burn"), ("0x4", 122, "burn"), ("0x5", 123, "burn"))]

    def tr(tok, a, b, v):
        return {"address": tok, "topics": [u.T_TRANSFER, pad(a), pad(b)], "data": "0x" + v.to_bytes(32, "big").hex()}
    gain = [tr(u.USDC, "0x" + "dd" * 20, bot, 1_500_000), tr(u.USSD, "0x" + "dd" * 20, bot, 5 * E18), tr(u.USSD, bot, u.Z, 5 * E18)]
    swap = [tr(u.USSD, me, u.Z, 90 * E18), tr(u.FRX, u.WIN, me, 90 * E18)]                 # ただの両替：利益ではない
    asked = []

    def rpc(method, params, timeout=20):
        asked.append((method, params))
        if method == "eth_getBlockByNumber":
            return {"timestamp": hex(1000 + int(params[0], 16))}      # 120 番 = 1120 秒
        return logs if method == "eth_getLogs" else {"from": me, "to": bot if params[0] != "0x4" else u.WIN, "logs": gain if params[0] != "0x4" else swap}
    monkeypatch.setattr(u, "rpc", rpc)
    st = {"head": 130, "since": 110, "seen": [{"kind": "burn", "block": 115, "last": 119, "net": 1.0, "ready": 1117.0}]}      # 0x5 は同じ機会の 2 人目：数えない
    res = {"native_usd": 0.025}
    u.takes(st, res)
    assert st["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 1} and st["take_next"] == 131 and asked[0][1][0]["address"] == u.WIN
    assert [(x["block"], x["race"], x["ours"], x["usd"]) for x in st["last_takes"]] == [(120, "won_race", 115, 1.5), (121, "lost_race", None, 1.5), (101, "unknown", None, 1.5)]
    n = len(asked)
    u.takes(st, res)                                             # 5 分たつまで読まない
    assert len(asked) == n


def test_window_topics_are_the_erc4626_events(u):
    """証拠の取引の受領書で読んだ、窓口のログの番号。"""
    assert u.T_KIND == {"0xfbde797d201c681b91056529119e0b02407c7bb96a4a2c75c01fc9667232c8db": "burn", "0xdcbc1c05240f31ff3ad067ef1ee35ce4997762752e3a095284754544f4c709d7": "mint"}


def test_refused_rpc_is_reported_not_counted_as_calm(u, monkeypatch):
    def rpc(*a, **k):
        raise u.RpcError({"code": -32005, "message": "no capacity"})
    monkeypatch.setattr(u, "rpc", rpc)
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and "intents" not in r


def test_failure_names_are_in_the_list():
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    known = set(re.findall(r"\b[a-z]+_[a-z_]+\b", (ROOT / "agents" / "failure_codes.md").read_text(encoding="utf-8")))
    used = {x for ln in src.splitlines() if "fail(res," in ln or "return \"rpc_" in ln for x in re.findall(r'"((?:sim|rpc|race|price|no)_[a-z_]+)"', ln)}
    assert {"no_opportunity", "sim_negative", "sim_revert_route", "sim_revert_protocol", "price_unreliable", "rpc_denied"} <= used <= known


# ---------- anvil ----------

def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def _rpc(url, m, p):
    j = HTTP.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=20).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


@pytest.fixture(scope="module")
def chain():
    if not (ANVIL and SOLC):
        pytest.skip("anvil/solc が無い")
    arts = {**solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol"), "SharedExecutor": solc_json(ROOT / "live" / "shared" / "Executor.sol")["SharedExecutor"]}
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent", "--gas-limit", "100000000"])
    url = f"http://127.0.0.1:{port}"
    for _ in range(80):
        try:
            _rpc(url, "eth_chainId", [])
            break
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    yield url, arts
    p.terminate()


class Env:
    """1 WETH = 2000 ドル、1 wS = 0.025 ドル。どの池も 1 USSD = 1 ドルから始める（手数料の分だけ、どの一周も赤字）。"""

    def __init__(self, u, url, arts, mp):
        self.u, self.url, self.arts = u, url, arts
        self.me = _rpc(url, "eth_accounts", [])[0]
        t = self.tok = {n: self.d("Token") for n in ("USDC", "USSD", "FRX", "SC", "WS", "WETH")}
        self.win = self.d("Window", ("address",) * 2, (t["FRX"], t["USSD"]))
        self.t(t["USSD"], "setWindow(address)", self.win)
        self.t(t["FRX"], "mint(address,uint256)", self.win, 10 ** 6 * E18)
        crv = self.d("Curve", ("address",) * 2, (t["SC"], t["FRX"]))
        self.fund(crv, SC=10 ** 6 * E6, FRX=10 ** 6 * E18)
        v3 = lambda a, b, **k: self.fund(self.d("V3", ("address",) * 2, (t[a], t[b])), **k)  # noqa: E731
        lb = lambda x, y, **k: self.fund(self.d("LB", ("address",) * 2, (t[x], t[y])), **k)  # noqa: E731
        self.fs, self.x1, self.x2 = v3("FRX", "SC", FRX=5_000_000 * E18, SC=5_000_000 * E6), v3("USDC", "SC", USDC=20_000_000 * E6, SC=20_000_000 * E6), v3("USDC", "SC", USDC=9_000_000 * E6, SC=9_000_000 * E6)
        we, we2 = v3("USDC", "WETH", USDC=50_000_000 * E6, WETH=25_000 * E18), v3("USDC", "WETH", USDC=5_000_000 * E6, WETH=2_500 * E18)
        ws, ws2 = v3("USDC", "WS", USDC=10_000_000 * E6, WS=4 * 10 ** 8 * E18), v3("USDC", "WS", USDC=5_000_000 * E6, WS=2 * 10 ** 8 * E18)
        self.lbu, self.u3 = lb("USSD", "USDC", USSD=10_000 * E18, USDC=10_000 * E6), v3("USSD", "USDC", USSD=5_000 * E18, USDC=5_000 * E6)
        self.lbe, self.lbs = lb("WETH", "USSD", WETH=5 * E18, USSD=10_000 * E18), lb("WS", "USSD", WS=400_000 * E18, USSD=10_000 * E18)
        venues = {"USDC": ("lb", self.lbu, t["USDC"], ()), "USDC3": ("v3", self.u3, t["USDC"], ()), "WETH": ("lb", self.lbe, t["WETH"], (we, we2)), "wS": ("lb", self.lbs, t["WS"], (ws, ws2))}
        for k, v in {**t, "RELAY": url, "MULTICALL3": self.d("Multicall"), "WIN": self.win, "CRV": crv, "FS": self.fs, "VENUES": venues, "SC_POOLS": (self.x1, self.x2),
                     "WAYS": [(n, f) for n, x in venues.items() for f in (x[3] or (None,))], "EXITS": [(x, h) for x in (self.x1, self.x2) for h in (crv, self.fs)],
                     "LB_X": {self.lbu: t["USSD"], self.lbe: t["WETH"], self.lbs: t["WS"]}, "DOLLAR": {t["USDC"]: 6, t["USSD"]: 18, t["FRX"]: 18, t["SC"]: 6},
                     "SWEEP": [t["USSD"], t["FRX"], t["SC"], t["WS"], t["WETH"]], "USDC_SLOT": 0, "USSD_SLOT": 0}.items():
            mp.setattr(u, k, v)
        self.ex = self.d("SharedExecutor", ("address",), (self.me,))

    def tx(self, d):
        h = _rpc(self.url, "eth_sendTransaction", [{"from": self.me, "gas": hex(8_000_000), **d}])
        for _ in range(200):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.02)
        raise TimeoutError

    def d(self, name, types=(), args=()):
        r = self.tx({"data": "0x" + self.arts[name]["bin"] + encode(list(types), list(args)).hex()})
        assert r["status"] == "0x1", name
        return r["contractAddress"].lower()

    def t(self, to, sig, *args):
        assert self.tx({"to": to, "data": "0x" + self.u.call(sig, *args).hex()})["status"] == "0x1", sig

    def fund(self, pool, **amounts):
        for n, a in amounts.items():
            self.t(self.tok[n], "mint(address,uint256)", pool, a)
        if self.view(pool, "getTokenX()"):
            self.t(pool, "sync()")
        return pool

    def view(self, to, sig, *args):
        try:
            return int(_rpc(self.url, "eth_call", [{"to": to, "data": "0x" + self.u.call(sig, *args).hex()}, "latest"]), 16)
        except (RuntimeError, ValueError):
            return 0

    def bal(self, who):
        return {n: self.view(a, "balanceOf(address)", who) for n, a in self.tok.items()}

    def executor(self):
        self.u.RUNNER_CTX = {"executors": {"sonic": self.ex}}

    def send(self, r):
        """単位の依頼を、本物の共有の契約に送る → (受領書, owner に増えた分)"""
        a = self.bal(self.me)
        rc = self.tx({"to": self.ex, "data": r["intents"][0]["data"]})
        b = self.bal(self.me)
        return rc, {n: b[n] - a[n] for n in a if b[n] != a[n]}

    def clean(self):
        t = self.tok
        return not any(self.bal(self.ex).values()) and not any(self.view(t[a], "allowance(address,address)", self.ex, w) for a, w in (("USSD", self.win), ("FRX", self.win), ("FRX", self.u.CRV), ("SC", self.u.CRV)))


@pytest.fixture
def env(u, chain, monkeypatch):
    return Env(u, *chain, monkeypatch)


@need_evm
def test_embedded_runtime_is_the_shared_executor(u, chain):
    now, got, own = chain[1]["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:], u.DRY_OWNER[2:].rjust(64, "0")
    assert len(now) == len(got) > 4000 and got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]
    assert u.override(u.MULTICALL3)[u.DRY_ADDR]["code"].count(u.MULTICALL3[2:].rjust(64, "0")) == got.count(own)


@need_evm
def test_calm_pools_cost_one_read(u, env):
    env.executor()
    r = u.step({"take_t": time.time()})
    assert r["fail_kind"] == {"no_opportunity": 1} and r["reads"] == 1 and r["errors"] == 0 and "intents" not in r and r["opportunities"] == 0, r
    assert set(r["gaps_usd"]) == {f"{k}/{v}" for k in ("burn", "mint") for v in u.VENUES} and all(-0.1 < x < 0 for x in r["gaps_usd"].values()), r["gaps_usd"]
    assert r["native_usd"] == pytest.approx(0.025, rel=.001) and r["head"] == int(_rpc(env.url, "eth_blockNumber", []), 16)


@need_evm
@pytest.mark.parametrize("pool,coin,amount,kind,venue", [("lbe", "USSD", 400 * E18, "burn", "WETH"), ("lbs", "USSD", 400 * E18, "burn", "wS"), ("lbu", "USSD", 400 * E18, "burn", "USDC"),
                                                         ("lbe", "WETH", E18 // 5, "mint", "WETH"), ("lbs", "WS", 16_000 * E18, "mint", "wS"), ("lbu", "USDC", 400 * E6, "mint", "USDC"), ("u3", "USDC", 200 * E6, "mint", "USDC3")])
def test_gap_becomes_an_intent_that_pays_the_owner(u, env, pool, coin, amount, kind, venue):
    """池の値段だけをずらすと、向き・池・量を自分で選び、その依頼が本物の契約で通る。残るのは USDC だけ。"""
    env.fund(getattr(env, pool), **{coin: amount})
    st = {"take_t": time.time()}
    r = u.step(st)                                                 # 共有の契約の番地がまだ無い：数えるだけ
    assert r["positive"] == r["sim_positive_step"] == r["sim_positive_now"] == r["opportunities"] == 1 and "intents" not in r and r["errors"] == 0, r
    env.executor()
    r = u.step(st)
    assert r["positive"] == 0 and r["sim_positive_now"] == 1 and r["best"]["kind"] == kind and r["best"]["venue"] == venue and r["reads"] <= 8, r      # 続いている同じ機会は 1 回だけ数える
    (it,) = r["intents"]
    assert set(it) == {"chain", "why", "data"} and it["chain"] == "sonic"
    rc, got = env.send(r)
    assert rc["status"] == "0x1" and set(got) == {"USDC"} and got["USDC"] / E6 == pytest.approx(r["best"]["profit_usd"], abs=6e-6) and env.clean()      # 記録は小数 5 桁
    low = decode([u.STEP + "[]", "address", "uint256", "address[]"], bytes.fromhex(it["data"][10:]))[2]
    assert got["USDC"] // 2 <= low <= got["USDC"]
    rc, got = env.send(r)                                          # 閉じた後に同じ依頼が入っても、取り消しになるだけ
    assert rc["status"] == "0x0" and got == {} and env.clean()
    r = u.step(st)                                                 # 取った後は、下限に届く差が残らない
    assert "intents" not in r and r["best_bps"][kind] < 30, r
    json.dumps(st)


@need_evm
@pytest.mark.parametrize("sig,args", [("set(uint256,bool)", (0, True)), ("set(uint256,bool)", (E18 // 5, False))])
def test_stopped_window_or_new_fee_sends_nothing(u, env, sig, args):
    env.executor()
    env.fund(env.lbe, USSD=1_000 * E18)
    env.t(env.win, sig, *args)
    r = u.step({"take_t": time.time()})
    assert "intents" not in r and r["positive"] == r["opportunities"] == r["errors"] == 0, r
    assert ("sim_revert_protocol" in r["fail_kind"]) == args[1], r


@need_evm
def test_window_without_frxusd_only_stops_burning(u, env):
    """窓口の frxUSD が足りない：焼く向きは取り消しになり、作る向きは生きている。"""
    env.executor()
    env.fund(env.lbe, USSD=1_000 * E18)
    slot = u.slot(env.win, 0)
    _rpc(env.url, "anvil_setStorageAt", [env.tok["FRX"], slot, "0x" + (30 * E18).to_bytes(32, "big").hex()])
    r = u.step({"take_t": time.time()})
    assert r["positive"] == 1 and r["best"]["usdc"] <= 30, r                                # 残高に収まる量だけ
    _rpc(env.url, "anvil_setStorageAt", [env.tok["FRX"], slot, "0x" + "00" * 32])
    r = u.step({"take_t": time.time()})
    assert "intents" not in r and "sim_revert_protocol" in r["fail_kind"] and "burn" not in r["best_bps"] and "mint" in r["best_bps"], r


@need_evm
def test_small_gap_is_not_resized_every_time(u, env, monkeypatch):
    """下限に届かない差：1 度だけ量を振り、広がるまでは読み取りを 1 本に戻す。"""
    env.executor()
    env.fund(env.lbe, USSD=1_000 * E18)
    monkeypatch.setattr(u, "MIN_NET_USD", 25.0)
    st = {"take_t": time.time()}
    a, b = u.step(st), u.step(st)
    assert a["reads"] > 1 and a["fail_kind"] == {"no_opportunity": 1} and "intents" not in a and a["opportunities"] == 0, a
    assert b["reads"] == 1 and b["fail_kind"] == {"no_opportunity": 1}, b
    env.fund(env.lbe, USSD=6_000 * E18)
    r = u.step(st)
    assert r["positive"] == 1 and r["intents"], r


@need_evm
def test_zero_gas_price_is_not_a_profit(u, env, monkeypatch):
    env.executor()
    env.fund(env.lbe, USSD=1_000 * E18)
    real = u.rpc
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: "0x0" if m == "eth_gasPrice" else real(m, p, timeout))
    r = u.step({"take_t": time.time()})
    assert r["fail_kind"] == {"price_unreliable": 1} and "intents" not in r and r["positive"] == 0, r


@need_evm
def test_out_of_gas_is_split_not_read_as_no_gap(u, env, monkeypatch):
    """まとめた eth_call のガスが足りない時は、分けて聞き直して同じ答えになる。"""
    env.fund(env.lbe, USSD=1_000 * E18)
    want = u.step({"take_t": time.time()})
    monkeypatch.setattr(u, "PLAN_GAS", 3_000_000)
    r = u.step({"take_t": time.time()})
    assert r["reads"] > want["reads"] and r["errors"] == 0 and r["positive"] == 1 and r["best"]["profit_usd"] == want["best"]["profit_usd"], r


@need_evm
def test_leftover_coin_blocks_the_intent(u, env):
    """途中の池が全部は受け取らず、換金できない通貨が残る道：黒字でも依頼を出さない。"""
    env.executor()
    env.fund(env.lbe, USSD=6_000 * E18)
    for x in (env.x1, env.x2):
        env.t(x, "setCap(uint256)", 99 * E6)                       # scUSD を 99 枚までしか受け取らない
    plan = ("burn", "WETH", u.VENUES["WETH"][3][0], env.x1, u.CRV, env.x2)
    profit, left = u.confirm(new_res(), plan, 60)
    assert profit > 0 and left == []
    profit, left = u.confirm(new_res(), plan, 90)
    assert profit > 0 and left == ["scUSD（owner）"]


@need_evm
def test_race_with_a_closed_gap_loses_only_gas(u, env, monkeypatch):
    """確かめている間に閉じた時（見積もりが取り消し）は race_lost で、依頼は出ない。"""
    env.executor()
    env.fund(env.lbe, USSD=1_000 * E18)
    real = u.rpc

    def rpc(m, p, timeout=20):
        if m == "eth_estimateGas":
            env.fund(env.lbe, WETH=E18 // 2)
        return real(m, p, timeout)
    monkeypatch.setattr(u, "rpc", rpc)
    r = u.step({"take_t": time.time()})
    assert r["fail_kind"] == {"race_lost": 1} and "intents" not in r and r["positive"] == 0 and r["opportunities"] == 1, r


@need_evm
def test_resend_has_a_gap_and_a_limit(u, env, monkeypatch):
    env.executor()
    env.fund(env.lbe, USSD=1_000 * E18)
    st = {"take_t": time.time()}
    assert u.step(st)["intents"] and "intents" not in u.step(st)     # 10 秒は出し直さない
    monkeypatch.setattr(u, "RESEND_SEC", 0)
    st["open"]["burn"]["n"] = u.RESEND_MAX - 1
    assert u.step(st)["intents"] and "intents" not in u.step(st)


@need_evm
def test_keeps_looking_inside_one_step_and_stops_at_an_intent(u, env, monkeypatch):
    monkeypatch.setattr(u, "LOOP_SEC", 1.1)
    monkeypatch.setattr(u, "LOOK_GAP", 0.4)
    env.executor()
    st = {"take_t": time.time()}
    r = u.step(st)
    assert r["looks"] == r["reads"] == 3 and 0.8 <= r["sec"] < 2.5, r
    env.fund(env.lbe, USSD=1_000 * E18)
    r = u.step(st)
    assert r["looks"] == 1 and r["intents"], r
