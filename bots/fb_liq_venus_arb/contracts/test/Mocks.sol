// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// tests/test_fb_liq_venus_zksync.py が anvil に置く、Venus（Isolated Pools 型）の市場・flash を貸すプール・売り場のまね（本番では使わない）。
// Token・MockCLPool・MockPancakePool・MockSyncVault・MockSyncPool は bots/fb_liq_aave3_zksync/contracts/test/Mocks.sol の写し。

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

interface ICLCb {
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata data) external;
}

/// 集中流動性プールのまね：決まった比率（token0 1 個 = rate/1e18 個の token1）で全量を替える。
contract MockCLPool {
    address public token0;
    address public token1;
    uint256 public rate;

    constructor(address a, address b, uint256 rateAtoB) {
        if (a < b) {
            (token0, token1, rate) = (a, b, rateAtoB);
        } else {
            (token0, token1, rate) = (b, a, 1e36 / rateAtoB);
        }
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
            ICLCb(msg.sender).uniswapV3SwapCallback(amount0, amount1, data);
            require(Token(token0).balanceOf(address(this)) >= b + amtIn, "IIA");
        } else {
            uint256 out = amtIn * 1e18 / rate;
            Token(token0).transfer(recipient, out);
            (amount0, amount1) = (-int256(out), int256(amtIn));
            uint256 b = Token(token1).balanceOf(address(this));
            ICLCb(msg.sender).uniswapV3SwapCallback(amount0, amount1, data);
            require(Token(token1).balanceOf(address(this)) >= b + amtIn, "IIA");
        }
    }
}

interface IPancakeCb {
    function pancakeV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata data) external;
}

/// PancakeSwap v3 のプールのまね（コールバックの名前だけ違う）：決まった比率（token0 1 個 = rate/1e18 個の token1）で全量を替える。
contract MockPancakePool {
    address public token0;
    address public token1;
    uint256 public rate;

    constructor(address a, address b, uint256 rateAtoB) {
        if (a < b) {
            (token0, token1, rate) = (a, b, rateAtoB);
        } else {
            (token0, token1, rate) = (b, a, 1e36 / rateAtoB);
        }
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
            IPancakeCb(msg.sender).pancakeV3SwapCallback(amount0, amount1, data);
            require(Token(token0).balanceOf(address(this)) >= b + amtIn, "IIA");
        } else {
            uint256 out = amtIn * 1e18 / rate;
            Token(token0).transfer(recipient, out);
            (amount0, amount1) = (-int256(out), int256(amtIn));
            uint256 b = Token(token1).balanceOf(address(this));
            IPancakeCb(msg.sender).pancakeV3SwapCallback(amount0, amount1, data);
            require(Token(token1).balanceOf(address(this)) >= b + amtIn, "IIA");
        }
    }
}

/// SyncSwap の Vault のまね：送られた分を、指定した相手（プール）の分として記録する。
contract MockSyncVault {
    mapping(address => mapping(address => uint256)) public bal;
    mapping(address => uint256) public total;

    function deposit(address token, address to) external returns (uint256 a) {
        a = Token(token).balanceOf(address(this)) - total[token];
        total[token] += a;
        bal[token][to] += a;
    }

    function withdraw(address token, address to, uint256 a) external {
        bal[token][msg.sender] -= a;
        total[token] -= a;
        Token(token).transfer(to, a);
    }
}

/// SyncSwap の Classic のプールのまね（手数料 0.1%、x*y=k）。通貨は Vault に置く。
contract MockSyncPool {
    MockSyncVault public v;
    address public token0;
    address public token1;
    uint256 public r0;
    uint256 public r1;

    constructor(address v_, address a, address b) {
        v = MockSyncVault(v_);
        (token0, token1) = a < b ? (a, b) : (b, a);
    }

    function vault() external view returns (address) {
        return address(v);
    }

    function getReserves() external view returns (uint256, uint256) {
        return (r0, r1);
    }

    function sync() public {
        r0 = v.bal(token0, address(this));
        r1 = v.bal(token1, address(this));
    }

    function swap(bytes calldata data, address, address cb, bytes calldata) external {
        (address tin, address to, uint8 mode) = abi.decode(data, (address, address, uint8));
        require(mode == 2 && cb == address(0), "mode");
        bool z = tin == token0;
        (uint256 a, uint256 b) = z ? (r0, r1) : (r1, r0);
        uint256 x = v.bal(tin, address(this)) - a;
        require(x > 0, "no input");
        x = x * 999 / 1000;
        v.withdraw(z ? token1 : token0, to, b * x / (a + x));
        sync();
    }
}

/// オラクルのまね：getUnderlyingPrice(vToken) は 1e(36 - 桁数) のドル建て。
contract MockOracle {
    mapping(address => uint256) public getUnderlyingPrice;

    function set(address v, uint256 p) external {
        getUnderlyingPrice[v] = p;
    }
}

/// Comptroller のまね。割れているか（shortfall）は外から置く。
contract MockComptroller {
    address[] public list;
    address public oracle;
    uint256 public closeFactorMantissa = 0.5e18;
    uint256 public liquidationIncentiveMantissa = 1.1e18;
    uint256 public minLiquidatableCollateral = 100e18;
    mapping(address => uint256) public liq;
    mapping(address => uint256) public short;

    constructor(address o) {
        oracle = o;
    }

    function add(address v) external {
        list.push(v);
    }

    function setHealth(address a, uint256 l, uint256 s) external {
        (liq[a], short[a]) = (l, s);
    }

    function getAllMarkets() external view returns (address[] memory) {
        return list;
    }

    function getAccountLiquidity(address a) external view returns (uint256, uint256, uint256) {
        return (0, liq[a], short[a]);
    }

    function checkMembership(address a, address v) external view returns (bool) {
        return MockVToken(v).balanceOf(a) > 0;
    }
}

/// vToken のまね。1 vToken = rate/1e18 個の原資産。清算は shortfall のある人だけ、借金の半分まで、報奨 10%（うち 5/110 は運営へ）。
contract MockVToken {
    address public underlying;
    MockComptroller public comp;
    uint256 public rate;
    uint256 public failCode;
    mapping(address => uint256) public balanceOf;
    mapping(address => uint256) public borrowOf;

    event Borrow(address indexed borrower, uint256 borrowAmount, uint256 accountBorrows, uint256 totalBorrows);
    event LiquidateBorrow(
        address indexed liquidator, address indexed borrower, uint256 repayAmount, address indexed vTokenCollateral, uint256 seizeTokens
    );

    error InsufficientShortfall();
    error TooMuchRepay();

    constructor(address u, address c, uint256 r) {
        (underlying, comp, rate) = (u, MockComptroller(c), r);
    }

    function comptroller() external view returns (address) {
        return address(comp);
    }

    function setFailCode(uint256 c) external {
        failCode = c;
    }

    function give(address a, uint256 vTokens) external {
        balanceOf[a] += vTokens;
    }

    function setBorrow(address a, uint256 amt) external {
        borrowOf[a] = amt;
        emit Borrow(a, amt, amt, amt);
    }

    function getAccountSnapshot(address a) external view returns (uint256, uint256, uint256, uint256) {
        return (0, balanceOf[a], borrowOf[a], rate);
    }

    function seize(address liquidator, address borrower, uint256 t) external {
        balanceOf[borrower] -= t;
        balanceOf[liquidator] += t - t * 5 / 110;
    }

    function liquidateBorrow(address borrower, uint256 repay, address vColl) external returns (uint256) {
        if (failCode != 0) return failCode;
        if (comp.short(borrower) == 0) revert InsufficientShortfall();
        if (repay > borrowOf[borrower] / 2) revert TooMuchRepay();
        Token(underlying).transferFrom(msg.sender, address(this), repay);
        borrowOf[borrower] -= repay;
        MockOracle o = MockOracle(comp.oracle());
        // 受け取る原資産 = 返済のドル × 1.1 ÷ 担保の値段。vToken の数 = それ ÷ rate
        uint256 collUnder = repay * o.getUnderlyingPrice(address(this)) * 11 / 10 / o.getUnderlyingPrice(vColl);
        uint256 t = collUnder * 1e18 / MockVToken(vColl).rate();
        MockVToken(vColl).seize(msg.sender, borrower, t);
        emit LiquidateBorrow(msg.sender, borrower, repay, vColl, t);
        return 0;
    }

    function redeem(uint256 t) external returns (uint256) {
        if (failCode != 0) return failCode;
        balanceOf[msg.sender] -= t;
        Token(underlying).transfer(msg.sender, t * rate / 1e18);
        return 0;
    }
}

interface IFlashCb {
    function pancakeV3FlashCallback(uint256 fee0, uint256 fee1, bytes calldata data) external;
    function uniswapV3FlashCallback(uint256 fee0, uint256 fee1, bytes calldata data) external;
}

/// flash を貸す集中流動性プールのまね（手数料は fee ÷ 100 万、切り上げ）。pancake が真なら PancakeSwap v3 の名前で呼び返す。
contract MockFlashPool {
    address public token0;
    address public token1;
    uint24 public fee;
    bool public pancake;

    constructor(address a, address b, uint24 f, bool p) {
        (token0, token1) = a < b ? (a, b) : (b, a);
        (fee, pancake) = (f, p);
    }

    function flash(address recipient, uint256 a0, uint256 a1, bytes calldata data) external {
        uint256 f0 = (a0 * fee + 999999) / 1e6;
        uint256 f1 = (a1 * fee + 999999) / 1e6;
        uint256 b0 = Token(token0).balanceOf(address(this));
        uint256 b1 = Token(token1).balanceOf(address(this));
        if (a0 > 0) Token(token0).transfer(recipient, a0);
        if (a1 > 0) Token(token1).transfer(recipient, a1);
        if (pancake) IFlashCb(msg.sender).pancakeV3FlashCallback(f0, f1, data);
        else IFlashCb(msg.sender).uniswapV3FlashCallback(f0, f1, data);
        require(Token(token0).balanceOf(address(this)) >= b0 + f0, "F0");
        require(Token(token1).balanceOf(address(this)) >= b1 + f1, "F1");
    }
}

/// SyncSwap の工場のまね。
contract MockSyncFactory {
    mapping(address => mapping(address => address)) public getPool;

    function set(address a, address b, address p) external {
        (getPool[a][b], getPool[b][a]) = (p, p);
    }
}

/// Multicall3 のまね（tryAggregate だけ）。
contract MockMulticall {
    struct Call {
        address target;
        bytes callData;
    }

    struct Result {
        bool success;
        bytes returnData;
    }

    function tryAggregate(bool, Call[] calldata calls) external returns (Result[] memory r) {
        r = new Result[](calls.length);
        for (uint256 i = 0; i < calls.length; i++) {
            (r[i].success, r[i].returnData) = calls[i].target.call(calls[i].callData);
        }
    }
}
