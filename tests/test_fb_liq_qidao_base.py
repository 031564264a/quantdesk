"""bots/fb_liq_qidao_base のテスト（ネットワークなし）。契約は anvil の中の偽の金庫・プール・通貨で本当に動かす（anvil・solc が無ければ飛ばす）。"""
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
UNIT = "fb_liq_qidao_base"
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
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, *u.VAULTS, u.EVIDENCE[0]):
        assert key in man
    sol = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "take" and cfg["chains"] == [u.CHAIN]
    assert [a.lower() for a in cfg["args_" + u.CHAIN]] == [u.MORPHO, u.USDC, u.MAI, u.MAI_POOL]
    assert ai_live.static_check(sol, "take") == []
    assert ai_live.selector_of(sol, "take") == "0x" + u.S_TAKE.hex()
    assert u.USDC in ai_live.CASH[u.CHAIN]            # 利益は送る係が換金できると認める通貨だけ


def test_hops():
    key = lambda n, f, a, b: f"{n}-{f}-{min(a, b)}-{max(a, b)}"  # noqa: E731
    pools = {key("uni", 500, u.CBETH, u.WETH): "0x01", key("uni", 500, u.WETH, u.USDC): "0x02", key("slip", 100, u.WETH, u.USDC): "0x03"}
    assert u.hops(u.CBETH, (("uni", 500, u.WETH), ("slip", 100, u.USDC)), pools) == [("0x01", u.WETH), ("0x03", u.USDC)]     # 売り場をまたいでよい


def test_errors_are_counted_not_raised(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("Max retries exceeded")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and "intents" not in r


# ---------- anvil ----------

HTTP = requests.Session()          # 接続を使い回す（1 回ごとにつなぐと、並べて動かしたとき Windows のポートが足りなくなる。12-23 に WinError 10048）


def _rpc(url, m, p):
    j = HTTP.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


class Env:
    def __init__(self, url):
        self.url, self.arts = url, solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
        self.arts["QiDaoLiquidator"] = solc_json(UNITDIR / "live" / "Contract.sol")["QiDaoLiquidator"]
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
        r = self.receipt(_rpc(self.url, "eth_sendTransaction", [{"from": self.admin, "data": code, "gas": hex(8_000_000), "value": hex(value)}]))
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
        j = HTTP.post(self.url, json={"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [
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
    """ETH = 2000 USDC、BTC = 60000 USDC、MAI = 1 USDC（手数料 0.3%）。金庫は包まれた cbETH と、そのままの BTC（8 桁）。"""
    e = anvil
    usdc, weth, cbeth, btc, mai = (e.deploy("Token") for _ in range(5))
    wrapped = e.deploy("Wrapped", ["address"], [cbeth])
    morpho, v3, slip = e.deploy("Morpho"), e.deploy("V3Factory"), e.deploy("SlipFactory")
    usd = lambda p, d: (p * 10 ** 6 * E18 // 10 ** d, 10 ** d * E18 // (p * 10 ** 6))  # noqa: E731
    for a, b, (ra, rb), f, fee in ((cbeth, weth, (E18, E18), v3, 500), (weth, usdc, usd(2000, 18), v3, 500), (btc, usdc, usd(60000, 8), slip, 100)):
        p = e.deploy("Pool", ["address", "address", "uint256", "uint256"], [a, b, ra, rb])
        e.tx(f, "set(address,address,uint24,address)", a, b, fee, p)
        for x in (a, b):
            e.tx(x, "mint(address,uint256)", p, 10 ** 26)
    stable = e.deploy("StablePool", ["address", "address"], [usdc, mai])
    e.tx(usdc, "mint(address,uint256)", stable, 10 ** 13)
    e.tx(mai, "mint(address,uint256)", stable, 10 ** 25)
    e.tx(stable, "sync()")
    e.tx(usdc, "mint(address,uint256)", morpho, 10 ** 24)
    v = {"eth": e.deploy("Vault", ["address", "address", "uint8"], [wrapped, mai, 18]), "btc": e.deploy("Vault", ["address", "address", "uint8"], [btc, mai, 8])}
    e.tx(wrapped, "mint(address,uint256)", v["eth"], 10 ** 24)
    e.tx(cbeth, "mint(address,uint256)", wrapped, 10 ** 24)
    e.tx(btc, "mint(address,uint256)", v["btc"], 10 ** 14)
    price = e.deploy("Price", ["uint160"], [int((2000 / 1e12) ** 0.5 * 2 ** 96)])
    for k, x in {"RELAY": e.url, "MORPHO": morpho, "MAI": mai, "MAI_POOL": stable, "QUOTER": v3, "V3_FACTORY": v3, "SLIP_QUOTER": slip, "SLIP_FACTORY": slip,
                 "PRICE_POOL": price, "MULTICALL3": e.deploy("Multicall"), "WETH": weth, "USDC": usdc, "VAULTS": {v["eth"]: cbeth, v["btc"]: btc}, "WATCH_SEC": 0}.items():
        monkeypatch.setattr(u, k, x)
    real = u.rpc                     # anvil のガス価格は本物と違うので、0.02 gwei に固定する
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(2 * 10 ** 7) if m == "eth_gasPrice" else real(m, p, timeout))
    return {"e": e, "v": v, "usdc": usdc, "weth": weth, "cbeth": cbeth, "btc": btc, "mai": mai, "wrapped": wrapped, "morpho": morpho, "v3": v3, "slip": slip,
            "bot": e.deploy("QiDaoLiquidator", ["address"] * 5, [e.admin, morpho, usdc, mai, stable])}


def put(m, k, vid, col, debt, price):
    m["e"].tx(m["v"][k], "set(uint256,uint256,uint256,uint256)", vid, col, debt, price * E18)


def job(m, flash, times=1, route=None, vid=3):
    if route is None:
        pool = lambda a, b: u.multi([(m["v3"], u.sel("getPool(address,address,uint24)") + u.pad(a) + u.pad(b) + u.u256(500))])[0][1][12:32].hex()  # noqa: E731
        route = [("0x" + pool(m["cbeth"], m["weth"]), m["weth"]), ("0x" + pool(m["weth"], m["usdc"]), m["usdc"])]
    legs = route if route and isinstance(route[0][0], int) else [(10000, route)] if route else []
    return (m["v"]["eth"], vid, m["cbeth"], flash, times, legs)


def data(m, j, mp=0):
    return u.S_TAKE + encode([u.JOB, "uint256"], [j, mp])


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["QiDaoLiquidator"]["bin-runtime"]
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731  末尾のメタデータを除く
    assert cut(u.RUNTIME[2:]) == cut(now)


@need_evm
@pytest.mark.parametrize("k,col,debt,price,rounds,want", [
    ("eth", 610 * E18 // 1000, 1000 * E18, 2000, 1, 43.0),        # 率 122%。1 回で 134% に戻る（550 × 0.99 − 500 ÷ 0.997）
    ("eth", 565 * E18 // 1000, 1000 * E18, 2000, 3, 75.3),        # 率 113%。3 回続けて取れる（962.5 × 0.99 − 875 ÷ 0.997）
    ("btc", 2_000_000, 1000 * E18, 60000, 1, 48.5),               # 率 120%。1 回で 130% に戻る。550 − 500 ÷ 0.997。包まれていない担保。Slipstream で売る
    ("eth", 7 * E18 // 1000, 12 * E18, 2000, 1, 1.03),            # 小さい借金は 1 回で全部（13.2 × 0.99 − 12 ÷ 0.997）
])
def test_unit_finds_and_real_tx_pays_owner(market, k, col, debt, price, rounds, want):
    """単位が出した依頼を、デプロイした契約に本当に送る：利益は owner へ、契約にも owner にも換金できないものは残らない。"""
    m, e = market, market["e"]
    put(m, k, 3, col, debt, price)
    r = u.step({})
    assert r["errors"] == 0 and r["positive"] == r["sim_positive_step"] == 1, r
    assert r["debts"] == 1 and r["ids_all"] == 10 and r["ids_unread"] == 2     # 0 番は消された番号
    before = e.bal(m["usdc"], e.admin)
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1"
    got = e.bal(m["usdc"], e.admin) - before
    assert got == r["candidate"]["profit_raw"] and got / 1e6 == pytest.approx(want, rel=0.03)
    toks = ("usdc", "weth", "cbeth", "btc", "mai", "wrapped")
    assert all(e.bal(m[t], m["bot"]) == 0 for t in toks)
    assert all(e.bal(m[t], e.admin) == 0 for t in toks[1:])
    assert r["candidate"]["rounds"] == rounds and u.look([[m["v"][k], 3, 125, 0]]) == []     # 取った後はもう清算できない


@need_evm
def test_thin_pools_are_split_and_real_tx_pays(market):
    """12-05 の 751 番の形：どの売り場も 1 か所では赤字、分ければ黒字。割合は合計 1 万で、売り残しは出ない。"""
    m, e = market, market["e"]
    p0 = "0x" + u.multi([(m["v3"], u.sel("getPool(address,address,uint24)") + u.pad(m["cbeth"]) + u.pad(m["weth"]) + u.u256(500))])[0][1][12:32].hex()
    e.tx(p0, "setDepth(address,uint256)", m["cbeth"], 3 * E18)
    p1 = e.deploy("Pool", ["address", "address", "uint256", "uint256"], [m["cbeth"], m["weth"], E18, E18])
    e.tx(p1, "setDepth(address,uint256)", m["cbeth"], 3 * E18)
    e.tx(m["slip"], "set(address,address,uint24,address)", m["cbeth"], m["weth"], 1, p1)
    for x in ("cbeth", "weth"):
        e.tx(m[x], "mint(address,uint256)", p1, 10 ** 26)
    put(m, "eth", 3, 610 * E18 // 1000, 1000 * E18, 2000)
    assert e.why(m["bot"], data(m, job(m, 503 * 10 ** 6))) == u.sel("SwapShort(uint256,uint256)")          # 1 か所だけなら赤字
    r = u.step({})
    assert r["errors"] == 0 and r["positive"] == 1 and r["candidate"]["legs"] == 2 and r["candidate"]["rounds"] == 1, r
    before = e.bal(m["usdc"], e.admin)
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1"
    assert e.bal(m["usdc"], e.admin) - before == r["candidate"]["profit_raw"] > 0
    assert all(e.bal(m[t], w) == 0 for t in ("weth", "cbeth", "mai", "wrapped") for w in (m["bot"], e.admin))


@need_evm
def test_healthy_or_market_below_oracle_is_not_sent(market):
    """12-05 の 751 番：清算できる状態でも、市場の値段が金庫の値段より 2 割安い間は赤字。依頼を出さない。"""
    m = market
    put(m, "eth", 3, 700 * E18 // 1000, 1000 * E18, 2000)                      # 率 140%：近いが、まだ取れない
    r = u.step({})
    assert r["near"] == 1 and r["open_now"] == 0 and r["fail_kind"] == {"no_opportunity": 1}
    put(m, "eth", 3, 490 * E18 // 1000, 1000 * E18, 2500)                      # 率 122%。金庫は 2500、市場は 2000
    r = u.step({})
    assert r["open_now"] == 1 and r["positive"] == 0 and "intents" not in r and set(r["fail_kind"]) == {"sim_revert_swap"}


@need_evm
def test_same_opportunity_is_not_sent_again_until_time_passes(market):
    m = market
    put(m, "eth", 3, 610 * E18 // 1000, 1000 * E18, 2000)
    st = {}
    a, b = u.step(st), u.step(st)
    assert len(a["intents"]) == 1 and a["positive"] == 1
    assert "intents" not in b and b["positive"] == 0 and b["sim_positive_now"] == 1 and b["errors"] == 0
    st["episodes"][-1]["sent_block"] -= u.RESEND_BLOCKS
    c = u.step(st)
    assert len(c["intents"]) == 1 and c["positive"] == 0


@need_evm
def test_reverts_protect_the_owner(market):
    m, e = market, market["e"]
    put(m, "eth", 3, 610 * E18 // 1000, 1000 * E18, 2000)
    full = 503 * 10 ** 6
    ok = int(_rpc(e.url, "eth_call", [{"from": e.admin, "to": m["bot"], "data": "0x" + data(m, job(m, full)).hex()}, "latest"]), 16)
    assert e.why(m["bot"], data(m, job(m, full), ok + 1)) == u.sel("NotEnoughProfit(uint256,uint256)")   # 1 足りなくても取り消し
    assert e.why(m["bot"], data(m, job(m, full)), e.other) == u.sel("NotOwner()")
    assert e.why(m["bot"], data(m, job(m, full, route=[]))) == u.sel("BadRoute()")
    r1 = job(m, full)[5][0][1]
    assert e.why(m["bot"], data(m, job(m, full, route=[(10001, r1), (0, r1)]))) == u.sel("BadRoute()")     # 割合の合計が 1 を超える
    assert e.why(m["bot"], data(m, job(m, full, route=[(5000, r1), (0, r1[:1])]))) == u.sel("BadRoute()")  # USDC で終わらない道
    assert e.why(m["bot"], data(m, job(m, 100 * 10 ** 6))) == u.sel("NotLiquidatable()")       # MAI が足りない
    assert e.why(m["bot"], data(m, job(m, full, vid=2))) == u.sel("NotLiquidatable()")         # 借金の無い番号
    assert e.send(m["morpho"], u.sel("poke(address,bytes)") + encode(["address", "bytes"], [m["bot"], b""]))["status"] == "0x0"
    assert e.why(m["bot"], u.sel("rescue(address,uint256)") + encode(["address", "uint256"], [m["usdc"], 0]), e.other) == u.sel("NotOwner()")


@need_evm
def test_taken_by_others_is_replayed(market, monkeypatch):
    """取られた清算：1 つ前のブロックの状態で再現し、見張っていたのに出せなかったら lost_race。"""
    m, e = market, market["e"]
    st = {}
    assert u.step(st)["fail_kind"].get("no_opportunity") == 1
    put(m, "eth", 3, 610 * E18 // 1000, 1000 * E18, 2000)
    e.tx(m["mai"], "mint(address,uint256)", e.admin, 600 * E18)
    e.tx(m["mai"], "approve(address,uint256)", m["v"]["eth"], 600 * E18)
    e.tx(m["v"]["eth"], "liquidateVault(uint256,uint256)", 3, 0)               # 相手が取る
    res = {"fail_kind": {}, "errors": 0}
    u.study(st, res, int(_rpc(e.url, "eth_blockNumber", []), 16) + 1, 2000.0)
    assert res["errors"] == 0 and st["race_cum"] == {"won_race": 0, "lost_race": 1, "unknown": 0} and st["replay_cum"] == {"positive": 1}, st["takes"]
    assert st["takes"][0]["id"] == 3 and st["takes"][0]["mai"] == 500 and st["takes"][0]["by"] == e.admin and st["takes"][0]["net_usd"] > 35
