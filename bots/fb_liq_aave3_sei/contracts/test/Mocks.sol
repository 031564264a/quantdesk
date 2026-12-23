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
    function liquidationCall(address coll, address debt, address user, uint256 debtToCover, bool) external {
        require(unhealthy[user], "45");
        uint256 owed = Token(vTok[debt]).balanceOf(user);
        uint256 pay = debtToCover > owed ? owed : debtToCover;
        Token(debt).transferFrom(msg.sender, address(this), pay);
        uint256 seize = pay * price[debt] * (10 ** Token(coll).decimals()) * bonusBps / (price[coll] * (10 ** Token(debt).decimals()) * 10000);
        Token(coll).transfer(msg.sender, seize);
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

/// 売り切れないプールのまね（fb_liq_aave3_xlayer の「売り残しは取り消す」のテスト用）：受け取る側は全量ぶん渡すが、払う側は半分しか引き取らない。
contract MockHalfPool {
    address public token0;
    address public token1;

    constructor(address a, address b) {
        (token0, token1) = a < b ? (a, b) : (b, a);
    }

    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1)
    {
        uint256 amtIn = uint256(amountSpecified);
        Token(zeroForOne ? token1 : token0).transfer(recipient, amtIn);
        (amount0, amount1) = zeroForOne ? (int256(amtIn / 2), -int256(amtIn)) : (-int256(amtIn), int256(amtIn / 2));
        ICLCb(msg.sender).uniswapV3SwapCallback(amount0, amount1, data);
    }
}

/// 呼び返しの名前（関数番号）を選べる集中流動性プールのまね（fb_liq_aave3_sei：DragonSwap・工場 0x0596a046・Algebra 型）。替え方は MockCLPool と同じ。
contract MockNamedPool {
    address public token0;
    address public token1;
    uint256 public rate;
    bytes4 public cb;

    constructor(address a, address b, uint256 rateAtoB, bytes4 cb_) {
        (token0, token1, rate) = a < b ? (a, b, rateAtoB) : (b, a, 1e36 / rateAtoB);
        cb = cb_;
    }

    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1)
    {
        uint256 amtIn = uint256(amountSpecified);
        uint256 out = zeroForOne ? amtIn * rate / 1e18 : amtIn * 1e18 / rate;
        Token(zeroForOne ? token1 : token0).transfer(recipient, out);
        (amount0, amount1) = zeroForOne ? (int256(amtIn), -int256(out)) : (-int256(out), int256(amtIn));
        Token tin = Token(zeroForOne ? token0 : token1);
        uint256 b = tin.balanceOf(address(this));
        (bool ok,) = msg.sender.call(abi.encodeWithSelector(cb, amount0, amount1, data));
        require(ok && tin.balanceOf(address(this)) >= b + amtIn, "IIA");
    }
}
