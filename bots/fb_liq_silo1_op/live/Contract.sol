// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// Silo v1 の清算（公開の flashLiquidate）。元手なし・1 取引：
// silo が借り手の担保を全部この契約に渡す → Uniswap v3 のプールで借金の通貨に替える → repayFor で借金を全部返す → 残りを利益として owner へ。
// 返しきれない・利益が minProfit 未満・途中の通貨が残るときは全部取り消す（失うのはガス代だけ）。
interface IERC20 {
    function balanceOf(address who) external view returns (uint256);
}

interface ISilo {
    function flashLiquidate(address[] calldata users, bytes calldata data) external;
    function repayFor(address asset, address borrower, uint256 amount) external;
}

interface IV3Pool {
    function token0() external view returns (address);
    function token1() external view returns (address);
    function swap(address to, bool zeroForOne, int256 amount, uint160 limit, bytes calldata data) external returns (int256, int256);
}

contract SiloFlashLiquidator {
    struct Step {
        address pool; // Uniswap v3 のプール
        address tokenIn;
        uint256 amount; // 0 なら、その時に持っている全部
    }

    address public owner;
    address private silo; // 清算の間だけ、相手の silo
    address private pool; // 交換の間だけ、相手のプール
    address private payToken;

    error NotOwner();
    error Busy();
    error BadCallback();
    error TokenCallFailed();
    error NotEnoughProfit(uint256 got, uint256 want);
    error Leftover(address token);

    constructor(address _owner) {
        owner = _owner;
    }

    // debts：返す借金の通貨。pre：返す前の交換。post：返した後に残りを profitToken へ替える交換。
    // tokens：終わりに 1 つも残っていてはいけない通貨（profitToken 以外）
    function liquidate(address _silo, address user, address[] calldata debts, Step[] calldata pre, Step[] calldata post, address[] calldata tokens, address profitToken, uint256 minProfit)
        external
        returns (uint256 profit)
    {
        if (msg.sender != owner) revert NotOwner();
        if (silo != address(0)) revert Busy();
        uint256 before = IERC20(profitToken).balanceOf(address(this));
        address[] memory users = new address[](1);
        users[0] = user;
        silo = _silo;
        ISilo(_silo).flashLiquidate(users, abi.encode(debts, pre));
        silo = address(0);
        for (uint256 i; i < post.length; ++i) _swap(post[i]);
        profit = IERC20(profitToken).balanceOf(address(this)) - before;
        if (profit == 0 || profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        for (uint256 i; i < tokens.length; ++i) {
            if (tokens[i] != profitToken && IERC20(tokens[i]).balanceOf(address(this)) != 0) revert Leftover(tokens[i]);
        }
        _call(profitToken, abi.encodeWithSignature("transfer(address,uint256)", owner, profit));
    }

    // silo が担保を渡した後に呼ぶ。呼べるのは、いま清算している silo だけ
    function siloLiquidationCallback(address user, address[] calldata, uint256[] calldata, uint256[] calldata, bytes calldata data) external {
        if (msg.sender != silo || silo == address(0)) revert BadCallback();
        (address[] memory debts, Step[] memory pre) = abi.decode(data, (address[], Step[]));
        for (uint256 i; i < pre.length; ++i) _swap(pre[i]);
        for (uint256 i; i < debts.length; ++i) {
            _call(debts[i], abi.encodeWithSignature("approve(address,uint256)", msg.sender, type(uint256).max));
            ISilo(msg.sender).repayFor(debts[i], user, type(uint256).max);
            _call(debts[i], abi.encodeWithSignature("approve(address,uint256)", msg.sender, 0));
        }
    }

    function uniswapV3SwapCallback(int256 d0, int256 d1, bytes calldata) external {
        if (msg.sender != pool || pool == address(0)) revert BadCallback();
        _call(payToken, abi.encodeWithSignature("transfer(address,uint256)", msg.sender, uint256(d0 > 0 ? d0 : d1)));
    }

    // 置き忘れた通貨を owner へ
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        _call(token, abi.encodeWithSignature("transfer(address,uint256)", owner, amount));
    }

    function _swap(Step memory s) private {
        uint256 amount = s.amount == 0 ? IERC20(s.tokenIn).balanceOf(address(this)) : s.amount;
        if (amount == 0) return;
        bool zero = IV3Pool(s.pool).token0() == s.tokenIn;
        if (!zero && IV3Pool(s.pool).token1() != s.tokenIn) revert BadCallback();
        (pool, payToken) = (s.pool, s.tokenIn);
        IV3Pool(s.pool).swap(address(this), zero, int256(amount), zero ? 4295128740 : 1461446703485210103287273052203988822378723970341, "");
        pool = address(0);
    }

    function _call(address token, bytes memory data) private {
        (bool ok, bytes memory r) = token.call(data);
        if (!ok || (r.length != 0 && !abi.decode(r, (bool)))) revert TokenCallFailed();
    }
}
