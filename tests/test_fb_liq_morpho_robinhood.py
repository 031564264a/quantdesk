"""bots/fb_liq_morpho_robinhood のテスト。前半はネットワークなし。後半は anvil に Morpho・オラクル・Uniswap v3 型のプール（2 段・3 段の売り）のまね（contracts/test/Mocks.sol）を置き、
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

UNIT = "fb_liq_morpho_robinhood"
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
SOL = (UNITDIR / "contracts" / "MorphoLiquidator.sol").read_text(encoding="utf-8")


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """テストは Morpho の API に出ない（名簿の読みは空の答えに差し替える）。"""
    monkeypatch.setattr(u, "api_post", lambda q, v: {"marketPositions": {"items": []}})      # 12-27：一覧の無い {} は失敗に数えるので、0 人の答えにした


def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == [] and 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN and "8545/live" not in src
    for bad in ("private" + "_key", "secret", "mnemonic"):
        assert bad not in src.lower()
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    ev = ("0x332039a7ec61f2c6bd848b48c3c3efd1f25aa425ca26a03282f5b8cd759d0eac", "0x54d2358f668e1b4247804df878f0dfe3ab50517274a2909feb9b0e281388cddb")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN) + ev:
        assert key in man
    head = src[:src.index('"""', 3)]
    assert all(x in head for x in ev) and "0x7e7e5a5643123e8f343dc5bf7faba990769a9f67" in head
    for line in ("期待値：", "うまくいっている印：", "だめな印：", "待っている出来事："):          # earner.md 0c の 4 行
        assert line in head
    # paper のみ：live/ は無く、依頼（intents）も出さない。借入の USDG は送る係の CASH（robinhood は WETH だけ）に無い
    assert not (UNITDIR / "live").exists() and '"intents"' not in src and "純益は未確認" in head
    assert u.USDG not in ai_live.CASH.get(u.CHAIN, {}) and ai_live.selector_of(SOL, "liquidate") == "0x" + u.S_RUN.hex()
    assert all(len(m) == 66 and m == m.lower() for m in u.SEEDS) and len(u.SEEDS) == 23 and all(us == () for us in u.SEEDS.values())
    assert set(u.GROW_MARKETS) <= set(u.SEEDS) and u.CHAIN_ID == 4663 and u.BACK_FLOOR < u.SEEDED_TO


def test_contract_is_the_live_one_unchanged():
    base = (ROOT / "live/bots/liq_morpho_base/contracts/src/MorphoLiquidator.sol").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert SOL.replace("\r\n", "\n") == base


OLD_LADDER = (50, 150, 400, 1000, 2500, 6000)


def test_min_profit_and_ladder(monkeypatch):
    assert u.min_profit_for(1000, 100) == 500 and u.min_profit_for(1000, 500) == 750 and u.min_profit_for(1000, 5000) == 1000
    q = {"mp": [u.USDG], "shares": 10 ** 17, "debt": 100_000 * 10 ** 6, "coll": 5}
    assert u.ladder(q) == [(0, 5 * 10 ** 13), (0, 25 * 10 ** 13), (0, 10 ** 15), (0, 5 * 10 ** 15), (0, 2 * 10 ** 16), (0, 6 * 10 ** 16), (0, 10 ** 17), (5, 0)]     # 50・250・1,000・5,000・2 万・6 万ドル → 全部 → 担保を全部
    monkeypatch.setattr(u, "LADDER_USD", OLD_LADDER)
    p = {"mp": [u.USDG], "shares": 10 ** 15, "debt": 1000 * 10 ** 6, "coll": 5}
    assert u.ladder(p) == [(0, 5 * 10 ** 13), (0, 15 * 10 ** 13), (0, 4 * 10 ** 14), (0, 10 ** 15), (5, 0)]      # 50・150・400 ドル → 全部 → 担保を全部
    assert u.ladder({**p, "debt": 40 * 10 ** 6}) == [(0, 10 ** 15), (5, 0)]


def test_cross_time():
    p = {"shares": 10 ** 15, "tba": 10 ** 9, "tbs": 10 ** 15, "rate": 10 ** 11, "last": 1000, "limit": 1_000_100_000}
    t = u.cross_in(p, 1000)
    assert 990 < t < 1010 and u.cross_in(p, 1000 + t) == 0 and u.cross_in({**p, "rate": 0}, 1000) is None
    assert u.debt_of(p["shares"], p["tba"], p["tbs"]) < p["limit"]                  # 利息なしの見方では健全


def test_cross_time_follows_vault_share_growth():
    """12-24：金庫の株が担保の 2 市場だけ、担保の値段の伸びを割れる時刻の見込みに入れる（前は値段固定で 599 万ドルの借り手が「約 21 日後」と出ていた）。"""
    p = {"shares": 10 ** 15, "tba": 10 ** 9, "tbs": 10 ** 15, "rate": 10 ** 11, "last": 1000, "limit": 1_000_100_000}
    fixed = u.cross_in(p, 1000)
    assert u.cross_in({**p, "grow": None}, 1000) == fixed
    assert u.cross_in({**p, "grow": 1.2e-7}, 1000) is None                        # 借金は 1 秒 1e-7、担保は 1.2e-7 ＝割れない
    assert u.cross_in({**p, "grow": 0.5e-7}, 1000) > fixed * 1.5                  # 担保の方が遅ければ、割れる時刻は延びる
    st, m = {}, u.GROW_MARKETS[0]
    assert u.price_growth(st, m, 1000, 10 ** 36) is None                          # 記録が 6 時間たまるまでは出さない
    assert u.price_growth(st, m, 1000 + u.GROW_MIN_SEC - 1, 2 * 10 ** 36) is None
    g = u.price_growth(st, m, 1000 + 86400, int(1.0001 * 10 ** 36))
    assert abs(g - 0.0001 / 86400) < 1e-12
    assert u.price_growth(st, m, 1000 + 2 * 86400, int(0.9999 * 10 ** 36)) == 0.0   # 下がって見えたら伸び 0（値段固定と同じ）
    assert len(u.GROW_MARKETS) == 1 and all(len(x) == 66 for x in u.GROW_MARKETS)


def test_best_size_stops_when_profit_stops_growing(monkeypatch):
    """プールの深さで頭打ち：50 → 150 → 400 と増え、1000 で減る → 400 で止める（1000 より先は試さない）。最後にほかの道も同じ大きさで比べる。"""
    monkeypatch.setattr(u, "LADDER_USD", OLD_LADDER)
    p = {"mp": [u.USDG], "shares": 10 ** 16, "debt": 10_000 * 10 ** 6, "coll": 7, "user": "0x" + "11" * 20}
    table = {("a", 50): 10, ("b", 50): 5, ("a", 150): 30, ("a", 400): 60, ("a", 1000): 40, ("b", 400): 70}
    asked = []

    def fake(p_, seized, shares, route):
        asked.append((route[0], shares * 10_000 // 10 ** 16))
        if asked[-1] not in table:
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + u.sel("SwapShort(uint256,uint256)").hex()})
        return table[asked[-1]]
    monkeypatch.setattr(u, "simulate", fake)
    kinds = {}
    best = u.best_size(p, [["a"], ["b"]], kinds)
    assert best[0] == 70 and best[2] == 4 * 10 ** 14 and best[3] == ["b"] and best[4] == len(asked) == 7
    assert asked == [("a", 50), ("b", 50), ("a", 150), ("a", 400), ("a", 1000), ("b", 400), ("b", 1000)]      # 12-27：比べて勝った b は、続きの大きさも試す
    asked.clear()
    kinds.clear()
    assert u.best_size(p, [["c"]], kinds) is None and kinds["sim_revert_swap"] == 2   # 売れない：いちばん小さい刻みと、担保を全部取る形だけ試して止める


def test_hot_and_cold_borrowers():
    m, a, b, c = "0x" + "aa" * 32, "0x" + "01" * 20, "0x" + "02" * 20, "0x" + "03" * 20
    st = {"users": {m: [a, b, c], "0x" + "bb" * 32: [a]}, "hf": {a + m: 1.05, b + m: 1.8}}
    ps = {m: [u.USDG, "0xc", "0xo", "0xi", 1], "0x" + "bb" * 32: ["0xother", "0xc", "0xo", "0xi", 1]}      # 借入が USDC でない市場は見ない
    assert u.pairs_of(st, ps, False) == [(m, a), (m, b), (m, c)]
    assert u.pairs_of(st, ps, True) == [(m, a), (m, c)]                              # 健全度 1.1 未満と、まだ読んでいない人だけ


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


def test_scan_back_walks_down_and_shrinks(monkeypatch):
    m, a = "0x" + "cc" * 32, "0x" + "44" * 20
    t = lambda x: "0x" + u.pad(x).hex()  # noqa: E731
    asked = []
    monkeypatch.setattr(u, "BACK_CHUNK", 4_000)
    monkeypatch.setattr(u, "BACK_MIN", 100)

    def rpc(method, p, timeout=20):
        f, to = int(p[0]["fromBlock"], 16), int(p[0]["toBlock"], 16)
        asked.append((f, to))
        if to - f + 1 > 3_000:
            raise u.RpcError({"message": "block range too large"})
        return [{"topics": [u.T_BORROW, m, t(a), t(a)], "blockNumber": hex(to), "transactionHash": "0x1"}] if f <= u.SEEDED_TO - 5 <= to else []
    monkeypatch.setattr(u, "rpc", rpc)
    st, res = {}, {"fail_kind": {}, "errors": 0}
    u.scan_back(st, res)                                                             # 4,000 は断られる → 幅を 1,000 に
    assert asked == [(u.SEEDED_TO - 4_000, u.SEEDED_TO - 1)] and st["back"] == u.SEEDED_TO - 1 and st["back_chunk"] == 1_000 and res["fail_kind"] == {"rpc_range": 1}
    u.scan_back(st, res)
    assert st["users"][m] == [a] and st["back"] == u.SEEDED_TO - 1_001
    st["back"], st["back_chunk"] = u.BACK_FLOOR + 699, 1000
    u.scan_back(st, res)
    assert asked[-1] == (u.BACK_FLOOR, u.BACK_FLOOR + 699) and st["back"] == u.BACK_FLOOR - 1
    n = len(asked)
    u.scan_back(st, res)                                                             # いちばん古い所まで読んだら終わり
    assert len(asked) == n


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
        self.arts["Bot"] = solc_json(UNITDIR / "contracts" / "MorphoLiquidator.sol")["MorphoLiquidator"]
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


@pytest.fixture
def world(anvil, monkeypatch):
    """担保 C（1 C = 0.025 ドル）・WETH のまね（2,500 ドル）・USDC のまね。売り場は C/ETH と USDC/ETH だけ＝相手と同じ 2 段。2 つ目の市場は lltv だけが違う。"""
    e = anvil
    co, us, ut, et = sorted(e.deploy("Token") for _ in range(4))                     # 並びは実物と違ってよい（単位は番地の大小で向きを決める）
    morpho, ora, irm, fac = e.deploy("MockMorpho"), e.deploy("Oracle"), e.deploy("Irm"), e.deploy("Factory")

    def pool(a, b, a_amt, b_amt, fee):
        x = e.deploy("MockPool", ["address", "address", "uint256", "uint256"], [a, b, b_amt, a_amt] if a < b else [b, a, a_amt, b_amt])
        e.tx(fac, "add(address,address,uint24,address)", ["address", "address", "uint24", "address"], [a, b, fee, x])
        for t in (a, b):
            e.tx(t, "mint(address,uint256)", ["address", "uint256"], [x, 10 ** 30])
        return x
    p1, p2, p3 = pool(co, et, 10 ** 5, 1, 3000), pool(us, et, 2500 * 10 ** 6, E18, 500), pool(us, ut, 1, 1, 100)
    e.tx(ora, "set(uint256)", ["uint256"], [25_000 * 10 ** 36 // E18])
    e.tx(co, "mint(address,uint256)", ["address", "uint256"], [morpho, 10 ** 30])
    mp, mp2 = (us, co, ora, irm, 77 * 10 ** 16), (us, co, ora, irm, 86 * 10 ** 16)
    from Crypto.Hash import keccak
    mid, mid2 = ("0x" + keccak.new(digest_bits=256, data=encode([u.MP], [x])).hexdigest() for x in (mp, mp2))
    for x in (mp, mp2):
        e.tx(morpho, "create((address,address,address,address,uint256))", [u.MP], [x])
    for k, x in {"RELAY": e.url, "MORPHO": morpho, "USDG": us, "MIDS": (et,), "PRICE_POOL": "0x" + "99" * 20, "DECIMALS": {us: 6}, "FACTORY": fac, "LADDER_USD": OLD_LADDER,
                 "MULTICALL3": e.deploy("Multicall"), "SEEDS": {mid: (USER,), mid2: (USER2,)}, "SEEDED_TO": 0, "NEAR_SEC": 0, "FULL_EVERY_SEC": 0, "L1_FEE_USD": 0.0}.items():
        monkeypatch.setattr(u, k, x)
    real = u.rpc
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(5 * 10 ** 7) if m == "eth_gasPrice" else real(m, p, timeout))

    def put(debt, coll, who=USER, m=mid):
        e.tx(morpho, "put(bytes32,address,uint128,uint128)", ["bytes32", "address", "uint128", "uint128"], [bytes.fromhex(m[2:]), who, debt, coll])
    return {"e": e, "co": co, "us": us, "ut": ut, "et": et, "morpho": morpho, "ora": ora, "irm": irm, "p1": p1, "p2": p2, "p3": p3, "put": put, "mid": mid, "mid2": mid2,
            "bot": e.deploy("Bot", ["address", "address"], [e.admin, morpho])}


LIF = 1 / (1 - 0.3 * 0.23)


@need_evm
def test_embedded_code_matches_source():
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731
    assert cut(u.RUNTIME[2:]) == cut(solc_json(UNITDIR / "contracts" / "MorphoLiquidator.sol")["MorphoLiquidator"]["bin-runtime"])


@need_evm
def test_two_hop_full_repay_and_real_send(world):
    m, e = world, world["e"]
    m["put"](1000 * 10 ** 6, 53_000 * E18)                                          # 上限 1020：健全
    st = {}
    r = u.step(st)
    assert r["watching"] == 1 and r["liquidatable"] == 0 and r["errors"] == 0 and "would_send" not in r, r
    e.tx(m["ora"], "set(uint256)", ["uint256"], [24_000 * 10 ** 36 // E18])           # 値下がり：上限 979
    r = u.step(st)
    c = r["candidates"][0]
    # 1000 を返す → 担保 1000 × 1.0741 / 0.024 を、C → ETH → USDC の 2 段で 0.025 で売る。刻み（50・150・400）より全部がいちばん残る
    assert c["result"] == "sim_ok" and c["part"] == 1.0 and c["hops"] == 2 and c["profit"] / 1e6 == pytest.approx(1000 * LIF * 25 / 24 - 1000, rel=1e-3) and c["by_interest"] == 0, r
    assert r["positive"] == r["sim_positive_step"] == 1 and len(r["would_send"]) == 1
    r2 = u.step(st)
    assert r2["positive"] == 0 and r2["sim_positive_now"] == 1 and "would_send" not in r2  # 同じ機会は 1 回だけ数え、同じ状況の依頼は出し直さない
    data, before = bytes.fromhex(r["would_send"][0]["data"][2:]), e.bal(m["us"], e.admin)
    assert e.send(m["bot"], data, frm=e.other)["status"] == "0x0"                       # owner 以外は呼べない
    assert e.send(m["bot"], data)["status"] == "0x1"
    assert e.bal(m["us"], e.admin) - before == c["profit"]                             # 利益は借入の通貨で owner へ
    assert e.bal(m["us"], m["bot"]) == e.bal(m["co"], m["bot"]) == e.bal(m["et"], m["bot"]) == 0     # 契約には何も残らない（担保も、途中の ETH も）
    assert e.bal(m["us"], m["morpho"]) == pytest.approx(1000 * 10 ** 6, abs=2)        # Morpho に返済が入った
    assert e.send(m["bot"], data)["status"] == "0x0"                                    # 2 回目は健全なので取り消し
    _rpc(e.url, "anvil_mine", [hex(5)])                                               # ログは先頭から数ブロック遅れて読む
    st["scan_t"] = 0
    r = u.step(st)
    assert r["race_cum"]["won_race"] == 1 and r["watching"] == 0                        # ログから清算を読んで数える


@need_evm
def test_interest_only_crossing(world):
    m, e = world, world["e"]
    e.tx(m["irm"], "set(uint256)", ["uint256"], [10 ** 11])                            # 1 秒 1e-7
    m["put"](1000 * 10 ** 6, 51_953 * E18)                                          # 上限 1000.095…：約 950 秒で割れる
    r = u.step({})
    left = r["nearest"][0]["next_cross_sec"]
    assert r["liquidatable"] == 0 and 900 < left < 1000, r
    _rpc(e.url, "evm_increaseTime", [left - 20])
    _rpc(e.url, "evm_mine", [])
    assert u.step({})["liquidatable"] == 0
    _rpc(e.url, "evm_increaseTime", [30])
    _rpc(e.url, "evm_mine", [])
    r = u.step({})
    assert r["liquidatable"] == 1 and r["candidates"][0]["by_interest"] == 1 and r["candidates"][0]["result"] == "sim_ok" and r["positive"] == 1, r


@need_evm
def test_thin_pool_sizes_down_and_not_enough_profit(world, monkeypatch):
    m, e = world, world["e"]
    m["put"](1000 * 10 ** 6, 53_000 * E18)
    e.tx(m["ora"], "set(uint256)", ["uint256"], [24_000 * 10 ** 36 // E18])
    e.tx(m["p1"], "cap(uint256)", ["uint256"], [5_000 * E18])                          # 1 段目は 5,000 C（約 125 ドル）分しか売れない
    st = {}
    r = u.step(st)
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["part"] == 0.05 and c["profit"] / 1e6 == pytest.approx(50 * LIF * 25 / 24 - 50, rel=1e-3), r      # 50 ドルの刻みで取る（150 は売り切れない）
    before = e.bal(m["us"], e.admin)
    assert e.send(m["bot"], bytes.fromhex(r["would_send"][0]["data"][2:]))["status"] == "0x1" and e.bal(m["us"], e.admin) - before == c["profit"]
    r = u.step(st)                                                                    # 残りは次の回：持分が減ったので依頼を出し直す
    assert r["candidates"][0]["result"] == "sim_ok" and len(r["would_send"]) == 1 and r["positive"] == 0, r
    e.tx(m["p1"], "cap(uint256)", ["uint256"], [100 * E18])
    r = u.step({})
    assert r["candidates"][0]["result"] == "sim_revert_swap" and r["positive"] == 0 and "would_send" not in r
    e.tx(m["p1"], "cap(uint256)", ["uint256"], [2 ** 255])
    p = {"mp": (m["us"], m["co"], m["ora"], m["irm"], 77 * 10 ** 16), "user": USER}
    route = [[m["p1"], 0, m["et"]], [m["p2"], 0, m["us"]]]
    before, coll = e.bal(m["us"], e.admin), e.bal(m["co"], m["morpho"])
    assert e.send(m["bot"], u.liq_data(p, 0, 10 ** 15, route, 10 ** 12))["status"] == "0x0"      # 最低利益に届かなければ全部取り消し
    assert e.bal(m["us"], e.admin) == before and e.bal(m["co"], m["morpho"]) == coll and e.bal(m["et"], m["bot"]) == 0
    monkeypatch.setattr(u, "MIN_NET_USD", 10 ** 6)                                    # ガスの後で足りなければ依頼を出さない
    r = u.step({})
    assert r["candidates"][0]["result"] == "sim_ok" and "would_send" not in r and r["positive"] == 0 and r["fail_kind"] == {"dust_skipped": 1}


@need_evm
def test_hot_only_reads_between_full_reads(world, monkeypatch):
    m = world
    m["put"](1000 * 10 ** 6, 53_000 * E18)                                          # 健全度 1.02
    m["put"](1000 * 10 ** 6, 200_000 * E18, USER2, m["mid2"])                         # 健全度 3.85
    st = {}
    r = u.step(st)
    assert r["read"] == 2 and r["full"] == 1 and r["watching"] == 2
    monkeypatch.setattr(u, "FULL_EVERY_SEC", 10 ** 9)
    r = u.step(st)
    assert r["read"] == 1 and r["full"] == 0 and r["watching"] == 2 and r["nearest"][0]["user"] == USER


@need_evm
def test_callbacks_cannot_be_called_by_others(world):
    m, e = world, world["e"]
    e.tx(m["us"], "mint(address,uint256)", ["address", "uint256"], [m["bot"], 10 ** 9])
    a = e.deploy("Attacker")
    assert decode(["bool", "bool", "bool"], e.view(a, "hit(address)", ["address"], [m["bot"]])) == (False, False, False)
    assert e.send(a, u.sel("hit(address)") + encode(["address"], [m["bot"]]))["status"] == "0x1" and e.bal(m["us"], m["bot"]) == 10 ** 9
    # 清算の最中（active = 1・いまのプール = p1）に、別の番地が呼び返しを叩いても通らない。清算そのものは成功する
    e.tx(m["p1"], "setSpy(address)", ["address"], [a])
    m["put"](1000 * 10 ** 6, 53_000 * E18)
    e.tx(m["ora"], "set(uint256)", ["uint256"], [24_000 * 10 ** 36 // E18])
    r = u.step({})
    before = e.bal(m["us"], e.admin)
    assert e.send(m["bot"], bytes.fromhex(r["would_send"][0]["data"][2:]))["status"] == "0x1"
    assert u.word(e.view(m["p1"], "leaked()")) == 0 and u.word(e.view(m["p1"], "spy()")) == int(a, 16)
    assert e.bal(m["us"], e.admin) - before == r["candidates"][0]["profit"] + 10 ** 9   # 置いてあった分も owner に戻る。ほかへは出ない
    assert e.bal(m["us"], a) == e.bal(m["co"], a) == e.bal(m["et"], a) == 0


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


def test_eth_price_reads_the_pool_and_falls_back(monkeypatch):
    """WETH（18 桁）/USDG（6 桁）の slot0 からドルを出す。WETH の番地の方が小さいので token0。読めない・おかしい値は高めの固定値。"""
    assert u.WETH < u.USDG
    want = 1562.70
    raw = want / 10 ** 12                                         # USDG の最小単位 / WETH の最小単位
    word = hex(int(raw ** 0.5 * 2 ** 96))[2:].rjust(64, "0")
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: "0x" + word + "0" * 384)
    st = {}
    assert u.eth_usd(st, 1000.0) == pytest.approx(want, rel=1e-6)
    monkeypatch.setattr(u, "rpc", lambda *a, **k: "0x")
    assert u.eth_usd(st, 1100.0) == pytest.approx(want, rel=1e-6)    # 10 分は覚えた値
    assert u.eth_usd(st, 5000.0) == u.GAS_USD_FALLBACK and u.eth_usd({}, 1.0) == u.GAS_USD_FALLBACK


def test_scan_back_settles_below_an_unnamed_limit(monkeypatch):
    """12-23：Arc の提供元は幅の数字を言わずに「requested range too large」と断る。断られた幅へ広げ直さず、すぐ落ち着くこと。"""
    limit, asked = max(u.BACK_MIN, u.BACK_CHUNK // 11), []

    def rpc(method, p, timeout=20):
        n = int(p[0]["toBlock"], 16) - int(p[0]["fromBlock"], 16) + 1
        asked.append(n)
        if n > limit:
            raise u.RpcError({"code": -32012, "message": "requested range too large"})
        return []
    monkeypatch.setattr(u, "rpc", rpc)
    st, res = {}, {"fail_kind": {}, "errors": 0}
    for _ in range(60):
        u.scan_back(st, res)
    refused = sum(n > limit for n in asked)
    assert res["errors"] == refused <= 5 and all(n <= limit for n in asked[-40:]) and st["back_cap"] <= limit
    assert st["back"] <= u.SEEDED_TO - 1 - 50 * (limit // 4)                    # 遅くても上限の 4 分の 1 の速さで進む


def _item(user, market, loan, borrow="5"):
    return {"user": {"address": user}, "market": {"marketId": market, "loanAsset": {"address": loan}}, "state": {"borrowAssets": borrow}}


def test_roster_from_api_adds_borrowers_and_survives_failure(monkeypatch):
    """API の名簿：借入が USDG の市場の人だけ足す（番地は小文字にそろえる）。一覧に無い市場も足す。5 分に 1 回だけ引く。落ちても止まらず api_failed に数える。"""
    m0, new = next(iter(u.SEEDS)), "0x" + "ab" * 32
    a, b, c = "0x" + "11" * 20, "0x" + "22" * 20, "0x" + "33" * 20
    asked = []

    def api(q, v):
        asked.append((q, v))
        return {"marketPositions": {"items": [_item(a.upper().replace("0X", "0x"), m0, u.USDG.upper().replace("0X", "0x")), _item(b, new, u.USDG), _item(c, new, u.WETH),
                                              _item(c, m0, u.USDG, "0"), _item("0x12", m0, u.USDG), _item(a, m0, u.USDG)]}}
    monkeypatch.setattr(u, "api_post", api)
    st, res = {}, {"fail_kind": {}, "errors": 0}
    u.refresh_roster(st, res, 1000.0)
    assert st["users"][m0] == [a] and st["users"][new] == [b] and st["api_last"] == {"t": 1000, "seen": 3, "added": 2}
    assert len(asked) == 1 and asked[0][1] == {"c": [4663]} and "healthFactor_lte:%s" % u.WATCH_HF in asked[0][0] and "skip:0" in asked[0][0]
    u.refresh_roster(st, res, 1000.0 + u.API_EVERY_SEC - 1)
    assert len(asked) == 1                                                          # 間隔の中では引かない

    def down(q, v):
        raise RuntimeError("api: down")
    monkeypatch.setattr(u, "api_post", down)
    u.refresh_roster(st, res, 1000.0 + u.API_EVERY_SEC)
    assert res["fail_kind"] == {"api_failed": 1} and res["errors"] == 0 and st["users"][m0] == [a]      # 覚えた名簿は残る。RPC のエラーには数えない


def test_roster_pages_until_short_page(monkeypatch):
    """1 ページ 1,000 人。1,000 人ちょうど返ったら次のページを引く（WATCH_PAGES まで）。"""
    m0, asked = next(iter(u.SEEDS)), []

    def api(q, v):
        asked.append(q)
        n = 1000 if len(asked) == 1 else 3
        return {"marketPositions": {"items": [_item("0x%040x" % (len(asked) * 10_000 + i), m0, u.USDG) for i in range(n)]}}
    monkeypatch.setattr(u, "api_post", api)
    st = {}
    u.refresh_roster(st, {"fail_kind": {}, "errors": 0}, 1.0e9)
    assert len(asked) == 2 and "skip:1000" in asked[1] and len(st["users"][m0]) == 1003


def test_scan_jumps_ahead_when_far_behind(monkeypatch):
    """止まっていて新しい側が FWD_MAX_LAG より遅れたら、先頭の近くへ飛ばす（1 ブロック 約 0.11 秒。遅れを全部読むと追いつかない）。"""
    asked = []

    def rpc(method, p, timeout=20):
        asked.append((int(p[0]["fromBlock"], 16), int(p[0]["toBlock"], 16)))
        return []
    monkeypatch.setattr(u, "rpc", rpc)
    st, head = {}, u.SEEDED_TO + 3 * u.FWD_MAX_LAG
    u.scan(st, head, {"fail_kind": {}, "errors": 0})
    assert asked[0][0] == head - u.LOG_LAG - u.FWD_MAX_LAG and all(b - a + 1 <= u.LOG_CHUNK for a, b in asked)
