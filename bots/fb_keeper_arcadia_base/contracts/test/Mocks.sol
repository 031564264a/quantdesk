// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

contract Token {
    mapping(address => uint256) public balanceOf;

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }
}

/// Arcadia の貸し手のプール（借金のトークンを兼ねる）のまね。報酬は預かり分として付く。
contract MockPool {
    Token public asset;
    address public liquidator;
    mapping(address => uint256) public maxWithdraw; // 借金
    mapping(address => uint256) public liquidityOf; // 預かり

    event Transfer(address indexed from, address indexed to, uint256 amount);
    event AuctionStarted(address indexed account, address indexed creditor, uint128 openDebt);
    event AuctionFinished(address indexed account, address indexed creditor, uint256 startDebt, uint256 initiationReward, uint256 terminationReward, uint256 penalty, uint256 badDebt, uint256 surplus);

    constructor(Token t, address l) {
        asset = t;
        liquidator = l;
    }

    function setDebt(address a, uint256 d) external {
        if (d > maxWithdraw[a]) emit Transfer(address(0), a, d - maxWithdraw[a]);
        maxWithdraw[a] = d;
    }

    function start(address a, address who) external returns (uint256 debt) {
        require(msg.sender == liquidator);
        debt = maxWithdraw[a];
        liquidityOf[who] += debt * 12 / 10000;
        emit AuctionStarted(a, address(this), uint128(debt));
    }

    function finish(address a, address who, uint256 debt, uint256 surplus) external {
        require(msg.sender == liquidator);
        liquidityOf[who] += debt * 12 / 10000;
        emit AuctionFinished(a, address(this), debt, debt * 12 / 10000, debt * 12 / 10000, debt * 2 / 100, 0, surplus);
    }

    function withdrawFromLendingPool(uint256 amount, address to) external {
        liquidityOf[msg.sender] -= amount;
        asset.transfer(to, amount);
    }
}

contract MockAccount {
    MockPool public pool;
    address public liquidator;
    uint256 public getLiquidationValue;
    bool public inAuction;

    constructor(MockPool p, address l) {
        pool = p;
        liquidator = l;
    }

    function setValue(uint256 v) external {
        getLiquidationValue = v;
    }

    function setAuction(bool b) external {
        require(msg.sender == liquidator);
        inAuction = b;
    }

    function getUsedMargin() public view returns (uint256) {
        return pool.maxWithdraw(address(this));
    }

    function isAccountLiquidatable() external view returns (bool) {
        return !inAuction && getLiquidationValue < getUsedMargin();
    }
}

contract MockLiquidator {
    mapping(address => uint256) public startDebt;

    error Healthy();
    error EndAuctionFailed();

    function liquidateAccount(address a) external {
        MockAccount acc = MockAccount(a);
        if (!acc.isAccountLiquidatable()) revert Healthy();
        acc.setAuction(true);
        startDebt[a] = acc.pool().start(a, msg.sender);
    }

    function endAuction(address a) external {
        MockAccount acc = MockAccount(a);
        if (!acc.inAuction() || acc.getLiquidationValue() < acc.getUsedMargin()) revert EndAuctionFailed();
        acc.setAuction(false);
        acc.pool().finish(a, msg.sender, startDebt[a], 0);
    }

    /// 買いで終わった競売（余りが出る）
    function bidAll(address a) external {
        MockAccount(a).setAuction(false);
        MockAccount(a).pool().finish(a, msg.sender, startDebt[a], 5);
    }
}

contract MockFactory {
    address[] public allAccounts;

    function add(address a) external {
        allAccounts.push(a);
    }

    function allAccountsLength() external view returns (uint256) {
        return allAccounts.length;
    }
}

contract MockFeed {
    int256 public latestAnswer;

    constructor(int256 p) {
        latestAnswer = p;
    }
}

interface ISwapCallback {
    function uniswapV3SwapCallback(int256 a, int256 b, bytes calldata d) external;
}

/// USDC/cbBTC の売り場のまね：1 cbBTC（8 桁）= 50,000 USDC（6 桁）。cap を超える分は売れ残る。
contract MockMarket {
    Token public usdc;
    Token public cbbtc;
    uint256 public cap = type(uint256).max;

    constructor(Token u, Token c) {
        usdc = u;
        cbbtc = c;
    }

    function setCap(uint256 c) external {
        cap = c;
    }

    function swap(address to, bool zeroForOne, int256 amount, uint160, bytes calldata) external returns (int256, int256) {
        require(!zeroForOne);
        uint256 a = uint256(amount) > cap ? cap : uint256(amount);
        uint256 before = cbbtc.balanceOf(address(this));
        usdc.transfer(to, a * 500);
        ISwapCallback(msg.sender).uniswapV3SwapCallback(-int256(a * 500), int256(a), "");
        require(cbbtc.balanceOf(address(this)) == before + a, "unpaid");
        return (-int256(a * 500), int256(a));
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

    function getBlockNumber() external view returns (uint256) {
        return block.number;
    }
}
