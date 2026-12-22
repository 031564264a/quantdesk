// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Aave v2 型（Moola、Celo）の清算を 1 つのトランザクションで行う契約（bots/fb_liq_moola_celo、2026-12-22）。未デプロイ（paper の試算だけに使う）。
/// 中身は bots/fb_liq_aave2_avax/live/Contract.sol に、bots/fb_liq_euler_arb_0a1e/live/Contract.sol の Curve の換金（kind 5）を足したもの。
/// まねた相手：Celo の清算人の契約 0xd66b0b8eb56d7cdd7a87adf218bb690e01b2c413（証拠 0x2ce406fd…37cb、残った額 172 USDm）。
/// 流れ：Aave v3 の Pool から借りる（src 3）→ pool.liquidationCall → 担保をプール直で換金（最大 3 段）→ 返す → 残りを owner へ。
/// 12-23：担保を 2 本の道に分けて売れるようにした（相手と同じ。相手は CELO の 2 割ほどを WETH 経由で売る）。route2 が空なら今までどおり 1 本。
/// 12-23：残った USDm は、同じ取引の中で Curve で USDT に替えてから owner へ送る（USDm は送る係の「換金できるお金」の一覧に無い）。98% を割れば全部取り消す。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：利益不足・換金不足・清算の失敗はどれもリバートし、失うのはガス代だけ。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
    function decimals() external view returns (uint8);
}

interface ILendingPool {
    function liquidationCall(address collateralAsset, address debtAsset, address user, uint256 debtToCover, bool receiveAToken)
        external;
    function flashLoanSimple(address receiver, address asset, uint256 amount, bytes calldata params, uint16 referralCode)
        external;
}

interface IMorphoFlash {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}

interface IVault {
    function flashLoan(address recipient, address[] memory tokens, uint256[] memory amounts, bytes memory userData) external;
}

/// ルートの 1 段：pool に tokenIn を渡して tokenOut を受け取る。
/// kind は MorphoLiquidator v2 と同じ番号（0 = 集中流動性（Uniswap v3 型）、3 = Uniswap v2 型のペア（手数料 0.3%））。
struct Hop {
    address pool;
    uint8 kind;
    address tokenOut;
}

/// 担保の売り方：route で全部。route2 があれば担保の bps2 / 10000 を route2、残りを route で売る（どちらも最後は借入の資産）。
struct Paths {
    Hop[] route;
    Hop[] route2;
    uint16 bps2;
}

interface ICLPool {
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1);
}

interface IUniV2Pair {
    function getReserves() external view returns (uint112, uint112, uint32);
    function swap(uint256 amount0Out, uint256 amount1Out, address to, bytes calldata data) external;
}

interface ICurvePool {
    function coins(uint256 i) external view returns (address);
    function exchange(int128 i, int128 j, uint256 dx, uint256 minDy) external;
}

/// Mento の中継（relay() は誰でも呼べる）と、その元の Chainlink の口（latestRoundData の 4 番目が更新の時刻）。
struct Refresh {
    address feed;
    uint256 minUpdatedAt;
    address relayer;
}

interface IFeed {
    function latestRoundData() external view returns (uint80, int256, uint256, uint256, uint80);
}

interface IRelayer {
    function relay() external;
}

contract AaveForkLiquidator {
    address public owner; // slot 0
    address public pool; // slot 1：貸し出しプール（Aave 型）
    address public morpho; // slot 2：Morpho Blue（無いチェーンは 0）
    address public vault; // slot 3：Balancer v2 の Vault（無いチェーンは 0）
    uint256 private active; // slot 4：liquidate の実行中だけ 1
    address private curPool; // slot 5：いま swap を呼んでいる集中流動性プール
    address private curTokenIn; // slot 6：そのプールに払うトークン
    address public aave; // slot 7：別の Aave v3 の Pool（フラッシュローンを借りるだけ。無いチェーンは 0）
    address public cashPool; // slot 8：利益を換金する Curve 型のプール（0 なら替えない）
    address public cashFrom; // slot 9：この通貨で残った利益だけを替える（USDm）
    address public cashTo; // slot 10：替えた先（USDT。どちらも 1 ドルの通貨）

    uint160 private constant MIN_SQRT = 4295128740; // TickMath.MIN_SQRT_RATIO + 1
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341; // MAX_SQRT_RATIO - 1

    event Liquidated(address indexed user, address collateral, address debt, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadSource();
    error NotEnoughProfit(uint256 got, uint256 need);
    error SwapShort(uint256 got, uint256 need);
    error BadRoute();
    error TokenCallFailed();
    error NotUpdatedYet();

    constructor(
        address owner_,
        address pool_,
        address morpho_,
        address vault_,
        address aave_,
        address cashPool_,
        address cashFrom_,
        address cashTo_
    ) {
        owner = owner_;
        pool = pool_;
        morpho = morpho_;
        vault = vault_;
        aave = aave_;
        cashPool = cashPool_;
        cashFrom = cashFrom_;
        cashTo = cashTo_;
    }

    /// 清算を 1 回。paths の道は担保の資産 → 借入の資産（同じ資産なら空）。利益（借入の資産の増分）が minProfit 未満ならリバート。
    function liquidate(
        uint8 src,
        address collateral,
        address debt,
        address user,
        uint256 debtToCover,
        Paths calldata paths,
        uint256 minProfit
    ) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        profit = _liquidate(src, collateral, debt, user, debtToCover, paths, minProfit);
    }

    /// 値段の更新のすぐ後ろに並ぶ入口（12-22。大口の勝者 4 人と同じ並び：relay() → 清算 → 換金）。
    /// Chainlink の更新がまだなら先頭で取り消す（ガスを少なく）。relay() の失敗（もう新しい値段になっている）は無視して清算に進む。
    function liquidateAfterRelay(
        Refresh calldata r,
        uint8 src,
        address collateral,
        address debt,
        address user,
        uint256 debtToCover,
        Paths calldata paths,
        uint256 minProfit
    ) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        (,,, uint256 updatedAt,) = IFeed(r.feed).latestRoundData();
        if (updatedAt < r.minUpdatedAt) revert NotUpdatedYet();
        try IRelayer(r.relayer).relay() {} catch {}
        profit = _liquidate(src, collateral, debt, user, debtToCover, paths, minProfit);
    }

    function _liquidate(
        uint8 src,
        address collateral,
        address debt,
        address user,
        uint256 debtToCover,
        Paths calldata paths,
        uint256 minProfit
    ) private returns (uint256 profit) {
        _checkPaths(paths, collateral, debt);
        active = 1;
        uint256 before = IERC20(debt).balanceOf(address(this));
        bytes memory data = abi.encode(collateral, debt, user, paths);
        if (src == 0) {
            if (morpho == address(0)) revert BadSource();
            IMorphoFlash(morpho).flashLoan(debt, debtToCover, data);
        } else if (src == 1) {
            if (vault == address(0)) revert BadSource();
            address[] memory tokens = new address[](1);
            uint256[] memory amounts = new uint256[](1);
            tokens[0] = debt;
            amounts[0] = debtToCover;
            IVault(vault).flashLoan(address(this), tokens, amounts, data);
        } else if (src == 2) {
            ILendingPool(pool).flashLoanSimple(address(this), debt, debtToCover, data, 0);
        } else if (src == 3) {
            if (aave == address(0)) revert BadSource();
            ILendingPool(aave).flashLoanSimple(address(this), debt, debtToCover, data, 0);
        } else {
            revert BadSource();
        }
        uint256 afterBal = IERC20(debt).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        address paid = debt;
        if (debt == cashFrom && cashPool != address(0) && afterBal > 0) {
            paid = cashTo;
            uint256 got = _swap(Hop(cashPool, 5, cashTo), debt, afterBal);
            uint256 same = got * 10 ** IERC20(debt).decimals() / 10 ** IERC20(cashTo).decimals(); // 桁を借入の資産にそろえる
            if (same * 100 < afterBal * 98) revert SwapShort(same, afterBal * 98 / 100);
            profit = profit * same / afterBal; // 替えた後に残る分で数える
        }
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        active = 0;
        uint256 left = IERC20(paid).balanceOf(address(this));
        if (left > 0) _transfer(paid, owner, left);
        emit Liquidated(user, collateral, debt, profit);
    }

    /// 道の形を借りる前に確かめる：各 3 段まで、最後は借入の資産。2 本のときは分ける割合が 0 と全部の間。
    function _checkPaths(Paths calldata p, address collateral, address debt) private pure {
        uint256 n = p.route.length;
        uint256 m = p.route2.length;
        if (n > 3 || m > 3) revert BadRoute();
        if (n == 0 ? collateral != debt : p.route[n - 1].tokenOut != debt) revert BadRoute();
        if (m == 0) {
            if (p.bps2 != 0) revert BadRoute();
        } else if (n == 0 || p.bps2 == 0 || p.bps2 >= 10000 || p.route2[m - 1].tokenOut != debt) {
            revert BadRoute();
        }
    }

    /// Morpho Blue のフラッシュローンのコールバック。返済は Morpho が引き取る（承認する）。
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external {
        if (msg.sender != morpho || active != 1) revert BadCallback();
        address debt = _run(assets, assets, data);
        _approve(debt, morpho, assets);
    }

    /// Balancer v2 の Vault のフラッシュローンのコールバック。返済は Vault に送る。
    function receiveFlashLoan(address[] memory tokens, uint256[] memory amounts, uint256[] memory feeAmounts, bytes memory userData)
        external
    {
        if (msg.sender != vault || active != 1 || tokens.length != 1) revert BadCallback();
        uint256 owe = amounts[0] + feeAmounts[0];
        address debt = _run(amounts[0], owe, userData);
        if (debt != tokens[0]) revert BadCallback();
        _transfer(debt, vault, owe);
    }

    /// 貸し出しプール自身か、別の Aave v3 の Pool のフラッシュローン（flashLoanSimple）のコールバック。返済は貸した側が引き取る。
    function executeOperation(address asset, uint256 amount, uint256 premium, address initiator, bytes calldata params)
        external
        returns (bool)
    {
        if ((msg.sender != pool && msg.sender != aave) || initiator != address(this) || active != 1) revert BadCallback();
        address debt = _run(amount, amount + premium, params);
        if (debt != asset) revert BadCallback();
        _approve(asset, msg.sender, amount + premium);
        return true;
    }

    /// 清算して担保を借入の資産に替える。手元の借入の資産が owe に届かなければリバート。
    function _run(uint256 amount, uint256 owe, bytes memory data) private returns (address debt) {
        address collateral;
        address user;
        Paths memory p;
        (collateral, debt, user, p) = abi.decode(data, (address, address, address, Paths));
        _approve(debt, pool, amount);
        ILendingPool(pool).liquidationCall(collateral, debt, user, amount, false);
        _approve(debt, pool, 0);
        if (p.route.length > 0) {
            uint256 all = IERC20(collateral).balanceOf(address(this));
            uint256 part2 = all * p.bps2 / 10000; // 1 本のときは 0
            if (part2 > 0) _sell(p.route2, collateral, part2);
            _sell(p.route, collateral, all - part2); // 端数はこちら。担保は残らない
        }
        uint256 have = IERC20(debt).balanceOf(address(this));
        if (have < owe) revert SwapShort(have, owe);
    }

    /// amt の tokenIn を道の順に売る。
    function _sell(Hop[] memory route, address tokenIn, uint256 amt) private {
        for (uint256 i = 0; i < route.length; i++) {
            amt = _swap(route[i], tokenIn, amt);
            tokenIn = route[i].tokenOut;
        }
    }

    function _swap(Hop memory h, address tokenIn, uint256 amountIn) private returns (uint256 out) {
        if (amountIn == 0 || h.tokenOut == tokenIn) revert BadRoute();
        uint256 b0 = IERC20(h.tokenOut).balanceOf(address(this));
        bool zeroForOne = tokenIn < h.tokenOut; // token0 はアドレスの小さい方
        if (h.kind == 0) {
            curPool = h.pool;
            curTokenIn = tokenIn;
            ICLPool(h.pool).swap(address(this), zeroForOne, int256(amountIn), zeroForOne ? MIN_SQRT : MAX_SQRT, "");
            curPool = address(0);
            curTokenIn = address(0);
        } else if (h.kind == 3) {
            (uint112 r0, uint112 r1,) = IUniV2Pair(h.pool).getReserves();
            (uint256 rIn, uint256 rOut) = zeroForOne ? (uint256(r0), uint256(r1)) : (uint256(r1), uint256(r0));
            uint256 x = amountIn * 997;
            out = x * rOut / (rIn * 1000 + x);
            _transfer(tokenIn, h.pool, amountIn);
            (uint256 o0, uint256 o1) = zeroForOne ? (uint256(0), out) : (out, uint256(0));
            IUniV2Pair(h.pool).swap(o0, o1, address(this), "");
        } else if (h.kind == 5) {
            (int128 i, int128 j) = _curveIndex(h.pool, tokenIn, h.tokenOut);
            _approve(tokenIn, h.pool, amountIn);
            ICurvePool(h.pool).exchange(i, j, amountIn, 0); // 下限は最後の SwapShort・NotEnoughProfit が守る
            _approve(tokenIn, h.pool, 0);
        } else {
            revert BadRoute();
        }
        out = IERC20(h.tokenOut).balanceOf(address(this)) - b0;
    }

    /// Curve のプールの中で tokenIn・tokenOut が何番目か（最大 4 通貨）。どちらかが無ければリバート。
    function _curveIndex(address pool, address tokenIn, address tokenOut) private view returns (int128 i, int128 j) {
        i = -1;
        j = -1;
        for (uint256 k = 0; k < 4; k++) {
            try ICurvePool(pool).coins(k) returns (address c) {
                if (c == tokenIn) i = int128(int256(k));
                if (c == tokenOut) j = int128(int256(k));
            } catch {
                break;
            }
        }
        if (i < 0 || j < 0) revert BadRoute();
    }

    /// 集中流動性プールのコールバック：いま呼んでいるプールにだけ、渡すと決めたトークンを、求められた量だけ払う。
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();
        uint256 pay = amount0Delta > 0 ? uint256(amount0Delta) : uint256(amount1Delta);
        _transfer(curTokenIn, msg.sender, pay);
    }

    /// 契約に残ったトークンを owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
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
