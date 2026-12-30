"""下書きの契約 FlashLiquidatorSplit（担保を何本かの道に分けて売る。本番では未使用）を anvil で確かめる。
notes/fb/2026-12-23-0350-split-sale.md"""
import json
import sys
from pathlib import Path

import pytest
from eth_abi import decode, encode

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_liq_flash_l2 import BOTDIR, _deploy, _receipt, _rpc, _tx, bot, evm, need_evm  # noqa: E402,F401

USER = "0x000000000000000000000000000000000000bEEF"
E18 = 10 ** 18
# 道（手数料の段）ごとに別のプール：受け取り ＝ 量 − 量の 2 乗 × 滑り
ROUTER = """// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
interface T { function transferFrom(address,address,uint256) external; function transfer(address,uint256) external; }
contract ThinRouter {
    mapping(uint24 => uint256) public slip;
    function set(uint24 fee, uint256 k) external { slip[fee] = k; }
    struct EP { bytes path; address recipient; uint256 amountIn; uint256 amountOutMinimum; }
    function exactInput(EP calldata p) external returns (uint256 out) {
        address tin = address(bytes20(p.path[:20])); address tout = address(bytes20(p.path[p.path.length - 20:]));
        uint24 fee = uint24(bytes3(p.path[20:23]));
        T(tin).transferFrom(msg.sender, address(this), p.amountIn);
        uint256 loss = p.amountIn * p.amountIn / 1e18 * slip[fee] / 1e6;
        out = loss < p.amountIn ? p.amountIn - loss : 0;
        require(out >= p.amountOutMinimum, "Too little received");
        T(tout).transfer(p.recipient, out);
    }
}"""


@pytest.fixture(scope="module")
def m(evm, tmp_path_factory):  # noqa: F811
    import shutil
    import subprocess
    f = tmp_path_factory.mktemp("r") / "R.sol"
    f.write_text(ROUTER, encoding="utf-8")
    out = subprocess.run([shutil.which("solc"), "--optimize", "--combined-json", "bin", str(f)], capture_output=True, text=True, check=True).stdout
    code = next(v["bin"] for k, v in json.loads(out)["contracts"].items() if k.endswith("ThinRouter"))
    admin = _rpc(evm, "eth_accounts", [])[0]
    debt, coll = (_deploy(evm, admin, "Token", ["bool"], [x]) for x in (True, False))      # 借入は USDT のように bool を返さない
    pool = _deploy(evm, admin, "MockPool", ["address", "uint256", "uint256", "uint256", "uint256"], [coll, 500, 1, 1, 10 ** 24])
    router = _receipt(evm, _rpc(evm, "eth_sendTransaction", [{"from": admin, "data": "0x" + code, "gas": hex(3_000_000)}]))["contractAddress"]
    for tok, to in ((debt, pool), (coll, pool), (debt, router)):
        _tx(evm, admin, tok, "mint(address,uint256)", ["address", "uint256"], [to, 10 ** 24])
    for fee, k in ((500, 400), (3000, 400), (100, 400)):          # 100 個売ると 4 個滑る
        _tx(evm, admin, router, "set(uint24,uint256)", ["uint24", "uint256"], [fee, k])
    mk = lambda name: _deploy(evm, admin, name, ["address"] * 3, [admin, pool, router], file=name + ".sol")  # noqa: E731
    return {"url": evm, "admin": admin, "debt": debt, "coll": coll, "split": mk("FlashLiquidatorSplit"), "old": mk("FlashLiquidator"), "router": router}


def path(m, *fees):
    return bot.v3_path([m["coll"], m["debt"]], list(fees))


def split(m, *legs):
    return encode(["uint16[]", "bytes[]"], [[w for w, _ in legs], [p for _, p in legs]])


def sim(m, to, p, min_profit=0, frm=None):
    d = bot.liq_data(m["coll"], m["debt"], USER, 100 * E18, p, min_profit)
    return decode(["uint256"], bytes.fromhex(_rpc(m["url"], "eth_call", [{"from": frm or m["admin"], "to": m[to], "data": "0x" + d.hex()}, "latest"])[2:]))[0]


@need_evm
def test_splitting_keeps_more_than_one_route(m):
    one = path(m, 500)
    assert sim(m, "split", one) == sim(m, "old", one) == 105 * E18 - 105 * 105 * E18 * 400 // 10 ** 6 - 10005 * E18 // 100      # 1 本なら今の契約と同じ
    three = sim(m, "split", split(m, (3333, one), (3333, path(m, 3000)), (3334, path(m, 100))))
    assert three > 3 * E18 > sim(m, "split", one)
    with pytest.raises(RuntimeError):        # 今の契約は分けた形を受けない（取り違えて送っても取り消し）
        sim(m, "old", split(m, (5000, one), (5000, path(m, 3000))))


@need_evm
def test_real_send_pays_the_owner_and_leaves_nothing(m):
    bal = lambda t, a: int(_rpc(m["url"], "eth_call", [{"to": m[t], "data": "0x" + (bot.S_BAL + encode(["address"], [a])).hex()}, "latest"]), 16)  # noqa: E731
    p = split(m, (4000, path(m, 500)), (0, path(m, 3000)))         # 最後の割合は見ない：残り全部
    want, before = sim(m, "split", p), bal("debt", m["admin"])
    h = _rpc(m["url"], "eth_sendTransaction", [{"from": m["admin"], "to": m["split"], "gas": hex(2_000_000),
                                                "data": "0x" + bot.liq_data(m["coll"], m["debt"], USER, 100 * E18, p, want).hex()}])
    assert _receipt(m["url"], h)["status"] == "0x1"
    assert bal("debt", m["admin"]) - before == want and bal("debt", m["split"]) == bal("coll", m["split"]) == 0
    allow = _rpc(m["url"], "eth_call", [{"to": m["coll"], "data": "0x" + (bot.sel("allowance(address,address)") + encode(["address"] * 2, [m["split"], m["router"]])).hex()}, "latest"])
    assert int(allow, 16) == 0


@need_evm
@pytest.mark.parametrize("bad", ["other_token", "too_many", "none", "over", "zero_leg", "length", "short_path"])
def test_bad_splits_are_refused(m, bad):
    p, wrong = path(m, 500), bot.v3_path([m["debt"], m["coll"]], [500])
    blob = {"other_token": split(m, (5000, p), (5000, wrong)), "too_many": split(m, *[(2000, p)] * 5), "none": split(m),
            "over": split(m, (10001, p), (1, p)), "zero_leg": split(m, (0, p), (10000, p)),
            "length": encode(["uint16[]", "bytes[]"], [[5000], [p, p]]), "short_path": split(m, (5000, p), (5000, p[:42]))}[bad]
    with pytest.raises(RuntimeError):
        sim(m, "split", blob)


@need_evm
def test_guards_stay_the_same(m):
    p = split(m, (5000, path(m, 500)), (5000, path(m, 3000)))
    ok = sim(m, "split", p)
    assert sim(m, "split", p, ok) == ok
    for kw in ({"min_profit": ok + 1}, {"frm": USER}):       # 利益不足・owner 以外は取り消し
        with pytest.raises(RuntimeError):
            sim(m, "split", p, **kw)
    _tx(m["url"], m["admin"], m["router"], "set(uint24,uint256)", ["uint24", "uint256"], [10000, 5000])
    with pytest.raises(RuntimeError) as e:                    # 売っても返せない
        sim(m, "split", split(m, (9000, path(m, 10000)), (1000, path(m, 500))))
    assert bot.sel("SwapShort(uint256,uint256)").hex() in str(e.value)
    for who in (m["admin"], USER):                            # コールバックは外から呼べない
        with pytest.raises(RuntimeError):
            _rpc(m["url"], "eth_call", [{"from": who, "to": m["split"], "data": "0x" + (bot.sel("executeOperation(address,uint256,uint256,address,bytes)") + encode(
                ["address", "uint256", "uint256", "address", "bytes"], [m["debt"], 1, 0, m["split"], b""])).hex()}, "latest"])


def test_only_polygon_uses_the_split_contract():
    """12-23 オーナー許可：入れ替えてよいのは Polygon だけ。ほかの市場は今の契約のまま。"""
    import hashlib
    assert [n for n, c in bot.CHAINS.items() if bot.art_of(c) is bot.ART_WIDE] == ["polygon"]      # 12-23 13:17：DODO 版に。12-30：それに「勝った利益の一部でガスを足す」と「勝者と同じ売り場でも売る」を加えた版に
    assert not any(c.get("split") or c.get("dodo") or c.get("wide") for c in bot.load_targets().values())
    src = (BOTDIR / "contracts" / "src" / "FlashLiquidatorSplit.sol").read_text(encoding="utf-8")
    assert hashlib.sha256(src.encode()).hexdigest() == bot.ART_SPLIT["source_sha256"]


@need_evm
def test_artifact_is_the_tested_contract(m):
    code = _rpc(m["url"], "eth_getCode", [m["split"], "latest"])
    assert code[2:-106] == bot.ART_SPLIT["deployedBytecode"][2:-106]      # 最後の 53 バイトは、コンパイルしたファイルの場所の印
