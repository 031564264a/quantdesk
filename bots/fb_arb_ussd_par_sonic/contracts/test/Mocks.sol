// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// tests/test_fb_arb_ussd_par_sonic.py が anvil に置く、にせの通貨・窓口・池。関数の名前・引数・お金の動く順番は本物（Sonic）と同じ。値段は x × y = k。本番では使わない。
contract Token {
    mapping(address => uint256) public balanceOf; // 枠 0（見つける試算の仮の残高を置く場所）
    mapping(address => mapping(address => uint256)) public allowance;
    uint256 public totalSupply;
    address public window;

    event Transfer(address indexed from, address indexed to, uint256 value);

    function setWindow(address w) external {
        window = w;
    }

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
        totalSupply += a;
        emit Transfer(address(0), to, a);
    }

    // 本物の USSD と同じ：窓口が焼く時も、持ち主の承認が要る
    function burnFrom(address f, uint256 a) external {
        require(msg.sender == window, "window");
        allowance[f][msg.sender] -= a;
        balanceOf[f] -= a;
        totalSupply -= a;
        emit Transfer(f, address(0), a);
    }

    function approve(address s, uint256 a) external returns (bool) {
        allowance[msg.sender][s] = a;
        return true;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        emit Transfer(msg.sender, to, a);
        return true;
    }

    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        allowance[f][msg.sender] -= a;
        balanceOf[f] -= a;
        balanceOf[to] += a;
        emit Transfer(f, to, a);
        return true;
    }
}

// USSD の窓口（ERC4626 の形）。1:1。手数料（1e18 = 100%）と停止はテストで変える
contract Window {
    Token public asset;
    Token public ussd;
    uint256 public fee;
    bool public stopped;

    event Deposit(address indexed caller, address indexed owner, uint256 assets, uint256 shares);
    event Withdraw(address indexed caller, address indexed receiver, address indexed owner, uint256 assets, uint256 shares);

    constructor(Token f, Token u) {
        (asset, ussd) = (f, u);
    }

    function set(uint256 f, bool s) external {
        (fee, stopped) = (f, s);
    }

    function redeem(uint256 shares, address to, address owner) external returns (uint256 a) {
        require(!stopped && msg.sender == owner);
        a = shares * (1e18 - fee) / 1e18;
        ussd.burnFrom(owner, shares);
        asset.transfer(to, a);
        emit Withdraw(msg.sender, to, owner, a, shares);
    }

    function deposit(uint256 assets, address to) external returns (uint256 s) {
        require(!stopped);
        asset.transferFrom(msg.sender, address(this), assets);
        s = assets * (1e18 - fee) / 1e18;
        ussd.mint(to, s);
        emit Deposit(msg.sender, to, assets, s);
    }
}

// Curve の 2 種の池：coins(0) = scUSD（6 桁）、coins(1) = frxUSD（18 桁）。1:1 から手数料 0.04%
contract Curve {
    Token[2] public coins;

    constructor(Token a, Token b) {
        (coins[0], coins[1]) = (a, b);
    }

    function exchange(int128 i, int128 j, uint256 dx, uint256 min) external returns (uint256 dy) {
        coins[uint128(i)].transferFrom(msg.sender, address(this), dx);
        dy = (i == 0 ? dx * 1e12 : dx / 1e12) * 9996 / 10000;
        require(dy >= min && dy > 0);
        coins[uint128(j)].transfer(msg.sender, dy);
    }
}

interface IBack {
    function uniswapV3SwapCallback(int256, int256, bytes calldata) external;
}

// v3 型の池：先に渡し、呼び返しの中で払わせ、足りなければ取り消す。手数料 0.01%。値段の限りに届いたら途中で止まる（cap）
contract V3 {
    Token public token0;
    Token public token1;
    bool locked;
    uint256 public cap = type(uint256).max; // 1 回に受け取る額の上限（途中で止まる池のまね）

    constructor(Token a, Token b) {
        (token0, token1) = address(a) < address(b) ? (a, b) : (b, a);
    }

    function setCap(uint256 c) external {
        cap = c;
    }

    function swap(address to, bool z, int256 amt, uint160 limit, bytes calldata data) external returns (int256, int256) {
        require(!locked && amt != 0 && limit > 4295128739 && limit < 1461446703485210103287273052203988822378723970342, "LOK/AS/SPL");
        locked = true;
        (Token tin, Token tout) = z ? (token0, token1) : (token1, token0);
        (uint256 x, uint256 y) = (tin.balanceOf(address(this)), tout.balanceOf(address(this)));
        uint256 dx;
        uint256 dy;
        if (amt > 0) {
            dx = uint256(amt) > cap ? cap : uint256(amt);
            uint256 n = dx * 9999 / 10000;
            dy = y * n / (x + n);
        } else {
            dy = uint256(-amt);
            dx = (x * dy / (y - dy) + 1) * 10000 / 9999 + 1;
        }
        tout.transfer(to, dy);
        (int256 a, int256 b) = z ? (int256(dx), -int256(dy)) : (-int256(dy), int256(dx));
        IBack(msg.sender).uniswapV3SwapCallback(a, b, data);
        require(tin.balanceOf(address(this)) >= x + dx, "IIA");
        locked = false;
        return (a, b);
    }
}

// Trader Joe の LB の池：先に送られた分（残高と控えの差）を交換する。手数料 0.1%
contract LB {
    Token public getTokenX;
    Token public getTokenY;
    uint256 rx;
    uint256 ry;

    constructor(Token x, Token y) {
        (getTokenX, getTokenY) = (x, y);
    }

    function sync() external {
        (rx, ry) = (getTokenX.balanceOf(address(this)), getTokenY.balanceOf(address(this)));
    }

    function swap(bool forY, address to) external returns (bytes32) {
        (Token tin, Token tout, uint256 x, uint256 y) = forY ? (getTokenX, getTokenY, rx, ry) : (getTokenY, getTokenX, ry, rx);
        uint256 n = tin.balanceOf(address(this)) - x;
        require(n > 0, "LBPair__InsufficientAmountIn");
        n = n * 999 / 1000;
        tout.transfer(to, y * n / (x + n));
        (rx, ry) = (getTokenX.balanceOf(address(this)), getTokenY.balanceOf(address(this)));
        return 0;
    }
}

contract Multicall {
    struct Call {
        address target;
        bytes callData;
    }

    struct Result {
        bool success;
        bytes returnData;
    }

    function getBlockNumber() external view returns (uint256) {
        return block.number;
    }

    function tryAggregate(bool need, Call[] calldata c) external returns (Result[] memory r) {
        r = new Result[](c.length);
        for (uint256 i; i < c.length; ++i) {
            (r[i].success, r[i].returnData) = c[i].target.call(c[i].callData);
            require(!need || r[i].success);
        }
    }
}
