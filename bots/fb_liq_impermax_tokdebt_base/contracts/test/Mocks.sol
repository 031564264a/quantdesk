// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// tests/test_fb_liq_impermax_tokdebt_base.py が anvil に置く、LP 担保の貸し借り・組のまね（本番では使わない）。
// bots/fb_liq_impermax_base/contracts/test/Mocks.sol の写しに、呼び返しつきの borrow と、組に直接送る swap を足した。
contract Token {
    mapping(address => uint256) public balanceOf;
    uint256 public totalSupply;

    function _mint(address to, uint256 a) internal { balanceOf[to] += a; totalSupply += a; }
    function _burn(address f, uint256 a) internal { balanceOf[f] -= a; totalSupply -= a; }
    function mint(address to, uint256 a) external { _mint(to, a); }
    function transfer(address to, uint256 a) external returns (bool) { balanceOf[msg.sender] -= a; balanceOf[to] += a; return true; }
}

contract MockPair is Token {
    address public token0;
    address public token1;
    uint256 r0;
    uint256 r1;
    constructor(address a, address b) { token0 = a; token1 = b; }
    function getReserves() external view returns (uint256, uint256, uint256) { return (r0, r1, block.timestamp); }
    function sync() public { r0 = Token(token0).balanceOf(address(this)); r1 = Token(token1).balanceOf(address(this)); }
    function burn(address to) external returns (uint256 a, uint256 b) {
        uint256 l = balanceOf[address(this)];
        a = l * r0 / totalSupply;
        b = l * r1 / totalSupply;
        _burn(address(this), l);
        Token(token0).transfer(to, a);
        Token(token1).transfer(to, b);
        sync();
    }
    function getAmountOut(uint256 x, address tokenIn) public view returns (uint256) {
        (uint256 i, uint256 o) = tokenIn == token0 ? (r0, r1) : (r1, r0);
        x -= x * 30 / 10000;
        return x * o / (i + x);
    }
    // 先に送られた分に見合う額までしか出さない（Aerodrome の Pool.swap と同じ使い方）
    function swap(uint256 a0, uint256 a1, address to, bytes calldata) external {
        uint256 in0 = Token(token0).balanceOf(address(this)) - r0;
        uint256 in1 = Token(token1).balanceOf(address(this)) - r1;
        require(a0 + a1 > 0, "INSUFFICIENT_OUTPUT_AMOUNT");
        require(a0 <= getAmountOut(in1, token1) && a1 <= getAmountOut(in0, token0), "K");
        if (a0 > 0) Token(token0).transfer(to, a0);
        if (a1 > 0) Token(token1).transfer(to, a1);
        sync();
    }
}

// 自分に送られた持ち分を燃やして、中身を渡す（VaultToken と担保の redeem と同じ形）
contract MockVault is Token {
    address public underlying;
    uint256 public exchangeRate = 1e18;
    constructor(address u, uint256 xr) { underlying = u; exchangeRate = xr; }
    function redeem(address to) external returns (uint256 a) {
        uint256 l = balanceOf[address(this)];
        a = l * exchangeRate / 1e18;
        _burn(address(this), l);
        Token(underlying).transfer(to, a);
    }
}

contract MockCollateral is MockVault {
    uint256 p0;
    uint256 p1;
    MockBorrowable b0;
    MockBorrowable b1;
    uint256 constant SM = 1414210000000000000;
    uint256 constant PEN = 1080000000000000000;
    uint256 constant INC = 1040000000000000000;
    constructor(address u, uint256 xr) MockVault(u, xr) {}
    function set(uint256 a, uint256 b, address x, address y) external { (p0, p1, b0, b1) = (a, b, MockBorrowable(x), MockBorrowable(y)); }
    function getPrices() external view returns (uint256, uint256) { return (p0, p1); }
    function short(address who) public view returns (bool) {
        uint256 x = b0.borrowBalance(who) * p0 / 1e18;
        uint256 y = b1.borrowBalance(who) * p1 / 1e18;
        if (x < y) (x, y) = (y, x);
        return balanceOf[who] * exchangeRate / 1e18 < (x * SM / 1e18 + y * 1e18 / SM) * PEN / 1e18;
    }
    function seize(address to, address who, uint256 repay) external returns (uint256 s) {
        require(msg.sender == address(b0) || msg.sender == address(b1), "Tarot: UNAUTHORIZED");
        require(short(who), "Tarot: INSUFFICIENT_SHORTFALL");
        s = repay * (msg.sender == address(b0) ? p0 : p1) / 1e18 * INC / exchangeRate;
        balanceOf[who] -= s;
        balanceOf[to] += s;
    }
}

interface ITarotCallee { function tarotBorrow(address sender, address borrower, uint256 amount, bytes calldata data) external; }

contract MockBorrowable {
    address public underlying;
    MockCollateral coll;
    mapping(address => uint256) principal;
    uint256 public borrowRate;
    uint256 public accrualTimestamp;
    uint256 public totalBalance;
    uint256 public constant BORROW_FEE = 1e14;
    uint256 index = 1e18;
    constructor(address u, address c, uint256 rate) { underlying = u; coll = MockCollateral(c); borrowRate = rate; accrualTimestamp = block.timestamp; }
    function setDebt(address who, uint256 a) external { principal[who] = a; }
    function sync() external { totalBalance = Token(underlying).balanceOf(address(this)); }
    function borrowBalance(address who) external view returns (uint256) { return principal[who] * index / 1e18; }
    function accrueInterest() public {
        index += index * borrowRate * (block.timestamp - accrualTimestamp) / 1e18;
        accrualTimestamp = block.timestamp;
    }
    // 貸す → 受け取り手に呼び返す → 手数料つきで戻っていなければ取り消し（本物は足りない分を借金にして担保を調べる）
    function borrow(address borrower, address receiver, uint256 amount, bytes calldata data) external {
        require(amount <= totalBalance, "Tarot: INSUFFICIENT_CASH");
        Token(underlying).transfer(receiver, amount);
        if (data.length > 0) ITarotCallee(receiver).tarotBorrow(msg.sender, borrower, amount, data);
        uint256 b = Token(underlying).balanceOf(address(this));
        require(b >= totalBalance + amount * BORROW_FEE / 1e18, "Tarot: INSUFFICIENT_LIQUIDITY");
        totalBalance = b;
    }
    function liquidate(address who, address to) external returns (uint256 s) {
        accrueInterest();
        uint256 paid = Token(underlying).balanceOf(address(this)) - totalBalance;
        uint256 debt = principal[who] * index / 1e18;
        uint256 a = paid < debt ? paid : debt;
        s = coll.seize(to, who, a);
        principal[who] = (debt - a) * 1e18 / index;
        totalBalance += paid;
    }
}

contract MockFactory { function getFee(address, bool) external pure returns (uint256) { return 30; } }

contract MockFeed { function latestAnswer() external pure returns (int256) { return 1566e8; } }

// Multicall3 の aggregate3 と同じ形（単位の multi が読む）
contract MockMulti {
    struct C { address target; bool allowFailure; bytes callData; }
    struct R { bool success; bytes returnData; }
    function aggregate3(C[] calldata cs) external returns (R[] memory rs) {
        rs = new R[](cs.length);
        for (uint256 i = 0; i < cs.length; i++) (rs[i].success, rs[i].returnData) = cs[i].target.call(cs[i].callData);
    }
}
