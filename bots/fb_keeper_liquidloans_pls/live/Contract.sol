// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// LiquidLoans（PulseChain、Liquity v1 と同じ作り）の割れた Vault を清算し（誰でも呼べる関数。借金は Stability Pool が払うので元手は要らない）、
// 呼んだ人に出る報酬（1 個 200 USDL ＋ 担保の 0.5% の PLS）を、同じ取引の中で全部 WPLS にして owner に送る契約。
// 清算先は constructor で決めた VaultManager だけ、USDL の売り場は決めた PulseX v2 のプール 1 つだけ。
// WPLS が minOut に届かなければ全部取り消す（失うのはガス代だけ）。
interface IVaultManager {
    function batchLiquidateVaults(address[] calldata vaults) external;
}

interface IPair {
    function token0() external view returns (address);
    function token1() external view returns (address);
    function getReserves() external view returns (uint112, uint112, uint32);
    function swap(uint256 out0, uint256 out1, address to, bytes calldata data) external;
}

interface IERC20 {
    function balanceOf(address who) external view returns (uint256);
    function transfer(address to, uint256 a) external returns (bool);
}

interface IWPLS {
    function deposit() external payable;
}

contract LiquidLoansLiquidator {
    address public owner; // slot 0
    address public wpls; // slot 1
    address public manager; // slot 2
    address public pair; // slot 3：token0 = USDL、token1 = WPLS
    address public usdl; // slot 4

    error NotOwner();
    error BadPair();
    error NotEnough(uint256 got, uint256 want);
    error TokenCallFailed();

    constructor(address _owner, address _wpls, address _manager, address _pair) {
        owner = _owner;
        wpls = _wpls;
        manager = _manager;
        pair = _pair;
        usdl = IPair(_pair).token0();
        if (IPair(_pair).token1() != _wpls) revert BadPair();
    }

    /// 報酬の PLS は VaultManager の側の契約（ActivePool）から届く。
    receive() external payable {}

    /// 戻り値は owner に送った WPLS。割れていない・もう清算された Vault は VaultManager が飛ばす。1 つも無ければ VaultManager が取り消す。
    function liquidate(address[] calldata vaults, uint256 minOut) external returns (uint256 got) {
        if (msg.sender != owner) revert NotOwner();
        IVaultManager(manager).batchLiquidateVaults(vaults);
        uint256 a = IERC20(usdl).balanceOf(address(this));
        if (a != 0) {
            (uint256 r0, uint256 r1,) = IPair(pair).getReserves();
            if (!IERC20(usdl).transfer(pair, a)) revert TokenCallFailed();
            IPair(pair).swap(0, a * 9971 * r1 / (r0 * 10000 + a * 9971), address(this), ""); // PulseX v2 の手数料は 0.29%
        }
        if (address(this).balance != 0) IWPLS(wpls).deposit{value: address(this).balance}();
        got = IERC20(wpls).balanceOf(address(this));
        if (got < minOut || got == 0) revert NotEnough(got, minOut);
        if (!IERC20(wpls).transfer(owner, got)) revert TokenCallFailed();
    }

    /// 契約に残ったトークンを owner に戻す（owner だけ）。残った PLS は WPLS に包む。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        if (address(this).balance != 0) IWPLS(wpls).deposit{value: address(this).balance}();
        if (!IERC20(token).transfer(owner, amount)) revert TokenCallFailed();
    }
}
