// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Morpho Blue の「早期清算」（PreLiquidation：ふつうの清算の線の少し手前で、本人が許した契約だけが一部を清算できる）を
/// 元手なしの 1 取引で行う契約（bots/fb_liq_morphopre_*、2026-12-23）。
/// 流れ：PreLiquidation.preLiquidate → 担保がこの契約に届き onPreLiquidate → 担保をプール直で借入の通貨に売る →
///   PreLiquidation が返済額を引き取る → 残り（利益）を owner へ。元手もフラッシュローンも要らない（Morpho の repay のコールバックの中で動く）。
/// 返してよい上限は値段で変わる（割れが深いほど大きい）。だから渡された maxShares を、その場で計算した上限に切り下げる。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：換金不足・売り残し・minProfit 未満は全体を取り消し、失うのはガス代だけ。
/// 呼べるのは owner だけ。相手の契約は、公式の工場が作ったものだけ。コールバックは、自分が始めた清算の中で、いま呼んでいる相手からだけ受ける。
/// owner・morpho・factory はストレージ（slot 0〜2）。デプロイ前に state override で試算できる。まだどこにもデプロイしていない。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

struct MarketParams {
    address loanToken;
    address collateralToken;
    address oracle;
    address irm;
    uint256 lltv;
}

struct PreParams {
    uint256 preLltv;
    uint256 preLCF1;
    uint256 preLCF2;
    uint256 preLIF1;
    uint256 preLIF2;
    address oracle;
}

/// ルートの 1 段：pool に tokenIn を渡して tokenOut を受け取る。
struct Hop {
    address pool;
    uint8 kind; // 0 = 集中流動性（uniswapV3SwapCallback）、1 = Aerodrome の旧プール、3 = Uniswap v2 のペア
    address tokenOut;
}

interface IFactory {
    function isPreLiquidation(address) external view returns (bool);
}

interface IPreLiquidation {
    function marketParams() external view returns (MarketParams memory);
    function preLiquidationParams() external view returns (PreParams memory);
    function preLiquidate(address borrower, uint256 seizedAssets, uint256 repaidShares, bytes calldata data)
        external
        returns (uint256, uint256);
}

interface IMorpho {
    function accrueInterest(MarketParams memory marketParams) external;
    function position(bytes32 id, address user) external view returns (uint256 supplyShares, uint128 borrowShares, uint128 collateral);
    function market(bytes32 id) external view returns (uint128, uint128, uint128, uint128, uint128, uint128);
}

interface IOracle {
    function price() external view returns (uint256);
}

interface ICLPool {
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1);
}

interface IV2Pool {
    function swap(uint256 amount0Out, uint256 amount1Out, address to, bytes calldata data) external;
    function getAmountOut(uint256 amountIn, address tokenIn) external view returns (uint256);
    function getReserves() external view returns (uint112, uint112, uint32);
}

contract PreLiquidator {
    address public owner; // slot 0
    address public morpho; // slot 1
    address public factory; // slot 2
    address private curPre; // slot 3：いま清算している相手の契約（それ以外は 0）
    address private curPool; // slot 4
    address private curTokenIn; // slot 5

    uint160 private constant MIN_SQRT = 4295128740;
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341;
    uint256 private constant WAD = 1e18;

    event Liquidated(address indexed pre, address indexed borrower, uint256 repaidShares, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error NotEnoughProfit(uint256 got, uint256 need);
    error SwapShort(uint256 got, uint256 need);
    error BadRoute();
    error BadTarget();
    error NothingToDo();
    error TokenCallFailed();

    constructor(address owner_, address morpho_, address factory_) {
        owner = owner_;
        morpho = morpho_;
        factory = factory_;
    }

    /// 早期清算を 1 回。返す借金は maxShares と、その時点の上限の小さい方。利益（借入の通貨の増分）が minProfit 未満なら取り消し。
    function liquidate(address pre, address borrower, uint256 maxShares, Hop[] calldata route, uint256 minProfit)
        external
        returns (uint256 profit)
    {
        if (msg.sender != owner) revert NotOwner();
        if (curPre != address(0)) revert Busy();
        if (!IFactory(factory).isPreLiquidation(pre)) revert BadTarget();
        MarketParams memory mp = IPreLiquidation(pre).marketParams();
        if (route.length == 0 || route.length > 3 || route[route.length - 1].tokenOut != mp.loanToken) revert BadRoute();
        IMorpho(morpho).accrueInterest(mp);
        uint256 shares = limitOf(pre, borrower);
        if (shares > maxShares) shares = maxShares;
        if (shares == 0) revert NothingToDo();
        curPre = pre;
        uint256 before = IERC20(mp.loanToken).balanceOf(address(this));
        IPreLiquidation(pre).preLiquidate(borrower, 0, shares, abi.encode(mp.collateralToken, mp.loanToken, route));
        curPre = address(0);
        uint256 afterBal = IERC20(mp.loanToken).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        _approve(mp.loanToken, pre, 0);
        if (afterBal > 0) _transfer(mp.loanToken, owner, afterBal);
        emit Liquidated(pre, borrower, shares, profit);
    }

    /// いま早期清算で返してよい借金（shares）。早期清算の線を割っていない・ふつうの清算の線まで割れているときは 0。
    function limitOf(address pre, address borrower) public view returns (uint256) {
        MarketParams memory mp = IPreLiquidation(pre).marketParams();
        PreParams memory p = IPreLiquidation(pre).preLiquidationParams();
        bytes32 id = keccak256(abi.encode(mp));
        (, uint128 borrowShares, uint128 collateral) = IMorpho(morpho).position(id, borrower);
        (,, uint128 assets, uint128 shares,,) = IMorpho(morpho).market(id);
        uint256 quoted = uint256(collateral) * IOracle(p.oracle).price() / 1e36;
        if (quoted == 0 || borrowShares == 0) return 0;
        uint256 debt = (uint256(borrowShares) * (uint256(assets) + 1) + uint256(shares) + 1e6 - 1) / (uint256(shares) + 1e6);
        if (debt > quoted * mp.lltv / WAD || debt <= quoted * p.preLltv / WAD) return 0;
        uint256 ltv = (debt * WAD + quoted - 1) / quoted;
        uint256 q = (ltv - p.preLltv) * WAD / (mp.lltv - p.preLltv);
        return uint256(borrowShares) * (q * (p.preLCF2 - p.preLCF1) / WAD + p.preLCF1) / WAD;
    }

    /// PreLiquidation のコールバック：担保は受け取り済み。全部売り、返済額だけを承認する（引き取りはこの後）。
    function onPreLiquidate(uint256 repaidAssets, bytes calldata data) external {
        if (msg.sender != curPre || curPre == address(0)) revert BadCallback();
        (address tokenIn, address loan, Hop[] memory route) = abi.decode(data, (address, address, Hop[]));
        uint256 amount = IERC20(tokenIn).balanceOf(address(this));
        for (uint256 i = 0; i < route.length; i++) {
            amount = _swap(route[i], tokenIn, amount);
            tokenIn = route[i].tokenOut;
        }
        uint256 have = IERC20(loan).balanceOf(address(this));
        if (have < repaidAssets) revert SwapShort(have, repaidAssets);
        _approve(loan, msg.sender, repaidAssets);
    }

    function _swap(Hop memory h, address tokenIn, uint256 amountIn) private returns (uint256) {
        if (amountIn == 0 || h.tokenOut == tokenIn) revert BadRoute();
        uint256 b0 = IERC20(h.tokenOut).balanceOf(address(this));
        uint256 in0 = IERC20(tokenIn).balanceOf(address(this));
        bool zeroForOne = tokenIn < h.tokenOut;
        if (h.kind == 0) {
            curPool = h.pool;
            curTokenIn = tokenIn;
            ICLPool(h.pool).swap(address(this), zeroForOne, int256(amountIn), zeroForOne ? MIN_SQRT : MAX_SQRT, "");
            curPool = address(0);
            curTokenIn = address(0);
        } else {
            uint256 out;
            if (h.kind == 1) {
                out = IV2Pool(h.pool).getAmountOut(amountIn, tokenIn);
            } else if (h.kind == 3) {
                (uint112 r0, uint112 r1,) = IV2Pool(h.pool).getReserves();
                (uint256 rIn, uint256 rOut) = zeroForOne ? (uint256(r0), uint256(r1)) : (uint256(r1), uint256(r0));
                out = amountIn * 997 * rOut / (rIn * 1000 + amountIn * 997);
            } else {
                revert BadRoute();
            }
            _transfer(tokenIn, h.pool, amountIn);
            IV2Pool(h.pool).swap(zeroForOne ? 0 : out, zeroForOne ? out : 0, address(this), "");
        }
        // 売り残しがあれば取り消し（換金できないものを手元に残さない）
        uint256 spent = in0 - IERC20(tokenIn).balanceOf(address(this));
        if (spent != amountIn) revert SwapShort(spent, amountIn);
        return IERC20(h.tokenOut).balanceOf(address(this)) - b0;
    }

    /// 集中流動性のコールバック：いま呼んでいるプールにだけ、渡すと決めたトークンを、求められた量だけ払う。
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0) || curPre == address(0)) revert BadCallback();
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
