// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// tests/test_fb_liq_capyfi_eth.py が anvil に置く、Compound v2 型の貸し借り・DEX・貸し手のまね（本番では使わない）。bots/fb_liq_comp2_small_arb のものに Feed・Router と利息のまねを足した。
contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    uint8 public decimals = 18;

    function mint(address to, uint256 a) external { balanceOf[to] += a; }
    function approve(address s, uint256 a) external returns (bool) { allowance[msg.sender][s] = a; return true; }
    function transfer(address to, uint256 a) external returns (bool) { balanceOf[msg.sender] -= a; balanceOf[to] += a; return true; }
    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        allowance[f][msg.sender] -= a;
        balanceOf[f] -= a;
        balanceOf[to] += a;
        return true;
    }
}

contract Wrapped is Token {
    function deposit() external payable { balanceOf[msg.sender] += msg.value; }
    function withdraw(uint256 a) external { balanceOf[msg.sender] -= a; payable(msg.sender).transfer(a); }
    receive() external payable {}
}

contract Comptroller {
    address[] ms;
    address public oracle;
    uint256 public closeFactorMantissa = 0.5e18;
    uint256 public liquidationIncentiveMantissa = 1.1e18;
    mapping(address => uint256) public px;
    mapping(address => uint256) public short;

    constructor() { oracle = address(this); }
    function add(address m, uint256 p) external { ms.push(m); px[m] = p; }
    function setShort(address u, uint256 s) external { short[u] = s; }
    function getAllMarkets() external view returns (address[] memory) { return ms; }
    // 利息のまね：accrueInterest() が呼ばれるまで、保存値では健全に見える人
    mapping(address => uint256) public pending;
    address[] waiting;
    function setPending(address u, uint256 s) external { pending[u] = s; waiting.push(u); }
    function accrue() external { for (uint256 i; i < waiting.length; ++i) short[waiting[i]] = pending[waiting[i]]; }
    function getUnderlyingPrice(address m) external view returns (uint256) { return px[m]; }
    function getAccountLiquidity(address u) external view returns (uint256, uint256, uint256) { return (0, 0, short[u]); }
}

// 古い型：失敗しても取り消さず、番号を返す
contract CToken is Token {
    Comptroller public comptroller;
    address asset;                     // 0 なら native そのもの（underlying() が無い）
    mapping(address => uint256) public debt;

    constructor(address c, address a) payable { comptroller = Comptroller(c); asset = a; }
    function underlying() external view returns (address) { require(asset != address(0)); return asset; }
    function accrueInterest() public returns (uint256) { comptroller.accrue(); return 0; }
    function getCash() public view returns (uint256) { return asset == address(0) ? address(this).balance : Token(asset).balanceOf(address(this)); }
    function setDebt(address u, uint256 a) external { debt[u] = a; }
    function getAccountSnapshot(address u) external view returns (uint256, uint256, uint256, uint256) { return (0, balanceOf[u], debt[u], 2e18); }
    function seize(address b, address to, uint256 a) external { balanceOf[b] -= a; balanceOf[to] += a; }

    function _liq(address b, uint256 a, address coll) internal returns (uint256) {
        accrueInterest();
        if (comptroller.short(b) == 0 || a > debt[b] / 2) return 3;
        uint256 s = a * comptroller.px(address(this)) / comptroller.px(coll) * 11 / 10 / 2;
        debt[b] -= a;
        CToken(payable(coll)).seize(b, msg.sender, s);
        return 0;
    }
    function liquidateBorrow(address b, uint256 a, address coll) external returns (uint256) {
        uint256 e = _liq(b, a, coll);
        if (e == 0) Token(asset).transferFrom(msg.sender, address(this), a);
        return e;
    }
    function liquidateBorrow(address b, address coll) external payable { require(_liq(b, msg.value, coll) == 0); }
    function redeem(uint256 n) external returns (uint256) {
        balanceOf[msg.sender] -= n;
        if (asset == address(0)) payable(msg.sender).transfer(n * 2);
        else Token(asset).transfer(msg.sender, n * 2);
        return 0;
    }
    receive() external payable {}
}

contract V2 {
    address public token0;
    address public token1;
    string cb;                         // 呼び返しの名前（uniswapV2Call・glideCall・mojitoCall …）
    uint256 locked;
    uint112 r0;
    uint112 r1;

    constructor(address a, address b, string memory c) { (token0, token1) = a < b ? (a, b) : (b, a); cb = c; }
    function sync() external { r0 = uint112(Token(token0).balanceOf(address(this))); r1 = uint112(Token(token1).balanceOf(address(this))); }
    function getReserves() external view returns (uint112, uint112, uint32) { return (r0, r1, 0); }
    function swap(uint256 o0, uint256 o1, address to, bytes calldata data) external {
        require(locked == 0, "LOCKED");
        locked = 1;
        if (o0 > 0) Token(token0).transfer(to, o0);
        if (o1 > 0) Token(token1).transfer(to, o1);
        if (data.length > 0) {
            (bool ok,) = to.call(abi.encodeWithSignature(string.concat(cb, "(address,uint256,uint256,bytes)"), msg.sender, o0, o1, data));
            require(ok, "CB");
        }
        uint256 b0 = Token(token0).balanceOf(address(this));
        uint256 b1 = Token(token1).balanceOf(address(this));
        uint256 i0 = b0 + o0 > r0 ? b0 + o0 - r0 : 0;
        uint256 i1 = b1 + o1 > r1 ? b1 + o1 - r1 : 0;
        require((b0 * 1000 - i0 * 3) * (b1 * 1000 - i1 * 3) >= uint256(r0) * r1 * 1e6, "K");
        (r0, r1, locked) = (uint112(b0), uint112(b1), 0);
    }
}

interface ICb {
    function uniswapV3SwapCallback(int256, int256, bytes calldata) external;
    function uniswapV3FlashCallback(uint256, uint256, bytes calldata) external;
    function onMorphoFlashLoan(uint256, bytes calldata) external;
    function executeOperation(address, uint256, uint256, address, bytes calldata) external returns (bool);
}

// 値段が動かない v3 型の池（token0 1 個 ＝ token1 num/den 個、手数料 0.05%）
contract V3 {
    address public token0;
    address public token1;
    uint256 num;
    uint256 den;
    uint256 locked;

    constructor(address a, address b, uint256 n, uint256 d) { (token0, token1, num, den) = a < b ? (a, b, n, d) : (b, a, d, n); }
    modifier lock() { require(locked == 0, "LOK"); locked = 1; _; locked = 0; }
    function swap(address to, bool zero, int256 amt, uint160, bytes calldata data) external lock returns (int256, int256) {
        require(amt > 0);
        uint256 a = uint256(amt);
        uint256 out = (zero ? a * num / den : a * den / num) * 9995 / 10000;
        (address tin, address tout) = zero ? (token0, token1) : (token1, token0);
        Token(tout).transfer(to, out);
        uint256 b = Token(tin).balanceOf(address(this));
        ICb(msg.sender).uniswapV3SwapCallback(zero ? amt : -int256(out), zero ? -int256(out) : amt, data);
        require(Token(tin).balanceOf(address(this)) >= b + a, "IIA");
        return (0, 0);
    }
    function flash(address to, uint256 a0, uint256 a1, bytes calldata data) external lock {
        uint256 b0 = Token(token0).balanceOf(address(this));
        uint256 b1 = Token(token1).balanceOf(address(this));
        Token(token0).transfer(to, a0);
        Token(token1).transfer(to, a1);
        ICb(msg.sender).uniswapV3FlashCallback(a0 / 2000, a1 / 2000, data);
        require(Token(token0).balanceOf(address(this)) >= b0 + a0 / 2000 && Token(token1).balanceOf(address(this)) >= b1 + a1 / 2000, "F");
    }
}

contract Factory {
    mapping(bytes32 => address) p;
    function set(address a, address b, uint24 k, address x) external { (a, b) = a < b ? (a, b) : (b, a); p[keccak256(abi.encode(a, b, k))] = x; }
    function getPool(address a, address b, uint24 k) external view returns (address) { return p[keccak256(abi.encode(a, b, k))]; }
    function getPair(address a, address b) external view returns (address) { return p[keccak256(abi.encode(a, b, uint24(0)))]; }
}

contract Lender {
    function flashLoan(address t, uint256 a, bytes calldata data) external {
        Token(t).transfer(msg.sender, a);
        ICb(msg.sender).onMorphoFlashLoan(a, data);
        Token(t).transferFrom(msg.sender, address(this), a);
    }
    function flashLoanSimple(address to, address t, uint256 a, bytes calldata data, uint16) external {
        Token(t).transfer(to, a);
        require(ICb(to).executeOperation(t, a, a / 2000, msg.sender, data));
        Token(t).transferFrom(to, address(this), a + a / 2000);
    }
}

contract Multi {
    struct Call { address target; bytes callData; }
    struct Result { bool success; bytes returnData; }
    function tryAggregate(bool, Call[] calldata c) external returns (Result[] memory out) {
        out = new Result[](c.length);
        for (uint256 i; i < c.length; ++i) (out[i].success, out[i].returnData) = c[i].target.call(c[i].callData);
    }
}

contract Feed { function latestAnswer() external pure returns (int256) { return 2000e8; } }

// Universal Router の V4_SWAP（0x10）と SWEEP（0x04）だけのまね。値段は固定（買う通貨 1 個 ＝ 払う通貨 1.01 個）
contract Router {
    struct Key { address c0; address c1; uint24 fee; int24 tick; address hooks; }
    struct Out { Key key; bool zero; uint128 amountOut; uint128 maxIn; bytes hookData; }
    function execute(bytes calldata cmds, bytes[] calldata inputs) external payable {
        require(cmds.length == 2 && cmds[0] == bytes1(0x10) && cmds[1] == bytes1(0x04) && inputs.length == 2, "CMD");
        (bytes memory acts, bytes[] memory ps) = abi.decode(inputs[0], (bytes, bytes[]));
        require(keccak256(acts) == keccak256(hex"080b0e") && ps.length == 3, "ACT");
        _swap(abi.decode(ps[0], (Out)), ps[1], ps[2]);
        _sweep(inputs[1]);
    }
    function _swap(Out memory o, bytes memory settle, bytes memory take) internal {
        require(o.key.c0 < o.key.c1 && o.key.fee == 500 && o.key.tick == 5 && o.key.hooks == address(0), "KEY");
        (address pay, address buy) = o.zero ? (o.key.c0, o.key.c1) : (o.key.c1, o.key.c0);
        uint256 cost = uint256(o.amountOut) * 101 / 100;
        require(cost <= o.maxIn, "V4TooMuchRequested");
        (address sc, uint256 sa, bool user) = abi.decode(settle, (address, uint256, bool));
        require(sc == pay && sa == 0 && !user, "SETTLE");
        Token(pay).transfer(address(1), cost);
        (address tc, address to, uint256 ta) = abi.decode(take, (address, address, uint256));
        require(tc == buy && ta == 0, "TAKE");
        Token(buy).transfer(to, o.amountOut);
    }
    function _sweep(bytes memory b) internal {
        (address c, address to, uint256 min) = abi.decode(b, (address, address, uint256));
        uint256 left = Token(c).balanceOf(address(this));
        require(left >= min, "SWEEP");
        Token(c).transfer(to, left);
    }
}
