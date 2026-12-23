// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Compound v3（Comet）が引き取った担保の割引売りを、1 つのトランザクションで買って売る契約（bots/fb_auction_comet_multi、2026-12-23 earner）。
/// 骨組みは bots/fb_liq_aave4_avax/live/Contract.sol（判定役が確かめた AaveV4Liquidator）。変えたのは次だけ：
///   1. 清算の入口の代わりに Comet.buyCollateral（誰でも呼べる。Comet が決めた割引の値段で売る）
///   2. Curve の 2 つ組のプール（種類 4〜7）を足した。native の ETH で受け取ったら同じ取引の中で WETH に包む
///   3. 担保や途中の通貨が売れ残ったら全体を取り消す（Unsold）
/// まねた相手：0xf000042d2b48921c234f15d167e7874f594f303e（取引 0x8b1d76797711b31942e9b3b56b62f8c1d00f2c89e7ad1f5a0f435ed46781aca7、Optimism、+0.0735 WETH）。
/// 流れ：Aave v3 から base（USDC・USDT・WETH）を借りる → 割引の担保を買う → ルート（最大 3 段）で base に戻す → 借りた分と手数料を返す →
///   残りが利益。minProfit 未満なら全体がリバート。利益はその取引の中で owner へ。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：利益不足・換金不足・売り切れはどれもリバートし、失うのはガス代だけ。
/// 呼べるのは owner だけ。貸し手・プールのコールバックは、自分が始めた取引の中で、いま呼んでいる相手からだけ受け付ける。
/// owner・lender・weth はストレージ（slot 0〜2）。デプロイ前に state override で仮のアドレスに置いて試算できる。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IWETH {
    function deposit() external payable;
}

interface IComet {
    function baseToken() external view returns (address);
    function buyCollateral(address asset, uint256 minAmount, uint256 baseAmount, address recipient) external;
}

interface ILender {
    function flashLoanSimple(address receiver, address asset, uint256 amount, bytes calldata params, uint16 referralCode)
        external;
}

/// ルートの 1 段：pool に tokenIn を渡して tokenOut を受け取る。
/// kind：0 = 集中流動性（Uniswap v3 型・Algebra 型）、3 = Uniswap v2 型のペア（手数料 0.3%）、4・5 = Curve の番号が int128 の型（0→1・1→0）、6・7 = 番号が uint256 の型（0→1・1→0）。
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

interface ICurvePool {
    function exchange(int128 i, int128 j, uint256 dx, uint256 minDy) external returns (uint256);
}

interface ICurveCryptoPool {
    function exchange(uint256 i, uint256 j, uint256 dx, uint256 minDy) external returns (uint256);
}

contract CometBuyer {
    address public owner; // slot 0
    address public lender; // slot 1：フラッシュローンを借りる Aave v3 の Pool
    address public weth; // slot 2：native を包む先（使わないチェーンでは、その包んだ native）
    uint256 private active; // slot 3：buy の実行中だけ 1
    address private curPool; // slot 4：いま swap を呼んでいる集中流動性プール
    address private curTokenIn; // slot 5：そのプールに払うトークン

    uint160 private constant MIN_SQRT = 4295128740; // TickMath.MIN_SQRT_RATIO + 1
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341; // MAX_SQRT_RATIO - 1

    event Bought(address indexed comet, address indexed asset, uint256 baseAmount, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error NotEnoughProfit(uint256 got, uint256 need);
    error SwapShort(uint256 got, uint256 need);
    error Unsold(address token, uint256 left);
    error BadRoute();
    error TokenCallFailed();

    constructor(address owner_, address lender_, address weth_) {
        owner = owner_;
        lender = lender_;
        weth = weth_;
    }

    receive() external payable {}

    /// 割引の担保を baseAmount 分だけ買って売る。route は担保 → base。利益（base の増分）が minProfit 未満ならリバート。
    function buy(address comet, address asset, uint256 baseAmount, Hop[] calldata route, uint256 minProfit)
        external
        returns (uint256 profit)
    {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        address base = IComet(comet).baseToken();
        if (route.length == 0 || route.length > 3 || asset == base || route[route.length - 1].tokenOut != base) revert BadRoute();
        active = 1;
        uint256 before = IERC20(base).balanceOf(address(this));
        ILender(lender).flashLoanSimple(address(this), base, baseAmount, abi.encode(comet, asset, route), 0);
        uint256 afterBal = IERC20(base).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        active = 0;
        if (afterBal > 0) _transfer(base, owner, afterBal);
        emit Bought(comet, asset, baseAmount, profit);
    }

    /// 貸し手のフラッシュローン（flashLoanSimple）のコールバック。返済は貸した側が引き取る。
    function executeOperation(address base, uint256 amount, uint256 premium, address initiator, bytes calldata params)
        external
        returns (bool)
    {
        if (msg.sender != lender || initiator != address(this) || active != 1) revert BadCallback();
        (address comet, address asset, Hop[] memory route) = abi.decode(params, (address, address, Hop[]));
        _approve(base, comet, amount);
        IComet(comet).buyCollateral(asset, 0, amount, address(this));
        _approve(base, comet, 0);
        address tokenIn = asset;
        uint256 amt = IERC20(asset).balanceOf(address(this));
        for (uint256 i = 0; i < route.length; i++) {
            amt = _swap(route[i], tokenIn, amt);
            tokenIn = route[i].tokenOut;
        }
        uint256 have = IERC20(base).balanceOf(address(this));
        if (have < amount + premium) revert SwapShort(have, amount + premium);
        _approve(base, lender, amount + premium);
        return true;
    }

    function _swap(Hop memory h, address tokenIn, uint256 amountIn) private returns (uint256 out) {
        if (amountIn == 0 || h.tokenOut == tokenIn) revert BadRoute();
        uint256 b0 = IERC20(h.tokenOut).balanceOf(address(this));
        uint256 keep = IERC20(tokenIn).balanceOf(address(this)) - amountIn; // 売る前からあった分（ふだんは 0）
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
        } else if (h.kind >= 4 && h.kind <= 7) {
            _approve(tokenIn, h.pool, amountIn);
            // 受け取りの下限は、最後の返済と minProfit で確かめる
            if (h.kind == 4) ICurvePool(h.pool).exchange(int128(0), int128(1), amountIn, 0);
            else if (h.kind == 5) ICurvePool(h.pool).exchange(int128(1), int128(0), amountIn, 0);
            else if (h.kind == 6) ICurveCryptoPool(h.pool).exchange(uint256(0), uint256(1), amountIn, 0);
            else ICurveCryptoPool(h.pool).exchange(uint256(1), uint256(0), amountIn, 0);
            _approve(tokenIn, h.pool, 0);
            if (address(this).balance > 0) IWETH(weth).deposit{value: address(this).balance}();
        } else {
            revert BadRoute();
        }
        out = IERC20(h.tokenOut).balanceOf(address(this)) - b0;
        // 売り場が浅くて一部しか売れなければ、残りを契約に取り残さずに全体を取り消す
        uint256 left = IERC20(tokenIn).balanceOf(address(this));
        if (left > keep) revert Unsold(tokenIn, left - keep);
    }

    /// 集中流動性プールのコールバック：いま呼んでいるプールにだけ、渡すと決めたトークンを、求められた量だけ払う。
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();
        _pay(amount0Delta, amount1Delta);
    }

    /// Algebra 型のプール（Polygon の QuickSwap など）は、同じ swap で呼び戻しの名前だけ違う。
    function algebraSwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();
        _pay(amount0Delta, amount1Delta);
    }

    /// PancakeSwap v3 のプールも、呼び戻しの名前だけ違う。
    function pancakeV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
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
