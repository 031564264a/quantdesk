// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

interface IT {
    function transfer(address to, uint256 a) external returns (bool);
}

/// 1:1 の包みのまね（dCOMP の withdrawTo と underlying）。cut があれば、その分だけ少なく返す。
contract Wrapped {
    address public underlying;
    uint256 public cut;
    mapping(address => uint256) public balanceOf;

    constructor(address u) {
        underlying = u;
    }

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
    }

    function setCut(uint256 c) external {
        cut = c;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }

    function withdrawTo(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        IT(underlying).transfer(to, a - cut);
        return true;
    }
}
