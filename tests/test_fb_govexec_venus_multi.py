"""fb_govexec_venus_multi（Venus の決定の実行と清算を 1 取引に）のテスト。

前半はネットワークなし。後半は anvil の、設定に書いてある実際の番地に、まね（bots/fb_govexec_venus_multi/contracts/test/Mocks.sol）を置き、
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
NAME = "fb_govexec_venus_multi"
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
    for w in ("期待値", "うまくいっている印", "だめな印", "待っている出来事", "一度きり", "正直な限界", "0xeb76dd3dd0a014d658e5fdd6c8714752e427d15cf429023833672bb1a171da90"):
        assert w in u.__doc__
    cfg = ai_live.load_yaml_flat(d / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and cfg["chains"] == list(u.CHAINS)
    assert not (d / "live" / "Contract.sol").exists()
    assert ai_live.selector_of((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()
    for ch, c in u.CHAINS.items():
        assert set(c["cash"]) <= {k.lower() for k in ai_live.CASH[ch]} and c["weth"] in c["cash"]      # 利益の通貨は、送る係が換金できるお金と認めるもの
        for a in (c["comptroller"], c["gov"], c["multicall"], *c["cash"], *(f for f, _ in c["factories"])):
            assert len(a) == 42 and a == a.lower() and int(a, 16) > 0
        h = u.SEED[ch]
        a = [h[i:i + 40] for i in range(0, len(h), 40)]
        assert len(h) % 40 == 0 and len(a) == len(set(a)) >= 10 and int(h, 16) and h == h.lower()


def test_event_names_match_the_real_logs(u):
    """12-26 に本物のログで見た印（arbitrum の予約 266：0xd4d15275…、zksync の清算）。"""
    assert u.T_RECEIVED == "0xc37d19c9a6a9a568b5071658f9b5082ff8f142df3cf090385c5621ab11938065"
    assert u.T_LIQ == "0x298637f684da70674f26509b10f07ec2fbc77a335ab1e7d6215a4b2484d8bb52"
    assert u.borrowers_in([{"topics": [u.T_BORROW, "0x" + "0" * 24 + "ab" * 20]}, {"topics": [u.T_LIQ, "0x" + "0" * 64, "0x" + "0" * 24 + "cd" * 20, "0x0"]}, {"topics": []}]) == {"0x" + "ab" * 20, "0x" + "cd" * 20}


def test_commands(u):
    """中身の組み立ては本物の zkSync 240 番と同じ形（setCollateralFactor の番号 0x5cc4fdeb）。"""
    d = encode(["address", "uint256", "uint256"], [A(5), 0, 0])
    assert u.commands([A(1).upper().replace("X", "x"), A(2)], ["setCollateralFactor(address,uint256,uint256)", ""], [d, b"\x01\x02\x03\x04"]) == [(A(1), bytes.fromhex("5cc4fdeb") + d), (A(2), b"\x01\x02\x03\x04")]


def test_pick_liqs(u):
    px, cash = 10 ** 18, (A(1), A(2))
    d = {"m": A(11), "asset": A(1), "coll": 0, "borrow": 100 * E18, "price": px, "cash": E18}
    c = {"m": A(13), "asset": A(3), "coll": 200 * E18, "borrow": 0, "price": px, "cash": 10 ** 24}
    ask = lambda *p: u.pick_liqs("u", list(p), cash, E18 // 2, 11 * E18 // 10, 100.0)  # noqa: E731
    q = ask(d, c)
    assert len(q) == 1 and q[0]["m_coll"] == A(13) and q[0]["repay"] == 50 * E18 * 999 // 1000       # 上限の半分
    assert 9.7 < ask(d, {**c, "cash": 11 * E18})[0]["repay_usd"] < 9.81                          # 市場の現金が足りない → 引き出せる分まで
    assert ask(d, {**c, "coll": 99 * E18}) == []                                               # 担保 100 ドル以下は断られる
    assert ask({**d, "asset": A(9)}, c) == [] and ask(d) == [] and ask(c) == []                # 換金できるお金でない借入・担保なし・借入なし
    q = ask({**d, "coll": 60 * E18, "cash": 10 ** 24}, c)
    assert [(x["m_debt"], x["m_coll"]) for x in q] == [(A(11), A(13)), (A(11), A(11))]          # 同じ通貨の担保も試す


def test_min_profit_and_reason(u):
    assert u.min_profit_for(1000, 100) == 500 and u.min_profit_for(200, 100) == 151 and u.min_profit_for(150, 100) is None
    inner = u.E_STEP + encode(["uint256", "bytes"], [1, bytes.fromhex("e46c1559")])
    assert u.reason(u.E_STEP + encode(["uint256", "bytes"], [0, inner])) == "step0.1:0xe46c1559" and u.reason(b"") == "no_data"


def test_steps(u):
    c = u.CHAINS["zksync"]
    q = {"user": A(7), "debt": c["cash"][0], "coll": A(0xC), "m_debt": A(0x1D), "m_coll": A(0x1C), "repay": 5_000_000,
         "path": [("sync", A(0x51), A(0xC), c["weth"], A(0x99)), ("v3", A(0x52), c["weth"], c["cash"][0], u.ZERO)]}
    steps, profit, low, sweep = decode(u.RUN_TYPES, u.run_data("zksync", 240, [q], (A(0x60), True), 9, A(0xE1))[4:])
    assert profit == c["cash"][0] and low == 9 and set(sweep) == {A(0xC), A(0x1C), c["weth"]} and len(steps) == 2
    assert steps[0][:4] == (c["multicall"], u.ZERO, u.ZERO, 0)
    assert decode(["bool", "(address,bytes)[]"], steps[0][4][4:]) == (False, ((c["gov"], u.cd("execute(uint256)", 240)),))      # 先に実行されていても続ける
    assert steps[1][0] == steps[1][1] == A(0x60)
    to, a0, a1, raw = decode(["address", "uint256", "uint256", "bytes"], steps[1][4][4:])
    b0, b1, inner = decode(["uint256", "uint256", u.STEP_T], raw)
    assert (to, a0, a1) == (A(0xE1), 5_000_000, 0) and (b0, b1) == (a0, a1)
    assert [s[0] for s in inner] == [c["cash"][0], A(0x1D), A(0x1C), A(0xC), A(0x99), A(0x51), A(0x52)]
    assert [(s[1], s[2], s[3]) for s in inner[2:]] == [(u.ZERO, A(0x1C), 4), (u.ZERO, A(0xC), 36), (u.ZERO, u.ZERO, 0), (u.ZERO, u.ZERO, 0), (A(0x52), c["weth"], 68)]
    for s in inner:
        assert s[2] == u.ZERO or s[3] + 32 <= len(s[4])
    assert len(decode(u.RUN_TYPES, u.run_data("zksync", None, [q], (A(0x60), True), 9)[4:])[0]) == 1      # もう実行された後は、実行を入れない


def test_log_width_narrows_and_recovers(u, monkeypatch):
    """幅が広すぎると断られたら半分に、読めたら少しずつ戻す。断られた区間は飛ばさない。"""
    seen, limit = [], [4000]

    def fake(chain, method, params, timeout=20):
        a, b = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
        if b - a > limit[0]:
            raise u.RpcError({"message": "block range is too large"})
        seen.append((a, b))
        return []

    monkeypatch.setattr(u, "rpc", fake)
    st, res = {"markets": {A(1): A(2)}, "fwd": 8 * 10 ** 7 - 5000}, {"fail_kind": {}, "errors": 0}
    head = 8 * 10 ** 7
    for _ in range(4):
        u.scan_borrowers("zksync", st, head, res)
    assert res["fail_kind"]["rpc_range"] >= 2 and len(st["borrowers"]) == 99 and st["fwd"] == head - u.LOG_LAG and st["back"] < head - 5000
    limit[0] = 10 ** 9
    for _ in range(4):
        u.scan_borrowers("zksync", st, head, res)
    assert st["chunk"] == u.CHAINS["zksync"]["log_chunk"]
    back = sorted(x for x in seen if x[1] <= head - 5000)
    assert back[-1][1] == head - 5000 and all(x[1] >= y[0] for x, y in zip(back, back[1:])) and back[0][0] == st["back"]


def test_dead_relay(u, monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(ConnectionError("Max retries exceeded")))
    r = u.step({})
    assert r["errors"] == 3 and "intents" not in r and r["positive"] == 0


# ---------- anvil ----------

def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=20).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


@pytest.fixture(scope="module")
def chain():
    if not (ANVIL and SOLC):
        pytest.skip("anvil/solc が無い")
    arts = solc_json(ROOT / "bots" / NAME / "contracts" / "test" / "Mocks.sol")
    arts["SharedExecutor"] = solc_json(ROOT / "live" / "shared" / "Executor.sol")["SharedExecutor"]
    arts["Multi"] = solc_json(ROOT / "bots" / NAME / "contracts" / "Multi.sol")["Multi"]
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


ZK, M_USD, M_USDT, M_ZK, M_WETH, LOCK = A(0x5A7), A(0x1001), A(0x1002), A(0x1003), A(0x1004), A(0x7001)
P_ZK, P_FLASH, P_SYNC, VAULT = A(0x2001), A(0x2002), A(0x2003), A(0x2004)
U1, U2, SAFE, TINY = A(0x901), A(0x902), A(0x903), A(0x904)
SIG = "setCollateralFactor(address,uint256,uint256)"


@pytest.fixture
def env(u, chain, monkeypatch):
    """ZK は 1 ドル、WETH は 2,000 ドル。ZK の清算の基準を 0.6 → 0 にする予約が 1 件（241 番）。
    U1：ZK 2,000 担保・USDC.e 1,000 借入（v3 の池で売る）。U2：ZK 600 担保・USDT 300 借入（SyncSwap で売る）。TINY：担保 90 ドル（断られる）。SAFE：WETH の担保で割れない。"""
    url, arts = chain
    snap = _rpc(url, "evm_snapshot", [])
    me = _rpc(url, "eth_accounts", [])[0]
    c = u.CHAINS["zksync"]
    monkeypatch.setattr(u, "CHAINS", {"zksync": c})
    usd, usdt, weth = c["cash"][0], c["cash"][2], c["weth"]
    uni, pcs = c["factories"][0][0], c["factories"][1][0]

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

    for name, at in (("Multicall", c["multicall"]), ("Token", usd), ("Token", usdt), ("Token", ZK), ("Token", weth), ("Token", c["cash"][1]), ("Comptroller", c["comptroller"]),
                     ("Governor", c["gov"]), ("Timelock", LOCK), ("MToken", M_USD), ("MToken", M_USDT), ("MToken", M_ZK), ("MToken", M_WETH), ("Pool", P_ZK), ("Pool", P_FLASH),
                     ("Factory", uni), ("Factory", pcs), ("SyncFactory", c["sync"]), ("SyncPool", P_SYNC), ("SyncVault", VAULT)):
        _rpc(url, "anvil_setCode", [at, "0x" + arts[name]["bin-runtime"]])
    comp = c["comptroller"]
    t(comp, "init(address)", LOCK)
    t(LOCK, "init(address)", c["gov"])
    t(c["gov"], "init(address)", LOCK)
    for m, a, f, p in ((M_USD, usd, 80 * E18 // 100, 10 ** 30), (M_USDT, usdt, 80 * E18 // 100, 10 ** 30), (M_ZK, ZK, 60 * E18 // 100, E18), (M_WETH, weth, 80 * E18 // 100, 2000 * E18)):
        t(m, "init(address,address)", a, comp)
        t(comp, "add(address,uint256,uint256)", m, f, p)
        t(a, "mint(address,uint256)", m, 10 ** 24)
    lo = int(ZK, 16) < int(usd, 16)
    t(P_ZK, "init(address,address,uint256,uint256)", *((ZK, usd, 10 ** 6, 3000) if lo else (usd, ZK, 10 ** 30, 3000)))
    t(uni, "set(address,address,uint24,address)", ZK, usd, 3000, P_ZK)
    a, b = sorted((usd, usdt), key=lambda x: int(x, 16))
    t(P_FLASH, "init(address,address,uint256,uint256)", a, b, E18, 100)
    t(uni, "set(address,address,uint24,address)", usd, usdt, 100, P_FLASH)
    for tok, pool, n in ((ZK, P_ZK, 10 ** 24), (usd, P_ZK, 10 ** 11), (usd, P_FLASH, 10 ** 11), (usdt, P_FLASH, 10 ** 11)):
        t(tok, "mint(address,uint256)", pool, n)
    s0, s1 = sorted((ZK, usdt), key=lambda x: int(x, 16))
    for tok, n in ((ZK, 10 ** 24), (usdt, 10 ** 12)):
        t(tok, "mint(address,uint256)", VAULT, n)
        t(VAULT, "deposit(address,address)", tok, P_SYNC)
    t(P_SYNC, "init(address,address,address)", VAULT, s0, s1)
    t(c["sync"], "set(address,address,address)", ZK, usdt, P_SYNC)
    for m, who, coll, owed in ((M_ZK, U1, 2000 * E18, 0), (M_USD, U1, 0, 1000 * 10 ** 6), (M_ZK, U2, 600 * E18, 0), (M_USDT, U2, 0, 300 * 10 ** 6),
                               (M_WETH, SAFE, E18, 0), (M_USD, SAFE, 0, 500 * 10 ** 6), (M_ZK, TINY, 90 * E18, 0), (M_USD, TINY, 0, 50 * 10 ** 6)):
        t(m, "set(address,uint256,uint256)", who, coll, owed)
    monkeypatch.setattr(u, "RELAY", url + "/?chain=")      # anvil は道の付いた URL を断る
    ex = tx({"data": "0x" + arts["SharedExecutor"]["bin"] + encode(["address"], [me]).hex()})["contractAddress"].lower()
    u.RUNNER_CTX = {"executors": {"zksync": ex}}

    def propose(pid, targets, sigs, datas):
        r = t(c["gov"], "receive_(uint256,address[],string[],bytes[])", pid, targets, sigs, datas)
        return int(_rpc(url, "eth_getBlockByNumber", [r["blockNumber"], False])["timestamp"], 16) + 172800

    def goto(ts):
        _rpc(url, "evm_setNextBlockTimestamp", [ts])
        _rpc(url, "evm_mine", [])

    _rpc(url, "anvil_mine", [hex(4000)])                    # 予約より前のブロックが要る（受け取った時刻のブロックを探すため）
    eta = propose(241, [comp], [SIG], [encode(["address", "uint256", "uint256"], [M_ZK, 0, 0])])
    st = {"zksync": {"seeded": 1, "borrowers": {U1: 1, U2: 1, SAFE: 1, TINY: 1}}}
    yield {"u": u, "url": url, "t": t, "tx": tx, "bal": bal, "me": me, "ex": ex, "c": c, "eta": eta, "goto": goto, "propose": propose, "st": st, "usd": usd, "usdt": usdt, "comp": comp}
    _rpc(url, "evm_revert", [snap])


def clean(env):
    """契約には何も残らず、owner に届くのは借入の通貨だけ。"""
    for tok in (env["usd"], env["usdt"], ZK, env["c"]["weth"], M_ZK, M_USD):
        assert env["bal"](tok, env["ex"]) == 0
        assert tok in (env["usd"], env["usdt"]) or env["bal"](tok, env["me"]) == 0


@need_evm
def test_embedded_code_is_the_source(u, chain):
    now, got = chain[1]["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:]
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert len(now) == len(got) > 4000 and got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]
    assert u.MULTI[2:-106] == chain[1]["Multi"]["bin-runtime"][:-106]


@need_evm
def test_rehearsal_before_it_opens(env):
    """予約を本物の形のログから拾い、中身を先に呼んだ世界での予行がプラス。開く前なので依頼は出ず・成績に数えず・今送れば取り消し。"""
    u = env["u"]
    r = u.step(env["st"])
    c = r["chains"]["zksync"]
    assert r["errors"] == 0 and "intents" not in r and r["positive"] == 0 and r["opportunities"] == 0, r
    p = c["pending"][0]
    assert p["id"] == 241 and p["cmds"] == 1 and env["st"]["zksync"]["pending"]["241"]["eta"] == env["eta"], p
    h = p["rehearsal"]
    assert h["result"] == "sim_ok" and h["cut"] == [[M_ZK, 0.6, 0.0]] and h["at_risk"] == 3 and h["liquidatable"] == 2, h
    # U1：返済 499.5 → 担保 1.05 倍を手数料 0.3% で売る − flash 0.01%。U2：返済 149.85 を SyncSwap（手数料 0.2%）で
    assert h["singles"][0] == pytest.approx(499.5 * (1.05 * 0.997 - 1.0001), abs=0.01) and h["singles"][1] == pytest.approx(149.85 * (1.05 * 0.998 - 1.0001), abs=0.05), h
    assert h["picked"] == [[U1], [U2]]                                                    # 借入の通貨ごとに 1 取引
    q = {"user": U1, "debt": env["usd"], "coll": ZK, "m_debt": M_USD, "m_coll": M_ZK, "repay": 499_500_000, "path": [("v3", P_ZK, ZK, env["usd"], u.ZERO)]}
    data = u.run_data("zksync", 241, [q], (P_FLASH, int(env["usd"], 16) < int(env["usdt"], 16)), 1, env["ex"])
    env["tx"]({"to": env["ex"], "data": "0x" + data.hex()}, ok=False)
    assert u.step(env["st"])["chains"]["zksync"]["pending"][0]["rehearsal"]["t"] == h["t"]       # 予行は 30 分に 1 回
    clean(env)


@need_evm
def test_intents_after_opening(env):
    """開いた後の依頼は本物の共有の契約で通り、見込みどおり届く。1 本目が実行もし、2 本目は実行済みでも通る。残りは次の回も続く。"""
    u = env["u"]
    u.step(env["st"])
    env["goto"](env["eta"] + 1)
    r = u.step(env["st"])
    live = r["chains"]["zksync"]["pending"][0]["live"]
    assert live["mode"] == "open" and r["positive"] == 2 and r["opportunities"] == 1 and len(r["intents"]) == 2, r
    assert all(n["gas_src"] == "estimate" and 0 < n["gas"] < 9_000_000 for n in live["net"])
    assert r["est_net_usd"] == pytest.approx(sum(n["net_usd"] for n in live["net"]), abs=0.001)
    again = u.step(env["st"])
    assert again["positive"] == 0 and again["sim_positive_now"] == 2 and "intents" not in again       # 二重に数えない・60 秒は出し直さない
    for it, tok, n in zip(r["intents"], (env["usd"], env["usdt"]), live["net"]):
        before = env["bal"](tok, env["me"])
        env["tx"]({"to": env["ex"], "data": it["data"]})
        assert env["bal"](tok, env["me"]) - before == pytest.approx(n["usd"] * 1e6, abs=100)      # 表示は小数 4 桁
    clean(env)
    r = u.step(env["st"])                                                                       # 実行された。割れたままの人の残り半分を続ける
    b = r["chains"]["zksync"]
    assert b["done"][0]["race"] == "won_race" and b["pending"][0]["live"]["mode"] == "done" and len(r["intents"]) == 2, r
    before = env["bal"](env["usd"], env["me"])
    env["tx"]({"to": env["ex"], "data": r["intents"][0]["data"]})
    assert env["bal"](env["usd"], env["me"]) > before
    clean(env)
    env["goto"](env["eta"] + u.KEEP_SEC + 3600)
    assert u.step(env["st"])["chains"]["zksync"]["pending"] == []


@need_evm
def test_someone_else_executes_first(env):
    """先に実行だけされた → 記録は lost_race、残りの清算は続ける。清算まで済んでいれば、前の依頼は全部取り消し。"""
    u = env["u"]
    u.step(env["st"])
    env["goto"](env["eta"] + 1)
    env["t"](env["c"]["gov"], "execute(uint256)", 241)
    r = u.step(env["st"])
    b = r["chains"]["zksync"]
    assert b["done"][0]["race"] == "lost_race" and r["fail_kind"].get("race_lost") == 1 and len(r["intents"]) == 2, r
    env["t"](M_USD, "set(address,uint256,uint256)", U1, 0, 1)                                    # 相手が U1 をもう清算した
    env["tx"]({"to": env["ex"], "data": r["intents"][0]["data"]}, ok=False)
    clean(env)


@need_evm
def test_reverts_when_profit_is_gone(env):
    """依頼の後に ZK が 5% 安くなる → 最低利益に届かず、決定の実行も含めて全部取り消し。"""
    u = env["u"]
    u.step(env["st"])
    env["goto"](env["eta"] + 1)
    data = u.step(env["st"])["intents"][0]["data"]
    lo = int(ZK, 16) < int(env["usd"], 16)
    env["t"](P_ZK, "init(address,address,uint256,uint256)", *((ZK, env["usd"], 95 * 10 ** 4, 3000) if lo else (env["usd"], ZK, 10 ** 32 // 95, 3000)))
    env["tx"]({"to": env["ex"], "data": data}, ok=False)
    clean(env)
    assert int(_rpc(env["url"], "eth_call", [{"to": env["c"]["gov"], "data": "0x" + u.cd("state(uint256)", 241).hex()}, "latest"]), 16) == u.QUEUED


@need_evm
def test_harmless_and_cancelled_proposals(env):
    """清算と関係ない予約では何も出さない。取り下げられた予約は忘れる。中身が通らない予約は理由を残す。"""
    u, st = env["u"], env["st"]
    env["t"](env["c"]["gov"], "cancel(uint256)", 241)
    env["propose"](242, [env["comp"]], [SIG], [encode(["address", "uint256", "uint256"], [M_ZK, 0, 60 * E18 // 100])])
    r = u.step(st)
    p = r["chains"]["zksync"]["pending"]
    assert [x["id"] for x in p] == [242] and p[0]["rehearsal"]["result"] == "no_one_at_risk" and p[0]["rehearsal"]["cut"] == [] and r["errors"] == 0, r
    env["t"](env["c"]["gov"], "cancel(uint256)", 242)
    env["propose"](243, [env["comp"]], ["nothing()"], [b""])
    r = u.step(st)
    assert [x["id"] for x in r["chains"]["zksync"]["pending"]] == [243] and r["fail_kind"].get("sim_revert_protocol") == 1 and "intents" not in r, r
