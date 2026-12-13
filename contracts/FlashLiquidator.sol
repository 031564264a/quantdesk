// SPDX-License-Identifier: MIT
// UNTESTED SKELETON — この環境ではコンパイル・テストしていない。Aave のアドレス・ルーターは実チェーンの値で設定し、
// メインネットのフォーク（anvil --fork-url など）で清算を再現してから使うこと。
pragma solidity ^0.8.24;

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
    function approve(address, uint256) external returns (bool);
    function transfer(address, uint256) external returns (bool);
}

interface IPool {
    function flashLoanSimple(address receiver, address asset, uint256 amount, bytes calldata params, uint16 referral) external;
    function liquidationCall(address collateral, address debt, address user, uint256 debtToCover, bool receiveAToken) external;
}

interface ISwapRouter {
    // Uniswap V3 SwapRouter02 の exactInputSingle 相当
    struct ExactInputSingleParams {
        address tokenIn; address tokenOut; uint24 fee; address recipient;
        uint256 amountIn; uint256 amountOutMinimum; uint160 sqrtPriceLimitX96;
    }
    function exactInputSingle(ExactInputSingleParams calldata) external payable returns (uint256);
}

contract FlashLiquidator {
    address public immutable owner;
    IPool public immutable pool;
    ISwapRouter public immutable router;

    struct Job {
        address collateral;
        address debt;
        address user;
        uint256 debtToCover;
        uint24 swapFee;
        uint256 minProfit;   // debt 資産建て
    }

    error NotOwner();
    error NotPool();
    error Unprofitable(uint256 got, uint256 owed);

    constructor(address _pool, address _router) {
        owner = msg.sender;
        pool = IPool(_pool);
        router = ISwapRouter(_router);
    }

    function liquidate(Job calldata job) external {
        if (msg.sender != owner) revert NotOwner();
        pool.flashLoanSimple(address(this), job.debt, job.debtToCover, abi.encode(job), 0);
    }

    /// Aave から呼ばれる: 返済 → 担保受取 → 借入資産へスワップ → フラッシュローン返済 → 利益確認
    function executeOperation(address asset, uint256 amount, uint256 premium, address initiator, bytes calldata params)
        external returns (bool)
    {
        if (msg.sender != address(pool) || initiator != address(this)) revert NotPool();
        Job memory job = abi.decode(params, (Job));

        IERC20(asset).approve(address(pool), amount);
        pool.liquidationCall(job.collateral, job.debt, job.user, amount, false);

        uint256 seized = IERC20(job.collateral).balanceOf(address(this));
        IERC20(job.collateral).approve(address(router), seized);
        router.exactInputSingle(ISwapRouter.ExactInputSingleParams({
            tokenIn: job.collateral, tokenOut: asset, fee: job.swapFee, recipient: address(this),
            amountIn: seized, amountOutMinimum: amount + premium + job.minProfit, sqrtPriceLimitX96: 0
        }));

        uint256 owed = amount + premium;
        uint256 bal = IERC20(asset).balanceOf(address(this));
        if (bal < owed + job.minProfit) revert Unprofitable(bal, owed);
        IERC20(asset).approve(address(pool), owed);   // Aave がここから回収する
        return true;
    }

    function withdraw(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        IERC20(token).transfer(owner, amount);
    }
}
