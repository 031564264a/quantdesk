"""bots/fb_auction_hai_op：HAI の担保の競売を元手なしで落札する単位。契約は anvil で本物の取引として動かす。"""
import importlib.util
import json
import shutil
import socket
import subprocess
import time
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "bots/fb_auction_hai_op"
E18 = 10 ** 18


def load():
    s = importlib.util.spec_from_file_location("hai_unit", D / "unit.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


u = load()
tool = lambda n: next((str(p) for p in (Path("/opt/tools") / n, Path.home() / ".foundry/bin" / n) if p.exists()), None) or shutil.which(n)  # noqa: E731
ANVIL, SOLC = tool("anvil"), tool("solc")


def solc(path):
    o = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(o)["contracts"].items()}


def test_gate():
    from agents_ds.builder import check_code
    from live import ai_live
    assert check_code((D / "unit.py").read_text(encoding="utf-8")) == [] and u.NAME == D.name and u.RELAY.endswith("/paper/optimism")
    assert ai_live.static_check((D / "live/Contract.sol").read_text(encoding="utf-8"), "take") == []
    assert u.WETH in ai_live.CASH["optimism"]                     # 残るお金が、送る係の換金できるお金の一覧にある
    y = (D / "live/live.yaml").read_text(encoding="utf-8")
    assert f"[{u.HAI}, {u.WETH}, {u.SAFE_ENGINE}, {u.COIN_JOIN}, {u.HAI_POOL}]" in y


def test_min_out_covers_gas_and_never_exceeds_the_estimate():
    assert u.min_out({"wei": 10 ** 16, "cost_usd": 0.001}, 1400) == 5 * 10 ** 15
    assert u.min_out({"wei": 10 ** 13, "cost_usd": 0.013}, 1400) == 10 ** 13
    assert u.min_out({"wei": 10 ** 14, "cost_usd": 0.05}, 1400) == int(1.5 * 0.05 / 1400 * 1e18) + 1


def test_race():
    assert [u.race_of(a, 100) for a in (None, 100, 99, 98)] == ["lost_race", "lost_race", "unknown", "won_race"]


def test_rpc_down_keeps_required_keys(monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("refused")))
    r = u.step({})
    assert r["errors"] == 1 and r["sim_positive_step"] == 0 and r["fail_kind"] == {"rpc_denied": 1}


@pytest.fixture
def market(monkeypatch):
    if not (ANVIL and SOLC):
        pytest.skip("anvil/solc が無い")
    art, m = solc(D / "live/Contract.sol")["HaiAuctionTaker"], solc(D / "contracts/test/Mocks.sol")
    assert "0x" + art["bin-runtime"] == u.RUNTIME
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    class E:
        pass
    e = E()

    def rpc(method, params, timeout=20):
        j = requests.post(f"http://127.0.0.1:{port}", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=timeout).json()
        if "error" in j:
            raise u.RpcError(j["error"])
        return j["result"]
    try:
        for _ in range(100):
            try:
                e.me, e.other = rpc("eth_accounts", [])[:2]
                break
            except requests.ConnectionError:
                time.sleep(0.1)

        def send(data, to=None, frm=None, ok=True):
            h = rpc("eth_sendTransaction", [{"from": frm or e.me, "data": data, "gas": hex(6_000_000), **({"to": to} if to else {})}])
            r = None
            while r is None:
                r = rpc("eth_getTransactionReceipt", [h])
            assert (r["status"] == "0x1") == ok
            return r
        sel = lambda sig: u_sel(sig)  # noqa: E731
        e.rpc, e.send = rpc, send
        e.new = lambda n, t=(), v=(): send("0x" + m[n]["bin"] + encode(list(t), list(v)).hex())["contractAddress"]
        e.do = lambda to, sig, t=(), v=(), **k: send("0x" + (sel(sig) + encode(list(t), list(v))).hex(), to, **k)
        e.view = lambda to, sig, t=(), v=(): int(rpc("eth_call", [{"to": to, "data": "0x" + (sel(sig) + encode(list(t), list(v))).hex()}, "latest"]), 16)
        e.bal = lambda t, w: e.view(t, "balanceOf(address)", ["address"], [w])
        hai, weth, wst = (e.new("Token") for _ in range(3))
        se = e.new("SafeEngine")
        cj = e.new("CoinJoin", ["address"] * 2, [se, hai])
        e.pool = e.new("Pool", ["address", "address", "uint256"], [hai, weth, E18 // 1000])          # 1 HAI = 0.001 WETH
        sell = e.new("Pool", ["address", "address", "uint256"], [wst, weth, 12 * E18 // 10])          # 1 wstETH = 1.2 WETH
        e.houses, mk = {}, {}
        for n, tok, pr in (("WETH", weth, 900), ("WSTETH", wst, 1080)):                              # どちらも 1 WETH あたり 900 HAI（1 割安い）
            h, j = e.new("House", ["address", "uint256", "uint256"], [se, 2 * E18, pr * E18]), e.new("CollJoin", ["address"] * 2, [se, tok])
            e.do(tok, "mint(address,uint256)", ["address", "uint256"], [j, 100 * E18])
            e.houses[n], mk[n] = h, (h, j, tok, u.ZERO if n == "WETH" else sell)
        for t, w in ((hai, e.pool), (hai, e.pool), (hai, e.pool), (weth, sell)):
            e.do(t, "mint(address,uint256)", ["address", "uint256"], [w, 1000 * E18])
        for k, v in dict(HAI=hai, WETH=weth, WSTETH=wst, SAFE_ENGINE=se, COIN_JOIN=cj, HAI_POOL=e.pool, MARKETS=mk, rpc=rpc).items():
            monkeypatch.setattr(u, k, v)
        e.hai, e.weth, e.wst, e.se = hai, weth, wst, se
        e.bot = send("0x" + art["bin"] + encode(["address"] * 6, [e.me, hai, weth, se, cj, e.pool]).hex())["contractAddress"]
        yield e
    finally:
        p.terminate()
        p.wait()


def u_sel(sig):
    from Crypto.Hash import keccak
    return keccak.new(digest_bits=256, data=sig.encode()).digest()[:4]


def test_selectors_match_the_contract():
    assert u.S_TAKE == u_sel("take((address,address,address,address,uint256),uint256,uint256)")
    assert (u.S_COUNT, u.S_AUCTION, u.S_ANSWER) == tuple(u_sel(s) for s in ("auctionsStarted()", "auctions(uint256)", "latestAnswer()"))
    assert u.T_BUY == "0x" + __import__("Crypto.Hash.keccak", fromlist=["new"]).new(digest_bits=256, data=b"BuyCollateral(uint256,address,uint256,uint256,uint256)").hexdigest()


def sim(e, market, bid, mp=1):
    return int(e.rpc("eth_call", [{"from": u.DRY_OWNER, "to": u.DRY_ADDR, "data": u.take_data(market, 1, bid * E18, mp)}, "latest", u.override()]), 16)


@pytest.mark.parametrize("name", ["WETH", "WSTETH"])
def test_real_tx_pays_owner_and_leaves_nothing(market, name):
    e = market
    want = 180 * E18 // 900 - 180 * E18 // 1000                      # 180 HAI で 0.2 WETH 分を買い、0.18 WETH を払う
    assert abs(sim(e, name, 180) - want) <= 2
    e.send(u.take_data(name, 1, 180 * E18, want - 2), e.bot)
    assert abs(e.bal(e.weth, e.me) - want) <= 2 and e.bal(e.hai, e.me) == 0
    assert [e.bal(t, e.bot) for t in (e.hai, e.weth, e.wst)] == [0, 0, 0] and e.view(e.se, "coinBalance(address)", ["address"], [e.bot]) == 0
    assert e.view(e.se, "can(address,address)", ["address"] * 2, [e.bot, e.houses[name]]) == 0       # 競売の契約への許可も残さない


def test_reverts(market):
    e = market
    want = sim(e, "WETH", 180)
    kind = lambda f: u.classify(f.value)[1]  # noqa: E731
    with pytest.raises(u.RpcError) as x:                              # 下限に 1 足りない
        sim(e, "WETH", 180, want + 1)
    assert kind(x) == "NotEnough"
    e.send(u.take_data("WETH", 1, 180 * E18, 1), e.bot, frm=e.other, ok=False)                    # owner 以外
    e.do(e.bot, "rescue(address,uint256)", ["address", "uint256"], [e.weth, 0], frm=e.other, ok=False)
    e.do(e.pool, "poke(address,bytes)", ["address", "bytes"], [e.bot, b""], ok=False)              # 実行中でない呼び戻し
    assert abs(sim(e, "WETH", 10 ** 6) - 2 * E18 // 10) <= 2                                       # 残りより多い額は、残りの分（1,800 HAI）に減る
    e.do(e.houses["WETH"], "set(uint256,uint256)", ["uint256"] * 2, [900 * E18, 2 * E18])
    with pytest.raises(u.RpcError) as x:                              # 中の残高に 2 HAI 残る
        sim(e, "WETH", 180)
    assert kind(x) == "Leftover"
    e.do(e.houses["WETH"], "set(uint256,uint256)", ["uint256"] * 2, [1001 * E18, 0])
    with pytest.raises(u.RpcError) as x:                              # 割引がまだ小さい：代金に足りない
        sim(e, "WETH", 180)
    assert kind(x) == "NotEnough" and u.classify(x.value)[0] == "sim_negative"
    e.send(u.take_data("WETH", 1, 180 * E18, 1), e.bot, ok=False)
    assert e.bal(e.weth, e.me) == 0


def test_step_finds_the_best_size_once_and_records_rivals(monkeypatch):
    """開いた競売 1 件：残る額がいちばん多い量を選び、続いている間は 1 回だけ数え、依頼は 15 ブロックごと。"""
    w = lambda *a: "0x" + "".join("%064x" % x for x in a)  # noqa: E731
    s = {"head": 1000, "left": 5 * E18, "logs": []}
    gain = {100: 3, 150: 4, 200: 5, 300: 2}                            # 300 から減る

    def rpc(method, params, timeout=20):
        if method == "eth_blockNumber":
            return hex(s["head"])
        if method == "eth_gasPrice":
            return hex(10 ** 6)
        if method == "eth_getLogs":
            return s["logs"]
        if method == "eth_estimateGas":
            return hex(400_000)
        to, data = params[0]["to"], bytes.fromhex(params[0]["data"][2:])
        if to == u.MULTICALL3:
            out = []
            for a, _f, d in decode(["(address,bool,bytes)[]"], data[4:])[0]:
                if d[:4] == u.S_COUNT:
                    v = 48 if a == u.MARKETS["WETH"][0] else 27
                elif d[:4] == u.S_ANSWER:
                    v = 1400 * 10 ** 8
                else:
                    v = s["left"] if a == u.MARKETS["WETH"][0] and int.from_bytes(d[4:], "big") == 48 else 0
                out.append((True, v.to_bytes(32, "big")))
            return "0x" + encode(["(bool,bytes)[]"], [out]).hex()
        bid = decode(["(address,address,address,address,uint256)", "uint256", "uint256"], data[4:])[1] // E18
        return w(gain[bid] * 10 ** 15)
    monkeypatch.setattr(u, "rpc", rpc)
    st = {}
    r = u.step(st)
    assert (r["opportunities"], r["positive"], r["errors"]) == (1, 1, 0) and r["open"]["WETH:48"]["bid"] == 200
    assert r["est_net_usd"] == pytest.approx(7.0, abs=0.01) and r["auctions"] == {"WETH": 48, "WSTETH": 27}
    _lot, bid, mp = decode(["(address,address,address,address,uint256)", "uint256", "uint256"], bytes.fromhex(r["intents"][0]["data"][10:]))
    assert (bid, mp) == (200 * E18, 25 * 10 ** 14)
    s["head"] = 1010
    r = u.step(st)
    assert r["positive"] == 0 and "intents" not in r                   # 続いている同じ機会は数えない・出し直さない
    s["head"], s["logs"] = 1016, [{"address": u.MARKETS["WETH"][0], "blockNumber": hex(1013), "transactionHash": "0xaa", "topics": [u.T_BUY, w(48)], "data": w(1, 2, 100 * E18, E18 // 10)}]
    r = u.step(st)
    assert r.get("error_detail") is None, r
    assert r["race_cum"] == {"won_race": 1} and r["last_takes"][0]["hai"] == 100 and r["positive"] == 1 and len(r["intents"]) == 1
    s["head"], s["logs"], s["left"] = 1030, [], 0
    r = u.step(st)
    assert r["fail_kind"] == {"no_opportunity": 1} and r["last_closed"][0]["lot"] == "WETH:48" and r["open"] == {}
