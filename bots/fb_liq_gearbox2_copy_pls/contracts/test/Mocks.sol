// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// テスト用のまね（本番には置かない）。PulseX（v2 型、手数料 0.29%）・Balancer v2 の Vault・Curve・Gearbox v2（口座の中の手順、96% の払い、利息で借金が増える）。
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

// Curve の FRAX/3Crv のまね：FRAX（番号 0）を USDC（番号 2、6 桁）に 0.04% 引きで替える
contract Curve {
    Token public frax;
    Token public usdc;

    constructor(address f, address u) { frax = Token(f); usdc = Token(u); }

    function exchange_underlying(int128 i, int128 j, uint256 dx, uint256) external returns (uint256 dy) {
        require(i == 0 && j == 2 && dx > 0, "curve");
        frax.transferFrom(msg.sender, address(this), dx);
        dy = dx * 9996 / 10000 / 1e12;
        usdc.transfer(msg.sender, dy);
    }
}

struct MultiCall { address target; bytes callData; }

// Gearbox v2 のまね。facade・credit manager・adapter を 1 つにまとめた。口座の番地は、中身を持つだけの Holder
contract Holder {
    address owner = msg.sender;

    function send(address t, address to, uint256 a) external { require(msg.sender == owner); Token(t).transfer(to, a); }
}

contract Gear {
    error CantLiquidateWithSuchHealthFactorException();
    error HasNoOpenedAccountException();
    error TargetIsNotAdapterException();

    address[] public toks;                       // 番号 ＝ 印の位置（0 は借りた通貨）。0 番地は空き
    mapping(address => uint256) public price;    // 8 桁のドル（18 桁の量 1 枚あたり。USDC は 1e20 倍で入れる）
    mapping(address => address) public creditAccounts;
    mapping(address => uint256) public debt0;
    mapping(address => uint256) public t0;
    address public lp;                           // 口座の中で FRAX にほどける担保
    uint256 rate;
    address active;

    event LiquidateCreditAccount(address indexed borrower, address indexed caller, address indexed to, uint256 remainingFunds);

    constructor(uint256 r, address l) { rate = r; lp = l; }

    function set(address[] calldata t, uint256[] calldata p) external { toks = t; for (uint256 i; i < t.length; ++i) price[t[i]] = p[i]; }

    function open(address who, uint256 d, address[] calldata t, uint256[] calldata a) external {
        address h = address(new Holder());
        creditAccounts[who] = h;
        (debt0[h], t0[h]) = (d, block.timestamp);
        for (uint256 i; i < t.length; ++i) Token(t[i]).mint(h, a[i]);
    }

    function contractToAdapter(address) external view returns (address) { return address(this); }

    function fees() external pure returns (uint16, uint16, uint16, uint16, uint16) { return (5000, 150, 9600, 100, 9800); }

    function calcTotalValue(address h) public view returns (uint256 v, uint256 w) {
        for (uint256 i; i < toks.length; ++i) if (toks[i] != address(0)) v += Token(toks[i]).balanceOf(h) * price[toks[i]];
        v /= price[toks[0]];
        w = v * 9000 / 10000;
    }

    function calcCreditAccountAccruedInterest(address h) public view returns (uint256 b, uint256 i, uint256 f) {
        b = debt0[h];
        i = b + b * rate / 1e18 * (block.timestamp - t0[h]) / 365 days;
        f = i + (i - b) / 2;
    }

    function withdrawAllAndUnwrap(bool) external view { require(msg.sender == address(this) && active != address(0), "adapter"); }

    function remove_all_liquidity_one_coin(int128 i, uint256) external {
        require(msg.sender == address(this) && active != address(0) && i == 0, "adapter");
        uint256 a = Token(lp).balanceOf(active);
        Token(lp).burn(active, a);
        Token(toks[0]).mint(active, a * 1013 / 1000);
    }

    function liquidateCreditAccount(address who, address to, uint256 skip, bool, MultiCall[] calldata calls) external {
        address h = creditAccounts[who];
        if (h == address(0)) revert HasNoOpenedAccountException();
        (uint256 v, uint256 w) = calcTotalValue(h);
        (,, uint256 d) = calcCreditAccountAccruedInterest(h);
        if (w >= d) revert CantLiquidateWithSuchHealthFactorException();
        _inside(h, calls);
        _close(h, to, skip, v * 9600 / 10000);
        delete creditAccounts[who];
        emit LiquidateCreditAccount(who, msg.sender, to, 0);
    }

    function _inside(address h, MultiCall[] calldata calls) private {
        active = h;
        for (uint256 i; i < calls.length; ++i) {
            if (calls[i].target != address(this)) revert TargetIsNotAdapterException();
            (bool ok,) = calls[i].target.call(calls[i].callData);
            require(ok, "adapter call");
        }
        active = address(0);
    }

    // due ＝ 貸し手と借り手に渡る合計。足りなければ清算する人が払い、余れば清算する人が受け取る
    function _close(address h, address to, uint256 skip, uint256 due) private {
        Token u = Token(toks[0]);
        uint256 have = u.balanceOf(h);
        if (have < due) u.transferFrom(msg.sender, h, due - have);
        Holder(h).send(address(u), address(this), due);
        if (have > due) Holder(h).send(address(u), to, have - due);
        for (uint256 i = 1; i < toks.length; ++i) {
            if (skip >> i & 1 == 1 || toks[i] == address(0)) continue;
            uint256 a = Token(toks[i]).balanceOf(h);
            if (a > 0) Holder(h).send(toks[i], to, a);
        }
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
