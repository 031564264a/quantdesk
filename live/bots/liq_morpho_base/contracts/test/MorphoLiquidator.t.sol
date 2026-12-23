// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

import {MorphoLiquidator, MarketParams, Hop} from "../src/MorphoLiquidator.sol";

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

interface ICallback {
    function onMorphoLiquidate(uint256 repaidAssets, bytes calldata data) external;
}

/// Morpho Blue のまね：1 share = 1 asset、価格 1:1、清算のボーナス bonusBps。
/// 実物と同じく、担保を先に送り → コールバック → 返済額を transferFrom で引き取る。
/// tests/test_liq_morpho_base.py 用。まとめ読み（本物の Multicall3 の tryAggregate と同じ形）
contract MockMulticall {
    struct Call { address target; bytes callData; }

    struct Result { bool success; bytes returnData; }

    function tryAggregate(bool, Call[] calldata c) external payable returns (Result[] memory r) {
        r = new Result[](c.length);
        for (uint256 i; i < c.length; i++) (r[i].success, r[i].returnData) = c[i].target.call(c[i].callData);
    }
}

contract MockMorpho {
    uint256 public bonusBps;
    uint256 public collLeft;
    uint256 public sharesLeft;

    constructor(uint256 bonusBps_, uint256 coll_, uint256 shares_) {
        bonusBps = bonusBps_;
        collLeft = coll_;
        sharesLeft = shares_;
    }

    function liquidate(MarketParams memory mp, address, uint256 seizedAssets, uint256 repaidShares, bytes memory data)
        external
        returns (uint256, uint256)
    {
        require((seizedAssets == 0) != (repaidShares == 0), "INCONSISTENT_INPUT");
        uint256 repaid;
        if (seizedAssets > 0) {
            repaid = seizedAssets * 10000 / (10000 + bonusBps);
        } else {
            repaid = repaidShares;
            seizedAssets = repaid * (10000 + bonusBps) / 10000;
        }
        require(seizedAssets <= collLeft, "seize>coll");
        collLeft -= seizedAssets;
        sharesLeft -= repaid;
        SafeCall.t(mp.collateralToken, msg.sender, seizedAssets);
        if (data.length > 0) ICallback(msg.sender).onMorphoLiquidate(repaid, data);
        SafeCall.tf(mp.loanToken, msg.sender, address(this), repaid);
        return (seizedAssets, repaid);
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

/// Aerodrome の旧プールのまね：getAmountOut と、先に入れてから swap(out0,out1,to)。
contract MockV2Pool {
    address public token0;
    address public token1;
    uint256 public rateNum;
    uint256 public rateDen;
    uint256 public r0;
    uint256 public r1;

    constructor(address a, address b, uint256 n, uint256 d) {
        (token0, token1) = a < b ? (a, b) : (b, a);
        rateNum = n;
        rateDen = d;
    }

    function sync() external {
        r0 = Token(token0).balanceOf(address(this));
        r1 = Token(token1).balanceOf(address(this));
    }

    function getAmountOut(uint256 amountIn, address) public view returns (uint256) {
        return amountIn * rateNum / rateDen;
    }

    function getAmountOutWithTotalFee(uint256 amountIn, address t) external view returns (uint256) {
        return getAmountOut(amountIn, t) * 99 / 100;
    }

    function swap(uint256 o0, uint256 o1, address to, bytes calldata) external {
        uint256 in0 = Token(token0).balanceOf(address(this)) - r0;
        uint256 in1 = Token(token1).balanceOf(address(this)) - r1;
        if (o1 > 0) require(o1 <= getAmountOut(in0, token0), "K");
        if (o0 > 0) require(o0 <= getAmountOut(in1, token1), "K");
        if (o0 > 0) SafeCall.t(token0, to, o0);
        if (o1 > 0) SafeCall.t(token1, to, o1);
        r0 = Token(token0).balanceOf(address(this));
        r1 = Token(token1).balanceOf(address(this));
    }
}

contract Caller {
    function call(address target, bytes calldata data) external returns (bool ok, bytes memory ret) {
        (ok, ret) = target.call(data);
    }
}

/// 呼ばれていないのに callback を呼ぶ偽プール（契約の資金を抜けないことを確かめる）
contract EvilPool {
    function poke(address liq, address) external {
        ICLCallback(liq).uniswapV3SwapCallback(1e18, 0, "");
    }
}

contract MorphoLiquidatorTest {
    Token loan;
    Token coll;
    Token mid;
    MockMorpho morpho;
    MorphoLiquidator liq;
    address constant USER = address(0xBEEF);

    function setUpWith(bool usdt, uint256 bonusBps) internal {
        loan = new Token(usdt);
        coll = new Token(false);
        mid = new Token(false);
        morpho = new MockMorpho(bonusBps, 1_000_000e18, 1_000_000e18);
        coll.mint(address(morpho), 1_000_000e18);
        liq = new MorphoLiquidator(address(this), address(morpho));
    }

    function cl(address a, address b, uint256 n, uint256 d) internal returns (address p) {
        p = address(new MockCLPool(a, b, n, d));
        Token(a).mint(p, 1_000_000e18);
        Token(b).mint(p, 1_000_000e18);
    }

    function v2(address a, address b, uint256 n, uint256 d) internal returns (address p) {
        MockV2Pool q = new MockV2Pool(a, b, n, d);
        Token(a).mint(address(q), 1_000_000e18);
        Token(b).mint(address(q), 1_000_000e18);
        q.sync();
        p = address(q);
    }

    function mp() internal view returns (MarketParams memory) {
        return MarketParams(address(loan), address(coll), address(0x1), address(0x2), 0.86e18);
    }

    function one(address pool, uint8 kind, address out) internal pure returns (Hop[] memory r) {
        r = new Hop[](1);
        r[0] = Hop(pool, kind, out);
    }

    function _eq(bytes memory a, bytes memory b) internal pure returns (bool) {
        return keccak256(a) == keccak256(b);
    }

    /// 集中流動性 1 段：返済 100 で担保 105 → 1:1 で 105 → 利益 5 が owner に届く（元手なし）
    function test_cl_profit_by_shares() public {
        setUpWith(false, 500);
        address p = cl(address(coll), address(loan), 1, 1);
        uint256 got = liq.liquidate(mp(), USER, 0, 100e18, one(p, 0, address(loan)), 1e18);
        require(got == 5e18, "profit");
        require(loan.balanceOf(address(this)) == 5e18, "owner paid");
        require(loan.balanceOf(address(liq)) == 0 && coll.balanceOf(address(liq)) == 0, "nothing left");
    }

    /// Aerodrome の旧プール 1 段（担保の量で指定：105 を取る → 返済 100）
    function test_aero_v2_profit_by_seized() public {
        setUpWith(false, 500);
        address p = v2(address(coll), address(loan), 1, 1);
        uint256 got = liq.liquidate(mp(), USER, 105e18, 0, one(p, 1, address(loan)), 0);
        require(got == 5e18, "profit seized");
    }

    /// Aero の新しいプール（MEV 税込みの見積もり 99%）：105 → 103.95、利益 3.95
    function test_aero_new_pool_total_fee() public {
        setUpWith(false, 500);
        address p = v2(address(coll), address(loan), 1, 1);
        uint256 got = liq.liquidate(mp(), USER, 0, 100e18, one(p, 2, address(loan)), 0);
        require(got == 3.95e18, "profit new pool");
    }

    /// 2 段（担保 → Aerodrome 旧プール → mid → 集中流動性 → 借入）
    function test_two_hops() public {
        setUpWith(false, 500);
        address p1 = v2(address(coll), address(mid), 2, 1);
        address p2 = cl(address(mid), address(loan), 1, 2);
        Hop[] memory r = new Hop[](2);
        r[0] = Hop(p1, 1, address(mid));
        r[1] = Hop(p2, 0, address(loan));
        uint256 got = liq.liquidate(mp(), USER, 0, 100e18, r, 0);
        require(got == 5e18, "two hops");
        require(mid.balanceOf(address(liq)) == 0, "no mid left");
    }

    function test_reverts_below_min_profit() public {
        setUpWith(false, 500);
        address p = cl(address(coll), address(loan), 1, 1);
        try liq.liquidate(mp(), USER, 0, 100e18, one(p, 0, address(loan)), 6e18) {
            revert("should revert");
        } catch (bytes memory err) {
            require(_eq(err, abi.encodeWithSelector(MorphoLiquidator.NotEnoughProfit.selector, 5e18, 6e18)), "err");
        }
        require(loan.balanceOf(address(this)) == 0, "no transfer");
        require(morpho.collLeft() == 1_000_000e18, "rolled back");
    }

    /// 担保が値下がりして返済額に届かない → SwapShort でリバート
    function test_reverts_when_swap_short() public {
        setUpWith(false, 500);
        address p = v2(address(coll), address(loan), 90, 100);
        try liq.liquidate(mp(), USER, 0, 100e18, one(p, 1, address(loan)), 0) {
            revert("should revert");
        } catch (bytes memory err) {
            require(_eq(err, abi.encodeWithSelector(MorphoLiquidator.SwapShort.selector, 94.5e18, 100e18)), "short");
        }
        require(loan.balanceOf(address(this)) == 0, "no transfer");
    }

    /// ルートの最後が借入の資産でない、4 段以上 → BadRoute
    function test_bad_route() public {
        setUpWith(false, 500);
        address p = v2(address(coll), address(mid), 1, 1);
        try liq.liquidate(mp(), USER, 0, 100e18, one(p, 1, address(mid)), 0) {
            revert("should revert");
        } catch (bytes memory err) {
            require(_eq(err, abi.encodeWithSelector(MorphoLiquidator.BadRoute.selector)), "bad route");
        }
        try liq.liquidate(mp(), USER, 0, 100e18, new Hop[](0), 0) {
            revert("empty route with coll != loan");
        } catch {}
    }

    function test_only_owner_and_callback_guards() public {
        setUpWith(false, 500);
        address p = cl(address(coll), address(loan), 1, 1);
        Caller c = new Caller();
        (bool ok, bytes memory ret) = c.call(
            address(liq), abi.encodeCall(MorphoLiquidator.liquidate, (mp(), USER, 0, 100e18, one(p, 0, address(loan)), 0))
        );
        require(!ok && _eq(ret, abi.encodeWithSelector(MorphoLiquidator.NotOwner.selector)), "owner");
        loan.mint(address(liq), 10e18);
        try liq.onMorphoLiquidate(1e18, abi.encode(address(coll), one(p, 0, address(loan)))) {
            revert("should revert");
        } catch (bytes memory err) {
            require(_eq(err, abi.encodeWithSelector(MorphoLiquidator.BadCallback.selector)), "cb");
        }
        EvilPool e = new EvilPool();
        try e.poke(address(liq), address(loan)) {
            revert("evil pool should fail");
        } catch {}
        require(loan.balanceOf(address(liq)) == 10e18, "funds untouched");
    }

    function test_usdt_style_loan_token() public {
        setUpWith(true, 500);
        address p = cl(address(coll), address(loan), 1, 1);
        uint256 got = liq.liquidate(mp(), USER, 0, 100e18, one(p, 0, address(loan)), 0);
        require(got == 5e18, "usdt profit");
    }
}
