// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/// 送る直前の「閉じ込めの確認」用の計りもの。デプロイしない：eth_call の state override で、送り手（OWNER）の番地に
/// その 1 回の試算の間だけ置く。だから対象の契約から見た msg.sender・tx.origin は本番と同じ OWNER。
/// 取引の前後で、渡された番地すべての balanceOf（送り手・対象の契約）と native の残高を読む。
contract BalanceProbe {
    uint256 constant NOT_TOKEN = type(uint256).max;
    receive() external payable {}

    function _bal(address t, address who) internal view returns (uint256) {
        require(gasleft() > 1_300_000, "gas");      // 足りないと残高の読み落としになる → 全体を失敗させる（＝送らない）
        (bool ok, bytes memory r) = t.staticcall{gas: 1_000_000}(abi.encodeWithSignature("balanceOf(address)", who));
        return ok && r.length >= 32 ? abi.decode(r, (uint256)) : NOT_TOKEN;
    }

    function _all(address to, address[] calldata toks) internal view returns (uint256[] memory v) {
        uint256 n = toks.length;
        v = new uint256[](2 * n + 2);
        for (uint256 i; i < n; ++i) {
            v[2 * i] = _bal(toks[i], address(this));
            v[2 * i + 1] = _bal(toks[i], to);
        }
        v[2 * n] = address(this).balance;
        v[2 * n + 1] = to.balance;
    }

    function probe(address to, bytes calldata data, address[] calldata toks)
        external returns (uint256[] memory a, uint256[] memory b)
    {
        a = _all(to, toks);
        (bool ok, bytes memory r) = to.call(data);
        if (!ok) { assembly { revert(add(r, 32), mload(r)) } }
        b = _all(to, toks);
    }
}
