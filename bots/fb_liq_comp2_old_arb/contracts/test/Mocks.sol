// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;
// テスト用のまね（本番には出さない）：通貨・Compound v2 型の市場・値段の契約・v2 と v3 の池・ルーター・Multicall3

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    function mint(address to, uint256 a) external { balanceOf[to] += a; }
    function approve(address s, uint256 a) external returns (bool) { allowance[msg.sender][s] = a; return true; }
    function transfer(address to, uint256 a) public returns (bool) { balanceOf[msg.sender] -= a; balanceOf[to] += a; return true; }
    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        allowance[f][msg.sender] -= a; balanceOf[f] -= a; balanceOf[to] += a; return true;
    }
}

contract Oracle {
    mapping(address => uint256) public getUnderlyingPrice;
    mapping(address => uint256) public next;
    function set(address c, uint256 p) external { getUnderlyingPrice[c] = p; }
    function setNext(address c, uint256 p) external { next[c] = p; }
    fallback() external {      // 0x207c64fb：保存した値段を新しい値にする
        require(bytes4(msg.data[:4]) == 0x207c64fb);
        address c = abi.decode(msg.data[4:], (address));
        if (next[c] != 0) getUnderlyingPrice[c] = next[c];
    }
}

contract Comptroller {
    address[] ms;
    Oracle public oracle;
    constructor(Oracle o) { oracle = o; }
    function add(address m) external { ms.push(m); }
    function getAllMarkets() external view returns (address[] memory) { return ms; }
    function shortOf(address a) external view returns (uint256 s) { (, , s) = _liq(a); }
    function getAccountLiquidity(address a) public view virtual returns (uint256, uint256, uint256) { return _liq(a); }
    function _liq(address a) internal view returns (uint256, uint256, uint256) {
        uint256 c; uint256 d;
        for (uint256 i; i < ms.length; i++) {
            uint256 p = oracle.getUnderlyingPrice(ms[i]);
            c += CToken(ms[i]).balanceOf(a) * 2 * p / 1e18 * 3 / 4;
            d += CToken(ms[i]).debt(a) * p / 1e18;
        }
        return c > d ? (uint256(0), c - d, uint256(0)) : (uint256(0), uint256(0), d - c);
    }
    function closeFactorMantissa() external view virtual returns (uint256) { return 0.5e18; }
    function liquidationIncentiveMantissa() external view virtual returns (uint256) { return 1.1e18; }
}

contract CToken {      // 1 枚 ＝ 中の通貨 2
    address public underlying;
    Comptroller com;
    mapping(address => uint256) public balanceOf;
    mapping(address => uint256) public debt;
    mapping(address => uint256) public owed;      // accrueInterest で足す利息
    address[] who;
    event Borrow(address borrower, uint256 a, uint256 b, uint256 c);
    event LiquidateBorrow(address liquidator, address borrower, uint256 repay, address coll, uint256 seize);
    constructor(address u, Comptroller c) { underlying = u; com = c; }
    function give(address a, uint256 n) external { balanceOf[a] += n; }
    function setDebt(address a, uint256 n, uint256 interest) external { debt[a] = n; owed[a] = interest; who.push(a); emit Borrow(a, n, n, n); }
    function getCash() public view returns (uint256) { return Token(underlying).balanceOf(address(this)); }
    function accrueInterest() public returns (uint256) {
        for (uint256 i; i < who.length; i++) { debt[who[i]] += owed[who[i]]; owed[who[i]] = 0; }
        return 0;
    }
    function getAccountSnapshot(address a) external view virtual returns (uint256, uint256, uint256, uint256) { return (0, balanceOf[a], debt[a], 2e18); }
    function liquidateBorrow(address b, uint256 repay, address coll) external returns (uint256) {
        accrueInterest(); CToken(coll).accrueInterest();
        uint256 short = com.shortOf(b);
        if (short == 0) return 3;                    // 取り消さず番号だけ返す（本物の古い市場と同じ）
        if (repay > debt[b] / 2) return 17;
        Token(underlying).transferFrom(msg.sender, address(this), repay);
        debt[b] -= repay;
        uint256 v = repay * com.oracle().getUnderlyingPrice(address(this)) / 1e18 * 11 / 10;
        uint256 n = v * 1e18 / com.oracle().getUnderlyingPrice(coll) / 2;
        CToken(coll).seize(b, msg.sender, n);
        emit LiquidateBorrow(msg.sender, b, repay, coll, n);
        return 0;
    }
    function seize(address f, address to, uint256 n) external { balanceOf[f] -= n; balanceOf[to] += n; }
    function redeem(uint256 n) external returns (uint256) {
        if (n * 2 > getCash()) return 14;
        balanceOf[msg.sender] -= n; Token(underlying).transfer(msg.sender, n * 2); return 0;
    }
}

// Sumer 型：読む関数の名前と答えの並びが違う
contract SumerComptroller is Comptroller {
    constructor(Oracle o) Comptroller(o) {}
    function getAccountLiquidity(address) public pure override returns (uint256, uint256, uint256) { revert(); }
    function closeFactorMantissa() external pure override returns (uint256) { revert(); }
    function liquidationIncentiveMantissa() external pure override returns (uint256) { revert(); }
    function getHypotheticalAccountLiquidity(address a, address, uint256, uint256) external view returns (uint256 l, uint256 s) { (, l, s) = _liq(a); }
}

contract SumerToken is CToken {
    constructor(address u, Comptroller c) CToken(u, c) {}
    function getAccountSnapshot(address a) external view override returns (uint256, uint256, uint256, uint256) { return (balanceOf[a], debt[a], 2e18, 1e18); }
}

interface ICb {
    function uniswapV2Call(address s, uint256 a, uint256 b, bytes calldata d) external;
    function uniswapV3SwapCallback(int256 a, int256 b, bytes calldata d) external;
    function uniswapV3FlashCallback(uint256 a, uint256 b, bytes calldata d) external;
}

contract V2Pair {
    address public token0; address public token1; uint112 r0; uint112 r1;
    constructor(address a, address b) { (token0, token1) = a < b ? (a, b) : (b, a); }
    function sync() public { r0 = uint112(Token(token0).balanceOf(address(this))); r1 = uint112(Token(token1).balanceOf(address(this))); }
    function getReserves() external view returns (uint112, uint112, uint32) { return (r0, r1, 0); }
    function swap(uint256 o0, uint256 o1, address to, bytes calldata d) external {
        if (o0 > 0) Token(token0).transfer(to, o0);
        if (o1 > 0) Token(token1).transfer(to, o1);
        if (d.length > 0) ICb(to).uniswapV2Call(msg.sender, o0, o1, d);
        uint256 b0 = Token(token0).balanceOf(address(this)); uint256 b1 = Token(token1).balanceOf(address(this));
        uint256 i0 = b0 > r0 - o0 ? b0 - (r0 - o0) : 0; uint256 i1 = b1 > r1 - o1 ? b1 - (r1 - o1) : 0;
        require((b0 * 1000 - i0 * 3) * (b1 * 1000 - i1 * 3) >= uint256(r0) * r1 * 1e6, "K");
        sync();
    }
}

contract V2Factory {
    mapping(address => mapping(address => address)) public getPair;
    function set(address a, address b, address p) external { getPair[a][b] = p; getPair[b][a] = p; }
}

contract V2Router {
    V2Factory f;
    constructor(V2Factory x) { f = x; }
    function swapExactTokensForTokens(uint256 amt, uint256 min, address[] calldata path, address to, uint256 dl) external returns (uint256[] memory r) {
        require(block.timestamp <= dl);
        address p = f.getPair(path[0], path[1]);
        uint256 o = out(p, path[0] < path[1], amt);
        require(o >= min);
        Token(path[0]).transferFrom(msg.sender, p, amt);
        send(p, path[0] < path[1], o, to);
        r = new uint256[](2);
    }
    function out(address p, bool z, uint256 amt) private view returns (uint256) {
        (uint256 a, uint256 b, ) = V2Pair(p).getReserves();
        if (!z) (a, b) = (b, a);
        return amt * 997 * b / (a * 1000 + amt * 997);
    }
    function send(address p, bool z, uint256 o, address to) private { V2Pair(p).swap(z ? 0 : o, z ? o : 0, to, ""); }
}

contract V3Pool {      // 値段は一定（1 枚の token0 ＝ num/den 枚の token1）、手数料 0.05%
    address public token0; address public token1; uint256 num; uint256 den;
    constructor(address a, address b, uint256 n, uint256 d) { (token0, token1) = a < b ? (a, b) : (b, a); (num, den) = a < b ? (n, d) : (d, n); }
    function swap(address to, bool z, int256 amt, uint160, bytes calldata d) external returns (int256 a0, int256 a1) {
        uint256 i; uint256 o;
        (uint256 n, uint256 m) = z ? (num, den) : (den, num);
        if (amt > 0) { i = uint256(amt); o = i * n * 9995 / (m * 10000); }
        else { o = uint256(-amt); i = o * m * 10000 / (n * 9995) + 1; }
        (address ti, address tout) = z ? (token0, token1) : (token1, token0);
        Token(tout).transfer(to, o);
        (a0, a1) = z ? (int256(i), -int256(o)) : (-int256(o), int256(i));
        uint256 b = Token(ti).balanceOf(address(this));
        ICb(msg.sender).uniswapV3SwapCallback(a0, a1, d);
        require(Token(ti).balanceOf(address(this)) >= b + i, "IIA");
    }
    function flash(address to, uint256 a, uint256 b, bytes calldata d) external {
        uint256 b0 = Token(token0).balanceOf(address(this)); uint256 b1 = Token(token1).balanceOf(address(this));
        if (a > 0) Token(token0).transfer(to, a);
        if (b > 0) Token(token1).transfer(to, b);
        uint256 f0 = a == 0 ? 0 : a / 2000 + 1; uint256 f1 = b == 0 ? 0 : b / 2000 + 1;
        ICb(msg.sender).uniswapV3FlashCallback(f0, f1, d);
        require(Token(token0).balanceOf(address(this)) >= b0 + f0 && Token(token1).balanceOf(address(this)) >= b1 + f1, "F");
    }
}

contract V3Factory {
    mapping(address => mapping(address => address)) p;
    function set(address a, address b, address x) external { p[a][b] = x; p[b][a] = x; }
    function getPool(address a, address b, uint24 f) external view returns (address) { return f == 500 ? p[a][b] : address(0); }
}

contract Multicall3 {
    struct Call { address target; bool allowFailure; bytes data; }
    struct Result { bool success; bytes returnData; }
    function aggregate3(Call[] calldata c) external returns (Result[] memory r) {
        r = new Result[](c.length);
        for (uint256 i; i < c.length; i++) (r[i].success, r[i].returnData) = c[i].target.call(c[i].data);
    }
}
