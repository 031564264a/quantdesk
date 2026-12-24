// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// tests/test_fb_keeper_liquity_forks.py が anvil の実際の番地に置く（anvil_setCode）、Liquity 型の貸し借りと売り場のまね。本番では使わない。
contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    address public under;
    function setUnder(address u) external { under = u; }
    function mint(address to, uint256 a) external { balanceOf[to] += a; }
    function approve(address s, uint256 a) external returns (bool) { allowance[msg.sender][s] = a; return true; }
    function transfer(address to, uint256 a) external returns (bool) { balanceOf[msg.sender] -= a; balanceOf[to] += a; return true; }
    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        allowance[f][msg.sender] -= a;
        balanceOf[f] -= a;
        balanceOf[to] += a;
        return true;
    }
    function withdraw(uint256 a) external { balanceOf[msg.sender] -= a; Token(under).mint(msg.sender, a); }      // 包みをほどく
}

contract Feed {
    uint256 public fetchPrice;
    function lastGoodPrice() external view returns (uint256) { return fetchPrice; }
    function set(uint256 p) external { fetchPrice = p; }
}

contract Troves {
    error NothingToLiquidate();
    event Liquidation(uint256 a, uint256 b, uint256 c, uint256 d);
    uint256[] ids;
    mapping(uint256 => uint256) icr;
    mapping(uint256 => uint256) status;
    uint256 mcr;
    address gasTok;
    address coll;
    uint256 gasAmt;
    uint256 collAmt;
    function set(uint256 m, address g, uint256 ga, address c, uint256 ca) external { delete ids; mcr = m; gasTok = g; gasAmt = ga; coll = c; collAmt = ca; }
    function open(uint256 id, uint256 r) external { ids.push(id); icr[id] = r; status[id] = 1; }
    function getTroveIdsCount() external view returns (uint256) { return ids.length; }
    function getTroveOwnersCount() external view returns (uint256) { return ids.length; }
    function getTroveFromTroveIdsArray(uint256 i) external view returns (uint256) { return ids[i]; }
    function TroveOwners(uint256 i) external view returns (address) { return address(uint160(ids[i])); }
    function getTroveStatus(uint256 i) external view returns (uint256) { return status[i]; }
    function getTroveStatus(address a) external view returns (uint256) { return status[uint160(a)]; }
    function getCurrentICR(uint256 i, uint256) external view returns (uint256) { return icr[i]; }
    function getCurrentICR(address a, uint256) external view returns (uint256) { return icr[uint160(a)]; }
    function batchLiquidateTroves(uint256[] calldata x) external { if (_liq(x) == 0) revert NothingToLiquidate(); }
    function batchLiquidateTroves(address[] calldata x) external {
        uint256[] memory y = new uint256[](x.length);
        for (uint256 i; i < x.length; i++) y[i] = uint160(x[i]);
        require(_liq(y) > 0, "TroveManager: nothing to liquidate");
    }
    function _liq(uint256[] memory x) private returns (uint256 n) {
        for (uint256 i; i < x.length; i++) {
            if (status[x[i]] != 1 || icr[x[i]] >= mcr || ids.length < 2) continue;
            status[x[i]] = 3;
            for (uint256 j; j < ids.length; j++) if (ids[j] == x[i]) { ids[j] = ids[ids.length - 1]; ids.pop(); break; }
            Token(gasTok).mint(msg.sender, gasAmt);
            Token(coll).mint(msg.sender, collAmt);
            n++;
        }
        if (n > 0) emit Liquidation(n, 0, 0, 0);
    }
}

interface ISwapper { function uniswapV3SwapCallback(int256, int256, bytes calldata) external; }

// 1 対 1 から 1% 引いて替える売り場。Uniswap v3 型のプール・v2 型のルーター・SyncSwap 型のプールの入口を全部持つ
contract Venue {
    address public token0;
    address public token1;
    function set(address a, address b) external { token0 = a; token1 = b; }
    function swap(address to, bool zeroForOne, int256 x, uint160, bytes calldata data) external returns (int256, int256) {
        require(x > 0, "exact in only");
        (address i, address o) = zeroForOne ? (token0, token1) : (token1, token0);
        Token(o).mint(to, uint256(x) * 99 / 100);
        uint256 b = Token(i).balanceOf(address(this));
        ISwapper(msg.sender).uniswapV3SwapCallback(zeroForOne ? x : -x, zeroForOne ? -x : x, data);
        require(Token(i).balanceOf(address(this)) >= b + uint256(x), "IIA");
        return (0, 0);
    }
    function swapExactTokensForTokens(uint256 x, uint256 low, address[] calldata path, address to, uint256 end) external {
        require(x > 0 && end >= block.timestamp && x >= low, "INSUFFICIENT_INPUT_AMOUNT");
        Token(path[0]).transferFrom(msg.sender, address(this), x);
        Token(path[path.length - 1]).mint(to, x * 99 / 100);
    }
    uint256 seen;
    function swap(bytes calldata d, address, address, bytes calldata) external {
        (address i, address to, uint8 mode) = abi.decode(d, (address, address, uint8));
        require(mode == 2, "native");
        uint256 x = Token(i).balanceOf(address(this)) - seen;
        require(x > 0, "no input");
        seen += x;
        Token(i == token0 ? token1 : token0).mint(to, x * 99 / 100);
    }
}

contract Multicall {
    struct Call { address target; bytes callData; }
    struct Result { bool success; bytes returnData; }
    function tryAggregate(bool must, Call[] calldata c) external returns (Result[] memory r) {
        r = new Result[](c.length);
        for (uint256 i; i < c.length; i++) {
            (r[i].success, r[i].returnData) = c[i].target.call(c[i].callData);
            require(!must || r[i].success);
        }
    }
}
