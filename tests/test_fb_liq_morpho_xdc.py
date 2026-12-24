"""bots/fb_liq_morpho_xdc のテスト（XDC の Morpho の USDC/WXDC 市場の清算を、共有の実行契約の手順で行う単位）。

前半はネットワークなし。後半は anvil に Morpho・流動性が一定の v3 のプール・ルーターのまね（contracts/test/Mocks.sol）と、共有の実行契約そのもの（live/shared/Executor.sol）を置いて流す。
"""
import importlib.util
import json
import math
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
UNITDIR = ROOT / "bots" / "fb_liq_morpho_xdc"
spec = importlib.util.spec_from_file_location("fb_liq_morpho_xdc_unit", UNITDIR / "unit.py")
u = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)
E18, E6, Q96 = 10 ** 18, 10 ** 6, 2 ** 96
BIG, SMALL = "0x" + "77" * 20, "0x" + "88" * 20


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        for n in (name, name + ".exe"):
            if (d / n).exists():
                return str(d / n)
    return shutil.which(name)


ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")


def P(name, s, liq, fee=3000, via=u.ZERO):
    return {"pool": name, "fee": fee, "via": via, "s": s, "L": liq, "g": math.sqrt(1 - fee / 1e6)}


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert u.INTERVAL_SEC >= 30 and u.ENABLED is True and u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + u.NAME, "type:", "earner_evidence:", "chain: " + u.CHAIN, "exploration_only: false", "guarantor: atomic_revert"):
        assert key in man
    for w in ("期待値", "うまくいっている印", "だめな印", "待っている出来事", "まねた相手"):
        assert w in src[:4500]
    assert "127.0.0.1:8545/live" not in src
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and cfg["chains"] == [u.CHAIN]
    assert not (UNITDIR / "live" / "Contract.sol").exists()
    assert ai_live.selector_of((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()


def test_sender_knows_the_chain():
    """利益（WXDC）と余り（USDC）は、どちらも送る係の換金できるお金に入っている。WXDC は native の値段で数える。"""
    from live import ai_live
    assert ai_live.CASH["xdc"] == {u.WXDC: "price", u.USDC: "usd"} and ai_live.WRAPPED_NATIVE["xdc"] == u.WXDC and ai_live.NATIVE_CG["xdc"]


def test_market_id_is_the_hash_of_the_params():
    assert "0x" + keccak.new(digest_bits=256, data=encode([u.MP], [u.PARAMS])).hexdigest() == u.MARKET


def test_event_topics_are_the_real_ones():
    """12-25 に公開ノードがこの印で返したログ（Borrow 19 件・Liquidate 5 件）。"""
    assert u.T_BORROW == "0x570954540bed6b1304a87dfe815a5eda4a648f7097a16240dcd85c9b5fd42a43"
    assert u.T_LIQ == "0xa4946ede45d0c6f06a0f5ce92c9ad3b4751452d2fe0e25010783bcab57a67e41"


def test_split_is_the_winners_split():
    """相手の取引 0x462b870b… の売った後の値段と流動性から、売る前に戻す。同じ額を買うなら、分け方は相手（11,657 と 4,203 USDC）とほぼ同じ。"""
    pools = []
    for liq, after, paid in ((1142442608980138891, 11299533323893128028116, 536458472677190238081513), (403565273451099503, 11306793882332130727708, 193169675315257568950053)):
        before = Q96 / (Q96 / after - paid * 0.997 / liq)
        pools.append(P(str(liq), before / Q96, liq))
        assert liq * (before - after) / Q96 == pytest.approx({1142442608980138891: 11657466252, 403565273451099503: 4203136343}[liq], rel=2e-3)
    a, b = u.split(pools, 15860602595)
    assert a[1] + b[1] == 15860602595 and a[1] == pytest.approx(11657466252, rel=0.03) and b[1] == pytest.approx(4203136343, rel=0.08)


def test_split_equalises_and_drops_bad_pools():
    a, b, bad = P("a", 1.58e-7, 10 ** 18), P("b", 1.58e-7, 3 * 10 ** 17), P("c", 1.2e-7, 10 ** 18)
    got = u.split([bad, a, b], 10 ** 10)
    assert [x[0] for x in got] == ["a", "b"] and sum(x[1] for x in got) == 10 ** 10 and got[0][1] / got[1][1] == pytest.approx(10 / 3, rel=1e-6)
    assert u.split([a], 10 ** 12) == []                        # プールの全部でも足りない
    assert u.split([], 5) == []


def test_best_need_is_the_top_of_the_curve():
    pools, price = [P("a", 1.50e-7, 10 ** 18), P("b", 1.49e-7, 4 * 10 ** 17)], int(0.0222 * 1e24)

    def left(need):
        cost = sum((p["L"] / (p["s"] - x[1] / p["L"]) - p["L"] / p["s"]) / 0.997 for x in u.split(pools, need) for p in pools if p["pool"] == x[0])
        return need * u.lif() / (price / 1e36) - cost
    top = u.best_need(pools, price)
    assert top > 10 ** 9 and left(top) > left(int(top * 0.9)) and left(top) > left(int(top * 1.1))
    assert u.lif() == 1.15


def test_calldata_steps():
    legs = [("0x" + "aa" * 20, 700, u.ZERO, 3000), ("0x" + "bb" * 20, 300, "0x" + "cc" * 20, 3000)]
    me = "0x" + "dd" * 20
    steps, profit, minp, sweep = decode([u.STEP, "address", "uint256", "address[]"], u.run_data(me, BIG, 5, legs, 9)[4:])
    assert profit == u.WXDC and minp == 9 and sweep == (u.USDC,) and len(steps) == 1 and steps[0][0] == steps[0][1] == u.MORPHO
    mp, who, seized, shares, data = decode([u.MP, "address", "uint256", "uint256", "bytes"], steps[0][4][4:])
    assert mp == u.PARAMS and who == BIG and (seized, shares) == (0, 5)
    tok, inner = decode(["address", u.STEP], data)
    assert tok == u.USDC and [s[0] for s in inner] == [legs[0][0], u.WXDC, legs[1][2], u.WXDC]
    to, zf, amt, lim, _ = decode(["address", "bool", "int256", "uint160", "bytes"], inner[0][4][4:])
    assert (to, zf, amt) == (me, True, -700) and lim > 0 and inner[0][1] == legs[0][0]
    assert inner[1][2] == u.WXDC and inner[1][3] == 36                                   # 承認の量は今持つ残高に書き換わる
    assert decode(["address", "uint256"], inner[3][4][4:]) == (legs[1][2], 0) and inner[3][2] == u.ZERO   # 使い終わったら 0 に戻す


def test_step_survives_a_dead_relay(monkeypatch):
    def dead(*a, **k):
        raise requests.exceptions.ConnectionError("Connection refused")
    monkeypatch.setattr(u, "rpc", dead)
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and "intents" not in r


def test_scan_reads_owner_from_each_event(monkeypatch):
    t = lambda a: "0x" + "0" * 24 + a[2:]  # noqa: E731
    a, b, c, liq = ("0x" + x * 20 for x in ("a1", "b2", "c3", "d4"))
    logs = [{"topics": [u.T_BORROW, u.MARKET, t(a), t(b)], "blockNumber": "0x1", "transactionHash": "0x1"},
            {"topics": [u.T_COLL, u.MARKET, t(liq), t(b)], "blockNumber": "0x1", "transactionHash": "0x2"},
            {"topics": [u.T_LIQ, u.MARKET, t(liq), t(c)], "blockNumber": "0x5", "transactionHash": "0x3"}]
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: logs)
    st = {"fwd": 100}
    got = u.scan(st, 150, {"fail_kind": {}, "errors": 0})
    assert set(st["users"]) == set(u.SEEDS) | {a, b, c} and liq not in st["users"] and got == [(5, "0x3", liq, c)] and st["fwd"] == 148


def test_judge():
    st = {"first_block": 10, "watched": ["a", "b"], "episodes": {"a": {"block": 90, "net_usd": 1.0}}, "asked": {"a": [1, 1]}}
    res = {"fail_kind": {}, "errors": 0}
    u.judge(st, [(100, "0x1", "0xz", "a"), (101, "0x2", "0xz", "b"), (102, "0x3", "0xz", "c")], res)
    assert st["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 1} and res["fail_kind"] == {"race_lost": 1} and st["episodes"] == {} and st["asked"] == {}


def test_ask_ok_limits():
    st = {}
    assert u.ask_ok(st, "a", 1000) and not u.ask_ok(st, "a", 1010) and u.ask_ok(st, "a", 1031)
    for i in range(20):
        u.ask_ok(st, "a", 2000 + 100 * i)
    assert st["asked"]["a"][1] == u.ASK_MAX


# ---------- anvil ----------

def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts["SharedExecutor"] = solc_json(ROOT / "live" / "shared" / "Executor.sol")["SharedExecutor"]
        self.admin, self.other = _rpc(url, "eth_accounts", [])[:2]

    def send(self, to, data, frm=None):
        tx = {"from": frm or self.admin, "data": "0x" + data.hex(), "gas": hex(6_000_000), **({"to": to} if to else {})}
        h = _rpc(self.url, "eth_sendTransaction", [tx])
        for _ in range(300):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.02)
        raise TimeoutError

    def deploy(self, name, types=(), args=()):
        r = self.send(None, bytes.fromhex(self.arts[name]["bin"]) + encode(list(types), list(args)))
        assert r["status"] == "0x1"
        return r["contractAddress"].lower()

    def tx(self, to, sig, types=(), args=()):
        assert self.send(to, u.sel(sig) + encode(list(types), list(args)))["status"] == "0x1"

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + (u.sel("balanceOf(address)") + u.pad(who)).hex()}, "latest"]), 16)


@pytest.fixture(scope="module")
def anvil():
    if not (ANVIL and SOLC):
        pytest.skip("anvil/solc が無い")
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
        yield Env(url)
    finally:
        p.terminate()


@pytest.fixture
def world(anvil, monkeypatch):
    """本物に近い数字：WXDC 0.0222 ドル、流動性 1.142e18 と 4.05e17 の 2 つのプール（2 つ目はルーター経由）。"""
    e = anvil
    wx, us = sorted(e.deploy("Token") for _ in range(2))
    morpho, ora, irm, f1, f2 = (e.deploy(n) for n in ("MockMorpho", "Oracle", "Irm", "Factory", "Factory"))
    s = int(math.sqrt(0.0222 * 1e6 / 1e18) * Q96)
    pools = [e.deploy("MockPool", ["address", "address", "uint160", "uint128", "uint256"], [wx, us, s, liq, 3000]) for liq in (1142442608980138891, 404832078978096259)]
    router = e.deploy("MockRouter", ["address"], [pools[1]])
    for f, x in zip((f1, f2), pools):
        e.tx(f, "add(address,address,uint24,address)", ["address", "address", "uint24", "address"], [wx, us, 3000, x])
        e.tx(us, "mint(address,uint256)", ["address", "uint256"], [x, 10 ** 15])
    e.tx(wx, "mint(address,uint256)", ["address", "uint256"], [morpho, 10 ** 30])
    e.tx(ora, "set(uint256)", ["uint256"], [int(0.0222 * 1e24)])
    params = (us, wx, ora, irm, u.LLTV)
    mid = "0x" + keccak.new(digest_bits=256, data=encode([u.MP], [params])).hexdigest()
    for k, x in {"RELAY": e.url, "MORPHO": morpho, "USDC": us, "WXDC": wx, "ORACLE": ora, "IRM": irm, "PARAMS": params, "MARKET": mid,
                 "FACTORIES": {f1: u.ZERO, f2: router}, "SEEDS": (BIG, SMALL), "SEEDED_TO": 0, "NEAR_SEC": 0, "LOG_LAG": 0, "FULL_EVERY_SEC": 0}.items():
        monkeypatch.setattr(u, k, x)
    ex = e.deploy("SharedExecutor", ["address"], [e.admin])
    monkeypatch.setattr(u, "RUNNER_CTX", {"executors": {"xdc": ex}}, raising=False)

    def put(debt, coll, who=BIG):
        e.tx(morpho, "put(bytes32,address,uint128,uint128)", ["bytes32", "address", "uint128", "uint128"], [bytes.fromhex(mid[2:]), who, debt, coll])
    return {"e": e, "wx": wx, "us": us, "morpho": morpho, "ora": ora, "irm": irm, "pools": pools, "router": router, "ex": ex, "put": put}


@need_evm
def test_embedded_runtime_is_the_shared_executor(anvil):
    now, got = anvil.arts["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:]
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert len(now) == len(got) > 4000 and got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


@need_evm
def test_whole_step_and_the_real_send(world):
    """健全 → 値下がりで割れる → 試算の儲け ＝ 本当に置いた契約で owner に入る WXDC。契約には何も残らず、承認も 0 に戻る。"""
    m, e = world, world["e"]
    m["put"](131_687 * E6, 15_600_000 * E18)                                       # 上限 133,333：健全
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["liquidatable"] == 0 and r["watching"] == 1 and "intents" not in r and r["nearest"][0]["user"] == BIG, r
    e.tx(m["ora"], "set(uint256)", ["uint256"], [int(0.0217 * 1e24)])
    r = u.step(st)
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["sims"] == 6 and r["positive"] == r["sim_positive_step"] == 1 and len(r["intents"]) == 1, r
    assert 10_000 < c["repay_usd"] < 25_000 and 800 < c["net_usd"] < 2_000              # 相手の 1 件（15,860 USDC・約 1,199 ドル）と同じ桁
    data, before, usdc = bytes.fromhex(r["intents"][0]["data"][2:]), e.bal(m["wx"], e.admin), e.bal(m["us"], e.admin)
    minp = decode([u.STEP, "address", "uint256", "address[]"], data[4:])[2]
    assert minp >= c["profit_wxdc"] * E18 * 0.49
    assert e.send(m["ex"], data, frm=e.other)["status"] == "0x0"                        # owner 以外は呼べない
    assert e.send(m["ex"], data)["status"] == "0x1"
    assert (e.bal(m["wx"], e.admin) - before) / E18 == pytest.approx(c["profit_wxdc"], rel=1e-6)
    assert 0 < e.bal(m["us"], e.admin) - usdc < c["repay_usd"] * E6 * 0.001             # 余りは返した額の 0.1% 未満で、owner に戻る
    assert e.bal(m["wx"], m["ex"]) == e.bal(m["us"], m["ex"]) == 0
    left = _rpc(e.url, "eth_call", [{"to": m["wx"], "data": "0x" + (u.sel("allowance(address,address)") + u.pad(m["ex"]) + u.pad(m["router"])).hex()}, "latest"])
    assert int(left, 16) == 0
    st["scan_t"] = 0
    r = u.step(st)
    assert r["race_cum"]["won_race"] == 1 and r["liquidatable"] == 0                    # 一部を返すと健全に戻る。ログから清算を読んで数える


@need_evm
def test_small_borrower_is_fully_repaid(world):
    m, e = world, world["e"]
    m["put"](1_000 * E6, 118_000 * E18, SMALL)                                         # 上限 1,008
    e.tx(m["ora"], "set(uint256)", ["uint256"], [int(0.0218 * 1e24)])
    r = u.step({})
    assert r["candidates"][0]["repay_usd"] == 1000.0 and 150 < r["candidates"][0]["net_usd"] < 168, r      # 1.15 × 0.0222 ÷ 0.0218 − 手数料 0.3% − 売る時の値下がり
    assert e.send(m["ex"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1"


@need_evm
def test_min_profit_and_health_are_enforced(world):
    m, e = world, world["e"]
    m["put"](131_687 * E6, 15_600_000 * E18)
    pools, kinds = u.load_pools({}, time.time()), {}
    assert [p["via"] for p in pools] == [u.ZERO, m["router"]]
    _, _, price, rows = u.read({}, [BIG])
    assert u.simulate(rows[0], 10_000 * E6, pools, kinds) is None and kinds["sim_revert_protocol"] == 1 and "position is healthy" in kinds["detail"]
    e.tx(m["ora"], "set(uint256)", ["uint256"], [int(0.0217 * 1e24)])
    _, _, price, rows = u.read({}, [BIG])
    g = u.simulate(rows[0], 10_000 * E6, pools, {})
    bad = u.run_data(m["ex"], BIG, g["shares"], g["legs"], g["profit"] + 10 ** 15)
    assert e.send(m["ex"], bad)["status"] == "0x0"                                      # 最低利益に届かなければ全部取り消し
    assert e.send(m["ex"], u.run_data(m["ex"], BIG, g["shares"], g["legs"], g["profit"]))["status"] == "0x1"


@need_evm
def test_thin_market_makes_no_request(world):
    """売り場が担保の値段より 2 割安い：1.15 の上乗せでは返せない → 依頼を出さない。"""
    m, e = world, world["e"]
    m["put"](131_687 * E6, 12_000_000 * E18)
    e.tx(m["ora"], "set(uint256)", ["uint256"], [int(0.0222 * 1.25 * 1e24)])
    r = u.step({})
    assert r["liquidatable"] == 1 and r["positive"] == 0 and "intents" not in r and r["fail_kind"] == {"no_route": 1}, r


@need_evm
def test_interest_crossing_and_no_executor(world, monkeypatch):
    m, e = world, world["e"]
    e.tx(m["irm"], "set(uint256)", ["uint256"], [10 ** 11])                            # 1 秒 1e-7
    m["put"](133_320 * E6, 15_600_000 * E18)                                       # 上限 133,333.2：約 990 秒で割れる
    r = u.step({})
    left = r["nearest"][0]["next_cross_sec"]
    assert r["liquidatable"] == 0 and 900 < left < 1100, r
    _rpc(e.url, "evm_increaseTime", [left + 60])
    _rpc(e.url, "evm_mine", [])
    monkeypatch.setattr(u, "RUNNER_CTX", {})
    st = {}
    r = u.step(st)
    assert r["positive"] == 1 and r["candidates"][0]["by_interest"] == 1 and r["no_executor"] == 1 and "intents" not in r, r   # 契約が無い間は数えるだけ
    monkeypatch.setattr(u, "RUNNER_CTX", {"executors": {"xdc": m["ex"]}})
    r = u.step(st)
    assert r["positive"] == 0 and len(r["intents"]) == 1                                # 後から置かれたら、続いている機会の依頼も出す
    assert e.send(m["ex"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1"
