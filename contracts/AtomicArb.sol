// SPDX-License-Identifier: MIT
// UNTESTED SKELETON — この環境ではコンパイル・テストしていない。必ずテストネットとフォークで検証すること。
// 循環裁定（バックラン型）専用。他人の取引の前に割り込む（サンドイッチ等）用途には使わないこと。
pragma solidity ^0.8.24;

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
    function transfer(address, uint256) external returns (bool);
}

interface IUniswapV2Pair {
    function getReserves() external view returns (uint112, uint112, uint32);
    function token0() external view returns (address);
    function swap(uint256 amount0Out, uint256 amount1Out, address to, bytes calldata data) external;
}

contract AtomicArb {
    address public immutable owner;

    struct Hop {
        address pair;
        address tokenIn;
        uint16 feeBps;     // 30 = 0.3%
    }

    error NotOwner();
    error Unprofitable(uint256 balanceBefore, uint256 balanceAfter);

    constructor() { owner = msg.sender; }

    modifier onlyOwner() { if (msg.sender != owner) revert NotOwner(); _; }

    /// @notice base トークンを amountIn 投入して hops を順に回り、minProfit 以上増えなければ全体をリバート。
    function execute(address base, uint256 amountIn, Hop[] calldata hops, uint256 minProfit) external onlyOwner {
        uint256 before = IERC20(base).balanceOf(address(this));
        uint256 amount = amountIn;
        IERC20(hops[0].tokenIn).transfer(hops[0].pair, amount);
        for (uint256 i = 0; i < hops.length; i++) {
            Hop calldata h = hops[i];
            IUniswapV2Pair pair = IUniswapV2Pair(h.pair);
            (uint112 r0, uint112 r1,) = pair.getReserves();
            bool zeroIn = pair.token0() == h.tokenIn;
            (uint256 rin, uint256 rout) = zeroIn ? (uint256(r0), uint256(r1)) : (uint256(r1), uint256(r0));
            uint256 inWithFee = amount * (10_000 - h.feeBps);
            uint256 out = (inWithFee * rout) / (rin * 10_000 + inWithFee);
            address to = i + 1 < hops.length ? hops[i + 1].pair : address(this);
            pair.swap(zeroIn ? 0 : out, zeroIn ? out : 0, to, "");
            amount = out;
        }
        uint256 afterBal = IERC20(base).balanceOf(address(this));
        if (afterBal < before + minProfit) revert Unprofitable(before, afterBal);
    }

    function withdraw(address token, uint256 amount) external onlyOwner {
        IERC20(token).transfer(owner, amount);
    }
}
