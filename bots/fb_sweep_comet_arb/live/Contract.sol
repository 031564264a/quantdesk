// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Compound v3（Comet）が引き取った担保の割引売りを、着いた時の値段に合わせて買って売る契約。
/// いまの CometBuyer（buy：売る量を先に決める）との違い：
///   1. 売る量を、着いたブロックの値段で決める。割引の値段と釣り合う所まで売ったら止まる（Uniswap v3 の sqrtPriceLimitX96）。
///      見てから着くまでに値段や在庫が動いても、残っている分だけを取る。
///   2. 借りない。プールの swap は「先に受け取って、呼び戻しの中で払う」ので、受け取った base で担保を買い、その担保で払う。
///   3. 1 回の取引で、いくつもの在庫・いくつもの道を順に試す。だめな道・その道だけで損になる道は、その道だけ無かったことにする。
///   4. ガスの残高が少ないときは、利益の一部を native に替えて owner に渡す。
///   5. ガスが足りなくなっても、それまでに取れた分は持ち帰る（道ごとに、しめくくりの分のガスを残して呼ぶ）。
///      始めのガスが minGas より少なければ取り消す（道の失敗は取引の失敗にならないので、ガスの見積もりが、少ない道だけで足りる量を答えてしまうため）。
/// まねた相手：0xf000042d2b48921c234f15d167e7874f594f303e・0x48daab9f7ed6e3184c26d9ddaccc356d52d6237f
///   （担保を先に受け取って売り、その base で buyCollateral し、担保で返す。取引 0x4f897179…・0x2200ace6…、Arbitrum、2026-12-04 23 時 UTC）
/// 1 回の最大損失の保証（guarantor: atomic_revert）：owner に実際に渡った base の値打ちが minValue 未満なら全体を取り消す。失うのはガス代だけ。
/// 担保は、借りているプールへ Comet から直接渡る。途中の通貨が売れ残る道は取り消す。base は全部、その取引の中で owner へ渡る。
/// 呼べるのは owner だけ。プールの呼び戻しは、自分が始めた取引の中で、いま呼んでいる相手からだけ受け付ける。
/// owner・weth はストレージ（slot 0・1）。置く前に state override で仮のアドレスに置いて試算できる。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IWETH {
    function withdraw(uint256 amount) external;
}

interface IComet {
    function baseToken() external view returns (address);
    function getCollateralReserves(address asset) external view returns (uint256);
    function quoteCollateral(address asset, uint256 baseAmount) external view returns (uint256);
    function buyCollateral(address asset, uint256 minAmount, uint256 baseAmount, address recipient) external;
}

interface ICLPool {
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1);
}

/// 道の 1 段：pool に渡して tokenOut を受け取る。kind：0 = 値段を slot0() で読む型（Uniswap・Pancake・Sushi・Velodrome など）、1 = globalState() の型（Algebra）。
struct Hop {
    address pool;
    uint8 kind;
    address tokenOut;
}

/// 担保を base に戻す 1 本の道。値段の上限は pivot（いちばん浅いプール）で掛ける。割合はどれも 100 万分の 1。
struct Path {
    Hop[] hops; // 担保 → … → base
    uint8 pivot; // 値段の上限を掛けるプールの番号
    uint32 cut; // 道の手数料の合計
    uint32 part; // いまの値段と損得なしの値段の間のうち、pivot で進めてよい割合
    uint32 share; // 在庫のうち、この道で売ってよい割合
}

/// 1 つの在庫。
struct Lot {
    address comet;
    address asset;
    uint256 unit; // 割引の値段を聞くときの base の量
    uint256 rate; // base の最小単位の値打ち（100 万分の 1 ドル × 10^18）
    Path[] paths;
}

/// ガスの補充：token を pool で native に替えて owner へ（amount = 0 なら何もしない）。払うのは maxIn まで。
struct Fill {
    address token;
    address pool;
    uint256 amount;
    uint256 maxIn;
    uint256 from; // 値打ちの合計がこの額以上のときだけ補充する（minValue ＋ 補充で払う分。足りないのに補充して、全体を取り消しにしないため）
}

contract CometSweeper {
    address public owner; // slot 0
    address public weth; // slot 1：包んだ native
    uint256 private active; // slot 2：sweep の実行中だけ 1
    address private curPool; // slot 3：いま swap を呼んでいるプール
    bytes32 private sent; // slot 4：そのプールに渡したデータの指紋。呼び戻し 1 回で使えなくなる

    uint256 private constant PAY = 60_000; // 在庫 1 つにつき、base を owner へ渡すためのガス
    uint256 private constant ONE = 200_000; // これより少ないガスでは、次の道を始めない
    uint160 private constant MIN_SQRT = 4295128740; // TickMath.MIN_SQRT_RATIO + 1
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341; // MAX_SQRT_RATIO - 1

    event Swept(uint256 value);

    error NotOwner();
    error BadCallback();
    error Busy();
    error LowGas();
    error Unsold();
    error TooMuch();
    error TokenCallFailed();
    error NotEnoughProfit(uint256 got, uint256 need, uint256 gasUsed);

    struct Job {
        address comet;
        address asset;
        address base;
        uint256 unit;
        uint256 q; // base unit で買える担保の量
    }

    constructor(address owner_, address weth_) {
        owner = owner_;
        weth = weth_;
    }

    receive() external payable {}

    /// 在庫を順に、割引の値段と釣り合う所まで買って売る。値打ちの合計（100 万分の 1 ドル）が minValue 未満なら全体を取り消す。
    function sweep(Lot[] calldata lots, uint256 minValue, uint256 minGas, Fill calldata fill) external returns (uint256 value) {
        uint256 g0 = gasleft();
        if (msg.sender != owner) revert NotOwner();
        if (g0 < minGas) revert LowGas();
        if (active != 0) revert Busy();
        active = 1;
        uint256 keep = PAY * (lots.length + 1); // しめくくりに残すガス
        address[] memory bases = new address[](lots.length); // 始めに聞いた base。最後に渡すときも、聞き直さずにこれを使う
        for (uint256 i = 0; i < lots.length; i++) {
            bases[i] = IComet(lots[i].comet).baseToken();
            value += _lot(lots[i], bases[i], fill.amount == 0 ? keep : keep + ONE);
        }
        if (value < minValue) revert NotEnoughProfit(value, minValue, g0 - gasleft());
        if (fill.amount != 0 && value >= fill.from) _refill(fill, keep);
        curPool = address(0);
        sent = 0;
        active = 0;
        uint256 paid; // 実際に owner へ渡った base の値打ち（補充で native になった分は数えない）
        for (uint256 i = 0; i < lots.length; i++) {
            uint256 left = IERC20(bases[i]).balanceOf(address(this));
            if (left != 0) _transfer(bases[i], owner, left);
            paid += left * lots[i].rate / 1e18;
        }
        if (paid < minValue) revert NotEnoughProfit(paid, minValue, g0 - gasleft()); // 道や補充の相手が何をしても、ここで止まる
        emit Swept(value);
    }

    /// 1 つの在庫。→ 増えた base の値打ち
    function _lot(Lot calldata t, address base, uint256 keep) private returns (uint256) {
        if (gasleft() < keep + ONE) return 0;
        if (IComet(t.comet).getCollateralReserves(t.asset) == 0) return 0; // もう売り切れ
        Job memory j = Job(t.comet, t.asset, base, t.unit, 0);
        try IComet(t.comet).quoteCollateral(t.asset, t.unit) returns (uint256 q) {
            j.q = q;
        } catch {
            return 0;
        }
        if (j.q == 0) return 0;
        uint256 before = IERC20(j.base).balanceOf(address(this));
        uint256 c = _sqrt((t.unit << 128) / j.q) << 32; // 割引の値段：sqrt(base / 担保) × 2^96
        for (uint256 i = 0; i < t.paths.length; i++) {
            _path(j, c, t.paths[i], keep);
        }
        return (IERC20(j.base).balanceOf(address(this)) - before) * t.rate / 1e18;
    }

    /// 1 本の道。途中で取り消されたら、その道だけ無かったことにする。
    function _path(Job memory j, uint256 c, Path calldata p, uint256 keep) private {
        if (gasleft() < keep + ONE) return; // もう 1 本売る分のガスが無い
        (uint256 want, uint256 lim, address tokIn) = _plan(j, c, p);
        if (want == 0 || lim == 0) return; // もう儲からない
        Hop calldata h = p.hops[p.pivot];
        bool z = tokIn < h.tokenOut; // token0 はアドレスの小さい方
        bytes memory data = abi.encode(j, p.hops, p.pivot, 0);
        curPool = h.pool;
        sent = keccak256(data);
        _try(h.pool, keep, abi.encodeCall(ICLPool.swap, (address(this), z, int256(want), uint160(z ? lim : (1 << 192) / lim), data)));
    }

    /// → (pivot に入れる量の上限, 止める値段（sqrt(出る／入る) × 2^96。0 なら売らない）, pivot に入れるトークン)
    function _plan(Job memory j, uint256 s, Path calldata p) private view returns (uint256 want, uint256 lim, address tokIn) {
        if (p.cut >= 1e6 || p.part > 1e6) return (0, 0, tokIn); // ありえない割合：この道は使わない
        uint256 cur;
        address tok = j.asset;
        want = IComet(j.comet).getCollateralReserves(tok);
        uint256 dust = 3 * j.q / j.unit + want / j.q + 2; // 払いの切り上げのぶん。在庫ぴったりを買おうとすると、Comet に断られる
        want = want > dust ? want - dust : 0;
        for (uint256 i = 0; i < p.hops.length; i++) {
            uint256 r = _ratio(p.hops[i], tok); // sqrt(次 / いま) × 2^96
            if (r == 0) return (0, 0, tok); // 値段を読めないプール：この道は使わない
            unchecked { if (i < p.pivot) want = ((((want * r) >> 96) * r) >> 96); } // あふれても、その道が取り消しになるだけ
            if (i == p.pivot) (cur, tokIn) = (r, tok);
            else s = (s << 96) / r;
            tok = p.hops[i].tokenOut;
        }
        if (tok != j.base) return (0, 0, tok);
        want = want * p.share / 1e6;
        s = s * _sqrt(1e24 / (1e6 - p.cut)) / 1e9; // 損得なしの値段（手数料のぶん高い）
        if (cur > s) lim = cur - (cur - s) * p.part / 1e6;
    }

    /// いまの値段：sqrt(出る / 入る) × 2^96。読めなければ 0
    function _ratio(Hop calldata h, address tokIn) private view returns (uint256 r) {
        if (!_pair(h.pool, tokIn, h.tokenOut)) return 0; // 書いてある通貨と違うプールは使わない（担保や途中の通貨が残るため）
        r = _price(h.pool, h.kind);
        if (r != 0 && tokIn > h.tokenOut) r = (1 << 192) / r;
    }

    /// プールの 2 つの通貨が a と b か
    function _pair(address pool, address a, address b) private view returns (bool) {
        (bool x, bytes memory t0) = pool.staticcall(abi.encodeWithSelector(0x0dfe1681)); // token0()
        (bool y, bytes memory t1) = pool.staticcall(abi.encodeWithSelector(0xd21220a7)); // token1()
        if (!x || !y || t0.length < 32 || t1.length < 32) return false;
        if (a > b) (a, b) = (b, a);
        return abi.decode(t0, (uint256)) == uint160(a) && abi.decode(t1, (uint256)) == uint160(b);
    }

    /// プールの sqrtPriceX96。読めなければ 0
    function _price(address pool, uint8 kind) private view returns (uint256 r) {
        (bool ok, bytes memory ret) = pool.staticcall(abi.encodeWithSelector(kind == 1 ? bytes4(0xe76c01e4) : bytes4(0x3850c7bd)));
        if (ok && ret.length >= 32) r = abi.decode(ret, (uint256));
    }

    /// pivot でない段の値段の下限：いまの値段から 1 割まで（sqrt で 5%）。浅いプールを端まで売って、ガスを使い切らないため。
    function _far(Hop memory h, bool z) private view returns (uint160) {
        uint256 r = _price(h.pool, h.kind);
        return uint160(z ? r * 95 / 100 : r * 100 / 95);
    }

    /// プールの呼び戻し。受け取った分を base まで売り、その base で担保を買って、求められた分を払う。
    function _called(int256 d0, int256 d1, bytes calldata data) private {
        if (msg.sender != curPool || active != 1 || keccak256(data) != sent) revert BadCallback();
        sent = bytes32(uint256(1)); // 1 回の swap に、呼び戻しは 1 回だけ（0 に戻すより安い）
        uint256 owed = d0 > 0 ? uint256(d0) : uint256(d1);
        if (data.length == 64) {
            (address token, uint256 maxIn) = abi.decode(data, (address, uint256)); // 手元にあるものを売るだけのとき
            if (owed > maxIn) revert TooMuch();
            _transfer(token, msg.sender, owed);
            return;
        }
        (Job memory j, Hop[] memory hops, uint256 i, uint256 got) = abi.decode(data, (Job, Hop[], uint256, uint256));
        if (got == 0) {
            got = uint256(-(d0 > 0 ? d1 : d0)); // pivot の呼び戻し：先に受け取った分を base まで売る
            for (uint256 k = i + 1; k < hops.length; k++) {
                got = _sell(hops[k], hops[k - 1].tokenOut, got);
            }
        }
        if (i == 0) {
            uint256 x = owed * j.unit / j.q + 2; // 担保 owed の値段（切り上げ）
            if (x >= got) revert TooMuch(); // この道だけで損になる
            _approve(j.base, j.comet, x);
            IComet(j.comet).buyCollateral(j.asset, owed, x, msg.sender); // 担保は、借りているプールへ直接
        } else {
            Hop memory h = hops[i - 1];
            bool z = (i == 1 ? j.asset : hops[i - 2].tokenOut) < h.tokenOut;
            bytes memory next = abi.encode(j, hops, i - 1, got);
            curPool = h.pool;
            sent = keccak256(next);
            ICLPool(h.pool).swap(msg.sender, z, -int256(owed), _far(h, z), next);
        }
    }

    /// 手元の tokenIn を全部売る。売れ残ったら取り消す。
    function _sell(Hop memory h, address tokenIn, uint256 amount) private returns (uint256) {
        bool z = tokenIn < h.tokenOut;
        bytes memory data = abi.encode(tokenIn, amount);
        curPool = h.pool;
        sent = keccak256(data);
        (int256 a0, int256 a1) = ICLPool(h.pool).swap(address(this), z, int256(amount), _far(h, z), data);
        if (uint256(z ? a0 : a1) != amount) revert Unsold();
        return uint256(-(z ? a1 : a0));
    }

    function uniswapV3SwapCallback(int256 d0, int256 d1, bytes calldata data) external {
        if (msg.sender != curPool) revert BadCallback();
        _called(d0, d1, data);
    }

    function algebraSwapCallback(int256 d0, int256 d1, bytes calldata data) external {
        if (msg.sender != curPool) revert BadCallback();
        _called(d0, d1, data);
    }

    function pancakeV3SwapCallback(int256 d0, int256 d1, bytes calldata data) external {
        if (msg.sender != curPool) revert BadCallback();
        _called(d0, d1, data);
    }

    /// 利益の一部を native に替えて owner へ。替えられなければ（利益が足りない・売り場が無い）、何もしない。
    function _refill(Fill calldata f, uint256 keep) private {
        address w = weth;
        if (f.token != w) {
            if (gasleft() < keep + ONE / 2 || !_pair(f.pool, f.token, w)) return;
            bool z = f.token < w;
            bytes memory data = abi.encode(f.token, f.maxIn);
            curPool = f.pool;
            sent = keccak256(data);
            _try(f.pool, keep, abi.encodeCall(ICLPool.swap, (address(this), z, -int256(f.amount), z ? MIN_SQRT : MAX_SQRT, data)));
        }
        uint256 have = IERC20(w).balanceOf(address(this));
        if (have > f.amount) have = f.amount;
        if (have == 0) return;
        IWETH(w).withdraw(have);
        (bool ok,) = owner.call{value: have}("");
        if (!ok) revert TokenCallFailed();
    }

    /// プールを呼ぶ。だめでも（契約が無い・答えが短いときも）続ける。keep のガスは残す。
    function _try(address pool, uint256 keep, bytes memory data) private {
        (bool ok,) = pool.call{gas: gasleft() - keep}(data);
        ok;
    }

    /// 契約に残ったトークン（token = 0 なら native）を owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        if (token != address(0)) return _transfer(token, owner, amount);
        (bool ok,) = owner.call{value: amount}("");
        if (!ok) revert TokenCallFailed();
    }

    function _sqrt(uint256 x) private pure returns (uint256 y) {
        if (x == 0) return 0;
        // 2 のべきで近い所から始めて、ニュートン法で寄せる
        uint256 r = x;
        y = 1;
        if (r >> 128 > 0) { r >>= 128; y <<= 64; }
        if (r >> 64 > 0) { r >>= 64; y <<= 32; }
        if (r >> 32 > 0) { r >>= 32; y <<= 16; }
        if (r >> 16 > 0) { r >>= 16; y <<= 8; }
        if (r >> 8 > 0) { r >>= 8; y <<= 4; }
        if (r >> 4 > 0) { r >>= 4; y <<= 2; }
        if (r >> 2 > 0) y <<= 1;
        for (uint256 i = 0; i < 7; i++) {
            y = (y + x / y) >> 1;
        }
        if (y > x / y) y = x / y;
    }

    // USDT のように bool を返さないトークンにも対応する
    function _transfer(address token, address to, uint256 amount) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(0xa9059cbb, to, amount));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }

    // Comet は承認した分をちょうど引き取るので、承認は残らない
    function _approve(address token, address spender, uint256 amount) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(0x095ea7b3, spender, amount));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }
}
