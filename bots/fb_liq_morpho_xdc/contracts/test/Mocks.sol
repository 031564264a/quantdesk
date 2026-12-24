// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// tests/test_fb_liq_morpho_xdc.py 用のまね。Morpho は bots/fb_liq_morpho_arc のまねと同じ式。プールは流動性が一定の Uniswap v3 の式で、受け取る量の指定（負の amount）だけ。

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
    }

    function approve(address s, uint256 a) external returns (bool) {
        require(a == 0 || allowance[msg.sender][s] == 0, "usdt-approve");
        allowance[msg.sender][s] = a;
        return true;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }

    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        require(allowance[f][msg.sender] >= a, "transferFrom reverted");
        allowance[f][msg.sender] -= a;
        balanceOf[f] -= a;
        balanceOf[to] += a;
        return true;
    }
}

contract Oracle {
    uint256 public price;

    function set(uint256 p) external {
        price = p;
    }
}

struct Params {
    address loan;
    address coll;
    address oracle;
    address irm;
    uint256 lltv;
}

struct Market {
    uint128 sa;
    uint128 ss;
    uint128 ba;
    uint128 bs;
    uint128 last;
    uint128 fee;
}

contract Irm {
    uint256 public rate;

    function set(uint256 r) external {
        rate = r;
    }

    function borrowRateView(Params memory, Market memory) external view returns (uint256) {
        return rate;
    }
}

interface ICb {
    function onMorphoLiquidate(uint256, bytes calldata) external;
}

contract MockMorpho {
    struct Pos {
        uint256 supply;
        uint128 shares;
        uint128 coll;
    }

    mapping(bytes32 => Market) public market;
    mapping(bytes32 => mapping(address => Pos)) public position;

    event Liquidate(bytes32 indexed id, address indexed caller, address indexed borrower, uint256 repaid, uint256 repaidShares, uint256 seized, uint256 bad, uint256 badShares);

    function put(bytes32 id, address u, uint128 assets, uint128 coll) external {
        uint128 sh = assets * 1e6;
        market[id].ba += assets;
        market[id].bs += sh;
        market[id].last = uint128(block.timestamp);
        position[id][u].shares += sh;
        position[id][u].coll += coll;
    }

    function _accrue(bytes32 id, Params memory p) private {
        Market storage m = market[id];
        uint256 x = Irm(p.irm).rate() * (block.timestamp - m.last);
        uint256 y = x * x / 2e18;
        m.ba += uint128(uint256(m.ba) * (x + y + y * x / 3e18) / 1e18);
        m.last = uint128(block.timestamp);
    }

    function _size(Params memory p, bytes32 id, address u, uint256 shares) private returns (uint256 seized, uint256 repaid) {
        Market storage m = market[id];
        Pos storage q = position[id][u];
        uint256 px = Oracle(p.oracle).price();
        uint256 debt = (uint256(q.shares) * (uint256(m.ba) + 1) + m.bs + 1e6 - 1) / (uint256(m.bs) + 1e6);
        require(debt > uint256(q.coll) * px / 1e36 * p.lltv / 1e18, "position is healthy");
        uint256 lif = 1e36 / (1e18 - 0.3e18 * (1e18 - p.lltv) / 1e18);
        if (lif > 1.15e18) lif = 1.15e18;
        seized = shares * (uint256(m.ba) + 1) / (uint256(m.bs) + 1e6) * lif / 1e18 * 1e36 / px;
        repaid = (shares * (uint256(m.ba) + 1) + m.bs + 1e6 - 1) / (uint256(m.bs) + 1e6);
        q.shares -= uint128(shares);
        q.coll -= uint128(seized);
        m.bs -= uint128(shares);
        m.ba = repaid > m.ba ? 0 : m.ba - uint128(repaid);
    }

    function liquidate(Params memory p, address u, uint256 seized, uint256 shares, bytes memory data) external returns (uint256, uint256 repaid) {
        require(seized == 0 && shares > 0, "inconsistent input");
        bytes32 id = keccak256(abi.encode(p));
        _accrue(id, p);
        (seized, repaid) = _size(p, id, u, shares);
        Token(p.coll).transfer(msg.sender, seized);
        emit Liquidate(id, msg.sender, u, repaid, shares, seized, 0, 0);
        if (data.length > 0) ICb(msg.sender).onMorphoLiquidate(repaid, data);
        Token(p.loan).transferFrom(msg.sender, address(this), repaid);
        return (seized, repaid);
    }
}

interface IV3Cb {
    function uniswapV3SwapCallback(int256, int256, bytes calldata) external;
}

/// token0（WXDC）を受け取り token1（USDC）を出す。流動性 L は一定。
contract MockPool {
    uint256 constant Q96 = 2 ** 96;
    address public token0;
    address public token1;
    uint160 public sqrtP;
    uint128 public liquidity;
    uint256 public fee;

    constructor(address a, address b, uint160 s, uint128 l, uint256 f) {
        require(a < b, "order");
        (token0, token1, sqrtP, liquidity, fee) = (a, b, s, l, f);
    }

    function slot0() external view returns (uint160, int24, uint16, uint16, uint16, uint32, bool) {
        return (sqrtP, 0, 0, 0, 0, 0, true);
    }

    /// USDC を out だけ出すのに要る WXDC（手数料込み）。値段も動かす。
    function take(address to, uint256 out) public returns (uint256 pay) {
        uint256 s = sqrtP;
        uint256 n = s - out * Q96 / liquidity - 1;
        pay = (uint256(liquidity) * Q96 / n - uint256(liquidity) * Q96 / s) * 1e6 / (1e6 - fee) + 1;
        sqrtP = uint160(n);
        Token(token1).transfer(to, out);
    }

    function swap(address to, bool z, int256 amt, uint160 lim, bytes calldata data) external returns (int256 a0, int256 a1) {
        require(z && amt < 0 && lim > 0, "only exact out");
        uint256 b = Token(token0).balanceOf(address(this));
        uint256 pay = take(to, uint256(-amt));
        (a0, a1) = (int256(pay), amt);
        IV3Cb(msg.sender).uniswapV3SwapCallback(a0, a1, data);
        require(Token(token0).balanceOf(address(this)) >= b + pay, "IIA");
    }
}

struct OutParams {
    address tokenIn;
    address tokenOut;
    uint24 fee;
    address recipient;
    uint256 deadline;
    uint256 amountOut;
    uint256 amountInMaximum;
    uint160 sqrtPriceLimitX96;
}

/// XSwap のルーターの形：呼んだ人から承認の分だけ引き落とす。
contract MockRouter {
    MockPool public pool;

    constructor(MockPool p) {
        pool = p;
    }

    function exactOutputSingle(OutParams calldata p) external returns (uint256 pay) {
        require(block.timestamp <= p.deadline && p.tokenIn == pool.token0() && p.tokenOut == pool.token1() && p.fee == pool.fee(), "bad params");
        pay = pool.take(p.recipient, p.amountOut);
        require(pay <= p.amountInMaximum, "Too much requested");
        Token(p.tokenIn).transferFrom(msg.sender, address(pool), pay);
    }
}

contract Factory {
    mapping(bytes32 => address) private p;

    function add(address a, address b, uint24 f, address x) external {
        p[keccak256(abi.encode(a, b, f))] = x;
        p[keccak256(abi.encode(b, a, f))] = x;
    }

    function getPool(address a, address b, uint24 f) external view returns (address) {
        return p[keccak256(abi.encode(a, b, f))];
    }
}
