// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
    }

    function approve(address s, uint256 a) external returns (bool) {
        allowance[msg.sender][s] = a;
        return true;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }

    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        allowance[f][msg.sender] -= a;
        balanceOf[f] -= a;
        balanceOf[to] += a;
        return true;
    }
}

/// 本物と同じ：期限（unlock）から 4 週間たった人だけ追い出せて、0.25% が呼んだ人に届く。
contract MockLocker {
    Token public cvx;
    mapping(address => uint256) public amount;
    mapping(address => uint256) public unlock;

    event KickReward(address indexed _user, address indexed _kicked, uint256 _reward);

    constructor(Token c) {
        cvx = c;
    }

    function put(address u, uint256 a, uint256 t) external {
        amount[u] = a;
        unlock[u] = t;
    }

    /// 本物の balances(address)：追い出されると locked が減る。
    function balances(address u) external view returns (uint112, uint112, uint32) {
        return (uint112(amount[u]), uint112(amount[u]), 0);
    }

    function kickExpiredLocks(address u) external {
        uint256 a = amount[u];
        require(a > 0 && unlock[u] <= block.timestamp - 4 weeks, "no exp locks");
        amount[u] = 0;
        uint256 r = a * 25 / 10000;
        cvx.transfer(u, a - r);
        cvx.transfer(msg.sender, r);
        emit KickReward(msg.sender, u, r);
    }
}

/// 1 CVX = 0.0006 WETH。
contract MockCurve {
    Token public weth;
    Token public cvx;

    constructor(Token w, Token c) {
        weth = w;
        cvx = c;
    }

    function exchange(uint256 i, uint256 j, uint256 dx, uint256 minDy) external payable returns (uint256 dy) {
        require(i == 1 && j == 0);
        cvx.transferFrom(msg.sender, address(this), dx);
        dy = dx * 6 / 10000;
        require(dy >= minDy);
        weth.transfer(msg.sender, dy);
    }
}

contract Multicall {
    struct Call {
        address target;
        bytes data;
    }

    struct Res {
        bool ok;
        bytes data;
    }

    function tryAggregate(bool, Call[] calldata c) external returns (Res[] memory r) {
        r = new Res[](c.length);
        for (uint256 i; i < c.length; i++) (r[i].ok, r[i].data) = c[i].target.call(c[i].data);
    }
}
