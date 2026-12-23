// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// tests/test_fb_liq_fraxlend_frax.py 用の偽物。本番では使わない。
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
    function receiveFlashLoan(address[] calldata, uint256[] calldata, uint256[] calldata, bytes calldata) external;
}

/// Balancer Vault の代わり。本物と同じで、だれでも、だれ宛てにでも起こせる。
contract Vault {
    uint256 public fee;

    function setFee(uint256 f) external { fee = f; }

    function flashLoan(address to, address[] calldata t, uint256[] calldata a, bytes calldata d) external {
        uint256 b = Token(t[0]).balanceOf(address(this));
        Token(t[0]).transfer(to, a[0]);
        uint256[] memory fees = new uint256[](1);
        fees[0] = fee;
        ICb(to).receiveFlashLoan(t, a, fees, d);
        require(Token(t[0]).balanceOf(address(this)) >= b + fee, "BAL#515");
    }
}

/// Fraxlend の組。割れたかも受け取る量も低い方の値段で決める（12-24 に本物で確かめた式）。
contract Pair {
    address public asset;
    address public collateralContract;
    uint256 public constant maxLTV = 75000;
    uint256 public constant dirtyLiquidationFee = 9000;
    uint256 public constant cleanLiquidationFee = 10000;
    uint256 public constant protocolLiquidationFee = 2000;
    uint256 public lo;
    uint256 public hi;
    uint256 public tb;
    uint256 public ts;
    mapping(address => uint256) public userBorrowShares;
    mapping(address => uint256) public userCollateralBalance;

    event BorrowAsset(address indexed _borrower, address indexed _receiver, uint256 _borrowAmount, uint256 _sharesAdded);
    event Liquidate(address indexed _borrower, uint256 _collateralForLiquidator, uint256 _sharesToLiquidate, uint256 _amountLiquidatorToRepay, uint256 _feesAmount, uint256 _sharesToAdjust, uint256 _amountToAdjust);

    error BorrowerSolvent();

    constructor(address a, address c, uint256 l) { (asset, collateralContract, lo, hi) = (a, c, l, l * 1003 / 1000); }

    function setRate(uint256 l) external { (lo, hi) = (l, l * 1003 / 1000); }

    function open(address who, uint256 debt, uint256 coll) external {
        uint256 s = debt * 4 / 5; // 持ち分 1 = 1.25 frxUSD
        (tb, ts) = (tb + debt, ts + s);
        userBorrowShares[who] += s;
        userCollateralBalance[who] += coll;
        emit BorrowAsset(who, who, debt, s);
    }

    function totalBorrow() external view returns (uint256, uint256) { return (tb, ts); }

    function updateExchangeRate() external view returns (bool, uint256, uint256) { return (true, lo, hi); }

    function previewAddInterest() external view returns (uint256[12] memory v) { (v[6], v[10], v[11]) = (243993433, tb, ts); }

    function liquidate(uint128 shares, uint256 deadline, address who) external returns (uint256 got) {
        require(block.timestamp <= deadline, "late");
        uint256 debt = (userBorrowShares[who] * tb + ts - 1) / ts;
        uint256 coll = userCollateralBalance[who];
        if (debt == 0 || debt * lo / 1e18 * 1e5 / coll <= maxLTV) revert BorrowerSolvent();
        uint256 pay = (uint256(shares) * tb + ts - 1) / ts;
        uint256 base = pay * lo / 1e18;
        got = base * 110000 / 1e5;
        got = got < coll ? base * 109000 / 1e5 : coll;
        userCollateralBalance[who] = coll - got;
        got -= got * protocolLiquidationFee / 1e5;
        userBorrowShares[who] -= shares;
        (tb, ts) = (tb - pay, ts - shares);
        Token(asset).transferFrom(msg.sender, address(this), pay);
        Token(collateralContract).transfer(msg.sender, got);
        emit Liquidate(who, got, shares, pay, 0, 0, 0);
    }
}

/// Curve の代わり。番号の型（int128・uint256）のどちらか一方だけに答える。売るほど値段が下がる。
contract Curve {
    address[3] public coins;
    bool public isUint;
    uint256 public price; // 最初の値段（1e18 分のいくつ）
    uint256 public depth; // 売る量がこれと同じなら、値段は半分
    uint256 public maxIn = type(uint256).max;

    constructor(address a, address b, address c, bool u_, uint256 p, uint256 d) { (coins, isUint, price, depth) = ([a, b, c], u_, p, d); }

    function setPrice(uint256 p) external { price = p; }

    function setMaxIn(uint256 x) external { maxIn = x; }

    function _dy(uint256 dx) private view returns (uint256) { return dx * price / 1e18 * depth / (depth + dx); }

    function _ex(uint256 i, uint256 j, uint256 dx) private returns (uint256 dy) {
        dx = dx < maxIn ? dx : maxIn;
        Token(coins[i]).transferFrom(msg.sender, address(this), dx);
        dy = _dy(dx);
        Token(coins[j]).transfer(msg.sender, dy);
    }

    function get_dy(uint256, uint256, uint256 dx) external view returns (uint256) { require(isUint); return _dy(dx); }

    function get_dy(int128, int128, uint256 dx) external view returns (uint256) { require(!isUint); return _dy(dx); }

    function exchange(uint256 i, uint256 j, uint256 dx, uint256) external returns (uint256) { require(isUint); return _ex(i, j, dx); }

    function exchange(int128 i, int128 j, uint256 dx, uint256) external returns (uint256) { require(!isUint); return _ex(uint256(uint128(i)), uint256(uint128(j)), dx); }
}

contract Multicall {
    struct Call { address target; bool allowFailure; bytes callData; }
    struct Result { bool success; bytes returnData; }

    function aggregate3(Call[] calldata c) external payable returns (Result[] memory r) {
        r = new Result[](c.length);
        for (uint256 i = 0; i < c.length; i++) (r[i].success, r[i].returnData) = c[i].target.call(c[i].callData);
    }
}
