// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
import "../src/CopyProbe.sol";

contract Tok { mapping(address => uint256) public balanceOf; function mint(address a, uint256 v) external { balanceOf[a] += v; } }
contract Faucet {
    Tok t;
    constructor(Tok _t) { t = _t; }
    function give(address to) external payable { t.mint(to, 5e18); if (msg.value > 0) payable(to).transfer(msg.value / 2); }
    function onlyMe() external pure { revert("no"); }
}

contract CopyProbeTest {
    receive() external payable {}
    function test_probe_measures_deltas_and_reverts() public {
        Tok t = new Tok();
        Faucet f = new Faucet(t);
        CopyProbe p = new CopyProbe();
        payable(address(p)).transfer(2 ether);
        address[] memory toks = new address[](1);
        toks[0] = address(t);
        (bool ok,, int256[] memory d, int256 e) = p.probe(address(f), abi.encodeCall(Faucet.give, (address(p))), 1 ether, toks);
        require(ok && d[0] == 5e18 && e == -0.5 ether, "deltas");
        (ok,, d, e) = p.probe(address(f), abi.encodeCall(Faucet.onlyMe, ()), 0, toks);
        require(!ok && d[0] == 0 && e == 0, "revert");
    }
}
