// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// tests/test_fb_liq_silo2_arb.py が anvil に置く、偽の Morpho・Silo の窓口・v3・Curve・Pendle（本番では使わない）。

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

    function token0() external view returns (address) {
        return address(a);
    }

    function token1() external view returns (address) {
        return address(b);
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
