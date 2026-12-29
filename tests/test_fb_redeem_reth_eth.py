"""bots/fb_redeem_reth_eth のテスト。前半はネットワークなし。後半は anvil の偽の Morpho・rETH・minipool・プールで、本番用の契約を本当に動かす。"""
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

UNIT = "fb_redeem_reth_eth"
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
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: ethereum", "0x90f5f95e824577a41608cbc83ccf48b7fd4eddd703401385f9021c5e31a0ba0f"):
        assert key in man
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["chains"] == ["ethereum"] and cfg["contract"] == "RethBurn"
    assert [a.lower() for a in cfg["args_ethereum"]] == [u.MORPHO, u.WETH, u.RETH]
    assert ai_live.static_check(SOL, cfg["entry"]) == [] and ai_live.selector_of(SOL, cfg["entry"]) == "0x" + u.S_TAKE.hex()
    assert u.WETH in ai_live.CASH["ethereum"] and ai_live.PRIVATE[UNIT] == "ethereum"
    all_ = [p for _, ps in u.WINDOWS for p in ps]
    assert len(all_) == len(set(all_)) == 81 and [s for s, _ in u.WINDOWS] == sorted(s for s, _ in u.WINDOWS)
    assert dict((s, len(p)) for s, p in u.WINDOWS)[1795754495 + 7_776_000] == 69


@need_evm
def test_embedded_runtime_is_the_source(u):
    assert u.RUNTIME == "0x" + build(UNITDIR / "live" / "Contract.sol")["RethBurn"]["bin-runtime"]


# ---------- 偽の中継 ----------

USD = 1500.0
OPEN = 1795754495 + 7_776_000


def node(u, monkeypatch, t, coll=0, price=1.17, gwei=0.1, held=lambda b: 24 * E18, taken=lambda b: False, sim=None):
    """t：先頭のブロックの時刻。分配した ETH を price で買い、1.178 で戻す。taken(ブロック) なら残っていない。"""
    st = {"head": 26_700_000, "t": t, "sims": [], "quotes": 0, "now": float(t)}
    monkeypatch.setattr(u.time, "time", lambda: st["now"])

    def sleep(x):
        st["now"] += x
        if st["now"] - st["t"] >= 12:
            st["t"], st["head"] = st["t"] + 12, st["head"] + 1
    monkeypatch.setattr(u.time, "sleep", sleep)

    def one(to, d, b):
        if d == u.sel("getTotalCollateral()"):
            return coll
        if d == u.sel("getExchangeRate()"):
            return 1178 * 10 ** 15
        if d[:4] == u.sel("getEthBalance(address)"):
            return 0 if taken(b) else held(b)
        assert d == u.sel("slot0()")
        return int((1e12 / USD) ** 0.5 * 2 ** 96) if to == u.UW5 else int(price ** 0.5 * 2 ** 96)

    def rpc(method, params, timeout=20):
        if method == "eth_getBlockByNumber":
            n = st["head"] if params[0] == "latest" else int(params[0], 16)
            return {"number": hex(n), "timestamp": hex(st["t"] - 12 * (st["head"] - n)), "baseFeePerGas": hex(int(gwei * 1e9))}
        assert method == "eth_call"
        if len(params) == 2:
            st["quotes"] += 1
            _, calls = decode(["bool", "(address,bytes)[]"], bytes.fromhex(params[0]["data"][10:]))
            return "0x" + encode(["(bool,bytes)[]"], [[(True, one(to, d, int(params[1], 16)).to_bytes(32, "big")) for to, d in calls]]).hex()
        legs, pools, borrow, mp, bid = decode(u.TAKE_TYPES, bytes.fromhex(params[0]["data"][10:]))
        st["sims"].append((len(pools), params[3] if len(params) > 3 else None))
        if sim:
            return sim(params)
        eth = min(coll + 24 * E18 * len(pools), 380 * E18)
        assert borrow >= coll + 24 * E18 * len(pools)
        return "0x" + int(eth * (1 - price / 1.178)).to_bytes(32, "big").hex()
    monkeypatch.setattr(u, "rpc", rpc)
    return st


def quiet(u, t):
    return {"survey": {"t": t}}


def test_a_quiet_block_costs_one_read_and_no_simulation(u, monkeypatch):
    t = OPEN - 1_000_000
    st = node(u, monkeypatch, t)
    r = u.step(quiet(u, t))
    assert st["quotes"] == 1 and not st["sims"] and r["errors"] == 0 and r["fail_kind"] == {"no_opportunity": 1} and "intents" not in r
    assert r["next_open"].startswith("2027-02-24 04:10") and r["latest"]["edge_pct"] == pytest.approx((1.178 * 0.9999 / 1.17 - 1) * 100, abs=1e-3)


def test_open_window_makes_one_intent_with_a_floor_above_gas(u, monkeypatch):
    t = OPEN + 30
    st = node(u, monkeypatch, t)
    state = quiet(u, t)
    r = u.step(state)
    # この時刻には、前の日に開いた 3 個の窓（1 個ずつ）も開いている
    assert r["open_pools"] == 72 and [n for n, _ in st["sims"]] == [1, 2, 4, 8, 12, 16, 20, 16] and r["latest"]["n"] == 16      # 12-27：最後の 16 は、依頼と同じ条件での確かめ
    legs, pools, borrow, mp, bid = decode(u.TAKE_TYPES, bytes.fromhex(r["intents"][0]["data"][10:]))
    price = int(0.1e9 * 1.05) + 10 ** 7
    assert mp == (u.GAS_BASE + 16 * u.GAS_POOL) * price * 3 // 2 + 1 and bid == 9_000 and len(pools) == 16
    assert r["opportunities"] == 1 and r["positive"] == 0            # 次のブロックを見るまでは勝ちに数えない
    st["head"] += 2
    st["t"] += 24
    st["now"] += 24
    r = u.step(state)
    assert r["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r["positive"] == 1 and r["est_net_usd"] > 0
    assert "intents" not in r                                         # 60 秒以内は同じ依頼を出し直さない


def test_only_places_cheaper_than_the_fixed_price_are_used(u):
    sq = lambda p: int(p ** 0.5 * 2 ** 96)  # noqa: E731
    s = {"rate": 1178 * 10 ** 15, "sq": [sq(1.1755), sq(1.17), sq(1.1755)]}
    legs = u.legs_for(s)                                              # 0.3% の所は、手数料を足すと定価を越える
    assert [p for p, _ in legs] == [u.VENUES[1][0], u.VENUES[0][0]]
    for p, lim in legs:
        assert (lim / 2 ** 96) ** 2 / (1 - dict(u.VENUES)[p] / 1e6) < 1.178      # 上限まで買っても、手数料込みで定価より安い
    assert u.legs_for({"rate": 1178 * 10 ** 15, "sq": [None, 0, sq(1.2)]}) == []


def test_a_window_taken_in_the_next_block_is_lost(u, monkeypatch):
    t = OPEN + 30
    st = node(u, monkeypatch, t, taken=lambda b: b > 26_700_000)
    state = quiet(u, t)
    assert u.step(state)["intents"]
    st["head"] += 3
    st["t"] += 36
    r = u.step(state)
    assert r["race_cum"]["lost_race"] == 1 and r["est_net_usd"] == 0 and r["open_pools"] == 0 and "intents" not in r


def test_it_waits_for_the_opening_inside_the_step(u, monkeypatch):
    first = u.WINDOWS[0][0]
    st = node(u, monkeypatch, first - 11)
    r = u.step(quiet(u, first))
    assert st["t"] > first and r["open_pools"] == 1 and r["intents"]
    st = node(u, monkeypatch, first - 40)
    r = u.step(quiet(u, first))
    assert st["now"] == first - 40 and r["open_pools"] == 0          # 遠い時は待たない


def test_leftover_collateral_outside_a_window_is_used(u, monkeypatch):
    t = OPEN - 1_000_000
    st = node(u, monkeypatch, t, coll=30 * E18)
    r = u.step(quiet(u, t))
    assert st["sims"] == [(0, None)] * 2 and r["open_pools"] == 0 and len(r["intents"]) == 1
    node(u, monkeypatch, t, coll=30 * E18, price=1.1785)            # 市場が定価より高ければ試さない
    r = u.step(quiet(u, t))
    assert "intents" not in r and r["opportunities"] == 0 and r["errors"] == 0


def test_rehearsal_moves_only_the_clock_and_never_counts(u, monkeypatch):
    t = OPEN - 1_000_000
    st = node(u, monkeypatch, t)
    r = u.step({})
    s = r["survey"]
    assert s["pools_ready"] == 81 and s["rehearsal"]["opens"] == OPEN and s["rehearsal"]["n"] == 16 and s["rehearsal"]["gross_eth"] > 0
    assert all(at == {"time": hex(OPEN + 60)} for _, at in st["sims"])
    assert r["opportunities"] == r["positive"] == r["est_net_usd"] == 0 and "intents" not in r


def test_an_empty_answer_is_an_error_not_zero(u, monkeypatch):
    t = OPEN + 30
    node(u, monkeypatch, t, sim=lambda p: "0x")
    r = u.step(quiet(u, t))
    assert r["errors"] >= 3 and "intents" not in r and r["positive"] == 0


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
        h = chain("eth_sendTransaction", [{"from": frm, "to": to, "data": data, "gas": hex(6_000_000)}])
        for _ in range(200):
            r = chain("eth_getTransactionReceipt", [h])
            if r:
                return r
            time.sleep(0.05)
        raise TimeoutError(h)

    def deploy(name, types=(), args=()):
        return send(None, "0x" + arts[name]["bin"] + encode(list(types), list(args)).hex())["contractAddress"].lower()

    def data(sig, types=(), args=()):
        return "0x" + (m.sel(sig) + encode(list(types), list(args))).hex()

    def num(to, a):
        return int(chain("eth_call", [{"to": to, "data": data("balanceOf(address)", ["address"], [a])}, "latest"]), 16)

    def eth(a, block="latest"):
        return int(chain("eth_getBalance", [a, block]), 16)
    weth, reth, morpho = deploy("Weth"), deploy("Reth"), deploy("Morpho")
    up = weth > reth                                                  # rETH が 0 番なら、買うと値段の数は上がる
    sq = 2 ** 96

    def pool(price, depth):
        p = deploy("Pool", ["address"] * 2 + ["uint256"] * 3, [weth, reth, int(price * 1000) * 10 ** 15, depth, sq])
        send(reth, data("mint(address,uint256)", ["address", "uint256"], [p, depth]))
        return p

    def mini(eth_amount, is_open=True):
        p = deploy("Minipool", ["address"], [reth])
        chain("anvil_setBalance", [p, hex(eth_amount)])
        send(p, data("setOpen(bool)", ["bool"], [is_open]))
        return p
    send(weth, data("mint(address,uint256)", ["address", "uint256"], [morpho, 10 ** 24]))
    chain("anvil_setBalance", [weth, hex(10 ** 24)])
    miner = "0x" + "c0" * 20
    chain("anvil_setCoinbase", [miner])
    chain("anvil_setBalance", [miner, "0x0"])
    bot = deploy("RethBurn", ["address"] * 4, [owner, morpho, weth, reth])
    ok_lim, bad_lim = (sq + 10, sq - 10) if up else (sq - 10, sq + 10)
    last = {}

    def take(legs, pools, borrow, mp=1, bid=0, frm=owner):
        d = "0x" + (m.S_TAKE + encode(m.TAKE_TYPES, [legs, pools, borrow, mp, bid])).hex()
        try:
            r = int(chain("eth_call", [{"from": frm, "to": bot, "data": d}, "latest"]), 16)
        except RuntimeError as e:
            r = json.loads(str(e)).get("data", "")[:10]
        rec = send(bot, d, frm)
        last.clear()
        last.update(rec)
        return r, rec["status"]

    def tipped():
        n, blk = int(last["blockNumber"], 16), chain("eth_getBlockByNumber", [last["blockNumber"], False])
        tip = int(last["gasUsed"], 16) * (int(last["effectiveGasPrice"], 16) - int(blk["baseFeePerGas"], 16))
        return eth(miner, hex(n)) - eth(miner, hex(n - 1)) - tip

    def left():
        return [num(weth, bot), num(reth, bot), eth(bot)]
    return {"m": m, "weth": weth, "reth": reth, "morpho": morpho, "bot": bot, "owner": owner, "other": other, "pool": pool, "mini": mini, "take": take, "tipped": tipped,
            "left": left, "num": num, "eth": eth, "send": send, "data": data, "ok": ok_lim, "bad": bad_lim}


def err(w, sig):
    return "0x" + w["m"].sel(sig).hex()


@need_evm
def test_contract_distributes_buys_burns_and_keeps_nothing(world):
    w = world
    p = w["pool"](1.17, 1000 * E18)
    minis = [w["mini"](24 * E18), w["mini"](24 * E18, False), w["mini"](12 * E18)]      # 2 つ目は断られる（ほかの人が先に分配した時と同じ）
    got, ok = w["take"]([(p, w["ok"])], minis, 100 * E18)
    assert ok == "0x1" and got == pytest.approx(36 * E18 * (1 - 1.17 / 1.2), rel=1e-9)
    assert w["num"](w["weth"], w["owner"]) == got and w["left"]() == [0, 0, 0] and w["tipped"]() == 0
    assert w["eth"](minis[0]) == 0 and w["eth"](minis[1]) == 24 * E18 and w["num"](w["weth"], w["morpho"]) == 10 ** 24


@need_evm
def test_contract_uses_the_second_place_and_skips_one_above_the_limit(world):
    w = world
    a, dear, b = w["pool"](1.16, 10 * E18), w["pool"](1.3, 1000 * E18), w["pool"](1.18, 1000 * E18)
    got, ok = w["take"]([(a, w["ok"]), (dear, w["bad"]), (b, w["ok"])], [w["mini"](24 * E18)], 25 * E18)
    assert ok == "0x1" and got == pytest.approx(10 * 0.04 * E18 + 10 * 0.02 * E18, rel=1e-9) and w["left"]() == [0, 0, 0]


@need_evm
def test_contract_pays_the_builder_only_out_of_profit(world):
    w = world
    p = w["pool"](1.17, 1000 * E18)
    floor = E18 // 100
    got, ok = w["take"]([(p, w["ok"])], [w["mini"](24 * E18)], 25 * E18, floor, 9_000)
    paid = w["tipped"]()
    gross = got + paid
    assert ok == "0x1" and gross == pytest.approx(24 * E18 * (1 - 1.17 / 1.2), rel=1e-9) and got == w["m"].kept_after_bid(gross, floor) and paid > 0
    m2 = w["mini"](24 * E18)
    assert w["take"]([(p, w["ok"])], [m2], 25 * E18, E18, 9_000) == (err(w, "NotEnoughProfit(uint256,uint256)"), "0x0")
    assert w["tipped"]() == 0 and w["eth"](m2) == 24 * E18            # 取り消しなら分配も払いも無かったことになる


@need_evm
def test_contract_reverts_when_it_should(world):
    w = world
    p, dear = w["pool"](1.17, 1000 * E18), w["pool"](1.25, 1000 * E18)
    m, shut = w["mini"](24 * E18), w["mini"](24 * E18, False)
    leg = [(p, w["ok"])]
    assert w["take"](leg, [m], 25 * E18, frm=w["other"]) == (err(w, "NotOwner()"), "0x0")
    assert w["take"](leg, [shut], 25 * E18) == (err(w, "NoCollateral()"), "0x0")      # 窓が開いていない
    assert w["take"]([(p, w["bad"])], [m], 25 * E18) == (err(w, "NoCollateral()"), "0x0")
    assert w["take"]([(dear, w["ok"])], [m], 26 * E18) == (err(w, "SwapShort(uint256,uint256)"), "0x0")
    assert w["take"](leg, [m], 25 * E18, 1, 9_991) == (err(w, "BadBid()"), "0x0")
    for bad in (([], [m], E18), (leg * 5, [m], E18), (leg, [m] * 41, E18), (leg, [m], 0)):
        assert w["take"](*bad) == (err(w, "BadRoute()"), "0x0")
    w["send"](w["reth"], w["data"]("setKeep(uint256)", ["uint256"], [1]))
    assert w["take"](leg, [m], 25 * E18) == (err(w, "NotAllSold(uint256)"), "0x0")    # rETH を 1 wei も残さない
    assert w["num"](w["weth"], w["owner"]) == 0 and w["left"]() == [0, 0, 0]


@need_evm
def test_callbacks_and_rescue_are_guarded(world):
    w = world
    d = encode(["(address,uint160)[]", "address[]", "uint256", "uint256"], [[], [], 0, 0])
    assert w["send"](w["bot"], w["data"]("onMorphoFlashLoan(uint256,bytes)", ["uint256", "bytes"], [1, d]))["status"] == "0x0"
    assert w["send"](w["morpho"], w["data"]("poke(address,bytes)", ["address", "bytes"], [w["bot"], d]))["status"] == "0x0"
    assert w["send"](w["bot"], w["data"]("uniswapV3SwapCallback(int256,int256,bytes)", ["int256", "int256", "bytes"], [1, 1, b""]))["status"] == "0x0"
    w["send"](w["weth"], w["data"]("mint(address,uint256)", ["address", "uint256"], [w["bot"], 7]))
    r = w["data"]("rescue(address)", ["address"], [w["weth"]])
    assert w["send"](w["bot"], r, w["other"])["status"] == "0x0" and w["send"](w["bot"], r)["status"] == "0x1" and w["num"](w["weth"], w["owner"]) == 7
