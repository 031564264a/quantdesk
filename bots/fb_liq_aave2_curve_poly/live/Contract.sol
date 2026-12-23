// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Polygon の Aave v2 の清算を 1 つのトランザクションで行い、受け取った預かり証（amWBTC・amWETH）を Curve の aTriCrypto でそのまま売る契約
/// （bots/fb_liq_aave2_curve_poly、2026-12-23 稼ぎ手 earner-pc）。
/// まねた相手（Polygon、12-05）：契約 0xa8fcef0f8959befccd10060df57e51fad3fb44cc（取引 0x9f597ba97da3493136a0775302c0bd85a348eb0f9ad8118a053f469bd74f5d05、+9,537.65 USDT）と
///   0xbdbd76180979c70474183e472b2702db9d8d1dfb（取引 0x3ffe782a67674e8a9cecf0ba180bf7b40a2a25a9529fe885ff969dee7fe9148f、+21,658.25 USDC.e）。
/// 形は AaveForkLiquidator（bots/fb_liq_aave2_poly_3f4a/live/Contract.sol）の写しで、変えたのは次の 3 点だけ：
///   a. ルートの種類を足した：11・12 = aTriCrypto の exchange（coins(1)・coins(2) → am3CRV）、20〜22 = am3CRV を Curve の aave プールで 1 種類の
///      ステーブル（underlying_coins(0〜2)）に戻す remove_liquidity_one_coin(…, true)
///   b. ルートの 1 段目が 11・12 のときだけ、担保を元の通貨でなく預かり証で受け取る（liquidationCall の最後の引数を true）
///   c. src 2 の貸し手を、清算するプール（v2 に flashLoanSimple は無い）ではなく Aave v3 のプール（lender、slot 4）にした。手数料あり
/// 流れ：借入の資産を借りる → liquidationCall → 担保か預かり証を売る（最大 4 段）→ 借りた分（＋手数料）を返す → 残りが利益。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：利益不足・換金不足・清算の失敗はどれも取り消しで、失うのはガス代だけ。利益はその取引の中で owner へ。
/// 呼べるのは owner だけ。貸し手・プールのコールバックは、自分が始めた清算の中で、いま呼んでいる相手からだけ受け付ける。
/// owner・pool・morpho・vault・lender はストレージ（slot 0〜4）。デプロイ前に state override で仮のアドレスに置いて試算できる。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface ILendingPool {
    function liquidationCall(address collateralAsset, address debtAsset, address user, uint256 debtToCover, bool receiveAToken)
        external;
    function flashLoanSimple(address receiver, address asset, uint256 amount, bytes calldata params, uint16 referralCode)
        external;
}

interface IMorphoFlash {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}

interface IVault {
    function flashLoan(address recipient, address[] memory tokens, uint256[] memory amounts, bytes memory userData) external;
}

/// ルートの 1 段：pool に tokenIn を渡して tokenOut を受け取る。
/// kind：0 = 集中流動性（Uniswap v3 型）、3 = Uniswap v2 型のペア（手数料 0.3%）、11・12 = aTriCrypto、20〜22 = Curve の aave プールの引き出し。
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

interface IUniV2Pair {
    function getReserves() external view returns (uint112, uint112, uint32);
    function swap(uint256 amount0Out, uint256 amount1Out, address to, bytes calldata data) external;
}

interface ITriCrypto {
    function coins(uint256 i) external view returns (address);
    function exchange(uint256 i, uint256 j, uint256 dx, uint256 minDy) external;
}

interface ICurveAave {
    function remove_liquidity_one_coin(uint256 amount, int128 i, uint256 minAmount, bool useUnderlying) external returns (uint256);
}

contract AaveCurveLiquidator {
    address public owner; // slot 0
    address public pool; // slot 1：貸し出しプール（Aave 型）
    address public morpho; // slot 2：Morpho Blue（無いチェーンは 0）
    address public vault; // slot 3：Balancer v2 の Vault（無いチェーンは 0）
    address public lender; // slot 4：flashLoanSimple の貸し手（Aave v3 のプール）
    uint256 private active; // slot 5：liquidate の実行中だけ 1
    address private curPool; // slot 6：いま swap を呼んでいる集中流動性プール
    address private curTokenIn; // slot 7：そのプールに払うトークン

    uint160 private constant MIN_SQRT = 4295128740; // TickMath.MIN_SQRT_RATIO + 1
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341; // MAX_SQRT_RATIO - 1

    event Liquidated(address indexed user, address collateral, address debt, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadSource();
    error NotEnoughProfit(uint256 got, uint256 need);
    error SwapShort(uint256 got, uint256 need);
    error BadRoute();
    error TokenCallFailed();

    constructor(address owner_, address pool_, address morpho_, address vault_, address lender_) {
        owner = owner_;
        pool = pool_;
        morpho = morpho_;
        vault = vault_;
        lender = lender_;
    }

    /// 清算を 1 回。route は担保の資産 → 借入の資産（同じ資産なら空）。利益（借入の資産の増分）が minProfit 未満ならリバート。
    function liquidate(
        uint8 src,
        address collateral,
        address debt,
        address user,
        uint256 debtToCover,
        Hop[] calldata route,
        uint256 minProfit
    ) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (route.length > 4) revert BadRoute();
        if (route.length == 0 ? collateral != debt : route[route.length - 1].tokenOut != debt) revert BadRoute();
        active = 1;
        uint256 before = IERC20(debt).balanceOf(address(this));
        bytes memory data = abi.encode(collateral, debt, user, route);
        if (src == 0) {
            if (morpho == address(0)) revert BadSource();
            IMorphoFlash(morpho).flashLoan(debt, debtToCover, data);
        } else if (src == 1) {
            if (vault == address(0)) revert BadSource();
            address[] memory tokens = new address[](1);
            uint256[] memory amounts = new uint256[](1);
            tokens[0] = debt;
            amounts[0] = debtToCover;
            IVault(vault).flashLoan(address(this), tokens, amounts, data);
        } else if (src == 2) {
            if (lender == address(0)) revert BadSource();
            ILendingPool(lender).flashLoanSimple(address(this), debt, debtToCover, data, 0);
        } else {
            revert BadSource();
        }
        uint256 afterBal = IERC20(debt).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        active = 0;
        if (afterBal > 0) _transfer(debt, owner, afterBal);
        emit Liquidated(user, collateral, debt, profit);
    }

    /// Morpho Blue のフラッシュローンのコールバック。返済は Morpho が引き取る（承認する）。
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external {
        if (msg.sender != morpho || active != 1) revert BadCallback();
        address debt = _run(assets, assets, data);
        _approve(debt, morpho, assets);
    }

    /// Balancer v2 の Vault のフラッシュローンのコールバック。返済は Vault に送る。
    function receiveFlashLoan(address[] memory tokens, uint256[] memory amounts, uint256[] memory feeAmounts, bytes memory userData)
        external
    {
        if (msg.sender != vault || active != 1 || tokens.length != 1) revert BadCallback();
        uint256 owe = amounts[0] + feeAmounts[0];
        address debt = _run(amounts[0], owe, userData);
        if (debt != tokens[0]) revert BadCallback();
        _transfer(debt, vault, owe);
    }

    /// Aave v3 の flashLoanSimple のコールバック。返済は貸し手が引き取る。
    function executeOperation(address asset, uint256 amount, uint256 premium, address initiator, bytes calldata params)
        external
        returns (bool)
    {
        if (msg.sender != lender || initiator != address(this) || active != 1) revert BadCallback();
        address debt = _run(amount, amount + premium, params);
        if (debt != asset) revert BadCallback();
        _approve(asset, lender, amount + premium);
        return true;
    }

    /// 清算して担保を借入の資産に替える。手元の借入の資産が owe に届かなければリバート。
    function _run(uint256 amount, uint256 owe, bytes memory data) private returns (address debt) {
        address collateral;
        address user;
        Hop[] memory route;
        (collateral, debt, user, route) = abi.decode(data, (address, address, address, Hop[]));
        _approve(debt, pool, amount);
        bool asReceipt = route.length > 0 && (route[0].kind == 11 || route[0].kind == 12);
        address tokenIn = asReceipt ? ITriCrypto(route[0].pool).coins(route[0].kind - 10) : collateral;
        ILendingPool(pool).liquidationCall(collateral, debt, user, amount, asReceipt);
        _approve(debt, pool, 0);
        if (route.length > 0) {
            uint256 amt = IERC20(tokenIn).balanceOf(address(this));
            for (uint256 i = 0; i < route.length; i++) {
                amt = _swap(route[i], tokenIn, amt);
                tokenIn = route[i].tokenOut;
            }
        }
        uint256 have = IERC20(debt).balanceOf(address(this));
        if (have < owe) revert SwapShort(have, owe);
    }

    function _swap(Hop memory h, address tokenIn, uint256 amountIn) private returns (uint256 out) {
        if (amountIn == 0 || h.tokenOut == tokenIn) revert BadRoute();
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
        } else if (h.kind >= 20 && h.kind <= 22) {
            _approve(tokenIn, h.pool, amountIn);
            ICurveAave(h.pool).remove_liquidity_one_coin(amountIn, int128(uint128(h.kind - 20)), 0, true);
            _approve(tokenIn, h.pool, 0);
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
