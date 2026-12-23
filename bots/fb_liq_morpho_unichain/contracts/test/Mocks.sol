// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// tests/test_fb_liq_morpho_unichain.py 用のまね。Morpho は利息・値段・持分を実物と同じ式で数え、担保を先に渡して後で返済を引き取る。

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

interface IUnlockCb {
    function unlockCallback(bytes calldata) external returns (bytes memory);
}

interface ISpy {
    function hit(address bot) external returns (bool, bool, bool);
}

struct Key {
    address currency0;
    address currency1;
    uint24 fee;
    int24 tickSpacing;
    address hooks;
}

struct SwapArgs {
    bool zeroForOne;
    int256 amountSpecified;
    uint160 sqrtPriceLimitX96;
}

/// Uniswap v4 の PoolManager のまね：unlock の中だけ swap・take・settle ができ、終わりに帳簿（通貨ごとの貸し借り）が 0 でなければ取り消す。
/// プールは (currency0, currency1, fee, tickSpacing, hooks = 0) ごとに決まった値段（1 の currency0 = num / den の currency1）。cap は 1 回に売れる量の上限（超えた分は売れ残る）。
contract MockManager {
    struct P {
        uint256 num;
        uint256 den;
        uint256 cap;
    }

    mapping(bytes32 => P) public pools;
    mapping(address => int256) public delta;
    address[] private touched;
    address public locker;
    address public synced;
    uint256 private syncedBal;
    address public spy;
    uint256 public leaked;

    error PoolNotInitialized();

    receive() external payable {}

    function set(address c0, address c1, uint24 fee, int24 ts, uint256 num, uint256 den) external {
        require(c0 < c1, "order");
        pools[keccak256(abi.encode(Key(c0, c1, fee, ts, address(0))))] = P(num, den, type(uint256).max);
    }

    function cap(address c0, address c1, uint24 fee, int24 ts, uint256 x) external {
        pools[keccak256(abi.encode(Key(c0, c1, fee, ts, address(0))))].cap = x;
    }

    function setSpy(address x) external {
        spy = x;
    }

    function _add(address c, int256 d) private {
        touched.push(c);
        delta[c] += d;
    }

    function unlock(bytes calldata data) external returns (bytes memory r) {
        require(locker == address(0), "locked");
        locker = msg.sender;
        r = IUnlockCb(msg.sender).unlockCallback(data);
        for (uint256 i = 0; i < touched.length; i++) {
            require(delta[touched[i]] == 0, "CurrencyNotSettled");
        }
        delete touched;
        locker = address(0);
    }

    function swap(Key memory key, SwapArgs memory a, bytes calldata) external returns (int256) {
        require(msg.sender == locker, "ManagerLocked");
        P memory p = pools[keccak256(abi.encode(key))];
        if (p.num == 0) revert PoolNotInitialized();
        require(a.amountSpecified < 0, "exact in only");
        if (spy != address(0)) {
            (bool x, bool y, bool z) = ISpy(spy).hit(msg.sender);
            if (x || y || z) leaked += 1;
        }
        uint256 amtIn = uint256(-a.amountSpecified);
        if (amtIn > p.cap) amtIn = p.cap;
        uint256 out = a.zeroForOne ? amtIn * p.num / p.den : amtIn * p.den / p.num;
        (address cIn, address cOut) = a.zeroForOne ? (key.currency0, key.currency1) : (key.currency1, key.currency0);
        _add(cIn, -int256(amtIn));
        _add(cOut, int256(out));
        (int256 a0, int256 a1) = a.zeroForOne ? (-int256(amtIn), int256(out)) : (int256(out), -int256(amtIn));
        return (a0 << 128) | int256(uint256(uint128(int128(a1))));
    }

    function sync(address c) external {
        synced = c;
        syncedBal = Token(c).balanceOf(address(this));
    }

    function settle() external payable returns (uint256 paid) {
        require(msg.sender == locker, "ManagerLocked");
        if (msg.value > 0) {
            paid = msg.value;
            _add(address(0), int256(paid));
        } else {
            paid = Token(synced).balanceOf(address(this)) - syncedBal;
            _add(synced, int256(paid));
            synced = address(0);
        }
    }

    function take(address c, address to, uint256 amount) external {
        require(msg.sender == locker, "ManagerLocked");
        _add(c, -int256(amount));
        if (c == address(0)) {
            (bool ok,) = to.call{value: amount}("");
            require(ok, "native");
        } else {
            Token(c).transfer(to, amount);
        }
    }
}

/// WETH のまね：Token と同じ残高に、ほどく（withdraw）だけ足したもの。native はテストが先に入れておく。
contract MockWeth {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    receive() external payable {}

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
    }

    function approve(address s, uint256 a) external returns (bool) {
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

    function withdraw(uint256 a) external {
        balanceOf[msg.sender] -= a;
        (bool ok,) = msg.sender.call{value: a}("");
        require(ok, "native");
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
        (a,) = bot.call(abi.encodeWithSignature("unlockCallback(bytes)", ""));
        (b,) = bot.call(abi.encodeWithSignature("onMorphoLiquidate(uint256,bytes)", uint256(1), ""));
        (c,) = bot.call(abi.encodeWithSignature("rescue(address,uint256)", address(0), uint256(1)));
    }
}
