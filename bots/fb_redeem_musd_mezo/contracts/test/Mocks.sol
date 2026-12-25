// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
// テスト用のまね（本番では使わない）。MUSD の償還（手数料 0.75%・末尾の Trove の余地・ヒントの一致）と、集中流動性のプールの swap の呼び返しを写す。

contract Token {
    mapping(address => uint256) public balanceOf;

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
    }

    function burn(address from, uint256 a) external {
        balanceOf[from] -= a;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }

    mapping(address => mapping(address => uint256)) public allowance;

    function approve(address to, uint256 a) external returns (bool) {
        allowance[msg.sender][to] = a;
        return true;
    }

    function transferFrom(address from, address to, uint256 a) external returns (bool) {
        allowance[from][msg.sender] -= a;
        balanceOf[from] -= a;
        balanceOf[to] += a;
        return true;
    }

    function deposit() external payable {
        balanceOf[msg.sender] += msg.value;
    }
}


interface ISwapCb {
    function uniswapV3SwapCallback(int256 a0, int256 a1, bytes calldata data) external;
}

/// BTC／MUSD のプール（1 つの値段だけ。px ＝ BTC 1 枚で買える MUSD × 1e18。手数料 0.3% は払う側に足す）。
contract MockPool {
    address public token0;
    address public token1;
    address public btc;
    uint256 public px;

    constructor(address t0, address t1, address btc_, uint256 px_) {
        token0 = t0;
        token1 = t1;
        btc = btc_;
        px = px_;
    }

    function setPx(uint256 p) external {
        px = p;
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
        require(amount < 0, "exact out only");
        require(zeroForOne == (token0 == btc), "direction");
        address stable = token0 == btc ? token1 : token0;
        uint256 out = uint256(-amount);
        uint256 bal = Token(stable).balanceOf(address(this));
        if (out > bal) out = bal; // 足りなければ出せる分だけ（本物は値段の端で止まる）
        uint256 pay = out * 1e18 / px * 1_000_000 / 997_000 + 1;
        Token(stable).transfer(to, out);
        (a0, a1) = token0 == btc ? (int256(pay), -int256(out)) : (-int256(out), int256(pay));
        uint256 before = Token(btc).balanceOf(address(this));
        ISwapCb(msg.sender).uniswapV3SwapCallback(a0, a1, data);
        require(Token(btc).balanceOf(address(this)) >= before + pay, "pool not paid");
    }

    /// なりすましの確認用：呼び返しだけを呼ぶ。
    function poke(address bot, bytes calldata data) external {
        ISwapCb(bot).uniswapV3SwapCallback(1, -1, data);
    }
}

/// TroveManager・SortedTroves・PriceFeed・HintHelpers を 1 つにまとめたまね。Trove は 2 つ（last → prev）。
contract MockTrove {
    Token public stable;
    Token public btc;
    uint256 public price;
    address public constant LAST = address(0x1111);
    address public constant PREV = address(0x2222);
    mapping(address => uint256) public debt;
    bool public half;
    uint256 private constant GAS_COMP = 200e18;
    uint256 private constant MIN_NET = 1800e18;
    uint256 private constant NICR = 777;

    constructor(address stable_, address btc_, uint256 price_, uint256 lastDebt, uint256 prevDebt) {
        stable = Token(stable_);
        btc = Token(btc_);
        price = price_;
        debt[LAST] = lastDebt;
        debt[PREV] = prevDebt;
    }

    function setPrice(uint256 p) external {
        price = p;
    }

    function setHalf(bool h) external {
        half = h;
    }

    function fetchPrice() external view returns (uint256) {
        return price;
    }

    function getLast() external view returns (address) {
        return debt[LAST] > 0 ? LAST : PREV;
    }

    function getPrev(address a) external view returns (address) {
        return a == LAST ? PREV : address(0);
    }

    function getCurrentICR(address, uint256) external pure returns (uint256) {
        return 2e18;
    }

    function getEntireDebtAndColl(address a) external view returns (uint256, uint256, uint256, uint256) {
        return (1e18, debt[a] - 1e15, 1e15, 0); // 元本と利息に分けて返す
    }

    /// 本物と同じく、最小の負債の上限は見ない（量はそのまま返す）。
    function getRedemptionHints(uint256 amount, uint256, uint256) external view returns (address, uint256, uint256) {
        return (debt[LAST] > 0 ? LAST : PREV, NICR, amount);
    }

    function redeemCollateral(uint256 amount, address first, address, address, uint256 nicr, uint256) external {
        require(nicr == NICR && first == (debt[LAST] > 0 ? LAST : PREV), "bad hint");
        uint256 left = amount;
        uint256 done;
        address cur = first;
        while (left > 0 && cur != address(0)) {
            uint256 net = debt[cur] - GAS_COMP;
            if (left >= net) {
                debt[cur] = 0; // 丸ごと閉じる
                left -= net;
                done += net;
                cur = cur == LAST ? PREV : address(0);
            } else {
                if (net - left < MIN_NET) break; // 一部だけは、最小の負債を残せるときだけ
                debt[cur] -= left;
                done += left;
                left = 0;
            }
        }
        require(done > 0, "TroveManager: Unable to redeem any amount");
        if (half) done = done / 2;
        stable.burn(msg.sender, done);
        uint256 gross = done * 1e18 / price;
        btc.mint(msg.sender, gross - gross * 75 / 10000); // 本物は native で届く。Mezo では同じ残高が ERC20 に見える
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
