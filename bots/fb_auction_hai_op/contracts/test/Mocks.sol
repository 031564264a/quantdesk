// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// tests/test_fb_auction_hai_op.py が anvil に置く、HAI の競売・中の残高・プールのまね（本番では使わない）。
contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    function mint(address to, uint256 a) external { balanceOf[to] += a; }
    function burnFrom(address f, uint256 a) external { allowance[f][msg.sender] -= a; balanceOf[f] -= a; }
    function approve(address s, uint256 a) external returns (bool) { allowance[msg.sender][s] = a; return true; }
    function transfer(address to, uint256 a) external returns (bool) { balanceOf[msg.sender] -= a; balanceOf[to] += a; return true; }
}

contract SafeEngine {
    mapping(address => uint256) public coinBalance; // 45 桁
    mapping(address => uint256) public coll;
    mapping(address => mapping(address => bool)) public can;
    function approveSAFEModification(address w) external { require(!can[msg.sender][w]); can[msg.sender][w] = true; }
    function denySAFEModification(address w) external { require(can[msg.sender][w]); can[msg.sender][w] = false; }
    function addCoin(address w, uint256 rad) external { coinBalance[w] += rad; }
    function addColl(address w, uint256 a) external { coll[w] += a; }
    function pay(address from, uint256 rad) external { require(can[from][msg.sender], "not allowed"); coinBalance[from] -= rad; }
    function takeColl(address from, uint256 a) external { coll[from] -= a; }
}

contract CoinJoin {
    SafeEngine e; Token hai;
    constructor(SafeEngine _e, Token _h) { e = _e; hai = _h; }
    function join(address w, uint256 wad) external { hai.burnFrom(msg.sender, wad); e.addCoin(w, wad * 1e27); }
}

contract CollJoin {
    SafeEngine e; Token t;
    constructor(SafeEngine _e, Token _t) { e = _e; t = _t; }
    function exit(address w, uint256 wad) external { e.takeColl(msg.sender, wad); require(t.transfer(w, wad)); }
}

contract House {
    SafeEngine e;
    uint256 public left;     // 残りの担保
    uint256 public price;    // 担保 1e18 あたりの HAI
    uint256 public skim;     // 落札で余分に残す HAI（残りの確かめ用）
    constructor(SafeEngine _e, uint256 _left, uint256 _price) { e = _e; left = _left; price = _price; }
    function set(uint256 _price, uint256 _skim) external { price = _price; skim = _skim; }
    function getCollateralBought(uint256, uint256 bid) public view returns (uint256 b, uint256 a) {
        if (left == 0) return (0, 0);
        a = bid; b = a * 1e18 / price;
        if (b > left) { b = left; a = left * price / 1e18; }
    }
    function buyCollateral(uint256 id, uint256 bid) external returns (uint256 b, uint256 a) {
        (b, a) = getCollateralBought(id, bid);
        e.pay(msg.sender, (a - skim) * 1e27); left -= b; e.addColl(msg.sender, b);
    }
}

interface ICb { function uniswapV3SwapCallback(int256 a, int256 b, bytes calldata d) external; }

/// 決まった値段（token0 1 個 = rate / 1e18 個の token1）で替えるプール。正の量＝渡す量、負の量＝受け取る量。
contract Pool {
    address public token0; address public token1; uint256 rate;
    constructor(address a, address b, uint256 aInB) { (token0, token1, rate) = a < b ? (a, b, aInB) : (b, a, 1e36 / aInB); }
    function swap(address to, bool z, int256 amt, uint160, bytes calldata d) external returns (int256 x, int256 y) {
        (address tin, address tout) = z ? (token0, token1) : (token1, token0);
        uint256 i; uint256 o;
        if (amt > 0) { i = uint256(amt); o = z ? i * rate / 1e18 : i * 1e18 / rate; }
        else { o = uint256(-amt); uint256 b = Token(tout).balanceOf(address(this)); if (o > b) o = b; i = z ? o * 1e18 / rate : o * rate / 1e18; }
        Token(tout).transfer(to, o);
        uint256 b0 = Token(tin).balanceOf(address(this));
        (x, y) = z ? (int256(i), -int256(o)) : (-int256(o), int256(i));
        ICb(msg.sender).uniswapV3SwapCallback(x, y, d);
        require(Token(tin).balanceOf(address(this)) >= b0 + i, "IIA");
    }
    /// 実行中でないのに呼び戻す人のまね
    function poke(address t, bytes calldata d) external { ICb(t).uniswapV3SwapCallback(1, -1, d); }
}
