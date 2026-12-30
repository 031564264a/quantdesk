"""契約 FlashLiquidatorGas（DODO の版に「勝った利益の一部で owner のガスを足す」を加えたもの、Polygon だけ）を anvil で確かめる。
notes/2026-12-30-0800-polygon-crash-day.md"""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from eth_abi import encode

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_liq_flash_l2 import BOTDIR, _deploy, _receipt, _rpc, _tx, bot, evm, need_evm  # noqa: E402,F401

E18, E6 = 10 ** 18, 10 ** 6
USER, WPOL = "0x000000000000000000000000000000000000bEEF", "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270"
T_ADDED = "0x" + bot.kec(b"GasAdded(uint256)").hex()
MOCKS = """// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
contract Tok {
    mapping(address => uint256) public balanceOf; mapping(address => mapping(address => uint256)) public allowance; uint8 public decimals;
    constructor(uint8 d) { decimals = d; }
    function mint(address to, uint256 a) external { balanceOf[to] += a; }
    function transfer(address to, uint256 a) external returns (bool) { balanceOf[msg.sender] -= a; balanceOf[to] += a; return true; }
    function transferFrom(address f, address to, uint256 a) external returns (bool) { allowance[f][msg.sender] -= a; balanceOf[f] -= a; balanceOf[to] += a; return true; }
    function approve(address s, uint256 a) external returns (bool) { require(a == 0 || allowance[msg.sender][s] == 0, "usdt"); allowance[msg.sender][s] = a; return true; }
    function setDecimals(uint8 d) external { decimals = d; }
}
contract Wrapped is Tok(18) {
    function withdraw(uint256 a) external { balanceOf[msg.sender] -= a; payable(msg.sender).transfer(a); }
}
interface R { function executeOperation(address, uint256, uint256, address, bytes calldata) external returns (bool); }
contract Pool {
    mapping(address => uint256) public price;      // 8 桁の USD
    function setPrice(address a, uint256 p) external { price[a] = p; }
    function ADDRESSES_PROVIDER() external view returns (address) { return address(this); }
    function getPriceOracle() external view returns (address) { return address(this); }
    function getAssetPrice(address a) external view returns (uint256) { return price[a]; }
    function flashLoanSimple(address to, address asset, uint256 n, bytes calldata p, uint16) external {
        Tok(asset).transfer(to, n);
        require(R(to).executeOperation(asset, n, n * 5 / 10000, msg.sender, p), "op");
        Tok(asset).transferFrom(to, address(this), n + n * 5 / 10000);
    }
    function liquidationCall(address c, address d, address, uint256 n, bool) external {      // 上乗せ 5%
        Tok(d).transferFrom(msg.sender, address(this), n);
        Tok(c).transfer(msg.sender, n * price[d] * 10 ** Tok(c).decimals() / price[c] / 10 ** Tok(d).decimals() * 105 / 100);
    }
}
contract Router {
    Pool pool; uint256 public over = 100; uint24 public lastFee;      // over：WPOL を買うときの値段（値段の元の何 %）
    constructor(Pool p) { pool = p; }
    function set(uint256 o) external { over = o; }
    struct EP { bytes path; address recipient; uint256 amountIn; uint256 amountOutMinimum; }
    function worth(address a, uint256 n, address b) internal view returns (uint256) { return n * pool.price(a) * 10 ** Tok(b).decimals() / pool.price(b) / 10 ** Tok(a).decimals(); }
    function exactInput(EP calldata p) external returns (uint256 out) {
        address a = address(bytes20(p.path[:20])); address b = address(bytes20(p.path[p.path.length - 20:]));
        Tok(a).transferFrom(msg.sender, address(this), p.amountIn); out = worth(a, p.amountIn, b); Tok(b).transfer(p.recipient, out);
    }
    struct EO { address tokenIn; address tokenOut; uint24 fee; address recipient; uint256 amountOut; uint256 amountInMaximum; uint160 lim; }
    function exactOutputSingle(EO calldata p) external returns (uint256 n) {
        n = p.amountOut * 5400000 * 10 ** Tok(p.tokenIn).decimals() / 1e26 * over / 100; require(n <= p.amountInMaximum, "Too much requested"); lastFee = p.fee;
        Tok(p.tokenIn).transferFrom(msg.sender, address(this), n); Tok(p.tokenOut).transfer(p.recipient, p.amountOut);
    }
}"""


@pytest.fixture(scope="module")
def g(evm, tmp_path_factory):  # noqa: F811
    f = tmp_path_factory.mktemp("g") / "G.sol"
    f.write_text(MOCKS, encoding="utf-8")
    out = json.loads(subprocess.run([shutil.which("solc"), "--optimize", "--combined-json", "bin,bin-runtime", str(f)], capture_output=True, text=True, check=True).stdout)["contracts"]
    art = {k.split(":")[-1]: v for k, v in out.items()}
    admin = _rpc(evm, "eth_accounts", [])[1]

    def mk(name, types=(), args=()):
        h = _rpc(evm, "eth_sendTransaction", [{"from": admin, "data": "0x" + art[name]["bin"] + encode(list(types), list(args)).hex(), "gas": hex(4_000_000)}])
        return _receipt(evm, h)["contractAddress"]
    _rpc(evm, "anvil_setCode", [WPOL, "0x" + art["Wrapped"]["bin-runtime"]])
    _rpc(evm, "anvil_setBalance", [WPOL, hex(10 ** 24)])
    _tx(evm, admin, WPOL, "setDecimals(uint8)", ["uint8"], [18])
    usd, coll, pool = mk("Tok", ["uint8"], [6]), mk("Tok", ["uint8"], [18]), mk("Pool")
    router = mk("Router", ["address"], [pool])
    for t, p in ((usd, 10 ** 8), (coll, 1500 * 10 ** 8), (WPOL, 5_400_000)):
        _tx(evm, admin, pool, "setPrice(address,uint256)", ["address", "uint256"], [t, p])
        for to in (pool, router):
            _tx(evm, admin, t, "mint(address,uint256)", ["address", "uint256"], [to, 10 ** 27])
    c = {n: _deploy(evm, admin, n, ["address"] * 3, [admin, pool, router], file=n + ".sol") for n in ("FlashLiquidatorGas", "FlashLiquidatorDodo")}
    return {"url": evm, "admin": admin, "usd": usd, "coll": coll, "pool": pool, "router": router, **c}


def bal(g, t, a):
    return int(_rpc(g["url"], "eth_call", [{"to": t, "data": "0x" + (bot.S_BAL + encode(["address"], [a])).hex()}, "latest"]), 16)


def pol(g, a):
    return int(_rpc(g["url"], "eth_getBalance", [a, "latest"]), 16)


def send(g, usd=1000, have=7.7, to="FlashLiquidatorGas", debt=None, dec=6, gas=2_000_000, least=0):
    """残高 have POL の owner から清算を 1 本送る。→ (受領書, 増えた debt, 増えた POL〔ガス代を除く〕, 足した量)"""
    debt = debt or g["usd"]
    _rpc(g["url"], "anvil_setBalance", [g["admin"], hex(int(have * E18))])
    d0, p0 = bal(g, debt, g["admin"]), pol(g, g["admin"])
    path = bytes.fromhex(g["coll"][2:]) + (500).to_bytes(3, "big") + bytes.fromhex(debt[2:])
    r = _receipt(g["url"], _rpc(g["url"], "eth_sendTransaction", [{"from": g["admin"], "to": g[to], "gas": hex(gas), "maxFeePerGas": hex(2 * 10 ** 9), "maxPriorityFeePerGas": hex(10 ** 9),
                                                                   "data": "0x" + bot.liq_data(g["coll"], debt, USER, int(usd * 10 ** dec), path, least).hex()}]))
    added = [int(x["data"], 16) for x in r["logs"] if x["topics"][0] == T_ADDED]
    left = [bal(g, t, g[to]) for t in (debt, g["coll"], WPOL)] + [pol(g, g[to])]
    allow = [int(_rpc(g["url"], "eth_call", [{"to": t, "data": "0x" + (bot.sel("allowance(address,address)") + encode(["address"] * 2, [g[to], g["router"]])).hex()}, "latest"]), 16) for t in (debt, g["coll"])]
    assert left == [0, 0, 0, 0] and allow == [0, 0]      # 契約に何も残さない・承認も残さない
    return r, bal(g, debt, g["admin"]) - d0, pol(g, g["admin"]) - p0 + int(r["gasUsed"], 16) * int(r["effectiveGasPrice"], 16), added


def old(g, **kw):
    """同じ清算を、前の契約（足さない版）で送ったときの利益。"""
    r, got, _, _ = send(g, to="FlashLiquidatorDodo", **kw)
    assert r["status"] == "0x1" and got > 0
    return got


@need_evm
def test_a_win_refills_the_gas(g):
    r, usd, got, added = send(g)
    assert r["status"] == "0x1" and got == 25 * E18 and added == [25 * E18]
    assert 49 * E6 < old(g) < 50 * E6 and usd == old(g) - 25 * 54_000      # 利益 49.5 ドルのうち 25 POL ＝ 1.35 ドル。残りは全部 owner に
    assert int(_rpc(g["url"], "eth_call", [{"to": g["router"], "data": "0x" + bot.sel("lastFee()").hex()}, "latest"]), 16) == 500


@need_evm
def test_enough_gas_is_left_alone(g):
    """残高が 50 POL 以上なら、前の契約とまったく同じ。"""
    r, usd, got, added = send(g, have=60)
    assert r["status"] == "0x1" and (usd, got, added) == (old(g, have=60), 0, [])


@need_evm
@pytest.mark.parametrize("why", ["dear", "small", "little_gas", "no_oracle", "no_wpol"])
def test_a_failed_refill_never_costs_the_win(g, why):
    url, adm = g["url"], g["admin"]
    kw = {"small": {"usd": 50}, "little_gas": {"gas": 500_000}}.get(why, {})
    want = old(g, **kw)
    _rpc(url, "anvil_setBalance", [adm, hex(1000 * E18)])
    if why == "dear":           # 値段の元より 6% 高い
        _tx(url, adm, g["router"], "set(uint256)", ["uint256"], [106])
    if why == "no_oracle":
        _tx(url, adm, g["pool"], "setPrice(address,uint256)", ["address", "uint256"], [WPOL, 0])
    if why == "no_wpol":        # WPOL を POL に戻せない
        _rpc(url, "anvil_setBalance", [WPOL, "0x0"])
    try:
        r, usd, got, added = send(g, **kw)
    finally:
        _rpc(url, "anvil_setBalance", [adm, hex(1000 * E18)])
        _tx(url, adm, g["router"], "set(uint256)", ["uint256"], [100])
        _tx(url, adm, g["pool"], "setPrice(address,uint256)", ["address", "uint256"], [WPOL, 5_400_000])
        _rpc(url, "anvil_setBalance", [WPOL, hex(10 ** 24)])
    assert r["status"] == "0x1" and (usd, got, added) == (want, 0, [])


@need_evm
def test_slightly_dear_is_still_bought(g):
    want = old(g)
    _rpc(g["url"], "anvil_setBalance", [g["admin"], hex(1000 * E18)])
    _tx(g["url"], g["admin"], g["router"], "set(uint256)", ["uint256"], [105])
    try:
        _, usd, got, _ = send(g)
    finally:
        _rpc(g["url"], "anvil_setBalance", [g["admin"], hex(1000 * E18)])
        _tx(g["url"], g["admin"], g["router"], "set(uint256)", ["uint256"], [100])
    assert got == 25 * E18 and usd == want - 25 * 54_000 * 105 // 100


@need_evm
def test_debt_in_wpol_needs_no_swap(g):
    r, got_w, got, added = send(g, usd=20_000, debt=WPOL, dec=18)
    assert r["status"] == "0x1" and got == 25 * E18 and added and abs(got_w + 25 * E18 - 20_000 * E18 * 495 // 10000) < 10 ** 9
    r, got_w, got, added = send(g, usd=1000, debt=WPOL, dec=18)      # 利益 49.5 WPOL の半分は 25 に届かない：足さない
    assert r["status"] == "0x1" and (got, added) == (0, []) and abs(got_w - 1000 * E18 * 495 // 10000) < 10 ** 9


@need_evm
def test_least_profit_is_checked_before_the_refill(g):
    top = old(g)
    assert send(g, least=top)[2] == 25 * E18
    r, usd, got, added = send(g, least=top + 1)      # 届かなければ全部取り消し（足しもしない）
    assert r["status"] == "0x0" and (usd, got, added) == (0, 0, [])


@need_evm
def test_outsiders_cannot_touch_it(g):
    me, url = g["FlashLiquidatorGas"], g["url"]
    fill = "0x" + (bot.sel("addGas(address,uint256)") + encode(["address", "uint256"], [g["usd"], E18])).hex()
    for who in (g["admin"], USER):
        with pytest.raises(RuntimeError):
            _rpc(url, "eth_call", [{"from": who, "to": me, "data": fill}, "latest"])
    _rpc(url, "anvil_setBalance", [g["admin"], hex(1000 * E18)])
    with pytest.raises(RuntimeError):      # POL を直接送っても受け取らない（取り残されない）
        _rpc(url, "eth_estimateGas", [{"from": g["admin"], "to": me, "value": hex(E18)}])
    data = bot.sel("executeOperation(address,uint256,uint256,address,bytes)") + encode(["address", "uint256", "uint256", "address", "bytes"], [g["usd"], 1, 0, me, b""])
    with pytest.raises(RuntimeError):
        _rpc(url, "eth_call", [{"from": g["pool"], "to": me, "data": "0x" + data.hex()}, "latest"])


@need_evm
def test_artifact_is_the_tested_contract(g):
    art = json.loads((BOTDIR / "FlashLiquidatorGas.json").read_text(encoding="utf-8"))
    assert _rpc(g["url"], "eth_getCode", [g["FlashLiquidatorGas"], "latest"])[2:-106] == art["deployedBytecode"][2:-106]
    src = (BOTDIR / "contracts" / "src" / "FlashLiquidatorGas.sol").read_text(encoding="utf-8")
    assert hashlib.sha256(src.encode()).hexdigest() == art["source_sha256"]


def test_only_the_refill_differs_from_the_reviewed_contract():
    """前の契約（12-23 から本番で使っていた FlashLiquidatorDodo）から、行が消えていない：足しただけ。"""
    a, b = ((BOTDIR / "contracts" / "src" / f"FlashLiquidator{n}.sol").read_text(encoding="utf-8").splitlines() for n in ("Dodo", "Gas"))
    it = iter(b)
    assert [x for x in a if x != "contract FlashLiquidatorDodo {" and not any(x == y for y in it)] == []


@pytest.mark.parametrize("art, fills", [("ART_WIDE", True), ("ART_GAS", True), ("ART_DODO", False), ("ART_SPLIT", False)])
def test_bot_keeps_selling_by_split_before_and_after_the_swap(monkeypatch, art, fills):
    """12-30 の審査で見つけた形：入れ替えた後に「知らない版」と見て、分けて売るのをやめると、取れる額が半分以下になる。入れ替える前の契約でも、分けて売り続ける。"""
    monkeypatch.setattr(bot, "MODE", "send")
    monkeypatch.setattr(bot, "rpc", lambda *a, **k: getattr(bot, art)["deployedBytecode"])
    c = bot.Chain("polygon", dict(bot.CHAINS["polygon"]), {}, {}, None, None)
    c.contract = "0x" + "9" * 40
    assert (c.split, c.dodo, c.fills) == (False, False, False)
    c.check_contract()
    assert (c.split, c.dodo, c.fills) == (True, art != "ART_SPLIT", fills) and c.s["contract_outdated"] == (art != "ART_WIDE") and "contract_check_error" not in c.s


def test_gas_limit_leaves_room_for_the_refill():
    """まとめた試算は足す手前で必ず取り消すので、足すガス（契約が残りを確かめる 406,349）が実際のガスに入っていない。軽い清算ほど枠が足りなくなる。"""
    light, heavy = {"gas_used": 700_000, "gas_max": 3_000_000}, {"gas_used": 2_000_000, "gas_max": 3_000_000}
    assert bot.gas_room(light) == 1_010_000 and bot.gas_room(light, True) == 1_150_000
    assert bot.gas_room(heavy) == bot.gas_room(heavy, True) == 2_700_000
    assert bot.gas_room({"gas_used": 2_800_000, "gas_max": 3_000_000}, True) == 3_000_000
    assert bot.FILL_GAS > 400_000 * 64 // 63 + 40_000 and bot.FILL_BELOW_WEI >= 50 * E18
