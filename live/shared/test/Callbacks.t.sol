// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;
import "../Executor.sol";

// 判定役の審査用（12-24）：呼び返し 12 個を全部、「正しい相手なら動く」「名指ししていない相手・ほかの人が始めた貸し出しは断る」で確かめる。
contract T {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    function mint(address to, uint256 a) external { balanceOf[to] += a; }
    function transfer(address to, uint256 a) external returns (bool) { balanceOf[msg.sender] -= a; balanceOf[to] += a; return true; }
    function approve(address s, uint256 a) external returns (bool) { allowance[msg.sender][s] = a; return true; }
    function transferFrom(address f, address to, uint256 a) external returns (bool) { allowance[f][msg.sender] -= a; balanceOf[f] -= a; balanceOf[to] += a; return true; }
}

// kind 0..11 の呼び返しを 1 つのプールで出す。貸す 1000・手数料 1
contract Pool {
    address public token0;
    address public token1;
    uint256 constant A = 1000;
    uint256 constant F = 1;
    constructor(address t0, address t1) { token0 = t0; token1 = t1; }

    function data(uint256 kind, address ini, bytes calldata d) public view returns (bytes memory) {
        address[] memory ts = new address[](1); ts[0] = token0;
        uint256[] memory am = new uint256[](1); am[0] = A;
        uint256[] memory fe = new uint256[](1); fe[0] = F;
        if (kind == 0) return abi.encodeWithSignature("executeOperation(address,uint256,uint256,address,bytes)", token0, A, F, ini, d);
        if (kind == 1) return abi.encodeWithSignature("executeOperation(address[],uint256[],uint256[],address,bytes)", ts, am, fe, ini, d);
        if (kind == 2) return abi.encodeWithSignature("onMorphoFlashLoan(uint256,bytes)", A, d);
        if (kind == 3) return abi.encodeWithSignature("onMorphoLiquidate(uint256,bytes)", A, d);
        if (kind == 4) return abi.encodeWithSignature("receiveFlashLoan(address[],uint256[],uint256[],bytes)", ts, am, fe, d);
        if (kind == 5) return abi.encodeWithSignature("onFlashLoan(address,address,uint256,uint256,bytes)", ini, token0, A, F, d);
        if (kind == 6) return abi.encodeWithSignature("uniswapV3SwapCallback(int256,int256,bytes)", int256(A), -int256(A), d);
        if (kind == 7) return abi.encodeWithSignature("pancakeV3SwapCallback(int256,int256,bytes)", int256(A), -int256(A), d);
        if (kind == 8) return abi.encodeWithSignature("algebraSwapCallback(int256,int256,bytes)", int256(A), -int256(A), d);
        if (kind == 9) return abi.encodeWithSignature("uniswapV3FlashCallback(uint256,uint256,bytes)", F, 0, d);
        if (kind == 10) return abi.encodeWithSignature("pancakeV3FlashCallback(uint256,uint256,bytes)", F, 0, d);
        return abi.encodeWithSignature("uniswapV2Call(address,uint256,uint256,bytes)", ini, A, 0, d);
    }

    // 正しい貸し手。先に渡し、呼び返し、返ってきた額を確かめる
    function lend(uint256 kind, address ini, bytes calldata d) external {
        bool swap = kind >= 6 && kind <= 8;
        T out = T(swap ? token1 : token0);
        uint256 b = T(token0).balanceOf(address(this));
        out.transfer(msg.sender, A);
        (bool ok, bytes memory r) = msg.sender.call(this.data(kind, ini == address(0) ? msg.sender : ini, d));
        if (!ok) assembly { revert(add(r, 32), mload(r)) }
        if (kind == 0 || kind == 1 || kind == 5) T(token0).transferFrom(msg.sender, address(this), A + F);
        if (kind == 2 || kind == 3) T(token0).transferFrom(msg.sender, address(this), A);
        require(T(token0).balanceOf(address(this)) >= (swap ? b + A : b), "not repaid");
    }

    // 呼ばれていないのに呼び返す人
    function poke(address ex, uint256 kind, address ini, bytes calldata d) external returns (bool ok) {
        (ok,) = ex.call(this.data(kind, ini, d));
    }
    // 手順の途中で（名指し無しで）呼び返す人。通ってしまったら印を残す
    uint256 public broke;
    function sneak(uint256 kind, bytes calldata d) external {
        (bool ok,) = msg.sender.call(this.data(kind, msg.sender, d));
        if (ok) broke++;
    }
    function steal(address tok) external {      // 名指しされた悪い相手：契約の残高を全部もらう手順を入れる
        SharedExecutor.Step[] memory s = new SharedExecutor.Step[](1);
        s[0] = SharedExecutor.Step(tok, address(0), tok, 36, abi.encodeWithSignature("transfer(address,uint256)", address(this), uint256(0)));
        SharedExecutor(msg.sender).onMorphoFlashLoan(0, abi.encode(tok, s));
    }
    function reenter(bytes calldata d) external {
        (bool ok,) = msg.sender.call(d);
        if (ok) broke++;
    }
}

contract CallbacksTest {
    T a; T b; Pool p; SharedExecutor ex;
    function setUp() public {
        a = new T(); b = new T(); p = new Pool(address(a), address(b));
        a.mint(address(p), 1e6); b.mint(address(p), 1e6);
        ex = new SharedExecutor(address(this));
    }
    function _one(address to, address cb, bytes memory d) internal pure returns (SharedExecutor.Step[] memory s) {
        s = new SharedExecutor.Step[](1);
        s[0] = SharedExecutor.Step(to, cb, address(0), 0, d);
    }
    // 中の手順：もうけの代わりに a を 1101 作る（v2 は自分で返す手順も足す）
    function _inner(uint256 kind) internal view returns (bytes memory) {
        SharedExecutor.Step[] memory s = new SharedExecutor.Step[](kind == 11 ? 2 : 1);
        s[0] = SharedExecutor.Step(address(a), address(0), address(0), 0, abi.encodeWithSignature("mint(address,uint256)", address(ex), 1101));
        if (kind == 11) s[1] = SharedExecutor.Step(address(a), address(0), address(0), 0, abi.encodeWithSignature("transfer(address,uint256)", address(p), 1001));
        if (kind == 2 || kind == 3) return abi.encode(address(a), s);
        if (kind == 9 || kind == 10) return abi.encode(uint256(1000), uint256(0), s);
        return abi.encode(s);
    }
    function _lend(uint256 k, address ini) internal view returns (bytes memory) {
        return abi.encodeWithSignature("lend(uint256,address,bytes)", k, ini, _inner(k));
    }

    function testAllTwelveWorkAndLeaveNothing() public {
        address[] memory sw = new address[](1); sw[0] = address(b);
        for (uint256 k; k < 12; ++k) {
            uint256 b0 = a.balanceOf(address(this));
            ex.run(_one(address(p), address(p), _lend(k, address(0))), address(a), 100, sw);
            require(a.balanceOf(address(this)) >= b0 + 100, "profit to owner");
            require(a.balanceOf(address(ex)) == 0 && b.balanceOf(address(ex)) == 0, "nothing left");
            require(a.allowance(address(ex), address(p)) == 0, "no allowance left");
        }
    }
    function testAllTwelveNeedTheNamedCaller() public {
        for (uint256 k; k < 12; ++k) {
            try ex.run(_one(address(p), address(0), _lend(k, address(0))), address(a), 100, new address[](0)) { revert("unnamed"); } catch {}
            try ex.run(_one(address(p), address(0xBEEF), _lend(k, address(0))), address(a), 100, new address[](0)) { revert("other name"); } catch {}
        }
    }
    function testAllTwelveRefusedOutsideRun() public {
        ex.run(_one(address(p), address(p), _lend(2, address(0))), address(a), 100, new address[](0));      // 前に名指しした相手でも、終われば断る
        a.mint(address(ex), 5000);
        for (uint256 k; k < 12; ++k) require(!p.poke(address(ex), k, address(ex), _inner(k)), "poked");
        require(a.balanceOf(address(ex)) == 5000, "untouched");
    }
    function testUnnamedStepCannotCallBack() public {
        for (uint256 k; k < 12; ++k) {
            SharedExecutor.Step[] memory s = new SharedExecutor.Step[](2);
            s[0] = SharedExecutor.Step(address(p), address(0), address(0), 0, abi.encodeWithSignature("sneak(uint256,bytes)", k, _inner(k)));
            s[1] = SharedExecutor.Step(address(a), address(0), address(0), 0, abi.encodeWithSignature("mint(address,uint256)", address(ex), 100));
            ex.run(s, address(a), 100, new address[](0));
        }
        require(p.broke() == 0, "sneaked in");
    }
    function testLoanStartedBySomeoneElseIsRefused() public {
        uint256[4] memory ks = [uint256(0), 1, 5, 11];
        for (uint256 i; i < 4; ++i) {
            try ex.run(_one(address(p), address(p), _lend(ks[i], address(0xBAD))), address(a), 100, new address[](0)) { revert("foreign initiator"); } catch {}
        }
    }
    function testNamedThiefCannotPassMinProfit() public {
        SharedExecutor.Step[] memory s = new SharedExecutor.Step[](2);
        s[0] = SharedExecutor.Step(address(a), address(0), address(0), 0, abi.encodeWithSignature("mint(address,uint256)", address(ex), 5000));
        s[1] = SharedExecutor.Step(address(p), address(p), address(0), 0, abi.encodeWithSignature("steal(address)", address(a)));
        uint256 b0 = a.balanceOf(address(p));
        try ex.run(s, address(a), 1, new address[](0)) { revert("stolen"); } catch {}
        require(a.balanceOf(address(p)) == b0, "undone");
    }
    function testStepCannotReenterRunOrRescue() public {
        SharedExecutor.Step[] memory none = new SharedExecutor.Step[](0);
        SharedExecutor.Step[] memory s = new SharedExecutor.Step[](3);
        s[0] = SharedExecutor.Step(address(p), address(p), address(0), 0, abi.encodeWithSignature("reenter(bytes)", abi.encodeCall(ex.run, (none, address(a), 1, new address[](0)))));
        s[1] = SharedExecutor.Step(address(p), address(p), address(0), 0, abi.encodeWithSignature("reenter(bytes)", abi.encodeCall(ex.rescue, (address(a)))));
        s[2] = SharedExecutor.Step(address(a), address(0), address(0), 0, abi.encodeWithSignature("mint(address,uint256)", address(ex), 100));
        ex.run(s, address(a), 100, new address[](0));
        require(p.broke() == 0, "reentered");
    }
    function testExistingBalanceIsNotCountedAsProfit() public {
        a.mint(address(ex), 5000);
        SharedExecutor.Step[] memory s = new SharedExecutor.Step[](1);
        s[0] = SharedExecutor.Step(address(a), address(0), address(0), 0, abi.encodeWithSignature("mint(address,uint256)", address(ex), 99));
        try ex.run(s, address(a), 100, new address[](0)) { revert("old balance counted"); } catch {}
    }
}
