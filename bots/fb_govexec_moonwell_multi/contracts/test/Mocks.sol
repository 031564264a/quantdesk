// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// テスト用のまね（本番では使わない）。tests/test_fb_govexec_moonwell_multi.py が anvil の、設定に書いてある実際の番地に置く。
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
    uint256 public closeFactorMantissa = 0.5e18;
    uint256 public liquidationIncentiveMantissa = 1.1e18;
    mapping(address => uint256) public cf;
    mapping(address => uint256) public getUnderlyingPrice;      // オラクルも兼ねる

    function init() external { delete all; oracle = address(this); closeFactorMantissa = 0.5e18; liquidationIncentiveMantissa = 1.1e18; }
    function add(address m, uint256 f, uint256 p) external { all.push(m); cf[m] = f; getUnderlyingPrice[m] = p; }
    function setCf(address m, uint256 f) external { cf[m] = f; }
    function getAllMarkets() external view returns (address[] memory) { return all; }
    function markets(address m) external view returns (bool, uint256) { return (true, cf[m]); }
    function getAccountLiquidity(address u) public view returns (uint256, uint256, uint256) {
        uint256 c; uint256 d;
        for (uint256 i; i < all.length; ++i) {
            MToken m = MToken(all[i]);
            c += m.balanceOf(u) * getUnderlyingPrice[all[i]] / 1e18 * cf[all[i]] / 1e18;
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
    function exchangeRateStored() external pure returns (uint256) { return 1e18; }
    function getCash() public view returns (uint256) { return Token(underlying).balanceOf(address(this)); }
    function getAccountSnapshot(address u) external view returns (uint256, uint256, uint256, uint256) { return (0, balanceOf[u], debt[u], 1e18); }
    // 本物と同じく、断る時は取り消さずに番号を返す
    function liquidateBorrow(address u, uint256 a, address c) external returns (uint256) {
        (, , uint256 sf) = comptroller.getAccountLiquidity(u);
        if (sf == 0 || a > debt[u] / 2) return 3;
        Token(underlying).transferFrom(msg.sender, address(this), a);
        debt[u] -= a;
        MToken(c).seize(msg.sender, u, a * comptroller.getUnderlyingPrice(address(this)) / comptroller.getUnderlyingPrice(c) * 107 / 100);
        return 0;
    }
    function seize(address to, address u, uint256 a) external { balanceOf[u] -= a; balanceOf[to] += a; }
    function redeem(uint256 a) external returns (uint256) { balanceOf[msg.sender] -= a; Token(underlying).transfer(msg.sender, a); return 0; }
}

// 予約の時刻から 1 日たつと、だれでも 1 回だけ実行できる
contract Governor {
    uint256 public constant proposalDelay = 86400;
    uint256 public opens;
    bool public done;
    address public comp;
    address public m;
    uint256 public f;
    event ExecutedTransaction(address indexed target, uint256 value, bytes data);
    event QueuedTransaction(address intendedRecipient, address[] targets, uint256[] values, bytes[] payloads);

    function init(uint256 o, address c, address m_, uint256 f_) external { opens = o; done = false; comp = c; m = m_; f = f_; }
    function queueProposal(bytes calldata) external { emit QueuedTransaction(address(this), new address[](0), new uint256[](0), new bytes[](0)); }
    function executeProposal(bytes calldata) external {
        require(block.timestamp >= opens, "TemporalGovernor: timelock not finished");
        require(!done, "TemporalGovernor: tx already executed");
        done = true;
        Comptroller(comp).setCf(m, f);
        emit ExecutedTransaction(comp, 0, "");
    }
}

interface ICb { function uniswapV3SwapCallback(int256, int256, bytes calldata) external; }

contract Pool {
    address public token0;
    address public token1;
    uint256 public n;      // token1 / token0（最小の単位どうし。1e18 倍）
    uint256 public fee;

    function init(address a, address b, uint256 n_, uint256 fee_) external { token0 = a; token1 = b; n = n_; fee = fee_; }
    function swap(address to, bool zero, int256 amt, uint160 lim, bytes calldata d) external returns (int256, int256) {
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
    function set(address a, address b, address pool) external { p[keccak256(abi.encode(a, b))] = pool; p[keccak256(abi.encode(b, a))] = pool; }
    function getPool(address a, address b, uint24 f) external view returns (address) { return f == 500 ? p[keccak256(abi.encode(a, b))] : address(0); }
    function getPool(address, address, int24) external pure returns (address) { return address(0); }
}

interface IMorphoCb { function onMorphoFlashLoan(uint256, bytes calldata) external; }

contract Morpho {
    function flashLoan(address t, uint256 a, bytes calldata d) external {
        Token(t).transfer(msg.sender, a);
        IMorphoCb(msg.sender).onMorphoFlashLoan(a, d);
        Token(t).transferFrom(msg.sender, address(this), a);
    }
}

contract Multicall {
    struct C { address to; bytes data; }
    struct R { bool ok; bytes ret; }
    function tryAggregate(bool, C[] calldata c) external returns (R[] memory r) {
        r = new R[](c.length);
        for (uint256 i; i < c.length; ++i) (r[i].ok, r[i].ret) = c[i].to.call(c[i].data);
    }
}
