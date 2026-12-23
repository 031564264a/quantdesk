// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// tests/test_fb_liq_midnight_bid_eth.py がローカルの EVM（anvil）に置く、Midnight・Morpho・プールのまね。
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

/// 担保 0：1 単位 = 借りた通貨 400 単位（WBTC 1e8 = 40,000 USDC）。担保 1：借りた通貨そのもの（1 対 1）。上乗せは bonusBps。期限の前は断る。
contract MockMidnight {
    address public loan;
    address public coll;
    uint256 public maturity;
    uint256 public bonusBps;
    mapping(address => uint256) public debtOf;
    mapping(address => mapping(uint256 => uint256)) public collOf;

    constructor(address l, address c, uint256 m, uint256 b) {
        (loan, coll, maturity, bonusBps) = (l, c, m, b);
    }

    function set(address u, uint256 d, uint256 c0, uint256 c1) external {
        debtOf[u] = d;
        collOf[u][0] = c0;
        collOf[u][1] = c1;
    }

    function debt(bytes32, address u) external view returns (uint256) {
        return debtOf[u];
    }

    function collateral(bytes32, address u, uint256 i) external view returns (uint256) {
        return collOf[u][i];
    }

    function toMarket(bytes32) public view returns (Market memory m) {
        m.chainId = 1;
        m.midnight = address(this);
        m.loanToken = loan;
        m.maturity = maturity;
        m.collaterals = new Collateral[](2);
        m.collaterals[0].token = coll;
        m.collaterals[1].token = loan;
    }

    /// 清算（関数番号 0x9e580092。名前が分からないので fallback で受ける）。引数の並びは実際の取引と同じ。
    fallback() external {
        require(msg.sig == 0x9e580092, "sig");
        (Market memory m, uint256 i, uint256 seized, uint256 repaid, address user, bool late, address to, address cb,) =
            abi.decode(msg.data[4:], (Market, uint256, uint256, uint256, address, bool, address, address, bytes));
        require(m.midnight == address(this) && m.maturity == maturity && late && cb == address(0), "args");
        require((seized == 0) != (repaid == 0) && block.timestamp > maturity, "no");
        uint256 price = i == 0 ? 400 : 1;
        if (seized == 0) seized = repaid * (10000 + bonusBps) / 10000 / price;
        else repaid = seized * price * 10000 / (10000 + bonusBps);
        require(repaid <= debtOf[user] && seized <= collOf[user][i], "too much");
        debtOf[user] -= repaid;
        collOf[user][i] -= seized;
        Token(m.collaterals[i].token).transfer(to, seized);
        Token(loan).transferFrom(msg.sender, address(this), repaid);
    }
}

/// 集中流動性のプールのまね：手数料 0.05%。大きく売るほど安くなる（売った量 ÷ depth だけ）。cap より多くは受け取らない（売り残しが出る）。
contract MockPool {
    address public loan;
    address public coll;
    uint256 public depth;
    uint256 public cap;

    constructor(address l, address c, uint256 d, uint256 k) {
        (loan, coll, depth, cap) = (l, c, d, k);
    }

    function swap(address to, bool zeroForOne, int256 amt, uint160, bytes calldata data) external returns (int256 a0, int256 a1) {
        uint256 x = uint256(amt) > cap ? cap : uint256(amt);
        uint256 out = (x - x * 5 / 10000) * 400;
        out -= out * x / depth;
        Token(loan).transfer(to, out);
        uint256 b = Token(coll).balanceOf(address(this));
        (a0, a1) = zeroForOne ? (int256(x), -int256(out)) : (-int256(out), int256(x));
        ICb(msg.sender).uniswapV3SwapCallback(a0, a1, data);
        require(Token(coll).balanceOf(address(this)) >= b + x, "IIA");
    }
}

/// WETH のまね：ETH を預けて包む・ほどく。
contract MockWETH is Token {
    function deposit() external payable {
        balanceOf[msg.sender] += msg.value;
    }

    function withdraw(uint256 a) external {
        require(balanceOf[msg.sender] >= a, "bal");
        balanceOf[msg.sender] -= a;
        payable(msg.sender).transfer(a);
    }
}

/// USDC/WETH のプールのまね：USDC（桁 6）→ WETH（桁 18）、1 ETH = 1,467 USDC、手数料 0.05%。cap より多くは受け取らない。
contract MockBidPool {
    address public token0;
    address public token1;
    address public usdc;
    uint256 public cap;

    constructor(address u, address w, uint256 k) {
        (token0, token1) = u < w ? (u, w) : (w, u);
        (usdc, cap) = (u, k);
    }

    function swap(address to, bool zeroForOne, int256 amt, uint160, bytes calldata data) external returns (int256 a0, int256 a1) {
        require(zeroForOne == (usdc == token0), "dir");
        uint256 x = uint256(amt) > cap ? cap : uint256(amt);
        uint256 out = (x - x * 5 / 10000) * 1e12 / 1467;
        Token(zeroForOne ? token1 : token0).transfer(to, out);
        uint256 b = Token(usdc).balanceOf(address(this));
        (a0, a1) = zeroForOne ? (int256(x), -int256(out)) : (-int256(out), int256(x));
        ICb(msg.sender).uniswapV3SwapCallback(a0, a1, data);
        require(Token(usdc).balanceOf(address(this)) >= b + x, "IIA");
    }
}

/// ETH を受け取らない作り手のまね。
contract NoEth {}

/// 払いを受けた瞬間に、清算の契約へ入り直そうとする作り手のまね。どれか 1 つでも通れば broke が立つ。
contract EvilBuilder {
    bool public broke;
    uint256 public tried;

    receive() external payable {
        (bool a,) = msg.sender.call(abi.encodeWithSignature("uniswapV3SwapCallback(int256,int256,bytes)", int256(1), int256(1), ""));
        (bool b,) = msg.sender.call(abi.encodeWithSignature("onMorphoFlashLoan(uint256,bytes)", 1, ""));
        (bool c,) = msg.sender.call(abi.encodeWithSignature("rescue(address,uint256)", address(0), 0));
        broke = broke || a || b || c;
        tried++;
    }
}
