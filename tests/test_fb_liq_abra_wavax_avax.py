"""bots/fb_liq_abra_wavax_avax のテスト。前半はネットワークなし。後半は anvil の本物の番地に偽の箱・Cauldron・組を置き、試算と本当の取引を比べる。"""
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

UNIT = "fb_liq_abra_wavax_avax"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18
USER = "0x" + "ab" * 20
MIM, PAIR = "0x130966628846bfd36ff31a822705796e8cb8c18d", "0x781655d802670bba3c89aebaaea59d3182fd755d"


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


# ---------- ネットワークなし ----------

def test_gate():
    from agents_ds.builder import check_code
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert u.INTERVAL_SEC >= 30 and u.NAME == UNIT and u.RELAY == "http://127.0.0.1:8545/paper/avalanche" and "8545/live" not in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    assert "name: " + UNIT in man and "0xb4dfe729ae66fdb0c1d70ad70c9052b5184bfa294a7dc61295a97f27c02a4c44" in man
    assert len(u.SEEDS) == len(set(u.SEEDS)) > 50 and all(len(x) == 42 and x == x.lower() for x in u.SEEDS)


def test_live_contract_passes_the_static_check():
    import live.ai_live as al
    src = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    assert al.static_check(src, "liquidate") == []
    assert u.WAVAX in al.CASH["avalanche"]                    # 利益の通貨は換金できるお金
    y = (UNITDIR / "live" / "live.yaml").read_text(encoding="utf-8")
    assert "guarantor: atomic_revert" in y and "entry: liquidate" in y and "contract: AbraWavaxLiquidator" in y


def test_break_rate_is_the_cauldron_formula():
    m = (0, 300 * E18, 200 * E18, (110 * E18, 100 * E18))     # 持分 1 ＝ 借金 1.5、箱の持分 1 ＝ 1.1 WAVAX
    line = u.break_rate(1000 * E18, 2 * E18, m)                # 借金 1,500・担保 2.2 WAVAX・線 75% → 1 ドル＝0.0011 WAVAX で割れる
    assert line == pytest.approx(2.2 * 0.75 / 1500 * E18, rel=1e-12)
    assert u.break_rate(0, 1, m) == 1 << 255


def test_min_profit():
    assert u.min_profit_for(1000, 10) == 500 and u.min_profit_for(1000, 500) == 750 and u.min_profit_for(1000, 900) == 1000


def fake(monkeypatch, rate, profit=E18, logs=()):
    monkeypatch.setattr(u, "SEEDS", (USER,))
    monkeypatch.setattr(u, "market", lambda: (rate[0], 1000 * E18, 1000 * E18, (E18, E18)))
    monkeypatch.setattr(u, "multicall", lambda c, gas=None: [(1000 * E18 if d[:4] == u.S_PART else E18).to_bytes(32, "big") for _, d in c])
    head = [100_000]

    def rpc(m, p, timeout=0):
        if m == "eth_blockNumber":
            head[0] += 10
            return hex(head[0])
        if m == "eth_call" and isinstance(profit, Exception):
            raise profit
        return {"eth_call": hex(profit) if isinstance(profit, int) else None, "eth_estimateGas": hex(400_000), "eth_gasPrice": hex(10 ** 7), "eth_getLogs": list(logs)}[m]
    monkeypatch.setattr(u, "rpc", rpc)
    return head


def test_step_finds_it_once_and_asks_to_send(monkeypatch):
    rate = [int(0.0007 * E18)]
    fake(monkeypatch, rate)                                   # 担保 1 WAVAX・借金 1,000：1 ドル＝0.00075 WAVAX で割れる
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["insolvent"] == 0 and r["opportunities"] == 0 and "intents" not in r
    rate[0] = int(0.001 * E18)                               # 1 WAVAX ＝ 1,000 ドル
    r = u.step(st)
    assert r["positive"] == 1 and r["insolvent"] == 1 and r["est_net_usd"] == pytest.approx(1000 - 0.004)
    it, = r["intents"]
    assert it["chain"] == "avalanche" and it["data"] == "0x" + u.liq_data(USER, E18 // 2).hex()
    r = u.step(st)
    assert r["positive"] == 0 and len(r["intents"]) == 1       # 続いている間は数え直さない。依頼は出し続ける
    json.dumps([st, r])


def test_step_reverts_are_not_counted(monkeypatch):
    fake(monkeypatch, [int(0.0009 * E18)], u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + (bytes.fromhex("08c379a0") + encode(["string"], ["Cauldron: all are solvent"])).hex()}))
    r = u.step({})
    assert r["positive"] == 0 and "intents" not in r and r["fail_kind"] == {"sim_revert_protocol": 1} and r["errors"] == 0
    fake(monkeypatch, [int(0.001 * E18)], 10 ** 12)          # 0.001 ドル：ガス代に負ける
    r = u.step({})
    assert r["positive"] == 0 and "intents" not in r


def test_other_peoples_liquidations(monkeypatch):
    pad = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731
    new = "0x" + "cd" * 20
    own = "0x" + "ef" * 20                                     # 自分で返して担保を引き出した人は、清算に数えない
    logs = [{"topics": [u.T_REMOVE, pad(USER), pad(PAIR)], "blockNumber": hex(100_500), "transactionHash": "0x1"},
            {"topics": [u.T_REPAY, pad(PAIR), pad(USER)], "blockNumber": hex(100_500), "transactionHash": "0x1"},
            {"topics": [u.T_REPAY, pad(MIM), pad(USER)], "blockNumber": hex(100_500), "transactionHash": "0x3"},
            {"topics": [u.T_REPAY, pad(own), pad(own)], "blockNumber": hex(100_500), "transactionHash": "0x4"},
            {"topics": [u.T_REMOVE, pad(own), pad(own)], "blockNumber": hex(100_500), "transactionHash": "0x4"},
            {"topics": [u.T_BORROW, pad(new), pad(new)], "blockNumber": hex(100_500), "transactionHash": "0x2"}]
    head = fake(monkeypatch, [int(0.0007 * E18)], logs=logs)
    st = {"first_block": 100_000}
    head[0] = 101_000
    r = u.step(st)
    assert r["race_cum"] == {"won_race": 0, "lost_race": 1, "unknown": 0} and new in st["users"]
    assert len(r["last_takes"]) == 1
    st = {"first_block": 100_000, "episodes": {USER: {"block": 100_400, "net_usd": 1}}}
    assert u.step(st)["race_cum"]["won_race"] == 1


def test_empty_collateral_is_not_watched_and_new_seeds_join(monkeypatch):
    """担保がほぼ 0 の焦げ付きは見ない（ずっと割れに見えて、毎回 4 本の枠を使い切る）。SEEDS に足した人は、動いている状態にも入る。"""
    monkeypatch.setattr(u, "SEEDS", (USER, MIM))
    monkeypatch.setattr(u, "multicall", lambda c, gas=None: [(1000 * E18 if d[:4] == u.S_PART else (E18 if d[-20:].hex() == USER[2:] else u.MIN_COLL)).to_bytes(32, "big") for _, d in c])
    st = {"users": [PAIR]}
    u.refresh(st)
    assert list(st["pos"]) == [USER] and set(st["users"]) == {USER, MIM, PAIR}


def test_step_when_rpc_is_down(monkeypatch):
    def boom(*a, **k):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and r["est_net_usd"] == 0
    json.dumps(r)


# ---------- anvil ----------

MOCKS = """// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
interface IC { function onFlashLoan(address, address, uint256, uint256, bytes calldata) external; }
contract Tok {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    function set(address a, uint256 v) external { balanceOf[a] = v; }
    function approve(address s, uint256 v) external returns (bool) { allowance[msg.sender][s] = v; return true; }
    function transfer(address t, uint256 v) external returns (bool) { balanceOf[msg.sender] -= v; balanceOf[t] += v; return true; }
    function transferFrom(address f, address t, uint256 v) external returns (bool) { allowance[f][msg.sender] -= v; balanceOf[f] -= v; balanceOf[t] += v; return true; }
}
contract Box {
    struct T { uint256 elastic; uint256 base; }
    mapping(address => mapping(address => uint256)) public balanceOf;
    mapping(address => T) public totals;
    mapping(address => mapping(address => bool)) public masterContractApproved;
    address master; address cauldron;
    function init(address m, address c) external { (master, cauldron) = (m, c); }
    function put(address t, address who, uint256 share, uint256 e, uint256 b) external { balanceOf[t][who] = share; totals[t] = T(e, b); }
    function toShare(address t, uint256 a, bool up) public view returns (uint256 s) { T memory x = totals[t]; s = a * x.base / x.elastic; if (up && s * x.elastic / x.base < a) s++; }
    function toAmount(address t, uint256 s, bool up) public view returns (uint256 a) { T memory x = totals[t]; a = s * x.elastic / x.base; if (up && a * x.base / x.elastic < s) a++; }
    function setMasterContractApproval(address who, address m, bool ok, uint8, bytes32, bytes32) external { require(who == msg.sender); masterContractApproved[m][who] = ok; }
    function transfer(address t, address f, address to, uint256 s) external {
        require(f == msg.sender || (msg.sender == cauldron && (f == cauldron || masterContractApproved[master][f])), "BentoBox: Transfer not approved");
        balanceOf[t][f] -= s; balanceOf[t][to] += s;
    }
    function flashLoan(address who, address to, address t, uint256 a, bytes calldata d) external {
        uint256 fee = a * 50 / 100000; Tok(t).transfer(to, a);
        IC(who).onFlashLoan(msg.sender, t, a, fee, d);
        totals[t].elastic += fee; require(Tok(t).balanceOf(address(this)) >= totals[t].elastic, "BentoBox: Wrong amount");
    }
    function deposit(address t, address f, address to, uint256, uint256 s) external returns (uint256 a, uint256) {
        require(f == msg.sender); a = toAmount(t, s, true); Tok(t).transferFrom(f, address(this), a);
        balanceOf[t][to] += s; totals[t].elastic += a; totals[t].base += s; return (a, s);
    }
    function withdraw(address t, address f, address to, uint256, uint256 s) external returns (uint256 a, uint256) {
        require(f == msg.sender); a = toAmount(t, s, false); balanceOf[t][f] -= s; totals[t].elastic -= a; totals[t].base -= s; Tok(t).transfer(to, a); return (a, s);
    }
}
contract Cau {
    Box box; address w; address mim; uint256 public rate; uint128 e; uint128 b; uint256 fee;
    mapping(address => uint256) public userBorrowPart; mapping(address => uint256) public userCollateralShare;
    function init(address x, address w_, address m, uint256 r, uint256 fee_) external { (box, w, mim, rate, fee) = (Box(x), w_, m, r, fee_); }
    function user(address a, uint256 p, uint256 c, uint128 e_, uint128 b_) external { userBorrowPart[a] = p; userCollateralShare[a] = c; (e, b) = (e_, b_); }
    function accrue() external { e += e / 1000; }
    function totalBorrow() external view returns (uint128, uint128) { return (e, b); }
    function liquidate(address[] calldata us, uint256[] calldata ps, address to, address) external {
        address a = us[0];
        require(box.toAmount(w, userCollateralShare[a] * 75 / 100, false) < userBorrowPart[a] * e * rate / b / 1e18, "Cauldron: all are solvent");
        uint256 p = ps[0] > userBorrowPart[a] ? userBorrowPart[a] : ps[0];
        uint256 amt = p * e / b;
        uint256 c = box.toShare(w, amt * 1125 / 1000 * rate / 1e18, false);
        userBorrowPart[a] -= p; userCollateralShare[a] -= c;
        box.transfer(w, address(this), to, c);
        amt += (amt * 112500 / 100000 - amt) * fee / 100;
        box.transfer(mim, msg.sender, address(this), box.toShare(mim, amt, true));
    }
}
contract Pair {
    Tok t0; Tok t1; uint112 r0; uint112 r1;
    function init(address a, address b) external { (t0, t1) = (Tok(a), Tok(b)); (r0, r1) = (uint112(t0.balanceOf(address(this))), uint112(t1.balanceOf(address(this)))); }
    function getReserves() external view returns (uint112, uint112, uint32) { return (r0, r1, 0); }
    function swap(uint256 o0, uint256 o1, address to, bytes calldata d) external {
        require(o1 == 0 && d.length == 0); t0.transfer(to, o0);
        uint256 b0 = t0.balanceOf(address(this)); uint256 b1 = t1.balanceOf(address(this));
        require((b1 * 1000 - (b1 - r1) * 3) * b0 >= uint256(r0) * r1 * 1000, "UniswapV2: K");
    }
}
"""


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, encoding="utf-8", check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(json.dumps(j["error"]))
    return j["result"]


class Env:
    def __init__(self, url, mocks):
        self.url, self.master = url, "0xc568a699c5b43a0f1ae40d3254ee641cb86559f4"
        self.admin, self.other = _rpc(url, "eth_accounts", [])[:2]
        m, c = solc_json(mocks), solc_json(UNITDIR / "live" / "Contract.sol")
        for name, at in (("Tok", (u.WAVAX, MIM)), ("Box", (u.BOX,)), ("Cau", (u.CAULDRON,)), ("Pair", (PAIR,))):
            for a in at:
                _rpc(url, "anvil_setCode", [a, "0x" + m[name]["bin-runtime"]])
        self.bot = self.send(None, bytes.fromhex(c["AbraWavaxLiquidator"]["bin"]) + encode(["address"], [self.admin]))["contractAddress"].lower()

    def send(self, to, data, frm=None):
        tx = {"from": frm or self.admin, "data": "0x" + data.hex(), "gas": hex(5_000_000)}
        h = _rpc(self.url, "eth_sendTransaction", [{**tx, **({"to": to} if to else {})}])
        for _ in range(200):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.03)
        raise TimeoutError

    def tx(self, to, sig, *args):
        assert self.send(to, u.sel(sig) + encode(sig[sig.index("(") + 1:-1].split(","), args))["status"] == "0x1"

    def read(self, to, sig, *args):
        ty = sig[sig.index("(") + 1:-1]
        return int(_rpc(self.url, "eth_call", [{"to": to, "data": "0x" + (u.sel(sig) + encode(ty.split(","), args)).hex()}, "latest"]), 16)

    def market(self, rate, fee=10, pool_mim=300_000):
        """借り手：担保 10 WAVAX（箱の持分 9）、借金 約 10,000 MIM。MIM は 1 枚 約 0.016 ドル。"""
        self.tx(u.BOX, "init(address,address)", self.master, u.CAULDRON)
        self.tx(u.BOX, "put(address,address,uint256,uint256,uint256)", u.WAVAX, u.CAULDRON, 90 * E18, 100 * E18, 90 * E18)
        self.tx(u.BOX, "put(address,address,uint256,uint256,uint256)", MIM, u.CAULDRON, 0, 114_227 * E18 + 7, 114_000 * E18)
        self.tx(u.WAVAX, "set(address,uint256)", u.BOX, 100 * E18)
        self.tx(u.WAVAX, "set(address,uint256)", PAIR, 3 * E18)
        self.tx(MIM, "set(address,uint256)", PAIR, pool_mim * E18)
        self.tx(PAIR, "init(address,address)", MIM, u.WAVAX)
        self.tx(u.CAULDRON, "init(address,address,address,uint256,uint256)", u.BOX, u.WAVAX, MIM, rate, fee)
        self.tx(u.CAULDRON, "user(address,uint256,uint256,uint128,uint128)", USER, 9_700 * E18 + 3, 9 * E18, 300_007 * E18, 291_000 * E18 + 11)

    def liq(self, min_profit, frm=None):
        return self.send(self.bot, u.liq_data(USER, min_profit), frm)["status"]


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    src = tmp_path_factory.mktemp("abra") / "Mocks.sol"
    src.write_text(MOCKS, encoding="utf-8")
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"])
    try:
        for _ in range(100):
            try:
                _rpc(f"http://127.0.0.1:{port}", "eth_chainId", [])
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.1)
        yield Env(f"http://127.0.0.1:{port}", src)
    finally:
        p.terminate()


@need_evm
def test_embedded_runtime_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["AbraWavaxLiquidator"]["bin-runtime"]
    cut = lambda h: h[:h.rindex("a2646970667358221220")]  # noqa: E731  末尾のメタデータ（ソースの場所で変わる）を除く
    assert cut(u.RUNTIME[2:]) == cut(now)


@need_evm
def test_sim_equals_real_tx(env, monkeypatch):
    """未デプロイの契約の試算と、デプロイした契約の本当の取引で owner に入る額が 1 wei も違わない。契約にも箱にも何も残らない。"""
    monkeypatch.setattr(u, "RELAY", env.url)
    env.market(int(0.00086 * E18))
    want = int(u.rpc("eth_call", [{"from": u.DRY_OWNER, "to": u.DRY_ADDR, "data": "0x" + u.liq_data(USER).hex()}, "latest", u.dry_override()]), 16)
    assert 9.4 * E18 < want < 9.7 * E18                       # 担保 約 9.68 WAVAX から、MIM の代金 約 0.11 WAVAX を引いた額
    assert env.liq(want + 1) == "0x0" and env.liq(1, env.other) == "0x0"      # 下限に 1 wei でも届かない・owner 以外は取り消し
    assert env.read(u.WAVAX, "balanceOf(address)", env.admin) == 0
    assert env.liq(want) == "0x1"
    assert env.read(u.WAVAX, "balanceOf(address)", env.admin) == want
    assert [env.read(t, "balanceOf(address)", env.bot) for t in (u.WAVAX, MIM)] == [0, 0]
    assert [env.read(u.BOX, "balanceOf(address,address)", t, env.bot) for t in (u.WAVAX, MIM)] == [0, 0]
    assert env.read(MIM, "allowance(address,address)", env.bot, u.BOX) == 0
    assert env.liq(1) == "0x0"                                # もう借金が無い


@need_evm
def test_reverts(env, monkeypatch):
    monkeypatch.setattr(u, "RELAY", env.url)

    def why():
        with pytest.raises(u.RpcError) as e:
            u.rpc("eth_call", [{"from": u.DRY_OWNER, "to": u.DRY_ADDR, "data": "0x" + u.liq_data(USER).hex()}, "latest", u.dry_override()])
        return u.classify_revert(e.value)
    env.market(int(0.0007 * E18))
    assert why()[0] == "sim_revert_protocol" and "solvent" in why()[1]              # まだ割れていない
    env.market(int(0.00086 * E18), pool_mim=9_000)
    assert why() == ("no_route", "PoolTooSmall")
    env.market(int(0.00086 * E18), fee=0)                     # 契約の見積もりより MIM が要らない（＝残る）ときは取り消す
    assert why() == ("sim_revert_route", "Leftover")
    d = u.sel("onFlashLoan(address,address,uint256,uint256,bytes)") + encode(["address", "address", "uint256", "uint256", "bytes"], [env.bot, u.WAVAX, 0, 1, b""])
    assert env.send(env.bot, d)["status"] == "0x0"              # 箱以外からの呼び戻しは受けない
