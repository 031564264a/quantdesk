// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Aave v3 の清算を 1 つのトランザクションで完結させる契約（live/bots/liq_flash_l2）。
/// 流れ：Aave のフラッシュローンで返済額を借りる → liquidationCall で担保を受け取る →
///       Uniswap v3（SwapRouter02）で担保を借りた資産に替える → ローン＋手数料を返す → 残りを owner に送る。
/// 1 回の最大損失の保証（guarantor: flashloan_revert）：
///   - 利益が minProfit に届かなければ NotEnoughProfit で全体がリバートし、失うのはガス代だけ。
///   - スワップの最低受取額は「ローン＋手数料」なので、返せない取引は必ずリバートする。
///   - 呼べるのは owner（KMS の署名鍵のアドレス）だけ。フラッシュローンのコールバックは自分が始めたときだけ受け付ける。
/// owner・pool・router をストレージ（slot 0・1・2）に置くのは、デプロイ前に eth_call の state override で
/// この契約を仮のアドレスに置いて試算するため（試し打ちモード）。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IPool {
    function flashLoanSimple(address receiver, address asset, uint256 amount, bytes calldata params, uint16 referralCode)
        external;
    function liquidationCall(address collateralAsset, address debtAsset, address user, uint256 debtToCover, bool receiveAToken)
        external;
}

interface ISwapRouter02 {
    struct ExactInputSingleParams {
        address tokenIn;
        address tokenOut;
        uint24 fee;
        address recipient;
        uint256 amountIn;
        uint256 amountOutMinimum;
        uint160 sqrtPriceLimitX96;
    }

    function exactInputSingle(ExactInputSingleParams calldata params) external payable returns (uint256 amountOut);

    struct ExactInputParams {
        bytes path;
        address recipient;
        uint256 amountIn;
        uint256 amountOutMinimum;
    }

    function exactInput(ExactInputParams calldata params) external payable returns (uint256 amountOut);
}

contract FlashLiquidator {
    address public owner; // slot 0
    address public pool; // slot 1
    address public router; // slot 2
    uint256 private active; // slot 3：liquidate の実行中だけ 1

    event Liquidated(address indexed user, address collateral, address debt, uint256 debtToCover, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error NotEnoughProfit(uint256 got, uint256 need);
    error TokenCallFailed();
    error BadPath();

    constructor(address owner_, address pool_, address router_) {
        owner = owner_;
        pool = pool_;
        router = router_;
    }

    /// 清算を 1 回行う。利益（debt 資産の増分）が minProfit 未満ならリバート。利益は全額 owner に送る。
    function liquidate(
        address collateral,
        address debt,
        address user,
        uint256 debtToCover,
        bytes calldata path,
        uint256 minProfit
    ) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        active = 1;
        uint256 before = IERC20(debt).balanceOf(address(this));
        IPool(pool).flashLoanSimple(address(this), debt, debtToCover, abi.encode(collateral, user, path), 0);
        uint256 afterBal = IERC20(debt).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        active = 0;
        if (afterBal > 0) _transfer(debt, owner, afterBal);
        emit Liquidated(user, collateral, debt, debtToCover, profit);
    }

    /// Aave のフラッシュローンのコールバック。自分が liquidate の中で始めたものだけ受け付ける。
    function executeOperation(address asset, uint256 amount, uint256 premium, address initiator, bytes calldata params)
        external
        returns (bool)
    {
        if (msg.sender != pool || initiator != address(this) || active != 1) revert BadCallback();
        (address collateral, address user, bytes memory path) = abi.decode(params, (address, address, bytes));
        _approve(asset, pool, amount);
        IPool(pool).liquidationCall(collateral, asset, user, amount, false);
        if (collateral != asset) {
            uint256 got = IERC20(collateral).balanceOf(address(this));
            _approve(collateral, router, got);
            // 12-15 20:15：直のプールが無い担保（Polygon DPI→USDT、Arbitrum WETH→EURS）が試算の大半を落としていた。
            // Uniswap v3 の経路（担保 → 中継の通貨 → 借入）で替えられるようにする。経路の最初は担保、最後は借入の資産でなければ断る
            if (path.length < 43 || _first(path) != collateral || _last(path) != asset) revert BadPath();
            ISwapRouter02(router).exactInput(
                ISwapRouter02.ExactInputParams({
                    path: path,
                    recipient: address(this),
                    amountIn: got,
                    amountOutMinimum: amount + premium
                })
            );
            _approve(collateral, router, 0);
        }
        // ローン＋手数料をプールが引き取れるように承認する（足りなければプール側でリバート）
        _approve(asset, pool, amount + premium);
        return true;
    }

    function _first(bytes memory p) private pure returns (address a) {
        assembly { a := shr(96, mload(add(p, 32))) }
    }

    function _last(bytes memory p) private pure returns (address a) {
        uint256 n = p.length;
        assembly { a := shr(96, mload(add(add(p, 32), sub(n, 20)))) }
    }

    /// 契約に残ったトークンを owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        _transfer(token, owner, amount);
    }

    // USDT のように bool を返さないトークンにも対応する
    function _transfer(address token, address to, uint256 amount) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(0xa9059cbb, to, amount));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }

    // USDT は 0 でない承認を直接変えられないので、いったん 0 にしてから設定する
    function _approve(address token, address spender, uint256 amount) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(0x095ea7b3, spender, 0));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
        if (amount == 0) return;
        (ok, ret) = token.call(abi.encodeWithSelector(0x095ea7b3, spender, amount));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }
}
