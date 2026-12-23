"""bots/fb_liq_silo2_arb のテスト（ネットワークなし）。契約そのものは contracts/test/SiloArbLiquidator.t.sol を forge で動かす。"""
import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / "fb_liq_silo2_arb"
FORGE, SOLC = shutil.which("forge"), shutil.which("solc")
A, B = "0x" + "a1" * 20, "0x" + "b2" * 20
E6, E18 = 10 ** 6, 10 ** 18


@pytest.fixture
def u():
    spec = importlib.util.spec_from_file_location("fb_liq_silo2_arb_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.SEED_BLOCK, m.FIRST_BLOCK = 100, 101       # 古い側は、それを見るテストだけで動かす
    m.SEED_USERS = {"115": (), "145": (A,), "152": ()}
    return m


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
        assert tx["to"] == u.DRY_ADDR and tx["data"].startswith(u.SEL_LIQ) and params[2][u.DRY_ADDR]["code"] == u.RUNTIME and tx["gas"] == hex(u.SIM_GAS)
        hook, coll, who, amt, route, _m = decode(["address", "address", "address", "uint256", u.HOPS, "uint256"], bytes.fromhex(tx["data"][10:]))
        k = next(k for k, m in u.MARKETS.items() if m["hook"] == hook)
        assert coll == u.MARKETS[k]["coll"] and route[-1][4] == u.USDC
        self.sims.append((k, who, amt, route[0][0]))
        p = self.profit(k, amt, route)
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
    hook, coll, who, amt, route, minp = decode(["address", "address", "address", "uint256", u.HOPS, "uint256"], bytes.fromhex(it["data"][10:]))
    assert (hook, who, amt) == (u.MARKETS["145"]["hook"], A, ch.sims[0][2]) and it["chain"] == "arbitrum"
    assert minp == amt * 3 // 100 // 2 and [tuple(h) for h in route] == u.MARKETS["145"]["routes"][0]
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
    ch.profit = lambda *a: u.sel("SwapShort(uint256,uint256)") + "00" * 64
    r = u.step({})
    assert r["fail_kind"] == {"sim_revert_swap": 1} and r["candidates"][0]["why"] == "SwapShort" and r["errors"] == 0
    ch.profit = lambda *a: "0x05357ce0"                                      # 報酬の係が清算を止めている形
    assert u.step({})["candidates"][0]["why"] == "0x05357ce0"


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
    sol = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert ai_live.static_check(sol, cfg["entry"]) == [] and cfg["guarantor"] == "flashloan_revert" and cfg["chains"] == ["arbitrum"]
    assert ai_live.selector_of(sol, cfg["entry"]) == u.SEL_LIQ
    assert [a.lower() for a in cfg["args_arbitrum"]] == [u.MORPHO] + [m["hook"] for m in u.MARKETS.values()]
    assert u.USDC in {k.lower() for k in ai_live.CASH["arbitrum"]}           # 利益が換金できるお金で残る


@pytest.mark.skipif(not SOLC, reason="solc が無い")
def test_embedded_bytecode_matches_source(u):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin-runtime", str(UNITDIR / "live" / "Contract.sol")], capture_output=True, text=True, check=True).stdout
    now = next(v["bin-runtime"] for k, v in json.loads(out)["contracts"].items() if k.endswith(":SiloArbLiquidator"))
    assert u.RUNTIME[2:-106] == now[:-106] and len(now) > 5000               # 末尾はメタデータ


@pytest.mark.skipif(not FORGE, reason="forge が無い")
def test_contract_with_forge(tmp_path):
    shutil.copytree(UNITDIR, tmp_path / "x", ignore=shutil.ignore_patterns("out", "cache"))
    p = subprocess.run([FORGE, "test"], cwd=tmp_path / "x", capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert p.returncode == 0 and "10 passed; 0 failed" in p.stdout, (p.stdout + p.stderr)[-1500:]
