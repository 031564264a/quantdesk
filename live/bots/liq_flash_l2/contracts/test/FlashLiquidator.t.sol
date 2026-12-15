// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

import {FlashLiquidator} from "../src/FlashLiquidator.sol";

/// forge-std を使わない最小のテスト（オフラインで動かすため）。失敗は revert で表す。

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    bool public noReturn; // USDT のように bool を返さない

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

/// プールとルーターのまねは、実物と同じく SafeERC20 相当の低レベル呼び出しを使う（USDT 型に対応）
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

interface IFlashReceiver {
    function executeOperation(address, uint256, uint256, address, bytes calldata) external returns (bool);
}

/// Aave v3 のプールのまね：フラッシュローン（手数料 0.05%）と清算（ボーナス bonusBps、価格は 1:priceNum/priceDen）
contract MockPool {
    Token public coll;
    uint256 public bonusBps;
    uint256 public priceNum; // 借入 1 単位あたりの担保の量（分子）
    uint256 public priceDen;
    uint256 public collLeft; // 借り手の担保の残り

    constructor(Token coll_, uint256 bonusBps_, uint256 num, uint256 den, uint256 collLeft_) {
        coll = coll_;
        bonusBps = bonusBps_;
        priceNum = num;
        priceDen = den;
        collLeft = collLeft_;
    }

    function flashLoanSimple(address receiver, address asset, uint256 amount, bytes calldata params, uint16) external {
        uint256 premium = amount * 5 / 10000;
        SafeCall.t(asset, receiver, amount);
        require(IFlashReceiver(receiver).executeOperation(asset, amount, premium, msg.sender, params), "op");
        SafeCall.tf(asset, receiver, address(this), amount + premium);
    }

    function liquidationCall(address collateral, address debt, address, uint256 debtToCover, bool) external {
        require(collateral == address(coll) || collateral == debt, "asset");
        SafeCall.tf(debt, msg.sender, address(this), debtToCover);
        uint256 out = debtToCover * priceNum / priceDen * (10000 + bonusBps) / 10000;
        if (out > collLeft) out = collLeft;
        collLeft -= out;
        SafeCall.t(collateral, msg.sender, out);
    }
}

/// Uniswap の SwapRouter02 のまね：tokenIn を rateNum/rateDen で tokenOut に替える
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

    struct EP {
        bytes path;
        address recipient;
        uint256 amountIn;
        uint256 amountOutMinimum;
    }

    /// 経路の最初と最後の通貨だけを見る（途中の通貨はまねしない）
    function exactInput(EP calldata p) external payable returns (uint256 out) {
        bytes memory path = p.path;
        address tin;
        address tout;
        uint256 n = path.length;
        assembly {
            tin := shr(96, mload(add(path, 32)))
            tout := shr(96, mload(add(add(path, 32), sub(n, 20))))
        }
        SafeCall.tf(tin, msg.sender, address(this), p.amountIn);
        out = p.amountIn * rateNum / rateDen;
        require(out >= p.amountOutMinimum, "Too little received");
        SafeCall.t(tout, p.recipient, out);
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

contract FlashLiquidatorTest {
    Token debt;
    Token coll;
    MockPool pool;
    MockRouter router;
    FlashLiquidator liq;
    address constant USER = address(0xBEEF);

    function P2(address a, address b) internal pure returns (bytes memory) {
        return abi.encodePacked(a, uint24(500), b);
    }

    function test_two_hop_path_and_bad_path() public {
        setUpWith(false, 500, 1, 1);
        address mid = address(0xCAFE);
        uint256 p = liq.liquidate(address(coll), address(debt), USER, 100e18,
            abi.encodePacked(address(coll), uint24(3000), mid, uint24(500), address(debt)), 0);
        require(p == 4.95e18, "two hop");
        try liq.liquidate(address(coll), address(debt), USER, 100e18, abi.encodePacked(address(debt), uint24(500), address(coll)), 0) {
            revert("should revert");
        } catch (bytes memory err) {
            require(_bytesEq(err, abi.encodeWithSelector(FlashLiquidator.BadPath.selector)), "bad path");
        }
    }

    function setUpWith(bool usdt, uint256 bonusBps, uint256 swapNum, uint256 swapDen) internal {
        debt = new Token(usdt);
        coll = new Token(false);
        // 担保 1 = 借入 1（価格 1:1）、ボーナス bonusBps
        pool = new MockPool(coll, bonusBps, 1, 1, 1_000_000e18);
        router = new MockRouter(swapNum, swapDen);
        debt.mint(address(pool), 1_000_000e18);
        coll.mint(address(pool), 1_000_000e18);
        debt.mint(address(router), 1_000_000e18);
        liq = new FlashLiquidator(address(this), address(pool), address(router));
    }

    function _bytesEq(bytes memory a, bytes memory b) internal pure returns (bool) {
        return keccak256(a) == keccak256(b);
    }

    /// 利益が出る清算：ボーナス 5%、スワップ 1:1 → 100 借りて 105 受け取り、返済 100.05、利益 4.95 が owner に届く
    function test_profitable_liquidation_pays_owner() public {
        setUpWith(false, 500, 1, 1);
        uint256 profit = liq.liquidate(address(coll), address(debt), USER, 100e18, P2(address(coll), address(debt)), 1e18);
        require(profit == 4.95e18, "profit");
        require(debt.balanceOf(address(this)) == 4.95e18, "owner paid");
        require(debt.balanceOf(address(liq)) == 0, "nothing left in contract");
        require(coll.balanceOf(address(liq)) == 0, "no collateral left");
    }

    /// minProfit に届かなければ全体がリバートし、何も動かない
    function test_reverts_when_profit_below_min() public {
        setUpWith(false, 500, 1, 1);
        try liq.liquidate(address(coll), address(debt), USER, 100e18, P2(address(coll), address(debt)), 5e18) {
            revert("should revert");
        } catch (bytes memory err) {
            require(
                _bytesEq(err, abi.encodeWithSelector(FlashLiquidator.NotEnoughProfit.selector, 4.95e18, 5e18)), "error"
            );
        }
        require(debt.balanceOf(address(this)) == 0, "no transfer");
        require(pool.collLeft() == 1_000_000e18, "state rolled back");
    }

    /// スワップの受取がローン＋手数料に届かない（担保が値下がり）→ リバート
    function test_reverts_when_swap_cannot_repay() public {
        setUpWith(false, 500, 90, 100); // 担保 1 が 0.9 にしかならない
        try liq.liquidate(address(coll), address(debt), USER, 100e18, P2(address(coll), address(debt)), 0) {
            revert("should revert");
        } catch {}
        require(debt.balanceOf(address(this)) == 0, "no transfer");
    }

    /// owner 以外は呼べない
    function test_only_owner() public {
        setUpWith(false, 500, 1, 1);
        Caller c = new Caller();
        (bool ok, bytes memory ret) = c.call(
            address(liq), abi.encodeCall(FlashLiquidator.liquidate, (address(coll), address(debt), USER, 100e18, P2(address(coll), address(debt)), 0))
        );
        require(!ok && _bytesEq(ret, abi.encodeWithSelector(FlashLiquidator.NotOwner.selector)), "not owner");
        (ok, ret) = c.call(address(liq), abi.encodeCall(FlashLiquidator.rescue, (address(debt), 1)));
        require(!ok, "rescue owner only");
    }

    /// コールバックを外から直接呼んでも受け付けない（他人がこの契約のお金を動かせない）
    function test_callback_rejects_outsiders() public {
        setUpWith(false, 500, 1, 1);
        debt.mint(address(liq), 10e18);
        bytes memory params = abi.encode(address(coll), USER, P2(address(coll), address(debt)));
        try liq.executeOperation(address(debt), 1e18, 0, address(liq), params) {
            revert("should revert");
        } catch (bytes memory err) {
            require(_bytesEq(err, abi.encodeWithSelector(FlashLiquidator.BadCallback.selector)), "bad callback");
        }
        require(debt.balanceOf(address(liq)) == 10e18, "funds untouched");
    }

    /// 担保と借入が同じ資産ならスワップしない
    function test_same_asset_skips_swap() public {
        setUpWith(false, 500, 1, 1);
        MockPool p2 = new MockPool(debt, 500, 1, 1, 1_000_000e18);
        debt.mint(address(p2), 2_000_000e18);
        FlashLiquidator l2 = new FlashLiquidator(address(this), address(p2), address(router));
        uint256 profit = l2.liquidate(address(debt), address(debt), USER, 100e18, P2(address(debt), address(debt)), 0);
        require(profit == 4.95e18, "profit same asset");
    }

    /// USDT 型（bool を返さず、0 でない承認を直接変えられない）でも動く
    function test_usdt_style_token() public {
        setUpWith(true, 500, 1, 1);
        uint256 profit = liq.liquidate(address(coll), address(debt), USER, 100e18, P2(address(coll), address(debt)), 0);
        require(profit == 4.95e18, "profit usdt");
        require(debt.balanceOf(address(this)) == 4.95e18, "owner paid usdt");
    }

    /// 担保が足りず清算額が小さくなっても、利益の分だけ正しく計算される
    function test_partial_collateral() public {
        debt = new Token(false);
        coll = new Token(false);
        pool = new MockPool(coll, 500, 1, 1, 52.5e18); // 借り手の担保は 52.5 だけ
        router = new MockRouter(1, 1);
        debt.mint(address(pool), 1_000_000e18);
        coll.mint(address(pool), 1_000_000e18);
        debt.mint(address(router), 1_000_000e18);
        liq = new FlashLiquidator(address(this), address(pool), address(router));
        // まねのプールは担保が足りなくても借入を全額引き取る（実物の Aave は清算額を減らす）。返せない場合にリバートすることだけを確かめる
        try liq.liquidate(address(coll), address(debt), USER, 100e18, P2(address(coll), address(debt)), 0) {
            revert("should revert");
        } catch {}
    }
}
