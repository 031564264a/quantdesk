// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// 試算の中だけで使う（置かない。eth_call・eth_simulateV1 の state override で仮の番地に置く）。
/// 売り場の値段を limit まで動かしてから、同じ状態で to を試す。動かすお金は、試算の中だけの仮の残高。
contract Push {
    function push(address pool, bool zeroForOne, uint160 limit) public returns (uint256 px) {
        (bool ok,) = pool.call(abi.encodeWithSignature("swap(address,bool,int256,uint160,bytes)", address(this), zeroForOne, int256(1 << 120), limit, bytes("")));
        require(ok);
        (, bytes memory r) = pool.staticcall(abi.encodeWithSignature("slot0()"));
        assembly { px := mload(add(r, 32)) }
    }

    /// push の後に to を呼び、その答え（取り消しの中身も）をそのまま返しながら、全部を取り消す
    function one(address pool, bool zeroForOne, uint160 limit, address to, bytes calldata data) external {
        push(pool, zeroForOne, limit);
        (, bytes memory r) = to.call(data);
        assembly { revert(add(r, 32), mload(r)) }
    }

    /// 売り場からの「払って」（uniswapV3SwapCallback・pancakeV3SwapCallback：先頭の 2 つが小さい番地・大きい番地の量）
    fallback() external {
        (int256 a, int256 b) = abi.decode(msg.data[4:68], (int256, int256));
        (, bytes memory t) = msg.sender.staticcall(abi.encodeWithSignature(a > 0 ? "token0()" : "token1()"));
        (bool ok,) = abi.decode(t, (address)).call(abi.encodeWithSignature("transfer(address,uint256)", msg.sender, uint256(a > 0 ? a : b)));
        require(ok);
    }
}
