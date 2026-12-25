// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// 償還の裁定（Mezo の MUSD）を、プールの交換の呼び返しの中で 1 取引で行う契約（bots/fb_redeem_musd_mezo、2026-12-25 earner-fable-pc）。
/// まねた相手：0x109b455fac927bd42a96cbe83db0108c660a53a8 → 0x2d57417bce7b059b665d7aa408721a9cf12b5d75 の
///   0x31013e1c8f172cb57307509c660c256cc833fa8e861547e9296c60b0ca649c0f（ブロック 14,122,531。追跡で読んだ形：
///   プール 0x9cbc1537… の swap で MUSD を先に受け取る → 呼び返しの中で fetchPrice・getRedemptionHints・redeemCollateral → 受け取った BTC でプールに払う）。
///   いちばん稼いでいるのは 0x2781f2963131728247d619fbabd99e3062bebf2c（14 日で 約 51.8 ドル。自分の BTC で買う形）。
/// 流れ：
///   1. プール（BTC／MUSD、集中流動性）の swap で MUSD を amount ちょうど受け取る（払いは呼び返しの中。元手なし）
///   2. 呼び返しの中で TroveManager.redeemCollateral（公開の償還）→ native の BTC を受け取る
///   3. 払う BTC をプールへ送る。残りが minProfit に届かなければ全体を取り消す。届けば、その取引の中で owner へ
/// 1 回の最大損失の保証（guarantor: atomic_revert）：元手は使わない。MUSD が 1 wei でも残る・払いが上限を超える・利益不足は取り消し。
/// 利益は BTC そのもので数え、オラクルの評価では数えない。呼べるのは owner だけ。呼び返しは、いま呼んでいるプールからだけ。
/// Mezo の BTC は native で、同じ残高が 0x7b7c…0000 の ERC20 としても見える。btc にはその番地を入れる（償還は native で届き、払いは ERC20 の transfer）。
/// owner・btc はストレージ（slot 0・1）。デプロイ前に state override で仮のアドレスに置いて試算できる。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IPool {
    function token0() external view returns (address);
    function token1() external view returns (address);
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data) external returns (int256, int256);
}

interface IFeed {
    function fetchPrice() external returns (uint256);
}

interface IHints {
    function getRedemptionHints(uint256 amount, uint256 price, uint256 maxIterations) external view returns (address first, uint256 nicr, uint256 truncated);
}

interface ISorted {
    function getPrev(address) external view returns (address);
}

interface ITroveManager {
    function redeemCollateral(uint256 amount, address first, address upper, address lower, uint256 nicr, uint256 maxIterations) external;
}

/// pool：BTC／MUSD のプール。amount：買って償還する MUSD（HintHelpers の truncated に合わせた量）。maxPay：プールに払う BTC の上限
struct Plan {
    address pool;
    address troveManager;
    address sorted;
    address feed;
    address hints;
    address stable;
    uint256 amount;
    uint256 maxPay;
}

contract MezoRedeemArb {
    address public owner; // slot 0
    address public btc; // slot 1
    address private curPool; // slot 2：いま swap を呼んでいるプール（実行中だけ 0 でない）

    uint160 private constant MIN_SQRT = 4295128739 + 1;
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970342 - 1;
    uint256 private constant MAX_ITER = 50;

    event Redeemed(address indexed troveManager, uint256 redeemed, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadPlan();
    error PayTooMuch(uint256 pay, uint256 max);
    error NotEnoughProfit(uint256 got, uint256 need);
    error RedeemShort(uint256 left);
    error TokenCallFailed();

    constructor(address owner_, address btc_) {
        owner = owner_;
        btc = btc_;
    }

    /// 償還で受け取る native の受け口（中身は空）。
    receive() external payable {}

    /// 償還の裁定を 1 回。利益（BTC の増分）が 0 か minProfit 未満なら取り消す。
    function redeem(Plan calldata plan, uint256 minProfit) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (curPool != address(0)) revert Busy();
        address b = btc;
        if (plan.amount == 0 || plan.amount > uint256(type(int256).max) || plan.maxPay == 0 || plan.stable == b || plan.pool == address(0)) revert BadPlan();
        address t0 = IPool(plan.pool).token0();
        address t1 = IPool(plan.pool).token1();
        bool zeroForOne;
        if (t0 == b && t1 == plan.stable) zeroForOne = true;
        else if (!(t1 == b && t0 == plan.stable)) revert BadPlan();
        uint256 before = IERC20(b).balanceOf(address(this));
        curPool = plan.pool;
        IPool(plan.pool).swap(address(this), zeroForOne, -int256(plan.amount), zeroForOne ? MIN_SQRT : MAX_SQRT, abi.encode(plan));
        curPool = address(0);
        uint256 left = IERC20(plan.stable).balanceOf(address(this));
        if (left != 0) revert RedeemShort(left);
        uint256 afterBal = IERC20(b).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit == 0 || profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        _transfer(b, owner, afterBal);
        emit Redeemed(plan.troveManager, plan.amount, profit);
    }

    /// プールの swap の呼び返し（Uniswap v3 と同じ形。プラスの側がプールに払う額）。
    function uniswapV3SwapCallback(int256 a0, int256 a1, bytes calldata data) external {
        if (msg.sender != curPool || curPool == address(0)) revert BadCallback();
        Plan memory p = abi.decode(data, (Plan));
        if (a0 <= 0 && a1 <= 0) revert BadPlan();
        uint256 pay = uint256(a0 > 0 ? a0 : a1);
        if (pay > p.maxPay) revert PayTooMuch(pay, p.maxPay);
        uint256 got = IERC20(p.stable).balanceOf(address(this));
        if (got < p.amount) revert BadPlan(); // プールが amount を出し切れなかった
        uint256 price = IFeed(p.feed).fetchPrice();
        (address first, uint256 nicr,) = IHints(p.hints).getRedemptionHints(got, price, MAX_ITER);
        ITroveManager(p.troveManager).redeemCollateral(got, first, ISorted(p.sorted).getPrev(first), first, nicr, MAX_ITER);
        uint256 left = IERC20(p.stable).balanceOf(address(this));
        if (left != 0) revert RedeemShort(left);
        _transfer(btc, msg.sender, pay);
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
