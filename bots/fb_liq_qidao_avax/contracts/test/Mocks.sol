// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// tests/test_fb_liq_qidao_avax.py 用の偽物。本番では使わない。
contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function mint(address a, uint256 x) external { balanceOf[a] += x; }

    function burn(address a, uint256 x) external { balanceOf[a] -= x; }

    function approve(address s, uint256 x) external returns (bool) { allowance[msg.sender][s] = x; return true; }

    function transfer(address to, uint256 x) external returns (bool) { balanceOf[msg.sender] -= x; balanceOf[to] += x; return true; }

    function transferFrom(address f, address to, uint256 x) external returns (bool) {
        allowance[f][msg.sender] -= x;
        balanceOf[f] -= x;
        balanceOf[to] += x;
        return true;
    }

    function deposit() external payable { balanceOf[msg.sender] += msg.value; }
}

/// 持ち分の通貨。leave / withdraw で、中の通貨を同じ数だけ渡す。
contract Share is Token {
    Token public inner;

    constructor(Token t) { inner = t; }

    function leave(uint256 x) external { _out(x); }

    function withdraw(uint256 x) external { _out(x); }

    function _out(uint256 x) private {
        balanceOf[msg.sender] -= x;
        inner.transfer(msg.sender, x);
    }
}

interface ICb {
    function receiveFlashLoan(address[] calldata, uint256[] calldata, uint256[] calldata, bytes calldata) external;
}

/// Balancer v2 の Vault。fee は 1 万分のいくつ（ふだんは 0）。
contract Vault {
    uint256 public fee;

    function setFee(uint256 f) external { fee = f; }

    function flashLoan(address to, address[] calldata t, uint256[] calldata x, bytes calldata d) external {
        uint256 b = Token(t[0]).balanceOf(address(this));
        uint256[] memory f = new uint256[](1);
        f[0] = x[0] * fee / 10000;
        Token(t[0]).transfer(to, x[0]);
        ICb(to).receiveFlashLoan(t, x, f, d);
        require(Token(t[0]).balanceOf(address(this)) >= b + f[0], "BAL#515");
    }
}

contract Feed {
    function latestAnswer() external pure returns (int256) { return 6e8; }
}

/// Uniswap v2 型。手数料を引いた後で x*y=k を確かめる（本物と同じ順）。
contract V2 {
    address public token0;
    address public token1;
    uint256 public r0;
    uint256 public r1;
    uint256 public constant FEE = 30;

    constructor(address a, address b) { (token0, token1) = (a, b); }

    function sync() public { (r0, r1) = (Token(token0).balanceOf(address(this)), Token(token1).balanceOf(address(this))); }

    function getReserves() external view returns (uint256, uint256, uint256) { return (r0, r1, block.timestamp); }

    function swap(uint256 o0, uint256 o1, address to, bytes calldata) external {
        require(o0 < r0 && o1 < r1);
        if (o0 > 0) Token(token0).transfer(to, o0);
        if (o1 > 0) Token(token1).transfer(to, o1);
        uint256 b0 = Token(token0).balanceOf(address(this));
        uint256 b1 = Token(token1).balanceOf(address(this));
        uint256 i0 = b0 > r0 - o0 ? b0 - (r0 - o0) : 0;
        uint256 i1 = b1 > r1 - o1 ? b1 - (r1 - o1) : 0;
        if (i0 > 0) Token(token0).transfer(address(0xFEE), i0 * FEE / 10000);
        if (i1 > 0) Token(token1).transfer(address(0xFEE), i1 * FEE / 10000);
        uint256 k = r0 * r1;
        sync();
        require(r0 * r1 >= k, "K");
    }
}

/// QiDao の金庫。健全なら checkCost は 0。two = 引数 2 つの版。
contract QiVault {
    Token public mai;
    Token public collateral;
    bool public two;
    uint256 public vaultCount;
    uint256 public constant _minimumCollateralPercentage = 130;
    uint256 public take; // 引き取る MAI を減らす分
    mapping(uint256 => uint256) public vaultDebt;
    mapping(uint256 => uint256) public cost;
    mapping(uint256 => uint256) public ext;
    mapping(address => uint256) public owed;

    event LiquidateVault(uint256 vaultID, address owner, address buyer, uint256 debtRepaid, uint256 collateralLiquidated, uint256 closingFee);

    constructor(Token m, Token c, bool t) { (mai, collateral, two) = (m, c, t); }

    function set(uint256 id, uint256 d, uint256 c, uint256 e, uint256 less) external {
        (vaultDebt[id], cost[id], ext[id], take) = (d, c, e, less);
        if (id >= vaultCount) vaultCount = id + 1;
    }

    function checkCost(uint256 id) external view returns (uint256) { return cost[id]; }

    function checkCollateralPercentage(uint256 id) external view returns (uint256) { return vaultDebt[id] == 0 ? 0 : cost[id] > 0 ? 129 : 260; }

    function liquidateVault(uint256 id) external { require(!two); _liq(id); }

    function liquidateVault(uint256 id, uint256 front) external { require(two && front == 0); _liq(id); }

    function _liq(uint256 id) private {
        require(cost[id] > 0, "Vault is not below minimum collateral percentage");
        require(mai.balanceOf(msg.sender) >= cost[id], "Token balance too low to pay off outstanding debt");
        mai.transferFrom(msg.sender, address(this), cost[id] - take);
        owed[msg.sender] += ext[id];
        emit LiquidateVault(id, address(1), msg.sender, cost[id], ext[id], 0);
        vaultDebt[id] -= cost[id];
        cost[id] = 0;
    }

    function getPaid() external {
        uint256 x = owed[msg.sender];
        owed[msg.sender] = 0;
        collateral.transfer(msg.sender, x);
    }
}

contract Multicall {
    struct Call { address target; bool allowFailure; bytes callData; }
    struct Result { bool success; bytes returnData; }

    function aggregate3(Call[] calldata c) external payable returns (Result[] memory r) {
        r = new Result[](c.length);
        for (uint256 i = 0; i < c.length; i++) (r[i].success, r[i].returnData) = c[i].target.call(c[i].callData);
    }
}
