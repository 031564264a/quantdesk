// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
import "../Executor.sol";

// forge-std を使わない小さなテスト（forge test は test で始まる関数が revert しなければ合格）
contract Tok {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    function mint(address to, uint256 a) external { balanceOf[to] += a; }
    function transfer(address to, uint256 a) external returns (bool) { balanceOf[msg.sender] -= a; balanceOf[to] += a; return true; }
    function approve(address s, uint256 a) external returns (bool) { allowance[msg.sender][s] = a; return true; }
    function transferFrom(address f, address to, uint256 a) external returns (bool) { allowance[f][msg.sender] -= a; balanceOf[f] -= a; balanceOf[to] += a; return true; }
}
// Morpho 型の貸し手
contract Lender {
    function flashLoan(address token, uint256 assets, bytes calldata data) external {
        Tok(token).transfer(msg.sender, assets);
        SharedExecutor(msg.sender).onMorphoFlashLoan(assets, data);
        Tok(token).transferFrom(msg.sender, address(this), assets);
    }
}
// 払った usd より rate/100 倍の coll を返し、coll を 1:1 で usd に替える市場
contract Market {
    Tok usd; Tok coll; uint256 public rate;
    constructor(Tok u, Tok c, uint256 r) { usd = u; coll = c; rate = r; }
    function buy(uint256 a) external { usd.transferFrom(msg.sender, address(this), a); coll.mint(msg.sender, a * rate / 100); }
    function sell(uint256 a) external { coll.transferFrom(msg.sender, address(this), a); usd.mint(msg.sender, a); }
}
contract Evil {
    function poke(SharedExecutor ex, bytes calldata data) external { ex.onMorphoFlashLoan(0, data); }
}
contract Caller {      // owner の役
    SharedExecutor public ex;
    function make() external { ex = new SharedExecutor(address(this)); }
    function go(SharedExecutor.Step[] memory s, address pt, uint256 minP, address[] memory sw) external { ex.run(s, pt, minP, sw); }
}

contract ExecutorTest {
    Tok usd; Tok coll; Lender lender; Market good; Market bad; Caller me; SharedExecutor ex;
    function setUp() public {
        usd = new Tok(); coll = new Tok(); lender = new Lender();
        good = new Market(usd, coll, 105); bad = new Market(usd, coll, 99);
        usd.mint(address(lender), 1_000_000e6);
        me = new Caller(); me.make(); ex = me.ex();
    }
    function _steps(Market m, uint256 amt) internal view returns (SharedExecutor.Step[] memory outer) {
        SharedExecutor.Step[] memory s = new SharedExecutor.Step[](4);
        s[0] = SharedExecutor.Step(address(usd), address(0), address(0), 0, abi.encodeWithSignature("approve(address,uint256)", address(m), amt));
        s[1] = SharedExecutor.Step(address(m), address(0), address(0), 0, abi.encodeWithSignature("buy(uint256)", amt));
        s[2] = SharedExecutor.Step(address(coll), address(0), address(0), 0, abi.encodeWithSignature("approve(address,uint256)", address(m), type(uint256).max));
        // 売る量は「今持っている coll の全部」に書き換える（pos = 4）
        s[3] = SharedExecutor.Step(address(m), address(0), address(coll), 4, abi.encodeWithSignature("sell(uint256)", uint256(0)));
        outer = new SharedExecutor.Step[](1);
        outer[0] = SharedExecutor.Step(address(lender), address(lender), address(0), 0,
            abi.encodeWithSignature("flashLoan(address,uint256,bytes)", address(usd), amt, abi.encode(address(usd), s)));
    }
    function testProfitGoesToOwner() public {
        me.go(_steps(good, 1000e6), address(usd), 1e6, new address[](0));
        require(usd.balanceOf(address(me)) == 50e6, "owner profit");
        require(usd.balanceOf(address(ex)) == 0 && coll.balanceOf(address(ex)) == 0, "nothing left");
        require(usd.balanceOf(address(lender)) == 1_000_000e6, "lender repaid");
    }
    function testLossReverts() public {
        try me.go(_steps(bad, 1000e6), address(usd), 1e6, new address[](0)) { revert("should revert"); } catch {}
        require(usd.balanceOf(address(lender)) == 1_000_000e6, "untouched");
    }
    function testSmallProfitBelowMinReverts() public {
        try me.go(_steps(good, 1000e6), address(usd), 51e6, new address[](0)) { revert("should revert"); } catch {}
    }
    function testZeroMinProfitReverts() public {
        try me.go(_steps(good, 1000e6), address(usd), 0, new address[](0)) { revert("should revert"); } catch {}
    }
    function testNotOwnerReverts() public {
        try ex.run(_steps(good, 1000e6), address(usd), 1e6, new address[](0)) { revert("should revert"); } catch {}
        try ex.rescue(address(usd)) { revert("should revert"); } catch {}
    }
    function testCallbackFromStrangerReverts() public {
        SharedExecutor.Step[] memory s = new SharedExecutor.Step[](0);
        Evil e = new Evil();
        try e.poke(ex, abi.encode(address(usd), s)) { revert("should revert"); } catch {}
    }
    function testCallbackNeedsNamedLender() public {
        // 貸し手を cb に書かないと、呼び返しを受けない
        SharedExecutor.Step[] memory o = _steps(good, 1000e6);
        o[0].cb = address(0);
        try me.go(o, address(usd), 1e6, new address[](0)) { revert("should revert"); } catch {}
    }
    function testSweepSendsLeftovers() public {
        coll.mint(address(ex), 7);
        usd.mint(address(ex), 3);
        SharedExecutor.Step[] memory s = new SharedExecutor.Step[](1);
        s[0] = SharedExecutor.Step(address(usd), address(0), address(0), 0, abi.encodeWithSignature("mint(address,uint256)", address(ex), 10));
        address[] memory sw = new address[](1); sw[0] = address(coll);
        me.go(s, address(usd), 10, sw);
        require(usd.balanceOf(address(me)) == 13 && coll.balanceOf(address(me)) == 7, "swept");
    }
    function testBadPosReverts() public {
        SharedExecutor.Step[] memory s = new SharedExecutor.Step[](1);
        s[0] = SharedExecutor.Step(address(good), address(0), address(coll), 5, abi.encodeWithSignature("sell(uint256)", uint256(0)));
        try me.go(s, address(usd), 1, new address[](0)) { revert("should revert"); } catch {}
    }
}
