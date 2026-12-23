// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Venus Core（zkSync Era。Comptroller 0xdde4d098d9995b659724ae6d5e3fb9681ac941b1）の清算を 1 つのトランザクションで行う契約
/// （bots/fb_liq_venus_zksync、2026-12-23 builder-fable）。
/// まねた相手：0xec06c27b382807acfbfe58652eadb74008c15169（送り主 0x907663aa4644f8a631ee94d75e20cb6c2778206f）。
///   証拠の取引 0xbb434cc2ecf0576233b0b90f9fb1053aabbb6019237825f3c6be01c5b2a8033c：PancakeSwap v3 の USDC/USDC.e（0x3aef05a8、0.01%）の
///   flash で 3,312.58 USDC.e を借りる → vUSDC.e.liquidateBorrow → vWETH を redeem → SyncSwap（0x80115c70）で USDC.e に → 返す。残り +257.86 USDC.e。
///   証拠の取引 0xeb413ec735b55e5dcb88aed8f7610e3bdb040c9069ed1ee87b7b545d491a7ebe：USDC.e/USDT（0x3832fb99、0.01%）の flash で 561.34 USDT →
///   vUSDT.liquidateBorrow → vWBTC を redeem → SyncSwap 2 段（WBTC → WETH 0xb3479139 → USDT 0xd3d91634）→ 返す。残り +31.93 USDT。
/// スワップと安全の作りは bots/fb_liq_aave3_zksync/live/Contract.sol（AaveForkLiquidator）を写した（_swap の種類 0・4、_transfer・_approve、active の守り）。
/// 流れ：
///   1. 集中流動性プール（PancakeSwap v3・Uniswap v3）の flash で借入の資産を借りる（手数料はプールの fee。相手のプールは 0.01%）
///   2. vDebt.liquidateBorrow(borrower, amount, vColl) → vColl を受け取る → redeem で担保の資産にする
///   3. ルート（最大 3 段、プール直）で借入の資産に替える
///   4. 借りた分（＋手数料）をプールに返す → 残りが利益。minProfit 未満なら全体がリバート。利益はその取引の中で owner へ
/// 1 回の最大損失の保証（guarantor: atomic_revert）：利益不足・換金不足・清算や redeem の失敗はどれもリバートし、失うのはガス代だけ。
/// 呼べるのは owner だけ。プールのコールバックは、自分が始めた清算の中で、いま呼んでいる相手からだけ受け付ける。
/// owner・comptroller はストレージ（slot 0・1）。デプロイ前に state override で仮のアドレスに置いて試算できる。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IVToken {
    function underlying() external view returns (address);
    function comptroller() external view returns (address);
    function liquidateBorrow(address borrower, uint256 repayAmount, address vTokenCollateral) external returns (uint256);
    function redeem(uint256 redeemTokens) external returns (uint256);
}

interface IFlashPool {
    function token0() external view returns (address);
    function token1() external view returns (address);
    function flash(address recipient, uint256 amount0, uint256 amount1, bytes calldata data) external;
}

/// ルートの 1 段：pool に tokenIn を渡して tokenOut を受け取る。
/// kind 0 = 集中流動性（Uniswap v3 型・PancakeSwap v3）、4 = SyncSwap の Classic のプール（通貨は共通の Vault に預けてから swap する）。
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

interface ISyncVault {
    function deposit(address token, address to) external returns (uint256);
}

interface ISyncPool {
    function vault() external view returns (address);
    function swap(bytes calldata data, address sender, address callback, bytes calldata callbackData) external;
}

contract VenusFlashLiquidator {
    address public owner; // slot 0
    address public comptroller; // slot 1：清算する市場の Comptroller（vToken がここのものかを確かめる）
    uint256 private active; // slot 2：liquidate の実行中だけ 1
    address private curPool; // slot 3：いま swap を呼んでいる集中流動性プール
    address private curTokenIn; // slot 4：そのプールに払うトークン
    address private curFlash; // slot 5：いま flash を借りているプール
    uint256 private curAmount; // slot 6：借りた量

    uint160 private constant MIN_SQRT = 4295128740; // TickMath.MIN_SQRT_RATIO + 1
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341; // MAX_SQRT_RATIO - 1

    event Liquidated(address indexed borrower, address vCollateral, address vDebt, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadSource();
    error BadMarket();
    error LiquidateFailed(uint256 code);
    error RedeemFailed(uint256 code);
    error NotEnoughProfit(uint256 got, uint256 need);
    error SwapShort(uint256 got, uint256 need);
    error BadRoute();
    error TokenCallFailed();

    constructor(address owner_, address comptroller_) {
        owner = owner_;
        comptroller = comptroller_;
    }

    /// 清算を 1 回。route は担保の資産 → 借入の資産（同じ資産なら空）。利益（借入の資産の増分）が minProfit 未満ならリバート。
    function liquidate(
        address flashPool,
        address vDebt,
        address vColl,
        address borrower,
        uint256 repayAmount,
        Hop[] calldata route,
        uint256 minProfit
    ) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        (address debt, uint256 before) = _borrow(flashPool, vDebt, vColl, borrower, repayAmount, route);
        uint256 afterBal = IERC20(debt).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        active = 0;
        curFlash = address(0);
        curAmount = 0;
        if (afterBal > 0) _transfer(debt, owner, afterBal);
        emit Liquidated(borrower, vColl, vDebt, profit);
    }

    /// 市場とルートを確かめて、プールの flash を呼ぶ（続きは下のコールバック）。借入の資産と、借りる前の残高を返す。
    function _borrow(address flashPool, address vDebt, address vColl, address borrower, uint256 repayAmount, Hop[] calldata route)
        private
        returns (address debt, uint256 before)
    {
        if (IVToken(vDebt).comptroller() != comptroller || IVToken(vColl).comptroller() != comptroller) revert BadMarket();
        debt = IVToken(vDebt).underlying();
        address coll = IVToken(vColl).underlying();
        if (route.length > 3) revert BadRoute();
        if (route.length == 0 ? coll != debt : route[route.length - 1].tokenOut != debt) revert BadRoute();
        bool is0 = IFlashPool(flashPool).token0() == debt;
        if (!is0 && IFlashPool(flashPool).token1() != debt) revert BadSource();
        active = 1;
        curFlash = flashPool;
        curAmount = repayAmount;
        before = IERC20(debt).balanceOf(address(this));
        bytes memory data = abi.encode(vDebt, vColl, debt, coll, borrower, route);
        IFlashPool(flashPool).flash(address(this), is0 ? repayAmount : 0, is0 ? 0 : repayAmount, data);
    }

    /// PancakeSwap v3 のプールの flash のコールバック。返済（借りた分＋手数料）はプールに送る。
    function pancakeV3FlashCallback(uint256 fee0, uint256 fee1, bytes calldata data) external {
        if (msg.sender != curFlash || curFlash == address(0) || active != 1) revert BadCallback();
        _flashed(fee0 + fee1, data);
    }

    /// Uniswap v3 のプールは同じ形で名前だけ違うコールバックを呼ぶ。守りは上と同じ。
    function uniswapV3FlashCallback(uint256 fee0, uint256 fee1, bytes calldata data) external {
        if (msg.sender != curFlash || curFlash == address(0) || active != 1) revert BadCallback();
        _flashed(fee0 + fee1, data);
    }

    /// 清算 → redeem → 担保を借入の資産に替える → プールに返す。手元の借入の資産が返す額に届かなければリバート。
    function _flashed(uint256 fee, bytes memory data) private {
        (address vDebt, address vColl, address debt, address coll, address borrower, Hop[] memory route) =
            abi.decode(data, (address, address, address, address, address, Hop[]));
        uint256 amount = curAmount;
        uint256 owe = amount + fee;
        _approve(debt, vDebt, amount);
        uint256 code = IVToken(vDebt).liquidateBorrow(borrower, amount, vColl);
        if (code != 0) revert LiquidateFailed(code);
        _approve(debt, vDebt, 0);
        code = IVToken(vColl).redeem(IERC20(vColl).balanceOf(address(this)));
        if (code != 0) revert RedeemFailed(code);
        if (route.length > 0) {
            address tokenIn = coll;
            uint256 amt = IERC20(coll).balanceOf(address(this));
            for (uint256 i = 0; i < route.length; i++) {
                amt = _swap(route[i], tokenIn, amt);
                tokenIn = route[i].tokenOut;
            }
        }
        uint256 have = IERC20(debt).balanceOf(address(this));
        if (have < owe) revert SwapShort(have, owe);
        _transfer(debt, msg.sender, owe);
    }

    function _swap(Hop memory h, address tokenIn, uint256 amountIn) private returns (uint256 out) {
        if (amountIn == 0 || h.tokenOut == tokenIn) revert BadRoute();
        uint256 b0 = IERC20(h.tokenOut).balanceOf(address(this));
        if (h.kind == 0) {
            bool zeroForOne = tokenIn < h.tokenOut; // token0 はアドレスの小さい方
            curPool = h.pool;
            curTokenIn = tokenIn;
            ICLPool(h.pool).swap(address(this), zeroForOne, int256(amountIn), zeroForOne ? MIN_SQRT : MAX_SQRT, "");
            curPool = address(0);
            curTokenIn = address(0);
        } else if (h.kind == 4) {
            // Vault に送る → プールの分として預ける → swap（受け取りは 2 = ラップしたままの ERC20）。受取額は下の残高の差で数える
            address v = ISyncPool(h.pool).vault();
            _transfer(tokenIn, v, amountIn);
            ISyncVault(v).deposit(tokenIn, h.pool);
            ISyncPool(h.pool).swap(abi.encode(tokenIn, address(this), uint8(2)), address(this), address(0), "");
        } else {
            revert BadRoute();
        }
        out = IERC20(h.tokenOut).balanceOf(address(this)) - b0;
    }

    /// 集中流動性プールのコールバック：いま呼んでいるプールにだけ、渡すと決めたトークンを、求められた量だけ払う。
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();
        uint256 pay = amount0Delta > 0 ? uint256(amount0Delta) : uint256(amount1Delta);
        _transfer(curTokenIn, msg.sender, pay);
    }

    /// PancakeSwap v3 のプールは同じ形で名前だけ違うコールバックを呼ぶ。守りは上と同じ。
    function pancakeV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();
        uint256 pay = amount0Delta > 0 ? uint256(amount0Delta) : uint256(amount1Delta);
        _transfer(curTokenIn, msg.sender, pay);
    }

    /// 契約に残ったトークンを owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        _transfer(token, owner, amount);
    }

    // USDT のように bool を返さないトークンにも対応する
    function _transfer(address token, address to, uint256 amount) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(0xa9059cbb, to, amount));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }

    // USDT は 0 でない承認を直接変えられないので、いったん 0 にしてから設定する
    function _approve(address token, address spender, uint256 amount) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(0x095ea7b3, spender, 0));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
        if (amount == 0) return;
        (ok, ret) = token.call(abi.encodeWithSelector(0x095ea7b3, spender, amount));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }
}
