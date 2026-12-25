"""fb_govexec_comp2_eth（Compound v2 本家の決定の実行と清算を 1 取引に）のテスト。

前半はネットワークなし。後半は anvil の、設定に書いてある実際の番地に、まね（bots/fb_govexec_comp2_eth/contracts/test/Mocks.sol）を置き、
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
NAME = "fb_govexec_comp2_eth"
CH = "ethereum"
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
    assert u.INTERVAL_SEC >= 30 and u.ENABLED is True and u.RELAY == "http://127.0.0.1:8545/paper/" and "8545/" + "live" not in src
    man = (d / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + NAME, "type:", "earner_evidence:", "exploration_only: false", "guarantor: atomic_revert"):
        assert key in man
    for w in ("期待値", "うまくいっている印", "だめな印", "待っている出来事", "一度きり", "正直な限界",
              "0x2527dc06578db59c3de36eb7556286641dcde467792a970e6ce934fa32d57faf", "0xeb76dd3dd0a014d658e5fdd6c8714752e427d15cf429023833672bb1a171da90"):
        assert w in u.__doc__
    cfg = ai_live.load_yaml_flat(d / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and cfg["chains"] == list(u.CHAINS) == [CH]
    assert not (d / "live" / "Contract.sol").exists()
    assert ai_live.selector_of((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()
    c = u.CHAINS[CH]
    assert set(c["cash"]) <= {k.lower() for k in ai_live.CASH[CH]} and c["weth"] in c["cash"]      # 利益の通貨は、送る係が換金できるお金と認めるもの
    for a in (c["comptroller"], c["gov"], c["timelock"], c["multicall"], c["morpho"], *c["dss"], *c["cash"], u.CETH, u.SETTLER, *(f for f, _ in c["factories"])):
        assert len(a) == 42 and a == a.lower() and int(a, 16) > 0
    h = u.SEED[CH]
    a = [h[i:i + 40] for i in range(0, len(h), 40)]
    assert len(h) % 40 == 0 and len(a) == len(set(a)) >= 10 and int(h, 16) and h == h.lower()


def test_borrow_log_shape(u):
    """本家の Borrow は indexed なし（12-25 の依頼の答えの本物のログの印）。借り手は data の 1 つ目の語。"""
    assert u.T_BORROW == "0x13ed6866d4e1ee6da46f845c46d7e54120883d75c5ea9a2dacc1c4ca8984ab80"
    d = "0x" + encode(["address", "uint256", "uint256", "uint256"], ["0x" + "ab" * 20, 1, 2, 3]).hex()
    assert u.borrowers_in([{"topics": [u.T_BORROW], "data": d}, {"topics": ["0x1"], "data": d}, {"topics": []}]) == {"0x" + "ab" * 20}


def test_pick_liqs(u):
    px, cash = E18, (A(1), A(2))
    d = {"m": A(11), "asset": A(1), "coll": 0, "borrow": 100 * E18, "price": px, "cash": E18, "old": True}
    c = {"m": A(13), "asset": A(3), "coll": 200 * E18, "borrow": 0, "price": px, "cash": 10 ** 24, "old": False}
    ask = lambda *p, dep=(), short=True: u.pick_liqs("u", list(p), cash, E18 // 2, 108 * E18 // 100, dep, short)  # noqa: E731
    assert [q["repay"] for q in ask(d, c)] == [50 * E18 * 999 // 1000]                            # 割れた人は半分まで
    assert [q["repay"] for q in ask(d, c, dep=[A(11)], short=False)] == [100 * E18 * 999 // 1000]     # 廃止された市場の借金は、割れていなくても全額
    assert ask(d, c, short=False) == [] and ask({**d, "asset": A(9)}, c) == [] and ask(d) == [] and ask(c) == []
    assert ask({**d, "m": u.CETH}, c) == []                                                     # ETH の借金は返せない
    assert 9.9 < ask(d, {**c, "cash": 11 * E18})[0]["repay_usd"] < 10                             # 市場の現金が足りない → 引き出せる分まで
    assert ask({**d, "coll": 500 * E18, "cash": 10 ** 24}) == []                                 # 古い市場どうしは re-entered で断られる
    assert len(ask({**d, "coll": 500 * E18, "cash": 10 ** 24, "old": False})) == 1


def test_min_profit_and_reason(u):
    assert u.min_profit_for(1000, 100) == 500 and u.min_profit_for(200, 100) == 151 and u.min_profit_for(150, 100) is None
    inner = u.E_STEP + encode(["uint256", "bytes"], [1, bytes.fromhex("e46c1559")])
    assert u.reason(u.E_STEP + encode(["uint256", "bytes"], [0, inner])) == "step0.1:0xe46c1559" and u.reason(b"") == "no_data"


def test_steps(u):
    c = u.CHAINS[CH]
    usdc, dai = c["cash"][0], c["cash"][3]
    q = {"user": A(7), "debt": dai, "coll": u.WETH, "m_debt": A(0x1D), "m_coll": u.CETH, "repay": 5 * E18, "path": [(A(0x51), u.WETH, usdc), (A(0x52), usdc, dai)]}
    steps, profit, low, sweep = decode(u.RUN_TYPES, u.run_data(CH, 631, [q], ("dss", c["dss"][0], False), 9, A(0xE1))[4:])
    assert profit == dai and low == 9 and set(sweep) == {u.WETH, u.CETH, usdc} and len(steps) == 2
    assert decode(["bool", "(address,bytes)[]"], steps[0][4][4:]) == (False, ((c["gov"], u.cd("execute(uint256)", 631)),))      # 先に実行されていても続ける
    to, tok, n, raw = decode(["address", "address", "uint256", "bytes"], steps[1][4][4:])
    assert steps[1][0] == steps[1][1] == c["dss"][0] and (to, tok, n) == (A(0xE1), dai, 5 * E18)
    inner = decode([u.STEP_T], raw)[0]
    assert [s[0] for s in inner] == [dai, A(0x1D), u.CETH, u.SETTLER, A(0x51), A(0x52)]
    assert all(s[2] == u.ZERO or s[3] + 32 <= len(s[4]) for s in inner)
    steps = decode(u.RUN_TYPES, u.run_data(CH, None, [q], ("morpho", c["morpho"], False), 9)[4:])[0]
    assert len(steps) == 1 and steps[0][4][:4] == u.sel("flashLoan(address,uint256,bytes)")      # もう実行された後は、実行を入れない
    a0, a1 = decode(["address", "uint256", "uint256", "bytes"], decode(u.RUN_TYPES, u.run_data(CH, None, [q], ("v3", A(0x60), False), 9)[4:])[0][0][4][4:])[1:3]
    assert (a0, a1) == (0, 5 * E18)


def test_back_scan_starts_at_the_seed(u, monkeypatch):
    """古い側は種の始まりから下へ。断られた区間は飛ばさず、幅を半分にする。"""
    seen, limit = [], [4000]

    def fake(chain, method, params, timeout=20):
        a, b = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
        if b - a > limit[0]:
            raise u.RpcError({"message": "block range is too large"})
        seen.append((a, b))
        return []

    monkeypatch.setattr(u, "rpc", fake)
    st, res, head = {"markets": {A(1): A(2)}}, {"fail_kind": {}, "errors": 0}, 26_708_000
    for _ in range(5):
        u.scan_borrowers(CH, st, head, res)
    assert res["fail_kind"]["rpc_range"] >= 1 and len(st["borrowers"]) == len(u.SEED[CH]) // 40 and st["floor"] == u.BACK_FLOOR
    back = sorted(x for x in seen if x[1] <= u.SEED_FROM)
    assert back[-1][1] == u.SEED_FROM and all(x[1] >= y[0] for x, y in zip(back, back[1:])) and back[0][0] == st["back"]


def test_dead_relay(u, monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(ConnectionError("Max retries exceeded")))
    r = u.step({})
    assert r["errors"] == 1 and "intents" not in r and r["positive"] == 0


# ---------- anvil ----------

def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, encoding="utf-8", check=True).stdout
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


UNI, M_DAI, M_USDC, M_UNI = A(0x5A7), A(0x1001), A(0x1002), A(0x1003)
P_USD, P_DAI, P_UNI = A(0x2001), A(0x2002), A(0x2003)
U1, U2, U3, ODD = A(0x901), A(0x902), A(0x903), A(0x904)
SET = "_setCollateralFactor(address,uint256)"


@pytest.fixture
def env(u, chain, monkeypatch):
    """ETH 2,000 ドル・UNI 10 ドル。どの市場も借り入れ停止・準備金の率 100%（いまの本家と同じ）。cDAI の率を 0 にする提案（631 番）。
    U1：1 ETH 担保・DAI 1,000 借入（割れていない）。U2：UNI 60 枚担保・DAI 300 借入（割れていない）。U3：ETH 担保・USDC 借入（無関係）。ODD：DAI の借金だけで担保なし。"""
    url, arts = chain
    snap = _rpc(url, "evm_snapshot", [])
    me = _rpc(url, "eth_accounts", [])[0]
    c = u.CHAINS[CH]
    usdc, usdt, weth, dai = c["cash"]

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

    comp, uni = c["comptroller"], c["factories"][0][0]
    for name, at in (("Multicall", c["multicall"]), ("Token", usdc), ("Token", usdt), ("Token", dai), ("Token", UNI), ("Weth", weth), ("Comptroller", comp), ("Governor", c["gov"]),
                     ("Timelock", c["timelock"]), ("CToken", u.CETH), ("CToken", M_DAI), ("CToken", M_USDC), ("CToken", M_UNI), ("Pool", P_USD), ("Pool", P_DAI), ("Pool", P_UNI),
                     ("Factory", uni), ("Settler", u.SETTLER), ("Lender", c["morpho"]), ("Lender", c["dss"][0])):
        _rpc(url, "anvil_setCode", [at, "0x" + arts[name]["bin-runtime"]])
    t(comp, "init(address)", c["timelock"])
    t(c["timelock"], "init(address)", c["gov"])
    t(c["gov"], "init(address)", c["timelock"])
    for m, a, f, p, old in ((u.CETH, u.ZERO, 82 * E18 // 100, 2000 * E18, True), (M_DAI, dai, 83 * E18 // 100, E18, False), (M_USDC, usdc, 84 * E18 // 100, 10 ** 30, True), (M_UNI, UNI, 75 * E18 // 100, 10 * E18, False)):
        t(m, "init(address,address,bool)", a, comp, old)
        t(comp, "add(address,uint256,uint256)", m, f, p)
        _rpc(url, "anvil_setBalance", [m, hex(1000 * E18)])
        if a != u.ZERO:
            t(a, "mint(address,uint256)", m, 10 ** 24)

    def pool(at, a, b, a_per_b, fee):
        """a_per_b＝b 1 単位で受け取れる a（最小の単位どうし、1e18 倍）"""
        t(at, "init(address,address,uint256,uint256)", *((b, a, a_per_b, fee) if int(b, 16) < int(a, 16) else (a, b, 10 ** 36 // a_per_b, fee)))
        t(uni, "set(address,address,uint24,address)", a, b, fee, at)
        for x in (a, b):
            t(x, "mint(address,uint256)", at, 10 ** 24)

    pool(P_USD, usdc, weth, 2000 * 10 ** 6, 500)
    pool(P_DAI, dai, usdc, 10 ** 30, 100)
    pool(P_UNI, dai, UNI, 10 * E18, 3000)
    _rpc(url, "anvil_setBalance", [weth, hex(10 ** 6 * E18)])
    t(dai, "mint(address,uint256)", c["dss"][0], 10 ** 24)
    t(usdc, "mint(address,uint256)", c["morpho"], 10 ** 13)
    for m, who, coll, owed in ((u.CETH, U1, E18, 0), (M_DAI, U1, 0, 1000 * E18), (M_UNI, U2, 60 * E18, 0), (M_DAI, U2, 0, 300 * E18), (u.CETH, U3, E18, 0), (M_USDC, U3, 0, 500 * 10 ** 6), (M_DAI, ODD, 0, 80 * E18)):
        t(m, "set(address,uint256,uint256)", who, coll, owed)
    monkeypatch.setattr(u, "RELAY", url + "/?chain=")      # anvil は道の付いた URL を断る
    ex = tx({"data": "0x" + arts["SharedExecutor"]["bin"] + encode(["address"], [me]).hex()})["contractAddress"].lower()
    u.RUNNER_CTX = {"executors": {CH: ex}}

    def goto(ts):
        _rpc(url, "evm_setNextBlockTimestamp", [ts])
        _rpc(url, "evm_mine", [])

    def queue(pid):
        t(c["gov"], "queue_(uint256)", pid)
        return int(_rpc(url, "eth_call", [{"to": c["gov"], "data": "0x" + u.cd("proposalEta(uint256)", pid).hex()}, "latest"]), 16)

    t(c["gov"], "propose_(uint256,address[],bytes[])", 631, [comp, A(0xBAD)], [u.cd(SET, M_DAI, 0), b"\x01\x02\x03\x04"])      # 2 つ目は v2 と関係ない呼び出し
    st = {CH: {"seeded": 1, "back": u.BACK_FLOOR, "fwd": 10 ** 9, "borrowers": {U1: 1, U2: 1, U3: 1, ODD: 1}}}
    yield {"u": u, "url": url, "t": t, "tx": tx, "bal": bal, "me": me, "ex": ex, "c": c, "goto": goto, "queue": queue, "st": st, "dai": dai, "usdc": usdc, "weth": weth, "comp": comp}
    _rpc(url, "evm_revert", [snap])


def clean(env):
    """契約にも Settler にも何も残らず、owner に届くのは借入の通貨だけ。"""
    u = env["u"]
    for tok in (env["dai"], env["usdc"], env["weth"], UNI, M_UNI, u.CETH):
        assert env["bal"](tok, env["ex"]) == 0 and env["bal"](tok, u.SETTLER) == 0
        assert tok == env["dai"] or env["bal"](tok, env["me"]) == 0
    assert int(_rpc(env["url"], "eth_getBalance", [u.SETTLER, "latest"]), 16) == 0


@need_evm
def test_embedded_code_is_the_source(u, chain):
    now, got = chain[1]["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:]
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert len(now) == len(got) > 4000 and got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]
    assert u.MULTI[2:-106] == chain[1]["Multi"]["bin-runtime"][:-106]


@need_evm
def test_rehearsal_while_voting_and_queued(env):
    """投票中から中身を先に呼んだ世界で予行できる。割れていない人が、廃止で全額清算できる側に入る。開く前なので依頼は出ず・成績に数えない。"""
    u = env["u"]
    r = u.step(env["st"])
    p = r["chains"][CH]["pending"][0]
    assert r["errors"] == 0 and "intents" not in r and r["positive"] == 0 and r["opportunities"] == 0, r
    h = p["rehearsal"]
    assert p["id"] == 631 and p["cmds"] == 1 and p["state"] == 1 and p["opens_in_sec"] is None and h["mode"] == "pre", p
    assert h["cut"] == [[M_DAI, 0.83, 0.0]] and h["deprecated"] == [M_DAI] and h["at_risk"] == 3 and h["liquidatable"] == 2 and h["result"] == "sim_ok", h
    # U1：999 を返し cETH（取り分なし）を 1.08 倍 → 手数料 0.05%・0.01%。U2：299.7 を返し 1.08 × 0.972 → 手数料 0.3%。フラッシュは手数料 0
    assert h["singles"][0] == pytest.approx(999 * (1.08 * 0.9995 * 0.9999 - 1), abs=0.01) and h["singles"][1] == pytest.approx(299.7 * (1.08 * 0.972 * 0.997 - 1), abs=0.01), h
    assert h["picked"] == [[U1, U2]]                                                    # 同じ通貨の借金は 1 取引にまとめる
    eta = env["queue"](631)
    env["st"][CH]["pending"]["631"]["t"] = 0
    p = u.step(env["st"])["chains"][CH]["pending"][0]
    assert p["state"] == 5 and 172000 < p["opens_in_sec"] <= 172800 and p["rehearsal"]["result"] == "sim_ok" and eta, p
    clean(env)


@need_evm
def test_intents_after_opening(env):
    """開いた後の依頼は本物の共有の契約で通り、実行と清算を 1 取引で行い、見込みどおり届く。cETH は Settler を通って WETH になる。"""
    u = env["u"]
    env["goto"](env["queue"](631) + 1)
    r = u.step(env["st"])
    live = r["chains"][CH]["pending"][0]["live"]
    assert live["mode"] == "open" and r["positive"] == 1 and r["opportunities"] == 1 and len(r["intents"]) == 1, r
    assert live["net"][0]["gas_src"] == "estimate" and 0 < live["net"][0]["gas"] < 9_000_000
    again = u.step(env["st"])
    assert again["positive"] == 0 and again["sim_positive_now"] == 1 and "intents" not in again       # 二重に数えない・60 秒は出し直さない
    before = env["bal"](env["dai"], env["me"])
    env["tx"]({"to": env["ex"], "data": r["intents"][0]["data"]})
    assert (env["bal"](env["dai"], env["me"]) - before) / 1e18 == pytest.approx(live["net"][0]["usd"], abs=0.001)
    clean(env)
    r = u.step(env["st"])
    assert r["chains"][CH]["done"][0]["race"] == "won_race" and "intents" not in r, r                    # 残りは塵だけ


@need_evm
def test_someone_else_executes_first(env):
    """先に実行だけされた → 記録は lost_race、残りの清算は続ける。清算まで済んでいれば、前の依頼は全部取り消し。"""
    u = env["u"]
    eta = env["queue"](631)
    u.step(env["st"])
    env["goto"](eta + 1)
    env["t"](env["c"]["gov"], "execute(uint256)", 631)
    r = u.step(env["st"])
    b = r["chains"][CH]
    assert b["done"][0]["race"] == "lost_race" and r["fail_kind"].get("race_lost") == 1 and len(r["intents"]) == 1 and b["pending"][0]["live"]["mode"] == "done", r
    for who in (U1, U2):
        env["t"](M_DAI, "set(address,uint256,uint256)", who, 0, 1)
    env["tx"]({"to": env["ex"], "data": r["intents"][0]["data"]}, ok=False)
    clean(env)


@need_evm
def test_reverts_when_profit_is_gone(env):
    """依頼の後に ETH と UNI が 10% 安くなる → 最低利益に届かず、決定の実行も含めて全部取り消し。"""
    u = env["u"]
    env["goto"](env["queue"](631) + 1)
    data = u.step(env["st"])["intents"][0]["data"]
    for at, a, b, n, fee in ((P_USD, env["usdc"], env["weth"], 1800 * 10 ** 6, 500), (P_UNI, env["dai"], UNI, 9 * E18, 3000)):
        env["t"](at, "init(address,address,uint256,uint256)", *((b, a, n, fee) if int(b, 16) < int(a, 16) else (a, b, 10 ** 36 // n, fee)))
    env["tx"]({"to": env["ex"], "data": data}, ok=False)
    clean(env)
    assert int(_rpc(env["url"], "eth_call", [{"to": env["c"]["gov"], "data": "0x" + u.cd("state(uint256)", 631).hex()}, "latest"]), 16) == u.QUEUED


@need_evm
def test_harmless_and_cancelled_proposals(env):
    """v2 と関係ない提案は覚えない。率が下がらない提案は何も出さない。取り下げは忘れる。率だけの引き下げ（廃止でない）は、割れた人の半分まで。"""
    u, st, gov = env["u"], env["st"], env["c"]["gov"]
    prop = lambda pid, to, data: env["t"](gov, "propose_(uint256,address[],bytes[])", pid, [to], [data])  # noqa: E731
    env["t"](gov, "setState(uint256,uint256)", 631, 2)
    prop(632, A(0xBAD), b"\x01\x02\x03\x04")
    r = u.step(st)
    assert r["chains"][CH]["pending"] == [] and r["errors"] == 0 and r["chains"][CH]["last_proposal"] == 632, r
    prop(633, env["comp"], u.cd(SET, M_DAI, 83 * E18 // 100))
    p = u.step(st)["chains"][CH]["pending"]
    assert [x["id"] for x in p] == [633] and p[0]["rehearsal"]["result"] == "no_cut", p
    env["t"](gov, "setState(uint256,uint256)", 633, 3)
    prop(634, env["comp"], u.cd(SET, M_UNI, 40 * E18 // 100))
    p = u.step(st)["chains"][CH]["pending"]
    h = p[0]["rehearsal"]
    assert [x["id"] for x in p] == [634] and h["deprecated"] == [] and h["at_risk"] == 1 and h["singles"][0] == pytest.approx(149.85 * (1.08 * 0.972 * 0.997 - 1), abs=0.01), h
