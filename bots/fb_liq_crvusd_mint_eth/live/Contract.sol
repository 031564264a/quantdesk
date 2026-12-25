// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// crvUSD の発行市場（Curve の Controller・LLAMMA、Ethereum）の清算を、元手なしで取る契約（bots/fb_liq_crvusd_mint_eth、2026-12-25）。
/// まねた相手：0x5aca530c… → 0x54579aec…（0x279ad3c7…cd6a）、0xf2f039a3… → 0x92f10e5c…（0x9c80178c…bb27）。どちらも利益のほぼ全部をブロックの作り手に払っている。
/// 流れ：Morpho Blue の flashLoan（手数料なし）で USDC を借りる → Curve の crvUSD/USDC で crvUSD に替える → Controller.liquidate(user, 0)
///   → 受け取った担保を USDC に売る（預かり証〔sfrxETH〕は先に redeem → Curve で WETH に。あとは Uniswap v3 型のプール直）
///   → 残った crvUSD を全部 USDC に戻す → 返す → USDC の増分が利益。liquidate は誰でも呼べる公開の関数で、値段はプロトコルが決める。
/// 利益のうち minProfit を越えた分の bidBps（1 万分率）を、WETH に替えてほどき、block.coinbase に ETH で払う（12-24 オーナー決定の形）。
///   払うのは minProfit を通った後の利益からだけ。取り消しなら 1 wei も払わない。残りの USDC は全部 owner へ。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：まだ割れていない・換金不足・売り残し・minProfit 未満は全体を取り消し、失うのはガス代だけ。
/// 担保・預かり証の中身・crvUSD は全部売る（残れば取り消す）ので、USDC 以外は契約に残らない。
/// 呼べるのは owner だけ。コールバックは、自分が始めた取引の中で、いま呼んでいる相手からだけ受け付ける。まだどこにもデプロイしていない。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IMorphoFlash {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}

interface IWETH {
    function withdraw(uint256) external;
    function deposit() external payable;
}

interface IController {
    function collateral_token() external view returns (address);
    function liquidate(address user, uint256 min_x) external;
}

/// Curve の 2 枚のプール（crvUSD/USDC・WETH/frxETH）。戻り値は読まない（残高の差で数える）。
interface ICurve {
    function exchange(int128 i, int128 j, uint256 dx, uint256 min_dy) external;
}

interface IERC4626 {
    function asset() external view returns (address);
    function redeem(uint256 shares, address receiver, address owner_) external returns (uint256);
}

/// 預かり証の担保をほどく段。curve が 0 なら使わない。redeem で中身にし、curve の i → j で tokenOut に替える。
struct Unwrap {
    address curve;
    int128 i;
    int128 j;
    address tokenOut;
}

/// 売りの 1 段。どれも Uniswap v3 型（uniswapV3SwapCallback を呼ぶプール）。
struct Hop {
    address pool;
    address tokenOut;
}

interface ICLPool {
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1);
}

contract CrvusdLiquidator {
    address public owner; // slot 0
    address public morpho; // slot 1
    address public usdc; // slot 2
    address public crvusd; // slot 3
    address public weth; // slot 4
    address public peg; // slot 5：Curve crvUSD/USDC（coins(0)＝USDC・coins(1)＝crvUSD）
    address public bidPool; // slot 6：USDC → WETH（作り手への払いの分だけを替える、Uniswap v3 型のプール）
    uint256 private active; // slot 7
    address private curPool; // slot 8
    address private curTokenIn; // slot 9

    uint160 private constant MIN_SQRT = 4295128740;
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341;
    uint256 private constant MAX_BID = 9999; // 勝者は利益の 約 99.9% 以上を払っている。下限（minProfit）は必ず owner に残る

    event Liquidated(address indexed controller, address indexed user, uint256 profit, uint256 bidWei);

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadRoute();
    error NotAllSold(address token, uint256 left);
    error SwapShort(uint256 got, uint256 need);
    error NotEnoughProfit(uint256 got, uint256 need);
    error TokenCallFailed();
    error BadBid();

    constructor(address owner_, address morpho_, address usdc_, address crvusd_, address weth_, address peg_, address bidPool_) {
        owner = owner_;
        morpho = morpho_;
        usdc = usdc_;
        crvusd = crvusd_;
        weth = weth_;
        peg = peg_;
        bidPool = bidPool_;
    }

    /// WETH をほどいた ETH（作り手への払い）と、ETH の市場の Controller が担保を ETH で渡す時のためだけ。後者は同じ取引の中で WETH に包み直す。
    receive() external payable {}

    /// controller の user を清算する。flash は借りる USDC（crvUSD に替えて、払う額に足りる量）。un・route は担保を USDC に売る道。
    /// 利益のうち minProfit を越えた分の bidBps を作り手に払う。owner に残る利益（戻り値、USDC）が minProfit 未満なら取り消し。
    function liquidate(address controller, address user, uint256 flash, Unwrap calldata un, Hop[] calldata route, uint256 minProfit, uint256 bidBps)
        external
        returns (uint256 profit)
    {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (route.length > 3) revert BadRoute();
        if (bidBps > MAX_BID) revert BadBid();
        active = 1;
        uint256 before = IERC20(usdc).balanceOf(address(this));
        IMorphoFlash(morpho).flashLoan(usdc, flash, abi.encode(controller, user, un, route));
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
        emit Liquidated(controller, user, profit, bidWei);
    }

    /// Morpho Blue の flashLoan のコールバック（返済は Morpho が transferFrom で引き取る）。
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external {
        if (msg.sender != morpho || active != 1) revert BadCallback();
        (address controller, address user, Unwrap memory un, Hop[] memory route) = abi.decode(data, (address, address, Unwrap, Hop[]));
        address coll = IController(controller).collateral_token();
        if (coll == usdc || coll == crvusd) revert BadRoute();
        uint256 amount = _take(controller, user, coll, assets);
        if (amount != 0) {
            address tokenIn = coll;
            if (un.curve != address(0)) {
                (amount, tokenIn) = _unwrap(un, coll, amount);
            }
            for (uint256 i = 0; i < route.length; i++) {
                amount = _swap(route[i], tokenIn, amount);
                tokenIn = route[i].tokenOut;
            }
            if (tokenIn != usdc) revert BadRoute();
        }
        // 残った crvUSD を全部 USDC に戻す
        uint256 rest = IERC20(crvusd).balanceOf(address(this));
        if (rest != 0) {
            _approve(crvusd, peg, rest);
            ICurve(peg).exchange(1, 0, rest, 0);
            rest = IERC20(crvusd).balanceOf(address(this));
            if (rest != 0) revert NotAllSold(crvusd, rest);
        }
        uint256 have = IERC20(usdc).balanceOf(address(this));
        if (have < assets) revert SwapShort(have, assets);
        _approve(usdc, morpho, assets);
    }

    /// USDC を crvUSD に替えて清算する。→ 受け取った担保の量
    function _take(address controller, address user, address coll, uint256 assets) private returns (uint256 amount) {
        uint256 had = IERC20(coll).balanceOf(address(this));
        uint256 eth0 = address(this).balance;
        _approve(usdc, peg, assets);
        ICurve(peg).exchange(0, 1, assets, 0);
        // 足りない crvUSD は Controller がここから引き取り、担保と余りの crvUSD を渡す
        _approve(crvusd, controller, IERC20(crvusd).balanceOf(address(this)));
        IController(controller).liquidate(user, 0);
        _approve(crvusd, controller, 0);
        // ETH の市場は担保を ETH で渡す。WETH に包み直す
        if (address(this).balance > eth0) {
            if (coll != weth) revert BadRoute();
            IWETH(weth).deposit{value: address(this).balance - eth0}();
        }
        amount = IERC20(coll).balanceOf(address(this)) - had;
    }

    /// 預かり証（ERC4626）をほどいて中身にし、Curve で tokenOut に替える。預かり証も中身も残さない。
    function _unwrap(Unwrap memory un, address coll, uint256 shares) private returns (uint256 got, address tokenOut) {
        address inner = IERC4626(coll).asset();
        tokenOut = un.tokenOut;
        if (inner == tokenOut || coll == tokenOut) revert BadRoute();
        uint256 collLeft = IERC20(coll).balanceOf(address(this)) - shares;
        uint256 inner0 = IERC20(inner).balanceOf(address(this));
        uint256 out0 = IERC20(tokenOut).balanceOf(address(this));
        IERC4626(coll).redeem(shares, address(this), address(this));
        uint256 x = IERC20(inner).balanceOf(address(this)) - inner0;
        _approve(inner, un.curve, x);
        ICurve(un.curve).exchange(un.i, un.j, x, 0);
        _approve(inner, un.curve, 0);
        uint256 left = IERC20(coll).balanceOf(address(this));
        if (left != collLeft) revert NotAllSold(coll, left);
        left = IERC20(inner).balanceOf(address(this));
        if (left != inner0) revert NotAllSold(inner, left);
        got = IERC20(tokenOut).balanceOf(address(this)) - out0;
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
        if (rest != left) revert NotAllSold(tokenIn, rest);
        got = IERC20(h.tokenOut).balanceOf(address(this)) - before;
    }

    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || active != 1) revert BadCallback();
        int256 owed = amount0Delta > 0 ? amount0Delta : amount1Delta;
        if (owed <= 0) revert BadCallback();
        _call(curTokenIn, abi.encodeWithSelector(0xa9059cbb, msg.sender, uint256(owed)));
    }

    /// 契約に残ったトークンを owner に戻す（owner だけ）。
    function rescue(address token) external {
        if (msg.sender != owner) revert NotOwner();
        _call(token, abi.encodeWithSelector(0xa9059cbb, owner, IERC20(token).balanceOf(address(this))));
    }

    function _approve(address token, address spender, uint256 amount) private {
        _call(token, abi.encodeWithSelector(0x095ea7b3, spender, amount));
    }

    function _call(address token, bytes memory data) private {
        (bool ok, bytes memory ret) = token.call(data);
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }
}
