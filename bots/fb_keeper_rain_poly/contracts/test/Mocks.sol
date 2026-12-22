// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// テスト用のまね：送るたびに 1% 引かれ、残高が一斉に増える RAIN、1 日 1 回の処理、V2 型のプール。
contract Token {
    mapping(address => uint256) internal g;
    uint256 public mul = 1e18; // 残高 = g * mul / 1e18
    uint256 public fee; // 百分率

    constructor(uint256 f) {
        fee = f;
    }

    function balanceOf(address a) public view returns (uint256) {
        return g[a] * mul / 1e18;
    }

    function mint(address a, uint256 v) external {
        g[a] += v * 1e18 / mul;
    }

    function grow(uint256 ppm) external {
        mul += mul * ppm / 1e6;
    }

    function transfer(address to, uint256 v) external returns (bool) {
        uint256 x = v == balanceOf(msg.sender) ? g[msg.sender] : v * 1e18 / mul;
        g[msg.sender] -= x;
        g[to] += x * (100 - fee) / 100;
        return true;
    }
}

contract Epoch {
    Token public rain;
    uint256 public next;
    uint256 public ppm;

    constructor(address r, uint256 n, uint256 p) {
        rain = Token(r);
        next = n;
        ppm = p;
    }

    fallback() external {
        require(msg.sig == 0xad8f5008 && block.timestamp >= next);
        next += 86400;
        rain.grow(ppm);
        rain.transfer(msg.sender, 1e16);
    }
}

contract Pair {
    address public token0;
    address public token1;
    uint112 r0;
    uint112 r1;
    bool public broken;

    constructor(address a, address b) {
        (token0, token1) = (a, b);
    }

    function sync() public {
        r0 = uint112(Token(token0).balanceOf(address(this)));
        r1 = uint112(Token(token1).balanceOf(address(this)));
    }

    function setBroken() external {
        broken = true;
    }

    function getReserves() external view returns (uint112, uint112, uint32) {
        return (r0, r1, 0);
    }

    function swap(uint256 o0, uint256 o1, address to, bytes calldata) external {
        require(!broken && (o0 > 0 || o1 > 0));
        uint256 k = uint256(r0) * r1 * 1e6;
        if (o0 > 0) Token(token0).transfer(to, o0);
        if (o1 > 0) Token(token1).transfer(to, o1);
        uint256 b0 = Token(token0).balanceOf(address(this));
        uint256 b1 = Token(token1).balanceOf(address(this));
        uint256 in0 = b0 + o0 > r0 ? b0 + o0 - r0 : 0;
        uint256 in1 = b1 + o1 > r1 ? b1 + o1 - r1 : 0;
        require((b0 * 1000 - in0 * 3) * (b1 * 1000 - in1 * 3) >= k, "K");
        sync();
    }
}
