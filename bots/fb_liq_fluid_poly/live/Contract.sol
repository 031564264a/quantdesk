// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Fluid（Instadapp）の金庫（T1 型）の清算を、元手なしの 1 取引で取る契約（bots/fb_liq_fluid_poly、2026-12-24 作り手 earner-pc）。
/// 中身は bots/fb_liq_fluid_base の契約に、Fluid DEX で交換する段（kind 2）と、借金が USDC・USDT の配合の金庫（T3 型、shares が 1 以上）を足しただけ。
/// T3 型でまねた相手：0xd1df62213069081dbad7d22a6315084b8615aed6（0xd044b85cf2b4cdf8764c2ea86e55ef0db3d45471b6c58d10cb7761d00f87ade4、+3.12 USDC）。
/// weth には、ラップした native ＝ WPOL を渡す。まねた相手：Polygon の
///   0xa0000470c3e42e9ecc0ddf083cdce04c6c344457（証拠の取引 0xf71cfd56a76c5244d82ba32ea51360e6778188e1e5b445419dfd165811eb78b1）と
///   0xa8fcef0f8959befccd10060df57e51fad3fb44cc（0x8a8d932659b5ddb027f5208bc6be97182eac078d95c9e73ff93fda21ca2649a1）。
/// 流れ：
///   1. Morpho Blue のフラッシュローン（手数料なし）で flashToken を借りる
///   2. routeIn で、返す通貨（debt）に替える（同じ通貨なら空）
///   3. 手元の debt の全部で vault.liquidate(debtAmt, colPerUnitDebt, this, absorb)。担保が届く
///   4. routeOut で flashToken に戻し、借りた分を返す。残りが利益
/// 1 回の最大損失の保証（guarantor: atomic_revert）：利益不足・換金不足・清算の失敗・返す通貨や担保の余りは、どれもリバート。失うのはガス代だけ。
/// 呼べるのは owner だけ。コールバックは、自分が始めた取引の中で、いま呼んでいる相手からだけ受け付ける。
/// owner・morpho はストレージ（slot 0・1）。デプロイ前に state override で仮の番地に置いて試算できる。
interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IWETH {
    function deposit() external payable;
    function withdraw(uint256) external;
}

interface IMorphoFlash {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}

interface IFluidVaultT1 {
    function liquidate(uint256 debtAmt, uint256 colPerUnitDebt, address to, bool absorb)
        external
        payable
        returns (uint256 actualDebtAmt, uint256 actualColAmt);
}

/// 借金が Fluid DEX の持ち分（2 通貨の配合）の金庫（TYPE() = 30000）。持ち分の数を決めて、2 通貨を交換所の比で返す。
interface IFluidVaultT3 {
    function liquidatePerfect(
        uint256 debtShares,
        uint256 token0PerShareMax,
        uint256 token1PerShareMax,
        uint256 colPerUnitDebt,
        address to,
        bool absorb
    ) external payable returns (uint256, uint256, uint256, uint256);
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
    uint256 shares; // 0 = T1 型。1 以上 = 借金が 2 通貨の配合の金庫で、返す持ち分の数（debt = flashToken、routeIn は debt2 を買う 1 段）
    address debt2; // 配合のもう片方の通貨（T1 型では使わない）
    uint256 pay2In; // debt2 を買うのに使う flashToken の量。余った debt2 は同じプールで戻す
    Hop[] routeIn;
    Hop[] routeOut;
}

contract FluidLiquidator {
    address public owner; // slot 0
    address public morpho; // slot 1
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

    constructor(address owner_, address morpho_, address weth_) {
        owner = owner_;
        morpho = morpho_;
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
        if (job.shares == 0) {
            _checkRoute(job.routeIn, job.flashToken, debt);
        } else {
            // 買うのは Uniswap v3 型の 1 段だけ（余りを同じプールで戻すため）
            if (debt != job.flashToken || job.debt2 == debt || job.debt2 == col || job.routeIn.length != 1 || job.routeIn[0].kind != 0 || job.pay2In >= job.flashAmt) revert BadRoute();
            _checkRoute(job.routeIn, job.flashToken, job.debt2);
        }
        _checkRoute(job.routeOut, col, job.flashToken);
        active = 1;
        uint256 before = _bal(job.flashToken);
        uint256 debt0 = _bal(debt);
        uint256 col0 = _bal(col);
        uint256 two0 = job.shares == 0 ? 0 : _bal(job.debt2);
        IMorphoFlash(morpho).flashLoan(job.flashToken, job.flashAmt, abi.encode(job));
        uint256 afterBal = _bal(job.flashToken);
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit || profit == 0) revert NotEnoughProfit(profit, minProfit);
        // 換金できない通貨を手元に残さない
        if (debt != job.flashToken && _bal(debt) > debt0) revert Leftover(debt, _bal(debt) - debt0);
        if (col != job.flashToken && _bal(col) > col0) revert Leftover(col, _bal(col) - col0);
        if (job.shares != 0 && _bal(job.debt2) > two0) revert Leftover(job.debt2, _bal(job.debt2) - two0);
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

    /// Morpho Blue のフラッシュローンのコールバック。返済は Morpho が引き取る（承認する）。
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external {
        if (msg.sender != morpho || active != 1) revert BadCallback();
        Job memory job = abi.decode(data, (Job));
        uint256 got = job.shares == 0 ? _payOne(job, assets) : _payTwo(job, assets);
        _route(job.routeOut, _erc(job.collateral), got);
        uint256 have = _bal(job.flashToken);
        if (have < assets) revert SwapShort(have, assets);
        _approve(job.flashToken, morpho, assets);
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

    /// 配合の型：2 通貨を交換所の比で返す。引き取られる量は金庫が決めるので、担保は残高の差で数える。
    function _payTwo(Job memory job, uint256 assets) private returns (uint256) {
        Hop memory h = job.routeIn[0];
        address col = _erc(job.collateral);
        uint256 col0 = _bal(col);
        uint256 have2 = _bal(job.debt2);
        uint256 bought = _swap(h, job.flashToken, job.pay2In);
        _approve(job.debt, job.vault, assets - job.pay2In);
        _approve(job.debt2, job.vault, bought);
        // 通貨の上限は承認した量で決まるので、ここでは十分大きい値を渡す
        IFluidVaultT3(job.vault).liquidatePerfect(job.shares, 1e30, 1e30, job.minColPerDebt, address(this), job.absorb);
        _approve(job.debt, job.vault, 0);
        _approve(job.debt2, job.vault, 0);
        uint256 left = _bal(job.debt2) - have2;
        if (left > 0) {
            h.tokenOut = job.flashToken;
            _swap(h, job.debt2, left);
        }
        if (address(this).balance > 0) IWETH(weth).deposit{value: address(this).balance}();
        return _bal(col) - col0;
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
