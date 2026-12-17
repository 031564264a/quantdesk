// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// フラッシュローンで借りて、プールを順に回って同じ通貨に戻す裁定を 1 つのトランザクションで行う契約（bots/fb_arb_cycle_*、2026-12-18 Fable）。
/// まねた相手：Morpho Blue のフラッシュローンの借り手（wiki status/event_ledger.json の flash_borrowers）。
///   Arbitrum 0x479b2d4c58b9dcc6160bec8a4ace695d356cbf84（24 時間で 68 回。証拠の取引 0xfd5e12e3…7e83、notes/earners/arbitrum-0x86bf65cb.md）、
///   Base 0x8a7c2f017d57ad5249ae9f37dff49e65a2eadb80（24 時間で 787 回。証拠の取引 0xff850923…c193）。
/// スワップと安全の作りは AaveForkLiquidator（fb_liq_aavefork_arb）・MorphoLiquidator v2（liq_morpho_base、12-15 Opus）を写した。
/// 流れ：
///   1. token を Morpho Blue の flashLoan で借りる（手数料なし）
///   2. ルート（2〜4 段、プール直）を順に回る。最後の段は token に戻る
///   3. 手元の token が「借りる前の残高＋借りた額」に届かなければリバート（SwapShort）
///   4. 借りた分を返す → 残りが利益。0 か minProfit 未満なら全体がリバート。利益はその取引の中で owner へ
/// 1 回の最大損失の保証（guarantor: flashloan_revert）：元手は借りた分だけ。戻りが足りない・利益不足はどれもリバートし、失うのはガス代だけ。
/// 利益は借りた通貨（token）そのもので数える。別の通貨やオラクルの評価額では数えない。受け取ったものを持ち続けない。
/// 呼べるのは owner だけ。貸し手・プールのコールバックは、自分が始めた裁定の中で、いま呼んでいる相手からだけ受け付ける。
/// owner・morpho はストレージ（slot 0・1）。デプロイ前に state override で仮のアドレスに置いて試算できる。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IMorphoFlash {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}

/// ルートの 1 段：pool に tokenIn を渡して tokenOut を受け取る。
/// kind は MorphoLiquidator v2 と同じ番号（0 = 集中流動性（Uniswap v3 型・Algebra・Pancake v3）、3 = Uniswap v2 型のペア（手数料 0.3%））。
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

contract FlashCycleArb {
    address public owner; // slot 0
    address public morpho; // slot 1：Morpho Blue
    uint256 private active; // slot 2：arb の実行中だけ 1
    address private curPool; // slot 3：いま swap を呼んでいる集中流動性プール
    address private curTokenIn; // slot 4：そのプールに払うトークン

    uint160 private constant MIN_SQRT = 4295128740; // TickMath.MIN_SQRT_RATIO + 1
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341; // MAX_SQRT_RATIO - 1

    event Arbed(address indexed token, uint256 amount, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error NotEnoughProfit(uint256 got, uint256 need);
    error SwapShort(uint256 got, uint256 need);
    error BadRoute();
    error TokenCallFailed();

    constructor(address owner_, address morpho_) {
        owner = owner_;
        morpho = morpho_;
    }

    /// 裁定を 1 回。token を amount 借り、route を回って token に戻す。利益（token の増分）が 0 か minProfit 未満ならリバート。
    function arb(address token, uint256 amount, Hop[] calldata route, uint256 minProfit) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (amount == 0 || route.length < 2 || route.length > 4) revert BadRoute();
        if (route[route.length - 1].tokenOut != token) revert BadRoute();
        active = 1;
        uint256 before = IERC20(token).balanceOf(address(this));
        IMorphoFlash(morpho).flashLoan(token, amount, abi.encode(token, before, route));
        uint256 afterBal = IERC20(token).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit == 0 || profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        active = 0;
        _transfer(token, owner, afterBal);
        emit Arbed(token, amount, profit);
    }

    /// Morpho Blue のフラッシュローンのコールバック。返済は Morpho が引き取る（承認する）。
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external {
        if (msg.sender != morpho || active != 1) revert BadCallback();
        (address token, uint256 before, Hop[] memory route) = abi.decode(data, (address, uint256, Hop[]));
        address tokenIn = token;
        uint256 amt = assets;
        for (uint256 i = 0; i < route.length; i++) {
            amt = _swap(route[i], tokenIn, amt);
            tokenIn = route[i].tokenOut;
        }
        uint256 have = IERC20(token).balanceOf(address(this));
        if (have < before + assets) revert SwapShort(have, before + assets);
        _approve(token, morpho, assets);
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
        _transfer(curTokenIn, msg.sender, amount0Delta > 0 ? uint256(amount0Delta) : uint256(amount1Delta));
    }

    /// Algebra（Camelot v3 など）のプールの呼び戻し。中身は同じ。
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

    // USDT は 0 でない承認を直接変えられないので、いったん 0 にしてから設定する
    function _approve(address token, address spender, uint256 amount) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(0x095ea7b3, spender, 0));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
        if (amount == 0) return;
        (ok, ret) = token.call(abi.encodeWithSelector(0x095ea7b3, spender, amount));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }
}
