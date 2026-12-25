// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// テスト用のまね（本番では使わない）。tests/test_fb_redeem_jarvis_poly.py が anvil の、設定に書いてある実際の番地に置く。

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function set(address to, uint256 a) external {
        balanceOf[to] = a;
    }

    function burnFrom(address f, uint256 a) external {
        balanceOf[f] -= a;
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

interface ICallee {
    function uniswapV2Call(address, uint256, uint256, bytes calldata) external;
}

// Uniswap v2 型の組。先に渡し、呼び返しの後に掛け算の式（手数料 0.3%）を確かめる
contract Pair {
    Token public token0;
    Token public token1;
    uint112 r0;
    uint112 r1;

    function init(address a, address b) external {
        token0 = Token(a);
        token1 = Token(b);
        sync();
    }

    function sync() public {
        r0 = uint112(token0.balanceOf(address(this)));
        r1 = uint112(token1.balanceOf(address(this)));
    }

    function getReserves() external view returns (uint112, uint112, uint32) {
        return (r0, r1, 1);
    }

    function swap(uint256 o0, uint256 o1, address to, bytes calldata data) external {
        if (o0 > 0) token0.transfer(to, o0);
        if (o1 > 0) token1.transfer(to, o1);
        if (data.length > 0) ICallee(to).uniswapV2Call(msg.sender, o0, o1, data);
        uint256 b0 = token0.balanceOf(address(this));
        uint256 b1 = token1.balanceOf(address(this));
        uint256 i0 = b0 > r0 - o0 ? b0 - (r0 - o0) : 0;
        uint256 i1 = b1 > r1 - o1 ? b1 - (r1 - o1) : 0;
        require(i0 > 0 || i1 > 0, "INSUFFICIENT_INPUT_AMOUNT");
        require((b0 * 1000 - i0 * 3) * (b1 * 1000 - i1 * 3) >= uint256(r0) * r1 * 1e6, "K");
        sync();
    }
}

// Curve の 2 枚の池（どちらも 18 桁）。get_dy の整数の計算は本物と同じ
contract Curve {
    Token[2] public coins;
    uint256 public A;
    uint256 public fee;

    function init(address a, address b, uint256 amp, uint256 f) external {
        coins[0] = Token(a);
        coins[1] = Token(b);
        A = amp;
        fee = f;
    }

    function balances(uint256 i) public view returns (uint256) {
        return coins[i].balanceOf(address(this));
    }

    function get_dy(int128 i, int128 j, uint256 dx) public view returns (uint256) {
        uint256 x0 = balances(uint128(i));
        uint256 y0 = balances(uint128(j));
        uint256 ann = A * 2;
        uint256 s = x0 + y0;
        uint256 d = s;
        for (uint256 k; k < 255; ++k) {
            uint256 p = d * d / (y0 * 2) * d / (x0 * 2);
            uint256 prev = d;
            d = (ann * s + p * 2) * d / ((ann - 1) * d + 3 * p);
            if ((d > prev ? d - prev : prev - d) <= 1) break;
        }
        uint256 x = x0 + dx;
        uint256 c = d * d / (x * 2) * d / (ann * 2);
        uint256 y = d;
        for (uint256 k; k < 255; ++k) {
            uint256 prev = y;
            y = (y * y + c) / (2 * y + x + d / ann - d);
            if ((y > prev ? y - prev : prev - y) <= 1) break;
        }
        uint256 o = y0 - y - 1;
        return o - o * fee / 1e10;
    }

    function exchange(int128 i, int128 j, uint256 dx, uint256 min) external returns (uint256 o) {
        o = get_dy(i, j, dx);
        require(o >= min, "slippage");
        coins[uint128(i)].transferFrom(msg.sender, address(this), dx);
        coins[uint128(j)].transfer(msg.sender, o);
    }
}

// Jarvis の公式の口。jJPY を焼いて USDC.e を為替の値段（手数料を引いた後）で渡す
contract Jarvis {
    struct RedeemParams {
        uint256 numTokens;
        uint256 minCollateral;
        uint256 expiration;
        address recipient;
    }

    struct Values {
        uint256 a;
        uint256 b;
        uint256 c;
        uint256 d;
    }

    event Redeemed(address indexed user, Values v, address recipient);

    Token public usdc;
    Token public syn;
    uint256 public totalSyntheticTokens;
    uint256 public price;       // 1e18 枚で USDC.e いくつ × 1e6
    bool public frozen;
    bytes32 topic;

    function init(address u, address s, uint256 total, uint256 p, bytes32 t) external {
        usdc = Token(u);
        syn = Token(s);
        totalSyntheticTokens = total;
        price = p;
        topic = t;
    }

    function setFrozen(bool f) external {
        frozen = f;
    }

    function getRedeemTradeInfo(uint256 n) public view returns (uint256, uint256) {
        require(n <= totalSyntheticTokens, "left");
        return (n * price / 1e24, 0);
    }

    function redeem(RedeemParams calldata p) external returns (uint256 out, uint256) {
        require(!frozen, "frozen");
        require(p.expiration >= block.timestamp, "expired");
        (out,) = getRedeemTradeInfo(p.numTokens);
        require(out >= p.minCollateral, "min");
        syn.transferFrom(msg.sender, address(this), p.numTokens);
        syn.burnFrom(address(this), p.numTokens);
        totalSyntheticTokens -= p.numTokens;
        usdc.transfer(p.recipient, out);
        bytes32 t = topic;
        uint256 n = p.numTokens;
        assembly {
            mstore(0, n)
            log2(0, 32, t, caller())
        }
    }
}

contract V3 {
    uint160 s;

    function set(uint160 v) external {
        s = v;
    }

    function slot0() external view returns (uint160, int24, uint16, uint16, uint16, uint8, bool) {
        return (s, 0, 0, 0, 0, 0, true);
    }
}

contract Multicall {
    struct Call {
        address target;
        bytes callData;
    }

    struct Result {
        bool success;
        bytes returnData;
    }

    function getBlockNumber() external view returns (uint256) {
        return block.number;
    }

    function tryAggregate(bool, Call[] calldata c) external returns (Result[] memory r) {
        r = new Result[](c.length);
        for (uint256 i; i < c.length; ++i) (r[i].success, r[i].returnData) = c[i].target.call(c[i].callData);
    }
}
