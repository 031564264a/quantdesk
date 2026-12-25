// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
// 読むだけの仮の契約（eth_call の state override で置く）。PulseChain の Purchase/Redeem（定額の売り場）を持つトークンを全部の池から探す
contract D {
  function _u(address t, bytes memory d, uint256 g) internal view returns (bool ok, uint256 v) {
    assembly { ok := staticcall(g, t, add(d, 32), mload(d), 0, 32) if lt(returndatasize(), 32) { ok := 0 } if ok { v := mload(0) } }
  }
  // 池 i ごとに token0・token1
  function pairs(address f, uint256 s, uint256 n) external view returns (bytes memory o) {
    o = new bytes(n * 60);
    for (uint256 i; i < n; i++) {
      (bool k, uint256 p) = _u(f, abi.encodeWithSelector(0x1e3dd18b, s + i), 30000);
      if (!k) break;
      (, uint256 a) = _u(address(uint160(p)), abi.encodeWithSelector(0x0dfe1681), 30000);
      (, uint256 b) = _u(address(uint160(p)), abi.encodeWithSelector(0xd21220a7), 30000);
      assembly { let q := add(add(o, 32), mul(i, 60)) mstore(q, shl(96, a)) mstore(add(q, 20), shl(96, b)) let l := shl(96, p) 
        let w := mload(add(q, 40)) mstore(add(q, 40), or(l, and(w, 0xffffffffffffffffffffffff))) }
    }
  }
  // GetMarketRate(pay) を答えるか（1）・その値・自分の在庫
  function doors(address[] calldata t, address pay, bytes4 s) external view returns (uint256[] memory o) {
    o = new uint256[](t.length * 3);
    for (uint256 i; i < t.length; i++) {
      (bool k, uint256 v) = _u(t[i], abi.encodeWithSelector(s, pay), 40000);
      if (!k) continue;
      o[3 * i] = 1; o[3 * i + 1] = v;
      (, o[3 * i + 2]) = _u(t[i], abi.encodeWithSelector(0x70a08231, t[i]), 60000);
    }
  }
  // 池ごとの残高（r0・r1）
  function res(address[] calldata p) external view returns (uint256[] memory o) {
    o = new uint256[](p.length * 2);
    for (uint256 i; i < p.length; i++) { address q = p[i];
      assembly { mstore(0, shl(224, 0x0902f1ac)) let k := staticcall(40000, q, 0, 4, 0, 64) if and(k, gt(returndatasize(), 63)) { let w := add(add(o, 32), mul(i, 64)) mstore(w, mload(0)) mstore(add(w, 32), mload(32)) } } }
  }
  // 売り場 d ごと・払う通貨 q ごとの GetMarketRate（0 と答えなしは 0）と、売り場が持つ q の残高
  function matrix(address[] calldata d, address[] calldata q, bytes4 s) external view returns (uint256[] memory o) {
    o = new uint256[](d.length * q.length);
    for (uint256 i; i < d.length; i++) for (uint256 j; j < q.length; j++) (, o[i * q.length + j]) = _u(d[i], abi.encodeWithSelector(s, q[j]), 30000);
  }
  function codes(address[] calldata t) external view returns (bytes[] memory o) {
    o = new bytes[](t.length);
    for (uint256 i; i < t.length; i++) o[i] = t[i].code;
  }
  // t の関数 s を a を並べて呼び、総発行・自分の在庫がいくら増えたかと使ったガスを返す
  function trig(address t, bytes4[] calldata s, uint256 a) external returns (uint256[] memory o) {
    o = new uint256[](s.length * 3);
    for (uint256 i; i < s.length; i++) {
      (, uint256 b0) = _u(t, abi.encodeWithSelector(0x18160ddd), 60000);
      (, uint256 h0) = _u(t, abi.encodeWithSelector(0x70a08231, t), 60000);
      uint256 g = gasleft();
      (bool k,) = t.call{gas: 1500000}(abi.encodeWithSelector(s[i], a, a, a, a));
      g -= gasleft();
      if (!k) continue;
      (, uint256 b1) = _u(t, abi.encodeWithSelector(0x18160ddd), 60000);
      (, uint256 h1) = _u(t, abi.encodeWithSelector(0x70a08231, t), 60000);
      if (b1 > b0) { o[3 * i] = b1 - b0; o[3 * i + 1] = h1 > h0 ? h1 - h0 : 0; o[3 * i + 2] = g; }
    }
  }
}
