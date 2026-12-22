// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// 償還の裁定（Linea の ZKUSD）を、Uniswap v3 のフラッシュローンで 1 取引で行う契約（bots/fb_redeem_zkusd_linea、2026-12-22 作り手）。
/// まねた相手：0x4caddfcd11ad90db5c30f675043c4ad43ce76d16 の取引 0xf779d9c52d8775cbd7b9c8359110d4c27e10c27ee77536835aa727b419980990
///   （WETH を借り、iZiSwap で 100 ZKUSD を買い、償還し、ETH を包んで返す）と、
///   0xef787a3483e5db8e00c7d59cc7de8541a727dd45 の 0xcccb32b6610d740a72b88f2d0c24e3426d6d69a811249d5db0b6146f03912e96（ヒントを取引の中で計算する形）。
/// 流れ：
///   1. Uniswap v3 のプールの flash で WETH を maxPay だけ借りる（元手なし）
///   2. iZiSwap のルーターでステーブルを amount 買う（使わなかった WETH はそのまま返済に回る）
///   3. TroveManager.redeemCollateral（公開の償還）→ 受け取った native を包み、借りた額＋手数料を返す
///   4. 残りが minProfit に届かなければ全体を取り消す。届けば、その取引の中で owner へ
/// 1 回の最大損失の保証（guarantor: atomic_revert）：元手は使わない。買ったステーブルが 1 wei でも残る・返せない・利益不足は取り消し。
/// 利益は WETH そのもので数え、オラクルの評価では数えない。呼べるのは owner だけ。コールバックは、いま呼んでいる貸し手からだけ。
/// owner・weth はストレージ（slot 0・1）。デプロイ前に state override で仮のアドレスに置いて試算できる。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IWETH {
    function deposit() external payable;
}

interface IV3Pool {
    function token0() external view returns (address);
    function flash(address recipient, uint256 amount0, uint256 amount1, bytes calldata data) external;
}

interface IIziRouter {
    struct SwapDesireParams {
        bytes path;
        address recipient;
        uint128 desire;
        uint256 maxPayed;
        uint256 deadline;
    }

    function swapDesire(SwapDesireParams calldata params) external payable returns (uint256 cost, uint256 acquire);
}

interface IFeed {
    function fetchPrice() external returns (uint256);
}

interface ISorted {
    function getLast() external view returns (address);
    function getPrev(address) external view returns (address);
}

interface ITroveManager {
    function getCurrentICR(address, uint256) external view returns (uint256);
    function getNominalICR(address) external view returns (uint256);
    function getEntireDebtAndColl(address) external view returns (uint256, uint256, uint256, uint256);
    function redeemCollateral(uint256 amount, address first, address upper, address lower, uint256 nicr, uint256 maxIterations, uint256 maxFee, bytes[] calldata priceData)
        external;
}

/// lender：WETH を貸す Uniswap v3 のプール。poolFee：iZiSwap のプールの手数料（100 万分の 1）。mcr・minNet：TroveManager の定数
struct Plan {
    address lender;
    address router;
    uint256 poolFee;
    address troveManager;
    address sorted;
    address feed;
    address stable;
    uint256 amount;
    uint256 maxPay;
    uint256 mcr;
    uint256 minNet;
}

contract IziRedeemArb {
    address public owner; // slot 0
    address public weth; // slot 1
    address private curLender; // slot 2：いま flash を呼んでいるプール（実行中だけ 0 でない）

    event Redeemed(address indexed troveManager, uint256 redeemed, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadPlan();
    error BadSize(uint256 left);
    error NotEnoughProfit(uint256 got, uint256 need);
    error RedeemShort(uint256 left);
    error RepayShort(uint256 got, uint256 need);
    error TokenCallFailed();

    constructor(address owner_, address weth_) {
        owner = owner_;
        weth = weth_;
    }

    /// 償還で受け取る native の受け口（中身は空。同じ取引の中で包む）。
    receive() external payable {}

    /// 償還の裁定を 1 回。利益（WETH の増分）が 0 か minProfit 未満なら取り消す。
    function redeem(Plan calldata plan, uint256 minProfit) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (curLender != address(0)) revert Busy();
        address w = weth;
        if (plan.amount == 0 || plan.maxPay == 0 || plan.stable == w || plan.lender == address(0)) revert BadPlan();
        uint256 before = IERC20(w).balanceOf(address(this));
        bool wIs0 = IV3Pool(plan.lender).token0() == w;
        curLender = plan.lender;
        IV3Pool(plan.lender).flash(address(this), wIs0 ? plan.maxPay : 0, wIs0 ? 0 : plan.maxPay, abi.encode(plan, before));
        curLender = address(0);
        uint256 afterBal = IERC20(w).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit == 0 || profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        _transfer(w, owner, afterBal);
        emit Redeemed(plan.troveManager, plan.amount, profit);
    }

    /// Uniswap v3 の flash のコールバック（fee0・fee1 のうち、借りていない側は 0）。
    function uniswapV3FlashCallback(uint256 fee0, uint256 fee1, bytes calldata data) external {
        if (msg.sender != curLender || curLender == address(0)) revert BadCallback();
        (Plan memory p, uint256 before) = abi.decode(data, (Plan, uint256));
        address w = weth;
        _approve(w, p.router, p.maxPay);
        // 欲しい量を決める形の経路は、受け取る側から書く（iZiSwap の swapDesire）
        IIziRouter(p.router).swapDesire(
            IIziRouter.SwapDesireParams(abi.encodePacked(p.stable, uint24(p.poolFee), w), address(this), uint128(p.amount), p.maxPay, block.timestamp)
        );
        _approve(w, p.router, 0);
        _redeemAll(p);
        uint256 left = IERC20(p.stable).balanceOf(address(this));
        if (left != 0) revert RedeemShort(left);
        uint256 nat = address(this).balance;
        if (nat > 0) IWETH(w).deposit{value: nat}();
        uint256 got = IERC20(w).balanceOf(address(this));
        uint256 owed = p.maxPay + fee0 + fee1;
        if (got < before + owed) revert RepayShort(got, before + owed);
        _transfer(w, curLender, owed);
    }

    /// 持っているステーブルを全部償還する。ヒントは、いまの Trove の並びから HintHelpers と同じ式で計算する。
    function _redeemAll(Plan memory p) private {
        uint256 amount = IERC20(p.stable).balanceOf(address(this));
        if (amount < p.amount) revert BadPlan();
        ITroveManager tm = ITroveManager(p.troveManager);
        ISorted list = ISorted(p.sorted);
        uint256 price = IFeed(p.feed).fetchPrice();
        address cur = list.getLast();
        while (cur != address(0) && tm.getCurrentICR(cur, price) < p.mcr) cur = list.getPrev(cur);
        address first = cur;
        address upper;
        uint256 nicr;
        uint256 left = amount;
        for (uint256 n = 0; n < 25 && cur != address(0) && left > 0; n++) {
            (uint256 debt, uint256 coll,,) = tm.getEntireDebtAndColl(cur);
            if (debt <= left) {
                left -= debt;
                cur = list.getPrev(cur);
                continue;
            }
            // 一部だけの償還は、最小の負債を残せるときだけ通る
            if (debt - left < p.minNet) revert BadSize(left);
            nicr = (coll - left * 1e18 / price) * 1e20 / (debt - left);
            left = 0;
            upper = list.getPrev(cur);
            for (uint256 k = 0; k < 30 && upper != address(0) && tm.getNominalICR(upper) < nicr; k++) upper = list.getPrev(upper);
        }
        if (left != 0) revert BadSize(left);
        tm.redeemCollateral(amount, first, upper, address(0), nicr, 0, 1e18, new bytes[](0));
    }

    /// 契約に残ったトークンを owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        _transfer(token, owner, amount);
    }

    function _approve(address token, address to, uint256 amount) private {
        _call(token, abi.encodeWithSelector(0x095ea7b3, to, amount));
    }

    function _transfer(address token, address to, uint256 amount) private {
        _call(token, abi.encodeWithSelector(0xa9059cbb, to, amount));
    }

    function _call(address token, bytes memory data) private {
        (bool ok, bytes memory ret) = token.call(data);
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }
}
