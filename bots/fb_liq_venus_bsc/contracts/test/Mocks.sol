// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// tests/test_fb_liq_venus_bsc.py がローカルの EVM（anvil）に置く、Venus 型（清算は Liquidator 契約ごし）の貸し出し・貸し手・プールのまね。
/// bots/fb_liq_moonwell_base/contracts/test/Mocks.sol を写し、Liquidator 契約・ネイティブの市場・呼び戻しの名前が違うプールを足した。

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        require(balanceOf[msg.sender] >= a, "bal");
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }

    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        require(allowance[f][msg.sender] >= a, "allow");
        require(balanceOf[f] >= a, "bal");
        allowance[f][msg.sender] -= a;
        balanceOf[f] -= a;
        balanceOf[to] += a;
        return true;
    }

    function approve(address s, uint256 a) external returns (bool) {
        allowance[msg.sender][s] = a;
        return true;
    }
}

/// WETH のまね（deposit で包む）。
contract WNative is Token {
    function deposit() external payable {
        balanceOf[msg.sender] += msg.value;
    }
}

contract MockOracle {
    mapping(address => uint256) public getUnderlyingPrice;

    function set(address m, uint256 p) external {
        getUnderlyingPrice[m] = p;
    }
}

/// vToken のまね：exchangeRate は 1（vToken 1 = 資産 1）。失敗はリバートではなく番号で返す（Compound v2 と同じ）。
/// 清算（liquidateBorrow）は Comptroller の liquidatorContract からしか受け付けない（Venus と同じ）。
contract VBase {
    address internal under;
    address public comptroller;
    bool public payNative; // true：redeem でネイティブを送る（vBNB と同じ形）
    mapping(address => uint256) public balanceOf;
    mapping(address => uint256) public borrowOf;

    event Borrow(address borrower, uint256 borrowAmount, uint256 accountBorrows, uint256 totalBorrows);
    event LiquidateBorrow(address liquidator, address borrower, uint256 repayAmount, address vTokenCollateral, uint256 seizeTokens);

    receive() external payable {}

    function setPosition(address user, uint256 bal, uint256 borrow) external {
        balanceOf[user] = bal;
        borrowOf[user] = borrow;
        if (borrow > 0) emit Borrow(user, borrow, borrow, borrow);
    }

    function getAccountSnapshot(address a) external view returns (uint256, uint256, uint256, uint256) {
        return (0, balanceOf[a], borrowOf[a], 1e18);
    }

    function transfer(address to, uint256 n) external returns (bool) {
        require(balanceOf[msg.sender] >= n, "vbal");
        balanceOf[msg.sender] -= n;
        balanceOf[to] += n;
        return true;
    }

    function liquidateBorrow(address borrower, uint256 repay, address vColl) external returns (uint256) {
        MockComptroller c = MockComptroller(comptroller);
        if (msg.sender != c.liquidatorContract()) return 1; // Liquidator 契約ごしでない
        (,, uint256 shortfall) = c.getAccountLiquidity(borrower);
        if (shortfall == 0) return 3; // 健全
        if (repay > borrowOf[borrower] * c.closeFactorMantissa() / 1e18) return 17; // 返しすぎ
        require(Token(under).transferFrom(msg.sender, address(this), repay), "pull");
        borrowOf[borrower] -= repay;
        MockOracle o = MockOracle(c.oracle());
        uint256 seize = repay * o.getUnderlyingPrice(address(this)) / o.getUnderlyingPrice(vColl)
            * c.liquidationIncentiveMantissa() / 1e18;
        VBase(payable(vColl)).seize(msg.sender, borrower, seize);
        emit LiquidateBorrow(msg.sender, borrower, repay, vColl, seize);
        return 0;
    }

    function seize(address liquidator, address borrower, uint256 n) external {
        require(balanceOf[borrower] >= n, "seize>bal");
        balanceOf[borrower] -= n;
        balanceOf[liquidator] += n;
    }

    function redeem(uint256 n) external returns (uint256) {
        if (balanceOf[msg.sender] < n) return 9;
        balanceOf[msg.sender] -= n;
        if (payNative) {
            payable(msg.sender).transfer(n); // 古い CEther と同じ 2,300 ガスの送金
        } else {
            require(Token(under).transfer(msg.sender, n), "cash");
        }
        return 0;
    }
}

contract MockVToken is VBase {
    constructor(address u, address c) {
        under = u;
        comptroller = c;
    }

    function underlying() external view returns (address) {
        return under;
    }
}

/// ネイティブの市場のまね：underlying() が無く、redeem でネイティブを送る。
contract MockVNative is VBase {
    constructor(address c) {
        comptroller = c;
        payNative = true;
    }
}

/// Venus の Liquidator 契約のまね：呼び手から借入の資産を引き取って清算し、取れた vToken のうち国庫の分（返済額の 5% ぶん）を除いて呼び手に渡す。
contract MockVenusLiquidator {
    address public treasury = address(0x7EA5);
    uint256 public treasuryPercentMantissa = 0.05e18;

    function liquidateBorrow(address vToken, address borrower, uint256 repay, address vColl) external {
        address u = MockVToken(payable(vToken)).underlying();
        require(Token(u).transferFrom(msg.sender, address(this), repay), "pull");
        Token(u).approve(vToken, repay);
        uint256 b0 = VBase(payable(vColl)).balanceOf(address(this));
        uint256 code = VBase(payable(vToken)).liquidateBorrow(borrower, repay, vColl);
        require(code == 0, "liquidation failed");
        uint256 seized = VBase(payable(vColl)).balanceOf(address(this)) - b0;
        uint256 inc = MockComptroller(VBase(payable(vToken)).comptroller()).liquidationIncentiveMantissa();
        uint256 ours = seized - seized * treasuryPercentMantissa / inc;
        VBase(payable(vColl)).transfer(msg.sender, ours);
        VBase(payable(vColl)).transfer(treasury, seized - ours);
    }
}

/// Comptroller のまね：担保係数 0.8、closeFactor 0.5、清算ボーナス 1.1。
contract MockComptroller {
    address[] public markets;
    address public oracle;
    uint256 public closeFactorMantissa = 0.5e18;
    uint256 public liquidationIncentiveMantissa = 1.1e18;
    address public liquidatorContract;

    constructor(address o) {
        oracle = o;
    }

    function add(address m) external {
        markets.push(m);
    }

    function setLiquidator(address l) external {
        liquidatorContract = l;
    }

    function getAllMarkets() external view returns (address[] memory) {
        return markets;
    }

    function getAssetsIn(address) external view returns (address[] memory) {
        return markets;
    }

    function getAccountLiquidity(address a) public view returns (uint256, uint256, uint256) {
        uint256 coll;
        uint256 debt;
        for (uint256 i = 0; i < markets.length; i++) {
            VBase m = VBase(payable(markets[i]));
            uint256 p = MockOracle(oracle).getUnderlyingPrice(markets[i]);
            coll += m.balanceOf(a) * p / 1e18 * 8 / 10;
            debt += m.borrowOf(a) * p / 1e18;
        }
        return coll >= debt ? (0, coll - debt, uint256(0)) : (0, uint256(0), debt - coll);
    }
}

interface IFlashCb {
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external;
    function executeOperation(address asset, uint256 amount, uint256 premium, address initiator, bytes calldata params)
        external
        returns (bool);
}

/// Morpho Blue の flashLoan のまね（手数料なし。貸す → コールバック → transferFrom で引き取る）。
contract MockMorpho {
    function flashLoan(address token, uint256 assets, bytes calldata data) external {
        require(Token(token).transfer(msg.sender, assets), "lend");
        IFlashCb(msg.sender).onMorphoFlashLoan(assets, data);
        require(Token(token).transferFrom(msg.sender, address(this), assets), "repay");
    }
}

/// Aave v3 の flashLoanSimple のまね（手数料 0.05%）。
contract MockAave {
    function flashLoanSimple(address receiver, address asset, uint256 amount, bytes calldata params, uint16) external {
        uint256 premium = amount * 5 / 10000;
        require(Token(asset).transfer(receiver, amount), "lend");
        require(IFlashCb(receiver).executeOperation(asset, amount, premium, msg.sender, params), "cb");
        require(Token(asset).transferFrom(receiver, address(this), amount + premium), "repay");
    }
}

interface ICLCallback {
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata data) external;
}

/// 集中流動性プールのまね：rateNum/rateDen で替え、先に送ってから callback で払わせる（実物と同じ順番）。
contract MockCLPool {
    address public token0;
    address public token1;
    uint256 public rateNum;
    uint256 public rateDen;

    constructor(address a, address b, uint256 n, uint256 d) {
        (token0, token1) = a < b ? (a, b) : (b, a);
        rateNum = n;
        rateDen = d;
    }

    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160, bytes calldata data)
        external
        returns (int256 a0, int256 a1)
    {
        uint256 inAmt = uint256(amountSpecified);
        uint256 out = inAmt * rateNum / rateDen;
        (address tin, address tout) = zeroForOne ? (token0, token1) : (token1, token0);
        require(Token(tout).transfer(recipient, out), "out");
        uint256 b = Token(tin).balanceOf(address(this));
        (a0, a1) = zeroForOne ? (int256(inAmt), -int256(out)) : (-int256(out), int256(inAmt));
        ICLCallback(msg.sender).uniswapV3SwapCallback(a0, a1, data);
        require(Token(tin).balanceOf(address(this)) >= b + inAmt, "IIA");
    }
}

interface ICakeCallback {
    function pancakeV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata data) external;
}

/// 呼び戻しの名前が pancakeV3SwapCallback の集中流動性プールのまね（ほかは MockCLPool と同じ）。
contract MockPancakePool {
    address public token0;
    address public token1;
    uint256 public rateNum;
    uint256 public rateDen;

    constructor(address a, address b, uint256 n, uint256 d) {
        (token0, token1) = a < b ? (a, b) : (b, a);
        rateNum = n;
        rateDen = d;
    }

    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160, bytes calldata data)
        external
        returns (int256 a0, int256 a1)
    {
        uint256 inAmt = uint256(amountSpecified);
        uint256 out = inAmt * rateNum / rateDen;
        (address tin, address tout) = zeroForOne ? (token0, token1) : (token1, token0);
        require(Token(tout).transfer(recipient, out), "out");
        uint256 b = Token(tin).balanceOf(address(this));
        (a0, a1) = zeroForOne ? (int256(inAmt), -int256(out)) : (-int256(out), int256(inAmt));
        ICakeCallback(msg.sender).pancakeV3SwapCallback(a0, a1, data);
        require(Token(tin).balanceOf(address(this)) >= b + inAmt, "IIA");
    }
}

/// Multicall3 の tryAggregate のまね。
contract MockMulticall {
    struct Call {
        address target;
        bytes callData;
    }

    struct Result {
        bool success;
        bytes returnData;
    }

    function tryAggregate(bool, Call[] calldata calls) external returns (Result[] memory out) {
        out = new Result[](calls.length);
        for (uint256 i = 0; i < calls.length; i++) {
            (out[i].success, out[i].returnData) = calls[i].target.call(calls[i].callData);
        }
    }
}
