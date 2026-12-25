// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// テスト用のまね（本番では使わない）。tests/test_fb_auction_teller_multi.py が anvil に置く。

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function mint(address to, uint256 a) external { balanceOf[to] += a; }

    function approve(address s, uint256 a) external returns (bool) { allowance[msg.sender][s] = a; return true; }

    function transfer(address to, uint256 a) external returns (bool) {
        require(balanceOf[msg.sender] >= a, "ERC20: transfer amount exceeds balance");
        balanceOf[msg.sender] -= a; balanceOf[to] += a; return true;
    }

    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        require(balanceOf[f] >= a, "ERC20: transfer amount exceeds balance");
        allowance[f][msg.sender] -= a; balanceOf[f] -= a; balanceOf[to] += a; return true;
    }
}

interface IT { function balanceOf(address) external view returns (uint256); function transfer(address, uint256) external returns (bool); function transferFrom(address, address, uint256) external returns (bool); }
interface ICb { function uniswapV2Call(address, uint256, uint256, bytes calldata) external; function uniswapV3SwapCallback(int256, int256, bytes calldata) external; }

contract Factory {
    mapping(address => mapping(address => address)) public getPair;
    mapping(address => mapping(address => mapping(uint24 => address))) public getPool;
    function set(address a, address b, uint24 fee, address p) external {
        if (fee == 0) { getPair[a][b] = p; getPair[b][a] = p; } else { getPool[a][b][fee] = p; getPool[b][a][fee] = p; }
    }
}

contract Pair {
    address public token0; address public token1; uint112 r0; uint112 r1;
    function init(address a, address b) external { (token0, token1) = a < b ? (a, b) : (b, a); }
    function sync() public { r0 = uint112(IT(token0).balanceOf(address(this))); r1 = uint112(IT(token1).balanceOf(address(this))); }
    function getReserves() external view returns (uint112, uint112, uint32) { return (r0, r1, 0); }
    function swap(uint256 o0, uint256 o1, address to, bytes calldata d) external {
        if (o0 > 0) IT(token0).transfer(to, o0);
        if (o1 > 0) IT(token1).transfer(to, o1);
        if (d.length > 0) ICb(to).uniswapV2Call(msg.sender, o0, o1, d);
        uint256 b0 = IT(token0).balanceOf(address(this)); uint256 b1 = IT(token1).balanceOf(address(this));
        uint256 i0 = b0 > r0 - o0 ? b0 - (r0 - o0) : 0; uint256 i1 = b1 > r1 - o1 ? b1 - (r1 - o1) : 0;
        require((b0 * 1000 - i0 * 3) * (b1 * 1000 - i1 * 3) >= uint256(r0) * r1 * 1000 ** 2, "K");
        sync();
    }
}

// 決まった値段の Uniswap v3 型：token0 1 単位 ＝ num/den 単位の token1（手数料 0）
contract Pool3 {
    address public token0; address public token1; uint256 num; uint256 den; uint160 sq;
    function init(address a, address b, uint256 n, uint256 d, uint160 s) external { (token0, token1) = a < b ? (a, b) : (b, a); num = n; den = d; sq = s; }
    function slot0() external view returns (uint160, int24, uint16, uint16, uint16, uint8, bool) { return (sq, 0, 0, 0, 0, 0, true); }
    function swap(address to, bool z, int256 amt, uint160, bytes calldata d) external returns (int256 a0, int256 a1) {
        uint256 i; uint256 o;
        if (amt > 0) { i = uint256(amt); o = z ? i * num / den : i * den / num; } else { o = uint256(-amt); i = (z ? o * den / num : o * num / den) + 1; }
        address ti = z ? token0 : token1; IT(z ? token1 : token0).transfer(to, o);
        uint256 b = IT(ti).balanceOf(address(this));
        (a0, a1) = z ? (int256(i), -int256(o)) : (-int256(o), int256(i));
        ICb(msg.sender).uniswapV3SwapCallback(a0, a1, d);
        require(IT(ti).balanceOf(address(this)) >= b + i, "IIA");
    }
}

struct Col { uint8 t; uint256 amount; uint256 id; address a; }

contract Teller {
    struct L { address borrower; address lender; address pt; uint256 p; uint32 due; uint8 state; address ct; uint256 ca; }
    L[] public loans;
    function add(address lender, address pt, uint256 p, uint32 due, uint8 state, address ct, uint256 ca) external { loans.push(L(address(7), lender, pt, p, due, state, ct, ca)); }
    function setState(uint256 i, uint8 s) external { loans[i].state = s; }
    function setDue(uint256 i, uint32 d) external { loans[i].due = d; }
    function bidId() external view returns (uint256) { return loans.length; }
    function getLoanSummary(uint256 i) external view returns (address, address, uint256, address, uint256, uint32, uint32, uint8) {
        L storage l = loans[i]; return (l.borrower, address(9), 1, l.pt, l.p, 0, 0, l.state);
    }
    function getLoanLender(uint256 i) external view returns (address) { return loans[i].lender; }
    function getLoanDefaultTimestamp(uint256 i) external view returns (uint256) { return loans[i].due; }
    function getCollateralInfo(uint256 i) external view returns (Col[] memory c) { c = new Col[](1); c[0] = Col(0, loans[i].ca, 0, loans[i].ct); }
    function close(uint256 i, address to) external { require(loans[i].state == 3, "not active"); loans[i].state = 6; IT(loans[i].ct).transfer(to, loans[i].ca); }
}

contract LoanPool {
    Teller public t; bool public strict; bool public paused;
    mapping(address => bool) public registered;
    function init(address t_, bool strict_) external { t = Teller(t_); strict = strict_; }
    function setPaused(bool p) external { paused = p; }
    function register(address a) external { registered[a] = true; }
    function getMinimumAmountDifferenceToCloseDefaultedLoan(uint256 owed, uint256 ts) public view returns (int256) {
        require(ts > 0 && block.timestamp > ts, "LDB");
        uint256 s = block.timestamp - ts;
        return int256(owed * (s >= 86400 ? 0 : 86400 - s) / 10000) - int256(owed);
    }
    function liquidateDefaultedLoanWithIncentive(uint256 i, int256 diff) external {
        require(!strict || msg.sender == tx.origin || registered[msg.sender], "Account not registered");
        require(!paused, "Liquidations paused");
        (, , address pt, uint256 p, uint32 due, , , ) = t.loans(i);
        require(diff >= getMinimumAmountDifferenceToCloseDefaultedLoan(p, due), "TAD");
        uint256 pay = uint256(int256(p) + diff);
        if (pay > 0) IT(pt).transferFrom(msg.sender, address(this), pay);
        t.close(i, msg.sender);
    }
}

contract Multicall {
    struct Call { address target; bytes callData; }
    struct Result { bool success; bytes returnData; }
    function tryAggregate(bool, Call[] calldata c) external returns (Result[] memory r) {
        r = new Result[](c.length);
        for (uint256 i; i < c.length; ++i) { (bool ok, bytes memory d) = c[i].target.call(c[i].callData); r[i] = Result(ok, d); }
    }
}
