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
    function liquidationCall(address coll, address debt, address user, uint256 debtToCover, bool receiveAToken) external {
        require(unhealthy[user], "45");
        uint256 owed = Token(vTok[debt]).balanceOf(user);
        uint256 pay = debtToCover > owed ? owed : debtToCover;
        Token(debt).transferFrom(msg.sender, aTok[debt], pay); // 実物と同じく、返済は預かり証の契約に入る
        uint256 seize = pay * price[debt] * (10 ** Token(coll).decimals()) * bonusBps / (price[coll] * (10 ** Token(debt).decimals()) * 10000);
        if (receiveAToken) Token(aTok[coll]).transferFrom2(user, msg.sender, seize);
        else Token(coll).transfer(msg.sender, seize);
    }

    /// Aave v2 の withdraw のまね：呼んだ人の預かり証を全部消し、預かり証の契約が持つ元の通貨を渡す（足りなければ取り消し）。
    function withdraw(address asset, uint256, address to) external returns (uint256 bal) {
        bal = Token(aTok[asset]).balanceOf(msg.sender);
        Token(aTok[asset]).transferFrom2(msg.sender, address(0xdead), bal);
        Token(asset).transferFrom2(aTok[asset], to, bal);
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

interface IV3FlashCb {
    function uniswapV3FlashCallback(uint256 fee0, uint256 fee1, bytes calldata data) external;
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

    bool private locked;

    /// Uniswap v3 の flash のまね：手数料 0.05%。返るまで、このプールの swap はロックする（実物と同じ）。
    function flash(address to, uint256 a0, uint256 a1, bytes calldata data) external {
        require(!locked, "LOK");
        locked = true;
        (uint256 f0, uint256 f1) = (a0 * 5 / 10000, a1 * 5 / 10000);
        uint256 b0 = Token(token0).balanceOf(address(this));
        uint256 b1 = Token(token1).balanceOf(address(this));
        if (a0 > 0) require(Token(token0).transfer(to, a0), "l0");
        if (a1 > 0) require(Token(token1).transfer(to, a1), "l1");
        IV3FlashCb(msg.sender).uniswapV3FlashCallback(f0, f1, data);
        require(Token(token0).balanceOf(address(this)) >= b0 + f0, "F0");
        require(Token(token1).balanceOf(address(this)) >= b1 + f1, "F1");
        locked = false;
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

/// Curve の aTriCrypto のまね：coins(1)・coins(2) を決まった比率で coins(0)（am3CRV）に替える。
contract MockTri {
    address[3] public coins;
    mapping(uint256 => uint256) public rate; // 1e18 個の coins(i) に対する am3CRV の量

    constructor(address a, address b, address c, uint256 r1, uint256 r2) {
        coins = [a, b, c];
        rate[1] = r1;
        rate[2] = r2;
    }

    mapping(uint256 => uint256) public per; // coins(j) 1e18 個を買うのに要る av3CRV の量（av3CRV → coins(j) の向き）

    function setPer(uint256 j, uint256 p) external {
        per[j] = p;
    }

    function exchange(uint256 i, uint256 j, uint256 dx, uint256 minDy) external {
        if (i == 0) {
            require(j > 0 && per[j] > 0, "j");
            Token(coins[0]).transferFrom(msg.sender, address(this), dx);
            uint256 got = dx * 1e18 / per[j];
            require(got >= minDy, "dy");
            Token(coins[j]).transfer(msg.sender, got);
            return;
        }
        require(j == 0 && i > 0, "j");
        Token(coins[i]).transferFrom(msg.sender, address(this), dx);
        uint256 dy = dx * rate[i] / 1e18;
        require(dy >= minDy, "dy");
        Token(coins[0]).transfer(msg.sender, dy);
    }
}

/// Curve の aave プールのまね：av3CRV（18 桁）1 個を 1.1 ドル分のステーブル（6 桁）に戻す。
/// 元の通貨は Aave v2 の預かり証の契約（coins(i)）が持つ分しか出せない（実物と同じ。足りなければ取り消し）。
contract MockA3 {
    address public lp;
    address[3] public underlying_coins;
    address[3] public coins;

    constructor(address lp_, address[3] memory u, address[3] memory c) {
        lp = lp_;
        underlying_coins = u;
        coins = c;
    }

    /// 預かり証（6 桁）をそのまま入れて av3CRV を受け取る：1.1 ドル分で 1 個。useUnderlying が true（Aave への預け入れ）は凍結中なので取り消し。
    function add_liquidity(uint256[3] calldata a, uint256 minMint, bool useUnderlying) external returns (uint256 mint) {
        require(!useUnderlying, "frozen");
        for (uint256 k = 0; k < 3; k++) {
            if (a[k] == 0) continue;
            Token(coins[k]).transferFrom(msg.sender, address(this), a[k]);
            mint += a[k] * 1e12 * 10 / 11;
        }
        require(mint >= minMint, "mint");
        Token(lp).transfer(msg.sender, mint);
    }

    function remove_liquidity_one_coin(uint256 amount, int128 i, uint256, bool useUnderlying) external returns (uint256 out) {
        require(useUnderlying, "u");
        Token(lp).transferFrom(msg.sender, address(this), amount);
        out = amount * 11 / 10 / 1e12;
        uint256 k = uint256(uint128(i));
        Token(underlying_coins[k]).transferFrom2(coins[k], msg.sender, out);
    }

    function remove_liquidity_imbalance(uint256[3] calldata a, uint256 maxBurn, bool useUnderlying) external returns (uint256 burn) {
        require(useUnderlying, "u");
        for (uint256 k = 0; k < 3; k++) {
            burn += (a[k] * 1e12 * 10 + 10) / 11;
            if (a[k] > 0) Token(underlying_coins[k]).transferFrom2(coins[k], msg.sender, a[k]);
        }
        require(burn <= maxBurn, "burn");
        Token(lp).transferFrom(msg.sender, address(this), burn);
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
