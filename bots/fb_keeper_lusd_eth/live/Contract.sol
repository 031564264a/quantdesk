// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Liquity v1（Ethereum、LUSD。担保は ETH）の、割れた Trove の清算を呼び、呼んだ人への報酬（LUSD 200 ＋ 担保の 0.5%）を
/// 同じ取引で換金できるお金（WETH と USDC）にそろえる契約（bots/fb_keeper_lusd_eth、2026-12-25 earner-fable-pc）。
/// まねた相手：Liquity v1 の分家 thUSD の清算の勝者 0xc0ffeebabe5d496b2dde509f9fa189c25cf29671 の
///   0xd0db1c4df95bd13677da400508fdf2513b3f9a6d6e372740ce41970bcf151d63（ブロック 26,568,830。担保の 0.5% ＋ 200 thUSD を受け取り、同じ取引で WETH に。+0.4945 ETH）。
///   同じ関数（TroveManager.liquidate）・同じ報酬の形の本家に当てた。形は bots/fb_keeper_musd_mezo の契約と同じ（プールの売りは Uniswap v3 の呼び返し）。
/// 流れ：
///   1. TroveManager.liquidate(borrower)（公開の清算。健全度 110% 未満の Trove だけ通る）→ LUSD 200（預かり）と native の ETH（担保の 0.5%）が届く
///   2. 届いた ETH を WETH に包む。届いた LUSD を全部、プール（LUSD／USDC など）で売る（払いは呼び返しの中）
///   3. WETH の増分が minWeth、売って得たお金の増分が minOut に届かなければ全体を取り消す。届けば、その取引の中で両方とも owner へ
/// 1 回の最大損失の保証（guarantor: atomic_revert）：元手は使わない・借りない。LUSD が 1 wei でも残る・どちらかの増分が不足なら取り消し（失うのはガス代だけ）。
/// 利益はトークンの残高の増分で数え、オラクルの評価では数えない。呼べるのは owner だけ。呼び返しは、いま呼んでいるプールからだけ。
/// owner・weth はストレージ（slot 0・1）。デプロイ前に state override で仮のアドレスに置いて試算できる。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IWETH {
    function deposit() external payable;
}

interface IPool {
    function token0() external view returns (address);
    function token1() external view returns (address);
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data) external returns (int256, int256);
}

interface ITroveManager {
    function liquidate(address borrower) external;
}

contract LiquityLiquidateKeeper {
    address public owner; // slot 0
    address public weth; // slot 1
    address private curPool; // slot 2：いま swap を呼んでいるプール（実行中だけ 0 でない）
    address private curStable; // slot 3：いま売っているトークン（実行中だけ 0 でない）

    uint160 private constant MIN_SQRT = 4295128739 + 1;
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970342 - 1;

    event Kept(address indexed troveManager, address indexed borrower, uint256 wethGain, address outToken, uint256 outGain, uint256 sold);

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadPlan();
    error NotEnoughProfit(uint256 got, uint256 need);
    error NotEnoughOut(uint256 got, uint256 need);
    error SellShort(uint256 left);
    error TokenCallFailed();

    constructor(address owner_, address weth_) {
        owner = owner_;
        weth = weth_;
    }

    /// 清算で受け取る native の受け口（中身は空）。
    receive() external payable {}

    /// 清算を 1 回呼び、報酬を WETH と、プールのもう片方のトークン（USDC など。WETH のプールは使わない）にそろえる。
    /// WETH の増分が 0 か minWeth 未満、売って得た増分が 0 か minOut 未満なら取り消す。
    function keep(address pool, address troveManager, address stable, address borrower, uint256 minWeth, uint256 minOut)
        external
        returns (uint256 wethGain, uint256 outGain)
    {
        if (msg.sender != owner) revert NotOwner();
        if (curPool != address(0)) revert Busy();
        address w = weth;
        if (pool == address(0) || troveManager == address(0) || stable == w || stable == address(0)) revert BadPlan();
        (bool zeroForOne, address out) = _direction(pool, stable);
        if (out == w) revert BadPlan();
        uint256 wethBefore = IERC20(w).balanceOf(address(this));
        uint256 outBefore = IERC20(out).balanceOf(address(this));
        _liquidateAndWrap(troveManager, borrower, w);
        uint256 sold = _sellAll(pool, stable, zeroForOne);
        uint256 wethAfter = IERC20(w).balanceOf(address(this));
        uint256 outAfter = IERC20(out).balanceOf(address(this));
        wethGain = wethAfter > wethBefore ? wethAfter - wethBefore : 0;
        outGain = outAfter > outBefore ? outAfter - outBefore : 0;
        if (wethGain == 0 || wethGain < minWeth) revert NotEnoughProfit(wethGain, minWeth);
        if (outGain == 0 || outGain < minOut) revert NotEnoughOut(outGain, minOut);
        _transfer(w, owner, wethAfter);
        _transfer(out, owner, outAfter);
        emit Kept(troveManager, borrower, wethGain, out, outGain, sold);
    }

    function _direction(address pool, address stable) private view returns (bool zeroForOne, address out) {
        address t0 = IPool(pool).token0();
        address t1 = IPool(pool).token1();
        zeroForOne = t0 == stable;
        if (!zeroForOne && t1 != stable) revert BadPlan();
        out = zeroForOne ? t1 : t0;
        if (out == stable || out == address(0)) revert BadPlan();
    }

    function _liquidateAndWrap(address troveManager, address borrower, address w) private {
        uint256 ethBefore = address(this).balance;
        ITroveManager(troveManager).liquidate(borrower);
        uint256 eth = address(this).balance - ethBefore;
        if (eth != 0) IWETH(w).deposit{value: eth}();
    }

    function _sellAll(address pool, address stable, bool zeroForOne) private returns (uint256 got) {
        got = IERC20(stable).balanceOf(address(this));
        if (got == 0 || got > uint256(type(int256).max)) revert BadPlan();
        curPool = pool;
        curStable = stable;
        IPool(pool).swap(address(this), zeroForOne, int256(got), zeroForOne ? MIN_SQRT : MAX_SQRT, "");
        curPool = address(0);
        curStable = address(0);
        uint256 left = IERC20(stable).balanceOf(address(this));
        if (left != 0) revert SellShort(left); // プールが全部は買えなかった
    }

    /// プールの swap の呼び返し（Uniswap v3 と同じ形。プラスの側がプールに払う額）。払うのは、いま売っている LUSD だけ。
    function uniswapV3SwapCallback(int256 a0, int256 a1, bytes calldata) external {
        address s = curStable;
        if (msg.sender != curPool || curPool == address(0) || s == address(0)) revert BadCallback();
        if (a0 <= 0 && a1 <= 0) revert BadPlan();
        _transfer(s, msg.sender, uint256(a0 > 0 ? a0 : a1));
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
}
