// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// テストだけで使う偽物（tests/test_fb_arb_moc_rsk.py が本物の番地に anvil_setCode で置く）。
interface ICallback {
    function uniswapV3SwapCallback(int256, int256, bytes calldata) external;
}

contract MToken {
    mapping(address => uint256) public balanceOf;

    receive() external payable {}

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
    }

    function burn(address f, uint256 a) external {
        balanceOf[f] -= a;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        return true;
    }

    function deposit() external payable {
        balanceOf[msg.sender] += msg.value;
    }

    function withdraw(uint256 a) external {
        balanceOf[msg.sender] -= a;
        payable(msg.sender).transfer(a);
    }
}

/// 値段が動かないプール。片側が尽きると、本物と同じく途中までしか約定しない。手数料 0.3%
contract MPool {
    MToken t0;
    MToken t1;
    uint160 sq;

    function init(address a, address b, uint160 s) external {
        t0 = MToken(payable(a));
        t1 = MToken(payable(b));
        sq = s;
    }

    function slot0() external view returns (uint160, int24, uint16, uint16, uint16, uint8, bool) {
        return (sq, 0, 0, 0, 0, 0, true);
    }

    function _x(uint256 a, bool zero) private view returns (uint256) {
        return zero ? (a * sq >> 96) * sq >> 96 : ((a << 96) / sq << 96) / sq;
    }

    function swap(address to, bool z, int256 amt, uint160, bytes calldata d) external returns (int256 a0, int256 a1) {
        (MToken tin, MToken tout) = z ? (t0, t1) : (t1, t0);
        uint256 cap = tout.balanceOf(address(this));
        uint256 i;
        uint256 o;
        if (amt > 0) {
            i = uint256(amt);
            o = _x(i * 997 / 1000, z);
            if (o > cap) (i, o) = (i * cap / o, cap);
        } else {
            o = uint256(-amt) > cap ? cap : uint256(-amt);
            i = _x(o, !z) * 1000 / 997 + 1;
        }
        tout.transfer(to, o);
        uint256 b = tin.balanceOf(address(this));
        (a0, a1) = z ? (int256(i), -int256(o)) : (-int256(o), int256(i));
        ICallback(msg.sender).uniswapV3SwapCallback(a0, a1, d);
        require(tin.balanceOf(address(this)) >= b + i, "IIA");
    }
}

/// 定価の発行・償還（手数料 0.15%）。値段の読み取りの契約も兼ねる
contract MMoc {
    MToken doc;
    uint256 public getBitcoinPrice;
    uint256 public docTotalSupply;

    receive() external payable {}

    function init(address d, uint256 p) external {
        doc = MToken(payable(d));
        getBitcoinPrice = p;
        docTotalSupply = 1e24;
    }

    function mintDocVendors(uint256 b, address payable) external payable {
        uint256 cost = b + b * 15 / 10000;
        require(msg.value >= cost, "amount is not enough");
        doc.mint(msg.sender, b * getBitcoinPrice / 1e18);
        payable(msg.sender).transfer(msg.value - cost);
    }

    function redeemFreeDocVendors(uint256 a, address payable) external {
        doc.burn(msg.sender, a);
        uint256 b = a * 1e18 / getBitcoinPrice;
        payable(msg.sender).transfer(b - b * 15 / 10000);
    }
}

contract MMulti {
    struct C {
        address t;
        bytes d;
    }

    struct R {
        bool ok;
        bytes r;
    }

    function tryAggregate(bool, C[] calldata c) external returns (R[] memory r) {
        r = new R[](c.length);
        for (uint256 i = 0; i < c.length; i++) (r[i].ok, r[i].r) = c[i].t.call(c[i].d);
    }
}
