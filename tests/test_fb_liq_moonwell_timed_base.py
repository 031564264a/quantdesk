"""bots/fb_liq_moonwell_timed_base/live/Contract.sol：更新が来るまで何もせず安く終わり、来たら 1 人ずつ清算する契約（12-29 オーナー許可）。

清算・換金の部分は審査済みの fb_liq_moonwell_early_base の写し（同じ文であることは tests/test_moon_timed_1229.py が確かめる）。ここは足した入口だけを、手元の anvil で試す。
"""
import importlib.util
import socket
import subprocess
import time
from pathlib import Path

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
s_ = importlib.util.spec_from_file_location("moon_early_env", ROOT / "tests" / "test_fb_liq_moonwell_early_base.py")
E = importlib.util.module_from_spec(s_)
s_.loader.exec_module(E)
u, A, need_evm = E.u, E.A, E.need_evm
EXTRA = """
pragma solidity 0.8.24;
contract Round { uint public latestRound = 100; function set(uint n) external { latestRound = n; } }
contract Debt {
    address public underlying; mapping(address=>uint) public borrowBalanceStored;
    constructor(address un) { underlying = un; }
    function owe(address a, uint n) external { borrowBalanceStored[a] = n; }
}
"""
AFTER, WAY = 100, 2 * 10 ** 16
BOB, EVE = A(0xB0B), A(0xE5E)
T_LIQ, T_FAIL = ("0x" + u.kec(x).hex() for x in (b"Liquidated(address,address,address,uint256)", b"Failed(address,bytes4)"))


class Env(E.Env):
    def __init__(self, url):
        import solcx
        from live.ai_live import compile_src
        super().__init__(url)
        x = {k.split(":")[-1]: v["bin"] for k, v in solcx.compile_source(EXTRA, output_values=["bin"], solc_version="0.8.24").items()}
        self.feed, self.owes = self.deploy(x["Round"]), self.deploy(x["Debt"] + encode(["address"], [self.debt]).hex())
        self.tx(self.comp, "list(address)", ["address"], [self.owes])
        self.code, _ = compile_src((ROOT / "bots/fb_liq_moonwell_timed_base/live/Contract.sol").read_text(encoding="utf-8"), "MoonTimedLiquidator")

    def fresh(self):
        self.t = self.deploy(self.code + encode(["address"] * 5, [self.me, self.morpho, A(0xAA), self.weth, self.comp]).hex())
        self.tx(self.gate, "set(uint256,uint256)", ["uint256", "uint256"], [0, 102])
        self.tx(self.feed, "set(uint256)", ["uint256"], [AFTER + 1])
        for b in (BOB, EVE):
            self.tx(self.owes, "owe(address,uint256)", ["address", "uint256"], [b, 1000])

    def job(self, who=BOB, need=WAY, floor=1000, gas=700_000, coll=None, route=None):
        return (0, self.owes, coll or self.m_coll, who, 10 ** 18, [(self.p_cd, 0, self.debt)] if route is None else route, need, floor, gas)

    def go(self, *jobs, frm=None, gas=3_000_000, after=AFTER, ok=True):
        """本当に送る。→ (取れた人, 失敗した人, ガス)"""
        r = self.wait(_send(self, "0x" + (u.S_AFTER + encode(["address", "uint256", u.JOBS], [self.feed, after, list(jobs)])).hex(), frm, gas))
        assert (r["status"] == "0x1") == ok
        who = lambda t: ["0x" + x["topics"][1][-40:] for x in r["logs"] if x["topics"][0] == t]  # noqa: E731
        return who(T_LIQ), who(T_FAIL), int(r["gasUsed"], 16)


def _send(e, data, frm=None, gas=3_000_000):
    return E._rpc(e.url, "eth_sendTransaction", [{"from": frm or e.me, "to": e.t, "data": data, "gas": hex(gas)}])


@pytest.fixture(scope="module")
def anvil():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([E.ANVIL, "--port", str(port), "--silent"])
    try:
        for _ in range(100):
            try:
                E._rpc(f"http://127.0.0.1:{port}", "eth_chainId", [])
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.1)
        yield Env(f"http://127.0.0.1:{port}")
    finally:
        p.terminate()


@pytest.fixture
def env(anvil):
    anvil.fresh()
    return anvil


@need_evm
def test_does_nothing_before_the_update_then_takes_everyone_once(env):
    env.tx(env.feed, "set(uint256)", ["uint256"], [AFTER])
    before = env.bal(env.debt, env.me)
    out = env.go(env.job(), env.job(EVE))
    assert out[:2] == ([], []) and out[2] < 60_000 and env.bal(env.debt, env.me) == before      # 更新の前：安く終わる
    env.tx(env.feed, "set(uint256)", ["uint256"], [AFTER + 1])
    assert env.go(env.job(), env.job(EVE))[0] == [BOB, EVE] and env.bal(env.debt, env.me) - before == 2 * WAY
    out = env.go(env.job(), env.job(EVE))
    assert out[:2] == ([], []) and out[2] < 70_000 and env.bal(env.debt, env.me) - before == 2 * WAY      # 2 本目：同じ人を 2 度試さない
    assert [env.bal(x, env.t) for x in (env.debt, env.coll, env.m_coll)] == [0, 0, 0]
    env.tx(env.feed, "set(uint256)", ["uint256"], [AFTER + 2])
    assert env.go(env.job(), after=AFTER + 1)[0] == [BOB]                    # 次の場面では、また試せる


@need_evm
def test_one_failure_costs_only_that_one_and_is_not_repeated(env):
    bad = env.job(need=WAY + 1)
    before = env.bal(env.debt, env.me)
    assert env.go(bad, env.job(EVE))[:2] == ([EVE], [BOB]) and env.bal(env.debt, env.me) - before == WAY
    assert env.go(bad)[2] < 70_000 and env.go(bad)[:2] == ([], [])
    assert [env.bal(x, env.t) for x in (env.debt, env.coll, env.m_coll)] == [0, 0, 0]


@need_evm
def test_running_out_of_gas_hurts_only_that_one(env):
    assert env.go(env.job(gas=150_000), env.job(EVE))[:2] == ([EVE], [BOB])
    env.fresh()
    out = env.go(env.job(), env.job(EVE), gas=1_100_000)                     # 2 人分の余裕が無い：1 人で止まり、2 人目に試した印を残さない
    assert out[:2] == ([BOB], []) and env.go(env.job(), env.job(EVE))[0] == [EVE]


@need_evm
def test_someone_already_liquidated_is_skipped_without_a_mark(env):
    env.tx(env.owes, "owe(address,uint256)", ["address", "uint256"], [BOB, 999])
    out = env.go(env.job())
    assert out[:2] == ([], []) and out[2] < 70_000
    env.tx(env.owes, "owe(address,uint256)", ["address", "uint256"], [BOB, 1000])
    assert env.go(env.job())[0] == [BOB]


@need_evm
def test_only_the_owner_and_only_real_markets(env):
    env.go(env.job(), frm=env.other, ok=False)
    one = "0x" + (u.sel("liquidateOne(" + u.JOBS[:-2] + ")") + encode([u.JOBS[:-2]], [env.job()])).hex()
    assert env.wait(_send(env, one, env.other))["status"] == "0x0"
    assert env.wait(_send(env, one))["status"] == "0x1"                      # owner は 1 人分だけを直に呼べる
    assert env.go(env.job(coll=env.m_bad), env.job(EVE, route=[(env.p_cd, 0, env.coll)]))[:2] == ([], [BOB, EVE])      # 載っていない市場・終わりが借入の資産でない道


@need_evm
def test_entrance_cannot_call_back(env):
    env.tx(env.gate, "set(uint256,uint256)", ["uint256", "uint256"], [4, 102])      # 清算の間に、rescue と受け口を呼び返してくる入口
    assert env.go(env.job())[0] == [BOB]
    with pytest.raises(u.RpcError):
        env.view(env.morpho, "poke(address)", ["address"], [env.t])


@need_evm
def test_return_value_is_the_number_of_people(env):
    d = "0x" + (u.S_AFTER + encode(["address", "uint256", u.JOBS], [env.feed, AFTER, [env.job(), env.job(EVE)]])).hex()
    r = E._rpc(env.url, "eth_call", [{"from": env.me, "to": env.t, "data": d, "gas": hex(3_000_000)}, "latest"])
    assert decode(["uint256"], bytes.fromhex(r[2:])) == (2,)
