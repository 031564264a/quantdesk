// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// tests/test_fb_redeem_reth_eth.py だけが使う偽物。本番には使わない。
contract Tok {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function mint(address a, uint256 v) external {
        balanceOf[a] += v;
    }

    function approve(address s, uint256 v) external returns (bool) {
        allowance[msg.sender][s] = v;
        return true;
    }

    function transfer(address b, uint256 v) external returns (bool) {
        balanceOf[msg.sender] -= v;
        balanceOf[b] += v;
        return true;
    }

    function transferFrom(address a, address b, uint256 v) external returns (bool) {
        allowance[a][msg.sender] -= v;
        balanceOf[a] -= v;
        balanceOf[b] += v;
        return true;
    }
}

contract Weth is Tok {
    function deposit() external payable {
        balanceOf[msg.sender] += msg.value;
    }
}

/// 契約にある ETH の分だけ、定価で戻せる rETH。keep は「焼き残し」を起こすため。
contract Reth is Tok {
    uint256 public rate = 1.2 ether;
    uint256 public keep;

    receive() external payable {}

    function setKeep(uint256 k) external {
        keep = k;
    }

    function getTotalCollateral() external view returns (uint256) {
        return address(this).balance;
    }

    function getRethValue(uint256 e) external view returns (uint256) {
        return e * 1 ether / rate;
    }

    function burn(uint256 v) external {
        balanceOf[msg.sender] -= v - keep;
        uint256 e = v * rate / 1 ether;
        require(e <= address(this).balance, "Insufficient ETH balance for exchange");
        (bool ok,) = msg.sender.call{value: e}("");
        require(ok);
    }
}

/// 開くまでは持ち主でない人を断る minipool。
contract Minipool {
    address reth;
    bool public open;

    constructor(address r) {
        reth = r;
    }

    receive() external payable {}

    function setOpen(bool o) external {
        open = o;
    }

    function distributeBalance(bool) external {
        require(open, "Only owner can distribute right now");
        (bool ok,) = reth.call{value: address(this).balance}("");
        require(ok);
    }
}

interface ITake {
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external;
    function uniswapV3SwapCallback(int256 a0, int256 a1, bytes calldata data) external;
}

contract Morpho {
    function flashLoan(address token, uint256 assets, bytes calldata data) external {
        Tok(token).transfer(msg.sender, assets);
        ITake(msg.sender).onMorphoFlashLoan(assets, data);
        Tok(token).transferFrom(msg.sender, address(this), assets);
    }

    function poke(address bot, bytes calldata data) external {
        ITake(bot).onMorphoFlashLoan(1, data);
    }
}

/// 1 枚 price（WETH、1e18）で rETH を depth 枚まで売る。上限の値段が price より安ければ、本物と同じく断る（SPL）。
contract Pool {
    address weth;
    address reth;
    uint256 price;
    uint256 depth;
    uint256 sqrtX96;

    constructor(address w, address r, uint256 p, uint256 d, uint256 s) {
        (weth, reth, price, depth, sqrtX96) = (w, r, p, d, s);
    }

    function swap(address to, bool zeroForOne, int256 amount, uint160 limit, bytes calldata data) external returns (int256 a0, int256 a1) {
        require(zeroForOne == (weth < reth), "side");
        require(amount < 0, "exact output only");
        require(zeroForOne ? limit < sqrtX96 : limit > sqrtX96, "SPL");
        uint256 out = uint256(-amount) > depth ? depth : uint256(-amount);
        depth -= out;
        uint256 cost = out * price / 1 ether + 1;
        Tok(reth).transfer(to, out);
        (a0, a1) = zeroForOne ? (int256(cost), -int256(out)) : (-int256(out), int256(cost));
        uint256 b0 = Tok(weth).balanceOf(address(this));
        ITake(msg.sender).uniswapV3SwapCallback(a0, a1, data);
        require(Tok(weth).balanceOf(address(this)) >= b0 + cost, "IIA");
    }
}
