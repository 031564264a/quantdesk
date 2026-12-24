// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Avalanche の Aave v2 の清算を 1 つの取引で行い、ステーブルの担保を預かり証（avDAI・avUSDC・avUSDT）で受け取って、
/// Curve の aave プール → aTriCrypto で avWETH・avWBTC に替え、Aave v2 から引き出して売る契約
/// （bots/fb_liq_aave2_tri_avax、2026-12-24 稼ぎ手 earner-fable-pc）。
/// まねた相手（Avalanche、12-24 14:10 JST）：契約 0xb84e8763c4ae733cfba41d0bc91e05bdcfb3175f（送り主 0x0869aedc6d553d13af3d217b574e30901b075034）、
///   取引 0x7744d80fd21434ad293c0d71d5b01e580608d4bf8bb30c71c00707d27bf1998a（ブロック 103946595）：USDC.e 担保・USDC.e 借りの 0xc35e7a1a を清算し、
///   avUSDC 146.72 → av3CRV 128.32 → avWETH 0.11375 → WETH.e → USDC 173.94 → USDC.e 174.12。返済 139.74 の後 +34.39 USDC.e（ガス 3.84 AVAX の前）。
/// 中身は bots/fb_liq_aave2_curve_avax/live/Contract.sol（AaveV2CurveLiquidator、判定役が 12-23 に確かめた版）の写しで、変えたのは次の 3 点だけ：
///   a. ルートの種類を足した：40〜42 = Curve の aave プールに預かり証（coins(0〜2)）を入れて av3CRV を受け取る add_liquidity(…, false)、
///      51・52 = aTriCrypto の exchange（av3CRV → coins(1)・coins(2)）、60 = Aave v2 から元の通貨を引き出す withdraw（pool が貸し出しプールのときだけ）
///   b. ルートの 1 段目が 40〜42 のときも、担保を預かり証で受け取る
///   c. ルートの長さの上限を 3 段 → 6 段（預かり証 → av3CRV → avWETH → WETH.e → USDC → USDC.e で 5 段）
/// 流れ：借りる → liquidationCall → 預かり証か担保を売る（最大 6 段）→ 借りた分＋手数料を返す → 残りが利益。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：清算の失敗・換金不足・minProfit 未満はどれも全体を取り消し、失うのはガス代だけ。
/// 呼べるのは owner だけ。コールバックは、自分が始めた清算の中で、いま呼んでいる相手からだけ受け付ける。まだどこにもデプロイしていない。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface ILendingPool {
    function liquidationCall(address collateralAsset, address debtAsset, address user, uint256 debtToCover, bool receiveAToken)
        external;
    function withdraw(address asset, uint256 amount, address to) external returns (uint256);
    function flashLoanSimple(address receiver, address asset, uint256 amount, bytes calldata params, uint16 referralCode)
        external;
}

/// ルートの 1 段：pool に tokenIn を渡して tokenOut を受け取る。
/// kind は MorphoLiquidator v2 と同じ番号（0 = 集中流動性（Uniswap v3 型）、3 = Uniswap v2 型のペア（手数料 0.3%）、11・12 = aTriCrypto、20〜22 = Curve の aave プールの引き出し、30〜32 = 借入の資産を引き出せるだけ引き出してから残りを引き出す、
/// 40〜42 = 預かり証を Curve の aave プールに入れる、51・52 = av3CRV を aTriCrypto で avWBTC・avWETH に替える、60 = Aave v2 から引き出す）。
struct Hop {
    address pool;
    uint8 kind;
    address tokenOut;
}

interface ICLPool {
    function token0() external view returns (address);
    function flash(address recipient, uint256 amount0, uint256 amount1, bytes calldata data) external;
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1);
}

interface IUniV2Pair {
    function getReserves() external view returns (uint112, uint112, uint32);
    function swap(uint256 amount0Out, uint256 amount1Out, address to, bytes calldata data) external;
}

interface ITriCrypto {
    function coins(uint256 i) external view returns (address);
    function exchange(uint256 i, uint256 j, uint256 dx, uint256 minDy) external;
}

interface ICurveAave {
    function coins(uint256 i) external view returns (address);
    function underlying_coins(uint256 i) external view returns (address);
    function add_liquidity(uint256[3] calldata amounts, uint256 minMint, bool useUnderlying) external returns (uint256);
    function remove_liquidity_imbalance(uint256[3] calldata amounts, uint256 maxBurn, bool useUnderlying) external returns (uint256);
    function remove_liquidity_one_coin(uint256 amount, int128 i, uint256 minAmount, bool useUnderlying) external returns (uint256);
}

contract AaveV2TriLiquidator {
    address public owner; // slot 0
    address public pool; // slot 1：貸し出しプール（Aave 型）
    address public aave; // slot 2：flashLoanSimple の貸し手（Aave v3 のプール）
    uint256 private active; // slot 3：liquidate の実行中だけ 1
    address private curPool; // slot 4：いま swap を呼んでいる集中流動性プール
    address private curTokenIn; // slot 5：そのプールに払うトークン
    address private lender; // slot 6：いま借りている相手

    uint160 private constant MIN_SQRT = 4295128740; // TickMath.MIN_SQRT_RATIO + 1
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341; // MAX_SQRT_RATIO - 1

    event Liquidated(address indexed user, address collateral, address debt, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error NotEnoughProfit(uint256 got, uint256 need);
    error SwapShort(uint256 got, uint256 need);
    error BadRoute();
    error TokenCallFailed();

    constructor(address owner_, address pool_, address aave_) {
        owner = owner_;
        pool = pool_;
        aave = aave_;
    }

    /// 清算を 1 回。route は担保の資産 → 借入の資産（同じ資産なら空）。利益（借入の資産の増分）が minProfit 未満ならリバート。
    function liquidate(
        address flashPool,
        address collateral,
        address debt,
        address user,
        uint256 debtToCover,
        Hop[] calldata route,
        uint256 minProfit
    ) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (route.length > 6) revert BadRoute();
        if (route.length == 0 ? collateral != debt : route[route.length - 1].tokenOut != debt) revert BadRoute();
        active = 1;
        uint256 before = IERC20(debt).balanceOf(address(this));
        bytes memory data = abi.encode(collateral, debt, user, route);
        lender = flashPool;
        if (flashPool == aave) {
            ILendingPool(aave).flashLoanSimple(address(this), debt, debtToCover, data, 0);
        } else {
            bool zero = ICLPool(flashPool).token0() == debt;
            ICLPool(flashPool).flash(address(this), zero ? debtToCover : 0, zero ? 0 : debtToCover, abi.encode(debtToCover, data));
        }
        lender = address(0);
        uint256 afterBal = IERC20(debt).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        active = 0;
        if (afterBal > 0) _transfer(debt, owner, afterBal);
        emit Liquidated(user, collateral, debt, profit);
    }

    /// Uniswap v3 の flash のコールバック。いま借りているプールからだけ受け付け、借りた分＋手数料をそのプールに返す。
    function uniswapV3FlashCallback(uint256 fee0, uint256 fee1, bytes calldata params) external {
        if (msg.sender != lender || lender == address(0) || active != 1) revert BadCallback();
        (uint256 amount, bytes memory data) = abi.decode(params, (uint256, bytes));
        uint256 owe = amount + fee0 + fee1;
        address debt = _run(amount, owe, data);
        _transfer(debt, msg.sender, owe);
    }

    /// Aave v3 の flashLoanSimple のコールバック。返済は貸し手が引き取る（承認する）。
    function executeOperation(address asset, uint256 amount, uint256 premium, address initiator, bytes calldata params)
        external
        returns (bool)
    {
        if (msg.sender != aave || lender != aave || initiator != address(this) || active != 1) revert BadCallback();
        address debt = _run(amount, amount + premium, params);
        if (debt != asset) revert BadCallback();
        _approve(asset, aave, amount + premium);
        return true;
    }

    /// 清算して担保を借入の資産に替える。手元の借入の資産が owe に届かなければリバート。
    function _run(uint256 amount, uint256 owe, bytes memory data) private returns (address debt) {
        address collateral;
        address user;
        Hop[] memory route;
        (collateral, debt, user, route) = abi.decode(data, (address, address, address, Hop[]));
        _approve(debt, pool, amount);
        uint8 k0 = route.length > 0 ? route[0].kind : 0;
        bool asReceipt = k0 == 11 || k0 == 12 || (k0 >= 40 && k0 <= 42);
        address tokenIn = !asReceipt
            ? collateral
            : (k0 >= 40 ? ICurveAave(route[0].pool).coins(k0 - 40) : ITriCrypto(route[0].pool).coins(k0 - 10));
        ILendingPool(pool).liquidationCall(collateral, debt, user, amount, asReceipt);
        _approve(debt, pool, 0);
        if (route.length > 0) {
            uint256 amt = IERC20(tokenIn).balanceOf(address(this));
            for (uint256 i = 0; i < route.length; i++) {
                amt = _swap(route[i], tokenIn, amt, debt, owe);
                tokenIn = route[i].tokenOut;
            }
        }
        uint256 have = IERC20(debt).balanceOf(address(this));
        if (have < owe) revert SwapShort(have, owe);
    }

    function _swap(Hop memory h, address tokenIn, uint256 amountIn, address debt, uint256 owe) private returns (uint256 out) {
        if (amountIn == 0 || h.tokenOut == tokenIn || h.pool == lender) revert BadRoute(); // 借りている間、そのプールはロックされる
        uint256 b0 = IERC20(h.tokenOut).balanceOf(address(this));
        bool zeroForOne = tokenIn < h.tokenOut; // token0 はアドレスの小さい方
        if (h.kind == 0) {
            curPool = h.pool;
            curTokenIn = tokenIn;
            ICLPool(h.pool).swap(address(this), zeroForOne, int256(amountIn), zeroForOne ? MIN_SQRT : MAX_SQRT, "");
            curPool = address(0);
            curTokenIn = address(0);
        } else if (h.kind == 3) {
            (uint112 r0, uint112 r1,) = IUniV2Pair(h.pool).getReserves();
            (uint256 rIn, uint256 rOut) = zeroForOne ? (uint256(r0), uint256(r1)) : (uint256(r1), uint256(r0));
            uint256 x = amountIn * 997;
            out = x * rOut / (rIn * 1000 + x);
            _transfer(tokenIn, h.pool, amountIn);
            (uint256 o0, uint256 o1) = zeroForOne ? (uint256(0), out) : (out, uint256(0));
            IUniV2Pair(h.pool).swap(o0, o1, address(this), "");
        } else if (h.kind == 11 || h.kind == 12) {
            _approve(tokenIn, h.pool, amountIn);
            ITriCrypto(h.pool).exchange(h.kind - 10, 0, amountIn, 0); // 最後の minProfit で全体を守るので、ここの下限は 0
            _approve(tokenIn, h.pool, 0);
        } else if ((h.kind >= 20 && h.kind <= 22) || (h.kind >= 30 && h.kind <= 32)) {
            _approve(tokenIn, h.pool, amountIn);
            if (h.kind >= 30) amountIn -= _takeDebt(h.pool, amountIn, debt, owe);
            ICurveAave(h.pool).remove_liquidity_one_coin(amountIn, int128(uint128(h.kind % 10)), 0, true);
            _approve(tokenIn, h.pool, 0);
        } else if (h.kind >= 40 && h.kind <= 42) {
            uint256[3] memory amounts;
            amounts[h.kind - 40] = amountIn;
            _approve(tokenIn, h.pool, amountIn);
            ICurveAave(h.pool).add_liquidity(amounts, 0, false); // 預かり証のまま入れる（Aave v2 への預け入れは呼ばない）
            _approve(tokenIn, h.pool, 0);
        } else if (h.kind == 51 || h.kind == 52) {
            _approve(tokenIn, h.pool, amountIn);
            ITriCrypto(h.pool).exchange(0, h.kind - 50, amountIn, 0); // 最後の minProfit で全体を守るので、ここの下限は 0
            _approve(tokenIn, h.pool, 0);
        } else if (h.kind == 60) {
            if (h.pool != pool) revert BadRoute(); // 引き出す先は、清算した貸し出しプールだけ
            ILendingPool(pool).withdraw(h.tokenOut, type(uint256).max, address(this)); // 手元の預かり証を全部、元の通貨に戻す
        } else {
            revert BadRoute();
        }
        out = IERC20(h.tokenOut).balanceOf(address(this)) - b0;
    }

    /// 借入の資産を、Aave v2（預かり証の契約）が今持っている分と、返すのに要る分の小さい方だけ引き出す。戻り値は使った av3CRV の量。
    function _takeDebt(address curve, uint256 maxBurn, address debt, uint256 owe) private returns (uint256) {
        uint256 have = IERC20(debt).balanceOf(address(this));
        for (uint256 i = 0; i < 3; i++) {
            if (ICurveAave(curve).underlying_coins(i) != debt) continue;
            uint256 avail = IERC20(debt).balanceOf(ICurveAave(curve).coins(i));
            uint256 want = owe > have ? owe - have : 0;
            if (want > avail) want = avail;
            if (want == 0) return 0;
            uint256[3] memory amounts;
            amounts[i] = want;
            return ICurveAave(curve).remove_liquidity_imbalance(amounts, maxBurn, true);
        }
        revert BadRoute();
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
