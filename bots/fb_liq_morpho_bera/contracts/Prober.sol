// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// 試算だけの道具（デプロイしない。eth_call の state override で仮の owner のアドレスに置く）。
/// 同じ状態から、いくつもの大きさと道の清算を 1 回の eth_call で試す。1 つ試すごとに取り消すので、互いに影響しない。
contract Prober {
    uint256 private constant EACH = 2_200_000;

    /// ok[i]＝1 なら val[i] は利益、0 なら val[i] は取り消しの理由（返ってきたデータの最初の 32 バイト）。
    function many(address bot, bytes[] calldata cs) external returns (uint256[] memory ok, uint256[] memory val) {
        ok = new uint256[](cs.length);
        val = new uint256[](cs.length);
        for (uint256 i = 0; i < cs.length; i++) {
            try this.one(bot, cs[i]) {}
            catch (bytes memory r) {
                if (r.length == 64) (ok[i], val[i]) = abi.decode(r, (uint256, uint256));
            }
        }
    }

    /// 必ず取り消す（結果は取り消しのデータで返す）。
    function one(address bot, bytes calldata c) external {
        require(msg.sender == address(this), "self");
        (bool ok, bytes memory r) = bot.call{gas: EACH}(c);
        assembly {
            mstore(0, ok)
            mstore(32, 0)
            if gt(mload(r), 3) { mstore(32, mload(add(r, 32))) }
            revert(0, 64)
        }
    }
}
