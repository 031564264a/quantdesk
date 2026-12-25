// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// 試算の時だけ、仮の番地（開く前はタイムロックの番地）に置く、まとめて呼ぶだけのもの。本番のチェーンには置かない。
contract Multi {
    struct C { address to; bytes data; }
    struct R { bool ok; bytes ret; }
    function tryAggregate(bool, C[] calldata c) external returns (R[] memory r) {
        r = new R[](c.length);
        for (uint256 i; i < c.length; ++i) (r[i].ok, r[i].ret) = c[i].to.call(c[i].data);
    }
}
