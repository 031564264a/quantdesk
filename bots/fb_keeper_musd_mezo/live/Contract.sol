// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Mezo の MUSD（Liquity v1 型。担保は BTC）の、割れた Trove の清算を呼び、呼んだ人への報酬（MUSD 200 ＋ 担保の 0.5%）を
/// 同じ取引で BTC にそろえる契約（bots/fb_keeper_musd_mezo、2026-12-25 earner-fable-pc）。
/// まねた型：Liquity 型の「清算を呼んだ人への報酬」（Ethereum の Liquity v2 の 0x48d7fd4cfaf3a05c2ba9beba63eef700227c3dd7、
///   0x020913b28107f415cb80b2acdac5ffce851c72fb90710fa73f8cc01c9259ce9b。単位 fb_keeper_liquity2_eth・fb_keeper_quill_scroll と同じ型）。
///   Mezo での清算の実例は無い（12-05 の値下がりの日も 0 件）。プールの売り方は fb_redeem_musd_mezo の契約（本物の状態で確かめた形）の逆向き。
/// 流れ：
///   1. TroveManager.liquidate(borrower)（公開の清算。健全度 110% 未満の Trove だけ通る）→ MUSD 200（預かり）と native の BTC（担保の 0.5%）が届く
///   2. 届いた MUSD を全部、プール（BTC／MUSD、集中流動性）で BTC に売る（払いは呼び返しの中）
///   3. BTC の増分が minProfit に届かなければ全体を取り消す。届けば、その取引の中で owner へ
/// 1 回の最大損失の保証（guarantor: atomic_revert）：元手は使わない・借りない。MUSD が 1 wei でも残る・利益不足は取り消し（失うのはガス代だけ）。
/// 利益は BTC そのもので数え、オラクルの評価では数えない。呼べるのは owner だけ。呼び返しは、いま呼んでいるプールからだけ。
/// Mezo の BTC は native で、同じ残高が 0x7b7c…0000 の ERC20 としても見える。btc にはその番地を入れる。
/// owner・btc はストレージ（slot 0・1）。デプロイ前に state override で仮のアドレスに置いて試算できる。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IPool {
    function token0() external view returns (address);
    function token1() external view returns (address);
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data) external returns (int256, int256);
}

interface ITroveManager {
    function liquidate(address borrower) external;
}

contract MezoLiquidateKeeper {
    address public owner; // slot 0
    address public btc; // slot 1
    address private curPool; // slot 2：いま swap を呼んでいるプール（実行中だけ 0 でない）
    address private curStable; // slot 3：いま売っているトークン（実行中だけ 0 でない）

    uint160 private constant MIN_SQRT = 4295128739 + 1;
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970342 - 1;

    event Kept(address indexed troveManager, address indexed borrower, uint256 sold, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadPlan();
    error NotEnoughProfit(uint256 got, uint256 need);
    error SellShort(uint256 left);
    error TokenCallFailed();

    constructor(address owner_, address btc_) {
        owner = owner_;
        btc = btc_;
    }

    /// 清算で受け取る native の受け口（中身は空）。
    receive() external payable {}

    /// 清算を 1 回呼び、報酬を BTC にそろえる。利益（BTC の増分）が 0 か minProfit 未満なら取り消す。
    function keep(address pool, address troveManager, address stable, address borrower, uint256 minProfit) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (curPool != address(0)) revert Busy();
        address b = btc;
        if (pool == address(0) || troveManager == address(0) || stable == b || stable == address(0)) revert BadPlan();
        address t0 = IPool(pool).token0();
        address t1 = IPool(pool).token1();
        bool zeroForOne;
        if (t0 == stable && t1 == b) zeroForOne = true;
        else if (!(t1 == stable && t0 == b)) revert BadPlan();
        uint256 before = IERC20(b).balanceOf(address(this));
        ITroveManager(troveManager).liquidate(borrower);
        uint256 got = IERC20(stable).balanceOf(address(this));
        if (got > uint256(type(int256).max)) revert BadPlan();
        if (got != 0) {
            curPool = pool;
            curStable = stable;
            IPool(pool).swap(address(this), zeroForOne, int256(got), zeroForOne ? MIN_SQRT : MAX_SQRT, "");
            curPool = address(0);
            curStable = address(0);
            uint256 left = IERC20(stable).balanceOf(address(this));
            if (left != 0) revert SellShort(left); // プールが全部は買えなかった
        }
        uint256 afterBal = IERC20(b).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit == 0 || profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        _transfer(b, owner, afterBal);
        emit Kept(troveManager, borrower, got, profit);
    }

    /// プールの swap の呼び返し（Uniswap v3 と同じ形。プラスの側がプールに払う額）。払うのは、いま売っている MUSD だけ。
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
