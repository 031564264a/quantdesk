// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// Curve の手数料の分配（FeeCollector）を進めて、呼んだ人に出る報酬を受け取る契約。
// プールに溜まった運営の手数料を FeeCollector へ移し（誰でも呼べる関数）、collect を呼ぶ。報酬は FeeCollector から owner へ直接届く。
// この契約はお金もトークンも持たない・借りない・承認しない。報酬が mins に届かなければ全部取り消す（失うのはガス代だけ）。
interface IPool {
    function withdraw_admin_fees() external;
}

interface ICollector {
    function collect(address[] calldata coins, address receiver) external;
}

interface IERC20 {
    function balanceOf(address who) external view returns (uint256);
}

contract CurveFeeKeeper {
    address public owner;
    address public collector;

    error NotOwner();
    error BadArgs();
    error RewardShort(uint256 index, uint256 got, uint256 want);

    constructor(address _owner, address _collector) {
        owner = _owner;
        collector = _collector;
    }

    // pools：先に withdraw_admin_fees() を呼ぶプール（行き先は FeeCollector。空でもよい）
    // coins：報酬を受け取るコイン（番地の小さい順）。mins：コインごとの報酬の下限（1 以上）
    function collect(address[] calldata pools, address[] calldata coins, uint256[] calldata mins) external returns (uint256[] memory got) {
        if (msg.sender != owner) revert NotOwner();
        uint256 n = coins.length;
        if (n == 0 || mins.length != n) revert BadArgs();
        for (uint256 i; i < pools.length; ++i) IPool(pools[i]).withdraw_admin_fees();
        got = new uint256[](n);
        for (uint256 i; i < n; ++i) got[i] = IERC20(coins[i]).balanceOf(owner);
        ICollector(collector).collect(coins, owner);
        for (uint256 i; i < n; ++i) {
            got[i] = IERC20(coins[i]).balanceOf(owner) - got[i];
            if (mins[i] == 0) revert BadArgs();
            if (got[i] < mins[i]) revert RewardShort(i, got[i], mins[i]);
        }
    }
}
