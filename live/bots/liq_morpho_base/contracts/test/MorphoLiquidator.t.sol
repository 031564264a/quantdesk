// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

import {MorphoLiquidator, MarketParams} from "../src/MorphoLiquidator.sol";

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

contract MockRouter {
    uint256 public rateNum;
    uint256 public rateDen;

    constructor(uint256 n, uint256 d) {
        rateNum = n;
        rateDen = d;
    }

    struct P {
        address tokenIn;
        address tokenOut;
        uint24 fee;
        address recipient;
        uint256 amountIn;
        uint256 amountOutMinimum;
        uint160 sqrtPriceLimitX96;
    }

    function exactInputSingle(P calldata p) external payable returns (uint256 out) {
        SafeCall.tf(p.tokenIn, msg.sender, address(this), p.amountIn);
        out = p.amountIn * rateNum / rateDen;
        require(out >= p.amountOutMinimum, "Too little received");
        SafeCall.t(p.tokenOut, p.recipient, out);
    }
}

contract Caller {
    function call(address target, bytes calldata data) external returns (bool ok, bytes memory ret) {
        (ok, ret) = target.call(data);
    }
}

contract MorphoLiquidatorTest {
    Token loan;
    Token coll;
    MockMorpho morpho;
    MockRouter router;
    MorphoLiquidator liq;
    address constant USER = address(0xBEEF);

    function setUpWith(bool usdt, uint256 bonusBps, uint256 rn, uint256 rd, uint256 collLeft) internal {
        loan = new Token(usdt);
        coll = new Token(false);
        morpho = new MockMorpho(bonusBps, collLeft, 1_000_000e18);
        router = new MockRouter(rn, rd);
        coll.mint(address(morpho), 1_000_000e18);
        loan.mint(address(router), 1_000_000e18);
        liq = new MorphoLiquidator(address(this), address(morpho), address(router));
    }

    function mp() internal view returns (MarketParams memory) {
        return MarketParams(address(loan), address(coll), address(0x1), address(0x2), 0.86e18);
    }

    function _eq(bytes memory a, bytes memory b) internal pure returns (bool) {
        return keccak256(a) == keccak256(b);
    }

    /// 返済 100 で担保 105 → 1:1 で替えて 105、返済 100 → 利益 5 が owner に届く（元手なし）
    function test_profit_by_shares() public {
        setUpWith(false, 500, 1, 1, 1_000_000e18);
        uint256 p = liq.liquidate(mp(), USER, 0, 100e18, 500, 1e18);
        require(p == 5e18, "profit");
        require(loan.balanceOf(address(this)) == 5e18, "owner paid");
        require(loan.balanceOf(address(liq)) == 0 && coll.balanceOf(address(liq)) == 0, "nothing left");
    }

    /// 担保の量で指定：担保 105 を取る → 返済 100
    function test_profit_by_seized() public {
        setUpWith(false, 500, 1, 1, 1_000_000e18);
        uint256 p = liq.liquidate(mp(), USER, 0 + 105e18, 0, 500, 0);
        require(p == 5e18, "profit seized");
    }

    function test_reverts_below_min_profit() public {
        setUpWith(false, 500, 1, 1, 1_000_000e18);
        try liq.liquidate(mp(), USER, 0, 100e18, 500, 6e18) {
            revert("should revert");
        } catch (bytes memory err) {
            require(_eq(err, abi.encodeWithSelector(MorphoLiquidator.NotEnoughProfit.selector, 5e18, 6e18)), "err");
        }
        require(loan.balanceOf(address(this)) == 0, "no transfer");
        require(morpho.collLeft() == 1_000_000e18, "rolled back");
    }

    /// 担保が値下がりしてスワップで返済額に届かない → リバート
    function test_reverts_when_swap_short() public {
        setUpWith(false, 500, 90, 100, 1_000_000e18);
        try liq.liquidate(mp(), USER, 0, 100e18, 500, 0) {
            revert("should revert");
        } catch {}
        require(loan.balanceOf(address(this)) == 0, "no transfer");
    }

    function test_only_owner_and_callback_guard() public {
        setUpWith(false, 500, 1, 1, 1_000_000e18);
        Caller c = new Caller();
        (bool ok, bytes memory ret) =
            c.call(address(liq), abi.encodeCall(MorphoLiquidator.liquidate, (mp(), USER, 0, 100e18, 500, 0)));
        require(!ok && _eq(ret, abi.encodeWithSelector(MorphoLiquidator.NotOwner.selector)), "owner");
        loan.mint(address(liq), 10e18);
        try liq.onMorphoLiquidate(1e18, abi.encode(address(coll), address(loan), uint24(500))) {
            revert("should revert");
        } catch (bytes memory err) {
            require(_eq(err, abi.encodeWithSelector(MorphoLiquidator.BadCallback.selector)), "cb");
        }
        require(loan.balanceOf(address(liq)) == 10e18, "funds untouched");
    }

    function test_usdt_style_loan_token() public {
        setUpWith(true, 500, 1, 1, 1_000_000e18);
        uint256 p = liq.liquidate(mp(), USER, 0, 100e18, 500, 0);
        require(p == 5e18, "usdt profit");
    }
}
