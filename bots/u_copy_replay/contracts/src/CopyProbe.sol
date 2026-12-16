// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// paper 専用の試し打ち用の契約（eth_call の state override で置くだけ。デプロイしない）。
/// 稼ぎ手の取引と同じ呼び出しを、この契約から出したときの残高の増減（トークンと ETH）を返す。
contract CopyProbe {
    function probe(address target, bytes calldata data, uint256 value, address[] calldata tokens)
        external
        returns (bool ok, bytes memory ret, int256[] memory deltas, int256 ethDelta)
    {
        uint256 n = tokens.length;
        uint256[] memory b0 = new uint256[](n);
        for (uint256 i; i < n; ++i) b0[i] = _bal(tokens[i]);
        uint256 e0 = address(this).balance;
        (ok, ret) = target.call{value: value}(data);
        deltas = new int256[](n);
        for (uint256 i; i < n; ++i) deltas[i] = int256(_bal(tokens[i])) - int256(b0[i]);
        ethDelta = int256(address(this).balance) - int256(e0);
    }

    function _bal(address t) internal view returns (uint256) {
        (bool s, bytes memory r) = t.staticcall(abi.encodeWithSelector(0x70a08231, address(this)));
        return s && r.length >= 32 ? abi.decode(r, (uint256)) : 0;
    }

    receive() external payable {}
}
