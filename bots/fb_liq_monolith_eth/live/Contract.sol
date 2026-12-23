// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Ethereum の Monolith（だれでも作れる「担保 1 つ・自前のステーブル 1 つ」の貸し借り）の清算を 1 取引で行う契約（bots/fb_liq_monolith_eth、2026-12-23）。
/// まねた相手：契約 0x71b137a93a325a93552eb0e9ba9091df1ff9a8e4 の取引 0x300cde0d1045ccf0dc1cfe6aa3f8147e6af2c798b71007f693cbedd1156c6a8c（同じ道）。
/// 流れ：Morpho Blue の flashLoan（手数料なし）で USDC → Sky の 1:1 の窓口で USDS → Lender の buy で自前のステーブル → liquidate（何人でも）
/// → 担保をプール直で WETH に → 要る分だけ WETH を USDC に → 返す → 残った WETH が利益 → 一部をブロックの作り手へ → 残りは全部 owner へ。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：清算の 1 件でも断られる・売り残し・換金不足・自前のステーブルや USDS の残り・minProfit 未満は、
/// どれも全体を取り消し、失うのはガス代だけ。作り手に払うのは minProfit を通った後の利益の中からだけで、owner にガス代の 1.5 倍が残るように減らす。
/// 呼べるのは owner だけ。コールバックは、自分が始めた清算の中で、いま呼んでいる相手からだけ受け付ける。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IWETH {
    function withdraw(uint256) external;
}

interface IMorphoFlash {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}

interface IPsm {
    /// USDC を渡して USDS を受け取る（usr に届く。1:1、手数料 tin は 12-23 に 0）
    function sellGem(address usr, uint256 gemAmt) external returns (uint256);
}

interface ILender {
    function coin() external view returns (address);
    function collateral() external view returns (address);
    function psmAsset() external view returns (address);
    function buy(uint256 assetIn, uint256 minCoinOut) external returns (uint256);
    function liquidate(address borrower, uint256 repayAmount, uint256 minCollateralOut) external returns (uint256);
}

/// ルートの 1 段。どれも Uniswap v3 と同じ形のプール（uniswapV3SwapCallback を呼ぶ）。
struct Hop {
    address pool;
    address tokenOut;
}

interface ICLPool {
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1);
}

contract MonolithLiquidator {
    address public owner; // slot 0
    address public morpho; // slot 1
    address public psm; // slot 2（USDC → USDS）
    address public usdc; // slot 3
    address public usds; // slot 4
    address public weth; // slot 5
    address public usdcPool; // slot 6（返す USDC を WETH で買う、USDC/WETH のプール）
    uint256 private active; // slot 7
    address private curPool; // slot 8
    address private curTokenIn; // slot 9

    uint256 private constant MAX_BID_BPS = 9000;
    uint256 private constant GAS_ALLOW = 1_150_000; // owner に残す額を決めるためのガスの見込み（1 件目。12-23 の eth_estimateGas は 1 件で 1,085,393）
    uint256 private constant GAS_MORE = 150_000; // 2 件目からの 1 件ごと
    uint160 private constant MIN_SQRT = 4295128740;
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341;

    event Liquidated(address indexed lender, uint256 users, uint256 profit, uint256 paid);

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadInput();
    error BadRoute();
    error Leftover(address token, uint256 amount);
    error SwapShort(uint256 got, uint256 need);
    error NotEnoughProfit(uint256 got, uint256 need);
    error TokenCallFailed();
    error PayFailed();

    constructor(address owner_, address morpho_, address psm_, address usdc_, address usds_, address weth_, address usdcPool_) {
        owner = owner_;
        morpho = morpho_;
        psm = psm_;
        usdc = usdc_;
        usds = usds_;
        weth = weth_;
        usdcPool = usdcPool_;
    }

    /// WETH をほどいたときの ETH を受けるためだけ。
    receive() external payable {}

    /// users[i] の借金を repays[i]（自前のステーブルの量）まで返して清算する。同じ人を 2 回並べてもよい。
    /// borrow は借りる USDC。最後の 1 件は、手元に残ったステーブルが少なければその分だけ返す（端数を残さないため）。
    /// route は担保 → WETH（担保が WETH なら空）。利益（WETH の増分。作り手に払う前）が minProfit 未満なら取り消し。返り値も払う前の利益。
    function liquidate(
        address lender,
        address[] calldata users,
        uint256[] calldata repays,
        uint256 borrow,
        Hop[] calldata route,
        uint256 minProfit,
        uint256 bidBps
    ) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (users.length == 0 || users.length != repays.length || borrow == 0 || bidBps > MAX_BID_BPS) revert BadInput();
        if (route.length > 3 || (route.length != 0 && route[route.length - 1].tokenOut != weth)) revert BadRoute();
        active = 1;
        profit = IERC20(weth).balanceOf(address(this)); // ここでは「前の残高」。次の 2 行で増分にする
        IMorphoFlash(morpho).flashLoan(usdc, borrow, abi.encode(lender, users, repays, route));
        profit = _gain(profit);
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        uint256 paid = _bid(profit, bidBps, GAS_ALLOW + GAS_MORE * (users.length - 1));
        active = 0;
        _sweep(usdc);
        _sweep(weth);
        emit Liquidated(lender, users.length, profit, paid);
    }

    function _gain(uint256 before) private view returns (uint256) {
        uint256 n = IERC20(weth).balanceOf(address(this));
        return n > before ? n - before : 0;
    }

    /// 利益の bidBps を作り手に払う。owner にガス代の 1.5 倍が残らないなら減らす（0 まで）。
    function _bid(uint256 profit, uint256 bidBps, uint256 gasAllow) private returns (uint256 pay) {
        pay = profit * bidBps / 10_000;
        uint256 need = tx.gasprice * gasAllow * 3 / 2;
        uint256 room = profit > need ? profit - need : 0;
        if (pay > room) pay = room;
        if (pay == 0) return 0;
        IWETH(weth).withdraw(pay);
        (bool ok,) = block.coinbase.call{value: pay}("");
        if (!ok) revert PayFailed();
    }

    /// 契約に残っている分を全部 owner へ。
    function _sweep(address token) private {
        uint256 n = IERC20(token).balanceOf(address(this));
        if (n != 0) _transfer(token, owner, n);
    }

    /// Morpho Blue の flashLoan のコールバック（返済は Morpho が transferFrom で引き取る）。
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external {
        if (msg.sender != morpho || active != 1) revert BadCallback();
        (address lender, address[] memory users, uint256[] memory repays, Hop[] memory route) =
            abi.decode(data, (address, address[], uint256[], Hop[]));
        _liquidateAll(lender, _buyCoin(lender, assets), users, repays);
        _sellCollateral(lender, route);
        uint256 got = IERC20(usdc).balanceOf(address(this));
        if (got < assets) _pool(usdcPool, weth, weth < usdc, -int256(assets - got));
        got = IERC20(usdc).balanceOf(address(this));
        if (got < assets) revert SwapShort(got, assets);
        _approve(usdc, morpho, assets);
    }

    function _liquidateAll(address lender, address coin, address[] memory users, uint256[] memory repays) private {
        _approve(coin, lender, IERC20(coin).balanceOf(address(this)));
        for (uint256 i = 0; i < users.length; i++) {
            uint256 have = IERC20(coin).balanceOf(address(this));
            if (have == 0) revert BadInput();
            ILender(lender).liquidate(users[i], repays[i] < have ? repays[i] : have, 0);
        }
        // 換金できないものを手元に残さない（残るなら全体を取り消す）
        uint256 left = IERC20(coin).balanceOf(address(this));
        if (left != 0) revert Leftover(coin, left);
    }

    function _sellCollateral(address lender, Hop[] memory route) private {
        address tokenIn = ILender(lender).collateral();
        if (route.length == 0 && tokenIn != weth) revert BadRoute();
        uint256 amount = IERC20(tokenIn).balanceOf(address(this));
        for (uint256 i = 0; i < route.length; i++) {
            amount = _swap(route[i], tokenIn, amount);
            tokenIn = route[i].tokenOut;
        }
    }

    /// USDC → （USDS）→ Lender の自前のステーブル。
    function _buyCoin(address lender, uint256 assets) private returns (address coin) {
        address asset = ILender(lender).psmAsset();
        uint256 amount = assets;
        if (asset == usds) {
            _approve(usdc, psm, assets);
            IPsm(psm).sellGem(address(this), assets);
            amount = IERC20(usds).balanceOf(address(this));
        } else if (asset != usdc) {
            revert BadInput();
        }
        _approve(asset, lender, amount);
        ILender(lender).buy(amount, 0);
        if (asset == usds) {
            uint256 left = IERC20(asset).balanceOf(address(this));
            if (left != 0) revert Leftover(asset, left);
        }
        coin = ILender(lender).coin();
    }

    function _swap(Hop memory h, address tokenIn, uint256 amountIn) private returns (uint256) {
        if (amountIn == 0 || h.tokenOut == tokenIn) revert BadRoute();
        uint256 b0 = IERC20(h.tokenOut).balanceOf(address(this));
        uint256 in0 = IERC20(tokenIn).balanceOf(address(this));
        _pool(h.pool, tokenIn, tokenIn < h.tokenOut, int256(amountIn));
        // 売り残しがあれば取り消し
        uint256 spent = in0 - IERC20(tokenIn).balanceOf(address(this));
        if (spent != amountIn) revert SwapShort(spent, amountIn);
        return IERC20(h.tokenOut).balanceOf(address(this)) - b0;
    }

    /// amount が正なら「渡す量」、負なら「受け取る量」。
    function _pool(address pool, address tokenIn, bool zeroForOne, int256 amount) private {
        curPool = pool;
        curTokenIn = tokenIn;
        ICLPool(pool).swap(address(this), zeroForOne, amount, zeroForOne ? MIN_SQRT : MAX_SQRT, "");
        curPool = address(0);
        curTokenIn = address(0);
    }

    /// プールのコールバック：いま呼んでいるプールにだけ、渡すと決めたトークンを、求められた量だけ払う。
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();
        uint256 pay = amount0Delta > 0 ? uint256(amount0Delta) : uint256(amount1Delta);
        uint256 have = IERC20(curTokenIn).balanceOf(address(this));
        if (have < pay) revert SwapShort(have, pay);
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
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(0x095ea7b3, spender, amount));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }
}
