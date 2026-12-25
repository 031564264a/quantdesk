// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// テスト用のまね（本番では使わない）。tests/test_fb_govexec_venus_multi.py が anvil の、設定に書いてある実際の番地に置く。
contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function mint(address to, uint256 a) external { balanceOf[to] += a; }
    function approve(address s, uint256 a) external returns (bool) { allowance[msg.sender][s] = a; return true; }
    function transfer(address to, uint256 a) external returns (bool) { balanceOf[msg.sender] -= a; balanceOf[to] += a; return true; }
    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        allowance[f][msg.sender] -= a; balanceOf[f] -= a; balanceOf[to] += a; return true;
    }
}

contract Comptroller {
    address[] public all;
    address public oracle;
    address public owner;
    uint256 public closeFactorMantissa;
    uint256 public liquidationIncentiveMantissa;
    uint256 public minLiquidatableCollateral;
    mapping(address => uint256) public lt;
    mapping(address => uint256) public getUnderlyingPrice;      // オラクルも兼ねる

    function init(address lock) external {
        oracle = address(this); owner = lock; closeFactorMantissa = 0.5e18; liquidationIncentiveMantissa = 1.1e18; minLiquidatableCollateral = 100e18;
    }
    function add(address m, uint256 f, uint256 p) external { all.push(m); lt[m] = f; getUnderlyingPrice[m] = p; }
    function setCollateralFactor(address m, uint256, uint256 f) external { require(msg.sender == owner, "Unauthorized"); lt[m] = f; }
    function getAllMarkets() external view returns (address[] memory) { return all; }
    function getAssetsIn(address) external view returns (address[] memory) { return all; }
    function markets(address m) external view returns (bool, uint256, uint256) { return (true, 0, lt[m]); }     // 2 つ目は借りられる率
    function totalColl(address u) public view returns (uint256 c) {
        for (uint256 i; i < all.length; ++i) c += MToken(all[i]).balanceOf(u) * getUnderlyingPrice[all[i]] / 1e18;
    }
    function getAccountLiquidity(address u) public view returns (uint256, uint256, uint256) {
        uint256 c; uint256 d;
        for (uint256 i; i < all.length; ++i) {
            MToken m = MToken(all[i]);
            c += m.balanceOf(u) * getUnderlyingPrice[all[i]] / 1e18 * lt[all[i]] / 1e18;
            d += m.debt(u) * getUnderlyingPrice[all[i]] / 1e18;
        }
        return c >= d ? (uint256(0), c - d, uint256(0)) : (uint256(0), uint256(0), d - c);
    }
}

contract MToken {
    address public underlying;
    Comptroller public comptroller;
    mapping(address => uint256) public balanceOf;
    mapping(address => uint256) public debt;

    function init(address u, address c) external { underlying = u; comptroller = Comptroller(c); }
    function set(address u, uint256 coll, uint256 owed) external { balanceOf[u] = coll; debt[u] = owed; }
    function getCash() public view returns (uint256) { return Token(underlying).balanceOf(address(this)); }
    function getAccountSnapshot(address u) external view returns (uint256, uint256, uint256, uint256) { return (0, balanceOf[u], debt[u], 1e18); }
    // 本物（Venus の小さい池の型）と同じく、断る時は取り消す
    function liquidateBorrow(address u, uint256 a, address c) external returns (uint256) {
        (, , uint256 sf) = comptroller.getAccountLiquidity(u);
        require(sf > 0, "InsufficientShortfall");
        require(comptroller.totalColl(u) > comptroller.minLiquidatableCollateral(), "MinimalCollateralViolated");
        require(a <= debt[u] / 2, "TooMuchRepay");
        Token(underlying).transferFrom(msg.sender, address(this), a);
        debt[u] -= a;
        MToken(c).seize(msg.sender, u, a * comptroller.getUnderlyingPrice(address(this)) / comptroller.getUnderlyingPrice(c) * 105 / 100);
        return 0;
    }
    function seize(address to, address u, uint256 a) external { balanceOf[u] -= a; balanceOf[to] += a; }
    function redeem(uint256 a) external returns (uint256) { balanceOf[msg.sender] -= a; Token(underlying).transfer(msg.sender, a); return 0; }
}

// 予約はタイムロックを通して、開いた後にだれでも 1 回だけ実行できる
contract Timelock {
    uint256 public constant delay = 172800;
    address public admin;
    function init(address a) external { admin = a; }
    function run(address t, bytes calldata d) external { require(msg.sender == admin, "admin"); (bool ok, ) = t.call(d); require(ok, "Timelock::executeTransaction: Transaction execution reverted."); }
}

contract Governor {
    struct P { uint256 id; uint256 eta; bool canceled; bool executed; uint8 kind; }
    mapping(uint256 => P) public proposals;
    uint256 public lastProposalReceived;
    address public lock;
    address[] ts; string[] ss; bytes[] ds;
    event ProposalReceived(uint256 indexed proposalId, address[] targets, uint256[] values, string[] signatures, bytes[] calldatas, uint8 proposalType);

    function init(address l) external { lock = l; }
    function proposalTimelocks(uint256) external view returns (address) { return lock; }
    function receive_(uint256 id, address[] calldata t, string[] calldata s, bytes[] calldata d) external {
        delete ts; delete ss; delete ds;
        for (uint256 i; i < t.length; ++i) { ts.push(t[i]); ss.push(s[i]); ds.push(d[i]); }
        lastProposalReceived = id;
        proposals[id] = P(id, block.timestamp + 172800, false, false, 0);
        emit ProposalReceived(id, t, new uint256[](t.length), s, d, 0);
    }
    function state(uint256 id) public view returns (uint8) { P memory p = proposals[id]; require(p.id != 0, "invalid proposal id"); return p.canceled ? 0 : p.executed ? 2 : 1; }
    function cancel(uint256 id) external { proposals[id].canceled = true; }
    function execute(uint256 id) external {
        require(state(id) == 1, "OmnichainGovernanceExecutor::execute: proposal can only be executed if it is queued");
        require(block.timestamp >= proposals[id].eta, "Timelock::executeTransaction: Transaction hasn't surpassed time lock.");
        proposals[id].executed = true;
        for (uint256 i; i < ts.length; ++i) Timelock(lock).run(ts[i], bytes(ss[i]).length == 0 ? ds[i] : abi.encodePacked(bytes4(keccak256(bytes(ss[i]))), ds[i]));
    }
}

interface ICb {
    function uniswapV3SwapCallback(int256, int256, bytes calldata) external;
    function uniswapV3FlashCallback(uint256, uint256, bytes calldata) external;
}

contract Pool {
    address public token0;
    address public token1;
    uint256 public n;      // token1 / token0（最小の単位どうし。1e18 倍）
    uint256 public fee;
    bool locked;

    modifier lock() { require(!locked, "LOK"); locked = true; _; locked = false; }
    function init(address a, address b, uint256 n_, uint256 fee_) external { (token0, token1, n, fee) = (a, b, n_, fee_); }
    function flash(address to, uint256 a0, uint256 a1, bytes calldata d) external lock {
        uint256 b0 = Token(token0).balanceOf(address(this)); uint256 b1 = Token(token1).balanceOf(address(this));
        uint256 f0 = (a0 * fee + 999999) / 1e6; uint256 f1 = (a1 * fee + 999999) / 1e6;
        if (a0 > 0) Token(token0).transfer(to, a0);
        if (a1 > 0) Token(token1).transfer(to, a1);
        ICb(msg.sender).uniswapV3FlashCallback(f0, f1, d);
        require(Token(token0).balanceOf(address(this)) >= b0 + f0 && Token(token1).balanceOf(address(this)) >= b1 + f1, "F");
    }
    function swap(address to, bool zero, int256 amt, uint160 lim, bytes calldata d) external lock returns (int256, int256) {
        require(amt > 0, "AS");
        require(zero ? (lim > 4295128739 && lim < 2 ** 96) : (lim > 2 ** 96 && lim < 1461446703485210103287273052203988822378723970342), "SPL");
        uint256 i = uint256(amt);
        uint256 o = (zero ? i * n / 1e18 : i * 1e18 / n) * (1e6 - fee) / 1e6;
        (address ti, address to_) = zero ? (token0, token1) : (token1, token0);
        Token(to_).transfer(to, o);
        uint256 b = Token(ti).balanceOf(address(this));
        zero ? ICb(msg.sender).uniswapV3SwapCallback(amt, -int256(o), d) : ICb(msg.sender).uniswapV3SwapCallback(-int256(o), amt, d);
        require(Token(ti).balanceOf(address(this)) >= b + i, "IIA");
        return (0, 0);
    }
}

contract Factory {
    mapping(bytes32 => address) public p;
    function set(address a, address b, uint24 f, address pool) external { p[keccak256(abi.encode(a, b, f))] = pool; p[keccak256(abi.encode(b, a, f))] = pool; }
    function getPool(address a, address b, uint24 f) external view returns (address) { return p[keccak256(abi.encode(a, b, f))]; }
}

// SyncSwap の Classic：預かり口に送ってから、池の分として預け、池が替える
contract SyncVault {
    mapping(address => uint256) public seen;
    mapping(address => mapping(address => uint256)) public held;
    function deposit(address t, address to) external returns (uint256 a) { a = Token(t).balanceOf(address(this)) - seen[t]; seen[t] += a; held[to][t] += a; }
    function take(address t, address to, uint256 a) external { held[msg.sender][t] -= a; seen[t] -= a; Token(t).transfer(to, a); }
}

contract SyncPool {
    address public vault;
    address public token0;
    address public token1;
    uint256 r0;
    uint256 r1;
    function init(address v, address a, address b) external { (vault, token0, token1) = (v, a, b); sync(); }
    function sync() public { r0 = SyncVault(vault).held(address(this), token0); r1 = SyncVault(vault).held(address(this), token1); }
    function getReserves() external view returns (uint256, uint256) { return (r0, r1); }
    function swap(bytes calldata d, address, address, bytes calldata) external {
        (address t, address to, uint8 mode) = abi.decode(d, (address, address, uint8));
        require(mode == 2, "mode");
        bool zero = t == token0;
        uint256 i = SyncVault(vault).held(address(this), t) - (zero ? r0 : r1);
        require(i > 0, "InsufficientInput");
        uint256 o = (zero ? r1 : r0) * i / ((zero ? r0 : r1) + i) * 998 / 1000;
        SyncVault(vault).take(zero ? token1 : token0, to, o);
        sync();
    }
}

contract SyncFactory {
    mapping(bytes32 => address) p;
    function set(address a, address b, address pool) external { p[keccak256(abi.encode(a, b))] = pool; p[keccak256(abi.encode(b, a))] = pool; }
    function getPool(address a, address b) external view returns (address) { return p[keccak256(abi.encode(a, b))]; }
}

contract Multicall {
    struct C { address to; bytes data; }
    struct R { bool ok; bytes ret; }
    function tryAggregate(bool, C[] calldata c) external returns (R[] memory r) {
        r = new R[](c.length);
        for (uint256 i; i < c.length; ++i) (r[i].ok, r[i].ret) = c[i].to.call(c[i].data);
    }
}
