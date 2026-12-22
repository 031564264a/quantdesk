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

interface IPyth {
    struct Price {
        int64 price;
        uint64 conf;
        int32 expo;
        uint256 publishTime;
    }

    struct PriceFeed {
        bytes32 id;
        Price price;
        Price emaPrice;
    }

    function parsePriceFeedUpdates(bytes[] calldata d, bytes32[] calldata ids, uint64 a, uint64 b) external payable returns (PriceFeed[] memory);
}

/// 値段が line 以下なら、置いてある報酬を呼んだ人に払う。割れていなければ何も払わずに終わる（本物と同じ）。
contract MockUsdn {
    Token public wsteth;
    IPyth public pyth;
    int64 public line;
    uint256 public reward;

    constructor(Token w, IPyth p) {
        wsteth = w;
        pyth = p;
    }

    function set(int64 l, uint256 r) external {
        line = l;
        reward = r;
    }

    function liquidate(bytes calldata data) external {
        require(data.length > 0, "InvalidUpdateData");
        bytes[] memory d = new bytes[](1);
        d[0] = data;
        bytes32[] memory ids = new bytes32[](1);
        IPyth.PriceFeed[] memory f = pyth.parsePriceFeedUpdates(d, ids, 0, type(uint64).max);
        require(f[0].price.publishTime + 45 >= block.timestamp, "too old");
        if (f[0].price.price > line) return;
        uint256 r = reward;
        reward = 0;
        if (r > 0) wsteth.transfer(msg.sender, r);
    }
}

/// 1 wstETH = 1.25 WETH。
contract MockRouter {
    struct Params {
        address tokenIn;
        address tokenOut;
        uint24 fee;
        address recipient;
        uint256 amountIn;
        uint256 amountOutMinimum;
        uint160 sqrtPriceLimitX96;
    }

    function exactInputSingle(Params calldata p) external returns (uint256 out) {
        require(p.fee == 100, "fee");
        Token(p.tokenIn).transferFrom(msg.sender, address(this), p.amountIn);
        out = p.amountIn * 5 / 4;
        require(out >= p.amountOutMinimum);
        Token(p.tokenOut).transfer(p.recipient, out);
    }
}
