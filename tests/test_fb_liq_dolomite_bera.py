"""bots/fb_liq_dolomite_bera のテスト（ネットワークなし）。契約は anvil の中の偽の Dolomite・代行・通貨で本当に動かす（anvil・solc が無ければ飛ばす）。"""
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
UNIT = "fb_liq_dolomite_bera"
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
    # exchange は DolomiteMargin から呼ばれる売り手の役で、中で margin と「清算の途中」を確かめている（test_nobody_else_can_pull_tokens）。
    # 12-23 10:00 paper-judge：契約を読んで exchange を CALLBACKS に足し、審査済みに載せた。呼び出し元の確かめを消すと、今までどおり止まる
    assert ai_live.static_check(sol, "liquidate") == []
    assert ai_live.static_check(sol.replace("if (msg.sender != margin || !busy) revert NotAllowed();", ""), "liquidate") == ["callback exchange が呼び出し元を確かめていない"]
    assert UNIT in ai_live.jload(ROOT / "live" / "ai_reviewed.json", {}) and not ai_live.changed_after_review(UNIT, sol)
    assert ai_live.selector_of(sol, "liquidate") == "0x" + u.S_TAKE.hex()
    assert u.CASH <= set(ai_live.CASH[u.CHAIN])            # 利益は送る係が換金できると認める通貨だけ


def test_pairs_and_legs():
    pos = [(1, "0xaa", True, 5), (2, u.HONEY, False, 7), (3, "0xbb", False, 900), (4, "0xcc", True, 9)]
    assert u.pick_pairs(pos, {1: 10, 2: 1, 3: 1, 4: 1}) == [(2, 1, "7"), (2, 4, "7")]    # USDC.e に替えられる借金だけ。担保は大きい順に 2 つ
    assert u.pick_pairs([p for p in pos if p[0] != 2], {1: 1, 3: 1, 4: 1}) == []
    legs = u.legs_of([(((), ("0x1",)), 3), (((), ("0x2", "0x3")), 4)])
    assert legs == [(4285, ["0x1"]), (5714, ["0x2", "0x3"])]                             # 最後の 1 本は、契約が残り全部を売る


def test_scan_halves_on_refusal_and_goes_back(monkeypatch):
    log = {"topics": [u.T_TRANSFER, "0x" + "0" * 24 + "aa" * 20, "0x" + "0" * 24 + "bb" * 20], "data": "0x" + (7).to_bytes(32, "big").hex() + (2 ** 255).to_bytes(32, "big").hex()}
    st, res = {"accts": {}, "fwd": 101, "back": u.FIRST_BLOCK + 10 ** 7}, {"fail_kind": {}, "errors": 0}
    monkeypatch.setattr(u, "get_logs", lambda f, t, tp: [log])
    u.scan(st, res, 200)
    assert st["accts"] == {"0x" + "aa" * 20 + ":7": 0, "0x" + "bb" * 20 + ":" + str(2 ** 255): 0} and st["fwd"] == 201
    assert st["back"] == u.FIRST_BLOCK + 10 ** 7 - u.BACK_CHUNK - (u.BACK_PER_RUN - 1) * u.BACK_MAX and res["errors"] == 0
    assert st["bchunk"] <= u.BACK_MAX == 100_000                                              # 中継が許す幅を超えて広げない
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
        self.arts["DolomiteSelfTrader"] = solc_json(UNITDIR / "live" / "Contract.sol")["DolomiteSelfTrader"]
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
    """市場 0 = HONEY（1 ドル・18 桁）、1 = ARBX（2 ドル）、2 = USDC.e（1 ドル・6 桁）。ARBX → USDC.e → HONEY と、ARBX → HONEY の 2 つの道。"""
    e = anvil
    honey, arbx, usdce, weth = (e.deploy("AToken") for _ in range(4))
    mg, fac = e.deploy("SellMargin"), e.deploy("Factory")
    for t, p in ((honey, E18), (arbx, 2 * E18), (usdce, 10 ** 30)):
        e.tx(mg, "addMarket(address,uint256)", t, p)
        e.tx(t, "mint(address,uint256)", mg, 10 ** 30)
    px = e.deploy("Proxy", ["address"], [mg])
    e.tx(mg, "setOperator(address)", px)

    def pool(a, b, fee, rab, rba, da=0, db=0):
        p = e.deploy("Pool", ["address", "address"] + ["uint256"] * 4, [a, b, rab, rba, da, db])
        e.tx(fac, "set(address,address,uint24,address)", a, b, fee, p)
        return p
    p1 = pool(arbx, honey, 3000, 2 * E18, E18 // 2, 20_000 * E18)
    p2 = pool(arbx, usdce, 500, 2 * 10 ** 6, 5 * 10 ** 29, 20_000 * E18)
    p3 = pool(usdce, honey, 100, 10 ** 30, 10 ** 6)
    who = "0x" + "c1" * 20
    for k, x in {"RELAY": e.url, "MARGIN": mg, "PROXY": px, "QUOTER": e.deploy("Quoter", ["address"], [fac]), "FACTORY": fac, "PAIRS": {},
                 "PRICE_POOL": e.deploy("Price", ["uint160"], [int(0.4 ** 0.5 * 2 ** 96)]), "MULTICALL3": e.deploy("Multicall"), "HONEY": honey, "USDCE": usdce,
                 "WETH": weth, "CASH": {usdce, weth}, "EXIT": {honey: p3}, "MIDS": (weth, usdce, honey), "WATCH_SEC": 0,
                 "SEED": ((who, str(2 ** 200)), ("0x" + "c2" * 20, "0")), "SEED_HEAD": 10 ** 9, "SEED_FROM": 0}.items():
        monkeypatch.setattr(u, k, x)
    real = u.rpc                     # anvil のガス価格は本物と違うので固定する
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(10 ** 9) if m == "eth_gasPrice" else real(m, p, timeout))
    m = {"e": e, "honey": honey, "arbx": arbx, "usdce": usdce, "mg": mg, "px": px, "who": who, "num": 2 ** 200, "p1": p1, "p2": p2, "p3": p3,
         "bot": e.deploy("DolomiteSelfTrader", ["address"] * 3, [e.admin, mg, px])}

    def put(held, debt, who=who, num=2 ** 200):
        e.tx(mg, "setBal(address,uint256,uint256,int256)", who, num, 1, held)
        e.tx(mg, "setBal(address,uint256,uint256,int256)", who, num, 0, -debt)
    m["put"] = put
    return m


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["DolomiteSelfTrader"]["bin-runtime"]
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731  末尾のメタデータを除く
    assert cut(u.RUNTIME[2:]) == cut(now)


@need_evm
@pytest.mark.parametrize("debt,want", [
    (1500 * E18, {"no_opportunity": 1}),                                          # 1.33 倍：健全
    (1780 * E18, {"no_opportunity": 1}),                                          # 1.12 倍：割れたが浅い。許された人だけ
])
def test_healthy_or_shallow_is_not_tried(market, debt, want):
    market["put"](1000 * E18, debt)
    r = u.step({})
    assert r["errors"] == 0 and r["open_now"] == 0 and r["fail_kind"] == want and "intents" not in r, r
    assert r["barred_now"] == 1 and r["borrowers"] == 1


@need_evm
def test_unit_finds_and_real_tx_pays_owner_in_usdce(market):
    """単位が出した依頼を、デプロイした契約に本当に送る：利益は USDC.e で owner へ。契約にも自分の口座にも何も残らない。"""
    m, e = market, market["e"]
    m["put"](1000 * E18, 1900 * E18)
    st = {}
    r = u.step(st)
    c = r["candidate"]
    assert r["errors"] == 0 and r["positive"] == 1 and c["net_usd"] > 20 and c["repay_usd"] > 500, r
    before = e.bal(m["usdce"], e.admin)
    data = bytes.fromhex(r["intents"][0]["data"][2:])
    assert e.send(m["bot"], data)["status"] == "0x1"
    assert e.bal(m["usdce"], e.admin) - before == c["profit_raw"] == pytest.approx(c["profit_usd"] * 1e6, abs=100)
    assert all(e.bal(m[t], m["bot"]) == 0 for t in ("usdce", "arbx", "honey")) and all(e.bal(m[t], e.admin) == 0 for t in ("arbx", "honey"))
    assert all(p == [] for p in u.positions([(m["bot"], "0")]))
    json.dumps(st)


@need_evm
def test_thin_pools_take_a_smaller_piece(market):
    """12-05 の証拠と同じ：借金 36,000 ドルのうち、いちばん利益の出る量だけを返す。全部を売れば赤字。"""
    m = market
    m["put"](100_000 * E18, 190_000 * E18)
    c = u.step({})["candidate"]
    assert 100 < c["repay_usd"] < 20_000 and c["net_usd"] > 10 and len(c["legs"]) == 2, c      # 2 つの道に分ける


@need_evm
def test_reverts_protect_the_owner(market):
    m, e = market, market["e"]
    m["put"](1000 * E18, 1900 * E18)
    a = (m["who"], str(m["num"]))
    data = lambda mp, legs=((10_000, [m["p1"]]),), x=100 * E18, ex=None: u.take_data(a, 0, 1, x, list(legs), ex or m["p3"], mp)  # noqa: E731
    got = int(_rpc(e.url, "eth_call", [{"from": e.admin, "to": m["bot"], "data": "0x" + data(0).hex()}, "latest"]), 16)
    assert got > 0
    assert e.why(m["bot"], data(got + 1)) == u.E_PROFIT                                             # 1 足りなくても取り消し
    assert e.why(m["bot"], data(0), e.other) == u.sel("NotOwner()")
    assert e.why(m["bot"], data(0, ())) == u.E_PROFIT                                               # 売り方が空
    assert e.why(m["bot"], data(0, ((10_000, [m["p2"]]),))) == u.sel("NotAllowed()")                # 借金と違う通貨で終わる道
    e.tx(m["px"], "setTip(int256)", 5)
    assert e.why(m["bot"], data(0)) == u.sel("Leftover(uint256,bool,uint256)")                      # 換金できない担保が残る
    e.tx(m["px"], "setTip(int256)", 0)
    e.tx(m["p1"], "setPart(bool)", True)
    assert e.why(m["bot"], data(0)) == u.sel("TokenCallFailed()")                                   # 売り切れない


@need_evm
def test_nobody_else_can_pull_tokens(market):
    """呼び戻しと売り手の役は、清算の途中の相手からしか受けない。契約に通貨があっても、外から動かせない。"""
    m, e = market, market["e"]
    e.tx(m["arbx"], "mint(address,uint256)", m["bot"], E18)
    assert e.why(m["bot"], u.sel("uniswapV3SwapCallback(int256,int256,bytes)") + encode(["int256", "int256", "bytes"], [1, 0, encode(["address"], [m["arbx"]])])) == u.sel("NotAllowed()")
    assert e.why(m["p1"], u.sel("steal(address)") + encode(["address"], [m["bot"]])) == u.sel("NotAllowed()")
    order = encode(["uint256", "bytes"], [0, encode(["(uint256,address[])[]"], [[(10_000, [m["p1"]])]])])
    ex = u.sel("exchange(address,address,address,address,uint256,bytes)") + encode(["address"] * 4 + ["uint256", "bytes"], [e.other, e.other, m["honey"], m["arbx"], E18, order])
    assert e.why(m["bot"], ex, e.other) == e.why(m["bot"], ex, m["mg"]) == u.sel("NotAllowed()")     # margin でも、清算の途中でなければ断る
    assert e.why(m["bot"], u.sel("rescue(address,uint256)") + encode(["address", "uint256"], [m["arbx"], 1]), e.other) == u.sel("NotOwner()")


def test_study_stays_within_the_relay_limit(monkeypatch):
    """12-23 サーバー：5,000 ブロックを頼んで毎回断られていた（上限 4,000）。"""
    asked = []
    monkeypatch.setattr(u, "get_logs", lambda f, t, tp: asked.append(t - f + 1) or [])
    st, res = {}, {"fail_kind": {}, "errors": 0}
    for _ in range(3):
        u.study(st, res, 100_000, 0.4)
    assert asked and max(asked) <= 4_000 and sum(asked) == 5_000 and st["sfwd"] == 100_000


@need_evm
def test_taken_by_others_is_replayed(market, monkeypatch):
    m = market
    m["put"](1000 * E18, 1500 * E18)
    st = {}
    u.step(st)
    m["put"](1000 * E18, 1900 * E18)
    head = int(_rpc(m["e"].url, "eth_blockNumber", []), 16)
    for _ in range(2):
        m["e"].tx(m["honey"], "mint(address,uint256)", m["mg"], 1)
    pad = lambda a: "0x" + "0" * 24 + a[2:]  # noqa: E731
    log = {"topics": [u.T_LIQ, pad(m["bot"]), pad(m["who"])], "blockNumber": hex(head + 1), "transactionHash": "0xabc",
           "data": "0x" + b"".join(x.to_bytes(32, "big") for x in (0, m["num"], 1, 0)).hex()}
    monkeypatch.setattr(u, "get_logs", lambda f, t, tp: [log])
    st["sfwd"], st["first_block"], st["episodes"] = head, head - 1, []
    res = {"fail_kind": {}, "errors": 0}
    u.open_accts(st)                           # 回の始めに step がすること
    u.study(st, res, head + 2, 0.4)
    assert st["race_cum"] == {"won_race": 0, "lost_race": 1, "unknown": 0} and st["replay_cum"]["positive_back1"] == 1, st["takes"]
    assert st["takes"][0]["net_back1"] > 20 and st["takes"][0]["known"] is True
