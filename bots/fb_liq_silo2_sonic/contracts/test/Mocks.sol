// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// tests/test_fb_liq_silo2_shared.py が anvil に置く、にせの Silo v2・貸し手・売り場。本番では使わない。
contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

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
}

interface IFlash {
    function executeOperation(address, uint256, uint256, address, bytes calldata) external returns (bool);
}

contract MockAave {
    function flashLoanSimple(address to, address asset, uint256 amount, bytes calldata p, uint16) external {
        uint256 fee = (amount * 5 + 9999) / 10000;
        Token(asset).transfer(to, amount);
        require(IFlash(to).executeOperation(asset, amount, fee, msg.sender, p));
        Token(asset).transferFrom(to, address(this), amount + fee);
    }
}

interface I3156 {
    function onFlashLoan(address, address, uint256, uint256, bytes calldata) external returns (bytes32);
}

contract Mock3156 {
    function flashLoan(address to, address asset, uint256 amount, bytes calldata p) external returns (bool) {
        Token(asset).transfer(to, amount);
        require(I3156(to).onFlashLoan(msg.sender, asset, amount, 0, p) == keccak256("ERC3156FlashBorrower.onFlashLoan"));
        Token(asset).transferFrom(to, address(this), amount);
        return true;
    }
}

// quote(額, 通貨) = 額 × 値段 ÷ 10^桁
contract MockOracle {
    uint256 public px;
    uint256 public unit;
    error Stale();

    constructor(uint256 p, uint256 u) {
        px = p;
        unit = u;
    }

    function set(uint256 p) external {
        px = p;
    }

    function quote(uint256 a, address) external view returns (uint256) {
        if (px == 0) revert Stale();
        return a * px / unit;
    }
}

// 1 つの契約が、借金の側の silo・担保の側の silo・config・hook・持ち分・金利の役をする（番地は同じ）
contract MockSilo {
    address public asset;
    address public debtAsset;
    address public oc;
    address public od;
    uint256 public cUnit;
    uint256 public dUnit;
    uint256 public tot;
    bool public blocked;
    mapping(address => uint256) public coll;
    mapping(address => uint256) public own;            // 借金と同じ通貨の担保
    address public other;                              // 担保の側の silo
    mapping(address => uint256) public maxRepay;
    uint256 constant LT = 0.8e18;
    uint256 constant FEE = 0.065e18;
    error UserIsSolvent();
    error RewardHook();

    constructor(address c, address d, address oc_, address od_, uint256 cu, uint256 du) {
        (asset, debtAsset, oc, od, cUnit, dUnit) = (c, d, oc_, od_, cu, du);
    }

    function put(address u, uint256 c, uint256 d) external {
        tot = tot + d - maxRepay[u];
        coll[u] = c;
        maxRepay[u] = d;
    }

    function setOther(address o) external {
        other = o;
    }

    function putSame(address u, uint256 c, uint256 d) external {
        tot = tot + d - maxRepay[u];
        own[u] = c;
        maxRepay[u] = d;
    }

    function borrowerCollateralSilo(address u) external view returns (address) {
        return own[u] > 0 ? address(this) : other;
    }

    function block_() external {
        blocked = true;
    }

    function getConfig(address who) external view returns (uint256[17] memory w) {
        w[4] = uint160(who == address(this) ? address(this) : other);
        w[6] = uint160(address(this));
        w[7] = uint160(who == address(this) ? od : oc);
        w[9] = uint160(address(this));
        w[11] = LT;
        w[13] = FEE;
        w[15] = uint160(address(this));
    }

    function convertToAssets(uint256 a, uint8) external pure returns (uint256) {
        return a / 2;                                   // 貸し出してよい担保と、よくない担保の 2 つを足すと 1 倍になる
    }

    function balanceOf(address u) external view returns (uint256) {
        return own[u];
    }

    function getDebtAssets() external view returns (uint256) {
        return tot;
    }

    function getCurrentInterestRate(address, uint256) external pure returns (uint256) {
        return 0.1e18;
    }

    function value(uint256 a, address o, uint256) private view returns (uint256) {
        return o == address(0) ? a : MockOracle(o).quote(a, address(0));
    }

    function maxLiquidation(address u) public view returns (uint256, uint256, bool) {
        if (own[u] > 0) return own[u] * LT / 1e18 >= maxRepay[u] ? (uint256(0), uint256(0), false) : (own[u], maxRepay[u], false);
        uint256 c = value(coll[u], oc, cUnit);
        uint256 d = value(maxRepay[u], od, dUnit);
        if (d == 0 || c * LT / 1e18 >= d) return (0, 0, false);
        return (coll[u], maxRepay[u], false);
    }

    function liquidationCall(address c, address d, address u, uint256 max, bool s) external returns (uint256, uint256) {
        (, uint256 can,) = maxLiquidation(u);
        if (can == 0) revert UserIsSolvent();
        if (blocked) revert RewardHook();
        require(c == (own[u] > 0 ? debtAsset : asset) && d == debtAsset && !s);
        uint256 repay = max < can ? max : can;
        if (own[u] > 0) {
            uint256 o = repay * (1e18 + FEE) / 1e18;
            Token(d).transferFrom(msg.sender, address(this), repay);
            own[u] -= o;
            maxRepay[u] -= repay;
            tot -= repay;
            Token(c).transfer(msg.sender, o);
            return (o, repay);
        }
        uint256 worth = value(repay, od, dUnit) * (1e18 + FEE) / 1e18;
        uint256 out = oc == address(0) ? worth : worth * MockOracle(oc).unit() / MockOracle(oc).px();
        if (out > coll[u]) out = coll[u];
        Token(d).transferFrom(msg.sender, address(this), repay);
        coll[u] -= out;
        maxRepay[u] -= repay;
        tot -= repay;
        Token(c).transfer(msg.sender, out);
        return (out, repay);
    }
}

// 担保の側の silo（持ち分の半分をこちらに見せる）
contract MockCollSilo {
    MockSilo immutable s;

    constructor(MockSilo x) {
        s = x;
    }

    function asset() external view returns (address) {
        return s.asset();
    }

    function balanceOf(address u) external view returns (uint256) {
        return s.coll(u);
    }

    function convertToAssets(uint256 a, uint8) external pure returns (uint256) {
        return a / 2;
    }
}

interface ICb {
    function uniswapV3SwapCallback(int256, int256, bytes calldata) external;
}

// 決まった値段で売り買いする、Uniswap v3 と同じ形の池。rate = token0 の 1e18 あたりの token1
contract MockPool {
    address public token0;
    address public token1;
    uint256 public rate;

    constructor(address a, address b, uint256 r) {
        (token0, token1, rate) = (a, b, r);
    }

    function swap(address to, bool z, int256 amt, uint160, bytes calldata data) external returns (int256, int256) {
        require(amt > 0, "AS");
        uint256 i = uint256(amt);
        uint256 o = z ? i * rate / 1e18 : i * 1e18 / rate;
        address tin = z ? token0 : token1;
        uint256 b = Token(tin).balanceOf(address(this));
        Token(z ? token1 : token0).transfer(to, o);
        ICb(msg.sender).uniswapV3SwapCallback(z ? amt : -int256(o), z ? -int256(o) : amt, data);
        require(Token(tin).balanceOf(address(this)) >= b + i, "IIA");
        return (0, 0);
    }
}

contract Multicall {
    struct C {
        address t;
        bool f;
        bytes d;
    }

    struct R {
        bool ok;
        bytes r;
    }

    function aggregate3(C[] calldata c) external returns (R[] memory r) {
        r = new R[](c.length);
        for (uint256 i; i < c.length; ++i) (r[i].ok, r[i].r) = c[i].t.call(c[i].d);
    }
}
