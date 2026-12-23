// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

import {SiloArbLiquidator, Hop} from "../../live/Contract.sol";

/// 偽の Morpho・Silo の窓口・v3・Curve・Pendle で、SiloArbLiquidator の計算と守りを確かめる。RPC は使わない。

interface Vm {
    function etch(address, bytes calldata) external;
    function prank(address) external;
}

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function mint(address to, uint256 v) external {
        balanceOf[to] += v;
    }

    function approve(address s, uint256 v) external returns (bool) {
        allowance[msg.sender][s] = v;
        return true;
    }

    function transfer(address to, uint256 v) external returns (bool) {
        balanceOf[msg.sender] -= v;
        balanceOf[to] += v;
        return true;
    }

    function transferFrom(address a, address to, uint256 v) external returns (bool) {
        allowance[a][msg.sender] -= v;
        balanceOf[a] -= v;
        balanceOf[to] += v;
        return true;
    }
}

contract Morpho {
    function flashLoan(address t, uint256 v, bytes calldata data) external {
        Token(t).transfer(msg.sender, v);
        (bool ok, bytes memory ret) = msg.sender.call(abi.encodeWithSignature("onMorphoFlashLoan(uint256,bytes)", v, data));
        if (!ok) {
            assembly {
                revert(add(ret, 32), mload(ret))
            }
        }
        Token(t).transferFrom(msg.sender, address(this), v);
    }

    function poke(address l) external {
        (bool ok, bytes memory ret) = l.call(abi.encodeWithSignature("onMorphoFlashLoan(uint256,bytes)", 1, ""));
        if (!ok) {
            assembly {
                revert(add(ret, 32), mload(ret))
            }
        }
    }
}

/// 借金 owed（USDC）を返すと、1.05 倍の担保を渡す。ほんものと同じで、上限が借金に足りないと取り消す
contract Hook {
    uint256 public owed;
    uint256 public pay = 1.05e18; // 担保 / USDC（どちらも同じ桁の偽の通貨）

    constructor(uint256 o) {
        owed = o;
    }

    function setPay(uint256 v) external {
        pay = v;
    }

    function liquidationCall(address c, address d, address, uint256 maxCover, bool) external returns (uint256, uint256) {
        require(maxCover >= owed && owed > 0, "FullLiquidationRequired");
        uint256 r = owed;
        owed = 0;
        Token(d).transferFrom(msg.sender, address(this), r);
        Token(c).transfer(msg.sender, r * pay / 1e18);
        return (r * pay / 1e18, r);
    }
}

contract V3 {
    uint256 public bps = 9990;
    bool public steal;
    bool public half;

    function set(uint256 b, bool s, bool h) external {
        bps = b;
        steal = s;
        half = h;
    }

    Token public a;
    Token public b;

    constructor(Token a_, Token b_) {
        (a, b) = address(a_) < address(b_) ? (a_, b_) : (b_, a_);
    }

    function swap(address to, bool z, int256 amt, uint160, bytes calldata) external returns (int256, int256) {
        uint256 v = uint256(amt);
        if (half) v = v / 2;
        (Token i, Token o) = z ? (a, b) : (b, a);
        o.transfer(to, v * bps / 10000);
        uint256 pre = i.balanceOf(address(this));
        (int256 x, int256 y) = z ? (int256(v), -int256(v * bps / 10000)) : (-int256(v * bps / 10000), int256(v));
        (bool ok, bytes memory ret) = msg.sender.call(abi.encodeWithSignature("uniswapV3SwapCallback(int256,int256,bytes)", x, y, ""));
        if (!ok) {
            assembly {
                revert(add(ret, 32), mload(ret))
            }
        }
        require(i.balanceOf(address(this)) == pre + v, "unpaid");
        return (x, y);
    }

    function poke(address l) external {
        (bool ok, bytes memory ret) = l.call(abi.encodeWithSignature("uniswapV3SwapCallback(int256,int256,bytes)", int256(1), int256(0), ""));
        if (!ok) {
            assembly {
                revert(add(ret, 32), mload(ret))
            }
        }
    }
}

contract Curve {
    Token[2] public t;

    constructor(Token a, Token b) {
        t[0] = a;
        t[1] = b;
    }

    function exchange(int128 i, int128 j, uint256 dx, uint256) external returns (uint256 dy) {
        t[uint128(i)].transferFrom(msg.sender, address(this), dx);
        dy = dx * 9998 / 10000;
        t[uint128(j)].transfer(msg.sender, dy);
    }
}

/// 満期の過ぎた PT：YT に送ってから redeemPY を呼ぶと SY が出て、SY.redeem で元の通貨になる
contract PendleSY {
    Token public out;
    mapping(address => uint256) public balanceOf;

    constructor(Token o) {
        out = o;
    }

    function mint(address to, uint256 v) external {
        balanceOf[to] += v;
    }

    function redeem(address to, uint256 v, address tokenOut, uint256, bool internal_) external returns (uint256) {
        require(tokenOut == address(out) && !internal_, "bad");
        balanceOf[msg.sender] -= v;
        out.transfer(to, v);
        return v;
    }
}

contract PendleYT {
    Token pt;
    PendleSY public SY;

    constructor(Token p, PendleSY s) {
        pt = p;
        SY = s;
    }

    function redeemPY(address to) external returns (uint256 v) {
        v = pt.balanceOf(address(this));
        pt.transfer(address(1), v);
        SY.mint(to, v);
    }
}

contract SiloArbLiquidatorTest {
    Vm constant vm = Vm(address(uint160(uint256(keccak256("hevm cheat code")))));
    address constant USDC = 0xaf88d065e77c8cC2239327C5EDb3A432268e5831;
    address constant USER = address(0xBEEF);
    Token u;
    Token c;
    Token m;
    Morpho mo;
    Hook h;
    V3 cm;
    V3 mu;
    Curve cu;
    SiloArbLiquidator L;

    function setUp() public {
        vm.etch(USDC, address(new Token()).code);
        u = Token(USDC);
        c = new Token();
        m = new Token();
        mo = new Morpho();
        h = new Hook(1000e6);
        cm = new V3(c, m);
        mu = new V3(m, u);
        cu = new Curve(m, u);
        L = new SiloArbLiquidator(address(this), address(mo), address(h), address(0x11), address(0));
        u.mint(address(mo), 1e12);
        c.mint(address(h), 1e12);
        m.mint(address(cm), 1e12);
        u.mint(address(mu), 1e12);
        u.mint(address(cu), 1e12);
    }

    function r2() internal view returns (Hop[] memory r) {
        r = new Hop[](2);
        r[0] = Hop(address(cm), 0, 0, 0, address(m));
        r[1] = Hop(address(mu), 0, 0, 0, USDC);
    }

    function fails(bytes memory data, bytes4 want) internal {
        (bool ok, bytes memory ret) = address(L).call(data);
        require(!ok, "should revert");
        if (want != 0) require(bytes4(ret) == want, "wrong error");
    }

    function liq(address hook, Hop[] memory r, uint256 amt, uint256 minP) internal view returns (bytes memory) {
        return abi.encodeCall(SiloArbLiquidator.liquidate, (hook, address(c), USER, amt, r, minP));
    }

    function clean() internal view {
        require(u.balanceOf(address(L)) == 0 && c.balanceOf(address(L)) == 0 && m.balanceOf(address(L)) == 0, "left");
        require(u.allowance(address(L), address(h)) == 0 && u.allowance(address(L), address(mo)) == 0 && m.allowance(address(L), address(cu)) == 0, "allowance");
    }

    function test_two_v3_hops_profit_goes_to_owner() public {
        uint256 want = (uint256(1050e6) * 9990 / 10000) * 9990 / 10000 - 1000e6;
        uint256 p = L.liquidate(address(h), address(c), USER, 1001e6, r2(), 1); // 余裕の 1 USDC は使われずに戻る
        require(p == want && u.balanceOf(address(this)) == want && u.balanceOf(address(mo)) == 1e12, "profit");
        clean();
    }

    function test_expired_pt_then_curve() public {
        PendleSY sy = new PendleSY(m);
        PendleYT yt = new PendleYT(c, sy);
        m.mint(address(sy), 1e12);
        Hop[] memory r = new Hop[](2);
        r[0] = Hop(address(yt), 2, 0, 0, address(m));
        r[1] = Hop(address(cu), 1, 0, 1, USDC);
        uint256 p = L.liquidate(address(h), address(c), USER, 1000e6, r, 1);
        require(p == uint256(1050e6) * 9998 / 10000 - 1000e6 && u.balanceOf(address(this)) == p, "profit");
        clean();
    }

    function test_existing_balances_are_not_profit() public {
        u.mint(address(L), 77e6);
        c.mint(address(L), 5e6);
        uint256 p = L.liquidate(address(h), address(c), USER, 1000e6, r2(), 1);
        require(u.balanceOf(address(L)) == 77e6 && c.balanceOf(address(L)) == 5e6 && u.balanceOf(address(this)) == p && p < 50e6, "kept");
        L.rescue(USDC, 77e6);
        require(u.balanceOf(address(this)) == p + 77e6, "rescue");
    }

    function test_loss_is_reverted_even_with_own_money() public {
        h.setPay(1.001e18); // 売る手数料に負ける
        fails(liq(address(h), r2(), 1000e6, 0), SiloArbLiquidator.SwapShort.selector);
        u.mint(address(L), 500e6); // 手持ちで埋めない
        fails(liq(address(h), r2(), 1000e6, 0), SiloArbLiquidator.SwapShort.selector);
        require(u.balanceOf(address(L)) == 500e6, "own money");
    }

    function test_min_profit_is_enforced() public {
        fails(liq(address(h), r2(), 1000e6, 60e6), SiloArbLiquidator.NotEnoughProfit.selector);
        require(h.owed() == 1000e6, "state kept");
    }

    function test_unsold_collateral_is_reverted() public {
        h.setPay(3e18);
        cm.set(9990, false, true); // 半分しか売れない
        fails(liq(address(h), r2(), 1000e6, 1), SiloArbLiquidator.Leftover.selector);
    }

    function test_cover_below_debt_is_refused() public {
        fails(liq(address(h), r2(), 999e6, 1), bytes4(keccak256("Error(string)")));
    }

    function test_only_owner_and_known_hooks() public {
        vm.prank(address(0xBAD));
        fails(liq(address(h), r2(), 1000e6, 1), SiloArbLiquidator.NotOwner.selector);
        vm.prank(address(0xBAD));
        fails(abi.encodeCall(SiloArbLiquidator.rescue, (USDC, 1)), SiloArbLiquidator.NotOwner.selector);
        fails(liq(address(0x99), r2(), 1000e6, 1), SiloArbLiquidator.BadRoute.selector);
        fails(liq(address(0), r2(), 1000e6, 1), SiloArbLiquidator.BadRoute.selector);
    }

    function test_bad_routes() public {
        fails(liq(address(h), new Hop[](0), 1000e6, 1), SiloArbLiquidator.BadRoute.selector);
        Hop[] memory r = r2();
        r[1].tokenOut = address(m);
        fails(liq(address(h), r, 1000e6, 1), SiloArbLiquidator.BadRoute.selector);
        r = r2();
        r[0].kind = 7;
        fails(liq(address(h), r, 1000e6, 1), SiloArbLiquidator.BadRoute.selector);
    }

    function test_callbacks_from_strangers_are_refused() public {
        fails(abi.encodeWithSignature("onMorphoFlashLoan(uint256,bytes)", 1, ""), SiloArbLiquidator.BadCallback.selector);
        fails(abi.encodeWithSignature("uniswapV3SwapCallback(int256,int256,bytes)", int256(1), int256(0), ""), SiloArbLiquidator.BadCallback.selector);
        (bool ok,) = address(mo).call(abi.encodeCall(Morpho.poke, (address(L)))); // 本物の Morpho でも、自分が始めていなければ断る
        require(!ok, "morpho poke");
        (ok,) = address(cm).call(abi.encodeCall(V3.poke, (address(L))));
        require(!ok, "pool poke");
    }
}
