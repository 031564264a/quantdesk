"""bots/fb_redeem_etherfi_eth のテスト。前半はネットワークなし。後半は anvil の偽の Morpho・窓口・stETH・プールで、本番用の契約を本当に動かす。"""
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

UNIT = "fb_redeem_etherfi_eth"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18 = 10 ** 18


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
    assert check_code(src) == [] and u.INTERVAL_SEC == 30 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/ethereum" and "8545/live" not in src
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: ethereum", "0xc73bbaa2ea7d7c0ff520759d9721850db478b22413c2a4ca74f733aaf40cf64b"):
        assert key in man
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["chains"] == ["ethereum"] and cfg["contract"] == "EtherFiRedeem"
    assert [a.lower() for a in cfg["args_ethereum"]] == [u.MORPHO, u.WETH, u.WEETH, u.REDEEMER, u.STETH, u.CURVE_BUY, u.SELL_A, u.SELL_B]
    assert ai_live.static_check(SOL, cfg["entry"]) == [] and ai_live.selector_of(SOL, cfg["entry"]) == "0x" + u.S_TAKE.hex()
    assert u.WETH in ai_live.CASH["ethereum"]                       # 利益は送る係が換金できると認める通貨だけ
    assert ai_live.PRIVATE[UNIT] == "ethereum"                      # 先に取られてもガス代を払わない口だけに出す


@need_evm
def test_embedded_runtime_is_the_source(u):
    assert u.RUNTIME == "0x" + build(UNITDIR / "live" / "Contract.sol")["EtherFiRedeem"]["bin-runtime"]


# ---------- 偽の中継 ----------

RATE, USD = 11 * E18 // 10, 1500.0


def node(u, monkeypatch, disc, gwei=0.1, cap=20_000 * E18, logs=(), head=26_700_000, sim=None):
    """disc(ブロック) → weETH の割引（割合）。買う所は 0 番だけ深く、売りは 1:1。試算は見積もりと同じ計算。"""
    st = {"head": head, "gwei": gwei, "sims": 0, "logs": list(logs), "quotes": 0}

    def buy(amount, b, k):
        slip = amount / E18 / 1e6 * (1 if k == 0 else 50)              # 100 WETH で 0.01%
        return int(amount * E18 // RATE * (1 + disc(b) - slip))

    def one(to, d, b):
        if d == u.sel("getRate()"):
            return RATE
        if to == u.REDEEMER:
            return cap
        if to == u.UW5:
            return int((1e12 / USD) ** 0.5 * 2 ** 96)
        if to == u.QUOTER:
            (_, _, amount, fee, _), = decode(["(address,address,uint256,uint24,uint160)"], d[4:])
            return buy(amount, b, {100: 0, 500: 1}[fee])
        i, _, amount = decode(["int128", "int128", "uint256"], d[4:])
        return buy(amount, b, 2) if to == u.CURVE_BUY else amount

    def rpc(method, params, timeout=20):
        if method == "eth_blockNumber":
            return hex(st["head"])
        if method == "eth_feeHistory":
            n, hi = int(params[0], 16), int(params[1], 16)
            return {"oldestBlock": hex(hi - n + 1), "baseFeePerGas": [hex(int(st["gwei"] * 1e9))] * (n + 1)}
        if method == "eth_estimateGas":
            return hex(900_000)
        if method == "eth_getLogs":
            lo, hi = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
            assert params[0]["address"] == u.REDEEMER and params[0]["topics"] == [u.T_REDEEMED] and hi - lo < u.BACK_SPAN
            return [x for x in st["logs"] if lo <= int(x["blockNumber"], 16) <= hi]
        assert method == "eth_call"
        b = int(params[1], 16)
        if len(params) == 2:
            st["quotes"] += 1
            _, calls = decode(["bool", "(address,bytes)[]"], bytes.fromhex(params[0]["data"][10:]))
            return "0x" + encode(["(bool,bytes)[]"], [[(True, one(to, d, b).to_bytes(32, "big")) for to, d in calls]]).hex()
        st["sims"] += 1
        if sim:
            return sim(params)
        legs, share, mp, bid = decode(u.TAKE_TYPES, bytes.fromhex(params[0]["data"][10:]))
        pools = [x[0] for x in u.BUYS]
        got = sum(buy(a, b, pools.index(p)) for p, a in legs) * RATE // E18 * 999 // 1000 - sum(a for _, a in legs)
        if got < 0:
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + (u.sel("SwapShort(uint256,uint256)") + bytes(64)).hex()})
        return "0x" + got.to_bytes(32, "big").hex()
    monkeypatch.setattr(u, "rpc", rpc)
    return st


def no_back(u):
    u.BACK_SEC = -1


def test_quiet_block_costs_two_quotes_and_no_simulation(u, monkeypatch):
    no_back(u)
    st = node(u, monkeypatch, lambda b: 0)
    r = u.step({})
    assert st["quotes"] == 2 and st["sims"] == 0 and r["errors"] == 0 and r["fail_kind"] == {"no_opportunity": 1} and "intents" not in r
    assert r["latest"]["gross_eth"] == pytest.approx(-0.002, abs=1e-4)      # 2 WETH に窓口の 0.1%


def test_open_window_makes_one_intent_with_a_floor_above_gas(u, monkeypatch):
    no_back(u)
    st = node(u, monkeypatch, lambda b: 0.003)
    state = {}
    r = u.step(state)
    assert r["opportunities"] == 1 and r["positive"] == 0 and len(r["intents"]) == 1      # 次のブロックを見るまでは勝ちに数えない
    legs, share, mp, bid = decode(u.TAKE_TYPES, bytes.fromhex(r["intents"][0]["data"][10:]))
    price = int(0.1e9 * 1.05) + 10 ** 7
    assert mp == 900_000 * price * 3 // 2 + 1 and bid == u.BID_BPS == 7_000 and {p for p, _ in legs} <= {x[0] for x in u.BUYS}
    got, cost = r["latest"]["sim_eth"], 900_000 * price / E18
    assert r["latest"]["kept_usd"] == pytest.approx((got - (got - 1.5 * cost) * 0.7 - cost) * USD, rel=1e-3)
    st["head"] += 1
    r = u.step(state)
    assert r["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r["positive"] == 1 and r["est_net_usd"] > 0
    assert r["opportunities"] == 0 and "intents" not in r           # 同じ窓は 1 回だけ数え、続けて依頼しない
    st["head"] += 1
    assert u.step(state)["positive"] == 0


def test_a_window_that_closes_is_lost_and_one_seen_late_is_unknown(u, monkeypatch):
    no_back(u)
    open_at = {26_700_000}
    st = node(u, monkeypatch, lambda b: 0.003 if b in open_at else 0)
    state = {}
    u.step(state)
    st["head"] += 1
    r = u.step(state)
    assert r["race_cum"] == {"won_race": 0, "lost_race": 1, "unknown": 0} and r["est_net_usd"] == 0 and r["episodes"][-1]["race"] == "lost_race"
    open_at.add(26_700_002)                                          # 2 ブロック進んだ間に開いて閉じた
    st["head"] += 2
    r = u.step(state)
    assert r["race_cum"]["unknown"] == 1 and "intents" not in r and r["positive"] == 0


def test_gas_and_the_desk_limit_can_close_it(u, monkeypatch):
    no_back(u)
    st = node(u, monkeypatch, lambda b: 0.003, gwei=2_000)
    r = u.step({})
    assert st["sims"] == 0 and r["opportunities"] == 0
    node(u, monkeypatch, lambda b: 0.003, cap=0)                      # 窓口に残りが無い
    r = u.step({})
    assert r["opportunities"] == 0 and r["errors"] == 0 and r["latest"]["size"] is None
    assert u.min_profit_for(100, 90) is None and u.min_profit_for(1000, 10) == 16 and u.kept_after_bid(1000, 100) == 370 and u.kept_after_bid(9, None) == 9


def test_an_empty_answer_is_an_error_not_zero(u, monkeypatch):
    no_back(u)
    node(u, monkeypatch, lambda b: 0.003, sim=lambda p: "0x")
    r = u.step({})
    assert r["errors"] >= 3 and r["positive"] == 0 and "intents" not in r


def test_skipped_blocks_are_counted(u, monkeypatch):
    no_back(u)
    st, state = node(u, monkeypatch, lambda b: 0), {}
    u.step(state)
    st["head"] += 10
    r = u.step(state)
    assert r["blocks_read"] == 1 + u.MAX_BLOCKS and r["skipped_blocks"] == 10 - u.MAX_BLOCKS
    assert u.step(state)["same_block"] == 1


def test_look_back_counts_past_windows_outside_the_score(u, monkeypatch):
    lg = lambda b: {"blockNumber": hex(b)}  # noqa: E731
    a = u.BACK_FROM + 100
    node(u, monkeypatch, lambda b: 0.003 if a - 3 <= b < a else 0, logs=[lg(a), lg(a), lg(a + 500)], head=u.BACK_FROM + 3_000)
    r = u.step({})
    k = r["back"]
    assert (k["read"], k["left_blocks"], k["observed_windows"], k["observed_2plus"], k["observed_sendable"]) == (2, 0, 1, 1, 1)
    assert k["top"][0]["blocks"] == 3 and k["top"][0]["block"] == a - 1 and r["positive"] == r["est_net_usd"] == 0 == r["opportunities"]


def test_look_back_merges_the_rest_of_the_same_window(u, monkeypatch):
    a = u.BACK_FROM + 100
    disc = {a - 1: 0.004, a: 0.003, a + 40: 0.003}                    # a で取られた後も少し残り、a+1 で取り切られた。a+40 は別の窓
    node(u, monkeypatch, lambda b: disc.get(b, 0), logs=[{"blockNumber": hex(b)} for b in (a, a + 1, a + 41)], head=u.BACK_FROM + 1_000)
    state = {}
    k = u.step(state)["back"]
    first, second = state["back"]["wins"]
    assert k["read"] == 3 and k["observed_windows"] == 2 and (first["block"], first["blocks"], second["blocks"]) == (a, 2, 1)
    assert first["kept_usd"] > second["kept_usd"] and k["observed_kept_usd"] == pytest.approx(first["kept_usd"] + second["kept_usd"], abs=0.01)


def test_two_places_are_used_when_that_buys_more(u):
    n = len(u.SIZES)
    q = [[0] * n for _ in range(3)]
    q[0][4], q[0][3], q[1][3] = 100, 70, 60
    assert u.buy_plans(q)[4] == (130, [(0, u.SIZES[4] * E18 // 2), (1, u.SIZES[4] * E18 // 2)])
    assert u.buy_plans(q)[3] == (70, [(0, u.SIZES[3] * E18)]) and u.buy_plans(q)[0] is None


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


@pytest.fixture(scope="module")
def arts():
    return {**build(UNITDIR / "contracts" / "test" / "Mocks.sol"), **build(UNITDIR / "live" / "Contract.sol")}


@pytest.fixture()
def world(chain, arts):
    m = load()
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

    def num(to, sig, a):
        return int(chain("eth_call", [{"to": to, "data": data(sig, ["address"], [a])}, "latest"]), 16)

    def eth(a, block="latest"):
        return int(chain("eth_getBalance", [a, block]), 16)
    weth, weeth, steth, morpho = deploy("Weth"), deploy("Tok"), deploy("StEth"), deploy("Morpho")
    red = deploy("Redeemer", ["address"] * 2, [weeth, steth])
    cheap = E18 * E18 // (1090 * 10 ** 15)                           # 1.09 WETH で 1 weETH（窓口は 1.10 × 0.999）
    p4 = ["address", "address", "uint256", "uint256"]
    v3 = deploy("Pool", p4, [weth, weeth, cheap, 10 ** 30])
    small = deploy("Pool", p4, [weth, weeth, cheap, E18])            # 1 WETH しか受け取らない
    cb = deploy("CurveBuy", ["address", "address", "uint256"], [weth, weeth, cheap])
    sa = deploy("CurveSell", ["address", "uint256"], [steth, E18])
    sb = deploy("CurveSell", ["address", "uint256"], [steth, E18])
    miner = "0x" + "c0" * 20
    chain("anvil_setCoinbase", [miner])
    chain("anvil_setBalance", [miner, "0x0"])
    for a in (sa, sb):
        chain("anvil_setBalance", [a, hex(10 ** 24)])
    for t, a in ((weth, morpho), (weeth, v3), (weeth, small), (weeth, cb)):
        send(t, data("mint(address,uint256)", ["address", "uint256"], [a, 10 ** 24]))
    send(steth, data("mintShares(address,uint256)", ["address", "uint256"], [red, 10 ** 24]))
    bot = deploy("EtherFiRedeem", ["address"] * 9, [owner, morpho, weth, weeth, red, steth, cb, sa, sb])
    last = {}

    def take(legs, share=0, mp=1, bid=0, frm=owner):
        d = "0x" + (m.S_TAKE + encode(m.TAKE_TYPES, [legs, share, mp, bid])).hex()
        try:
            r = int(chain("eth_call", [{"from": frm, "to": bot, "data": d}, "latest"]), 16)
        except RuntimeError as e:
            r = json.loads(str(e)).get("data", "")[:10]
        rec = send(bot, d, frm)
        last.clear()
        last.update(rec)
        return r, rec["status"]

    def tipped():
        """直前の取引で、作り手に「直接」届いた ETH（ガスのチップを除く）。"""
        n, blk = int(last["blockNumber"], 16), chain("eth_getBlockByNumber", [last["blockNumber"], False])
        tip = int(last["gasUsed"], 16) * (int(last["effectiveGasPrice"], 16) - int(blk["baseFeePerGas"], 16))
        return eth(miner, hex(n)) - eth(miner, hex(n - 1)) - tip

    def left():
        return [num(weth, "balanceOf(address)", bot), num(weeth, "balanceOf(address)", bot), num(steth, "sharesOf(address)", bot), eth(bot)]
    return {"m": m, "weth": weth, "steth": steth, "red": red, "v3": v3, "small": small, "cb": cb, "sa": sa, "sb": sb, "bot": bot, "owner": owner, "other": other, "morpho": morpho,
            "take": take, "tipped": tipped, "left": left, "num": num, "send": send, "data": data, "last": last}


def err(w, sig):
    return "0x" + w["m"].sel(sig).hex()


def steth_net(w):
    """送る係の閉じ込めの確認と同じ数え方：Transfer のログで、契約に残った stETH の数（1 wei でも残ると送られない）。"""
    pad, n = w["bot"][2:], 0
    for lg in w["last"]["logs"]:
        if lg["address"].lower() == w["steth"] and len(lg["topics"]) == 3:
            v = int(lg["data"], 16)
            n += v * (lg["topics"][2].endswith(pad)) - v * (lg["topics"][1].endswith(pad))
    return n


@need_evm
def test_contract_pays_the_owner_and_keeps_nothing(world):
    w, have = world, 0
    for legs, share in (([(w["v3"], 100 * E18)], 0), ([(w["cb"], 100 * E18)], 10_000), ([(w["v3"], 33 * E18 + 7), (w["cb"], 66 * E18 + 1)], 5_000), ([(w["v3"], 12_345_678_901_234_567)], 3_333)):
        total = sum(a for _, a in legs)
        got, ok = w["take"](legs, share)
        assert ok == "0x1" and got == pytest.approx(total * (1.1 * 0.999 / 1.09 - 1), rel=1e-6)
        have += got
        assert w["num"](w["weth"], "balanceOf(address)", w["owner"]) == have and w["left"]() == [0, 0, 0, 0] and steth_net(w) <= 0 and w["tipped"]() == 0


@need_evm
def test_contract_pays_the_builder_only_out_of_profit(world):
    w, legs = world, [(world["v3"], 100 * E18)]
    gross, _ = w["take"](legs)
    floor = E18 // 100
    got, ok = w["take"](legs, 0, floor, 7_000)
    assert ok == "0x1" and got == gross - (gross - floor) * 7_000 // 10_000 == w["m"].kept_after_bid(gross, floor) > floor      # 単位の見込みと契約の実際が 1 wei まで同じ
    assert w["tipped"]() == gross - got > 0 and w["left"]() == [0, 0, 0, 0]
    assert w["take"](legs, 0, gross + 1, 7_000) == (err(w, "NotEnoughProfit(uint256,uint256)"), "0x0") and w["tipped"]() == 0      # 1 足りなければ作り手にも払わない
    assert w["take"](legs, 0, gross, 7_000) == (gross, "0x1") and w["tipped"]() == 0
    assert w["take"](legs, 0, 1, 9_901) == (err(w, "BadBid()"), "0x0")


@need_evm
def test_contract_reverts_when_it_should(world):
    w, legs = world, [(world["v3"], 100 * E18)]
    assert w["take"](legs, frm=w["other"]) == (err(w, "NotOwner()"), "0x0")
    assert w["take"]([(w["small"], 100 * E18)]) == (err(w, "NotAllSold(uint256)"), "0x0")
    for bad, share in (([], 0), (legs * 4, 0), ([(w["v3"], 0)], 0), (legs, 10_001)):
        assert w["take"](bad, share) == (err(w, "BadRoute()"), "0x0")
    w["send"](w["red"], w["data"]("set(uint256,uint256)", ["uint256", "uint256"], [50 * E18, 0]))
    assert w["take"](legs)[1] == "0x0"                              # 窓口の残りが足りない
    w["send"](w["red"], w["data"]("set(uint256,uint256)", ["uint256", "uint256"], [10 ** 30, 1]))
    assert w["take"](legs) == (err(w, "NotAllSold(uint256)"), "0x0")      # weETH を 1 wei も残さない
    w["send"](w["red"], w["data"]("set(uint256,uint256)", ["uint256", "uint256"], [10 ** 30, 0]))
    w["send"](w["sa"], w["data"]("setRate(uint256)", ["uint256"], [98 * E18 // 100]))
    assert w["take"](legs) == (err(w, "SwapShort(uint256,uint256)"), "0x0")
    assert w["num"](w["weth"], "balanceOf(address)", w["owner"]) == 0 and w["left"]() == [0, 0, 0, 0]


@need_evm
def test_callbacks_and_rescue_are_guarded(world):
    w = world
    d = encode(["(address,uint256)[]", "uint256", "uint256", "uint256"], [[], 0, 0, 0])
    assert w["send"](w["bot"], w["data"]("onMorphoFlashLoan(uint256,bytes)", ["uint256", "bytes"], [1, d]))["status"] == "0x0"
    assert w["send"](w["morpho"], w["data"]("poke(address,bytes)", ["address", "bytes"], [w["bot"], d]))["status"] == "0x0"     # 自分が始めていない
    assert w["send"](w["bot"], w["data"]("uniswapV3SwapCallback(int256,int256,bytes)", ["int256", "int256", "bytes"], [1, 0, b""]))["status"] == "0x0"
    w["send"](w["weth"], w["data"]("mint(address,uint256)", ["address", "uint256"], [w["bot"], 7]))
    r = w["data"]("rescue(address)", ["address"], [w["weth"]])
    assert w["send"](w["bot"], r, w["other"])["status"] == "0x0" and w["send"](w["bot"], r)["status"] == "0x1" and w["num"](w["weth"], "balanceOf(address)", w["owner"]) == 7


def test_the_sender_counts_only_what_the_owner_keeps(u, monkeypatch):
    """作り手への直接払いは、送る係の「残るお金」に入らない。stETH・weETH が 1 wei でも残るログは断られる。"""
    from live import ai_live as a
    bot, miner, pool = ("0x" + x * 20 for x in ("b0", "c0", "d0"))
    monkeypatch.setattr(a, "_token_usd", lambda c, tok, k: 1500.0)
    monkeypatch.setitem(a._DEC, ("ethereum", u.WETH), 18)

    def pad(x):
        return "0x" + x[2:].lower().rjust(64, "0")

    def t(tok, f, d, n):
        return {"address": tok, "topics": [a.T_TRANSFER, pad(f), pad(d)], "data": hex(n)}
    bid, keep = 7 * E18 // 100, 3 * E18 // 100
    wrapped = 100 * E18 + keep
    base = [t(u.WETH, u.MORPHO, bot, 100 * E18), t(u.WETH, bot, pool, 100 * E18), t(u.STETH, u.REDEEMER, bot, 100 * E18), t(u.STETH, bot, u.SELL_A, 100 * E18),
            {"address": u.WETH, "topics": [a.T_DEPOSIT, pad(bot)], "data": hex(wrapped)}, t(u.WETH, bot, u.MORPHO, 100 * E18), t(u.WETH, bot, a.OWNER, keep)]
    native = [t(a.NATIVE_PSEUDO, u.SELL_A, bot, wrapped + bid), t(a.NATIVE_PSEUDO, bot, u.WETH, wrapped), t(a.NATIVE_PSEUDO, bot, miner, bid)]
    for logs in (base, base + native):
        ok, _, usd = a.cash_delta("ethereum", bot, logs, a.CASH["ethereum"])
        assert ok and usd == pytest.approx(45.0)
    assert a.cash_delta("ethereum", bot, base + [t(u.STETH, pool, bot, 1)], a.CASH["ethereum"])[0] is False
