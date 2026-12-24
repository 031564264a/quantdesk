// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Morpho Blue の清算を 1 つのトランザクションで行う契約（live/bots/liq_morpho_base、v2：2026-12-15 22:50 Opus）に、包みをほどく段（kind 4）と、利益から作り手に払う入口（liquidateBid）を足した版（fb_liq_morpho_eth、2026-12-24）。
/// v2 の変更（オーナー指示 12-15「Aerodrome でも売れる清算プログラムを作る」）：
///   Base の小型トークン担保（TOSHI・WMTX・KTA・USR など）の流動性は Aerodrome にあり、v1 の Uniswap v3 直のスワップでは返済額に届かず全部リバートしていた。
///   v2 はルーターを使わず、プールを直接呼ぶ。1 回の清算で最大 3 段のプールを通せる。プールの種類：
///     0 = 集中流動性（Uniswap v3・Aerodrome Slipstream・Aero の新しい CL。どれも swap(...) と uniswapV3SwapCallback）
///     1 = Aerodrome の旧プール（getAmountOut(amountIn, tokenIn) と swap(out0, out1, to, data)）
///     2 = Aero の新しいプール（MEV 税を含む getAmountOutWithTotalFee で受取額を出す）
///     3 = Uniswap v2 のペア（getReserves と 0.3% の手数料で受取額を出す）
///     4 = 1:1 で中身に戻せる包みをほどく（12-24 に fb_liq_morpho_eth だけに足した。Morpho の dCOMP → COMP。プールではないので pool には包み自身を書く）
/// 流れ：Morpho.liquidate → 担保がこの契約に届き onMorphoLiquidate → 担保をルートで借入の資産に替える → Morpho が返済額を引き取る → 残り（利益）を owner へ。
/// 元手は要らない（Morpho が先に担保を渡し、返済はコールバックの後に引き取る。手数料なし）。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：
///   - 利益が minProfit に届かなければ NotEnoughProfit で全体がリバートし、失うのはガス代だけ。
///   - ルートの最後の受取額が返済額に届かなければ SwapShort でリバート。
///   - 呼べるのは owner（KMS の署名鍵のアドレス）だけ。Morpho のコールバックは自分が始めた清算の中だけ、
///     プールのコールバックは「いま呼んでいるプール」からだけ受け付け、そのとき払うのは渡すと決めたトークンの、求められた量だけ。
/// owner・morpho はストレージ（slot 0・1）。デプロイ前に state override で仮のアドレスに置いて試算できる。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

struct MarketParams {
    address loanToken;
    address collateralToken;
    address oracle;
    address irm;
    uint256 lltv;
}

/// ルートの 1 段：pool に tokenIn を渡して tokenOut を受け取る。
struct Hop {
    address pool;
    uint8 kind;
    address tokenOut;
}

interface IMorpho {
    function liquidate(
        MarketParams memory marketParams,
        address borrower,
        uint256 seizedAssets,
        uint256 repaidShares,
        bytes memory data
    ) external returns (uint256, uint256);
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

/// 1:1 で中身に戻せる包み（Morpho の dCOMP・OpenZeppelin の ERC20Wrapper）
interface IWrapped {
    function underlying() external view returns (address);
    function withdrawTo(address account, uint256 amount) external returns (bool);
}

/// 作り手への払い方。pool は借入の資産 → WETH の集中流動性プール（借入の資産が WETH なら使わない）、bps は利益のうち minProfit を越えた分から払う割合
struct Bid {
    address pool;
    address weth;
    uint256 bps;
    uint256 minProfit;
}

interface IWETH {
    function withdraw(uint256 amount) external;
}

interface IUniV2Pair {
    function getReserves() external view returns (uint112, uint112, uint32);
}

contract MorphoLiquidator {
    address public owner; // slot 0
    address public morpho; // slot 1
    uint256 private active; // slot 2：liquidate の実行中だけ 1
    address private curPool; // slot 3：いま swap を呼んでいる集中流動性プール（それ以外は 0）
    address private curTokenIn; // slot 4：そのプールに払うトークン

    uint160 private constant MIN_SQRT = 4295128740; // TickMath.MIN_SQRT_RATIO + 1
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341; // MAX_SQRT_RATIO - 1

    event Liquidated(address indexed borrower, address loan, address collateral, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error NotEnoughProfit(uint256 got, uint256 need);
    error SwapShort(uint256 got, uint256 need);
    error BadRoute();
    error TokenCallFailed();
    error PayFailed();

    constructor(address owner_, address morpho_) {
        owner = owner_;
        morpho = morpho_;
    }

    /// 清算を 1 回。seizedAssets か repaidShares のどちらか一方だけを 0 でなくする（Morpho の決まり）。
    /// route は担保 → 借入の資産。最後の段の tokenOut は借入の資産でなければならない（担保 = 借入なら空）。
    /// 利益（借入の資産の増分）が minProfit 未満ならリバート。利益は owner に送る。
    function liquidate(
        MarketParams calldata mp,
        address borrower,
        uint256 seizedAssets,
        uint256 repaidShares,
        Hop[] calldata route,
        uint256 minProfit
    ) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (route.length > 3) revert BadRoute();
        if (route.length == 0 ? mp.collateralToken != mp.loanToken : route[route.length - 1].tokenOut != mp.loanToken) {
            revert BadRoute();
        }
        active = 1;
        uint256 before = IERC20(mp.loanToken).balanceOf(address(this));
        IMorpho(morpho).liquidate(mp, borrower, seizedAssets, repaidShares, abi.encode(mp.collateralToken, route));
        uint256 afterBal = IERC20(mp.loanToken).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        active = 0;
        if (afterBal > 0) _transfer(mp.loanToken, owner, afterBal);
        emit Liquidated(borrower, mp.loanToken, mp.collateralToken, profit);
    }

    /// WETH をほどいたときの ETH を受けるためだけ。
    receive() external payable {}

    /// liquidate と同じ清算をして、利益のうち bid.minProfit を越えた分の bid.bps（1 万分率）を ETH でブロックの作り手（block.coinbase）に払う。
    /// 払った後に残る利益（戻り値）が bid.minProfit 未満なら全部取り消し＝作り手にも 1 wei も渡らない。
    function liquidateBid(
        MarketParams calldata mp,
        address borrower,
        uint256 seizedAssets,
        uint256 repaidShares,
        Hop[] calldata route,
        Bid calldata bid
    ) external returns (uint256 kept) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (route.length > 3 || bid.bps > 9900) revert BadRoute();
        if (route.length == 0 ? mp.collateralToken != mp.loanToken : route[route.length - 1].tokenOut != mp.loanToken) {
            revert BadRoute();
        }
        active = 1;
        address loan = mp.loanToken;
        uint256 before = IERC20(loan).balanceOf(address(this));
        IMorpho(morpho).liquidate(mp, borrower, seizedAssets, repaidShares, abi.encode(mp.collateralToken, route));
        kept = _gain(loan, before);
        if (kept < bid.minProfit) revert NotEnoughProfit(kept, bid.minProfit);
        _bid(bid, loan, (kept - bid.minProfit) * bid.bps / 10_000);
        kept = _gain(loan, before);
        if (kept < bid.minProfit) revert NotEnoughProfit(kept, bid.minProfit);
        active = 0;
        if (before + kept > 0) _transfer(loan, owner, before + kept);
        emit Liquidated(borrower, loan, mp.collateralToken, kept);
    }

    function _gain(address loan, uint256 before) private view returns (uint256) {
        uint256 b = IERC20(loan).balanceOf(address(this));
        return b > before ? b - before : 0;
    }

    /// 利益の一部（part、借入の資産）を WETH に替え、ほどいて作り手に払う。
    function _bid(Bid calldata bid, address loan, uint256 part) private {
        if (part == 0) return;
        address w = bid.weth;
        uint256 pay = loan == w ? part : _swap(Hop(bid.pool, 0, w), loan, part);
        IWETH(w).withdraw(pay);
        (bool ok,) = block.coinbase.call{value: pay}("");
        if (!ok) revert PayFailed();
    }

    /// Morpho のコールバック：担保は受け取り済み。ルートで借入の資産に替え、返済額 repaidAssets を承認する。
    function onMorphoLiquidate(uint256 repaidAssets, bytes calldata data) external {
        if (msg.sender != morpho || active != 1) revert BadCallback();
        (address tokenIn, Hop[] memory route) = abi.decode(data, (address, Hop[]));
        uint256 amount = IERC20(tokenIn).balanceOf(address(this));
        address loan = tokenIn;
        for (uint256 i = 0; i < route.length; i++) {
            amount = _swap(route[i], tokenIn, amount);
            tokenIn = route[i].tokenOut;
            loan = tokenIn;
        }
        uint256 have = IERC20(loan).balanceOf(address(this));
        if (have < repaidAssets) revert SwapShort(have, repaidAssets);
        _approve(loan, morpho, repaidAssets);
    }

    function _swap(Hop memory h, address tokenIn, uint256 amountIn) private returns (uint256 out) {
        if (amountIn == 0 || h.tokenOut == tokenIn) revert BadRoute();
        uint256 b0 = IERC20(h.tokenOut).balanceOf(address(this));
        if (h.kind == 4) {
            // 包みをほどく段：pool は包みのトークン自身、tokenOut はその中身だけ
            if (h.pool != tokenIn || IWrapped(tokenIn).underlying() != h.tokenOut) revert BadRoute();
            if (!IWrapped(tokenIn).withdrawTo(address(this), amountIn)) revert TokenCallFailed();
            return IERC20(h.tokenOut).balanceOf(address(this)) - b0;
        }
        bool zeroForOne = tokenIn < h.tokenOut; // token0 はアドレスの小さい方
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
