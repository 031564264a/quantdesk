// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// テスト用。交換窓口（GSM：払う通貨 6 桁を渡すと、借金の通貨 18 桁を 1:1 で発行）と、量を受け取る側で決める swap のプール
interface IT {
    function transferFrom(address f, address to, uint256 a) external returns (bool);
    function transfer(address to, uint256 a) external returns (bool);
    function mint(address to, uint256 a) external;
    function balanceOf(address a) external view returns (uint256);
}

interface ICb {
    function uniswapV3SwapCallback(int256 a0, int256 a1, bytes calldata data) external;
}

contract MockGsm {
    IT immutable pay;
    IT immutable out;
    bool public frozen;

    constructor(address p, address o) {
        pay = IT(p);
        out = IT(o);
    }

    function setFrozen(bool b) external {
        frozen = b;
    }

    function sellAsset(uint256 a, address to) external returns (uint256, uint256) {
        require(!frozen, "frozen");
        pay.transferFrom(msg.sender, address(this), a);
        out.mint(to, a * 1e12);
        return (a, a * 1e12);
    }
}

contract MockExactOut {
    address public immutable token0;
    address public immutable token1;

    constructor(address a, address b) {
        (token0, token1) = a < b ? (a, b) : (b, a);
    }

    // 量は負の数（受け取る量）だけ。6 桁の通貨で払い、18 桁の通貨を渡す。値段は 1.001
    function swap(address to, bool zf, int256 amt, uint160, bytes calldata data) external returns (int256, int256) {
        require(amt < 0, "exact out only");
        uint256 o = uint256(-amt);
        uint256 need = o * 1001 / 1000 / 1e12 + 1;
        (address tin, address tout) = zf ? (token0, token1) : (token1, token0);
        IT(tout).transfer(to, o);
        uint256 b = IT(tin).balanceOf(address(this));
        (int256 a0, int256 a1) = zf ? (int256(need), amt) : (amt, int256(need));
        ICb(msg.sender).uniswapV3SwapCallback(a0, a1, data);
        require(IT(tin).balanceOf(address(this)) >= b + need, "IIA");
        return (a0, a1);
    }
}
