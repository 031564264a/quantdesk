// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// USDN（SmarDex）の割れた建玉を清算し（誰でも呼べる関数）、呼んだ人に出る報酬の wstETH を、
// 同じ取引の中で Uniswap v3 のルーターで WETH に替えて owner に送る契約。
// 元手・借入は無い。WETH が minOut に届かなければ全部取り消す（失うのはガス代だけ）。
interface IUsdn {
    function liquidate(bytes calldata currentPriceData) external;
}

interface IRouter {
    struct Params {
        address tokenIn;
        address tokenOut;
        uint24 fee;
        address recipient;
        uint256 amountIn;
        uint256 amountOutMinimum;
        uint160 sqrtPriceLimitX96;
    }

    function exactInputSingle(Params calldata p) external returns (uint256);
}

interface IERC20 {
    function balanceOf(address who) external view returns (uint256);
    function transfer(address to, uint256 a) external returns (bool);
    function approve(address who, uint256 a) external returns (bool);
}

contract UsdnLiquidator {
    address public owner; // slot 0
    address public usdn; // slot 1
    address public wsteth; // slot 2
    address public weth; // slot 3
    address public router; // slot 4

    error NotOwner();
    error NoReward();
    error NotEnough(uint256 got, uint256 want);
    error TokenCallFailed();

    constructor(address _owner, address _usdn, address _wsteth, address _weth, address _router) {
        owner = _owner;
        usdn = _usdn;
        wsteth = _wsteth;
        weth = _weth;
        router = _router;
    }

    /// 戻り値は owner に送った WETH。割れた建玉が無ければ報酬が出ないので取り消し。
    function run(bytes calldata priceData, uint256 minOut) external returns (uint256 got) {
        if (msg.sender != owner) revert NotOwner();
        IUsdn(usdn).liquidate(priceData);
        uint256 bal = IERC20(wsteth).balanceOf(address(this));
        if (bal == 0) revert NoReward();
        if (!IERC20(wsteth).approve(router, bal)) revert TokenCallFailed();
        IRouter(router).exactInputSingle(IRouter.Params(wsteth, weth, 100, address(this), bal, 1, 0));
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
