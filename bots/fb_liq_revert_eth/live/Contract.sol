// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Revert Lend（Uniswap v3 の LP を担保に USDC を貸す金庫）の清算を 1 つのトランザクションで行う契約（bots/fb_liq_revert_base・fb_liq_revert_arb・fb_liq_revert_eth、2026-12-24 earner-pc）。
/// 流れ：
///   1. USDC を Morpho のフラッシュローン（手数料 0）で受け取る
///   2. 金庫の liquidate(tokenId, …) → 金庫が USDC を引き取り、LP をほどいた token0・token1 を渡す。金庫は作る時に決めた 1 つだけ
///   3. token0・token1 を、それぞれの道（最大 2 段、Uniswap v3 か PancakeSwap v3 のプール）で全部 USDC に替える
///   4. フラッシュローンを返す → 残りの USDC が利益。同じ取引の中で owner へ
/// 1 回の最大損失の保証（guarantor: flashloan_revert）：返済に足りない・利益が minProfit 未満・売り残し・受け取った量が金庫の言う量と違う、はどれも全体が取り消し。失うのはガス代だけ。
/// 呼べるのは owner だけ。呼び返しは、自分が始めた清算の中で Morpho・いま使っているプールからだけ受ける。始める前から契約にあった残高は利益に数えない。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IMorpho {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}

interface IRevertVault {
    struct LiquidateParams {
        uint256 tokenId;
        uint256 amount0Min;
        uint256 amount1Min;
        address recipient;
        bytes permitData;
        uint256 deadline;
    }

    function liquidate(LiquidateParams calldata params) external returns (uint256 amount0, uint256 amount1);
}

interface IV3Pool {
    function swap(address to, bool zeroForOne, int256 amount, uint160 limit, bytes calldata data) external returns (int256, int256);
}

struct Hop {
    address pool;
    address tokenOut;
}

contract RevertLiquidator {
    address public owner; // slot 0
    address public morpho; // slot 1
    address public vault; // slot 2
    address public usdc; // slot 3
    uint256 private active; // slot 4：liquidate の実行中だけ 1
    address private curPool; // slot 5：いま呼び返しを受けるプール
    address private curToken; // slot 6：そのプールに払う通貨

    event Liquidated(uint256 indexed tokenId, uint256 profit);

    error NotOwner();
    error Busy();
    error BadCallback();
    error BadRoute();
    error WrongTokens(uint256 got0, uint256 got1);
    error SwapShort(uint256 got, uint256 need);
    error NotEnoughProfit(uint256 got, uint256 need);
    error Leftover(address token, uint256 amount);
    error TokenCallFailed();

    constructor(address owner_, address morpho_, address vault_, address usdc_) {
        owner = owner_;
        morpho = morpho_;
        vault = vault_;
        usdc = usdc_;
    }

    /// route が空なのは、その通貨が USDC そのもののとき（か、受け取りが 0 のとき）だけ
    function liquidate(uint256 tokenId, address token0, address token1, uint256 repay, Hop[] calldata route0, Hop[] calldata route1, uint256 minProfit)
        external
        returns (uint256 profit)
    {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (token0 == token1 || route0.length > 2 || route1.length > 2) revert BadRoute();
        active = 1;
        uint256 before = IERC20(usdc).balanceOf(address(this));
        IMorpho(morpho).flashLoan(usdc, repay, abi.encode(tokenId, token0, token1, route0, route1));
        uint256 afterBal = IERC20(usdc).balanceOf(address(this));
        if (afterBal < before) revert SwapShort(afterBal, before);
        profit = afterBal - before;
        if (profit < minProfit || profit == 0) revert NotEnoughProfit(profit, minProfit);
        active = 0;
        _call(usdc, abi.encodeWithSelector(0xa9059cbb, owner, profit));
        emit Liquidated(tokenId, profit);
    }

    /// Morpho の呼び返し。返済は Morpho が引き取る（承認する）。
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external {
        if (msg.sender != morpho || active != 1) revert BadCallback();
        (uint256 tokenId, address token0, address token1, Hop[] memory route0, Hop[] memory route1) =
            abi.decode(data, (uint256, address, address, Hop[], Hop[]));
        (uint256 got0, uint256 got1) = _take(tokenId, token0, token1, assets);
        _sell(token0, got0, route0);
        _sell(token1, got1, route1);
        uint256 have = IERC20(usdc).balanceOf(address(this));
        if (have < assets) revert SwapShort(have, assets);
        _approve(usdc, morpho, assets);
    }

    /// 金庫に清算させ、届いた量が金庫の返り値と同じかを見る（違う通貨を渡されて契約に閉じ込められるのを防ぐ）
    function _take(uint256 tokenId, address token0, address token1, uint256 assets) private returns (uint256 got0, uint256 got1) {
        uint256 b0 = IERC20(token0).balanceOf(address(this));
        uint256 b1 = IERC20(token1).balanceOf(address(this));
        uint256 bu = IERC20(usdc).balanceOf(address(this));
        _approve(usdc, vault, assets);
        (got0, got1) = IRevertVault(vault).liquidate(IRevertVault.LiquidateParams(tokenId, 0, 0, address(this), "", block.timestamp));
        _approve(usdc, vault, 0);
        // USDC の側は、払った分と受け取った分が混ざるので、払いが借りた額を超えていないことだけを見る
        if (token0 == usdc) {
            if (IERC20(token1).balanceOf(address(this)) - b1 != got1 || IERC20(usdc).balanceOf(address(this)) + assets < bu + got0) revert WrongTokens(got0, got1);
        } else if (token1 == usdc) {
            if (IERC20(token0).balanceOf(address(this)) - b0 != got0 || IERC20(usdc).balanceOf(address(this)) + assets < bu + got1) revert WrongTokens(got0, got1);
        } else if (IERC20(token0).balanceOf(address(this)) - b0 != got0 || IERC20(token1).balanceOf(address(this)) - b1 != got1) {
            revert WrongTokens(got0, got1);
        }
    }

    function _sell(address token, uint256 amount, Hop[] memory route) private {
        if (token == usdc || amount == 0) return;
        if (route.length == 0 || route[route.length - 1].tokenOut != usdc) revert BadRoute();
        for (uint256 k = 0; k < route.length; k++) {
            Hop memory h = route[k];
            if (amount == 0 || h.tokenOut == token) revert BadRoute();
            uint256 in0 = IERC20(token).balanceOf(address(this)) - amount;
            uint256 out0 = IERC20(h.tokenOut).balanceOf(address(this));
            curPool = h.pool;
            curToken = token;
            bool z = token < h.tokenOut;
            IV3Pool(h.pool).swap(address(this), z, int256(amount), z ? 4295128740 : 1461446703485210103287273052203988822378723970341, "");
            curPool = address(0);
            uint256 left = IERC20(token).balanceOf(address(this));
            if (left != in0) revert Leftover(token, left);
            amount = IERC20(h.tokenOut).balanceOf(address(this)) - out0;
            token = h.tokenOut;
        }
    }

    /// Uniswap v3 のプールの呼び返し。いま使っているプールにだけ、いま売っている通貨を払う。
    function uniswapV3SwapCallback(int256 a0, int256 a1, bytes calldata) external {
        if (msg.sender != curPool || active != 1) revert BadCallback();
        _pay(a0, a1);
    }

    /// PancakeSwap v3 のプールの呼び返し（中身は同じ）。
    function pancakeV3SwapCallback(int256 a0, int256 a1, bytes calldata) external {
        if (msg.sender != curPool || active != 1) revert BadCallback();
        _pay(a0, a1);
    }

    function _pay(int256 a0, int256 a1) private {
        _call(curToken, abi.encodeWithSelector(0xa9059cbb, curPool, uint256(a0 > 0 ? a0 : a1)));
    }

    /// 契約に残ったトークンを owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        _call(token, abi.encodeWithSelector(0xa9059cbb, owner, amount));
    }

    function _approve(address token, address spender, uint256 amount) private {
        _call(token, abi.encodeWithSelector(0x095ea7b3, spender, amount));
    }

    // bool を返さないトークンにも対応する
    function _call(address token, bytes memory data) private {
        (bool ok, bytes memory ret) = token.call(data);
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }
}
