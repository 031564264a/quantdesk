// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// Avalanche の Abracadabra（WAVAX 担保の Cauldron）の清算。元手なし・1 取引：
// 担保の入っている箱（BentoBox）から WAVAX を借りる（手数料 0.05%）→ Trader Joe v1 の組で MIM を買う → 箱に預ける → 公開の liquidate で借金を返し、
// 担保の WAVAX を受け取る → 箱から引き出す → 借りた分と手数料を箱へ返す → 残りの WAVAX を owner へ。
// 払えない・利益が minProfit 未満・MIM が残るときは全部取り消す（失うのはガス代だけ）。宛先は下の決まった番地だけ。
interface IERC20 {
    function balanceOf(address who) external view returns (uint256);
    function transfer(address to, uint256 amount) external returns (bool);
    function approve(address who, uint256 amount) external returns (bool);
}

interface IBox {
    function balanceOf(address token, address who) external view returns (uint256);
    function toShare(address token, uint256 amount, bool up) external view returns (uint256);
    function toAmount(address token, uint256 share, bool up) external view returns (uint256);
    function deposit(address token, address from, address to, uint256 amount, uint256 share) external returns (uint256, uint256);
    function withdraw(address token, address from, address to, uint256 amount, uint256 share) external returns (uint256, uint256);
    function setMasterContractApproval(address user, address master, bool ok, uint8 v, bytes32 r, bytes32 s) external;
    function flashLoan(address borrower, address receiver, address token, uint256 amount, bytes calldata data) external;
    function masterContractApproved(address master, address user) external view returns (bool);
}

interface ICauldron {
    function accrue() external;
    function userBorrowPart(address user) external view returns (uint256);
    function totalBorrow() external view returns (uint128 elastic, uint128 base);
    function liquidate(address[] calldata users, uint256[] calldata parts, address to, address swapper) external;
}

interface IPair {
    function getReserves() external view returns (uint112, uint112, uint32);
    function swap(uint256 out0, uint256 out1, address to, bytes calldata data) external;
}

contract AbraWavaxLiquidator {
    address private constant WAVAX = 0xB31f66AA3C1e785363F0875A1B74E27b85FD66c7;
    address private constant MIM = 0x130966628846BFd36ff31a822705796e8cb8C18D;
    IBox private constant BOX = IBox(0xf4F46382C2bE1603Dc817551Ff9A7b333Ed1D18f);
    ICauldron private constant CAULDRON = ICauldron(0x3CFEd0439aB822530b1fFBd19536d897EF30D2a2);
    address private constant MASTER = 0xc568a699c5B43A0F1aE40D3254ee641CB86559F4;
    IPair private constant PAIR = IPair(0x781655d802670bbA3c89aeBaaEa59D3182fD755D); // token0 = MIM、token1 = WAVAX

    address public owner;
    bool private busy; // 清算の間だけ true

    error NotOwner();
    error Busy();
    error BadCallback();
    error TokenCallFailed();
    error NotEnoughProfit(uint256 got, uint256 want);
    error Leftover();
    error NoDebt();
    error PoolTooSmall();

    constructor(address _owner) {
        owner = _owner;
    }

    // part：返す借金の持分の上限（借金より大きければ全部）。minProfit は WAVAX（wei）
    function liquidate(address user, uint256 part, uint256 minProfit) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (busy) revert Busy();
        uint256 before = IERC20(WAVAX).balanceOf(address(this));
        uint256 mim = IERC20(MIM).balanceOf(address(this));
        CAULDRON.accrue();
        uint256 p = CAULDRON.userBorrowPart(user);
        if (part < p) p = part;
        if (p == 0) revert NoDebt();
        busy = true;
        _borrow(user, p);
        busy = false;
        if (IERC20(MIM).balanceOf(address(this)) != mim) revert Leftover();
        profit = IERC20(WAVAX).balanceOf(address(this)) - before;
        if (profit == 0 || profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        if (!IERC20(WAVAX).transfer(owner, profit)) revert TokenCallFailed();
    }

    // 要る MIM を組で買える分だけ WAVAX を借りる。続きは onFlashLoan
    function _borrow(address user, uint256 p) private {
        uint256 share = _mimShare(p);
        uint256 need = BOX.toAmount(MIM, share, true);
        (uint256 rm, uint256 rw,) = PAIR.getReserves();
        if (need >= rm) revert PoolTooSmall();
        uint256 pay = rw * need * 1000 / ((rm - need) * 997) + 1;
        BOX.flashLoan(address(this), address(this), WAVAX, pay, abi.encode(user, p, share, need));
    }

    // Cauldron が箱から取る MIM の持分：借金 ＋ 清算の上乗せ（12.5%）の 1 割
    function _mimShare(uint256 p) private view returns (uint256) {
        (uint128 elastic, uint128 base) = CAULDRON.totalBorrow();
        uint256 amount = p * elastic / base;
        amount += (amount * 112500 / 100000 - amount) * 10 / 100;
        return BOX.toShare(MIM, amount, true);
    }

    function _liquidate(address user, uint256 p) private {
        address[] memory users = new address[](1);
        uint256[] memory parts = new uint256[](1);
        (users[0], parts[0]) = (user, p);
        CAULDRON.liquidate(users, parts, address(this), address(0));
    }

    // 箱からの貸し出しの呼び戻し
    function onFlashLoan(address sender, address token, uint256 amount, uint256 fee, bytes calldata data) external {
        if (msg.sender != address(BOX) || sender != address(this) || token != WAVAX || !busy) revert BadCallback();
        (address user, uint256 p, uint256 share, uint256 need) = abi.decode(data, (address, uint256, uint256, uint256));
        if (!IERC20(WAVAX).transfer(address(PAIR), amount)) revert TokenCallFailed();
        PAIR.swap(need, 0, address(this), "");
        if (!IERC20(MIM).approve(address(BOX), need)) revert TokenCallFailed();
        BOX.deposit(MIM, address(this), address(this), 0, share);
        if (!BOX.masterContractApproved(MASTER, address(this))) BOX.setMasterContractApproval(address(this), MASTER, true, 0, 0, 0);
        _liquidate(user, p);
        if (BOX.balanceOf(MIM, address(this)) != 0) revert Leftover();
        BOX.withdraw(WAVAX, address(this), address(this), 0, BOX.balanceOf(WAVAX, address(this)));
        if (!IERC20(WAVAX).transfer(address(BOX), amount + fee)) revert TokenCallFailed();
    }

    // 置き忘れた通貨を owner へ
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        if (!IERC20(token).transfer(owner, amount)) revert TokenCallFailed();
    }
}
