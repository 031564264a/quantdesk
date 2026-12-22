// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// Enosys Loans（Flare、Liquity v2 と同じ作り）の割れた Trove を清算し（誰でも呼べる関数。借入は Stability Pool が払うので元手は要らない）、
// 呼んだ人に出る報酬（固定の 0.1 WFLR ＋ 担保の一部）を、同じ取引の中で全部 WFLR にして owner に送る契約。
// 清算できる市場は constructor で決めた 4 つだけ（0 = FXRP、1 = WFLR、2 = stXRP、3 = sFLR）。担保は決めた 5 つのプールだけで売る。
// WFLR が minOut に届かなければ全部取り消す（失うのはガス代だけ）。
interface ITroveManager {
    function batchLiquidateTroves(uint256[] calldata ids) external;
}

interface IPool {
    function token0() external view returns (address);
    function token1() external view returns (address);
    function swap(address to, bool zeroForOne, int256 amount, uint160 limit, bytes calldata data) external returns (int256, int256);
}

interface IERC20 {
    function balanceOf(address who) external view returns (uint256);
    function transfer(address to, uint256 a) external returns (bool);
}

contract EnosysLiquidator {
    address public owner; // slot 0
    address public wflr; // slot 1
    address[4] public managers; // slot 2〜5
    address[5] public pools; // slot 6〜10：stXRP/FXRP、WFLR/FXRP、FXRP/USDT0、WFLR/USDT0、sFLR/WFLR
    address public stxrp; // slot 11
    address public fxrp; // slot 12
    address public usdt0; // slot 13
    address public sflr; // slot 14
    address private curPool; // slot 15：いま swap を呼んでいるプール（それ以外は 0）
    address private curToken; // slot 16：そのプールに払うトークン

    uint160 private constant MIN_LIMIT = 4295128740; // TickMath.MIN_SQRT_RATIO + 1
    uint160 private constant MAX_LIMIT = 1461446703485210103287273052203988822378723970341; // MAX_SQRT_RATIO - 1

    error NotOwner();
    error NotPool();
    error NotAllSold(uint256 left);
    error NotEnough(uint256 got, uint256 want);
    error TokenCallFailed();

    constructor(address _owner, address _wflr, address tmFxrp, address tmWflr, address tmStxrp, address tmSflr, address pStxrpFxrp, address pWflrFxrp, address pFxrpUsdt, address pWflrUsdt, address pSflrWflr) {
        owner = _owner;
        wflr = _wflr;
        managers = [tmFxrp, tmWflr, tmStxrp, tmSflr];
        pools = [pStxrpFxrp, pWflrFxrp, pFxrpUsdt, pWflrUsdt, pSflrWflr];
        stxrp = IPool(pools[0]).token0();
        fxrp = IPool(pools[0]).token1();
        usdt0 = IPool(pools[2]).token1();
        sflr = IPool(pools[4]).token0();
    }

    /// market は 0〜3（それ以外は配列の外で取り消し）。viaUsdt は FXRP の売り道（true = USDT0 を通す、false = 直接 WFLR）。戻り値は owner に送った WFLR。
    /// もう清算された・まだ割れていない Trove は TroveManager が飛ばす。1 つも無ければ TroveManager が取り消す。
    function liquidate(uint256 market, uint256[] calldata ids, bool viaUsdt, uint256 minOut) external returns (uint256 got) {
        if (msg.sender != owner) revert NotOwner();
        ITroveManager(managers[market]).batchLiquidateTroves(ids);
        if (market == 2) _sell(0, stxrp);
        if (market == 0 || market == 2) {
            if (viaUsdt) {
                _sell(2, fxrp);
                _sell(3, usdt0);
            } else {
                _sell(1, fxrp);
            }
        }
        if (market == 3) _sell(4, sflr);
        got = IERC20(wflr).balanceOf(address(this));
        if (got < minOut || got == 0) revert NotEnough(got, minOut);
        if (!IERC20(wflr).transfer(owner, got)) revert TokenCallFailed();
    }

    /// 持っている token を全部、決めたプールで売る。売れ残れば取り消す。
    function _sell(uint256 i, address token) private {
        uint256 bal = IERC20(token).balanceOf(address(this));
        if (bal == 0) return;
        address p = pools[i];
        bool zeroForOne = IPool(p).token0() == token;
        (curPool, curToken) = (p, token);
        IPool(p).swap(address(this), zeroForOne, int256(bal), zeroForOne ? MIN_LIMIT : MAX_LIMIT, "");
        (curPool, curToken) = (address(0), address(0));
        uint256 left = IERC20(token).balanceOf(address(this));
        if (left != 0) revert NotAllSold(left);
    }

    /// 売り場への支払い。いま呼んでいる、決めたプールにだけ払う。Algebra 型のプールの名前。
    function algebraSwapCallback(int256 amount0, int256 amount1, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0)) revert NotPool();
        if (!IERC20(curToken).transfer(msg.sender, uint256(amount0 > 0 ? amount0 : amount1))) revert TokenCallFailed();
    }

    /// 同じもの。Enosys のプールの名前。
    function enosysdexV3SwapCallback(int256 amount0, int256 amount1, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0)) revert NotPool();
        if (!IERC20(curToken).transfer(msg.sender, uint256(amount0 > 0 ? amount0 : amount1))) revert TokenCallFailed();
    }

    /// 契約に残ったトークンを owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        if (!IERC20(token).transfer(owner, amount)) revert TokenCallFailed();
    }
}
