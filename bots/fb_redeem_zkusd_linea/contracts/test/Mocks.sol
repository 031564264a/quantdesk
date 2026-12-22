// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
// テスト用のまね（本番では使わない）。Liquity v1 の償還の式・ヒントの一致・iZiSwap のプールとルーターの支払い・Uniswap v3 の flash の手数料を写す。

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

/// iZiSwap のプールとルーター（1 つの値段だけ。値段は 1.0001^point × 1e18 で渡す）。
contract MockIzi {
    struct SwapDesireParams {
        bytes path;
        address recipient;
        uint128 desire;
        uint256 maxPayed;
        uint256 deadline;
    }

    Token stable;
    Token w;
    int24 point;
    uint256 px;

    constructor(address s, address w_, int24 pt, uint256 px_) {
        (stable, w, point, px) = (Token(s), Token(w_), pt, px_);
    }

    function state() external view returns (uint160, int24, uint16, uint16, uint16, bool, uint128, uint128) {
        return (0, point, 0, 1, 1, false, 31284775935278655, 0);
    }

    function swapDesire(SwapDesireParams calldata p) external payable returns (uint256 cost, uint256 acquire) {
        require(keccak256(p.path) == keccak256(abi.encodePacked(address(stable), uint24(500), address(w))), "path");
        acquire = p.desire;
        cost = acquire * px / 1e18 * 10005 / 10000 + 1;
        require(cost <= p.maxPayed, "Too much requested in swapDesire");
        w.transferFrom(msg.sender, address(this), cost);
        stable.transfer(p.recipient, acquire);
    }
}

interface IFlashCb {
    function uniswapV3FlashCallback(uint256, uint256, bytes calldata) external;
}

contract MockLender {
    address public token0;
    address public token1;

    constructor(address a, address b) {
        (token0, token1) = (a, b);
    }

    function flash(address to, uint256 a0, uint256 a1, bytes calldata data) external {
        uint256 b0 = Token(token0).balanceOf(address(this));
        uint256 b1 = Token(token1).balanceOf(address(this));
        uint256 f0 = (a0 * 500 + 999999) / 1000000;
        uint256 f1 = (a1 * 500 + 999999) / 1000000;
        if (a0 > 0) Token(token0).transfer(to, a0);
        if (a1 > 0) Token(token1).transfer(to, a1);
        IFlashCb(to).uniswapV3FlashCallback(f0, f1, data);
        require(Token(token0).balanceOf(address(this)) >= b0 + f0 && Token(token1).balanceOf(address(this)) >= b1 + f1, "F");
    }

    /// なりすまし：借りていないのにコールバックだけを呼ぶ
    function poke(address to, bytes calldata data) external {
        IFlashCb(to).uniswapV3FlashCallback(0, 0, data);
    }
}

/// Trove が 3 つの Liquity v1（sortedTroves・priceFeed も兼ねる）。担保率の低い順に 0x1001・0x1002・0x1003。
contract MockTrove {
    uint256 public constant MCR = 1.1e18;
    uint256 public constant MIN_NET_DEBT = 5e18;
    Token stable;
    uint256 public price;
    uint256[4] public coll;
    uint256[4] public debt;
    uint256 public total;
    uint256 public getRedemptionRateWithDecay = 0.005e18;
    bool public half; // 壊れた償還：半分しか焼かない

    constructor(address s, uint256 p, uint256 total_) payable {
        (stable, price, total) = (Token(s), p, total_);
        (debt[1], debt[2], debt[3]) = (4429412240285109506, 10342900000000000000, 910969500000000000000);
        for (uint256 i = 1; i < 4; i++) coll[i] = debt[i] * (160 + i) / 100 * 1e18 / p;
    }

    function setPrice(uint256 p) external {
        price = p;
    }

    function setHalf(bool h) external {
        half = h;
    }

    function idx(address a) private pure returns (uint256) {
        return uint160(a) - 0x1000;
    }

    function getLast() public view returns (address) {
        for (uint256 i = 1; i < 4; i++) if (debt[i] > 0) return address(uint160(0x1000 + i));
        return address(0);
    }

    function getPrev(address a) public pure returns (address) {
        return idx(a) >= 3 ? address(0) : address(uint160(a) + 1);
    }

    function fetchPrice() external view returns (uint256) {
        return price;
    }

    function getEntireSystemDebt() external view returns (uint256) {
        return total;
    }

    function getCurrentICR(address a, uint256 p) public view returns (uint256) {
        return coll[idx(a)] * p / debt[idx(a)];
    }

    function getNominalICR(address a) public view returns (uint256) {
        return coll[idx(a)] * 1e20 / debt[idx(a)];
    }

    function getEntireDebtAndColl(address a) external view returns (uint256, uint256, uint256, uint256) {
        return (debt[idx(a)], coll[idx(a)], 0, 0);
    }

    function redeemCollateral(uint256 amt, address first, address upper, address, uint256 nicr, uint256, uint256, bytes[] calldata) external {
        require(first == getLast() && getCurrentICR(first, price) >= MCR, "bad hint");
        uint256 left = amt;
        uint256 out;
        for (address c = first; c != address(0) && left > 0; c = getPrev(c)) {
            uint256 i = idx(c);
            uint256 lot = left < debt[i] ? left : debt[i];
            uint256 nc = coll[i] - lot * 1e18 / price;
            uint256 nd = debt[i] - lot;
            if (nd > 0) {
                if (nc * 1e20 / nd != nicr || nd < MIN_NET_DEBT) break; // 一部だけの償還の取りやめ
                require(upper == address(0) || getNominalICR(upper) >= nicr, "bad upper");
            }
            (coll[i], debt[i]) = (nd > 0 ? nc : 0, nd);
            left -= lot;
            out += lot * 1e18 / price;
        }
        uint256 used = amt - left;
        require(used > 0, "TroveManager: Unable to redeem any amount");
        uint256 fee = out * (getRedemptionRateWithDecay + (used * 1e18 / total) / 2) / 1e18;
        total -= used;
        stable.burn(msg.sender, half ? used / 2 : used);
        (bool ok,) = msg.sender.call{value: out - fee}("");
        require(ok);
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
