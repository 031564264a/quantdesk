// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// tests/test_fb_liq_fraxlend_hyperevm.py 用の偽物。本番では使わない。
contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function mint(address a, uint256 x) external { balanceOf[a] += x; }

    function approve(address s, uint256 x) external returns (bool) { allowance[msg.sender][s] = x; return true; }

    function transfer(address to, uint256 x) external returns (bool) { balanceOf[msg.sender] -= x; balanceOf[to] += x; return true; }

    function transferFrom(address f, address to, uint256 x) external returns (bool) {
        allowance[f][msg.sender] -= x;
        balanceOf[f] -= x;
        balanceOf[to] += x;
        return true;
    }
}

interface ICb {
    function onMorphoFlashLoan(uint256, bytes calldata) external;
    function uniswapV3SwapCallback(int256, int256, bytes calldata) external;
}

contract Morpho {
    function flashLoan(address t, uint256 x, bytes calldata d) external {
        Token(t).transfer(msg.sender, x);
        ICb(msg.sender).onMorphoFlashLoan(x, d);
        Token(t).transferFrom(msg.sender, address(this), x);
    }

    /// 他人が始めたフラッシュローン
    function push(address to, uint256 x, bytes calldata d) external { ICb(to).onMorphoFlashLoan(x, d); }
}

/// Fraxlend 型の貸し借り。割合は 10 万分の 1 で切り捨てて比べる（本物と同じ式）。
contract Pair {
    address public asset;
    address public collateralContract;
    uint256 public constant maxLTV = 83000;
    uint256 public constant dirtyLiquidationFee = 9000;
    uint256 public constant cleanLiquidationFee = 10000;
    uint256 public constant protocolLiquidationFee = 1000;
    uint256 public ex = 855195702148889597;
    uint64 public rate;
    uint256 public tb;
    uint256 public ts;
    uint256 public last;
    uint256 public totalCollateral;
    mapping(address => uint256) public userBorrowShares;
    mapping(address => uint256) public userCollateralBalance;

    event BorrowAsset(address indexed _borrower, address indexed _receiver, uint256 _borrowAmount, uint256 _sharesAdded);
    event AddCollateral(address indexed sender, address indexed borrower, uint256 collateralAmount);
    event Liquidate(address indexed _borrower, uint256 _collateralForLiquidator, uint256 _sharesToLiquidate, uint256 _amountLiquidatorToRepay, uint256 _feesAmount, uint256 _sharesToAdjust, uint256 _amountToAdjust);

    error BorrowerSolvent();
    error PastDeadline();

    constructor(address a, address c, uint64 r) { (asset, collateralContract, rate, last) = (a, c, r, block.timestamp); }

    function open(address who, uint256 debt, uint256 coll) external {
        _accrue();
        uint256 s = ts == 0 ? debt : debt * ts / tb;
        (tb, ts) = (tb + debt, ts + s);
        userBorrowShares[who] += s;
        userCollateralBalance[who] += coll;
        totalCollateral += coll;
        emit AddCollateral(msg.sender, who, coll);
        emit BorrowAsset(who, who, debt, s);
    }

    function setCollateral(address who, uint256 coll) external { userCollateralBalance[who] = coll; }

    function _now() private view returns (uint256) { return tb + tb * rate * (block.timestamp - last) / 1e18; }

    function _accrue() private { (tb, last) = (_now(), block.timestamp); }

    function totalBorrow() external view returns (uint256, uint256) { return (tb, ts); }

    function updateExchangeRate() external view returns (bool, uint256, uint256) { return (true, ex, ex); }

    function previewAddInterest() external view returns (uint256[12] memory v) { (v[6], v[10], v[11]) = (rate, _now(), ts); }

    function liquidate(uint128 shares, uint256 deadline, address who) external returns (uint256 got) {
        if (block.timestamp > deadline) revert PastDeadline();
        _accrue();
        uint256 debt = (userBorrowShares[who] * tb + ts - 1) / ts;
        uint256 coll = userCollateralBalance[who];
        if (debt == 0 || debt * ex / 1e18 * 1e5 / coll <= maxLTV) revert BorrowerSolvent();
        uint256 pay = (uint256(shares) * tb + ts - 1) / ts;
        uint256 base = pay * ex / 1e18;
        got = base * 110000 / 1e5;
        got = got < coll ? base * 109000 / 1e5 : coll;
        userCollateralBalance[who] = coll - got;
        totalCollateral -= got;
        uint256 fee = got * protocolLiquidationFee / 1e5;
        got -= fee;
        userBorrowShares[who] -= shares;
        (tb, ts) = (tb - pay, ts - shares);
        Token(asset).transferFrom(msg.sender, address(this), pay);
        Token(collateralContract).transfer(msg.sender, got);
        emit Liquidate(who, got, shares, pay, fee, 0, 0);
    }
}

/// Curve の代わり。どの量でも一定の値段で買う。
contract Curve {
    address[3] public coins;
    uint256 public price; // 1 万分のいくつ

    constructor(address a, address b, address c, uint256 p) { (coins, price) = ([a, b, c], p); }

    function setPrice(uint256 p) external { price = p; }

    function balances(uint256 i) external view returns (uint256) { return Token(coins[i]).balanceOf(address(this)); }

    function stored_rates() external pure returns (uint256[] memory r) {
        r = new uint256[](3);
        (r[0], r[1], r[2]) = (1169433000000000000000000000000, 1e30, 1e30);
    }

    function A_precise() external pure returns (uint256) { return 20000; }

    function fee() external pure returns (uint256) { return 4000000; }

    function offpeg_fee_multiplier() external pure returns (uint256) { return 50000000000; }

    function admin_fee() external pure returns (uint256) { return 5000000000; }

    function exchange(int128 i, int128 j, uint256 dx, uint256) external returns (uint256 dy) {
        Token(coins[uint256(uint128(i))]).transferFrom(msg.sender, address(this), dx);
        dy = dx * price / 10000;
        Token(coins[uint256(uint128(j))]).transfer(msg.sender, dy);
    }
}

/// Uniswap v3 型：先に渡してから払わせる。maxIn を超える量は売れない（浅いプール）。
contract V3 {
    address public token0;
    address public token1;
    uint160 public sqrtP;
    uint256 public num; // token0 1 枚 = num/1e6 の token1
    uint256 public maxIn = type(uint256).max;
    uint128 public liquidity = 21434806505;

    constructor(address a, address b, uint160 s, uint256 n) { (token0, token1, sqrtP, num) = (a, b, s, n); }

    function setMaxIn(uint256 x) external { maxIn = x; }

    function setLiquidity(uint128 x) external { liquidity = x; }

    function slot0() external view returns (uint160, int24, uint16, uint16, uint16, uint32, bool) { return (sqrtP, 0, 0, 0, 0, 0, true); }

    function swap(address to, bool z, int256 x, uint160, bytes calldata d) external returns (int256 a0, int256 a1) {
        uint256 dx = uint256(x) < maxIn ? uint256(x) : maxIn;
        uint256 dy = z ? dx * num / 1e6 : dx * 1e6 / num;
        Token(z ? token1 : token0).transfer(to, dy);
        (a0, a1) = z ? (int256(dx), -int256(dy)) : (-int256(dy), int256(dx));
        uint256 b = Token(z ? token0 : token1).balanceOf(address(this));
        ICb(msg.sender).uniswapV3SwapCallback(a0, a1, d);
        require(Token(z ? token0 : token1).balanceOf(address(this)) >= b + dx, "IIA");
    }

    function push(address to) external { ICb(to).uniswapV3SwapCallback(1, 0, ""); }
}

contract Multicall {
    struct Call { address target; bool allowFailure; bytes callData; }
    struct Result { bool success; bytes returnData; }

    function aggregate3(Call[] calldata c) external payable returns (Result[] memory r) {
        r = new Result[](c.length);
        for (uint256 i = 0; i < c.length; i++) (r[i].success, r[i].returnData) = c[i].target.call(c[i].callData);
    }
}
