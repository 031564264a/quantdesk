// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Rocket Pool の「だれでも分配できる窓」で、rETH を市場で割安に買い、定価で ETH に戻す契約（bots/fb_redeem_reth_eth、2026-12-25）。
/// 流れ：Morpho Blue の flashLoan（手数料なし）で WETH を借りる → minipool の distributeBalance(false)（公開の関数。預け主の分の ETH が rETH の契約に入る）
///   → rETH の契約が今払える分だけ、Uniswap v3 のプールで rETH を買う（1 枚の値段の上限つき）→ rETH.burn で定価の ETH に戻す → WETH に包む → 返す → 残りが利益。
/// 利益のうち minProfit を越えた分の bidBps（1 万分率）は、ブロックの作り手（block.coinbase）に ETH で払う。利益からだけ払い、元手は使わない。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：分配できない・売り場が高い・minProfit 未満は、全体を取り消す。失うのはガス代だけ。
/// rETH は 1 wei も残さない（残れば取り消す）ので、WETH 以外は残らない。呼べるのは owner だけ。まだどこにもデプロイしていない。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IRETH {
    function balanceOf(address) external view returns (uint256);
    function getTotalCollateral() external view returns (uint256);
    function getRethValue(uint256 ethAmount) external view returns (uint256);
    function burn(uint256 rethAmount) external;
}

interface IMorphoFlash {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}

interface IWETH {
    function deposit() external payable;
}

interface IMinipool {
    function distributeBalance(bool rewardsOnly) external;
}

interface ICLPool {
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1);
}

/// rETH を買う 1 か所（Uniswap v3 型）。limit は sqrtPriceLimitX96：ここより高くなったら買うのをやめる。
struct Leg {
    address pool;
    uint160 limit;
}

contract RethBurn {
    address public owner; // slot 0
    address public morpho; // slot 1
    address public weth; // slot 2
    address public reth; // slot 3
    uint256 private active; // slot 4
    address private curPool; // slot 5

    uint256 private constant MAX_BID = 9990; // 取り合いの勝者は 99.2〜100% を払う（12-25 に 7 件で測った）

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadRoute();
    error BadBid();
    error NoCollateral();
    error NotAllSold(uint256 left);
    error SwapShort(uint256 got, uint256 need);
    error NotEnoughProfit(uint256 got, uint256 need);
    error TokenCallFailed();

    constructor(address owner_, address morpho_, address weth_, address reth_) {
        owner = owner_;
        morpho = morpho_;
        weth = weth_;
        reth = reth_;
    }

    /// rETH の burn から ETH を受けるためだけ。受けた分は同じ取引の中で WETH に包むか、作り手へ払う。
    receive() external payable {}

    /// borrow の WETH を借り、pools を分配し、legs の順に rETH を買って定価で戻す。owner に残る利益（戻り値、WETH）が minProfit 未満なら取り消し。
    function take(Leg[] calldata legs, address[] calldata pools, uint256 borrow, uint256 minProfit, uint256 bidBps) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (legs.length == 0 || legs.length > 4 || pools.length > 40 || borrow == 0) revert BadRoute();
        if (bidBps > MAX_BID) revert BadBid();
        active = 1;
        uint256 before = IERC20(weth).balanceOf(address(this));
        IMorphoFlash(morpho).flashLoan(weth, borrow, abi.encode(legs, pools, minProfit, bidBps));
        uint256 afterBal = IERC20(weth).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        active = 0;
        if (afterBal > 0) _call(weth, abi.encodeWithSelector(0xa9059cbb, owner, afterBal));
    }

    /// Morpho Blue の flashLoan のコールバック（返済は Morpho が transferFrom で引き取る）。
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external {
        if (msg.sender != morpho || active != 1) revert BadCallback();
        (Leg[] memory legs, address[] memory pools, uint256 minProfit, uint256 bidBps) = abi.decode(data, (Leg[], address[], uint256, uint256));
        uint256 ethBefore = address(this).balance;
        uint256 wethBefore = IERC20(weth).balanceOf(address(this));
        _collect(legs, pools);
        uint256 eth = address(this).balance - ethBefore;
        uint256 spent = wethBefore - IERC20(weth).balanceOf(address(this));
        if (eth < spent) revert SwapShort(eth, spent);
        _wrapAndBid(eth, eth - spent, minProfit, bidBps);
        _call(weth, abi.encodeWithSelector(0x095ea7b3, morpho, assets));
    }

    /// 受けた ETH を WETH に包む。利益 gross のうち minProfit を越えた分の bidBps だけを、作り手に払う。
    function _wrapAndBid(uint256 eth, uint256 gross, uint256 minProfit, uint256 bidBps) private {
        if (gross < minProfit) revert NotEnoughProfit(gross, minProfit);
        uint256 bid = (gross - minProfit) * bidBps / 10000;
        IWETH(weth).deposit{value: eth - bid}();
        if (bid != 0) {
            (bool ok,) = block.coinbase.call{value: bid}("");
            if (!ok) revert BadBid();
        }
    }

    /// 分配 → rETH の契約が今払える分だけ買う → 定価で ETH に戻す。
    function _collect(Leg[] memory legs, address[] memory pools) private {
        // ほかの人が先に分配した 1 個のために全部を取り消さない。断られた分は飛ばし、実際に入った ETH の分だけ買う
        for (uint256 i = 0; i < pools.length; i++) {
            try IMinipool(pools[i]).distributeBalance(false) {} catch {}
        }
        uint256 left = IRETH(reth).getRethValue(IRETH(reth).getTotalCollateral());
        if (left < 1e15) revert NoCollateral();
        for (uint256 i = 0; i < legs.length && left > 0; i++) left -= _buy(legs[i], left);
        uint256 got = IRETH(reth).balanceOf(address(this));
        if (got == 0) revert NoCollateral();
        IRETH(reth).burn(got);
        got = IRETH(reth).balanceOf(address(this));
        if (got != 0) revert NotAllSold(got);
    }

    /// rETH をちょうど want まで買う（上限の値段に届いたら、そこまでで止まる。もう上限より高い売り場は飛ばす）。買えた数を返す。
    function _buy(Leg memory leg, uint256 want) private returns (uint256) {
        bool zeroForOne = weth < reth;
        uint256 b0 = IRETH(reth).balanceOf(address(this));
        curPool = leg.pool;
        try ICLPool(leg.pool).swap(address(this), zeroForOne, -int256(want), leg.limit, "") {} catch {}
        curPool = address(0);
        return IRETH(reth).balanceOf(address(this)) - b0;
    }

    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || active != 1) revert BadCallback();
        int256 owed = weth < reth ? amount0Delta : amount1Delta;
        if (owed <= 0) revert BadCallback();
        _call(weth, abi.encodeWithSelector(0xa9059cbb, msg.sender, uint256(owed)));
    }

    function rescue(address token) external {
        if (msg.sender != owner) revert NotOwner();
        _call(token, abi.encodeWithSelector(0xa9059cbb, owner, IERC20(token).balanceOf(address(this))));
    }

    function _call(address token, bytes memory data) private {
        (bool ok, bytes memory ret) = token.call(data);
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }
}
