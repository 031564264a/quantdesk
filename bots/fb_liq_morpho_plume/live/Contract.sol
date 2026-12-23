// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Plume の Morpho の清算を 1 つの取引で行う契約（12-23 builder-pc）。土台は bots/fb_liq_morpho_flr の MorphoSplitLiquidator
/// （元は Base の本番の MorphoLiquidator）。権限・コールバックの確かめ・最低利益・取り消しは同じ。
/// 変えた所：売り道は 1 本（最大 3 段）にした。段の種類 4 ＝ Nest の預かり証（nALPHA など）を発行元の契約で pUSD に替える（instantRedeem）を足した。
///   売り残しの担保があれば取り消す。担保がラップした native そのもののときは、残りも利益（受け取る通貨）として数える。
///   段の種類 1〜3 と Enosys の呼び返しは消した（Plume で使わない）。
/// 流れ：Morpho.liquidate → 担保がこの契約に届き onMorphoLiquidate → 担保を借入の資産に替える → Morpho が返済額を引き取る → 残りを出口のプールで WPLUME に替えて owner へ。
/// 元手は要らない（Morpho が先に担保を渡し、返済はコールバックの後に引き取る。手数料なし）。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：
///   - 利益が minProfit に届かなければ NotEnoughProfit で全体がリバートし、失うのはガス代だけ。
///   - 売った額が返済額に届かなければ SwapShort、担保や借入の資産が売れ残れば Leftover でリバート。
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

/// Nest の預かり証を発行元で現金（pUSD）に替える契約（nALPHA は 0x9bb98100…）。関数番号 0x77a84317
interface INestRedeem {
    function instantRedeem(uint256 shares, address receiver, address owner) external returns (uint256);
}

contract MorphoPlumeLiquidator {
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
    error Leftover(address token, uint256 left);
    error BadRoute();
    error TokenCallFailed();

    constructor(address owner_, address morpho_) {
        owner = owner_;
        morpho = morpho_;
    }

    /// 清算を 1 回。seizedAssets か repaidShares のどちらか一方だけを 0 でなくする（Morpho の決まり）。
    /// hops は担保 → 借入の資産（最後の段の tokenOut は借入の資産）。
    /// exit.pool が 0 でなければ、借入の資産の余りを同じ取引の中で exit.tokenOut に替える。
    /// 利益は受け取る通貨（exit があれば exit.tokenOut、無ければ借入の資産）の増分。minProfit 未満ならリバート。利益は owner に送る。
    function liquidate(
        MarketParams calldata mp,
        address borrower,
        uint256 seizedAssets,
        uint256 repaidShares,
        Hop[] calldata hops,
        Hop calldata exit,
        uint256 minProfit
    ) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (hops.length == 0 || hops.length > 3 || hops[hops.length - 1].tokenOut != mp.loanToken) revert BadRoute();
        active = 1;
        address paid = exit.pool == address(0) ? mp.loanToken : exit.tokenOut;
        uint256[3] memory b = [_bal(paid), _bal(mp.loanToken), _bal(mp.collateralToken)];
        _run(mp, borrower, seizedAssets, repaidShares, hops);
        if (paid != mp.loanToken) {
            uint256 more = _bal(mp.loanToken);
            if (more > b[1]) _swap(exit, mp.loanToken, more - b[1]);
            _noneLeft(mp.loanToken, b[1]);
        }
        if (paid != mp.collateralToken) _noneLeft(mp.collateralToken, b[2]);
        profit = _bal(paid);
        profit = profit > b[0] ? profit - b[0] : 0;
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        if (profit > 0) _transfer(paid, owner, profit);
        active = 0;
        emit Liquidated(borrower, mp.loanToken, mp.collateralToken, profit);
    }

    function _run(MarketParams calldata mp, address borrower, uint256 seizedAssets, uint256 repaidShares, Hop[] calldata hops) private {
        IMorpho(morpho).liquidate(mp, borrower, seizedAssets, repaidShares, abi.encode(mp.collateralToken, mp.loanToken, hops));
    }

    function _bal(address token) private view returns (uint256) {
        return IERC20(token).balanceOf(address(this));
    }

    function _noneLeft(address token, uint256 before) private view {
        uint256 left = _bal(token);
        if (left > before) revert Leftover(token, left - before);
    }

    /// Morpho のコールバック：担保は受け取り済み。借入の資産へ替え、返済額 repaidAssets を承認する。
    function onMorphoLiquidate(uint256 repaidAssets, bytes calldata data) external {
        if (msg.sender != morpho || active != 1) revert BadCallback();
        (address tokenIn, address loan, Hop[] memory hops) = abi.decode(data, (address, address, Hop[]));
        uint256 amount = _bal(tokenIn);
        for (uint256 i = 0; i < hops.length; i++) {
            amount = _swap(hops[i], tokenIn, amount);
            tokenIn = hops[i].tokenOut;
        }
        uint256 have = _bal(loan);
        if (have < repaidAssets) revert SwapShort(have, repaidAssets);
        _approve(loan, morpho, repaidAssets);
    }

    function _swap(Hop memory h, address tokenIn, uint256 amountIn) private returns (uint256) {
        if (amountIn == 0 || h.tokenOut == tokenIn) revert BadRoute();
        uint256 b0 = _bal(h.tokenOut);
        if (h.kind == 0) {
            bool zeroForOne = tokenIn < h.tokenOut; // token0 はアドレスの小さい方
            curPool = h.pool;
            curTokenIn = tokenIn;
            ICLPool(h.pool).swap(address(this), zeroForOne, int256(amountIn), zeroForOne ? MIN_SQRT : MAX_SQRT, "");
            curPool = address(0);
            curTokenIn = address(0);
        } else if (h.kind == 4) {
            _approve(tokenIn, h.pool, amountIn);
            INestRedeem(h.pool).instantRedeem(amountIn, address(this), address(this));
            _approve(tokenIn, h.pool, 0);
        } else {
            revert BadRoute();
        }
        return _bal(h.tokenOut) - b0;
    }

    /// 集中流動性プールのコールバック：いま呼んでいるプールにだけ、渡すと決めたトークンを、求められた量だけ払う。
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();
        uint256 pay = amount0Delta > 0 ? uint256(amount0Delta) : uint256(amount1Delta);
        _transfer(curTokenIn, msg.sender, pay);
    }

    /// 同じもの。Algebra 型のプール（0x05acf221…。相手の取引 0x1f2f9ba9… と同じプール）は、この名前で払いを求める。
    function algebraSwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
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
