// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// HyperLend の Fraxlend 型の貸し借り（担保 WHLP・借入 USD₮0）の清算を、元手なしの 1 取引で取る契約（bots/fb_liq_fraxlend_hyperevm、2026-12-23 builder-pc）。
/// まねた相手（どちらも Morpho で USD₮0 を借りる → liquidate → 担保を DEX で USD₮0 に売る → 返す）：
///   0xf1fb0dd74661d78d01bc0cd4644ee46ba4c7c2eb57979a42570d0bad2a14522e（+45.63 USD₮0。Curve に 3 回に分けて売った）
///   0xe0fcb628d0fc0154584ac2c2fa4f05fb5dc7f737b6fb516ba2526c00765fcde7（+1.26 USD₮0。v3 型のプールに売った）
/// 相手と違う所：残った USD₮0 を最後に payoutToken（USDC）へ替えて owner に渡す（USD₮0 は送る係の「換金できるお金」の一覧に無い）。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：清算の失敗・換金不足・利益不足・通貨の売れ残りは、どれもリバート。失うのはガス代だけ。
/// 呼べるのは owner だけ。コールバックは、自分が始めた取引の中で、貸し手と、いま使っているプールからだけ受け付ける。
/// owner・lender・payoutToken はストレージ（slot 0〜2）。デプロイ前に state override で仮の番地に置いて試算できる。
interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IMorphoFlash {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}

interface IFraxlendPair {
    function asset() external view returns (address);
    function collateralContract() external view returns (address);
    function liquidate(uint128 sharesToLiquidate, uint256 deadline, address borrower) external returns (uint256);
}

interface ICurvePool {
    function exchange(int128 i, int128 j, uint256 dx, uint256 minDy) external returns (uint256);
}

interface IV3Pool {
    function token0() external view returns (address);
    function token1() external view returns (address);
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data) external returns (int256, int256);
}

/// 1 段の売り。curve なら exchange(i, j)、違えば Uniswap v3 型の swap。
struct Step {
    address pool;
    bool curve;
    int128 i;
    int128 j;
    address tokenOut;
}

/// 担保の一部を売る道。最後の道は、残り全部を売る（amount は見ない）。
struct Leg {
    uint256 amount;
    Step[] steps;
}

struct Job {
    address pair;
    address borrower;
    uint128 shares; // 返す借金の持ち分
    uint256 flashAmt; // 借りる額（返す額より少し多く。余りはそのまま返す）
    Leg[] legs;
    Step payout; // 残った借入の通貨 → payoutToken
}

contract FraxlendLiquidator {
    address public owner; // slot 0
    address public lender; // slot 1
    address public payoutToken; // slot 2
    uint256 private active; // slot 3：take の実行中だけ 1
    address private pool; // slot 4：いま swap しているプール
    address private payIn; // slot 5：そのプールに払う通貨

    uint160 private constant MIN_SQRT = 4295128740;
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341;

    event Taken(address indexed pair, address indexed borrower, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadRoute();
    error NotEnoughProfit(uint256 got, uint256 need);
    error SwapShort(uint256 got, uint256 need);
    error Leftover(address token, uint256 amount);
    error TokenCallFailed();

    constructor(address owner_, address lender_, address payoutToken_) {
        owner = owner_;
        lender = lender_;
        payoutToken = payoutToken_;
    }

    /// 1 人の借り手を清算する。利益（payoutToken の増分）が minProfit 未満ならリバート。
    function take(Job calldata job, uint256 minProfit) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        active = 1;
        address out = payoutToken;
        address loan = IFraxlendPair(job.pair).asset();
        address col = IFraxlendPair(job.pair).collateralContract();
        if (loan == out || col == out || col == loan) revert BadRoute();
        uint256 out0 = _bal(out);
        uint256 loan0 = _bal(loan);
        uint256 col0 = _bal(col);
        IMorphoFlash(lender).flashLoan(loan, job.flashAmt, abi.encode(job));
        _approve(loan, lender, 0);
        uint256 loan1 = _bal(loan);
        if (loan1 <= loan0) revert SwapShort(loan1, loan0);
        if (job.payout.tokenOut != out) revert BadRoute();
        _step(job.payout, loan, loan1 - loan0);
        uint256 out1 = _bal(out);
        profit = out1 > out0 ? out1 - out0 : 0;
        if (profit < minProfit || profit == 0) revert NotEnoughProfit(profit, minProfit);
        // 売れ残りを手元に残さない
        if (_bal(loan) > loan0) revert Leftover(loan, _bal(loan) - loan0);
        if (_bal(col) > col0) revert Leftover(col, _bal(col) - col0);
        active = 0;
        _transfer(out, owner, out1);
        emit Taken(job.pair, job.borrower, profit);
    }

    /// Morpho のフラッシュローンのコールバック（手数料 0）。返済は Morpho が引き取る。
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external {
        if (msg.sender != lender || active != 1) revert BadCallback();
        Job memory job = abi.decode(data, (Job));
        address loan = IFraxlendPair(job.pair).asset();
        address col = IFraxlendPair(job.pair).collateralContract();
        uint256 col0 = _bal(col);
        _approve(loan, job.pair, assets);
        IFraxlendPair(job.pair).liquidate(job.shares, block.timestamp, job.borrower);
        _approve(loan, job.pair, 0);
        uint256 left = _bal(col) - col0;
        uint256 n = job.legs.length;
        if (n == 0) revert BadRoute();
        for (uint256 k = 0; k < n; k++) {
            uint256 amt = k + 1 == n ? left : job.legs[k].amount;
            if (amt > left) revert BadRoute();
            left -= amt;
            _sell(job.legs[k].steps, col, loan, amt);
        }
        uint256 have = _bal(loan);
        if (have < assets) revert SwapShort(have, assets);
        _approve(loan, lender, assets);
    }

    function _sell(Step[] memory steps, address tok, address want, uint256 amt) private {
        for (uint256 k = 0; k < steps.length; k++) {
            amt = _step(steps[k], tok, amt);
            tok = steps[k].tokenOut;
        }
        if (tok != want) revert BadRoute();
    }

    function _step(Step memory s, address tokenIn, uint256 amountIn) private returns (uint256) {
        if (amountIn == 0 || s.tokenOut == tokenIn) revert BadRoute();
        uint256 in0 = _bal(tokenIn);
        uint256 b0 = _bal(s.tokenOut);
        if (s.curve) {
            _approve(tokenIn, s.pool, amountIn);
            ICurvePool(s.pool).exchange(s.i, s.j, amountIn, 0);
            _approve(tokenIn, s.pool, 0);
        } else {
            bool zeroForOne = IV3Pool(s.pool).token0() == tokenIn;
            if ((zeroForOne ? IV3Pool(s.pool).token1() : IV3Pool(s.pool).token0()) != s.tokenOut) revert BadRoute();
            (pool, payIn) = (s.pool, tokenIn);
            IV3Pool(s.pool).swap(address(this), zeroForOne, int256(amountIn), zeroForOne ? MIN_SQRT : MAX_SQRT, "");
            (pool, payIn) = (address(0), address(0));
        }
        // 浅いプールは途中までしか売れないことがある。売れ残りは取り消し
        uint256 sold = in0 - _bal(tokenIn);
        if (sold != amountIn) revert Leftover(tokenIn, sold > amountIn ? sold - amountIn : amountIn - sold);
        return _bal(s.tokenOut) - b0;
    }

    /// Uniswap v3 型のプールへの支払い。
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (active != 1 || msg.sender != pool) revert BadCallback();
        int256 owed = amount0Delta > 0 ? amount0Delta : amount1Delta;
        if (owed <= 0) revert BadCallback();
        _transfer(payIn, msg.sender, uint256(owed));
    }

    /// 契約に残った通貨を owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        _transfer(token, owner, amount);
    }

    function _bal(address token) private view returns (uint256) {
        return IERC20(token).balanceOf(address(this));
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
