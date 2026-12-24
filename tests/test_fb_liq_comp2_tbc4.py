"""型 × チェーンの表の番号 4 が作った、Compound v2 型の清算の単位のテスト（設定だけが違う 5 本）。

前半はネットワークなし。後半は anvil に貸し借り・DEX・貸し手のまね（bots/fb_liq_comp2_small_arb/contracts/test/Mocks.sol）と実行契約を置き、
単位が選んだ手順の calldata を本当に流す（anvil・solc が無ければ飛ばす）。
"""
import importlib.util
import json
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests
from eth_abi import encode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
LIVE = ("fb_liq_comp2_small_arb",)
PAPER = ("fb_liq_comp2_segment_bob", "fb_liq_comp2_wanlend_wan", "fb_liq_comp2_filda_esc", "fb_liq_comp2_filda_btt")
E18 = 10 ** 18


def load(name):
    spec = importlib.util.spec_from_file_location(name + "_unit", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture(params=LIVE + PAPER)
def u(request):
    return load(request.param)


def A(n):
    return "0x%040x" % n


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")


# ---------- ネットワークなし ----------

def test_gate_and_manifest(u):
    from agents_ds.builder import check_code
    from live import ai_live
    d = ROOT / "bots" / u.NAME
    src = (d / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert u.INTERVAL_SEC >= 30 and u.ENABLED is True and u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN
    man = (d / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + u.NAME, "type:", "earner_evidence:", "chain: " + u.CHAIN, "exploration_only: false", "guarantor: atomic_revert"):
        assert key in man
    for w in ("まねた相手", "期待値", "うまくいっている印", "だめな印", "待っている出来事"):
        assert w in src[:5000]
    for a in list(u.COMPTROLLERS) + list(u.CASH) + [u.WNATIVE] + list(u.MIDS) + [f[1] for f in u.FACTORIES] + list(u.SEEDS) + list(u.SKIP_MARKETS):
        assert a == a.lower() and len(a) == 42          # 番地は小文字でそろえる（大小が違うと同じ通貨と分からない）
    assert u.LIVE == (u.NAME in LIVE) == (d / "live").exists() == (not u.EXT)
    if u.LIVE:
        cfg = ai_live.load_yaml_flat(d / "live" / "live.yaml")
        assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and cfg["chains"] == [u.CHAIN]
        assert not (d / "live" / "Contract.sol").exists()
        assert ai_live.selector_of((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()
        assert set(u.CASH) <= {k.lower() for k in ai_live.CASH[u.CHAIN]}       # 利益の通貨は、送る係が換金できるお金と認めるものだけ


def test_units_differ_only_in_config():
    """設定とバイトコードだけが違う（1 本だけ直すと、ほかが古いまま残る）。"""
    cut = lambda n: (lambda s: s[s.index("DRY_ADDR = "):s.index("の実行後バイトコード")].rsplit("\n", 1)[0])((ROOT / "bots" / n / "unit.py").read_text(encoding="utf-8"))  # noqa: E731
    assert len({cut(n) for n in LIVE + PAPER}) == 1


def test_paper_executor_is_the_shared_one_plus_additions():
    """paper の契約の「写しの部分」は、今の共有の実行契約と 1 字も違わない。"""
    src = (ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8")
    body = src[src.index("contract SharedExecutor {") + len("contract SharedExecutor {"):].rstrip()[:-1].rstrip()
    for n in PAPER:
        p = (ROOT / "bots" / n / "contracts" / "PaperExecutor.sol").read_text(encoding="utf-8")
        a, b = p.index("contract PaperExecutor {") + len("contract PaperExecutor {"), p.index("// ===== 足した分")
        assert p[a:b].rstrip() == body


def test_logs_with_and_without_indexed_addresses(u):
    who, by, coll, m = A(0xB0), A(0xC0), A(0xD0), A(0xE0)
    w = lambda x: "0x" + x[2:].rjust(64, "0")  # noqa: E731
    d = lambda t, v: "0x" + encode(t, v).hex()  # noqa: E731
    base = {"address": m, "blockNumber": "0x10", "transactionHash": "0x1"}
    logs = [{**base, "topics": [u.T_BORROW], "data": d(["address", "uint256", "uint256", "uint256"], [who, 1, 2, 3])},
            {**base, "topics": [u.T_LIQ], "data": d(["address", "address", "uint256", "address", "uint256"], [by, who, 77, coll, 5])},
            {**base, "topics": [u.T_LIQ, w(by), w(who)], "data": d(["uint256", "address", "uint256"], [77, coll, 5])},
            {**base, "topics": [u.T_LIQ, w(by), w(who), w(coll)], "data": d(["uint256", "uint256"], [77, 5])},
            {**base, "topics": [u.T_BORROW, w(A(0xB1))], "data": d(["uint256", "uint256", "uint256"], [1, 2, 3])}]
    users, liqs = u.parse_logs(logs)
    assert users == {who, A(0xB1)} and len(liqs) == 3
    assert all(q["by"] == by and q["user"] == who and q["repay"] == 77 for q in liqs)


def test_repay_is_capped_by_close_factor_collateral_and_market_cash(u):
    st = {"comps": {"c": {"cf": E18 // 2, "inc": 11 * E18 // 10, "m": {}}}}
    px = {"d": 10 ** 18, "k": 10 ** 18}
    top = lambda debt, coll, cash: u.pairs_of(st, "c", [(debt, "d", int(debt * E18))], [(coll, "k", cash)], px)  # noqa: E731
    assert top(100, 1000, 1000)[0][0] == 50
    assert abs(top(100, 11, 1000)[0][0] - 9.8) < 1e-9
    assert abs(top(100, 1000, 5.5)[0][0] - 4.9) < 1e-9
    assert top(100, 1000, 5.5)[0][3] <= 4.9 * E18
    assert top(100, 0, 1000) == [] and top(0.5, 10, 10) == []


def test_min_profit_never_exceeds_the_estimate(u):
    assert u.min_profit_for({"profit_raw": 1000, "gas_usd": 0.0}, 1e-6) == 500
    assert u.min_profit_for({"profit_raw": 1000, "gas_usd": 0.0005}, 1e-6) == 751
    assert u.min_profit_for({"profit_raw": 1000, "gas_usd": 1.0}, 1e-6) == 1000


def test_step_survives_a_dead_relay(u, monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(ConnectionError("Max retries exceeded")))
    r = u.step({})
    for k in ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind"):
        assert k in r
    assert r["errors"] == 1 and "intents" not in r


def test_reads_split_when_the_node_runs_out_of_gas(u, monkeypatch):
    """1 回のガスの上限に当たったら半分ずつ読み、順番を保って全員分を返す（12-25、segment_bob は 82 回中 50 回これで止まっていた）。"""
    from eth_abi import decode
    sizes = []

    def rpc(method, params, timeout=20):
        part = decode(["bool", "(address,bytes)[]"], bytes.fromhex(params[0]["data"][10:]))[1]
        if len(part) > 7:
            raise u.RpcError({"code": -32003, "message": "out of gas: gas required exceeds: 10000000"})
        sizes.append(len(part))
        return "0x" + encode(["(bool,bytes)[]"], [[(True, b) for _, b in part]]).hex()
    monkeypatch.setattr(u, "rpc", rpc)
    calls = [(A(i + 1), bytes([i])) for i in range(60)]
    assert u.multi(calls, u.ACC_CHUNK) == [b for _, b in calls] and max(sizes) <= 7

    def dead(*a, **k):
        raise u.RpcError({"code": -32003, "message": "out of gas"})
    monkeypatch.setattr(u, "rpc", dead)
    with pytest.raises(u.RpcError):          # 1 人でも読めない時は、健全とみなさずエラーにする
        u.multi(calls[:4])


def test_log_width_shrinks_on_timeout_and_recovers(u, monkeypatch):
    st = {"comps": {"c": {"m": {A(1): [A(2), 0]}}}, "users": [], "episodes": [], "first_block": 1, "fwd": 10 ** 12, "back": 10 ** 12}
    bad = [True]

    def logs(state, frm, to):
        if bad[0]:
            raise requests.exceptions.ReadTimeout("Read timed out. (read timeout=30)")
        return []
    monkeypatch.setattr(u, "get_logs", logs)
    go = lambda: u.follow(st, {"fail_kind": {}, "errors": 0}, 10 ** 12)  # noqa: E731
    go()
    assert st.get("chunk", u.LOG_CHUNK) == u.LOG_CHUNK      # 1 回だけの時間切れは中継の混雑かもしれないので、幅はそのまま
    for _ in range(u.SLOW_N - 1):
        go()
    assert st["chunk"] == min(u.LOG_CHUNK, max(u.SLOW_MIN, u.LOG_CHUNK // 2)) and st["back"] == 10 ** 12      # 読めなかった区間は飛ばさない
    for _ in range(60):
        go()
    assert st["chunk"] == min(u.LOG_CHUNK, u.SLOW_MIN)      # 時間切れでは、これより狭めない
    bad[0] = False
    for _ in range(80):
        go()
    assert st["chunk"] == u.LOG_CHUNK


# ---------- anvil ----------

def solc_json(path, *extra):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", *extra, "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


@pytest.fixture(scope="module")
def chain():
    if not (ANVIL and SOLC):
        pytest.skip("anvil/solc が無い")
    arts = solc_json(ROOT / "bots" / LIVE[0] / "contracts" / "test" / "Mocks.sol")
    arts["exec"] = {False: solc_json(ROOT / "live" / "shared" / "Executor.sol")["SharedExecutor"],
                    True: solc_json(ROOT / "bots" / PAPER[0] / "contracts" / "PaperExecutor.sol", "--evm-version", "paris")["PaperExecutor"]}      # PUSH0 の無いチェーン（KCC で確かめた）でも動く形
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--balance", "1000000", "--silent"])
    url = f"http://127.0.0.1:{port}"
    for _ in range(80):
        try:
            _rpc(url, "eth_chainId", [])
            break
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    yield url, arts
    p.terminate()


@need_evm
def test_embedded_runtime_is_what_the_source_compiles_to(u, chain):
    """埋め込んだバイトコード＝今コンパイルしたもの（owner の所だけ DRY_OWNER、末尾のメタデータは除く）。"""
    now, got = chain[1]["exec"][u.EXT]["bin-runtime"], u.RUNTIME[2:]
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert len(now) == len(got) > 4000 and got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


class World:
    """1 つの市場の町。W＝ラップした native、D＝ドルの通貨（どちらも 18 桁。W 1 個 ＝ 2,000 ドル）、X＝換金できるお金でない通貨（1 ドル）。"""

    def __init__(self, u, chain, monkeypatch, flash, cb="uniswapV2Call"):
        self.u, (self.url, self.arts) = u, chain
        self.me = _rpc(self.url, "eth_accounts", [])[0]
        d, t = self.deploy, self.tx
        self.W, self.D, self.X = d("Wrapped"), d("Token"), d("Token")
        self.comp, fac, mc = d("Comptroller"), d("Factory"), d("Multi")
        self.lender = d("Lender")
        ct = ["address", "address"]
        self.cW, self.cD, self.cX = (d("CToken", ct, [self.comp, a]) for a in (self.W, self.D, self.X))
        self.cN = d("CToken", ct, [self.comp, A(0)])
        _rpc(self.url, "eth_sendTransaction", [{"from": self.me, "to": self.W, "value": hex(500 * E18)}])
        _rpc(self.url, "eth_sendTransaction", [{"from": self.me, "to": self.cN, "value": hex(50 * E18)}])
        for m, p in ((self.cW, 2000), (self.cD, 1), (self.cX, 1), (self.cN, 2000)):
            t(self.comp, "add(address,uint256)", m, p * E18)
        for tok, who, a in ((self.W, self.cW, 50), (self.D, self.cD, 100_000), (self.X, self.cX, 100_000), (self.W, self.lender, 500), (self.D, self.lender, 10 ** 6)):
            t(tok, "mint(address,uint256)", who, a * E18)
        self.pools = []
        for a, b, na, nb, price, fee in ((self.W, self.D, 500, 10 ** 6, 2000, 500), (self.X, self.D, 10 ** 6, 10 ** 6, 1, 500), (self.W, self.D, 200, 400_000, 2000, 3000), (self.X, self.W, 10 ** 5, 50, 0, 500)):
            v3 = d("V3", ["address", "address", "uint256", "uint256"], [a, b, price or 1, 1 if price else 2000])
            pools = [("v3", v3, fee)] + ([("v2", d("V2", ["address", "address", "string"], [a, b, cb]), 0)] if u.EXT else [])
            for kind, p, k in pools[-1:] if flash == "v2" else pools[:1]:
                t(a, "mint(address,uint256)", p, na * E18)
                t(b, "mint(address,uint256)", p, nb * E18)
                if kind == "v2":
                    t(p, "sync()")
                    if fee == 3000:
                        continue                 # v2 は 1 組に 1 つ
                t(fac, "set(address,address,uint24,address)", a, b, k, p)
                self.pools.append(p)
        cash = {self.W: (18, 0), self.D: (18, 1)}
        conf = dict(RELAY=self.url, MULTICALL3=mc if u.MULTICALL3 else None, COMPTROLLERS=(self.comp,), SKIP_MARKETS=(), WNATIVE=self.W, CASH=cash, USD_REF=None, MIDS=(self.W, self.D, self.X),
                    FACTORIES=(("v2", fac, 30, ()),) if flash == "v2" else (("v3", fac, "uint24", (500, 3000)),),
                    FLASH={"morpho": (("morpho", self.lender, 0, None),), "aave": (("aave", self.lender, 5, {self.W: self.lender, self.D: self.lender}),)}.get(flash, ()),
                    BACK_FLOOR=0, SEEDS=(), L1_USD=0.0)
        for k, v in conf.items():
            monkeypatch.setattr(u, k, v)

    def _send(self, d):
        h = _rpc(self.url, "eth_sendTransaction", [{"from": self.me, "gas": hex(9_000_000), **d}])
        for _ in range(200):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                assert r["status"] == "0x1"
                return r
            time.sleep(0.05)
        raise TimeoutError

    def deploy(self, name, types=(), args=(), code=None):
        return self._send({"data": "0x" + (code or self.arts[name]["bin"]) + encode(list(types), list(args)).hex()})["contractAddress"].lower()

    def tx(self, to, sig, *args):
        return self._send({"to": to, "data": "0x" + self.u.enc(sig, *args).hex()})

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + self.u.enc("balanceOf(address)", who).hex()}, "latest"]), 16)

    def borrower(self, n, coll, ctokens, debt, amount):
        who = A(0xB000 + n)
        self.tx(coll, "mint(address,uint256)", who, int(ctokens * E18))
        self.tx(debt, "setDebt(address,uint256)", who, int(amount * E18))
        self.tx(self.comp, "setShort(address,uint256)", who, 100 * E18)
        return who

    def step(self, who, st=None):
        st = st if st is not None else {}
        st["users"] = [who]
        return self.u.step(st), st


def check_real(w, res, st, args):
    """試算の儲け ＝ 本当に置いた契約で owner の残高が増える額。契約には何も残らない。1 多く求めると全部取り消し。"""
    u, row = w.u, res["candidates"][0]
    ex = w.deploy("", ["address"], [w.me], code=w.arts["exec"][u.EXT]["bin"])
    cash, before = row["cash"], w.bal(row["cash"], w.me)
    with pytest.raises(RuntimeError):
        _rpc(w.url, "eth_call", [{"from": w.me, "to": ex, "data": "0x" + u.run_data(st, *args, row["profit_raw"] + 1, ex).hex()}, "latest"])
    w._send({"to": ex, "data": "0x" + u.run_data(st, *args, row["profit_raw"], ex).hex()})
    assert w.bal(cash, w.me) - before == row["profit_raw"] > 0
    assert int(_rpc(w.url, "eth_getBalance", [ex, "latest"]), 16) == 0
    for tok in (w.W, w.D, w.X, w.cW, w.cD, w.cX, w.cN):
        assert w.bal(tok, ex) == 0


CASES = [("fb_liq_comp2_small_arb", "morpho", ""), ("fb_liq_comp2_small_arb", "aave", ""), ("fb_liq_comp2_small_arb", "pool", ""),
         ("fb_liq_comp2_wanlend_wan", "pool", ""), ("fb_liq_comp2_filda_btt", "v2", "uniswapV2Call"), ("fb_liq_comp2_filda_esc", "v2", "glideCall")]


@need_evm
@pytest.mark.parametrize("name,flash,cb", CASES)
@pytest.mark.parametrize("what", ["coll_native_debt_usd", "coll_usd_debt_other", "same_asset", "eth_coll", "eth_debt"])
def test_chosen_plan_pays_the_owner(name, flash, cb, what, chain, monkeypatch):
    u = load(name)
    w = World(u, chain, monkeypatch, flash, cb)
    if what in ("eth_coll", "eth_debt") and not u.EXT:       # 共有の契約は ETH を受け取れないので、市場ごと外れている
        _, st = w.step(w.borrower(1, w.cW, 1, w.cD, 1000))
        assert w.cN not in st["comps"][w.comp]["m"] and st["markets_skipped"] == 1
        return
    who = {"coll_native_debt_usd": lambda: w.borrower(1, w.cW, 0.4, w.cD, 1000), "coll_usd_debt_other": lambda: w.borrower(2, w.cD, 800, w.cX, 1000),
           "same_asset": lambda: w.borrower(3, w.cD, 800, w.cD, 1000), "eth_coll": lambda: w.borrower(4, w.cN, 0.4, w.cD, 1000), "eth_debt": lambda: w.borrower(5, w.cD, 800, w.cN, 0.5)}[what]()
    kept, orig = [], u.best_of
    monkeypatch.setattr(u, "best_of", lambda *a: (kept.append(orig(*a)), kept[-1])[1])
    if u.LIVE:
        u.RUNNER_CTX = {"executors": {u.CHAIN: A(0xABC)}}
    res, st = w.step(who)
    assert res["sim_positive_step"] == 1 and res["opportunities"] == 1, res["candidates"]
    row = res["candidates"][0]
    assert 25 < row["profit_usd"] < 55 and row["repay_usd"] > 100 and row["cash"] in u.CASH      # 返済 500 ドル × 報奨 10% − 手数料
    assert bool(res.get("intents")) == u.LIVE                                                 # paper だけの単位は依頼を出さない
    if u.LIVE:
        assert res["intents"][0]["data"].startswith("0x" + u.S_RUN.hex()) and res["intents"][0]["chain"] == u.CHAIN
    check_real(w, res, st, kept[0][1])
    res2, _ = w.step(who, st)                                                                 # 同じ機会は 2 回数えない
    assert res2["sim_positive_step"] == 0


@need_evm
@pytest.mark.parametrize("name,flash,cb", CASES[::2])
def test_no_plan_for_healthy_or_empty(name, flash, cb, chain, monkeypatch):
    """割れていない人は見ない。担保の空な不良債権は塵として飛ばす。健全な人の清算は、古い型（番号を返すだけ）でも取り消しになる。"""
    u = load(name)
    w = World(u, chain, monkeypatch, flash, cb)
    who = w.borrower(9, w.cW, 0.4, w.cD, 1000)
    w.tx(w.comp, "setShort(address,uint256)", who, 0)
    res, st = w.step(who)
    assert res["opportunities"] == 0 and res["fail_kind"] == {"no_opportunity": 1}, res
    px = u.prices(st)
    st["users"] = [who]
    row, _, why = u.best_of(st, w.comp, who, [(500.0, w.cD, w.cW, 499 * E18)], px, 10 ** 9, time.time(), time.time() + 60)
    assert row is None and why == "sim_revert_protocol"
    bad = w.borrower(10, w.cW, 0, w.cD, 1000)
    res, _ = w.step(bad)
    assert res["opportunities"] == 0 and "price_unreliable" in res["fail_kind"]
    ex = w.deploy("", ["address"], [A(0x1234)], code=w.arts["exec"][u.EXT]["bin"])
    with pytest.raises(RuntimeError):                         # owner 以外は呼べない
        _rpc(w.url, "eth_call", [{"from": w.me, "to": ex, "data": "0x" + u.S_RUN.hex() + encode([u.STEP + "[]", "address", "uint256", "address[]"], [[], w.D, 1, []]).hex()}, "latest"])


@need_evm
def test_paper_additions_refuse_strangers(chain, monkeypatch):
    """足した関数は、自分からの呼び出しと、名指しした相手からの呼び返しだけを受ける。"""
    u = load("fb_liq_comp2_filda_esc")
    w = World(u, chain, monkeypatch, "v2", "glideCall")
    ex = w.deploy("", ["address"], [w.me], code=w.arts["exec"][True]["bin"])
    z = A(0)
    for data in (u.enc("wrapAll(address)", w.W), u.enc("swapV2(address,address,uint256)", w.pools[0], w.D, 30), u.enc("liquidateNative(address,address,uint256,address,address)", w.cN, z, 1, w.cD, w.W),
                 u.enc("glideCall(address,uint256,uint256,bytes)", ex, 1, 0, b""), u.enc("vvsV3SwapCallback(int256,int256,bytes)", 1, 0, b"")):
        with pytest.raises(RuntimeError):
            _rpc(w.url, "eth_call", [{"from": w.me, "to": ex, "data": "0x" + data.hex()}, "latest"])
