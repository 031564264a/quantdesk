// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// tests/test_fb_liq_aavefork_kaskad_igra.py が anvil に置く、Aave 型の貸し出しと ZealousSwap 型の売り場のまね（本番では使わない）。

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

/// Aave v3 型のプールのまね（プール・アドレス帳・オラクルを 1 つで兼ねる）。価格は 8 桁のドル建て。
contract MockPool {
    address[] public list;
    mapping(address => uint256) public price;
    mapping(address => address) public aTok;
    mapping(address => address) public vTok;
    mapping(address => bool) public unhealthy;
    uint256 public bonusBps = 11000;
    uint256 public premiumBps = 5;

    struct RData {
        uint256 configuration;
        uint128 liquidityIndex;
        uint128 currentLiquidityRate;
        uint128 variableBorrowIndex;
        uint128 currentVariableBorrowRate;
        uint128 currentStableBorrowRate;
        uint40 lastUpdateTimestamp;
        uint16 id;
        address aTokenAddress;
        address stableDebtTokenAddress;
        address variableDebtTokenAddress;
        address interestRateStrategyAddress;
        uint128 accruedToTreasury;
        uint128 unbacked;
        uint128 isolationModeTotalDebt;
    }

    function addReserve(address asset, uint256 p, address a, address v) external {
        list.push(asset);
        price[asset] = p;
        aTok[asset] = a;
        vTok[asset] = v;
    }

    function setUnhealthy(address u, bool b) external {
        unhealthy[u] = b;
    }

    function getReservesList() external view returns (address[] memory) {
        return list;
    }

    function ADDRESSES_PROVIDER() external view returns (address) {
        return address(this);
    }

    function getPriceOracle() external view returns (address) {
        return address(this);
    }

    function BASE_CURRENCY_UNIT() external pure returns (uint256) {
        return 1e8;
    }

    function getAssetPrice(address a) external view returns (uint256) {
        return price[a];
    }

    function getReserveData(address asset) external view returns (RData memory r) {
        r.id = 3;
        r.aTokenAddress = aTok[asset];
        r.variableDebtTokenAddress = vTok[asset];
    }

    function getUserAccountData(address u) external view returns (uint256, uint256, uint256, uint256, uint256, uint256) {
        return (100e8, 90e8, 0, 8000, 7500, unhealthy[u] ? 0.9e18 : 1.5e18);
    }

    /// 借入トークンの残高まで返済を受け取り、担保（ボーナス 10% 込み）を渡す。上限を超えた分は切り詰める。
    function liquidationCall(address coll, address debt, address user, uint256 debtToCover, bool) external {
        require(unhealthy[user], "45");
        uint256 owed = Token(vTok[debt]).balanceOf(user);
        uint256 pay = debtToCover > owed ? owed : debtToCover;
        Token(debt).transferFrom(msg.sender, address(this), pay);
        uint256 seize = pay * price[debt] * (10 ** Token(coll).decimals()) * bonusBps / (price[coll] * (10 ** Token(debt).decimals()) * 10000);
        Token(coll).transfer(msg.sender, seize);
    }

    /// Kaskad と同じく、フラッシュローンは止まっている
    function flashLoanSimple(address, address, uint256, bytes calldata, uint16) external pure {
        revert("91");
    }

    function FLASHLOAN_PREMIUM_TOTAL() external pure returns (uint128) {
        return 0;
    }
}

interface IZealousCb {
    function zealousSwapCall(address sender, uint256 amount0, uint256 amount1, bytes calldata data) external;
}

/// ZealousSwap の組のまね（Uniswap v2 型・0.3%。swap は 5 つ目に番地を取り、呼び返しの名前は zealousSwapCall）。
contract MockZealousPair {
    address public token0;
    address public token1;
    uint256 private r0;
    uint256 private r1;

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

    function swap(uint256 o0, uint256 o1, address to, bytes calldata data, address) external {
        require(o0 < r0 && o1 < r1, "INSUFFICIENT_LIQUIDITY");
        if (o0 > 0) Token(token0).transfer(to, o0);
        if (o1 > 0) Token(token1).transfer(to, o1);
        if (data.length > 0) IZealousCb(to).zealousSwapCall(msg.sender, o0, o1, data);
        uint256 b0 = Token(token0).balanceOf(address(this));
        uint256 b1 = Token(token1).balanceOf(address(this));
        uint256 in0 = b0 > r0 - o0 ? b0 - (r0 - o0) : 0;
        uint256 in1 = b1 > r1 - o1 ? b1 - (r1 - o1) : 0;
        require(in0 > 0 || in1 > 0, "INSUFFICIENT_INPUT");
        require((b0 * 1000 - in0 * 3) * (b1 * 1000 - in1 * 3) >= r0 * r1 * 1000000, "K");
        r0 = b0;
        r1 = b1;
    }
}
