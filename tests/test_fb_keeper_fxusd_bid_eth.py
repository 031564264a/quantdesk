"""bots/fb_keeper_fxusd_bid_eth のテスト。前半はネットワークなし。後半は anvil の偽の Morpho・fxUSD・プールで、本番用の契約を本当に動かす。"""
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

UNIT = "fb_keeper_fxusd_bid_eth"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18, E6 = 10 ** 18, 10 ** 6


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin", Path.home() / ".local" / "bin"):
        for n in (name, name + ".exe"):
            if (d / n).exists():
                return str(d / n)
    return shutil.which(name)


def load():
    s = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


@pytest.fixture()
def u():
    return load()


ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")
SOL = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")


def build(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, check=True, encoding="utf-8").stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def test_gate_and_manifest(u):
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    # 並べて試すための concurrent.futures だけは、fb_liq_fluid_arb・fb_auction_comet_multi と同じく使う
    assert check_code(src) == ["使えない import: concurrent.futures"] and u.INTERVAL_SEC == 30 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/ethereum" and "8545/live" not in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: ethereum", "0x2a9287faf6291073793b6b15019e6333a88179328cb5ac59423f18a9dfec7be3"):
        assert key in man
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["chains"] == ["ethereum"]
    assert [a.lower() for a in cfg["args_ethereum"]] == [u.MORPHO, u.BASE, u.USDC, u.WETH, u.UW5]
    assert ai_live.static_check(SOL, cfg["entry"]) == [] and ai_live.selector_of(SOL, cfg["entry"]) == "0x" + u.S_TAKE.hex()
    assert u.USDC in ai_live.CASH["ethereum"]                       # 利益は送る係が換金できると認める通貨だけ
    assert ai_live.PRIVATE[UNIT] == "ethereum"                      # 先に取られてもガス代を払わない口だけに出す
    assert all(r[-1][1] == u.USDC for v in u.VAULTS for r in v[3])


@need_evm
def test_embedded_runtime_is_the_source(u):
    assert u.RUNTIME == "0x" + build(UNITDIR / "live" / "Contract.sol")["FxRebalancer"]["bin-runtime"]


def node(u, monkeypatch, profit, gwei=1.4, logs=(), head=1000):
    """profit(金庫, 払う額, 道) → 残る USDC の整数か、断りの data。"""
    st = {"head": head, "gwei": gwei, "calls": 0, "logs": list(logs)}

    def rpc(method, params, timeout=20):
        if method == "eth_blockNumber":
            return hex(st["head"])
        if method == "eth_gasPrice":
            return hex(int(st["gwei"] * 1e9))
        if method == "eth_estimateGas":
            return hex(1_200_000)
        if method == "eth_getLogs":
            out, st["logs"] = st["logs"], []
            return out
        assert method == "eth_call"
        if len(params) == 2:
            return "0x" + int((1e12 / 1500) ** 0.5 * 2 ** 96).to_bytes(32, "big").hex()
        st["calls"] += 1
        pool, _, amt, route, _, _ = decode(u.TAKE_TYPES, bytes.fromhex(params[0]["data"][10:]))
        v = next(i for i, x in enumerate(u.VAULTS) if x[1] == pool)
        r = profit(v, amt // E6, next(i for i, x in enumerate(u.VAULTS[v][3]) if [list(h) for h in x] == [list(h) for h in route]))
        if isinstance(r, str):
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": r})
        return "0x" + r.to_bytes(32, "big").hex()
    monkeypatch.setattr(u, "rpc", rpc)
    return st


def closed(u):
    return "0x" + u.sel("NothingReceived()").hex()


def test_quiet_run_costs_two_calls(u, monkeypatch):
    st = node(u, monkeypatch, lambda *a: closed(u))
    r = u.step({})
    assert st["calls"] == 2 and r["errors"] == 0 and r["fail_kind"] == {"no_opportunity": 2} and r["open_now"] == [] and "intents" not in r


def test_picks_the_best_size_and_counts_a_window_once(u, monkeypatch):
    st = node(u, monkeypatch, lambda v, amt, r: closed(u) if v else [(amt if amt <= 60_000 else 60_000) // 100 * E6, 100 * E6][r])
    state = {}
    r = u.step(state)
    c = r["candidates"][0]
    assert (c["usdc"], c["pay"], c["route"]) == (600.0, 60_000, 0) and r["positive"] == r["opportunities"] == 1
    gas = 1.2e6 * 1.4e-9 * 1500
    kept = 1.5 * gas + 0.3 * (600 - 1.5 * gas)                      # ガス代の 1.5 倍 ＋ それを越えた分の 3 割
    assert c["kept_usdc"] == pytest.approx(kept, abs=0.05) and c["net_usd"] == pytest.approx(kept - gas, abs=0.05) and r["est_net_usd"] == pytest.approx(kept - gas, abs=0.05)
    *_, mp, bid = decode(u.TAKE_TYPES, bytes.fromhex(r["intents"][0]["data"][10:]))
    assert mp == pytest.approx(1.5 * gas * E6, rel=0.01) and bid == u.BID_BPS == 7_000
    st["head"] += 1
    r = u.step(state)
    assert r["positive"] == r["opportunities"] == 0 and r["sim_positive_now"] == 1 and "intents" not in r      # 同じ窓は 1 回だけ
    st["head"] += 50
    assert u.step(state)["positive"] == 1


def test_gas_can_eat_the_profit(u, monkeypatch):
    node(u, monkeypatch, lambda v, amt, r: closed(u) if v else 20 * E6, gwei=20)
    r = u.step({})
    assert r["positive"] == 0 and r["fail_kind"]["sim_negative"] == 1 and "intents" not in r
    assert u.min_profit_for(100, 90) is None and u.min_profit_for(100, 60) == 91 and u.min_profit_for(1000, 10) == 16
    assert u.kept_after_bid(1000, 100) == 370 and u.kept_after_bid(1000, None) == 1000


def test_open_but_no_profit_and_no_override(u, monkeypatch):
    short = "0x" + u.sel("SwapShort(uint256,uint256)").hex() + "0" * 128
    node(u, monkeypatch, lambda v, amt, r: closed(u) if v else short)
    r = u.step({})
    assert r["open_now"] == ["wstETH"] and r["positive"] == 0 and r["fail_kind"]["sim_negative"] == 1
    old = u.rpc
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: "0x" if m == "eth_call" and len(p) == 3 else old(m, p, timeout))
    r = u.step({})
    assert r["positive"] == 0 and r["errors"] >= 2                 # 上書きを知らない提供元の空の答えを「黒字 0」と読まない


def test_race_is_judged_from_what_was_seen_before(u, monkeypatch):
    def lg(v, blk):
        return {"blockNumber": hex(blk), "transactionIndex": "0x1", "transactionHash": "0xaa", "topics": [u.T_REB, "0x" + u.VAULTS[v][1][2:].rjust(64, "0")],
                "data": "0x" + encode(["uint256"] * 3, [1, 5 * E18, 0]).hex()}
    st = node(u, monkeypatch, lambda v, amt, r: closed(u) if v else 500 * E6, logs=[lg(1, 200)])
    state = {}
    assert u.step(state)["race_cum"] == {"won_race": 0, "lost_race": 0, "unknown": 1}
    st["head"], st["logs"] = 1002, [lg(0, 1002), lg(1, 1002)]
    r = u.step(state)
    assert r["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 1} and r["last_takes"][-1]["debt"] == 5.0


# ---------- 契約（anvil） ----------

@pytest.fixture(scope="module")
def chain():
    if not (ANVIL and SOLC):
        pytest.skip("anvil/solc が無い")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"])

    def rpc(method, params):
        j = requests.post(f"http://127.0.0.1:{port}", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=20).json()
        if "error" in j:
            raise RuntimeError(json.dumps(j["error"]))
        return j["result"]
    try:
        for _ in range(100):
            try:
                rpc("eth_chainId", [])
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.1)
        yield rpc
    finally:
        p.kill()
        p.wait()


@pytest.fixture()
def world(chain):
    m, arts = load(), {**build(UNITDIR / "contracts" / "test" / "Mocks.sol"), **build(UNITDIR / "live" / "Contract.sol")}
    owner, other = chain("eth_accounts", [])[:2]

    def send(to, data, frm=owner):
        h = chain("eth_sendTransaction", [{"from": frm, "to": to, "data": data, "gas": hex(5_000_000)}])
        for _ in range(200):          # 混んでいると、送った直後はまだ受領書が無い
            r = chain("eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.05)
        raise TimeoutError(h)

    def deploy(name, types=(), args=()):
        return send(None, "0x" + arts[name]["bin"] + encode(list(types), list(args)).hex())["contractAddress"].lower()

    def data(sig, types=(), args=()):
        return "0x" + (m.sel(sig) + encode(list(types), list(args))).hex()

    def bal(t, a):
        return int(chain("eth_call", [{"to": t, "data": data("balanceOf(address)", ["address"], [a])}, "latest"]), 16)
    last = {}
    usdc, weth, coll = deploy("Tok"), deploy("Weth"), deploy("Tok")
    chain("anvil_setBalance", [weth, hex(10 ** 24)])
    morpho, base = deploy("Morpho"), deploy("FxBase")
    p1 = deploy("Pool", ["address", "address", "uint256", "uint256"], [coll, weth, E18, 10 ** 30])                 # 担保 1 = 1 WETH
    p2 = deploy("Pool", ["address", "address", "uint256", "uint256"], [weth, usdc, 1500 * E6, 10 ** 30])           # 1 WETH = 1,500 USDC
    small = deploy("Pool", ["address", "address", "uint256", "uint256"], [coll, weth, E18, E18])                    # 1 枚しか買わない
    bidp = deploy("Pool", ["address", "address", "uint256", "uint256"], [usdc, weth, E18 * E18 // (1500 * E6), 10 ** 30])      # 1,500 USDC = 1 WETH
    miner = "0x" + "c0" * 20
    chain("anvil_setCoinbase", [miner])
    chain("anvil_setBalance", [miner, "0x0"])
    for t, a in ((usdc, morpho), (coll, base), (weth, p1), (weth, small), (usdc, p2), (weth, bidp)):
        send(t, data("mint(address,uint256)", ["address", "uint256"], [a, 10 ** 24]))
    bot = deploy("FxRebalancer", ["address"] * 6, [owner, morpho, base, usdc, weth, bidp])

    def open_(need, disc=0.025):
        send(base, data("set(uint256,uint256)", ["uint256", "uint256"], [need, int(E18 * E18 / (1500 * E6) / (1 - disc))]))

    def take(amount, mp=1, route=None, frm=owner, bid=0):
        d = "0x" + (m.S_TAKE + encode(m.TAKE_TYPES, [coll, coll, amount, route or [(p1, weth), (p2, usdc)], mp, bid])).hex()
        try:
            r = int(chain("eth_call", [{"from": frm, "to": bot, "data": d}, "latest"]), 16)
        except RuntimeError as e:
            r = json.loads(str(e)).get("data", "")[:10]
        rec = send(bot, d, frm)
        last.clear()
        last.update(rec)
        return r, rec["status"]

    def eth(a, block="latest"):
        return int(chain("eth_getBalance", [a, block]), 16)

    def tipped():
        """直前の取引で、作り手に「直接」届いた ETH（ガスのチップを除く）。"""
        n, blk = int(last["blockNumber"], 16), chain("eth_getBlockByNumber", [last["blockNumber"], False])
        assert blk["miner"].lower() == miner
        tip = int(last["gasUsed"], 16) * (int(last["effectiveGasPrice"], 16) - int(blk["baseFeePerGas"], 16))
        return eth(miner, hex(n)) - eth(miner, hex(n - 1)) - tip
    return {"m": m, "usdc": usdc, "weth": weth, "coll": coll, "small": small, "p2": p2, "bot": bot, "owner": owner, "other": other, "morpho": morpho,
            "open": open_, "take": take, "tipped": tipped, "eth": eth, "bal": bal, "send": send, "data": data}


def err(w, sig):
    return "0x" + w["m"].sel(sig).hex()


@need_evm
def test_contract_pays_the_owner_and_keeps_nothing(world):
    w = world
    w["open"](30_000 * E6)
    want = 30_000 * E6 / 0.975 - 30_000 * E6
    got, ok = w["take"](210_000 * E6)                               # 多く借りても、使うのは要る分だけ
    assert ok == "0x1" and got == pytest.approx(want, rel=1e-6)
    assert w["bal"](w["usdc"], w["owner"]) == got and [w["bal"](w[t], w["bot"]) for t in ("usdc", "weth", "coll")] == [0, 0, 0]
    assert w["take"](210_000 * E6, got)[1] == "0x1"                  # ちょうど下限なら通る


@need_evm
def test_contract_pays_the_builder_only_out_of_profit(world):
    w = world
    w["open"](30_000 * E6)
    gross, _ = w["take"](210_000 * E6)
    assert w["tipped"]() == 0                                       # 払い 0 の試算と取引は、作り手に直接は払わない
    had, floor = w["bal"](w["usdc"], w["owner"]), 5 * E6
    got, ok = w["take"](210_000 * E6, floor, bid=7_000)
    bid = (gross - floor) * 7_000 // 10_000
    assert ok == "0x1" and got == gross - bid == w["bal"](w["usdc"], w["owner"]) - had
    assert got >= floor and got == w["m"].kept_after_bid(gross, floor)             # 単位の見込みと契約の実際が 1 粒まで同じ
    assert w["tipped"]() == bid * (E18 * E18 // (1500 * E6)) // E18 > 0
    assert [w["bal"](w[t], w["bot"]) for t in ("usdc", "weth", "coll")] == [0, 0, 0] and w["eth"](w["bot"]) == 0
    # 下限に 1 足りなければ、作り手にも払わない
    assert w["take"](210_000 * E6, gross + 1, bid=7_000) == (err(w, "NotEnoughProfit(uint256,uint256)"), "0x0") and w["tipped"]() == 0
    # 利益がちょうど下限なら払いは 0、割合の上限を越える依頼は断る
    assert w["take"](210_000 * E6, gross, bid=7_000) == (gross, "0x1") and w["tipped"]() == 0
    assert w["take"](210_000 * E6, 1, bid=9_901) == (err(w, "BadBid()"), "0x0")


@need_evm
def test_contract_reverts_when_it_should(world):
    w = world
    w["open"](0)
    assert w["take"](3_000 * E6) == (err(w, "NothingReceived()"), "0x0")                       # 開いていない
    w["open"](30_000 * E6)
    got = int(30_000 * E6 / 0.975 - 30_000 * E6)
    assert w["take"](30_000 * E6, got + 10) == (err(w, "NotEnoughProfit(uint256,uint256)"), "0x0")
    assert w["take"](30_000 * E6, 1, [(w["small"], w["weth"]), (w["p2"], w["usdc"])]) == (err(w, "NotAllSold(uint256)"), "0x0")     # 担保を残さない
    assert w["take"](30_000 * E6, 1, [(w["small"], w["weth"])]) == (err(w, "BadRoute()"), "0x0")
    assert w["take"](30_000 * E6, frm=w["other"]) == (err(w, "NotOwner()"), "0x0")
    w["open"](30_000 * E6, -0.01)                                   # 市場より高い：返せない
    assert w["take"](30_000 * E6) == (err(w, "SwapShort(uint256,uint256)"), "0x0")
    assert w["bal"](w["usdc"], w["owner"]) == 0


@need_evm
def test_callbacks_and_rescue_are_guarded(world):
    w = world
    d = encode(["address", "address", "(address,address)[]"], [w["coll"], w["coll"], []])
    assert w["send"](w["bot"], w["data"]("onMorphoFlashLoan(uint256,bytes)", ["uint256", "bytes"], [1, d]))["status"] == "0x0"
    assert w["send"](w["morpho"], w["data"]("poke(address,bytes)", ["address", "bytes"], [w["bot"], d]))["status"] == "0x0"     # 自分が始めていない
    assert w["send"](w["bot"], w["data"]("uniswapV3SwapCallback(int256,int256,bytes)", ["int256", "int256", "bytes"], [1, 0, b""]))["status"] == "0x0"
    w["send"](w["weth"], w["data"]("mint(address,uint256)", ["address", "uint256"], [w["bot"], 7]))
    r = w["data"]("rescue(address)", ["address"], [w["weth"]])
    assert w["send"](w["bot"], r, w["other"])["status"] == "0x0" and w["send"](w["bot"], r)["status"] == "0x1" and w["bal"](w["weth"], w["owner"]) == 7


def test_the_sender_counts_only_what_the_owner_keeps(u, monkeypatch):
    """作り手への直接払いは、送る係の「残るお金」に入らない（試算のログ＝native の移動つき、受領書のログ＝なし、のどちらでも）。"""
    from live import ai_live as a
    bot, miner, pool = ("0x" + x * 20 for x in ("b0", "c0", "d0"))
    monkeypatch.setattr(a, "_token_usd", lambda c, tok, k: 1.0 if k == "usd" else 1500.0)
    monkeypatch.setitem(a._DEC, ("ethereum", u.USDC), 6)
    monkeypatch.setitem(a._DEC, ("ethereum", u.WETH), 18)

    def pad(x):
        return "0x" + x[2:].lower().rjust(64, "0")

    def t(tok, f, d, n):
        return {"address": tok, "topics": [a.T_TRANSFER, pad(f), pad(d)], "data": hex(n)}
    wei = 14 * 10 ** 16
    base = [t(u.USDC, pool, bot, 300 * E6), t(u.USDC, bot, pool, 210 * E6), t(u.WETH, pool, bot, wei),
            {"address": u.WETH, "topics": [a.T_WITHDRAWAL, pad(bot)], "data": hex(wei)}, t(u.USDC, bot, a.OWNER, 90 * E6)]
    native = [t(a.NATIVE_PSEUDO, u.WETH, bot, wei), t(a.NATIVE_PSEUDO, bot, miner, wei)]
    for logs in (base, base + native):
        ok, _, usd = a.cash_delta("ethereum", bot, logs, a.CASH["ethereum"])
        assert ok and usd == pytest.approx(90.0)
