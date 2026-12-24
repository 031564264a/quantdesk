"""12-25 tbc-2：Aave v3 型の清算 3 単位（opBNB の Kinza・Kaia の Avalon・Fluent の Vena）。
共有の実行契約（live/shared/Executor.sol）に渡す手順が、作り物のプールで最後まで動くこと、赤字は取り消すことを anvil で確かめる。"""
import importlib.util
import json
import shutil
import socket
import subprocess
import time
from pathlib import Path

import pytest
import requests
import yaml
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
UNITS = ["fb_liq_aavefork_kinza_opbnb", "fb_liq_aavefork_avalon_kaia", "fb_liq_aavefork_vena_fluent"]
SOLC, ANVIL = shutil.which("solc"), shutil.which("anvil")
USER = "0x" + "77" * 20
MOCKS = """// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
contract Tok { mapping(address=>uint256) public balanceOf; mapping(address=>mapping(address=>uint256)) public allowance;
  function mint(address a,uint256 v) external { balanceOf[a]+=v; }
  function approve(address s,uint256 v) external returns(bool){ allowance[msg.sender][s]=v; return true; }
  function transfer(address t,uint256 v) external returns(bool){ balanceOf[msg.sender]-=v; balanceOf[t]+=v; return true; }
  function transferFrom(address f,address t,uint256 v) external returns(bool){ allowance[f][msg.sender]-=v; balanceOf[f]-=v; balanceOf[t]+=v; return true; } }
interface IM { function onMorphoFlashLoan(uint256,bytes calldata) external; }
interface IA { function executeOperation(address,uint256,uint256,address,bytes calldata) external returns(bool); }
interface IS { function uniswapV3SwapCallback(int256,int256,bytes calldata) external; function uniswapV3FlashCallback(uint256,uint256,bytes calldata) external; }
contract Lend { uint256 public bonus;                       // 清算：同じ額面で bonus（10800 ＝ 8%）ぶん多く渡す
  constructor(uint256 b){ bonus=b; }
  function liquidationCall(address c,address d,address,uint256 v,bool) external { Tok(d).transferFrom(msg.sender,address(this),v); Tok(c).transfer(msg.sender,v*bonus/10000); }
  function flashLoanSimple(address r,address a,uint256 v,bytes calldata p,uint16) external { Tok(a).transfer(r,v); IA(r).executeOperation(a,v,v*5/10000,msg.sender,p); Tok(a).transferFrom(r,address(this),v+v*5/10000); } }
contract Mor { function flashLoan(address t,uint256 v,bytes calldata d) external { Tok(t).transfer(msg.sender,v); IM(msg.sender).onMorphoFlashLoan(v,d); Tok(t).transferFrom(msg.sender,address(this),v); } }
contract V3 { address public token0; address public token1; constructor(address a,address b){ (token0,token1)=a<b?(a,b):(b,a); }        // 1:1、手数料 0.3%
  function swap(address r,bool z,int256 s,uint160 lim,bytes calldata d) external returns(int256 a0,int256 a1){
    require(z? lim>4295128739 : lim<1461446703485210103287273052203988822378723970342, "SPL");
    (address i,address o)=z?(token0,token1):(token1,token0); uint256 inA; uint256 outA;
    if(s<0){ outA=uint256(-s); inA=outA*1000/997+1; } else { inA=uint256(s); outA=inA*997/1000; }
    Tok(o).transfer(r,outA); uint256 b=Tok(i).balanceOf(address(this)); (a0,a1)=z?(int256(inA),-int256(outA)):(-int256(outA),int256(inA));
    IS(msg.sender).uniswapV3SwapCallback(a0,a1,d); require(Tok(i).balanceOf(address(this))>=b+inA,"IIA"); }
  function flash(address r,uint256 x,uint256 y,bytes calldata d) external { uint256 b0=Tok(token0).balanceOf(address(this)); uint256 b1=Tok(token1).balanceOf(address(this));
    if(x>0)Tok(token0).transfer(r,x); if(y>0)Tok(token1).transfer(r,y); uint256 f0=(x*3+999)/1000; uint256 f1=(y*3+999)/1000; IS(msg.sender).uniswapV3FlashCallback(f0,f1,d);
    require(Tok(token0).balanceOf(address(this))>=b0+f0 && Tok(token1).balanceOf(address(this))>=b1+f1,"F"); } }
"""


def load(name):
    s = importlib.util.spec_from_file_location(name, ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


@pytest.fixture(params=UNITS)
def m(request):
    return load(request.param)


def compile_(src, name):
    j = {"language": "Solidity", "sources": {"a.sol": {"content": src}}, "settings": {"optimizer": {"enabled": True, "runs": 200},
         "outputSelection": {"*": {"*": ["evm.bytecode.object", "evm.deployedBytecode.object", "evm.deployedBytecode.immutableReferences"]}}}}
    o = json.loads(subprocess.run([SOLC, "--standard-json"], input=json.dumps(j), capture_output=True, text=True, encoding="utf-8").stdout)
    return {k: v["evm"] for k, v in o["contracts"]["a.sol"].items()} if name is None else o["contracts"]["a.sol"][name]["evm"]


def test_code_gate_and_files(m):
    from agents_ds import builder
    src = (ROOT / "bots" / m.NAME / "unit.py").read_text(encoding="utf-8")
    assert not builder.check_code(src)
    for w in ("まねた相手：", "期待値：", "うまくいっている印：", "だめな印：", "待っている出来事：", "一度きり："):
        assert w in src
    y = yaml.safe_load((ROOT / "bots" / m.NAME / "manifest.yaml").read_text(encoding="utf-8"))
    assert y["name"] == m.NAME and y["chain"] == m.CHAIN and y["guarantor"] == "atomic_revert"
    assert not (ROOT / "bots" / m.NAME / "live").exists()          # 本番の形はまだ付けない（理由は先頭のコメント）
    assert all(a == a.lower() and len(a) == 42 for _, a in m.POOLS)


def test_relay_down_is_counted_not_raised(m):
    m.rpc = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("relay down"))
    r = m.step({})
    assert r["errors"] == 1 and r["sim_positive_step"] == 0 and r["fail_kind"] == {"rpc_denied": 1}


def test_min_profit_never_exceeds_the_estimate(m):
    assert m.min_profit({"usd": 10.0, "profit": 1000}, 0.01) == 500
    assert m.min_profit({"usd": 1.0, "profit": 1000}, 0.5) in (750, 751)      # ガスの 1.5 倍が半分より大きい
    assert m.min_profit({"usd": 1.0, "profit": 1000}, 5.0) == 1000


def test_intent_only_with_executor_and_asked_again_with_a_gap(m, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(m.time, "time", lambda: now[0])
    name, pool = m.POOLS[0]
    a, b = "0x" + "1" * 40, "0x" + "2" * 40
    rs = {t: {"dec": 6, "bonus": 11000, "paused": 0, "flash": 0} for t in (a, b)}
    monkeypatch.setattr(m, "load_market", lambda mk, *x: mk.update({"reserves": rs, "premium": 5}))
    monkeypatch.setattr(m, "unhealthy", lambda *x: [(USER, 100.0, 0.9)])
    monkeypatch.setattr(m, "read_prices", lambda *x: {a: 1.0, b: 1.0, m.WNATIVE: 1.0})
    monkeypatch.setattr(m, "positions", lambda *x: ([(a, 2 * 10 ** 8)], [(b, 10 ** 8)]))
    monkeypatch.setattr(m, "rpc", lambda *x: "0x1")
    monkeypatch.setattr(m, "build", lambda *x: b"\1")
    monkeypatch.setattr(m, "gas_of", lambda *x: 10 ** 6)
    monkeypatch.setattr(m, "simulate", lambda *x: {"plan": {"how": "swap"}, "amount": 1, "profit": 10 ** 6, "usd": 1.0})

    def go(st):
        r = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}, "revert_detail": {}, "candidates": [], "markets": {}}
        m.look(st, r, name, pool, 5, now[0], [])
        return r
    st = {"m": {name: {"users": {}, "acct": {}}}, "ep": {}, "skip": {}}
    r = go(st)
    assert r["sim_positive_step"] == 1 and "intents" not in r           # 共有の契約がまだ無い
    m.RUNNER_CTX = {"executors": {m.CHAIN: "0x" + "AB" * 20}}
    r = go(st)
    assert r["sim_positive_step"] == 0 and len(r["intents"]) == 1 and r["intents"][0]["chain"] == m.CHAIN      # 数えるのは 1 回だけ
    now[0] += 5
    assert "intents" not in go(st)
    now[0] += m.ASK_GAP
    assert len(go(st)["intents"]) == 1
    for _ in range(30):
        now[0] += m.ASK_GAP + 1
        go(st)
    assert st["ep"][name + ":" + USER]["sent"] == m.ASK_MAX


@pytest.mark.skipif(not SOLC, reason="solc が無い")
def test_runtime_is_the_shared_executor(m):
    e = compile_((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8").replace("\r\n", "\n"), "SharedExecutor")["deployedBytecode"]
    b = bytearray(bytes.fromhex(e["object"]))
    for v in e["immutableReferences"].values():
        for x in v:
            b[x["start"]:x["start"] + 32] = bytes(12) + bytes.fromhex(m.DRY_OWNER[2:])
    tail = 60          # 末尾はソースの置き場所で変わるメタデータ
    assert len(b) == len(m.RUNTIME) // 2 - 1 and bytes(b)[:-tail].hex() == m.RUNTIME[2:-2 * tail]


class Chain:
    def __init__(self, url):
        self.url = url
        self.me = self.rpc("eth_accounts", [])[0]
        self.n = 0

    def rpc(self, method, params, timeout=20):
        j = requests.post(self.url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=timeout).json()
        if "error" in j:
            raise self.err(j["error"])
        return j["result"]

    def deploy(self, evm, types=(), args=()):
        h = self.rpc("eth_sendTransaction", [{"from": self.me, "gas": hex(8_000_000), "data": "0x" + evm["bytecode"]["object"] + encode(list(types), list(args)).hex()}])
        return self.receipt(h)["contractAddress"].lower()

    def receipt(self, h):
        """取引がブロックに入るまで待つ（PC が混んでいると、送った直後はまだ受領書が無い）。"""
        for _ in range(200):
            r = self.rpc("eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.05)
        raise AssertionError("受領書が出ない")

    def send(self, to, data):
        self.receipt(self.rpc("eth_sendTransaction", [{"from": self.me, "to": to, "gas": hex(3_000_000), "data": "0x" + data.hex()}]))


@pytest.fixture(scope="module")
def chain():
    if not (SOLC and ANVIL):
        pytest.skip("solc か anvil が無い")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"])
    try:
        for _ in range(100):
            try:
                c = Chain(f"http://127.0.0.1:{port}")
                break
            except requests.RequestException:
                time.sleep(0.1)
        yield c
    finally:
        p.kill()


def world(m, c, bonus=10800):
    c.err = m.RpcError
    m.rpc = c.rpc
    k = compile_(MOCKS, None)
    t = [c.deploy(k["Tok"]) for _ in range(2)]
    pool, mor = c.deploy(k["Lend"], ["uint256"], [bonus]), c.deploy(k["Mor"])
    p1, p2 = (c.deploy(k["V3"], ["address", "address"], t) for _ in range(2))
    for who in (pool, mor, p1, p2):
        for x in t:
            c.send(x, m.cd("mint(address,uint256)", who, 10 ** 24))
    key = "|".join(sorted(t))
    state = {"pools": {key: {"t": 9e18, "p": [[p1, "v3", None, 1], [p2, "v3", None, 1]], "bal": {p: {x: 10 ** 24 for x in t} for p in (p1, p2)}}}}
    m.CASH, m.MIDS, m.MORPHO = {t[0]: 18, t[1]: 18}, tuple(t), mor
    mk = {"reserves": {x: {"dec": 18, "bonus": bonus, "paused": 0, "flash": 1} for x in t}, "premium": 5}
    return t, pool, state, mk


def test_every_route_profits_and_loss_reverts(m, chain):
    t, pool, state, mk = world(m, chain)
    q, seen = 10 ** 20, set()
    for coll, debt in ((t[0], t[1]), (t[1], t[0]), (t[0], t[0]), (t[1], t[1])):
        for plan in m.plans(state, mk, pool, coll, debt, 0):
            data = m.build(state, pool, plan, coll, debt, USER, q, 2 ** 200, m.DRY_ADDR)
            got, why = m.ask_profit(data, m.DRY_ADDR)
            assert why == ("sim_negative", "NoProfit"), (plan, why)
            assert q * 7 // 100 < got <= q * 8 // 100, (plan["how"], got / q)          # おまけ 8% − 手数料
            seen.add(plan["how"])
            # 本番と同じ最低利益では通り、1 だけ多いと取り消す
            ok = m.build(state, pool, plan, coll, debt, USER, q, got, m.DRY_ADDR)
            chain.rpc("eth_call", [{"from": m.DRY_OWNER, "to": m.DRY_ADDR, "data": "0x" + ok.hex(), "gas": hex(8_000_000)}, "latest", m.override(m.DRY_ADDR)])
            with pytest.raises(m.RpcError):
                chain.rpc("eth_call", [{"from": m.DRY_OWNER, "to": m.DRY_ADDR, "gas": hex(8_000_000), "data": "0x" + m.build(state, pool, plan, coll, debt, USER, q, got + 1, m.DRY_ADDR).hex()},
                                       "latest", m.override(m.DRY_ADDR)])
            with pytest.raises(m.RpcError):          # owner 以外は動かせない
                chain.rpc("eth_call", [{"from": USER, "to": m.DRY_ADDR, "data": "0x" + ok.hex()}, "latest", m.override(m.DRY_ADDR)])
    assert seen == {"swap", "flash", "morpho", "simple"}


def test_simulate_caps_by_pool_depth_and_no_bonus_is_negative(m, chain):
    t, pool, state, mk = world(m, chain)
    key = next(iter(state["pools"]))
    m.MORPHO, mk["reserves"][t[1]]["flash"] = "", 0
    for b in state["pools"][key]["bal"].values():
        b[t[1]] = 10 ** 18                          # 売り場が浅い（先に受け取れるのは 1 枚の 9 割まで）
    px, whys = {t[0]: 1.0, t[1]: 1.0}, []
    best = m.simulate(state, mk, pool, USER, (t[0], 10 ** 22), (t[1], 10 ** 21), px, 0, time.time() + 60, whys, m.DRY_ADDR)
    assert best["amount"] == 9 * 10 ** 17 and best["usd"] > 0.06
    t, pool, state, mk = world(m, chain, bonus=10000)          # おまけ 0 → 手数料で赤字
    whys = []
    best = m.simulate(state, mk, pool, USER, (t[0], 10 ** 22), (t[1], 10 ** 21), px | {x: 1.0 for x in t}, 0, time.time() + 60, whys, m.DRY_ADDR)
    assert best is None or best["profit"] == 0


def test_error_unwrapping(m):
    inner = m.E_STEP + encode(["uint256", "bytes"], [2, m.sel("Error(string)") + encode(["string"], ["45"])])
    e = m.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + (m.E_STEP + encode(["uint256", "bytes"], [0, inner])).hex()})
    assert m.why_of(e) == ("sim_revert_protocol", "step1.2:45", None)
    assert decode(["uint256"], encode(["uint256"], [1]))[0] == 1
