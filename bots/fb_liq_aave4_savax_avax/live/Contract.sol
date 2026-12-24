// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Aave V4（Spoke）の清算を 1 つのトランザクションで行う契約（bots/fb_liq_aave4_avax、2026-12-23 earner）。
/// 中身は bots/fb_liq_aave3_avax/live/Contract.sol（判定役が確かめた AaveForkLiquidator）から、次だけを変えたもの：
///   1. 清算の入口が Spoke の liquidationCall(担保の番号, 借入の番号, 借り手, 返す額, false)。番号は ids（上位 128 ビット＝担保、下位＝借入）で受け取る
///   2. 貸し手は Aave v3 の Pool の flashLoanSimple だけ（Morpho・Balancer・清算するプール自身から借りる口は消した）
///   3. Algebra 型のプールの呼び戻し（algebraSwapCallback）にも、同じ確かめをして答える
/// まねた相手：0xa8fcef0f8959befccd10060df57e51fad3fb44cc（取引 0xff7d976ee6c30398f50a94d85b66e87eb58b6dbeb44de9d30f5ded0feb367db6、+237.32 USDC）・
///   0x6ebfb34731d9714afe453ff447bc9441b25e88c8（取引 0x62b03f701f2425d7f4dcd3fc824431f338f0f02d2ebc223c8afbb13304c850ac、+25.69 USDC）。
/// 流れ：借入の資産を借りる → 清算して担保を受け取る → ルート（最大 3 段、プール直）で借入の資産に替える → 借りた分と手数料を返す →
///   残りが利益。minProfit 未満なら全体がリバート。利益はその取引の中で owner へ。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：利益不足・換金不足・清算の失敗はどれもリバートし、失うのはガス代だけ。
/// 呼べるのは owner だけ。貸し手・プールのコールバックは、自分が始めた清算の中で、いま呼んでいる相手からだけ受け付ける。
/// owner・spoke・lender はストレージ（slot 0〜2）。デプロイ前に state override で仮のアドレスに置いて試算できる。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface ISpoke {
    function liquidationCall(uint256 collateralReserveId, uint256 debtReserveId, address user, uint256 debtToCover, bool receiveShares)
        external;
}

interface ILender {
    function flashLoanSimple(address receiver, address asset, uint256 amount, bytes calldata params, uint16 referralCode)
        external;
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

contract AaveV4Liquidator {
    address public owner; // slot 0
    address public spoke; // slot 1：清算する Aave V4 の Spoke
    address public lender; // slot 2：フラッシュローンを借りる Aave v3 の Pool
    uint256 private active; // slot 3：liquidate の実行中だけ 1
    address private curPool; // slot 4：いま swap を呼んでいる集中流動性プール
    address private curTokenIn; // slot 5：そのプールに払うトークン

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

    constructor(address owner_, address spoke_, address lender_) {
        owner = owner_;
        spoke = spoke_;
        lender = lender_;
    }

    /// 清算を 1 回。route は担保の資産 → 借入の資産（同じ資産なら空）。利益（借入の資産の増分）が minProfit 未満ならリバート。
    /// debtToCover は借りる額でもある。Spoke が引き取るのは必要な分だけなので、余りは手元に残って返済に回る。
    function liquidate(
        address collateral,
        address debt,
        uint256 ids,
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
        ILender(lender).flashLoanSimple(address(this), debt, debtToCover, abi.encode(collateral, ids, user, route), 0);
        uint256 afterBal = IERC20(debt).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        active = 0;
        if (afterBal > 0) _transfer(debt, owner, afterBal);
        emit Liquidated(user, collateral, debt, profit);
    }

    /// 貸し手のフラッシュローン（flashLoanSimple）のコールバック。返済は貸した側が引き取る。
    function executeOperation(address asset, uint256 amount, uint256 premium, address initiator, bytes calldata params)
        external
        returns (bool)
    {
        if (msg.sender != lender || initiator != address(this) || active != 1) revert BadCallback();
        _run(asset, amount, amount + premium, params);
        _approve(asset, lender, amount + premium);
        return true;
    }

    /// 清算して担保を借入の資産に替える。手元の借入の資産が owe に届かなければリバート。
    function _run(address debt, uint256 amount, uint256 owe, bytes memory data) private {
        (address collateral, uint256 ids, address user, Hop[] memory route) = abi.decode(data, (address, uint256, address, Hop[]));
        _approve(debt, spoke, amount);
        ISpoke(spoke).liquidationCall(ids >> 128, uint256(uint128(ids)), user, amount, false);
        _approve(debt, spoke, 0);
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
        _pay(amount0Delta, amount1Delta);
    }

    /// Algebra 型のプール（0x859592a4 の USDC/USDt。相手 0x22e8fc5c が使った）は、同じ swap で呼び戻しの名前だけ違う。
    function algebraSwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();
        _pay(amount0Delta, amount1Delta);
    }

    function _pay(int256 amount0Delta, int256 amount1Delta) private {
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
