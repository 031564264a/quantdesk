// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Moonwell（Base）の清算を「手数料の分配口 split() → フラッシュローン → 清算 → 換金 → 返済」の 1 取引で行う契約
/// （bots/fb_liq_moonwell_split_base、2026-12-19 作り手 builder-pc）。
/// bots/fb_liq_moonwell_base/live/Contract.sol（CForkLiquidator。Opus が中身を確かめた版）の写しで、違いは入口だけ：
///   - 外から呼べる入口は liquidateAfterSplit だけ（owner だけ）。先頭で splitter.split()（引数なし・値なし。誰でも呼べる公開の分配の関数）を呼び、
///     失敗なら SplitFailed で全体を取り消す。そのあとは元の liquidate と同じ中身（_liquidate。1 文字も変えていない）。
///   - 元の liquidate（外部）は _liquidate（private）にした。owner の確認は入口に移した。
/// まねた相手：Base の送り主 0x1294d0ee4a0a47b8c06e63a3aac0ce9223331376 → 契約 0xf1a0bce2e1b518a65b00371c43b90ed62061e302（関数 0x6e4ffa65）。
/// 証拠の取引 0x73cc1c47…（ブロック 71,761,496、WETH +0.0000488570）・0xce5a0a41…（ブロック 71,761,540、USDC +0.049898）。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：分配の失敗・利益不足・換金不足・清算の失敗はどれもリバートし、失うのはガス代だけ。
/// split() を呼ぶ時点でこの契約は資産を持たず active は 0（コールバックは全部断る）なので、呼び先が何であっても持ち出せるものが無い。
/// 利益は借入の資産（WETH・USDC など）で、その取引の中で owner へ送る。担保は全部売るので手元に残らない。
/// 注意：この PC には solc が無く、コンパイルはサーバーの関門（live/ai_live.py の compile_src）が初めて行う。
/// owner・morpho・aavePool・wnative はストレージ（slot 0〜3）。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IMToken {
    function liquidateBorrow(address borrower, uint256 repayAmount, address mTokenCollateral) external returns (uint256);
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

contract CForkSplitLiquidator {
    address public owner; // slot 0
    address public morpho; // slot 1
    address public aavePool; // slot 2
    address public wnative; // slot 3
    uint256 private active; // slot 4：_liquidate の実行中だけ 1
    address private curPool; // slot 5
    address private curTokenIn; // slot 6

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
    error SplitFailed();

    constructor(address owner_, address morpho_, address aavePool_, address wnative_) {
        owner = owner_;
        morpho = morpho_;
        aavePool = aavePool_;
        wnative = wnative_;
    }

    receive() external payable {}

    /// 分配口の split() を呼んでから清算を 1 回。split() が失敗なら全体がリバート。あとは _liquidate と同じ。
    function liquidateAfterSplit(
        address splitter,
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
        (bool ok,) = splitter.call(abi.encodeWithSelector(0xf7654176));
        if (!ok) revert SplitFailed();
        profit = _liquidate(src, mDebt, mColl, borrower, repay, route, minProfit);
    }

    /// 清算を 1 回。route は担保の資産 → 借入の資産（同じ資産なら空）。利益（借入の資産の増分）が minProfit 未満ならリバート。
    function _liquidate(
        uint8 src,
        address mDebt,
        address mColl,
        address borrower,
        uint256 repay,
        Hop[] calldata route,
        uint256 minProfit
    ) private returns (uint256 profit) {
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
        _approve(debt, mDebt, repay);
        uint256 code = IMToken(mDebt).liquidateBorrow(borrower, repay, mColl);
        if (code != 0) revert LiquidateFailed(code);
        _approve(debt, mDebt, 0);
        code = IMToken(mColl).redeem(IERC20(mColl).balanceOf(address(this)));
        if (code != 0) revert RedeemFailed(code);
        if (address(this).balance > 0) IWNative(wnative).deposit{value: address(this).balance}();
        address tokenIn = IMToken(mColl).underlying();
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
