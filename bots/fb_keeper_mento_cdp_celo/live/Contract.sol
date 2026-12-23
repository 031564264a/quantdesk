// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// Celo の Mento v3 の為替プール（FPMM）を、誰でも呼べる rebalance で補充し、補充された外貨をオラクルの値段で買って、Uniswap v3 で USDT に売る契約。
// 元手なし：先に Uniswap v3 の USDT/USDm から USDm を受け取り、同じ取引の中で外貨を売った USDT で払う。
// 安定プールには預けない（下限 5,000 を越える形は取らない）。USDT が minProfit に届かない・USDm か外貨が残る・補充できない、のどれでも全部取り消す。
interface IERC20 {
    function balanceOf(address who) external view returns (uint256);
    function transfer(address to, uint256 a) external returns (bool);
}

interface IStrategy {
    function rebalance(address pool) external;
}

interface IFpmm {
    function token0() external view returns (address);
    function token1() external view returns (address);
    function getAmountOut(uint256 amountIn, address tokenIn) external view returns (uint256);
    function swap(uint256 out0, uint256 out1, address to, bytes calldata data) external;
}

interface IUniV3Pool {
    function token0() external view returns (address);
    function swap(address to, bool zeroForOne, int256 amount, uint160 limit, bytes calldata data) external returns (int256, int256);
}

contract MentoRefill {
    address public owner; // slot 0
    address public strategy; // slot 1
    address public usdm; // slot 2
    address public usdt; // slot 3
    address public cashPool; // slot 4：Uniswap v3 の USDT/USDm
    address private active; // slot 5：いま swap を呼んでいるプール（コールバックはここからだけ受ける）

    uint160 private constant MIN_LIMIT = 4295128740; // TickMath.MIN_SQRT_RATIO + 1
    uint160 private constant MAX_LIMIT = 1461446703485210103287273052203988822378723970341; // TickMath.MAX_SQRT_RATIO - 1

    error NotOwner();
    error Busy();
    error NotPool();
    error BadPool();
    error Leftover();
    error NotEnoughProfit(uint256 got, uint256 want);
    error TokenCallFailed();

    constructor(address _owner, address _strategy, address _usdm, address _usdt, address _cashPool) {
        owner = _owner;
        strategy = _strategy;
        usdm = _usdm;
        usdt = _usdt;
        cashPool = _cashPool;
    }

    /// fpmm：為替プール（token0 は USDm）。market：外貨/USDT の Uniswap v3。refill：先に補充するか。payUsdm：買うのに払う USDm。戻り値は owner に届いた USDT。
    function run(address fpmm, address market, bool refill, uint256 payUsdm, uint256 minProfit) external returns (uint256 got) {
        if (msg.sender != owner) revert NotOwner();
        if (active != address(0)) revert Busy();
        if (IFpmm(fpmm).token0() != usdm || market == cashPool) revert BadPool();
        address fx = IFpmm(fpmm).token1();
        uint256 usdm0 = IERC20(usdm).balanceOf(address(this));
        uint256 usdt0 = IERC20(usdt).balanceOf(address(this));
        uint256 fx0 = IERC20(fx).balanceOf(address(this));
        if (refill) IStrategy(strategy).rebalance(fpmm);
        _swap(cashPool, usdt, -int256(payUsdm), abi.encode(fpmm, market, fx, payUsdm));
        active = address(0);
        if (IERC20(usdm).balanceOf(address(this)) != usdm0 || IERC20(fx).balanceOf(address(this)) != fx0) revert Leftover();
        uint256 end = IERC20(usdt).balanceOf(address(this));
        got = end > usdt0 ? end - usdt0 : 0;
        if (got == 0 || got < minProfit) revert NotEnoughProfit(got, minProfit);
        _pay(usdt, owner, got);
    }

    /// 1 回目（cashPool）：受け取った USDm で外貨を買い、market で売って、USDT を払う。2 回目（market）：外貨を払う。
    function uniswapV3SwapCallback(int256 d0, int256 d1, bytes calldata data) external {
        if (msg.sender != active || active == address(0)) revert NotPool();
        uint256 owed = uint256(d0 > 0 ? d0 : d1);
        if (msg.sender != cashPool) {
            _pay(abi.decode(data, (address)), msg.sender, owed);
            return;
        }
        (address fpmm, address market, address fx, uint256 payUsdm) = abi.decode(data, (address, address, address, uint256));
        uint256 out = IFpmm(fpmm).getAmountOut(payUsdm, usdm);
        _pay(usdm, fpmm, payUsdm);
        IFpmm(fpmm).swap(0, out, address(this), "");
        _swap(market, fx, int256(out), abi.encode(fx));
        active = cashPool;
        _pay(usdt, msg.sender, owed);
    }

    /// pool で tokenIn を渡して反対側を受け取る（amount が正なら渡す量、負なら受け取る量）。
    function _swap(address pool, address tokenIn, int256 amount, bytes memory data) private {
        active = pool;
        bool zeroForOne = IUniV3Pool(pool).token0() == tokenIn;
        IUniV3Pool(pool).swap(address(this), zeroForOne, amount, zeroForOne ? MIN_LIMIT : MAX_LIMIT, data);
    }

    function _pay(address token, address to, uint256 a) private {
        if (!IERC20(token).transfer(to, a)) revert TokenCallFailed();
    }

    /// 契約に残ったトークンを owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        _pay(token, owner, amount);
    }
}
