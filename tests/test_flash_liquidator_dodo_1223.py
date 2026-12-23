"""契約 FlashLiquidatorDodo（分けて売る版に DODO V2 の売り場を足したもの、Polygon だけ）を anvil で確かめる。
12-23 13:17 オーナー指示。notes/2026-12-23-1250-polygon-dodo-route.md"""
import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from eth_abi import decode, encode

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_flash_liquidator_split_1223 import E18, USER, m, path, split  # noqa: E402,F401
from test_interest_and_split_1223 import F  # noqa: E402
from test_liq_flash_l2 import BOTDIR, _deploy, _receipt, _rpc, _tx, bot, evm, need_evm  # noqa: E402,F401

# DODO V2 のまね：送られてきた分だけを、手数料 bps を引いて同じ数で返す
DODO = """// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
interface T { function transfer(address,uint256) external; function balanceOf(address) external view returns (uint256); }
contract Dodo {
    address public _BASE_TOKEN_; address public _QUOTE_TOKEN_; uint256 b; uint256 q; uint256 public bps;
    constructor(address x, address y, uint256 f) { _BASE_TOKEN_ = x; _QUOTE_TOKEN_ = y; bps = f; }
    function sync() external { b = T(_BASE_TOKEN_).balanceOf(address(this)); q = T(_QUOTE_TOKEN_).balanceOf(address(this)); }
    function sellBase(address to) external returns (uint256 o) { o = (T(_BASE_TOKEN_).balanceOf(address(this)) - b) * (10000 - bps) / 10000; T(_QUOTE_TOKEN_).transfer(to, o); }
    function sellQuote(address to) external returns (uint256 o) { o = (T(_QUOTE_TOKEN_).balanceOf(address(this)) - q) * (10000 - bps) / 10000; T(_BASE_TOKEN_).transfer(to, o); }
}"""


@pytest.fixture(scope="module")
def d(m, tmp_path_factory):  # noqa: F811
    import shutil
    import subprocess
    f = tmp_path_factory.mktemp("d") / "D.sol"
    f.write_text(DODO, encoding="utf-8")
    out = subprocess.run([shutil.which("solc"), "--optimize", "--combined-json", "bin", str(f)], capture_output=True, text=True, check=True).stdout
    code = next(v["bin"] for k, v in json.loads(out)["contracts"].items() if k.endswith(":Dodo"))
    url, admin = m["url"], m["admin"]
    mid = _deploy(url, admin, "Token", ["bool"], [False])

    def pool(x, y, fee):
        a = _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": admin, "data": "0x" + code + encode(["address", "address", "uint256"], [x, y, fee]).hex(), "gas": hex(3_000_000)}]))["contractAddress"]
        for t in (x, y):
            _tx(url, admin, t, "mint(address,uint256)", ["address", "uint256"], [a, 10 ** 24])
        _tx(url, admin, a, "sync()", [], [])
        return a
    pools = {"sell_base": pool(m["coll"], m["debt"], 10), "sell_quote": pool(m["debt"], m["coll"], 10), "to_mid": pool(m["coll"], mid, 10), "wrong": pool(mid, m["debt"], 10), "bad_price": pool(m["coll"], m["debt"], 900)}
    _tx(url, admin, m["router"], "set(uint24,uint256)", ["uint24", "uint256"], [700, 0])
    mk = _rpc(url, "eth_call", [{"to": m["old"], "data": "0x" + bot.sel("pool()").hex()}, "latest"])
    c = _deploy(url, admin, "FlashLiquidatorDodo", ["address"] * 3, [admin, "0x" + mk[-40:], m["router"]], file="FlashLiquidatorDodo.sol")
    return {**m, "dodo": c, "mid": mid, "pools": pools}


def leg(coll, pool, mid, *rest):
    x = lambda a: bytes.fromhex(a[2:])  # noqa: E731
    p = x(coll) + b"\xff\xff\xff" + x(pool) + x(mid)
    for fee, t in rest:
        p += fee.to_bytes(3, "big") + x(t)
    return p


def sim(d, to, p, min_profit=0, frm=None):  # noqa: F811
    data = bot.liq_data(d["coll"], d["debt"], USER, 100 * E18, p, min_profit)
    return decode(["uint256"], bytes.fromhex(_rpc(d["url"], "eth_call", [{"from": frm or d["admin"], "to": d[to], "data": "0x" + data.hex()}, "latest"])[2:]))[0]


def fund_router(d, tok):
    _tx(d["url"], d["admin"], tok, "mint(address,uint256)", ["address", "uint256"], [d["router"], 10 ** 24])


@need_evm
def test_uniswap_routes_are_unchanged(d):
    one = path(d, 500)
    assert sim(d, "dodo", one) == sim(d, "split", one)
    p = split(d, (4000, one), (6000, path(d, 3000)))
    assert sim(d, "dodo", p) == sim(d, "split", p)


@need_evm
def test_dodo_sells_both_ways_and_through_uniswap(d):
    want = 105 * E18 * 9990 // 10000 - 10005 * E18 // 100
    assert sim(d, "dodo", leg(d["coll"], d["pools"]["sell_base"], d["debt"])) == want
    assert sim(d, "dodo", leg(d["coll"], d["pools"]["sell_quote"], d["debt"])) == want
    fund_router(d, d["debt"])
    assert sim(d, "dodo", leg(d["coll"], d["pools"]["to_mid"], d["mid"], (700, d["debt"]))) == want


@need_evm
def test_real_split_send_leaves_nothing_behind(d):
    bal = lambda t, a: int(_rpc(d["url"], "eth_call", [{"to": t, "data": "0x" + (bot.S_BAL + encode(["address"], [a])).hex()}, "latest"]), 16)  # noqa: E731
    p = split(d, (3000, path(d, 500)), (3000, leg(d["coll"], d["pools"]["sell_base"], d["debt"])), (4000, leg(d["coll"], d["pools"]["to_mid"], d["mid"], (700, d["debt"]))))
    want, before = sim(d, "dodo", p), bal(d["debt"], d["admin"])
    assert want > 4 * E18
    h = _rpc(d["url"], "eth_sendTransaction", [{"from": d["admin"], "to": d["dodo"], "gas": hex(3_000_000), "data": "0x" + bot.liq_data(d["coll"], d["debt"], USER, 100 * E18, p, want).hex()}])
    assert _receipt(d["url"], h)["status"] == "0x1" and bal(d["debt"], d["admin"]) - before == want
    assert [bal(d[t], d["dodo"]) for t in ("coll", "debt", "mid")] == [0, 0, 0]
    for t in ("coll", "mid"):
        a = _rpc(d["url"], "eth_call", [{"to": d[t], "data": "0x" + (bot.sel("allowance(address,address)") + encode(["address"] * 2, [d["dodo"], d["router"]])).hex()}, "latest"])
        assert int(a, 16) == 0


@need_evm
@pytest.mark.parametrize("bad", ["wrong_pool", "mid_is_coll", "ends_elsewhere", "cut", "not_a_pool", "loss", "min_profit", "stranger"])
def test_bad_dodo_routes_are_refused(d, bad):
    c, P, good = d["coll"], d["pools"], leg(d["coll"], d["pools"]["sell_base"], d["debt"])
    p, kw = {"wrong_pool": (leg(c, P["wrong"], d["debt"]), {}), "mid_is_coll": (leg(c, P["sell_base"], c, (700, d["debt"])), {}),
             "ends_elsewhere": (leg(c, P["to_mid"], d["mid"]), {}), "cut": (good[:23] + good[43:], {}),
             "not_a_pool": (leg(c, USER, d["debt"]), {}), "loss": (leg(c, P["bad_price"], d["debt"]), {}),
             "min_profit": (good, {"min_profit": sim(d, "dodo", good) + 1}), "stranger": (good, {"frm": USER})}[bad]
    with pytest.raises(RuntimeError):
        sim(d, "dodo", p, **kw)


@need_evm
def test_callback_cannot_be_called_from_outside(d):
    data = bot.sel("executeOperation(address,uint256,uint256,address,bytes)") + encode(["address", "uint256", "uint256", "address", "bytes"], [d["debt"], 1, 0, d["dodo"], b""])
    for who in (d["admin"], USER):
        with pytest.raises(RuntimeError):
            _rpc(d["url"], "eth_call", [{"from": who, "to": d["dodo"], "data": "0x" + data.hex()}, "latest"])


@need_evm
def test_artifact_is_the_tested_contract(d):
    code = _rpc(d["url"], "eth_getCode", [d["dodo"], "latest"])
    assert code[2:-106] == bot.ART_DODO["deployedBytecode"][2:-106]
    src = (BOTDIR / "contracts" / "src" / "FlashLiquidatorDodo.sol").read_text(encoding="utf-8")
    assert hashlib.sha256(src.encode()).hexdigest() == bot.ART_DODO["source_sha256"]


# ---- bot の側 ----
WPOL, USDT, USDCE = F.DODO_BASE, "0xc2132d05d31c914a87c6611c10748aeb04b58e8f", F.DODO_QUOTE


def test_dodo_path_shape():
    p = F.dodo_path(WPOL, USDT)
    assert len(p) == 86 and F.is_dodo(p) and p[:20].hex() == WPOL[2:] and p[23:43].hex() == F.DODO_POOL[2:] and p[43:63].hex() == USDCE[2:] and p[-20:].hex() == USDT[2:]
    assert len(F.dodo_path(WPOL, USDCE)) == 63 and F.dodo_path(USDT, WPOL) is None and F.dodo_path(WPOL, "0x" + "ab" * 20) is None


@pytest.mark.parametrize("dodo", [True, False])
def test_plan_uses_dodo_only_with_the_new_contract(dodo):
    ch = NS(n="polygon", s={}, split=True, dodo=dodo, c=bot.CHAINS["polygon"],
            positions=lambda u: ([(USDT, 20_000 * 10 ** 6, 6, 10 ** 8, 20_000.0)], [(WPOL, 30_000 * 10 ** 6, 6, 10 ** 8, 30_000.0)]))
    f = F.Follow(ch, bot)
    f.quote = lambda part: [o[2] - (o[2] // 1000 if F.is_dodo(o[4]) else o[2] ** 2 // (100_000 * 10 ** 6)) for o in part]      # DODO は滑らない
    plan = f.make_plan(USER)
    legs = F.decode(["uint16[]", "bytes[]"], plan[0]["path"])[1] if plan[0]["fee"].startswith("split:") and not plan[0]["path"][:20].hex() == WPOL[2:] else [plan[0]["path"]]
    assert any(F.is_dodo(p) for p in legs) is dodo


def test_dodo_quote_feeds_the_tail_and_keeps_order():
    f = F.Follow(NS(n="polygon", s={}, c=bot.CHAINS["polygon"]), NS(sel=bot.sel, OWNER=bot.OWNER, outbox=bot.outbox, multicall=None))
    seen = []

    def mc(n, calls):
        seen.append([to for to, _ in calls])
        return [(True, encode(["uint256", "uint256"], [900 if to == F.DODO_POOL else 890, 0])) for to, _ in calls]
    f.api.multicall = mc
    uni = bot.v3_path([WPOL, USDT], [500])
    got = f.quote([(WPOL, 1, 1000, "u", uni), (WPOL, 1, 1000, "dodo", F.dodo_path(WPOL, USDT)), (WPOL, 1, 1000, "dodo", F.dodo_path(WPOL, USDCE))])
    assert got == [890, 890, 900] and seen[0] == [F.DODO_POOL] * 2
