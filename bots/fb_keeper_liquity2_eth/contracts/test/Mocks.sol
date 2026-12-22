// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
    }

    function approve(address s, uint256 a) external returns (bool) {
        allowance[msg.sender][s] = a;
        return true;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }

    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        allowance[f][msg.sender] -= a;
        balanceOf[f] -= a;
        balanceOf[to] += a;
        return true;
    }
}

/// Liquity v2 の TroveManager のまね：割れた Trove だけを閉じ、1 個 0.0375 WETH ＋ 担保の 0.5% を呼んだ人に払う。1 つも無ければ取り消す。
contract MockTM {
    Token public weth;
    Token public coll;
    uint256[] public ids;
    mapping(uint256 => uint256) public getTroveStatus; // 1 = 生きている、3 = 清算済み
    mapping(uint256 => uint256) public size;
    mapping(uint256 => bool) public broken;

    error NothingToLiquidate();

    event Liquidation(uint256, uint256, uint256, uint256, uint256, uint256, uint256, uint256, uint256, uint256);
    event TroveOperation(uint256 indexed _troveId, uint8 _operation, uint256, uint256, uint256, int256, uint256, int256);

    constructor(Token w, Token c) {
        weth = w;
        coll = c;
    }

    function put(uint256 id, uint256 c, bool b) external {
        if (getTroveStatus[id] == 0) ids.push(id);
        getTroveStatus[id] = 1;
        size[id] = c;
        broken[id] = b;
    }

    function getTroveIdsCount() external view returns (uint256) {
        return ids.length;
    }

    function getTroveFromTroveIdsArray(uint256 i) external view returns (uint256) {
        return ids[i];
    }

    function getCurrentICR(uint256 id, uint256 price) external view returns (uint256) {
        return broken[id] ? price : price * 2;
    }

    function batchLiquidateTroves(uint256[] calldata who) external {
        uint256 n;
        uint256 c;
        for (uint256 i; i < who.length; ++i) {
            uint256 id = who[i];
            if (getTroveStatus[id] != 1 || !broken[id]) continue;
            getTroveStatus[id] = 3;
            for (uint256 j; j < ids.length; ++j) {
                if (ids[j] == id) {
                    ids[j] = ids[ids.length - 1];
                    ids.pop();
                    break;
                }
            }
            ++n;
            c += size[id] / 200;
            emit TroveOperation(id, 5, 0, 0, 0, 0, 0, 0);
        }
        if (n == 0) revert NothingToLiquidate();
        emit Liquidation(0, 0, n * 0.0375 ether, c, 0, 0, 0, 0, 0, 0);
        weth.transfer(msg.sender, n * 0.0375 ether);
        coll.transfer(msg.sender, c);
    }
}

interface ICallback {
    function uniswapV3SwapCallback(int256, int256, bytes calldata) external;
}

/// Uniswap v3 のまね（token0 = 担保）。1 担保 = 1.2 WETH。cap を超える分は売れ残る。
contract MockPool {
    Token public coll;
    Token public weth;
    uint256 public cap = type(uint256).max;

    constructor(Token c, Token w) {
        coll = c;
        weth = w;
    }

    function setCap(uint256 c) external {
        cap = c;
    }

    function slot0() external pure returns (uint160, int24, uint16, uint16, uint16, uint8, bool) {
        return (uint160(1 << 96), 0, 0, 0, 0, 0, true);
    }

    function swap(address to, bool zeroForOne, int256 amount, uint160, bytes calldata data) external returns (int256, int256) {
        require(zeroForOne && amount > 0);
        uint256 a = uint256(amount) > cap ? cap : uint256(amount);
        uint256 out = a * 12 / 10;
        weth.transfer(to, out);
        uint256 b = coll.balanceOf(address(this));
        ICallback(msg.sender).uniswapV3SwapCallback(int256(a), -int256(out), data);
        require(coll.balanceOf(address(this)) >= b + a, "IIA");
        return (int256(a), -int256(out));
    }
}

contract Multicall {
    struct Call {
        address target;
        bytes data;
    }

    struct Res {
        bool ok;
        bytes data;
    }

    function tryAggregate(bool, Call[] calldata c) external returns (Res[] memory r) {
        r = new Res[](c.length);
        for (uint256 i; i < c.length; i++) (r[i].ok, r[i].data) = c[i].target.call(c[i].data);
    }
}
