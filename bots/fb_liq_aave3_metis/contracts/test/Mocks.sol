// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// tests/test_fb_liq_aavefork_shared_1224.py が anvil に置く、貸し借りの市場・売り場・借り先のまね（本番では使わない）。
contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    bool immutable strict;      // USDT のように、前の許可が残っていると approve を断る

    constructor(bool strict_) { strict = strict_; }
    function mint(address to, uint256 a) external { balanceOf[to] += a; }
    function approve(address s, uint256 a) external returns (bool) {
        require(!strict || a == 0 || allowance[msg.sender][s] == 0, "allowance left");
        allowance[msg.sender][s] = a;
        return true;
    }
    function transfer(address to, uint256 a) external returns (bool) { balanceOf[msg.sender] -= a; balanceOf[to] += a; return true; }
    function transferFrom(address f, address to, uint256 a) public returns (bool) {
        allowance[f][msg.sender] -= a;
        balanceOf[f] -= a;
        balanceOf[to] += a;
        return true;
    }
    // ERC-3156：通貨自身の発行（手数料 0）
    function flashLoan(address r, address token, uint256 a, bytes calldata d) external returns (bool) {
        require(token == address(this), "token");
        balanceOf[r] += a;
        require(I3156(r).onFlashLoan(msg.sender, token, a, 0, d) == keccak256("ERC3156FlashBorrower.onFlashLoan"), "cb");
        allowance[r][address(this)] -= a;
        balanceOf[r] -= a;
        return true;
    }
}

interface I3156 { function onFlashLoan(address, address, uint256, uint256, bytes calldata) external returns (bytes32); }
interface ISimple { function executeOperation(address, uint256, uint256, address, bytes calldata) external returns (bool); }
interface IV3 {
    function uniswapV3SwapCallback(int256, int256, bytes calldata) external;
    function uniswapV3FlashCallback(uint256, uint256, bytes calldata) external;
    function algebraSwapCallback(int256, int256, bytes calldata) external;
}

contract MockAave {
    mapping(address => uint256) public px;       // 1 枚（10^18 の最小単位）あたりの値段。桁はどの通貨も 18
    mapping(address => uint256) public debtOf;
    mapping(address => bool) public bad;
    bool public flashOff;
    function set(address t, uint256 p) external { px[t] = p; }
    function borrower(address u, uint256 d, bool b) external { debtOf[u] = d; bad[u] = b; }
    function setFlashOff(bool b) external { flashOff = b; }
    function flashLoanSimple(address r, address t, uint256 a, bytes calldata d, uint16) external {
        require(!flashOff, "91");
        Token(t).transfer(r, a);
        uint256 fee = a * 5 / 10000;
        require(ISimple(r).executeOperation(t, a, fee, msg.sender, d), "op");
        Token(t).transferFrom(r, address(this), a + fee);
    }
    function liquidationCall(address c, address t, address u, uint256 a, bool receiveA) external {
        require(bad[u], "45");
        require(!receiveA, "a");
        if (a > debtOf[u] / 2) a = debtOf[u] / 2;                       // 半分まで（渡した額より少なく取る → 許可と残りが余る）
        debtOf[u] -= a;
        Token(c).transfer(msg.sender, a * px[t] / px[c] * 105 / 100);    // 割増 5%
        Token(t).transferFrom(msg.sender, address(this), a);
    }
}

// Uniswap v3 型・Algebra 型。値段は決まった比で、手数料だけ引く
contract MockV3 {
    address public token0;
    address public token1;
    uint256 immutable p0;
    uint256 immutable p1;
    uint256 immutable cap;      // 1 回に受け取れる token の上限（0＝なし）。超えた分は受け取らない（売れ残り）
    bool immutable algebra;
    bool busy;
    constructor(address a, uint256 pa, address b, uint256 pb, uint256 cap_, bool alg) {
        (token0, p0, token1, p1) = a < b ? (a, pa, b, pb) : (b, pb, a, pa);
        cap = cap_;
        algebra = alg;
    }
    modifier lock() { require(!busy, "LOK"); busy = true; _; busy = false; }
    function swap(address to, bool z, int256 amt, uint160, bytes calldata d) external lock returns (int256, int256) {
        require(amt > 0, "AS");
        uint256 x = uint256(amt);
        if (cap > 0 && x > cap) x = cap;
        uint256 y = x * 9995 / 10000 * (z ? p0 : p1) / (z ? p1 : p0);
        (address i, address o) = z ? (token0, token1) : (token1, token0);
        Token(o).transfer(to, y);
        uint256 b = Token(i).balanceOf(address(this));
        (int256 a0, int256 a1) = z ? (int256(x), -int256(y)) : (-int256(y), int256(x));
        if (algebra) IV3(msg.sender).algebraSwapCallback(a0, a1, d);
        else IV3(msg.sender).uniswapV3SwapCallback(a0, a1, d);
        require(Token(i).balanceOf(address(this)) >= b + x, "IIA");
        return (a0, a1);
    }
    function flash(address r, uint256 a0, uint256 a1, bytes calldata d) external lock {
        uint256 b0 = Token(token0).balanceOf(address(this));
        uint256 b1 = Token(token1).balanceOf(address(this));
        if (a0 > 0) Token(token0).transfer(r, a0);
        if (a1 > 0) Token(token1).transfer(r, a1);
        (uint256 f0, uint256 f1) = ((a0 * 5 + 9999) / 10000, (a1 * 5 + 9999) / 10000);
        IV3(msg.sender).uniswapV3FlashCallback(f0, f1, d);
        require(Token(token0).balanceOf(address(this)) >= b0 + f0, "F0");
        require(Token(token1).balanceOf(address(this)) >= b1 + f1, "F1");
    }
}

// v2 のルーターと Curve と ERC-4626（どれも決まった比で換える）
contract MockDesk {
    address[2] public coins;
    uint256[2] p;
    constructor(address a, uint256 pa, address b, uint256 pb) { coins = [a, b]; p = [pa, pb]; }
    function _go(uint256 i, uint256 j, uint256 x, address to) internal returns (uint256 y) {
        Token(coins[i]).transferFrom(msg.sender, address(this), x);
        y = x * 9995 / 10000 * p[i] / p[j];
        Token(coins[j]).transfer(to, y);
    }
    function swapExactTokensForTokens(uint256 x, uint256 min, address[] calldata path, address to, uint256 dl) external returns (uint256[] memory r) {
        require(path.length == 2 && dl >= block.timestamp && min == 0, "args");
        uint256 i = path[0] == coins[0] ? 0 : 1;
        require(path[0] == coins[i] && path[1] == coins[1 - i], "path");
        _go(i, 1 - i, x, to);
        r = new uint256[](2);
    }
    function exchange(int128 i, int128 j, uint256 x, uint256) external returns (uint256) {
        return _go(uint256(uint128(i)), uint256(uint128(j)), x, msg.sender);
    }
}

contract MockVault is Token {
    Token public asset;
    constructor(address a) Token(false) { asset = Token(a); }
    function redeem(uint256 s, address to, address o) external returns (uint256 a) {
        require(o == msg.sender, "owner");
        balanceOf[o] -= s;
        a = s * 11 / 10;          // 1 口 ＝ 1.1 枚
        asset.transfer(to, a);
    }
}
