// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Arbitrum の Silo v2（115 番 PENDLE・145 番と 152 番 満期の過ぎた PT-sUSDai、借入はどれも USDC）の清算を 1 つのトランザクションで行う契約（bots/fb_liq_silo2_arb、2026-12-24 earner-pc）。
/// 流れ：
///   1. USDC を Morpho のフラッシュローン（手数料 0）で受け取る
///   2. hook.liquidationCall(担保, USDC, 借り手, 額, false) → 担保を受け取る。hook は作る時に決めた 3 つだけ
///   3. route（最大 3 段）で担保を全部 USDC に替える
///   4. フラッシュローンを返す → 残りの USDC が利益。同じ取引の中で owner へ
/// 1 回の最大損失の保証（guarantor: flashloan_revert）：返済に足りない・利益が minProfit 未満・担保か途中の通貨の売り残しは、どれも全体が取り消し。失うのはガス代だけ。
/// 呼べるのは owner だけ。呼び返しは、自分が始めた清算の中で Morpho・いま使っているプールからだけ受ける。始める前から契約にあった残高は利益に数えない。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IMorpho {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}

interface ISiloHook {
    function liquidationCall(address collateralAsset, address debtAsset, address user, uint256 maxDebtToCover, bool receiveSToken)
        external
        returns (uint256 withdrawCollateral, uint256 repayDebtAssets);
}

interface IV3Pool {
    function swap(address to, bool zeroForOne, int256 amount, uint160 limit, bytes calldata data) external returns (int256, int256);
}

interface ICurveI128 {
    function exchange(int128 i, int128 j, uint256 dx, uint256 minDy) external returns (uint256);
}

interface IPendleYT {
    function SY() external view returns (address);
    function redeemPY(address receiver) external returns (uint256 amountSyOut);
}

interface IPendleSY {
    function redeem(address receiver, uint256 shares, address tokenOut, uint256 minOut, bool burnFromInternal) external returns (uint256);
}

/// kind：0 = Uniswap v3 のプール、1 = 番号が int128 の Curve のプール（i・j を使う）、2 = 満期の過ぎた PT を元の通貨に戻す（pool は YT の番地）
struct Hop {
    address pool;
    uint8 kind;
    uint8 i;
    uint8 j;
    address tokenOut;
}

contract SiloArbLiquidator {
    address public owner; // slot 0
    address public morpho; // slot 1
    address public hook0; // slot 2
    address public hook1; // slot 3
    address public hook2; // slot 4
    uint256 private active; // slot 5：liquidate の実行中だけ 1
    address private curPool; // slot 6：いま呼び返しを受けるプール
    address private curToken; // slot 7：そのプールに払う通貨

    address private constant USDC = 0xaf88d065e77c8cC2239327C5EDb3A432268e5831;

    event Liquidated(address indexed user, address hook, uint256 profit);

    error NotOwner();
    error Busy();
    error BadCallback();
    error BadRoute();
    error SwapShort(uint256 got, uint256 need);
    error NotEnoughProfit(uint256 got, uint256 need);
    error Leftover(address token, uint256 amount);
    error TokenCallFailed();

    constructor(address owner_, address morpho_, address hook0_, address hook1_, address hook2_) {
        owner = owner_;
        morpho = morpho_;
        hook0 = hook0_;
        hook1 = hook1_;
        hook2 = hook2_;
    }

    function liquidate(address hook, address collateral, address user, uint256 repay, Hop[] calldata route, uint256 minProfit)
        external
        returns (uint256 profit)
    {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (hook == address(0) || (hook != hook0 && hook != hook1 && hook != hook2)) revert BadRoute();
        if (route.length == 0 || route.length > 3 || route[route.length - 1].tokenOut != USDC || collateral == USDC) revert BadRoute();
        active = 1;
        uint256 before = IERC20(USDC).balanceOf(address(this));
        IMorpho(morpho).flashLoan(USDC, repay, abi.encode(hook, collateral, user, route));
        uint256 afterBal = IERC20(USDC).balanceOf(address(this));
        if (afterBal < before) revert SwapShort(afterBal, before);
        profit = afterBal - before;
        if (profit < minProfit || profit == 0) revert NotEnoughProfit(profit, minProfit);
        active = 0;
        _call(USDC, abi.encodeWithSelector(0xa9059cbb, owner, profit));
        emit Liquidated(user, hook, profit);
    }

    /// Morpho の呼び返し。返済は Morpho が引き取る（承認する）。
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external {
        if (msg.sender != morpho || active != 1) revert BadCallback();
        (address hook, address token, address user, Hop[] memory route) = abi.decode(data, (address, address, address, Hop[]));
        uint256 amount = IERC20(token).balanceOf(address(this));
        _approve(USDC, hook, assets);
        ISiloHook(hook).liquidationCall(token, USDC, user, assets, false);
        _approve(USDC, hook, 0);
        amount = IERC20(token).balanceOf(address(this)) - amount;
        for (uint256 k = 0; k < route.length; k++) {
            Hop memory h = route[k];
            if (amount == 0 || h.tokenOut == token) revert BadRoute();
            uint256 in0 = IERC20(token).balanceOf(address(this)) - amount;
            uint256 out0 = IERC20(h.tokenOut).balanceOf(address(this));
            if (h.kind == 0) {
                curPool = h.pool;
                curToken = token;
                bool z = token < h.tokenOut;
                IV3Pool(h.pool).swap(address(this), z, int256(amount), z ? 4295128740 : 1461446703485210103287273052203988822378723970341, "");
                curPool = address(0);
            } else if (h.kind == 1) {
                _approve(token, h.pool, amount);
                ICurveI128(h.pool).exchange(int128(uint128(h.i)), int128(uint128(h.j)), amount, 0);
                _approve(token, h.pool, 0);
            } else if (h.kind == 2) {
                _call(token, abi.encodeWithSelector(0xa9059cbb, h.pool, amount));
                uint256 sy = IPendleYT(h.pool).redeemPY(address(this));
                IPendleSY(IPendleYT(h.pool).SY()).redeem(address(this), sy, h.tokenOut, 0, false);
            } else {
                revert BadRoute();
            }
            uint256 left = IERC20(token).balanceOf(address(this));
            if (left != in0) revert Leftover(token, left);
            amount = IERC20(h.tokenOut).balanceOf(address(this)) - out0;
            token = h.tokenOut;
        }
        uint256 have = IERC20(USDC).balanceOf(address(this));
        if (have < assets) revert SwapShort(have, assets);
        _approve(USDC, morpho, assets);
    }

    /// Uniswap v3 のプールの呼び返し。いま使っているプールにだけ、いま売っている通貨を払う。
    function uniswapV3SwapCallback(int256 a0, int256 a1, bytes calldata) external {
        if (msg.sender != curPool || active != 1) revert BadCallback();
        _call(curToken, abi.encodeWithSelector(0xa9059cbb, msg.sender, uint256(a0 > 0 ? a0 : a1)));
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
