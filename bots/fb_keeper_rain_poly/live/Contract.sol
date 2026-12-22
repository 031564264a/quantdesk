// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// Polygon の RAIN：1 日 1 回、誰でも呼べる処理（epoch の 0xad8f5008()）で RAIN の残高が増えると、V2 型のプール 3 個で
// 「実際の残高 − 帳簿」の余りが出る。同じ取引の中で、その余りを swap の支払いに使い、WPOL・USDT0・USDC を owner に送る契約。
// 元手・借入は無い。先を越されていれば最初の呼び出しで取り消す（失うのは約 6 万ガスだけ）。呼んだ人に出る RAIN はプールに入れ、手元に残さない。
interface IPair {
    function token0() external view returns (address);
    function getReserves() external view returns (uint112 r0, uint112 r1, uint32 t);
    function swap(uint256 out0, uint256 out1, address to, bytes calldata data) external;
}

interface IERC20 {
    function balanceOf(address who) external view returns (uint256);
    function transfer(address to, uint256 a) external returns (bool);
}

contract RainEpochTaker {
    address public owner; // slot 0
    address public epoch; // slot 1
    address public rain; // slot 2
    address public poolA; // slot 3：WPOL のプール（minOut はここの受け取り）
    address public poolB; // slot 4：USDT0
    address public poolC; // slot 5：USDC

    error NotOwner();
    error EpochFailed();
    error NotEnough(uint256 got, uint256 want);
    error TokenCallFailed();

    constructor(address _owner, address _epoch, address _rain, address _poolA, address _poolB, address _poolC) {
        owner = _owner;
        epoch = _epoch;
        rain = _rain;
        poolA = _poolA;
        poolB = _poolB;
        poolC = _poolC;
    }

    /// minOut：最初のプールで受け取る WPOL の下限。戻り値は 3 つのプールの受け取り。
    function take(uint256 minOut) external returns (uint256 a, uint256 b, uint256 c) {
        if (msg.sender != owner) revert NotOwner();
        (bool ok,) = epoch.call(hex"ad8f5008");
        if (!ok) revert EpochFailed();
        address r = rain;
        address p = poolA;
        uint256 mine = IERC20(r).balanceOf(address(this));
        if (mine > 0 && !IERC20(r).transfer(p, mine)) revert TokenCallFailed();
        a = _pull(p, r);
        if (a < minOut || a == 0) revert NotEnough(a, minOut);
        b = _pull(poolB, r);
        c = _pull(poolC, r);
    }

    /// プールの余りの RAIN で買えるだけ買い、owner に送る（手数料 0.3%）。余りが無い・買えないプールは飛ばす。
    function _pull(address p, address r) internal returns (uint256 out) {
        (uint112 r0, uint112 r1,) = IPair(p).getReserves();
        bool first = IPair(p).token0() == r;
        (uint256 rin, uint256 rout) = first ? (uint256(r0), uint256(r1)) : (uint256(r1), uint256(r0));
        uint256 bal = IERC20(r).balanceOf(p);
        if (bal <= rin) return 0;
        uint256 x = (bal - rin) * 997;
        out = x * rout / (rin * 1000 + x);
        if (out == 0) return 0;
        try IPair(p).swap(first ? 0 : out, first ? out : 0, owner, "") {} catch {
            out = 0;
        }
    }

    /// 契約に残ったトークンを owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        if (!IERC20(token).transfer(owner, amount)) revert TokenCallFailed();
    }
}
