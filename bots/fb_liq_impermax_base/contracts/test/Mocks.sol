// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// tests/test_fb_liq_impermax.py が anvil に置く、LP 担保の貸し借り・DEX・貸し手のまね（本番では使わない）。
contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    uint256 public totalSupply;

    function _mint(address to, uint256 a) internal { balanceOf[to] += a; totalSupply += a; }
    function _burn(address f, uint256 a) internal { balanceOf[f] -= a; totalSupply -= a; }
    function mint(address to, uint256 a) external { _mint(to, a); }
    function approve(address s, uint256 a) external returns (bool) { allowance[msg.sender][s] = a; return true; }
    function transfer(address to, uint256 a) external returns (bool) { balanceOf[msg.sender] -= a; balanceOf[to] += a; return true; }
    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        allowance[f][msg.sender] -= a;
        balanceOf[f] -= a;
        balanceOf[to] += a;
        return true;
    }
}

interface IFlash { function onMorphoFlashLoan(uint256 assets, bytes calldata data) external; }

contract MockMorpho {
    function flashLoan(address token, uint256 assets, bytes calldata data) external {
        Token(token).transfer(msg.sender, assets);
        IFlash(msg.sender).onMorphoFlashLoan(assets, data);
        Token(token).transferFrom(msg.sender, address(this), assets);
    }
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
    function out(address tokenIn, uint256 x) public view returns (uint256) {
        (uint256 i, uint256 o) = tokenIn == token0 ? (r0, r1) : (r1, r0);
        x -= x * 30 / 10000;
        return x * o / (i + x);
    }
    function swapFor(address tokenIn, uint256 x, address to) external returns (uint256 y) {
        y = out(tokenIn, x);
        Token(tokenIn == token0 ? token1 : token0).transfer(to, y);
        sync();
    }
}

contract MockRouter {
    struct Route { address from; address to; bool stable; address factory; }
    MockPair pair;
    constructor(address p) { pair = MockPair(p); }
    function swapExactTokensForTokens(uint256 x, uint256 low, Route[] calldata r, address to, uint256) external returns (uint256[] memory o) {
        Token(r[0].from).transferFrom(msg.sender, address(pair), x);
        o = new uint256[](1);
        o[0] = pair.swapFor(r[0].from, x, to);
        require(o[0] >= low, "InsufficientOutputAmount");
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
        require(msg.sender == address(b0) || msg.sender == address(b1), "ImpermaxERC20: UNAUTHORIZED");
        require(short(who), "ImpermaxERC20: INSUFFICIENT_SHORTFALL");
        s = repay * (msg.sender == address(b0) ? p0 : p1) / 1e18 * INC / exchangeRate;
        balanceOf[who] -= s;
        balanceOf[to] += s;
    }
}

contract MockBorrowable {
    address public underlying;
    MockCollateral coll;
    mapping(address => uint256) principal;
    uint256 public borrowRate;
    uint256 public accrualTimestamp;
    uint256 index = 1e18;
    uint256 total;
    constructor(address u, address c, uint256 rate) { underlying = u; coll = MockCollateral(c); borrowRate = rate; accrualTimestamp = block.timestamp; }
    function setDebt(address who, uint256 a) external { principal[who] = a; }
    function borrowBalance(address who) external view returns (uint256) { return principal[who] * index / 1e18; }
    function accrueInterest() public {
        index += index * borrowRate * (block.timestamp - accrualTimestamp) / 1e18;
        accrualTimestamp = block.timestamp;
    }
    function liquidate(address who, address to) external returns (uint256 s) {
        accrueInterest();
        uint256 paid = Token(underlying).balanceOf(address(this)) - total;
        uint256 debt = principal[who] * index / 1e18;
        uint256 a = paid < debt ? paid : debt;
        s = coll.seize(to, who, a);
        principal[who] = (debt - a) * 1e18 / index;
        total += paid;
    }
}

contract MockFactory { function getFee(address, bool) external pure returns (uint256) { return 30; } }

contract MockFeed { function latestAnswer() external pure returns (int256) { return 1566e8; } }

interface IV3Back { function uniswapV3SwapCallback(int256 a0, int256 a1, bytes calldata data) external; }

// 値段が動かない v3 の池（1 WETH ＝ 1000 X、手数料 0.05%）。amount が負なら、ちょうど受け取る額
contract MockV3 {
    address public token0;
    address public token1;
    address w;
    constructor(address w_, address x_) { w = w_; (token0, token1) = w_ < x_ ? (w_, x_) : (x_, w_); }
    function swap(address to, bool zeroForOne, int256 amount, uint160, bytes calldata data) external returns (int256, int256) {
        (address i, address o) = zeroForOne ? (token0, token1) : (token1, token0);
        uint256 inp;
        uint256 out;
        if (amount > 0) {
            inp = uint256(amount);
            out = (i == w ? inp * 1000 : inp / 1000) * 9995 / 10000;
        } else {
            out = uint256(-amount);
            inp = (i == w ? out / 1000 : out * 1000) * 10000 / 9995 + 1;
        }
        Token(o).transfer(to, out);
        uint256 b = Token(i).balanceOf(address(this));
        IV3Back(msg.sender).uniswapV3SwapCallback(zeroForOne ? int256(inp) : -int256(out), zeroForOne ? -int256(out) : int256(inp), data);
        require(Token(i).balanceOf(address(this)) >= b + inp, "IIA");
        return (0, 0);
    }
}
