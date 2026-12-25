// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// PulseChain に写った Lido で stETH を定価（1 PLS ＝ 1 枚）で発行し、同じ取引で v2 の池に売る契約（bots/fb_mint_steth_pls、2026-12-25）。
/// 流れ：池から WPLS を先に受け取る（flash swap）→ 発行に要る分だけ PLS にほどく → submit → stETH を池へ渡して返す → 残りの WPLS が利益。元手は要らない。
/// 1 回の最大損失（guarantor: atomic_revert）：枠が残っていない・利益が minProfit 未満なら全体を取り消し、失うのはガス代だけ。
/// 呼べるのは owner だけ。呼び返しは、自分が始めた交換の中で、その池からだけ受ける。まだどこにもデプロイしていない。
interface ILido {
    function getCurrentStakeLimit() external view returns (uint256);
    function submit(address referral) external payable returns (uint256);
    function sharesOf(address) external view returns (uint256);
    function transferShares(address to, uint256 shares) external returns (uint256);
}

interface IWPLS {
    function balanceOf(address) external view returns (uint256);
    function withdraw(uint256) external;
    function transfer(address to, uint256 amount) external returns (bool);
}

interface IPair {
    function getReserves() external view returns (uint112, uint112, uint32);
    function swap(uint256 amount0Out, uint256 amount1Out, address to, bytes calldata data) external;
}

contract MintSell {
    address public immutable owner;
    ILido public immutable lido;
    IPair public immutable pair;        // token0 = WPLS、token1 = stETH（unit.py が確かめる）
    IWPLS public immutable wpls;
    bool private active;

    error NotOwner();
    error BadCaller();
    error NoRoom(uint256 left);
    error Taken();
    error NoProfit(uint256 got, uint256 need);

    constructor(address owner_, address lido_, address pair_, address wpls_) {
        owner = owner_;
        lido = ILido(lido_);
        pair = IPair(pair_);
        wpls = IWPLS(wpls_);
    }

    receive() external payable {
        if (msg.sender != address(wpls)) revert BadCaller();
    }

    /// 残っている枠（多くて maxMint）を発行して売る。枠が minMint 未満・利益が minProfit（1 以上）未満なら取り消し。
    /// lidoBalance：1 つ前のブロックでの Lido の PLS の残高。同じブロックで先に発行されていれば増えているので、枠を読む（約 3 万ガス）前にやめる。0 なら見ない。
    function mintSell(uint256 minMint, uint256 maxMint, uint256 minProfit, uint256 lidoBalance) external returns (uint256 profit) {
        if (lidoBalance != 0 && address(lido).balance != lidoBalance) revert Taken();
        if (msg.sender != owner) revert NotOwner();
        uint256 n = lido.getCurrentStakeLimit();
        if (n > maxMint) n = maxMint;
        if (n < minMint || n < 1e18 || minProfit == 0) revert NoRoom(n);
        (uint112 r0, uint112 r1,) = pair.getReserves();
        uint256 x = (n - 4) * 997;                 // stETH は口数の端数で数 wei 欠ける
        uint256 out = x * r0 / (uint256(r1) * 1000 + x);
        if (out <= n) revert NoProfit(0, minProfit);
        active = true;
        pair.swap(out, 0, address(this), abi.encode(n));
        active = false;
        profit = wpls.balanceOf(address(this));
        if (profit < minProfit) revert NoProfit(profit, minProfit);
        require(wpls.transfer(owner, profit));
    }

    function uniswapV2Call(address sender, uint256, uint256, bytes calldata data) external {
        if (msg.sender != address(pair) || sender != address(this) || !active) revert BadCaller();
        uint256 n = abi.decode(data, (uint256));
        wpls.withdraw(n);
        lido.submit{value: n}(address(0));
        lido.transferShares(address(pair), lido.sharesOf(address(this)));
    }
}
