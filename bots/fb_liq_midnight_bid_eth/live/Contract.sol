// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Ethereum の Morpho Midnight（期限つきの貸し借り）で、期限を過ぎた借り手を何人もまとめて清算する契約（bots/fb_liq_midnight_bid_eth、2026-12-23）。
/// fb_liq_midnight_eth の契約に「利益の一部をブロックの作り手へ直接払う」段を足したもの（探す試算と calldata は同じ）。
/// 流れ：Morpho Blue の flashLoan（手数料なし）で借りる → 借り手ごとに liquidate → 受け取った担保をプール直で売る → 返す → 残りが利益
/// → 利益の 70% を WETH に替え、ほどいて block.coinbase に払う → 残りは全部 owner へ。
/// 払うのは、minProfit を通った後の利益の中からだけ。取り消しなら 1 wei も払わない。owner に残る額がガス代の 1.5 倍を下回りそうなら、払いを減らす（0 まで）。
/// 借り手の 1 人が先に取られていても、その人だけ飛ばして続ける。大きい人は、借りた分だけ一部を返す（売り場より大きい人のため）。
/// 担保が借りた通貨そのもの（USDC）のときは、売らずにそのまま返す（route は空）。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：換金不足・minProfit 未満は全体を取り消し、失うのはガス代だけ。
/// 呼べるのは owner だけ。コールバックは、自分が始めた清算の中で、いま呼んでいる相手からだけ受け付ける。まだどこにもデプロイしていない。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IWETH {
    function withdraw(uint256) external;
}

interface IMorphoFlash {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}

struct Collateral {
    address token;
    uint256 lltv;
    uint256 cursor;
    address oracle;
}

/// toMarket(bytes32) が返す形（実際の答えと、清算の取引の中身から読んだ。名前は推定）。
struct Market {
    uint256 chainId;
    address midnight;
    address loanToken;
    Collateral[] collaterals;
    uint256 maturity;
    uint256 threshold;
    address gate0;
    address gate1;
}

interface IMidnight {
    function collateral(bytes32 id, address user, uint256 index) external view returns (uint256);
    function toMarket(bytes32 id) external view returns (Market memory);
    function debt(bytes32 id, address user) external view returns (uint256);
}

/// ルートの 1 段。どれも集中流動性（uniswapV3SwapCallback を呼ぶプール）。
struct Hop {
    address pool;
    address tokenOut;
}

interface ICLPool {
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1);
    function token0() external view returns (address);
    function token1() external view returns (address);
}

contract MidnightBidLiquidator {
    address public owner; // slot 0
    address public morpho; // slot 1
    address public midnight; // slot 2
    address public weth; // slot 3
    address public bidPool; // slot 4（作り手に払う WETH を買う、USDC/WETH のプール）
    uint256 private active; // slot 5
    address private curPool; // slot 6
    address private curTokenIn; // slot 7

    uint256 private constant BID_BPS = 7000; // 利益のうち WETH に替えて払いに回す割合
    uint256 private constant GAS_ALLOW = 900_000; // owner に残す額を決めるためのガスの見込み

    uint160 private constant MIN_SQRT = 4295128740;
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341;
    bytes4 private constant LIQUIDATE = 0x9e580092;

    event Liquidated(bytes32 indexed id, uint256 users, uint256 profit, uint256 paid);

    error NotOwner();
    error BadCallback();
    error Busy();
    error NotEnoughProfit(uint256 got, uint256 need);
    error SwapShort(uint256 got, uint256 need);
    error NothingLiquidated();
    error BadRoute();
    error TokenCallFailed();
    error PayFailed();

    constructor(address owner_, address morpho_, address midnight_, address weth_, address bidPool_) {
        owner = owner_;
        morpho = morpho_;
        midnight = midnight_;
        weth = weth_;
        bidPool = bidPool_;
    }

    /// WETH をほどいたときの ETH を受けるためだけ。
    receive() external payable {}

    /// users の借金を順に返して清算する。borrow は借りる額（最後の人は、残った分だけ返す）。利益（借りた通貨の増分。作り手に払う前）が minProfit 未満なら取り消し。
    /// 返り値も、払う前の利益。
    function liquidate(bytes32 id, uint256 index, address[] calldata users, uint256 borrow, Hop[] calldata route, uint256 minProfit)
        external
        returns (uint256 profit)
    {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        address loan = IMidnight(midnight).toMarket(id).loanToken;
        if (route.length > 3 || (route.length != 0 && route[route.length - 1].tokenOut != loan)) revert BadRoute();
        active = 1;
        uint256 before = IERC20(loan).balanceOf(address(this));
        IMorphoFlash(morpho).flashLoan(loan, borrow, abi.encode(id, index, users, route));
        uint256 afterBal = IERC20(loan).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        uint256 paid = _bid(loan, profit);
        active = 0;
        _sweep(loan);
        _sweep(weth);
        emit Liquidated(id, users.length, profit, paid);
    }

    /// 利益の 70% を WETH に替え、owner にガス代の 1.5 倍が残る分を引いて、残りを作り手に払う。払った ETH の量を返す。
    /// プールの相手が loan でない市場（USDC 以外を借りる市場）では何もしない。
    function _bid(address loan, uint256 profit) private returns (uint256 pay) {
        address w = weth;
        address p = bidPool;
        (address a, address b) = (ICLPool(p).token0(), ICLPool(p).token1());
        if (loan == w || !((a == loan && b == w) || (a == w && b == loan))) return 0;
        uint256 part = profit * BID_BPS / 10_000;
        if (part == 0) return 0;
        uint256 got = _swap(Hop(p, w), loan, part);
        uint256 need = tx.gasprice * GAS_ALLOW * 3 / 2;
        uint256 keepWei = got * (10_000 - BID_BPS) / BID_BPS; // 手元に残した 30% の借りた通貨の値打ち（約 got × 3/7）
        uint256 short = need > keepWei ? need - keepWei : 0;
        pay = got > short ? got - short : 0;
        if (pay == 0) return 0;
        IWETH(w).withdraw(pay);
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
        (bytes32 id, uint256 index, address[] memory users, Hop[] memory route) =
            abi.decode(data, (bytes32, uint256, address[], Hop[]));
        Market memory m = IMidnight(midnight).toMarket(id);
        _approve(m.loanToken, midnight, assets);
        uint256 done;
        for (uint256 i = 0; i < users.length; i++) {
            if (_one(m, id, index, users[i])) done++;
        }
        if (done == 0) revert NothingLiquidated();
        address tokenIn = m.collaterals[index].token;
        if (route.length == 0 && tokenIn != m.loanToken) revert BadRoute();
        uint256 amount = IERC20(tokenIn).balanceOf(address(this));
        for (uint256 i = 0; i < route.length; i++) {
            amount = _swap(route[i], tokenIn, amount);
            tokenIn = route[i].tokenOut;
        }
        uint256 have = IERC20(m.loanToken).balanceOf(address(this));
        if (have < assets) revert SwapShort(have, assets);
        _approve(m.loanToken, midnight, 0);
        _approve(m.loanToken, morpho, assets);
    }

    /// 1 人分。もう借金が無い・手元が無い・Midnight が断ったときは false（全体は止めない）。
    function _one(Market memory m, bytes32 id, uint256 index, address user) private returns (bool ok) {
        uint256 owed = IMidnight(midnight).debt(id, user);
        uint256 have = IERC20(m.loanToken).balanceOf(address(this));
        if (owed == 0 || have == 0) return false;
        ok = _liq(m, index, 0, owed < have ? owed : have, user);
        if (ok) return true;
        // 担保がその返済に足りない人：担保を全部受け取る形でもう一度（返す量は Midnight が決める）
        uint256 all = IMidnight(midnight).collateral(id, user, index);
        if (all != 0) ok = _liq(m, index, all, 0, user);
    }

    /// liquidate(市場, 担保の番号, 受け取る量, 返す量（どちらか 1 つだけ 0 でない）, 借り手, 期限後 = true, 受取人, 呼び返し先 = 無し, "")
    function _liq(Market memory m, uint256 index, uint256 seized, uint256 repaid, address user) private returns (bool ok) {
        (ok,) = midnight.call(
            abi.encodeWithSelector(LIQUIDATE, m, index, seized, repaid, user, true, address(this), address(0), bytes(""))
        );
    }

    function _swap(Hop memory h, address tokenIn, uint256 amountIn) private returns (uint256) {
        if (amountIn == 0 || h.tokenOut == tokenIn) revert BadRoute();
        uint256 b0 = IERC20(h.tokenOut).balanceOf(address(this));
        uint256 in0 = IERC20(tokenIn).balanceOf(address(this));
        bool zeroForOne = tokenIn < h.tokenOut;
        curPool = h.pool;
        curTokenIn = tokenIn;
        ICLPool(h.pool).swap(address(this), zeroForOne, int256(amountIn), zeroForOne ? MIN_SQRT : MAX_SQRT, "");
        curPool = address(0);
        curTokenIn = address(0);
        // 売り残しがあれば取り消し（換金できないものを手元に残さない）
        uint256 spent = in0 - IERC20(tokenIn).balanceOf(address(this));
        if (spent != amountIn) revert SwapShort(spent, amountIn);
        return IERC20(h.tokenOut).balanceOf(address(this)) - b0;
    }

    /// 集中流動性のコールバック：いま呼んでいるプールにだけ、渡すと決めたトークンを、求められた量だけ払う。
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();
        _transfer(curTokenIn, msg.sender, amount0Delta > 0 ? uint256(amount0Delta) : uint256(amount1Delta));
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
