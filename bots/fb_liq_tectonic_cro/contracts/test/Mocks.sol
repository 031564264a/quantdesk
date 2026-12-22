// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// tests/test_fb_liq_tectonic_cro.py がローカルの EVM（anvil）に置く、Tectonic・VVS のまね
/// （bots/fb_liq_comp2_base_fd68/contracts/test/Mocks.sol を写し、Tectonic の名前・利息・VVS の flash に合わせた）。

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

/// WCRO のまね（withdraw は実物と同じく 2300 gas の transfer で送る）。
contract WNative is Token {
    function deposit() external payable {
        balanceOf[msg.sender] += msg.value;
    }

    function withdraw(uint256 a) external {
        require(balanceOf[msg.sender] >= a, "bal");
        balanceOf[msg.sender] -= a;
        payable(msg.sender).transfer(a);
    }

    function fund() external payable {}
}

contract MockOracle {
    mapping(address => uint256) public getUnderlyingPrice;

    function set(address m, uint256 p) external {
        getUnderlyingPrice[m] = p;
    }
}

/// tToken のまね。利息は pending に置いておき、accrueInterest() で借入に足す（足すまで getAccountLiquidity には見えない）。
abstract contract MockT {
    address public tectonicCore;
    mapping(address => uint256) public balanceOf;
    mapping(address => uint256) public borrowOf;
    mapping(address => uint256) public pending;
    address[] public who;

    event Borrow(address borrower, uint256 borrowAmount, uint256 accountBorrows, uint256 totalBorrows);
    event Redeem(address redeemer, uint256 redeemAmount, uint256 redeemTokens);
    event LiquidateBorrow(address liquidator, address borrower, uint256 repayAmount, address tTokenCollateral, uint256 seizeTokens);

    receive() external payable {}

    function setPosition(address user, uint256 bal, uint256 borrow, uint256 interest) external {
        balanceOf[user] = bal;
        borrowOf[user] = borrow;
        pending[user] = interest;
        who.push(user);
        if (borrow > 0) emit Borrow(user, borrow, borrow, borrow);
    }

    function accrueInterest() public returns (uint256) {
        for (uint256 i = 0; i < who.length; i++) {
            borrowOf[who[i]] += pending[who[i]];
            pending[who[i]] = 0;
        }
        return 0;
    }

    function getAccountSnapshot(address a) external view returns (uint256, uint256, uint256, uint256) {
        return (0, balanceOf[a], borrowOf[a], 1e18);
    }

    function _liq(address borrower, uint256 repay, address tColl) internal returns (uint256) {
        accrueInterest();
        MockCore c = MockCore(tectonicCore);
        (,, uint256 shortfall) = c.getAccountLiquidity(borrower);
        if (shortfall == 0) return 3; // 健全
        if (repay > borrowOf[borrower] * c.closeFactorMantissa() / 1e18) return 17; // 返しすぎ
        borrowOf[borrower] -= repay;
        MockOracle o = MockOracle(c.oracle());
        uint256 n = repay * o.getUnderlyingPrice(address(this)) / o.getUnderlyingPrice(tColl) * c.liquidationIncentiveMantissa() / 1e18;
        MockT(payable(tColl)).seize(msg.sender, borrower, n);
        emit LiquidateBorrow(msg.sender, borrower, repay, tColl, n);
        return 0;
    }

    /// 清算者に渡る前に、取った担保の 2.8% ÷ 1.1 が市場に残る（実物の protocolSeizeShare）。
    function seize(address liquidator, address borrower, uint256 n) external {
        require(balanceOf[borrower] >= n, "seize>bal");
        balanceOf[borrower] -= n;
        balanceOf[liquidator] += n - n * 28 / 1100;
    }
}

contract MockTToken is MockT {
    address public underlying;

    constructor(address u, address c) {
        underlying = u;
        tectonicCore = c;
    }

    function getCash() external view returns (uint256) {
        return Token(underlying).balanceOf(address(this));
    }

    function liquidateBorrow(address borrower, uint256 repay, address tColl) external returns (uint256) {
        uint256 code = _liq(borrower, repay, tColl);
        if (code == 0) require(Token(underlying).transferFrom(msg.sender, address(this), repay), "pull");
        return code;
    }

    function redeem(uint256 n) external returns (uint256) {
        if (balanceOf[msg.sender] < n) return 9;
        balanceOf[msg.sender] -= n;
        require(Token(underlying).transfer(msg.sender, n), "cash");
        emit Redeem(msg.sender, n, n);
        return 0;
    }
}

/// tCRO のまね：underlying() が無く、CRO そのものを受け渡しする。liquidateBorrow は失敗すると取り消す（実物の CEther と同じ）。
contract MockTNative is MockT {
    constructor(address c) {
        tectonicCore = c;
    }

    function getCash() external view returns (uint256) {
        return address(this).balance;
    }

    function liquidateBorrow(address borrower, address tColl) external payable {
        require(_liq(borrower, msg.value, tColl) == 0, "liquidateBorrow failed");
    }

    function redeem(uint256 n) external returns (uint256) {
        if (balanceOf[msg.sender] < n) return 9;
        balanceOf[msg.sender] -= n;
        (bool ok,) = msg.sender.call{value: n}("");
        require(ok, "native");
        emit Redeem(msg.sender, n, n);
        return 0;
    }
}

/// TectonicCore のまね：担保係数 0.75、closeFactor 0.5、清算ボーナス 1.1。
contract MockCore {
    address[] public markets;
    address public oracle;
    uint256 public closeFactorMantissa = 0.5e18;
    uint256 public liquidationIncentiveMantissa = 1.1e18;

    constructor(address o) {
        oracle = o;
    }

    function add(address m) external {
        markets.push(m);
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
            MockT m = MockT(payable(markets[i]));
            uint256 p = MockOracle(oracle).getUnderlyingPrice(markets[i]);
            coll += m.balanceOf(a) * p / 1e18 * 75 / 100;
            debt += m.borrowOf(a) * p / 1e18;
        }
        return coll >= debt ? (0, coll - debt, uint256(0)) : (0, uint256(0), debt - coll);
    }
}

interface IVvsCb {
    function vvsV3FlashCallback(uint256 fee0, uint256 fee1, bytes calldata data) external;
    function vvsV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata data) external;
}

/// VVS v3 のプールのまね：flash は手数料 fee/1e6（切り上げ）、swap は rate で替える。flash の間は swap できない（実物の lock と同じ）。
contract MockV3Pool {
    address public token0;
    address public token1;
    uint24 public fee;
    uint256 public num; // token0 1 単位 = num/den token1
    uint256 public den;
    bool private locked;

    constructor(address a, address b, uint24 f, uint256 n, uint256 d) {
        (token0, token1) = a < b ? (a, b) : (b, a);
        fee = f;
        num = n;
        den = d;
    }

    modifier lock() {
        require(!locked, "LOK");
        locked = true;
        _;
        locked = false;
    }

    function flash(address to, uint256 a0, uint256 a1, bytes calldata data) external lock {
        uint256 f0 = (a0 * fee + 999999) / 1e6;
        uint256 f1 = (a1 * fee + 999999) / 1e6;
        uint256 b0 = Token(token0).balanceOf(address(this));
        uint256 b1 = Token(token1).balanceOf(address(this));
        if (a0 > 0) require(Token(token0).transfer(to, a0), "l0");
        if (a1 > 0) require(Token(token1).transfer(to, a1), "l1");
        IVvsCb(msg.sender).vvsV3FlashCallback(f0, f1, data);
        require(Token(token0).balanceOf(address(this)) >= b0 + f0, "F0");
        require(Token(token1).balanceOf(address(this)) >= b1 + f1, "F1");
    }

    function swap(address to, bool zeroForOne, int256 amt, uint160, bytes calldata data) external lock returns (int256 a0, int256 a1) {
        uint256 x = uint256(amt);
        uint256 net = x - x * fee / 1e6;
        uint256 out = zeroForOne ? net * num / den : net * den / num;
        (address tin, address tout) = zeroForOne ? (token0, token1) : (token1, token0);
        require(Token(tout).transfer(to, out), "out");
        uint256 b = Token(tin).balanceOf(address(this));
        (a0, a1) = zeroForOne ? (int256(x), -int256(out)) : (-int256(out), int256(x));
        IVvsCb(msg.sender).vvsV3SwapCallback(a0, a1, data);
        require(Token(tin).balanceOf(address(this)) >= b + x, "IIA");
    }
}

/// 手数料が 1 万分の feeBps の Uniswap v2 型のペアのまね（手数料が足りなければ K で断る）。
contract MockPair {
    address public token0;
    address public token1;
    uint256 public feeBps;
    uint112 private r0;
    uint112 private r1;

    constructor(address a, address b, uint256 f) {
        (token0, token1) = a < b ? (a, b) : (b, a);
        feeBps = f;
    }

    function sync() external {
        r0 = uint112(Token(token0).balanceOf(address(this)));
        r1 = uint112(Token(token1).balanceOf(address(this)));
    }

    function getReserves() external view returns (uint112, uint112, uint32) {
        return (r0, r1, 0);
    }

    function swap(uint256 o0, uint256 o1, address to, bytes calldata) external {
        if (o0 > 0) require(Token(token0).transfer(to, o0), "o0");
        if (o1 > 0) require(Token(token1).transfer(to, o1), "o1");
        uint256 b0 = Token(token0).balanceOf(address(this));
        uint256 b1 = Token(token1).balanceOf(address(this));
        uint256 i0 = b0 > r0 - o0 ? b0 - (r0 - o0) : 0;
        uint256 i1 = b1 > r1 - o1 ? b1 - (r1 - o1) : 0;
        require((b0 * 10000 - i0 * feeBps) * (b1 * 10000 - i1 * feeBps) >= uint256(r0) * r1 * 1e8, "K");
        r0 = uint112(b0);
        r1 = uint112(b1);
    }
}

contract MockFactory {
    mapping(bytes32 => address) private v2;
    mapping(bytes32 => address) private v3;

    function _k(address a, address b, uint24 f) private pure returns (bytes32) {
        return a < b ? keccak256(abi.encode(a, b, f)) : keccak256(abi.encode(b, a, f));
    }

    function set2(address a, address b, address p) external {
        v2[_k(a, b, 0)] = p;
    }

    function set3(address a, address b, uint24 f, address p) external {
        v3[_k(a, b, f)] = p;
    }

    function getPair(address a, address b) external view returns (address) {
        return v2[_k(a, b, 0)];
    }

    function getPool(address a, address b, uint24 f) external view returns (address) {
        return v3[_k(a, b, f)];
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
