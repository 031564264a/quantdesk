"""bots/fb_liq_morpho_yv_katana のテスト。前半はネットワークなし。後半は anvil に Morpho・値段の係・ERC-4626 の金庫（spUSDC・spUSDG のまね）・Uniswap v3 型のプールのまね
（contracts/test/Mocks.sol）を置き、unit.py に埋め込んだコードと、デプロイした契約の両方で、払い戻し・利益・返済・取り消しを確かめる（anvil・solc が無ければ飛ばす）。"""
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

UNIT = "fb_liq_morpho_yv_katana"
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
    for bad in ("private" + "_key", "secret", "mnemonic"):
        assert bad not in src.lower()
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    ev = "0x6badd159438c8c371d46faf4dcbe5ec34ff78f53edb39792f4649c451dd94701"
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, ev, "未確認"):
        assert key in man
    assert ev in src[:4000] and "0x5725fa5c46d5109f5fe5654c84d0ea1d37b227be" in src[:4000] and "未確認" in src[:4000]      # まねた相手と、この 2 市場の実例が未確認なこと
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["chains"] == [u.CHAIN] and cfg["args_" + u.CHAIN] == [u.MORPHO]
    assert ai_live.static_check(SOL, cfg["entry"]) == [] and ai_live.selector_of(SOL, cfg["entry"]) == "0x" + u.S_RUN.hex()
    if u.CHAIN in ai_live.CASH:                              # 12-25：katana はまだ CASH に無い（送る直前の確認の答え待ち）。足されたら、利益の通貨がその表にあること
        assert set(u.DECIMALS) <= set(ai_live.CASH[u.CHAIN]) and u.CHAIN in ai_live.NATIVE_CG
    assert all(len(m) == 66 for m in u.SEEDS) and len(u.SEEDS) == 6 and all(len(x) == 42 and x == x.lower() for us in u.SEEDS.values() for x in us)
    assert sum(len(x) for x in u.SEEDS.values()) == 6


def test_min_profit_lif_and_ladder():
    assert u.min_profit_for(1000, 100) == 500 and u.min_profit_for(1000, 500) == 750 and u.min_profit_for(1000, 5000) == 1000
    assert u.lif_of(965 * 10 ** 15) / E18 == pytest.approx(1.0106114, rel=1e-6) and u.lif_of(945 * 10 ** 15) / E18 == pytest.approx(1.0167768, rel=1e-6) and u.lif_of(10 ** 17) == 115 * 10 ** 16
    p = {"mp": [u.VBUSDC, "0xv", "0xo", "0xi", 965 * 10 ** 15], "asset": u.VBUSDC, "shares": 6 * 10 ** 18, "debt": 6_000_000 * 10 ** 6}
    full = u.ladder(p, 10_000_000 * 10 ** 6)                                       # 現金 1,000 万：借金 600 万を全部返せる
    assert full == [(0, 10 ** 15), (0, 2 * 10 ** 16), (0, 2 * 10 ** 17), (0, 10 ** 18), (0, 2 * 10 ** 18), (0, 4 * 10 ** 18), (0, 6 * 10 ** 18)]
    capped = u.ladder(p, 3_000_000 * 10 ** 6)                                      # 現金 300 万：返済は 300 万 × 0.995 ÷ 1.0106 = 約 295.4 万で頭打ち
    assert capped[:-1] == full[:5] and capped[-1][1] / 10 ** 12 == pytest.approx(3_000_000 * 0.995 / 1.0106114, rel=1e-6)
    assert u.ladder(p, 500 * 10 ** 6)[0][1] / 10 ** 12 == pytest.approx(500 * 0.995 / 1.0106114, rel=1e-6) and len(u.ladder(p, 500 * 10 ** 6)) == 1
    assert u.ladder(p, 0) == []                                                    # 現金 0：試さない
    assert u.ladder({**p, "debt": 900 * 10 ** 6, "shares": 9 * 10 ** 14}, 10 ** 13) == [(0, 9 * 10 ** 14)]


def test_cross_time():
    p = {"shares": 10 ** 15, "tba": 10 ** 9, "tbs": 10 ** 15, "rate": 10 ** 11, "last": 1000, "limit": 1_000_100_000}
    t = u.cross_in(p, 1000)
    assert 990 < t < 1010 and u.cross_in(p, 1000 + t) == 0 and u.cross_in({**p, "rate": 0}, 1000) is None
    assert u.debt_of(p["shares"], p["tba"], p["tbs"]) < p["limit"]                  # 利息なしの見方では健全


def test_cross_time_follows_collateral_growth():
    """担保の株が借金の利息より速く増えるなら、利息では割れない（12-24：X Layer の 599 万ドルの借り手。値段固定の見込みは 21 日だった）。"""
    p = {"shares": 10 ** 15, "tba": 10 ** 9, "tbs": 10 ** 15, "rate": 10 ** 11, "last": 1000, "limit": 1_000_100_000}
    fixed = u.cross_in(p, 1000)
    assert u.cross_in({**p, "grow": 1.2e-7}, 1000) is None                        # 借金は 1 秒 1e-7、担保は 1.2e-7
    slow = u.cross_in({**p, "grow": 0.5e-7}, 1000)
    assert fixed < slow < 3 * fixed                                               # 担保の伸びが半分なら、約 2 倍かかる
    st = {}
    assert u.price_growth(st, "0xm", 1000, 10 ** 36) is None                       # 記録が 6 時間たまるまでは出さない
    assert u.price_growth(st, "0xm", 1000 + u.GROW_MIN_SEC - 1, 2 * 10 ** 36) is None
    g = u.price_growth(st, "0xm", 1000 + 86400, int(1.0001 * 10 ** 36))
    assert g == pytest.approx(1e-4 / 86400, rel=1e-6)
    u.price_growth(st, "0xm", 1000 + 4 * 86400, int(1.0004 * 10 ** 36))             # 3.5 日を過ぎたら次の起点を覚える
    g = u.price_growth(st, "0xm", 1000 + 8 * 86400, int(1.0008 * 10 ** 36))         # 7 日を過ぎたら起点を入れ替える
    assert st["px_anchor"]["0xm"]["t0"] == 1000 + 4 * 86400 and g == pytest.approx((1.0008 / 1.0004 - 1) / (4 * 86400), rel=1e-6)


def test_best_size_stops_when_profit_stops_growing(monkeypatch):
    """プールの深さで頭打ち：1,000 → 2 万 → 20 万と増え、100 万で減る → 20 万で止める（その先は試さない）。"""
    p = {"mp": [u.VBUSDC, "0xv", "0xo", "0xi", 945 * 10 ** 15], "asset": u.VBUSDT, "shares": 6 * 10 ** 18, "debt": 6_000_000 * 10 ** 6, "user": "0x" + "11" * 20}
    table, asked = {1000: 10, 20_000: 200, 200_000: 1900, 1_000_000: 1500}, []

    def fake(p_, seized, shares, pool):
        asked.append(shares // 10 ** 12)
        if asked[-1] not in table:
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + u.sel("RedeemFailed()").hex()})
        return table[asked[-1]]
    monkeypatch.setattr(u, "simulate", fake)
    kinds = {}
    assert u.best_size(p, "0xpool", 10 ** 14, kinds) == (1900, 0, 2 * 10 ** 17, 4) and asked == [1000, 20_000, 200_000, 1_000_000]
    table.clear()
    asked.clear()
    assert u.best_size(p, "0xpool", 10 ** 14, kinds) is None and kinds == {"sim_revert_redeem": 7} and len(asked) == 7      # 全部の刻みが取り消し


def test_hot_and_cold_borrowers():
    m, m2, m3, a, b, c = "0x" + "aa" * 32, "0x" + "bb" * 32, "0x" + "cc" * 32, "0x" + "01" * 20, "0x" + "02" * 20, "0x" + "03" * 20
    st = {"users": {m: [a, b, c], m2: [a], m3: [a]}, "hf": {a + m: 1.05, b + m: 1.8}, "assets": {m: u.VBUSDT, m2: u.VBUSDC, m3: "0xunknown"}, "seed_n": 5}
    ps = {m: [u.VBUSDC, "0xc", "0xo", "0xi", 1], m2: ["0xother", "0xc", "0xo", "0xi", 1], m3: [u.VBUSDC, "0xc", "0xo", "0xi", 1]}      # 借入が USDC でない市場・中身の桁を知らない金庫は見ない
    pairs = u.pairs_of(st, ps, False)
    assert [x for x in pairs if x[0] in (m, m2, m3)] == [(m, a), (m, b), (m, c)]
    assert [x for x in u.pairs_of(st, ps, True) if x[0] == m] == [(m, a), (m, c)]    # 健全度 1.1 未満と、まだ読んでいない人だけ


def test_logs_are_asked_for_the_two_markets_only(monkeypatch):
    asked = []
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: asked.append(p[0]["topics"]) or [])
    u.scan({}, u.SEEDED_TO + 500, {"fail_kind": {}, "errors": 0})
    u.scan_back({}, {"fail_kind": {}, "errors": 0})
    assert asked == [[[u.T_BORROW, u.T_LIQ], list(u.SEEDS)], [u.T_BORROW, list(u.SEEDS)]]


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


def test_new_seeds_reach_a_running_state():
    m = next(iter(u.SEEDS))
    st = {"users": {m: ["0x" + "11" * 20]}}
    assert set(u.known(st)) == set(u.SEEDS) and set(u.SEEDS[m]) | {"0x" + "11" * 20} == set(st["users"][m])


def test_event_topics_are_the_real_ones():
    """12-23 に公開ノードがこの topic で Borrow を返した（X Layer も同じ印）。Liquidate は X Layer の 0xca3a2de7… で読んだ形。"""
    assert u.T_BORROW == "0x570954540bed6b1304a87dfe815a5eda4a648f7097a16240dcd85c9b5fd42a43"
    assert u.T_LIQ == "0xa4946ede45d0c6f06a0f5ce92c9ad3b4751452d2fe0e25010783bcab57a67e41"


def test_judge():
    st = {"first_block": 10, "watched": ["am", "bm"], "episodes": {"am": {"block": 90, "net_usd": 1.0}}, "sent": {"am": {"t": 0}}}
    res = {"fail_kind": {}, "errors": 0}
    u.judge(st, [(100, "0x1", "0xz", "am"), (101, "0x2", "0xz", "bm"), (102, "0x3", "0xz", "cm")], res)
    assert st["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 1} and res["fail_kind"] == {"race_lost": 1} and st["episodes"] == {} and st["sent"] == {}


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts["Bot"] = solc_json(UNITDIR / "live" / "Contract.sol")["MorphoVaultLiquidator"]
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


USER, USER2 = "0x" + "77" * 20, "0x" + "88" * 20
M6 = 10 ** 6
LIF_A, LIF_B = 1 / (1 - 0.3 * 0.035), 1 / (1 - 0.3 * 0.055)


@pytest.fixture
def world(anvil, monkeypatch):
    """USDC・USDG のまね、金庫 vA（中身 USDC）・vB（中身 USDG）。どちらも株 1 = 1.01。値段の係は金庫の率と同じ（本物と同じ）。USDG/USDC のプールは 1:1。
    市場 A＝lltv 0.965（担保 vA）、市場 B＝lltv 0.945（担保 vB）。金庫の手元の現金は 1,000 万ずつ。"""
    e = anvil
    us, ug = (e.deploy("Token") for _ in range(2))
    va, vb = e.deploy("Vault", ["address"], [us]), e.deploy("Vault", ["address"], [ug])
    morpho, ora, irm, fac = e.deploy("MockMorpho"), e.deploy("Oracle"), e.deploy("Irm"), e.deploy("Factory")
    a, b = sorted((us, ug))
    pool = e.deploy("MockPool", ["address", "address", "uint256", "uint256"], [a, b, 1, 1])
    e.tx(fac, "add(address,address,uint24,address)", ["address", "address", "uint24", "address"], [ug, us, 100, pool])
    for t, who, amt in ((us, pool, 10 ** 30), (ug, pool, 10 ** 30), (us, va, 10_000_000 * M6), (ug, vb, 10_000_000 * M6), (va, morpho, 10 ** 30), (vb, morpho, 10 ** 30)):
        e.tx(t, "mint(address,uint256)", ["address", "uint256"], [who, amt])
    for v in (va, vb):
        e.tx(v, "setRate(uint256)", ["uint256"], [1_010_000])
    e.tx(ora, "set(uint256)", ["uint256"], [101 * 10 ** 34])
    mpa, mpb = (us, va, ora, irm, 965 * 10 ** 15), (us, vb, ora, irm, 945 * 10 ** 15)
    from Crypto.Hash import keccak
    mida, midb = ("0x" + keccak.new(digest_bits=256, data=encode([u.MP], [x])).hexdigest() for x in (mpa, mpb))
    for x in (mpa, mpb):
        e.tx(morpho, "create((address,address,address,address,uint256))", [u.MP], [x])
    for k, x in {"RELAY": e.url, "MORPHO": morpho, "VBUSDC": us, "VBUSDT": ug, "PRICE_POOL": "0x" + "99" * 20, "DECIMALS": {us: 6}, "ASSET_DEC": {us: 6, ug: 6}, "FACTORY": fac,
                 "MULTICALL3": e.deploy("Multicall"), "SEEDS": {mida: (USER,), midb: (USER2,)}, "SEEDED_TO": 0, "NEAR_SEC": 0, "FULL_EVERY_SEC": 0}.items():
        monkeypatch.setattr(u, k, x)
    real = u.rpc
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(5 * 10 ** 7) if m == "eth_gasPrice" else real(m, p, timeout))

    def put(debt, coll, who=USER, m=mida):
        e.tx(morpho, "put(bytes32,address,uint128,uint128)", ["bytes32", "address", "uint128", "uint128"], [bytes.fromhex(m[2:]), who, debt, coll])
    return {"e": e, "us": us, "ug": ug, "va": va, "vb": vb, "morpho": morpho, "ora": ora, "irm": irm, "pool": pool, "put": put, "mida": mida, "midb": midb, "mpa": mpa, "mpb": mpb,
            "bot": e.deploy("Bot", ["address", "address"], [e.admin, morpho])}


@need_evm
def test_embedded_code_matches_source():
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731
    assert cut(u.RUNTIME[2:]) == cut(solc_json(UNITDIR / "live" / "Contract.sol")["MorphoVaultLiquidator"]["bin-runtime"])


@need_evm
def test_market_a_redeem_only_full_repay_and_real_send(world):
    m, e = world, world["e"]
    m["put"](970_000 * M6, 1_000_000 * M6)                                          # 担保 101 万ドル × 0.965 = 上限 974,650：健全
    st = {}
    r = u.step(st)
    assert r["watching"] == 1 and r["liquidatable"] == 0 and r["errors"] == 0 and "intents" not in r, r
    assert r["nearest"][0]["hf"] == pytest.approx(974_650 / 970_000, rel=1e-4) and r["vault_cash_usd"] == {m["mida"][:10]: 10_000_000.0, m["midb"][:10]: 10_000_000.0}
    m["put"](5_000 * M6, 0)                                                         # 借金 975,000：割れた（値段は金庫の率のまま）
    r = u.step(st)
    c = r["candidates"][0]
    # 975,000 を返す → 株を 975,000 × 1.0106 ÷ 1.01 受け取り → redeem で 975,000 × 1.0106 USDC。刻み（1,000・2 万・20 万）より全部がいちばん残る
    assert c["result"] == "sim_ok" and c["part"] == 1.0 and c["hops"] == 0 and c["sims"] == 4 and c["profit"] / 1e6 == pytest.approx(975_000 * (LIF_A - 1), rel=1e-4), r
    assert c["cash_usd"] == 10_000_000.0 and r["positive"] == r["sim_positive_step"] == 1 and len(r["intents"]) == 1
    r2 = u.step(st)
    assert r2["positive"] == 0 and r2["sim_positive_now"] == 1 and "intents" not in r2  # 同じ機会は 1 回だけ数え、同じ状況の依頼は出し直さない
    data, before = bytes.fromhex(r["intents"][0]["data"][2:]), e.bal(m["us"], e.admin)
    assert e.send(m["bot"], data, frm=e.other)["status"] == "0x0"                       # owner 以外は呼べない
    assert e.send(m["bot"], data)["status"] == "0x1"
    assert e.bal(m["us"], e.admin) - before == c["profit"]                             # 利益は借入の通貨で owner へ
    assert e.bal(m["us"], m["bot"]) == e.bal(m["va"], m["bot"]) == e.bal(m["ug"], m["bot"]) == 0     # 契約には何も残らない（金庫の株も）
    assert e.bal(m["us"], m["morpho"]) == pytest.approx(975_000 * M6, abs=2)           # Morpho に返済が入った
    assert e.bal(m["us"], m["va"]) == pytest.approx((10_000_000 - 975_000 * LIF_A) * M6, rel=1e-6)   # 金庫の現金が払い戻しの分だけ減った
    assert e.send(m["bot"], data)["status"] == "0x0"                                    # 2 回目は借金が無いので取り消し
    _rpc(e.url, "anvil_mine", [hex(5)])                                               # ログは先頭から数ブロック遅れて読む
    st["scan_t"] = 0
    r = u.step(st)
    assert r["race_cum"]["won_race"] == 1 and r["watching"] == 0                        # ログから清算を読んで数える


@need_evm
def test_market_b_redeem_then_swap_and_thin_pool(world):
    m, e = world, world["e"]
    m["put"](955_000 * M6, 1_000_000 * M6, USER2, m["midb"])                        # 上限 954,450：割れている
    st = {}
    r = u.step(st)
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["part"] == 1.0 and c["hops"] == 1 and c["profit"] / 1e6 == pytest.approx(955_000 * (LIF_B - 1), rel=1e-4), r     # redeem → USDG → USDC（1:1）
    e.tx(m["pool"], "cap(uint256)", ["uint256"], [300_000 * M6])                       # プールが 30 万しか売れない：20 万の刻みで取る
    r = u.step({})
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["part"] == pytest.approx(200 / 955, abs=2e-3) and c["profit"] / 1e6 == pytest.approx(200_000 * (LIF_B - 1), rel=1e-4), r
    before = e.bal(m["us"], e.admin)
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1" and e.bal(m["us"], e.admin) - before == c["profit"]
    assert e.bal(m["us"], m["bot"]) == e.bal(m["vb"], m["bot"]) == e.bal(m["ug"], m["bot"]) == 0     # 株も USDG も残らない
    assert u.step({})["liquidatable"] == 0                                          # 一部の清算で健全に戻る（おまけ 1.68% < 1 ÷ lltv − 1）。残りは次に割れた時
    m["put"](10_000 * M6, 0, USER2, m["midb"])                                      # もう一度割れた
    e.tx(m["pool"], "cap(uint256)", ["uint256"], [10 * M6])
    r = u.step({})
    assert r["candidates"][0]["result"] == "sim_revert_swap" and r["positive"] == 0 and "intents" not in r


@need_evm
def test_leftover_usdg_reverts(world):
    """本物のプールは値段の限りで止まり、売り残しが出る。返済には足りても、USDG が契約に残る形は取り消す。"""
    m, e = world, world["e"]
    m["put"](955_000 * M6, 1_000_000 * M6, USER2, m["midb"])
    e.tx(m["pool"], "cap(uint256)", ["uint256"], [960_000 * M6])                       # 受け取る USDG は約 971,022。96 万だけ売れて、返済 955,000 には足りる
    e.tx(m["pool"], "setPartial(bool)", ["bool"], [True])
    p = {"mp": m["mpb"], "user": USER2}
    data = u.liq_data(p, 0, 955_000 * M6 * M6, m["pool"], 1)
    with pytest.raises(RuntimeError) as x:
        _rpc(e.url, "eth_call", [{"from": e.admin, "to": m["bot"], "data": "0x" + data.hex()}, "latest"])
    assert u.sel("Leftover(address,uint256)").hex() in str(x.value)
    before, coll = e.bal(m["us"], e.admin), e.bal(m["vb"], m["morpho"])
    assert e.send(m["bot"], data)["status"] == "0x0"
    assert e.bal(m["us"], e.admin) == before and e.bal(m["vb"], m["morpho"]) == coll and e.bal(m["ug"], m["bot"]) == 0
    e.tx(m["pool"], "cap(uint256)", ["uint256"], [2 ** 255])
    assert e.send(m["bot"], data)["status"] == "0x1" and e.bal(m["ug"], m["bot"]) == 0 and e.bal(m["us"], e.admin) > before
    # 道の指定の誤り：中身が USDC の金庫にプールを付ける・中身が USDG の金庫にプールを付けない
    assert e.send(m["bot"], u.liq_data({"mp": m["mpa"], "user": USER}, 0, 1, m["pool"], 1))["status"] == "0x0"
    assert e.send(m["bot"], u.liq_data(p, 0, 1, u.ZERO, 1))["status"] == "0x0"


@need_evm
def test_vault_cash_caps_the_size_and_short_cash_reverts(world, monkeypatch):
    m, e = world, world["e"]
    m["put"](19_500_000 * M6, 20_000_000 * M6)                                      # 借金 1,950 万（上限 1,949.3 万）。金庫の現金は 1,000 万
    st = {}
    r = u.step(st)
    c = r["candidates"][0]
    cap = 10_000_000 * u.CASH_KEEP / LIF_A                                            # 返済の頭打ち：約 984.6 万
    assert c["result"] == "sim_ok" and c["part"] == pytest.approx(cap / 19_500_000, abs=2e-3) and c["profit"] / 1e6 == pytest.approx(cap * (LIF_A - 1), rel=1e-4), r
    p = {"mp": m["mpa"], "user": USER}
    full = u.liq_data(p, 0, 19_500_000 * M6 * M6, u.ZERO, 1)
    before, coll, cash = e.bal(m["us"], e.admin), e.bal(m["va"], m["morpho"]), e.bal(m["us"], m["va"])
    assert e.send(m["bot"], full)["status"] == "0x0"                                    # 全部は金庫の現金が足りない → 取り消し。何も動かない
    assert e.bal(m["us"], e.admin) == before and e.bal(m["va"], m["morpho"]) == coll and e.bal(m["us"], m["va"]) == cash and e.bal(m["va"], m["bot"]) == 0
    kinds = {}
    assert u.try_sim({**p, "mp": list(m["mpa"])}, 0, 19_500_000 * M6 * M6, u.ZERO, kinds) is None and kinds == {"sim_revert_redeem": 1}
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1" and e.bal(m["us"], e.admin) - before == c["profit"]
    assert e.bal(m["us"], m["va"]) == pytest.approx(10_000_000 * (1 - u.CASH_KEEP) * M6, rel=1e-3)     # 金庫の現金は余裕の分（0.5%）だけ残る
    assert u.step(st)["liquidatable"] == 0                                          # 一部の清算で健全に戻った
    m["put"](300_000 * M6, 0)                                                       # もう一度割れた
    r = u.step(st)                                                                    # 現金 5 万の中で：持分が変わったので依頼を出し直す
    c2 = r["candidates"][0]
    assert c2["result"] == "sim_ok" and c2["cash_usd"] == pytest.approx(50_000, rel=1e-3) and c2["profit"] / 1e6 == pytest.approx(50_000 * u.CASH_KEEP / LIF_A * (LIF_A - 1), rel=1e-3) and len(r["intents"]) == 1
    for cash, result, kind in ((lambda ps: {x: 0 for x in ps}, "vault_no_cash", "vault_no_cash"), (lambda ps: {}, "cash_unread", "rpc_denied")):      # 現金が 0・読めない：試算しない（12-27：理由を分けた）
        monkeypatch.setattr(u, "vault_cash", lambda state, ps, cash=cash: cash(ps))
        r = u.step({})
        assert r["candidates"][0]["result"] == result and r["fail_kind"] == {kind: 1} and "intents" not in r and r["positive"] == 0


@need_evm
def test_not_enough_profit_reverts_and_dust_is_skipped(world, monkeypatch):
    m, e = world, world["e"]
    m["put"](975_000 * M6, 1_000_000 * M6)
    p = {"mp": m["mpa"], "user": USER}
    before, coll = e.bal(m["us"], e.admin), e.bal(m["va"], m["morpho"])
    assert e.send(m["bot"], u.liq_data(p, 0, 975_000 * M6 * M6, u.ZERO, 10 ** 12))["status"] == "0x0"      # 最低利益（100 万ドル）に届かなければ全部取り消し
    assert e.bal(m["us"], e.admin) == before and e.bal(m["va"], m["morpho"]) == coll and e.bal(m["va"], m["bot"]) == 0
    kinds = {}
    with pytest.raises(u.RpcError) as x:
        u.rpc("eth_call", [{"from": e.admin, "to": m["bot"], "data": "0x" + u.liq_data(p, 0, 975_000 * M6 * M6, u.ZERO, 10 ** 12).hex()}, "latest"])
    assert u.REVERTS[x.value.data[:10]] == "sim_negative"
    monkeypatch.setattr(u, "MIN_NET_USD", 10 ** 6)                                    # ガスの後で足りなければ依頼を出さない
    r = u.step({})
    assert r["candidates"][0]["result"] == "sim_ok" and "intents" not in r and r["positive"] == 0 and r["fail_kind"] == {"dust_skipped": 1}


@need_evm
def test_interest_only_crossing(world):
    m, e = world, world["e"]
    e.tx(m["irm"], "set(uint256)", ["uint256"], [10 ** 11])                            # 1 秒 1e-7
    m["put"](974_557 * M6, 1_000_000 * M6)                                          # 上限 974,650：約 950 秒で割れる
    r = u.step({})
    left = r["nearest"][0]["next_cross_sec"]
    assert r["liquidatable"] == 0 and 900 < left < 1000, r
    _rpc(e.url, "evm_increaseTime", [left - 20])
    _rpc(e.url, "evm_mine", [])
    assert u.step({})["liquidatable"] == 0
    _rpc(e.url, "evm_increaseTime", [30])
    _rpc(e.url, "evm_mine", [])
    r = u.step({})
    c = r["candidates"][0]
    assert r["liquidatable"] == 1 and c["by_interest"] == 1 and c["result"] == "sim_ok" and r["positive"] == 1, r
    assert c["profit"] / 1e6 == pytest.approx(974_650 * (LIF_A - 1), rel=1e-3)         # 値段が動かず利息だけで割れた時の利益＝おまけの分（1.06%）


@need_evm
def test_callbacks_cannot_be_called_by_others(world):
    m, e = world, world["e"]
    e.tx(m["us"], "mint(address,uint256)", ["address", "uint256"], [m["bot"], 10 ** 9])
    a = e.deploy("Attacker")
    assert decode(["bool", "bool", "bool"], e.view(a, "hit(address)", ["address"], [m["bot"]])) == (False, False, False)
    assert e.send(a, u.sel("hit(address)") + encode(["address"], [m["bot"]]))["status"] == "0x1" and e.bal(m["us"], m["bot"]) == 10 ** 9
    # 清算の最中（active = 1・いまのプール = pool）に、別の番地が呼び返しを叩いても通らない。清算そのものは成功する
    e.tx(m["pool"], "setSpy(address)", ["address"], [a])
    m["put"](955_000 * M6, 1_000_000 * M6, USER2, m["midb"])
    r = u.step({})
    before = e.bal(m["us"], e.admin)
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1"
    assert u.word(e.view(m["pool"], "leaked()")) == 0 and u.word(e.view(m["pool"], "spy()")) == int(a, 16)
    assert e.bal(m["us"], e.admin) - before == r["candidates"][0]["profit"] + 10 ** 9   # 置いてあった分も owner に戻る。ほかへは出ない
    assert e.bal(m["us"], a) == e.bal(m["ug"], a) == e.bal(m["vb"], a) == 0


def test_scan_back_learns_relay_limit_and_pauses_without_archive(monkeypatch):
    """12-23：中継は「needs more than 40 chunks of N」と断る。上限 40×N を覚えて、広げて断られるのを繰り返さない。古いログを持たない提供元では、さかのぼりだけ休む。"""
    asked, mode = [], {"m": "limit"}

    def rpc(method, p, timeout=20):
        f, to = int(p[0]["fromBlock"], 16), int(p[0]["toBlock"], 16)
        asked.append(to - f + 1)
        if mode["m"] == "archive":
            raise u.RpcError({"code": -32602, "message": "Archive requests require a personal token."})
        if to - f + 1 > 2000:
            raise u.RpcError({"code": -32005, "message": "log range %d needs more than 40 chunks of 50; ask for a smaller range" % (to - f + 1)})
        return []
    monkeypatch.setattr(u, "rpc", rpc)
    st, res = {}, {"fail_kind": {}, "errors": 0}
    top = u.SEEDED_TO - 1
    u.scan_back(st, res)                                         # 1 回目は断られる → 上限 2,000 を覚える（エラーに数えない）
    assert st["back_cap"] == 2000 and st["back_chunk"] == 2000 and st["back"] == top and res["errors"] == 0 and res["fail_kind"] == {}
    for _ in range(3):
        u.scan_back(st, res)                                     # 以後は 2,000 のまま進み、断られない
    assert asked[1:] == [2000, 2000, 2000] and st["back"] == top - 6000 and st["back_chunk"] == 2000 and res["errors"] == 0
    mode["m"] = "archive"
    u.scan_back(st, res)                                         # 古いログが無い → 休む。エラーに数えず、位置も動かさない
    assert st["back"] == top - 6000 and st["back_pause_until"] > u.time.time() + 1700 and res["errors"] == 0 and "back_paused" in res
    n = len(asked)
    u.scan_back(st, res)                                         # 休みの間は聞かない
    assert len(asked) == n


def test_step_walks_back_many_chunks_but_stops_when_stuck(monkeypatch):
    """1 回のログ読みで BACK_STEPS 区間まで続けてさかのぼる。進まなければすぐ止まる。"""
    n = []
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(u.SEEDED_TO + 10))
    monkeypatch.setattr(u, "scan", lambda *a: [])
    monkeypatch.setattr(u, "load_markets", lambda *a: {})
    monkeypatch.setattr(u, "scan_back", lambda st, res: (n.append(1), st.update(back=u.SEEDED_TO - 1000 * len(n) if len(n) < 5 else st["back"])))
    u.step({})
    assert len(n) == 5
    n.clear()
    monkeypatch.setattr(u, "scan_back", lambda st, res: (n.append(1), st.update(back=u.SEEDED_TO - 1000 * len(n))))
    u.step({})
    assert len(n) == u.BACK_STEPS


def test_okb_price_reads_the_pool_and_falls_back(monkeypatch):
    """USDC（6 桁）/WOKB（18 桁）の slot0 からドルを出す。USDC の番地の方が小さいので token0。読めない・おかしい値は高めの固定値。"""
    assert u.VBUSDC < u.VBETH
    want = 1565.12
    raw = 10 ** 12 / want                                         # WOKB の最小単位 / USDC の最小単位
    word = hex(int(raw ** 0.5 * 2 ** 96))[2:].rjust(64, "0")
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: "0x" + word + "0" * 384)
    st = {}
    assert u.eth_usd(st, 1000.0) == pytest.approx(want, rel=1e-6)
    monkeypatch.setattr(u, "rpc", lambda *a, **k: "0x")
    assert u.eth_usd(st, 1100.0) == pytest.approx(want, rel=1e-6)    # 10 分は覚えた値
    assert u.eth_usd(st, 5000.0) == u.GAS_USD_FALLBACK and u.eth_usd({}, 1.0) == u.GAS_USD_FALLBACK


def test_okb_price_reads_the_pool_and_falls_back(monkeypatch):
    """USDC（6 桁）/WOKB（18 桁）の slot0 からドルを出す。USDC の番地の方が小さいので token0。読めない・おかしい値は高めの固定値。"""
    assert u.VBUSDC < u.VBETH
    want = 1565.12
    raw = 10 ** 12 / want                                         # WOKB の最小単位 / USDC の最小単位
    word = hex(int(raw ** 0.5 * 2 ** 96))[2:].rjust(64, "0")
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: "0x" + word + "0" * 384)
    st = {}
    assert u.eth_usd(st, 1000.0) == pytest.approx(want, rel=1e-6)
    monkeypatch.setattr(u, "rpc", lambda *a, **k: "0x")
    assert u.eth_usd(st, 1100.0) == pytest.approx(want, rel=1e-6)    # 10 分は覚えた値
    assert u.eth_usd(st, 5000.0) == u.GAS_USD_FALLBACK and u.eth_usd({}, 1.0) == u.GAS_USD_FALLBACK


def test_ladder_caps_by_redeemable_shares_when_the_vault_reports_them():
    """Yearn の金庫は手元の現金が 0 でも払い戻せる。maxRedeem(Morpho) の株 × 値段の係の値 ÷ おまけ が返済の上限（中身が ETH の金庫でも同じ式）。"""
    lltv = 86 * 10 ** 16
    lif = u.lif_of(lltv)
    px = 1_565 * 10 ** 24                                           # 18 桁の株 1 枚 = 1,565 vbUSDC（6 桁）：1565e6 × 1e36 ÷ 1e18
    p = {"mp": [u.VBUSDC, "0xv", "0xo", "0xi", lltv], "asset": u.VBETH, "shares": 50_000 * 10 ** 12, "debt": 50_000 * 10 ** 6, "px": px, "max_shares": 10 * E18}
    cap = int(10 * E18 * u.CASH_KEEP) * px // 10 ** 36 * E18 // lif     # 約 14,919 ドル
    out = u.ladder(p, 0)                                            # 手元の現金（第 2 引数）は 0 でもよい
    assert 14_800 * 10 ** 6 < cap < 15_000 * 10 ** 6 and out[0] == (0, 50_000 * 10 ** 12 * 1_000 // 50_000) and out[-1] == (0, p["shares"] * cap // p["debt"])
    assert [s for s in out[:-1]] == [(0, 10 ** 15)]                 # 2 万ドルの刻みは上限を超えるので試さない
    assert u.ladder({**p, "max_shares": 0}, 10 ** 30) == []         # 払い戻せる株が 0：手元の現金があるように見えても試さない
    assert u.ladder({**p, "max_shares": 1_000 * E18}, 0)[-1] == (0, p["shares"])     # 足りる時は全部


def test_vault_cash_prefers_max_withdraw_and_falls_back_to_idle_balance(monkeypatch):
    m1, m2, m3 = "0x" + "a1" * 32, "0x" + "a2" * 32, "0x" + "a3" * 32
    ps = {m1: [u.VBUSDT, "0x" + "c1" * 20], m2: [u.VBUSDC, "0x" + "c2" * 20], m3: [u.VBUSDC, "0x" + "c3" * 20]}
    st = {"assets": {m1: u.VBUSDC, m2: u.VBETH, m3: "0xunknown"}, "max_shares": {m2: 7}}
    w = lambda x: x.to_bytes(32, "big")  # noqa: E731
    asked = []

    def fake(calls):
        asked.extend(calls)
        return [w(0), w(866_975 * 10 ** 6), w(840_949 * 10 ** 6),          # m1：手元 0・maxWithdraw・maxRedeem
                w(5 * E18), None, None]                                    # m2：maxWithdraw を持たない金庫 → 手元の現金
    monkeypatch.setattr(u, "multicall", fake)
    assert u.vault_cash(st, ps) == {m1: 866_975 * 10 ** 6, m2: 5 * E18} and st["max_shares"] == {m1: 840_949 * 10 ** 6}     # m2 の古い株の上限は消す。m3 は中身を知らないので読まない
    assert len(asked) == 6 and asked[1] == (ps[m1][1], u.S_MAXW + u.pad(u.MORPHO)) and asked[2] == (ps[m1][1], u.S_MAXR + u.pad(u.MORPHO))
    assert u.vault_cash({"assets": {}}, ps) == {}
