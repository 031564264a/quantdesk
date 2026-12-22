// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// Olympus の古い Cooler（貸し手の契約 3 つ）で、期限を過ぎた貸付を没収し（claimDefaulted：誰でも呼べる規約どおりの関数）、
// 呼んだ人に出る報酬の gOHM を、同じ取引の中で Uniswap v3 で WETH に替えて owner に送る契約。
// 元手・借入は無い。WETH が minOut に届かない・gOHM が残るなら全部取り消す（失うのはガス代だけ）。
interface ILender {
    function claimDefaulted(address[] calldata coolers, uint256[] calldata loans) external;
}

interface IRouter {
    struct Params {
        address tokenIn;
        address tokenOut;
        uint24 fee;
        address recipient;
        uint256 deadline;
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

contract CoolerKeeper {
    address public owner; // slot 0
    address public gohm; // slot 1
    address public weth; // slot 2
    address public router; // slot 3：Uniswap v3 の SwapRouter
    address public lender1; // slot 4
    address public lender2; // slot 5
    address public lender3; // slot 6

    error NotOwner();
    error UnknownLender();
    error NoReward();
    error Leftover(uint256 gohmLeft);
    error NotEnough(uint256 got, uint256 want);
    error TokenCallFailed();

    constructor(address _owner, address _gohm, address _weth, address _router, address _lender1, address _lender2, address _lender3) {
        owner = _owner;
        gohm = _gohm;
        weth = _weth;
        router = _router;
        lender1 = _lender1;
        lender2 = _lender2;
        lender3 = _lender3;
    }

    /// 戻り値は owner に送った WETH。1 件でも先に取られていれば貸し手の契約が取り消す。
    function claim(address lender, address[] calldata coolers, uint256[] calldata loans, uint24 fee, uint256 minOut) external returns (uint256 got) {
        if (msg.sender != owner) revert NotOwner();
        if (lender != lender1 && lender != lender2 && lender != lender3) revert UnknownLender();
        ILender(lender).claimDefaulted(coolers, loans);
        uint256 bal = IERC20(gohm).balanceOf(address(this));
        if (bal == 0) revert NoReward();
        if (!IERC20(gohm).approve(router, bal)) revert TokenCallFailed();
        IRouter(router).exactInputSingle(IRouter.Params(gohm, weth, fee, address(this), block.timestamp, bal, minOut, 0));
        uint256 left = IERC20(gohm).balanceOf(address(this));
        if (left != 0) revert Leftover(left);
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
