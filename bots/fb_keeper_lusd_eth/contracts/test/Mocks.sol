// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
// テスト用のまね（本番では使わない）。LUSD の清算（呼んだ人に LUSD 200 ＋ 担保の 0.5% の ETH）と、集中流動性のプールの「入れる量を決める swap」を写す。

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

    /// WETH のまね：受け取った native の分だけ増やす。
    function deposit() external payable {
        balanceOf[msg.sender] += msg.value;
    }
}

interface ISwapCb {
    function uniswapV3SwapCallback(int256 a0, int256 a1, bytes calldata data) external;
}

/// LUSD／USDC のプール（1 つの値段だけ。px ＝ LUSD 1 枚（1e18）で買える USDC の最小単位。手数料 0.05% は入れる側から引く）。
/// cap ＝ 1 回に買い取れる LUSD の上限（本物は値段の端で止まり、残りを受け取らない）。
contract MockPool {
    address public token0;
    address public token1;
    address public stable;
    uint256 public px;
    uint256 public cap = type(uint256).max;

    constructor(address t0, address t1, address stable_, uint256 px_) {
        token0 = t0;
        token1 = t1;
        stable = stable_;
        px = px_;
    }

    function setPx(uint256 p) external {
        px = p;
    }

    function setCap(uint256 c) external {
        cap = c;
    }

    function swap(address to, bool zeroForOne, int256 amount, uint160, bytes calldata data) external returns (int256 a0, int256 a1) {
        require(amount > 0, "exact in only");
        require(zeroForOne == (token0 == stable), "direction");
        address outTok = token0 == stable ? token1 : token0;
        uint256 inp = uint256(amount);
        if (inp > cap) inp = cap;
        uint256 out = inp * 999_500 / 1_000_000 * px / 1e18;
        Token(outTok).transfer(to, out);
        (a0, a1) = token0 == stable ? (int256(inp), -int256(out)) : (-int256(out), int256(inp));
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
    uint256 public price;
    address public constant LAST = address(0x1111);
    address public constant PREV = address(0x2222);
    mapping(address => uint256) public debt;
    mapping(address => uint256) public coll;
    uint256 private constant GAS_COMP = 200e18;
    uint256 private constant MCR = 11e17;

    constructor(address stable_, uint256 price_, uint256 lastDebt, uint256 lastColl, uint256 prevDebt, uint256 prevColl) payable {
        stable = Token(stable_);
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
        return (debt[a], coll[a], 0, 0); // 本家の形：負債、担保、分け直し待ち 2 つ
    }

    function liquidate(address a) external {
        require(debt[a] > 0, "TroveManager: Trove does not exist or is closed");
        require(getCurrentICR(a, price) < MCR, "TroveManager: nothing to liquidate");
        uint256 c = coll[a];
        debt[a] = 0;
        coll[a] = 0;
        stable.mint(msg.sender, GAS_COMP);
        (bool ok,) = msg.sender.call{value: c / 200}(""); // 担保の 0.5% は native の ETH で届く
        require(ok, "eth send failed");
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
