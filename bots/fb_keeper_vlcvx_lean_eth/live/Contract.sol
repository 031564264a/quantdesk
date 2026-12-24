// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// Convex の CVX のロック（CvxLockerV2）で、期限から 4 週間たっても引き出していない人を追い出し（誰でも呼べる関数）、
// 呼んだ人に出る報酬の CVX を、同じ取引の中で Curve のプールで WETH に替えて owner に送る契約。
// fb_keeper_vlcvx_kick_eth の VlCvxKicker との違いは「早く降りる」こと：追い出す前に 1 人 1 回の軽い読み（balances）で、
// 残高が見込みより減った人（もう追い出された・引き出した）を外し、だれも残らなければすぐ取り消す。まねた相手 0xd52184e6 は負けたとき 3.4〜4 万ガス。
// 元手・借入は無い。WETH が minOut に届かなければ全部取り消す（失うのはガス代だけ）。
interface ILocker {
    function kickExpiredLocks(address who) external;
    function balances(address who) external view returns (uint112 locked, uint112 boosted, uint32 nextUnlockIndex);
}

interface ICurve {
    function exchange(uint256 i, uint256 j, uint256 dx, uint256 minDy) external returns (uint256);
}

interface IERC20 {
    function balanceOf(address who) external view returns (uint256);
    function transfer(address to, uint256 a) external returns (bool);
    function approve(address who, uint256 a) external returns (bool);
}

contract VlCvxLeanKicker {
    address public owner; // slot 0
    address public locker; // slot 1
    address public cvx; // slot 2
    address public weth; // slot 3
    address public curve; // slot 4：coins(0) = WETH、coins(1) = CVX

    error NotOwner();
    error BadInput();
    error TooEarly();
    error AlreadyTaken();
    error NothingKicked();
    error NotEnough(uint256 got, uint256 want);
    error TokenCallFailed();

    constructor(address _owner, address _locker, address _cvx, address _weth, address _curve) {
        owner = _owner;
        locker = _locker;
        cvx = _cvx;
        weth = _weth;
        curve = _curve;
    }

    /// who[i] のロックの残高が locked[i] より少なければ飛ばす。全員がそうなら AlreadyTaken。opensAt より前のブロックなら TooEarly。
    /// 戻り値は owner に送った WETH。
    function kick(address[] calldata who, uint256[] calldata locked, uint256 opensAt, uint256 minOut) external returns (uint256 got) {
        if (msg.sender != owner) revert NotOwner();
        if (who.length != locked.length) revert BadInput();
        if (block.timestamp < opensAt) revert TooEarly();
        ILocker lk = ILocker(locker);
        bool any;
        for (uint256 i; i < who.length; ++i) {
            (uint112 bal,,) = lk.balances(who[i]);
            if (bal < locked[i]) continue;
            any = true;
            try lk.kickExpiredLocks(who[i]) {} catch {}
        }
        if (!any) revert AlreadyTaken();
        address c = cvx;
        uint256 reward = IERC20(c).balanceOf(address(this));
        if (reward == 0) revert NothingKicked();
        if (!IERC20(c).approve(curve, reward)) revert TokenCallFailed();
        ICurve(curve).exchange(1, 0, reward, 1);
        got = IERC20(weth).balanceOf(address(this));
        if (got < minOut || got == 0) revert NotEnough(got, minOut);
        if (!IERC20(weth).transfer(owner, got)) revert TokenCallFailed();
    }

    /// 契約に残ったトークンを owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        if (!IERC20(token).transfer(owner, amount)) revert TokenCallFailed();
    }
}
