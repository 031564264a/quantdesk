// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Moonwell（Base）の値段の更新が入るブロックに、前もって何本か並べておく清算の契約（bots/fb_liq_moonwell_timed_base、2026-12-29）。
/// 清算・換金・返済・コールバックは、審査済みの bots/fb_liq_moonwell_early_base/live/Contract.sol（CForkEarlyLiquidator）の写し。足したのは入口 1 つ：
///   liquidateAfter(proxy, afterRound, jobs)
///   1. 値段の口（Chainlink の代理）の番号が afterRound のままなら、何もせず終わる（空振りを安くする。まねた相手の空振りは 約 5〜6 万ガス、
///      前の契約はフラッシュローンと入口の計算の後に取り消していたので 55 万〜75 万ガス）。
///   2. jobs の 1 人ずつ：同じ場面で一度試した人・借金がもう minBorrow より少ない人（だれかが清算した）は飛ばす。
///   3. 残った人を liquidateOne で清算する。失敗はその人の分だけ取り消し、試した印は残す（同じ失敗を、並べた本数だけ繰り返さない）。
/// まねた相手：0x4b3c2994595f1c0d7aff7bed696ae0df68d90055（取引 0xf4918c33779a7a7f96ca0aed6306ad5ee320bf21aba5f0dee684fd41a440f6a5）と
/// 0x86bb8786c438e1641725ed9cfff8d5da39a6fe7b（取引 0x5b9f636f6c28f9875347ce24aeb63a5e700e817195622765868819f7218f1f8b、2 人を 1 取引）。ブロック 76759111。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：1 人分の清算は liquidateOne の中で、利益不足・換金不足・売れ残り・清算の失敗のどれでも全部取り消し。
/// 失うのはガス代だけ。呼べるのは owner だけ（liquidateOne は、この契約が自分で呼ぶ時も通る）。
/// owner・morpho・aavePool・wnative・comptroller はストレージ（slot 0〜4）。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IMToken {
    function redeem(uint256 redeemTokens) external returns (uint256);
    function underlying() external view returns (address);
    function borrowBalanceStored(address account) external view returns (uint256);
}

interface IComptroller {
    function markets(address mToken) external view returns (bool isListed, uint256 collateralFactorMantissa);
    function oracle() external view returns (address);
}

interface IOracle {
    function getFeed(string calldata symbol) external view returns (address);
}

interface IRound {
    function latestRound() external view returns (uint256);
}

interface ISymbol {
    function symbol() external view returns (string memory);
}

/// Moonwell の値段の入口。返済の通貨を呼び手から repayAmount だけ引き取り、清算し、担保の mToken の取り分を呼び手に渡す。
interface IEarlyPrice {
    function updatePriceEarlyAndLiquidate(address borrower, uint256 repayAmount, address mTokenCollateral, address mTokenLoan) external;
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

/// 1 人分の清算。gasLimit は、この 1 人の清算に渡すガスの上限（失敗しても、失うのはここまで）。
struct Job {
    uint8 src;
    address mDebt;
    address mColl;
    address borrower;
    uint256 repay;
    Hop[] route;
    uint256 minProfit;
    uint256 minBorrow;
    uint256 gasLimit;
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

contract MoonTimedLiquidator {
    address public owner; // slot 0
    address public morpho; // slot 1
    address public aavePool; // slot 2
    address public wnative; // slot 3
    address public comptroller; // slot 4
    uint256 private active; // slot 5：liquidateOne の実行中だけ 1
    address private curPool; // slot 6
    address private curTokenIn; // slot 7
    mapping(bytes32 => bool) public tried; // slot 8：この場面（値段の口・番号・借り手・借金の市場）はもう試した

    uint256 private constant KEEP_GAS = 60_000; // 1 人分の後に残しておくガス（記録と次の人の確かめ）
    uint160 private constant MIN_SQRT = 4295128740;
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341;

    event Liquidated(address indexed borrower, address mDebt, address mColl, uint256 profit);
    event Failed(address indexed borrower, bytes4 reason);

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadSource();
    error NotEnoughProfit(uint256 got, uint256 need);
    error SwapShort(uint256 got, uint256 need);
    error BadRoute();
    error TokenCallFailed();
    error BadMarket();
    error NoCollateral();
    error Leftover();
    error RedeemFailed(uint256 code);

    constructor(address owner_, address morpho_, address aavePool_, address wnative_, address comptroller_) {
        owner = owner_;
        morpho = morpho_;
        aavePool = aavePool_;
        wnative = wnative_;
        comptroller = comptroller_;
    }

    receive() external payable {}

    /// 更新が来た後だけ、jobs の人を 1 人ずつ清算する。→ 清算できた人数。更新が来ていない・もう取られた・もう試した時は、安く終わる。
    function liquidateAfter(address proxy, uint256 afterRound, Job[] calldata jobs) external returns (uint256 done) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (IRound(proxy).latestRound() <= afterRound) return 0;
        for (uint256 i = 0; i < jobs.length; i++) {
            Job calldata j = jobs[i];
            bytes32 key = keccak256(abi.encode(proxy, afterRound, j.borrower, j.mDebt));
            if (tried[key]) continue;
            if (IMToken(j.mDebt).borrowBalanceStored(j.borrower) < j.minBorrow) continue;
            if (gasleft() < j.gasLimit + j.gasLimit / 63 + KEEP_GAS) break; // 途中でガスが尽きると、試した印まで消える
            tried[key] = true;
            try this.liquidateOne{gas: j.gasLimit}(j) {
                done++;
            } catch (bytes memory why) {
                emit Failed(j.borrower, bytes4(why));
            }
        }
    }

    /// 値段の入口からの清算を 1 回。route は担保の資産 → 借入の資産（同じ資産なら空）。利益（借入の資産の増分）が minProfit 未満ならリバート。
    function liquidateOne(Job calldata j) external returns (uint256 profit) {
        if (msg.sender != address(this)) {
            if (msg.sender != owner) revert NotOwner();
        }
        if (active != 0) revert Busy();
        if (j.route.length > 3) revert BadRoute();
        (bool okDebt,) = IComptroller(comptroller).markets(j.mDebt);
        (bool okColl,) = IComptroller(comptroller).markets(j.mColl);
        if (!okDebt || !okColl) revert BadMarket();
        address debt = IMToken(j.mDebt).underlying();
        if (j.route.length != 0 && j.route[j.route.length - 1].tokenOut != debt) revert BadRoute();
        active = 1;
        uint256 before = IERC20(debt).balanceOf(address(this));
        bytes memory data = abi.encode(debt, j.mDebt, j.mColl, j.borrower, j.route);
        if (j.src == 0) {
            IMorphoFlash(morpho).flashLoan(debt, j.repay, data);
        } else if (j.src == 1) {
            IAavePool(aavePool).flashLoanSimple(address(this), debt, j.repay, data, 0);
        } else {
            revert BadSource();
        }
        uint256 afterBal = IERC20(debt).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < j.minProfit) revert NotEnoughProfit(profit, j.minProfit);
        active = 0;
        if (afterBal > 0) _transfer(debt, owner, afterBal);
        emit Liquidated(j.borrower, j.mDebt, j.mColl, profit);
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
        address tokenIn = IMToken(mColl).underlying();
        {
            address entrance = IOracle(IComptroller(comptroller).oracle()).getFeed(ISymbol(tokenIn).symbol());
            _approve(debt, entrance, repay);
            IEarlyPrice(entrance).updatePriceEarlyAndLiquidate(borrower, repay, mColl, mDebt);
            _approve(debt, entrance, 0);
            uint256 got = IERC20(mColl).balanceOf(address(this));
            if (got == 0) revert NoCollateral();
            uint256 code = IMToken(mColl).redeem(got);
            if (code != 0) revert RedeemFailed(code);
        }
        if (tokenIn == wnative && address(this).balance > 0) IWNative(wnative).deposit{value: address(this).balance}();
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
        uint256 in0 = IERC20(tokenIn).balanceOf(address(this));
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
        if (IERC20(tokenIn).balanceOf(address(this)) + amountIn > in0) revert Leftover();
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
