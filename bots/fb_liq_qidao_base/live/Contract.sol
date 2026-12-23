// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// QiDao（MAI の借金）の金庫の清算を、元手なしの 1 取引で取る契約（bots/fb_liq_qidao_base、2026-12-23 稼ぎ手 earner-pc）。
/// まねた相手：0x4568677288355fe7d1c2b48f935aa733f5327b17（契約 0x97fa3620e4521102ff1578e705051d0b70dd0f25）の
///   0x5f8523afbbccaf0a392d864160a5d03b3f99a0787873d2ff0f9f513ef76f952e（USDC を借りる → MAI を買う → 清算 → cbETH にほどく → USDC に売る、+46.30 USDC）。
/// 流れ：
///   1. Morpho Blue のフラッシュローン（手数料なし）で USDC を借りる
///   2. Aerodrome の安定プールで MAI を買う
///   3. vault.liquidateVault(id, 0) を、清算できる間・MAI が足りる間、最大 times 回。getPaid() で担保を受け取る
///   4. 包まれた担保は leave() でほどき、決めた割合で複数の売り場に分けて USDC に売る（急落の日は 1 か所では売り切れない）。余った MAI は同じプールで売り戻す
///   5. 借りた分を返し、残りの USDC を owner へ
/// 1 回の最大損失の保証（guarantor: atomic_revert）：利益不足・換金不足・清算の失敗・担保や MAI の余りは、どれも取り消し。失うのはガス代だけ。
/// 呼べるのは owner だけ。コールバックは、自分が始めた取引の中で、いま呼んでいる相手からだけ受け付ける。
/// owner ほかはストレージ（slot 0〜4）。デプロイ前に state override で仮の番地に置いて試算できる。
interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IMorphoFlash {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}

interface IQiVault {
    function checkLiquidation(uint256 id) external view returns (bool);
    function checkCost(uint256 id) external view returns (uint256);
    function liquidateVault(uint256 id, uint256 front) external;
    function getPaid() external;
    function collateral() external view returns (address);
}

interface IWrapped {
    function leave(uint256 share) external;
}

interface IStablePool {
    function getAmountOut(uint256 amountIn, address tokenIn) external view returns (uint256);
    function swap(uint256 amount0Out, uint256 amount1Out, address to, bytes calldata data) external;
}

interface ICLPool {
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1);
}

/// 売りの 1 段（Uniswap v3 型のプール。Aerodrome Slipstream も同じ形）
struct Hop {
    address pool;
    address tokenOut;
}

/// 担保のうち bps（1 万分の 1）を、この道で売る。最後の道は残り全部。
struct Leg {
    uint256 bps;
    Hop[] route; // underlying → USDC
}

struct Job {
    address vault;
    uint256 id;
    address underlying; // ほどいた後の通貨。担保がそのままなら vault.collateral() と同じ
    uint256 flashAmt; // 借りる USDC
    uint256 times; // 清算をくり返す上限（1 回で借金の半分）
    Leg[] legs;
}

contract QiDaoLiquidator {
    address public owner; // slot 0
    address public morpho; // slot 1
    address public usdc; // slot 2
    address public mai; // slot 3
    address public maiPool; // slot 4
    uint256 private active; // slot 5：take の実行中だけ 1
    address private curPool; // slot 6
    address private curTokenIn; // slot 7

    address private constant DEAD = 0x000000000000000000000000000000000000dEaD;
    uint256 private constant MAI_DUST = 1e14; // 0.0001 MAI。売っても 0 になる端数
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

    constructor(address owner_, address morpho_, address usdc_, address mai_, address maiPool_) {
        owner = owner_;
        morpho = morpho_;
        usdc = usdc_;
        mai = mai_;
        maiPool = maiPool_;
    }

    /// 清算を 1 回取る。利益（USDC の増分）が minProfit 未満なら取り消し。
    function take(Job calldata job, uint256 minProfit) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (job.legs.length == 0 || job.legs.length > 5 || job.underlying == usdc || job.underlying == mai) revert BadRoute();
        for (uint256 k = 0; k < job.legs.length; k++) {
            uint256 n = job.legs[k].route.length;
            if (n == 0 || n > 3 || job.legs[k].route[n - 1].tokenOut != usdc) revert BadRoute();
        }
        active = 1;
        address col = IQiVault(job.vault).collateral();
        uint256 before = _bal(usdc);
        uint256 mai0 = _bal(mai);
        uint256 col0 = _bal(col);
        uint256 und0 = _bal(job.underlying);
        IMorphoFlash(morpho).flashLoan(usdc, job.flashAmt, abi.encode(job, col));
        uint256 afterBal = _bal(usdc);
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit || profit == 0) revert NotEnoughProfit(profit, minProfit);
        // 換金できない通貨を手元に残さない
        if (_bal(mai) > mai0) revert Leftover(mai, _bal(mai) - mai0);
        if (_bal(col) > col0) revert Leftover(col, _bal(col) - col0);
        if (_bal(job.underlying) > und0) revert Leftover(job.underlying, _bal(job.underlying) - und0);
        active = 0;
        _transfer(usdc, owner, afterBal);
    }

    /// Morpho Blue のフラッシュローンのコールバック。返済は Morpho が引き取る（承認する）。
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external {
        if (msg.sender != morpho || active != 1) revert BadCallback();
        (Job memory job, address col) = abi.decode(data, (Job, address));
        uint256 col0 = _bal(col);
        uint256 have = _stable(usdc, assets);
        _approve(mai, job.vault, have);
        uint256 rounds;
        while (rounds < job.times && IQiVault(job.vault).checkLiquidation(job.id)) {
            uint256 cost = IQiVault(job.vault).checkCost(job.id);
            if (cost == 0 || cost > have) break;
            uint256 m0 = _bal(mai);
            IQiVault(job.vault).liquidateVault(job.id, 0);
            have -= m0 - _bal(mai);
            rounds++;
        }
        if (rounds == 0) revert NotLiquidatable();
        _approve(mai, job.vault, 0);
        IQiVault(job.vault).getPaid();
        uint256 got = _bal(col) - col0;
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
        if (have > MAI_DUST) _stable(mai, have);
        else if (have > 0) _transfer(mai, DEAD, have);
        uint256 cash = _bal(usdc);
        if (cash < assets) revert SwapShort(cash, assets);
        _approve(usdc, morpho, assets);
        emit Taken(job.vault, job.id, rounds, cash - assets);
    }

    /// USDC ⇄ MAI（Aerodrome の安定プール）。受け取った量を返す。
    function _stable(address tokenIn, uint256 amt) private returns (uint256) {
        address tokenOut = tokenIn == usdc ? mai : usdc;
        uint256 out = IStablePool(maiPool).getAmountOut(amt, tokenIn);
        if (out == 0) revert SwapShort(0, 1);
        uint256 b0 = _bal(tokenOut);
        _transfer(tokenIn, maiPool, amt);
        (uint256 o0, uint256 o1) = tokenIn < tokenOut ? (uint256(0), out) : (out, uint256(0)); // token0 は番地の小さい方
        IStablePool(maiPool).swap(o0, o1, address(this), "");
        return _bal(tokenOut) - b0;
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
