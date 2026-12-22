// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// 同じトークンの 2 つのプールの値段の差を 1 取引で取る契約（bots/fb_arb_tcrow_polygon、2026-12-22 稼ぎ手）。
/// まねた相手：Polygon の 0xef787a3483e5db8e00c7d59cc7de8541a727dd45 の取引
///   0xef22ce795e7ff13697550c3b07cc38021cd73e88dbb839a6c3befc4efaa4a2a8（Morpho から WPOL を借り、TCROW を買い、別のプールで売り、WPOL に戻して返す）。
/// 流れ：Morpho Blue の flashLoan（手数料なし）で包んだ native を借りる → route の順に交換する → 返す → 残りを owner へ。
/// 1 回の最大損失の保証（guarantor: flashloan_revert）：元手は借りた分だけ。戻りが足りない・利益が minProfit 未満なら全体を取り消し、
///   失うのはガス代だけ。途中のトークンは次の段に全部渡すので手元に残らない。利益は包んだ native そのもので数える。
/// 呼べるのは owner だけ。コールバックは、自分が始めた取引の中で、いま呼んでいる相手からだけ受け付ける。
/// owner・morpho・weth はストレージ（slot 0・1・2）。デプロイ前に state override で仮のアドレスに置いて試算できる。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IMorphoFlash {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}

interface IV3Pool {
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1);
}

interface IPair {
    function getReserves() external view returns (uint112, uint112, uint32);
    function swap(uint256 amount0Out, uint256 amount1Out, address to, bytes calldata data) external;
}

/// TCROW のペアは運営の窓口からしか交換できない（caller is not verified）ので、相手と同じく、誰でも呼べる公開の窓口（手数料 1%）を通す。
/// 引数の形は相手の取引 0xef22ce79… の実行の記録（0xf334ebdb）から写した。
struct GateSwap {
    address tokenIn;
    address tokenOut;
    address to;
    uint256 amountIn;
    uint256 dexId;
    bytes data;
    uint256 a;
    uint256 b;
    uint256 c;
}

/// kind：0 = Uniswap v3 型、3 = Uniswap v2 型のペア、5 = 公開の窓口（pool は窓口。feeBps は窓口が先に引く手数料）。feeBps は v2 型の手数料（1 万分の 1。手数料の無いペアは 0）
struct Hop {
    address pool;
    uint8 kind;
    uint16 feeBps;
    address tokenOut;
}

contract PoolGapArb {
    address public owner; // slot 0
    address public morpho; // slot 1
    address public weth; // slot 2：包んだ native
    uint256 private active; // slot 3：実行中だけ 1
    address private curPool; // slot 4：いま swap を呼んでいる v3 のプール
    address private curTokenIn; // slot 5

    uint160 private constant MIN_SQRT = 4295128740;
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341;

    event Taken(uint256 borrowed, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadRoute();
    error NotEnoughProfit(uint256 got, uint256 need);
    error RepayShort(uint256 got, uint256 need);
    error TokenCallFailed();
    error GateFailed(bytes reason);

    constructor(address owner_, address morpho_, address weth_) {
        owner = owner_;
        morpho = morpho_;
        weth = weth_;
    }

    /// 包んだ native を amount 借りて route を 1 周する。利益が 0 か minProfit 未満なら取り消す。
    function take(uint256 amount, Hop[] calldata route, uint256 minProfit) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        address w = weth;
        if (amount == 0 || route.length < 2 || route.length > 4 || route[route.length - 1].tokenOut != w) revert BadRoute();
        active = 1;
        uint256 before = IERC20(w).balanceOf(address(this));
        IMorphoFlash(morpho).flashLoan(w, amount, abi.encode(before, route));
        active = 0;
        uint256 afterBal = IERC20(w).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit == 0 || profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        _transfer(w, owner, afterBal);
        emit Taken(amount, profit);
    }

    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external {
        if (msg.sender != morpho || active != 1) revert BadCallback();
        (uint256 before, Hop[] memory route) = abi.decode(data, (uint256, Hop[]));
        address w = weth;
        address tokenIn = w;
        uint256 amt = assets;
        for (uint256 i = 0; i < route.length; i++) {
            amt = _swap(route[i], tokenIn, amt);
            tokenIn = route[i].tokenOut;
        }
        uint256 got = IERC20(w).balanceOf(address(this));
        if (got < before + assets) revert RepayShort(got, before + assets);
        _approve(w, morpho, assets);
    }

    /// 1 段の交換。戻り値は実際に増えた量（受け取りで減るトークンでも、次の段に渡す量を間違えない）。
    function _swap(Hop memory h, address tokenIn, uint256 amountIn) private returns (uint256) {
        if (amountIn == 0 || h.tokenOut == tokenIn || h.feeBps >= 10000) revert BadRoute();
        uint256 b0 = IERC20(h.tokenOut).balanceOf(address(this));
        bool zeroForOne = tokenIn < h.tokenOut;
        if (h.kind == 0) {
            curPool = h.pool;
            curTokenIn = tokenIn;
            IV3Pool(h.pool).swap(address(this), zeroForOne, int256(amountIn), zeroForOne ? MIN_SQRT : MAX_SQRT, "");
            curPool = address(0);
            curTokenIn = address(0);
        } else if (h.kind == 3) {
            (uint112 r0, uint112 r1,) = IPair(h.pool).getReserves();
            (uint256 rIn, uint256 rOut) = zeroForOne ? (uint256(r0), uint256(r1)) : (uint256(r1), uint256(r0));
            _transfer(tokenIn, h.pool, amountIn);
            uint256 x = (IERC20(tokenIn).balanceOf(h.pool) - rIn) * (10000 - h.feeBps);
            uint256 out = x * rOut / (rIn * 10000 + x);
            IPair(h.pool).swap(zeroForOne ? 0 : out, zeroForOne ? out : 0, address(this), "");
        } else if (h.kind == 5) {
            address[] memory path = new address[](2);
            (path[0], path[1]) = (tokenIn, h.tokenOut);
            uint256 inner = amountIn - amountIn * h.feeBps / 10000;
            bytes memory data = abi.encodeWithSelector(0x38ed1739, inner, uint256(0), path, h.pool, block.timestamp);
            _approve(tokenIn, h.pool, amountIn);
            (bool ok, bytes memory ret) = h.pool.call(
                abi.encodeWithSelector(0xf334ebdb, GateSwap(tokenIn, h.tokenOut, address(this), amountIn, 39, data, 0, 0, 1))
            );
            if (!ok) revert GateFailed(ret);
            _approve(tokenIn, h.pool, 0);
        } else {
            revert BadRoute();
        }
        return IERC20(h.tokenOut).balanceOf(address(this)) - b0;
    }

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
