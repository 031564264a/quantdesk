"""bots/fb_peg_frxusd_v4_eth のテスト（ネットワークなし）。契約そのものは contracts/test/FrxPegV4.t.sol を forge で動かす。"""
import importlib.util
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / "fb_peg_frxusd_v4_eth"


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


FORGE, SOLC = tool("forge"), tool("solc")


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture
def u():
    m = load(UNITDIR / "unit.py", "fb_peg_frxusd_v4_eth_unit")
    m.contract = lambda: None
    m.WATCH_SEC = 0                 # 続けて見る所は専用のテストだけで動かす
    return m


E18 = 10 ** 18
PRICE = {"USDC": 1, "FRXUSD": 1, "WFRAX": .25, "FXS": .25, "FRAX": 1, "FRXETH": 2000, "WETH": 2000, "ETH": 2000}


class Chain:
    """値段だけの小さなにせものの Ethereum。cheap：{(プール, 渡す通貨): 受け取りの倍率}。試算は「契約が NotEnough で利益を返す」所をまねる。"""

    def __init__(self, u):
        self.u, self.head, self.base, self.cheap, self.seen, self.logs, self.rcpt = u, 26_690_000, 3 * 10 ** 8, {}, [], [], {}
        self.px = {getattr(u, k): v for k, v in PRICE.items()}
        self.gas, self.bad_sim, self.tick, self.bal = 600_000, False, 0, E18

    def out(self, p, tin, amt):
        u = self.u
        d = lambda t: 10 ** (6 if t == u.USDC else 18)      # noqa: E731
        tout = u.other(p, tin)
        fee = {"custodian": 1, "v2": .997, "v2out": .9985}.get(u.KINDS[p]["k"], .9995 if p in u.DEEP else 1 - (500 if tin < tout else 600) / 1e6)
        return int(amt / d(tin) * self.px[tin] / self.px[tout] * d(tout) * fee * self.cheap.get((p, tin), 1))

    def one(self, to, data):
        u, s = self.u, data[:4]
        if s == u.S_RES:                # v2 は準備金から計算するので、値段に合う大きい準備金を返す
            a, b = sorted(u.POOLS[to])
            big = 10 ** 12
            return encode(["uint256"] * 3, [int(big / self.px[a] * E18 * self.cheap.get((to, b), 1)), int(big / self.px[b] * E18 * self.cheap.get((to, a), 1)), self.tick])
        if s == u.S_ETHBAL:
            return encode(["uint256"], [self.bal])
        if s == u.S_FEE:
            return encode(["uint256"], [9985])
        if s == u.S_SLOT0:
            return encode(["uint256"] * 2, [int((1e12 / 2000) ** .5 * 2 ** 96), 0])
        if s in (u.S_SLOT04, u.S_LIQ4):      # 流動性がとても大きい v4 のプール。手数料は合わせて 0.05%（取引所の取り分は向きごとに 100・200）
            p = next(p for p in u.THIN4 if u.pool_hash(p) == data[4:36])
            a, b = u.POOLS[p]
            return encode(["uint256"], [10 ** 32]) if s == u.S_LIQ4 else encode(["uint256"] * 4, [int((self.px[a] / self.px[b]) ** .5 * 2 ** 96), 0, 200 << 12 | 100, 400])
        if s == u.S_MAXDEP:
            return encode(["uint256"], [10 ** 14])
        if s == u.S_DYI:
            i, _, amt = decode(["int128", "int128", "uint256"], data[4:])
            return encode(["uint256"], [self.out(to, u.KINDS[to]["coins"][i], amt)])
        if s == u.S_QUOTE:
            t, _, amt, _, _ = decode(["(address,address,uint256,uint24,uint160)"], data[4:])[0]
            return encode(["uint256"], [self.out(u.P_U_W, t.lower(), amt)])
        if s == u.S_QUOTE4:
            key, z, amt, _ = decode(["((address,address,uint24,int24,address),bool,uint128,bytes)"], data[4:])[0]
            p = next(p for p in u.POOLS if u.KINDS[p]["k"] == "v4" and u.pool_key(p)[:4] == (key[0].lower(), key[1].lower(), key[2], key[3]))
            return encode(["uint256", "uint256"], [self.out(p, (key[0] if z else key[1]).lower(), amt), 0])
        raise AssertionError(data[:4].hex())

    def run(self, data):
        """本番の契約と同じ決まりで段を動かす。→ (USDC の残り, 最低)"""
        u = self.u
        legs, least = decode(["(uint8,uint8,address,address,address,uint256)[]", "uint256"], bytes.fromhex(data[10:]))
        have, last, held = {}, 0, False
        for n, (k, to, p, tin, tout, share) in enumerate(legs):
            p, tin, tout = p.lower(), tin.lower(), tout.lower()
            assert k == u.leg_kind(p, tin) and tout == u.other(p, tin)
            assert not (k == 9 and (held or to)) and not (k == 4 and held)
            x = last if held else share if tin == u.USDC else have.get(tin, 0) * share // E18
            if not held:
                have[tin] = have.get(tin, 0) - x
            y = self.out(p, tin, x)
            if to:
                assert legs[n + 1][3].lower() == tout and (to == 2) == (legs[n + 1][0] in (2, 3))
                last, held = y, True
            else:
                have[tout], held = have.get(tout, 0) + y, False
        assert not held and all(v == 0 for t, v in have.items() if t != u.USDC), have
        return max(0, have[u.USDC]), least

    def rpc(self, method, params, timeout=20):
        u = self.u
        if method == "eth_getBlockByNumber":
            return {"number": hex(self.head), "baseFeePerGas": hex(self.base), "gasUsed": hex(15_000_000), "gasLimit": hex(30_000_000)}
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_getLogs":
            f = params[0]
            return [lg for lg in self.logs if int(f["fromBlock"], 16) <= int(lg["blockNumber"], 16) <= int(f["toBlock"], 16)]
        if method == "eth_getTransactionReceipt":
            return self.rcpt.get(params[0])
        if method == "eth_estimateGas":
            return hex(self.gas)
        assert method == "eth_call", method
        tx = params[0]
        if tx["to"] == u.MULTICALL3:
            calls = decode(["(address,bool,bytes)[]"], bytes.fromhex(tx["data"][10:]))[0]
            return "0x" + encode(["(bool,bytes)[]"], [[(True, self.one(t.lower(), bytes(d))) for t, _, d in calls]]).hex()
        assert tx["to"] == u.DRY_ADDR and tx["from"] == u.OWNER and params[2][u.DRY_ADDR]["code"] == u.RUNTIME
        self.seen.append(tx["data"])
        if self.bad_sim:
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x"})
        got, least = self.run(tx["data"])
        assert got < least
        raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + (u.S_NOT_ENOUGH + encode(["uint256"] * 2, [got, least])).hex()})


@pytest.fixture
def c(u):
    c = Chain(u)
    u.rpc = c.rpc
    return c


def test_pool_ids(u):
    """v4 のプールの中身から計算した番号が、相手の受領書の Swap のログと同じ。"""
    assert u.pool_hash(u.V4_WF_FX).hex() == "5e1508a3f290f91d49e5354282feb2498ab922b2d2ada6a3640642c83f50df01"
    assert u.pool_hash(u.V4_E_FX).hex() == "bac8997722a9fc095e0a206392a22f8aeaeadfaf6a75011b7dfd03902c44e69f"
    assert len(set(u.POOLS)) == 12 and set(u.POOLS) == set(u.KINDS)


def test_loops_close(u):
    for path, _ in u.EXITS:
        t = u.USDC
        for p in u.HEAD + path:
            assert t in u.POOLS[p]
            t = u.other(p, t)
        assert t == u.USDC


@pytest.mark.parametrize("pool,tin,loop", [("P_FR_WF", "FRXUSD", "mint"), ("P_FR_WF", "WFRAX", "redeem")])
def test_gap_becomes_intent(u, c, pool, tin, loop):
    c.cheap = {(getattr(u, pool), getattr(u, tin)): 1.02}
    s = {}
    r = u.step(s)
    assert r["errors"] == 0, r
    assert r["positive"] == r["sim_positive_step"] == 1 and r["best"]["loop"] == loop and r["est_net_usd"] > 0
    it = r["intents"][0]
    got, least = c.run(it["data"])
    assert it["data"][:10] == "0x" + u.S_TAKE.hex()
    assert got / 1e6 == pytest.approx(r["best"]["profit_usd"], abs=1e-5)
    assert int(r["best"]["gas_usd"] * 1e6) <= least <= got
    r = u.step(s)                    # 同じ差は 1 回だけ数える
    assert r["positive"] == 0


def test_no_gap_and_gas(u, c):
    r = u.step({})
    assert r["positive"] == 0 and not r.get("intents") and r["fail_kind"].get("no_opportunity") == 1
    c.cheap, c.base = {(u.P_FR_WF, u.FRXUSD): 1.02}, 10 ** 13      # ガスが高い → 赤字
    r = u.step({})
    assert r["positive"] == 0 and not r.get("intents")


def test_keeps_gas_money_for_the_weekly_kick(u, c, monkeypatch):
    thu = 2973 * u.WEEK                         # 木曜 00:00 UTC
    assert u.time.strftime("%a %H:%M", u.time.gmtime(thu)) == "Thu 00:00"
    row = [{"profit_usd": 1.0}]
    low, ok = u.KEEP_WEI + 10 ** 14, u.KEEP_WEI + 10 ** 15
    assert u.affordable(row, low, 2000, thu - 3600) == [] and u.affordable(row, None, 2000, thu - 3600) == []
    assert u.affordable(row, ok, 2000, thu - 3600) == row and u.affordable(row, low, 2000, thu + 60) == row and u.affordable(row, low, 2000, thu - 3 * 86400) == row
    c.cheap, c.bal = {(u.P_FR_WF, u.FRXUSD): 1.02}, low
    monkeypatch.setattr(u.time, "time", lambda: thu - 3600.0)
    r = u.step({})
    assert r["positive"] == 1 and r["intents"] == [] and r["kept_for_kick"] == 1      # paper の成績は数える


def test_looks_at_every_block_until_deployed(u, c, monkeypatch):
    now, u.WATCH_SEC = [1_800_000_000.0], 20
    monkeypatch.setattr(u.time, "time", lambda: now[0])

    def sleep(s):                    # 2 秒ごとに新しいブロック、3 つ目で差が開く
        now[0] += 2
        c.head += 1
        c.tick += 1
        if c.head % 3 == 0:
            c.cheap = {(u.P_FR_WF, u.FRXUSD): 1.02}
    monkeypatch.setattr(u.time, "sleep", sleep)
    s = {"evidence_queued": True, "replay_q": []}
    r = u.step(s)
    assert r["looks"] > 1 and r["positive"] == 1 and r["intents"] and r["est_net_usd"] == r["best"]["net_usd"]
    u.contract, c.cheap = (lambda: u.DRY_ADDR), {}
    monkeypatch.setattr(u, "target", lambda: (u.DRY_ADDR, {u.DRY_ADDR: {"code": u.RUNTIME}}))
    assert "looks" not in u.step({"evidence_queued": True, "replay_q": []})      # 契約があれば 1 回だけ


def test_estimate_needs_one_read(u, c):
    """見積もりは最初の 1 回の読み取りだけで作る（12-23：段ごとに読むと、決めるまで 7〜10 秒かかった）。"""
    c.cheap = {(u.P_FR_WF, u.FRXUSD): 1.02}
    seen, rpc = [], u.rpc
    u.rpc = lambda m, p, t=20: (seen.append((m, p[0].get("to") if isinstance(p[0], dict) else None)), rpc(m, p, t))[1]
    _, mk, px, cap = u.read_state()
    rows, top, _ = u.evaluate(mk, px, 3 * 10 ** 8, cap)
    assert rows and sum(1 for m, to in seen if to == u.MULTICALL3) == 1
    assert top["out"] - top["size"] == pytest.approx(rows[0]["profit_usd"] * 1e6, rel=.02) or rows[0]["size_usd"] != top["size"] / 1e6


def test_v4_math_matches_a_real_quote(u):
    """V4Quoter の本物の答え（12-23、WFRAX 300 → FXS 299.584…）と、同じ時の値段・流動性から計算した値を比べる。"""
    got = u.v4_out(300 * E18, True, 0xffdb660318affa952f360e16, 0x2a64b916fe2804bcc275c8, 125)
    assert got == pytest.approx(0x103e24a0c5b7da4998, rel=1e-6)
    back = u.v4_out(got, False, 0xffdb660318affa952f360e16, 0x2a64b916fe2804bcc275c8, 0)
    assert back == pytest.approx(300 * E18 * (1 - 125e-6), rel=1e-4)
    assert u.v4_out(10, True, 0, 5, 0) == 0


def test_reverting_sim_is_not_positive(u, c):
    c.cheap, c.bad_sim = {(u.P_FR_WF, u.FRXUSD): 1.02}, True
    r = u.step({})
    assert r["positive"] == 0 and r["fail_kind"]["sim_revert"] == 1


def test_dead_pool_is_skipped(u, c):
    """1 つの売り場が答えなくても、ほかの道で続ける。"""
    c.cheap = {(u.P_FR_WF, u.FRXUSD): 1.02, (u.V4_E_U, u.ETH): 0, (u.P_FE_W, u.FRXETH): 0}
    r = u.step({})
    assert r["positive"] == 1 and u.V4_E_FX[2:] not in r["intents"][0]["data"]


def test_split_shares_leave_nothing(u, c):
    """同じ通貨を 2 つの段で使うとき、最後の段は全部を使う。"""
    legs = [(u.CUSTODIAN, u.USDC, 100 * 10 ** 6), (u.P_FR_WF, u.FRXUSD, 1), (u.V4_WF_FX, u.WFRAX, 1), (u.P_FX_W2, u.FXS, 30), (u.P_FX_FE, u.FXS, 70), (u.P_FE_W, u.FRXETH, 1), (u.P_U_W, u.WETH, 9)]
    c.run(u.take_data({"legs": legs}, 1))
    rows = decode(["(uint8,uint8,address,address,address,uint256)[]", "uint256"], bytes.fromhex(u.take_data({"legs": legs}, 1)[10:]))[0]
    assert [x[1] for x in rows] == [2, 0, 0, 0, 1, 0, 0] and rows[3][5] == 3 * 10 ** 17 and rows[4][5] == E18


def test_pick_splits(u):
    t = [[0, 10, 20, 29, 37, 44, 50], [0, 11, 20, 27, 32, 35, 36]] + [[0] * 7] * 3
    free = u.pick_splits(t, 0)
    assert free[0][2] == 57 and free[0][1][:2] == [4, 2]
    assert u.pick_splits(t, 1e-3)[0][1] == [6, 0, 0, 0, 0]      # 道を足すガスが、増える額より高ければ 1 本
    assert u.exit_gas((2, 3)) < u.EXITS[2][1] + u.EXITS[3][1]


def test_race_and_replay(u, c):
    s = {}
    u.step(s)
    for _ in range(4):
        u.step(s)
    assert s["replay_cum"] and not s["replay_q"] and u.BLOCK[0] == "latest"
    c.cheap, c.head = {(u.P_FR_WF, u.FRXUSD): 1.02}, c.head + 10
    c.tick += 1
    u.step(s)
    t = "0x" + "ab" * 32
    pad = lambda a: "0x" + a[2:].rjust(64, "0")      # noqa: E731
    c.head += 3
    c.logs = [{"transactionHash": t, "blockNumber": hex(c.head)}]
    c.rcpt[t] = {"to": u.EARNERS[0], "logs": [{"address": u.USDC, "topics": ["0x0", pad(u.OWNER), pad(u.CUSTODIAN)]}]}
    r = u.step(s)
    assert r["race_cum"]["won_race"] == 1 and r["rivals"][-1]["to"] == u.EARNERS[0]


def test_rpc_failure_is_counted(u):
    def boom(*a, **k):
        raise u.requests.ConnectionError("max retries")
    u.rpc = boom
    r = u.step({})
    assert r["errors"] == 1 and r["positive"] == 0


def test_gate_and_words(u):
    al = load(ROOT / "live" / "ai_live.py", "ai_live_for_frxv4")
    src = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    assert al.static_check(src, "take") == []
    assert al.selector_of(src, "take") in ("0x" + u.S_TAKE.hex(), u.S_TAKE.hex())
    assert al.PRIVATE["fb_peg_frxusd_v4_eth"] == "ethereum"      # 公開の口に出すと、取り消しのガス代を払うことになる
    text = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert not re.search(r"private_key|secret|mnemonic|8545/live", text)
    assert u.OWNER == al.OWNER.lower()


@pytest.mark.skipif(not SOLC, reason="solc が無い")
def test_runtime_is_the_contract(u):
    src = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    req = {"language": "Solidity", "sources": {"C.sol": {"content": src}},
           "settings": {"optimizer": {"enabled": True, "runs": 200}, "outputSelection": {"*": {"*": ["evm.deployedBytecode"]}}}}
    p = subprocess.run([SOLC, "--standard-json"], input=json.dumps(req).encode(), capture_output=True, check=True)
    d = json.loads(p.stdout)["contracts"]["C.sol"]["FrxPegV4"]["evm"]["deployedBytecode"]
    b = bytearray(bytes.fromhex(d["object"]))
    for refs in d["immutableReferences"].values():
        for r in refs:
            b[r["start"]:r["start"] + r["length"]] = bytes.fromhex(u.OWNER[2:]).rjust(32, b"\0")
    cut = lambda h: h[:-106]      # noqa: E731  末尾 53 バイトはソースの指紋（改行の違いだけで変わる）
    assert cut(b.hex()) == cut(u.RUNTIME[2:])


@pytest.mark.skipif(not (FORGE and SOLC), reason="forge/solc が無い")
def test_contract_with_forge(tmp_path):
    p = subprocess.run([FORGE, "test", "--root", str(UNITDIR), "--use", SOLC, "--offline"], capture_output=True,
                       env={**os.environ, "FOUNDRY_OUT": str(tmp_path / "out")})
    out = p.stdout.decode("utf-8", "replace")
    assert p.returncode == 0 and "6 passed; 0 failed; 0 skipped" in out, out[-3000:] + p.stderr.decode("utf-8", "replace")[-1000:]
