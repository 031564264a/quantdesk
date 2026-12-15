// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Morpho Blue の清算を 1 つのトランザクションで行う契約（live/bots/liq_morpho_base）。
/// 流れ：Morpho.liquidate を呼ぶ → Morpho が担保をこの契約に送り onMorphoLiquidate を呼ぶ →
///       担保を Uniswap v3（SwapRouter02）で借入の資産に替える → Morpho が返済額を引き取る → 残り（利益）を owner へ。
/// 元手は要らない（Morpho が先に担保を渡し、返済はコールバックの後に引き取るため。手数料もかからない）。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：
///   - 利益が minProfit に届かなければ NotEnoughProfit で全体がリバートし、失うのはガス代だけ。
///   - スワップの最低受取額は返済額なので、返せない取引は必ずリバートする。
///   - 呼べるのは owner（KMS の署名鍵のアドレス）だけ。コールバックは自分が始めた清算の中でだけ受け付ける。
/// owner・morpho・router はストレージ（slot 0・1・2）。デプロイ前に state override で仮のアドレスに置いて試算できる。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

struct MarketParams {
    address loanToken;
    address collateralToken;
    address oracle;
    address irm;
    uint256 lltv;
}

interface IMorpho {
    function liquidate(
        MarketParams memory marketParams,
        address borrower,
        uint256 seizedAssets,
        uint256 repaidShares,
        bytes memory data
    ) external returns (uint256, uint256);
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
}

contract MorphoLiquidator {
    address public owner; // slot 0
    address public morpho; // slot 1
    address public router; // slot 2
    uint256 private active; // slot 3：liquidate の実行中だけ 1

    event Liquidated(address indexed borrower, address loan, address collateral, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error NotEnoughProfit(uint256 got, uint256 need);
    error TokenCallFailed();

    constructor(address owner_, address morpho_, address router_) {
        owner = owner_;
        morpho = morpho_;
        router = router_;
    }

    /// 清算を 1 回。seizedAssets か repaidShares のどちらか一方だけを 0 でなくする（Morpho の決まり）。
    /// 利益（借入の資産の増分）が minProfit 未満ならリバート。利益と残った担保は owner に送る。
    function liquidate(
        MarketParams calldata mp,
        address borrower,
        uint256 seizedAssets,
        uint256 repaidShares,
        uint24 fee,
        uint256 minProfit
    ) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        active = 1;
        uint256 before = IERC20(mp.loanToken).balanceOf(address(this));
        IMorpho(morpho).liquidate(mp, borrower, seizedAssets, repaidShares, abi.encode(mp.collateralToken, mp.loanToken, fee));
        uint256 afterBal = IERC20(mp.loanToken).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        active = 0;
        if (afterBal > 0) _transfer(mp.loanToken, owner, afterBal);
        emit Liquidated(borrower, mp.loanToken, mp.collateralToken, profit);
    }

    /// Morpho のコールバック：担保は受け取り済み。返済額 repaidAssets を払えるように担保を替えて承認する。
    function onMorphoLiquidate(uint256 repaidAssets, bytes calldata data) external {
        if (msg.sender != morpho || active != 1) revert BadCallback();
        (address collateral, address loan, uint24 fee) = abi.decode(data, (address, address, uint24));
        if (collateral != loan) {
            uint256 got = IERC20(collateral).balanceOf(address(this));
            _approve(collateral, router, got);
            ISwapRouter02(router).exactInputSingle(
                ISwapRouter02.ExactInputSingleParams({
                    tokenIn: collateral,
                    tokenOut: loan,
                    fee: fee,
                    recipient: address(this),
                    amountIn: got,
                    amountOutMinimum: repaidAssets,
                    sqrtPriceLimitX96: 0
                })
            );
            _approve(collateral, router, 0);
        }
        _approve(loan, morpho, repaidAssets);
    }

    /// 契約に残ったトークンを owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        _transfer(token, owner, amount);
    }

    function _transfer(address token, address to, uint256 amount) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(0xa9059cbb, to, amount));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }

    function _approve(address token, address spender, uint256 amount) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(0x095ea7b3, spender, 0));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
        if (amount == 0) return;
        (ok, ret) = token.call(abi.encodeWithSelector(0x095ea7b3, spender, amount));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }
}
