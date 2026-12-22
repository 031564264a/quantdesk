// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// テスト専用のまね。本番では使わない。

contract Token {
    uint256[3] private pad;                       // balanceOf を 3 番目の枠に置く（Base の WETH9 と同じ）
    mapping(address => uint256) public balanceOf;
    function mint(address to, uint256 a) external { balanceOf[to] += a; }
    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }
}

contract Weth is Token {
    receive() external payable {}
    function deposit() external payable { balanceOf[msg.sender] += msg.value; }
    function withdraw(uint256 a) external {
        balanceOf[msg.sender] -= a;
        (bool ok,) = msg.sender.call{value: a}("");
        require(ok);
    }
}

interface IERC20 { function balanceOf(address) external view returns (uint256); function transfer(address, uint256) external returns (bool); }
interface IBidder { function bidCallback(address, uint256, bytes calldata) external; }
interface IV3 { function uniswapV3SwapCallback(int256, int256, bytes calldata) external; }
interface IUnlock { function unlockCallback(bytes calldata) external returns (bytes memory); }

contract MockFolio {
    address public a; address public b;           // a を売り、b を受け取る
    uint256 public left; uint256 public pay;      // 残りの量と、その全部の代金
    uint256 public start; uint256 public end;
    event AuctionBid(uint256 indexed id, address indexed sell, address indexed buy, uint256 sold, uint256 bought);
    constructor(address _a, address _b) { a = _a; b = _b; }
    function set(uint256 l, uint256 p, uint256 s, uint256 e) external { left = l; pay = p; start = s; end = e; }
    function nextAuctionId() external pure returns (uint256) { return 8; }
    function auctions(uint256) external view returns (uint256, uint256, uint256) { return (1, start, end); }
    function totalAssets() external view returns (address[] memory t, uint256[] memory n) {
        t = new address[](2); n = new uint256[](2);
        t[0] = a; t[1] = b;
    }
    function getBid(uint256, address s, address y, uint256 max) public view returns (uint256 q, uint256 p, uint256) {
        if (s != a || y != b) return (0, 0, 0);
        q = max < left ? max : left;
        p = left == 0 ? 0 : (pay * q + left - 1) / left;
        return (q, p, 1);
    }
    function bid(uint256 id, address s, address y, uint256 q, uint256 maxBuy, bool cb, bytes calldata data) external returns (uint256 p) {
        require(q <= left && s == a && y == b && cb, "bid");
        (, p,) = getBid(id, s, y, q);
        require(p <= maxBuy, "price");
        pay -= p; left -= q;
        uint256 had = IERC20(b).balanceOf(address(this));
        IERC20(a).transfer(msg.sender, q);
        IBidder(msg.sender).bidCallback(y, p, data);
        require(IERC20(b).balanceOf(address(this)) >= had + p, "unpaid");
        emit AuctionBid(id, s, y, q, p);
    }
}

// 決まった値段で替える v3 の売り場（num/den ＝ token0 1 つあたりの token1、手数料は bps）。stuck は一部しか替えられない売り場のまね
contract MockV3 {
    address public token0; address public token1; uint256 num; uint256 den; uint256 bps; uint160 sq; uint256 public stuck;
    constructor(address x, address y, uint256 n, uint256 d, uint256 f, uint160 s) { (token0, token1) = x < y ? (x, y) : (y, x); num = n; den = d; bps = f; sq = s; }
    function setStuck(uint256 s) external { stuck = s; }
    function slot0() external view returns (uint160, int24, uint16, uint16, uint16, uint8, bool) { return (sq, 0, 0, 0, 0, 0, true); }
    function swap(address to, bool z, int256 amount, uint160, bytes calldata data) external returns (int256, int256) {
        (uint256 n, uint256 d) = z ? (num, den) : (den, num);
        uint256 i; uint256 o;
        if (amount > 0) { i = uint256(amount); if (stuck > 0 && i > stuck) i = stuck; o = i * n * (10000 - bps) / d / 10000; }
        else { o = uint256(-amount); i = (o * d * 10000 + n * (10000 - bps) - 1) / (n * (10000 - bps)); }
        address tin = z ? token0 : token1;
        IERC20(z ? token1 : token0).transfer(to, o);
        uint256 had = IERC20(tin).balanceOf(address(this));
        IV3(msg.sender).uniswapV3SwapCallback(z ? int256(i) : -int256(o), z ? -int256(o) : int256(i), data);
        require(IERC20(tin).balanceOf(address(this)) >= had + i, "IIA");
        return (0, 0);
    }
    function poke(address c) external { IV3(c).uniswapV3SwapCallback(1, 0, ""); }
}

struct PoolKey { address currency0; address currency1; uint24 fee; int24 tickSpacing; address hooks; }
struct SwapParams { bool zeroForOne; int256 amountSpecified; uint160 sqrtPriceLimitX96; }

// v4 の窓口のまね：unlock の間の貸し借りが 0 に戻らなければ取り消す
contract MockV4 {
    mapping(address => int256) public delta; uint256 num; uint256 den; address synced; uint256 had; bytes32 public only;
    constructor(uint256 n, uint256 d) payable { num = n; den = d; }
    receive() external payable {}
    function setOnly(bytes32 id) external { only = id; }
    function getLiquidity(bytes32 id) external view returns (uint128) { return id == only ? 5 : 0; }
    function unlock(bytes calldata data) external returns (bytes memory r) {
        r = IUnlock(msg.sender).unlockCallback(data);
        require(done == 0, "CurrencyNotSettled");
    }
    int256 done;                                   // 0 でない通貨の数
    function _add(address c, int256 x) private {
        if (delta[c] == 0 && x != 0) done++;
        delta[c] += x;
        if (delta[c] == 0 && x != 0) done--;
    }
    function swap(PoolKey memory k, SwapParams memory p, bytes calldata) external returns (int256) {
        require(keccak256(abi.encode(k)) == only && k.currency0 < k.currency1, "PoolNotInitialized");
        (uint256 n, uint256 d) = p.zeroForOne ? (num, den) : (den, num);
        uint256 i; uint256 o;
        if (p.amountSpecified < 0) { i = uint256(-p.amountSpecified); o = i * n * (1000000 - k.fee) / d / 1000000; }
        else { o = uint256(p.amountSpecified); i = (o * d * 1000000 + n * (1000000 - k.fee) - 1) / (n * (1000000 - k.fee)); }
        int256 a0 = p.zeroForOne ? -int256(i) : int256(o);
        int256 a1 = p.zeroForOne ? int256(o) : -int256(i);
        _add(k.currency0, a0); _add(k.currency1, a1);
        return (a0 << 128) | int256(uint256(uint128(int128(a1))));
    }
    function sync(address c) external { synced = c; had = IERC20(c).balanceOf(address(this)); }
    function settle() external payable returns (uint256 x) {
        if (msg.value > 0) { _add(address(0), int256(msg.value)); return msg.value; }
        x = IERC20(synced).balanceOf(address(this)) - had;
        _add(synced, int256(x));
    }
    function take(address c, address to, uint256 a) external {
        _add(c, -int256(a));
        if (c == address(0)) { (bool ok,) = to.call{value: a}(""); require(ok); } else IERC20(c).transfer(to, a);
    }
    function poke(address c) external { IUnlock(c).unlockCallback(""); }
}

contract MockFactory {
    mapping(bytes32 => address) p;
    function set(address a, address b, uint24 f, address x) external { p[keccak256(abi.encode(a, b, f))] = x; p[keccak256(abi.encode(b, a, f))] = x; }
    function getPool(address a, address b, uint24 f) external view returns (address) { return p[keccak256(abi.encode(a, b, f))]; }
}

contract Multicall {
    struct Call { address target; bytes callData; }
    struct Result { bool success; bytes returnData; }
    function getCurrentBlockTimestamp() external view returns (uint256) { return block.timestamp; }
    function tryAggregate(bool, Call[] calldata c) external returns (Result[] memory r) {
        r = new Result[](c.length);
        for (uint256 i; i < c.length; ++i) (r[i].success, r[i].returnData) = c[i].target.call(c[i].callData);
    }
}
