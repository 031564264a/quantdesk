// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// テスト用のまね（本番には置かない）。PulseX（v2 型、手数料 0.29%）・Balancer v2 の Vault・Aave v3（emode、利息で借金が増える）。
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

    function getReserves() external view returns (uint256, uint256, uint256) { return (r0, r1, 0); }

    function sync() public { r0 = Token(token0).balanceOf(address(this)); r1 = Token(token1).balanceOf(address(this)); }

    function swap(uint256 o0, uint256 o1, address to, bytes calldata data) external {
        require(!locked, "PulseX: LOCKED");
        locked = true;
        if (o0 > 0) Token(token0).transfer(to, o0);
        if (o1 > 0) Token(token1).transfer(to, o1);
        if (data.length > 0) ICallee(to).uniswapV2Call(msg.sender, o0, o1, data);
        uint256 b0 = Token(token0).balanceOf(address(this));
        uint256 b1 = Token(token1).balanceOf(address(this));
        uint256 i0 = b0 > r0 - o0 ? b0 - (r0 - o0) : 0;
        uint256 i1 = b1 > r1 - o1 ? b1 - (r1 - o1) : 0;
        require((b0 * 10000 - i0 * 29) * (b1 * 10000 - i1 * 29) >= r0 * r1 * 10000 ** 2, "PulseX: K");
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
            v[i] = v[i - 1] * 9971 * rb / (ra * 10000 + v[i - 1] * 9971);
        }
    }

    function getAmountsIn(uint256 y, address[] memory path) public view returns (uint256[] memory v) {
        v = new uint256[](path.length);
        v[path.length - 1] = y;
        for (uint256 i = path.length - 1; i > 0; --i) {
            (uint256 ra, uint256 rb,) = _res(path[i - 1], path[i]);
            v[i - 1] = ra * v[i] * 10000 / ((rb - v[i]) * 9971) + 1;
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

    function swapExactTokensForTokensSupportingFeeOnTransferTokens(uint256 x, uint256, address[] calldata path, address to, uint256) external {
        _go(getAmountsOut(x, path), path, to);
    }

    function swapTokensForExactTokens(uint256 y, uint256 max, address[] calldata path, address to, uint256) external {
        uint256[] memory v = getAmountsIn(y, path);
        require(v[0] <= max, "PulseXRouter: EXCESSIVE_INPUT_AMOUNT");
        _go(v, path, to);
    }
}

interface IFlash { function receiveFlashLoan(address[] calldata, uint256[] calldata, uint256[] calldata, bytes calldata) external; }

// Balancer v2 の Vault のまね（手数料 0、返りが足りなければ取り消し）
contract Vault {
    function flashLoan(address to, address[] calldata t, uint256[] calldata a, bytes calldata d) external {
        uint256 b = Token(t[0]).balanceOf(address(this));
        Token(t[0]).transfer(to, a[0]);
        IFlash(to).receiveFlashLoan(t, a, new uint256[](1), d);
        require(Token(t[0]).balanceOf(address(this)) >= b, "BAL#515");
    }
}

// 借金の量が時刻で増える預かり証（年 rate / 1e18）
contract DebtToken {
    mapping(address => uint256) public base;
    mapping(address => uint256) public t0;
    uint256 public rate;

    constructor(uint256 r) { rate = r; }

    function balanceOf(address u) public view returns (uint256) { return base[u] + base[u] * rate / 1e18 * (block.timestamp - t0[u]) / 365 days; }

    function set(address u, uint256 a) external { base[u] = a; t0[u] = block.timestamp; }
}

// Aave v3 のまね：emode 1（線 93%・上乗せ 1%）、健全度 0.95 未満は全額・それより上は半分まで、上乗せの 10% は国庫へ。係の値段は固定
contract Aave3 {
    address[] list;
    mapping(address => address) public aTok;
    mapping(address => uint256) public getAssetPrice;
    mapping(address => uint256) public getUserConfiguration;
    address none;
    address debtOf;
    DebtToken public debt;

    constructor(address weth, uint256 rate) { none = address(new Token(18)); debt = new DebtToken(rate); debtOf = weth; }

    function add(address t, uint256 px) external { list.push(t); aTok[t] = address(new Token(18)); getAssetPrice[t] = px; }

    function open(address u, address c, uint256 ca, uint256 da) external {
        Token(aTok[c]).mint(u, ca);
        debt.set(u, da);
        for (uint256 i; i < list.length; ++i) if (list[i] == c) getUserConfiguration[u] |= 2 << (2 * i);
    }

    function getUserEMode(address) external pure returns (uint256) { return 1; }

    function getEModeCategoryData(uint8) external pure returns (uint256[5] memory w) { w[0] = 32; w[1] = 9000; w[2] = 9300; w[3] = 10100; }

    function getReserveData(address t) external view returns (uint256[7] memory w, uint256 id, address a, address s, address v, address i, uint256[3] memory z) {
        w[0] = (uint256(7400) << 16) | (uint256(10750) << 32) | (1 << 56) | (uint256(1000) << 152) | (uint256(1) << 168);
        w[4] = debt.rate() * 1e9;
        for (uint256 k; k < list.length; ++k) if (list[k] == t) id = k;
        return (w, id, aTok[t], none, t == debtOf ? address(debt) : none, i, z);
    }

    function getUserAccountData(address u) public view returns (uint256 c, uint256 d, uint256 x, uint256 lt, uint256 l, uint256 hf) {
        for (uint256 i; i < list.length; ++i) c += Token(aTok[list[i]]).balanceOf(u) * getAssetPrice[list[i]] / 1e18;
        d = debt.balanceOf(u) * getAssetPrice[debtOf] / 1e18;
        return (c, d, x, lt, l, d == 0 ? type(uint256).max : c * 0.93e18 / d);
    }

    function liquidationCall(address c, address d, address u, uint256 x, bool) external {
        (,,,,, uint256 hf) = getUserAccountData(u);
        require(hf < 1e18, "45");
        require(d == debtOf, "39");
        uint256 all = debt.balanceOf(u);
        uint256 max = hf < 0.95e18 ? all : all / 2;
        if (x > max) x = max;
        uint256 b = x * getAssetPrice[d] / getAssetPrice[c];
        uint256 got = b * 10100 / 10000;
        uint256 have = Token(aTok[c]).balanceOf(u);
        if (got > have) { got = have; b = got * 10000 / 10100; x = b * getAssetPrice[c] / getAssetPrice[d]; }
        Token(d).transferFrom(msg.sender, address(this), x);
        debt.set(u, all - x);
        Token(aTok[c]).burn(u, got);
        Token(c).transfer(msg.sender, got - (got - b) / 10);
    }
}

contract Multi {
    struct Call { address to; bytes data; }
    struct Res { bool ok; bytes ret; }

    function getCurrentBlockTimestamp() external view returns (uint256) { return block.timestamp; }

    function tryAggregate(bool, Call[] calldata c) external returns (Res[] memory r) {
        r = new Res[](c.length);
        for (uint256 i; i < c.length; ++i) (r[i].ok, r[i].ret) = c[i].to.call(c[i].data);
    }
}
