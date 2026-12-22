// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// tests/test_fb_liq_midnight_base.py がローカルの EVM（anvil）に置く、Midnight・Morpho・プールのまね。
contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        require(balanceOf[msg.sender] >= a, "bal");
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }

    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        require(allowance[f][msg.sender] >= a && balanceOf[f] >= a, "pull");
        allowance[f][msg.sender] -= a;
        balanceOf[f] -= a;
        balanceOf[to] += a;
        return true;
    }

    function approve(address s, uint256 a) external returns (bool) {
        allowance[msg.sender][s] = a;
        return true;
    }
}

interface ICb {
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external;
    function uniswapV3SwapCallback(int256 a0, int256 a1, bytes calldata data) external;
}

contract MockMorpho {
    function flashLoan(address token, uint256 assets, bytes calldata data) external {
        Token(token).transfer(msg.sender, assets);
        ICb(msg.sender).onMorphoFlashLoan(assets, data);
        Token(token).transferFrom(msg.sender, address(this), assets);
    }
}

struct Collateral {
    address token;
    uint256 lltv;
    uint256 cursor;
    address oracle;
}

struct Market {
    uint256 chainId;
    address midnight;
    address loanToken;
    Collateral[] collaterals;
    uint256 maturity;
    uint256 threshold;
    address gate0;
    address gate1;
}

/// 担保 1 単位 = 借りた通貨 400 単位（cbBTC 1e8 = 40,000 USDC 4e10）。上乗せは bonusBps。期限の前は断る。
contract MockMidnight {
    address public loan;
    address public coll;
    uint256 public maturity;
    uint256 public bonusBps;
    mapping(address => uint256) public debtOf;

    event Liquidated(address user, uint256 repaid);

    constructor(address l, address c, uint256 m, uint256 b) {
        (loan, coll, maturity, bonusBps) = (l, c, m, b);
    }

    function set(address u, uint256 d) external {
        debtOf[u] = d;
    }

    function debt(bytes32, address u) external view returns (uint256) {
        return debtOf[u];
    }

    function toMarket(bytes32) public view returns (Market memory m) {
        m.chainId = 8453;
        m.midnight = address(this);
        m.loanToken = loan;
        m.maturity = maturity;
        m.collaterals = new Collateral[](2);
        m.collaterals[0].token = loan;
        m.collaterals[1].token = coll;
    }

    /// 清算（関数番号 0x9e580092。名前が分からないので fallback で受ける）。引数の並びは実際の取引と同じ。
    fallback() external {
        require(msg.sig == 0x9e580092, "sig");
        (Market memory m, uint256 i, uint256 seized, uint256 repaid, address user, bool late, address to, address cb,) =
            abi.decode(msg.data[4:], (Market, uint256, uint256, uint256, address, bool, address, address, bytes));
        require(m.midnight == address(this) && m.maturity == maturity && i == 1 && seized == 0 && late && cb == address(0), "args");
        require(block.timestamp > maturity && repaid > 0 && repaid <= debtOf[user], "no");
        debtOf[user] -= repaid;
        Token(coll).transfer(to, repaid * (10000 + bonusBps) / 10000 / 400);
        Token(loan).transferFrom(msg.sender, address(this), repaid);
        emit Liquidated(user, repaid);
    }
}

/// 集中流動性のプールのまね（cap より多くは売れず、本物の v3 と同じく売れた分だけ求める＝売り残しが出る）：手数料 0.05%、1 cbBTC の単位 = 400 USDC の単位。
contract MockPool {
    address public loan;
    address public coll;
    uint256 public cap;

    constructor(address l, address c, uint256 k) {
        (loan, coll, cap) = (l, c, k);
    }

    function swap(address to, bool zeroForOne, int256 amt, uint160, bytes calldata data) external returns (int256 a0, int256 a1) {
        uint256 x = uint256(amt) > cap ? cap : uint256(amt);
        uint256 out = (x - x * 5 / 10000) * 400;
        Token(loan).transfer(to, out);
        uint256 b = Token(coll).balanceOf(address(this));
        (a0, a1) = zeroForOne ? (int256(x), -int256(out)) : (-int256(out), int256(x));
        ICb(msg.sender).uniswapV3SwapCallback(a0, a1, data);
        require(Token(coll).balanceOf(address(this)) >= b + x, "IIA");
    }
}
