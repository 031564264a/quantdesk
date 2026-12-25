// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
interface T { function balanceOf(address) external view returns (uint256); }
contract P {
  receive() external payable {}
  // 1 つの入口ごとに PLS を amt だけ入れ、token の増えた枚数を返す。1 件ずつ戻すので互いに影響しない
  function one(address to, address token, uint256 amt, uint256 fw, bytes calldata d) external returns (uint256) {
    uint256 a = T(token).balanceOf(address(this));
    (bool ok,) = to.call{value: amt, gas: fw}(d);
    uint256 g = ok ? T(token).balanceOf(address(this)) - a : 0;
    assembly { mstore(0, g) revert(0, 32) }
  }
  function many(address[] calldata tk, bytes[] calldata d, uint256 amt, uint256 fw) external returns (uint256[] memory r) {
    r = new uint256[](tk.length * d.length);
    for (uint256 i; i < tk.length; i++) for (uint256 j; j < d.length; j++) {
      try this.one{gas: fw + 150000}(tk[i], tk[i], amt, fw, d[j]) returns (uint256) {} catch (bytes memory b) {
        if (b.length == 32) r[i * d.length + j] = abi.decode(b, (uint256));
      }
    }
  }
}
