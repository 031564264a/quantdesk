"""fb_liq_capyfi_eth（Ethereum の CapyFi の清算。wARS を v4 の池で買ってから返す）のテスト。

前半はネットワークなし。後半は anvil に貸し借り・DEX・貸し手・Universal Router のまね（bots/fb_liq_capyfi_eth/contracts/test/Mocks.sol）と
共有の実行契約を置き、単位が選んだ手順の calldata を本当に流す（anvil・solc が無ければ飛ばす）。形は tests/test_fb_liq_comp2_tbc4.py から。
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
NAME = "fb_liq_capyfi_eth"
E18 = 10 ** 18


def load(name):
    spec = importlib.util.spec_from_file_location(name + "_unit", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture
def u():
    return load(NAME)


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
    d = ROOT / "bots" / NAME
    src = (d / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert u.INTERVAL_SEC >= 30 and u.ENABLED is True and u.RELAY == "http://127.0.0.1:8545/paper/ethereum"
    man = (d / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + NAME, "type:", "earner_evidence:", "chain: ethereum", "exploration_only: false", "guarantor: atomic_revert"):
        assert key in man
    for w in ("まねた相手", "期待値", "うまくいっている印", "だめな印", "待っている出来事", "一度きり"):
        assert w in src[:5000]
    keys = [x for k in u.V4_KEYS.values() for x in (k[0], k[1], k[4])]
    for a in [*u.COMPTROLLERS, *u.CASH, u.WNATIVE, *u.MIDS, *(f[1] for f in u.FACTORIES), *u.SEEDS, *u.SKIP_MARKETS, u.UROUTER, u.ETH_FEED, *keys]:
        assert a == a.lower() and len(a) == 42
    assert len(set(u.SEEDS)) == len(u.SEEDS) > 100 and all(k[0] < k[1] for k in u.V4_KEYS.values())
    cfg = ai_live.load_yaml_flat(d / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and cfg["chains"] == ["ethereum"]
    assert not (d / "live" / "Contract.sol").exists()
    assert ai_live.selector_of((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()
    assert set(u.CASH) <= {k.lower() for k in ai_live.CASH["ethereum"]}


def test_unsellable_lac_is_never_a_collateral(u):
    """LAC は売れない（閉じ込め）。市場ごと外し、大口の LAC の借り手も最初の名簿に入れない。"""
    assert "0x0568f6cb5a0e84faca107d02f81ddeb1803f3b50" in u.SKIP_MARKETS
    assert "0x677f699053987fa3f6c52506b4c9317bbf63af47" not in u.SEEDS
    assert "0x0df3a853e4b604fc2ac0881e9dc92db27ff7f51b" not in u.CASH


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
    arts = solc_json(ROOT / "bots" / NAME / "contracts" / "test" / "Mocks.sol")
    arts["exec"] = solc_json(ROOT / "live" / "shared" / "Executor.sol")["SharedExecutor"]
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
    now, got = chain[1]["exec"]["bin-runtime"], u.RUNTIME[2:]
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert len(now) == len(got) > 4000 and got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


# ETH の値段の役（12-27：latestRoundData を読むようになったので、何を聞かれても (1, 2000e8, 今, 今, 1) を返すだけの契約にした）
FEED = "6020600c60003960206000f36001600052642e90edd0006020524260405242606052600160805260a06000f3"


class World:
    """1 つの市場の町。W＝ラップした native（2,000 ドル）、D＝USDC の役（1 ドル）、T＝USDT の役、P＝wARS の役（1 ドル。借り先も v3 の池も無く、router だけが売る）。"""

    def __init__(self, u, chain, monkeypatch):
        self.u, (self.url, self.arts) = u, chain
        self.me = _rpc(self.url, "eth_accounts", [])[0]
        d, t = self.deploy, self.tx
        self.W, self.D, self.T, self.P = d("Wrapped"), d("Token"), d("Token"), d("Token")
        self.comp, fac, mc, self.lender, self.router = (d(x) for x in ("Comptroller", "Factory", "Multi", "Lender", "Router"))
        feed = d("", code=FEED)
        ct = ["address", "address"]
        self.cW, self.cD, self.cT, self.cP = (d("CToken", ct, [self.comp, a]) for a in (self.W, self.D, self.T, self.P))
        for m, p in ((self.cW, 2000), (self.cD, 1), (self.cT, 1), (self.cP, 1)):
            t(self.comp, "add(address,uint256)", m, p * E18)
        for tok, who, a in ((self.W, self.cW, 50), (self.D, self.cD, 10 ** 5), (self.T, self.cT, 10 ** 5), (self.P, self.cP, 10 ** 5),
                            (self.D, self.lender, 10 ** 6), (self.T, self.lender, 10 ** 6), (self.P, self.router, 10 ** 6)):
            t(tok, "mint(address,uint256)", who, a * E18)
        for a, b, na, nb, price in ((self.W, self.D, 500, 10 ** 6, 2000), (self.T, self.D, 10 ** 6, 10 ** 6, 1)):
            v3 = d("V3", ["address", "address", "uint256", "uint256"], [a, b, price, 1])
            t(a, "mint(address,uint256)", v3, na * E18)
            t(b, "mint(address,uint256)", v3, nb * E18)
            t(fac, "set(address,address,uint24,address)", a, b, 500, v3)
        lo, hi = sorted((self.P, self.D))
        conf = dict(RELAY=self.url, MULTICALL3=mc, COMPTROLLERS=(self.comp,), SKIP_MARKETS=(), WNATIVE=self.W, USDC=self.D, USDT=self.T, WARS=self.P,
                    CASH={self.D: (18, 1), self.T: (18, 1), self.W: (18, 0)}, MIDS=(self.D, self.W, self.T), FACTORIES=(("v3", fac, "uint24", (500,)),),
                    FLASH=(("morpho", self.lender, 0, None),), BACK_FLOOR=0, SEEDS=(), ETH_FEED=feed, UROUTER=self.router,
                    V4_KEYS={self.P: (lo, hi, 500, 5, A(0))}, RUNNER_CTX={"executors": {"ethereum": A(0xABC)}})
        for k, v in conf.items():
            monkeypatch.setattr(u, k, v, raising=False)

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


def run(u, w, who, monkeypatch):
    kept, orig = [], u.best_of
    monkeypatch.setattr(u, "best_of", lambda *a: (kept.append(orig(*a)), kept[-1])[1])
    res, st = w.step(who)
    return res, st, kept


CASES = {"peso_debt_usdt_coll": lambda w: w.borrower(1, w.cT, 800, w.cP, 1000), "peso_debt_eth_coll": lambda w: w.borrower(2, w.cW, 0.4, w.cP, 1000),
         "peso_debt_usdc_coll": lambda w: w.borrower(3, w.cD, 800, w.cP, 1000), "usdt_debt_eth_coll": lambda w: w.borrower(4, w.cW, 0.4, w.cT, 1000),
         "usdc_debt_usdt_coll": lambda w: w.borrower(5, w.cT, 800, w.cD, 1000)}


@need_evm
@pytest.mark.parametrize("what", sorted(CASES))
def test_chosen_plan_pays_the_owner(what, u, chain, monkeypatch):
    """試算の儲け ＝ 本当に置いた契約で owner の残高が増える額。契約にも router にも何も残らない。1 多く求めると全部取り消し。"""
    w = World(u, chain, monkeypatch)
    who = CASES[what](w)
    res, st, kept = run(u, w, who, monkeypatch)
    assert res["sim_positive_step"] == 1 and res["opportunities"] == 1 and res["errors"] == 0, res
    row = res["candidates"][0]
    assert 25 < row["profit_usd"] < 55 and row["repay_usd"] > 100 and row["cash"] in u.CASH          # 返済 500 ドル × 報奨 10% − 手数料
    assert res["intents"][0]["data"].startswith("0x" + u.S_RUN.hex()) and res["intents"][0]["chain"] == "ethereum"
    ex, args = w.deploy("", ["address"], [w.me], code=w.arts["exec"]["bin"]), kept[0][1]
    before = w.bal(row["cash"], w.me)
    with pytest.raises(RuntimeError):
        _rpc(w.url, "eth_call", [{"from": w.me, "to": ex, "data": "0x" + u.run_data(st, *args, row["profit_raw"] + 1, ex).hex()}, "latest"])
    w._send({"to": ex, "data": "0x" + u.run_data(st, *args, row["profit_raw"], ex).hex()})
    assert w.bal(row["cash"], w.me) - before == row["profit_raw"] > 0
    for tok in (w.W, w.D, w.T, w.P, w.cW, w.cD, w.cT, w.cP):
        assert w.bal(tok, ex) == 0 and (tok == w.P or w.bal(tok, w.router) == 0)
    res2, _ = w.step(who, st)                                                                         # 同じ機会は 2 回数えない
    assert res2["sim_positive_step"] == 0


@need_evm
def test_interest_not_yet_booked_is_seen(u, chain, monkeypatch):
    """契約の保存値では健全、利息を足すと割れている人を見つけ、stale_short に数える。"""
    w = World(u, chain, monkeypatch)
    who = w.borrower(6, w.cT, 800, w.cP, 1000)
    w.tx(w.comp, "setShort(address,uint256)", who, 0)
    res, _ = w.step(who)
    assert res["shortfall_accounts"] == 0 and res["stale_short"] == 0
    w.tx(w.comp, "setPending(address,uint256)", who, 5 * E18)
    res, _ = w.step(who)
    assert res["shortfall_accounts"] == 1 and res["stale_short"] == 1 and res["sim_positive_step"] == 1, res


@need_evm
def test_healthy_too_expensive_and_strangers(u, chain, monkeypatch):
    """健全な人の清算は取り消し。wARS が見込みより高ければ買う所で取り消し。owner 以外は呼べない。"""
    w = World(u, chain, monkeypatch)
    who = w.borrower(7, w.cT, 800, w.cP, 1000)
    pad = u.BUY_PAD
    monkeypatch.setattr(u, "BUY_PAD", 1.0)                      # 1.01 倍要るのに 1.00 倍しか用意しない
    res, st = w.step(who)
    assert res["opportunities"] == 1 and res["sim_positive_step"] == 0 and "intents" not in res, res
    monkeypatch.setattr(u, "BUY_PAD", pad)
    w.tx(w.comp, "setShort(address,uint256)", who, 0)
    row, _, why = u.best_of(st, w.comp, who, [(500.0, w.cP, w.cT, 499 * E18)], u.prices(st), 10 ** 9, time.time(), time.time() + 60)
    assert row is None and why == "sim_revert_protocol"
    ex = w.deploy("", ["address"], [A(0x1234)], code=w.arts["exec"]["bin"])
    with pytest.raises(RuntimeError):
        _rpc(w.url, "eth_call", [{"from": w.me, "to": ex, "data": "0x" + u.S_RUN.hex() + encode([u.STEP + "[]", "address", "uint256", "address[]"], [[], w.D, 1, []]).hex()}, "latest"])
