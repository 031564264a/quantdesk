// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// 償還の裁定を 1 つのトランザクションで行う契約（bots/fb_redeem_base_6b29、2026-12-18 Fable）。
/// まねた相手：Base の Liquity v1 型の TroveManager 0x6b2983e7d345eea1c385468bc110df94eba4029d で
///   Redemption(uint256,uint256,uint256,uint256) を出している償還者（wiki status/event_ledger.json、12-18 07:12 JST の版：24 時間で 13 件）。
/// スワップと安全の作りは FlashCycleArb（fb_arb_cycle_*）・AaveForkLiquidator（fb_liq_aavefork_arb）を写した。
/// 流れ：
///   1. WETH を Morpho Blue の flashLoan で借りる（手数料なし）
///   2. ルート（1〜3 段、プール直）で WETH → ステーブルに替える
///   3. TroveManager.redeemCollateral でステーブルを渡し、担保の ETH を受け取る（プロトコルが公開している償還。額面 1 ドル分の ETH − 手数料）
///   4. 受け取った ETH を WETH に包む
///   5. WETH が「借りる前の残高＋借りた額」に届かなければリバート（RepayShort）
///   6. 借りた分を返す → 残りが利益。0 か minProfit 未満なら全体がリバート。利益は WETH のまま、その取引の中で owner へ
/// 1 回の最大損失の保証（guarantor: flashloan_revert）：元手は借りた分だけ。ステーブルが買えない・償還が満額通らない・
///   戻りが足りない・利益不足はどれもリバートし、失うのはガス代だけ。
/// 利益は借りた通貨（WETH）そのもので数える。オラクルの評価額では数えない。受け取った ETH・ステーブルを持ち続けない。
/// 呼べるのは owner だけ。貸し手・プールのコールバックは、自分が始めた取引の中で、いま呼んでいる相手からだけ受け付ける。
/// owner・morpho・weth はストレージ（slot 0・1・2）。デプロイ前に state override で仮のアドレスに置いて試算できる。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IMorphoFlash {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}

interface IWETH {
    function deposit() external payable;
}

/// Liquity v1 の TroveManager（フォークも同じ形のものだけ）。ステーブルは呼び出し元から焼かれ、ETH が呼び出し元に送られる。
interface ITroveManager {
    function redeemCollateral(
        uint256 amount,
        address firstRedemptionHint,
        address upperPartialRedemptionHint,
        address lowerPartialRedemptionHint,
        uint256 partialRedemptionHintNICR,
        uint256 maxIterations,
        uint256 maxFeePercentage
    ) external;
}

/// ルートの 1 段：pool に tokenIn を渡して tokenOut を受け取る。
/// kind：0 = 集中流動性（Uniswap v3 型・Aerodrome の集中流動性・Algebra・Pancake v3）、3 = Uniswap v2 型のペア（手数料 0.3%）、
///       4 = Solidly 型のペア（Aerodrome の旧プール。出る量はプールの getAmountOut に聞く）。
struct Hop {
    address pool;
    uint8 kind;
    address tokenOut;
}

/// 償還の中身。redeemAmount が 0 のときは見積もりだけ（スワップで得たステーブルの量を Quote で返して取り消す）。
struct Plan {
    address troveManager;
    address stable;
    uint256 redeemAmount;
    address firstHint;
    address upperHint;
    address lowerHint;
    uint256 partialNICR;
    uint256 maxIterations;
    uint256 maxFee;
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

interface ISolidlyPair {
    function getAmountOut(uint256 amountIn, address tokenIn) external view returns (uint256);
}

contract FlashRedeemArb {
    address public owner; // slot 0
    address public morpho; // slot 1：Morpho Blue
    address public weth; // slot 2：包んだ ETH
    uint256 private active; // slot 3：redeem の実行中だけ 1
    address private curPool; // slot 4：いま swap を呼んでいる集中流動性プール
    address private curTokenIn; // slot 5：そのプールに払うトークン

    uint160 private constant MIN_SQRT = 4295128740; // TickMath.MIN_SQRT_RATIO + 1
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341; // MAX_SQRT_RATIO - 1

    event Redeemed(address indexed troveManager, uint256 borrowed, uint256 redeemed, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error NotEnoughProfit(uint256 got, uint256 need);
    error Quote(uint256 stableOut);
    error SwapShort(uint256 got, uint256 need);
    error RedeemShort(uint256 burned, uint256 need);
    error RepayShort(uint256 got, uint256 need);
    error BadRoute();
    error TokenCallFailed();

    constructor(address owner_, address morpho_, address weth_) {
        owner = owner_;
        morpho = morpho_;
        weth = weth_;
    }

    /// 償還で受け取る ETH の受け口（中身は空。受け取った ETH は同じ取引の中で WETH に包む）。
    receive() external payable {}

    /// 償還の裁定を 1 回。WETH を amount 借り、route でステーブルに替え、plan のとおり償還し、ETH を包んで返す。
    /// 利益（WETH の増分）が 0 か minProfit 未満ならリバート。
    function redeem(uint256 amount, Hop[] calldata route, Plan calldata plan, uint256 minProfit) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (amount == 0 || route.length == 0 || route.length > 3) revert BadRoute();
        if (route[route.length - 1].tokenOut != plan.stable || plan.stable == weth) revert BadRoute();
        active = 1;
        address w = weth;
        uint256 before = IERC20(w).balanceOf(address(this));
        IMorphoFlash(morpho).flashLoan(w, amount, abi.encode(before, route, plan));
        uint256 afterBal = IERC20(w).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit == 0 || profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        active = 0;
        _transfer(w, owner, afterBal);
        // 端数のステーブル（買えた量 − 償還した量）も残さず owner へ。利益には数えない
        uint256 dust = IERC20(plan.stable).balanceOf(address(this));
        if (dust > 0) _transfer(plan.stable, owner, dust);
        emit Redeemed(plan.troveManager, amount, plan.redeemAmount, profit);
    }

    /// Morpho Blue のフラッシュローンのコールバック。返済は Morpho が引き取る（承認する）。
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external {
        if (msg.sender != morpho || active != 1) revert BadCallback();
        (uint256 before, Hop[] memory route, Plan memory plan) = abi.decode(data, (uint256, Hop[], Plan));
        address w = weth;
        address tokenIn = w;
        uint256 amt = assets;
        for (uint256 i = 0; i < route.length; i++) {
            amt = _swap(route[i], tokenIn, amt);
            tokenIn = route[i].tokenOut;
        }
        uint256 have = IERC20(plan.stable).balanceOf(address(this));
        if (plan.redeemAmount == 0) revert Quote(have);
        if (have < plan.redeemAmount) revert SwapShort(have, plan.redeemAmount);
        ITroveManager(plan.troveManager).redeemCollateral(
            plan.redeemAmount, plan.firstHint, plan.upperHint, plan.lowerHint, plan.partialNICR, plan.maxIterations, plan.maxFee
        );
        // 償還は満額通ったときだけ認める（一部しか焼かれなければ、買ったステーブルが売れ残るので取り消す）
        uint256 left = IERC20(plan.stable).balanceOf(address(this));
        if (left + plan.redeemAmount > have) revert RedeemShort(have - left, plan.redeemAmount);
        uint256 eth = address(this).balance;
        if (eth > 0) IWETH(w).deposit{value: eth}();
        uint256 got = IERC20(w).balanceOf(address(this));
        if (got < before + assets) revert RepayShort(got, before + assets);
        _approve(w, morpho, assets);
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
        } else if (h.kind == 3 || h.kind == 4) {
            if (h.kind == 3) {
                (uint112 r0, uint112 r1,) = IUniV2Pair(h.pool).getReserves();
                (uint256 rIn, uint256 rOut) = zeroForOne ? (uint256(r0), uint256(r1)) : (uint256(r1), uint256(r0));
                uint256 x = amountIn * 997;
                out = x * rOut / (rIn * 1000 + x);
            } else {
                out = ISolidlyPair(h.pool).getAmountOut(amountIn, tokenIn);
            }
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
        _transfer(curTokenIn, msg.sender, amount0Delta > 0 ? uint256(amount0Delta) : uint256(amount1Delta));
    }

    /// Algebra のプールの呼び戻し。中身は同じ。
    function algebraSwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();
        _transfer(curTokenIn, msg.sender, amount0Delta > 0 ? uint256(amount0Delta) : uint256(amount1Delta));
    }

    /// Pancake v3 のプールの呼び戻し。中身は同じ。
    function pancakeV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();
        _transfer(curTokenIn, msg.sender, amount0Delta > 0 ? uint256(amount0Delta) : uint256(amount1Delta));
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

    function _approve(address token, address spender, uint256 amount) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(0x095ea7b3, spender, 0));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
        if (amount == 0) return;
        (ok, ret) = token.call(abi.encodeWithSelector(0x095ea7b3, spender, amount));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }
}
