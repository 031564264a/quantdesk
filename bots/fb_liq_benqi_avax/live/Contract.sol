// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Avalanche の Benqi（Compound v2 型）の清算を 1 つの取引で行う契約（bots/fb_liq_benqi_avax、2026-12-23）。
/// 清算と安全の作りは bots/fb_liq_tectonic_cro の TectonicLiquidator の写し。変えたのは 2 点：
///   1. 借りる所：Aave v3（Avalanche）の flashLoanSimple（fb_liq_moonwell_base の CForkLiquidator と同じ形）。
///   2. ルートの 1 段に LFJ の Liquidity Book（kind 4）を足した。
/// 流れ：借りる → liquidateBorrow → 担保を redeem（qiAVAX は AVAX が届くので包む）→ プール直で借入の資産に替える → 返す → 残りが利益。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：清算の失敗・換金不足・minProfit 未満はどれも全体を取り消し、失うのはガス代だけ。
/// 呼べるのは owner だけ。コールバックは、自分が始めた清算の中で、いま呼んでいる相手からだけ受け付ける。まだどこにもデプロイしていない。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IQiToken {
    function liquidateBorrow(address borrower, uint256 repayAmount, address qiTokenCollateral) external returns (uint256);
    function redeem(uint256 redeemTokens) external returns (uint256);
    function underlying() external view returns (address);
}

interface IQiNative {
    function liquidateBorrow(address borrower, address qiTokenCollateral) external payable;
}

interface IWNative {
    function deposit() external payable;
    function withdraw(uint256) external;
}

interface IAavePool {
    function flashLoanSimple(address receiver, address asset, uint256 amount, bytes calldata params, uint16 referralCode) external;
}

interface ILBPair {
    function getTokenY() external view returns (address);
    function swap(bool swapForY, address to) external returns (bytes32 amountsOut);
}

interface IV3Pool {
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1);
}

interface IV2Pair {
    function getReserves() external view returns (uint112, uint112, uint32);
    function swap(uint256 amount0Out, uint256 amount1Out, address to, bytes calldata data) external;
}

/// kind 0 = Uniswap v3（集中流動性。feeBps は使わない）、kind 3 = Uniswap v2 型のペア、kind 4 = LFJ の Liquidity Book（v2.1・v2.2）。
struct Hop {
    address pool;
    uint8 kind;
    uint16 feeBps;
    address tokenOut;
}

contract BenqiLiquidator {
    address public owner; // slot 0
    address public aavePool; // slot 1
    address public wnative; // slot 2
    address public qiNative; // slot 3：AVAX そのものを扱う市場（qiAVAX）
    uint256 private active; // slot 4：liquidate の実行中だけ 1
    address private curPool; // slot 5
    address private curTokenIn; // slot 6

    uint160 private constant MIN_SQRT = 4295128740;
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341;

    event Liquidated(address indexed borrower, address qDebt, address qColl, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error NotEnoughProfit(uint256 got, uint256 need);
    error SwapShort(uint256 got, uint256 need);
    error BadRoute();
    error TokenCallFailed();
    error LiquidateFailed(uint256 code);
    error RedeemFailed(uint256 code);

    constructor(address owner_, address aavePool_, address wnative_, address qiNative_) {
        owner = owner_;
        aavePool = aavePool_;
        wnative = wnative_;
        qiNative = qiNative_;
    }

    receive() external payable {}

    /// 清算を 1 回。route は担保の資産 → 借入の資産（同じ資産なら空）。利益（借入の資産の増分）が minProfit 未満なら取り消し。
    function liquidate(
        address qDebt,
        address qColl,
        address borrower,
        uint256 repay,
        Hop[] calldata route,
        uint256 minProfit
    ) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (route.length > 3) revert BadRoute();
        (address debt,) = _underlying(qDebt);
        if (route.length != 0 && route[route.length - 1].tokenOut != debt) revert BadRoute();
        active = 1;
        uint256 before = IERC20(debt).balanceOf(address(this));
        IAavePool(aavePool).flashLoanSimple(address(this), debt, repay, abi.encode(qDebt, qColl, borrower, route), 0);
        uint256 afterBal = IERC20(debt).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        active = 0;
        if (afterBal > 0) _transfer(debt, owner, afterBal);
        emit Liquidated(borrower, qDebt, qColl, profit);
    }

    /// Aave v3 の flashLoanSimple のコールバック（返済は Pool が amount + premium を transferFrom で引き取る）。
    function executeOperation(address, uint256 repay, uint256 premium, address initiator, bytes calldata data)
        external
        returns (bool)
    {
        if (msg.sender != aavePool || initiator != address(this) || active != 1) revert BadCallback();
        address debt = _run(repay, data);
        uint256 have = IERC20(debt).balanceOf(address(this));
        if (have < repay + premium) revert SwapShort(have, repay + premium);
        _approve(debt, msg.sender, repay + premium);
        return true;
    }

    /// 清算 → 担保を redeem → 借入の資産に替える。
    function _run(uint256 repay, bytes calldata data) private returns (address debt) {
        (address qDebt, address qColl, address borrower, Hop[] memory route) =
            abi.decode(data, (address, address, address, Hop[]));
        bool debtNative;
        (debt, debtNative) = _underlying(qDebt);
        (address tokenIn,) = _underlying(qColl);
        if (route.length == 0 && tokenIn != debt) revert BadRoute();
        uint256 code;
        if (debtNative) {
            IWNative(wnative).withdraw(repay);
            IQiNative(qDebt).liquidateBorrow{value: repay}(borrower, qColl);
        } else {
            _approve(debt, qDebt, repay);
            code = IQiToken(qDebt).liquidateBorrow(borrower, repay, qColl);
            if (code != 0) revert LiquidateFailed(code);
            _approve(debt, qDebt, 0);
        }
        code = IQiToken(qColl).redeem(IERC20(qColl).balanceOf(address(this)));
        if (code != 0) revert RedeemFailed(code);
        if (address(this).balance > 0) IWNative(wnative).deposit{value: address(this).balance}();
        if (route.length != 0) {
            uint256 amount = IERC20(tokenIn).balanceOf(address(this));
            for (uint256 i = 0; i < route.length; i++) {
                amount = _swap(route[i], tokenIn, amount);
                tokenIn = route[i].tokenOut;
            }
        }
    }

    function _swap(Hop memory h, address tokenIn, uint256 amountIn) private returns (uint256 out) {
        if (amountIn == 0 || h.tokenOut == tokenIn) revert BadRoute();
        uint256 b0 = IERC20(h.tokenOut).balanceOf(address(this));
        bool zeroForOne = tokenIn < h.tokenOut;
        if (h.kind == 0) {
            curPool = h.pool;
            curTokenIn = tokenIn;
            IV3Pool(h.pool).swap(address(this), zeroForOne, int256(amountIn), zeroForOne ? MIN_SQRT : MAX_SQRT, "");
            curPool = address(0);
            curTokenIn = address(0);
        } else if (h.kind == 3) {
            if (h.feeBps >= 10000) revert BadRoute();
            (uint112 r0, uint112 r1,) = IV2Pair(h.pool).getReserves();
            (uint256 rIn, uint256 rOut) = zeroForOne ? (uint256(r0), uint256(r1)) : (uint256(r1), uint256(r0));
            uint256 x = amountIn * (10000 - h.feeBps);
            out = x * rOut / (rIn * 10000 + x);
            _transfer(tokenIn, h.pool, amountIn);
            (uint256 o0, uint256 o1) = zeroForOne ? (uint256(0), out) : (out, uint256(0));
            IV2Pair(h.pool).swap(o0, o1, address(this), "");
        } else if (h.kind == 4) {
            // 先に渡してから呼ぶ形。売り切れない分があると戻らないが、受け取りが足りなければ全体が取り消しになる
            _transfer(tokenIn, h.pool, amountIn);
            ILBPair(h.pool).swap(ILBPair(h.pool).getTokenY() == h.tokenOut, address(this));
        } else {
            revert BadRoute();
        }
        out = IERC20(h.tokenOut).balanceOf(address(this)) - b0;
    }

    /// 集中流動性のコールバック：いま呼んでいるプールにだけ、渡すと決めたトークンを、求められた量だけ払う。
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();
        _transfer(curTokenIn, msg.sender, amount0Delta > 0 ? uint256(amount0Delta) : uint256(amount1Delta));
    }

    /// 契約に残ったトークンを owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        _transfer(token, owner, amount);
    }

    /// 市場の資産。qiAVAX は underlying() が無い。聞くと fallback（借り入れの受け口）が動いてガスを使い切るので、聞かずに wnative を返す。
    function _underlying(address t) private view returns (address token, bool isNative) {
        if (t == qiNative) return (wnative, true);
        return (IQiToken(t).underlying(), false);
    }

    function _transfer(address token, address to, uint256 amount) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(0xa9059cbb, to, amount));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }

    function _approve(address token, address spender, uint256 amount) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(0x095ea7b3, spender, amount));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }
}
