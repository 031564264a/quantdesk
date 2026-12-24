// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// tests/test_fb_liq_fluid_base.py 用の偽物。本番では使わない。
contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    function mint(address a, uint256 x) external { balanceOf[a] += x; }

    function approve(address s, uint256 x) external returns (bool) { allowance[msg.sender][s] = x; return true; }

    function transfer(address to, uint256 x) external returns (bool) { balanceOf[msg.sender] -= x; balanceOf[to] += x; return true; }

    function transferFrom(address f, address to, uint256 x) external returns (bool) {
        allowance[f][msg.sender] -= x;
        balanceOf[f] -= x;
        balanceOf[to] += x;
        return true;
    }

    function deposit() external payable { balanceOf[msg.sender] += msg.value; }

    function withdraw(uint256 x) external {
        balanceOf[msg.sender] -= x;
        (bool ok,) = msg.sender.call{value: x}("");
        require(ok);
    }

    receive() external payable {}
}

interface ICb {
    function onMorphoFlashLoan(uint256, bytes calldata) external;
    function uniswapV3SwapCallback(int256, int256, bytes calldata) external;
}

contract Morpho {
    function flashLoan(address t, uint256 x, bytes calldata d) external {
        Token(payable(t)).transfer(msg.sender, x);
        ICb(msg.sender).onMorphoFlashLoan(x, d);
        Token(payable(t)).transferFrom(msg.sender, address(this), x);
    }

    // 誰かが勝手にコールバックを呼ぶ形
    function poke(address bot, bytes calldata d) external { ICb(bot).onMorphoFlashLoan(1, d); }
}

/// 決まった比で替える v3 型のプール。outPerIn は 1e18 が 1 倍（最小単位どうし）。
contract Pool {
    address public token0;
    address public token1;
    mapping(address => uint256) public rate;

    constructor(address a, address b, uint256 rateA, uint256 rateB) {
        (token0, token1) = a < b ? (a, b) : (b, a);
        rate[a] = rateA;
        rate[b] = rateB;
    }

    function swap(address to, bool z, int256 x, uint160, bytes calldata d) external returns (int256, int256) {
        (address i, address o) = z ? (token0, token1) : (token1, token0);
        uint256 out = uint256(x) * rate[i] / 1e18;
        uint256 b0 = Token(payable(i)).balanceOf(address(this));
        Token(payable(o)).transfer(to, out);
        (int256 a0, int256 a1) = z ? (x, -int256(out)) : (-int256(out), x);
        ICb(msg.sender).uniswapV3SwapCallback(a0, a1, d);
        require(Token(payable(i)).balanceOf(address(this)) >= b0 + uint256(x), "IIA");
        return (a0, a1);
    }
}

/// Fluid の金庫。取れる額（debt・col）と、頼んだ額より少なく引き取る端数（short_）を決めておける。
contract Vault {
    error FluidLiquidateResult(uint256 col, uint256 debt);

    uint256 public slot0; // 146〜209 ビットが借金の合計
    address constant NATIVE = 0xEeeeeEeeeEeEeeEeEeEeeEEEeeeeEeeeeeeeEEeE;
    address debtT;
    address colT;
    uint256 debt;
    uint256 col;
    uint256 short_;
    uint8 dCol;
    uint8 dDebt;

    constructor(address c, address d, uint8 dc, uint8 dd) payable { (colT, debtT, dCol, dDebt) = (c, d, dc, dd); }

    function set(uint256 c, uint256 d, uint256 s, uint256 total) external {
        (col, debt, short_) = (c, d, s);
        uint256 e;
        uint256 m = total;
        while (m >= 1 << 56) { m >>= 1; e++; }
        slot0 = (m << 8 | e) << 146;
    }

    function constantsView() external view returns (address, address, address, address, address, address, uint8, uint8) {
        return (address(0), address(0), address(0), address(0), colT, debtT, dCol, dDebt);
    }

    function liquidate(uint256 x, uint256, address to, bool) external payable returns (uint256 d, uint256 c) {
        d = x < debt ? x : debt;
        require(d > 0, "none");
        c = col * d / debt;
        d -= short_;
        if (to == 0x000000000000000000000000000000000000dEaD) revert FluidLiquidateResult(c, d);
        uint256 bm = slot0 >> 146 & type(uint64).max;
        uint256 total = (bm >> 8) << (bm & 255);
        total -= d; // 足りないと桁あふれで断る（本物と同じ）
        debt -= d;
        col -= c;
        if (debtT == NATIVE) {
            (bool ok,) = msg.sender.call{value: msg.value - d}("");
            require(ok);
        } else {
            Token(payable(debtT)).transferFrom(msg.sender, address(this), d);
        }
        if (colT == NATIVE) {
            (bool ok,) = to.call{value: c}("");
            require(ok);
        } else {
            Token(payable(colT)).transfer(to, c);
        }
    }
}

contract Factory {
    address[] v;

    function add(address a) external { v.push(a); }

    function totalVaults() external view returns (uint256) { return v.length; }

    function getVaultAddress(uint256 i) external view returns (address) { return v[i - 1]; }
}

contract OtherType {
    function TYPE() external pure returns (uint256) { return 20000; }
}

contract V3Factory {
    mapping(bytes32 => address) p;

    function set(address a, address b, uint24 f, address x) external { p[keccak256(abi.encode(a, b, f))] = x; p[keccak256(abi.encode(b, a, f))] = x; }

    function getPool(address a, address b, uint24 f) public view returns (address) { return p[keccak256(abi.encode(a, b, f))]; }

    // QuoterV2 の代わり。道をたどって同じ比で計算する
    function quoteExactInput(bytes memory path, uint256 x) external view returns (uint256) {
        uint256 i = 0;
        while (i + 43 <= path.length) {
            address a;
            address b;
            uint24 f;
            assembly {
                a := shr(96, mload(add(add(path, 32), i)))
                f := shr(232, mload(add(add(path, 52), i)))
                b := shr(96, mload(add(add(path, 55), i)))
            }
            address q = getPool(a, b, f);
            require(q != address(0), "no pool");
            x = x * Pool(q).rate(a) / 1e18;
            i += 23;
        }
        return x;
    }
}

contract Price {
    uint160 p;

    constructor(uint160 x) { p = x; }

    function slot0() external view returns (uint160, int24, uint16, uint16, uint16, uint8, bool) { return (p, 0, 0, 0, 0, 0, true); }
}

contract Multicall {
    struct Call { address target; bool allowFailure; bytes callData; }

    struct Result { bool success; bytes returnData; }

    function aggregate3(Call[] calldata c) external payable returns (Result[] memory r) {
        r = new Result[](c.length);
        for (uint256 i; i < c.length; i++) (r[i].success, r[i].returnData) = c[i].target.call(c[i].callData);
    }
}

/// Slipstream の工場：手数料の代わりに tickSpacing（int24）で引く
contract SlipFactory is V3Factory {
    function getPool(address a, address b, int24 t) external view returns (address) { return getPool(a, b, uint24(t)); }
}

/// Fluid DEX：1 対 1 の交換。0x…dEaD あては、受け取る量を書いた取り消し。
contract FluidDex {
    address public t0;
    address public t1;

    error FluidDexSwapResult(uint256 amountOut);

    constructor(address a, address b) { (t0, t1) = a < b ? (a, b) : (b, a); }

    function constantsView() external view returns (uint256[18] memory r) {
        r[9] = uint256(uint160(t0));
        r[10] = uint256(uint160(t1));
    }

    function swapIn(bool z, uint256 x, uint256 min, address to) external payable returns (uint256) {
        if (to == address(0xdEaD)) revert FluidDexSwapResult(x);
        require(x >= min);
        require(Token(payable(z ? t0 : t1)).transferFrom(msg.sender, address(this), x));
        require(Token(payable(z ? t1 : t0)).transfer(to, x));
        return x;
    }
}

contract DexFactory {
    address[] internal d;

    function add(address a) external { d.push(a); }

    function totalDexes() external view returns (uint256) { return d.length; }

    function getDexAddress(uint256 i) external view returns (address) { return d[i - 1]; }
}

/// 借金が 2 通貨の配合の金庫と、その交換所をまとめた偽物。1 持ち分（1e18）を返すのに per0・per1 が要る。
contract VaultT3 {
    error FluidLiquidateResult(uint256 col, uint256 debt);
    error FluidDexPerfectLiquidityOutput(uint256 token0Amt, uint256 token1Amt);

    uint256 public slot0;
    address constant NATIVE = 0xEeeeeEeeeEeEeeEeEeEeeEEEeeeeEeeeeeeeEEeE;
    address colT;
    address t0;
    address t1;
    uint256 col;
    uint256 debt;
    uint256 per0;
    uint256 per1;
    uint256 extra; // 見積もりの後に比が動いた分

    constructor(address c, address a, address b) payable { (colT, t0, t1) = (c, a, b); }

    function TYPE() external pure returns (uint256) { return 30000; }

    function set(uint256 c, uint256 d, uint256 p0, uint256 p1, uint256 x) external {
        (col, debt, per0, per1, extra) = (c, d, p0, p1, x);
        slot0 = (((d * 10) >> 40) << 8 | 40) << 146;
    }

    function constantsView() external view returns (uint256[18] memory r) {
        r[7] = uint256(uint160(address(this)));
        r[8] = uint256(uint160(colT));
        r[10] = uint256(uint160(t0));
        r[11] = uint256(uint160(t1));
    }

    function paybackPerfect(uint256 s, uint256, uint256, bool est) external view returns (uint256, uint256) {
        require(est);
        revert FluidDexPerfectLiquidityOutput(s * per0 / 1e18, s * per1 / 1e18);
    }

    function liquidatePerfect(uint256 s, uint256 m0, uint256 m1, uint256, address to, bool) external payable returns (uint256, uint256, uint256, uint256) {
        uint256 d = s < debt ? s : debt;
        require(d > 0, "none");
        uint256 c = col * d / debt;
        if (to == 0x000000000000000000000000000000000000dEaD) revert FluidLiquidateResult(c, d);
        uint256 a0 = d * per0 / 1e18;
        uint256 a1 = d * per1 / 1e18 + extra;
        require(a0 <= m0 * d / 1e18 && a1 <= m1 * d / 1e18, "max");
        debt -= d;
        col -= c;
        Token(payable(t0)).transferFrom(msg.sender, address(this), a0);
        Token(payable(t1)).transferFrom(msg.sender, address(this), a1);
        if (colT == NATIVE) {
            (bool ok,) = to.call{value: c}("");
            require(ok);
        } else {
            Token(payable(colT)).transfer(to, c);
        }
        return (d, a0, a1, c);
    }
}
