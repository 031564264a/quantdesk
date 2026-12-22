// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// 売り道の見積もり（デプロイしない。unit.py が state override で仮のアドレスに置き、eth_call するだけ）。
/// 集中流動性のプール（Uniswap v3 型・Algebra 型）の swap を呼び、支払いの呼び戻しの中で額を持って取り消す（QuoterV2 と同じやり方）。
/// 渡した量を売り切れない道・動かない道は 0。
interface ICLPool {
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1);
}

contract Quoter {
    struct Hop {
        address pool;
        address tokenOut;
    }

    struct Ask {
        Hop[] hops;
        address tokenIn;
        uint256 amount;
    }

    function quote(Ask[] calldata asks) external returns (uint256[] memory out) {
        out = new uint256[](asks.length);
        for (uint256 i = 0; i < asks.length; i++) {
            address tokenIn = asks[i].tokenIn;
            uint256 amt = asks[i].amount;
            for (uint256 j = 0; j < asks[i].hops.length && amt > 0; j++) {
                Hop calldata h = asks[i].hops[j];
                amt = _one(h.pool, tokenIn < h.tokenOut, amt);
                tokenIn = h.tokenOut;
            }
            out[i] = amt;
        }
    }

    function _one(address pool, bool zeroForOne, uint256 amount) private returns (uint256) {
        if (pool.code.length == 0) return 0;
        try ICLPool(pool).swap{gas: 2500000}(
            address(this), zeroForOne, int256(amount),
            zeroForOne ? 4295128740 : 1461446703485210103287273052203988822378723970341, ""
        ) {
            return 0;
        } catch (bytes memory e) {
            if (e.length != 64) return 0;
            (uint256 paid, uint256 got) = abi.decode(e, (uint256, uint256));
            return paid == amount ? got : 0;
        }
    }

    function uniswapV3SwapCallback(int256 a0, int256 a1, bytes calldata) external pure {
        _stop(a0, a1);
    }

    function algebraSwapCallback(int256 a0, int256 a1, bytes calldata) external pure {
        _stop(a0, a1);
    }

    function _stop(int256 a0, int256 a1) private pure {
        (uint256 paid, uint256 got) = a0 > 0 ? (uint256(a0), uint256(-a1)) : (uint256(a1), uint256(-a0));
        assembly {
            mstore(0, paid)
            mstore(32, got)
            revert(0, 64)
        }
    }
}
