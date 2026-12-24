// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// テスト用のまね（本番では使わない）。
contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    uint256 public totalSupply;

    function mint(address to, uint256 v) external {
        balanceOf[to] += v;
        totalSupply += v;
    }

    function burn(address who, uint256 v) external {
        balanceOf[who] -= v;
        totalSupply -= v;
    }

    function approve(address s, uint256 v) external returns (bool) {
        allowance[msg.sender][s] = v;
        return true;
    }

    function transfer(address to, uint256 v) external returns (bool) {
        balanceOf[msg.sender] -= v;
        balanceOf[to] += v;
        return true;
    }

    function transferFrom(address a, address to, uint256 v) external returns (bool) {
        if (allowance[a][msg.sender] != type(uint256).max) allowance[a][msg.sender] -= v;
        balanceOf[a] -= v;
        balanceOf[to] += v;
        return true;
    }
}

interface ICallback {
    function siloLiquidationCallback(address user, address[] calldata assets, uint256[] calldata got, uint256[] calldata owed, bytes calldata data) external;
}

// 本物の Silo v1 と同じ決まり：割れた借り手だけ、担保を先に全部渡し、コールバックの後に借金が残っていれば取り消す
contract MockSilo {
    error UserIsSolvent();
    error NotSolvent();

    address[] public list;
    mapping(address => Token[3]) public parts; // 担保・担保専用・借金の持分
    mapping(address => uint256[3]) public totals; // 預かり・担保専用の預かり・借金
    mapping(address => bool) public broken;

    event Borrow(address indexed asset, address indexed user, uint256 amount);
    event Liquidate(address indexed asset, address indexed user, uint256 shares, uint256 seized);

    function add(address a) external {
        list.push(a);
        parts[a] = [new Token(), new Token(), new Token()];
    }

    // 持分は額の半分（持分と額が違っても正しく返せることを確かめる）
    function put(address a, address user, uint256 coll, uint256 debt) external {
        parts[a][0].mint(user, coll / 2);
        parts[a][2].mint(user, debt / 2);
        totals[a][0] += coll;
        totals[a][2] += debt;
        if (debt > 0) emit Borrow(a, user, debt);
    }

    function set(address user, bool b) external {
        broken[user] = b;
    }

    function getAssets() external view returns (address[] memory) {
        return list;
    }

    function isSolvent(address user) external view returns (bool) {
        return !broken[user];
    }

    function assetStorage(address a) external view returns (address, address, address, uint256, uint256, uint256) {
        return (address(parts[a][0]), address(parts[a][1]), address(parts[a][2]), totals[a][0], totals[a][1], totals[a][2]);
    }

    function owed(address a, address user) public view returns (uint256) {
        uint256 s = parts[a][2].totalSupply();
        return s == 0 ? 0 : (parts[a][2].balanceOf(user) * totals[a][2] + s - 1) / s;
    }

    function repayFor(address a, address user, uint256 v) external {
        uint256 d = owed(a, user);
        require(v >= d, "partial");
        Token(a).transferFrom(msg.sender, address(this), d);
        parts[a][2].burn(user, parts[a][2].balanceOf(user));
        totals[a][2] -= d;
    }

    function flashLiquidate(address[] calldata users, bytes calldata data) external {
        address user = users[0];
        if (!broken[user]) revert UserIsSolvent();
        uint256[] memory got = new uint256[](list.length);
        for (uint256 i; i < list.length; ++i) {
            Token c = parts[list[i]][0];
            uint256 s = c.balanceOf(user);
            if (s == 0) continue;
            got[i] = s * totals[list[i]][0] / c.totalSupply();
            c.burn(user, s);
            totals[list[i]][0] -= got[i];
            Token(list[i]).transfer(msg.sender, got[i]);
            emit Liquidate(list[i], user, 0, got[i]);
        }
        ICallback(msg.sender).siloLiquidationCallback(user, list, got, new uint256[](list.length), data);
        for (uint256 i; i < list.length; ++i) if (parts[list[i]][2].balanceOf(user) != 0) revert NotSolvent();
        broken[user] = false;
    }
}

interface IPay {
    function uniswapV3SwapCallback(int256 a, int256 b, bytes calldata data) external;
}

// 値段の動かないプール：token0 1e18 個 = rate 個の token1
contract MockV3 {
    address public token0;
    address public token1;
    uint24 public fee;
    uint256 public rate;
    uint128 public liquidity = 1;

    constructor(address a, address b, uint24 f, uint256 r) {
        (token0, token1, fee, rate) = (a, b, f, r);
    }

    function setRate(uint256 r) external {
        rate = r;
    }

    function out(bool zero, uint256 x) public view returns (uint256) {
        x = x * (1e6 - fee) / 1e6;
        return zero ? x * rate / 1e18 : x * 1e18 / rate;
    }

    function swap(address to, bool zero, int256 amount, uint160, bytes calldata data) external returns (int256, int256) {
        uint256 x = uint256(amount);
        uint256 y = out(zero, x);
        Token(zero ? token1 : token0).transfer(to, y);
        (address tin, int256 a, int256 b) = zero ? (token0, amount, -int256(y)) : (token1, -int256(y), amount);
        uint256 before = Token(tin).balanceOf(address(this));
        IPay(msg.sender).uniswapV3SwapCallback(a, b, data);
        require(Token(tin).balanceOf(address(this)) == before + x, "IIA");
        return (a, b);
    }

    function poke(address bot) external {
        IPay(bot).uniswapV3SwapCallback(1, 0, "");
    }
}

contract MockFactory {
    mapping(address => mapping(address => mapping(uint24 => address))) public getPool;

    function add(MockV3 p) external {
        getPool[p.token0()][p.token1()][p.fee()] = address(p);
        getPool[p.token1()][p.token0()][p.fee()] = address(p);
    }

    function quoteExactInput(bytes calldata path, uint256 x) external view returns (uint256) {
        for (uint256 i; i + 43 <= path.length; i += 23) {
            (MockV3 p, bool zero) = _hop(path, i, false);
            x = p.out(zero, x);
        }
        return x;
    }

    function quoteExactOutput(bytes calldata path, uint256 y) external view returns (uint256) {
        for (uint256 i; i + 43 <= path.length; i += 23) {
            (MockV3 p, bool zero) = _hop(path, i, true);
            uint256 x = zero ? y * 1e18 / p.rate() : y * p.rate() / 1e18;
            y = x * 1e6 / (1e6 - p.fee()) + 2;
        }
        return y;
    }

    function _hop(bytes calldata path, uint256 i, bool back) private view returns (MockV3 p, bool zero) {
        address a = address(bytes20(path[i:i + 20]));
        address b = address(bytes20(path[i + 23:i + 43]));
        p = MockV3(getPool[a][b][uint24(bytes3(path[i + 20:i + 23]))]);
        zero = p.token0() == (back ? b : a);
    }
}

contract MockPrice {
    function slot0() external pure returns (uint160, int24, uint16, uint16, uint16, uint8, bool) {
        return (2045662359789070170858019092903532, 0, 0, 0, 0, 0, true); // 1 WETH = 1500 USDC（token0 = USDC）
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

    function tryAggregate(bool, Call[] calldata calls) external returns (Result[] memory out) {
        out = new Result[](calls.length);
        for (uint256 i; i < calls.length; ++i) (out[i].ok, out[i].ret) = calls[i].target.call(calls[i].data);
    }
}
