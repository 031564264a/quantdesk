"""bots/fb_liq_morpho_plume のテスト。前半はネットワークなし。後半は anvil に Morpho・オラクル・algebraSwapCallback で払わせるプール・預かり証の発行元のまね（contracts/test/Mocks.sol）を置き、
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

UNIT = "fb_liq_morpho_plume"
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
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, "0x1f2f9ba9e565b3ef873872bf78a5c0988df8a880d937163132a8b913be31df60"):
        assert key in man
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["chains"] == [u.CHAIN] and cfg["args_" + u.CHAIN] == [u.MORPHO]     # - の入ったチェーン名の引数が読める
    assert ai_live.static_check(SOL, cfg["entry"]) == [] and ai_live.selector_of(SOL, cfg["entry"]) == "0x" + u.S_RUN.hex()
    # 利益は WPLUME（換金の表にある）で受け取る。pUSD は表に入れない
    assert u.EXIT[2] == u.WPLUME and ai_live.CASH[u.CHAIN] == {u.WPLUME: "price"} and ai_live.NATIVE_CG[u.CHAIN] == "plume"
    assert all(len(m) == 66 for m in u.SEEDS) and sum(map(len, u.SEEDS.values())) == 83 + 228     # 12-24：抜けていた nALPHA 86% の市場を足した
    assert "0xd6a9438156a97dac217812e5db6e0df79fc2714d" in u.SEEDS[list(u.SEEDS)[0]]        # WPLUME の市場の借金のほぼ全部


def test_every_callback_checks_its_caller():
    for name in ("uniswapV3SwapCallback", "algebraSwapCallback"):
        body = SOL[SOL.index("function " + name):][:260]
        assert "if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();" in body
    assert u.sel("algebraSwapCallback(int256,int256,bytes)").hex() == "2c8958f6" and u.sel("instantRedeem(uint256,address,address)").hex() == "77a84317"


def test_paths_end_in_the_loan():
    assert set(u.PATHS) == {u.WPLUME, u.NALPHA, u.NTBILL}
    for coll, path in u.PATHS.items():
        assert path[-1][2] == u.PUSD and coll != path[0][2] and all(len(p) == 42 and p == p.lower() and k in (0, 4) for p, k, _ in path)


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


def test_new_seed_market_reaches_a_running_unit():
    """12-24：前は種を最初の 1 回しか入れなかった。動いている単位の状態（古い 3 市場だけ・途中で覚えた人つき）にも、足した市場が届く。"""
    big, m0 = "0x7a96549cae736c913d12c78ee4c155c2d2f874031fce5acdd07bdbf23d7644c7", list(u.SEEDS)[0]
    learned = "0x" + "11" * 20
    st = {"users": {m: sorted(us) for m, us in u.SEEDS.items() if m != big}, "fwd": 5}
    st["users"][m0].append(learned)
    got = u.known(st)
    assert set(got[big]) == set(u.SEEDS[big]) and "0xe5a43bf9ab2e494c6c95a0b821ed6b58cb67a890" in got[big]
    assert learned in got[m0] and st["fwd"] == 5
    got[big].append(learned)                       # 後で覚えた人は、次の回も残る（毎回入れ直さない）
    assert learned in u.known(json.loads(json.dumps(st)))[big]
    assert all(len(set(v)) == len(v) for v in got.values())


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
        self.arts["Bot"] = solc_json(UNITDIR / "live" / "Contract.sol")["MorphoPlumeLiquidator"]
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
    """WPLUME 担保（1 PLUME = 0.008 ドル）と nALPHA 担保（1.14 ドル）。借入は pUSD。プールは浅い（30,000 WPLUME の半分まで）。"""
    e = anvil
    us, wp, na = sorted(e.deploy("Token") for _ in range(3))                        # 実物と同じ並び：pUSD < WPLUME
    morpho, ora, orb, irm = e.deploy("MockMorpho"), e.deploy("Oracle"), e.deploy("Oracle"), e.deploy("Irm")
    pool = e.deploy("MockPool", ["address", "address", "uint256", "uint256", "uint256", "uint256"], [us, wp, 125 * 10 ** 12, 1, 30_000 * E18, 2])
    nest = e.deploy("MockNest", ["address", "address", "uint256"], [na, us, 1_141_300])
    e.tx(pool, "setSqrt(uint160)", ["uint160"], [int((125 * 10 ** 12) ** 0.5 * 2 ** 96)])
    e.tx(ora, "set(uint256)", ["uint256"], [8 * 10 ** 21])
    e.tx(orb, "set(uint256)", ["uint256"], [1_143 * 10 ** 33])
    for tok, who, amt in ((us, pool, 280 * 10 ** 6), (wp, pool, 180_000 * E18), (us, nest, 260 * 10 ** 6), (wp, morpho, 10 ** 26), (na, morpho, 10 ** 12)):
        e.tx(tok, "mint(address,uint256)", ["address", "uint256"], [who, amt])
    from Crypto.Hash import keccak
    mps = {"wp": (us, wp, ora, irm, 77 * 10 ** 16), "na": (us, na, orb, irm, 915 * 10 ** 15)}
    mid = {k: "0x" + keccak.new(digest_bits=256, data=encode([u.MP], [mp])).hexdigest() for k, mp in mps.items()}
    for mp in mps.values():
        e.tx(morpho, "create((address,address,address,address,uint256))", [u.MP], [mp])
    paths = {wp: ((pool, 0, us),), na: ((nest, 4, us),)}
    for k, x in {"RELAY": e.url, "MORPHO": morpho, "PUSD": us, "WPLUME": wp, "NALPHA": na, "DECIMALS": {us: 6}, "PATHS": paths, "PRICE_POOL": pool, "EXIT": (pool, 0, wp),
                 "MULTICALL3": e.deploy("Multicall"), "SEEDS": {m: (USER,) for m in mid.values()}, "SEEDED_TO": 0, "NEAR_SEC": 0}.items():
        monkeypatch.setattr(u, k, x)
    real = u.rpc
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(10 ** 12) if m == "eth_gasPrice" else real(m, p, timeout))

    def put(which, debt, coll):
        e.tx(morpho, "put(bytes32,address,uint128,uint128)", ["bytes32", "address", "uint128", "uint128"], [bytes.fromhex(mid[which][2:]), USER, debt, coll])
    return {"e": e, "us": us, "wp": wp, "na": na, "morpho": morpho, "ora": ora, "orb": orb, "irm": irm, "pool": pool, "nest": nest, "put": put, "mps": mps,
            "bot": e.deploy("Bot", ["address", "address"], [e.admin, morpho])}


def real_send(m, r):
    e, c = m["e"], r["candidates"][0]
    data, before, usd0 = bytes.fromhex(r["intents"][0]["data"][2:]), e.bal(m["wp"], e.admin), e.bal(m["us"], e.admin)
    assert e.send(m["bot"], data, frm=e.other)["status"] == "0x0"                       # owner 以外は呼べない
    assert e.send(m["bot"], data)["status"] == "0x1"
    assert e.bal(m["wp"], e.admin) - before == c["profit"] > 0                          # 試算と同じ額の WPLUME が owner に届く
    assert e.bal(m["us"], e.admin) == usd0                                              # pUSD は 1 つも残らない（閉じ込めの確認を通る）
    assert c["net_usd"] == pytest.approx(c["profit"] / 1e18 * 0.008 - c["gas_usd"], abs=2e-5)
    assert all(e.bal(m[t], m["bot"]) == 0 for t in ("us", "wp", "na"))                  # 契約に何も残らない


@need_evm
def test_embedded_code_matches_source():
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731
    assert cut(u.RUNTIME[2:]) == cut(solc_json(UNITDIR / "live" / "Contract.sol")["MorphoPlumeLiquidator"]["bin-runtime"])


@need_evm
def test_big_wplume_debt_repays_only_what_the_thin_pool_can_take(world):
    m = world
    m["put"]("wp", 8_000 * 10 ** 6, 1_310_000 * E18)                                  # 上限 8,069：健全
    st = {}
    r = u.step(st)
    assert r["watching"] == 1 and r["liquidatable"] == 0 and r["errors"] == 0 and r["plume_usd"] == pytest.approx(0.008, rel=1e-3), r
    m["e"].tx(m["ora"], "set(uint256)", ["uint256"], [78 * 10 ** 20])                 # オラクルだけ 2.5% 下がる
    r = u.step(st)
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["part"] not in ("full", "coll") and r["positive"] == 1, r
    p = {"mp": m["mps"]["wp"], "user": USER}
    sizes = [(0, 8_000 * 10 ** 12 // d) for d in (16, 128, 256, 512, 1024, 4096)]
    many = u.simulate_many(p, sizes)
    assert many == [u.simulate(p, *x) for x in sizes]                                  # まとめて試した値は、1 本ずつ試した値と同じ（互いに影響しない）
    assert many[0] == "sim_revert_protocol" and c["profit"] >= max(v for v in many if not isinstance(v, str))
    assert u.step(st)["positive"] == 0                                                 # 同じ機会は 1 回だけ数える
    real_send(m, r)
    _rpc(m["e"].url, "anvil_mine", [hex(5)])
    st["scan_t"] = 0
    r = u.step(st)
    assert r["race_cum"]["won_race"] == 1 and r["replay_cum"]["positive"][0] == 1       # 他人の清算の再現も、1 つ前のブロックで動く
    assert u.BLOCK == ["latest"]


@need_evm
def test_nest_receipt_is_redeemed_at_the_issuer(world):
    m = world
    m["put"]("na", 12 * 10 ** 6, 11_450_000)                                           # 上限 11.975：割れている
    r = u.step({})
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["part"] == "full" and 0.015 * 12 < c["net_usd"] < 0.03 * 12, r
    real_send(m, r)
    m["put"]("na", 1_000 * 10 ** 6, 954_000_000)                                       # 発行元の現金（約 250）では全部は替えられない
    r = u.step({})
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and 0.1 < float(c["part"][2:] if c["part"].startswith("1/") else c["part"]) and c["part"] not in ("full", "coll"), r
    real_send(m, r)


@need_evm
def test_partial_fill_never_leaves_tokens_in_the_contract(world):
    m, e = world, world["e"]
    m["put"]("wp", 100 * 10 ** 6, 16_300 * E18)
    e.tx(m["ora"], "set(uint256)", ["uint256"], [78 * 10 ** 20])
    p, sh = {"mp": m["mps"]["wp"], "user": USER}, 10 * 10 ** 12
    full = u.simulate(p, 0, sh)
    e.tx(m["pool"], "setCap(uint256)", ["uint256"], [1_350 * E18])                    # 担保 約 1,377 枚のうち 1,350 枚しか売れない：残りは WPLUME のまま利益に入る
    part = u.simulate(p, 0, sh)
    assert isinstance(full, int) and isinstance(part, int) and 0.9 < part / full < 1.1
    before = e.bal(m["wp"], e.admin)
    assert e.send(m["bot"], u.liq_data(p, 0, sh, 1))["status"] == "0x1"
    assert e.bal(m["wp"], e.admin) - before == part and all(e.bal(m[t], m["bot"]) == 0 for t in ("us", "wp"))
    e.tx(m["pool"], "setCap(uint256)", ["uint256"], [1_000 * E18])                    # 返済に届かない
    assert u.simulate(p, 0, sh) == "sim_revert_swap" and e.send(m["bot"], u.liq_data(p, 0, sh, 1))["status"] == "0x0"
    m["put"]("na", 12 * 10 ** 6, 11_450_000)                                           # 出口が一部しか受け取らないと pUSD が残る → 取り消し
    q = {"mp": m["mps"]["na"], "user": USER}
    e.tx(m["pool"], "setCap(uint256)", ["uint256"], [1])
    assert u.simulate(q, 0, 12 * 10 ** 12) == "sim_revert_swap" and e.send(m["bot"], u.liq_data(q, 0, 12 * 10 ** 12, 1))["status"] == "0x0"
    e.tx(m["pool"], "setCap(uint256)", ["uint256"], [0])
    assert isinstance(u.simulate(q, 0, 12 * 10 ** 12), int)


@need_evm
def test_interest_only_crossing(world):
    m, e = world, world["e"]
    e.tx(m["irm"], "set(uint256)", ["uint256"], [10 ** 11])
    m["put"]("na", 12 * 10 ** 6, 11_475_000)                                           # 上限 12.0012…：約 1,000 秒で割れる
    r = u.step({})
    left = r["nearest"][0]["next_cross_sec"]
    assert r["liquidatable"] == 0 and 500 < left < 2_000, r
    _rpc(e.url, "evm_increaseTime", [left + 10])
    _rpc(e.url, "evm_mine", [])
    r = u.step({})
    assert r["liquidatable"] == 1 and r["candidates"][0]["by_interest"] == 1 and r["positive"] == 1, r


@need_evm
def test_bad_routes_and_low_profit_revert(world, monkeypatch):
    m, e = world, world["e"]
    m["put"]("wp", 100 * 10 ** 6, 16_300 * E18)
    e.tx(m["ora"], "set(uint256)", ["uint256"], [78 * 10 ** 20])
    p, sh, us, wp, pool = {"mp": m["mps"]["wp"], "user": USER}, 10 * 10 ** 12, m["us"], m["wp"], m["pool"]
    before, good = e.bal(us, e.admin), ((pool, 0, us),)
    got = u.simulate(p, 0, sh)
    assert e.send(m["bot"], u.liq_data(p, 0, sh, got + 1))["status"] == "0x0"          # 最低利益は、替えたあとの WPLUME で数える
    for why, (hops, ex) in {"道が無い": ((), u.EXIT), "最後が借入の通貨でない": (((pool, 0, wp),), u.EXIT), "知らない種類": (((pool, 9, us),), u.EXIT),
                            "4 段": (((pool, 0, us),) * 4, u.EXIT), "預かり証でないのに発行元へ": (((m["nest"], 4, us),), u.EXIT), "出口が違う契約": (good, (m["nest"], 0, wp))}.items():
        with monkeypatch.context() as c:
            c.setattr(u, "PATHS", {wp: hops})
            c.setattr(u, "EXIT", ex)
            assert e.send(m["bot"], u.liq_data(p, 0, sh, 1))["status"] == "0x0", why
    assert e.bal(us, e.admin) == before
    assert e.send(m["bot"], u.liq_data(p, 0, sh, got))["status"] == "0x1"


@need_evm
def test_callbacks_cannot_be_called_by_others(world):
    m, e = world, world["e"]
    e.tx(m["us"], "mint(address,uint256)", ["address", "uint256"], [m["bot"], 10 ** 9])
    a = e.deploy("Attacker")
    assert decode(["bool"] * 5, e.view(a, "hit(address)", ["address"], [m["bot"]])) == (False,) * 5
    assert e.send(a, u.sel("hit(address)") + encode(["address"], [m["bot"]]))["status"] == "0x1" and e.bal(m["us"], m["bot"]) == 10 ** 9
    assert e.send(m["bot"], u.sel("rescue(address,uint256)") + encode(["address", "uint256"], [m["us"], 1]), frm=e.other)["status"] == "0x0"


def test_gas_limits_cover_the_measured_liquidation():
    """12-23：本物の再現（ブロック 110161970・112736850）で 1,759,597・1,197,350 ガス。"""
    assert u.SIM_GAS > 2 * 1_759_597 and u.GAS_FALLBACK > 1_759_597
    assert u.SIM_BATCH * u.SIM_GAS + 1_000_000 <= 50_000_000            # 多くのノードの eth_call の上限
