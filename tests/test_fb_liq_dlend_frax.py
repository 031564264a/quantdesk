"""bots/fb_liq_dlend_frax のテスト（ネットワークなし）。契約そのものは contracts/test/DlendLiquidator.t.sol を forge で動かす。"""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / "fb_liq_dlend_frax"
FORGE, SOLC = shutil.which("forge"), shutil.which("solc")
A, B = "0x" + "a1" * 20, "0x" + "b2" * 20
WETHLIKE = 10 ** 18


@pytest.fixture
def u():
    spec = importlib.util.spec_from_file_location("fb_liq_dlend_frax_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.SEED_USERS, m.SEED_BLOCK, m.FIRST_BLOCK = (A,), 100, 101       # 古い側は、それを見るテストだけで動かす
    return m


class Chain:
    """にせの Fraxtal。acct：番地 → (担保, 借金, 健全度)、held：担保の番地 → 残高、profit：返済額 → 利益 か 取り消しの data。"""

    def __init__(self, u):
        self.u, self.head, self.logs, self.acct, self.held = u, 1000, [], {A: (150, 100, 1.05)}, {u.SFRXUSD: 10 ** 20}
        self.profit, self.sims, self.down, self.rate = (lambda c, amt: amt * 4 // 100), [], None, 1.024

    def one(self, to, data):
        u = self.u
        s, arg = data[:4].hex(), "0x" + data[16:36].hex()
        if to == u.POOL and s == "bf92857c":
            c, d, h = self.acct[arg]
            return encode(["uint256"] * 6, [int(c * 1e8), int(d * 1e8), 0, 8500, 8000, int(h * 1e18)])
        if to == u.POOL and s == "35ea6a75":
            w = [0] * 15
            w[4], w[8], w[10] = int(self.rate * 1e27), int(arg, 16) ^ 1, int(arg, 16) ^ 2
            return encode(["uint256"] * 15, w)
        if to == u.ORACLE:
            return encode(["uint256"], [33 * 10 ** 6])
        if s == "18160ddd":
            return encode(["uint256"], [500 * 10 ** 6])
        if s == "70a08231":
            if to == "0x" + hex(int(u.DUSD, 16) ^ 2)[2:].rjust(40, "0"):
                return encode(["uint256"], [int(self.acct[arg][1] * 1e6)])
            return encode(["uint256"], [next((v for c, v in self.held.items() if int(c, 16) ^ 1 == int(to, 16)), 0)])
        raise AssertionError((to, s))

    def rpc(self, method, params, timeout=20):
        u = self.u
        if self.down == method:
            raise u.RpcError({"code": -32000, "message": "no capacity"})
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(10 ** 6)
        if method == "eth_getLogs":
            f = params[0]
            return [x for x in self.logs if int(f["fromBlock"], 16) <= int(x["blockNumber"], 16) <= int(f["toBlock"], 16)]
        assert method == "eth_call"
        tx = params[0]
        if tx["to"] == u.MULTICALL3:
            calls = decode(["(address,bool,bytes)[]"], bytes.fromhex(tx["data"][10:]))[0]
            return "0x" + encode(["(bool,bytes)[]"], [[(True, self.one(t.lower(), d)) for t, _, d in calls]]).hex()
        assert tx["to"] == u.DRY_ADDR and tx["data"].startswith(u.SEL_LIQ) and params[2][u.DRY_ADDR]["code"] == u.RUNTIME
        c, who, amt, route, ex, _m = decode(["address", "address", "uint256", u.HOPS, u.HOPS, "uint256"], bytes.fromhex(tx["data"][10:]))
        assert route[-1][4] == u.DUSD and ex[-1][4] == u.USDC
        self.sims.append((c, who, amt))
        p = self.profit(c, amt)
        if isinstance(p, str):
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": p})
        return hex(p)


@pytest.fixture
def ch(u, monkeypatch):
    c = Chain(u)
    monkeypatch.setattr(u, "rpc", c.rpc)
    return c


def topic(a):
    return "0x" + a[2:].rjust(64, "0")


def test_healthy_borrower_gives_due_day_and_no_opportunity(u, ch):
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["opportunities"] == 0 and r["fail_kind"] == {"no_opportunity": 1} and not ch.sims
    assert r["due"][0]["user"] == A and r["due"][0]["days"] == pytest.approx(17.39, abs=0.02)      # ln(1.05)/1.024*365
    json.dumps(st), json.dumps(r)


def test_broken_borrower_is_counted_once_and_best_size_is_used(u, ch):
    ch.acct[A] = (150, 100, 0.99)
    best = 50 * 10 ** 6
    ch.profit = lambda c, amt: 2_000_000 - abs(amt - best) // 100
    st = {}
    r = u.step(st)
    assert (r["positive"], r["sim_positive_step"], r["opportunities"]) == (1, 1, 1)
    assert r["candidates"][0]["repay"] == 50 and r["est_net_usd"] == pytest.approx(2 - r["gas_usd"], abs=1e-3)
    r = u.step(st)
    assert (r["positive"], r["est_net_usd"], r["sim_positive_now"]) == (0, 0.0, 1)       # 同じ機会は 1 回だけ
    ch.acct[A] = (150, 100, 1.2)
    u.step(st)
    ch.acct[A] = (150, 100, 0.98)
    assert u.step(st)["positive"] == 1                                                  # いちど健全に戻れば別の機会


def test_no_positive_when_gas_is_larger_or_sale_fails(u, ch):
    ch.acct[A] = (150, 100, 0.9)
    ch.profit = lambda c, amt: 1000
    r = u.step({})
    assert r["positive"] == 0 and r["fail_kind"]["sim_negative"] == 1
    ch.profit = lambda c, amt: u.sel("SwapShort(uint256,uint256)") + "00" * 64
    r = u.step({})
    assert r["positive"] == 0 and r["errors"] == 0 and r["fail_kind"]["sim_revert_swap"] == len(u.SIZES) * len(u.PATHS)


def test_pool_refusal_stops_trying_sizes(u, ch):
    ch.acct[A] = (150, 100, 0.99)
    ch.profit = lambda c, amt: "0x08c379a0" + encode(["string"], ["45"]).hex()
    r = u.step({})
    assert len(ch.sims) == 1 and r["fail_kind"]["sim_revert_protocol"] == 1 and "pool_45" in r["error_detail"][0]


def test_unsellable_and_dust(u, ch):
    ch.acct[A], ch.held = (150, 100, 0.9), {}
    assert u.step({})["fail_kind"]["not_sellable"] == 1
    ch.acct[A] = (0.1, 0.1, 0.9)
    r = u.step({})
    assert r["opportunities"] == 0 and r["broken_now"] == 0


def test_new_borrower_and_races_from_logs(u, ch):
    ch.acct[B] = (10, 5, 0.9)
    ch.logs = [{"blockNumber": hex(500), "topics": [u.T_BORROW, topic(u.DUSD), topic(B), topic("0x0")], "data": "0x"}]
    st = {}
    r = u.step(st)
    assert r["borrowers"] == 2 and r["positive"] == 1 and st["fwd"] == 999
    take = encode(["uint256", "uint256", "address", "bool"], [3 * 10 ** 6, 10 ** 18, A, False]).hex()
    ch.head = 1100
    ch.logs = [{"blockNumber": hex(1050), "transactionHash": "0x1", "topics": [u.T_LIQ, topic(u.SFRXUSD), topic(u.DUSD), topic(B)], "data": "0x" + take},
               {"blockNumber": hex(1051), "transactionHash": "0x2", "topics": [u.T_LIQ, topic(u.SFRXUSD), topic(u.DUSD), topic(A)], "data": "0x" + take}]
    r = u.step(st)
    assert r["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 1}
    assert r["last_takes"][0]["by"] == A and r["last_takes"][0]["repay"] == 3.0


def test_taken_in_the_very_first_block_is_a_loss_not_unknown(u, ch):
    ch.acct[A] = (150, 100, 1.0002)
    st = {}
    u.step(st)
    take = encode(["uint256", "uint256", "address", "bool"], [3 * 10 ** 6, 10 ** 18, B, False]).hex()
    ch.head, ch.acct[A] = 1100, (80, 50, 1.1)
    ch.logs = [{"blockNumber": hex(1050), "transactionHash": "0x2", "topics": [u.T_LIQ, topic(u.SFRXUSD), topic(u.DUSD), topic(A)], "data": "0x" + take}]
    r = u.step(st)
    assert r["race_cum"]["lost_race"] == 1 and r["last_takes"][0]["hf_before"] == 1.0002


def test_refused_logs_are_read_again_and_accounts_still_checked(u, ch):
    ch.down = "eth_getLogs"
    st = {}
    r = u.step(st)
    assert r["errors"] == 1 and r["fail_kind"]["rpc_denied"] == 1 and st["fwd"] == 101 and r["with_debt"] == 1
    ch.down = "eth_call"
    r = u.step(st)
    assert r["errors"] == 1 and r["positive"] == 0 and "last_error" in r


def test_ranges_are_read_twice_and_late_finds_count_once(u, ch):
    ch.acct[B] = (10, 5, 1.3)
    st = {}
    u.step(st)                                             # 1 回目：提供元が空を返した
    assert st["fwd"] == 999 and st["again"] == 101 and st["users"] == [A]
    ch.logs = [{"blockNumber": hex(500), "transactionHash": "0x1", "logIndex": "0x0", "topics": [u.T_BORROW, topic(u.DUSD), topic(B), topic("0x0")], "data": "0x"},
               {"blockNumber": hex(600), "transactionHash": "0x2", "logIndex": "0x1", "topics": [u.T_LIQ, topic(u.SFRXUSD), topic(u.DUSD), topic(B)],
                "data": "0x" + encode(["uint256", "uint256", "address", "bool"], [10 ** 6, 1, A, False]).hex()}]
    ch.head = 1900 + u.LOG_LAG                             # 遅れて同じ区間を読み直す
    r = u.step(st)
    assert st["users"] == [A, B] and r["scan"]["found_again"] == 2 and sum(r["race_cum"].values()) == 1 and st["again"] == 1001
    st["again"] = 101                                      # もう 1 度読んでも二重に数えない
    assert sum(u.step(st)["race_cum"].values()) == 1


def test_back_scan_finds_old_borrowers_and_ignores_old_liquidations(u, ch, monkeypatch):
    monkeypatch.setattr(u, "SEED_BLOCK", 80_000)
    monkeypatch.setattr(u, "FIRST_BLOCK", 45_000)
    ch.head, ch.acct[B] = 80_010, (10, 5, 1.3)
    ch.logs = [{"blockNumber": hex(47_000), "transactionHash": "0x1", "logIndex": "0x0", "topics": [u.T_BORROW, topic(u.DUSD), topic(B), topic("0x0")], "data": "0x"},
               {"blockNumber": hex(79_000), "transactionHash": "0x2", "logIndex": "0x1", "topics": [u.T_LIQ, topic(u.SFRXUSD), topic(u.DUSD), topic(A)],
                "data": "0x" + encode(["uint256", "uint256", "address", "bool"], [10 ** 6, 1, B, False]).hex()}]
    st = {}
    r = u.step(st)
    assert r["scan"]["back"] == 50_000 and st["users"] == [A] and sum(r["race_cum"].values()) == 0 and r["debt_usd_market"] == 500
    r = u.step(st)
    assert st["users"] == [A, B] and r["scan"]["back"] == 44_999 and r["errors"] == 0
    u.step(st)
    assert st["back"] == 44_999


def test_seeds_added_later_reach_a_running_unit(u, ch):
    st = {}
    u.step(st)
    u.SEED_USERS, ch.acct[B] = (A, B.upper().replace("0X", "0x")), (10, 5, 1.3)
    assert u.step(st)["borrowers"] == 2 and u.step(st)["borrowers"] == 2


def test_unread_account_is_an_error_not_healthy(u, ch, monkeypatch):
    real = u.multicall
    monkeypatch.setattr(u, "multicall", lambda calls: [None if d.startswith("0xbf92857c") else b for (_a, d), b in zip(calls, real(calls))])
    r = u.step({})
    assert r["errors"] == 1 and "account_unread" in r["last_error"]


def test_routes_are_connected(u):
    for c, hops in [*((c, h) for c, hs in u.ROUTES.items() for h in hs), *((u.DUSD, h) for h in u.EXITS)]:
        at = c
        for p, kind, i, j, out in hops:
            assert out != at and (i != j if kind in (0, 1) else p == u.P_MINT and (at, out) == ((u.FRXUSD, u.SFRXUSD) if kind == 2 else (u.SFRXUSD, u.FRXUSD)))
            at = out
        assert at == (u.USDC if c == u.DUSD else u.DUSD) and len(hops) <= (3 if c == u.DUSD else 4)


def test_best_of_the_four_paths_is_used(u, ch, monkeypatch):
    ch.acct[A] = (150, 100, 0.99)
    monkeypatch.setattr(u, "simulate", lambda c, who, amt, path=(0, 0): {(0, 0): 5, (0, 1): 9, (1, 0): 7, (1, 1): 8}[path] * 10 ** 5)
    r = u.step({})
    assert r["candidates"][0]["path"] == (0, 1) and r["candidates"][0]["profit_usdc"] == 0.9


def test_topics_and_no_forbidden_words(u):
    assert u.T_BORROW == "0xb3d084820fb1a9decffb176436bd02558d15fac9b0ddfed8c465bc7359d7dce0"
    assert u.T_LIQ == "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"
    for f in UNITDIR.rglob("*"):
        if f.suffix in (".py", ".sol", ".yaml"):
            s = f.read_text(encoding="utf-8").lower()
            assert not re.search(r"private_key|secret|mnemonic|8545/live", s) and "@@" not in s, f


def test_live_files_pass_the_gate_checks(u):
    sys.path.insert(0, str(ROOT))
    from live import ai_live
    sol, cfg = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8"), ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert ai_live.static_check(sol, cfg["entry"]) == [] and cfg["guarantor"] == "atomic_revert" and cfg["chains"] == [u.CHAIN]
    assert ai_live.selector_of(sol, cfg["entry"]) == u.SEL_LIQ
    assert [a.lower() for a in cfg["args_frax"]] == [u.POOL, u.DUSD]
    assert set(ai_live.CASH["frax"]) == {u.USDC, u.WFRAX} and ai_live.WRAPPED_NATIVE["frax"] == u.WFRAX and "frax" in ai_live.NATIVE_CG


def test_intent_is_the_simulated_call_with_a_floor(u, ch):
    ch.acct[A] = (150, 100, 0.99)
    st = {}
    r = u.step(st)
    it = r["intents"]
    assert len(it) == 1 and it[0]["chain"] == "frax" and "intents" not in u.step(st)
    c, who, amt, route, ex, floor = decode(["address", "address", "uint256", u.HOPS, u.HOPS, "uint256"], bytes.fromhex(it[0]["data"][10:]))
    assert (c, who, amt, floor) == (u.SFRXUSD, A, 100 * 10 ** 6, 2 * 10 ** 6) and ex[-1][4] == u.USDC      # 利益 4 USDC の半分
    assert u.min_profit_for(1000, 0.0006) == 901 and u.min_profit_for(1000, 1) == 1000


@pytest.mark.skipif(not SOLC, reason="solc が無い")
def test_embedded_runtime_matches_source(u):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--bin-runtime", str(UNITDIR / "live" / "Contract.sol")], capture_output=True).stdout.decode()
    b = out.split(":DlendLiquidator")[1].split("Binary of the runtime part:")[1].split()[0]
    cut = lambda h: h[:-2 * (int(h[-4:], 16) + 2)]  # noqa: E731  末尾の metadata（ファイルの場所で変わる）を除く
    assert cut(b) == cut(u.RUNTIME[2:])


@pytest.mark.skipif(not (FORGE and SOLC), reason="forge/solc が無い")
def test_contract_with_forge(tmp_path):
    p = subprocess.run([FORGE, "test", "--root", str(UNITDIR), "--use", SOLC, "--offline"], capture_output=True, env={**os.environ, "FOUNDRY_OUT": str(tmp_path / "out")})
    out = p.stdout.decode("utf-8", "replace")
    assert p.returncode == 0 and "11 passed; 0 failed; 0 skipped" in out, out[-3000:] + p.stderr.decode("utf-8", "replace")[-1000:]
