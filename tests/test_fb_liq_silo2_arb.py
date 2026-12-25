"""bots/fb_liq_silo2_arb のテスト（ネットワークなし）。後半は anvil に共有の実行契約と偽の Morpho・Silo・v3・Curve・Pendle（contracts/test/Mocks.sol）を置き、単位が組む手順を本当に送る。"""
import importlib.util
import json
import re
import shutil
import socket
import subprocess
import time
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / "fb_liq_silo2_arb"
EXEC_SOL = ROOT / "live" / "shared" / "Executor.sol"
ME = "0x" + "e7" * 20


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin", Path.home() / ".local" / "bin"):
        for n in (name, name + ".exe"):
            if (d / n).exists():
                return str(d / n)
    return shutil.which(name)


ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")
A, B = "0x" + "a1" * 20, "0x" + "b2" * 20
E6, E18 = 10 ** 6, 10 ** 18


@pytest.fixture
def u():
    spec = importlib.util.spec_from_file_location("fb_liq_silo2_arb_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.SEED_BLOCK, m.FIRST_BLOCK = 100, 101       # 古い側は、それを見るテストだけで動かす
    m.SEED_USERS = {"115": (), "145": (A,), "152": ()}
    m.RUNNER_CTX = {"executors": {"arbitrum": ME}}
    return m


def parts(u, data):
    """依頼の data → {窓口, 担保, 借り手, 返す額, 最低利益, 受け取り先, 売りの相手の並び, 残りを送る通貨}"""
    steps, tok, need, sweep = decode([u.STEP + "[]", "address", "uint256", "address[]"], bytes.fromhex(data[10:]))
    assert data.startswith(u.SEL_RUN) and tok == u.USDC and len(steps) == 1 and steps[0][0] == steps[0][1] == u.MORPHO
    t, amt, inner = decode(["address", "uint256", "bytes"], steps[0][4][4:])
    back, st = decode(["address", u.STEP + "[]"], inner)
    assert t == back == u.USDC and u.USDC not in sweep and st[0][0] == st[-1][0] == u.USDC
    hook, approved = decode(["address", "uint256"], st[0][4][4:])
    coll, debt, who, cover, recv = decode(["address", "address", "address", "uint256", "bool"], st[1][4][4:])
    assert st[1][0] == hook and approved == cover == amt and debt == u.USDC and recv is False
    assert decode(["address", "uint256"], st[-1][4][4:]) == (hook, 0)                      # 使い残した承認は 0 に戻す
    assert {s[1] for s in st} <= {u.Z} | {u.P_PW05, u.P_PW30, u.P_PU30, u.P_WU05}          # 呼び返しを許すのは表の v3 のプールだけ
    return {"hook": hook, "coll": coll, "who": who, "amt": amt, "need": need, "sells": st[2:-1], "sweep": sweep}


def adr(a):
    return int(a, 16)


class Chain:
    """にせの Arbitrum。acct：(市場, 番地) → (借金 USDC, 担保の枚数, 清算できる額)。profit：額 → 利益 か 取り消しの data。"""

    def __init__(self, u):
        self.u, self.head, self.logs, self.down, self.sims, self.asked = u, 1000, [], {}, [], []
        self.acct = {("145", A): (930.0, 1010.0, 0)}
        self.rate, self.quote = {"115": .16, "145": .05, "152": .36}, {"115": .93, "145": 1.0, "152": 1.0}
        self.profit = lambda k, amt, route: amt * 3 // 100
        self.hook_changed = False

    def one(self, to, data):
        u = self.u
        s = "0x" + data[:4].hex()
        if to == u.ETH_USD_FEED:
            return encode(["uint256"] * 5, [1, 1500 * 10 ** 8, 1, 1, 1])
        for k, m in u.MARKETS.items():
            if to == m["config"]:
                w = [0] * 17
                w[4], w[6], w[9], w[11], w[13], w[15] = adr(m["protected"]), adr(m["debt"]), int(k), 93 * 10 ** 16, 35 * 10 ** 15, adr(m["hook"]) + self.hook_changed
                return encode(["uint256"] * 17, w)
            if to == m["oracle"]:
                return encode(["uint256"], [int(self.quote[k] * E18)])
            who = (k, "0x" + data[16:36].hex())
            row = self.acct.get(who, (0, 0, 0))
            if to == m["silo"]:
                return encode(["uint256"], [7000 * E6 if s == u.sel("getDebtAssets()") else int(row[0] * E6)])
            if to == m["coll_silo"]:
                return encode(["uint256"], [10 ** 21 if s == u.S_PREVIEW else 0])     # 持ち分 1000 = 担保 1
            if to == m["protected"]:
                return encode(["uint256"], [int(row[1] * E18) * 1000])
            if to == m["hook"]:
                return encode(["uint256", "uint256", "bool"], [0, int(row[2] * E6), True])
            if to == "0x%040x" % int(k):
                return encode(["uint256"], [int(self.rate[k] * E18)])
        raise AssertionError((to, s))

    def rpc(self, method, params, timeout=20):
        u = self.u
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(2 * 10 ** 7)
        if method == "eth_getLogs":
            f = params[0]
            a, b = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            self.asked.append((a, b, len(f["topics"][0]) == 2))
            err = self.down.get("fwd" if len(f["topics"][0]) == 2 else "back")
            if err:
                raise u.RpcError({"code": -32000, "message": err})
            return [x for x in self.logs if a <= int(x["blockNumber"], 16) <= b and x["address"] in f["address"]]
        tx = params[0]
        if tx["to"] == u.MULTICALL3:
            calls = decode(["(address,bool,bytes)[]"], bytes.fromhex(tx["data"][10:]))[0]
            return "0x" + encode(["(bool,bytes)[]"], [[(True, self.one(t.lower(), d)) for t, _, d in calls]]).hex()
        assert tx["to"] == u.DRY_ADDR and params[2][u.DRY_ADDR]["code"] == u.RUNTIME and tx["gas"] == hex(u.SIM_GAS)
        d = parts(u, tx["data"])
        k = next(k for k, m in u.MARKETS.items() if m["hook"] == d["hook"])
        assert d["coll"] == u.MARKETS[k]["coll"] and d["need"] == 2 ** 200
        route = next(r for r in u.MARKETS[k]["routes"] if [x for h in range(len(r)) for x in u.sell_steps(u.MARKETS[k]["coll"] if not h else r[h - 1][4], r[h], u.DRY_ADDR)] == [tuple(x) for x in d["sells"]])
        assert set(d["sweep"]) >= {d["coll"]} | {h[4] for h in route} - {u.USDC}
        self.sims.append((k, d["who"], d["amt"], route[0][0]))
        p = self.profit(k, d["amt"], route)
        raise u.RpcError({"code": 3, "message": "execution reverted", "data": p if isinstance(p, str) else u.E_NOPROFIT + encode(["uint256", "uint256"], [p, d["need"]]).hex()})


def step_failed(u, *where, inner=b""):
    d = inner
    for i in reversed(where):
        d = bytes.fromhex(u.E_STEP[2:]) + encode(["uint256", "bytes"], [i, d])
    return "0x" + d.hex()


@pytest.fixture
def ch(u, monkeypatch):
    c = Chain(u)
    monkeypatch.setattr(u, "rpc", c.rpc)
    return c


def topic(a):
    return "0x" + a[2:].rjust(64, "0")


def test_healthy_borrower_gives_due_day(u, ch):
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["opportunities"] == 0 and r["fail_kind"] == {"no_opportunity": 1} and not ch.sims
    d = r["due"][0]
    assert (d["market"], d["user"]) == ("145", A) and d["hf"] == pytest.approx(1.01, abs=1e-4) and d["days"] == pytest.approx(72.6, abs=0.2)      # ln(1.01)/0.05*365
    assert r["markets"]["145"]["debt_usd"] == 7000 and r["markets"]["145"]["debt_usd_seen"] == 930
    json.dumps(st), json.dumps(r)


def test_broken_borrower_counted_once_with_padding(u, ch):
    ch.acct[("145", A)] = (950.0, 1000.0, 600.0)
    st = {}
    r = u.step(st)
    assert (r["positive"], r["sim_positive_step"], r["opportunities"]) == (1, 1, 1) and r["est_net_usd"] > 17
    # 読んだ額ちょうどではなく 0.1% 足して渡す（次の秒の利息で「全額に足りない」と取り消されないように）
    assert ch.sims[0][2] == 600 * E6 + 600 * E6 // 1000 + 1
    (it,) = r["intents"]
    d = parts(u, it["data"])
    assert (d["hook"], d["who"], d["amt"]) == (u.MARKETS["145"]["hook"], A, ch.sims[0][2]) and it["chain"] == "arbitrum"
    assert d["need"] == d["amt"] * 3 // 100 // 2
    route = u.MARKETS["145"]["routes"][0]
    assert [tuple(x) for x in d["sells"]] == u.sell_steps(u.MARKETS["145"]["coll"], route[0], ME) + u.sell_steps(u.SUSDAI, route[1], ME)      # 受け取り先は共有の契約
    r = u.step(st)
    assert r["positive"] == 0 and "intents" not in r and r["sim_positive_now"] == 1
    ch.acct[("145", A)] = (930.0, 1010.0, 0)                                # 直って、また割れたら新しい機会
    u.step(st)
    ch.acct[("145", A)] = (950.0, 1000.0, 600.0)
    assert u.step(st)["positive"] == 1


def test_best_route_and_size(u, ch):
    ch.acct = {("115", B): (950.0, 1000.0, 600.0)}
    u.SEED_USERS["115"] = (B,)
    deep = u.MARKETS["115"]["routes"][1][0][0]
    ch.profit = lambda k, amt, route: 9 * E6 if route[0][0] == deep and amt < 300 * E6 else 2 * E6
    r = u.step({})
    c = r["candidates"][0]
    assert c["route"] == 1 and c["repay"] == pytest.approx(200.2, abs=.01) and c["profit_usdc"] == 9


def test_negative_and_reverted_are_not_counted(u, ch):
    ch.acct[("145", A)] = (950.0, 1000.0, 600.0)
    ch.profit = lambda *a: 1000                                              # 0.001 USDC：ガス代に負ける
    r = u.step({})
    assert r["fail_kind"] == {"sim_negative": 1} and r["positive"] == 0 and "intents" not in r
    ch.profit = lambda *a: step_failed(u, 0)                                 # 全部動いたが、Morpho が元本を引き取れない
    r = u.step({})
    assert r["fail_kind"] == {"sim_revert_swap": 1} and r["candidates"][0]["why"] == "RepayShort" and r["errors"] == 0
    ch.profit = lambda *a: step_failed(u, 0, 3)
    assert u.step({})["candidates"][0]["why"].startswith("sell:")
    ch.profit = lambda *a: step_failed(u, 0, 1, inner=bytes.fromhex("05357ce0"))      # 報酬の係が清算を止めている形
    assert u.step({})["candidates"][0]["why"] == "0x05357ce0"


def test_no_intent_without_the_shared_contract(u, ch):
    ch.acct[("145", A)] = (950.0, 1000.0, 600.0)
    u.RUNNER_CTX = {"executors": {}}
    r = u.step({})
    assert r["positive"] == 1 and "intents" not in r


def test_waits_only_for_the_one_about_to_cross(u, ch, monkeypatch):
    """利息で割れるまで 10 分以内の人がいる回は、その回の中で聞き続け、割れた回に依頼を出す。遠い人・小口では待たない。"""
    clock = [1_000_000.0]
    monkeypatch.setattr(u.time, "time", lambda: clock[0])

    def nap(sec):
        clock[0] += sec
        if clock[0] >= 1_000_012:
            ch.acct[("145", A)] = (939.3, 1010.0, 939.3)
    monkeypatch.setattr(u.time, "sleep", nap)
    assert "watch_looks" not in u.step({})                                       # 健全度 1.01 = 72 日先
    ch.acct[("145", A)] = (939.2999999, 1010.0, 0)                               # 1010 × 0.93 ÷ 939.3 = 1 のすぐ上
    r = u.step({})
    assert r["watch_looks"] == 12 and r["positive"] == 1 and len(r["intents"]) == 1
    ch.acct[("145", A)] = (939.2999999, 1010.0, 0)
    monkeypatch.setattr(u.time, "sleep", lambda sec: clock.__setitem__(0, clock[0] + sec))
    st, n = {}, 0
    for _ in range(u.WATCH_MAX + 5):                                             # 割れないままの人で、ずっと止まらない
        t0 = clock[0]
        n += "watch_looks" in u.step(st)
        assert clock[0] - t0 <= u.WATCH_SEC + u.WATCH_GAP_SEC
    assert n == u.WATCH_MAX
    ch.acct[("145", A)] = (4.65, 5.0, 0)
    assert "watch_looks" not in u.step({})


def test_one_dead_price_does_not_stop_the_other_markets(u, ch, monkeypatch):
    ch.acct[("145", A)] = (950.0, 1000.0, 600.0)
    dead = u.MARKETS["115"]["oracle"]
    real = u.multicall
    monkeypatch.setattr(u, "multicall", lambda calls: [None if a == dead else b for (a, _), b in zip(calls, real(calls))])
    r = u.step({})
    assert r["positive"] == 1 and r["fail_kind"] == {"price_unreliable": 1} and set(r["markets"]) == {"145", "152"} and r["errors"] == 0


def test_logs_add_borrowers_and_judge_races(u, ch):
    m = u.MARKETS["152"]
    ch.logs = [{"address": m["debt"], "topics": [u.T_TRANSFER, u.ZERO32, topic(B)], "data": "0x" + "00" * 32, "blockNumber": hex(500)},
               {"address": m["debt"], "topics": [u.T_TRANSFER, topic(B), u.ZERO32], "data": "0x" + "00" * 32, "blockNumber": hex(501)}]      # 全部返した後の記録
    ch.acct[("152", B)] = (950.0, 1000.0, 600.0)
    st = {}
    r = u.step(st)
    assert st["users"]["152"] == [B] and r["positive"] == 1
    ch.head = 1100
    ch.logs.append({"address": m["hook"], "topics": [u.T_LIQ, topic(A), topic(B)], "data": "0x" + "00" * 32 * 4, "blockNumber": hex(1050), "transactionHash": "0xaa"})
    r = u.step(st)
    assert r["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r["last_takes"][0]["market"] == "152"
    ch.head = 1200
    ch.logs += [{**ch.logs[-1], "blockNumber": hex(1150)}, {**ch.logs[-1], "blockNumber": hex(1151), "topics": [u.T_LIQ, topic(A), topic("0x" + "c3" * 20)]}]
    st["open"].clear()
    assert u.step(st)["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 1}


def test_partial_repayer_is_a_borrower(u, ch):
    """一部だけ返した人は、返済（ゼロ番地への移動）の記録しか無くても借り手に足す。ゼロ番地は足さない。"""
    m = u.MARKETS["152"]
    ch.logs = [{"address": m["debt"], "topics": [u.T_TRANSFER, topic(B), u.ZERO32], "data": "0x" + "00" * 32, "blockNumber": hex(500)}]
    ch.acct[("152", B)] = (950.0, 1000.0, 600.0)
    st = {}
    r = u.step(st)
    assert st["users"]["152"] == [B] and r["positive"] == 1


def test_back_scan_narrows_rests_and_is_not_an_error(u, ch):
    u.SEED_BLOCK, u.FIRST_BLOCK, u.BACK_CHUNK, u.BACK_CHUNKS = 500_000, 300_000, 50_000, 4
    ch.head = 500_100
    st = {}
    u.step(st)
    back = [(a, b) for a, b, f in ch.asked if not f]
    assert back == [(450_001, 500_000), (400_001, 450_000), (350_001, 400_000), (300_001, 350_000)] and st["back"] == 300_000
    u.step(st)
    assert st["back"] == 299_999
    n = len(ch.asked)
    u.step(st)
    assert all(f for *_, f in ch.asked[n:])                                  # 底まで読んだら終わり
    st, ch.down = {}, {"back": "query exceeds max block range"}
    r = u.step(st)
    assert st["back_chunk"] == 25_000 and st["back"] == 500_000 and r["errors"] == 0 and r["fail_kind"]["back_refused"] == 1
    ch.down = {"back": "no capacity for lane paper"}
    u.step(st)
    assert "back_rest" not in st and st["back"] == 500_000                   # 中継が混んでいるだけなら休まず、次の回に同じ所から
    ch.down = {"back": "upstream unavailable"}
    u.step(st)
    n = len([1 for *_, f in ch.asked if not f])
    u.step(st)
    assert len([1 for *_, f in ch.asked if not f]) == n                      # 10 分休む


def test_forward_scan_keeps_place_when_refused(u, ch):
    ch.down = {"fwd": "query exceeds max block range"}
    st = {}
    r = u.step(st)
    assert st["fwd"] == 101 and st["chunk"] == u.LOG_CHUNK // 2 and r["errors"] == 1 and r["fail_kind"]["rpc_range"] == 1
    ch.down = {}
    u.step(st)
    assert st["fwd"] == ch.head - u.LOG_LAG + 1


def test_changed_market_and_dead_rpc_are_reported(u, ch, monkeypatch):
    ch.hook_changed = True
    r = u.step({})
    assert r["fail_kind"] == {"market_config_bad": 1} and r["errors"] == 1
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(u.requests.ConnectionError("refused")))
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and "last_error" in r


def test_min_profit(u):
    assert u.min_profit_for(10 * E6, .05) == 5 * E6 and u.min_profit_for(100_000, .05) == 75_001 and u.min_profit_for(50_000, .05) == 50_000


def test_source_gate_and_live_files(u):
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == [] and "8545/live" not in src and not re.search("private_key|secret|mnemonic", src)
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for must in ("0xa8fcef0f8959befccd10060df57e51fad3fb44cc", "0xcd3283294d13cd93715e0f69b56f6a1c39ecee570613bb74db70e4fb815a2ab1"):
        assert must in src and must in man
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and cfg["chains"] == ["arbitrum"]
    assert not (UNITDIR / "live" / "Contract.sol").exists()
    assert ai_live.selector_of(EXEC_SOL.read_text(encoding="utf-8"), "run") == u.SEL_RUN
    for line in ("期待値：", "うまくいっている印：", "だめな印：", "待っている出来事："):
        assert line in src
    assert u.USDC in {k.lower() for k in ai_live.CASH["arbitrum"]}           # 利益が換金できるお金で残る


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True, encoding="utf-8").stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


@need_evm
def test_embedded_bytecode_matches_source(u):
    now, got = solc_json(EXEC_SOL)["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:]
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert len(now) == len(got) > 4000 and got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


@pytest.fixture(scope="module")
def town():
    arts = {**solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol"), **solc_json(EXEC_SOL)}
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    p, url = subprocess.Popen([ANVIL, "--port", str(port), "--silent"]), f"http://127.0.0.1:{port}"
    for _ in range(80):
        try:
            _rpc(url, "eth_chainId", [])
            break
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    yield url, arts
    p.terminate()


class Town:
    """本物の形の町：115 番は v3 を 2 段、145 番は満期の過ぎた PT → SY → Curve。担保は借金の 1.05 倍を渡す窓口。"""

    def __init__(self, u, town, mp):
        self.u, (self.url, self.arts) = u, town
        self.boss, self.owner, self.bad = _rpc(self.url, "eth_accounts", [])[:3]
        T = lambda: self.make("Token")  # noqa: E731
        self.usdc, self.c, self.weth, self.susd = T(), T(), T(), T()
        self.morpho = self.make("Morpho")
        self.h115, self.h145 = self.make("Hook", ["uint256"], [1000 * E6]), self.make("Hook", ["uint256"], [1000 * E6])
        self.p1, self.p2 = self.make("V3", ["address"] * 2, [self.c, self.weth]), self.make("V3", ["address"] * 2, [self.weth, self.usdc])
        self.sy = self.make("PendleSY", ["address"], [self.susd])
        self.yt = self.make("PendleYT", ["address"] * 2, [self.c, self.sy])
        self.curve = self.make("Curve", ["address"] * 2, [self.susd, self.usdc])
        for tok, to in ((self.usdc, self.morpho), (self.c, self.h115), (self.c, self.h145), (self.weth, self.p1), (self.usdc, self.p2), (self.susd, self.sy), (self.usdc, self.curve)):
            self.do(tok, "mint(address,uint256)", to, 10 ** 12)
        self.exe = self.make("SharedExecutor", ["address"], [self.owner])
        mp.setattr(u, "USDC", self.usdc)
        mp.setattr(u, "MORPHO", self.morpho)
        mp.setattr(u, "SY", self.sy)
        mp.setattr(u, "MARKETS", {"115": {"hook": self.h115, "coll": self.c}, "145": {"hook": self.h145, "coll": self.c}})
        self.way = {"115": [(self.p1, 0, 0, 0, self.weth), (self.p2, 0, 0, 0, self.usdc)], "145": [(self.yt, 2, 0, 0, self.susd), (self.curve, 1, 0, 1, self.usdc)]}

    def send(self, frm, to, data):
        h = _rpc(self.url, "eth_sendTransaction", [{"from": frm, "to": to, "data": data, "gas": hex(6_000_000)}] if to else [{"from": frm, "data": data, "gas": hex(6_000_000)}])
        for _ in range(100):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.05)
        raise TimeoutError

    def make(self, name, types=(), args=()):
        r = self.send(self.boss, None, "0x" + self.arts[name]["bin"] + encode(list(types), list(args)).hex())
        assert r["status"] == "0x1"
        return r["contractAddress"].lower()

    def do(self, to, sig, *args):
        assert self.send(self.boss, to, "0x" + self.u.call_data(sig, *args).hex())["status"] == "0x1"

    def read(self, to, sig, *args):
        return int(_rpc(self.url, "eth_call", [{"to": to, "data": "0x" + self.u.call_data(sig, *args).hex()}, "latest"]), 16)

    def bal(self, tok, who):
        return self.read(tok, "balanceOf(address)", who)

    def run(self, k, amt, need, frm=None, route=None):
        return self.send(frm or self.owner, self.exe, self.u.run_data(k, B, amt, route or self.way[k], need, self.exe))["status"] == "0x1"

    def clean(self):
        toks = (self.usdc, self.c, self.weth, self.susd, self.sy)
        assert [self.bal(t, self.exe) for t in toks] == [0] * 5
        assert not any(self.read(self.usdc, "allowance(address,address)", self.exe, x) for x in (self.morpho, self.h115, self.h145)) and not self.read(self.susd, "allowance(address,address)", self.exe, self.curve)


@pytest.fixture
def t(u, town, monkeypatch):
    return Town(u, town, monkeypatch)


@need_evm
@pytest.mark.parametrize("k,want", [("115", (1050 * E6 * 9990 // 10000) * 9990 // 10000 - 1000 * E6), ("145", 1050 * E6 * 9998 // 10000 - 1000 * E6)])
def test_real_send_pays_the_owner_and_leaves_nothing(t, k, want):
    assert not t.run(k, 1001 * E6, want + 1)                                    # 最低利益に 1 足りなければ全部取り消し
    assert not t.run(k, 1001 * E6, 1, frm=t.bad) and t.bal(t.usdc, t.owner) == 0      # owner 以外は呼べない
    assert t.run(k, 1001 * E6, want)                                            # 余裕の 1 USDC は使われずに戻る
    assert t.bal(t.usdc, t.owner) == want and t.bal(t.usdc, t.morpho) == 10 ** 12
    t.clean()
    assert not t.run(k, 1001 * E6, 1)                                           # もう清算できない（窓口が取り消す）


@need_evm
def test_loss_short_cover_and_unsold_collateral(t):
    assert not t.run("115", 999 * E6, 1)                                        # 借金より少ない上限は窓口が断る
    assert not t.run("115", 1001 * E6, 1, route=t.way["115"][:1])               # USDC に戻さなければ返せない
    t.do(t.h115, "setPay(uint256)", 1001 * E18 // 1000)                         # 売る手数料に負ける
    assert not t.run("115", 1001 * E6, 1) and t.bal(t.usdc, t.owner) == 0
    t.do(t.usdc, "mint(address,uint256)", t.exe, 500 * E6)                      # 共有の契約に残っていたお金では埋めない（増えていなければ取り消し）
    assert not t.run("115", 1001 * E6, 1) and t.bal(t.usdc, t.exe) == 500 * E6


@need_evm
def test_dry_run_reads_the_same_profit(t, u, monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: _raw(u, t.url, m, p))
    for k in ("115", "145"):
        got, why = u.simulate(k, B, 1001 * E6, t.way[k])
        assert why == "NoProfit" and got > 0 and t.run(k, 1001 * E6, got) and t.bal(t.usdc, t.owner) >= got
    assert u.simulate("115", B, 1001 * E6, t.way["115"])[0] is None             # 窓口の取り消しは儲けにならない


def _raw(u, url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise u.RpcError(j["error"])
    return j["result"]
