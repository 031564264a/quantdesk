// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// テスト用のまね（本番では使わない）。tests/test_fb_govexec_comp2_eth.py が anvil の、設定に書いてある実際の番地に置く。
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

contract Weth is Token {
    receive() external payable { balanceOf[msg.sender] += msg.value; }
    function deposit() external payable { balanceOf[msg.sender] += msg.value; }
}

contract Comptroller {
    address[] public all;
    address public oracle;
    address public admin;
    uint256 public closeFactorMantissa;
    uint256 public liquidationIncentiveMantissa;
    mapping(address => uint256) public cf;
    mapping(address => bool) public borrowGuardianPaused;
    mapping(address => uint256) public getUnderlyingPrice;      // オラクルも兼ねる

    function init(address lock) external { oracle = address(this); admin = lock; closeFactorMantissa = 0.5e18; liquidationIncentiveMantissa = 1.08e18; }
    function add(address m, uint256 f, uint256 p) external { all.push(m); cf[m] = f; getUnderlyingPrice[m] = p; borrowGuardianPaused[m] = true; }
    function _setCollateralFactor(address m, uint256 f) external returns (uint256) { require(msg.sender == admin, "Unauthorized"); cf[m] = f; return 0; }
    function getAllMarkets() external view returns (address[] memory) { return all; }
    function getAssetsIn(address) external view returns (address[] memory) { return all; }
    function markets(address m) external view returns (bool, uint256, bool) { return (true, cf[m], false); }
    // 本物の Comptroller と同じ 3 つの条件
    function isDeprecated(address m) public view returns (bool) { return cf[m] == 0 && borrowGuardianPaused[m] && CToken(payable(m)).reserveFactorMantissa() == 1e18; }
    function getAccountLiquidity(address u) public view returns (uint256, uint256, uint256) {
        uint256 c; uint256 d;
        for (uint256 i; i < all.length; ++i) {
            CToken m = CToken(payable(all[i]));
            c += m.balanceOf(u) * getUnderlyingPrice[all[i]] / 1e18 * cf[all[i]] / 1e18;
            d += m.debt(u) * getUnderlyingPrice[all[i]] / 1e18;
        }
        return c >= d ? (uint256(0), c - d, uint256(0)) : (uint256(0), uint256(0), d - c);
    }
}

contract CToken {
    address under;
    Comptroller public comptroller;
    uint256 share;
    bool old;              // 古い市場：protocolSeizeShareMantissa が無く、同じ市場の担保を取る清算を断る
    uint256 public constant reserveFactorMantissa = 1e18;
    mapping(address => uint256) public balanceOf;
    mapping(address => uint256) public debt;

    receive() external payable {}
    function init(address u, address c, bool o) external { under = u; comptroller = Comptroller(c); old = o; share = o ? 0 : 0.028e18; }
    function set(address u, uint256 coll, uint256 owed) external { balanceOf[u] = coll; debt[u] = owed; }
    function underlying() external view returns (address) { require(under != address(0), "no underlying"); return under; }
    function protocolSeizeShareMantissa() external view returns (uint256) { require(!old, "none"); return share; }
    function getCash() public view returns (uint256) { return under == address(0) ? address(this).balance : Token(under).balanceOf(address(this)); }
    function borrowBalanceStored(address u) external view returns (uint256) { return debt[u]; }
    function getAccountSnapshot(address u) external view returns (uint256, uint256, uint256, uint256) { return (0, balanceOf[u], debt[u], 1e18); }
    function transfer(address to, uint256 a) external returns (bool) { balanceOf[msg.sender] -= a; balanceOf[to] += a; return true; }
    function liquidateBorrow(address u, uint256 a, address c) external returns (uint256) {
        if (comptroller.isDeprecated(address(this))) require(a <= debt[u], "Can not repay more than the total borrow");
        else {
            (, , uint256 sf) = comptroller.getAccountLiquidity(u);
            require(sf > 0, "INSUFFICIENT_SHORTFALL");
            require(a <= debt[u] / 2, "TOO_MUCH_REPAY");
        }
        require(!(old && c == address(this)), "re-entered");
        Token(under).transferFrom(msg.sender, address(this), a);
        debt[u] -= a;
        CToken(payable(c)).seize(msg.sender, u, a * comptroller.getUnderlyingPrice(address(this)) / comptroller.getUnderlyingPrice(c) * 108 / 100);
        return 0;
    }
    function seize(address to, address u, uint256 a) external { balanceOf[u] -= a; balanceOf[to] += a - a * share / 1e18; }
    function redeem(uint256 a) external returns (uint256) {
        balanceOf[msg.sender] -= a;
        if (under == address(0)) { (bool ok, ) = msg.sender.call{value: a}(""); require(ok, "eth"); }
        else Token(under).transfer(msg.sender, a);
        return 0;
    }
}

contract Timelock {
    address public admin;
    function init(address a) external { admin = a; }
    function run(address t, bytes calldata d) external { require(msg.sender == admin, "admin"); (bool ok, ) = t.call(d); require(ok, "Timelock::executeTransaction: Transaction execution reverted."); }
}

// Compound の Governor の形：番号順の提案・proposalDetails・proposalEta・state。開いた後にだれでも 1 回だけ実行できる
contract Governor {
    uint256 public proposalCount;
    address public timelock;
    address[] ts; bytes[] ds;
    mapping(uint256 => uint256) public proposalEta;
    mapping(uint256 => uint256) public state;

    function init(address l) external { timelock = l; }
    function propose_(uint256 id, address[] calldata t, bytes[] calldata d) external {
        delete ts; delete ds;
        for (uint256 i; i < t.length; ++i) { ts.push(t[i]); ds.push(d[i]); }
        proposalCount = id; state[id] = 1;
    }
    function queue_(uint256 id) external { state[id] = 5; proposalEta[id] = block.timestamp + 172800; }
    function setState(uint256 id, uint256 s) external { state[id] = s; }
    function proposalDetails(uint256 id) external view returns (address[] memory, uint256[] memory, bytes[] memory, bytes32) { require(id == proposalCount, "unknown"); return (ts, new uint256[](ts.length), ds, 0); }
    function execute(uint256 id) external payable {
        require(state[id] == 5, "GovernorUnexpectedProposalState");
        require(block.timestamp >= proposalEta[id], "Timelock::executeTransaction: Transaction hasn't surpassed time lock.");
        state[id] = 7;
        for (uint256 i; i < ts.length; ++i) Timelock(timelock).run(ts[i], ds[i]);
    }
}

// 0x の Settler の BASIC だけ（割合は 100 万が全部。ETH は value で渡し、中身にも額を書く）
contract Settler {
    struct Slip { address recipient; address buy; uint256 min; }
    receive() external payable {}
    function execute(Slip calldata, bytes[] calldata acts, bytes32) external payable returns (bool) {
        for (uint256 i; i < acts.length; ++i) {
            require(bytes4(acts[i][:4]) == bytes4(keccak256("BASIC(address,uint256,address,uint256,bytes)")), "action");
            (address t, uint256 part, address to, uint256 pos, bytes memory d) = abi.decode(acts[i][4:], (address, uint256, address, uint256, bytes));
            bool eth = t == 0xEeeeeEeeeEeEeeEeEeEeeEEEeeeeEeeeeeeeEEeE;
            uint256 a = (eth ? address(this).balance : Token(t).balanceOf(address(this))) * part / 1e6;
            require(pos + 32 <= d.length, "pos");
            assembly { mstore(add(add(d, 32), pos), a) }
            (bool ok, ) = to.call{value: eth ? a : 0}(d);
            require(ok, "basic");
        }
        return true;
    }
}

interface IBack {
    function onMorphoFlashLoan(uint256, bytes calldata) external;
    function onFlashLoan(address, address, uint256, uint256, bytes calldata) external returns (bytes32);
}

contract Lender {
    function flashLoan(address t, uint256 a, bytes calldata d) external {      // Morpho
        Token(t).transfer(msg.sender, a); IBack(msg.sender).onMorphoFlashLoan(a, d); Token(t).transferFrom(msg.sender, address(this), a);
    }
    function maxFlashLoan(address t) external view returns (uint256) { return Token(t).balanceOf(address(this)); }
    function flashFee(address, uint256) external pure returns (uint256) { return 0; }
    function flashLoan(address to, address t, uint256 a, bytes calldata d) external returns (bool) {      // DssFlash（ERC-3156）
        Token(t).transfer(to, a);
        require(IBack(to).onFlashLoan(msg.sender, t, a, 0, d) == keccak256("ERC3156FlashBorrower.onFlashLoan"), "cb");
        return Token(t).transferFrom(to, address(this), a);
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

contract Multicall {
    struct C { address to; bytes data; }
    struct R { bool ok; bytes ret; }
    function tryAggregate(bool, C[] calldata c) external returns (R[] memory r) {
        r = new R[](c.length);
        for (uint256 i; i < c.length; ++i) (r[i].ok, r[i].ret) = c[i].to.call(c[i].data);
    }
}
