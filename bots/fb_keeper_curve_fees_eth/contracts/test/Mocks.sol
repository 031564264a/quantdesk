// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// テスト用のまね（本番では使わない）。
contract Token {
    mapping(address => uint256) public balanceOf;
    uint256 public immutable decimals;

    event Transfer(address indexed from, address indexed to, uint256 value);

    constructor(uint256 d) {
        decimals = d;
    }

    function mint(address to, uint256 v) external {
        balanceOf[to] += v;
        emit Transfer(address(0), to, v);
    }

    function transfer(address to, uint256 v) external returns (bool) {
        balanceOf[msg.sender] -= v;
        balanceOf[to] += v;
        emit Transfer(msg.sender, to, v);
        return true;
    }
}

// 本物の FeeCollector と同じ決まり：時期が違えば断る、コインは番地の小さい順、報酬は割合分、残りは burner へ
contract MockCollector {
    uint256 public epoch = 2;
    uint256 public rate;
    address public immutable burner;

    constructor(address b) {
        burner = b;
    }

    function set(uint256 e, uint256 r) external {
        epoch = e;
        rate = r;
    }

    function fee(uint256 e) external view returns (uint256) {
        return e == epoch ? rate : 0;
    }

    function collect(address[] calldata coins, address receiver) external {
        require(epoch == 2, "Wrong Epoch");
        for (uint256 i; i < coins.length; ++i) {
            require(i == 0 || coins[i] > coins[i - 1], "Coins not sorted");
            uint256 all = Token(coins[i]).balanceOf(address(this));
            uint256 cut = all * rate / 1e18;
            Token(coins[i]).transfer(receiver, cut);
            Token(coins[i]).transfer(burner, all - cut);
        }
    }
}

contract MockPool {
    address[2] public coins;
    address public immutable to;
    uint256[2] public admin_balances;
    bool public closed;

    constructor(address a, address b, address t) {
        coins = [a, b];
        to = t;
    }

    function set(uint256 a, uint256 b) external {
        admin_balances = [a, b];
    }

    function close(bool c) external {
        closed = c;
    }

    function withdraw_admin_fees() external {
        require(!closed, "closed");
        for (uint256 i; i < 2; ++i) {
            uint256 v = admin_balances[i];
            admin_balances[i] = 0;
            if (v > 0) Token(coins[i]).transfer(to, v);
        }
    }
}

contract MockPrice {
    uint160 public sqrt;

    constructor(uint160 s) {
        sqrt = s;
    }

    function slot0() external view returns (uint160, int24, uint16, uint16, uint16, uint8, bool) {
        return (sqrt, 0, 0, 0, 0, 0, true);
    }
}

contract Multicall {
    struct Call {
        address target;
        bytes data;
    }

    struct Result {
        bool ok;
        bytes ret;
    }

    function tryAggregate(bool, Call[] calldata calls) external returns (Result[] memory out) {
        out = new Result[](calls.length);
        for (uint256 i; i < calls.length; ++i) (out[i].ok, out[i].ret) = calls[i].target.call(calls[i].data);
    }
}
