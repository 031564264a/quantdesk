// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// tests/test_fb_liq_euler_multi.py が手元の EVM に置くまね（本番では使わない）。
// Token・MockMulticall・MockEVC・MockEVault は fb_liq_euler_base_c64f のまねの写し（単位どうしは import しない）。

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

interface IV3Cb {
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata data) external;
}

/// 集中流動性プールのまね：token0 1 個 = rate/1e18 個の token1（手数料 bps）。正の量＝渡す量、負の量＝ちょうど受け取る量。先に渡してから呼び返しで受け取る。
contract MockV3 {
    address public token0;
    address public token1;
    uint256 public rate;
    uint256 public fee;
    uint256 public cap; // 0 でなければ、1 回に受け取る量はここまで（売り場が尽きた時のまね）

    function setCap(uint256 x) external {
        cap = x;
    }

    constructor(address a, address b, uint256 rateAtoB, uint256 fee_) {
        (token0, token1, rate) = a < b ? (a, b, rateAtoB) : (b, a, 1e36 / rateAtoB);
        fee = fee_;
    }

    function swap(address to, bool z, int256 amount, uint160, bytes calldata data) external returns (int256 a0, int256 a1) {
        uint256 i;
        uint256 o;
        if (amount > 0) {
            i = cap > 0 && uint256(amount) > cap ? cap : uint256(amount);
            o = (z ? i * rate / 1e18 : i * 1e18 / rate) * (10000 - fee) / 10000;
        } else {
            o = uint256(-amount);
            i = (z ? o * 1e18 / rate : o * rate / 1e18) * 10000 / (10000 - fee) + 1;
        }
        (address tin, address tout) = z ? (token0, token1) : (token1, token0);
        Token(tout).transfer(to, o);
        uint256 b = Token(tin).balanceOf(address(this));
        (a0, a1) = z ? (int256(i), -int256(o)) : (-int256(o), int256(i));
        IV3Cb(msg.sender).uniswapV3SwapCallback(a0, a1, data);
        require(Token(tin).balanceOf(address(this)) >= b + i, "IIA");
    }
}

contract MockV3Factory {
    mapping(bytes32 => address) private p;

    function set(address a, address b, uint24 f, address pool) external {
        p[keccak256(abi.encode(a, b, f))] = pool;
        p[keccak256(abi.encode(b, a, f))] = pool;
    }

    function getPool(address a, address b, uint24 f) external view returns (address) {
        return p[keccak256(abi.encode(a, b, f))];
    }
}

interface IAaveCb {
    function executeOperation(address asset, uint256 amount, uint256 premium, address initiator, bytes calldata params) external returns (bool);
}

/// Aave v3 の flashLoanSimple のまね（手数料 0.05%。引き取りは transferFrom）。
contract MockAave {
    function flashLoanSimple(address to, address asset, uint256 amount, bytes calldata params, uint16) external {
        uint256 fee = amount * 5 / 10000;
        Token(asset).transfer(to, amount);
        require(IAaveCb(to).executeOperation(asset, amount, fee, msg.sender, params), "cb");
        Token(asset).transferFrom(to, address(this), amount + fee);
    }
}

/// Fluid の DEX のまね（1:1、手数料 0.05%。桁だけ合わせる）。
contract MockFluid {
    address public t0;
    address public t1;

    constructor(address a, address b) {
        (t0, t1) = (a, b);
    }

    function swapIn(bool z, uint256 amountIn, uint256 minOut, address to) external returns (uint256 out) {
        (address tin, address tout) = z ? (t0, t1) : (t1, t0);
        Token(tin).transferFrom(msg.sender, address(this), amountIn);
        out = amountIn * 10 ** Token(tout).decimals() / 10 ** Token(tin).decimals() * 9995 / 10000;
        require(out >= minOut, "min");
        Token(tout).transfer(to, out);
    }
}

/// ERC-4626 の持分のまね（持分 1 個 = 中身 1.1 個。桁は中身と同じとは限らない）。
contract MockWrap is Token {
    address public asset;
    uint256 public unit; // 中身 1 個の最小単位あたりの持分

    constructor(address a, uint8 d) Token(d) {
        asset = a;
        unit = 10 ** (d - Token(a).decimals());
    }

    function previewMint(uint256 shares) public view returns (uint256) {
        return (shares * 11 / 10 + unit - 1) / unit;
    }

    function mint(uint256 shares, address to) external returns (uint256 a) {
        a = previewMint(shares);
        Token(asset).transferFrom(msg.sender, address(this), a);
        this.mint(to, shares);
    }

    function redeem(uint256 shares, address to, address from) external returns (uint256 a) {
        require(from == msg.sender, "own");
        a = shares * 11 / 10 / unit;
        this.burn(from, shares);
        Token(asset).transfer(to, a);
    }
}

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

    /// 数える通貨（ドル）
    function unitOfAccount() external pure returns (address) {
        return address(840);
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
