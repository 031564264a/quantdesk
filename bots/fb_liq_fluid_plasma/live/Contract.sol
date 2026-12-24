// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Fluid（Instadapp）の金庫（T1 型）の清算を、元手なしの 1 取引で取る契約（bots/fb_liq_fluid_plasma、2026-12-24 作り手 builder-pc）。
/// 中身は bots/fb_liq_fluid_poly の契約から配合の金庫（T3 型）の分を外し、借りる先を Aave v3 の flashLoanSimple（手数料 0.05%）に替えたもの。
/// Plasma に Morpho Blue が無いため。weth には、ラップした native ＝ WXPL を渡す。まねた相手（Plasma）：
///   0x7002fdf794c1657e70d7a0b7455c80b4882b6f1c（0xe9225bcf49f036b54da7bb8d0de0039c62b6350a3cbbe627ab7d51b53ea854b7）と
///   0x8ef082b199c5036fab39106adbe78c55fc7afecc（0xf14c9217af74a59167641ea21a7a6ba176fccf33b0e5de015f2c971919d19eb8）。同じ Aave の Pool から借りている。
/// 流れ：
///   1. Aave v3 の flashLoanSimple で flashToken を借りる
///   2. routeIn で、返す通貨（debt）に替える（同じ通貨なら空）
///   3. 手元の debt の全部で vault.liquidate(debtAmt, colPerUnitDebt, this, absorb)。担保が届く
///   4. routeOut で flashToken に戻し、借りた分と手数料を返す。残りが利益
/// 1 回の最大損失の保証（guarantor: atomic_revert）：利益不足・換金不足・清算の失敗・返す通貨や担保の余りは、どれもリバート。失うのはガス代だけ。
/// 呼べるのは owner だけ。コールバックは、自分が始めた取引の中で、いま呼んでいる相手からだけ受け付ける。
/// owner・pool はストレージ（slot 0・1）。デプロイ前に state override で仮の番地に置いて試算できる。
interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IWETH {
    function deposit() external payable;
    function withdraw(uint256) external;
}

interface IAavePool {
    function flashLoanSimple(address receiver, address asset, uint256 amount, bytes calldata params, uint16 referralCode) external;
}

interface IFluidVaultT1 {
    function liquidate(uint256 debtAmt, uint256 colPerUnitDebt, address to, bool absorb)
        external
        payable
        returns (uint256 actualDebtAmt, uint256 actualColAmt);
}

interface ICLPool {
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1);
}

interface IFluidDex {
    function swapIn(bool swap0to1, uint256 amountIn, uint256 amountOutMin, address to) external payable returns (uint256 amountOut);
}

interface ICurveStable {
    function exchange(int128 i, int128 j, uint256 dx, uint256 minDy) external returns (uint256);
}

/// 売り買いの 1 段。kind 0 = Uniswap v3 型のプール、1 = Curve の安定通貨のプール（i 番目を渡して j 番目を受け取る）、
/// 2 = Fluid DEX（i = 1 なら token0 を渡して token1 を受け取る。0 なら逆）。
struct Hop {
    address pool;
    uint8 kind;
    uint8 i;
    uint8 j;
    address tokenOut;
}

struct Job {
    address vault;
    address debt; // ETH そのものは 0xEeee…
    address collateral; // 同上
    address flashToken;
    uint256 flashAmt;
    uint256 minColPerDebt; // 1e18 の借金あたりの担保の下限（Fluid の colPerUnitDebt）
    bool absorb;
    Hop[] routeIn;
    Hop[] routeOut;
}

contract FluidLiquidator {
    address public owner; // slot 0
    address public pool; // slot 1：Aave v3 の Pool（貸し手）
    address public weth; // slot 2
    uint256 private active; // slot 3：take の実行中だけ 1
    address private curPool; // slot 4
    address private curTokenIn; // slot 5

    address private constant NATIVE = 0xEeeeeEeeeEeEeeEeEeEeeEEEeeeeEeeeeeeeEEeE;
    address private constant DEAD = 0x000000000000000000000000000000000000dEaD;

    uint160 private constant MIN_SQRT = 4295128740; // TickMath.MIN_SQRT_RATIO + 1
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341; // MAX_SQRT_RATIO - 1

    event Taken(address indexed vault, address flashToken, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadRoute();
    error NotEnoughProfit(uint256 got, uint256 need);
    error SwapShort(uint256 got, uint256 need);
    error Leftover(address token, uint256 amount);
    error TokenCallFailed();

    constructor(address owner_, address pool_, address weth_) {
        owner = owner_;
        pool = pool_;
        weth = weth_;
    }

    receive() external payable {}

    /// 残った清算を 1 回取る。利益（flashToken の増分）が minProfit 未満ならリバート。
    function take(Job calldata job, uint256 minProfit) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        address debt = _erc(job.debt);
        address col = _erc(job.collateral);
        if (debt == col) revert BadRoute();
        _checkRoute(job.routeIn, job.flashToken, debt);
        _checkRoute(job.routeOut, col, job.flashToken);
        active = 1;
        uint256 before = _bal(job.flashToken);
        uint256 debt0 = _bal(debt);
        uint256 col0 = _bal(col);
        IAavePool(pool).flashLoanSimple(address(this), job.flashToken, job.flashAmt, abi.encode(job), 0);
        uint256 afterBal = _bal(job.flashToken);
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit || profit == 0) revert NotEnoughProfit(profit, minProfit);
        // 換金できない通貨を手元に残さない
        if (debt != job.flashToken && _bal(debt) > debt0) revert Leftover(debt, _bal(debt) - debt0);
        if (col != job.flashToken && _bal(col) > col0) revert Leftover(col, _bal(col) - col0);
        active = 0;
        _transfer(job.flashToken, owner, afterBal);
        emit Taken(job.vault, job.flashToken, profit);
    }

    function _erc(address t) private view returns (address) {
        return t == NATIVE ? weth : t;
    }

    function _checkRoute(Hop[] calldata r, address from, address to) private pure {
        if (r.length > 3 || (r.length == 0 ? from != to : r[r.length - 1].tokenOut != to)) revert BadRoute();
    }

    /// Aave v3 の flashLoanSimple のコールバック。元本と手数料は Pool が引き取る（承認する）。
    function executeOperation(address asset, uint256 amount, uint256 premium, address initiator, bytes calldata params) external returns (bool) {
        if (msg.sender != pool || active != 1 || initiator != address(this)) revert BadCallback();
        Job memory job = abi.decode(params, (Job));
        if (asset != job.flashToken || amount != job.flashAmt) revert BadCallback();
        uint256 got = _payOne(job, amount);
        _route(job.routeOut, _erc(job.collateral), got);
        uint256 owed = amount + premium;
        uint256 have = _bal(asset);
        if (have < owed) revert SwapShort(have, owed);
        _approve(asset, pool, owed);
        return true;
    }

    /// T1 型：1 通貨で返す。戻り値は届いた担保。
    function _payOne(Job memory job, uint256 assets) private returns (uint256 got) {
        uint256 pay = _route(job.routeIn, job.flashToken, assets);
        uint256 value;
        if (job.debt == NATIVE) {
            IWETH(weth).withdraw(pay);
            value = pay;
        } else {
            _approve(job.debt, job.vault, pay);
        }
        (, got) = IFluidVaultT1(job.vault).liquidate{value: value}(pay, job.minColPerDebt, address(this), job.absorb);
        if (job.debt != NATIVE) {
            _approve(job.debt, job.vault, 0);
            // 金庫は頼んだ額より数 wei 少なく引き取ることがある。買った通貨の端数（100 万分の 1 まで）は捨て、換金できないものを残さない
            uint256 dust = _bal(job.debt);
            if (job.debt != job.flashToken && dust > 0 && dust <= pay / 1e6) _transfer(job.debt, DEAD, dust);
        }
        if (address(this).balance > 0) IWETH(weth).deposit{value: address(this).balance}(); // 届いた ETH と、返ってきた余り
    }

    function _route(Hop[] memory r, address tokenIn, uint256 amt) private returns (uint256) {
        for (uint256 k = 0; k < r.length; k++) {
            amt = _swap(r[k], tokenIn, amt);
            tokenIn = r[k].tokenOut;
        }
        return amt;
    }

    function _swap(Hop memory h, address tokenIn, uint256 amountIn) private returns (uint256) {
        if (amountIn == 0 || h.tokenOut == tokenIn) revert BadRoute();
        uint256 b0 = _bal(h.tokenOut);
        if (h.kind == 0) {
            bool zeroForOne = tokenIn < h.tokenOut; // token0 は番地の小さい方
            curPool = h.pool;
            curTokenIn = tokenIn;
            ICLPool(h.pool).swap(address(this), zeroForOne, int256(amountIn), zeroForOne ? MIN_SQRT : MAX_SQRT, "");
            curPool = address(0);
            curTokenIn = address(0);
        } else if (h.kind == 1) {
            _approve(tokenIn, h.pool, amountIn);
            ICurveStable(h.pool).exchange(int128(uint128(h.i)), int128(uint128(h.j)), amountIn, 0);
            _approve(tokenIn, h.pool, 0);
        } else if (h.kind == 2) {
            _approve(tokenIn, h.pool, amountIn);
            IFluidDex(h.pool).swapIn(h.i == 1, amountIn, 0, address(this)); // 足りないときは最後の利益の確かめで取り消す
            _approve(tokenIn, h.pool, 0);
        } else {
            revert BadRoute();
        }
        return _bal(h.tokenOut) - b0;
    }

    /// いま呼んでいるプールにだけ、渡すと決めた通貨を、求められた量だけ払う。
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();
        _transfer(curTokenIn, msg.sender, amount0Delta > 0 ? uint256(amount0Delta) : uint256(amount1Delta));
    }

    /// 契約に残った通貨を owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        _transfer(token, owner, amount);
    }

    function _bal(address token) private view returns (uint256) {
        return IERC20(token).balanceOf(address(this));
    }

    // USDT のように bool を返さない通貨にも対応する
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
