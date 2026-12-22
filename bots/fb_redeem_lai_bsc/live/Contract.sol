// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// 償還の裁定を、Uniswap v3 のフラッシュローンで 1 取引で行う契約（bots/fb_redeem_lai_bsc、2026-12-22 稼ぎ手）。
/// まねた相手：BSC の 0x0000000000ca71457bf50a9abea888ee650a89ce の取引
///   0x24764f150fa8e25cb9021895b591fdf38a790891c5d7f104cbde8a82ff70f6f0（LAI を PancakeSwap v2 のペアから買い、償還し、BNB を包んで払う。
///   相手はペア自身から先に受け取る形。こちらは借りる先だけを Uniswap v3 に変えた。手数料は借りた額の 0.01〜0.05%）。
/// 流れ：
///   1. Uniswap v3 のプールの flash で、包んだ native を「ステーブルを amount だけ買うのに要る額」だけ借りる（元手なし）
///   2. Uniswap v2 型のペアでステーブルを amount 買う
///   3. TroveManager.redeemCollateral（プロトコルが公開している償還。額面 1 ドル分の native − 手数料）→ 受け取った native を包み、借りた額＋手数料を返す
///   4. 残り（包んだ native）が minProfit に届かなければ全体を取り消す。届けば、その取引の中で owner へ
/// 1 回の最大損失の保証（guarantor: atomic_revert）：元手は使わない。償還が満額通らない・払えない・利益不足はどれも取り消し、
///   失うのはガス代だけ。ステーブルも native も手元に残さない。利益は包んだ native そのもので数え、オラクルの評価では数えない。
/// 呼べるのは owner だけ。コールバックは、自分が始めた取引の中で、いま呼んでいる貸し手からだけ受け付ける。
/// owner・weth はストレージ（slot 0・1）。デプロイ前に state override で仮のアドレスに置いて試算できる。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IWETH {
    function deposit() external payable;
}

interface IPair {
    function getReserves() external view returns (uint112, uint112, uint32);
    function swap(uint256 amount0Out, uint256 amount1Out, address to, bytes calldata data) external;
}

interface IV3Pool {
    function token0() external view returns (address);
    function flash(address recipient, uint256 amount0, uint256 amount1, bytes calldata data) external;
}

interface ITroveManager {
    function redeemCollateral(
        uint256 amount,
        address firstRedemptionHint,
        address upperPartialRedemptionHint,
        address lowerPartialRedemptionHint,
        uint256 partialRedemptionHintNICR,
        uint256 maxIterations,
        uint256 maxFeePercentage
    ) external;
}

/// feeBps：ペアの手数料（1 万分の 1。PancakeSwap v2 は 25、Uniswap v2 は 30）
/// lender：包んだ native を貸す Uniswap v3 のプール
struct Plan {
    address lender;
    address pair;
    uint256 feeBps;
    address troveManager;
    address stable;
    uint256 amount;
    address firstHint;
    address upperHint;
    address lowerHint;
    uint256 partialNICR;
    uint256 maxIterations;
    uint256 maxFee;
}

contract PairRedeemArb {
    address public owner; // slot 0
    address public weth; // slot 1：包んだ native
    address private curLender; // slot 2：いま flash を呼んでいるプール（実行中だけ 0 でない）

    event Redeemed(address indexed troveManager, uint256 redeemed, uint256 paid, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadPlan();
    error NotEnoughProfit(uint256 got, uint256 need);
    error RedeemShort(uint256 left, uint256 need);
    error RepayShort(uint256 got, uint256 need);
    error TokenCallFailed();

    constructor(address owner_, address weth_) {
        owner = owner_;
        weth = weth_;
    }

    /// 償還で受け取る native の受け口（中身は空。同じ取引の中で包む）。
    receive() external payable {}

    /// 償還の裁定を 1 回。利益（包んだ native の増分）が 0 か minProfit 未満なら取り消す。
    function redeem(Plan calldata plan, uint256 minProfit) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (curLender != address(0)) revert Busy();
        address w = weth;
        if (plan.amount == 0 || plan.stable == w || plan.pair == address(0) || plan.lender == address(0) || plan.lender == plan.pair || plan.feeBps >= 10000) revert BadPlan();
        uint256 before = IERC20(w).balanceOf(address(this));
        bool stableIs0 = plan.stable < w; // token0 はアドレスの小さい方
        uint256 pay = _payFor(plan.pair, plan.feeBps, stableIs0, plan.amount);
        bool wIs0 = IV3Pool(plan.lender).token0() == w;
        curLender = plan.lender;
        IV3Pool(plan.lender).flash(address(this), wIs0 ? pay : 0, wIs0 ? 0 : pay, abi.encode(plan, before, pay));
        curLender = address(0);
        uint256 afterBal = IERC20(w).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit == 0 || profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        _transfer(w, owner, afterBal);
        emit Redeemed(plan.troveManager, plan.amount, pay, profit);
    }

    /// Uniswap v3 の flash のコールバック（fee0・fee1 のうち、借りていない側は 0）。
    function uniswapV3FlashCallback(uint256 fee0, uint256 fee1, bytes calldata data) external {
        if (msg.sender != curLender || curLender == address(0)) revert BadCallback();
        (Plan memory p, uint256 before, uint256 pay) = abi.decode(data, (Plan, uint256, uint256));
        address w = weth;
        uint256 stable0 = IERC20(p.stable).balanceOf(address(this));
        _transfer(w, p.pair, pay);
        bool stableIs0 = p.stable < w;
        IPair(p.pair).swap(stableIs0 ? p.amount : 0, stableIs0 ? 0 : p.amount, address(this), "");
        uint256 have = IERC20(p.stable).balanceOf(address(this));
        if (have < stable0 + p.amount) revert RedeemShort(have, stable0 + p.amount);
        ITroveManager(p.troveManager).redeemCollateral(
            p.amount, p.firstHint, p.upperHint, p.lowerHint, p.partialNICR, p.maxIterations, p.maxFee
        );
        // 満額焼かれたときだけ認める（一部だけだとステーブルが手元に残る）
        uint256 left = IERC20(p.stable).balanceOf(address(this));
        if (left + p.amount > have) revert RedeemShort(left, p.amount);
        uint256 nat = address(this).balance;
        if (nat > 0) IWETH(w).deposit{value: nat}();
        uint256 got = IERC20(w).balanceOf(address(this));
        uint256 owed = pay + fee0 + fee1;
        if (got < before + owed) revert RepayShort(got, before + owed);
        _transfer(w, curLender, owed);
    }

    /// out だけ受け取るときに払う額（Uniswap v2 の getAmountIn と同じ式）。
    function _payFor(address pair, uint256 feeBps, bool stableIs0, uint256 out) private view returns (uint256) {
        (uint112 r0, uint112 r1,) = IPair(pair).getReserves();
        (uint256 rStable, uint256 rWeth) = stableIs0 ? (uint256(r0), uint256(r1)) : (uint256(r1), uint256(r0));
        if (out >= rStable) revert BadPlan();
        return rWeth * out * 10000 / ((rStable - out) * (10000 - feeBps)) + 1;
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
