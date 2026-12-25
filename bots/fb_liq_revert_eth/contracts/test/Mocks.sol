// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// tests/test_fb_liq_revert.py が anvil に置く、偽の Morpho・Revert Lend の金庫・v3 のプール（本番では使わない）。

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

interface ICallbacks {
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external;
    function uniswapV3SwapCallback(int256 a0, int256 a1, bytes calldata data) external;
}

contract Morpho {
    function flashLoan(address t, uint256 v, bytes calldata data) external {
        Token(t).transfer(msg.sender, v);
        ICallbacks(msg.sender).onMorphoFlashLoan(v, data);
        Token(t).transferFrom(msg.sender, address(this), v);
    }
}

/// cost（USDC）を引き取り、LP の中身（give0・give1）を渡す。cost が 0 なら健全
contract Vault {
    struct LiquidateParams {
        uint256 tokenId;
        uint256 amount0Min;
        uint256 amount1Min;
        address recipient;
        bytes permitData;
        uint256 deadline;
    }

    Token t0;
    Token t1;
    Token usdc;
    uint256 cost;
    uint256 give0;
    uint256 give1;

    error NotLiquidatable();

    constructor(Token a, Token b, Token u) {
        (t0, t1, usdc) = (a, b, u);
    }

    function set(uint256 c, uint256 a, uint256 b) external {
        (cost, give0, give1) = (c, a, b);
    }

    function liquidate(LiquidateParams calldata p) external returns (uint256, uint256) {
        if (cost == 0) revert NotLiquidatable();
        require(block.timestamp <= p.deadline && p.tokenId == 6, "bad");
        usdc.transferFrom(msg.sender, address(this), cost);
        cost = 0;
        t0.transfer(p.recipient, give0);
        t1.transfer(p.recipient, give1);
        return (give0, give1);
    }
}

/// 1 対 1 × 0.999 で全量を替える。売る量が 0 なら、本物と同じ "AS" で断る
contract Pool {
    address public token0;
    address public token1;

    constructor(address a, address b) {
        (token0, token1) = a < b ? (a, b) : (b, a);
    }

    function swap(address to, bool z, int256 amt, uint160, bytes calldata data) external returns (int256 x, int256 y) {
        require(amt != 0, "AS");
        uint256 v = uint256(amt);
        (Token i, Token o) = z ? (Token(token0), Token(token1)) : (Token(token1), Token(token0));
        o.transfer(to, v * 9990 / 10000);
        uint256 pre = i.balanceOf(address(this));
        (x, y) = z ? (int256(v), -int256(v * 9990 / 10000)) : (-int256(v * 9990 / 10000), int256(v));
        ICallbacks(msg.sender).uniswapV3SwapCallback(x, y, data);
        require(i.balanceOf(address(this)) == pre + v, "IIA");
    }
}
