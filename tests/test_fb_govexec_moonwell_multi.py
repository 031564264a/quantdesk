"""fb_govexec_moonwell_multi（Moonwell の決定の実行と清算を 1 取引に）のテスト。

前半はネットワークなし。後半は anvil の、設定に書いてある実際の番地に、まね（bots/fb_govexec_moonwell_multi/contracts/test/Mocks.sol）を置き、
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
NAME = "fb_govexec_moonwell_multi"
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
VAA = b"\x01\x00\x00\x00\x05\x0d" + b"\x11" * (66 * 13) + b"\x22" * 400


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
    for w in ("期待値", "うまくいっている印", "だめな印", "待っている出来事", "一度きり", "正直な限界", "0xaf696e5e771c1d8a55f9d6de3801dbb44b204976f0f6e48cc0cb9037d081561a"):
        assert w in src[:6000]
    cfg = ai_live.load_yaml_flat(d / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and cfg["chains"] == list(u.CHAINS)
    assert not (d / "live" / "Contract.sol").exists()
    assert ai_live.selector_of((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()
    for ch, c in u.CHAINS.items():
        assert c["usdc"] in {k.lower() for k in ai_live.CASH[ch]}           # 利益の通貨は、送る係が換金できるお金と認めるもの
        for a in (c["comptroller"], c["governor"], c["morpho"], c["usdc"], c["v3"], *c["cl"], *c["native_out"]):
            assert len(a) == 42 and a == a.lower() and int(a, 16) > 0


def test_event_names_match_the_real_logs(u):
    """12-25 に本物のログで見た印（Base の予約 0x8474a0a3…・実行 0xaf696e5e…）。"""
    assert u.T_QUEUED == "0xc486294e67e6b98e19d854bb8a606f314e248d45e842a98b09a51be7b13ce2a5"
    assert u.T_EXECUTED.startswith("0xaf022f6b")


def test_find_vaa(u):
    raw = b"\xd3\x7e\xbc\x73" + (201).to_bytes(32, "big") + (1).to_bytes(32, "big") + (96).to_bytes(32, "big") + len(VAA).to_bytes(32, "big") + VAA + b"\0" * 20
    assert u.find_vaa(raw) == VAA
    assert u.find_vaa(b"") is None and u.find_vaa(b"\x01\x00\x00\x00") is None and u.find_vaa(raw[:300]) is None
    assert u.find_vaa(raw.replace(len(VAA).to_bytes(32, "big"), b"\0" * 32)) is None      # 長さが合わないものは使わない


def test_pick_pair_and_room(u):
    px = 10 ** 18
    pos = [{"m": "d", "coll": 0, "borrow": 100 * E18, "price": px, "cash": 9 * E18}, {"m": "c", "coll": 200 * E18, "borrow": 0, "price": px, "cash": 10 ** 24},
           {"m": "w", "coll": 900 * E18, "borrow": 0, "price": px, "cash": 10 ** 24}]
    q = u.pick_pair(pos, E18 // 2, 11 * E18 // 10, ("w",))
    assert q["m_coll"] == "c" and q["repay"] == 50 * E18 * 999 // 1000                    # native で届く担保は選ばない・上限の半分
    pos[1]["cash"] = 11 * E18                                                           # 市場の現金が足りない → 引き出せる分まで
    assert 9.7 < u.pick_pair(pos, E18 // 2, 11 * E18 // 10, ("w",))["repay_usd"] < 9.81
    assert u.pick_pair(pos[:1], E18 // 2, 11 * E18 // 10, ()) is None and u.pick_pair(pos[1:], E18 // 2, 11 * E18 // 10, ()) is None
    assert u.lost_room({"c": 100 * E18}, {"c": (E18 // 2, px)}, {"c": (E18 // 5, px)}) == pytest.approx(30)


def test_min_profit(u):
    assert u.min_profit_for(1000, 100) == 500 and u.min_profit_for(200, 100) == 151 and u.min_profit_for(150, 100) is None


def test_steps(u):
    c = u.CHAINS["base"]
    q = {"user": A(7), "debt": A(0xD), "coll": A(0xC), "m_debt": A(0x1D), "m_coll": A(0x1C), "usdc_in": 5_000_000,
         "buy": [(A(0x50), c["usdc"], A(0xD))], "sell": [(A(0x51), A(0xC), u.WETH), (A(0x52), u.WETH, c["usdc"])]}
    steps, profit, low, sweep = decode(u.RUN_TYPES, u.run_data("base", VAA, [q], 9, A(0xE1))[4:])
    assert profit == c["usdc"] and low == 9 and set(sweep) == {A(0xD), A(0xC), A(0x1C)} and len(steps) == 2
    assert steps[0][:4] == (u.MULTICALL3, u.ZERO, u.ZERO, 0) and steps[0][4][:4] == u.S_TRY
    assert decode(["bool", "(address,bytes)[]"], steps[0][4][4:]) == (False, ((c["governor"], u.cd("executeProposal(bytes)", VAA)),))      # 先に実行されていても続ける
    assert steps[1][0] == steps[1][1] == c["morpho"]
    token, amt, raw = decode(["address", "uint256", "bytes"], steps[1][4][4:])
    back, inner = decode(["address", u.STEP_T], raw)
    assert token == back == c["usdc"] and amt == 5_000_000
    assert [s[0] for s in inner] == [A(0x50), A(0xD), A(0x1D), A(0x1C), A(0x51), A(0x52)]
    assert [(s[1], s[2], s[3]) for s in inner] == [(A(0x50), u.ZERO, 0), (u.ZERO, A(0xD), 36), (u.ZERO, A(0xD), 36), (u.ZERO, A(0x1C), 4), (A(0x51), A(0xC), 68), (A(0x52), u.WETH, 68)]
    for s in inner:
        assert s[2] == u.ZERO or s[3] + 32 <= len(s[4])


def test_log_width_narrows_and_recovers(u, monkeypatch):
    """幅が広すぎると断られたら半分に、読めたら少しずつ戻す。断られた区間は飛ばさない。"""
    seen, limit = [], [4000]

    def fake(chain, method, params, timeout=20):
        f = params[0]
        a, b = int(f["fromBlock"], 16), int(f["toBlock"], 16)
        if b - a + 1 > limit[0]:
            raise u.RpcError({"message": "block range is too large"})
        seen.append((a, b))
        return []

    monkeypatch.setattr(u, "rpc", fake)
    monkeypatch.setitem(u.CHAINS["base"], "log_chunk", 10_000)
    st, res = {"markets": {A(1): A(2)}}, {"fail_kind": {}, "errors": 0}
    head = 200 * 86400 * 5 + 10 ** 6
    for _ in range(3):
        u.scan_borrowers("base", st, head, res)
    assert res["fail_kind"] == {"rpc_range": 3} and set(st["borrowers"]) == {"0x" + u.SEED["base"][i:i + 40] for i in range(0, len(u.SEED["base"]), 40)} and 1000 <= st["bor_chunk"] <= 4000 and st["back"] < head
    limit[0] = 10 ** 9
    for _ in range(3):
        u.scan_borrowers("base", st, head, res)
    assert st["bor_chunk"] == 10_000
    back = sorted(x for x in seen if x[1] < head)
    assert back[-1][1] == head - 1 and all(x[1] + 1 == y[0] for x, y in zip(back, back[1:])) and back[0][0] == st["back"]


def test_seed_and_timeouts(u):
    for ch, h in u.SEED.items():
        a = [h[i:i + 40] for i in range(0, len(h), 40)]
        assert len(h) % 40 == 0 and len(a) == len(set(a)) > 10 and int(h, 16) and h == h.lower()
        st, res = {}, {"fail_kind": {}, "errors": 0}
        u.narrow(ch, st, "bor_chunk", ConnectionError("Read timed out. (read timeout=10)"), res, "x")      # 時間切れでも狭める
        assert st["bor_chunk"] == u.CHAINS[ch]["log_chunk"] // 2 and res["fail_kind"] == {"rpc_denied": 1}


def test_dead_relay(u, monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(ConnectionError("Max retries exceeded")))
    r = u.step({})
    assert r["errors"] == 2 and "intents" not in r and r["positive"] == 0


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


AERO, M_USDC, M_AERO, M_WETH, P_AERO, P_WETH = A(0xAE0), A(0x1001), A(0x1002), "0x628ff693426583d9a7fb391e54366292f509d457", A(0x2001), A(0x2002)
U1, U2, SAFE = A(0x901), A(0x902), A(0x903)


@pytest.fixture
def env(u, chain, monkeypatch):
    """AERO は 1 ドル、WETH は 2,000 ドル。AERO の掛け目を 0.55 → 0.45 に下げる決定が 1 件。
    U1：AERO 2,000 担保・USDC 1,000 借入（実行で割れる）。U2：AERO 400 担保・AERO 190 借入（割れる）。SAFE：割れない。"""
    url, arts = chain
    snap = _rpc(url, "evm_snapshot", [])
    me = _rpc(url, "eth_accounts", [])[0]
    c = u.CHAINS["base"]
    monkeypatch.setattr(u, "CHAINS", {"base": {**c, "block_sec": 2}})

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

    usdc = c["usdc"]
    for name, at in (("Multicall", u.MULTICALL3), ("Token", usdc), ("Token", AERO), ("Token", u.WETH), ("Comptroller", c["comptroller"]), ("Governor", c["governor"]),
                     ("MToken", M_USDC), ("MToken", M_AERO), ("MToken", M_WETH), ("Pool", P_AERO), ("Pool", P_WETH), ("Factory", c["v3"]), ("Morpho", c["morpho"]),
                     *[("Factory", f) for f in c["cl"]]):
        _rpc(url, "anvil_setCode", [at, "0x" + arts[name]["bin-runtime"]])
    comp = c["comptroller"]
    t(comp, "init()")
    for m, a, f, p in ((M_USDC, usdc, 88 * E18 // 100, 10 ** 30), (M_AERO, AERO, 55 * E18 // 100, E18), (M_WETH, u.WETH, 84 * E18 // 100, 2000 * E18)):
        t(m, "init(address,address)", a, comp)
        t(comp, "add(address,uint256,uint256)", m, f, p)
        t(a, "mint(address,uint256)", m, 10 ** 24)
    t(P_AERO, "init(address,address,uint256,uint256)", *((AERO, usdc, 10 ** 6, 3000) if int(AERO, 16) < int(usdc, 16) else (usdc, AERO, 10 ** 30, 3000)))
    t(c["v3"], "set(address,address,address)", AERO, usdc, P_AERO)
    for a in (AERO, usdc):
        t(a, "mint(address,uint256)", P_AERO, 10 ** 24)
    t(usdc, "mint(address,uint256)", c["morpho"], 10 ** 12)
    t(M_AERO, "set(address,uint256,uint256)", U1, 2000 * E18, 0)
    t(M_USDC, "set(address,uint256,uint256)", U1, 0, 1000 * 10 ** 6)
    t(M_AERO, "set(address,uint256,uint256)", U2, 400 * E18, 190 * E18)
    t(M_AERO, "set(address,uint256,uint256)", SAFE, 2000 * E18, 0)
    t(M_USDC, "set(address,uint256,uint256)", SAFE, 0, 500 * 10 ** 6)
    monkeypatch.setattr(u, "RELAY", url + "/?chain=")      # anvil は道の付いた URL を断る
    ex = tx({"data": "0x" + arts["SharedExecutor"]["bin"] + encode(["address"], [me]).hex()})["contractAddress"].lower()
    u.RUNNER_CTX = {"executors": {"base": ex}}
    q = tx({"to": c["governor"], "data": "0x" + u.cd("queueProposal(bytes)", VAA).hex()})
    ts = int(_rpc(url, "eth_getBlockByNumber", [q["blockNumber"], False])["timestamp"], 16)
    opens = ts + 86400
    t(c["governor"], "init(uint256,address,address,uint256)", opens, comp, M_AERO, 45 * E18 // 100)

    def open_now():
        _rpc(url, "evm_setNextBlockTimestamp", [opens])
        _rpc(url, "evm_mine", [])

    st = {"base": {"seeded": 1, "borrowers": {U1: 1, U2: 1, SAFE: 1}}}
    yield {"u": u, "url": url, "t": t, "tx": tx, "bal": bal, "me": me, "ex": ex, "c": c, "opens": opens, "open": open_now, "st": st, "queued": q["transactionHash"]}
    _rpc(url, "evm_revert", [snap])


def clean(env):
    """契約には何も残らず、owner に届くのは USDC だけ。"""
    for tok in (env["c"]["usdc"], AERO, env["u"].WETH, M_AERO, M_USDC):
        assert env["bal"](tok, env["ex"]) == 0
        assert tok == env["c"]["usdc"] or env["bal"](tok, env["me"]) == 0


@need_evm
def test_embedded_runtime_is_the_shared_executor(u, chain):
    now, got = chain[1]["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:]
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert len(now) == len(got) > 4000 and got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


@need_evm
def test_rehearsal_before_it_opens(env):
    """予約を本物の形の取引から拾い、時刻を進めた予行がプラス。開く前なので依頼は出ず・成績に数えず・今送れば取り消し。"""
    u = env["u"]
    r = u.step(env["st"])
    c = r["chains"]["base"]
    assert r["errors"] == 0 and "intents" not in r and r["positive"] == 0 and r["opportunities"] == 0, r
    p = c["pending"][0]
    assert p["tx"] == env["queued"] and p["opens"] == env["opens"] and p["vaa"] is True and "watch" not in p
    h = p["rehearsal"]
    assert h["result"] == "sim_ok" and h["at_risk"] == 2 and h["liquidatable"] == 2 and h["cut"] == [[M_AERO, 0.55, 0.45]] and set(h["users"]) == {U1, U2}, h
    # U1：返済 499.5 → 担保 1.07 倍を手数料 0.3% で売る ＝ 約 +33.4。U2 は AERO の借入なので、買う時の手数料も引かれる
    assert 33 < h["singles"][0] < 34 and 5 < h["singles"][1] < 6.5 and h["usdc"] == pytest.approx(sum(h["singles"]), abs=0.01), h
    assert set(env["st"]["base"]["pending"][env["queued"]]["watch"]) == {U1, U2}
    data = u.run_data("base", VAA, [], 1, env["ex"])
    env["tx"]({"to": env["ex"], "data": "0x" + data.hex()}, ok=False)
    assert u.step(env["st"])["chains"]["base"]["pending"][0]["rehearsal"]["t"] == h["t"]       # 予行は 30 分に 1 回
    clean(env)


@need_evm
def test_intent_just_before_and_after_opening(env):
    """開く 80 秒前は opens_at つき（成績に数えない）、開いた後は普通の依頼。依頼は本物の共有の契約で通り、見込みどおり届く。"""
    u = env["u"]
    u.step(env["st"])
    _rpc(env["url"], "evm_setNextBlockTimestamp", [env["opens"] - 60])
    _rpc(env["url"], "evm_mine", [])
    r = u.step(env["st"])
    assert len(r["intents"]) == 1 and r["intents"][0]["opens_at"] == env["opens"] and r["positive"] == 0 and r["opportunities"] == 0, r
    env["tx"]({"to": env["ex"], "data": r["intents"][0]["data"]}, ok=False)                 # 早く入れば全部取り消し
    env["open"]()
    r = u.step(env["st"])
    live = r["chains"]["base"]["pending"][0]["live"]
    assert r["positive"] == 1 and r["opportunities"] == 1 and len(r["intents"]) == 1 and "opens_at" not in r["intents"][0], r
    assert live["gas_src"] == "estimate" and 0 < live["gas"] < 9_000_000 and r["est_net_usd"] == pytest.approx(live["usdc"] - live["gas_usd"], abs=0.001)
    again = u.step(env["st"])
    assert again["positive"] == 0 and again["sim_positive_now"] == 1 and again["opportunities"] == 0      # 二重に数えない
    before = env["bal"](env["c"]["usdc"], env["me"])
    env["tx"]({"to": env["ex"], "data": r["intents"][0]["data"]})
    assert env["bal"](env["c"]["usdc"], env["me"]) - before == pytest.approx(live["usdc"] * 1e6, abs=100)      # 表示は小数 4 桁
    assert env["bal"](env["c"]["usdc"], env["c"]["morpho"]) == 10 ** 12                       # 借りた分は返っている
    clean(env)
    r = u.step(env["st"])                                                                  # 実行された → 終わり。先にプラスを見ていたので won
    b = r["chains"]["base"]
    assert b["pending"] == [] and b["done"][0]["race"] == "won_race" and b["done"][0]["theirs"]["tx"] and "intents" not in r, r


@need_evm
def test_someone_else_executes_first(env):
    u = env["u"]
    u.step(env["st"])
    env["open"]()
    env["t"](env["c"]["governor"], "executeProposal(bytes)", VAA)
    r = u.step(env["st"])
    b = r["chains"]["base"]
    assert b["pending"] == [] and b["done"][0]["race"] == "lost_race" and r["fail_kind"].get("race_lost") == 1 and "intents" not in r, r


@need_evm
def test_second_place_still_liquidates(env):
    """依頼を出した後、同じブロックで先に実行だけされた → 同じ依頼が通り、清算の分が届く。清算まで済まされていたら全部取り消し。"""
    u = env["u"]
    u.step(env["st"])
    env["open"]()
    r = u.step(env["st"])
    data, usdc = r["intents"][0]["data"], env["c"]["usdc"]
    env["t"](env["c"]["governor"], "executeProposal(bytes)", VAA)
    snap, before = _rpc(env["url"], "evm_snapshot", []), env["bal"](usdc, env["me"])
    env["tx"]({"to": env["ex"], "data": data})
    assert env["bal"](usdc, env["me"]) - before > 38 * 10 ** 6
    clean(env)
    _rpc(env["url"], "evm_revert", [snap])
    env["t"](M_USDC, "set(address,uint256,uint256)", U1, 0, 1)            # 相手が U1 をもう清算した
    env["tx"]({"to": env["ex"], "data": data}, ok=False)
    clean(env)


@need_evm
def test_reverts_when_profit_is_gone(env):
    """依頼の後に AERO が 5% 安くなる → 最低利益に届かず、決定の実行も含めて全部取り消し。"""
    u = env["u"]
    u.step(env["st"])
    env["open"]()
    data = u.step(env["st"])["intents"][0]["data"]
    usdc = env["c"]["usdc"]
    lo = int(AERO, 16) < int(usdc, 16)
    env["t"](P_AERO, "init(address,address,uint256,uint256)", *((AERO, usdc, 95 * 10 ** 4, 3000) if lo else (usdc, AERO, 10 ** 32 // 95, 3000)))
    env["tx"]({"to": env["ex"], "data": data}, ok=False)
    clean(env)
    assert int(_rpc(env["url"], "eth_call", [{"to": env["c"]["governor"], "data": "0x" + u.cd("done()").hex()}, "latest"]), 16) == 0


@need_evm
def test_slow_reading_leaves_time_for_the_simulation(env):
    """借り手の読みで持ち時間を使い切っても、試算はする（12-25 の Optimism の再現で、読みに時間を取られて 1 人しか試せなかった）。"""
    u, row = env["u"], {}
    u.step(env["st"])
    top = u.plan("base", env["st"]["base"], VAA, row, time.time() - 1, env["opens"] + 1)
    assert top and len(top[1]) == 2 and row["result"] == "sim_ok", row


@need_evm
def test_native_collateral_is_never_used(env):
    """担保が WETH（引き出すと native で届く）だけの人は選ばない。借り手を知らなければ何も出さない。"""
    u = env["u"]
    env["t"](M_AERO, "set(address,uint256,uint256)", U1, 1, 0)
    env["t"](M_WETH, "set(address,uint256,uint256)", U1, E18 // 2, 0)
    r = u.step({"base": {"seeded": 1, "borrowers": {U1: 1}}})
    assert r["chains"]["base"]["pending"][0]["rehearsal"]["result"] in ("no_one_at_risk", "no_profit") and "intents" not in r
    r = u.step({"base": {"seeded": 1, "borrowers": {}}})
    assert r["chains"]["base"]["pending"][0]["rehearsal"]["result"] == "no_one_at_risk" and r["errors"] == 0
