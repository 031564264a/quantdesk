// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// tests/test_fb_liq_comp2_ctoken_pls.py 用の偽の市場（本物の数の関係だけを写す）
contract MockERC20 {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function mint(address to, uint256 a) external { balanceOf[to] += a; }
    function approve(address s, uint256 a) external returns (bool) { allowance[msg.sender][s] = a; return true; }
    function transfer(address to, uint256 a) public returns (bool) { _move(msg.sender, to, a); return true; }

    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        require(allowance[f][msg.sender] >= a, "allowance");
        _move(f, to, a);
        return true;
    }

    function _move(address f, address to, uint256 a) internal {
        require(balanceOf[f] >= a, "balance");
        balanceOf[f] -= a;
        balanceOf[to] += a;
    }
}

contract MockWNative is MockERC20 {
    function deposit() external payable { balanceOf[msg.sender] += msg.value; }
}

/// 担保の市場：1 枚 ＝ rate / 1e18 の native。払い出しは本物と同じ transfer（2,300 ガス）
contract MockCNative is MockERC20 {
    uint256 public rate = 2e26;
    constructor() payable {}
    function redeem(uint256 t) external returns (uint256) {
        _move(msg.sender, address(0), t);
        payable(msg.sender).transfer(t * rate / 1e18);
        return 0;
    }
}

/// 借金の市場：現金は 0 から始まる。liquidateBorrow で入った分だけ引き出せる。清算のたびに率が少し下がる（本物の端数の下がりを大きくしたもの）
contract MockCDebt is MockERC20 {
    address public underlying;
    MockCNative public coll;
    uint256 public rate = 956650337259441420423315911;
    uint256 public perDebt;               // 返した 1e24 につき渡す担保の枚数
    uint256 public code1;
    uint256 public code2;
    uint256 public loops;

    constructor(address u, MockCNative c, uint256 p) { underlying = u; coll = c; perDebt = p; }
    function setCodes(uint256 a, uint256 b) external { (code1, code2) = (a, b); }
    function exchangeRateCurrent() external view returns (uint256) { return rate; }

    function liquidateBorrow(address, uint256 a, address c) external returns (uint256) {
        require(c == address(coll), "coll");
        if (code1 != 0) return code1;
        MockERC20(underlying).transferFrom(msg.sender, address(this), a);
        coll.mint(msg.sender, a * perDebt / 1e24);
        rate -= 1000;
        loops++;
        return 0;
    }

    function redeemUnderlying(uint256 a) external returns (uint256) {
        if (code2 != 0) return code2;
        _move(msg.sender, address(0), a * 1e18 / rate);
        MockERC20(underlying).transfer(msg.sender, a);        // 現金が足りなければ取り消し
        return 0;
    }
}

interface IBorrower { function receiveFlashLoan(address[] calldata, uint256[] calldata, uint256[] calldata, bytes calldata) external; }

contract MockVault {
    function flashLoan(address r, address[] calldata t, uint256[] calldata a, bytes calldata d) external {
        uint256 b = MockERC20(t[0]).balanceOf(address(this));
        MockERC20(t[0]).transfer(r, a[0]);
        IBorrower(r).receiveFlashLoan(t, a, new uint256[](1), d);
        require(MockERC20(t[0]).balanceOf(address(this)) >= b, "vault");
    }
}

interface ICallee { function uniswapV2Call(address, uint256, uint256, bytes calldata) external; }

contract MockPair {
    MockERC20 public token0;
    MockERC20 public token1;
    uint112 r0;
    uint112 r1;
    constructor(MockERC20 a, MockERC20 b) { (token0, token1) = (a, b); }
    function sync() public { (r0, r1) = (uint112(token0.balanceOf(address(this))), uint112(token1.balanceOf(address(this)))); }
    function getReserves() external view returns (uint112, uint112, uint32) { return (r0, r1, 0); }

    function swap(uint256 a0, uint256, address to, bytes calldata d) external {
        token0.transfer(to, a0);
        ICallee(to).uniswapV2Call(msg.sender, a0, 0, d);
        uint256 b0 = token0.balanceOf(address(this));
        uint256 b1 = token1.balanceOf(address(this));
        uint256 in1 = b1 - r1;
        require(in1 > 0 && b0 * (b1 * 10000 - in1 * 29) >= uint256(r0) * r1 * 10000, "K");
        sync();
    }
}
