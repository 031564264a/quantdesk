// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// 循環裁定を 1 つのトランザクションで行う契約（live/bots/arb_cycle_polygon、2026-12-15 23:10 Opus）。
/// 流れ：Aave v3 のフラッシュローンで USDC などを借りる → プールを直接呼んで 2〜3 段で元のトークンに戻す →
///       借りた額＋手数料を返す → 残り（利益）を owner へ。元手は要らない。
/// まねた相手・根拠：bots/ds_arb_paper_polygon（paper：Uniswap v3 と V2 型 DEX の往復、実見積もりで 1 回 +15.0 ドルなど 20 回プラス）。
/// 1 回の最大損失の保証（guarantor: flashloan_revert）：
///   - 返済できなければ Aave がリバート、利益が minProfit に届かなければ NotEnoughProfit でリバート。失うのはガス代だけ。
///   - 呼べるのは owner だけ。Aave のコールバックは自分が始めた借入の中だけ、プールのコールバックは「いま呼んでいるプール」からだけ。
/// プールの種類：0 = 集中流動性（Uniswap v3 など。swap＋uniswapV3SwapCallback）、3 = Uniswap v2 型のペア（0.3%、getReserves）。
/// owner・aave はストレージ（slot 0・1）。デプロイ前に state override で仮のアドレスに置いて試算できる。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IAavePool {
    function flashLoanSimple(address receiver, address asset, uint256 amount, bytes calldata params, uint16 referralCode)
        external;
}

interface ICLPool {
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1);
}

interface IV2Pair {
    function getReserves() external view returns (uint112, uint112, uint32);
    function swap(uint256 amount0Out, uint256 amount1Out, address to, bytes calldata data) external;
}

struct Hop {
    address pool;
    uint8 kind;
    address tokenOut;
}

contract CycleArb {
    address public owner; // slot 0
    address public aave; // slot 1
    uint256 private active; // slot 2
    address private curPool; // slot 3
    address private curTokenIn; // slot 4

    uint160 private constant MIN_SQRT = 4295128740;
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341;

    event Arb(address indexed token, uint256 amountIn, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadRoute();
    error NotEnoughProfit(uint256 got, uint256 need);
    error TokenCallFailed();

    constructor(address owner_, address aave_) {
        owner = owner_;
        aave = aave_;
    }

    /// token を amountIn 借りて route を回す。route の最後の tokenOut は token でなければならない。
    function execute(address token, uint256 amountIn, Hop[] calldata route, uint256 minProfit) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (route.length < 2 || route.length > 3 || route[route.length - 1].tokenOut != token) revert BadRoute();
        active = 1;
        uint256 before = IERC20(token).balanceOf(address(this));
        IAavePool(aave).flashLoanSimple(address(this), token, amountIn, abi.encode(route), 0);
        uint256 afterBal = IERC20(token).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        active = 0;
        if (afterBal > 0) _transfer(token, owner, afterBal);
        emit Arb(token, amountIn, profit);
    }

    /// Aave のコールバック：借りた asset で route を回し、返済額を承認する（足りなければ Aave の transferFrom がリバート）。
    function executeOperation(address asset, uint256 amount, uint256 premium, address initiator, bytes calldata params)
        external
        returns (bool)
    {
        if (msg.sender != aave || initiator != address(this) || active != 1) revert BadCallback();
        Hop[] memory route = abi.decode(params, (Hop[]));
        address tokenIn = asset;
        uint256 amt = amount;
        for (uint256 i = 0; i < route.length; i++) {
            amt = _swap(route[i], tokenIn, amt);
            tokenIn = route[i].tokenOut;
        }
        _approve(asset, aave, amount + premium);
        return true;
    }

    function _swap(Hop memory h, address tokenIn, uint256 amountIn) private returns (uint256) {
        if (amountIn == 0 || h.tokenOut == tokenIn) revert BadRoute();
        uint256 b0 = IERC20(h.tokenOut).balanceOf(address(this));
        bool zeroForOne = tokenIn < h.tokenOut;
        if (h.kind == 0) {
            curPool = h.pool;
            curTokenIn = tokenIn;
            ICLPool(h.pool).swap(address(this), zeroForOne, int256(amountIn), zeroForOne ? MIN_SQRT : MAX_SQRT, "");
            curPool = address(0);
            curTokenIn = address(0);
        } else if (h.kind == 3) {
            (uint112 r0, uint112 r1,) = IV2Pair(h.pool).getReserves();
            (uint256 rIn, uint256 rOut) = zeroForOne ? (uint256(r0), uint256(r1)) : (uint256(r1), uint256(r0));
            uint256 x = amountIn * 997;
            uint256 out = x * rOut / (rIn * 1000 + x);
            _transfer(tokenIn, h.pool, amountIn);
            (uint256 o0, uint256 o1) = zeroForOne ? (uint256(0), out) : (out, uint256(0));
            IV2Pair(h.pool).swap(o0, o1, address(this), "");
        } else {
            revert BadRoute();
        }
        return IERC20(h.tokenOut).balanceOf(address(this)) - b0;
    }

    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();
        uint256 pay = amount0Delta > 0 ? uint256(amount0Delta) : uint256(amount1Delta);
        _transfer(curTokenIn, msg.sender, pay);
    }

    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        _transfer(token, owner, amount);
    }

    function _transfer(address token, address to, uint256 amount) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(0xa9059cbb, to, amount));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }

    function _approve(address token, address spender, uint256 amount) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(0x095ea7b3, spender, 0));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
        (ok, ret) = token.call(abi.encodeWithSelector(0x095ea7b3, spender, amount));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }
}
