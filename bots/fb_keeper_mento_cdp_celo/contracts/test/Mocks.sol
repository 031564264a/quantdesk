// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

contract Token {
    mapping(address => uint256) public balanceOf;
    function mint(address to, uint256 a) external { balanceOf[to] += a; }
    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }
}

interface ICallback {
    function uniswapV3SwapCallback(int256 a, int256 b, bytes calldata d) external;
}

/// FPMM のまね：外貨 1 枚 ＝ price USDm（1e18）。空なら断る。short を立てると、受け取る USDm を一部しか使わない（残りを返す）。
contract MockFpmm {
    address public token0;
    address public token1;
    uint256 public price;
    bool public short_;
    constructor(address a, address b, uint256 p) { token0 = a; token1 = b; price = p; }
    function setShort(bool s) external { short_ = s; }
    function getAmountOut(uint256 a, address) external view returns (uint256) { return a * 1e18 / price; }
    function swap(uint256, uint256 out1, address to, bytes calldata) external {
        Token(token1).transfer(to, out1);
        if (short_) Token(token0).transfer(to, 1);
    }
}

contract MockStrategy {
    uint256 public amount;
    function set(uint256 a) external { amount = a; }
    function rebalance(address pool) external {
        require(amount > 0, "cooldown");
        Token(MockFpmm(pool).token1()).transfer(pool, amount);
        amount = 0;
    }
}

/// Uniswap v3 のまね：token0 を 1 枚渡すと token1 が rate（1e18 分の）枚。渡す量・受け取る量のどちらの指定も受ける。
contract MockV3 {
    address public token0;
    address public token1;
    uint256 public rate;
    constructor(address a, address b, uint256 r) { token0 = a; token1 = b; rate = r; }
    function setRate(uint256 r) external { rate = r; }
    function swap(address to, bool z, int256 amount, uint160, bytes calldata d) external returns (int256 a0, int256 a1) {
        uint256 inn; uint256 out;
        if (amount > 0) { inn = uint256(amount); out = z ? inn * rate / 1e18 : inn * 1e18 / rate; }
        else { out = uint256(-amount); inn = (z ? out * 1e18 / rate : out * rate / 1e18) + 1; }
        address tin = z ? token0 : token1;
        Token(z ? token1 : token0).transfer(to, out);
        (a0, a1) = z ? (int256(inn), -int256(out)) : (-int256(out), int256(inn));
        uint256 had = Token(tin).balanceOf(address(this));
        ICallback(msg.sender).uniswapV3SwapCallback(a0, a1, d);
        require(Token(tin).balanceOf(address(this)) >= had + inn, "IIA");
    }
    function poke(address bot, bytes calldata d) external { ICallback(bot).uniswapV3SwapCallback(1, 0, d); }
}
