// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// tests/test_fb_liq_silo3_xdc.py 用のまね。MockSilo は 1 つで借入の側・担保の持ち分・hook・値段の係を兼ねる（返せる上限は比率を 55% に戻す分まで＝本物の maxLiquidation と同じ値になる式）。プールは流動性が一定の Uniswap v3 の式で、受け取る量の指定（負の amount）だけ。

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
    }

    function approve(address s, uint256 a) external returns (bool) {
        require(a == 0 || allowance[msg.sender][s] == 0, "usdt-approve");
        allowance[msg.sender][s] = a;
        return true;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }

    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        require(allowance[f][msg.sender] >= a, "transferFrom reverted");
        allowance[f][msg.sender] -= a;
        balanceOf[f] -= a;
        balanceOf[to] += a;
        return true;
    }
}

interface IFlashCb {
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external;
}

contract MockMorpho {
    function flashLoan(address token, uint256 a, bytes calldata data) external {
        Token(token).transfer(msg.sender, a);
        IFlashCb(msg.sender).onMorphoFlashLoan(a, data);
        Token(token).transferFrom(msg.sender, address(this), a);
    }
}

contract MockSilo {
    Token public coll;
    Token public debt;
    uint256 public px; // WXDC 1 枚の値段（18 桁）
    bool public open = true;
    mapping(address => uint256) public balanceOf; // 担保の持ち分（量の 1000 倍）
    mapping(address => uint256) public maxRepay;

    event LiquidationCall(address indexed liquidator, address indexed silo, address indexed borrower, uint256 repaid, uint256 seized, bool receiveSToken);

    error NotOpen();
    error UserIsSolvent();

    constructor(Token c, Token d) {
        (coll, debt) = (c, d);
    }

    function set(uint256 p) external {
        px = p;
    }

    function setOpen(bool x) external {
        open = x;
    }

    function put(address u, uint256 d, uint256 c) external {
        maxRepay[u] = d;
        balanceOf[u] = c * 1000;
    }

    function quote(uint256 a, address) external view returns (uint256) {
        return a * px / 1e18;
    }

    function value(address u) public view returns (uint256) {
        return balanceOf[u] / 1000 * px / 1e30; // USDC（6 桁）
    }

    function isSolvent(address u) public view returns (bool) {
        return maxRepay[u] <= value(u) * 60 / 100;
    }

    function maxLiquidation(address u) public view returns (uint256 c, uint256 d, bool s) {
        if (isSolvent(u)) return (0, 0, false);
        d = (maxRepay[u] - value(u) * 55 / 100) * 10000 / (10000 - 5885);
        if (d > maxRepay[u]) d = maxRepay[u];
        c = d * 107 / 100 * 1e30 / px;
        s = true;
    }

    function liquidationCall(address c, address d, address u, uint256 maxDebt, bool receiveS) external returns (uint256 seized, uint256 repaid) {
        if (!open) revert NotOpen();
        if (isSolvent(u)) revert UserIsSolvent();
        require(c == address(coll) && d == address(debt) && !receiveS, "bad args");
        (, repaid,) = maxLiquidation(u);
        if (maxDebt < repaid) repaid = maxDebt;
        seized = repaid * 107 / 100 * 1e30 / px;
        debt.transferFrom(msg.sender, address(this), repaid);
        maxRepay[u] -= repaid;
        balanceOf[u] -= seized * 1000;
        coll.transfer(msg.sender, seized);
        emit LiquidationCall(msg.sender, address(this), u, repaid, seized, false);
    }
}

interface IV3Cb {
    function uniswapV3SwapCallback(int256, int256, bytes calldata) external;
}

/// token0（WXDC）を受け取り token1（USDC）を出す。流動性 L は一定。
contract MockPool {
    uint256 constant Q96 = 2 ** 96;
    address public token0;
    address public token1;
    uint160 public sqrtP;
    uint128 public liquidity;
    uint256 public fee;

    constructor(address a, address b, uint160 s, uint128 l, uint256 f) {
        require(a < b, "order");
        (token0, token1, sqrtP, liquidity, fee) = (a, b, s, l, f);
    }

    function slot0() external view returns (uint160, int24, uint16, uint16, uint16, uint32, bool) {
        return (sqrtP, 0, 0, 0, 0, 0, true);
    }

    /// USDC を out だけ出すのに要る WXDC（手数料込み）。値段も動かす。
    function take(address to, uint256 out) public returns (uint256 pay) {
        uint256 s = sqrtP;
        uint256 n = s - out * Q96 / liquidity - 1;
        pay = (uint256(liquidity) * Q96 / n - uint256(liquidity) * Q96 / s) * 1e6 / (1e6 - fee) + 1;
        sqrtP = uint160(n);
        Token(token1).transfer(to, out);
    }

    function swap(address to, bool z, int256 amt, uint160 lim, bytes calldata data) external returns (int256 a0, int256 a1) {
        require(z && amt < 0 && lim > 0, "only exact out");
        uint256 b = Token(token0).balanceOf(address(this));
        uint256 pay = take(to, uint256(-amt));
        (a0, a1) = (int256(pay), amt);
        IV3Cb(msg.sender).uniswapV3SwapCallback(a0, a1, data);
        require(Token(token0).balanceOf(address(this)) >= b + pay, "IIA");
    }
}

struct OutParams {
    address tokenIn;
    address tokenOut;
    uint24 fee;
    address recipient;
    uint256 deadline;
    uint256 amountOut;
    uint256 amountInMaximum;
    uint160 sqrtPriceLimitX96;
}

/// XSwap のルーターの形：呼んだ人から承認の分だけ引き落とす。
contract MockRouter {
    MockPool public pool;

    constructor(MockPool p) {
        pool = p;
    }

    function exactOutputSingle(OutParams calldata p) external returns (uint256 pay) {
        require(block.timestamp <= p.deadline && p.tokenIn == pool.token0() && p.tokenOut == pool.token1() && p.fee == pool.fee(), "bad params");
        pay = pool.take(p.recipient, p.amountOut);
        require(pay <= p.amountInMaximum, "Too much requested");
        Token(p.tokenIn).transferFrom(msg.sender, address(pool), pay);
    }
}

contract Factory {
    mapping(bytes32 => address) private p;

    function add(address a, address b, uint24 f, address x) external {
        p[keccak256(abi.encode(a, b, f))] = x;
        p[keccak256(abi.encode(b, a, f))] = x;
    }

    function getPool(address a, address b, uint24 f) external view returns (address) {
        return p[keccak256(abi.encode(a, b, f))];
    }
}
