// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// tests/test_fb_liq_aavefork_*.py が anvil に置く、Aave 型の貸し出し・貸し手・プールのまね（本番では使わない）。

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

    /// プールが預かり証を借り手から清算者へ移すまね（承認なし）
    function transferFrom2(address f, address to, uint256 a) external {
        balanceOf[f] -= a;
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

interface IFlashSimple {
    function executeOperation(address asset, uint256 amount, uint256 premium, address initiator, bytes calldata params)
        external
        returns (bool);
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

    mapping(address => uint256) public opensAt; // この時刻から割れる（利息だけで割れる人のまね）

    function setOpensAt(address u, uint256 t) external {
        opensAt[u] = t;
    }

    function hf(address u) public view returns (uint256) {
        if (unhealthy[u]) return 0.9e18;
        if (opensAt[u] == 0) return 1.5e18;
        return 1e18 + opensAt[u] * 1e9 - block.timestamp * 1e9 - 1; // 1 秒に 1e9 ずつ下がり、opensAt で 1 を割る
    }

    /// 預かり証を燃やして元の通貨を出す
    function withdraw(address asset, uint256 amount, address to) external returns (uint256) {
        uint256 b = Token(aTok[asset]).balanceOf(msg.sender);
        if (amount > b) amount = b;
        Token(aTok[asset]).transferFrom2(msg.sender, address(0xdead), amount);
        Token(asset).transfer(to, amount);
        return amount;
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
        return (100e8, 90e8, 0, 8000, 7500, hf(u));
    }

    /// 借入トークンの残高まで返済を受け取り、担保（ボーナス 10% 込み）を渡す。上限を超えた分は切り詰める。
    function liquidationCall(address coll, address debt, address user, uint256 debtToCover, bool receiveAToken) external {
        require(hf(user) < 1e18, "42");
        uint256 owed = Token(vTok[debt]).balanceOf(user);
        uint256 pay = debtToCover > owed ? owed : debtToCover;
        Token(debt).transferFrom(msg.sender, address(this), pay);
        uint256 seize = pay * price[debt] * (10 ** Token(coll).decimals()) * bonusBps / (price[coll] * (10 ** Token(debt).decimals()) * 10000);
        if (receiveAToken) Token(aTok[coll]).transferFrom2(user, msg.sender, seize);
        else Token(coll).transfer(msg.sender, seize);
    }

    function flashLoanSimple(address receiver, address asset, uint256 amount, bytes calldata params, uint16) external {
        uint256 premium = amount * premiumBps / 10000;
        Token(asset).transfer(receiver, amount);
        require(IFlashSimple(receiver).executeOperation(asset, amount, premium, msg.sender, params), "cb");
        Token(asset).transferFrom(receiver, address(this), amount + premium);
    }
}

interface IMorphoCb {
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external;
}

contract MockMorpho {
    function flashLoan(address token, uint256 assets, bytes calldata data) external {
        Token(token).transfer(msg.sender, assets);
        IMorphoCb(msg.sender).onMorphoFlashLoan(assets, data);
        Token(token).transferFrom(msg.sender, address(this), assets);
    }
}

interface IVaultCb {
    function receiveFlashLoan(address[] memory tokens, uint256[] memory amounts, uint256[] memory feeAmounts, bytes memory userData)
        external;
}

contract MockVault {
    function flashLoan(address recipient, address[] memory tokens, uint256[] memory amounts, bytes memory userData) external {
        uint256 b0 = Token(tokens[0]).balanceOf(address(this));
        Token(tokens[0]).transfer(recipient, amounts[0]);
        uint256[] memory fees = new uint256[](1);
        IVaultCb(recipient).receiveFlashLoan(tokens, amounts, fees, userData);
        require(Token(tokens[0]).balanceOf(address(this)) >= b0, "BAL#515");
    }
}

/// Uniswap v2 型のペアのまね（0.3%）。
contract MockPair {
    address public token0;
    address public token1;

    constructor(address a, address b) {
        (token0, token1) = a < b ? (a, b) : (b, a);
    }

    function getReserves() public view returns (uint112, uint112, uint32) {
        return (uint112(r0), uint112(r1), 0);
    }

    uint256 private r0;
    uint256 private r1;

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

/// Curve の aTriCrypto のまね：coins(0)（am3CRV）を決まった比率で coins(1)・coins(2) に替える。
contract MockTri {
    address[3] public coins;
    mapping(uint256 => uint256) public rate; // 1e18 個の am3CRV に対する coins(j) の量

    constructor(address a, address b, address c, uint256 r1, uint256 r2) {
        coins = [a, b, c];
        rate[1] = r1;
        rate[2] = r2;
    }

    function exchange(uint256 i, uint256 j, uint256 dx, uint256 minDy) external {
        require(i == 0 && j > 0, "i");
        Token(coins[0]).transferFrom(msg.sender, address(this), dx);
        uint256 dy = dx * rate[j] / 1e18;
        require(dy >= minDy, "dy");
        Token(coins[j]).transfer(msg.sender, dy);
    }
}

/// Curve の aave プールのまね：預かり証（6 桁）1.1 ドル分で am3CRV（18 桁）1 個。
contract MockA3 {
    address public lp;
    address[3] public coins;

    constructor(address lp_, address a, address b, address c) {
        lp = lp_;
        coins = [a, b, c];
    }

    function add_liquidity(uint256[3] calldata a, uint256 minMint, bool useUnderlying) external returns (uint256 out) {
        require(!useUnderlying, "frozen"); // 凍結中は元の通貨を預けられない
        for (uint256 k = 0; k < 3; k++) {
            if (a[k] > 0) Token(coins[k]).transferFrom(msg.sender, address(this), a[k]);
            out += a[k] * 1e12 * 10 / 11;
        }
        require(out >= minMint, "min");
        Token(lp).transfer(msg.sender, out);
    }
}

/// まとめ読み（本物の Multicall3 の tryAggregate と同じ形）
contract MockMulticall {
    struct Call {
        address target;
        bytes callData;
    }

    struct Result {
        bool success;
        bytes returnData;
    }

    function tryAggregate(bool, Call[] calldata c) external payable returns (Result[] memory r) {
        r = new Result[](c.length);
        for (uint256 i; i < c.length; i++) (r[i].success, r[i].returnData) = c[i].target.call(c[i].callData);
    }
}
