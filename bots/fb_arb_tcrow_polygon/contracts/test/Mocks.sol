// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
// テスト用のまね（本番では使わない）。確認済みの呼び手だけを通すペア・公開の窓口（手数料 1%）・Morpho の flashLoan・v3 のプールを写す。

contract Token {
    mapping(address => uint256) public balanceOf;

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
    }

    function burn(address from, uint256 a) external {
        balanceOf[from] -= a;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }

    mapping(address => mapping(address => uint256)) public allowance;

    function approve(address s, uint256 a) external returns (bool) {
        allowance[msg.sender][s] = a;
        return true;
    }

    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        allowance[f][msg.sender] -= a;
        balanceOf[f] -= a;
        balanceOf[to] += a;
        return true;
    }
}

contract MockPair {
    address public token0;
    address public token1;
    uint256 public feeBps;
    address public only; // 0 でなければ、この呼び手だけ
    uint112 r0;
    uint112 r1;

    constructor(address a, address b, uint256 f) {
        (token0, token1) = a < b ? (a, b) : (b, a);
        feeBps = f;
    }

    function setOnly(address o) external {
        only = o;
    }

    function sync() external {
        r0 = uint112(Token(token0).balanceOf(address(this)));
        r1 = uint112(Token(token1).balanceOf(address(this)));
    }

    function getReserves() external view returns (uint112, uint112, uint32) {
        return (r0, r1, 0);
    }

    function swap(uint256 o0, uint256 o1, address to, bytes calldata) external {
        require(only == address(0) || msg.sender == only, "UniswapV2: caller is not verified");
        if (o0 > 0) Token(token0).transfer(to, o0);
        if (o1 > 0) Token(token1).transfer(to, o1);
        uint256 b0 = Token(token0).balanceOf(address(this));
        uint256 b1 = Token(token1).balanceOf(address(this));
        uint256 i0 = b0 > r0 - o0 ? b0 - (r0 - o0) : 0;
        uint256 i1 = b1 > r1 - o1 ? b1 - (r1 - o1) : 0;
        require((b0 * 10000 - i0 * feeBps) * (b1 * 10000 - i1 * feeBps) >= uint256(r0) * r1 * 1e8, "UniswapV2: K");
        (r0, r1) = (uint112(b0), uint112(b1));
    }
}

/// 公開の窓口：関数の番号は本物と同じ 0xf334ebdb（fallback で受ける）。1% を引いてペアで交換し、買った量の 0.1% を引いて渡す。
contract MockGate {
    struct GateSwap {
        address tokenIn;
        address tokenOut;
        address to;
        uint256 amountIn;
        uint256 dexId;
        bytes data;
        uint256 a;
        uint256 b;
        uint256 c;
    }

    MockPair pair;

    constructor(address p) {
        pair = MockPair(p);
    }

    fallback() external {
        require(msg.sig == 0xf334ebdb, "sig");
        GateSwap memory g = abi.decode(msg.data[4:], (GateSwap));
        bytes memory d = g.data;
        uint256 inner;
        bytes4 s;
        assembly {
            s := mload(add(d, 32))
            inner := mload(add(d, 36))
        }
        require(s == 0x38ed1739 && inner == g.amountIn - g.amountIn / 100 && g.dexId == 39 && g.c == 1, "args");
        Token(g.tokenIn).transferFrom(msg.sender, address(this), g.amountIn);
        (uint112 r0, uint112 r1,) = pair.getReserves();
        bool z = g.tokenIn < g.tokenOut;
        (uint256 rI, uint256 rO) = z ? (uint256(r0), uint256(r1)) : (uint256(r1), uint256(r0));
        uint256 out = inner * rO / (rI + inner);
        Token(g.tokenIn).transfer(address(pair), inner);
        pair.swap(z ? 0 : out, z ? out : 0, address(this), "");
        Token(g.tokenOut).transfer(g.to, out - out / 1000);
    }
}

interface IFlashCb {
    function onMorphoFlashLoan(uint256, bytes calldata) external;
}

contract MockMorpho {
    function flashLoan(address t, uint256 a, bytes calldata d) external {
        Token(t).transfer(msg.sender, a);
        IFlashCb(msg.sender).onMorphoFlashLoan(a, d);
        Token(t).transferFrom(msg.sender, address(this), a);
    }

    function poke(address to, bytes calldata d) external {
        IFlashCb(to).onMorphoFlashLoan(1, d);
    }
}

interface ISwapCb {
    function uniswapV3SwapCallback(int256, int256, bytes calldata) external;
}

/// 値段が動かない v3 のプール（USDT → WPOL だけ。手数料 0.05%）。
contract MockV3 {
    address usdt;
    address w;
    uint160 public sqrtP;

    constructor(address u, address w_, uint160 s) {
        (usdt, w, sqrtP) = (u, w_, s);
    }

    function setSqrt(uint160 s) external {
        sqrtP = s;
    }

    function slot0() external view returns (uint160, int24) {
        return (sqrtP, 0);
    }

    function swap(address to, bool z, int256 a, uint160, bytes calldata) external returns (int256, int256) {
        uint256 x = uint256(a) - uint256(a) * 500 / 1e6;
        uint256 out = (x << 96) / sqrtP * (1 << 96) / sqrtP;
        Token(w).transfer(to, out);
        uint256 b = Token(usdt).balanceOf(address(this));
        ISwapCb(msg.sender).uniswapV3SwapCallback(z ? a : -int256(out), z ? -int256(out) : a, "");
        require(Token(usdt).balanceOf(address(this)) >= b + uint256(a), "IIA");
        return (0, 0);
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

    function tryAggregate(bool, Call[] calldata c) external returns (Result[] memory r) {
        r = new Result[](c.length);
        for (uint256 i = 0; i < c.length; i++) (r[i].ok, r[i].ret) = c[i].target.call(c[i].data);
    }
}
