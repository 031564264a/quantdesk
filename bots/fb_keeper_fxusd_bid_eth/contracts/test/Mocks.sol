// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// tests/test_fb_keeper_fxusd_bid_eth.py だけが使う偽物。本番には使わない。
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

/// ほどける WETH（本物と同じ：withdraw で ETH を送り返す）。ETH はテストが先に入れておく。
contract Weth is Tok {
    receive() external payable {}

    function withdraw(uint256 v) external {
        balanceOf[msg.sender] -= v;
        (bool ok,) = msg.sender.call{value: v}("");
        require(ok, "eth");
    }
}

interface ICb {
    function onMorphoFlashLoan(uint256, bytes calldata) external;
    function uniswapV3SwapCallback(int256, int256, bytes calldata) external;
}

contract Morpho {
    function flashLoan(address token, uint256 assets, bytes calldata data) external {
        Tok(token).transfer(msg.sender, assets);
        ICb(msg.sender).onMorphoFlashLoan(assets, data);
        Tok(token).transferFrom(msg.sender, address(this), assets);
    }

    function poke(address bot, bytes calldata data) external {
        ICb(bot).onMorphoFlashLoan(1, data);
    }
}

/// 要る分（need）だけ USDC を取り、担保を渡す。need = 0 は「開いていない」＝何もせず成功で返る（本物と同じ）。
contract FxBase {
    uint256 public need;
    uint256 public collPerUsdc; // 1e18 で割る

    function set(uint256 n, uint256 c) external {
        need = n;
        collPerUsdc = c;
    }

    function rebalance(address pool, address tokenIn, uint256 maxAmount, uint256) external {
        uint256 pay = maxAmount < need ? maxAmount : need;
        if (pay == 0) return;
        Tok(tokenIn).transferFrom(msg.sender, address(this), pay);
        Tok(pool).transfer(msg.sender, pay * collPerUsdc / 1e18); // 偽物では pool の番地 = 担保のトークン
    }
}

/// 決まった値段で替えるプール。cap より多くは受け取らない（売り残しを作る）。
contract Pool {
    address public token0;
    address public token1;
    uint256 public rate; // 出る量 = 入る量 × rate / 1e18
    uint256 public cap;

    constructor(address a, address b, uint256 r, uint256 c) {
        (token0, token1) = a < b ? (a, b) : (b, a);
        rate = r;
        cap = c;
    }

    function swap(address to, bool z, int256 amt, uint160, bytes calldata data) external returns (int256, int256) {
        uint256 a = uint256(amt) < cap ? uint256(amt) : cap;
        uint256 o = a * rate / 1e18;
        (address tin, address tout) = z ? (token0, token1) : (token1, token0);
        Tok(tout).transfer(to, o);
        uint256 b = Tok(tin).balanceOf(address(this));
        ICb(msg.sender).uniswapV3SwapCallback(z ? int256(a) : -int256(o), z ? -int256(o) : int256(a), data);
        require(Tok(tin).balanceOf(address(this)) >= b + a, "unpaid");
        return (0, 0);
    }
}
