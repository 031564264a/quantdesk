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

/// Enosys の TroveManager のまね：割れた Trove だけを閉じ、1 個 0.1 WFLR ＋ 担保の 0.5% を呼んだ人に払う。1 つも無ければ取り消す。
contract MockTM {
    Token public wflr;
    Token public coll;
    uint256[] public ids;
    mapping(uint256 => uint256) public getTroveStatus; // 1 = 生きている、3 = 清算済み
    mapping(uint256 => uint256) public size;
    mapping(uint256 => bool) public broken;

    error NothingToLiquidate();

    event Liquidation(uint256, uint256, uint256, uint256, uint256, uint256, uint256, uint256, uint256, uint256);
    event TroveOperation(uint256 indexed _troveId, uint8 _operation, uint256, uint256, uint256, int256, uint256, int256);

    constructor(Token w, Token c) {
        wflr = w;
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
        emit Liquidation(0, 0, n * 0.1 ether, c, 0, 0, 0, 0, 0, 0);
        wflr.transfer(msg.sender, n * 0.1 ether);
        coll.transfer(msg.sender, c);
    }
}

interface ICallback {
    function algebraSwapCallback(int256, int256, bytes calldata) external;
    function enosysdexV3SwapCallback(int256, int256, bytes calldata) external;
}

contract MockFeed {
    function fetchPrice() external pure returns (uint256, bool) {
        return (1 ether, false);
    }
}

/// Algebra・Enosys のプールのまね。1 token0 = num/den token1。cap を超える分は売れ残る。
contract MockPool {
    Token public token0;
    Token public token1;
    uint256 public num;
    uint256 public den;
    bool public enosys;
    uint256 public cap = type(uint256).max;

    constructor(Token a, Token b, uint256 n, uint256 d, bool e) {
        (token0, token1, num, den, enosys) = (a, b, n, d, e);
    }

    function setCap(uint256 c) external {
        cap = c;
    }

    function setNum(uint256 n) external {
        num = n;
    }

    function swap(address to, bool zeroForOne, int256 amount, uint160 limit, bytes calldata data) external returns (int256 x, int256 y) {
        require(amount > 0 && (zeroForOne ? limit == 4295128740 : limit == 1461446703485210103287273052203988822378723970341));
        uint256 a = uint256(amount) > cap ? cap : uint256(amount);
        uint256 out = zeroForOne ? a * num / den : a * den / num;
        (Token tin, Token tout) = zeroForOne ? (token0, token1) : (token1, token0);
        tout.transfer(to, out);
        uint256 b = tin.balanceOf(address(this));
        (x, y) = zeroForOne ? (int256(a), -int256(out)) : (-int256(out), int256(a));
        if (enosys) ICallback(msg.sender).enosysdexV3SwapCallback(x, y, data);
        else ICallback(msg.sender).algebraSwapCallback(x, y, data);
        require(tin.balanceOf(address(this)) >= b + a, "IIA");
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
