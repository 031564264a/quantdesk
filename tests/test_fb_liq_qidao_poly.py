"""bots/fb_liq_qidao_poly のテスト（ネットワークなし）。契約は anvil の中の偽の金庫・プール・通貨で本当に動かす（anvil・solc が無ければ飛ばす）。"""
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
UNIT = "fb_liq_qidao_poly"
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
    assert check_code(src) == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN and "8545/live" not in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, *u.VAULTS, u.EVIDENCE[0]):
        assert key in man
    sol = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "take" and cfg["chains"] == [u.CHAIN] and cfg["contract"] == "QiDaoLiquidator"
    assert [a.lower() for a in cfg["args_" + u.CHAIN]] == [u.BALANCER, u.USDCE, u.MAI, u.MAI_POOL]
    assert ai_live.static_check(sol, "take") == []
    assert ai_live.selector_of(sol, "take") == "0x" + u.S_TAKE.hex()
    assert set(u.CASH) <= set(ai_live.CASH[u.CHAIN])            # 利益は送る係が換金できると認める通貨だけ
    assert u.T_LIQ.startswith("0x4d151d3a98b83151d51917640c221f8c8e3c0544")     # 12-23 に受領書で読んだイベントの印


def test_mai_price_and_floor():
    # 12-05 のブロック 98472917 の本物のプール（316,700 USDC.e・316,488 MAI）。まねた取引は 804.110235 USDC.e で 798.340926541857191478 MAI を買った
    x = u.pay_for(798340926541857191478, 316700181316, 316487766424545540000000)
    assert x == 803306929 and 0 < 804110235 - x < x // 900      # 相手はちょうど 0.1% 多く払っていた。この式は要る分だけ（本物のプールで通ることは過去のブロックの eth_call で確かめた）
    assert u.pay_for(10 ** 20, 1, 10 ** 20) is None
    assert u.min_profit_for({"profit_raw": 1000, "cost_raw": 10}) == 500
    assert u.min_profit_for({"profit_raw": 1000, "cost_raw": 400}) == 600      # ガス代の 1.5 倍を下回らない


def test_rounds():
    assert u.rounds_for(500, 1000, 122, 125) == 1               # 134% に戻る
    assert u.rounds_for(500, 1000, 113, 125) == 3               # 116 → 122 → 134
    assert u.rounds_for(500, 1000, 117, 125) == 2               # 124 → 138
    assert u.rounds_for(500, 1000, 105, 125) == 3               # 110 を割ると戻らない。上限の 3 回
    assert u.rounds_for(12, 12, 110, 125) == 1                  # 小さい借金は 1 回で全部


def test_errors_are_counted_not_raised(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("Max retries exceeded")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and "intents" not in r


def _fake_chain(monkeypatch, n):
    """金庫ごとに n 個の番号。10 番ごとに借金 1 MAI。まとめ読み 1 回ごとの件数を返す。"""
    seen = []

    def multi(calls, block="latest"):
        seen.append(len(calls))
        out = []
        for a, d in calls:
            if d[:4] == u.S_DEBT:
                assert a in u.VAULTS
                out.append(u.word(E18 if u.num(d[4:]) % 10 == 0 else 0))
            else:
                out.append(u.word(n - 1 if d[:4] == u.sel("vaultCount()") else 130))
        return out
    monkeypatch.setattr(u, "multi", multi)
    return seen


def test_list_is_read_in_small_parts(monkeypatch):
    """12-23 11:00 の判定役の指摘（payload_too_large）：1 回 200 個まで。"""
    seen = _fake_chain(monkeypatch, 450)
    st = {}
    assert u.load(st) is True and "scan" not in st
    assert max(seen) <= u.CHUNK == 200
    assert st["ids_all"] == 900 and len(st["ids"]) == 90 and st["debt_mai"] == 90.0
    data = u.S_AGG + encode(["(address,bool,bytes)[]"], [[(next(iter(u.VAULTS)), True, u.S_DEBT + u.word(1))] * u.CHUNK])
    assert len(data) * 2 < 128_000                 # 要求の大きさ（文字数）


def test_slow_list_continues_next_time_and_keeps_old_ids(monkeypatch):
    _fake_chain(monkeypatch, 450)
    clock = [1000.0]
    monkeypatch.setattr(u.time, "time", lambda: clock.__setitem__(0, clock[0] + 6) or clock[0])      # 1 回聞くたびに 6 秒たつ
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: "0x64")
    st = {}
    r = u.step(st)
    assert r["listing"] == 1 and r["errors"] == 0 and 0 < r["ids_read"] == st["scan"]["pos"] < 900 and "ids" not in st
    json.dumps(st)                                 # 状態は保存できる形
    for _ in range(20):
        if u.load(st):
            break
    assert len(st["ids"]) == 90 == len({tuple(x) for x in st["ids"]})      # 抜けも重なりも無い
    st["list_t"], old = 0, list(st["ids"])
    assert u.load(st) is False and st["ids"] == old                          # 読み直しの途中は前の一覧のまま


def test_out_of_gas_quote_is_halved(monkeypatch):
    """薄いプール 1 つがガスを使い切っても、ほかの見積もりは失わない。ほかの断りは、そのまま上に返す。"""
    def multi(calls, block="latest"):
        if any(d == b"bad" for _, d in calls):
            raise u.RpcError({"code": -32000, "message": "out of gas"})
        return [u.word(7)] * len(calls)
    monkeypatch.setattr(u, "multi", multi)
    calls = [("0x01", b"ok")] * 23
    calls[13] = ("0x01", b"bad")
    assert u.quotes(calls, "latest") == [7] * 13 + [0] + [7] * 9
    monkeypatch.setattr(u, "multi", lambda c, b="latest": (_ for _ in ()).throw(u.RpcError({"message": "rate limit"})))
    with pytest.raises(u.RpcError):
        u.quotes(calls, "latest")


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
                                                                     "gas": hex(5_000_000), "value": hex(value)}]))

    def tx(self, to, sig, *args, value=0):
        types = sig[sig.index("(") + 1:-1].split(",") if not sig.endswith("()") else []
        assert self.send(to, u.sel(sig) + encode(types, list(args)), value=value)["status"] == "0x1"

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + (u.sel("balanceOf(address)") + encode(["address"], [who])).hex()}, "latest"]), 16)

    def why(self, to, data, frm=None):
        """取り消しの中身（最初の 4 バイト）。"""
        j = HTTP.post(self.url, json={"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [
            {"from": frm or self.admin, "to": to, "data": "0x" + data.hex(), "gas": hex(5_000_000)}, "latest"]}, timeout=10).json()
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
    """ETH = 2000 ドル、BTC = 60000 ドル、MAI = 約 1 ドル（v2 型、手数料 0.3%）。金庫は包まれた wstETH（WETH 経由で売る）と、包まれた BTC（8 桁。Algebra で直接売る）。"""
    e = anvil
    usdc, weth, wst, btc, mai = (e.deploy("Token") for _ in range(5))
    while mai < usdc:                # 本物と同じ並び（売り場の token0 = USDC.e）
        mai = e.deploy("Token")
    wwst, wbtc = e.deploy("Wrapped", ["address"], [wst]), e.deploy("Wrapped", ["address"], [btc])
    bal, v3, alg = e.deploy("Balancer"), e.deploy("V3Factory"), e.deploy("AlgFactory")
    usd = lambda p, d: (p * 10 ** 6 * E18 // 10 ** d, 10 ** d * E18 // (p * 10 ** 6))  # noqa: E731
    pools = {}
    for name, a, b, (ra, rb), f, fee in (("wst", wst, weth, (E18, E18), v3, 500), ("weth", weth, usdc, usd(2000, 18), v3, 500), ("btc", btc, usdc, usd(60000, 8), alg, 0)):
        pools[name] = p = e.deploy("Pool", ["address", "address", "uint256", "uint256"], [a, b, ra, rb])
        e.tx(f, "set(address,address,uint24,address)", a, b, fee, p)
        for x in (a, b):
            e.tx(x, "mint(address,uint256)", p, 10 ** 26)
    e.tx(pools["btc"], "setAlgebra()")
    pair = e.deploy("V2Pair", ["address", "address"], [usdc, mai])
    e.tx(usdc, "mint(address,uint256)", pair, 316_000 * 10 ** 6)               # 本物と同じくらいの深さ
    e.tx(mai, "mint(address,uint256)", pair, 316_000 * E18)
    e.tx(pair, "sync()")
    e.tx(usdc, "mint(address,uint256)", bal, 10 ** 12)
    v = {"eth": e.deploy("Vault", ["address", "address", "uint8"], [wwst, mai, 18]), "btc": e.deploy("Vault", ["address", "address", "uint8"], [wbtc, mai, 8])}
    for w, raw, vault in ((wwst, wst, v["eth"]), (wbtc, btc, v["btc"])):
        e.tx(w, "mint(address,uint256)", vault, 10 ** 24)
        e.tx(raw, "mint(address,uint256)", w, 10 ** 24)
    price = e.deploy("Price", ["uint160"], [int((0.06 / 1e12) ** 0.5 * 2 ** 96)])
    for k, x in {"RELAY": e.url, "BALANCER": bal, "MAI": mai, "MAI_POOL": pair, "QUOTER": v3, "V3_FACTORY": v3, "ALG_QUOTER": alg, "ALG_FACTORY": alg, "POL_POOL": price,
                 "MULTICALL3": e.deploy("Multicall"), "WETH": weth, "USDCE": usdc, "USDC": e.deploy("Token"), "WATCH_SEC": 0, "KEEP": {wst: 0.99, btc: 0.99},
                 "VAULTS": {v["eth"]: wst, v["btc"]: btc}}.items():
        monkeypatch.setattr(u, k, x)
    monkeypatch.setattr(u, "MIDS", (u.WETH, u.USDC))
    real = u.rpc                     # anvil のガス価格は本物と違うので、12-05 と同じ 260 gwei に固定する
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(260 * 10 ** 9) if m == "eth_gasPrice" else real(m, p, timeout))
    return {"e": e, "v": v, "usdc": usdc, "weth": weth, "wst": wst, "btc": btc, "mai": mai, "wwst": wwst, "wbtc": wbtc, "bal": bal, "v3": v3, "alg": alg, "pools": pools,
            "price": price, "bot": e.deploy("QiDaoLiquidator", ["address"] * 5, [e.admin, bal, usdc, mai, pair])}


def put(m, k, vid, col, debt, price):
    m["e"].tx(m["v"][k], "set(uint256,uint256,uint256,uint256)", vid, col, debt, price * E18)


def job(m, flash=510 * 10 ** 6, times=1, legs=None, vid=3, und=None):
    if legs is None:
        legs = [(10000, [(m["pools"]["wst"], m["weth"]), (m["pools"]["weth"], m["usdc"])])]
    return (m["v"]["eth"], vid, und or m["wst"], flash, times, legs)


def data(j, mp=0):
    return u.S_TAKE + encode([u.JOB, "uint256"], [j, mp])


TOKS = ("weth", "wst", "btc", "mai", "wwst", "wbtc")
OPEN = ("eth", 3, 610 * E18 // 1000, 1000 * E18, 2000)            # 担保率 122%。払う MAI は 500、担保は 550 ドルぶん


@need_evm
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["QiDaoLiquidator"]["bin-runtime"]
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731  末尾のメタデータを除く
    assert cut(u.RUNTIME[2:]) == cut(now)


@need_evm
@pytest.mark.parametrize("k,col,debt,price,rounds,want", [
    ("eth", 610 * E18 // 1000, 1000 * E18, 2000, 1, 42.2),        # 1 回で健全に戻る。550 × 0.99 − 500 ÷ 0.997（と、MAI の売り場の値動き）
    ("eth", 565 * E18 // 1000, 1000 * E18, 2000, 3, 72.9),        # 率 113%。3 回続けて取れる。962.5 × 0.99 − 875 ÷ 0.997
    ("btc", 2_000_000, 1000 * E18, 60000, 1, 42.2),               # 8 桁の担保。Algebra 型のプールで売る
    ("eth", 7 * E18 // 1000, 12 * E18, 2000, 1, 1.03),            # 小さい借金は 1 回で全部
])
def test_unit_finds_and_real_tx_pays_owner(market, k, col, debt, price, rounds, want):
    """単位が出した依頼を、デプロイした契約に本当に送る：利益は owner へ、借りた分は全部返り、換金できないものは残らない。"""
    m, e = market, market["e"]
    put(m, k, 3, col, debt, price)
    r = u.step({})
    assert r["errors"] == 0 and r["positive"] == r["sim_positive_step"] == 1 and r["debtors"] == 1, r
    before, lender = e.bal(m["usdc"], e.admin), e.bal(m["usdc"], m["bal"])
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1"
    got = e.bal(m["usdc"], e.admin) - before
    assert got == r["candidate"]["profit_raw"] and got / 1e6 == pytest.approx(want, rel=0.03)
    assert e.bal(m["usdc"], m["bal"]) == lender
    assert e.bal(m["usdc"], m["bot"]) == 0 and all(e.bal(m[t], w) == 0 for t in TOKS for w in (m["bot"], e.admin))
    assert r["candidate"]["rounds"] == rounds and u.look([[m["v"][k], 3]]) == []      # 取った後はもう清算できない


@need_evm
def test_thin_pools_are_split_and_real_tx_pays(market):
    """12-05 の 70 番の形：どの売り場も 1 か所では赤字、分ければ黒字。見積もりがガスを使い切るプールは使わない。"""
    m, e = market, market["e"]
    e.tx(m["pools"]["wst"], "setDepth(address,uint256)", m["wst"], 3 * E18)
    more = []
    for f, fee in ((m["alg"], 0), (m["v3"], 100)):
        p = e.deploy("Pool", ["address", "address", "uint256", "uint256"], [m["wst"], m["weth"], E18, E18])
        e.tx(p, "setDepth(address,uint256)", m["wst"], 3 * E18)
        e.tx(f, "set(address,address,uint24,address)", m["wst"], m["weth"], fee, p)
        for x in ("wst", "weth"):
            e.tx(m[x], "mint(address,uint256)", p, 10 ** 26)
        more.append(p)
    e.tx(more[0], "setAlgebra()")
    e.tx(more[1], "setHeavy()")
    put(m, *OPEN)
    assert e.why(m["bot"], data(job(m))) == u.sel("SwapShort(uint256,uint256)")          # 1 か所だけなら赤字
    r = u.step({})
    assert r["errors"] == 0 and r["positive"] == 1 and r["candidate"]["legs"] == 2, r
    before = e.bal(m["usdc"], e.admin)
    assert e.send(m["bot"], bytes.fromhex(r["intents"][0]["data"][2:]))["status"] == "0x1"
    assert e.bal(m["usdc"], e.admin) - before == r["candidate"]["profit_raw"] > 0
    assert all(e.bal(m[t], w) == 0 for t in TOKS for w in (m["bot"], e.admin))


@need_evm
def test_healthy_or_market_below_oracle_is_not_sent(market):
    m = market
    put(m, "eth", 3, 700 * E18 // 1000, 1000 * E18, 2000)                      # 率 140%：まだ取れない
    r = u.step({})
    assert r["open_now"] == 0 and r["fail_kind"] == {"no_opportunity": 1} and r["near"][0][0] == 1.12
    put(m, "eth", 3, 490 * E18 // 1000, 1000 * E18, 2500)                      # 率 122%。金庫は 2500、市場は 2000
    r = u.step({})
    assert r["open_now"] == 1 and r["positive"] == 0 and "intents" not in r and set(r["fail_kind"]) == {"sim_revert_swap"}


@need_evm
def test_same_opportunity_is_not_sent_again_until_time_passes(market):
    m = market
    put(m, *OPEN)
    st = {}
    a, b = u.step(st), u.step(st)
    assert a["positive"] == 1 and len(a["intents"]) == 1, a
    assert "intents" not in b and b["positive"] == 0 and b["sim_positive_now"] == 1 and b["errors"] == 0
    st["episodes"][-1]["sent_block"] -= u.RESEND_BLOCKS
    c = u.step(st)
    assert len(c["intents"]) == 1 and c["positive"] == 0
    put(m, "eth", 3, 610 * E18 // 1000, 0, 2000)                               # 取られたら閉じる
    assert u.step(st)["fail_kind"] == {"no_opportunity": 1} and "gone_block" in st["episodes"][-1]


@need_evm
def test_reverts_protect_the_owner(market):
    m, e = market, market["e"]
    put(m, *OPEN)
    bot, r1 = m["bot"], job(m)[5][0][1]
    ok = int(_rpc(e.url, "eth_call", [{"from": e.admin, "to": bot, "data": "0x" + data(job(m)).hex()}, "latest"]), 16)
    assert ok > 40 * 10 ** 6
    assert e.why(bot, data(job(m), ok + 1)) == u.sel("NotEnoughProfit(uint256,uint256)")              # 1 足りなくても取り消し
    lender, own = e.bal(m["usdc"], m["bal"]), e.bal(m["usdc"], e.admin)
    assert e.send(bot, data(job(m), ok + 1))["status"] == "0x0"                                       # 本当に送っても、何も動かない
    assert (e.bal(m["usdc"], m["bal"]), e.bal(m["usdc"], e.admin), e.bal(m["usdc"], bot)) == (lender, own, 0)
    assert u.look([[m["v"]["eth"], 3]]) != []
    assert e.why(bot, data(job(m)), e.other) == u.sel("NotOwner()")
    assert e.why(bot, data(job(m, legs=[]))) == u.sel("BadRoute()")
    assert e.why(bot, data(job(m, legs=[(10001, r1), (0, r1)]))) == u.sel("BadRoute()")               # 割合の合計が 1 を超える
    assert e.why(bot, data(job(m, legs=[(5000, r1), (0, r1[:1])]))) == u.sel("BadRoute()")            # USDC.e で終わらない道
    assert e.why(bot, data(job(m, und=m["mai"]))) == u.sel("BadRoute()")
    assert e.why(bot, data(job(m, vid=2))) == u.sel("NotLiquidatable()")                              # 借金の無い番号（もう取られた）
    assert e.why(bot, data(job(m, flash=100 * 10 ** 6))) == u.sel("TokenCallFailed()")                # 借りた額が MAI の代金に足りない
    assert e.why(bot, u.sel("rescue(address,uint256)") + encode(["address", "uint256"], [m["usdc"], 0]), e.other) == u.sel("NotOwner()")
    # 誰かが勝手にコールバックを呼ぶ
    assert e.send(m["bal"], u.sel("poke(address,bytes)") + encode(["address", "bytes"], [bot, b""]))["status"] == "0x0"
    for name in ("poke(address)", "pokeAlgebra(address)"):
        assert e.send(m["pools"]["wst"], u.sel(name) + encode(["address"], [bot]))["status"] == "0x0"


@need_evm
def test_leftovers_and_short_sales_revert(market):
    m, e = market, market["e"]
    put(m, *OPEN)
    ok = int(_rpc(e.url, "eth_call", [{"from": e.admin, "to": m["bot"], "data": "0x" + data(job(m)).hex()}, "latest"]), 16)
    e.tx(m["bal"], "setFee(uint256)", 100)                                     # 貸し手が手数料を取り始めたら、その分も返す
    fee = int(_rpc(e.url, "eth_call", [{"from": e.admin, "to": m["bot"], "data": "0x" + data(job(m)).hex()}, "latest"]), 16)
    assert ok - fee == 5_100_000
    e.tx(m["bal"], "setFee(uint256)", 0)
    e.tx(m["v"]["eth"], "setLess(uint256)", E18)                               # MAI が 1 枚余る → 持ち帰らず取り消し
    assert e.why(m["bot"], data(job(m))) == u.sel("Leftover(address,uint256)")
    e.tx(m["v"]["eth"], "setLess(uint256)", 0)
    e.tx(m["pools"]["weth"], "setShort(address,uint256)", m["weth"], 2000)     # 売りが見積もりより 2 割少ない → 返せない
    assert e.why(m["bot"], data(job(m))) == u.sel("SwapShort(uint256,uint256)")
    r = u.step({})                                                             # 見積もりは黒字でも、試算で止まり、依頼を出さない
    assert r["positive"] == 0 and "intents" not in r and set(r["fail_kind"]) == {"sim_revert_swap"}


@need_evm
def test_taken_by_others_is_replayed(market):
    """取られた清算：1 つ前のブロックの状態で再現し、見張っていたのに出せなかったら lost_race。塵は数えない。"""
    m, e = market, market["e"]
    e.tx(m["mai"], "mint(address,uint256)", e.admin, 600 * E18)
    e.tx(m["mai"], "approve(address,uint256)", m["v"]["eth"], 600 * E18)
    put(m, "eth", 3, 700 * E18 // 1000, 1000 * E18, 2000)
    st = {}
    assert u.step(st)["fail_kind"] == {"no_opportunity": 1}
    put(m, *OPEN)
    e.tx(m["v"]["eth"], "liquidateVault(uint256,uint256)", 3, 0)               # 相手が取る
    put(m, "eth", 4, 305 * E18 // 10 ** 6, E18 // 2, 2000)
    e.tx(m["v"]["eth"], "liquidateVault(uint256,uint256)", 4, 0)               # 塵
    e.tx(m["mai"], "mint(address,uint256)", e.other, 1)
    r = u.step(st)
    assert r["errors"] == 0 and r["race_cum"] == {"won_race": 0, "lost_race": 1, "unknown": 0} and r["replay_cum"] == {"positive": 1, "dust": 1}, r
    t = st["takes"][0]
    assert t["id"] == 3 and t["mai"] == 500 and t["by"] == e.admin.lower() and 40 < t["net_usd"] < 43
