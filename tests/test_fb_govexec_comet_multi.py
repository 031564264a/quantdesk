"""fb_govexec_comet_multi（Compound v3 の畳みの実行・引き取り・割引の買い取りを 1 取引に）のテスト。

前半はネットワークなし。後半は anvil の、設定に書いてある実際の番地に、まね（bots/fb_govexec_comet_multi/contracts/test/Mocks.sol）を置き、
共有の実行契約そのもの（live/shared/Executor.sol）に、単位が出した依頼をそのまま流す（anvil・solc が無ければ飛ばす。飛ばしたものは確かめたことにしない）。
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
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
NAME = "fb_govexec_comet_multi"
E18 = 10 ** 18


def A(n):
    return "0x%040x" % n


@pytest.fixture
def u():
    spec = importlib.util.spec_from_file_location(NAME + "_unit", ROOT / "bots" / NAME / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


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
    assert u.INTERVAL_SEC >= 30 and u.ENABLED is True and u.RELAY == "http://127.0.0.1:8545/paper/"
    man = (d / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + NAME, "type:", "earner_evidence:", "exploration_only: false", "guarantor: atomic_revert"):
        assert key in man
    for w in ("期待値", "うまくいっている印", "だめな印", "待っている出来事", "一度きり", "正直な限界", "0x30386114a358e31e34b5660ecd50b133d70b3f7008ae4243625acd904c2b2036"):
        assert w in src[:6000]
    cfg = ai_live.load_yaml_flat(d / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and cfg["chains"] == list(u.CHAINS)
    assert not (d / "live" / "Contract.sol").exists()
    assert ai_live.selector_of((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()
    cash = {k.lower() for ch in u.CHAINS for k in ai_live.CASH[ch]}
    assert set(u.CASH_BASES) <= cash                         # 利益の通貨は、送る係が換金できるお金と認めるものだけ
    for ch, c in u.CHAINS.items():
        assert c["usdc"] in {k.lower() for k in ai_live.CASH[ch]}
        for a in (c["receiver"], c["weth"], c["usdc"], *c["comets"], *c["v3"], *c["cl"], *c["alg"], *c.get("sync", ()), *(x for _, x in c["lenders"]), *c["native"]):
            assert len(a) == 42 and a == a.lower() and int(a, 16) > 0


def test_event_name_matches_the_real_log(u):
    """Comet の Withdraw(address,address,uint256)。"""
    assert u.T_WITHDRAW == "0x9b1bfa7fa9ee420a16e124f794c35ac9f90472acc99140eb2f6447c714cad8eb"


def test_proposal_and_cuts(u):
    enc = lambda *w: b"".join(x.to_bytes(32, "big") for x in w)  # noqa: E731
    assert u.proposal(enc(16, 0, 1795580385, 1)) == (1795580385, True)
    assert u.proposal(enc(16, 1795580385, 0)) == (1795580385, False)
    assert u.proposal(b"") == (0, False)
    b = {("c", "x"): ("f", 85 * 10 ** 16), ("c", "y"): ("g", 80 * 10 ** 16), ("d", "x"): ("f", 85 * 10 ** 16)}
    assert u.cuts(b, b) == {}
    assert u.cuts(b, {**b, ("c", "x"): ("f", 5 * 10 ** 15)}) == {"c": [["x", 0.85, 0.005]]}
    assert list(u.cuts(b, {**b, ("d", "x"): ("f2", 85 * 10 ** 16)})) == ["d"]      # 値段の係が替わるだけでも見る
    assert u.cuts(b, {**b, ("c", "x"): ("f", 90 * 10 ** 16)}) == {}                # 上げるだけなら割れない


def test_min_profit(u):
    assert u.min_profit_for(100, 10) == 50 and u.min_profit_for(100, 50) == 76 and u.min_profit_for(10, 10) is None


def test_quiet_time_reads_once_an_hour(u, monkeypatch):
    n = []
    monkeypatch.setattr(u, "rpc", lambda *a, **k: n.append(a) or (_ for _ in ()).throw(u.RpcError({"message": "denied"})))
    now = time.time()
    st = {c: {"look_t": now} for c in u.CHAINS}
    r = u.step(st)
    assert n == [] and r["fail_kind"] == {"no_opportunity": 1} and r["errors"] == 0


def test_dead_relay_does_not_hammer(u, monkeypatch):
    n = []

    def dead(*a, **k):
        n.append(a)
        raise requests.exceptions.ReadTimeout("timed out")
    monkeypatch.setattr(u, "rpc", dead)
    st = {}
    r = u.step(st)
    assert r["errors"] == len(u.CHAINS) == len(n) and r["positive"] == 0
    u.step(st)
    assert len(n) == len(u.CHAINS)                            # 5 分は聞き直さない


def test_log_width_narrows_and_recovers(u, monkeypatch):
    mode = {"bad": True}

    def fake(chain, method, params, timeout=20):
        if mode["bad"]:
            raise u.RpcError({"message": "query exceeds block range limit"})
        return []
    monkeypatch.setattr(u, "rpc", fake)
    st, res = {}, {"fail_kind": {}, "errors": 0}
    u.scan_borrowers("optimism", st, 5_000_000, {"0xc"}, res)
    assert st["chunk"] == 5_000 and res["fail_kind"] == {"rpc_range": 1} and st["back"] == 5_000_001      # 読めなかった所は飛ばさない
    mode["bad"] = False
    u.scan_borrowers("optimism", st, 5_000_010, {"0xc"}, res)
    assert st["chunk"] == 10_000 and st["back"] < 5_000_001 and st["fwd"] == 5_000_011


# ---------- anvil ----------

def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=15).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


@pytest.fixture(scope="module")
def chain():
    if not (ANVIL and SOLC):
        pytest.skip("anvil/solc が無い")
    arts = solc_json(ROOT / "bots" / NAME / "contracts" / "test" / "Mocks.sol")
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
    yield url, arts
    p.terminate()


COLL, POOL, TL = A(0xC011), A(0x2001), A(0x3001)
U1, U2, SAFE = A(0x901), A(0x902), A(0x903)


@pytest.fixture
def env(u, chain, monkeypatch):
    """担保は 1 枚 2,000 ドル（6 桁の base）、池の値段は 1,990 ドル・手数料 0.3%。清算の基準を 0.85 → 0.005 に下げる予約が 1 件。
    U1：担保 5 枚・借金 6,000。U2：担保 1 枚・借金 1,000。どちらも実行の前は割れていない。SAFE：借金なし。"""
    url, arts = chain
    snap = _rpc(url, "evm_snapshot", [])
    me = _rpc(url, "eth_accounts", [])[0]
    c = {**u.CHAINS["unichain"], "weth": A(0xE77), "comets": (u.CHAINS["unichain"]["comets"][0],), "native": (u.CHAINS["unichain"]["comets"][0], COLL)}
    monkeypatch.setattr(u, "CHAINS", {"unichain": c})

    def tx(d, ok=True):
        h = _rpc(url, "eth_sendTransaction", [{"from": me, "gas": hex(12_000_000), **d}])
        for _ in range(200):
            r = _rpc(url, "eth_getTransactionReceipt", [h])
            if r:
                break
            time.sleep(0.05)
        assert (r["status"] == "0x1") is ok
        return r

    def t(to, sig, *args):
        return tx({"to": to, "data": "0x" + u.cd(sig, *args).hex()})

    def bal(tok, who):
        return int(_rpc(url, "eth_call", [{"to": tok, "data": "0x" + u.cd("balanceOf(address)", who).hex()}, "latest"]), 16)

    usdc, comet = c["usdc"], c["comets"][0]
    for name, at in (("Multicall", u.MULTICALL3), ("Token", usdc), ("Token", COLL), ("Comet", comet), ("Receiver", c["receiver"]), ("Pool", POOL), ("Factory", c["v3"][0]),
                     ("Morpho", c["lenders"][0][1])):
        _rpc(url, "anvil_setCode", [at, "0x" + arts[name]["bin-runtime"]])
    t(comet, "init(address,address,address)", usdc, COLL, TL)
    # 池の n は token1 / token0（最小の単位どうし、1e18 倍）
    t(POOL, "init(address,address,uint256,uint256)", *((COLL, usdc, 1990 * 10 ** 6, 3000) if int(COLL, 16) < int(usdc, 16) else (usdc, COLL, 10 ** 30 // 1990, 3000)))
    t(c["v3"][0], "set(address,address,address)", COLL, usdc, POOL)
    for a in (COLL, usdc):
        t(a, "mint(address,uint256)", POOL, 10 ** 24)
    t(COLL, "mint(address,uint256)", comet, 100 * E18)
    t(usdc, "mint(address,uint256)", c["lenders"][0][1], 10 ** 12)
    t(comet, "open(address,uint256,uint256)", U1, 5 * E18, 6000 * 10 ** 6)
    t(comet, "open(address,uint256,uint256)", U2, E18, 1000 * 10 ** 6)
    t(comet, "open(address,uint256,uint256)", SAFE, E18, 0)
    monkeypatch.setattr(u, "RELAY", url + "/?chain=")      # anvil は道の付いた URL を断る
    ex = tx({"data": "0x" + arts["SharedExecutor"]["bin"] + encode(["address"], [me]).hex()})["contractAddress"].lower()
    u.RUNNER_CTX = {"executors": {"unichain": ex}}
    ts = int(_rpc(url, "eth_getBlockByNumber", ["latest", False])["timestamp"], 16)
    opens = ts + 86400
    t(c["receiver"], "init(uint256,uint256,address,uint256)", 7, opens, comet, 5 * 10 ** 15)

    def open_now():
        _rpc(url, "evm_setNextBlockTimestamp", [opens])
        _rpc(url, "evm_mine", [])

    yield {"u": u, "url": url, "t": t, "tx": tx, "bal": bal, "me": me, "ex": ex, "c": c, "opens": opens, "open": open_now, "comet": comet, "usdc": usdc, "st": {}}
    _rpc(url, "evm_revert", [snap])


def send(env, it, ok=True):
    before = env["bal"](env["usdc"], env["me"])
    env["tx"]({"to": env["ex"], "data": it["data"]}, ok)
    return env["bal"](env["usdc"], env["me"]) - before


def clean(env):
    """契約には何も残らず、owner に届くのは USDC だけ。"""
    assert env["bal"](env["usdc"], env["ex"]) == env["bal"](COLL, env["ex"]) == env["bal"](COLL, env["me"]) == 0


def live(env):
    return env["st"]["unichain"]["pending"]["7"]


@need_evm
def test_embedded_runtime_is_the_shared_executor(u, chain):
    now, got = chain[1]["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:]
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert len(now) == len(got) > 4000 and got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


@need_evm
def test_finds_the_proposal_and_rehearses(env):
    r = env["u"].step(env["st"])
    p = r["chains"]["unichain"]["pending"][0]
    assert r["errors"] == 0, r
    assert p["id"] == 7 and p["opens"] == env["opens"] and p["cut"] == {env["comet"]: [[COLL, 0.85, 0.005]]}
    assert r["chains"]["unichain"]["borrowers"] == 3          # Withdraw のログから集めた
    # 割引 0.6 × 0.2 ＝ 12%。1 枚 1,760 ドルで 6 枚買い、1,990 × 0.997 で売る（Morpho の手数料は 0）
    assert p["rehearsal"]["result"] == "sim_ok" and p["rehearsal"]["users"] == 2
    assert p["rehearsal"]["usd"] == pytest.approx(6 * (1990 * 0.997 - 1760), rel=1e-3)
    assert r["positive"] == r["opportunities"] == 0 and not r.get("intents")      # 開く前は成績にも依頼にも数えない


@need_evm
def test_intent_runs_everything_in_one_transaction(env):
    env["u"].step(env["st"])
    env["open"]()
    r = env["u"].step(env["st"])
    assert r["positive"] == r["opportunities"] == 1 and len(r["intents"]) == 1, r
    it = r["intents"][0]
    assert it["chain"] == "unichain" and set(it) == {"chain", "why", "data"}
    got = send(env, it)
    assert got == pytest.approx(live(env)["live"]["usd"] * 1e6, abs=51)             # 届く額 ＝ 試算（usd は小数 4 桁に丸めてある）
    clean(env)
    r = env["u"].step(env["st"])                              # もう残っていない。同じ機会を 2 回数えない
    assert r["positive"] == 0 and not r.get("intents")


@need_evm
def test_second_place_takes_the_rest(env):
    """他人が実行と U1 の引き取りを済ませた後：残った U2 を引き取り、在庫を全部買う（Scroll の 15 秒後の人と同じ形）。"""
    u, t = env["u"], env["t"]
    u.step(env["st"])
    env["open"]()
    t(env["c"]["receiver"], "executeProposal(uint256)", 7)
    t(env["comet"], "absorb(address,address[])", A(1), [U1])
    r = u.step(env["st"])
    assert len(r["intents"]) == 1 and live(env)["exec_seen_block"] and live(env)["live"]["users"] == 1, r
    assert send(env, r["intents"][0]) == pytest.approx(6 * (1990 * 0.997 - 1760) * 1e6, rel=1e-3)
    clean(env)


@need_evm
def test_race_inside_the_same_block(env):
    """依頼を作った後で他人が実行と引き取りを全部済ませても、在庫が残っていれば取れる。在庫も取られていれば全部取り消し。"""
    u, t = env["u"], env["t"]
    u.step(env["st"])
    env["open"]()
    it = u.step(env["st"])["intents"][0]
    snap = _rpc(env["url"], "evm_snapshot", [])
    t(env["c"]["receiver"], "executeProposal(uint256)", 7)
    t(env["comet"], "absorb(address,address[])", A(1), [U1, U2])
    assert send(env, it) > 1300 * 10 ** 6
    clean(env)
    _rpc(env["url"], "evm_revert", [snap])
    t(env["c"]["receiver"], "executeProposal(uint256)", 7)
    t(env["comet"], "absorb(address,address[])", A(1), [U1, U2])
    t(env["usdc"], "mint(address,uint256)", env["me"], 10 ** 10)
    t(env["usdc"], "approve(address,uint256)", env["comet"], 10 ** 10)
    t(env["comet"], "buyCollateral(address,uint256,uint256,address)", COLL, 0, 5000 * 10 ** 6, A(5))
    assert send(env, it, ok=False) == 0
    assert env["bal"](COLL, env["ex"]) == 0


@need_evm
def test_reverts_when_the_price_fell(env):
    u = env["u"]
    u.step(env["st"])
    env["open"]()
    it = u.step(env["st"])["intents"][0]
    a, b, n = (COLL, env["usdc"], 1700 * 10 ** 6) if int(COLL, 16) < int(env["usdc"], 16) else (env["usdc"], COLL, 10 ** 30 // 1700)
    env["t"](POOL, "init(address,address,uint256,uint256)", a, b, n, 3000)
    assert send(env, it, ok=False) == 0                       # 実行も引き取りも巻き戻る
    assert int(_rpc(env["url"], "eth_call", [{"to": env["c"]["receiver"], "data": "0x" + u.cd("done()").hex()}, "latest"]), 16) == 0
    r = u.step(env["st"])
    assert not r.get("intents") and live(env)["live"]["result"] == "no_profit"


@need_evm
def test_not_for_sale_and_no_change(env):
    u = env["u"]
    env["t"](env["comet"], "setReserves(int256)", 10 ** 13)    # 準備金が目標を超えていれば売られない
    r = u.step(env["st"])
    assert r["chains"]["unichain"]["pending"][0]["rehearsal"]["result"] == "no_stock"
    env["t"](env["c"]["receiver"], "init(uint256,uint256,address,uint256)", 7, env["opens"], env["comet"], 85 * 10 ** 16)
    st = {}
    r = u.step(st)                                            # 基準の変わらない予約は覚えない＝借り手も集めない
    c = r["chains"]["unichain"]
    assert c["pending"] == [] and c["seen"][0]["cut"] == 0 and c["borrowers"] == 0 and r["errors"] == 0


@need_evm
def test_ethereum_style_governor(env):
    """Ethereum の Governor（state 5＝待ち・7＝実行済み、proposalEta、execute）でも同じ流れになる。"""
    u, t = env["u"], env["t"]
    env["c"]["governor"] = True
    t(env["c"]["receiver"], "setGov(bool)", True)
    r = u.step(env["st"])
    p = r["chains"]["unichain"]["pending"][0]
    assert p["opens"] == env["opens"] and p["rehearsal"]["result"] == "sim_ok", r
    env["open"]()
    it = u.step(env["st"])["intents"][0]
    assert send(env, it) == pytest.approx(live(env)["live"]["usd"] * 1e6, abs=51)
    clean(env)
    u.step(env["st"])
    assert live(env)["exec_seen_block"]                       # 実行済みになったことも見える


@need_evm
def test_forgets_after_six_hours(env):
    u = env["u"]
    u.step(env["st"])
    env["open"]()
    env["t"](env["c"]["receiver"], "executeProposal(uint256)", 7)
    u.step(env["st"])
    live(env)["exec_t"] -= u.KEEP_SEC + 1
    r = u.step(env["st"])
    c = r["chains"]["unichain"]
    assert c["pending"] == [] and c["done"][0]["race"] == "lost_race" and c["race_cum"]["lost_race"] == 1


@need_evm
def test_splits_one_collateral_over_two_pools(env, chain, monkeypatch):
    """売り場が浅い時は、同じ担保を 2 つの売り場に分ける（Scroll の先頭の人は 5 つに分けていた）。"""
    u, t, c = env["u"], env["t"], env["c"]
    a, b, p2, f2 = *sorted((COLL, env["usdc"]), key=lambda x: int(x, 16)), A(0x2002), A(0x4002)
    for name, at in (("Shallow", POOL), ("Shallow", p2), ("Factory", f2)):
        _rpc(env["url"], "anvil_setCode", [at, "0x" + chain[1][name]["bin-runtime"]])
    for p in (POOL, p2):
        t(p, "init(address,address,address,uint256,uint256)", a, b, COLL, 1990 * 10 ** 6, 3 * E18)
        t(env["usdc"], "mint(address,uint256)", p, 10 ** 15)
    t(f2, "set(address,address,address)", COLL, env["usdc"], p2)
    monkeypatch.setitem(c, "v3", (c["v3"][0], f2))
    u.step(env["st"])
    env["open"]()
    r = u.step(env["st"])
    got = send(env, r["intents"][0])
    bought = live(env)["live"]["bought"]
    assert len(bought) == 2 and {x[0] for x in bought} == {COLL}
    assert got == pytest.approx(live(env)["live"]["usd"] * 1e6, abs=51) and got > 3 * (1990 - 1760) * 10 ** 6 * 1.5
    clean(env)


@need_evm
def test_other_base_ends_in_usdc_and_sync_route(env, chain, monkeypatch):
    """base が換金できるお金の一覧に無い時は、同じ取引の終わりに USDC へ替える。売り場が SyncSwap（呼び返し無し）でも通る。"""
    u, t, c = env["u"], env["t"], env["c"]
    other, sync, p2 = A(0xBA5E), A(0x5C), A(0x2002)
    for name, at in (("Token", other), ("Sync", sync), ("Pool", p2)):
        _rpc(env["url"], "anvil_setCode", [at, "0x" + chain[1][name]["bin-runtime"]])
    t(env["comet"], "init(address,address,address)", other, COLL, TL)
    t(sync, "init(address,address,uint256)", COLL, other, 1990 * 10 ** 6)
    for k in (COLL, other):
        t(k, "mint(address,uint256)", sync, 10 ** 24)
        t(k, "mint(address,uint256)", p2, 10 ** 24)
    t(env["usdc"], "mint(address,uint256)", p2, 10 ** 24)
    t(other, "mint(address,uint256)", c["lenders"][0][1], 10 ** 12)
    a, b = sorted((other, env["usdc"]), key=lambda x: int(x, 16))
    t(p2, "init(address,address,uint256,uint256)", a, b, E18, 100)
    t(c["v3"][0], "set(address,address,address)", other, env["usdc"], p2)
    monkeypatch.setitem(c, "sync", (sync,))
    u.step(env["st"])
    env["open"]()
    r = u.step(env["st"])
    assert len(r["intents"]) == 1, r
    got = send(env, r["intents"][0])
    assert got == pytest.approx(6 * (1990 - 1760) * 1e6, rel=1e-3)
    assert env["bal"](other, env["ex"]) == env["bal"](other, env["me"]) == 0
    clean(env)
