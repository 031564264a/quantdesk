// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// Arcadia（Base、LP などを担保にする貸し借り）の清算の競売の「始め」（liquidateAccount）か「終わり」（endAuction）を呼び（どちらも誰でも呼べる。元手は要らない）、
// 呼んだ人に付く報酬（借金の 0.12%）を、同じ取引の中で貸し手のプールから引き出して owner に送る契約。
// 報酬は貸し手のプールの預かり分として付くので、引き出すと本物の USDC・WETH・cbBTC になる。プールは constructor で決めた 3 つだけ。
// cbBTC だけは、決めた売り場（Uniswap v3 の USDC/cbBTC）で同じ取引の中で全部 USDC に売る。売れ残れば取り消す。
// owner に届いた額が minOut に届かなければ全部取り消す（失うのはガス代だけ）。
interface ILiquidator {
    function liquidateAccount(address account) external;
    function endAuction(address account) external;
}

interface ILendingPool {
    function asset() external view returns (address);
    function liquidityOf(address who) external view returns (uint256);
    function withdrawFromLendingPool(uint256 assets, address receiver) external;
}

interface IUniV3Pool {
    function swap(address to, bool zeroForOne, int256 amount, uint160 limit, bytes calldata data) external returns (int256, int256);
}

interface IERC20 {
    function balanceOf(address who) external view returns (uint256);
    function transfer(address to, uint256 a) external returns (bool);
}

contract ArcadiaKeeper {
    address public owner; // slot 0
    address public liquidator; // slot 1
    address[3] public pools; // slot 2〜4：USDC、WETH、cbBTC
    address public usdc; // slot 5：売り場の token0
    address public cbbtc; // slot 6：売り場の token1
    address public market; // slot 7：Uniswap v3 の USDC/cbBTC 0.05%
    uint256 private active; // slot 8：売っている間だけ 1（12-23 paper-judge：コールバックの実行中の印）

    uint160 private constant MAX_LIMIT = 1461446703485210103287273052203988822378723970341; // TickMath.MAX_SQRT_RATIO - 1

    error NotOwner();
    error LowGas();
    error NotMarket();
    error NotAllSold(uint256 left);
    error NotEnough(uint256 got, uint256 want);
    error TokenCallFailed();

    constructor(address _owner, address _liquidator, address poolUsdc, address poolWeth, address poolCbbtc, address _usdc, address _cbbtc, address _market) {
        owner = _owner;
        liquidator = _liquidator;
        pools = [poolUsdc, poolWeth, poolCbbtc];
        usdc = _usdc;
        cbbtc = _cbbtc;
        market = _market;
    }

    /// pool は 0〜2（それ以外は配列の外で取り消し）。ends[i] が true なら「終わり」、false なら「始め」。戻り値は owner に届いた額（0・2 は USDC、1 は WETH）。
    /// 先に取られた・もう割れていない・まだ終われない口座は飛ばす（値下がりの時は 1 つの値段の更新で何口座も割れる）。1 つも取れなければ取り消す。
    function run(uint256 pool, address[] calldata accounts, bool[] calldata ends, uint256 minOut) external returns (uint256 got) {
        if (msg.sender != owner) revert NotOwner();
        ILendingPool p = ILendingPool(pools[pool]);
        for (uint256 i; i < accounts.length; ++i) {
            uint256 g = gasleft();
            bool ok;
            if (ends[i]) {
                try ILiquidator(liquidator).endAuction(accounts[i]) { ok = true; } catch {}
            } else {
                try ILiquidator(liquidator).liquidateAccount(accounts[i]) { ok = true; } catch {}
            }
            // 中の呼び出しがガス切れで落ちた（残りは 64 分の 1）なら、飛ばさずに全部取り消す。ガスの見積もりが、取れる口座を落とす小さい値にならない
            if (!ok && gasleft() < g / 16) revert LowGas();
        }
        uint256 reward = p.liquidityOf(address(this));
        if (reward == 0) revert NotEnough(0, minOut);
        IERC20 token = IERC20(pool == 2 ? usdc : p.asset());
        uint256 before = token.balanceOf(owner);
        if (pool == 2) {
            p.withdrawFromLendingPool(reward, address(this));
            active = 1;
            IUniV3Pool(market).swap(owner, false, int256(reward), MAX_LIMIT, "");
            active = 0;
            uint256 left = IERC20(cbbtc).balanceOf(address(this));
            if (left != 0) revert NotAllSold(left);
        } else {
            p.withdrawFromLendingPool(reward, owner);
        }
        got = token.balanceOf(owner) - before;
        if (got < minOut || got == 0) revert NotEnough(got, minOut);
    }

    /// 売り場への支払い。決めた売り場にだけ、売っている間だけ、cbBTC を払う（売り場は、この契約が swap を呼んだ時だけ呼び返す）。
    function uniswapV3SwapCallback(int256, int256 amount1, bytes calldata) external {
        if (msg.sender != market || active != 1) revert NotMarket();
        if (!IERC20(cbbtc).transfer(msg.sender, uint256(amount1))) revert TokenCallFailed();
    }

    /// プールに残った預かり分（別のプールの口座の報酬など）を owner に戻す（owner だけ）。
    function sweep(uint256 pool) external {
        if (msg.sender != owner) revert NotOwner();
        ILendingPool p = ILendingPool(pools[pool]);
        p.withdrawFromLendingPool(p.liquidityOf(address(this)), owner);
    }

    /// 契約に残ったトークンを owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        if (!IERC20(token).transfer(owner, amount)) revert TokenCallFailed();
    }
}
