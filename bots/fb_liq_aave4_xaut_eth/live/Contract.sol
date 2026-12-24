// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Aave V4 の Spoke の清算を 1 つのトランザクションで行う契約（bots/fb_liq_aave4_op、2026-12-23 builder-pc）。
/// まねた相手：Optimism の 0x65689d973c483cc37bfefeb5365ce950cd7a1cfc（証拠の取引 0xba188593…64e0：Morpho Blue のフラッシュローン →
///   Spoke の清算 → liquidETH を Uniswap v4 で WETH → Uniswap v3 で USDC → 返す。+38.70 USDC）と
///   0xa8fcef0f8959befccd10060df57e51fad3fb44cc（証拠の取引 0x8f492590…e955：weETH を Uniswap v4 で wstETH → Curve で ETH → USDC。+291.28 USDC）。
/// 安全の作りは bots/fb_liq_aave3_avax/live/Contract.sol（AaveForkLiquidator）を写し、清算の入口（番号で指す）・Uniswap v4・Curve・Velodrome の売り方・
/// 「渡した分が全部売れていなければ取り消し」を足した。
/// 流れ：
///   1. 借入の資産を借りる（src 0 = Morpho Blue の flashLoan・手数料なし、src 3 = Aave v3 の Pool の flashLoanSimple・手数料あり）
///   2. spoke.liquidationCall(担保の番号, 借入の番号, 借り手, 量, false) → 担保の資産を受け取る（量が多すぎれば Spoke が要る分だけ引き取る）
///   3. ルート（最大 4 段、プール直）で借入の資産に替える
///   4. 借りた分（＋手数料）を返す → 残りが利益。minProfit 未満なら全体がリバート。利益はその取引の中で owner へ
/// 1 回の最大損失の保証（guarantor: atomic_revert）：利益不足・換金不足・売り残し・清算の失敗はどれもリバートし、失うのはガス代だけ。
/// 呼べるのは owner だけ。貸し手・プールのコールバックは、自分が始めた清算の中で、いま呼んでいる相手からだけ受け付ける。
/// owner〜weth はストレージ（slot 0〜5）。デプロイ前に state override で仮のアドレスに置いて試算できる。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IWETH {
    function deposit() external payable;
    function withdraw(uint256) external;
}

/// getReserve の戻りの並び（12-23 に Optimism の Spoke で読んだ 7 語）。使うのは 1 語目（トークン）だけ。
struct Reserve {
    address underlying;
    address hub;
    uint256 assetId;
    uint256 decimals;
    uint256 collateralRisk;
    uint256 flags;
    uint256 dynamicConfigKey;
}

interface ISpoke {
    function getReserve(uint256 reserveId) external view returns (Reserve memory);
    function liquidationCall(uint256 collateralId, uint256 debtId, address user, uint256 debtToCover, bool receiveShares) external;
}

interface IAaveV3 {
    function flashLoanSimple(address receiver, address asset, uint256 amount, bytes calldata params, uint16 referralCode)
        external;
}

interface IMorphoFlash {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}

interface ICLPool {
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1);
}

interface IVeloPair {
    function getAmountOut(uint256 amountIn, address tokenIn) external view returns (uint256);
    function swap(uint256 amount0Out, uint256 amount1Out, address to, bytes calldata data) external;
}

interface ICurve {
    function exchange(int128 i, int128 j, uint256 dx, uint256 minDy) external payable returns (uint256);
}

struct PoolKey {
    address currency0;
    address currency1;
    uint24 fee;
    int24 tickSpacing;
    address hooks;
}

struct SwapParams {
    bool zeroForOne;
    int256 amountSpecified;
    uint160 sqrtPriceLimitX96;
}

interface IPoolManager {
    function unlock(bytes calldata data) external returns (bytes memory);
    function swap(PoolKey memory key, SwapParams memory params, bytes calldata hookData) external returns (int256);
    function sync(address currency) external;
    function settle() external payable returns (uint256);
    function take(address currency, address to, uint256 amount) external;
}

/// ルートの 1 段：pool に tokenIn を渡して tokenOut を受け取る。kind と x：
///   0 = 集中流動性（Uniswap v3 型の swap）。x は使わない
///   1 = Uniswap v4（pool は使わず、決めた PoolManager だけ。hooks は 0 だけ）。x = 手数料 << 32 | 刻み << 8 | （WETH の側が native なら 1）
///   2 = Curve（int128 の exchange）。x = i << 8 | j。受け取りが native なら WETH に包む
///   3 = Velodrome v2 型のペア（getAmountOut で量を読む）。x は使わない
struct Hop {
    address pool;
    uint8 kind;
    address tokenOut;
    uint256 x;
}

contract AaveV4Liquidator {
    address public owner; // slot 0
    address public spoke; // slot 1：Aave V4 の Spoke
    address public morpho; // slot 2：Morpho Blue
    address public aave; // slot 3：Aave v3 の Pool（フラッシュローンを借りるだけ）
    address public manager; // slot 4：Uniswap v4 の PoolManager
    address public weth; // slot 5
    uint256 private active; // slot 6：liquidate の実行中だけ 1
    address private curPool; // slot 7：いま swap を呼んでいるプール
    address private curTokenIn; // slot 8：そのプールに払うトークン

    uint160 private constant MIN_SQRT = 4295128740; // TickMath.MIN_SQRT_RATIO + 1
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341; // MAX_SQRT_RATIO - 1

    event Liquidated(address indexed user, address collateral, address debt, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadSource();
    error NotEnoughProfit(uint256 got, uint256 need);
    error SwapShort(uint256 got, uint256 need);
    error Unsold(address token, uint256 left);
    error BadRoute();
    error TokenCallFailed();

    constructor(address owner_, address spoke_, address morpho_, address aave_, address manager_, address weth_) {
        owner = owner_;
        spoke = spoke_;
        morpho = morpho_;
        aave = aave_;
        manager = manager_;
        weth = weth_;
    }

    /// WETH をほどく時と、プールが native を渡す時だけ使う。
    receive() external payable {}

    /// 清算を 1 回。route は担保の資産 → 借入の資産（同じ資産なら空）。利益（借入の資産の増分）が minProfit 未満ならリバート。
    function liquidate(
        uint8 src,
        uint256 collateralId,
        uint256 debtId,
        address user,
        uint256 debtToCover,
        Hop[] calldata route,
        uint256 minProfit
    ) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (route.length > 4) revert BadRoute();
        address collateral = _token(collateralId);
        address debt = _token(debtId);
        if (route.length == 0 ? collateral != debt : route[route.length - 1].tokenOut != debt) revert BadRoute();
        active = 1;
        uint256 before = IERC20(debt).balanceOf(address(this));
        _borrow(src, debt, debtToCover, abi.encode(collateralId, debtId, user, route));
        uint256 afterBal = IERC20(debt).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        active = 0;
        if (afterBal > 0) _transfer(debt, owner, afterBal);
        emit Liquidated(user, collateral, debt, profit);
    }

    /// 番号 → トークン（Spoke に聞く。番号とトークンの食い違いで売り残すことが無いように、引数では受け取らない）
    function _token(uint256 id) private view returns (address) {
        return ISpoke(spoke).getReserve(id).underlying;
    }

    function _borrow(uint8 src, address debt, uint256 amount, bytes memory data) private {
        if (src == 0) {
            if (morpho == address(0)) revert BadSource();
            IMorphoFlash(morpho).flashLoan(debt, amount, data);
        } else if (src == 3) {
            if (aave == address(0)) revert BadSource();
            IAaveV3(aave).flashLoanSimple(address(this), debt, amount, data, 0);
        } else {
            revert BadSource();
        }
    }

    /// Morpho Blue のフラッシュローンのコールバック。返済は Morpho が引き取る（承認する）。
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external {
        if (msg.sender != morpho || active != 1) revert BadCallback();
        address debt = _run(assets, assets, data);
        _approve(debt, morpho, assets);
    }

    /// Aave v3 の Pool のフラッシュローン（flashLoanSimple）のコールバック。返済は Pool が引き取る。
    function executeOperation(address asset, uint256 amount, uint256 premium, address initiator, bytes calldata params)
        external
        returns (bool)
    {
        if (msg.sender != aave || initiator != address(this) || active != 1) revert BadCallback();
        address debt = _run(amount, amount + premium, params);
        if (debt != asset) revert BadCallback();
        _approve(asset, aave, amount + premium);
        return true;
    }

    /// 清算して、受け取った担保を借入の資産に替える。手元の借入の資産が owe に届かなければリバート。
    function _run(uint256 amount, uint256 owe, bytes memory data) private returns (address debt) {
        uint256 collateralId;
        uint256 debtId;
        address user;
        Hop[] memory route;
        (collateralId, debtId, user, route) = abi.decode(data, (uint256, uint256, address, Hop[]));
        address tokenIn = _token(collateralId);
        debt = _token(debtId);
        uint256 amt = IERC20(tokenIn).balanceOf(address(this));
        _approve(debt, spoke, amount);
        ISpoke(spoke).liquidationCall(collateralId, debtId, user, amount, false);
        _approve(debt, spoke, 0);
        if (route.length > 0) {
            amt = IERC20(tokenIn).balanceOf(address(this)) - amt; // 今回受け取った担保だけ
            for (uint256 i = 0; i < route.length; i++) {
                amt = _swap(route[i], tokenIn, amt);
                tokenIn = route[i].tokenOut;
            }
        }
        uint256 have = IERC20(debt).balanceOf(address(this));
        if (have < owe) revert SwapShort(have, owe);
    }

    function _swap(Hop memory h, address tokenIn, uint256 amountIn) private returns (uint256 out) {
        if (amountIn == 0 || h.tokenOut == tokenIn) revert BadRoute();
        uint256 in0 = IERC20(tokenIn).balanceOf(address(this));
        uint256 out0 = IERC20(h.tokenOut).balanceOf(address(this));
        bool zeroForOne = tokenIn < h.tokenOut; // token0 はアドレスの小さい方
        if (h.kind == 0) {
            curPool = h.pool;
            curTokenIn = tokenIn;
            ICLPool(h.pool).swap(address(this), zeroForOne, int256(amountIn), zeroForOne ? MIN_SQRT : MAX_SQRT, "");
            curPool = address(0);
            curTokenIn = address(0);
        } else if (h.kind == 1) {
            curPool = manager;
            IPoolManager(manager).unlock(abi.encode(h, tokenIn, amountIn));
            curPool = address(0);
        } else if (h.kind == 2) {
            _approve(tokenIn, h.pool, amountIn);
            ICurve(h.pool).exchange(int128(uint128((h.x >> 8) & 0xff)), int128(uint128(h.x & 0xff)), amountIn, 0);
            _approve(tokenIn, h.pool, 0);
            if (h.tokenOut == weth && address(this).balance > 0) IWETH(weth).deposit{value: address(this).balance}();
        } else if (h.kind == 3) {
            out = IVeloPair(h.pool).getAmountOut(amountIn, tokenIn);
            _transfer(tokenIn, h.pool, amountIn);
            IVeloPair(h.pool).swap(zeroForOne ? 0 : out, zeroForOne ? out : 0, address(this), "");
        } else {
            revert BadRoute();
        }
        // 流動性の端に当たって売り残したものは手元に残さない（全体を取り消す）
        uint256 left = IERC20(tokenIn).balanceOf(address(this)) + amountIn;
        if (left > in0) revert Unsold(tokenIn, left - in0);
        out = IERC20(h.tokenOut).balanceOf(address(this)) - out0;
    }

    /// Uniswap v4 の PoolManager のコールバック：1 段分だけ売って、払って、受け取る。
    function unlockCallback(bytes calldata data) external returns (bytes memory) {
        if (msg.sender != manager || curPool != manager || active != 1) revert BadCallback();
        (Hop memory h, address tokenIn, uint256 amountIn) = abi.decode(data, (Hop, address, uint256));
        bool native = h.x & 1 == 1;
        address cIn = native && tokenIn == weth ? address(0) : tokenIn;
        address cOut = native && h.tokenOut == weth ? address(0) : h.tokenOut;
        bool up = cIn < cOut;
        int256 d = IPoolManager(msg.sender).swap(
            PoolKey(up ? cIn : cOut, up ? cOut : cIn, uint24(h.x >> 32), int24(uint24(h.x >> 8)), address(0)),
            SwapParams(up, -int256(amountIn), up ? MIN_SQRT : MAX_SQRT),
            ""
        );
        (int128 dIn, int128 dOut) = up ? (int128(d >> 128), int128(d)) : (int128(d), int128(d >> 128));
        if (dIn >= 0 || dOut <= 0) revert BadRoute();
        uint256 pay = uint256(uint128(-dIn));
        if (cIn == address(0)) {
            IWETH(weth).withdraw(pay);
            IPoolManager(msg.sender).settle{value: pay}();
        } else {
            IPoolManager(msg.sender).sync(cIn);
            _transfer(cIn, msg.sender, pay);
            IPoolManager(msg.sender).settle();
        }
        uint256 got = uint256(uint128(dOut));
        IPoolManager(msg.sender).take(cOut, address(this), got);
        if (cOut == address(0)) IWETH(weth).deposit{value: got}();
        return "";
    }

    /// 集中流動性プールのコールバック：いま呼んでいるプールにだけ、渡すと決めたトークンを、求められた量だけ払う。
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curTokenIn == address(0) || active != 1) revert BadCallback();
        uint256 pay = amount0Delta > 0 ? uint256(amount0Delta) : uint256(amount1Delta);
        _transfer(curTokenIn, msg.sender, pay);
    }

    /// 契約に残ったトークンを owner に戻す（owner だけ）。token が 0 なら native を WETH に包んで戻す。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        if (token == address(0)) {
            IWETH(weth).deposit{value: amount}();
            token = weth;
        }
        _transfer(token, owner, amount);
    }

    // USDT のように bool を返さないトークンにも対応する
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
