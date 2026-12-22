// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// live/Contract.sol のテスト。偽の PoolManager・プール・トークンを、契約に書いてある本物の番地に置いて動かす（ネットワークなし）。
import "../../live/Contract.sol";

interface Vm {
    function etch(address, bytes calldata) external;
    function expectRevert(bytes calldata) external;
    function expectRevert() external;
    function prank(address) external;
}

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function mint(address to, uint256 x) external { balanceOf[to] += x; }
    function burn(address a, uint256 x) external { balanceOf[a] -= x; }
    function approve(address s, uint256 x) external returns (bool) { allowance[msg.sender][s] = x; return true; }
    function transfer(address to, uint256 x) external returns (bool) { balanceOf[msg.sender] -= x; balanceOf[to] += x; return true; }
    function transferFrom(address a, address to, uint256 x) external returns (bool) {
        allowance[a][msg.sender] -= x; balanceOf[a] -= x; balanceOf[to] += x; return true;
    }
}

interface IUnlock { function unlockCallback(bytes calldata) external returns (bytes memory); }
interface IV3 { function uniswapV3SwapCallback(int256, int256, bytes calldata) external; }

// 値段は (渡す通貨, 受け取る通貨) ごとの分数。貸し借りは本物と同じく keccak(相手, 通貨) に置く
contract Manager {
    mapping(bytes32 => int256) public d;
    mapping(address => mapping(address => uint256[2])) public px;
    int256 public open_;
    address synced;
    bool unlocked;                          // 本物と同じ：unlock の外では何も動かせない
    uint256 before_;

    function set(address a, address b, uint256 n, uint256 m) external { px[a][b] = [n, m]; }
    function _add(address who, address c, int256 x) private {
        bytes32 k = keccak256(abi.encode(who, c));
        if (d[k] == 0 && x != 0) open_++;
        d[k] += x;
        if (d[k] == 0 && x != 0) open_--;
    }
    function unlock(bytes calldata data) external returns (bytes memory r) {
        unlocked = true;
        r = IUnlock(msg.sender).unlockCallback(data);
        unlocked = false;
        require(open_ == 0, "CurrencyNotSettled");
    }
    function swap(PoolKey memory k, SwapParams memory p, bytes calldata) external returns (int256) {
        (address a, address b) = p.zeroForOne ? (k.currency0, k.currency1) : (k.currency1, k.currency0);
        uint256[2] memory q = px[a][b];
        require(q[1] != 0 && k.currency0 < k.currency1 && k.hooks == address(0) && k.fee == 9000 && k.tickSpacing == 90, "PoolNotInitialized");
        int256 y = int256(uint256(-p.amountSpecified) * q[0] / q[1]);
        _add(msg.sender, a, p.amountSpecified);
        _add(msg.sender, b, y);
        (int256 d0, int256 d1) = p.zeroForOne ? (p.amountSpecified, y) : (y, p.amountSpecified);
        return (d0 << 128) | int256(uint256(uint128(int128(d1))));
    }
    function sync(address c) external { synced = c; before_ = Token(c).balanceOf(address(this)); }
    function settle() external payable returns (uint256 x) {
        x = Token(synced).balanceOf(address(this)) - before_;
        _add(msg.sender, synced, int256(x));
        synced = address(0);
    }
    function take(address c, address to, uint256 x) external { require(unlocked, "ManagerLocked"); _add(msg.sender, c, -int256(x)); Token(c).transfer(to, x); }
    function exttload(bytes32 k) external view returns (bytes32) { return bytes32(uint256(d[k])); }
}

contract Custodian {
    Token u; Token f;
    constructor(Token _u, Token _f) { u = _u; f = _f; }
    function deposit(uint256 x, address to) external returns (uint256) { u.transferFrom(msg.sender, address(this), x); f.mint(to, x * 1e12); return x * 1e12; }
    function redeem(uint256 x, address to, address who) external returns (uint256) {
        require(who == msg.sender); f.transferFrom(who, address(this), x); u.transfer(to, x / 1e12); return x / 1e12;
    }
}

contract V2 {
    Token a; Token b; bool frax;      // a < b
    uint256 ra; uint256 rb; uint256 public ran;
    constructor(Token _a, Token _b, bool _f) { a = _a; b = _b; frax = _f; }
    function init(uint256 x, uint256 y) external { ra = x; rb = y; a.mint(address(this), x); b.mint(address(this), y); }
    function getReserves() public view returns (uint112, uint112, uint32) { return (uint112(ra), uint112(rb), 0); }
    function executeVirtualOrders(uint256) external { require(frax); ran++; }
    function getAmountOut(uint256 x, address t) external view returns (uint256) {
        require(frax);
        (uint256 i, uint256 o) = t == address(a) ? (ra, rb) : (rb, ra);
        return x * 997 * o / (i * 1000 + x * 997);
    }
    function swap(uint256 o0, uint256 o1, address to, bytes calldata) external {
        if (o0 > 0) a.transfer(to, o0);
        if (o1 > 0) b.transfer(to, o1);
        uint256 na = a.balanceOf(address(this)); uint256 nb = b.balanceOf(address(this));
        uint256 ia = na > ra - o0 ? na - (ra - o0) : 0; uint256 ib = nb > rb - o1 ? nb - (rb - o1) : 0;
        require((na * 1000 - ia * 3) * (nb * 1000 - ib * 3) >= ra * rb * 1e6, "K");
        ra = na; rb = nb;
    }
}

contract V3 {
    // storage を番地へ移すので、中身は init で入れる
    Token u; Token w; uint256 n; uint256 m;      // USDC = WETH * n / m
    function init(Token _u, Token _w, uint256 _n, uint256 _m) external { u = _u; w = _w; n = _n; m = _m; }
    function swap(address to, bool up, int256 x, uint160, bytes calldata data) external returns (int256 d0, int256 d1) {
        if (up) { d0 = x; d1 = -int256(uint256(x) * m / n); w.transfer(to, uint256(-d1)); }
        else { d1 = x; d0 = -int256(uint256(x) * n / m); u.transfer(to, uint256(-d0)); }
        Token t = up ? u : w;
        uint256 b = t.balanceOf(address(this));
        IV3(msg.sender).uniswapV3SwapCallback(d0, d1, data);
        require(t.balanceOf(address(this)) == b + uint256(x), "IIA");
    }
    function poke(address k) external { IV3(k).uniswapV3SwapCallback(1, 0, abi.encode(address(u))); }
}

contract Curve {
    Token[2] c; uint256 n; uint256 m;
    constructor(Token a, Token b, uint256 _n, uint256 _m) { c[0] = a; c[1] = b; n = _n; m = _m; }
    function exchange(int128 i, int128 j, uint256 x, uint256) external returns (uint256 y) {
        y = i == 0 ? x * n / m : x * m / n;
        c[uint128(i)].transferFrom(msg.sender, address(this), x);
        c[uint128(j)].transfer(msg.sender, y);
    }
}

contract FrxPegV4Test {
    Vm constant vm = Vm(address(uint160(uint256(keccak256("hevm cheat code")))));
    Manager constant M = Manager(0x000000000004444c5dc75cB358380D2e3dE08A90);
    Token constant USDC = Token(0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48);
    V3 constant V = V3(0xE0554a476A092703abdB3Ef35c80e0D76d32939F);
    // 本物と同じ番地の順（token0 < token1）になるように、番地を決めて置く
    Token constant WF = Token(address(0x04aC));
    Token constant FX = Token(address(0x3432));
    Token constant LF = Token(address(0x853D));
    Token constant FR = Token(address(0xCacd));
    Token constant WE = Token(0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2);
    address constant V4P = address(uint160(9000 << 32 | 90 << 8 | 1));
    Custodian cu; V2 a; V2 b; Curve cv; FrxPegV4 k;

    function setUp() public {
        Token t = new Token();
        address[6] memory at = [address(USDC), address(WF), address(FX), address(LF), address(FR), address(WE)];
        for (uint256 i; i < 6; ++i) vm.etch(at[i], address(t).code);
        vm.etch(address(M), address(new Manager()).code);
        vm.etch(address(V), address(new V3()).code);
        cu = new Custodian(USDC, FR);
        a = new V2(WF, FR, true);
        b = new V2(FX, WE, false);
        cv = new Curve(LF, USDC, 1e6, 1e18);
        USDC.mint(address(cu), 1e12); USDC.mint(address(M), 1e12); USDC.mint(address(V), 1e12); USDC.mint(address(cv), 1e12);
        FX.mint(address(M), 1e24); WF.mint(address(M), 1e24); WE.mint(address(V), 1e24); LF.mint(address(cv), 1e24);
        V.init(USDC, WE, 2000e6, 1e18);
        a.init(400_000e18, 100_000e18);      // WFRAX 0.25 ドル
        b.init(4_000_000e18, 505e18);        // FXS 0.2525 ドル
        M.set(address(WF), address(FX), 1, 1); M.set(address(FX), address(WF), 1, 1);
        M.set(address(FX), address(0), 1, 7900); M.set(address(0), address(FX), 7900, 1);      // FXS 0.2532 ドル
        M.set(address(0), address(USDC), 2000e6, 1e18); M.set(address(USDC), address(0), 1e18, 2000e6);
        k = new FrxPegV4(address(this));
    }

    function leg(uint8 kind, uint8 out, address pool, address tin, address tout, uint256 share) private pure returns (FrxPegV4.Leg memory) {
        return FrxPegV4.Leg(kind, out, pool, tin, tout, share);
    }

    function mintLegs(uint256 x, uint256 first) private view returns (FrxPegV4.Leg[] memory l) {
        l = new FrxPegV4.Leg[](7);
        l[0] = leg(0, 2, address(cu), address(USDC), address(FR), x);
        l[1] = leg(2, 0, address(a), address(FR), address(WF), 0);
        l[2] = leg(9, 0, V4P, address(WF), address(FX), 1e18);
        l[3] = leg(9, 0, V4P, address(FX), address(0), first);
        l[4] = leg(9, 0, V4P, address(0), address(USDC), 1e18);
        l[5] = leg(3, 0, address(b), address(FX), address(WE), 1e18);
        l[6] = leg(4, 0, address(V), address(WE), address(USDC), 1e18);
    }

    function clean() private view {
        address[6] memory at = [address(USDC), address(WF), address(FX), address(LF), address(FR), address(WE)];
        for (uint256 i; i < 6; ++i) require(Token(at[i]).balanceOf(address(k)) == 0, "left");
        require(M.open_() == 0, "open");
    }

    function expected(uint256 x, uint256 first) private pure returns (uint256) {
        uint256 y = x * 1e12;
        y = y * 997 * 400_000e18 / (100_000e18 * 1000 + y * 997);
        uint256 p = y * first / 1e18;
        uint256 q = (y - p) * 997 * 505e18 / (4_000_000e18 * 1000 + (y - p) * 997);
        return p / 7900 * 2000e6 / 1e18 + q * 2000e6 / 1e18 - x;
    }

    function testMintSplit() public {
        uint256 want = expected(100e6, 0.5e18);
        require(want > 0.3e6, "setup");
        k.take(mintLegs(100e6, 0.5e18), want);
        require(USDC.balanceOf(address(this)) == want, "profit");
        require(a.ran() == 1, "twamm");
        clean();
        k.take(mintLegs(100e6, 0.5e18), 1);      // 承認が残っていても、2 回目も同じように通る
        clean();
    }

    function testNotEnough() public {
        uint256 want = expected(100e6, 0.5e18);
        vm.expectRevert(abi.encodeWithSelector(FrxPegV4.NotEnough.selector, want, want + 1));
        k.take(mintLegs(100e6, 0.5e18), want + 1);
        V.init(USDC, WE, 1900e6, 1e18);          // 売り先が安い → 赤字
        M.set(address(0), address(USDC), 1900e6, 1e18);
        vm.expectRevert(abi.encodeWithSelector(FrxPegV4.NotEnough.selector, 0, 0));
        k.take(mintLegs(100e6, 0.5e18), 0);
        require(USDC.balanceOf(address(this)) == 0 && USDC.balanceOf(address(M)) == 1e12, "undone");
        clean();
    }

    function testLeftoverIsUndone() public {
        FrxPegV4.Leg[] memory l = mintLegs(100e6, 0.5e18);
        l[5].share = 0.99e18;                    // FXS が少し余る
        vm.expectRevert(bytes("CurrencyNotSettled"));
        k.take(l, 1);
        l = mintLegs(100e6, 0.5e18);
        l[6].out = 1;                            // 最後の受け取りが契約に残る形
        vm.expectRevert(abi.encodeWithSelector(FrxPegV4.Bad.selector));
        k.take(l, 1);
    }

    function testRedeem() public {
        V.init(USDC, WE, 1950e6, 1e18);          // ETH が安く買える
        b = new V2(FX, WE, false);
        b.init(4_200_000e18, 505e18);
        FrxPegV4.Leg[] memory l = new FrxPegV4.Leg[](5);
        l[0] = leg(4, 0, address(V), address(USDC), address(WE), 100e6);
        l[1] = leg(3, 0, address(b), address(WE), address(FX), 1e18);
        l[2] = leg(9, 0, V4P, address(FX), address(WF), 1e18);
        l[3] = leg(2, 1, address(a), address(WF), address(FR), 1e18);
        l[4] = leg(1, 0, address(cu), address(FR), address(USDC), 0);
        k.take(l, 1);
        require(USDC.balanceOf(address(this)) > 1e6, "profit");
        clean();
    }

    function testCurveBothWays() public {
        // USDC → FRAX → USDC（同じ値段）では残りが 0 なので取り消し。途中までは両方向とも通る
        FrxPegV4.Leg[] memory l = new FrxPegV4.Leg[](2);
        l[0] = leg(6, 1, address(cv), address(USDC), address(LF), 50e6);
        l[1] = leg(5, 0, address(cv), address(LF), address(USDC), 0);
        vm.expectRevert(abi.encodeWithSelector(FrxPegV4.NotEnough.selector, 0, 1));
        k.take(l, 1);
        l[0].out = 0;
        l[1].share = 1e18;
        vm.expectRevert(abi.encodeWithSelector(FrxPegV4.NotEnough.selector, 0, 1));
        k.take(l, 1);
        clean();
    }

    function testOnlyOwnerAndCallbacks() public {
        FrxPegV4.Leg[] memory l = mintLegs(100e6, 0.5e18);
        bytes memory bad = abi.encodeWithSelector(FrxPegV4.Bad.selector);
        vm.prank(address(7)); vm.expectRevert(bad); k.take(l, 1);
        vm.prank(address(7)); vm.expectRevert(bad); k.rescue(address(USDC));
        vm.prank(address(7)); vm.expectRevert(bad); k.unlockCallback(abi.encode(l, 1));
        vm.prank(address(7)); vm.expectRevert(bad); k.uniswapV3SwapCallback(1, 0, abi.encode(address(USDC)));
        vm.expectRevert(bytes("ManagerLocked")); V.poke(address(k));   // 本物のプールの番地からでも、自分の交換の外では取れるものが無い
        USDC.mint(address(k), 5); k.rescue(address(USDC));
        require(USDC.balanceOf(address(this)) == 5, "rescue");
    }
}
