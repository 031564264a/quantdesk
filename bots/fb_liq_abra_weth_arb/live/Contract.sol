// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// Arbitrum の Abracadabra（WETH 担保の Cauldron）の清算。元手なし・1 取引：
// SushiSwap v2 の組から MIM を先に受け取る → 箱（BentoBox）に預ける → 公開の liquidate で借金を返し、担保の WETH を受け取る → 箱から引き出す
// → 組に MIM の代金を WETH で払う → 残りの WETH を owner へ。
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

contract AbraWethLiquidator {
    address private constant WETH = 0x82aF49447D8a07e3bd95BD0d56f35241523fBab1;
    address private constant MIM = 0xFEa7a6a0B346362BF88A9e4A88416B77a57D6c2A;
    IBox private constant BOX = IBox(0x74c764D41B77DBbb4fe771daB1939B00b146894A);
    ICauldron private constant CAULDRON = ICauldron(0xC89958B03A55B5de2221aCB25B58B89A000215E6);
    address private constant MASTER = 0x99D8a9C45b2ecA8864373A26D1459e3Dff1e17F3;
    IPair private constant PAIR = IPair(0xb6DD51D5425861C808Fd60827Ab6CFBfFE604959); // token0 = WETH、token1 = MIM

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

    // part：返す借金の持分の上限（借金より大きければ全部）。minProfit は WETH（wei）
    function liquidate(address user, uint256 part, uint256 minProfit) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (busy) revert Busy();
        uint256 before = IERC20(WETH).balanceOf(address(this));
        uint256 mim = IERC20(MIM).balanceOf(address(this));
        CAULDRON.accrue();
        uint256 p = CAULDRON.userBorrowPart(user);
        if (part < p) p = part;
        if (p == 0) revert NoDebt();
        uint256 share = _mimShare(p);
        uint256 need = BOX.toAmount(MIM, share, true);
        (uint256 r0, uint256 r1,) = PAIR.getReserves();
        if (need >= r1) revert PoolTooSmall();
        busy = true;
        PAIR.swap(0, need, address(this), abi.encode(user, p, share, need, r0 * need * 1000 / ((r1 - need) * 997) + 1));
        busy = false;
        if (IERC20(MIM).balanceOf(address(this)) != mim) revert Leftover();
        profit = IERC20(WETH).balanceOf(address(this)) - before;
        if (profit == 0 || profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        if (!IERC20(WETH).transfer(owner, profit)) revert TokenCallFailed();
    }

    // Cauldron が箱から取る MIM の持分：借金 ＋ 清算の上乗せ（5%）の 1 割
    function _mimShare(uint256 p) private view returns (uint256) {
        (uint128 elastic, uint128 base) = CAULDRON.totalBorrow();
        uint256 amount = p * elastic / base;
        amount += (amount * 105000 / 100000 - amount) * 10 / 100;
        return BOX.toShare(MIM, amount, true);
    }

    function uniswapV2Call(address sender, uint256, uint256, bytes calldata data) external {
        if (msg.sender != address(PAIR) || sender != address(this) || !busy) revert BadCallback();
        (address user, uint256 p, uint256 share, uint256 need, uint256 pay) = abi.decode(data, (address, uint256, uint256, uint256, uint256));
        if (!IERC20(MIM).approve(address(BOX), need)) revert TokenCallFailed();
        BOX.deposit(MIM, address(this), address(this), 0, share);
        if (!BOX.masterContractApproved(MASTER, address(this))) BOX.setMasterContractApproval(address(this), MASTER, true, 0, 0, 0);
        address[] memory users = new address[](1);
        uint256[] memory parts = new uint256[](1);
        (users[0], parts[0]) = (user, p);
        CAULDRON.liquidate(users, parts, address(this), address(0));
        if (BOX.balanceOf(MIM, address(this)) != 0) revert Leftover();
        BOX.withdraw(WETH, address(this), address(this), 0, BOX.balanceOf(WETH, address(this)));
        if (!IERC20(WETH).transfer(address(PAIR), pay)) revert TokenCallFailed();
    }

    // 置き忘れた通貨を owner へ
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        if (!IERC20(token).transfer(owner, amount)) revert TokenCallFailed();
    }
}
