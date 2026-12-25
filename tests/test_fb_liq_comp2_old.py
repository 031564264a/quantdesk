"""bots/fb_liq_comp2_old_aurora・_arb・_poly ・fb_liq_comp2_basic_iotex・fb_liq_sumer_arb・_bera のテスト（tests/test_fb_liq_impermax.py を写した）。

前半はネットワークなし。後半は anvil に Compound v2 型の市場と池のまね（fb_liq_comp2_old_arb の contracts/test/Mocks.sol）と、
共有の実行契約そのもの（live/shared/Executor.sol）を置き、単位が作る calldata を流す（anvil・solc が無ければ飛ばす）。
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
UNITS = ("fb_liq_comp2_old_aurora", "fb_liq_comp2_old_arb", "fb_liq_comp2_old_poly", "fb_liq_comp2_basic_iotex", "fb_liq_sumer_arb", "fb_liq_sumer_bera",
         "fb_liq_comp2_easyfi_poly")
LIVE = ("fb_liq_comp2_old_arb", "fb_liq_comp2_old_poly", "fb_liq_sumer_arb", "fb_liq_sumer_bera")
E18 = 10 ** 18


def load(name):
    spec = importlib.util.spec_from_file_location(name + "_unit", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture(params=UNITS)
def u(request):
    return load(request.param)


def A(n):
    return "0x%040x" % n


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin", Path.home() / ".local" / "bin"):
        for n in (name, name + ".exe"):
            if (d / n).exists():
                return str(d / n)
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
    for w in ("まねた相手", "期待値", "うまくいっている印", "だめな印", "待っている出来事", "一度きり"):
        assert w in src[:4000]
    assert not (d / "live" / "Contract.sol").exists()
    assert (d / "live" / "live.yaml").exists() == (u.NAME in LIVE)
    if u.NAME in LIVE:
        cfg = ai_live.load_yaml_flat(d / "live" / "live.yaml")
        assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and cfg["chains"] == [u.CHAIN]
        assert set(u.CASH) <= {k.lower() for k in ai_live.CASH[u.CHAIN]}      # 利益の通貨は、送る係が換金できるお金と認めるものだけ
    assert ai_live.selector_of((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()


def test_config_is_well_formed(u):
    names = [c[0] for c in u.COMPS]
    assert len(set(names)) == len(names) and set(u.SEEDS) == set(names)
    addrs = [c[1] for c in u.COMPS] + list(u.CASH) + list(u.NATIVE_C) + [a for v in u.SEEDS.values() for a in v] + [f[0] for f in u.V2_FACTORIES + u.V3_FACTORIES]
    assert all(len(a) == 42 and a == a.lower() and int(a, 16) for a in addrs)
    assert all(ref is None or len(ref) == 42 for _, ref in u.CASH.values())


def test_units_differ_only_in_config():
    """本体は全部同じ（1 つ直したら全部を直すため）。違うのは先頭の設定だけ。"""
    body = {(ROOT / "bots" / n / "unit.py").read_text(encoding="utf-8").split('MULTICALL3 = "', 1)[1] for n in UNITS}
    assert len(body) == 1


def test_step_survives_a_dead_relay(u, monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(ConnectionError("Max retries exceeded")))
    r = u.step({})
    for k in ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind"):
        assert k in r
    assert r["errors"] == 1 and "intents" not in r


def test_v2_amount_in_covers_the_fee():
    u = load(UNITS[0])
    rs, out = (10 ** 24, 5 * 10 ** 9), 10 ** 6
    x = u.v2_in(rs, True, out, 30)
    got = lambda v: v * 997 * rs[1] // (rs[0] * 1000 + v * 997)  # noqa: E731
    assert got(x) >= out and got(x * 999 // 1000) < out
    assert u.v2_in(rs, True, rs[1], 30) is None


# ---------- anvil ----------

def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=20).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


def _receipt(url, h):
    for _ in range(200):
        r = _rpc(url, "eth_getTransactionReceipt", [h])
        if r:
            return r
        time.sleep(0.05)
    raise TimeoutError


@pytest.fixture(scope="module")
def chain():
    if not (ANVIL and SOLC):
        pytest.skip("anvil/solc が無い")
    arts = solc_json(ROOT / "bots" / "fb_liq_comp2_old_arb" / "contracts" / "test" / "Mocks.sol")
    arts["SharedExecutor"] = solc_json(ROOT / "live" / "shared" / "Executor.sol")["SharedExecutor"]
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"])
    url = f"http://127.0.0.1:{port}"
    for _ in range(80):
        try:
            _rpc(url, "eth_chainId", [])
            break
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    _rpc(url, "anvil_setCode", ["0xca11bde05977b3631167028862be2a173976ca11", "0x" + arts["Multicall3"]["bin-runtime"]])
    yield url, arts
    p.terminate()


class Env:
    """借入の通貨 D（6 桁のドル）・担保の通貨 C（1 枚 2 ドル、18 桁）・現金 W（1 枚 2 ドル、18 桁。C とは別）。"""

    def __init__(self, u, chain, monkeypatch, venue, pull=False, sumer=False):
        self.u, (self.url, self.arts) = u, chain
        self.me = _rpc(self.url, "eth_accounts", [])[0]
        t, d = self.t, self.d
        self.D, self.C, self.W = d("Token"), d("Token"), d("Token")
        self.orc = d("Oracle")
        self.com = d("SumerComptroller" if sumer else "Comptroller", ["address"], [self.orc])
        self.cD, self.cC, self.cW = (d("SumerToken" if sumer else "CToken", ["address", "address"], [x, self.com]) for x in (self.D, self.C, self.W))
        for c, p in ((self.cD, 10 ** 30), (self.cC, 2 * E18), (self.cW, 2 * E18)):
            t(self.com, "add(address)", ["address"], [c])
            t(self.orc, "set(address,uint256)", ["address", "uint256"], [c, p])
        for tok, c, n in ((self.D, self.cD, 10 ** 11), (self.C, self.cC, 10 ** 5 * E18), (self.W, self.cW, 10 ** 5 * E18)):
            self.mint(tok, c, n)
        f2, f3 = d("V2Factory"), d("V3Factory")
        router = d("V2Router", ["address"], [f2])
        if venue == "v3":
            for a, b, n, m in ((self.C, self.D, 2 * 10 ** 6, E18), (self.W, self.D, 2 * 10 ** 6, E18)):
                p = d("V3Pool", ["address", "address", "uint256", "uint256"], [a, b, n, m])
                self.mint(a, p, 10 ** 6 * E18)
                self.mint(b, p, 2 * 10 ** 12)
                t(f3, "set(address,address,address)", ["address"] * 3, [a, b, p])
        else:                      # v2：担保は W の組だけ → C → W → D の 2 段（v2hop）か、直の組（v2）
            pairs = ((self.C, self.W, 10 ** 6 * E18, 10 ** 6 * E18), (self.W, self.D, 10 ** 6 * E18, 2 * 10 ** 12)) if venue == "v2hop" else (
                (self.C, self.D, 10 ** 6 * E18, 2 * 10 ** 12), (self.W, self.D, 10 ** 6 * E18, 2 * 10 ** 12))
            for a, b, n, m in pairs:
                p = d("V2Pair", ["address", "address"], [a, b])
                self.mint(a, p, n)
                self.mint(b, p, m)
                t(p, "sync()")
                t(f2, "set(address,address,address)", ["address"] * 3, [a, b, p])
        for k, v in (("RELAY", self.url), ("COMPS", (("mock", self.com, None, pull),)), ("CASH", {self.D: (6, None), self.W: (18, self.cW)}), ("NATIVE_REF", self.cW),
                     ("NATIVE_C", ()), ("V3_FACTORIES", ((f3, "uint24", (500, 3000)),)), ("SUMER", sumer), ("V2_FACTORIES", ((f2, 30, router, True),)), ("SEEDS", {}),
                     ("OVERRIDE_OK", True), ("BACK_FLOOR", 1), ("LOG_CHUNK", 5000), ("L1_USD", 0.0)):
            monkeypatch.setattr(u, k, v)

    def tx(self, d):
        r = _receipt(self.url, _rpc(self.url, "eth_sendTransaction", [{"from": self.me, "gas": hex(8_000_000), **d}]))
        assert r["status"] == "0x1"
        return r

    def d(self, name, types=(), args=()):
        return self.tx({"data": "0x" + self.arts[name]["bin"] + encode(list(types), list(args)).hex()})["contractAddress"].lower()

    def t(self, to, sig, types=(), args=()):
        return self.tx({"to": to, "data": "0x" + (self.u.sel(sig) + encode(list(types), list(args))).hex()})

    def mint(self, tok, to, n):
        self.t(tok, "mint(address,uint256)", ["address", "uint256"], [to, n])

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + (self.u.sel("balanceOf(address)") + encode(["address"], [who])).hex()}, "latest"]), 16)

    def borrower(self, n, cc, coll, cd, debt, interest=0):
        who = A(0xB000 + n)
        self.t(cc, "give(address,uint256)", ["address", "uint256"], [who, coll])
        self.t(cd, "setDebt(address,uint256,uint256)", ["address", "uint256", "uint256"], [who, debt, interest])
        return who


@need_evm
def test_embedded_runtime_is_the_shared_executor(u, chain):
    """埋め込んだバイトコード＝ live/shared/Executor.sol を今コンパイルしたもの（owner の所だけ DRY_OWNER、末尾のメタデータは除く）。"""
    now, got = chain[1]["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:]
    assert len(now) == len(got) > 4000
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


@need_evm
@pytest.mark.parametrize("venue,debt", [("v3", "D"), ("v2", "D"), ("v2hop", "D"), ("v3", "W"), ("v2", "W"), ("v3", "same"), ("v2", "same")])
def test_step_finds_simulates_and_the_owner_gets_exactly_that(chain, monkeypatch, venue, debt):
    """1 回の step で借り手を見つけ、利息を足すと割れることに気づき、依頼を出す。その依頼を本物の契約で送ると、試算と同じ額が owner に入り、契約には何も残らない。"""
    u = load(UNITS[1])
    e = Env(u, chain, monkeypatch, venue)
    if debt == "same":             # 借金も担保も W
        who = e.borrower(1, e.cW, 100 * E18, e.cW, 149 * E18, 2 * E18)      # 担保 200 W × 0.75 ＝ 150 W、利息を足すと 151 W
    elif debt == "W":              # 担保 200 C（400 ドル）× 0.75 ＝ 300 ドル、借金 151 W（302 ドル）
        who = e.borrower(1, e.cC, 100 * E18, e.cW, 149 * E18, 2 * E18)
    else:
        who = e.borrower(1, e.cC, 100 * E18, e.cD, 299 * 10 ** 6, 2 * 10 ** 6)
    ok = e.borrower(2, e.cC, 1000 * E18, e.cD, 10 ** 6)
    ex = e.d("SharedExecutor", ["address"], [e.me])
    monkeypatch.setattr(u, "RUNNER_CTX", {"executors": {u.CHAIN: ex}}, raising=False)
    st = {}
    first = u.step(st)             # 1 回目はログから借り手を集めるだけ
    assert first["errors"] == 0 and first["borrowers"] == 2, first
    st["full_t"] = 0
    r = u.step(st)
    assert r["errors"] == 0 and r["short_accounts"] == 1 and r["sim_positive_step"] == 1, r
    cand = r["candidate"]
    assert cand["user"] == who != ok and 0.35 * 300 < cand["repay_usd"] < 0.51 * 302
    assert 0.05 * cand["repay_usd"] < cand["profit_usd"] < 0.1 * cand["repay_usd"]      # 報奨 10% から売り買いの分を引く
    before = {t: e.bal(t, e.me) for t in (e.D, e.W, e.C)}
    assert len(r["intents"]) == 1
    e.tx({"to": ex, "data": r["intents"][0]["data"]})
    up = {t: e.bal(t, e.me) - v for t, v in before.items()}
    assert up.pop(e.C) == 0 and sum(1 for v in up.values() if v) == 1
    assert abs(u.cash_usd({e.cW: 2 / E18}, cand["token"], up[cand["token"]]) - cand["profit_usd"]) < 0.001
    for tok in (e.D, e.W, e.C, e.cD, e.cC, e.cW):
        assert e.bal(tok, ex) == 0
    with pytest.raises(RuntimeError):      # もう一度送ると（割れていなければ）全部取り消し、owner 以外は呼べない
        _rpc(e.url, "eth_call", [{"from": A(0x1234), "to": ex, "data": r["intents"][0]["data"]}, "latest"])
    # 他人の清算としても読める：先に見えていたので won_race
    _rpc(e.url, "evm_mine", [])      # ログは最新の 1 つ前のブロックまで読む
    r = u.step(st)
    assert r["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0}


@need_evm
def test_price_is_pulled_first_when_the_oracle_is_stale(chain, monkeypatch):
    """Bastion の形：保存された値段では健全、更新すると割れている人を見つけ、清算の前に同じ取引で更新を呼ぶ。更新しない設定では見つからない。"""
    u = load(UNITS[0])
    e = Env(u, chain, monkeypatch, "v3", pull=True)
    who = e.borrower(3, e.cC, 100 * E18, e.cD, 290 * 10 ** 6)
    e.t(e.orc, "setNext(address,uint256)", ["address", "uint256"], [e.cC, 19 * E18 // 10])      # 2.0 → 1.9 ドル：担保 285 ＜ 借金 290
    ex = e.d("SharedExecutor", ["address"], [e.me])
    monkeypatch.setattr(u, "RUNNER_CTX", {"executors": {u.CHAIN: ex}}, raising=False)
    monkeypatch.setattr(u, "SEEDS", {"mock": (who,)})
    r = u.step({})
    assert r["sim_positive_step"] == 1 and r["candidate"]["user"] == who, r
    e.tx({"to": ex, "data": r["intents"][0]["data"]})
    monkeypatch.setattr(u, "COMPS", (("mock", e.com, None, False),))
    e.t(e.orc, "set(address,uint256)", ["address", "uint256"], [e.cC, 4 * E18])
    assert u.step({})["short_accounts"] == 0


@need_evm
def test_bad_debt_and_native_side_are_counted_not_sent(chain, monkeypatch):
    u = load(UNITS[2])
    e = Env(u, chain, monkeypatch, "v2")
    e.borrower(4, e.cC, 0, e.cD, 50 * 10 ** 6)                       # 担保 0 の不良債権
    e.borrower(5, e.cC, 100 * E18, e.cD, 310 * 10 ** 6)
    monkeypatch.setattr(u, "NATIVE_C", (e.cC,))                      # 担保がガスの通貨そのもの → 額だけ残す
    _rpc(e.url, "evm_mine", [])      # ログは最新の 1 つ前のブロックまで読む
    st = {}
    u.step(st)
    st["full_t"] = 0
    r = u.step(st)
    assert r["short_accounts"] == 2 and r["sim_positive_step"] == 0 and "intents" not in r and r["fail_kind"]["dust_skipped"] == 2
    assert 100 < r["native_usd"] < 160


@need_evm
def test_without_state_override_nothing_is_claimed_before_the_contract_exists(chain, monkeypatch):
    u = load(UNITS[3])
    e = Env(u, chain, monkeypatch, "v3")
    monkeypatch.setattr(u, "OVERRIDE_OK", False)
    who = e.borrower(6, e.cC, 100 * E18, e.cD, 310 * 10 ** 6)
    monkeypatch.setattr(u, "SEEDS", {"mock": (who,)})
    r = u.step({})
    assert r["sim_positive_step"] == 0 and r["fail_kind"] == {"no_executor": 1} and r["misses"][0]["cap_usd"] > 100
    ex = e.d("SharedExecutor", ["address"], [e.me])                  # 置かれた後は、本物の番地と owner で試す
    monkeypatch.setattr(u, "RUNNER_CTX", {"executors": {u.CHAIN: ex}}, raising=False)
    r = u.step({})
    assert r["sim_positive_step"] == 1 and len(r["intents"]) == 1


@need_evm
def test_sumer_kind_reads_its_own_functions(chain, monkeypatch):
    """Sumer 型：getAccountLiquidity・closeFactor・報奨の関数は取り消される。別の関数と並びで読み、同じ通貨どうしの清算（実例の形）を通す。"""
    u = load("fb_liq_sumer_arb")
    e = Env(u, chain, monkeypatch, "v3", sumer=True)
    who = e.borrower(7, e.cW, 100 * E18, e.cW, 151 * E18)
    ex = e.d("SharedExecutor", ["address"], [e.me])
    monkeypatch.setattr(u, "RUNNER_CTX", {"executors": {u.CHAIN: ex}}, raising=False)
    monkeypatch.setattr(u, "SEEDS", {"mock": (who,)})
    r = u.step({})
    assert r["errors"] == 0 and r["sim_positive_step"] == 1 and r["candidate"]["user"] == who, r
    before = e.bal(e.W, e.me)
    e.tx({"to": ex, "data": r["intents"][0]["data"]})
    assert abs((e.bal(e.W, e.me) - before) * 2 / E18 - r["candidate"]["profit_usd"]) < 0.001
