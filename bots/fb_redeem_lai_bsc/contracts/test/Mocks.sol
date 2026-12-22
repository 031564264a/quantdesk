// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
// テスト用のまね（本番では使わない）。Liquity v1 の償還の式・ヒントの一致・PancakeSwap v2 の k の検査・Uniswap v3 の flash の手数料を写す。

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

    function deposit() external payable {
        balanceOf[msg.sender] += msg.value;
    }
}

contract MockPair {
    address public token0;
    address public token1;
    uint112 r0;
    uint112 r1;

    constructor(address a, address b) {
        (token0, token1) = a < b ? (a, b) : (b, a);
    }

    function sync() external {
        r0 = uint112(Token(token0).balanceOf(address(this)));
        r1 = uint112(Token(token1).balanceOf(address(this)));
    }

    function getReserves() external view returns (uint112, uint112, uint32) {
        return (r0, r1, 0);
    }

    function swap(uint256 o0, uint256 o1, address to, bytes calldata) external {
        if (o0 > 0) Token(token0).transfer(to, o0);
        if (o1 > 0) Token(token1).transfer(to, o1);
        uint256 b0 = Token(token0).balanceOf(address(this));
        uint256 b1 = Token(token1).balanceOf(address(this));
        uint256 i0 = b0 > r0 - o0 ? b0 - (r0 - o0) : 0;
        uint256 i1 = b1 > r1 - o1 ? b1 - (r1 - o1) : 0;
        require((b0 * 10000 - i0 * 25) * (b1 * 10000 - i1 * 25) >= uint256(r0) * r1 * 1e8, "Pancake: K");
        (r0, r1) = (uint112(b0), uint112(b1));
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
        uint256 f0 = (a0 * 100 + 999999) / 1000000;
        uint256 f1 = (a1 * 100 + 999999) / 1000000;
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

/// Trove が 1 つだけの Liquity v1（sortedTroves・priceFeed も兼ねる）。
contract MockTrove {
    uint256 public constant MCR = 1.1e18;
    uint256 public constant LUSD_GAS_COMPENSATION = 20e18;
    uint256 public constant MIN_NET_DEBT = 180e18;
    address public getLast = address(0x7707E);
    Token stable;
    uint256 public price;
    uint256 public coll;
    uint256 public debt;
    uint256 public getRedemptionRateWithDecay = 0.005e18;
    bool public half; // 壊れた償還：半分しか焼かない

    constructor(address s, uint256 p, uint256 c, uint256 d) payable {
        (stable, price, coll, debt) = (Token(s), p, c, d);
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

    function getEntireSystemDebt() external view returns (uint256) {
        return debt;
    }

    function getPrev(address) external pure returns (address) {
        return address(0);
    }

    function getCurrentICR(address, uint256 p) public view returns (uint256) {
        return coll * p / debt;
    }

    function getEntireDebtAndColl(address) external view returns (uint256, uint256, uint256, uint256) {
        return (debt, coll, 0, 0);
    }

    function redeemCollateral(uint256 amt, address first, address, address, uint256 nicr, uint256, uint256) external {
        require(first == getLast && getCurrentICR(first, price) >= MCR, "bad hint");
        uint256 lot = amt;
        uint256 out = lot * 1e18 / price;
        uint256 nc = coll - out;
        uint256 nd = debt - lot;
        require(nc * 1e20 / nd == nicr && nd - LUSD_GAS_COMPENSATION >= MIN_NET_DEBT, "TroveManager: Unable to redeem any amount");
        uint256 fee = out * (getRedemptionRateWithDecay + (lot * 1e18 / debt) / 2) / 1e18;
        (coll, debt) = (nc, nd);
        stable.burn(msg.sender, half ? lot / 2 : lot);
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
