// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// テスト用のまね（本番では使わない）。tests/test_fb_keeper_thusd_eth.py が anvil の、設定に書いてある実際の番地に置く。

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

contract Feed {
    uint256 public price;

    function set(uint256 p) external {
        price = p;
    }

    function fetchPrice() external view returns (uint256) {
        return price;
    }
}

// Liquity v1 型の TroveManager のうち、単位が使う所だけ。報酬は「担保の 0.5% ＋ 200 thUSD」
contract Troves {
    struct T {
        uint256 debt;
        uint256 coll;
    }

    address public feed;
    address public stable;
    address public collToken;
    address[] public TroveOwners;
    mapping(address => T) public troves;

    function init(address f, address s, address c) external {
        feed = f;
        stable = s;
        collToken = c;
        delete TroveOwners;
    }

    function open(address who, uint256 debt, uint256 coll) external {
        TroveOwners.push(who);
        troves[who] = T(debt, coll);
    }

    function getTroveOwnersCount() external view returns (uint256) {
        return TroveOwners.length;
    }

    function getEntireDebtAndColl(address who) external view returns (uint256, uint256, uint256, uint256) {
        return (troves[who].debt, troves[who].coll, 0, 0);
    }

    function getTCR(uint256 price) external view returns (uint256) {
        uint256 d;
        uint256 c;
        for (uint256 i; i < TroveOwners.length; ++i) {
            d += troves[TroveOwners[i]].debt;
            c += troves[TroveOwners[i]].coll;
        }
        return d == 0 ? type(uint256).max : c * price / d;
    }

    function liquidate(address who) external {
        T memory t = troves[who];
        uint256 price = Feed(feed).fetchPrice();
        require(t.debt > 0 && t.coll * price / t.debt < 1.1e18, "TroveManager: nothing to liquidate");
        delete troves[who];
        for (uint256 i; i < TroveOwners.length; ++i) {
            if (TroveOwners[i] == who) {
                TroveOwners[i] = TroveOwners[TroveOwners.length - 1];
                TroveOwners.pop();
                break;
            }
        }
        Token(stable).mint(msg.sender, 200e18);
        Token(collToken).mint(msg.sender, t.coll / 200);
    }
}

interface ISwapBack {
    function uniswapV3SwapCallback(int256 a0, int256 a1, bytes calldata data) external;
}

// 売り場：Curve の exchange と Uniswap v3 の swap の両方の顔。出す額 ＝ 入る額 × num / den
contract Venue {
    address public token0;
    address public token1;
    uint256 public num;
    uint256 public den;
    int128 public sellIndex;      // Curve の顔：token0 を売る時の i

    function set(address a, address b, uint256 n, uint256 d, int128 i) external {
        token0 = a;
        token1 = b;
        num = n;
        den = d;
        sellIndex = i;
    }

    function exchange(int128 i, int128 j, uint256 dx, uint256 minOut) external returns (uint256 out) {
        require(i == sellIndex && j == 1 - i, "bad index");
        Token(token0).transferFrom(msg.sender, address(this), dx);
        out = dx * num / den;
        require(out >= minOut, "slippage");
        Token(token1).mint(msg.sender, out);
    }

    function swap(address to, bool zeroForOne, int256 amount, uint160, bytes calldata data) external returns (int256, int256) {
        require(zeroForOne && amount > 0, "bad swap");
        uint256 out = uint256(amount) * num / den;
        Token(token1).mint(to, out);
        uint256 b = Token(token0).balanceOf(address(this));
        ISwapBack(msg.sender).uniswapV3SwapCallback(amount, -int256(out), data);
        require(Token(token0).balanceOf(address(this)) >= b + uint256(amount), "not paid");
        return (amount, -int256(out));
    }

    // 値段の読み取り用（slot0 の 1 語目だけ使う）
    uint160 public sqrtP;

    function setSqrt(uint160 s) external {
        sqrtP = s;
    }

    function slot0() external view returns (uint160, int24, uint16, uint16, uint16, uint8, bool) {
        return (sqrtP, 0, 0, 0, 0, 0, true);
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

    function tryAggregate(bool, Call[] calldata calls) external returns (Result[] memory out) {
        out = new Result[](calls.length);
        for (uint256 i; i < calls.length; ++i) (out[i].success, out[i].returnData) = calls[i].target.call(calls[i].callData);
    }
}
