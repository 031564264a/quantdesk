"""bots/fb_keeper_vlcvx_kick_eth のテスト。前半はネットワークなし。後半は anvil にロック・Curve・トークンのまね（contracts/test/Mocks.sol）を置き、
unit.py に埋め込んだコードとデプロイした契約で、報酬・下限・取り消しを確かめる（anvil・solc が無ければ飛ばす。飛ばしたら確かめたことにしない）。"""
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

UNIT = "fb_keeper_vlcvx_kick_eth"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18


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
A, B, C = ("0x" + x * 20 for x in ("a1", "b2", "c3"))


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == [] and u.INTERVAL_SEC == 30 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/ethereum" and "8545/live" not in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: ethereum", "0x81061bbbef3f0bfc1a80f04671c9fcc97e8860be3c5553cbd9f386da01f44e0c"):
        assert key in man
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["chains"] == ["ethereum"] and cfg["args_ethereum"] == [u.LOCKER, u.CVX, u.WETH, u.CURVE]
    assert ai_live.static_check(SOL, cfg["entry"]) == [] and ai_live.selector_of(SOL, cfg["entry"]) == "0x" + u.S_KICK.hex()
    assert u.WETH in ai_live.CASH["ethereum"] and ai_live.PRE_OPEN[UNIT] == u.WEEK


def test_weeks_and_lists():
    t = 1798070400                                                      # 2026-12-24 00:00 UTC（木曜）
    assert t % u.WEEK == 0 and u.next_open(t - 1) == t and u.next_open(t) == t + u.WEEK
    first = u.locks_for(t)
    assert len(first) >= 25 and first == sorted(first, reverse=True) and len(u.locks_for(t + u.WEEK)) > len(first)
    assert all(len(a) == 42 and v >= 20 for v, a in u.locks_for(t + 9 * u.WEEK)) and u.locks_for(t - 5 * u.WEEK) == []


def test_locks_cover_the_next_weeks():
    """人の一覧が 2027-05-06 の週まである（切れると何も取れなくなる）。古い週の人は落とし、開く直前に読む人を増やしすぎない。"""
    first = 1798070400                                      # 2026-12-24 00:00 UTC
    for k in range(20):                                     # 2027-05-06 の週まで
        t = first + k * u.WEEK
        assert t - u.DELAY in u.LOCKS and 25 <= len(u.locks_for(t)) <= 700
        fresh = [x.split(":") for x in u.LOCKS[t - u.DELAY].split()]
        assert len({a for a, _ in fresh}) == len(fresh) and all(len(a) == 40 and int(v) >= 20 for a, v in fresh)
    old = {"0x" + x.split(":")[0] for x in u.LOCKS[first - u.DELAY].split()}
    later = {a for t in range(1, 5) for a in ["0x" + x.split(":")[0] for x in u.LOCKS[first - u.DELAY + t * u.WEEK].split()]}
    assert not (old - later) & {a for _, a in u.locks_for(first + 4 * u.WEEK)}


def test_min_out():
    assert u.min_out_for(1000, 100) == 500 and u.min_out_for(1000, 600) == 900 and u.min_out_for(1000, 5000) == 1000


def test_pre_intents_before_open(monkeypatch):
    """開く前：時刻を進めた試算が通った依頼を opens_at つきで出し、成績の positive には数えない。30 秒前を切ったら待つ側に回る。"""
    t = 1798070400
    clock = [t - 70.0]
    monkeypatch.setattr(u.time, "time", lambda: clock[0])
    monkeypatch.setattr(u, "eth_usd", lambda: 1500.0)
    monkeypatch.setattr(u, "rpc", lambda *a, **k: hex(25 * 10 ** 7))
    monkeypatch.setattr(u, "alive", lambda rows, at: rows if at == t + 11 else [])
    seen = []
    monkeypatch.setattr(u, "eth_call", lambda tx, at=None, ov=None: seen.append(at) or (137 * 10 ** 15).to_bytes(32, "big"))
    st = {}
    r = u.step(st)
    assert seen == [t + 11] * 2 and [x["opens_at"] for x in r["intents"]] == [t, t] and r["positive"] == 0 and r["errors"] == 0, r
    top = [a for _, a in u.locks_for(t)[:5]]
    assert r["intents"][0]["data"] == "0x" + u.kick_data(top, 137 * 10 ** 15 // 2).hex()
    clock[0] = t - 40.0
    assert len(u.step(st)["intents"]) == 2
    monkeypatch.setattr(u, "pre_intents", lambda *a: pytest.fail("もう出してある"))
    monkeypatch.setattr(u.time, "sleep", lambda s: (_ for _ in ()).throw(RuntimeError("待つ")))
    clock[0] = t - 10.0
    assert "待つ" in u.step(st)["last_error"]


def test_rpc_down(monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("refused")))
    monkeypatch.setattr(u, "NEAR_SEC", 0)
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and json.dumps(r)


def test_study_reads_who_took_it(monkeypatch):
    open_at = 1798070400
    topic = lambda a: "0x" + u.pad(a).hex()  # noqa: E731
    log = lambda b, tx, c: {"blockNumber": hex(b), "transactionIndex": "0x0", "transactionHash": tx, "topics": [u.T_KICK, topic(A), topic(B)], "data": hex(c)}  # noqa: E731
    logs = [log(500, "0x1", 2 * E18), log(500, "0x1", 3 * E18), log(520, "0x2", E18)]

    def rpc(m, p, timeout=20):
        if m == "eth_getLogs":
            return logs
        return {"timestamp": hex(open_at + (int(p[0], 16) - 500) * 12 + 11), "miner": C, "extraData": "0x" + b"Titan".hex()}
    monkeypatch.setattr(u, "rpc", rpc)
    st, res = {"first_block": 100, "fwd": 400, "first_plus_block": 510}, {"fail_kind": {}, "errors": 0}
    u.study(st, 600, res)
    a, b = st["takes"]
    assert (a["n"], a["cvx"], a["by"], a["extra"], a["sec_after_open"], a["race"]) == (2, 5.0, A, "Titan", 11, "lost_race")
    assert b["race"] == "won_race" and st["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 0} and st["fwd"] == 601


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts["Bot"] = solc_json(UNITDIR / "live" / "Contract.sol")["VlCvxKicker"]
        self.admin, self.other = _rpc(url, "eth_accounts", [])[:2]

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
        return self.wait(_rpc(self.url, "eth_sendTransaction", [{"from": frm or self.admin, "to": to, "data": "0x" + data.hex(), "gas": hex(3_000_000)}]))

    def tx(self, to, sig, types=(), args=()):
        assert self.send(to, u.sel(sig) + encode(list(types), list(args)))["status"] == "0x1"

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + (u.sel("balanceOf(address)") + encode(["address"], [who])).hex()}, "latest"]), 16)


@pytest.fixture
def world(monkeypatch):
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
        weth, cvx = e.deploy("Token"), e.deploy("Token")
        locker = e.deploy("MockLocker", ["address"], [cvx])
        curve = e.deploy("MockCurve", ["address", "address"], [weth, cvx])
        for t, who in ((cvx, locker), (weth, curve)):
            e.tx(t, "mint(address,uint256)", ["address", "uint256"], [who, 10 ** 26])
        now = int(_rpc(url, "eth_getBlockByNumber", ["latest", False])["timestamp"], 16)
        for k, v in {"RELAY": url, "WETH": weth, "CVX": cvx, "LOCKER": locker, "CURVE": curve, "MULTICALL3": e.deploy("Multicall")}.items():
            monkeypatch.setattr(u, k, v)
        yield {"e": e, "weth": weth, "cvx": cvx, "locker": locker, "curve": curve, "now": now,
               "put": lambda who, amt, t: e.tx(locker, "put(address,uint256,uint256)", ["address", "uint256", "uint256"], [who, amt * E18, t]),
               "bot": e.deploy("Bot", ["address"] * 5, [e.admin, locker, cvx, weth, curve])}
    finally:
        p.terminate()


@need_evm
def test_embedded_code_matches_source():
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731
    assert cut(u.RUNTIME[2:]) == cut(solc_json(UNITDIR / "live" / "Contract.sol")["VlCvxKicker"]["bin-runtime"])


@need_evm
def test_rehearsal_live_and_real_send(world):
    """開く前：時刻を進めた試算だけが通る。開いた後：本番と同じ取引で、同じ額が owner に届く。先に取られたら取り消し。"""
    m, e, g = world, world["e"], 10 ** 8
    opens = m["now"] + 1000
    m["put"](A, 40_000, opens - u.DELAY)
    m["put"](B, 20_000, opens - u.DELAY)
    m["put"](C, 90_000, opens - u.DELAY + 9999)                              # まだ追い出せない人
    rows = [(90_000, C), (40_000, A), (20_000, B), (30, "0x" + "d4" * 20)]
    assert u.attempt(rows, None, g, 1500.0)["n"] == 0                       # いまは誰も追い出せない
    r = u.attempt(rows, opens + 12, g, 1500.0)
    want = 60_000 * 25 / 10_000 * 0.0006
    assert r["can_kick"] == 2 and r["who"] == [A, B] and r["weth"] == pytest.approx(want) and r["gas_guess"] == 1 and r["net_usd"] > 100
    assert e.send(m["bot"], u.kick_data([A, B], 1))["status"] == "0x0"       # 開く前に送れば取り消し
    _rpc(e.url, "evm_setNextBlockTimestamp", [opens + 5])
    _rpc(e.url, "evm_mine", [])
    r = u.attempt(rows, None, g, 1500.0)
    assert r["who"] == [A, B] and r["gas_guess"] == 0
    data = u.kick_data(r["who"] + [C], u.min_out_for(r["got"], r["cost"]))   # 追い出せない人が混ざっても飛ばす
    assert e.send(m["bot"], data, frm=e.other)["status"] == "0x0"           # owner 以外は呼べない
    assert e.send(m["bot"], u.kick_data(r["who"], r["got"] + 1))["status"] == "0x0"      # 下限に届かなければ取り消し
    assert e.bal(m["weth"], e.admin) == 0
    assert e.send(m["bot"], data)["status"] == "0x1"
    assert e.bal(m["weth"], e.admin) == r["got"] and e.bal(m["cvx"], m["bot"]) == e.bal(m["weth"], m["bot"]) == 0
    assert e.bal(m["cvx"], A) == 40_000 * E18 * 9975 // 10_000              # 残りは本人に返る
    assert e.send(m["bot"], data)["status"] == "0x0"                        # もう誰も居ない


@need_evm
def test_step_before_and_after_open(world, monkeypatch):
    """1 回の流れ：ふだんは予行だけ。開いた直後は依頼を出し、同じ週は 1 回だけ数える。"""
    m, e = world, world["e"]
    opens = u.next_open(m["now"])
    monkeypatch.setattr(u, "LOCKS", {opens - u.DELAY: f"{A[2:]}:40000 {B[2:]}:20000"})
    monkeypatch.setattr(u, "eth_usd", lambda: 1500.0)
    clock = [m["now"] + 0.0]
    monkeypatch.setattr(u.time, "time", lambda: clock[0])
    monkeypatch.setattr(u.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(u, "AFTER_SEC", min(u.AFTER_SEC, max(1, m["now"] % u.WEEK)))
    for w in (A, B):
        m["put"](w, 40_000, opens - u.DELAY)
    st = {}
    r = u.step(st)
    if opens - m["now"] > u.NEAR_SEC:
        assert r["rehearsal"]["result"] == "sim_ok" and r["rehearsal"]["n"] == 2 and "intents" not in r and r["positive"] == 0 and r["errors"] == 0, r
    clock[0] = opens - 5.0
    st["pre"] = {"for": opens, "n": 1}                                     # 開く前の依頼はもう出してある
    _rpc(e.url, "evm_setNextBlockTimestamp", [opens + 3])
    _rpc(e.url, "evm_mine", [])
    r = u.step(st)
    assert r["positive"] == r["sim_positive_step"] == 1 and len(r["intents"]) == 1 and r["live_log"][-1]["n"] == 2, r
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1"
    clock[0] += 20
    r = u.step(st)
    assert r["positive"] == 0 and "intents" not in r and r["last_takes"][-1]["n"] == 2 and r["race_cum"]["won_race"] == 1, r
