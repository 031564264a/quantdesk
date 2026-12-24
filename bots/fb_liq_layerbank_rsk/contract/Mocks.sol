// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// テストだけで使う偽物（tests/test_fb_liq_layerbank_rsk.py が本物の番地に anvil_setCode で置く）。
interface ICallback {
    function uniswapV3SwapCallback(int256, int256, bytes calldata) external;
}

contract LToken {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
    }

    function burn(address f, uint256 a) external {
        balanceOf[f] -= a;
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

/// 値段が動かないプール（t1 の最小単位 ÷ t0 の最小単位 ＝ num/den）。片側が尽きると途中までしか約定しない。手数料 0.3%
contract LPool {
    LToken t0;
    LToken t1;
    uint256 num;
    uint256 den;

    function init(address a, address b, uint256 n, uint256 d) external {
        (t0, t1, num, den) = (LToken(a), LToken(b), n, d);
    }

    function swap(address to, bool z, int256 amt, uint160, bytes calldata d) external returns (int256 a0, int256 a1) {
        require(amt < 0, "exact out only");
        (LToken tin, LToken tout) = z ? (t0, t1) : (t1, t0);
        uint256 cap = tout.balanceOf(address(this));
        uint256 o = uint256(-amt) > cap ? cap : uint256(-amt);
        uint256 i = (z ? o * den / num : o * num / den) * 1000 / 997 + 1;
        tout.transfer(to, o);
        uint256 b = tin.balanceOf(address(this));
        (a0, a1) = z ? (int256(i), -int256(o)) : (-int256(o), int256(i));
        ICallback(msg.sender).uniswapV3SwapCallback(a0, a1, d);
        require(tin.balanceOf(address(this)) >= b + i, "IIA");
    }
}

/// 清算：借金の半分まで（超えた分は受け取らない）。担保は上乗せ 15%。担保の価格は btc ドル
contract LLend {
    LToken w;
    uint256 btc;
    bool healthy;
    mapping(address => address) vdebt;
    mapping(address => uint256) unit;

    function init(address w_, uint256 btc_, bool healthy_) external {
        (w, btc, healthy) = (LToken(w_), btc_, healthy_);
    }

    function reserve(address debt, address v, uint256 u) external {
        (vdebt[debt], unit[debt]) = (v, u);
    }

    function liquidationCall(address c, address debt, address user, uint256 amount, bool) external {
        require(!healthy, "45");
        require(c == address(w), "46");
        LToken v = LToken(vdebt[debt]);
        uint256 half = v.balanceOf(user) / 2;
        if (amount > half) amount = half;
        v.burn(user, amount);
        LToken(debt).transferFrom(msg.sender, address(this), amount);
        w.transfer(msg.sender, amount * 1e18 / unit[debt] * 115 / 100 / btc);
    }
}
