"""fb_redeem_jarvis_poly（Jarvis の jJPY を Curve で安く買い、公式の口で USDC.e に払い戻す）のテスト。

前半はネットワークなし。後半は anvil の、設定に書いてある実際の番地に、組・Curve・払い戻しの口のまね（bots/fb_redeem_jarvis_poly/contracts/test/Mocks.sol）を置き、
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
NAME = "fb_redeem_jarvis_poly"
E18 = 10 ** 18
M6 = 10 ** 6


def load():
    spec = importlib.util.spec_from_file_location(NAME + "_unit", ROOT / "bots" / NAME / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture
def u():
    return load()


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
    assert u.INTERVAL_SEC >= 30 and u.ENABLED is True and u.RELAY == "http://127.0.0.1:8545/paper/polygon"
    man = (d / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + NAME, "type:", "earner_evidence:", "chain: polygon", "exploration_only: false", "guarantor: atomic_revert"):
        assert key in man
    for w in ("期待値", "うまくいっている印", "だめな印", "待っている出来事", "一度きり：いいえ", "正直な限界") + u.EARNERS[:3]:
        assert w in src[:6000]
    cfg = ai_live.load_yaml_flat(d / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and cfg["chains"] == ["polygon"]
    assert not (d / "live" / "Contract.sol").exists()
    assert "5 ブロック" in (d / "DISABLED").read_text(encoding="utf-8")       # 今の送る速さでは間に合わないので止めて入れた
    assert ai_live.selector_of((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()
    assert u.PROFIT in {k.lower() for k in ai_live.CASH["polygon"]}


def test_curve_math_equals_the_real_pools(u):
    """2026-12-25、ブロック 99669001 の本物の balances と get_dy（公開 RPC で読んだ値）。"""
    a = (42996129484556492275888, 443192078265346816925236, 200, 4000000)
    b = (1275601368608006513257147, 88411642411980707757217, 200, 4000000)
    assert [u.curve_dy(*a, x * E18) for x in (1000, 20000, 100000)] == [926405718498319939756, 17673075080836078981176, 40906120634955386210510]
    assert [u.curve_dy(*b, x * E18) for x in (1000, 20000, 100000)] == [1141106680193622419302, 22327162771412893625934, 106664200146445515932056]
    assert u.curve_dy(0, 1, 200, 0, E18) == 0 and u.curve_dy(*a, 0) == 0


def test_steps_only_call_known_places(u):
    me = A(0xE1)
    plan = [(0, 5 * E18, 31), (1, 7 * E18, 42)]
    steps, profit, low, sweep = decode(u.RUN_TYPES, u.run_data(plan, 9, me)[4:])
    assert profit == u.USDCE and low == 9 and list(sweep) == [u.JJPY, u.ROUTES[0][3], u.ROUTES[1][3]] and len(steps) == 2
    for (to, cb, tok, _, data), (i, y, owed) in zip(steps, plan):
        _, pair, curve, jpyc = u.ROUTES[i]
        assert to == cb == pair and tok == u.ZERO and data[:4] == u.sel("swap(uint256,uint256,address,bytes)")
        o0, o1, rcpt, raw = decode(["uint256", "uint256", "address", "bytes"], data[4:])
        assert (o0, o1, rcpt) == (0, y, me)
        inner = decode([u.STEP_T], raw)[0]
        assert [s[0] for s in inner] == [jpyc, curve, u.JJPY, u.JARVIS, u.USDCE] and all(s[1] == u.ZERO for s in inner)
        assert [(s[2], s[3]) for s in inner] == [(jpyc, 36), (jpyc, 68), (u.JJPY, 36), (u.JJPY, 4), (u.ZERO, 0)]
        assert inner[4][4] == u.cd("transfer(address,uint256)", pair, owed)
        n, mn, exp, who = decode(["(uint256,uint256,uint256,address)"], inner[3][4][4:])[0]
        assert (n, mn, who) == (0, 0, me) and exp > 4_000_000_000
        assert int(u.USDCE, 16) < int(jpyc, 16)                              # 組の token0 は USDC.e


def test_min_profit(u):
    assert u.min_profit_for(100, 100) is None and u.min_profit_for(1000, 100) == 500 and u.min_profit_for(200, 100) == 151


def test_takes_are_judged_by_blocks(u, monkeypatch):
    """取られた印：WIN_BLOCKS（5）以上前に黒字に見えていた → won、それより後か見えていない → lost。他人の利益は数えない。"""
    log = {"transactionHash": "0x" + "11" * 32, "blockNumber": hex(105), "topics": [u.T_REDEEM, "0x" + "0" * 24 + u.EARNERS[0][2:]], "data": "0x" + (5 * E18).to_bytes(32, "big").hex()}
    monkeypatch.setattr(u, "rpc", lambda *a, **k: [log])
    for opened, want in ((100, "won_race"), (101, "lost_race"), (None, "lost_race")):
        st = {"left": 10, "left_block": 104, "open": {"block": opened} if opened else None}
        res = {"fail_kind": {}, "errors": 0}
        u.takes(st, res, {"left": 5, "block": 105})
        assert st["open"] is None                                          # 取られた後は、新しい機会として数え直す
        assert st["race_cum"][want] == 1 and st["takes"][0]["earner"] is True and st["takes"][0]["jjpy"] == 5 and "est_net_usd" not in res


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


POL = 0.06
PRICE = 6_158_000_000            # 1 枚 0.006158 USDC.e


@pytest.fixture
def env(u, chain, monkeypatch):
    """12-25 の本物に近い形：組は JPYC 98.7 万・USDC.e 5,300（JPYC が安い）、Curve は jJPY 43 万・JPYC 44 万、払い戻しは 1 枚 0.006158。もう 1 本の道は差が無い。"""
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

    def bal(tok, who):
        return int(_rpc(url, "eth_call", [{"to": tok, "data": "0x" + u.cd("balanceOf(address)", who).hex()}, "latest"]), 16)

    put = [("Multicall", u.MULTICALL3), ("Token", u.USDCE), ("Token", u.JJPY), ("Jarvis", u.JARVIS), ("V3", u.V3_WPOL_USDCE)]
    for _, pair, curve, jpyc in u.ROUTES:
        put += [("Pair", pair), ("Curve", curve), ("Token", jpyc)]
    for name, at in put:
        _rpc(url, "anvil_setCode", [at, "0x" + arts[name]["bin-runtime"]])

    def pool(i, usdc, jpyc_n, jj, jy):
        _, pair, curve, jpyc = u.ROUTES[i]
        t(u.USDCE, "set(address,uint256)", pair, int(usdc * M6))
        t(jpyc, "set(address,uint256)", pair, jpyc_n * E18)
        t(u.JJPY, "set(address,uint256)", curve, jj * E18)
        t(jpyc, "set(address,uint256)", curve, jy * E18)
        t(pair, "init(address,address)", u.USDCE, jpyc)
        t(curve, "init(address,address,uint256,uint256)", u.JJPY, jpyc, 200, 4_000_000)

    pool(0, 5_300, 987_000, 430_000, 440_000)
    pool(1, 6_200, 987_000, 430_000, 440_000)
    t(u.JARVIS, "init(address,address,uint256,uint256,bytes32)", u.USDCE, u.JJPY, 4_000_000 * E18, PRICE, bytes.fromhex(u.T_REDEEM[2:]))
    t(u.JARVIS, "setFrozen(bool)", False)
    t(u.USDCE, "set(address,uint256)", u.JARVIS, 100_000 * M6)
    t(u.V3_WPOL_USDCE, "set(uint160)", int((POL / 1e12) ** 0.5 * 2 ** 96))
    t(u.USDCE, "set(address,uint256)", me, 0)
    monkeypatch.setattr(u, "RELAY", url)
    monkeypatch.setattr(u, "WATCH_SEC", 0)
    ex = tx({"data": "0x" + arts["SharedExecutor"]["bin"] + encode(["address"], [me]).hex()})["contractAddress"].lower()
    u.RUNNER_CTX = {"executors": {"polygon": ex}}
    return {"u": u, "url": url, "t": t, "tx": tx, "bal": bal, "me": me, "ex": ex, "pool": pool}


def clean(env):
    """契約には何も残らず、owner に届くのは USDC.e だけ。"""
    u = env["u"]
    for tok in (u.USDCE, u.JJPY, u.ROUTES[0][3], u.ROUTES[1][3]):
        assert env["bal"](tok, env["ex"]) == 0
        assert tok == u.USDCE or env["bal"](tok, env["me"]) == 0


@need_evm
def test_embedded_runtime_is_the_shared_executor(u, chain):
    now, got = chain[1]["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:]
    assert len(now) == len(got) > 4000
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


@need_evm
def test_from_step_to_receipt(env):
    """黒字の時：手元の計算 ＝ 試算 ＝ owner に届いた額。契約に何も残らず、取った後は差が無い。"""
    u = env["u"]
    st = {}
    r = u.step(st)
    c = r["candidate"]
    assert r["errors"] == 0 and r["opportunities"] == r["positive"] == r["sim_positive_step"] == 1 and len(r["intents"]) == 1, r
    assert c["result"] == "sim_ok" and c["route"] == "J2" and abs(c["usdc_raw"] / 1e6 - c["est_usdc"]) < 0.0002 and c["usdc_raw"] > 5 * M6, c
    assert abs(r["est_net_usd"] - (c["usdc_raw"] / 1e6 - c["gas_usd"])) < 0.001
    _, _, low, _ = decode(u.RUN_TYPES, bytes.fromhex(r["intents"][0]["data"][2:])[4:])
    assert low == c["usdc_raw"] // 2
    env["tx"]({"to": env["ex"], "data": r["intents"][0]["data"]})
    assert env["bal"](u.USDCE, env["me"]) == c["usdc_raw"]
    clean(env)
    r = u.step(st)
    assert "intents" not in r and r["positive"] == 0 and r["sim_positive_now"] == 0, r
    assert r["last_takes"][-1]["by"] == env["ex"] and r["last_takes"][-1]["race"] == "ours" and r["race_cum"]["lost_race"] == 0      # 自分の取引は勝ち負けに数えない


@need_evm
def test_best_size_beats_neighbours(env):
    """選んだ量は、1 割多くても少なくても増えない（本物の手順の試算で）。"""
    u = env["u"]
    st = u.look()
    q = st["routes"][0]
    est, y = u.best_size(q, st["rate"], st["left"])
    got = [u.simulate([(0, z, u.v2_cost(q["r_usdc"], q["r_jpyc"], z))]) for z in (y * 9 // 10, y, y * 11 // 10)]
    assert got[1] >= got[0] and got[1] >= got[2] and abs(got[1] - est) <= 2


@need_evm
def test_both_routes_in_one_tx(env):
    u = env["u"]
    env["pool"](1, 5_400, 987_000, 430_000, 440_000)
    r = u.step({})
    c = r["candidate"]
    assert c["route"] == "J2+J1" and len(c["jpyc"]) == 2 and len(r["intents"]) == 1, r
    env["tx"]({"to": env["ex"], "data": r["intents"][0]["data"]})
    assert env["bal"](u.USDCE, env["me"]) == c["usdc_raw"]
    clean(env)


@need_evm
def test_reverts_when_taken_first_or_frozen(env):
    """先に取られた・払い戻しが止まった → 全部取り消し。何も動かない。試算も失敗として数える。"""
    u = env["u"]
    data = u.step({})["intents"][0]["data"]
    env["pool"](0, 5_800, 987_000, 430_000, 440_000)                       # JPYC の値段が戻った
    env["tx"]({"to": env["ex"], "data": data}, ok=False)
    assert env["bal"](u.USDCE, env["me"]) == 0
    clean(env)
    env["pool"](0, 5_300, 987_000, 430_000, 440_000)
    env["t"](u.JARVIS, "setFrozen(bool)", True)
    r = u.step({})
    assert r["positive"] == 0 and "intents" not in r and r["fail_kind"] == {"sim_revert_protocol": 1} and r["errors"] == 0, r


@need_evm
def test_no_gap_and_no_executor(env):
    """差が無ければ読み取り 1 回だけで終わる。共有の契約が無ければ、プラスは数えるが依頼は出さない。同じ機会は二重に数えない・出し直さない。"""
    u = env["u"]
    st = {}
    r = u.step(st)
    assert len(r["intents"]) == 1
    env["t"](u.JARVIS, "setFrozen(bool)", False)                           # ブロックを進めるだけ
    r = u.step(st)
    assert "intents" not in r and r["sim_positive_now"] == 1 and r["positive"] == 0 and r["opportunities"] == 0, r
    u.RUNNER_CTX = {}
    r = u.step({})
    assert r["positive"] == 1 and "intents" not in r
    env["pool"](0, 6_100, 987_000, 430_000, 440_000)
    seen = []
    real = u.rpc
    u.rpc = lambda m, p, timeout=10: (seen.append(m), real(m, p, timeout))[1]
    r = u.step({})
    assert r["fail_kind"] == {"no_opportunity": 1} and seen == ["eth_call"], (r, seen)


@need_evm
def test_left_caps_the_size(env):
    """払い戻しの残りが少ない時も、残りより多く頼まない（頼むと口が断る）。"""
    u = env["u"]
    env["t"](u.JARVIS, "init(address,address,uint256,uint256,bytes32)", u.USDCE, u.JJPY, 12_000 * E18, PRICE, bytes.fromhex(u.T_REDEEM[2:]))
    r = u.step({})
    assert r["candidate"]["result"] == "sim_ok" and r["positive"] == 1, r
    env["tx"]({"to": env["ex"], "data": r["intents"][0]["data"]})
    clean(env)
