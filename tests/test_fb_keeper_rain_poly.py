"""bots/fb_keeper_rain_poly のテスト。前半はネットワークなし。後半は anvil に RAIN・1 日 1 回の処理・プールのまねを置いて契約を確かめる（anvil・solc が無ければ飛ばす）。"""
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

UNIT = "fb_keeper_rain_poly"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18, DAY = 10 ** 18, 1797984000                              # 2026-12-23 00:00 UTC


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


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == [] and u.ENABLED is True and u.NAME == UNIT and "8545/live" not in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    assert "0x5b08261c6f204d331bf5298fdd6a2bd1e0358a7dfe3c60fbbc076e5d9582f7f9" in man and "chain: polygon" in man
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["chains"] == ["polygon"] and cfg["args_polygon"] == [u.EPOCH, u.RAIN, *u.POOLS]
    assert ai_live.static_check(SOL, cfg["entry"]) == [] and ai_live.selector_of(SOL, cfg["entry"]) == "0x" + u.S_TAKE.hex()
    c = ai_live.BURST[UNIT]
    assert c["chain"] == u.CHAIN and c["period"] == u.DAY and u.PRE_SEC > ai_live.BURST_ARM_SEC and u.RAIN not in ai_live.CASH["polygon"]


def _clock(monkeypatch, at):
    c = [at]
    monkeypatch.setattr(u.time, "time", lambda: c[0])
    return c


def test_intents_only_before_the_opening(monkeypatch):
    c = _clock(monkeypatch, DAY - 4000.0)
    n = []
    monkeypatch.setattr(u, "rehearse", lambda at: n.append(at) or (63 * E18, 3_938_000, 2_480_000))
    monkeypatch.setattr(u, "pol_usd", lambda: 0.05)
    st = {}
    r = u.step(st)
    assert "intents" not in r and r["rehearsal"]["result"] == "sim_ok" and r["rehearsal"]["usd"] == 9.568 and n == [DAY] and r["positive"] == 0
    c[0] += 60
    u.step(st)
    assert len(n) == 1                                         # 予行は 1 時間に 1 回
    for left in (100, 98, 60, 20, 2):                          # 開く前は、毎回 同じ依頼を出し続ける
        c[0] = DAY - left
        (it,) = u.step(json.loads(json.dumps(st)))["intents"]
        assert it["opens_at"] == DAY and it["chain"] == "polygon" and it["data"] == u.take_data(63 * E18 // 2)
    monkeypatch.setattr(u, "study", lambda *a: None)
    c[0] = DAY + 1.0
    assert "intents" not in u.step(st)


def test_failed_rehearsal_still_asks_the_sender(monkeypatch):
    """予行が通らなくても依頼は出す（送る係が自分で試し直し、だめなら送らない）。"""
    _clock(monkeypatch, DAY - 70.0)
    monkeypatch.setattr(u, "rehearse", lambda at: (_ for _ in ()).throw(u.RpcError({"message": "execution reverted", "data": "0x" + u.kec(b"EpochFailed()")[:4].hex()})))
    r = u.step({})
    assert r["rehearsal"]["result"] == "EpochFailed" and r["errors"] == 0 and r["intents"][0]["data"] == u.take_data(u.FALLBACK_MIN)


def test_study_records_the_winner(monkeypatch):
    _clock(monkeypatch, DAY + 100.0)
    lg = {"topics": [u.T_TAKEN + "0" * 56, "0x" + "ab" * 20], "data": "0x" + encode(["uint256", "uint256", "uint256"], [DAY, 109, 1]).hex(), "transactionHash": "0x1", "blockNumber": "0x10"}
    ans = {"eth_blockNumber": hex(500), "eth_getLogs": [{"topics": ["0x99"], "data": "0x"}, lg],
           "eth_getTransactionReceipt": {"transactionIndex": "0x2", "effectiveGasPrice": hex(484 * 10 ** 9), "gasUsed": hex(866_499)}}
    monkeypatch.setattr(u, "rpc", lambda m, p, *a: ans[m])
    st = {"rehearse_t": DAY}
    r = u.step(st)
    assert r["takes"] == [{"day": "2026-12-23", "block": 16, "tx": "0x1", "by": "0x" + "ab" * 20, "index": 2, "gwei": 484, "gas": 866_499}] and st["studied"] == DAY
    monkeypatch.setattr(u, "rpc", lambda *a: pytest.fail("1 日 1 件"))
    st["study_t"] = 0
    assert u.step(st)["errors"] == 0


# ---------- 送る係：手数料つきのトークンの残りの確かめ ----------

def test_check_data_is_take_1():
    from live import ai_live as L
    assert L.BURST[u.NAME]["check_data"] == u.take_data(1)


def test_held_counts_only_the_increase(monkeypatch):
    from live import ai_live as L
    v = {hex(50): 9, hex(49): 4}
    monkeypatch.setattr(L, "rpc", lambda c, m, p, *a: hex(v[p[1]]))
    assert L._held("polygon", "0x" + "66" * 20, u.RAIN, 50) == 10
    v[hex(50)] = 1
    assert L._held("polygon", "0x" + "66" * 20, u.RAIN, 50) == 0


def test_drop_gone_uses_real_balances():
    from live import ai_live as L
    me, other = L.OWNER.lower(), "0x" + "77" * 20
    bot, tok = "0x" + "66" * 20, "0x" + "55" * 20
    usdc = "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359"
    t = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731
    log = lambda k, f, to, v: {"address": k, "topics": [L.T_TRANSFER, t(f), t(to)], "data": hex(v)}  # noqa: E731
    logs = [log(tok, other, bot, 100), log(tok, bot, other, 99), log(usdc, other, me, 5)]
    cash = L.CASH["polygon"]
    assert L.drop_gone(logs, cash, lambda k: 0) == logs[2:]
    assert L.drop_gone(logs, cash, lambda k: 1) == logs           # 1 でも残れば外さない
    ok, why, _ = L.cash_delta("polygon", bot, L.drop_gone(logs, cash, lambda k: 1), cash)
    assert not ok and "閉じ込め" in why
    with pytest.raises(RuntimeError):
        L.drop_gone(logs, cash, lambda k: (_ for _ in ()).throw(RuntimeError("読めない")))


def test_left_at_reads_owner_and_contract(monkeypatch):
    from live import ai_live as L
    got = {}

    def rpc(chain, m, p, timeout=15):
        got["calls"] = p[0]["blockStateCalls"][0]["calls"]
        b = lambda v: {"status": "0x1", "returnData": hex(v)}  # noqa: E731
        return [{"calls": [b(7), b(0), {"status": got.get("st", "0x1"), "returnData": "0x"}, b(9), b(3)]}]      # 前 7+0 → 後 9+3
    monkeypatch.setattr(L, "rpc", rpc)
    bot = "0x" + "66" * 20
    assert L._left_at("polygon", bot, "0x12", DAY, 9, u.RAIN) == 5
    assert [c["to"] for c in got["calls"]] == [u.RAIN, u.RAIN, bot, u.RAIN, u.RAIN] and got["calls"][3]["data"].endswith(L.OWNER[2:].lower()) and got["calls"][4]["data"].endswith(bot[2:])
    got["st"] = "0x0"
    with pytest.raises(RuntimeError):
        L._left_at("polygon", bot, "0x12", DAY, 9, u.RAIN)


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise u.RpcError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts["Bot"] = solc_json(UNITDIR / "live" / "Contract.sol")["RainEpochTaker"]
        self.admin, self.other = _rpc(url, "eth_accounts", [])[:2]

    def send(self, to, data, frm=None):
        h = _rpc(self.url, "eth_sendTransaction", [{"from": frm or self.admin, **({"to": to} if to else {}), "data": data, "gas": hex(4_000_000)}])
        for _ in range(300):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.02)
        raise TimeoutError

    def deploy(self, name, types=(), args=()):
        r = self.send(None, "0x" + self.arts[name]["bin"] + encode(list(types), list(args)).hex())
        assert r["status"] == "0x1"
        return r["contractAddress"].lower()

    def tx(self, to, sig, types=(), args=()):
        assert self.send(to, "0x" + (u.kec(sig.encode())[:4] + encode(list(types), list(args))).hex())["status"] == "0x1"

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x70a08231" + who[2:].rjust(64, "0")}, "latest"]), 16)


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
        rain = e.deploy("Token", ["uint256"], [1])
        outs = [e.deploy("Token", ["uint256"], [0]) for _ in range(3)]
        opens = int(_rpc(url, "eth_getBlockByNumber", ["latest", False])["timestamp"], 16) + 5000
        epoch = e.deploy("Epoch", ["address", "uint256", "uint256"], [rain, opens, 160])
        e.tx(rain, "mint(address,uint256)", ["address", "uint256"], [epoch, 100 * E18])
        pools = []
        for i, (o, n) in enumerate(zip(outs, (394_000 * E18, 24_567 * 10 ** 6, 15_469 * 10 ** 6))):
            pair = e.deploy("Pair", ["address", "address"], [o, rain] if i != 1 else [rain, o])      # 本物と同じ：USDT0 のプールだけ RAIN が token0
            e.tx(rain, "mint(address,uint256)", ["address", "uint256"], [pair, 8419 * E18])
            e.tx(o, "mint(address,uint256)", ["address", "uint256"], [pair, n])
            e.tx(pair, "sync()")
            pools.append(pair)
        for k, v in {"RELAY": url, "RAIN": rain, "EPOCH": epoch, "POOLS": tuple(pools)}.items():
            monkeypatch.setattr(u, k, v)
        yield {"e": e, "rain": rain, "outs": outs, "pools": pools, "opens": opens, "bot": e.deploy("Bot", ["address"] * 6, [e.admin, epoch, rain, *pools])}
    finally:
        p.terminate()


@need_evm
def test_embedded_code_matches_source():
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731
    assert cut(u.RUNTIME[2:]) == cut(solc_json(UNITDIR / "live" / "Contract.sol")["RainEpochTaker"]["bin-runtime"])


@need_evm
def test_take_pays_the_owner_and_keeps_nothing(world):
    w, e = world, world["e"]
    want = u.rehearse(w["opens"])                              # 時刻を進めた試算
    assert all(x > 0 for x in want)
    with pytest.raises(u.RpcError) as ex:
        u.rehearse(w["opens"] - 100)
    assert u.why(ex.value) == ("sim_revert_protocol", "EpochFailed")
    early = e.send(w["bot"], u.take_data(1))                   # 早すぎれば取り消し
    assert early["status"] == "0x0" and int(early["gasUsed"], 16) < 100_000
    _rpc(e.url, "evm_setNextBlockTimestamp", [w["opens"]])
    _rpc(e.url, "evm_mine", [])
    assert e.send(w["bot"], u.take_data(1), frm=e.other)["status"] == "0x0"                # owner だけ
    assert e.send(w["bot"], u.take_data(want[0] * 2))["status"] == "0x0"                   # 下限に届かない
    assert [e.bal(o, e.admin) for o in w["outs"]] == [0, 0, 0]
    assert e.send(w["bot"], u.take_data(want[0] // 2))["status"] == "0x1"
    assert [e.bal(o, e.admin) for o in w["outs"]] == list(want)
    assert [e.bal(t, w["bot"]) for t in (w["rain"], *w["outs"])] == [0] * 4 and e.bal(w["rain"], e.admin) == 0
    late = e.send(w["bot"], u.take_data(1))                    # 2 本目からは安く取り消し
    assert late["status"] == "0x0" and int(late["gasUsed"], 16) < 100_000


@need_evm
def test_one_broken_pool_does_not_lose_the_rest(world):
    w, e = world, world["e"]
    e.tx(w["pools"][1], "setBroken()")
    a, b, c = u.rehearse(w["opens"])
    assert a > 0 and b == 0 and c > 0
    e.tx(w["pools"][0], "setBroken()")
    with pytest.raises(u.RpcError) as ex:
        u.rehearse(w["opens"])
    assert u.why(ex.value)[1] == "NotEnough"


@need_evm
def test_rescue_is_owner_only(world):
    w, e = world, world["e"]
    e.tx(w["outs"][0], "mint(address,uint256)", ["address", "uint256"], [w["bot"], 50])
    d = "0x" + (u.kec(b"rescue(address,uint256)")[:4] + encode(["address", "uint256"], [w["outs"][0], 50])).hex()
    assert e.send(w["bot"], d, frm=e.other)["status"] == "0x0" and e.send(w["bot"], d)["status"] == "0x1" and e.bal(w["outs"][0], e.admin) == 50
