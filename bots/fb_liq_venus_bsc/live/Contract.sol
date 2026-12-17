// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Venus（BNB チェーンの Compound v2 型。清算は Venus の Liquidator 契約ごしにしかできない）の清算を 1 つのトランザクションで行う契約
/// （bots/fb_liq_venus_bsc、2026-12-17 Fable）。CForkLiquidator（bots/fb_liq_moonwell_base/live/Contract.sol、12-17 に Opus が確かめた中身）を写し、
/// 次の 4 点だけ変えた：
///   a. 清算の入口：mDebt.liquidateBorrow を直接呼ばず、Venus の Liquidator 契約の liquidateBorrow(vDebt, borrower, repay, vColl) を呼ぶ
///      （まねた相手 0x21b7d28b…ec4e の清算は、どれも LiquidateBorrow の liquidator が Liquidator 契約 0x08707932…cf43）。
///   b. Liquidator 契約のアドレスを slot 4 に持つ（constructor の 5 番目）。active・curPool・curTokenIn は slot 5〜7 にずれる。
///   c. 担保の市場に underlying() が無い（ネイティブの市場）ときは、担保の資産を wnative とみなす（redeem で届いたネイティブは元から包んでいる）。
///   d. pancakeV3SwapCallback を足した（bsc の集中流動性プールには支払いの呼び戻しがこの名前のものがある。中身は uniswapV3SwapCallback と同じ）。
/// paper の単位が、この契約の実行後バイトコードを state override で仮のアドレスに置き、eth_call で「本番で送るのと同じ取引」を試算する。
/// まだどこにもデプロイしていない。
///   1. 借入の資産を借りる（src 0 = Morpho Blue の flashLoan・手数料なし、src 1 = Aave v3 の flashLoanSimple・手数料あり）
///   2. Liquidator.liquidateBorrow(vDebt, borrower, repay, vColl) → 担保の vToken（清算者の取り分）を受け取る。届かなければ取り消し
///   3. vColl.redeem(全部) → 担保の資産（ネイティブで届いたら wnative に包む）
///   4. ルート（最大 3 段、プール直）で借入の資産に替える
///   5. 借りた分（＋手数料）を返す → 残りが利益。minProfit 未満なら全体がリバート
/// 1 回の最大損失の保証（guarantor: atomic_revert）：利益不足・換金不足・清算の失敗はどれもリバートし、失うのはガス代だけ。
/// 呼べるのは owner だけ。貸し手・プールのコールバックは、自分が始めた清算の中で、いま呼んでいる相手からだけ受け付ける。
/// owner・morpho・aavePool・wnative・venusLiquidator はストレージ（slot 0〜4）。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IVenusLiquidator {
    function liquidateBorrow(address vToken, address borrower, uint256 repayAmount, address vTokenCollateral) external;
}

interface IMToken {
    function redeem(uint256 redeemTokens) external returns (uint256);
    function underlying() external view returns (address);
}

interface IMorphoFlash {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}

interface IAavePool {
    function flashLoanSimple(address receiver, address asset, uint256 amount, bytes calldata params, uint16 referralCode) external;
}

interface IWNative {
    function deposit() external payable;
}

/// ルートの 1 段：pool に tokenIn を渡して tokenOut を受け取る。kind は MorphoLiquidator v2 と同じ
/// （0 = 集中流動性、1 = Aerodrome 旧プール、2 = Aero 新プール、3 = Uniswap v2 のペア）。
struct Hop {
    address pool;
    uint8 kind;
    address tokenOut;
}

interface ICLPool {
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1);
}

interface IV2Pool {
    function swap(uint256 amount0Out, uint256 amount1Out, address to, bytes calldata data) external;
    function getAmountOut(uint256 amountIn, address tokenIn) external view returns (uint256);
    function getAmountOutWithTotalFee(uint256 amountIn, address tokenIn) external view returns (uint256);
}

interface IUniV2Pair {
    function getReserves() external view returns (uint112, uint112, uint32);
}

contract VenusLiquidator {
    address public owner; // slot 0
    address public morpho; // slot 1
    address public aavePool; // slot 2
    address public wnative; // slot 3
    address public venusLiquidator; // slot 4：Venus の Liquidator 契約
    uint256 private active; // slot 5：liquidate の実行中だけ 1
    address private curPool; // slot 6
    address private curTokenIn; // slot 7

    uint160 private constant MIN_SQRT = 4295128740;
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341;

    event Liquidated(address indexed borrower, address mDebt, address mColl, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadSource();
    error NotEnoughProfit(uint256 got, uint256 need);
    error SwapShort(uint256 got, uint256 need);
    error BadRoute();
    error TokenCallFailed();
    error LiquidateFailed(uint256 code);
    error RedeemFailed(uint256 code);

    constructor(address owner_, address morpho_, address aavePool_, address wnative_, address venusLiquidator_) {
        owner = owner_;
        morpho = morpho_;
        aavePool = aavePool_;
        wnative = wnative_;
        venusLiquidator = venusLiquidator_;
    }

    receive() external payable {}

    /// 清算を 1 回。route は担保の資産 → 借入の資産（同じ資産なら空）。利益（借入の資産の増分）が minProfit 未満ならリバート。
    function liquidate(
        uint8 src,
        address mDebt,
        address mColl,
        address borrower,
        uint256 repay,
        Hop[] calldata route,
        uint256 minProfit
    ) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (route.length > 3) revert BadRoute();
        address debt = IMToken(mDebt).underlying();
        if (route.length != 0 && route[route.length - 1].tokenOut != debt) revert BadRoute();
        active = 1;
        uint256 before = IERC20(debt).balanceOf(address(this));
        bytes memory data = abi.encode(debt, mDebt, mColl, borrower, route);
        if (src == 0) {
            IMorphoFlash(morpho).flashLoan(debt, repay, data);
        } else if (src == 1) {
            IAavePool(aavePool).flashLoanSimple(address(this), debt, repay, data, 0);
        } else {
            revert BadSource();
        }
        uint256 afterBal = IERC20(debt).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        active = 0;
        if (afterBal > 0) _transfer(debt, owner, afterBal);
        emit Liquidated(borrower, mDebt, mColl, profit);
    }

    /// Morpho Blue の flashLoan のコールバック（返済は Morpho が transferFrom で引き取る）。
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external {
        if (msg.sender != morpho || active != 1) revert BadCallback();
        _run(assets, assets, data);
    }

    /// Aave v3 の flashLoanSimple のコールバック（返済は Pool が amount + premium を transferFrom で引き取る）。
    function executeOperation(address, uint256 amount, uint256 premium, address initiator, bytes calldata data)
        external
        returns (bool)
    {
        if (msg.sender != aavePool || initiator != address(this) || active != 1) revert BadCallback();
        _run(amount, amount + premium, data);
        return true;
    }

    function _run(uint256 repay, uint256 owed, bytes calldata data) private {
        (address debt, address mDebt, address mColl, address borrower, Hop[] memory route) =
            abi.decode(data, (address, address, address, address, Hop[]));
        _approve(debt, venusLiquidator, repay);
        IVenusLiquidator(venusLiquidator).liquidateBorrow(mDebt, borrower, repay, mColl);
        _approve(debt, venusLiquidator, 0);
        uint256 got = IERC20(mColl).balanceOf(address(this));
        if (got == 0) revert LiquidateFailed(0);
        uint256 code = IMToken(mColl).redeem(got);
        if (code != 0) revert RedeemFailed(code);
        if (address(this).balance > 0) IWNative(wnative).deposit{value: address(this).balance}();
        address tokenIn = _underlyingOrNative(mColl);
        if (route.length == 0 && tokenIn != debt) revert BadRoute();
        uint256 amount = IERC20(tokenIn).balanceOf(address(this));
        for (uint256 i = 0; i < route.length; i++) {
            amount = _swap(route[i], tokenIn, amount);
            tokenIn = route[i].tokenOut;
        }
        uint256 have = IERC20(debt).balanceOf(address(this));
        if (have < owed) revert SwapShort(have, owed);
        _approve(debt, msg.sender, owed);
    }

    function _swap(Hop memory h, address tokenIn, uint256 amountIn) private returns (uint256 out) {
        if (amountIn == 0 || h.tokenOut == tokenIn) revert BadRoute();
        uint256 b0 = IERC20(h.tokenOut).balanceOf(address(this));
        bool zeroForOne = tokenIn < h.tokenOut;
        if (h.kind == 0) {
            curPool = h.pool;
            curTokenIn = tokenIn;
            ICLPool(h.pool).swap(address(this), zeroForOne, int256(amountIn), zeroForOne ? MIN_SQRT : MAX_SQRT, "");
            curPool = address(0);
            curTokenIn = address(0);
        } else {
            if (h.kind == 1) {
                out = IV2Pool(h.pool).getAmountOut(amountIn, tokenIn);
            } else if (h.kind == 2) {
                out = IV2Pool(h.pool).getAmountOutWithTotalFee(amountIn, tokenIn);
            } else if (h.kind == 3) {
                (uint112 r0, uint112 r1,) = IUniV2Pair(h.pool).getReserves();
                (uint256 rIn, uint256 rOut) = zeroForOne ? (uint256(r0), uint256(r1)) : (uint256(r1), uint256(r0));
                uint256 x = amountIn * 997;
                out = x * rOut / (rIn * 1000 + x);
            } else {
                revert BadRoute();
            }
            _transfer(tokenIn, h.pool, amountIn);
            (uint256 o0, uint256 o1) = zeroForOne ? (uint256(0), out) : (out, uint256(0));
            IV2Pool(h.pool).swap(o0, o1, address(this), "");
        }
        out = IERC20(h.tokenOut).balanceOf(address(this)) - b0;
    }

    /// 集中流動性プールのコールバック：いま呼んでいるプールにだけ、渡すと決めたトークンを、求められた量だけ払う。
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();
        uint256 pay = amount0Delta > 0 ? uint256(amount0Delta) : uint256(amount1Delta);
        _transfer(curTokenIn, msg.sender, pay);
    }

    /// bsc の集中流動性プール（支払いの呼び戻しがこの名前のもの）用。中身は uniswapV3SwapCallback と同じ。
    function pancakeV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();
        uint256 pay = amount0Delta > 0 ? uint256(amount0Delta) : uint256(amount1Delta);
        _transfer(curTokenIn, msg.sender, pay);
    }

    /// 担保の市場の資産。underlying() が無い市場（ネイティブの市場）は wnative。
    function _underlyingOrNative(address vToken) private view returns (address u) {
        (bool ok, bytes memory ret) = vToken.staticcall(abi.encodeWithSelector(0x6f307dc3));
        u = ok && ret.length >= 32 ? abi.decode(ret, (address)) : wnative;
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
