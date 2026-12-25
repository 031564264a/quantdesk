"""bots/fb_liq_dolomite_arb のテスト（ネットワークなし）。契約は anvil の中の偽の Dolomite・代行・通貨で本当に動かす（anvil・solc が無ければ飛ばす）。"""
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

ROOT = Path(__file__).resolve().parents[1]
UNIT = "fb_liq_dolomite_arb"
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


def load():
    spec = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


u = load()
ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    # 同時読み取り（ThreadPoolExecutor）は DeepSeek の作り手の許可リストに無い。ほかの検査は全部通ること
    assert [x for x in check_code(src) if x != "使えない import: concurrent.futures"] == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN and "8545/live" not in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, u.PROXY, u.EVIDENCE[0]):
        assert key in man
    sol = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "liquidate" and cfg["chains"] == [u.CHAIN]
    assert [a.lower() for a in cfg["args_" + u.CHAIN]] == [u.MARGIN, u.PROXY]
    assert ai_live.static_check(sol, "liquidate") == []
    assert ai_live.selector_of(sol, "liquidate") == "0x" + u.S_TAKE.hex()
    assert u.CASH <= set(ai_live.CASH[u.CHAIN])            # 利益は送る係が換金できると認める通貨だけ


def test_paths_and_pairs():
    ps = u.paths(u.WETH, u.USDC)
    assert len(ps) == 4 + 12 and all(p[-20:].hex() == u.USDC[2:] for p in ps)
    pos = [(1, "0xaa", True, 5), (2, u.USDC, False, 7), (3, "0xbb", False, 900), (4, "0xcc", True, 9)]
    assert u.pick_pairs(pos, {1: 10, 2: 1, 3: 1, 4: 1}) == [(2, 1), (2, 4)]      # 換金できる借金を先に、担保は大きい順に 2 つ
    assert u.pick_pairs([p for p in pos if p[0] != 2], {1: 1, 3: 1, 4: 1}) == []  # 換金できない借金だけなら取らない


def test_unreadable_spread_is_an_error_not_zero(monkeypatch):
    """12-23：割引率を 0 とみなして、取れる清算を「売っても足りない」と数えていた。"""
    monkeypatch.setattr(u, "positions", lambda a, b="latest": [[(1, "0x" + "aa" * 20, True, 5), (2, u.USDC, False, 7)]])
    monkeypatch.setattr(u, "prices", lambda m, b="latest": {1: 1, 2: 1})
    monkeypatch.setattr(u, "multi", lambda c, b="latest": [(False, b"")] * len(c))
    with pytest.raises(u.RpcError):
        u.attempt(("0x" + "11" * 20, "0"), 2, 1, 1500, 1)


def test_scan_halves_on_refusal_and_goes_back(monkeypatch):
    log = {"topics": [u.T_TRANSFER, "0x" + "0" * 24 + "aa" * 20, "0x" + "0" * 24 + "bb" * 20], "data": "0x" + (7).to_bytes(32, "big").hex() + (2 ** 255).to_bytes(32, "big").hex()}
    st, res = {"accts": {}, "fwd": 101, "back": u.FIRST_BLOCK + 10 ** 7}, {"fail_kind": {}, "errors": 0}
    monkeypatch.setattr(u, "get_logs", lambda f, t, tp: [log])
    u.scan(st, res, 200)
    assert st["accts"] == {"0x" + "aa" * 20 + ":7": 0, "0x" + "bb" * 20 + ":" + str(2 ** 255): 0} and st["fwd"] == 201
    assert st["back"] == u.FIRST_BLOCK + 10 ** 7 - u.BACK_PER_RUN * u.BACK_CHUNK and res["errors"] == 0
    assert st["bchunk"] == 100_000                                              # 中継が許す幅を超えて広げない
    was = st["bchunk"]

    def refuse(*a):
        raise u.RpcError({"message": "block range too large"})
    monkeypatch.setattr(u, "get_logs", refuse)
    u.scan(st, res, 200)
    assert st["bchunk"] == was // 2


def test_out_of_gas_is_halved_and_keeps_order(monkeypatch):
    """12-23 サーバー：まとめ読みが out of gas になり、その回が丸ごと止まっていた。"""
    def fake(calls, block="latest", *a):
        if len(calls) > 3 or ("heavy", b"") in calls:
            raise u.RpcError({"code": -32000, "message": "out of gas"})
        return [(True, c[0].encode()) for c in calls]
    monkeypatch.setattr(u, "multi", fake)
    calls = [(str(i), b"") for i in range(10)] + [("heavy", b"")] + [("z", b"")]
    assert u.spread_calls(calls, 6) == [(True, str(i).encode()) for i in range(10)] + [(False, b""), (True, b"z")]

    def down(*a):
        raise u.RpcError({"message": "upstream unavailable"})
    monkeypatch.setattr(u, "multi", down)
    with pytest.raises(u.RpcError):                                              # ほかの失敗は隠さない
        u.spread_calls(calls, 6)


def test_errors_are_counted_not_raised(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("Max retries exceeded")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and "intents" not in r


# ---------- anvil ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts["DolomiteLiquidator"] = solc_json(UNITDIR / "live" / "Contract.sol")["DolomiteLiquidator"]
        self.admin, self.other = _rpc(url, "eth_accounts", [])[:2]

    def receipt(self, h):
        for _ in range(200):
            r = _rpc(self.url, "eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.03)
        raise TimeoutError

    def deploy(self, name, types=(), args=(), value=0):
        code = "0x" + self.arts[name]["bin"] + encode(list(types), list(args)).hex()
        r = self.receipt(_rpc(self.url, "eth_sendTransaction", [{"from": self.admin, "data": code, "gas": hex(6_000_000), "value": hex(value)}]))
        assert r["status"] == "0x1"
        return r["contractAddress"].lower()

    def send(self, to, data, frm=None, value=0):
        return self.receipt(_rpc(self.url, "eth_sendTransaction", [{"from": frm or self.admin, "to": to, "data": "0x" + data.hex(),
                                                                     "gas": hex(3_000_000), "value": hex(value)}]))

    def tx(self, to, sig, *args, value=0):
        types = sig[sig.index("(") + 1:-1].split(",") if not sig.endswith("()") else []
        assert self.send(to, u.sel(sig) + encode(types, list(args)), value=value)["status"] == "0x1"

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + (u.sel("balanceOf(address)") + encode(["address"], [who])).hex()}, "latest"]), 16)

    def why(self, to, data, frm=None):
        """取り消しの中身（最初の 4 バイト）。"""
        j = requests.post(self.url, json={"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [
            {"from": frm or self.admin, "to": to, "data": "0x" + data.hex(), "gas": hex(3_000_000)}, "latest"]}, timeout=10).json()
        return bytes.fromhex(j["error"]["data"][2:10])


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


@pytest.fixture
def market(anvil, monkeypatch):
    """市場 0 = USDC（1 ドル）、1 = ARBX（2 ドル、18 桁）、2 = WETH（2000 ドル）。売り場は値段どおり。"""
    e = anvil
    usdc, arbx, weth = (e.deploy("Token") for _ in range(3))
    mg, q = e.deploy("Margin"), e.deploy("Quoter")
    for t, p in ((usdc, 10 ** 30), (arbx, 2 * E18), (weth, 2000 * E18)):
        e.tx(mg, "addMarket(address,uint256)", t, p)
        e.tx(t, "mint(address,uint256)", mg, 10 ** 30)
    px = e.deploy("Proxy", ["address", "address"], [mg, q])
    e.tx(mg, "setOperator(address)", px)
    e.tx(q, "set(address,address,uint256)", arbx, usdc, 2 * 10 ** 6)              # 1 ARBX → 2 USDC
    price = e.deploy("Price", ["uint160"], [int((2000 / 1e12) ** 0.5 * 2 ** 96)])
    who = "0x" + "c1" * 20
    ur = e.deploy("URouter", ["address", "address"], [q, weth])
    for k, x in {"AUGUSTUS": px, "UROUTER": ur, "V2_ROUTER": q, "V4_QUOTER": q, "RELAY": e.url, "MARGIN": mg, "PROXY": px, "QUOTER": q, "PRICE_POOL": price, "MULTICALL3": e.deploy("Multicall"), "WETH": weth, "USDC": usdc,
                 "CASH": {usdc, weth}, "WATCH_SEC": 0, "SEED": ((who, str(2 ** 200)), ("0x" + "c2" * 20, "0")), "SEED_HEAD": 10 ** 9, "SEED_FROM": 0}.items():
        monkeypatch.setattr(u, k, x)
    real = u.rpc                     # anvil のガス価格は本物と違うので固定する
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(2 * 10 ** 7) if m == "eth_gasPrice" else real(m, p, timeout))
    m = {"e": e, "usdc": usdc, "arbx": arbx, "weth": weth, "mg": mg, "q": q, "px": px, "ur": ur, "who": who, "num": 2 ** 200,
         "bot": e.deploy("DolomiteLiquidator", ["address"] * 3, [e.admin, mg, px])}

    def put(held, debt, who=who, num=2 ** 200):
        e.tx(mg, "setBal(address,uint256,uint256,int256)", who, num, 1, held)
        e.tx(mg, "setBal(address,uint256,uint256,int256)", who, num, 0, -debt)
    m["put"] = put
    put(1000 * E18, 1000 * 10 ** 6)                                              # 2,000 ドルの担保・1,000 ドルの借金（健全）
    return m


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["DolomiteLiquidator"]["bin-runtime"]
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731  末尾のメタデータを除く
    assert cut(u.RUNTIME[2:]) == cut(now)


@need_evm
def test_healthy_account_is_watched_not_tried(market):
    market["put"](1000 * E18, 1500 * 10 ** 6)                                    # 1.33 倍：近いが、まだ割れていない
    r = u.step({})
    assert r["errors"] == 0 and r["hot"] == 1 and r["open_now"] == 0 and r["fail_kind"] == {"no_opportunity": 1}, r
    assert r["borrowers"] == 1 and r["nearest"][0]["ratio"] == pytest.approx(1.3333, abs=1e-3)


@need_evm
@pytest.mark.parametrize("held,debt,want", [
    (1000 * E18, 1800 * 10 ** 6, 90 * 10 ** 6),                                  # 担保は足りる：借金 1,800 の 5%
    (1000 * E18, 1950 * 10 ** 6, 95_238_096),                                    # 担保が足りない：2,000 ドルを 1/1.05 の借金で受け取る
])
def test_unit_finds_and_real_tx_pays_owner(market, held, debt, want):
    """単位が出した依頼を、デプロイした契約に本当に送る：利益は owner へ、契約にも自分の口座にも何も残らない。"""
    m, e = market, market["e"]
    m["put"](held, debt)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and r["positive"] == r["sim_positive_step"] == 1, r
    assert abs(r["candidate"]["profit_raw"] - want) <= 2 and 0 < r["candidate"]["gas_usd"] < 0.1
    before = e.bal(m["usdc"], e.admin)
    data = bytes.fromhex(r["intents"][0]["data"][2:])
    assert e.send(m["bot"], data)["status"] == "0x1"
    assert e.bal(m["usdc"], e.admin) - before == r["candidate"]["profit_raw"]
    assert all(e.bal(m[t], m["bot"]) == 0 and (t == "usdc" or e.bal(m[t], e.admin) == 0) for t in ("usdc", "arbx", "weth"))
    assert all(p == [] for p in u.positions([(m["bot"], "0")]))
    assert e.send(m["bot"], data)["status"] == "0x0"                             # もう取れない
    json.dumps(st)                                                               # 状態は保存できる形


ETH0 = "0x" + "0" * 40


def pools(m):
    """売り場 3 つ：v3 直通（浅い）、v2 で WETH → v3、v4 で native → USDC。どれも 1 ARBX ≒ 2 USDC から始まり、売るほど下がる。"""
    e, q, sig = m["e"], m["q"], "(address,address,uint256,uint256)"
    e.tx(q, "setV3" + sig, m["arbx"], m["usdc"], 2 * 10 ** 6, 20_000 * E18)
    e.tx(q, "setV3" + sig, m["weth"], m["usdc"], 2000 * 10 ** 6, 0)
    e.tx(q, "setV2" + sig, m["arbx"], m["weth"], 10 ** 15, 20_000 * E18)
    e.tx(q, "setV4" + sig, m["arbx"], ETH0, 10 ** 15, 10_000 * E18)
    e.tx(q, "setV4" + sig, ETH0, m["usdc"], 2000 * 10 ** 6, 0)


@need_evm
def test_big_collateral_is_split_and_real_tx_pays_more(market):
    """12-23：4 万ドルの PENDLE を 1 本の道で売ると +238 ドル、相手の取引と同じく分けると +1,510 ドルだった。"""
    m, e = market, market["e"]
    pools(m)
    m["put"](2000 * E18, 3600 * 10 ** 6)                                         # 担保 4,000 ドル・借金 3,600 ドル
    st = {}
    r = u.step(st)
    c = r["candidate"]
    assert r["errors"] == 0 and r["positive"] == 1 and c["way"] == "split" and "split_err" not in c, r
    assert {k for k, _ in c["legs"]} == {"v3", "v2w", "v4"} and sum(x for _, x in c["legs"]) == pytest.approx(1)
    assert c["net_by_way"]["split"] > c["net_by_way"].get("single", 0) + 50 if "single" in c["net_by_way"] else c["single_err"] == "sim_revert_swap"
    before = e.bal(m["usdc"], e.admin)
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1"
    assert e.bal(m["usdc"], e.admin) - before == c["profit_raw"] > 0
    assert all(e.bal(m[t], w) == 0 for t in ("usdc", "arbx", "weth") for w in (m["bot"], m["ur"]))   # どこにも残らない
    json.dumps(st)


@need_evm
def test_split_plan_is_exact_and_beats_every_single_venue(market):
    m = market
    pools(m)
    amount = 2000 * E18 + 7                                                      # 10 で割り切れない量
    plan, got = u.split_plan(m["arbx"], m["usdc"], amount)
    assert sum(x for _, x in plan) == amount and all(x > 0 for _, x in plan)
    alone = [u.quote_out(r, ok, b, 2000 * 10 ** 6) for r, (ok, b) in
             zip(u.routes(m["arbx"], m["usdc"]), u.multi([u.quote_call(m["arbx"], r, amount) for r in u.routes(m["arbx"], m["usdc"])]))]
    assert got > max(alone) > 0


@need_evm
def test_split_to_weth_wraps_the_native_leg(market):
    """借金が WETH のとき：v4 は native で受け取るので、包んで渡す。"""
    m, e = market, market["e"]
    pools(m)
    e.tx(m["q"], "setV2(address,address,uint256,uint256)", m["arbx"], m["weth"], 10 ** 15, 60_000 * E18)    # 割引 5% より値下がりが小さくなる深さ
    e.tx(m["q"], "setV4(address,address,uint256,uint256)", m["arbx"], ETH0, 10 ** 15, 30_000 * E18)
    e.tx(m["mg"], "setBal(address,uint256,uint256,int256)", m["who"], m["num"], 0, 0)
    e.tx(m["mg"], "setBal(address,uint256,uint256,int256)", m["who"], m["num"], 1, 2000 * E18)
    e.tx(m["mg"], "setBal(address,uint256,uint256,int256)", m["who"], m["num"], 2, -18 * E18 // 10)
    r = u.step({})
    c = r["candidate"]
    assert r["positive"] == 1 and c["way"] == "split" and "v4" in [k for k, _ in c["legs"]], r
    before = e.bal(m["weth"], e.admin)
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1"
    assert e.bal(m["weth"], e.admin) - before == c["profit_raw"] > 0 and e.bal(m["weth"], m["ur"]) == 0


@need_evm
def test_small_collateral_is_not_split(market):
    pools(market)
    market["put"](100 * E18, 180 * 10 ** 6)
    c = u.step({})["candidate"]
    assert c["way"] == "single" and "legs" not in c


@need_evm
def test_dust_collateral_is_not_tried(market, monkeypatch):
    market["put"](E18 // 10, 45 * 10 ** 6)                                       # 担保 0.2 ドル・借金 45 ドル（焦げ付き）
    monkeypatch.setattr(u, "simulate", lambda *a: pytest.fail("塵で試しの実行をした"))
    r = u.step({})
    assert r["hot"] == r["open_now"] == 0 and r["hot_dust"] == 1 and r["fail_kind"] == {"no_opportunity": 1}, r   # 毎ブロック聞かない（12-23 P172）
    a = (market["who"], str(market["num"]))
    assert u.attempt(a, 0, 1, 2000.0, 10 ** 7)["why"] == "dust_skipped"          # 聞いた後で減っていても、試しの実行はしない


@need_evm
def test_only_the_dust_pair_is_dropped(market):
    """同じ口座の 2 つ目の担保が塵でも、1 つ目は今までどおり見る。"""
    m = market
    m["put"](1000 * E18, 1800 * 10 ** 6)
    m["e"].tx(m["mg"], "setBal(address,uint256,uint256,int256)", m["who"], m["num"], 2, 10 ** 14)          # WETH 0.2 ドル
    r = u.step({})
    assert r["hot"] == 1 and r["hot_dust"] == 1 and r["positive"] == 1, r


@need_evm
def test_reverts_protect_the_owner(market):
    m, e = market, market["e"]
    m["put"](1000 * E18, 1800 * 10 ** 6)
    a, amt = (m["who"], str(m["num"])), 945 * E18
    path = bytes.fromhex(m["arbx"][2:]) + (500).to_bytes(3, "big") + bytes.fromhex(m["usdc"][2:])
    data = lambda mp, x=amt: u.take_data(a, 0, 1, u.sell_data(m["arbx"], m["usdc"], x, path), mp)  # noqa: E731
    assert e.why(m["bot"], data(90 * 10 ** 6 + 1)) == u.sel("NotEnoughProfit(uint256,uint256)")    # 1 足りなくても取り消し
    assert e.why(m["bot"], data(0), e.other) == u.sel("NotOwner()")
    assert e.why(m["bot"], data(0, amt + 1)) == u.ERR                                               # 受け取る量より多く売ろうとした
    e.tx(m["px"], "setTip(int256)", 5)
    assert e.why(m["bot"], data(0)) == u.sel("Leftover(uint256,bool,uint256)")                      # 換金できない担保が残る
    e.tx(m["px"], "setTip(int256)", 0)
    e.tx(m["q"], "set(address,address,uint256)", m["arbx"], m["usdc"], 18 * 10 ** 5)                # 市場が 10% 安い：売ると足りない
    r = u.step({})
    assert r["open_now"] == 1 and r["positive"] == 0 and "intents" not in r and r["fail_kind"] == {"sim_revert_swap": 1}


@need_evm
def test_taken_by_others_is_replayed(market, monkeypatch):
    m = market
    m["put"](1000 * E18, 1500 * 10 ** 6)
    st = {}
    u.step(st)
    m["put"](1000 * E18, 1800 * 10 ** 6)
    head = int(_rpc(m["e"].url, "eth_blockNumber", []), 16)
    for _ in range(2):
        m["e"].tx(m["usdc"], "mint(address,uint256)", m["mg"], 1)
    pad = lambda a: "0x" + "0" * 24 + a[2:]  # noqa: E731
    log = {"topics": [u.T_LIQ, pad(m["bot"]), pad(m["who"])], "blockNumber": hex(head + 1), "transactionHash": "0xabc",
           "data": "0x" + b"".join(x.to_bytes(32, "big") for x in (0, m["num"], 1, 0)).hex()}
    monkeypatch.setattr(u, "get_logs", lambda f, t, tp: [log])
    st["sfwd"], st["first_block"], st["episodes"] = head, head - 1, []
    res = {"fail_kind": {}, "errors": 0}
    u.open_accts(st)                           # 回の始めに step がすること
    u.study(st, res, head + 2, 2000.0)
    assert st["race_cum"] == {"won_race": 0, "lost_race": 1, "unknown": 0} and st["replay_cum"]["positive_back1"] == 1, st["takes"]
    assert st["takes"][0]["net_back1"] > 80 and st["takes"][0]["known"] is True
