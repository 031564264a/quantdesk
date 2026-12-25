// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
interface T { function balanceOf(address) external view returns (uint256); function getReserves() external view returns (uint112,uint112,uint32); function token0() external view returns (address); function swap(uint256,uint256,address,bytes calldata) external; }
contract R {
  struct Q { address a; address pa; address b; address pb; address box; }
  receive() external payable {}
  address constant W = 0xA1077a294dDE1B09bB078844df40758a5D0f9a27;
  function _t(address t, address to, uint256 a) internal { (bool ok,) = t.call(abi.encodeWithSelector(0xa9059cbb, to, a)); require(ok); }
  function _sw(address pair, address tin, uint256 a, bool sync) internal {
    if (!sync) _t(tin, pair, a);
    (uint112 r0, uint112 r1,) = T(pair).getReserves();
    bool z = T(pair).token0() == tin;
    (uint256 ri, uint256 ro) = z ? (uint256(r0), uint256(r1)) : (uint256(r1), uint256(r0));
    uint256 x = (T(tin).balanceOf(pair) - ri) * 9971;
    uint256 o = x * ro / (ri * 10000 + x);
    T(pair).swap(z ? 0 : o, z ? o : 0, address(this), "");
  }
  // WPLS amt → a（組 pa）→ box を d で呼ぶ → b（組 pb）→ WPLS。戻り値は残った WPLS
  function one(Q memory q, uint256 amt, bytes4 s, uint8 kind) external returns (uint256) {
    _sw(q.pa, W, amt, false);
    uint256 n = T(q.a).balanceOf(address(this));
    if (q.a != q.box) { (bool k,) = q.a.call(abi.encodeWithSelector(0x095ea7b3, q.box, type(uint256).max)); require(k); }
    uint256 p = T(q.b).balanceOf(address(this));
    bytes memory d = kind == 0 ? abi.encodeWithSelector(s, n) : kind == 1 ? abi.encodeWithSelector(s) : kind == 2 ? abi.encodeWithSelector(s, n, address(this)) : abi.encodeWithSelector(s, n, address(this), address(this));
    (bool ok,) = q.box.call{gas: 1500000}(d); require(ok);
    uint256 g = T(q.b).balanceOf(address(this)) - p; require(g > 0);
    uint256 w0 = T(W).balanceOf(address(this));
    _sw(q.pb, q.b, g, false);
    uint256 r = T(W).balanceOf(address(this)) - w0;
    assembly { mstore(0, r) revert(0, 32) }
  }
  // 中身の通貨を返す口を、1 口 3 万ガスまでで読む（古いトークンは知らない口で渡したガスを全部使う）
  function und(address[] calldata t, bytes4[] calldata g) external view returns (address[] memory r) {
    r = new address[](t.length * g.length);
    for (uint256 i; i < t.length; i++) for (uint256 j; j < g.length; j++) {
      (bool ok, bytes memory b) = t[i].staticcall{gas: 30000}(abi.encodeWithSelector(g[j]));
      if (ok && b.length == 32) r[i * g.length + j] = address(uint160(uint256(bytes32(b))));
    }
  }
  function many(Q[] memory q, uint256[] memory amts, bytes4[] memory s, uint8[] memory k) external returns (uint256[] memory r) {
    uint256 m = amts.length * s.length;
    r = new uint256[](q.length * m);
    for (uint256 i; i < q.length; i++) for (uint256 j; j < m; j++) {
      uint256 h = j % s.length;
      try this.one{gas: 2500000}(q[i], amts[j / s.length], s[h], k[h]) returns (uint256) {} catch (bytes memory e) {
        if (e.length == 32) r[i * m + j] = abi.decode(e, (uint256));
      }
    }
  }
}
