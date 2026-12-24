// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// テスト用のまね（本番には置かない）。v2 型の DEX（手数料 0.3%）と、Aave v2 型の貸し借り（1 回に借金の半分まで）。
contract Token {
    uint8 public decimals;
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    constructor(uint8 d) { decimals = d; }

    function mint(address to, uint256 a) external { balanceOf[to] += a; }

    function burn(address from, uint256 a) external { balanceOf[from] -= a; }

    function approve(address s, uint256 a) external returns (bool) { allowance[msg.sender][s] = a; return true; }

    function transfer(address to, uint256 a) external returns (bool) { balanceOf[msg.sender] -= a; balanceOf[to] += a; return true; }

    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        allowance[f][msg.sender] -= a;
        balanceOf[f] -= a;
        balanceOf[to] += a;
        return true;
    }
}

interface ICallee { function uniswapV2Call(address, uint256, uint256, bytes calldata) external; }

contract Pair {
    address public token0;
    address public token1;
    uint256 public r0;
    uint256 public r1;
    bool locked;

    constructor(address a, address b) { (token0, token1) = a < b ? (a, b) : (b, a); }

    function sync() public { r0 = Token(token0).balanceOf(address(this)); r1 = Token(token1).balanceOf(address(this)); }

    function swap(uint256 o0, uint256 o1, address to, bytes calldata data) external {
        require(!locked, "Dex: LOCKED");
        locked = true;
        if (o0 > 0) Token(token0).transfer(to, o0);
        if (o1 > 0) Token(token1).transfer(to, o1);
        if (data.length > 0) ICallee(to).uniswapV2Call(msg.sender, o0, o1, data);
        uint256 b0 = Token(token0).balanceOf(address(this));
        uint256 b1 = Token(token1).balanceOf(address(this));
        uint256 i0 = b0 > r0 - o0 ? b0 - (r0 - o0) : 0;
        uint256 i1 = b1 > r1 - o1 ? b1 - (r1 - o1) : 0;
        require((b0 * 10000 - i0 * 30) * (b1 * 10000 - i1 * 30) >= r0 * r1 * 10000 ** 2, "Dex: K");
        sync();
        locked = false;
    }
}

contract Factory {
    mapping(address => mapping(address => address)) public getPair;

    function create(address a, address b) external { address p = address(new Pair(a, b)); getPair[a][b] = p; getPair[b][a] = p; }
}

contract Router {
    Factory public factory;

    constructor(address f) { factory = Factory(f); }

    function _res(address a, address b) private view returns (uint256, uint256, Pair p) {
        p = Pair(factory.getPair(a, b));
        require(address(p) != address(0), "no pair");
        return p.token0() == a ? (p.r0(), p.r1(), p) : (p.r1(), p.r0(), p);
    }

    function getAmountsOut(uint256 x, address[] memory path) public view returns (uint256[] memory v) {
        v = new uint256[](path.length);
        v[0] = x;
        for (uint256 i = 1; i < path.length; ++i) {
            (uint256 ra, uint256 rb,) = _res(path[i - 1], path[i]);
            v[i] = v[i - 1] * 9970 * rb / (ra * 10000 + v[i - 1] * 9970);
        }
    }

    function getAmountsIn(uint256 y, address[] memory path) public view returns (uint256[] memory v) {
        v = new uint256[](path.length);
        v[path.length - 1] = y;
        for (uint256 i = path.length - 1; i > 0; --i) {
            (uint256 ra, uint256 rb,) = _res(path[i - 1], path[i]);
            v[i - 1] = ra * v[i] * 10000 / ((rb - v[i]) * 9970) + 1;
        }
    }

    function _go(uint256[] memory v, address[] calldata path, address to) private {
        (,, Pair first) = _res(path[0], path[1]);
        Token(path[0]).transferFrom(msg.sender, address(first), v[0]);
        for (uint256 i = 1; i < path.length; ++i) {
            (,, Pair p) = _res(path[i - 1], path[i]);
            address next = to;
            if (i + 1 < path.length) next = factory.getPair(path[i], path[i + 1]);
            bool z = p.token0() == path[i];
            p.swap(z ? v[i] : 0, z ? 0 : v[i], next, "");
        }
    }

    function swapExactTokensForTokens(uint256 x, uint256, address[] calldata path, address to, uint256) external {
        _go(getAmountsOut(x, path), path, to);
    }

    function swapTokensForExactTokens(uint256 y, uint256 max, address[] calldata path, address to, uint256) external {
        uint256[] memory v = getAmountsIn(y, path);
        require(v[0] <= max, "DexRouter: EXCESSIVE_INPUT_AMOUNT");
        _go(v, path, to);
    }
}

interface IRecv { function executeOperation(address[] calldata, uint256[] calldata, uint256[] calldata, address, bytes calldata) external returns (bool); }

// 預かり証。元の通貨の現金はここに残る（本物の Aave v2 と同じ）
contract AToken is Token {
    address immutable pool;
    Token immutable under;

    constructor(address t) Token(Token(t).decimals()) { pool = msg.sender; under = Token(t); }

    function out(address to, uint256 a) external { require(msg.sender == pool); under.transfer(to, a); }
}

contract LendingPool {
    struct R { address a; address v; uint256 lt; uint256 lb; uint256 px; }

    address[] list;
    mapping(address => R) rs;
    mapping(address => uint256) public getUserConfiguration;
    address none = address(new Token(18));
    bool public paused;
    uint256 public constant FLASHLOAN_PREMIUM_TOTAL = 9;

    function add(address t, uint256 px, uint256 lt, uint256 lb) external {
        list.push(t);
        rs[t] = R(address(new AToken(t)), address(new Token(Token(t).decimals())), lt, lb, px);
    }

    function setPrice(address t, uint256 px) external { rs[t].px = px; }
    function setPaused(bool p) external { paused = p; }
    function getAssetPrice(address t) public view returns (uint256) { return rs[t].px; }
    function getReservesList() external view returns (address[] memory) { return list; }
    function getAddressesProvider() external view returns (address) { return address(this); }
    function getPriceOracle() external view returns (address) { return address(this); }

    function open(address u, address c, uint256 ca, address d, uint256 da) external {
        Token(rs[c].a).mint(u, ca);
        Token(rs[d].v).mint(u, da);
        for (uint256 i; i < list.length; ++i) if (list[i] == c) getUserConfiguration[u] |= 2 << (2 * i);
    }

    function getReserveData(address t) external view returns (uint256[7] memory w, address a, address s, address v, address i, uint256 id) {
        R memory r = rs[t];
        w[0] = (r.lt << 16) | (r.lb << 32) | (3 << 56);      // 有効で、凍結（Starlay と同じ）
        for (uint256 k; k < list.length; ++k) if (list[k] == t) id = k;
        return (w, r.a, none, r.v, address(0), id);
    }

    function _val(address t, uint256 x) private view returns (uint256) { return x * rs[t].px / 10 ** Token(t).decimals(); }

    function getUserAccountData(address u) public view returns (uint256 c, uint256 d, uint256 x, uint256 lt, uint256 l, uint256 hf) {
        uint256 w;
        for (uint256 i; i < list.length; ++i) {
            uint256 v = _val(list[i], Token(rs[list[i]].a).balanceOf(u));
            c += v;
            w += v * rs[list[i]].lt / 10000;
            d += _val(list[i], Token(rs[list[i]].v).balanceOf(u));
        }
        hf = d == 0 ? type(uint256).max : w * 1e18 / d;
        return (c, d, x, lt, l, hf);
    }

    function liquidationCall(address c, address d, address u, uint256 x, bool) external {
        (,,,,, uint256 hf) = getUserAccountData(u);
        require(hf < 1e18, "42");
        uint256 max = Token(rs[d].v).balanceOf(u) / 2;
        if (x > max) x = max;
        uint256 got = x * rs[d].px * 10 ** Token(c).decimals() * rs[c].lb / (10 ** Token(d).decimals() * rs[c].px * 10000);
        uint256 have = Token(rs[c].a).balanceOf(u);
        if (got > have) { x = x * have / got; got = have; }
        require(Token(c).balanceOf(rs[c].a) >= got, "45");
        Token(rs[d].v).burn(u, x);
        Token(rs[c].a).burn(u, got);
        AToken(rs[c].a).out(msg.sender, got);
        Token(d).transferFrom(msg.sender, rs[d].a, x);
    }

    // 借りる通貨は 1 つだけ
    function flashLoan(address to, address[] calldata a, uint256[] calldata x, uint256[] calldata, address, bytes calldata data, uint16) external {
        uint256[] memory fee = new uint256[](1);
        fee[0] = x[0] * 9 / 10000;
        AToken(rs[a[0]].a).out(to, x[0]);
        require(IRecv(to).executeOperation(a, x, fee, msg.sender, data), "64");
        _back(a[0], to, x[0] + fee[0]);
    }

    function _back(address t, address from, uint256 x) private { Token(t).transferFrom(from, rs[t].a, x); }
}

contract Multi {
    struct Call { address to; bool may; bytes data; }
    struct Res { bool ok; bytes ret; }

    function aggregate3(Call[] calldata c) external returns (Res[] memory r) {
        r = new Res[](c.length);
        for (uint256 i; i < c.length; ++i) (r[i].ok, r[i].ret) = c[i].to.call(c[i].data);
    }
}
