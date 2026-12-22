// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Cronos の Tectonic（Compound v2 型）の清算を 1 つの取引で行う契約（bots/fb_liq_tectonic_cro、2026-12-22）。
/// 清算と安全の作りは bots/fb_liq_moonwell_base の CForkLiquidator を写した。変えたのは 3 点：
///   1. 借りる所：Cronos に Morpho・Aave v3 は使われていないので、まねた相手と同じ VVS v3 のプールの flash（手数料 fee/1e6）。
///   2. tCRO は underlying() が無く CRO そのものを扱う：借入が tCRO なら WCRO をほどいて払い、担保が tCRO なら届いた CRO を包む。
///   3. ルートの 1 段に Uniswap v2 型の手数料（1 万分のいくつ）を持たせる（VVS 30・MM Finance 17・CronaSwap 20）。
/// 流れ：flash で借りる → liquidateBorrow → 担保を redeem → プール直で借入の資産に替える → 借りた分＋手数料を返す → 残りが利益。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：清算の失敗・換金不足・minProfit 未満はどれも全体を取り消し、失うのはガス代だけ。
/// 呼べるのは owner だけ。コールバックは、自分が始めた清算の中で、いま呼んでいるプールからだけ受け付ける。まだどこにもデプロイしていない。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface ITToken {
    function liquidateBorrow(address borrower, uint256 repayAmount, address tTokenCollateral) external returns (uint256);
    function redeem(uint256 redeemTokens) external returns (uint256);
}

interface ITNative {
    function liquidateBorrow(address borrower, address tTokenCollateral) external payable;
}

interface IWNative {
    function deposit() external payable;
    function withdraw(uint256) external;
}

interface IV3Pool {
    function flash(address recipient, uint256 amount0, uint256 amount1, bytes calldata data) external;
    function token0() external view returns (address);
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1);
}

interface IV2Pair {
    function getReserves() external view returns (uint112, uint112, uint32);
    function swap(uint256 amount0Out, uint256 amount1Out, address to, bytes calldata data) external;
}

/// kind 0 = VVS v3（集中流動性。feeBps は使わない）、kind 3 = Uniswap v2 型のペア。
struct Hop {
    address pool;
    uint8 kind;
    uint16 feeBps;
    address tokenOut;
}

contract TectonicLiquidator {
    address public owner; // slot 0
    address public wnative; // slot 1
    uint256 private active; // slot 2：liquidate の実行中だけ 1
    address private curFlash; // slot 3
    address private curPool; // slot 4
    address private curTokenIn; // slot 5

    uint160 private constant MIN_SQRT = 4295128740;
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341;

    event Liquidated(address indexed borrower, address tDebt, address tColl, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error NotEnoughProfit(uint256 got, uint256 need);
    error SwapShort(uint256 got, uint256 need);
    error BadRoute();
    error TokenCallFailed();
    error LiquidateFailed(uint256 code);
    error RedeemFailed(uint256 code);

    constructor(address owner_, address wnative_) {
        owner = owner_;
        wnative = wnative_;
    }

    receive() external payable {}

    /// 清算を 1 回。route は担保の資産 → 借入の資産（同じ資産なら空）。利益（借入の資産の増分）が minProfit 未満なら取り消し。
    function liquidate(
        address flashPool,
        address tDebt,
        address tColl,
        address borrower,
        uint256 repay,
        Hop[] calldata route,
        uint256 minProfit
    ) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (route.length > 3) revert BadRoute();
        (address debt,) = _underlying(tDebt);
        if (route.length != 0 && route[route.length - 1].tokenOut != debt) revert BadRoute();
        active = 1;
        uint256 before = IERC20(debt).balanceOf(address(this));
        bool zero = IV3Pool(flashPool).token0() == debt;
        curFlash = flashPool;
        IV3Pool(flashPool).flash(
            address(this), zero ? repay : 0, zero ? 0 : repay, abi.encode(tDebt, tColl, borrower, repay, route)
        );
        curFlash = address(0);
        uint256 afterBal = IERC20(debt).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        active = 0;
        if (afterBal > 0) _transfer(debt, owner, afterBal);
        emit Liquidated(borrower, tDebt, tColl, profit);
    }

    /// VVS v3 の flash のコールバック（証拠のプール 0xe3842941 のコードに 0x2005a6ff があることを確かめた）。
    function vvsV3FlashCallback(uint256 fee0, uint256 fee1, bytes calldata data) external {
        if (msg.sender != curFlash || curFlash == address(0) || active != 1) revert BadCallback();
        (address tDebt, address tColl, address borrower, uint256 repay, Hop[] memory route) =
            abi.decode(data, (address, address, address, uint256, Hop[]));
        (address debt, bool debtNative) = _underlying(tDebt);
        (address coll,) = _underlying(tColl);
        if (route.length == 0 && coll != debt) revert BadRoute();
        uint256 code;
        if (debtNative) {
            IWNative(wnative).withdraw(repay);
            ITNative(tDebt).liquidateBorrow{value: repay}(borrower, tColl);
        } else {
            _approve(debt, tDebt, repay);
            code = ITToken(tDebt).liquidateBorrow(borrower, repay, tColl);
            if (code != 0) revert LiquidateFailed(code);
            _approve(debt, tDebt, 0);
        }
        code = ITToken(tColl).redeem(IERC20(tColl).balanceOf(address(this)));
        if (code != 0) revert RedeemFailed(code);
        if (address(this).balance > 0) IWNative(wnative).deposit{value: address(this).balance}();
        if (route.length != 0) {
            address tokenIn = coll;
            uint256 amount = IERC20(coll).balanceOf(address(this));
            for (uint256 i = 0; i < route.length; i++) {
                amount = _swap(route[i], tokenIn, amount);
                tokenIn = route[i].tokenOut;
            }
        }
        uint256 owed = repay + fee0 + fee1;
        uint256 have = IERC20(debt).balanceOf(address(this));
        if (have < owed) revert SwapShort(have, owed);
        _transfer(debt, msg.sender, owed);
    }

    function _swap(Hop memory h, address tokenIn, uint256 amountIn) private returns (uint256 out) {
        if (amountIn == 0 || h.tokenOut == tokenIn || h.pool == curFlash) revert BadRoute();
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
        } else {
            revert BadRoute();
        }
        out = IERC20(h.tokenOut).balanceOf(address(this)) - b0;
    }

    /// 集中流動性のコールバック：いま呼んでいるプールにだけ、渡すと決めたトークンを、求められた量だけ払う。
    function vvsV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();
        _transfer(curTokenIn, msg.sender, amount0Delta > 0 ? uint256(amount0Delta) : uint256(amount1Delta));
    }

    /// 契約に残ったトークンを owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        _transfer(token, owner, amount);
    }

    /// 市場の資産。underlying() が無い市場（tCRO）は native とみなし、wnative を返す。
    function _underlying(address t) private view returns (address token, bool isNative) {
        (bool ok, bytes memory ret) = t.staticcall(abi.encodeWithSelector(0x6f307dc3));
        if (ok && ret.length >= 32) return (abi.decode(ret, (address)), false);
        return (wnative, true);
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
