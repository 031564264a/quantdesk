// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// ether.fi の即時の引き出し（weETH → stETH、手数料 0.1%）と市場の値段の差を、元手なしの 1 取引で取る契約（bots/fb_redeem_etherfi_eth、2026-12-24）。
/// 流れ：Morpho Blue の flashLoan（手数料なし）で WETH を借りる → weETH を買う（Uniswap v3 か Curve）→ EtherFiRedemptionManager.redeemWeEth で stETH に戻す
///   → Curve で ETH に売る → 作り手へ払う分だけ残して WETH に包む → 返す → 残りの WETH が利益。redeemWeEth は誰でも呼べる公開の関数で、率はプロトコルが決める。
/// 利益の一部（bidBps）は、まねた相手と同じく、ブロックの作り手（block.coinbase）に ETH で直接払う。利益からだけ払い、元手は使わない。
///   minProfit は払った「後」に owner に残る WETH の下限。届かなければ全体を取り消すので、作り手にも 1 wei も渡らない。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：窓口の残り不足・換金不足・minProfit 未満は全体を取り消し、失うのはガス代だけ。
/// weETH も stETH も全部手放す（stETH は 1 株も残さない。残れば取り消す）ので、WETH 以外は残らない。
/// 呼べるのは owner だけ。コールバックは、自分が始めた取引の中で、いま呼んでいる相手からだけ受け付ける。まだどこにもデプロイしていない。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IStETH {
    function balanceOf(address) external view returns (uint256);
    function sharesOf(address) external view returns (uint256);
    function getSharesByPooledEth(uint256) external view returns (uint256);
}

interface IMorphoFlash {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}

interface IWETH {
    function deposit() external payable;
}

interface IRedeemer {
    function redeemWeEth(uint256 amount, address receiver, address outputToken) external;
}

interface ICurve {
    function exchange(int128 i, int128 j, uint256 dx, uint256 minDy) external returns (uint256);
}

interface ICLPool {
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1);
}

/// weETH を買う 1 か所。pool が curveBuy なら Curve、それ以外は Uniswap v3 型のプール。
struct Leg {
    address pool;
    uint256 amount;
}

contract EtherFiRedeem {
    address public owner; // slot 0
    address public morpho; // slot 1
    address public weth; // slot 2
    address public weeth; // slot 3
    address public redeemer; // slot 4
    address public steth; // slot 5
    address public curveBuy; // slot 6：0 番が WETH、1 番が weETH
    address public sellA; // slot 7：0 番が ETH、1 番が stETH
    address public sellB; // slot 8：同じ並び
    uint256 private active; // slot 9
    address private curPool; // slot 10

    uint160 private constant MIN_SQRT = 4295128740;
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341;
    uint256 private constant MAX_BID = 9900;

    event Redeemed(uint256 borrowed, uint256 profit, uint256 bidWei);

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadRoute();
    error BadBid();
    error NotAllSold(uint256 left);
    error SwapShort(uint256 got, uint256 need);
    error NotEnoughProfit(uint256 got, uint256 need);
    error TokenCallFailed();

    constructor(
        address owner_,
        address morpho_,
        address weth_,
        address weeth_,
        address redeemer_,
        address steth_,
        address curveBuy_,
        address sellA_,
        address sellB_
    ) {
        owner = owner_;
        morpho = morpho_;
        weth = weth_;
        weeth = weeth_;
        redeemer = redeemer_;
        steth = steth_;
        curveBuy = curveBuy_;
        sellA = sellA_;
        sellB = sellB_;
    }

    /// Curve から ETH を受けるためだけ。受けた分は同じ取引の中で WETH に包むか、作り手へ払う。
    receive() external payable {}

    /// buys の合計の WETH を借りて weETH を買い、stETH に戻し、sellBBps（1 万分率）を sellB、残りを sellA で ETH に売る。
    /// 利益のうち minProfit を越えた分の bidBps（1 万分率）を作り手に払う。owner に残る利益（戻り値、WETH）が minProfit 未満なら取り消し。
    function take(Leg[] calldata buys, uint256 sellBBps, uint256 minProfit, uint256 bidBps) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (buys.length == 0 || buys.length > 3 || sellBBps > 10000) revert BadRoute();
        if (bidBps > MAX_BID) revert BadBid();
        uint256 total;
        for (uint256 i = 0; i < buys.length; i++) {
            if (buys[i].amount == 0 || buys[i].amount > type(uint128).max) revert BadRoute();
            total += buys[i].amount;
        }
        active = 1;
        uint256 before = IERC20(weth).balanceOf(address(this));
        IMorphoFlash(morpho).flashLoan(weth, total, abi.encode(buys, sellBBps, minProfit, bidBps));
        uint256 afterBal = IERC20(weth).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        active = 0;
        if (afterBal > 0) _call(weth, abi.encodeWithSelector(0xa9059cbb, owner, afterBal));
    }

    /// Morpho Blue の flashLoan のコールバック（返済は Morpho が transferFrom で引き取る）。
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external {
        if (msg.sender != morpho || active != 1) revert BadCallback();
        (Leg[] memory buys, uint256 sellBBps, uint256 minProfit, uint256 bidBps) = abi.decode(data, (Leg[], uint256, uint256, uint256));
        uint256 ethBefore = address(this).balance;
        for (uint256 i = 0; i < buys.length; i++) _buy(buys[i].pool, buys[i].amount);
        uint256 got = IERC20(weeth).balanceOf(address(this));
        _approve(weeth, redeemer, got);
        IRedeemer(redeemer).redeemWeEth(got, address(this), steth);
        _sellSteth(sellBBps);
        if (IERC20(weeth).balanceOf(address(this)) != 0) revert NotAllSold(got);

        uint256 eth = address(this).balance - ethBefore;
        if (eth < assets) revert SwapShort(eth, assets);
        uint256 gross = eth - assets;
        if (gross < minProfit) revert NotEnoughProfit(gross, minProfit);
        uint256 bid = (gross - minProfit) * bidBps / 10000;
        IWETH(weth).deposit{value: eth - bid}();
        if (bid != 0) {
            (bool ok,) = block.coinbase.call{value: bid}("");
            if (!ok) revert BadBid();
        }
        _approve(weth, morpho, assets);
        emit Redeemed(assets, gross - bid, bid);
    }

    function _buy(address pool, uint256 amountIn) private {
        if (pool == curveBuy) {
            _approve(weth, pool, amountIn);
            ICurve(pool).exchange(0, 1, amountIn, 0);
            return;
        }
        uint256 left = IERC20(weth).balanceOf(address(this)) - amountIn;
        bool zeroForOne = weth < weeth;
        curPool = pool;
        ICLPool(pool).swap(address(this), zeroForOne, int256(amountIn), zeroForOne ? MIN_SQRT : MAX_SQRT, "");
        curPool = address(0);
        uint256 rest = IERC20(weth).balanceOf(address(this));
        if (rest != left) revert NotAllSold(rest);
    }

    /// 持っている stETH を株の単位で 1 つも残さず売る。stETH は株の端数を切り捨てて送るので、balanceOf の数を送ると 1 株残ることがある。
    /// 全部の株に当たるいちばん大きい数（balanceOf から +2 wei まで）を送る。
    function _sellSteth(uint256 sellBBps) private {
        uint256 part = IStETH(steth).balanceOf(address(this)) * sellBBps / 10000;
        if (part != 0 && sellBBps != 10000) _sell(sellB, part);
        uint256 shares = IStETH(steth).sharesOf(address(this));
        uint256 x = IStETH(steth).balanceOf(address(this)) + 2;
        while (IStETH(steth).getSharesByPooledEth(x) > shares) x--;
        _sell(sellBBps == 10000 ? sellB : sellA, x);
        shares = IStETH(steth).sharesOf(address(this));
        if (shares != 0) revert NotAllSold(shares);
    }

    function _sell(address pool, uint256 amount) private {
        _approve(steth, pool, amount);
        ICurve(pool).exchange(1, 0, amount, 0);
    }

    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || active != 1) revert BadCallback();
        int256 owed = amount0Delta > 0 ? amount0Delta : amount1Delta;
        if (owed <= 0) revert BadCallback();
        _call(weth, abi.encodeWithSelector(0xa9059cbb, msg.sender, uint256(owed)));
    }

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
