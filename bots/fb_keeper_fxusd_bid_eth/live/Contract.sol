// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// f(x) Protocol（fxUSD、Ethereum）の組み替え（rebalance）を、元手なしで取る契約（bots/fb_keeper_fxusd_bid_eth、2026-12-23）。
/// 流れ：Morpho Blue の flashLoan（手数料なし）で USDC を借りる → FxUSDBasePool.rebalance で払い、担保（wstETH・WBTC）を 2.5% 引きで受け取る
///   → プール直で USDC に売る → 返す → 残りが利益。rebalance は誰でも呼べる公開の関数で、値段はプロトコルが決める。
/// 利益の一部（bidBps）は、まねた相手と同じく、ブロックの作り手（block.coinbase）に ETH で直接払う。利益からだけ払い、元手は使わない。
///   minProfit は払った「後」に owner に残る額の下限。届かなければ全体を取り消すので、作り手にも 1 wei も渡らない。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：組み替えがまだ開いていない・換金不足・minProfit 未満は全体を取り消し、失うのはガス代だけ。
/// 担保は全部売る（売り残しがあれば取り消す）ので、USDC 以外は残らない。
/// 呼べるのは owner だけ。コールバックは、自分が始めた取引の中で、いま呼んでいる相手からだけ受け付ける。まだどこにもデプロイしていない。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IMorphoFlash {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}

interface IWETH {
    function withdraw(uint256) external;
}

interface IFxBase {
    function rebalance(address pool, address tokenIn, uint256 maxAmount, uint256 minOut) external;
}

/// ルートの 1 段。どれも Uniswap v3 型（uniswapV3SwapCallback を呼ぶプール）。
struct Hop {
    address pool;
    address tokenOut;
}

interface ICLPool {
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1);
}

contract FxRebalancer {
    address public owner; // slot 0
    address public morpho; // slot 1
    address public base; // slot 2
    address public usdc; // slot 3
    address public weth; // slot 4
    address public bidPool; // slot 5：USDC → WETH（作り手への払いの分だけを替える、Uniswap v3 型のプール）
    uint256 private active; // slot 6
    address private curPool; // slot 7
    address private curTokenIn; // slot 8

    uint160 private constant MIN_SQRT = 4295128740;
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341;

    uint256 private constant MAX_BID = 9900;

    event Rebalanced(address indexed pool, uint256 profit, uint256 bidWei);

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadRoute();
    error NothingReceived();
    error NotAllSold(uint256 left);
    error SwapShort(uint256 got, uint256 need);
    error NotEnoughProfit(uint256 got, uint256 need);
    error TokenCallFailed();
    error BadBid();

    constructor(address owner_, address morpho_, address base_, address usdc_, address weth_, address bidPool_) {
        owner = owner_;
        morpho = morpho_;
        base = base_;
        usdc = usdc_;
        weth = weth_;
        bidPool = bidPool_;
    }

    /// WETH をほどいた ETH を受けるためだけ。受けた分は同じ取引の中で全部 作り手へ出る。
    receive() external payable {}

    /// pool の組み替えに最大 amount の USDC を払う。coll は受け取る担保、route はそれを USDC に売る道。
    /// 利益のうち minProfit を越えた分の bidBps（1 万分率）を作り手に払う。owner に残る利益（戻り値、USDC）が minProfit 未満なら取り消し。
    function rebalance(address pool, address coll, uint256 amount, Hop[] calldata route, uint256 minProfit, uint256 bidBps)
        external
        returns (uint256 profit)
    {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (route.length == 0 || route.length > 3 || route[route.length - 1].tokenOut != usdc || coll == usdc) revert BadRoute();
        if (bidBps > MAX_BID) revert BadBid();
        active = 1;
        uint256 before = IERC20(usdc).balanceOf(address(this));
        IMorphoFlash(morpho).flashLoan(usdc, amount, abi.encode(pool, coll, route));
        uint256 afterBal = IERC20(usdc).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        uint256 bid = (profit - minProfit) * bidBps / 10000;
        uint256 bidWei;
        if (bid != 0) {
            bidWei = _swap(Hop(bidPool, weth), usdc, bid);
            IWETH(weth).withdraw(bidWei);
            (bool ok,) = block.coinbase.call{value: bidWei}("");
            if (!ok) revert BadBid();
            profit -= bid;
            afterBal -= bid;
        }
        active = 0;
        if (afterBal > 0) _call(usdc, abi.encodeWithSelector(0xa9059cbb, owner, afterBal));
        emit Rebalanced(pool, profit, bidWei);
    }

    /// Morpho Blue の flashLoan のコールバック（返済は Morpho が transferFrom で引き取る）。
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external {
        if (msg.sender != morpho || active != 1) revert BadCallback();
        (address pool, address coll, Hop[] memory route) = abi.decode(data, (address, address, Hop[]));
        uint256 had = IERC20(coll).balanceOf(address(this));
        _approve(base, assets);
        IFxBase(base).rebalance(pool, usdc, assets, 0);
        _approve(base, 0);
        uint256 amount = IERC20(coll).balanceOf(address(this)) - had;
        if (amount == 0) revert NothingReceived();
        address tokenIn = coll;
        for (uint256 i = 0; i < route.length; i++) {
            amount = _swap(route[i], tokenIn, amount);
            tokenIn = route[i].tokenOut;
        }
        uint256 have = IERC20(usdc).balanceOf(address(this));
        if (have < assets) revert SwapShort(have, assets);
        _approve(morpho, assets);
    }

    function _swap(Hop memory h, address tokenIn, uint256 amountIn) private returns (uint256 got) {
        if (amountIn == 0 || h.tokenOut == tokenIn) revert BadRoute();
        uint256 left = IERC20(tokenIn).balanceOf(address(this)) - amountIn;
        uint256 before = IERC20(h.tokenOut).balanceOf(address(this));
        bool zeroForOne = tokenIn < h.tokenOut;
        curPool = h.pool;
        curTokenIn = tokenIn;
        ICLPool(h.pool).swap(address(this), zeroForOne, int256(amountIn), zeroForOne ? MIN_SQRT : MAX_SQRT, "");
        curPool = address(0);
        curTokenIn = address(0);
        uint256 rest = IERC20(tokenIn).balanceOf(address(this));
        if (rest != left) revert NotAllSold(rest);
        got = IERC20(h.tokenOut).balanceOf(address(this)) - before;
    }

    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || active != 1) revert BadCallback();
        int256 owed = amount0Delta > 0 ? amount0Delta : amount1Delta;
        if (owed <= 0) revert BadCallback();
        _call(curTokenIn, abi.encodeWithSelector(0xa9059cbb, msg.sender, uint256(owed)));
    }

    function rescue(address token) external {
        if (msg.sender != owner) revert NotOwner();
        _call(token, abi.encodeWithSelector(0xa9059cbb, owner, IERC20(token).balanceOf(address(this))));
    }

    function _approve(address spender, uint256 amount) private {
        _call(usdc, abi.encodeWithSelector(0x095ea7b3, spender, amount));
    }

    function _call(address token, bytes memory data) private {
        (bool ok, bytes memory ret) = token.call(data);
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }
}
