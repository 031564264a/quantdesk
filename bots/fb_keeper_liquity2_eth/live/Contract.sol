// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// Liquity v2（Ethereum）の割れた Trove を清算し（誰でも呼べる関数。借入は Stability Pool が払うので元手は要らない）、
// 呼んだ人に出る報酬（固定の WETH ＋ 担保の一部）を、同じ取引の中で全部 WETH にして owner に送る契約。
// 清算できる市場は constructor で決めた 3 つだけ（0 = WETH、1 = wstETH、2 = rETH）。担保の wstETH・rETH は決めたプールで WETH に売る。
// WETH が minOut に届かなければ全部取り消す（失うのはガス代だけ）。
interface ITroveManager {
    function batchLiquidateTroves(uint256[] calldata ids) external;
}

interface IPool {
    function swap(address to, bool zeroForOne, int256 amount, uint160 limit, bytes calldata data) external returns (int256, int256);
}

interface IERC20 {
    function balanceOf(address who) external view returns (uint256);
    function transfer(address to, uint256 a) external returns (bool);
}

contract TroveLiquidator {
    address public owner; // slot 0
    address public weth; // slot 1
    address[3] public managers; // slot 2〜4
    address[3] public colls; // slot 5〜7：0 番目は WETH
    address[3] public pools; // slot 8〜10：Uniswap v3（token0 = 担保、token1 = WETH）。0 番目は使わない

    uint160 private constant MIN_LIMIT = 4295128740; // TickMath.MIN_SQRT_RATIO + 1

    error NotOwner();
    error NotPool();
    error NotAllSold(uint256 left);
    error NotEnough(uint256 got, uint256 want);
    error TokenCallFailed();

    constructor(address _owner, address _weth, address _tmWeth, address _tmWsteth, address _tmReth, address _wsteth, address _reth, address _poolWsteth, address _poolReth) {
        owner = _owner;
        weth = _weth;
        managers = [_tmWeth, _tmWsteth, _tmReth];
        colls = [_weth, _wsteth, _reth];
        pools = [address(0), _poolWsteth, _poolReth];
    }

    /// market は 0〜2（それ以外は配列の外で取り消し）。戻り値は owner に送った WETH。
    /// もう清算された・まだ割れていない Trove は TroveManager が飛ばす。1 つも無ければ TroveManager が取り消す。
    function liquidate(uint256 market, uint256[] calldata ids, uint256 minOut) external returns (uint256 got) {
        if (msg.sender != owner) revert NotOwner();
        ITroveManager(managers[market]).batchLiquidateTroves(ids);
        if (market != 0) {
            address coll = colls[market];
            uint256 bal = IERC20(coll).balanceOf(address(this));
            if (bal > 0) {
                IPool(pools[market]).swap(address(this), true, int256(bal), MIN_LIMIT, abi.encode(market));
                uint256 left = IERC20(coll).balanceOf(address(this));
                if (left != 0) revert NotAllSold(left);
            }
        }
        got = IERC20(weth).balanceOf(address(this));
        if (got < minOut || got == 0) revert NotEnough(got, minOut);
        if (!IERC20(weth).transfer(owner, got)) revert TokenCallFailed();
    }

    /// 売り場への支払い。決めたプールからしか呼べない（プールは swap を呼んだ相手だけを呼び返す）。
    function uniswapV3SwapCallback(int256 amount0, int256, bytes calldata data) external {
        uint256 market = abi.decode(data, (uint256));
        if (market == 0 || msg.sender != pools[market]) revert NotPool();
        if (!IERC20(colls[market]).transfer(msg.sender, uint256(amount0))) revert TokenCallFailed();
    }

    /// 契約に残ったトークンを owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        if (!IERC20(token).transfer(owner, amount)) revert TokenCallFailed();
    }
}
