"""bots/fb_liq_crvusd_mint_eth の本番用の契約（live/Contract.sol）のテスト。anvil の偽の Morpho・Curve・Controller・預かり証・プールで、契約を本当に動かす。"""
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

UNIT = "fb_liq_crvusd_mint_eth"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))
E18, E6 = 10 ** 18, 10 ** 6
NO = ("0x" + "0" * 40, 0, 0, "0x" + "0" * 40)


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin", Path.home() / ".local" / "bin"):
        for n in (name, name + ".exe"):
            if (d / n).exists():
                return str(d / n)
    return shutil.which(name)


def load():
    s = importlib.util.spec_from_file_location(UNIT + "_unit_live", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")
SOL = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")


def build(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, check=True, encoding="utf-8").stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def test_live_yaml_and_static_gate():
    from live import ai_live
    u = load()
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["chains"] == ["ethereum"] and cfg["contract"] == "CrvusdLiquidator"
    assert [a.lower() for a in cfg["args_ethereum"]] == [u.MORPHO, u.USDC, u.CRVUSD, u.WETH, u.CURVE_USDC, u.UW5]
    assert ai_live.static_check(SOL, cfg["entry"]) == [] and ai_live.selector_of(SOL, cfg["entry"]) == "0x" + u.S_TAKE.hex() == "0x5949207c"
    assert u.USDC in ai_live.CASH["ethereum"]                       # 利益は送る係が換金できると認める通貨だけ
    assert all(r[-1][1] == u.USDC for _, routes in u.LIVE.values() for r in routes) and set(u.LIVE) == set(u.ROUTES)
    assert u.LIVE[u.SFRXETH][0] == (u.CURVE_FRX, 1, 0, u.WETH) and 9_900 <= u.BID_BPS <= 9_999
    assert '"' + UNIT + '"' not in (ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8")   # 作った役は自分で載せない
    for bad in ("private" + "_key", "secret", "mnemonic", "8545/live"):
        assert bad not in SOL.lower()


@need_evm
def test_embedded_runtime_is_the_source():
    assert load().RUNTIME == "0x" + build(UNITDIR / "live" / "Contract.sol")["CrvusdLiquidator"]["bin-runtime"]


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
    user = "0x" + "aa" * 20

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

    def mint(t, a, v=10 ** 30):
        send(t, data("mint(address,uint256)", ["address", "uint256"], [a, v]))
    last = {}
    usdc, crv, weth, coll, inner = deploy("Tok"), deploy("Tok"), deploy("Weth"), deploy("Tok"), deploy("Tok")
    vault = deploy("Vault", ["address", "uint256"], [inner, 11 * E18 // 10])                                         # 預かり証 1 = 中身 1.1
    morpho = deploy("Morpho")
    peg = deploy("Curve", ["address", "address", "uint256", "uint256"], [usdc, crv, 10 ** 30, 10 ** 6])              # 1 USDC = 1 crvUSD
    frx = deploy("Curve", ["address", "address", "uint256", "uint256"], [weth, inner, E18, E18])                     # 中身 1 = 1 WETH
    pool4 = ["address", "address", "uint256", "uint256"]
    p1 = deploy("Pool", pool4, [coll, weth, E18, 10 ** 30])                                                          # 担保 1 = 1 WETH
    p2 = deploy("Pool", pool4, [weth, usdc, 1500 * E6, 10 ** 30])                                                    # 1 WETH = 1,500 USDC
    small = deploy("Pool", pool4, [coll, weth, E18, E18])                                                            # 1 枚しか買わない
    bidp = deploy("Pool", pool4, [usdc, weth, E18 * E18 // (1500 * E6), 10 ** 30])                                   # 1,500 USDC = 1 WETH
    ctl = deploy("Controller", ["address", "address", "bool"], [coll, crv, False])
    ctl_v = deploy("Controller", ["address", "address", "bool"], [vault, crv, False])
    ctl_e = deploy("Controller", ["address", "address", "bool"], [weth, crv, True])                                  # ETH の市場：担保を ETH で渡す
    for a in (weth, ctl_e):
        chain("anvil_setBalance", [a, hex(10 ** 24)])
    miner = "0x" + "c0" * 20
    chain("anvil_setCoinbase", [miner])
    chain("anvil_setBalance", [miner, "0x0"])
    for t, a in ((usdc, morpho), (usdc, peg), (crv, peg), (coll, ctl), (vault, ctl_v), (inner, vault), (weth, frx), (weth, p1), (weth, small), (usdc, p2), (weth, bidp),
                 (crv, ctl), (crv, ctl_v), (crv, ctl_e)):
        mint(t, a)
    bot = deploy("CrvusdLiquidator", ["address"] * 7, [owner, morpho, usdc, crv, weth, peg, bidp])
    sell = [(p1, weth), (p2, usdc)]

    def arm(c=ctl, debt=100_000 * E18, stable=20_000 * E18, amount=60 * E18, open_=True):
        send(c, data("set(address,uint256,uint256,uint256,bool)", ["address", "uint256", "uint256", "uint256", "bool"], [user, debt, stable, amount, open_]))

    def take(mp=0, bid=0, c=ctl, flash=None, un=NO, route=None, frm=owner):
        """先に eth_call で試し、同じ取引を送る。→ (戻り値か、断りの先頭 4 バイト, 受領書の status)"""
        flash = m.flash_for(80_000 * E18, 1003) if flash is None else flash
        d = "0x" + m.take_data(c, user, flash, un, sell if route is None else route, mp, bid).hex()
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

    def clean():
        """契約に何も残っていない（USDC・crvUSD・WETH・担保・預かり証・その中身・ETH）。"""
        return [bal(t, bot) for t in (usdc, crv, weth, coll, vault, inner)] + [eth(bot)] == [0] * 7
    return {"m": m, "usdc": usdc, "crv": crv, "weth": weth, "coll": coll, "inner": inner, "vault": vault, "p1": p1, "p2": p2, "small": small, "peg": peg, "frx": frx,
            "ctl": ctl, "ctl_v": ctl_v, "ctl_e": ctl_e, "bot": bot, "owner": owner, "other": other, "morpho": morpho, "user": user,
            "arm": arm, "take": take, "tipped": tipped, "clean": clean, "eth": eth, "bal": bal, "send": send, "data": data, "mint": mint}


def err(w, sig):
    return "0x" + w["m"].sel(sig).hex()


GROSS = 10_000 * E6          # 担保 60 枚 × 1,500 ＝ 90,000 USDC。払う crvUSD は 借金 100,000 − AMM の中の 20,000 ＝ 80,000


@need_evm
def test_contract_repays_and_sends_all_profit_to_the_owner(world):
    w = world
    w["arm"]()
    assert w["take"]() == (GROSS, "0x1")                                              # 多めに借りた分（240 USDC と 1 USDC）は crvUSD から戻して返す
    assert w["bal"](w["usdc"], w["owner"]) == GROSS and w["clean"]() and w["tipped"]() == 0
    assert w["bal"](w["usdc"], w["morpho"]) == 10 ** 30                               # 借りた分は全部返っている
    assert w["take"]() == ("0x08c379a0", "0x0")                                       # もう閉じている（Not enough rekt）
    w["arm"]()
    assert w["take"](GROSS) == (GROSS, "0x1")                                         # ちょうど下限なら通る
    assert w["bal"](w["usdc"], w["owner"]) == 2 * GROSS and w["clean"]()


@need_evm
def test_contract_pays_the_builder_only_out_of_profit(world):
    w, m = world, world["m"]
    floor = 30 * E6
    w["arm"]()
    got, ok = w["take"](floor, m.BID_BPS)
    bid = (GROSS - floor) * m.BID_BPS // 10_000
    assert ok == "0x1" and got == GROSS - bid == w["bal"](w["usdc"], w["owner"]) and got >= floor
    assert got == m.kept_after_bid(GROSS, floor)                                      # 単位の見込みと契約の実際が 1 粒まで同じ
    assert w["tipped"]() == bid * (E18 * E18 // (1500 * E6)) // E18 > 0 and w["clean"]()
    # 下限に 1 足りなければ全部取り消し：作り手にも払わない・owner の残高も変わらない
    w["arm"]()
    assert w["take"](GROSS + 1, m.BID_BPS) == (err(w, "NotEnoughProfit(uint256,uint256)"), "0x0") and w["tipped"]() == 0
    assert w["bal"](w["usdc"], w["owner"]) == got
    # 利益がちょうど下限なら払いは 0。割合の上限（9,999）を越える依頼は断る
    assert w["take"](GROSS, m.BID_BPS) == (GROSS, "0x1") and w["tipped"]() == 0
    w["arm"]()
    assert w["take"](1, 10_000) == (err(w, "BadBid()"), "0x0") and w["tipped"]() == 0
    assert w["take"](1, 9_999)[1] == "0x1" and w["tipped"]() > 0 and w["clean"]()


@need_evm
def test_vault_collateral_is_unwrapped_and_nothing_is_left(world):
    w = world
    w["arm"](w["ctl_v"], 80_000 * E18, 0, 50 * E18)                                   # 預かり証 50 → 中身 55 → 55 WETH → 82,500 USDC
    un = (w["frx"], 1, 0, w["weth"])
    assert w["take"](c=w["ctl_v"], un=un, route=[(w["p2"], w["usdc"])]) == (2_500 * E6, "0x1")
    assert w["bal"](w["usdc"], w["owner"]) == 2_500 * E6 and w["clean"]()
    # Curve が中身を全部は受け取らない：中身が残るので取り消し
    w["arm"](w["ctl_v"], 80_000 * E18, 0, 50 * E18)
    w["send"](w["frx"], w["data"]("setCap(uint256)", ["uint256"], [54 * E18]))
    assert w["take"](c=w["ctl_v"], un=un, route=[(w["p2"], w["usdc"])]) == (err(w, "NotAllSold(address,uint256)"), "0x0")
    # ほどく段を付け忘れた（預かり証のまま売る道が無い）：取り消し
    assert w["take"](c=w["ctl_v"], route=[(w["p2"], w["usdc"])])[1] == "0x0"
    assert w["bal"](w["usdc"], w["owner"]) == 2_500 * E6 and w["clean"]()


@need_evm
def test_eth_market_and_stablecoin_only_position(world):
    w = world
    w["arm"](w["ctl_e"])                                                              # 担保が ETH で届く → WETH に包み直して売る
    assert w["take"](c=w["ctl_e"], route=[(w["p2"], w["usdc"])]) == (GROSS, "0x1") and w["clean"]()
    w["arm"](w["ctl"], 100 * E18, 150 * E18, 0)                                       # 担保 0・AMM の中の crvUSD が借金より多い：余りの 50 crvUSD が利益
    assert w["take"](flash=E6, route=[]) == (50 * E6, "0x1") and w["clean"]()
    assert w["bal"](w["usdc"], w["owner"]) == GROSS + 50 * E6


@need_evm
def test_contract_reverts_when_it_should(world):
    w = world
    w["arm"](open_=False)
    assert w["take"]() == ("0x08c379a0", "0x0")                                       # まだ割れていない（Not enough rekt）
    w["arm"]()
    assert w["take"](GROSS + 10) == (err(w, "NotEnoughProfit(uint256,uint256)"), "0x0")
    assert w["take"](route=[(w["small"], w["weth"]), (w["p2"], w["usdc"])]) == (err(w, "NotAllSold(address,uint256)"), "0x0")       # 担保を残さない
    assert w["take"](route=[(w["small"], w["weth"])]) == (err(w, "NotAllSold(address,uint256)"), "0x0")
    assert w["take"](route=[(w["p1"], w["weth"])]) == (err(w, "BadRoute()"), "0x0")                                                # USDC で終わらない道
    assert w["take"](route=[]) == (err(w, "BadRoute()"), "0x0")                                                                    # 担保を受け取ったのに売る道が無い
    assert w["take"](route=[(w["p1"], w["weth"])] * 4) == (err(w, "BadRoute()"), "0x0")
    assert w["take"](frm=w["other"]) == (err(w, "NotOwner()"), "0x0")                                                              # owner 以外は呼べない
    assert w["take"](flash=79_999 * E6)[1] == "0x0"                                                                                # 借りる額が足りず払えない
    w["send"](w["peg"], w["data"]("setCap(uint256)", ["uint256"], [10 ** 12]))                                                     # 余った crvUSD を戻しきれない：crvUSD が残るので取り消し
    assert w["take"]() == (err(w, "NotAllSold(address,uint256)"), "0x0")
    w["send"](w["peg"], w["data"]("setCap(uint256)", ["uint256"], [2 ** 256 - 1]))
    w["arm"](amount=50 * E18)                                                                                                      # 担保 75,000 USDC ＜ 払う 80,000：返せない
    assert w["take"]() == (err(w, "SwapShort(uint256,uint256)"), "0x0")
    assert w["bal"](w["usdc"], w["owner"]) == 0 and w["clean"]() and w["bal"](w["usdc"], w["morpho"]) == 10 ** 30
    assert w["bal"](w["coll"], w["ctl"]) == 10 ** 30                                                                               # 取り消した取引は担保も動かしていない


@need_evm
def test_callbacks_and_rescue_are_guarded(world):
    w = world
    d = encode(["address", "address", "(address,int128,int128,address)", "(address,address)[]"], [w["ctl"], w["user"], NO, []])
    assert w["send"](w["bot"], w["data"]("onMorphoFlashLoan(uint256,bytes)", ["uint256", "bytes"], [1, d]))["status"] == "0x0"
    assert w["send"](w["morpho"], w["data"]("poke(address,bytes)", ["address", "bytes"], [w["bot"], d]))["status"] == "0x0"     # 自分が始めていない
    assert w["send"](w["bot"], w["data"]("uniswapV3SwapCallback(int256,int256,bytes)", ["int256", "int256", "bytes"], [1, 0, b""]))["status"] == "0x0"
    w["mint"](w["weth"], w["bot"], 7)
    r = w["data"]("rescue(address)", ["address"], [w["weth"]])
    assert w["send"](w["bot"], r, w["other"])["status"] == "0x0" and w["send"](w["bot"], r)["status"] == "0x1" and w["bal"](w["weth"], w["owner"]) == 7
