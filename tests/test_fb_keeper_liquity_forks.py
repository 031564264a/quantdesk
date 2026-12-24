"""Liquity 型の清算の呼び出し 5 単位（Felix・Nerite・Quill・POWERCITY・Stabilize）のテスト。

前半はネットワークなし。後半は anvil の、設定に書いてある実際の番地に、貸し借りと売り場のまね（bots/fb_keeper_felix_hyperevm/contracts/test/Mocks.sol）を置き、
共有の実行契約そのもの（live/shared/Executor.sol）に、単位が出した依頼をそのまま流す（anvil・solc が無ければ飛ばす）。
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
UNITS = ("fb_keeper_felix_hyperevm", "fb_keeper_nerite_arb", "fb_keeper_quill_scroll", "fb_keeper_powercity_pls", "fb_keeper_stabilize_avax")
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
    for w in ("期待値", "うまくいっている印", "だめな印", "待っている出来事"):
        assert w in src[:4000]
    cfg = ai_live.load_yaml_flat(d / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and cfg["chains"] == [u.CHAIN]
    assert not (d / "live" / "Contract.sol").exists()
    assert ai_live.selector_of((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()
    assert u.PROFIT in {k.lower() for k in ai_live.CASH[u.CHAIN]}          # 利益の通貨は、送る係が換金できるお金と認めるもの


def test_units_differ_only_in_config():
    """5 つの単位は設定だけが違う（片方だけ直すと、ほかが古いまま残る）。"""
    parts = [(ROOT / "bots" / n / "unit.py").read_text(encoding="utf-8") for n in UNITS]
    assert len({s[s.index("MULTICALL3 = "):] for s in parts}) == 1


def test_config_is_complete(u):
    """届くトークンには必ず換金の道（か捨てる手順）があり、番地は小文字で形が正しい。"""
    for m in u.MARKETS:
        assert len(m) == 8 and m[2] in ("v1", "v2") and 100 < m[5] < 200 and m[6] in (8, 18) and m[3] in m[7]
        for a in (m[1], m[3], m[4], *m[7]):
            assert len(a) == 42 and a == a.lower() and int(a, 16) > 0
        for t in m[7]:
            assert t == u.PROFIT or t in u.SELLS
    assert len({m[1] for m in u.MARKETS}) == len(u.MARKETS)


def test_every_received_token_is_gone_after_the_steps(u):
    """売る手順は全部、実行時の残高を差し込む ＝ 見積もりより多く届いても手元に残らない。"""
    for i, m in enumerate(u.MARKETS):
        toks = [t for t in m[7] if t != u.PROFIT]
        steps, profit, low, sweep = decode(["(address,address,address,uint256,bytes)[]", "address", "uint256", "address[]"], u.run_data(i, ["5", "7"] if m[2] == "v2" else [A(5), A(7)], toks, 9)[4:])
        assert steps[0][0] == m[1] and steps[0][4] == u.c_batch(m, ["5", "7"] if m[2] == "v2" else [A(5), A(7)])
        assert profit == u.PROFIT and low == 9
        assert set(sweep) == {s[2] for s in steps if s[2] != "0x" + "0" * 40} and set(toks) <= set(sweep)      # 売り残しは owner へ
        for t in toks:
            assert any(s[2] == t for s in steps[1:])


def test_min_profit_covers_gas(u):
    row = {"gas_usd": 1.0, "profit_raw": 10 * 10 ** u.PROFIT_DEC}
    assert u.min_profit_for(row, 1.0) == 5 * 10 ** u.PROFIT_DEC
    assert u.min_profit_for({**row, "profit_raw": 10 ** u.PROFIT_DEC}, 1.0) is None


def test_native_price(u, monkeypatch):
    kind, _, is0, dec = u.PRICE
    want, raw = 25.0, 25.0 / 10 ** (18 - dec)
    raw = raw if is0 else 1 / raw
    ret = encode(["uint256"], [int(raw ** 0.5 * 2 ** 96)]) if kind == "v3" else encode(["uint256", "uint256"], [E18 if is0 else int(25 * E18), int(25 * E18) if is0 else E18])
    monkeypatch.setattr(u, "eth_call", lambda *a, **k: ret)
    assert abs(u.native_usd() - want) < 1e-6
    monkeypatch.setattr(u, "eth_call", lambda *a, **k: b"\0" * 64)
    assert u.native_usd() == 0.0


def test_step_survives_a_dead_relay(u, monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(ConnectionError("Max retries exceeded")))
    r = u.step({})
    for k in ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind"):
        assert k in r
    assert r["errors"] == 1 and "intents" not in r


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
    arts = solc_json(ROOT / "bots" / UNITS[0] / "contracts" / "test" / "Mocks.sol")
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


@pytest.fixture
def env(u, chain, monkeypatch):
    """設定に書いてある番地そのものに、まねの契約を置く。"""
    url, arts = chain
    me = _rpc(url, "eth_accounts", [])[0]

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

    def put(name, at):
        _rpc(url, "anvil_setCode", [at, "0x" + arts[name]["bin-runtime"]])

    def bal(tok, who):
        return int(_rpc(url, "eth_call", [{"to": tok, "data": "0x" + u.cd("balanceOf(address)", who).hex()}, "latest"]), 16)

    put("Multicall", u.MULTICALL3)
    toks = {u.PROFIT}
    for m in u.MARKETS:
        put("Troves", m[1])
        put("Feed", m[4])
        t(m[4], "set(uint256)", 10 ** m[6])
        toks |= set(m[7])
    for tok, ops in u.SELLS.items():
        toks.add(tok)
        cur = tok
        for n, op in enumerate(ops):
            if op[0] == "unwrap":
                cur = ops[n + 1][2]
                toks.add(cur)
                put("Token", tok)
                t(tok, "setUnder(address)", cur)
            elif op[0] in ("v3", "sync"):
                put("Venue", op[1])
                is0 = op[3] if op[0] == "v3" else True
                t(op[1], "set(address,address)", *((op[2], u.PROFIT) if is0 else (u.PROFIT, op[2])))
            elif op[0] == "v2r":
                put("Venue", op[1])
    for x in toks:
        put("Token", x)
    monkeypatch.setattr(u, "RELAY", url)
    monkeypatch.setattr(u, "native_usd", lambda: 10.0)
    ex = tx({"data": "0x" + arts["SharedExecutor"]["bin"] + encode(["address"], [me]).hex()})["contractAddress"].lower()
    return {"u": u, "url": url, "t": t, "tx": tx, "bal": bal, "me": me, "ex": ex, "toks": toks}


def fill(env, i, icrs):
    """市場 i に建玉を並べる。割れた 1 個につき、固定の報酬 50・担保 7 が届く。"""
    u = env["u"]
    m = u.MARKETS[i]
    fixed = u.PROFIT if m[2] == "v2" else next((x for x in m[7] if x != m[3]), m[3])
    env["t"](m[1], "set(uint256,address,uint256,address,uint256)", m[5] * 10 ** (m[6] - 2), fixed, 50 * E18, m[3], 7 * E18)
    for k, pct in enumerate(icrs):
        env["t"](m[1], "open(uint256,uint256)", 0xA000 + 256 * i + k, pct * 10 ** (m[6] - 2))


@need_evm
def test_embedded_runtime_is_the_shared_executor(u, chain):
    now, got = chain[1]["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:]
    assert len(now) == len(got) > 4000
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


@need_evm
def test_every_market_from_step_to_receipt(env):
    """市場ごとに：割れた 2 個だけを見つける → 依頼を出す → 本物の契約で通り、見込みどおり owner に届き、契約に何も残らない → 自分の分は won と数える。"""
    u = env["u"]
    u.RUNNER_CTX = {"executors": {u.CHAIN: env["ex"]}}
    for i, m in enumerate(u.MARKETS):
        for j in range(len(u.MARKETS)):
            fill(env, j, [300, 300, 300])
        fill(env, i, [300, 101, 250, 102])
        st = {}
        r = u.step(st)
        assert r["errors"] == 0 and r["broken_now"] == 2 and r["opportunities"] == 2, r
        assert r["sim_positive_step"] == 1 and len(r["intents"]) == 1, r
        assert r["nearest"][m[0]]["lowest_icr_pct"] == 101.0
        c = r["candidates"][0]
        assert c["market"] == m[0] and c["n"] == 2 and c["gas_guess"] == 0
        assert u.step(st).get("intents") is None                          # 同じ機会をすぐには出し直さない
        before = env["bal"](u.PROFIT, env["me"])
        env["tx"]({"to": env["ex"], "data": r["intents"][0]["data"]})
        assert env["bal"](u.PROFIT, env["me"]) - before == c["profit_raw"] > 0
        for tok in env["toks"]:
            assert env["bal"](tok, env["ex"]) == 0
            assert tok == u.PROFIT or env["bal"](tok, env["me"]) == 0
        env["tx"]({"to": env["ex"], "data": r["intents"][0]["data"]}, ok=False)      # 2 回目は割れた建玉が無いので取り消し
        _rpc(env["url"], "anvil_mine", ["0x2"])
        st["study_t"] = 0
        r = u.step(st)
        assert r["broken_now"] == 0 and r["race_cum"]["won_race"] == 1 and r["last_takes"][-1]["market"] == m[0], r


@need_evm
def test_last_trove_is_left_alone(env):
    u = env["u"]
    for j in range(len(u.MARKETS)):
        fill(env, j, [101])
    r = u.step({})
    assert r["errors"] == 0 and r["broken_now"] == 0 and r["fail_kind"] == {"no_opportunity": 1}
