// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

import {DlendLiquidator, Hop} from "../../live/Contract.sol";

/// 偽の dUSD（手数料 0 のフラッシュ発行）・Pool・Curve で、DlendLiquidator の計算と守りを確かめる。RPC は使わない。

contract Token {
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    uint256 public fee;

    function mint(address to, uint256 v) external {
        balanceOf[to] += v;
    }

    function setFee(uint256 v) external {
        fee = v;
    }

    function approve(address s, uint256 v) external returns (bool) {
        allowance[msg.sender][s] = v;
        return true;
    }

    function transfer(address to, uint256 v) external returns (bool) {
        balanceOf[msg.sender] -= v;
        balanceOf[to] += v;
        return true;
    }

    function transferFrom(address a, address to, uint256 v) external returns (bool) {
        allowance[a][msg.sender] -= v;
        balanceOf[a] -= v;
        balanceOf[to] += v;
        return true;
    }

    // OpenZeppelin の ERC20FlashMint と同じ順：発行 → 呼び返し → 承認の分を減らす → 燃やす
    function flashLoan(address r, address t, uint256 v, bytes calldata data) external returns (bool) {
        balanceOf[r] += v;
        (bool ok, bytes memory ret) = r.call(abi.encodeWithSignature("onFlashLoan(address,address,uint256,uint256,bytes)", msg.sender, t, v, fee, data));
        if (!ok) {
            assembly {
                revert(add(ret, 32), mload(ret))
            }
        }
        require(abi.decode(ret, (bytes32)) == keccak256("ERC3156FlashBorrower.onFlashLoan"), "bad ret");
        allowance[r][address(this)] -= v + fee;
        balanceOf[r] -= v + fee;
        return true;
    }
}

contract Pool {
    uint256 public cap; // 返せる上限（借金）
    uint256 public rate; // 担保 / 借入（1e18 = 1:1）

    constructor(uint256 cap_, uint256 rate_) {
        cap = cap_;
        rate = rate_;
    }

    function liquidationCall(address coll, address debt, address, uint256 amt, bool) external {
        require(cap > 0, "45");
        if (amt > cap) amt = cap;
        cap -= amt;
        Token(debt).transferFrom(msg.sender, address(this), amt);
        Token(coll).transfer(msg.sender, amt * rate / 1e18);
    }
}

contract Curve {
    Token[2] public t;
    uint256 public bps;
    uint256 public eat = 10000; // 受け取る割合（10000 未満なら売り残しが出る）

    constructor(Token a, Token b, uint256 bps_) {
        t[0] = a;
        t[1] = b;
        bps = bps_;
    }

    function setEat(uint256 v) external {
        eat = v;
    }

    function _ex(uint256 i, uint256 j, uint256 dx) private returns (uint256 dy) {
        dx = dx * eat / 10000;
        t[i].transferFrom(msg.sender, address(this), dx);
        dy = dx * bps / 10000;
        t[j].transfer(msg.sender, dy);
    }

    function exchange(int128 i, int128 j, uint256 dx, uint256) external returns (uint256) {
        return _ex(uint256(uint128(i)), uint256(uint128(j)), dx);
    }

    function exchange(uint256 i, uint256 j, uint256 dx, uint256) external returns (uint256) {
        return _ex(i, j, dx);
    }
}

contract Vault {
    Token public a; // 元の通貨
    Token public s; // 持ち分

    constructor(Token a_, Token s_) {
        a = a_;
        s = s_;
    }

    // 1 持ち分 = 1.25。Fraxtal の窓口と同じで、持ち分は承認で引き取る
    function deposit(uint256 v, address to) external returns (uint256) {
        a.transferFrom(msg.sender, address(this), v);
        s.transfer(to, v * 100 / 125);
        return v * 100 / 125;
    }

    function redeem(uint256 v, address to, address from) external returns (uint256) {
        s.transferFrom(from, address(this), v);
        a.transfer(to, v * 125 / 100);
        return v * 125 / 100;
    }
}

contract DlendLiquidatorTest {
    Token d;
    Token c;
    Token f;
    Token u;
    Pool p;
    Curve cd;
    Curve df;
    Curve fu;
    DlendLiquidator L;
    address constant USER = address(0xBEEF);

    function setUp() public {
        d = new Token();
        c = new Token();
        f = new Token();
        u = new Token();
        p = new Pool(1000e6, 1.05e18);
        c.mint(address(p), 1e12);
        cd = new Curve(c, d, 9990);
        df = new Curve(d, f, 10000);
        fu = new Curve(f, u, 9900);
        d.mint(address(cd), 1e12);
        f.mint(address(df), 1e12);
        u.mint(address(fu), 1e12);
        L = new DlendLiquidator(address(this), address(p), address(d));
    }

    function _r(uint8 kind) private view returns (Hop[] memory r) {
        r = new Hop[](1);
        r[0] = Hop(address(cd), kind, 0, 1, address(d));
    }

    function _e() private view returns (Hop[] memory r) {
        r = new Hop[](2);
        r[0] = Hop(address(df), 0, 0, 1, address(f));
        r[1] = Hop(address(fu), 1, 0, 1, address(u));
    }

    function _try(address coll, uint256 amt, Hop[] memory r, Hop[] memory e, uint256 min) private returns (bool ok, bytes4 err) {
        bytes memory ret;
        (ok, ret) = address(L).call(abi.encodeCall(L.liquidate, (coll, USER, amt, r, e, min)));
        if (!ok && ret.length >= 4) err = bytes4(ret);
    }

    function _empty() private view {
        require(d.balanceOf(address(L)) == 0 && c.balanceOf(address(L)) == 0 && f.balanceOf(address(L)) == 0 && u.balanceOf(address(L)) == 0, "left in contract");
    }

    // 1,000 を返す → 担保 1,050 → dUSD 1,048.95 → 利益 48.95 → frxUSD 48.95 → USDC 48.4605
    function test_exact_profit_to_owner() public {
        uint256 got = L.liquidate(address(c), USER, 1000e6, _r(0), _e(), 48460500);
        require(got == 48460500 && u.balanceOf(address(this)) == 48460500, "profit");
        _empty();
    }

    function test_uint_kind_and_no_exit() public {
        Hop[] memory none;
        require(L.liquidate(address(c), USER, 1000e6, _r(1), none, 1) == 48950000 && d.balanceOf(address(this)) == 48950000, "profit");
        _empty();
    }

    // Pool が 1,000 で頭打ちにしても、多く発行した分はそのまま返る
    function test_more_than_pool_takes() public {
        require(L.liquidate(address(c), USER, 5000e6, _r(0), _e(), 1) == 48460500, "profit");
        _empty();
    }

    function test_one_short_of_min_profit_reverts() public {
        (bool ok, bytes4 err) = _try(address(c), 1000e6, _r(0), _e(), 48460501);
        require(!ok && err == DlendLiquidator.NotEnoughProfit.selector, "min");
        require(u.balanceOf(address(this)) == 0 && p.cap() == 1000e6, "state moved");
    }

    function test_bad_sale_cannot_repay() public {
        cd = new Curve(c, d, 9000);
        d.mint(address(cd), 1e12);
        (bool ok, bytes4 err) = _try(address(c), 1000e6, _r(0), _e(), 0);
        require(!ok && err == DlendLiquidator.SwapShort.selector, "short");
    }

    function test_leftover_reverts() public {
        cd.setEat(9990);
        (bool ok, bytes4 err) = _try(address(c), 1000e6, _r(0), _e(), 0);
        require(!ok && err == DlendLiquidator.Leftover.selector, "left");
        cd.setEat(10000);
        fu.setEat(9990);
        (ok, err) = _try(address(c), 1000e6, _r(0), _e(), 0);
        require(!ok && err == DlendLiquidator.Leftover.selector, "exit left");
    }

    function test_flash_fee_is_paid() public {
        d.setFee(8950000);
        Hop[] memory none;
        require(L.liquidate(address(c), USER, 1000e6, _r(0), none, 1) == 40000000, "fee");
    }

    // 前からあった残高は利益に数えず、動かさない
    function test_old_balance_is_untouched() public {
        d.mint(address(L), 7);
        c.mint(address(L), 9);
        require(L.liquidate(address(c), USER, 1000e6, _r(0), _e(), 1) == 48460500, "profit");
        require(d.balanceOf(address(L)) == 7 && c.balanceOf(address(L)) == 9, "touched");
        L.rescue(address(d), 7);
        require(d.balanceOf(address(this)) == 7, "rescue");
    }

    function test_only_owner_and_only_dusd_calls_back() public {
        DlendLiquidator X = new DlendLiquidator(address(1), address(p), address(d));
        Hop[] memory none;
        (bool ok, bytes memory ret) = address(X).call(abi.encodeCall(X.liquidate, (address(c), USER, 1, _r(0), none, 0)));
        require(!ok && bytes4(ret) == DlendLiquidator.NotOwner.selector, "owner");
        (ok, ret) = address(X).call(abi.encodeCall(X.rescue, (address(c), 1)));
        require(!ok && bytes4(ret) == DlendLiquidator.NotOwner.selector, "rescue owner");
        (ok, ret) = address(L).call(abi.encodeCall(L.onFlashLoan, (address(L), address(d), 1, 0, abi.encode(address(c), USER, _r(0)))));
        require(!ok && bytes4(ret) == DlendLiquidator.BadCallback.selector, "callback");
        // 他人が dUSD のフラッシュ発行の受け取り先にこの契約を書いても、何も起きない
        (ok, ret) = address(d).call(abi.encodeCall(d.flashLoan, (address(L), address(d), 1, abi.encode(address(c), USER, _r(0)))));
        require(!ok && bytes4(ret) == DlendLiquidator.BadCallback.selector, "foreign flash");
    }

    // 担保 1,050 → 窓口に預けて 840 → 窓口で戻して 1,050 → dUSD 1,048.95。利益 48.95 → 窓口 39.16 → 窓口 48.95 → USDC 48.4605
    function test_vault_hops_both_ways() public {
        Token s = new Token();
        Vault cv = new Vault(c, s);
        Vault dv = new Vault(d, s);
        Vault fv = new Vault(f, s);
        s.mint(address(cv), 1e12);
        s.mint(address(dv), 1e12);
        f.mint(address(fv), 1e12);
        c.mint(address(cv), 1e12);
        Hop[] memory r = new Hop[](3);
        r[0] = Hop(address(cv), 2, 0, 0, address(s));
        r[1] = Hop(address(cv), 3, 0, 0, address(c));
        r[2] = Hop(address(cd), 0, 0, 1, address(d));
        Hop[] memory e = new Hop[](3);
        e[0] = Hop(address(dv), 2, 0, 0, address(s));
        e[1] = Hop(address(fv), 3, 0, 0, address(f));
        e[2] = Hop(address(fu), 1, 0, 1, address(u));
        require(L.liquidate(address(c), USER, 1000e6, r, e, 1) == 48460500, "profit");
        _empty();
        require(s.balanceOf(address(L)) == 0 && s.allowance(address(L), address(cv)) == 0 && c.allowance(address(L), address(cv)) == 0, "left");
    }

    function test_bad_route() public {
        Hop[] memory r = _r(4);
        Hop[] memory none;
        (bool ok, bytes4 err) = _try(address(c), 1000e6, r, none, 0);
        require(!ok && err == DlendLiquidator.BadRoute.selector, "kind");
        (ok, err) = _try(address(c), 1000e6, none, none, 0);
        require(!ok && err == DlendLiquidator.BadRoute.selector, "empty route");
    }
}
