// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// PulseChain に写った Compound v2 の清算を、池で安く買った預かり証（cDAI）で回す契約（bots/fb_liq_comp2_ctoken_pls、2026-12-25）。
/// 流れ：池から cDAI を先に受け取る（flash swap）→ Balancer v2 の写しから DAI を借りる（手数料 0）
///   →「DAI で借り手の借金を返して cETH を受け取る → 市場に入ったその DAI を cDAI で引き出す」を cDAI が無くなるまでくり返す
///   → DAI を返す → cETH を PLS に換え、WPLS にして池へ払う → 残りが利益。元手は要らない。
/// 1 回の最大損失（guarantor: atomic_revert）：池への払いが maxPay を超える・途中が失敗・利益が minProfit 未満なら全体を取り消し、失うのはガス代だけ。
/// 呼べるのは owner だけ。呼び返しは、自分が始めた取引の中で、決めた池と貸し手からだけ受ける。
interface IERC20 {
    function balanceOf(address) external view returns (uint256);
    function approve(address, uint256) external returns (bool);
    function transfer(address, uint256) external returns (bool);
}

interface IWNative is IERC20 {
    function deposit() external payable;
}

interface ICToken is IERC20 {
    function underlying() external view returns (address);
    function exchangeRateCurrent() external returns (uint256);
    function liquidateBorrow(address borrower, uint256 repay, address collateral) external returns (uint256);
    function redeem(uint256 tokens) external returns (uint256);
    function redeemUnderlying(uint256 amount) external returns (uint256);
}

interface IPair {
    function getReserves() external view returns (uint112, uint112, uint32);
    function swap(uint256 amount0Out, uint256 amount1Out, address to, bytes calldata data) external;
}

interface IVault {
    function flashLoan(address recipient, address[] calldata tokens, uint256[] calldata amounts, bytes calldata userData) external;
}

contract CTokenRoundTrip {
    address public immutable owner;
    IPair public immutable pair;            // token0 = cDebt、token1 = wnative（unit.py が確かめる）
    ICToken public immutable cDebt;         // 返す借金の市場。現金が 0 なので預かり証が安く売られている
    ICToken public immutable cNative;       // 担保の市場（中身は native）
    IWNative public immutable wnative;
    IVault public immutable lender;         // Balancer v2 の Vault。手数料 0
    IERC20 public immutable debt;
    uint256 private constant DUST = 1e6;
    bool private active;

    error NotOwner();
    error BadCaller();
    error TooDear(uint256 pay, uint256 maxPay);
    error StepFailed(uint256 step, uint256 code);
    error NoProfit(uint256 got, uint256 need);

    constructor(address owner_, address pair_, address cDebt_, address cNative_, address wnative_, address lender_) {
        owner = owner_;
        pair = IPair(pair_);
        cDebt = ICToken(cDebt_);
        cNative = ICToken(cNative_);
        wnative = IWNative(wnative_);
        lender = IVault(lender_);
        debt = IERC20(ICToken(cDebt_).underlying());
    }

    receive() external payable {}

    /// buy：池から買う cDebt の量。perLoop：1 回に返す借金の額（＝借りる額）。maxPay：池に払う上限（先に取られていれば、ここで安くやめる）。
    function run(address borrower, uint256 buy, uint256 perLoop, uint256 maxPay, uint256 minProfit) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        (uint112 r0, uint112 r1,) = pair.getReserves();
        if (buy == 0 || buy >= r0 || perLoop == 0 || minProfit == 0) revert NoProfit(0, minProfit);
        uint256 pay = uint256(r1) * buy * 10000 / ((r0 - buy) * 9971) + 1;      // 池の手数料 0.29%
        if (pay > maxPay) revert TooDear(pay, maxPay);
        active = true;
        pair.swap(buy, 0, address(this), abi.encode(borrower, perLoop, pay));
        active = false;
        profit = wnative.balanceOf(address(this));
        if (profit < minProfit) revert NoProfit(profit, minProfit);
        require(wnative.transfer(owner, profit));
    }

    function uniswapV2Call(address sender, uint256, uint256, bytes calldata data) external {
        if (msg.sender != address(pair) || sender != address(this) || !active) revert BadCaller();
        (address borrower, uint256 perLoop, uint256 pay) = abi.decode(data, (address, uint256, uint256));
        address[] memory tokens = new address[](1);
        uint256[] memory amounts = new uint256[](1);
        (tokens[0], amounts[0]) = (address(debt), perLoop);
        lender.flashLoan(address(this), tokens, amounts, abi.encode(borrower));
        uint256 code = cNative.redeem(cNative.balanceOf(address(this)));
        if (code != 0) revert StepFailed(3, code);
        uint256 got = address(this).balance;
        if (got <= pay) revert NoProfit(0, pay);
        wnative.deposit{value: got}();
        require(wnative.transfer(address(pair), pay));
    }

    function receiveFlashLoan(address[] calldata, uint256[] calldata amounts, uint256[] calldata fees, bytes calldata data) external {
        if (msg.sender != address(lender) || !active) revert BadCaller();
        address borrower = abi.decode(data, (address));
        uint256 amount = amounts[0];
        uint256 rate = cDebt.exchangeRateCurrent();
        debt.approve(address(cDebt), type(uint256).max);
        // 交換の率は、くり返すうちに端数で数百 wei 下がる。最後の 1 周は DUST だけ少なく返す（引き出せる額が返した額に届かず、DAI を返せなくなるのを防ぐ）
        uint256 worth = cDebt.balanceOf(address(this)) * rate / 1e18;
        while (worth > DUST) {
            uint256 x = worth - DUST < amount ? worth - DUST : amount;
            uint256 code = cDebt.liquidateBorrow(borrower, x, address(cNative));
            if (code != 0) revert StepFailed(1, code);
            code = cDebt.redeemUnderlying(x);
            if (code != 0) revert StepFailed(2, code);
            worth -= x;
        }
        uint256 left = cDebt.balanceOf(address(this));      // 0 か 1（10^-8 枚）。契約に残さず池へ渡す
        if (left > 0) require(cDebt.transfer(address(pair), left));
        debt.approve(address(cDebt), 0);
        require(debt.transfer(address(lender), amount + fees[0]));
    }
}
