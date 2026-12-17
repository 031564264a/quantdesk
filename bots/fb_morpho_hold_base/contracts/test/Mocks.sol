// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// tests/test_fb_morpho_hold_*.py が anvil に置く、Morpho Blue の清算のまね（本番では使わない）。

contract Token {
    uint256 private pad0; // 残高の mapping を slot 3 に置く（WETH9 と同じ並び）
    uint256 private pad1;
    uint256 private pad2;
    mapping(address => uint256) public balanceOf; // slot 3
    mapping(address => mapping(address => uint256)) public allowance; // slot 4

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }

    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        allowance[f][msg.sender] -= a;
        balanceOf[f] -= a;
        balanceOf[to] += a;
        return true;
    }
}

/// 残高を変わった場所に置くトークン（override で残高を置けない例）。
contract OddToken {
    mapping(bytes32 => uint256) private bal;

    function balanceOf(address a) external view returns (uint256) {
        return bal[keccak256(abi.encode("odd", a))];
    }

    function allowance(address, address) external pure returns (uint256) {
        return 0;
    }
}

struct MarketParams {
    address loanToken;
    address collateralToken;
    address oracle;
    address irm;
    uint256 lltv;
}

/// 清算だけのまね：取る担保 seized を渡し、返済 = seized × price / 1e36 × 1e18 / lif を送り主から引き取る。
contract MockMorphoBlue {
    uint256 public price;
    uint256 public lif;
    mapping(address => bool) public unhealthy;

    function set(uint256 p, uint256 l, address u) external {
        price = p;
        lif = l;
        unhealthy[u] = true;
    }

    function liquidate(MarketParams memory mp, address borrower, uint256 seizedAssets, uint256 repaidShares, bytes memory data)
        external
        returns (uint256, uint256)
    {
        require(unhealthy[borrower], "position is healthy");
        require((seizedAssets == 0) != (repaidShares == 0), "inconsistent input");
        require(data.length == 0, "no callback");
        uint256 repaid;
        if (seizedAssets > 0) {
            repaid = seizedAssets * price / 1e36 * 1e18 / lif;
        } else {
            repaid = repaidShares / 1e6;
            seizedAssets = repaid * lif / 1e18 * 1e36 / price;
        }
        Token(mp.collateralToken).transfer(msg.sender, seizedAssets);
        Token(mp.loanToken).transferFrom(msg.sender, address(this), repaid);
        return (seizedAssets, repaid);
    }
}
