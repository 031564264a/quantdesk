// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    event Transfer(address indexed from, address indexed to, uint256 value);

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
        emit Transfer(address(0), to, a);
    }

    function burn(uint256 a) external {
        balanceOf[msg.sender] -= a;
        emit Transfer(msg.sender, address(0), a);
    }

    function approve(address s, uint256 a) external returns (bool) {
        allowance[msg.sender][s] = a;
        return true;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        emit Transfer(msg.sender, to, a);
        return true;
    }

    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        allowance[f][msg.sender] -= a;
        balanceOf[f] -= a;
        balanceOf[to] += a;
        emit Transfer(f, to, a);
        return true;
    }
}

/// getLoan は本物と同じ 13 語（担保は 8 語目、期限は 9 語目、貸し手は 10 語目）。
contract MockCooler {
    struct Loan {
        uint256 amount;
        uint256 interest;
        uint256 loanToCollateral;
        uint256 duration;
        bool active;
        address requester;
        uint256 principal;
        uint256 interestDue;
        uint256 collateral;
        uint256 expiry;
        address lender;
        address recipient;
        bool callbackOn;
    }

    Loan[] internal loans;

    function add(uint256 collateral, uint256 expiry, address lender) external {
        loans.push(Loan(1, 2, 3, 4, false, lender, 5, 6, collateral, expiry, lender, lender, true));
    }

    function set(uint256 i, uint256 collateral, uint256 expiry) external {
        loans[i].collateral = collateral;
        loans[i].expiry = expiry;
    }

    function getLoan(uint256 i) external view returns (Loan memory) {
        return loans[i];
    }

    function take(uint256 i) external returns (uint256 c, uint256 e) {
        (c, e) = (loans[i].collateral, loans[i].expiry);
        delete loans[i];
    }
}

contract MockFactory {
    mapping(address => mapping(address => address[])) public coolersFor;

    function add(address coll, address debt, address c) external {
        coolersFor[coll][debt].push(c);
    }
}

/// 貸し手の契約のまね：min(担保の 5%, 0.1) × 期限からの時間 ÷ 7 日。
contract MockLender {
    Token public gohm;
    uint256 public constant MAX_REWARD = 0.1e18;

    error NotExpired();
    error NotLender();

    constructor(Token g) {
        gohm = g;
    }

    function claimDefaulted(address[] calldata coolers, uint256[] calldata ids) external {
        uint256 pay;
        uint256 total;
        for (uint256 i; i < coolers.length; i++) {
            if (MockCooler(coolers[i]).getLoan(ids[i]).lender != address(this)) revert NotLender();
            (uint256 c, uint256 e) = MockCooler(coolers[i]).take(ids[i]);
            if (block.timestamp <= e) revert NotExpired();
            uint256 el = block.timestamp - e;
            uint256 m = c * 5 / 100;
            if (m > MAX_REWARD) m = MAX_REWARD;
            pay += el < 7 days ? m * el / 7 days : m;
            total += c;
        }
        gohm.transfer(msg.sender, pay);
        gohm.burn(total - pay);
    }
}

/// 売り場のまね（見積もりと交換）。partialBps が 10000 未満なら、その割合しか買い取らない（売れ残り）。
contract MockRouter {
    Token public weth;
    mapping(uint24 => uint256) public rate; // 1 gOHM の WETH（1e18）
    uint256 public partialBps = 10000;

    struct Params {
        address tokenIn;
        address tokenOut;
        uint24 fee;
        address recipient;
        uint256 deadline;
        uint256 amountIn;
        uint256 amountOutMinimum;
        uint160 sqrtPriceLimitX96;
    }

    struct Q {
        address tokenIn;
        address tokenOut;
        uint256 amountIn;
        uint24 fee;
        uint160 limit;
    }

    constructor(Token w) {
        weth = w;
    }

    function setRate(uint24 fee, uint256 r) external {
        rate[fee] = r;
    }

    function setPartial(uint256 b) external {
        partialBps = b;
    }

    function quoteExactInputSingle(Q calldata q) external view returns (uint256, uint160, uint32, uint256) {
        require(rate[q.fee] > 0);
        return (q.amountIn * rate[q.fee] / 1e18, 0, 0, 0);
    }

    function exactInputSingle(Params calldata p) external returns (uint256 out) {
        require(p.deadline >= block.timestamp && p.tokenOut == address(weth) && rate[p.fee] > 0);
        uint256 a = p.amountIn * partialBps / 10000;
        Token(p.tokenIn).transferFrom(msg.sender, address(this), a);
        out = a * rate[p.fee] / 1e18;
        require(out >= p.amountOutMinimum, "Too little received");
        weth.transfer(p.recipient, out);
    }
}

contract Multicall {
    struct Call {
        address target;
        bytes data;
    }

    struct Res {
        bool ok;
        bytes data;
    }

    function tryAggregate(bool, Call[] calldata c) external returns (Res[] memory r) {
        r = new Res[](c.length);
        for (uint256 i; i < c.length; i++) (r[i].ok, r[i].data) = c[i].target.call(c[i].data);
    }
}
