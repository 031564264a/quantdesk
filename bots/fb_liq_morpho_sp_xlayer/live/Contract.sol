// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Morpho Blue の清算で、担保が ERC-4626 の金庫の株（X Layer の spUSDC・spUSDG）のときに使う契約（2026-12-24 builder-fable-pc）。
/// 流れ：Morpho.liquidate → 担保（金庫の株）がこの契約に届き onMorphoLiquidate →
///   金庫の redeem(株, 自分, 自分) で中身（asset）に払い戻す →
///   asset が借入の通貨でなければ、Uniswap v3 型のプール 1 つで借入の通貨に替える（USDG → USDC）→
///   Morpho が返済額を引き取る → 残り（利益）を owner へ。
/// 元手は要らない（Morpho が先に担保を渡し、返済はコールバックの後に引き取る）。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：
///   - 利益が minProfit に届かなければ NotEnoughProfit で全体が取り消し。失うのはガス代だけ。
///   - 金庫が払い戻せない（手元の現金が足りない・止まっている）なら RedeemFailed で取り消し。
///   - 替えた後の額が返済額に届かなければ SwapShort で取り消し。
///   - 金庫の株や途中の通貨（USDG）がこの契約に残るなら Leftover で取り消し（残るのは借入の通貨だけ）。
///   - 呼べるのは owner だけ。Morpho のコールバックは自分が始めた清算の中だけ、
///     プールのコールバックは「いま呼んでいるプール」からだけ受け付け、払うのは渡すと決めた通貨の、求められた量だけ。
/// owner・morpho はストレージ（slot 0・1）。デプロイ前に state override で仮のアドレスに置いて試算できる。
/// 土台：live/bots/liq_morpho_base の MorphoLiquidator（プールを売る代わりに金庫の払い戻しを入れた）。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IVault {
    function asset() external view returns (address);
    function redeem(uint256 shares, address receiver, address owner_) external returns (uint256);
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

interface ICLPool {
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1);
}

contract MorphoVaultLiquidator {
    address public owner; // slot 0
    address public morpho; // slot 1
    uint256 private active; // slot 2：liquidate の実行中だけ 1
    address private curPool; // slot 3：いま swap を呼んでいるプール（それ以外は 0）
    address private curTokenIn; // slot 4：そのプールに払う通貨

    uint160 private constant MIN_SQRT = 4295128740; // TickMath.MIN_SQRT_RATIO + 1
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341; // MAX_SQRT_RATIO - 1

    event Liquidated(address indexed borrower, address loan, address collateral, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error NotEnoughProfit(uint256 got, uint256 need);
    error SwapShort(uint256 got, uint256 need);
    error BadRoute();
    error TokenCallFailed();
    error RedeemFailed();
    error Leftover(address token, uint256 amount);

    constructor(address owner_, address morpho_) {
        owner = owner_;
        morpho = morpho_;
    }

    /// 清算を 1 回。seizedAssets か repaidShares のどちらか一方だけを 0 でなくする（Morpho の決まり）。
    /// pool：金庫の中身（asset）が借入の通貨なら 0。違うなら asset → 借入の通貨の Uniswap v3 型のプール。
    /// 利益（借入の通貨の増分）が minProfit 未満なら取り消し。利益は owner に送る。
    function liquidate(
        MarketParams calldata mp,
        address borrower,
        uint256 seizedAssets,
        uint256 repaidShares,
        address pool,
        uint256 minProfit
    ) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        address asset = IVault(mp.collateralToken).asset();
        if ((pool == address(0)) != (asset == mp.loanToken)) revert BadRoute();
        active = 1;
        uint256[3] memory b; // 前の残高：借入の通貨・金庫の株・金庫の中身
        b[0] = IERC20(mp.loanToken).balanceOf(address(this));
        b[1] = IERC20(mp.collateralToken).balanceOf(address(this));
        b[2] = IERC20(asset).balanceOf(address(this));
        _call(mp, borrower, seizedAssets, repaidShares, abi.encode(mp.collateralToken, asset, mp.loanToken, pool, b[1]));
        profit = _settle(mp.loanToken, mp.collateralToken, asset, b, minProfit);
        emit Liquidated(borrower, mp.loanToken, mp.collateralToken, profit);
    }

    function _call(MarketParams calldata mp, address borrower, uint256 seizedAssets, uint256 repaidShares, bytes memory data) private {
        IMorpho(morpho).liquidate(mp, borrower, seizedAssets, repaidShares, data);
    }

    /// 清算の後：利益を数え、株や途中の通貨が残っていないことを確かめ、借入の通貨を owner へ。
    function _settle(address loan, address vault, address asset, uint256[3] memory b, uint256 minProfit) private returns (uint256 profit) {
        uint256 afterBal = IERC20(loan).balanceOf(address(this));
        profit = afterBal > b[0] ? afterBal - b[0] : 0;
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        uint256 left = IERC20(vault).balanceOf(address(this));
        if (left > b[1]) revert Leftover(vault, left - b[1]);
        if (asset != loan) {
            left = IERC20(asset).balanceOf(address(this));
            if (left > b[2]) revert Leftover(asset, left - b[2]);
        }
        active = 0;
        if (afterBal > 0) _transfer(loan, owner, afterBal);
    }

    /// Morpho のコールバック：担保（金庫の株）は受け取り済み。払い戻し、要れば替え、返済額 repaidAssets を承認する。
    function onMorphoLiquidate(uint256 repaidAssets, bytes calldata data) external {
        if (msg.sender != morpho || active != 1) revert BadCallback();
        (address vault, address asset, address loan, address pool, uint256 sharesBefore) = abi.decode(data, (address, address, address, address, uint256));
        uint256 shares = IERC20(vault).balanceOf(address(this)) - sharesBefore; // 今回受け取った分だけ
        if (shares == 0) revert BadRoute();
        uint256 a0 = IERC20(asset).balanceOf(address(this));
        (bool ok,) = vault.call(abi.encodeWithSelector(IVault.redeem.selector, shares, address(this), address(this)));
        if (!ok) revert RedeemFailed();
        uint256 got = IERC20(asset).balanceOf(address(this)) - a0;
        if (got == 0) revert RedeemFailed();
        if (asset != loan) {
            bool zeroForOne = asset < loan; // token0 はアドレスの小さい方
            curPool = pool;
            curTokenIn = asset;
            ICLPool(pool).swap(address(this), zeroForOne, int256(got), zeroForOne ? MIN_SQRT : MAX_SQRT, "");
            curPool = address(0);
            curTokenIn = address(0);
        }
        uint256 have = IERC20(loan).balanceOf(address(this));
        if (have < repaidAssets) revert SwapShort(have, repaidAssets);
        _approve(loan, morpho, repaidAssets);
    }

    /// プールのコールバック：いま呼んでいるプールにだけ、渡すと決めた通貨を、求められた量だけ払う。
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();
        uint256 pay = amount0Delta > 0 ? uint256(amount0Delta) : uint256(amount1Delta);
        _transfer(curTokenIn, msg.sender, pay);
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
