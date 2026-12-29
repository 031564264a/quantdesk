"""bots/fb_keeper_cooler_eth のテスト。前半はネットワークなし。後半は anvil に貸し手・Cooler・工場・売り場のまね（contracts/test/Mocks.sol）を置き、
unit.py に埋め込んだコードとデプロイした契約で、報酬・売り・下限・取り消し・権限を確かめる（anvil・solc が無ければ飛ばす。飛ばしたら確かめたことにしない）。"""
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

UNIT = "fb_keeper_cooler_eth"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18, HOUR = 10 ** 18, 3600


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


spec = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
u = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)
ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")
SOL = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
A, B = ("0x" + x * 20 for x in ("a1", "b2"))


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == [] and u.INTERVAL_SEC == 60 and u.ENABLED is True and u.NAME == UNIT
    assert u.INTERVAL_SEC < ai_live.INTENT_MAX_AGE
    assert u.RELAY == "http://127.0.0.1:8545/paper/ethereum" and "8545/live" not in src
    tx = "0x0e5c22f991da59f81af552815c0a4aa49522b444129d77bbe3b287852f2c797a"
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: ethereum", tx):
        assert key in man
    assert tx in src
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["chains"] == ["ethereum"] and cfg["contract"] == "CoolerKeeper"
    assert cfg["args_ethereum"] == [u.GOHM, u.WETH, u.ROUTER] + u.LENDERS
    assert ai_live.static_check(SOL, cfg["entry"]) == [] and ai_live.selector_of(SOL, cfg["entry"]) == "0x" + u.S_CLAIM.hex()
    assert u.WETH in ai_live.CASH["ethereum"] and u.GOHM not in ai_live.CASH["ethereum"]


@pytest.mark.parametrize("coll,hours,want", [(2.569, 112.0, .0666), (1.591, 49.5, .0235), (1.053, 33.8, .0106), (.548, 54.4, .0089), (1.828, 15.2, .0083),
                                             (.390, 46.0, .0053), (.320, 37.4, .0036), (8.657, 1.8, .00107), (6.413, 1.05, .00063), (3.0, .17, .0001)])
def test_reward_matches_past_claims(coll, hours, want):
    """過去の取引で相手に届いた gOHM（調査役のノートの表）と、報酬の式が合う。"""
    assert u.reward(int(coll * E18), int(hours * HOUR)) / E18 == pytest.approx(want, rel=.02)


def test_reward_edges():
    assert u.reward(2 * E18, 0) == u.reward(2 * E18, -5) == 0
    assert u.reward(100 * E18, 30 * 86400) == u.MAX_REWARD == u.reward(2 * E18, u.FULL_SEC) and u.reward(E18, u.FULL_SEC) == E18 // 20


def test_when_to_take():
    g, px, gwei = 2.332, 1547.0, 75 * 10 ** 6
    h = lambda c: u.ripe_after(int(c * E18), g, px, gwei) / HOUR  # noqa: E731
    assert h(6.45) == h(2.0) == pytest.approx(9.35, abs=.1)                # 20 ドルが先
    assert h(.38) == pytest.approx(33.6, abs=.01)                          # 上限の 20% が先
    assert u.ripe_after(2 * 10 ** 16, g, px, 10 ** 11) is None             # ガス代が高ければ来ない
    assert not u.ripe(2 * E18, 9 * HOUR, g, px, gwei) and u.ripe(2 * E18, 10 * HOUR, g, px, gwei)
    assert u.ripe(2 * E18, 34 * HOUR, g, px, 10 ** 10) and not u.ripe(2 * E18, 34 * HOUR, g, px, 10 ** 11)   # ガスが高い日は待つ


def test_min_out():
    assert u.min_out_for(1000, 100) == 500 and u.min_out_for(1000, 600) == 900 and u.min_out_for(1000, 5000) == 1000


def test_rpc_down(monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("refused")))
    for st in ({}, {"scanned": {"t": time.time()}, "table": {}}):
        r = u.step(st)
        assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and json.dumps(r) and json.dumps(st)


def test_empty_factory_is_not_an_answer(monkeypatch):
    monkeypatch.setattr(u, "multicall", lambda calls: [(False, b"")] * len(calls))
    st = {}
    assert u.step(st)["errors"] == 1 and "scanned" not in st and st["scan"]["src"] == 0


def _loan(coll, exp, lender):
    return encode(["uint256"] * 5 + ["address"] + ["uint256"] * 4 + ["address"] * 2 + ["uint256"], [1, 2, 3, 4, 0, lender, 5, 6, coll, exp, lender, lender, 1])


def test_scan_reads_every_loan_and_resumes(monkeypatch):
    """1 つの Cooler に貸付が何十件あっても全部読む。途中で RPC が落ちても続きから読む。"""
    world = {"0x%040x" % (0xC000 + n): [E18 + n * 1000 + i for i in range(1 + n % 3 if n else 75)] for n in range(400)}
    lists = {u.SOURCES[0]: list(world)[:170], u.SOURCES[1]: list(world)[170:399], u.SOURCES[2]: list(world)[399:]}
    calls_made = [0]

    def multicall(calls):
        calls_made[0] += 1
        assert len(calls) <= u.CHUNK
        if calls_made[0] % 4 == 0:
            raise u.RpcError({"message": "timed out"})
        out = []
        for to, d in calls:
            if d[:4] == u.S_COOLERS:
                debt, i = "0x" + d[48:68].hex(), int.from_bytes(d[68:100], "big")
                lst = lists[(to, debt)]
                out.append((True, bytes.fromhex(lst[i][2:].rjust(64, "0"))) if i < len(lst) else (False, b""))
            else:
                i, ls = int.from_bytes(d[4:36], "big"), world[to]
                out.append((True, _loan(ls[i], 5000, u.LENDERS[i % 3] if i != 1 else A)) if i < len(ls) else (False, b""))
        return out
    monkeypatch.setattr(u, "multicall", multicall)
    st, tab = {}, {}
    for _ in range(60):
        st = json.loads(json.dumps(st))
        try:
            if u.scan(st, tab):
                break
        except u.RpcError:
            pass
    want = {f"{a}:{i}": str(c) for a, ls in world.items() for i, c in enumerate(ls) if i != 1}      # 別の貸し手（A）の貸付は入れない
    assert {k: r[0] for k, r in tab.items()} == want and st["scanned"]["coolers"] == 400 and st["scanned"]["loans"] == sum(map(len, world.values()))
    assert "scan" not in st and calls_made[0] < 40


def test_refresh_keeps_unreadable_rows(monkeypatch):
    tab = {A + ":0": [str(E18), 100, 0], B + ":0": [str(E18), 100, 1], B + ":1": [str(E18), 100, 1]}
    monkeypatch.setattr(u, "multicall", lambda calls: [(False, b""), (True, _loan(0, 0, "0x" + "00" * 20)), (True, _loan(E18, 900, u.LENDERS[1]))])
    assert u.refresh(tab, list(tab)) == [(B + ":0", [str(E18), 100, 1])] and tab == {A + ":0": [str(E18), 100, 0], B + ":1": [str(E18), 900, 1]}


def test_study_tells_won_lost_and_repaid(monkeypatch):
    topic = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731
    log = lambda b, to, amt: {"blockNumber": hex(b), "transactionHash": "0x%x" % b, "topics": [u.T_TRANSFER, topic(u.LENDERS[1]), topic(to)], "data": hex(amt)}  # noqa: E731
    # 焼いた分（0 番地あて）は相手に数えない。11048 秒＝期限 5000 の 6048 秒後で、担保 2 gOHM の報酬がちょうど 0.001 になる時刻（12-27：額で貸付を見分ける）
    monkeypatch.setattr(u, "rpc", lambda me, p, timeout=20: {"timestamp": hex(11048)} if me == "eth_getBlockByNumber" else [log(950, "0x" + "00" * 20, 9 * E18), log(950, A, 10 ** 15)])
    row = [str(2 * E18), 5000, 1]
    st, res = {"head": 940, "sent": {A + ":1": {"t": 1, "block": 930}}}, {"fail_kind": {}, "errors": 0}
    u.study(st, res, [(A + ":0", row), (A + ":1", row), (A + ":2", [str(E18), 99999, 1])], 6000, 960)
    assert st["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 0} and st["repaid"] == 1 and res == {"fail_kind": {"race_lost": 1}, "errors": 0}
    assert [t["by"] for t in st["takes"]] == [A, A] and st["takes"][0]["gohm"] == .001 and st["sent"] == {}


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts["Bot"] = solc_json(UNITDIR / "live" / "Contract.sol")["CoolerKeeper"]
        self.admin, self.other = (a.lower() for a in _rpc(url, "eth_accounts", [])[:2])

    def wait(self, h):
        for _ in range(300):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.02)
        raise TimeoutError

    def deploy(self, name, types=(), args=()):
        r = self.wait(_rpc(self.url, "eth_sendTransaction", [{"from": self.admin, "data": "0x" + self.arts[name]["bin"] + encode(list(types), list(args)).hex(), "gas": hex(6_000_000)}]))
        assert r["status"] == "0x1"
        return r["contractAddress"].lower()

    def send(self, to, data, frm=None):
        return self.wait(_rpc(self.url, "eth_sendTransaction", [{"from": frm or self.admin, "to": to, "data": "0x" + bytes(data).hex(), "gas": hex(3_000_000)}]))

    def tx(self, to, sig, types=(), args=()):
        assert self.send(to, u.sel(sig) + encode(list(types), list(args)))["status"] == "0x1"

    def why(self, to, data, frm=None):
        """取り消しの理由の頭 4 バイト（通れば None）。"""
        j = requests.post(self.url, json={"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [{"from": frm or self.admin, "to": to, "data": "0x" + bytes(data).hex()}, "latest"]}, timeout=10).json()
        return (j["error"].get("data") or "0x")[:10] if "error" in j else None

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + (u.sel("balanceOf(address)") + encode(["address"], [who])).hex()}, "latest"]), 16)

    def now(self):
        return int(_rpc(self.url, "eth_getBlockByNumber", ["latest", False])["timestamp"], 16)

    def warp(self, t):
        _rpc(self.url, "evm_setNextBlockTimestamp", [t])
        _rpc(self.url, "evm_mine", [])


@pytest.fixture
def m(monkeypatch):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"])
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                _rpc(url, "eth_chainId", [])
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.1)
        e = Env(url)
        weth, gohm = e.deploy("Token"), e.deploy("Token")
        lenders = [e.deploy("MockLender", ["address"], [gohm]) for _ in range(3)]
        router, factory = e.deploy("MockRouter", ["address"], [weth]), e.deploy("MockFactory")
        coolers = [e.deploy("MockCooler") for _ in range(3)]
        for who in lenders:
            e.tx(gohm, "mint(address,uint256)", ["address", "uint256"], [who, 1000 * E18])
        e.tx(weth, "mint(address,uint256)", ["address", "uint256"], [router, 1000 * E18])
        e.tx(router, "setRate(uint24,uint256)", ["uint24", "uint256"], [3000, 2332 * 10 ** 15])
        e.tx(router, "setRate(uint24,uint256)", ["uint24", "uint256"], [10000, 2365 * 10 ** 15])
        for c in coolers:
            e.tx(factory, "add(address,address,address)", ["address"] * 3, [gohm, u.DAI, c])
        for k, v in {"RELAY": url, "WETH": weth, "GOHM": gohm, "LENDERS": lenders, "ROUTER": router, "QUOTER": router, "SOURCES": [(factory, u.DAI)],
                     "MULTICALL3": e.deploy("Multicall")}.items():
            monkeypatch.setattr(u, k, v)
        monkeypatch.setattr(u, "eth_usd", lambda: 1547.0)
        yield {"e": e, "weth": weth, "gohm": gohm, "lenders": lenders, "router": router, "coolers": coolers, "now": e.now(),
               "add": lambda c, coll, exp, ln: e.tx(coolers[c], "add(uint256,uint256,address)", ["uint256", "uint256", "address"], [int(coll * E18), exp, lenders[ln]]),
               "bot": e.deploy("Bot", ["address"] * 7, [e.admin, gohm, weth, router] + lenders)}
    finally:
        p.terminate()


def err(sig):
    return "0x" + u.sel(sig).hex()


@need_evm
def test_embedded_code_matches_source():
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731
    assert cut(u.RUNTIME[2:]) == cut(solc_json(UNITDIR / "live" / "Contract.sol")["CoolerKeeper"]["bin-runtime"])


@need_evm
def test_contract_profit_minimum_and_owner(m, monkeypatch):
    from live import ai_live
    e, bot, exp = m["e"], m["bot"], m["now"] + 1000
    m["add"](0, 2.5, exp, 0)
    m["add"](1, 1.0, exp, 0)
    m["add"](2, 9.0, exp, 1)
    k = [f"{m['coolers'][0]}:0", f"{m['coolers'][1]}:0"]
    data = lambda keys, mn, ln=0, fee=3000: u.claim_data(m["lenders"][ln], keys, fee, mn)  # noqa: E731
    assert e.why(bot, data(k, 1)) == err("NotExpired()")
    e.warp(exp + 24 * HOUR)
    assert e.why(bot, data(k, 1), e.other) == err("NotOwner()") and e.send(bot, data(k, 1), e.other)["status"] == "0x0"
    assert e.why(bot, u.claim_data(A, k, 3000, 1)) == err("UnknownLender()")
    assert e.why(bot, data(k + [f"{m['coolers'][2]}:0"], 1)) == err("NotLender()")          # 別の貸し手の貸付は混ぜられない
    want = (u.reward(25 * 10 ** 17, 24 * HOUR) + u.reward(E18, 24 * HOUR)) * 2332 // 1000
    assert e.why(bot, data(k, want * 2)) is not None                                        # 下限に届かなければ取り消し
    assert e.send(bot, data(k, want * 2))["status"] == "0x0" and e.bal(m["weth"], e.admin) == 0 and e.bal(m["gohm"], bot) == 0
    e.tx(m["router"], "setPartial(uint256)", ["uint256"], [9000])
    assert e.why(bot, data(k, 1)) == err("Leftover(uint256)")                               # 売れ残りの gOHM は手元に残さない
    e.tx(m["router"], "setPartial(uint256)", ["uint256"], [10000])
    rec = e.send(bot, data(k, want))
    assert rec["status"] == "0x1"
    got = e.bal(m["weth"], e.admin)
    # 送る係の閉じ込めの確認（cash_delta）に本物の受領書のログを渡す：残るのは WETH だけ
    monkeypatch.setattr(ai_live, "OWNER", e.admin)
    monkeypatch.setitem(ai_live._DEC, ("ethereum", m["weth"]), 18)
    ok, why, left = ai_live.cash_delta("ethereum", bot, rec["logs"], {m["weth"]: "usd"})
    assert ok and why == "" and left == pytest.approx(got / E18)
    assert want <= got < want * 1.001 and e.bal(m["gohm"], bot) == e.bal(m["weth"], bot) == e.bal(m["gohm"], e.admin) == 0
    assert e.why(bot, data(k, 1)) == err("NotLender()")                                     # もう取られた後


@need_evm
def test_contract_rescue_only_owner(m):
    e, bot = m["e"], m["bot"]
    e.tx(m["gohm"], "mint(address,uint256)", ["address", "uint256"], [bot, 7])
    data = u.sel("rescue(address,uint256)") + encode(["address", "uint256"], [m["gohm"], 7])
    assert e.why(bot, data, e.other) == err("NotOwner()")
    assert e.send(bot, data)["status"] == "0x1" and e.bal(m["gohm"], e.admin) == 7


@need_evm
def test_step_waits_then_sends_once(m, monkeypatch):
    """表を作る → 期限の前は予行だけ → 期限の直後は待つ → 取る時が来たら依頼（その calldata が本当に通る）→ 取られたら相手を記録する。"""
    e, exp = m["e"], m["now"] + 5000
    m["add"](0, 2.5, exp, 0)
    m["add"](0, 0.001, exp, 0)                                                              # 塵は表に入れない
    m["add"](1, 4.0, exp + 60, 1)
    m["add"](2, 3.0, exp, 2)
    monkeypatch.setattr(u, "rpc", lambda me, p, timeout=20: "0x47868c0" if me == "eth_gasPrice" else _rpc2(e.url, me, p))
    st = {}
    r = u.step(st)
    assert r["table"] == 3 and r["errors"] == 0 and r["positive"] == 0 and "intents" not in r and len(r["next_expiries"]) == 3, r
    assert r["rehearsal"]["result"] == "sim_ok" and r["rehearsal"]["fee"] == 10000 and 19.9 < r["rehearsal"]["net_usd"] < 20.5 and e.bal(m["weth"], e.admin) == 0
    e.tx(m["coolers"][2], "set(uint256,uint256,uint256)", ["uint256"] * 3, [0, 3 * E18, exp + 90 * 86400])        # 借り手が延ばした
    e.warp(exp + HOUR)
    r = u.step(st)
    assert len(r["waiting"]) == 2 and r["positive"] == 0 and "intents" not in r and r["table"] == 3 and r["errors"] == 0, r
    e.warp(exp + 10 * HOUR)
    r = u.step(st)
    assert r["positive"] == r["sim_positive_step"] == 2 and len(r["intents"]) == 2 and r["errors"] == 0 and 40 < r["est_net_usd"] < 46, r
    assert r["last_sim"]["gas_guess"] == 0 and len(json.dumps(st)) < 5000
    again = u.step(json.loads(json.dumps(st)))
    assert again["positive"] == 0 and "intents" not in again                                # 同じ貸付の依頼は出し直さない
    good = bytes.fromhex(r["intents"][0]["data"][2:])
    assert e.send(m["bot"], good)["status"] == "0x1" and e.bal(m["weth"], e.admin) > 0 and e.bal(m["gohm"], m["bot"]) == 0
    late = u.step(st)
    assert late["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and late["last_takes"][0]["by"] == m["bot"] and late["table"] == 2, late
    e.warp(exp + 11 * HOUR)
    r = u.step(st)
    assert r["positive"] == 0 and len(r["intents"]) == 1                                    # 取れていなければ、10 分以上たって出し直す（数えるのは 1 回）


def _rpc2(url, me, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": me, "params": p}, timeout=10).json()
    if "error" in j:
        raise u.RpcError(j["error"])
    return j["result"]
