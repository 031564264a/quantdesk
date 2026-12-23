// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Aave 型（v2・v3 のフォーク）の清算を 1 つのトランザクションで行う契約（bots/fb_liq_aave2_avax、2026-12-17 Fable）。
/// bots/fb_liq_lendle_mantle（12-23 earner-fable）：下の契約に agniSwapCallback・fusionXV3SwapCallback・butterSwapCallback を足した
///   （bots/fb_liq_aave_mantle_agni の 3 つと 1 文字も違わない。中身は uniswapV3SwapCallback と同じ）。Lendle の清算者が売る 13 プールの工場は
///   Agni 0x25780dc8…・FusionX 0x530d2766…・0xeeca0a86… の 3 つで、どれも uniswapV3SwapCallback では支払いを取りに来ない（12-23 に factory() を読んだ）。
/// 中身は bots/fb_liq_aavefork_arb/live/Contract.sol（12-17 14:55 に Opus が確かめた AaveForkLiquidator）に、
/// 「別の Aave v3 の Pool から借りる口（src 3）」を足したもの。足したのは、aave（slot 7）・constructor の 5 番目の引数・
/// liquidate の src 3 の分岐・executeOperation が aave からの呼び戻しも受けること、の 4 か所だけ。
/// まねた相手：Avalanche の清算人の契約 0x8368a3f615c1744c43d1c3764938e6046ef35ce9（Aave v3 のフラッシュローン → Aave v2 の liquidationCall →
///   換金なしで返す。証拠の取引 0xf86a7238…f96a、+0.0153 ドル）と 0x988a2540c30b9ab860ee397e13ccb1976b2eb91e（v2 型のペアで換金。
///   証拠の取引 0xf3f69017…162a、+0.3983 ドル）。wiki status/markets.json の aave2_avalanche。
/// スワップと安全の作りは MorphoLiquidator v2（liq_morpho_base、12-15 Opus）・CForkLiquidator（fb_liq_moonwell_base）を写した。
/// 流れ：
///   1. 借入の資産を借りる（src 0 = Morpho Blue の flashLoan・手数料なし、src 1 = Balancer v2 の Vault の flashLoan、
///      src 2 = 貸し出しプール自身の flashLoanSimple・手数料あり、
///      src 3 = 別の Aave v3 の Pool の flashLoanSimple・手数料あり）
///   2. pool.liquidationCall(collateral, debt, user, amount, false) → 担保の資産を受け取る
///   3. ルート（最大 3 段、プール直）で借入の資産に替える
///   4. 借りた分（＋手数料）を返す → 残りが利益。minProfit 未満なら全体がリバート。利益はその取引の中で owner へ
/// 1 回の最大損失の保証（guarantor: atomic_revert）：利益不足・換金不足・清算の失敗はどれもリバートし、失うのはガス代だけ。
/// 呼べるのは owner だけ。貸し手・プールのコールバックは、自分が始めた清算の中で、いま呼んでいる相手からだけ受け付ける。
/// owner・pool・morpho・vault はストレージ（slot 0〜3）、aave は slot 7。デプロイ前に state override で仮のアドレスに置いて試算できる。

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
/// kind は MorphoLiquidator v2 と同じ番号（0 = 集中流動性（Uniswap v3 型）、3 = Uniswap v2 型のペア（手数料 0.3%））。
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

contract AaveForkLiquidator {
    address public owner; // slot 0
    address public pool; // slot 1：貸し出しプール（Aave 型）
    address public morpho; // slot 2：Morpho Blue（無いチェーンは 0）
    address public vault; // slot 3：Balancer v2 の Vault（無いチェーンは 0）
    uint256 private active; // slot 4：liquidate の実行中だけ 1
    address private curPool; // slot 5：いま swap を呼んでいる集中流動性プール
    address private curTokenIn; // slot 6：そのプールに払うトークン
    address public aave; // slot 7：別の Aave v3 の Pool（フラッシュローンを借りるだけ。無いチェーンは 0）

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

    constructor(address owner_, address pool_, address morpho_, address vault_, address aave_) {
        owner = owner_;
        pool = pool_;
        morpho = morpho_;
        vault = vault_;
        aave = aave_;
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
        if (route.length > 3) revert BadRoute();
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
            ILendingPool(pool).flashLoanSimple(address(this), debt, debtToCover, data, 0);
        } else if (src == 3) {
            if (aave == address(0)) revert BadSource();
            ILendingPool(aave).flashLoanSimple(address(this), debt, debtToCover, data, 0);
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

    /// 貸し出しプール自身か、別の Aave v3 の Pool のフラッシュローン（flashLoanSimple）のコールバック。返済は貸した側が引き取る。
    function executeOperation(address asset, uint256 amount, uint256 premium, address initiator, bytes calldata params)
        external
        returns (bool)
    {
        if ((msg.sender != pool && msg.sender != aave) || initiator != address(this) || active != 1) revert BadCallback();
        address debt = _run(amount, amount + premium, params);
        if (debt != asset) revert BadCallback();
        _approve(asset, msg.sender, amount + premium);
        return true;
    }

    /// 清算して担保を借入の資産に替える。手元の借入の資産が owe に届かなければリバート。
    function _run(uint256 amount, uint256 owe, bytes memory data) private returns (address debt) {
        address collateral;
        address user;
        Hop[] memory route;
        (collateral, debt, user, route) = abi.decode(data, (address, address, address, Hop[]));
        _approve(debt, pool, amount);
        ILendingPool(pool).liquidationCall(collateral, debt, user, amount, false);
        _approve(debt, pool, 0);
        if (route.length > 0) {
            address tokenIn = collateral;
            uint256 amt = IERC20(collateral).balanceOf(address(this));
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

    /// 同じコールバックの別名（Mantle の Agni のプールはこの名前で呼び戻す）。確かめることも払い方も上と同じ。
    function agniSwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();
        uint256 pay = amount0Delta > 0 ? uint256(amount0Delta) : uint256(amount1Delta);
        _transfer(curTokenIn, msg.sender, pay);
    }

    /// FusionX のプール用。上と同じ。
    function fusionXV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();
        uint256 pay = amount0Delta > 0 ? uint256(amount0Delta) : uint256(amount1Delta);
        _transfer(curTokenIn, msg.sender, pay);
    }

    /// Butter のプール用。上と同じ。
    function butterSwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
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
