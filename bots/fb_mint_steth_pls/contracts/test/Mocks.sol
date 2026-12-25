// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// 偽の WPLS・Lido（口数で持つ・枠は 1 ブロックごとに戻る）・v2 の池。テストだけで使う。
contract MockWPLS {
    mapping(address => uint256) public balanceOf;

    function deposit() external payable { balanceOf[msg.sender] += msg.value; }

    function withdraw(uint256 a) external {
        balanceOf[msg.sender] -= a;
        (bool ok,) = msg.sender.call{value: a}("");
        require(ok);
    }

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }
}

contract MockLido {
    mapping(address => uint256) public sharesOf;
    uint256 public totalShares = 9e24;
    uint256 public pooled = 10e24 + 7;
    uint256 public left;
    uint256 public last;
    uint256 public constant PER_BLOCK = 23437500000000000000;

    constructor() { last = block.number; }

    function getCurrentStakeLimit() public view returns (uint256) { return left + (block.number - last) * PER_BLOCK; }

    function submit(address) external payable returns (uint256 s) {
        uint256 lim = getCurrentStakeLimit();
        require(msg.value <= lim, "STAKE_LIMIT");
        left = lim - msg.value;
        last = block.number;
        s = msg.value * totalShares / pooled;
        totalShares += s;
        pooled += msg.value;
        sharesOf[msg.sender] += s;
    }

    function balanceOf(address a) external view returns (uint256) { return sharesOf[a] * pooled / totalShares; }

    function transferShares(address to, uint256 s) external returns (uint256) {
        sharesOf[msg.sender] -= s;
        sharesOf[to] += s;
        return s * pooled / totalShares;
    }

    function seed(address to, uint256 amount) external { uint256 s = amount * totalShares / pooled; sharesOf[to] += s; totalShares += s; pooled += amount; }
}

interface ICallee { function uniswapV2Call(address, uint256, uint256, bytes calldata) external; }

contract MockPair {
    address public token0;
    address public token1;
    uint112 private r0;
    uint112 private r1;

    constructor(address a, address b) { token0 = a; token1 = b; }

    function bal(address t) private view returns (uint256) { return MockWPLS(payable(t)).balanceOf(address(this)); }

    function sync() external { r0 = uint112(bal(token0)); r1 = uint112(bal(token1)); }

    function getReserves() external view returns (uint112, uint112, uint32) { return (r0, r1, 0); }

    function swap(uint256 o0, uint256 o1, address to, bytes calldata data) external {
        require(o1 == 0 && o0 < r0);
        MockWPLS(payable(token0)).transfer(to, o0);
        if (data.length > 0) ICallee(to).uniswapV2Call(msg.sender, o0, o1, data);
        uint256 b0 = bal(token0);
        uint256 b1 = bal(token1);
        uint256 in1 = b1 > r1 ? b1 - r1 : 0;
        require(in1 > 0, "INPUT");
        require(b0 * 1000 * (b1 * 1000 - in1 * 3) >= uint256(r0) * r1 * 1e6, "K");
        r0 = uint112(b0);
        r1 = uint112(b1);
    }
}

contract Attacker {
    function poke(address c, bytes calldata d) external returns (bool ok) { (ok,) = c.call(d); }
}
