// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// tests/test_fb_liq_euler_hyperevm_f9bb.py（と写し元 test_fb_liq_euler_arb_0a1e.py）が手元の EVM に置く、トークン・貸し手・プール・Euler（EVC と vault）のまね（本番では使わない）。
// Token・MockMorpho・MockPair・MockCLPool・MockMulticall は fb_redeem_base_6b29 のまねの写し（単位どうしは import しない）。

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    uint8 public decimals;

    event Transfer(address indexed from, address indexed to, uint256 value);

    constructor(uint8 d) {
        decimals = d;
    }

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
        emit Transfer(address(0), to, a);
    }

    /// Liquity の LUSDToken.burn のまね（TroveManager が償還者から焼く）。
    function burn(address from, uint256 a) external {
        balanceOf[from] -= a;
        emit Transfer(from, address(0), a);
    }

    function approve(address s, uint256 a) external returns (bool) {
        allowance[msg.sender][s] = a;
        return true;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        emit Transfer(msg.sender, to, a);
        return true;
    }

    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        allowance[f][msg.sender] -= a;
        balanceOf[f] -= a;
        balanceOf[to] += a;
        emit Transfer(f, to, a);
        return true;
    }
}


interface IMorphoCb {
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external;
}

/// Morpho Blue の flashLoan のまね（手数料なし。貸して、呼び戻して、引き取る）。
contract MockMorpho {
    event FlashLoan(address indexed caller, address indexed token, uint256 assets);

    function flashLoan(address token, uint256 assets, bytes calldata data) external {
        emit FlashLoan(msg.sender, token, assets);
        Token(token).transfer(msg.sender, assets);
        IMorphoCb(msg.sender).onMorphoFlashLoan(assets, data);
        Token(token).transferFrom(msg.sender, address(this), assets);
    }
}

/// Uniswap v2 型のペアのまね（0.3%）。
contract MockPair {
    address public token0;
    address public token1;
    uint256 private r0;
    uint256 private r1;

    event Swap(address indexed sender, uint256 amount0In, uint256 amount1In, uint256 amount0Out, uint256 amount1Out, address indexed to);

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
        emit Swap(msg.sender, in0, in1, o0, o1, to);
    }
}


interface ICLCb {
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata data) external;
    function algebraSwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata data) external;
    function pancakeV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata data) external;
}

/// 集中流動性プールのまね：決まった比率（token0 1 個 = rate/1e18 個の token1）で全量を替える。
/// cb は呼び戻しの名前（0 = Uniswap v3、1 = Algebra、2 = Pancake v3）。
contract MockCLPool {
    address public token0;
    address public token1;
    uint256 public rate;
    uint8 public cb;

    event Swap(address indexed sender, address indexed recipient, int256 amount0, int256 amount1, uint160 sqrtPriceX96, uint128 liquidity, int24 tick);

    constructor(address a, address b, uint256 rateAtoB, uint8 cb_) {
        if (a < b) {
            (token0, token1, rate) = (a, b, rateAtoB);
        } else {
            (token0, token1, rate) = (b, a, 1e36 / rateAtoB);
        }
        cb = cb_;
    }

    function setRate(address a, uint256 rateAtoB) external {
        rate = a == token0 ? rateAtoB : 1e36 / rateAtoB;
    }

    function _back(int256 a0, int256 a1, bytes calldata data) private {
        if (cb == 0) ICLCb(msg.sender).uniswapV3SwapCallback(a0, a1, data);
        else if (cb == 1) ICLCb(msg.sender).algebraSwapCallback(a0, a1, data);
        else ICLCb(msg.sender).pancakeV3SwapCallback(a0, a1, data);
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
            _back(amount0, amount1, data);
            require(Token(token0).balanceOf(address(this)) >= b + amtIn, "IIA");
        } else {
            uint256 out = amtIn * 1e18 / rate;
            Token(token0).transfer(recipient, out);
            (amount0, amount1) = (-int256(out), int256(amtIn));
            uint256 b = Token(token1).balanceOf(address(this));
            _back(amount0, amount1, data);
            require(Token(token1).balanceOf(address(this)) >= b + amtIn, "IIA");
        }
        emit Swap(msg.sender, recipient, amount0, amount1, 0, 0, 0);
    }
}


/// Multicall3 の tryAggregate のまね（単位のふるいが使う）。
contract MockMulticall {
    struct Call {
        address target;
        bytes callData;
    }

    struct Result {
        bool success;
        bytes returnData;
    }

    function tryAggregate(bool requireSuccess, Call[] calldata calls) external returns (Result[] memory r) {
        r = new Result[](calls.length);
        for (uint256 i = 0; i < calls.length; i++) {
            (r[i].success, r[i].returnData) = calls[i].target.call(calls[i].callData);
            require(r[i].success || !requireSuccess, "mc");
        }
    }
}

/// Curve の stableswap のまね：桁だけ合わせて 1:1 で替え、手数料（bps）を引く。
contract MockCurvePool {
    address[] public coins;
    uint256 public feeBps;

    constructor(address a, address b, uint256 feeBps_) {
        coins.push(a);
        coins.push(b);
        feeBps = feeBps_;
    }

    function exchange(int128 i, int128 j, uint256 dx, uint256 minDy) external {
        address tin = coins[uint256(uint128(i))];
        address tout = coins[uint256(uint128(j))];
        Token(tin).transferFrom(msg.sender, address(this), dx);
        uint256 out = dx * 10 ** Token(tout).decimals() / 10 ** Token(tin).decimals() * (10000 - feeBps) / 10000;
        require(out >= minDy, "slippage");
        Token(tout).transfer(msg.sender, out);
    }
}

/// Euler の EVC のまね：controller は口座に 1 つ。batch は項目を順に呼び、終わりに controller が付いたままの口座の健全さを確かめる。
contract MockEVC {
    struct BatchItem {
        address targetContract;
        address onBehalfOfAccount;
        uint256 value;
        bytes data;
    }

    mapping(address => address) public controllerOf;
    mapping(address => address[]) private colls;
    address public current; // batch の中で、いま誰の代わりに呼んでいるか
    bool public deferred; // batch の中（口座の検査は終わりにまとめて行う）

    event ControllerStatus(address indexed account, address indexed controller, bool enabled);

    /// テスト用：借り手の口座を作る（本物では借り手が自分で enableController・enableCollateral を呼ぶ）。
    function setAccount(address account, address controller, address[] calldata collaterals) external {
        controllerOf[account] = controller;
        colls[account] = collaterals;
        emit ControllerStatus(account, controller, true);
    }

    function enableController(address account, address vault) external {
        require(msg.sender == account, "E_NotAuthorized");
        require(controllerOf[account] == address(0) || controllerOf[account] == vault, "E_ControllerViolation");
        controllerOf[account] = vault;
        emit ControllerStatus(account, vault, true);
    }

    function disableController(address account) external {
        require(msg.sender == controllerOf[account], "E_NotController");
        controllerOf[account] = address(0);
        emit ControllerStatus(account, msg.sender, false);
    }

    function getCollaterals(address account) external view returns (address[] memory) {
        return colls[account];
    }

    function batch(BatchItem[] calldata items) external {
        require(!deferred, "E_Reentrancy");
        deferred = true;
        for (uint256 i = 0; i < items.length; i++) {
            require(items[i].onBehalfOfAccount == msg.sender, "E_NotAuthorized");
            current = msg.sender;
            (bool ok, bytes memory ret) = items[i].targetContract.call(items[i].data);
            if (!ok) {
                assembly {
                    revert(add(ret, 32), mload(ret))
                }
            }
        }
        current = address(0);
        deferred = false;
        address c = controllerOf[msg.sender];
        if (c != address(0)) require(MockEVault(c).healthy(msg.sender), "E_AccountLiquidity");
    }
}

/// Euler の vault（EVK）のまね。借入 vault にも担保 vault にも使う。値打ちは px（資産 1 個（最小単位）の値 ×1e18）で数える。
contract MockEVault {
    address public asset;
    MockEVC public evc;
    mapping(address => uint256) public balanceOf; // 持分
    mapping(address => uint256) public debtOf;
    mapping(address => uint256) public ltv; // 担保 vault → 清算の LTV（1e4 = 100%）
    uint256 public px;
    uint256 public sharePrice = 1e18; // 持分 1 個 = sharePrice/1e18 個の資産
    uint256 public discountBps;
    bool public coolOff;

    event Liquidate(address indexed liquidator, address indexed violator, address collateral, uint256 repayAssets, uint256 yieldBalance);

    constructor(address asset_, address evc_, uint256 px_, uint256 discountBps_) {
        asset = asset_;
        evc = MockEVC(evc_);
        px = px_;
        discountBps = discountBps_;
    }

    function EVC() external view returns (address) {
        return address(evc);
    }

    // ----- テスト用の設定 -----
    function setShares(address who, uint256 a) external {
        balanceOf[who] = a;
    }

    function setDebt(address who, uint256 a) external {
        debtOf[who] = a;
    }

    function setLtv(address coll, uint256 v) external {
        ltv[coll] = v;
    }

    function setPx(uint256 v) external {
        px = v;
    }

    function setSharePrice(uint256 v) external {
        sharePrice = v;
    }

    function setCoolOff(bool v) external {
        coolOff = v;
    }

    function emitLiquidate(address liquidator, address violator, address collateral, uint256 repay_, uint256 yield_) external {
        emit Liquidate(liquidator, violator, collateral, repay_, yield_);
    }

    // ----- 読む -----
    function convertToAssets(uint256 shares) public view returns (uint256) {
        return shares * sharePrice / 1e18;
    }

    function valueOf(address who) public view returns (uint256) {
        return convertToAssets(balanceOf[who]) * px / 1e18;
    }

    function accountLiquidity(address account, bool) public view returns (uint256 collateralValue, uint256 liabilityValue) {
        require(evc.controllerOf(account) == address(this), "E_NoLiability");
        address[] memory cs = evc.getCollaterals(account);
        for (uint256 i = 0; i < cs.length; i++) {
            collateralValue += MockEVault(cs[i]).valueOf(account) * ltv[cs[i]] / 10000;
        }
        liabilityValue = debtOf[account] * px / 1e18;
    }

    function healthy(address account) external view returns (bool) {
        (uint256 c, uint256 l) = accountLiquidity(account, false);
        return c >= l;
    }

    function checkLiquidation(address liquidator, address violator, address collateral)
        public
        view
        returns (uint256 maxRepay, uint256 maxYield)
    {
        require(liquidator != violator, "E_SelfLiquidation");
        require(ltv[collateral] > 0, "E_BadCollateral");
        require(!coolOff, "E_LiquidationCoolOff");
        (uint256 c, uint256 l) = accountLiquidity(violator, true);
        if (c >= l) return (0, 0);
        maxYield = MockEVault(collateral).balanceOf(violator);
        uint256 yieldValue = MockEVault(collateral).valueOf(violator);
        uint256 repayValue = yieldValue * 10000 / (10000 + discountBps);
        if (repayValue > l) {
            maxYield = maxYield * l / repayValue;
            repayValue = l;
        }
        maxRepay = repayValue * 1e18 / px;
    }

    // ----- 動かす -----
    function _auth() private view returns (address) {
        return msg.sender == address(evc) ? evc.current() : msg.sender;
    }

    function _check(address account) private view {
        if (evc.deferred()) return;
        address c = evc.controllerOf(account);
        if (c != address(0)) require(MockEVault(c).healthy(account), "E_AccountLiquidity");
    }

    function liquidate(address violator, address collateral, uint256 repayAssets, uint256 minYieldBalance) external {
        address account = _auth();
        require(evc.controllerOf(account) == address(this), "E_ControllerDisabled");
        (uint256 maxRepay, uint256 maxYield) = checkLiquidation(account, violator, collateral);
        require(repayAssets <= maxRepay, "E_ExcessiveRepayAmount");
        if (repayAssets == 0) return;
        uint256 y = maxYield * repayAssets / maxRepay;
        require(y >= minYieldBalance, "E_MinYield");
        debtOf[violator] -= repayAssets;
        debtOf[account] += repayAssets;
        MockEVault(collateral).seize(violator, account, y);
        emit Liquidate(account, violator, collateral, repayAssets, y);
        _check(account);
    }

    function seize(address from, address to, uint256 shares) external {
        balanceOf[from] -= shares;
        balanceOf[to] += shares;
    }

    function repay(uint256 amount, address receiver) external returns (uint256) {
        address account = _auth();
        if (amount == type(uint256).max) amount = debtOf[receiver];
        Token(asset).transferFrom(account, address(this), amount);
        debtOf[receiver] -= amount;
        return amount;
    }

    function disableController() external {
        address account = _auth();
        require(debtOf[account] == 0, "E_OutstandingDebt");
        evc.disableController(account);
    }

    function redeem(uint256 shares, address receiver, address owner_) external returns (uint256 assets) {
        address account = _auth();
        require(owner_ == account, "E_InsufficientAllowance");
        balanceOf[owner_] -= shares;
        assets = convertToAssets(shares);
        require(Token(asset).balanceOf(address(this)) >= assets, "E_InsufficientCash");
        Token(asset).transfer(receiver, assets);
        _check(account);
    }
}
