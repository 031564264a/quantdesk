// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// QiDao（MAI の借金）の清算を、元手なしの 1 取引で取る契約（bots/fb_liq_qidao_poly、2026-12-23 作り手 builder-pc）。
/// まねた相手：Polygon の契約 0x8e57ba2cbe972b8cc34e6f43b4689aaa216a5629（証拠の取引 0x3956f413e17daf0848db1e09fe9240e251227e34138c182ca8db37a553c268c0、+62.5 USDC.e）。
/// 流れ：
///   1. Balancer のフラッシュローン（手数料なし）で USDC.e を借りる
///   2. 金庫が求める MAI（checkCost）をちょうど買い（v2 型の売り場、出る量を指定）、liquidateVault。まだ下限を割れていれば、times 回まで続ける
///   3. getPaid。包まれた担保は leave() でほどく
///   4. 決めた割合で複数の売り場に分けて USDC.e に売る（分けて売る形は bots/fb_liq_qidao_base と同じ）
///   5. 借りた分を返し、残りの USDC.e を owner へ
/// 1 回の最大損失の保証（guarantor: atomic_revert）：利益不足・換金不足・清算の失敗・担保や MAI の余りは、どれも取り消し。失うのはガス代だけ。
/// 呼べるのは owner だけ。コールバックは、自分が始めた取引の中で、いま呼んでいる相手からだけ受け付ける。
/// owner ほかはストレージ（slot 0〜4）。デプロイ前に state override で仮の番地に置いて試算できる。
interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IBalancer {
    function flashLoan(address recipient, address[] calldata tokens, uint256[] calldata amounts, bytes calldata userData) external;
}

interface IQiVault {
    function checkCost(uint256 id) external view returns (uint256);
    function liquidateVault(uint256 id, uint256 front) external;
    function getPaid() external;
    function collateral() external view returns (address);
}

interface IWrapped {
    function leave(uint256 share) external;
}

interface IV2Pair {
    function getReserves() external view returns (uint112, uint112, uint32);
    function swap(uint256 amount0Out, uint256 amount1Out, address to, bytes calldata data) external;
}

interface ICLPool {
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1);
}

/// 売りの 1 段（Uniswap v3 型と Algebra 型のプール。swap の形は同じで、コールバックの名前だけ違う）
struct Hop {
    address pool;
    address tokenOut;
}

/// 担保のうち bps（1 万分のいくつ）を、この道で売る。最後の道は残り全部。
struct Leg {
    uint256 bps;
    Hop[] route; // underlying → cash
}

struct Job {
    address vault;
    uint256 id;
    address underlying; // ほどいた後の通貨。担保がそのままなら vault.collateral() と同じ
    uint256 flashAmt; // 借りる cash
    uint256 times; // 清算をくり返す上限（1 回で借金の半分）
    Leg[] legs;
}

contract QiDaoLiquidator {
    address public owner; // slot 0
    address public balancer; // slot 1
    address public cash; // slot 2（USDC.e）
    address public mai; // slot 3
    address public maiPool; // slot 4（cash と MAI の v2 型、手数料 0.3%）
    uint256 private active; // slot 5：take の実行中だけ 1
    address private curPool; // slot 6
    address private curTokenIn; // slot 7

    uint160 private constant MIN_SQRT = 4295128740; // TickMath.MIN_SQRT_RATIO + 1
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341; // MAX_SQRT_RATIO - 1

    event Taken(address indexed vault, uint256 id, uint256 rounds, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadRoute();
    error NotLiquidatable();
    error NotEnoughProfit(uint256 got, uint256 need);
    error SwapShort(uint256 got, uint256 need);
    error Leftover(address token, uint256 amount);
    error TokenCallFailed();

    constructor(address owner_, address balancer_, address cash_, address mai_, address maiPool_) {
        owner = owner_;
        balancer = balancer_;
        cash = cash_;
        mai = mai_;
        maiPool = maiPool_;
    }

    /// 1 つの金庫を清算する。利益（cash の増分）が minProfit 未満なら取り消し。
    function take(Job calldata job, uint256 minProfit) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (job.legs.length == 0 || job.legs.length > 5 || job.underlying == cash || job.underlying == mai) revert BadRoute();
        for (uint256 k = 0; k < job.legs.length; k++) {
            uint256 n = job.legs[k].route.length;
            if (n == 0 || n > 3 || job.legs[k].route[n - 1].tokenOut != cash) revert BadRoute();
        }
        active = 1;
        address col = IQiVault(job.vault).collateral();
        uint256[4] memory b0 = [_bal(cash), _bal(mai), _bal(col), _bal(job.underlying)];
        address[] memory toks = new address[](1);
        uint256[] memory amts = new uint256[](1);
        (toks[0], amts[0]) = (cash, job.flashAmt);
        IBalancer(balancer).flashLoan(address(this), toks, amts, abi.encode(job, col));
        uint256 afterBal = _bal(cash);
        profit = afterBal > b0[0] ? afterBal - b0[0] : 0;
        if (profit < minProfit || profit == 0) revert NotEnoughProfit(profit, minProfit);
        // 換金できない通貨を手元に残さない
        if (_bal(mai) > b0[1]) revert Leftover(mai, _bal(mai) - b0[1]);
        if (_bal(col) > b0[2]) revert Leftover(col, _bal(col) - b0[2]);
        if (_bal(job.underlying) > b0[3]) revert Leftover(job.underlying, _bal(job.underlying) - b0[3]);
        active = 0;
        _transfer(cash, owner, afterBal);
    }

    /// Balancer のフラッシュローンのコールバック。最後に借りた額を送り返す。
    function receiveFlashLoan(address[] calldata, uint256[] calldata amounts, uint256[] calldata fees, bytes calldata data) external {
        if (msg.sender != balancer || active != 1) revert BadCallback();
        (Job memory job, address col) = abi.decode(data, (Job, address));
        uint256 c0 = _bal(col);
        uint256 rounds = _liquidate(job);
        uint256 got = _bal(col) - c0;
        if (col != job.underlying) {
            uint256 u0 = _bal(job.underlying);
            IWrapped(col).leave(got);
            got = _bal(job.underlying) - u0;
        }
        uint256 left = got;
        for (uint256 k = 0; k < job.legs.length; k++) {
            uint256 part = k + 1 == job.legs.length ? left : got * job.legs[k].bps / 10000;
            if (part > left) revert BadRoute();
            left -= part;
            _sell(job.legs[k].route, job.underlying, part);
        }
        uint256 have = _bal(cash);
        uint256 owe = amounts[0] + fees[0];
        if (have < owe) revert SwapShort(have, owe);
        _transfer(cash, balancer, owe);
        emit Taken(job.vault, job.id, rounds, have - owe);
    }

    /// 要る MAI を買って清算する。まだ割れていれば times 回まで続け、担保を引き出す。
    function _liquidate(Job memory job) private returns (uint256 rounds) {
        IQiVault v = IQiVault(job.vault);
        address m = mai;
        while (rounds < job.times) {
            uint256 cost = v.checkCost(job.id);
            if (cost == 0) break; // 健全な金庫は 0 が返る
            _buyMai(cost);
            _approve(m, job.vault, cost);
            v.liquidateVault(job.id, 0);
            _approve(m, job.vault, 0);
            rounds++;
        }
        if (rounds == 0) revert NotLiquidatable();
        v.getPaid();
    }

    /// MAI をちょうど out だけ買う（x*y=k、手数料 0.3%）。
    function _buyMai(uint256 out) private {
        address p = maiPool;
        bool cashIs0 = cash < mai; // token0 は番地の小さい方
        (uint256 r0, uint256 r1,) = IV2Pair(p).getReserves();
        (uint256 rIn, uint256 rOut) = cashIs0 ? (r0, r1) : (r1, r0);
        if (out >= rOut) revert SwapShort(rOut, out);
        _transfer(cash, p, rIn * out * 1000 / ((rOut - out) * 997) + 1);
        IV2Pair(p).swap(cashIs0 ? 0 : out, cashIs0 ? out : 0, address(this), "");
    }

    function _sell(Hop[] memory r, address tokenIn, uint256 amt) private {
        for (uint256 k = 0; k < r.length; k++) {
            address out = r[k].tokenOut;
            if (amt == 0 || out == tokenIn) revert BadRoute();
            uint256 b0 = _bal(out);
            bool zeroForOne = tokenIn < out;
            curPool = r[k].pool;
            curTokenIn = tokenIn;
            ICLPool(r[k].pool).swap(address(this), zeroForOne, int256(amt), zeroForOne ? MIN_SQRT : MAX_SQRT, "");
            curPool = address(0);
            curTokenIn = address(0);
            amt = _bal(out) - b0;
            tokenIn = out;
        }
    }

    /// いま呼んでいるプールにだけ、渡すと決めた通貨を、求められた量だけ払う。
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();
        _transfer(curTokenIn, msg.sender, amount0Delta > 0 ? uint256(amount0Delta) : uint256(amount1Delta));
    }

    /// 同じもの（Algebra 型の名前）。
    function algebraSwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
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

    function _transfer(address token, address to, uint256 amount) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(0xa9059cbb, to, amount));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }

    function _approve(address token, address spender, uint256 amount) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(0x095ea7b3, spender, amount));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }
}
