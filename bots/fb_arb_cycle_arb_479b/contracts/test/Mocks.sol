// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// tests/test_fb_arb_cycle_*.py が手元の EVM に置く、トークン・貸し手・プールのまね（本番では使わない）。

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    uint8 public decimals;

    constructor(uint8 d) {
        decimals = d;
    }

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

interface IMorphoCb {
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external;
}

/// Morpho Blue の flashLoan のまね（手数料なし。貸して、呼び戻して、引き取る）。
contract MockMorpho {
    event FlashLoan(address indexed caller, address indexed token, uint256 assets);

    function flashLoan(address token, uint256 assets, bytes calldata data) external {
        emit FlashLoan(msg.sender, token, assets);
        Token(token).transfer(msg.sender, assets);
        IMorphoCb(msg.sender).onMorphoFlashLoan(assets, data);
        Token(token).transferFrom(msg.sender, address(this), assets);
    }
}

/// Uniswap v2 型のペアのまね（0.3%）。
contract MockPair {
    address public token0;
    address public token1;
    uint256 private r0;
    uint256 private r1;

    event Swap(address indexed sender, uint256 amount0In, uint256 amount1In, uint256 amount0Out, uint256 amount1Out, address indexed to);

    constructor(address a, address b) {
        (token0, token1) = a < b ? (a, b) : (b, a);
    }

    function getReserves() public view returns (uint112, uint112, uint32) {
        return (uint112(r0), uint112(r1), 0);
    }

    function sync() external {
        r0 = Token(token0).balanceOf(address(this));
        r1 = Token(token1).balanceOf(address(this));
    }

    function swap(uint256 o0, uint256 o1, address to, bytes calldata) external {
        if (o0 > 0) Token(token0).transfer(to, o0);
        if (o1 > 0) Token(token1).transfer(to, o1);
        uint256 b0 = Token(token0).balanceOf(address(this));
        uint256 b1 = Token(token1).balanceOf(address(this));
        uint256 in0 = b0 > r0 - o0 ? b0 - (r0 - o0) : 0;
        uint256 in1 = b1 > r1 - o1 ? b1 - (r1 - o1) : 0;
        require((b0 * 1000 - in0 * 3) * (b1 * 1000 - in1 * 3) >= r0 * r1 * 1000000, "K");
        r0 = b0;
        r1 = b1;
        emit Swap(msg.sender, in0, in1, o0, o1, to);
    }
}

interface ICLCb {
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata data) external;
    function algebraSwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata data) external;
    function pancakeV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata data) external;
}

/// 集中流動性プールのまね：決まった比率（token0 1 個 = rate/1e18 個の token1）で全量を替える。
/// cb は呼び戻しの名前（0 = Uniswap v3、1 = Algebra、2 = Pancake v3）。
contract MockCLPool {
    address public token0;
    address public token1;
    uint256 public rate;
    uint8 public cb;

    event Swap(address indexed sender, address indexed recipient, int256 amount0, int256 amount1, uint160 sqrtPriceX96, uint128 liquidity, int24 tick);

    constructor(address a, address b, uint256 rateAtoB, uint8 cb_) {
        if (a < b) {
            (token0, token1, rate) = (a, b, rateAtoB);
        } else {
            (token0, token1, rate) = (b, a, 1e36 / rateAtoB);
        }
        cb = cb_;
    }

    function setRate(uint256 r) external {
        rate = r;
    }

    function _back(int256 a0, int256 a1, bytes calldata data) private {
        if (cb == 0) ICLCb(msg.sender).uniswapV3SwapCallback(a0, a1, data);
        else if (cb == 1) ICLCb(msg.sender).algebraSwapCallback(a0, a1, data);
        else ICLCb(msg.sender).pancakeV3SwapCallback(a0, a1, data);
    }

    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1)
    {
        uint256 amtIn = uint256(amountSpecified);
        if (zeroForOne) {
            uint256 out = amtIn * rate / 1e18;
            Token(token1).transfer(recipient, out);
            (amount0, amount1) = (int256(amtIn), -int256(out));
            uint256 b = Token(token0).balanceOf(address(this));
            _back(amount0, amount1, data);
            require(Token(token0).balanceOf(address(this)) >= b + amtIn, "IIA");
        } else {
            uint256 out = amtIn * 1e18 / rate;
            Token(token0).transfer(recipient, out);
            (amount0, amount1) = (-int256(out), int256(amtIn));
            uint256 b = Token(token1).balanceOf(address(this));
            _back(amount0, amount1, data);
            require(Token(token1).balanceOf(address(this)) >= b + amtIn, "IIA");
        }
        emit Swap(msg.sender, recipient, amount0, amount1, 0, 0, 0);
    }
}

/// まねる相手のまね：Morpho で借りて、プールを順に回って返す（証拠の取引の受領書を作るために使う）。
contract MockEarner {
    address public morpho;

    constructor(address m) {
        morpho = m;
    }

    function go(address token, uint256 amount, address[] calldata pools, address[] calldata outs) external {
        MockMorpho(morpho).flashLoan(token, amount, abi.encode(token, pools, outs));
    }

    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external {
        (address token, address[] memory pools, address[] memory outs) = abi.decode(data, (address, address[], address[]));
        address tin = token;
        uint256 amt = assets;
        for (uint256 i = 0; i < pools.length; i++) {
            uint256 b = Token(outs[i]).balanceOf(address(this));
            cur = tin;
            MockCLPool(pools[i]).swap(address(this), tin < outs[i], int256(amt), 0, "");
            amt = Token(outs[i]).balanceOf(address(this)) - b;
            tin = outs[i];
        }
        Token(token).approve(morpho, assets);
    }

    address private cur;

    function uniswapV3SwapCallback(int256 a0, int256 a1, bytes calldata) external {
        Token(cur).transfer(msg.sender, a0 > 0 ? uint256(a0) : uint256(a1));
    }
}

/// Multicall3 の tryAggregate のまね（単位のふるいが使う）。
contract MockMulticall {
    struct Call {
        address target;
        bytes callData;
    }

    struct Result {
        bool success;
        bytes returnData;
    }

    function tryAggregate(bool requireSuccess, Call[] calldata calls) external returns (Result[] memory r) {
        r = new Result[](calls.length);
        for (uint256 i = 0; i < calls.length; i++) {
            (r[i].success, r[i].returnData) = calls[i].target.call(calls[i].callData);
            require(r[i].success || !requireSuccess, "mc");
        }
    }
}
