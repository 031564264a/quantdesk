// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// tests/test_fb_redeem_etherfi_eth.py だけが使う偽物。本番には使わない。
contract Tok {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function mint(address a, uint256 v) external {
        balanceOf[a] += v;
    }

    function approve(address s, uint256 v) external returns (bool) {
        allowance[msg.sender][s] = v;
        return true;
    }

    function transfer(address b, uint256 v) external returns (bool) {
        balanceOf[msg.sender] -= v;
        balanceOf[b] += v;
        return true;
    }

    function transferFrom(address a, address b, uint256 v) external returns (bool) {
        allowance[a][msg.sender] -= v;
        balanceOf[a] -= v;
        balanceOf[b] += v;
        return true;
    }
}

contract Weth is Tok {
    function deposit() external payable {
        balanceOf[msg.sender] += msg.value;
    }
}

/// 本物と同じ、株で持つ stETH。送る数は切り捨てで株に直す（balanceOf を送ると 1 株残ることがある）。
contract StEth {
    uint256 public constant S = 1e18;
    uint256 public constant P = 1234567890123456789; // 1 株 = 1.2345… stETH
    mapping(address => uint256) public sharesOf;
    mapping(address => mapping(address => uint256)) public allowance;

    event Transfer(address indexed from, address indexed to, uint256 value);

    function getSharesByPooledEth(uint256 x) public pure returns (uint256) {
        return x * S / P;
    }

    function balanceOf(address a) external view returns (uint256) {
        return sharesOf[a] * P / S;
    }

    function mintShares(address a, uint256 s) external {
        sharesOf[a] += s;
    }

    function approve(address s, uint256 v) external returns (bool) {
        allowance[msg.sender][s] = v;
        return true;
    }

    function transfer(address b, uint256 v) external returns (bool) {
        _move(msg.sender, b, v);
        return true;
    }

    function transferFrom(address a, address b, uint256 v) external returns (bool) {
        allowance[a][msg.sender] -= v;
        _move(a, b, v);
        return true;
    }

    function _move(address a, address b, uint256 v) private {
        uint256 s = getSharesByPooledEth(v);
        sharesOf[a] -= s;
        sharesOf[b] += s;
        emit Transfer(a, b, v);
    }
}

interface ICb {
    function onMorphoFlashLoan(uint256, bytes calldata) external;
    function uniswapV3SwapCallback(int256, int256, bytes calldata) external;
}

contract Morpho {
    function flashLoan(address token, uint256 assets, bytes calldata data) external {
        Tok(token).transfer(msg.sender, assets);
        ICb(msg.sender).onMorphoFlashLoan(assets, data);
        Tok(token).transferFrom(msg.sender, address(this), assets);
    }

    function poke(address bot, bytes calldata data) external {
        ICb(bot).onMorphoFlashLoan(1, data);
    }
}

/// weETH を受け取り、rate で stETH を渡す（手数料 0.1%）。left を超えたら断る。takes を減らすと weETH を取り残す。
contract Redeemer {
    Tok public weeth;
    StEth public steth;
    uint256 public left = type(uint256).max;
    uint256 public skip;

    constructor(address w, address s) {
        weeth = Tok(w);
        steth = StEth(s);
    }

    function set(uint256 l, uint256 k) external {
        left = l;
        skip = k;
    }

    function redeemWeEth(uint256 amount, address to, address out) external {
        require(out == address(steth), "token");
        uint256 x = amount * 1100000000000000000 / 1e18 * 999 / 1000;
        require(x <= left, "limit");
        weeth.transferFrom(msg.sender, address(this), amount - skip);
        steth.transfer(to, x);
    }
}

/// weETH を決まった値段で売る Curve（0 番 WETH・1 番 weETH）。
contract CurveBuy {
    Tok public weth;
    Tok public weeth;
    uint256 public rate;

    constructor(address a, address b, uint256 r) {
        (weth, weeth, rate) = (Tok(a), Tok(b), r);
    }

    function exchange(int128 i, int128 j, uint256 dx, uint256) external returns (uint256 o) {
        require(i == 0 && j == 1, "ij");
        weth.transferFrom(msg.sender, address(this), dx);
        o = dx * rate / 1e18;
        weeth.transfer(msg.sender, o);
    }
}

/// stETH を ETH に替える Curve（0 番 ETH・1 番 stETH）。
contract CurveSell {
    StEth public steth;
    uint256 public rate;

    constructor(address s, uint256 r) {
        (steth, rate) = (StEth(s), r);
    }

    receive() external payable {}

    function setRate(uint256 r) external {
        rate = r;
    }

    function exchange(int128 i, int128 j, uint256 dx, uint256) external returns (uint256 o) {
        require(i == 1 && j == 0, "ij");
        steth.transferFrom(msg.sender, address(this), dx);
        o = dx * rate / 1e18;
        (bool ok,) = msg.sender.call{value: o}("");
        require(ok, "eth");
    }
}

/// 決まった値段で替える Uniswap v3 型のプール。cap より多くは受け取らない（売り残しを作る）。
contract Pool {
    address public token0;
    address public token1;
    uint256 public rate;
    uint256 public cap;

    constructor(address a, address b, uint256 r, uint256 c) {
        (token0, token1) = a < b ? (a, b) : (b, a);
        rate = r;
        cap = c;
    }

    function swap(address to, bool z, int256 amt, uint160, bytes calldata data) external returns (int256, int256) {
        uint256 a = uint256(amt) < cap ? uint256(amt) : cap;
        uint256 o = a * rate / 1e18;
        (address tin, address tout) = z ? (token0, token1) : (token1, token0);
        Tok(tout).transfer(to, o);
        uint256 b = Tok(tin).balanceOf(address(this));
        ICb(msg.sender).uniswapV3SwapCallback(z ? int256(a) : -int256(o), z ? -int256(o) : int256(a), data);
        require(Tok(tin).balanceOf(address(this)) >= b + a, "unpaid");
        return (0, 0);
    }
}
