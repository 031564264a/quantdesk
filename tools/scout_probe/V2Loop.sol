// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
interface T { function balanceOf(address) external view returns (uint256); function transfer(address, uint256) external returns (bool); function deposit() external payable; }
interface V { function token0() external view returns (address); function getReserves() external view returns (uint112, uint112, uint32); function swap(uint256, uint256, address, bytes calldata) external; }
/// 試しだけ（eth_call の状態の上書きで置く。チェーンには出さない）。ラップした native から V2 の池を順に通って戻った時の増えた枚数を返す。
contract V2Loop {
  function hop(address p, address tin, uint256 fee) external { require(msg.sender == address(this)); _hop(p, tin, fee); }
  function _hop(address p, address tin, uint256 fee) internal {
    (uint256 r0, uint256 r1,) = V(p).getReserves();
    bool z = V(p).token0() == tin;
    (uint256 ri, uint256 ro) = z ? (r0, r1) : (r1, r0);
    uint256 x = (T(tin).balanceOf(p) - ri) * fee;
    uint256 o = x * ro / (ri * 10000 + x);
    V(p).swap(z ? 0 : o, z ? o : 0, address(this), "");
  }
  function one(address w, uint256 amt, address[] calldata path) external {
    T(w).deposit{value: amt}();
    uint256 b0 = T(w).balanceOf(address(this)) - amt;
    address tin = w; uint256 have = amt;
    for (uint256 i; i < path.length; i += 2) {
      address p = path[i]; address tout = path[i + 1];
      uint256 o0 = T(tout).balanceOf(address(this));
      if (tout == w) o0 = b0;
      (bool k, bytes memory d) = tin.call(abi.encodeWithSelector(T.transfer.selector, p, have));
      require(k && (d.length == 0 || abi.decode(d, (bool))), "t");
      bool ok;
      uint16[5] memory f = [uint16(9990), 9980, 9970, 9950, 9900];
      for (uint256 j; j < 5 && !ok; j++) { try this.hop(p, tin, f[j]) { ok = true; } catch {} }
      require(ok, "s");
      have = T(tout).balanceOf(address(this)) - o0; tin = tout;
    }
    uint256 g = have > amt ? have - amt : 0;
    assembly { mstore(0, g) revert(0, 32) }
  }
  function many(address w, uint256[] calldata amt, address[][] calldata path) external returns (uint256[] memory r) {
    r = new uint256[](amt.length);
    for (uint256 i; i < amt.length; i++) {
      try this.one{gas: 2500000}(w, amt[i], path[i]) {} catch (bytes memory b) { if (b.length == 32) r[i] = abi.decode(b, (uint256)); }
    }
  }
  receive() external payable {}
}
