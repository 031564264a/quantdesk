"""契約 FlashLiquidatorWide（ガスを足す版に「手順で売る」形を足したもの、Polygon だけ）を anvil で確かめる。
売り場 5 種類（v3 の形・v2 の形・DODO・Balancer v2・Uniswap v4）の作り物と、払い過ぎを求める・途中で尽きる・別の通貨を渡す売り場。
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
from test_flash_liquidator_gas_1230 import E6, E18, MOCKS, USER, WPOL, bal, bot, pol, send  # noqa: E402
from test_liq_flash_l2 import BOTDIR, _deploy, _receipt, _rpc, _tx, evm, need_evm  # noqa: E402,F401

VAULT, V4 = "0xba12222222228d8ba445958a75a0704d566bf2c8", "0x67366782805870060151383f4bbff9dab53e5cd6"
POOL_ID = bytes.fromhex("03cd191f589d12b0582a99808cf19851e468e6b500010000000000000000000a")
VENUES = MOCKS + """
interface Cb {
    function uniswapV3SwapCallback(int256, int256, bytes calldata) external; function algebraSwapCallback(int256, int256, bytes calldata) external;
    function unlockCallback(bytes calldata) external returns (bytes memory); function addGas(address, uint256) external;
    function liquidate(address, address, address, uint256, bytes calldata, uint256) external returns (uint256);
}
contract Base {
    Pool pool; uint256 public mode;      // mode 0＝ふつう。ほかは、おかしな売り場
    function init(Pool p) external { pool = p; }
    function set(uint256 m) external { mode = m; }
    function worth(address a, uint256 n, address b) internal view returns (uint256) { return n * pool.price(a) * 10 ** Tok(b).decimals() / pool.price(b) / 10 ** Tok(a).decimals(); }
}
contract V3 is Base {      // 手数料 0.05%
    address public token0; address public token1; bool algebra; address public other;
    constructor(Pool p, address a, address b, bool alg, address o) { pool = p; (token0, token1) = a < b ? (a, b) : (b, a); algebra = alg; other = o; }
    function swap(address to, bool zf, int256 amount, uint160 lim, bytes calldata data) external returns (int256 d0, int256 d1) {
        require(amount > 0 && lim == (zf ? 4295128740 : 1461446703485210103287273052203988822378723970341), "limit");
        (address a, address b) = zf ? (token0, token1) : (token1, token0);
        uint256 n = mode == 1 ? uint256(amount) / 2 : uint256(amount);      // 1：途中で尽きて、半分しか売れない
        uint256 out = worth(a, n, b) * 9995 / 10000;
        if (mode == 2) Tok(other).transfer(to, worth(a, n, other)); else Tok(b).transfer(to, out);      // 2：別の通貨を渡す
        uint256 had = Tok(a).balanceOf(address(this));
        uint256 ask = mode == 3 ? n * 3 / 2 : n;      // 3：1.5 倍払わせる
        (d0, d1) = zf ? (int256(ask), -int256(out)) : (-int256(out), int256(ask));
        for (uint256 i = 0; i < (mode == 4 ? 2 : 1); i++) if (algebra) Cb(msg.sender).algebraSwapCallback(d0, d1, data); else Cb(msg.sender).uniswapV3SwapCallback(d0, d1, data);      // 4：2 回払わせる
        if (mode > 4) poke(a, b, n);
        require(Tok(a).balanceOf(address(this)) >= had + n, "IIA");
    }
    function poke(address a, address b, uint256 n) internal {      // 5・6・7：売っている間に、契約のほかの入口を呼ぶ
        if (mode == 5) Cb(msg.sender).addGas(b, n);
        if (mode == 6) Cb(msg.sender).liquidate(a, b, address(this), n, "", 0);
        if (mode == 7) Cb(msg.sender).unlockCallback(abi.encode(a, b, uint256(0), n));
    }
}
contract V2 {
    address public token0; address public token1; uint112 r0; uint112 r1; uint256 fee;
    constructor(address a, address b, uint256 f) { (token0, token1) = a < b ? (a, b) : (b, a); fee = f; }
    function sync() public { r0 = uint112(Tok(token0).balanceOf(address(this))); r1 = uint112(Tok(token1).balanceOf(address(this))); }
    function getReserves() external view returns (uint112, uint112, uint32) { return (r0, r1, 0); }
    function swap(uint256 o0, uint256 o1, address to, bytes calldata data) external {
        require(data.length == 0 && (o0 > 0 || o1 > 0) && o0 < r0 && o1 < r1, "L");
        if (o0 > 0) Tok(token0).transfer(to, o0);
        if (o1 > 0) Tok(token1).transfer(to, o1);
        uint256 b0 = Tok(token0).balanceOf(address(this)); uint256 b1 = Tok(token1).balanceOf(address(this));
        uint256 i0 = b0 > r0 - o0 ? b0 - (r0 - o0) : 0; uint256 i1 = b1 > r1 - o1 ? b1 - (r1 - o1) : 0;
        require((b0 * 1000 - i0 * fee) * (b1 * 1000 - i1 * fee) >= uint256(r0) * r1 * 1e6, "K");
        sync();
    }
}
contract Dodo is Base {
    address public _BASE_TOKEN_; address public _QUOTE_TOKEN_; uint256 b; uint256 q;
    constructor(Pool p, address b_, address q_) { pool = p; _BASE_TOKEN_ = b_; _QUOTE_TOKEN_ = q_; }
    function sync() public { b = Tok(_BASE_TOKEN_).balanceOf(address(this)); q = Tok(_QUOTE_TOKEN_).balanceOf(address(this)); }
    function sellBase(address to) external returns (uint256 o) { o = worth(_BASE_TOKEN_, Tok(_BASE_TOKEN_).balanceOf(address(this)) - b, _QUOTE_TOKEN_); Tok(_QUOTE_TOKEN_).transfer(to, o); sync(); }
    function sellQuote(address to) external returns (uint256 o) { o = worth(_QUOTE_TOKEN_, Tok(_QUOTE_TOKEN_).balanceOf(address(this)) - q, _BASE_TOKEN_); Tok(_BASE_TOKEN_).transfer(to, o); sync(); }
}
contract Vault is Base {      // Balancer v2。手数料 0.25%
    struct SingleSwap { bytes32 poolId; uint8 kind; address assetIn; address assetOut; uint256 amount; bytes userData; }
    struct Funds { address sender; bool fromInternalBalance; address payable recipient; bool toInternalBalance; }
    function swap(SingleSwap calldata s, Funds calldata f, uint256 lim, uint256 deadline) external payable returns (uint256 o) {
        require(s.poolId == 0x03cd191f589d12b0582a99808cf19851e468e6b500010000000000000000000a && s.kind == 0 && lim == 0 && deadline >= block.timestamp, "BAL");
        require(f.sender == msg.sender && f.recipient == msg.sender && !f.fromInternalBalance && !f.toInternalBalance, "funds");
        Tok(s.assetIn).transferFrom(msg.sender, address(this), mode == 1 ? s.amount / 2 : s.amount);
        o = worth(s.assetIn, s.amount, s.assetOut) * 9975 / 10000; Tok(s.assetOut).transfer(msg.sender, o);
    }
}
contract Manager is Base {      // Uniswap v4
    struct Key { address c0; address c1; uint24 fee; int24 spacing; address hooks; }
    struct Params { bool zf; int256 amount; uint160 lim; }
    address locker; mapping(address => int256) due; address cur; uint256 was; address x0; address x1;
    function unlock(bytes calldata data) external returns (bytes memory r) {
        require(locker == address(0), "AlreadyUnlocked"); locker = msg.sender; r = Cb(msg.sender).unlockCallback(data);
        require(due[x0] == 0 && due[x1] == 0, "CurrencyNotSettled"); locker = address(0);
    }
    function swap(Key calldata k, Params calldata p, bytes calldata hook) external returns (int256) {
        require(msg.sender == locker && k.c0 < k.c1 && k.fee == 3000 && k.spacing == 60 && k.hooks == address(0) && hook.length == 0 && p.amount < 0, "key");
        (address a, address b) = p.zf ? (k.c0, k.c1) : (k.c1, k.c0); (x0, x1) = (a, b);
        uint256 n = mode == 1 ? uint256(-p.amount) / 2 : uint256(-p.amount); uint256 o = worth(a, n, b) * 997 / 1000;
        due[a] -= int256(n); due[b] += int256(o);
        (int128 d0, int128 d1) = p.zf ? (-int128(int256(n)), int128(int256(o))) : (int128(int256(o)), -int128(int256(n)));
        return (int256(d0) << 128) | int256(uint256(uint128(d1)));
    }
    function sync(address c) external { cur = c; was = Tok(c).balanceOf(address(this)); }
    function settle() external payable returns (uint256 paid) { paid = Tok(cur).balanceOf(address(this)) - was; due[cur] += int256(paid); cur = address(0); }
    function take(address c, address to, uint256 n) external { require(msg.sender == locker, "locked"); due[c] -= int256(n); Tok(c).transfer(to, n); }
}
"""


@pytest.fixture(scope="module")
def g(evm, tmp_path_factory):  # noqa: F811
    f = tmp_path_factory.mktemp("w") / "W.sol"
    f.write_text(VENUES, encoding="utf-8")
    out = json.loads(subprocess.run([shutil.which("solc"), "--optimize", "--combined-json", "bin,bin-runtime", str(f)], capture_output=True, text=True, check=True, encoding="utf-8").stdout)["contracts"]
    art = {k.split(":")[-1]: v for k, v in out.items()}
    admin = _rpc(evm, "eth_accounts", [])[2]

    def raw(code):
        r = _receipt(evm, _rpc(evm, "eth_sendTransaction", [{"from": admin, "data": code, "gas": hex(8_000_000)}]))
        assert r["status"] == "0x1"
        return r["contractAddress"]

    def mk(name, types=(), args=()):
        return raw("0x" + art[name]["bin"] + encode(list(types), list(args)).hex())
    for a, n in ((WPOL, "Wrapped"), (VAULT, "Vault"), (V4, "Manager")):
        _rpc(evm, "anvil_setCode", [a, "0x" + art[n]["bin-runtime"]])
    _rpc(evm, "anvil_setBalance", [WPOL, hex(10 ** 24)])
    _tx(evm, admin, WPOL, "setDecimals(uint8)", ["uint8"], [18])
    usd, coll, mid, odd, pool = mk("Tok", ["uint8"], [6]), mk("Tok", ["uint8"], [18]), mk("Tok", ["uint8"], [18]), mk("Tok", ["uint8"], [18]), mk("Pool")
    router = mk("Router", ["address"], [pool])
    for a in (VAULT, V4):
        _tx(evm, admin, a, "init(address)", ["address"], [pool])
    v3, a3 = "address", ["address", "address", "address", "bool", "address"]
    m = {"v3": mk("V3", a3, [pool, coll, mid, False, odd]), "algebra": mk("V3", a3, [pool, coll, mid, True, odd]), "last": mk("V3", a3, [pool, mid, usd, False, odd]),
         "straight": mk("V3", a3, [pool, coll, usd, False, odd]), "dodo": mk("Dodo", [v3] * 3, [pool, coll, mid]), "dodo2": mk("Dodo", [v3] * 3, [pool, mid, coll]),
         "v2": mk("V2", ["address", "address", "uint256"], [coll, mid, 3]), "v2cheap": mk("V2", ["address", "address", "uint256"], [coll, mid, 2])}
    for t, p in ((usd, 10 ** 8), (coll, 1500 * 10 ** 8), (mid, 3000 * 10 ** 8), (odd, 10 ** 8), (WPOL, 5_400_000)):
        _tx(evm, admin, pool, "setPrice(address,uint256)", ["address", "uint256"], [t, p])
        for to in (pool, router, VAULT, V4, *(m[k] for k in ("v3", "algebra", "last", "straight", "dodo", "dodo2"))):
            _tx(evm, admin, t, "mint(address,uint256)", ["address", "uint256"], [to, 10 ** 27])
    for k in ("v2", "v2cheap"):
        _tx(evm, admin, coll, "mint(address,uint256)", ["address", "uint256"], [m[k], 2000 * E18])
        _tx(evm, admin, mid, "mint(address,uint256)", ["address", "uint256"], [m[k], 1000 * E18])
    for k in ("v2", "v2cheap", "dodo", "dodo2"):
        _tx(evm, admin, m[k], "sync()", [], [])
    wide = json.loads((BOTDIR / "FlashLiquidatorWide.json").read_text(encoding="utf-8"))
    three = encode(["address"] * 3, [admin, pool, router]).hex()
    return {"url": evm, "admin": admin, "usd": usd, "coll": coll, "mid": mid, "odd": odd, "pool": pool, "router": router, **m, "raw": raw,
            "FlashLiquidatorWide": raw(wide["bytecode"] + three), "FlashLiquidatorGas": _deploy(evm, admin, "FlashLiquidatorGas", ["address"] * 3, [admin, pool, router], file="FlashLiquidatorGas.sol")}


def step(g, kind, bps, a, b, where):
    pool = POOL_ID if kind == 3 else ((3000 << 24) | 60).to_bytes(32, "big") if kind == 4 else bytes(12) + bytes.fromhex(g[where][2:])
    return kind, bps, g.get(a, a), g.get(b, b), pool


def path(*steps):
    return b"step" + encode(["(uint8,uint16,address,address,bytes32)[]"], [list(steps)])


def go(g, p, usd=10_000, have=60, least=0, gas=4_000_000, frm=None, to="FlashLiquidatorWide"):
    """手順 p で清算を 1 本送る。→ (受領書, 増えた USD)。契約に何も残っていないこと・承認が残っていないことも確かめる。"""
    _rpc(g["url"], "anvil_setBalance", [g["admin"], hex(int(have * E18))])
    d0 = bal(g, g["usd"], g["admin"])
    r = _receipt(g["url"], _rpc(g["url"], "eth_sendTransaction", [{"from": frm or g["admin"], "to": g[to], "gas": hex(gas), "maxFeePerGas": hex(2 * 10 ** 9), "maxPriorityFeePerGas": hex(10 ** 9),
                                                                   "data": "0x" + bot.liq_data(g["coll"], g["usd"], USER, usd * E6, p, least).hex()}]))
    assert [bal(g, g[t], g[to]) for t in ("usd", "coll", "mid", "odd")] + [bal(g, WPOL, g[to]), pol(g, g[to])] == [0] * 6
    for spender in (g["router"], VAULT, V4, g["v3"], g["pool"]):
        for t in ("usd", "coll", "mid"):
            assert int(_rpc(g["url"], "eth_call", [{"to": g[t], "data": "0x" + (bot.sel("allowance(address,address)") + encode(["address"] * 2, [g[to], spender])).hex()}, "latest"]), 16) == 0
    return r, bal(g, g["usd"], g["admin"]) - d0


def why(g, p, usd=10_000, least=0, frm=None):
    """同じ清算の、取り消しの中身（最初の 4 バイト）。"""
    try:
        _rpc(g["url"], "eth_call", [{"from": frm or g["admin"], "to": g["FlashLiquidatorWide"], "gas": hex(6_000_000), "data": "0x" + bot.liq_data(g["coll"], g["usd"], USER, usd * E6, p, least).hex()}, "latest"])
    except RuntimeError as e:
        return str((e.args[0] or {}).get("data") or "")[:10]
    return "通った"


def err(sig):
    return "0x" + bot.sel(sig).hex()


def last(g):
    return step(g, 0, 10_000, "mid", "usd", "last")


BASE = 10_500 * 0.9995 - 10_005      # 担保 10,500 ドル分を受け取り、最後の 1 手（0.05%）で売り、ローン＋手数料 10,005 を返した残り


@need_evm
@pytest.mark.parametrize("kind, where, cut", [(0, "v3", .9995), (0, "algebra", .9995), (1, "v2", None), (1, "v2cheap", None), (2, "dodo", 1), (2, "dodo2", 1), (3, None, .9975), (4, None, .997)])
def test_each_kind_of_venue_sells(g, kind, where, cut):
    x = 10_500 / 1500
    if cut is None:      # x·y=k。手数料 0.2% の所でも、0.3% として計算した分だけ受け取って通る
        r = [int(_rpc(g["url"], "eth_call", [{"to": g[t], "data": "0x" + (bot.S_BAL + encode(["address"], [g[where]])).hex()}, "latest"]), 16) / E18 for t in ("coll", "mid")]
        cut = x * .997 * r[1] / (r[0] + x * .997) / (x / 2)
    rec, got = go(g, path(step(g, kind, 10_000, "coll", "mid", where), last(g)))
    assert rec["status"] == "0x1" and got / E6 == pytest.approx(10_500 * cut * .9995 - 10_005, abs=.01)


@need_evm
def test_many_steps_in_one_liquidation(g):
    """5 種類に分けて途中の通貨に替え、まとめて最後の売り場で借入の通貨に替える。直接売る手も混ぜる。"""
    p = path(step(g, 0, 2000, "coll", "mid", "v3"), step(g, 1, 1000, "coll", "mid", "v2"), step(g, 2, 2500, "coll", "mid", "dodo"), step(g, 3, 3000, "coll", "mid", None),
             step(g, 4, 5000, "coll", "mid", None), step(g, 0, 10_000, "coll", "usd", "straight"), last(g))
    snap = _rpc(g["url"], "evm_snapshot", [])
    rec, got = go(g, p)
    assert rec["status"] == "0x1" and 10_500 * .996 - 10_005 < got / E6 < 10_500 * .9995 - 10_005
    # 残高が 50 POL を下回っていれば、同じ取引の中でガスも足す
    _rpc(g["url"], "evm_revert", [snap])
    rec, less = go(g, p, have=7.7)
    assert rec["status"] == "0x1" and got - less == 25 * 54_000 and 32 < pol(g, g["admin"]) / E18 < 33


@need_evm
@pytest.mark.parametrize("name, wrong", [
    ("担保が残る", "Leftover(address,uint256)"), ("途中の通貨が残る", "Leftover(address,uint256)"), ("途中の通貨を売り忘れる", "Leftover(address,uint256)"),
    ("借りた通貨を売る", "BadPath()"), ("割合 0", "BadPath()"), ("割合が 1 を超える", "BadPath()"), ("知らない種類", "BadPath()"), ("同じ通貨", "BadPath()"), ("手順が無い", "BadPath()"), ("25 手", "BadPath()"),
    ("受け取る通貨の書き違い（DODO）", "NothingBought(address)")])
def test_nothing_is_left_behind(g, name, wrong):
    s = lambda *a: step(g, *a)  # noqa: E731
    a = s(0, 10_000, "coll", "mid", "v3")
    p = {"担保が残る": (s(0, 9000, "coll", "mid", "v3"), last(g)), "途中の通貨が残る": (a, s(0, 9000, "mid", "usd", "last")),
         "途中の通貨を売り忘れる": (s(0, 100, "coll", "mid", "v3"), s(0, 10_000, "coll", "usd", "straight")),
         "借りた通貨を売る": (a, last(g), s(0, 100, "usd", "mid", "last")), "割合 0": (s(0, 0, "coll", "mid", "v3"), a, last(g)), "割合が 1 を超える": (s(0, 10_001, "coll", "mid", "v3"), last(g)),
         "知らない種類": (s(5, 10_000, "coll", "mid", "v3"), last(g)), "同じ通貨": (s(0, 10_000, "coll", "coll", "v3"), last(g)), "手順が無い": (), "25 手": (a,) * 24 + (last(g),),
         "受け取る通貨の書き違い（DODO）": (s(2, 1000, "coll", "odd", "dodo"), a, last(g))}[name]
    assert why(g, path(*p)) == err(wrong)
    rec, got = go(g, path(*p))
    assert rec["status"] == "0x0" and got == 0


@need_evm
@pytest.mark.parametrize("mode", [1, 2, 3, 4, 5, 6, 7])
def test_a_bad_venue_only_costs_the_gas(g, mode):
    """半分しか売れない・別の通貨を渡す・払わせ過ぎる・2 回払わせる・売っている間にほかの入口を呼ぶ：どれも全体が取り消しになり、失うのはガス代だけ。"""
    two = [(5000, "v3"), (10_000, "algebra")]
    if mode == 1:      # 最後の売り場が半分しか売れない（前の売り場なら、残りは次の売り場が売る）
        two = [(5000, "algebra"), (10_000, "v3")]
    p = path(*(step(g, 0, bps, "coll", "mid", w) for bps, w in two), last(g))
    good = go(g, p)[1]
    assert good > 480 * E6
    _tx(g["url"], g["admin"], g["v3"], "set(uint256)", ["uint256"], [mode])
    try:
        rec, got = go(g, p, least=good * 9 // 10)
        assert why(g, p, least=good * 9 // 10) != "通った" and rec["status"] == "0x0" and got == 0
    finally:
        _tx(g["url"], g["admin"], g["v3"], "set(uint256)", ["uint256"], [0])


@need_evm
@pytest.mark.parametrize("kind, where", [(3, VAULT), (4, V4)])
def test_half_filled_balancer_and_v4_are_undone(g, kind, where):
    _tx(g["url"], g["admin"], where, "set(uint256)", ["uint256"], [1])
    try:
        assert why(g, path(step(g, kind, 10_000, "coll", "mid", None), last(g))) == err("Leftover(address,uint256)")
    finally:
        _tx(g["url"], g["admin"], where, "set(uint256)", ["uint256"], [0])


@need_evm
def test_only_the_owner_and_only_the_running_venue_can_call(g):
    me, url = g["FlashLiquidatorWide"], g["url"]
    good = path(step(g, 0, 10_000, "coll", "mid", "v3"), last(g))
    assert why(g, good, frm=USER) == err("NotOwner()")
    for sig, types, args in (("uniswapV3SwapCallback(int256,int256,bytes)", ["int256", "int256", "bytes"], [1, 0, encode(["address"], [g["usd"]])]),
                             ("algebraSwapCallback(int256,int256,bytes)", ["int256", "int256", "bytes"], [1, 0, encode(["address"], [g["usd"]])]),
                             ("unlockCallback(bytes)", ["bytes"], [encode(["address", "address", "uint256", "uint256"], [g["usd"], g["mid"], 0, 1])]),
                             ("executeOperation(address,uint256,uint256,address,bytes)", ["address", "uint256", "uint256", "address", "bytes"], [g["usd"], 1, 0, me, b""]),
                             ("addGas(address,uint256)", ["address", "uint256"], [g["usd"], E18]), ("rescue(address,uint256)", ["address", "uint256"], [g["usd"], 0])):
        for who in (USER, g["pool"], g["v3"], V4) + ((g["admin"],) if "rescue" not in sig else ()):
            with pytest.raises(RuntimeError):
                _rpc(url, "eth_call", [{"from": who, "to": me, "data": "0x" + (bot.sel(sig) + encode(types, args)).hex()}, "latest"])


@need_evm
@pytest.mark.parametrize("have", [60, 7.7])
def test_the_old_forms_still_work_the_same(g, have):
    """1 本の道・分けた道は、前の契約（審査で通したガスを足す版）と 1 単位も違わない。"""
    one = bytes.fromhex(g["coll"][2:]) + (500).to_bytes(3, "big") + bytes.fromhex(g["usd"][2:])
    two = encode(["uint16[]", "bytes[]"], [[3000, 7000], [one, bytes.fromhex(g["coll"][2:]) + (500).to_bytes(3, "big") + bytes.fromhex(g["mid"][2:]) + (500).to_bytes(3, "big") + bytes.fromhex(g["usd"][2:])]])
    dodo = bytes.fromhex(g["coll"][2:]) + b"\xff\xff\xff" + bytes.fromhex(g["dodo"][2:]) + bytes.fromhex(g["mid"][2:]) + (500).to_bytes(3, "big") + bytes.fromhex(g["usd"][2:])
    for p in (one, two, dodo):
        a, b = (go(g, p, have=have, to=x) for x in ("FlashLiquidatorGas", "FlashLiquidatorWide"))
        assert a[0]["status"] == b[0]["status"] == "0x1" and a[1] == b[1] > 400 * E6
    r, usd, got, added = send(g, to="FlashLiquidatorWide")
    assert r["status"] == "0x1" and got == 25 * E18 and added == [25 * E18]


def test_only_the_steps_are_added():
    """審査で通したガスを足す版から、行が消えていない：足しただけ（説明の文と、呼び返しの番地を入れる active の注記は除く）。"""
    a, b = ((BOTDIR / "contracts" / "src" / f"FlashLiquidator{n}.sol").read_text(encoding="utf-8").splitlines() for n in ("Gas", "Wide"))
    it = iter(b)
    gone = [x for x in a if not x.startswith("///") and not any(x == y for y in iter(lambda: next(it, None), None))]
    assert [x.split(";")[0].strip() for x in a if not x.startswith("///") and x not in b] == ["contract FlashLiquidatorGas {", "uint256 private active"], gone


def test_artifact_matches_the_source():
    art = json.loads((BOTDIR / "FlashLiquidatorWide.json").read_text(encoding="utf-8"))
    src = (BOTDIR / "contracts" / "src" / "FlashLiquidatorWide.sol").read_text(encoding="utf-8")
    assert hashlib.sha256(src.encode()).hexdigest() == art["source_sha256"] and len(art["deployedBytecode"]) // 2 < 24_576
    out = json.loads(subprocess.run([shutil.which("solc"), "--standard-json"], capture_output=True, text=True, check=True, encoding="utf-8", input=json.dumps(
        {"language": "Solidity", "sources": {"src/FlashLiquidatorWide.sol": {"content": src}}, "settings": {"optimizer": {"enabled": True, "runs": 200}, "outputSelection": {"*": {"*": ["evm.deployedBytecode.object"]}}}})).stdout)
    assert "0x" + out["contracts"]["src/FlashLiquidatorWide.sol"]["FlashLiquidatorWide"]["evm"]["deployedBytecode"]["object"] == art["deployedBytecode"]
