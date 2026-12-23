"""bots/fb_liq_morpho_flr のテスト。前半はネットワークなし。後半は anvil に Morpho・オラクル・3 種類の払いの名前を持つプールのまね（contracts/test/Mocks.sol）を置き、
unit.py に埋め込んだコードと、デプロイした契約の両方で、利益・返済・取り消しを確かめる（anvil・solc が無ければ飛ばす）。"""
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
from eth_abi import decode, encode

UNIT = "fb_liq_morpho_flr"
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


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == [] and 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN and "8545/live" not in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, "0x4a83706e2545b91ae31d81ee6a36a9765aa450418d28f658d44c85245c183da7"):
        assert key in man
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["chains"] == [u.CHAIN] and cfg["args_" + u.CHAIN] == [u.MORPHO]     # - の入ったチェーン名の引数が読める
    # 12-23 判定役が enosysdexV3SwapCallback を関門の許可表に足した
    assert ai_live.static_check(SOL, cfg["entry"]) == [] and ai_live.selector_of(SOL, cfg["entry"]) == "0x" + u.S_RUN.hex()
    # 12-23：利益は WFLR（換金の表にある）で受け取る。USDT0 は表に入れない
    assert u.EXIT[2] == u.WFLR and ai_live.CASH[u.CHAIN][u.WFLR] == "price" and u.USDT0 not in ai_live.CASH[u.CHAIN]
    assert ai_live.NATIVE_CG[u.CHAIN] == "flare-networks" and ai_live.LLAMA_CHAIN[u.CHAIN] == "flare"
    assert '"' + UNIT + '"' in (ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8")      # 12-23 04:00 paper-judge が契約を確かめて載せた
    assert all(len(m) == 66 for m in u.SEEDS) and sum(map(len, u.SEEDS.values())) == 347


def test_every_callback_checks_its_caller():
    for name in ("uniswapV3SwapCallback", "algebraSwapCallback", "enosysdexV3SwapCallback"):
        body = SOL[SOL.index("function " + name):][:260]
        assert "if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();" in body
    assert u.sel("enosysdexV3SwapCallback(int256,int256,bytes)").hex() == "8ae6e750"      # Enosys のプールが実際に呼んだ番号（12-22、公開 RPC）


def test_paths_are_connected_and_end_in_the_loan():
    assert set(u.PATHS) == {(u.USDT0, u.FXRP), (u.USDT0, u.STXRP), (u.USDT0, u.WFLR), (u.FXRP, u.STXRP), (u.WFLR, u.STFLR), (u.WFLR, u.FXRP)}
    assert {k[0] for k in u.PATHS} == set(u.DECIMALS) == set(u.EXITS)
    for loan, hop in u.EXITS.items():                                              # 受け取るのは必ず WFLR
        assert hop == u.NO_EXIT if loan == u.WFLR else hop[2] == u.WFLR
    for (loan, coll), ps in u.PATHS.items():
        for path in ps:
            assert path[-1][1] == loan and coll not in [t for _, t in path] and all(len(p) == 42 and p == p.lower() for p, _ in path)


def test_legs_always_sum_to_10000():
    paths = [((A, u.USDT0),) for A in ("0x" + "1" * 40, "0x" + "2" * 40, "0x" + "3" * 40)]
    for w in ([1, 1, 1], [7, 0, 2.5], [0, 0, 5], [1e12, 1, 3]):
        legs = u.legs_of(w, paths)
        assert sum(x for x, _ in legs) == 10000 and all(x > 0 for x, _ in legs) and len(legs) <= 3


def test_min_profit():
    assert u.min_profit_for(1000, 100) == 500 and u.min_profit_for(1000, 500) == 750 and u.min_profit_for(1000, 5000) == 1000


def test_rpc_down(monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("refused")))
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and json.dumps(r)


def test_scan_shrinks_and_learns_new_borrowers(monkeypatch):
    m, a, b, by = list(u.SEEDS)[0], "0x" + "11" * 20, "0x" + "22" * 20, "0x" + "33" * 20
    t = lambda x: "0x" + u.pad(x).hex()  # noqa: E731
    top = u.SEEDED_TO
    logs = [{"topics": [u.T_BORROW, m, t(a), t(by)], "blockNumber": hex(top + 5), "transactionHash": "0x1"},
            {"topics": [u.T_LIQ, m, t(by), t(b)], "blockNumber": hex(top + 900), "transactionHash": "0x2"}]

    def rpc(method, p, timeout=20):
        f, to = int(p[0]["fromBlock"], 16), int(p[0]["toBlock"], 16)
        if to - f + 1 > 700:
            raise u.RpcError({"message": "block range too large"})
        return [x for x in logs if f <= int(x["blockNumber"], 16) <= to]
    monkeypatch.setattr(u, "rpc", rpc)
    st, res, got = {}, {"fail_kind": {}, "errors": 0}, []
    for _ in range(6):
        got += u.scan(st, top + 1200, res)
    assert got == [(top + 900, "0x2", by, b + m)] and {a, b} <= set(st["users"][m]) and st["fwd"] == top + 1200 - u.LOG_LAG + 1
    assert a not in u.SEEDS[m]                                                     # 元の一覧は書き換えない


def test_new_seeds_are_added_to_a_running_state():
    """12-23：前は最初の 1 回しか種を入れず、足した市場の古い借り手が動いている単位に届かなかった。"""
    m, new, a = list(u.SEEDS)[0], "0x" + "11" * 20, next(iter(u.SEEDS))
    st = {"users": {m: [new]}}
    us = u.known(st)
    assert set(us) == set(u.SEEDS) and new in us[m] and set(u.SEEDS[a]) <= set(us[a])
    us[m].append("0x" + "22" * 20)
    assert u.known(st)[m] == us[m]                                                 # 2 回目からは触らない


def test_soon_uses_interest_only():
    p = {"user": "0xa", "market": "0x" + "1" * 64, "mp": (u.FXRP,), "shares": 10 ** 12, "tba": 10 ** 12, "tbs": 10 ** 18, "last": 1000, "rate": 10 ** 9, "hf": 1.001, "debt": 10 ** 6, "limit": 1_001_000}
    r = u.soon([p, {**p, "rate": 0, "user": "0xb"}, {**p, "hf": 1.2, "user": "0xc"}], 1000, {u.FXRP: 0.8})
    assert [x["user"] for x in r] == ["0xa"] and r[0]["debt_usd"] == 0.8
    q = {**p, "shares": p["shares"]}
    at = r[0]["at"] - 1000
    assert u.debt_of(q["shares"], u.with_interest(q["tba"], q["rate"], at), q["tbs"]) > q["limit"] >= u.debt_of(q["shares"], u.with_interest(q["tba"], q["rate"], at - 1), q["tbs"])


def test_judge():
    st = {"first_block": 10, "watched": ["am", "bm"], "episodes": {"am": {"block": 90, "net_usd": 1.0}}}
    res = {"fail_kind": {}, "errors": 0}
    u.judge(st, [(100, "0x1", "0xz", "am"), (101, "0x2", "0xz", "bm"), (102, "0x3", "0xz", "cm")], res)
    assert st["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 1} and res["fail_kind"] == {"race_lost": 1} and st["episodes"] == {}


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts["Bot"] = solc_json(UNITDIR / "live" / "Contract.sol")["MorphoSplitLiquidator"]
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

    def view(self, to, sig, types=(), args=()):
        return bytes.fromhex(_rpc(self.url, "eth_call", [{"to": to, "data": "0x" + (u.sel(sig) + encode(list(types), list(args))).hex()}, "latest"])[2:])

    def bal(self, tok, who):
        return u.word(self.view(tok, "balanceOf(address)", ["address"], [who]))


@pytest.fixture(scope="module")
def anvil():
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


USER = "0x" + "77" * 20
UNIT_PX = 3                                                      # FXRP 1 枚 = 0.75 USDT0（3/4）


@pytest.fixture
def world(anvil, monkeypatch):
    """FXRP 担保・USDT0 借入（どちらも 6 桁）。直の道 2 本（algebra・uniswap）と、WFLR を挟む道 1 本（enosysdex → algebra）。1 FLR = 0.004 ドル。"""
    e = anvil
    wf, fx, us = sorted(e.deploy("Token") for _ in range(3))                        # 実物と同じ並び：WFLR < FXRP < USDT0
    morpho, ora, irm = e.deploy("MockMorpho"), e.deploy("Oracle"), e.deploy("Irm")
    T6 = ["address", "address", "uint256", "uint256", "uint256", "uint256"]
    p1 = e.deploy("MockPool", T6, [fx, us, 3, 4, 2_000_000 * 10 ** 6, 2])
    p2 = e.deploy("MockPool", T6, [fx, us, 3, 4, 1_000_000 * 10 ** 6, 0])
    p3 = e.deploy("MockPool", T6, [wf, fx, 4, 750 * 10 ** 12, 500_000 * 10 ** 6, 3])       # 1 WFLR(18) = 0.004/0.75 FXRP(6)
    p4 = e.deploy("MockPool", T6, [wf, us, 4, 10 ** 15, 10 ** 26, 2])                      # 1 WFLR = 0.004 USDT0
    e.tx(p4, "setSqrt(uint160)", ["uint160"], [int((0.004 / 1e12) ** 0.5 * 2 ** 96)])
    e.tx(p3, "setSqrt(uint160)", ["uint160"], [int((0.004 / 0.75 / 1e12) ** 0.5 * 2 ** 96)])
    e.tx(ora, "set(uint256)", ["uint256"], [75 * 10 ** 34])
    for tok, who, amt in ((us, p1, 1_000_000 * 10 ** 6), (us, p2, 500_000 * 10 ** 6), (us, p4, 200_000 * 10 ** 6), (wf, p3, 10 ** 26), (wf, p4, 10 ** 26), (fx, morpho, 10 ** 15)):
        e.tx(tok, "mint(address,uint256)", ["address", "uint256"], [who, amt])
    mp = (us, fx, ora, irm, 77 * 10 ** 16)
    e.tx(morpho, "create((address,address,address,address,uint256))", [u.MP], [mp])
    from Crypto.Hash import keccak
    mid = "0x" + keccak.new(digest_bits=256, data=encode([u.MP], [mp])).hexdigest()
    paths = {(us, fx): (((p1, us),), ((p2, us),), ((p3, wf), (p4, us)))}
    for k, x in {"RELAY": e.url, "MORPHO": morpho, "USDT0": us, "WFLR": wf, "FXRP": fx, "DECIMALS": {us: 6, fx: 6, wf: 18}, "PATHS": paths, "PRICE_POOL": p4, "FXRP_POOL": p3, "EXIT": (p4, 0, wf), "EXITS": {us: (p4, 0, wf), fx: (p3, 0, wf), wf: u.NO_EXIT}, "MULTICALL3": e.deploy("Multicall"),
                 "SEEDS": {mid: (USER,)}, "SEEDED_TO": 0, "NEAR_SEC": 0}.items():
        monkeypatch.setattr(u, k, x)
    real = u.rpc
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(25 * 10 ** 9) if m == "eth_gasPrice" else real(m, p, timeout))

    def put(debt, coll):
        e.tx(morpho, "put(bytes32,address,uint128,uint128)", ["bytes32", "address", "uint128", "uint128"], [bytes.fromhex(mid[2:]), USER, debt, coll])
    return {"e": e, "wf": wf, "fx": fx, "us": us, "morpho": morpho, "ora": ora, "irm": irm, "pools": (p1, p2, p3, p4), "put": put, "mp": mp,
            "bot": e.deploy("Bot", ["address", "address"], [e.admin, morpho])}


def real_send(m, r):
    e, c = m["e"], r["candidates"][0]
    data, before, usdt0 = bytes.fromhex(r["intents"][0]["data"][2:]), e.bal(m["wf"], e.admin), e.bal(m["us"], e.admin)
    assert e.send(m["bot"], data, frm=e.other)["status"] == "0x0"                       # owner 以外は呼べない
    assert e.send(m["bot"], data)["status"] == "0x1"
    assert e.bal(m["wf"], e.admin) - before == c["profit"] > 0                          # 試算と同じ額の WFLR が owner に届く
    assert e.bal(m["us"], e.admin) == usdt0                                             # USDT0 は 1 つも残らない（閉じ込めの確認を通る）
    assert c["net_usd"] == pytest.approx(c["profit"] / 1e18 * 0.004 - c["gas_usd"], rel=1e-3)
    assert all(e.bal(m[t], m["bot"]) == 0 for t in ("us", "fx", "wf"))                  # 契約に何も残らない


@need_evm
def test_embedded_code_matches_source():
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731
    assert cut(u.RUNTIME[2:]) == cut(solc_json(UNITDIR / "live" / "Contract.sol")["MorphoSplitLiquidator"]["bin-runtime"])


@need_evm
def test_small_debt_full_repay_split_and_real_send(world):
    m = world
    m["put"](10_000 * 10 ** 6, 17_600 * 10 ** 6)                                    # 上限 10,164：健全
    st = {}
    r = u.step(st)
    assert r["watching"] == 1 and r["liquidatable"] == 0 and r["errors"] == 0 and r["flr_usd"] == pytest.approx(0.004, rel=1e-3), r
    m["e"].tx(m["ora"], "set(uint256)", ["uint256"], [73 * 10 ** 34])
    r = u.step(st)
    c = r["candidates"][0]
    lif = 1 / (1 - 0.3 * 0.23)
    assert c["result"] == "sim_ok" and c["part"] == "full" and sum(c["bps"]) == 10000 and len(c["bps"]) == 3, r       # 4 種類のうち 3 種類の払いの名前を通る
    ideal = 10_000 * lif * 0.75 / 0.73 - 10_000
    assert ideal * 0.85 < c["loan_profit_usd"] < ideal and ideal * 0.84 < c["profit"] / 1e18 * 0.004 < ideal and r["positive"] == 1 and u.step(st)["positive"] == 0
    real_send(m, r)
    _rpc(m["e"].url, "anvil_mine", [hex(5)])
    st["scan_t"] = 0
    r = u.step(st)
    assert r["race_cum"]["won_race"] == 1 and r["replay_cum"]["positive"][0] == 1       # 他人の清算の再現も、1 つ前のブロックで動く
    assert u.BLOCK == ["latest"]


@need_evm
def test_large_debt_repays_only_what_the_pools_can_take(world):
    m = world
    m["put"](2_000_000 * 10 ** 6, 3_520_000 * 10 ** 6)
    m["e"].tx(m["ora"], "set(uint256)", ["uint256"], [73 * 10 ** 34])
    r = u.step({})
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["part"].startswith("1/") and c["profit"] > 0 and len(c["bps"]) >= 2, r
    rows = [(0, 2_000_000 * 10 ** 12 // d, u.legs_of(w, u.PATHS[(m["us"], m["fx"])])) for d in (40, 100) for w in ([1, 0, 0], [3, 2, 0], [2, 1, 1])]
    pos = {"mp": m["mp"], "user": USER}
    assert u.simulate_many(pos, rows) == [u.simulate(pos, *x) for x in rows]            # まとめて試した値は、1 本ずつ試した値と同じ（互いに影響しない）
    one = u.simulate({"mp": m["mp"], "user": USER}, 0, 2_000_000 * 10 ** 12 // int(c["part"][2:]), u.legs_of([1], [u.PATHS[(m["us"], m["fx"])][0]]))
    assert isinstance(one, str) or one < c["loan_profit_usd"] * 1e6                                 # 1 本で売るより残る
    real_send(m, r)


def other_market(m, monkeypatch, loan, coll, price, paths):
    """同じ Morpho に、借入の通貨が違う市場を足して見張らせる。→ 借り手を置く関数"""
    from Crypto.Hash import keccak
    e = m["e"]
    ora = e.deploy("Oracle")
    e.tx(ora, "set(uint256)", ["uint256"], [price])
    mp = (loan, coll, ora, m["irm"], 625 * 10 ** 15)
    e.tx(m["irm"], "set(uint256)", ["uint256"], [0])
    e.tx(m["morpho"], "create((address,address,address,address,uint256))", [u.MP], [mp])
    mid = "0x" + keccak.new(digest_bits=256, data=encode([u.MP], [mp])).hexdigest()
    monkeypatch.setattr(u, "SEEDS", {mid: (USER,)})
    monkeypatch.setattr(u, "PATHS", {(loan, coll): paths})
    return ora, lambda d, c: e.tx(m["morpho"], "put(bytes32,address,uint128,uint128)", ["bytes32", "address", "uint128", "uint128"], [bytes.fromhex(mid[2:]), USER, d, c])


@need_evm
def test_fxrp_loan_pays_out_in_wflr(world, monkeypatch):
    """FXRP 借入・stXRP 担保の形：担保を FXRP に売って返し、残った FXRP を WFLR に替えて受け取る。"""
    m, e = world, world["e"]
    st = e.deploy("Token")
    a, b = sorted((st, m["fx"]))
    pool = e.deploy("MockPool", ["address", "address", "uint256", "uint256", "uint256", "uint256"], [a, b, 1, 1, 10 ** 13, 3])
    for tok, who, amt in ((m["fx"], pool, 10 ** 13), (st, m["morpho"], 10 ** 15)):
        e.tx(tok, "mint(address,uint256)", ["address", "uint256"], [who, amt])
    ora, put = other_market(m, monkeypatch, m["fx"], st, 10 ** 36, (((pool, m["fx"]),),))
    put(9_000 * 10 ** 6, 14_500 * 10 ** 6)                                         # 上限 9,062.5：健全
    s = {}
    assert u.step(s)["liquidatable"] == 0
    e.tx(ora, "set(uint256)", ["uint256"], [99 * 10 ** 34])
    left = e.bal(m["fx"], e.admin)
    r = u.step(s)
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["part"] == "full" and r["positive"] == 1, r
    ideal = 9_000 * (1 / (1 - 0.3 * 0.375) / 0.99 - 1) * 0.75                      # おまけ 12.7% と値段の差（ドル）
    assert ideal * 0.95 < c["loan_profit_usd"] < ideal * 1.001 and ideal * 0.9 < c["profit"] / 1e18 * 0.004 <= ideal * 1.001
    assert c["debt_usd"] == pytest.approx(9_000 * 0.75, rel=1e-3) and r["by_market"][c["market"]] == [1, pytest.approx(6750, abs=2)]
    real_send(m, r)
    assert e.bal(m["fx"], e.admin) == left and e.bal(st, m["bot"]) == 0


@need_evm
def test_wflr_loan_needs_no_exit(world, monkeypatch):
    m, e = world, world["e"]
    ora, put = other_market(m, monkeypatch, m["wf"], m["fx"], 1875 * 10 ** 47, (((m["pools"][2], m["wf"]),),))     # 1 FXRP = 187.5 WFLR（桁の差 12）
    put(100_000 * 10 ** 18, 860 * 10 ** 6)                                         # 上限 100,781 WFLR：健全
    s = {}
    assert u.step(s)["liquidatable"] == 0
    e.tx(ora, "set(uint256)", ["uint256"], [184 * 10 ** 46 + 10 ** 47 // 100])
    r = u.step(s)
    assert r["candidates"] and r["candidates"][0]["result"] == "sim_ok", r
    real_send(m, r)


@need_evm
def test_interest_only_crossing(world):
    m, e = world, world["e"]
    e.tx(m["irm"], "set(uint256)", ["uint256"], [10 ** 11])
    m["put"](10_000 * 10 ** 6, 17_318 * 10 ** 6)                                    # 上限 10,001.1…：約 1,100 秒で割れる
    r = u.step({})
    left = r["nearest"][0]["next_cross_sec"]
    assert r["liquidatable"] == 0 and 1000 < left < 1300, r
    _rpc(e.url, "evm_increaseTime", [left + 10])
    _rpc(e.url, "evm_mine", [])
    r = u.step({})
    assert r["liquidatable"] == 1 and r["candidates"][0]["by_interest"] == 1 and r["positive"] == 1, r


@need_evm
def test_bad_routes_and_low_profit_revert(world):
    m, e = world, world["e"]
    m["put"](10_000 * 10 ** 6, 17_600 * 10 ** 6)
    e.tx(m["ora"], "set(uint256)", ["uint256"], [73 * 10 ** 34])
    p, ok = {"mp": m["mp"], "user": USER}, u.legs_of([1, 1], u.PATHS[(m["us"], m["fx"])][:2])
    sh, before = 10_000 * 10 ** 12, e.bal(m["us"], e.admin)
    bad = {"利益が足りない": (ok, 10 ** 12), "割合が 10000 でない": ([(5000, ok[0][1])], 1), "道が無い": ([], 1),
           "最後が借入の通貨でない": ([(10000, [(m["pools"][2], 0, m["wf"])])], 1), "担保と違う種類の番号": ([(10000, [(m["pools"][0], 9, m["us"])])], 1)}
    for why, (legs, low) in bad.items():
        assert e.send(m["bot"], u.liq_data(p, 0, sh, legs, low))["status"] == "0x0", why
    for why, hop in {"利益の出口が知らないプール": (m["pools"][0], 0, m["wf"]), "出口が同じ通貨": (m["pools"][3], 0, m["us"])}.items():
        assert e.send(m["bot"], u.liq_data(p, 0, sh, ok, 1, hop))["status"] == "0x0", why
    got = u.simulate(p, 0, sh, ok, u.EXIT)
    assert e.send(m["bot"], u.liq_data(p, 0, sh, ok, got + 1, u.EXIT))["status"] == "0x0"      # 最低利益は、替えたあとの WFLR で数える
    assert e.bal(m["us"], e.admin) == before
    assert e.send(m["bot"], u.liq_data(p, 0, sh, ok, 1))["status"] == "0x1"


@need_evm
def test_callbacks_cannot_be_called_by_others(world):
    m, e = world, world["e"]
    e.tx(m["us"], "mint(address,uint256)", ["address", "uint256"], [m["bot"], 10 ** 9])
    a = e.deploy("Attacker")
    assert decode(["bool"] * 5, e.view(a, "hit(address)", ["address"], [m["bot"]])) == (False,) * 5
    assert e.send(a, u.sel("hit(address)") + encode(["address"], [m["bot"]]))["status"] == "0x1" and e.bal(m["us"], m["bot"]) == 10 ** 9


def test_gas_limits_cover_the_measured_liquidation():
    """12-23：本物の再現（ブロック 75020275 の 1 つ前）で 959 万ガス要った。600 万の上限では、最後の確かめが必ず落ちていた。"""
    assert u.SIM_GAS > 9_621_093 and u.SEND_GAS >= 2 * 9_621_093 and u.GAS_FALLBACK > 9_621_093
    assert u.SIM_BATCH * u.SIM_GAS + 1_000_000 <= 50_000_000            # 多くのノードの eth_call の上限
