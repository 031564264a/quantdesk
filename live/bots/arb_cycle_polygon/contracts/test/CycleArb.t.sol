// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

import {CycleArb, Hop} from "../src/CycleArb.sol";

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    bool public noReturn;

    constructor(bool noReturn_) {
        noReturn = noReturn_;
    }

    function mint(address to, uint256 a) external {
        balanceOf[to] += a;
    }

    function transfer(address to, uint256 a) external returns (bool) {
        require(balanceOf[msg.sender] >= a, "bal");
        balanceOf[msg.sender] -= a;
        balanceOf[to] += a;
        if (noReturn) assembly { return(0, 0) }
        return true;
    }

    function transferFrom(address f, address to, uint256 a) external returns (bool) {
        require(allowance[f][msg.sender] >= a, "allow");
        require(balanceOf[f] >= a, "bal");
        allowance[f][msg.sender] -= a;
        balanceOf[f] -= a;
        balanceOf[to] += a;
        if (noReturn) assembly { return(0, 0) }
        return true;
    }

    function approve(address s, uint256 a) external returns (bool) {
        if (noReturn) require(a == 0 || allowance[msg.sender][s] == 0, "usdt-approve");
        allowance[msg.sender][s] = a;
        if (noReturn) assembly { return(0, 0) }
        return true;
    }
}

library SafeCall {
    function t(address token, address to, uint256 a) internal {
        (bool ok,) = token.call(abi.encodeWithSelector(0xa9059cbb, to, a));
        require(ok, "transfer");
    }

    function tf(address token, address f, address to, uint256 a) internal {
        (bool ok,) = token.call(abi.encodeWithSelector(0x23b872dd, f, to, a));
        require(ok, "transferFrom");
    }
}

interface ICLCallback {
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata data) external;
}

/// 集中流動性プールのまね：rateNum/rateDen で替え、先に送ってから callback で払わせる（実物と同じ順番）。
contract MockCLPool {
    address public token0;
    address public token1;
    uint256 public rateNum;
    uint256 public rateDen;

    constructor(address a, address b, uint256 n, uint256 d) {
        (token0, token1) = a < b ? (a, b) : (b, a);
        rateNum = n;
        rateDen = d;
    }

    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160, bytes calldata data)
        external
        returns (int256 a0, int256 a1)
    {
        uint256 inAmt = uint256(amountSpecified);
        uint256 out = inAmt * rateNum / rateDen;
        (address tin, address tout) = zeroForOne ? (token0, token1) : (token1, token0);
        SafeCall.t(tout, recipient, out);
        uint256 b = Token(tin).balanceOf(address(this));
        (a0, a1) = zeroForOne ? (int256(inAmt), -int256(out)) : (-int256(out), int256(inAmt));
        ICLCallback(msg.sender).uniswapV3SwapCallback(a0, a1, data);
        require(Token(tin).balanceOf(address(this)) >= b + inAmt, "IIA");
    }
}


interface IFlashReceiver {
    function executeOperation(address asset, uint256 amount, uint256 premium, address initiator, bytes calldata params)
        external
        returns (bool);
}

/// Aave v3 の flashLoanSimple のまね（手数料 5bp、返済は transferFrom）
contract MockAave {
    function flashLoanSimple(address receiver, address asset, uint256 amount, bytes calldata params, uint16) external {
        uint256 premium = amount * 5 / 10000;
        SafeCall.t(asset, receiver, amount);
        require(IFlashReceiver(receiver).executeOperation(asset, amount, premium, msg.sender, params), "op");
        SafeCall.tf(asset, receiver, address(this), amount + premium);
    }
}

/// Uniswap v2 のペアのまね（0.3%、定数積の確認つき）
contract MockPair {
    address public token0;
    address public token1;
    uint112 r0;
    uint112 r1;

    constructor(address a, address b) {
        (token0, token1) = a < b ? (a, b) : (b, a);
    }

    function sync() external {
        r0 = uint112(Token(token0).balanceOf(address(this)));
        r1 = uint112(Token(token1).balanceOf(address(this)));
    }

    function getReserves() external view returns (uint112, uint112, uint32) {
        return (r0, r1, 0);
    }

    function swap(uint256 o0, uint256 o1, address to, bytes calldata) external {
        if (o0 > 0) SafeCall.t(token0, to, o0);
        if (o1 > 0) SafeCall.t(token1, to, o1);
        uint256 b0 = Token(token0).balanceOf(address(this));
        uint256 b1 = Token(token1).balanceOf(address(this));
        uint256 in0 = b0 > r0 - o0 ? b0 - (r0 - o0) : 0;
        uint256 in1 = b1 > r1 - o1 ? b1 - (r1 - o1) : 0;
        require((b0 * 1000 - in0 * 3) * (b1 * 1000 - in1 * 3) >= uint256(r0) * r1 * 1e6, "K");
        r0 = uint112(b0);
        r1 = uint112(b1);
    }
}

contract Caller {
    function call(address target, bytes calldata data) external returns (bool ok, bytes memory ret) {
        (ok, ret) = target.call(data);
    }
}

contract CycleArbTest {
    Token usdc;
    Token wpol;
    MockAave aave;
    CycleArb arb;

    function setUp() public {
        usdc = new Token(false);
        wpol = new Token(false);
        aave = new MockAave();
        usdc.mint(address(aave), 1_000_000e18);
        arb = new CycleArb(address(this), address(aave));
    }

    function cl(uint256 n, uint256 d) internal returns (address p) {
        p = address(new MockCLPool(address(usdc), address(wpol), n, d));
        usdc.mint(p, 1_000_000e18);
        wpol.mint(p, 1_000_000e18);
    }

    /// v2 のペア：WPOL が高い（usdcR / wpolR = 1.2）
    function pair(uint256 usdcR, uint256 wpolR) internal returns (address p) {
        MockPair q = new MockPair(address(usdc), address(wpol));
        usdc.mint(address(q), usdcR);
        wpol.mint(address(q), wpolR);
        q.sync();
        p = address(q);
    }

    function route(address p1, uint8 k1, address p2, uint8 k2) internal view returns (Hop[] memory r) {
        r = new Hop[](2);
        r[0] = Hop(p1, k1, address(wpol));
        r[1] = Hop(p2, k2, address(usdc));
    }

    /// v3 で 1:1 で WPOL を買い、v2（WPOL 1.2 USDC）で売る → 手数料・返済の後にプラス
    function test_profit() public {
        address a = cl(1, 1);
        address b = pair(1_200_000e18, 1_000_000e18);
        uint256 p = arb.execute(address(usdc), 100e18, route(a, 0, b, 3), 1e18);
        require(p > 19e18 && p < 20e18, "profit");
        require(usdc.balanceOf(address(this)) == p, "owner paid");
        require(usdc.balanceOf(address(arb)) == 0 && wpol.balanceOf(address(arb)) == 0, "nothing left");
    }

    /// 歪みが無ければ返済できず全体がリバート
    function test_no_edge_reverts() public {
        address a = cl(1, 1);
        address b = pair(1_000_000e18, 1_000_000e18);
        try arb.execute(address(usdc), 100e18, route(a, 0, b, 3), 0) {
            revert("should revert");
        } catch {}
        require(usdc.balanceOf(address(this)) == 0, "no transfer");
    }

    function test_min_profit() public {
        address a = cl(1, 1);
        address b = pair(1_200_000e18, 1_000_000e18);
        try arb.execute(address(usdc), 100e18, route(a, 0, b, 3), 50e18) {
            revert("should revert");
        } catch (bytes memory err) {
            require(bytes4(err) == CycleArb.NotEnoughProfit.selector, "min");
        }
    }

    function test_guards() public {
        address a = cl(1, 1);
        address b = pair(1_200_000e18, 1_000_000e18);
        Caller c = new Caller();
        (bool ok,) = c.call(address(arb), abi.encodeCall(CycleArb.execute, (address(usdc), 100e18, route(a, 0, b, 3), 0)));
        require(!ok, "owner only");
        usdc.mint(address(arb), 5e18);
        try arb.executeOperation(address(usdc), 1e18, 0, address(arb), abi.encode(route(a, 0, b, 3))) {
            revert("cb");
        } catch {}
        try arb.uniswapV3SwapCallback(1e18, 0, "") {
            revert("cl cb");
        } catch {}
        Hop[] memory bad = new Hop[](2);
        bad[0] = Hop(a, 0, address(wpol));
        bad[1] = Hop(b, 3, address(wpol));
        try arb.execute(address(usdc), 100e18, bad, 0) {
            revert("bad route");
        } catch {}
        require(usdc.balanceOf(address(arb)) == 5e18, "funds untouched");
    }
}

/// Multicall3 の tryAggregate だけのまね（pytest で MULTICALL3 のアドレスに置く）
contract MiniMulticall {
    struct Call {
        address target;
        bytes callData;
    }

    struct Result {
        bool success;
        bytes returnData;
    }

    function tryAggregate(bool requireSuccess, Call[] calldata calls) external returns (Result[] memory out) {
        out = new Result[](calls.length);
        for (uint256 i = 0; i < calls.length; i++) {
            (bool ok, bytes memory ret) = calls[i].target.call(calls[i].callData);
            if (requireSuccess) require(ok, "call");
            out[i] = Result(ok, ret);
        }
    }
}
