// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Fraxtal の dTRINITY dLEND（Aave v3 型、Pool 0xd76c827e…）の清算を 1 つのトランザクションで行う契約（bots/fb_liq_dlend_frax、2026-12-24 earner-pc）。
/// 流れ：
///   1. 借入の通貨 dUSD を、dUSD 自身のフラッシュ発行（ERC-3156、手数料 0・上限なし。12-24 に maxFlashLoan・flashFee で確認）で受け取る
///   2. pool.liquidationCall(担保, dUSD, 借り手, 額, false) → 担保を受け取る
///   3. route（Curve のプールと frxUSD ⇔ sfrxUSD の両替の窓口、最大 4 段）で担保を全部 dUSD に替える
///   4. フラッシュ発行の分を返す（dUSD が自分で引き取って燃やす）→ 残りの dUSD が利益
///   5. exit（最大 3 段）で利益を換金できる通貨（USDC）に替え、同じ取引の中で owner へ
/// 1 回の最大損失の保証（guarantor: atomic_revert）：返済に足りない・利益が minProfit 未満・担保か途中の通貨の売り残しは、どれも全体が取り消し。失うのはガス代だけ。
/// 呼べるのは owner だけ。フラッシュ発行の呼び返しは、自分が始めた清算の中で dUSD からだけ受ける。
/// 始める前から契約にあった残高には触らない（売り残しは「始める前より増えたか」で見る）。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IFlashMint {
    function flashLoan(address receiver, address token, uint256 amount, bytes calldata data) external returns (bool);
}

interface IPool {
    function liquidationCall(address collateralAsset, address debtAsset, address user, uint256 debtToCover, bool receiveAToken) external;
}

interface ICurveI128 {
    function exchange(int128 i, int128 j, uint256 dx, uint256 minDy) external returns (uint256);
}

interface ICurveU256 {
    function exchange(uint256 i, uint256 j, uint256 dx, uint256 minDy) external returns (uint256);
}

interface IVault4626 {
    function deposit(uint256 assets, address receiver) external returns (uint256);
    function redeem(uint256 shares, address receiver, address owner) external returns (uint256);
}

/// kind：0 = 番号が int128 のプール（StableSwap-NG）、1 = 番号が uint256 のプール（Twocrypto・Tricrypto）、
/// 2 = ERC-4626 の窓口に預けて持ち分を受け取る（frxUSD → sfrxUSD）、3 = 持ち分を返して元の通貨を受け取る（sfrxUSD → frxUSD）。2・3 は i・j を使わない
struct Hop {
    address pool;
    uint8 kind;
    uint8 i;
    uint8 j;
    address tokenOut;
}

contract DlendLiquidator {
    address public owner; // slot 0
    address public pool; // slot 1
    address public dusd; // slot 2
    uint256 private active; // slot 3：liquidate の実行中だけ 1

    bytes32 private constant FLASH_OK = keccak256("ERC3156FlashBorrower.onFlashLoan");

    event Liquidated(address indexed user, address collateral, uint256 profit);

    error NotOwner();
    error Busy();
    error BadCallback();
    error BadRoute();
    error SwapShort(uint256 got, uint256 need);
    error NotEnoughProfit(uint256 got, uint256 need);
    error Leftover(address token, uint256 amount);
    error TokenCallFailed();

    constructor(address owner_, address pool_, address dusd_) {
        owner = owner_;
        pool = pool_;
        dusd = dusd_;
    }

    function liquidate(
        address collateral,
        address user,
        uint256 debtToCover,
        Hop[] calldata route,
        Hop[] calldata exit,
        uint256 minProfit
    ) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (route.length > 4 || exit.length > 3) revert BadRoute();
        if (route.length == 0 ? collateral != dusd : route[route.length - 1].tokenOut != dusd) revert BadRoute();
        active = 1;
        uint256 before = IERC20(dusd).balanceOf(address(this));
        IFlashMint(dusd).flashLoan(address(this), dusd, debtToCover, abi.encode(collateral, user, route));
        uint256 afterBal = IERC20(dusd).balanceOf(address(this));
        if (afterBal < before) revert SwapShort(afterBal, before);
        profit = afterBal - before;
        address out = dusd;
        if (exit.length > 0 && profit > 0) {
            profit = _path(dusd, profit, exit);
            out = exit[exit.length - 1].tokenOut;
            if (out == dusd) revert BadRoute();
        }
        if (profit < minProfit || profit == 0) revert NotEnoughProfit(profit, minProfit);
        active = 0;
        _call(out, abi.encodeWithSelector(0xa9059cbb, owner, profit));
        emit Liquidated(user, collateral, profit);
    }

    /// dUSD のフラッシュ発行の呼び返し。返済は dUSD が引き取る（承認する）。
    function onFlashLoan(address initiator, address token, uint256 amount, uint256 fee, bytes calldata data) external returns (bytes32) {
        if (msg.sender != dusd || initiator != address(this) || token != dusd || active != 1) revert BadCallback();
        (address collateral, address user, Hop[] memory route) = abi.decode(data, (address, address, Hop[]));
        uint256 had = IERC20(collateral).balanceOf(address(this));
        _approve(dusd, pool, amount);
        IPool(pool).liquidationCall(collateral, dusd, user, amount, false);
        _approve(dusd, pool, 0);
        if (route.length > 0) _path(collateral, IERC20(collateral).balanceOf(address(this)) - had, route);
        uint256 have = IERC20(dusd).balanceOf(address(this));
        if (have < amount + fee) revert SwapShort(have, amount + fee);
        _approve(dusd, dusd, amount + fee);
        return FLASH_OK;
    }

    /// tokenIn を amount だけ、hops の順に全部替える。受け取った量は残高の差で数え、途中の通貨が残れば取り消す。
    function _path(address tokenIn, uint256 amount, Hop[] memory hops) private returns (uint256) {
        for (uint256 k = 0; k < hops.length; k++) {
            Hop memory h = hops[k];
            if (amount == 0 || h.tokenOut == tokenIn) revert BadRoute();
            uint256 in0 = IERC20(tokenIn).balanceOf(address(this)) - amount;
            uint256 out0 = IERC20(h.tokenOut).balanceOf(address(this));
            _approve(tokenIn, h.pool, amount);
            if (h.kind == 0) ICurveI128(h.pool).exchange(int128(uint128(h.i)), int128(uint128(h.j)), amount, 0);
            else if (h.kind == 1) ICurveU256(h.pool).exchange(h.i, h.j, amount, 0);
            else if (h.kind == 2) IVault4626(h.pool).deposit(amount, address(this));
            else if (h.kind == 3) IVault4626(h.pool).redeem(amount, address(this), address(this));
            else revert BadRoute();
            _approve(tokenIn, h.pool, 0);
            uint256 left = IERC20(tokenIn).balanceOf(address(this));
            if (left != in0) revert Leftover(tokenIn, left);
            amount = IERC20(h.tokenOut).balanceOf(address(this)) - out0;
            tokenIn = h.tokenOut;
        }
        return amount;
    }

    /// 契約に残ったトークンを owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        _call(token, abi.encodeWithSelector(0xa9059cbb, owner, amount));
    }

    function _approve(address token, address spender, uint256 amount) private {
        _call(token, abi.encodeWithSelector(0x095ea7b3, spender, amount));
    }

    // bool を返さないトークンにも対応する
    function _call(address token, bytes memory data) private {
        (bool ok, bytes memory ret) = token.call(data);
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }
}
