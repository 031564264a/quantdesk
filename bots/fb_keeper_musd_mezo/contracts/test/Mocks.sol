// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
// テスト用のまね（本番では使わない）。MUSD の清算（呼んだ人に MUSD 200 ＋ 担保の 0.5%）と、集中流動性のプールの「入れる量を決める swap」を写す。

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

interface ISwapCb {
    function uniswapV3SwapCallback(int256 a0, int256 a1, bytes calldata data) external;
}

/// BTC／MUSD のプール（1 つの値段だけ。px ＝ BTC 1 枚で買える MUSD × 1e18。手数料 0.3% は入れる側から引く）。
/// cap ＝ 1 回に買い取れる MUSD の上限（本物は値段の端で止まり、残りを受け取らない）。
contract MockPool {
    address public token0;
    address public token1;
    address public btc;
    uint256 public px;
    uint256 public cap = type(uint256).max;

    constructor(address t0, address t1, address btc_, uint256 px_) {
        token0 = t0;
        token1 = t1;
        btc = btc_;
        px = px_;
    }

    function setPx(uint256 p) external {
        px = p;
    }

    function setCap(uint256 c) external {
        cap = c;
    }

    function slot0() external view returns (uint160, int24, uint16, uint16, uint16, bool) {
        return (uint160(sqrt(px) * (1 << 96) / 1e9), 0, 0, 0, 0, true); // √(px ÷ 1e18) × 2^96
    }

    function sqrt(uint256 x) private pure returns (uint256 y) {
        uint256 z = (x + 1) / 2;
        y = x;
        while (z < y) {
            y = z;
            z = (x / z + z) / 2;
        }
    }

    function swap(address to, bool zeroForOne, int256 amount, uint160, bytes calldata data) external returns (int256 a0, int256 a1) {
        require(amount > 0, "exact in only");
        require(zeroForOne == (token1 == btc), "direction");
        address stable = token0 == btc ? token1 : token0;
        uint256 inp = uint256(amount);
        if (inp > cap) inp = cap;
        uint256 out = inp * 997_000 / 1_000_000 * 1e18 / px;
        Token(btc).transfer(to, out);
        (a0, a1) = token0 == btc ? (-int256(out), int256(inp)) : (int256(inp), -int256(out));
        uint256 before = Token(stable).balanceOf(address(this));
        ISwapCb(msg.sender).uniswapV3SwapCallback(a0, a1, data);
        require(Token(stable).balanceOf(address(this)) >= before + inp, "pool not paid");
    }

    /// なりすましの確認用：呼び返しだけを呼ぶ。
    function poke(address bot) external {
        ISwapCb(bot).uniswapV3SwapCallback(1, -1, "");
    }
}

/// TroveManager・SortedTroves・PriceFeed を 1 つにまとめたまね。Trove は 2 つ（last → prev）。健全度は 担保 × 値段 ÷ 負債。
contract MockTrove {
    Token public stable;
    Token public btc;
    uint256 public price;
    address public constant LAST = address(0x1111);
    address public constant PREV = address(0x2222);
    mapping(address => uint256) public debt;
    mapping(address => uint256) public coll;
    uint256 private constant GAS_COMP = 200e18;
    uint256 private constant MCR = 11e17;

    constructor(address stable_, address btc_, uint256 price_, uint256 lastDebt, uint256 lastColl, uint256 prevDebt, uint256 prevColl) {
        stable = Token(stable_);
        btc = Token(btc_);
        price = price_;
        (debt[LAST], coll[LAST], debt[PREV], coll[PREV]) = (lastDebt, lastColl, prevDebt, prevColl);
    }

    function setPrice(uint256 p) external {
        price = p;
    }

    function fetchPrice() external view returns (uint256) {
        return price;
    }

    function getLast() external view returns (address) {
        return debt[LAST] > 0 ? LAST : (debt[PREV] > 0 ? PREV : address(0));
    }

    function getPrev(address a) external view returns (address) {
        return a == LAST && debt[PREV] > 0 ? PREV : address(0);
    }

    function getCurrentICR(address a, uint256 p) public view returns (uint256) {
        return debt[a] == 0 ? type(uint256).max : coll[a] * p / debt[a];
    }

    function getEntireDebtAndColl(address a) external view returns (uint256, uint256, uint256, uint256) {
        return (coll[a], debt[a] - 1e15, 1e15, 0); // 担保、元本、利息
    }

    function liquidate(address a) external {
        require(debt[a] > 0, "TroveManager: Trove does not exist or is closed");
        require(getCurrentICR(a, price) < MCR, "TroveManager: nothing to liquidate");
        uint256 c = coll[a];
        debt[a] = 0;
        coll[a] = 0;
        stable.mint(msg.sender, GAS_COMP);
        btc.mint(msg.sender, c / 200); // 本物は native で届く。Mezo では同じ残高が ERC20 に見える
    }
}

contract Multicall {
    struct Call {
        address target;
        bytes data;
    }

    struct Result {
        bool ok;
        bytes ret;
    }

    function tryAggregate(bool, Call[] calldata c) external returns (Result[] memory r) {
        r = new Result[](c.length);
        for (uint256 i = 0; i < c.length; i++) (r[i].ok, r[i].ret) = c[i].target.call(c[i].data);
    }
}
