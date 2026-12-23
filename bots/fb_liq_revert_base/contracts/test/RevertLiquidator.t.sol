// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

import {RevertLiquidator, Hop} from "../../live/Contract.sol";

/// 偽の Morpho・Revert の金庫・v3 のプールで、RevertLiquidator の計算と守りを確かめる。RPC は使わない。

interface Vm {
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

library Bubble {
    function go(address to, bytes memory data) internal {
        (bool ok, bytes memory ret) = to.call(data);
        if (!ok) {
            assembly {
                revert(add(ret, 32), mload(ret))
            }
        }
    }
}

contract Morpho {
    function flashLoan(address t, uint256 v, bytes calldata data) external {
        Token(t).transfer(msg.sender, v);
        Bubble.go(msg.sender, abi.encodeWithSignature("onMorphoFlashLoan(uint256,bytes)", v, data));
        Token(t).transferFrom(msg.sender, address(this), v);
    }

    function poke(address l) external {
        Bubble.go(l, abi.encodeWithSignature("onMorphoFlashLoan(uint256,bytes)", 1, ""));
    }
}

/// cost（USDC）を払うと、LP の中身 out0・out1 を渡す。lie は、渡した量と違う数を返す
contract Vault {
    Token public usdc;
    Token public t0;
    Token public t1;
    uint256 public cost;
    uint256 public out0;
    uint256 public out1;
    uint256 public lie;

    constructor(Token u, Token a, Token b) {
        (usdc, t0, t1) = (u, a, b);
    }

    function set(uint256 c, uint256 a, uint256 b, uint256 l) external {
        (cost, out0, out1, lie) = (c, a, b, l);
    }

    struct P {
        uint256 tokenId;
        uint256 amount0Min;
        uint256 amount1Min;
        address recipient;
        bytes permitData;
        uint256 deadline;
    }

    function liquidate(P calldata p) external returns (uint256, uint256) {
        require(p.tokenId == 7 && p.deadline >= block.timestamp && p.permitData.length == 0 && cost > 0, "NotLiquidatable");
        usdc.transferFrom(msg.sender, address(this), cost);
        cost = 0;
        t0.transfer(p.recipient, out0);
        t1.transfer(p.recipient, out1);
        return (out0 + lie, out1);
    }
}

/// 1:1 × bps。cake は PancakeSwap の呼び返しの名前を使う
contract V3 {
    Token public a;
    Token public b;
    uint256 public bps = 9990;
    bool public cake;
    bool public half;

    constructor(Token a_, Token b_) {
        (a, b) = address(a_) < address(b_) ? (a_, b_) : (b_, a_);
    }

    function set(uint256 b_, bool c, bool h) external {
        (bps, cake, half) = (b_, c, h);
    }

    function swap(address to, bool z, int256 amt, uint160, bytes calldata) external returns (int256, int256) {
        uint256 v = half ? uint256(amt) / 2 : uint256(amt);
        (Token i, Token o) = z ? (a, b) : (b, a);
        o.transfer(to, v * bps / 10000);
        uint256 pre = i.balanceOf(address(this));
        (int256 x, int256 y) = z ? (int256(v), -int256(v * bps / 10000)) : (-int256(v * bps / 10000), int256(v));
        Bubble.go(msg.sender, abi.encodeWithSignature(cake ? "pancakeV3SwapCallback(int256,int256,bytes)" : "uniswapV3SwapCallback(int256,int256,bytes)", x, y, ""));
        require(i.balanceOf(address(this)) == pre + v, "unpaid");
        return (x, y);
    }

    function poke(address l, bool c) external {
        Bubble.go(l, abi.encodeWithSignature(c ? "pancakeV3SwapCallback(int256,int256,bytes)" : "uniswapV3SwapCallback(int256,int256,bytes)", int256(1), int256(0), ""));
    }
}

contract RevertLiquidatorTest {
    Vm constant vm = Vm(address(uint160(uint256(keccak256("hevm cheat code")))));
    address constant OWNER = address(0xA11CE);
    Token u;
    Token w;
    Token c;
    Morpho mo;
    Vault v;
    Vault v2; // token0 = w、token1 = c（どちらも USDC でない）
    V3 wu;
    V3 cw;
    RevertLiquidator l;
    RevertLiquidator l2;

    function setUp() public {
        (u, w, c, mo) = (new Token(), new Token(), new Token(), new Morpho());
        v = new Vault(u, w, u);
        v2 = new Vault(u, w, c);
        (wu, cw) = (new V3(w, u), new V3(c, w));
        l = new RevertLiquidator(OWNER, address(mo), address(v), address(u));
        l2 = new RevertLiquidator(OWNER, address(mo), address(v2), address(u));
        u.mint(address(mo), 1e12);
        for (uint256 k = 0; k < 2; k++) {
            address x = k == 0 ? address(v) : address(v2);
            u.mint(x, 1e12);
            w.mint(x, 1e12);
            c.mint(x, 1e12);
        }
        u.mint(address(wu), 1e12);
        w.mint(address(wu), 1e12);
        w.mint(address(cw), 1e12);
        c.mint(address(cw), 1e12);
        v.set(1000e6, 900e6, 130e6, 0);
        v2.set(1000e6, 500e6, 530e6, 0);
    }

    function one() internal view returns (Hop[] memory r) {
        r = new Hop[](1);
        r[0] = Hop(address(wu), address(u));
    }

    function two() internal view returns (Hop[] memory r) {
        r = new Hop[](2);
        r[0] = Hop(address(cw), address(w));
        r[1] = Hop(address(wu), address(u));
    }

    function run(uint256 repay, uint256 minProfit) internal returns (uint256) {
        vm.prank(OWNER);
        return l.liquidate(7, address(w), address(u), repay, one(), new Hop[](0), minProfit);
    }

    function fails(RevertLiquidator t, address who, bytes memory data, bytes4 want) internal {
        vm.prank(who);
        (bool ok, bytes memory ret) = address(t).call(data);
        require(!ok && ret.length >= 4 && bytes4(ret) == want, "wrong revert");
    }

    function data(uint256 repay, Hop[] memory r0, uint256 minProfit) internal view returns (bytes memory) {
        return abi.encodeWithSelector(l.liquidate.selector, 7, address(w), address(u), repay, r0, new Hop[](0), minProfit);
    }

    // 900 × 0.999 + 130 − 1000 = 29.1
    function test_profit_goes_to_owner_and_nothing_stays() public {
        uint256 p = run(1001e6, 29e6);
        require(p == 29.1e6 && u.balanceOf(OWNER) == p, "profit");
        require(u.balanceOf(address(l)) == 0 && w.balanceOf(address(l)) == 0, "left");
        require(u.allowance(address(l), address(v)) == 0 && u.allowance(address(l), address(mo)) == 0, "allowance");
        require(u.balanceOf(address(mo)) == 1e12, "morpho");
    }

    function test_two_other_tokens_two_hops_and_cake() public {
        cw.set(9990, true, false);
        vm.prank(OWNER);
        uint256 p = l2.liquidate(7, address(w), address(c), 1000e6, one(), two(), 1);
        // 500 × 0.999 + 530 × 0.999 × 0.999 − 1000
        require(p == 499.5e6 + 528.94053e6 - 1000e6 && u.balanceOf(OWNER) == p, "profit");
        require(w.balanceOf(address(l2)) == 0 && c.balanceOf(address(l2)) == 0 && u.balanceOf(address(l2)) == 0, "left");
    }

    function test_old_balance_is_not_profit() public {
        u.mint(address(l), 5e6);
        w.mint(address(l), 3e6);
        require(run(1000e6, 1) == 29.1e6 && u.balanceOf(address(l)) == 5e6 && w.balanceOf(address(l)) == 3e6, "old");
        vm.prank(OWNER);
        l.rescue(address(w), 3e6);
        require(w.balanceOf(OWNER) == 3e6, "rescue");
        fails(l, address(this), abi.encodeWithSelector(l.rescue.selector, address(u), 1), RevertLiquidator.NotOwner.selector);
    }

    function test_below_min_profit_reverts() public {
        fails(l, OWNER, data(1000e6, one(), 29.1e6 + 1), RevertLiquidator.NotEnoughProfit.selector);
        require(run(1000e6, 29.1e6) == 29.1e6, "exact");
    }

    function test_loss_reverts() public {
        wu.set(9000, false, false);
        fails(l, OWNER, data(1000e6, one(), 0), RevertLiquidator.SwapShort.selector);
    }

    function test_unsold_part_reverts() public {
        wu.set(9990, false, true);
        fails(l, OWNER, data(1000e6, one(), 0), RevertLiquidator.Leftover.selector);
    }

    function test_vault_lying_or_wrong_token_reverts() public {
        v.set(1000e6, 900e6, 130e6, 1);
        fails(l, OWNER, data(1000e6, one(), 0), RevertLiquidator.WrongTokens.selector);
        v.set(1000e6, 900e6, 130e6, 0);
        // token0 に違う通貨（c）を渡す：届いた w が閉じ込められる前に取り消す
        fails(l, OWNER, abi.encodeWithSelector(l.liquidate.selector, 7, address(c), address(u), 1000e6, two(), new Hop[](0), 0), RevertLiquidator.WrongTokens.selector);
    }

    function test_only_owner_and_routes() public {
        fails(l, address(this), data(1000e6, one(), 0), RevertLiquidator.NotOwner.selector);
        fails(l, OWNER, data(1000e6, new Hop[](0), 0), RevertLiquidator.BadRoute.selector);
        Hop[] memory r = one();
        r[0].tokenOut = address(c);
        fails(l, OWNER, data(1000e6, r, 0), RevertLiquidator.BadRoute.selector);
    }

    function test_callbacks_from_outside_revert() public {
        bytes4 bad = RevertLiquidator.BadCallback.selector;
        fails(l, address(0xBAD), abi.encodeWithSignature("onMorphoFlashLoan(uint256,bytes)", 1, ""), bad);
        fails(l, address(0), abi.encodeWithSignature("uniswapV3SwapCallback(int256,int256,bytes)", int256(1), int256(0), ""), bad); // curPool は 0 のまま
        fails(l, address(0), abi.encodeWithSignature("pancakeV3SwapCallback(int256,int256,bytes)", int256(1), int256(0), ""), bad);
        (bool a,) = address(mo).call(abi.encodeWithSelector(mo.poke.selector, address(l)));
        (bool b,) = address(wu).call(abi.encodeWithSelector(wu.poke.selector, address(l), false));
        (bool d,) = address(wu).call(abi.encodeWithSelector(wu.poke.selector, address(l), true));
        require(!a && !b && !d, "poke");
    }

    function test_repay_short_reverts() public {
        vm.prank(OWNER);
        (bool ok,) = address(l).call(data(999e6, one(), 0)); // 金庫の請求より少なく借りた
        require(!ok && u.balanceOf(address(mo)) == 1e12, "short");
    }
}
