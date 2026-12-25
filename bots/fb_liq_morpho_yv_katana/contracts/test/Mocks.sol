// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// tests/test_fb_liq_morpho_sp_xlayer.py 用のまね（土台は fb_liq_morpho_xlayer の Mocks。終わりに 4626 の金庫 Vault を足した）。Morpho は利息・値段・持分を実物と同じ式で数え、担保を先に渡して後で返済を引き取る。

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

    mapping(bytes32 => Params) public idToMarketParams;
    mapping(bytes32 => Market) public market;
    mapping(bytes32 => mapping(address => Pos)) public position;

    event Liquidate(bytes32 indexed id, address indexed caller, address indexed borrower, uint256 repaid, uint256 repaidShares, uint256 seized, uint256 bad, uint256 badShares);

    function create(Params memory p) external returns (bytes32 id) {
        id = keccak256(abi.encode(p));
        idToMarketParams[id] = p;
        market[id].last = uint128(block.timestamp);
    }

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

    function _size(Params memory p, bytes32 id, address u, uint256 seized, uint256 shares) private returns (uint256, uint256, uint256 repaid) {
        Market storage m = market[id];
        Pos storage q = position[id][u];
        uint256 px = Oracle(p.oracle).price();
        uint256 debt = (uint256(q.shares) * (uint256(m.ba) + 1) + m.bs + 1e6 - 1) / (uint256(m.bs) + 1e6);
        require(debt > uint256(q.coll) * px / 1e36 * p.lltv / 1e18, "position is healthy");
        uint256 lif = 1e36 / (1e18 - 0.3e18 * (1e18 - p.lltv) / 1e18);
        if (lif > 1.15e18) lif = 1.15e18;
        if (seized > 0) shares = seized * px / 1e36 * 1e18 / lif * (uint256(m.bs) + 1e6) / (uint256(m.ba) + 1);
        else seized = shares * (uint256(m.ba) + 1) / (uint256(m.bs) + 1e6) * lif / 1e18 * 1e36 / px;
        repaid = (shares * (uint256(m.ba) + 1) + m.bs + 1e6 - 1) / (uint256(m.bs) + 1e6);
        q.shares -= uint128(shares);
        q.coll -= uint128(seized);
        m.bs -= uint128(shares);
        m.ba = repaid > m.ba ? 0 : m.ba - uint128(repaid);
        return (seized, shares, repaid);
    }

    function liquidate(Params memory p, address u, uint256 seized, uint256 shares, bytes memory data) external returns (uint256, uint256 repaid) {
        require((seized == 0) != (shares == 0), "inconsistent input");
        bytes32 id = keccak256(abi.encode(p));
        _accrue(id, p);
        (seized, shares, repaid) = _size(p, id, u, seized, shares);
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

/// Uniswap v3 型：先に渡してから uniswapV3SwapCallback で払わせる。spy を置くと、売っている最中に別の番地（spy）から契約の呼び返しを叩かせて、通ったかを leaked に残す。maxIn を超える量は売れない（薄いプール）。
contract MockPool {
    address public token0;
    address public token1;
    uint256 public num; // token0 1 に対する token1
    uint256 public den;
    uint256 public maxIn = type(uint256).max;
    uint160 public sqrtP;
    address public spy;
    bool public leaked;
    bool public partialFill; // true：maxIn を超える分は受け取らない（値段の限りで止まる本物の動き。売り手に売り残しが出る）

    constructor(address a, address b, uint256 n, uint256 d) {
        (token0, token1, num, den) = (a, b, n, d);
        require(a < b, "order");
    }

    function cap(uint256 x) external {
        maxIn = x;
    }

    function setPartial(bool x) external {
        partialFill = x;
    }

    function setSpy(address x) external {
        spy = x;
    }

    function setSqrt(uint160 x) external {
        sqrtP = x;
    }

    function slot0() external view returns (uint160, int24, uint16, uint16, uint16, uint32, bool) {
        return (sqrtP, 0, 0, 0, 0, 0, true);
    }

    function swap(address to, bool z, int256 amt, uint160, bytes calldata data) external returns (int256 a0, int256 a1) {
        uint256 i = uint256(amt);
        uint256 used = i > maxIn ? maxIn : i;
        if (partialFill) i = used;
        uint256 out = z ? used * num / den : used * den / num;
        (address ti, address to_) = z ? (token0, token1) : (token1, token0);
        Token(to_).transfer(to, out);
        uint256 b = Token(ti).balanceOf(address(this));
        (a0, a1) = z ? (int256(i), -int256(out)) : (-int256(out), int256(i));
        if (spy != address(0)) {
            (bool x, bool y, bool w) = Attacker(spy).hit(msg.sender);
            leaked = x || y || w;
        }
        IV3Cb(msg.sender).uniswapV3SwapCallback(a0, a1, data);
        require(Token(ti).balanceOf(address(this)) >= b + i, "IIA");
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

contract Multicall {
    struct Call {
        address target;
        bytes data;
    }

    struct Res {
        bool ok;
        bytes data;
    }

    function tryAggregate(bool, Call[] calldata c) external returns (Res[] memory r) {
        r = new Res[](c.length);
        for (uint256 i = 0; i < c.length; i++) (r[i].ok, r[i].data) = c[i].target.call(c[i].data);
    }

    function getCurrentBlockTimestamp() external view returns (uint256) {
        return block.timestamp;
    }
}

/// 関係ない相手：コールバックを直に呼んで、契約から抜けるかを試す。
contract Attacker {
    function hit(address bot) external returns (bool a, bool b, bool c) {
        (a,) = bot.call(abi.encodeWithSignature("pancakeV3SwapCallback(int256,int256,bytes)", int256(1), int256(0), ""));
        (b,) = bot.call(abi.encodeWithSignature("uniswapV3SwapCallback(int256,int256,bytes)", int256(1), int256(0), ""));
        (c,) = bot.call(abi.encodeWithSignature("onMorphoLiquidate(uint256,bytes)", uint256(1), ""));
    }
}

/// ERC-4626 の金庫のまね（spUSDC・spUSDG）。株 1e6 につき rate の asset を払い戻す。手元の asset が足りなければ取り消し（実物の maxRedeem と同じ頭打ち）。
contract Vault {
    address public asset;
    uint256 public rate = 1e6; // 株 1e6 あたりの asset
    mapping(address => uint256) public balanceOf;

    constructor(address a) {
        asset = a;
    }

    function setRate(uint256 r) external {
        rate = r;
    }

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }

    function convertToAssets(uint256 s) public view returns (uint256) {
        return s * rate / 1e6;
    }

    function redeem(uint256 shares, address receiver, address owner_) external returns (uint256 out) {
        require(msg.sender == owner_, "allowance");
        out = convertToAssets(shares);
        require(Token(asset).balanceOf(address(this)) >= out, "insufficient liquidity");
        balanceOf[owner_] -= shares;
        Token(asset).transfer(receiver, out);
    }
}
