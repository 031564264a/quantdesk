// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// テスト用のまね（本番では使わない）。tests/test_fb_govexec_comet_multi.py が anvil の、設定に書いてある実際の番地に置く。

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

// Compound v3 のまね。数式は本物と同じ形：割引 ＝ storeFrontPriceFactor ×（1 − liquidationFactor）、引き取りで借金は消え、担保は在庫になる
contract Comet {
    address public baseToken;
    address public governor;
    address public coll;
    address public constant baseTokenPriceFeed = address(0xFEED1);
    address public feed;
    uint256 public baseScale;
    uint256 public numAssets;
    uint256 public targetReserves;
    uint256 public lcf;
    uint256 public lf;
    int256 public reserves;
    mapping(address => uint256) public getPrice;
    mapping(address => uint256) public held;
    mapping(address => uint256) public borrowBalanceOf;
    uint256 public stock;
    event Withdraw(address indexed src, address indexed to, uint256 amount);

    function init(address b, address c, address tl) external {
        baseToken = b; coll = c; governor = tl; baseScale = 1e6; numAssets = 1; targetReserves = 1e12; reserves = 0;
        lcf = 0.85e18; lf = 0.8e18; feed = address(0xFEED2); getPrice[baseTokenPriceFeed] = 1e8; getPrice[feed] = 2000e8;
    }
    function setLcf(uint256 x) external { lcf = x; }
    function setReserves(int256 x) external { reserves = x; }
    function open(address u, uint256 c, uint256 d) external { held[u] = c; borrowBalanceOf[u] = d; emit Withdraw(u, u, d); }
    function getAssetInfo(uint8) external view returns (uint8, address, address, uint64, uint64, uint64, uint64, uint128) {
        return (0, coll, feed, 1e18, uint64(lcf), uint64(lcf), uint64(lf), 0);
    }
    function isLiquidatable(address u) public view returns (bool) {
        return borrowBalanceOf[u] > 0 && held[u] * getPrice[feed] / 1e20 * lcf / 1e18 < borrowBalanceOf[u];
    }
    function absorb(address, address[] calldata us) external {
        for (uint256 i; i < us.length; ++i) {
            require(isLiquidatable(us[i]), "NotLiquidatable");
            stock += held[us[i]]; reserves -= int256(borrowBalanceOf[us[i]]); held[us[i]] = 0; borrowBalanceOf[us[i]] = 0;
        }
    }
    function getReserves() external view returns (int256) { return reserves; }
    function getCollateralReserves(address) external view returns (uint256) { return stock; }
    function quoteCollateral(address, uint256 a) public view returns (uint256) {
        uint256 disc = 0.6e18 * (1e18 - lf) / 1e18;
        return a * 1e20 / (getPrice[feed] * (1e18 - disc) / 1e18);
    }
    function buyCollateral(address, uint256 min, uint256 a, address to) external {
        require(reserves < int256(targetReserves), "NotForSale");
        Token(baseToken).transferFrom(msg.sender, address(this), a);
        uint256 q = quoteCollateral(coll, a);
        require(q >= min && q <= stock, "InsufficientReserves");
        stock -= q; reserves += int256(a);
        Token(coll).transfer(to, q);
    }
}

// 予約の時刻が来ると、だれでも 1 回だけ実行できる（state：0＝待ち、1＝期限切れ、2＝実行済み）
contract Receiver {
    uint256 public proposalCount;
    uint256 public opens;
    bool public done;
    Comet public comet;
    uint256 public lcf;

    function init(uint256 n, uint256 o, address c, uint256 f) external { proposalCount = n; opens = o; done = false; comet = Comet(c); lcf = f; }
    function proposals(uint256 id) external view returns (uint256, address, uint256, bool) { return id == proposalCount ? (id, address(0), opens, done) : (id, address(0), uint256(1), true); }
    // Ethereum の Governor の形（state の番号と関数の名前だけが違う）
    bool public gov;
    function setGov(bool g) external { gov = g; }
    function proposalEta(uint256 id) external view returns (uint256) { return id == proposalCount ? opens : 1; }
    function execute(uint256 id) external { require(gov, "gov"); _exec(id); }
    function executeProposal(uint256 id) external { require(!gov, "receiver"); _exec(id); }
    function state(uint256 id) external view returns (uint256) { return id == proposalCount && !done ? (gov ? 5 : 0) : (gov ? 7 : 2); }
    function _exec(uint256 id) internal {
        require(id == proposalCount && !done && block.timestamp >= opens, "not queued or too early");
        done = true;
        comet.setLcf(lcf);
    }
}

// SyncSwap の Classic のまね（金庫と池を 1 つに）。先に送って預けてから替える
contract Sync {
    address public a;
    address public b;
    uint256 public n;
    uint256 public got;
    function init(address a_, address b_, uint256 n_) external { a = a_; b = b_; n = n_; got = 0; }
    function getPool(address x, address y) external view returns (address) { return (x == a && y == b) || (x == b && y == a) ? address(this) : address(0); }
    function vault() external view returns (address) { return address(this); }
    function getReserves() external pure returns (uint256, uint256) { return (1e30, 1e30); }
    function deposit(address t, address) external returns (uint256) { got = Token(t).balanceOf(address(this)) - 1e24; return got; }
    function swap(bytes calldata d, address, address cb, bytes calldata) external {
        (address t, address to, uint8 mode) = abi.decode(d, (address, address, uint8));
        require(t == a && mode == 2 && cb == address(0) && got > 0, "bad");
        Token(b).transfer(to, got * n / 1e18);
        got = 0;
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

// 浅い池：担保を cap 枚まで決まった値段で買い、超えた分には払わない
contract Shallow {
    address public token0;
    address public token1;
    address public coll;
    uint256 public px;
    uint256 public cap;
    function init(address a, address b, address c, uint256 p, uint256 k) external { token0 = a; token1 = b; coll = c; px = p; cap = k; }
    function swap(address to, bool zero, int256 amt, uint160, bytes calldata d) external returns (int256, int256) {
        require((zero ? token0 : token1) == coll, "side");
        uint256 i = uint256(amt);
        uint256 o = (i > cap ? cap : i) * px / 1e18;
        cap -= i > cap ? cap : i;
        Token(zero ? token1 : token0).transfer(to, o);
        zero ? ICb(msg.sender).uniswapV3SwapCallback(amt, -int256(o), d) : ICb(msg.sender).uniswapV3SwapCallback(-int256(o), amt, d);
        return (0, 0);
    }
}
