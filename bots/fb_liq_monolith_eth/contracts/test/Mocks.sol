// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// tests/test_fb_liq_monolith_eth.py がローカルの EVM（anvil）に置く、Monolith・Morpho・1:1 の窓口・プールのまね。FeedStub だけは unit.py の予行も使う。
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

/// USDC（桁 6）→ USDS（桁 18）、1:1
contract MockPsm {
    Token usdc;
    Token usds;

    constructor(Token a, Token b) {
        (usdc, usds) = (a, b);
    }

    function sellGem(address usr, uint256 n) external returns (uint256) {
        usdc.transferFrom(msg.sender, address(this), n);
        usds.mint(usr, n * 1e12);
        return n * 1e12;
    }
}

/// 値段の出どころのまね。slot 0 の値を返す。
contract FeedStub {
    int256 p;

    function set(int256 x) external {
        p = x;
    }

    function decimals() external pure returns (uint8) {
        return 18;
    }

    function latestAnswer() external view returns (int256) {
        return p;
    }

    function latestRoundData() external view returns (uint80, int256, uint256, uint256, uint80) {
        return (1, p, block.timestamp, block.timestamp, 1);
    }
}

/// Lender のまね。12-23 に本物で見た動き：借金より多い額は借金まで・1 回の上限は「1/4 か MIN」・おまけは (割合 − CF) × 2（10% まで）・健全なら断る。
contract MockLender {
    Token public coin;
    Token public collateral;
    Token public psmAsset;
    FeedStub public feed;
    uint256 public collateralFactor = 8500;
    uint256 public constant MIN_LIQUIDATION_DEBT = 10_000e18;
    uint256 public totalFreeDebt;
    uint256 public totalPaidDebt;
    uint256 public buyFeeBps;
    mapping(address => uint256) public getDebtOf;
    mapping(address => uint256) public collateralBalances;

    event PositionAdjusted(address indexed account, int256 collateralDelta, int256 debtDelta);
    event Liquidated(address indexed borrower, address indexed liquidator, uint256 repayAmount, uint256 collateralOut);

    constructor(Token c, Token k, Token a, FeedStub f) {
        (coin, collateral, psmAsset, feed) = (c, k, a, f);
    }

    function set(address u, uint256 debt, uint256 coll) external {
        getDebtOf[u] = debt;
        collateralBalances[u] = coll;
        emit PositionAdjusted(u, int256(coll), int256(debt));
    }

    function setFee(uint256 f) external {
        buyFeeBps = f;
    }

    function getCollateralPrice() public view returns (uint256 p, bool reduceOnly, bool allow) {
        (, int256 x,,,) = feed.latestRoundData();
        return (uint256(x), false, true);
    }

    function buy(uint256 n, uint256 least) external returns (uint256 out) {
        psmAsset.transferFrom(msg.sender, address(this), n);
        out = n * (10000 - buyFeeBps) / 10000;
        require(out >= least, "min");
        coin.mint(msg.sender, out);
    }

    function liquidate(address u, uint256 repay, uint256 least) external returns (uint256 out) {
        (uint256 p,,) = getCollateralPrice();
        (uint256 d, uint256 k) = (getDebtOf[u], collateralBalances[u]);
        uint256 worth = k * p / 1e18;
        require(d * 10000 > worth * collateralFactor && d > 0, "insufficient liquidatable debt");
        uint256 cap = d / 4 > MIN_LIQUIDATION_DEBT ? d / 4 : MIN_LIQUIDATION_DEBT;
        if (cap > d) cap = d;
        if (repay > cap) repay = cap;
        uint256 bonus = (d * 10000 / worth - collateralFactor) * 2;
        if (bonus > 1000) bonus = 1000;
        out = repay * (10000 + bonus) / 10000 * 1e18 / p;
        if (out > k) out = k;
        require(out >= least, "min");
        coin.transferFrom(msg.sender, address(this), repay);
        getDebtOf[u] = d - repay;
        collateralBalances[u] = k - out;
        collateral.transfer(msg.sender, out);
        emit Liquidated(u, msg.sender, repay, out);
    }
}

contract MockFactory {
    address[] public deployments;

    function add(address a) external {
        deployments.push(a);
    }

    function deploymentsLength() external view returns (uint256) {
        return deployments.length;
    }
}

contract MockUniFactory {
    mapping(address => mapping(address => mapping(uint24 => address))) public getPool;

    function set(address a, address b, uint24 f, address p) external {
        getPool[a][b][f] = p;
        getPool[b][a][f] = p;
    }
}

/// 集中流動性のプールのまね：a を渡して b を受け取る向きだけ。1 a（最小単位）= num/den b。手数料 0.05%。amt が負なら受け取る量を指定。
/// cap より多くの a は受け取らない（売り残し・受け取り不足が出る）。
contract MockPool {
    address public a;
    address public b;
    uint256 public num;
    uint256 public den;
    uint256 public cap;

    constructor(address a_, address b_, uint256 n, uint256 d, uint256 c) {
        (a, b, num, den, cap) = (a_, b_, n, d, c);
    }

    function swap(address to, bool zeroForOne, int256 amt, uint160, bytes calldata data) external returns (int256 a0, int256 a1) {
        require(zeroForOne == (a < b), "dir");
        uint256 x;
        uint256 out;
        if (amt > 0) {
            x = uint256(amt);
            if (x > cap) x = cap;
            out = x * 9995 * num / den / 10000;
        } else {
            out = uint256(-amt);
            x = (out * den * 10000 + num * 9995 - 1) / (num * 9995);
            if (x > cap) {
                x = cap;
                out = x * 9995 * num / den / 10000;
            }
        }
        Token(b).transfer(to, out);
        uint256 had = Token(a).balanceOf(address(this));
        (a0, a1) = zeroForOne ? (int256(x), -int256(out)) : (-int256(out), int256(x));
        ICb(msg.sender).uniswapV3SwapCallback(a0, a1, data);
        require(Token(a).balanceOf(address(this)) >= had + x, "IIA");
    }
}

contract MockMulticall {
    struct Call {
        address target;
        bytes callData;
    }

    struct Result {
        bool success;
        bytes returnData;
    }

    function tryAggregate(bool need, Call[] calldata calls) external returns (Result[] memory out) {
        out = new Result[](calls.length);
        for (uint256 i = 0; i < calls.length; i++) {
            (out[i].success, out[i].returnData) = calls[i].target.call(calls[i].callData);
            require(!need || out[i].success, "call");
        }
    }
}

/// ETH を受け取らない作り手のまね。
contract NoEth {}

/// 払いを受けた瞬間に、清算の契約へ入り直そうとする作り手のまね。どれか 1 つでも通れば broke が立つ。
contract EvilBuilder {
    bool public broke;
    uint256 public tried;

    receive() external payable {
        (bool x,) = msg.sender.call(abi.encodeWithSignature("uniswapV3SwapCallback(int256,int256,bytes)", int256(1), int256(1), ""));
        (bool y,) = msg.sender.call(abi.encodeWithSignature("onMorphoFlashLoan(uint256,bytes)", 1, ""));
        (bool z,) = msg.sender.call(abi.encodeWithSignature("rescue(address,uint256)", address(0), 0));
        broke = broke || x || y || z;
        tried++;
    }
}
