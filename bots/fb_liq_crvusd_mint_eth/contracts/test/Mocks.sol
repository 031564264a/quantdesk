// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// tests/test_fb_liq_crvusd_mint_eth_live.py だけが使う偽物。本番には使わない。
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

/// ほどける WETH（本物と同じ：withdraw で ETH を送り返す）。ETH はテストが先に入れておく。
contract Weth is Tok {
    receive() external payable {}

    function deposit() external payable {
        balanceOf[msg.sender] += msg.value;
    }

    function withdraw(uint256 v) external {
        balanceOf[msg.sender] -= v;
        (bool ok,) = msg.sender.call{value: v}("");
        require(ok, "eth");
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

/// Curve の 2 枚のプールのまね。出る量 = 入る量 × rate / 1e18。cap より多くは受け取らない（売り残しを作る）。
contract Curve {
    address[2] public coins;
    uint256[2] public rate; // rate[0]：coins[0] → coins[1]、rate[1]：逆
    uint256 public cap = type(uint256).max;

    constructor(address a, address b, uint256 r01, uint256 r10) {
        coins = [a, b];
        rate = [r01, r10];
    }

    function setCap(uint256 c) external {
        cap = c;
    }

    function exchange(int128 i, int128 j, uint256 dx, uint256) external {
        require(i != j && (i == 0 || i == 1) && (j == 0 || j == 1), "ij");
        uint256 a = dx < cap ? dx : cap;
        Tok(coins[uint256(uint128(i))]).transferFrom(msg.sender, address(this), a);
        Tok(coins[uint256(uint128(j))]).transfer(msg.sender, a * rate[uint256(uint128(i))] / 1e18);
    }
}

/// 預かり証（ERC4626 のまね）。redeem で中身を shares × rate / 1e18 渡す。
contract Vault is Tok {
    address public asset;
    uint256 public rate;

    constructor(address a, uint256 r) {
        asset = a;
        rate = r;
    }

    function redeem(uint256 shares, address receiver, address owner_) external returns (uint256 out) {
        require(owner_ == msg.sender, "owner");
        balanceOf[owner_] -= shares;
        out = shares * rate / 1e18;
        Tok(asset).transfer(receiver, out);
    }
}

/// crvUSD の Controller のまね。割れた人（open）だけ清算できる。足りない crvUSD を呼んだ人から取り、余りと担保を渡す。
contract Controller {
    address public collateral_token;
    address public crv;
    bool public payEth; // ETH の市場のまね：担保を ETH で渡す

    struct Loan {
        uint256 debt;
        uint256 stable;
        uint256 coll;
        bool open;
    }

    mapping(address => Loan) public loans;

    constructor(address c, address s, bool e) {
        collateral_token = c;
        crv = s;
        payEth = e;
    }

    receive() external payable {}

    function set(address user, uint256 debt, uint256 stable, uint256 coll, bool open) external {
        loans[user] = Loan(debt, stable, coll, open);
    }

    function liquidate(address user, uint256 min_x) external {
        Loan memory l = loans[user];
        require(l.open, "Not enough rekt");
        require(l.stable >= min_x, "Slippage");
        delete loans[user];
        if (l.stable < l.debt) Tok(crv).transferFrom(msg.sender, address(this), l.debt - l.stable);
        else if (l.stable > l.debt) Tok(crv).transfer(msg.sender, l.stable - l.debt);
        if (l.coll == 0) return;
        if (payEth) {
            (bool ok,) = msg.sender.call{value: l.coll}("");
            require(ok, "eth");
        } else {
            Tok(collateral_token).transfer(msg.sender, l.coll);
        }
    }
}

/// 決まった値段で替えるプール。cap より多くは受け取らない（売り残しを作る）。
contract Pool {
    address public token0;
    address public token1;
    uint256 public rate; // 出る量 = 入る量 × rate / 1e18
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
