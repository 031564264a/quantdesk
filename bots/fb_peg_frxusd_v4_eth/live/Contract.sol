// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// FrxPegV4：frxUSD の発行・償還（USDC と 1:1）と市場の値段の差を、元手なしの 1 取引で取る。fb_peg_frxusd_eth（FrxPeg）の軽い版。
//   全部の段を Uniswap v4 の PoolManager の unlock の中で動かし、段の間の持ち高は「PoolManager への貸し借り」のまま置く（借入の契約と、段ごとの受け渡しを減らす）。
//   USDC の残りが minProfit に届かない・途中の通貨に 1 でも貸し借りか手持ちが残る・どこかが失敗するときは、取引ごと取り消し（失うのはガス代だけ）。
interface IERC20 {
    function balanceOf(address) external view returns (uint256);
    function allowance(address, address) external view returns (uint256);
    function approve(address, uint256) external returns (bool);
    function transfer(address, uint256) external returns (bool);
}

struct PoolKey { address currency0; address currency1; uint24 fee; int24 tickSpacing; address hooks; }
struct SwapParams { bool zeroForOne; int256 amountSpecified; uint160 sqrtPriceLimitX96; }

interface IPoolManager {
    function unlock(bytes calldata data) external returns (bytes memory);
    function swap(PoolKey memory key, SwapParams memory params, bytes calldata hookData) external returns (int256);
    function sync(address currency) external;
    function settle() external returns (uint256);
    function take(address currency, address to, uint256 amount) external;
    function exttload(bytes32 slot) external view returns (bytes32);
}

interface IPool {
    function deposit(uint256, address) external returns (uint256);
    function redeem(uint256, address, address) external returns (uint256);
    function getAmountOut(uint256, address) external view returns (uint256);
    function executeVirtualOrders(uint256) external;
    function getReserves() external view returns (uint112, uint112, uint32);
    function swap(uint256, uint256, address, bytes calldata) external;
    function swap(address, bool, int256, uint160, bytes calldata) external returns (int256, int256);
    function exchange(int128, int128, uint256, uint256) external returns (uint256);
}

contract FrxPegV4 {
    // kind：0 発行、1 償還、2 Fraxswap、3 v2（準備金から計算）、4 Uniswap v3（V3_POOL だけ）、5 Curve（int128、0→1）、6 同（1→0）、9 Uniswap v4（pool = 手数料 << 32 | 刻み << 8 | 番号）
    // out：受け取りの行き先。0 PoolManager への貸し、1 この契約（次の段がそのまま使う）、2 次の段のプール（次の段がそのまま使う）
    // share：tin が USDC なら量そのもの。ほかは、いまの貸しのうち使う割合（1e18＝全部）。前の段の out が 1・2 なら使わない
    struct Leg { uint8 kind; uint8 out; address pool; address tin; address tout; uint256 share; }

    address public immutable owner;
    IPoolManager private constant M = IPoolManager(0x000000000004444c5dc75cB358380D2e3dE08A90);
    address private constant USDC = 0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48;
    address private constant V3_POOL = 0xE0554a476A092703abdB3Ef35c80e0D76d32939F;

    error Bad();
    error NotEnough(uint256 got, uint256 min);

    constructor(address _owner) {
        owner = _owner;
    }

    modifier onlyOwner() {
        if (msg.sender != owner) revert Bad();
        _;
    }

    function take(Leg[] calldata legs, uint256 minProfit) external onlyOwner {
        M.unlock(abi.encode(legs, minProfit));
    }

    function unlockCallback(bytes calldata data) external returns (bytes memory) {
        if (msg.sender != address(M)) revert Bad();
        (Leg[] memory legs, uint256 minProfit) = abi.decode(data, (Leg[], uint256));
        uint256 n = legs.length;
        uint256 last;
        bool held;
        for (uint256 i; i < n; ++i) {
            Leg memory g = legs[i];
            if (g.out == 2 && i + 1 == n) revert Bad();
            last = _leg(g, held, last, g.out == 0 ? address(M) : g.out == 1 ? address(this) : legs[i + 1].pool);
            held = g.out != 0;
        }
        if (held) revert Bad();
        int256 d = _credit(USDC);
        uint256 got = d > 0 ? uint256(d) : 0;
        if (got == 0 || got < minProfit) revert NotEnough(got, minProfit);
        M.take(USDC, owner, got);      // ほかの通貨に貸し借りが残っていれば、PoolManager が全体を取り消す
        return "";
    }

    // held：前の段の受け取りが、もうこの契約か、この段のプールにある（量は last）
    function _leg(Leg memory g, bool held, uint256 last, address to) private returns (uint256 y) {
        uint256 x = held ? last : g.tin == USDC ? g.share : uint256(_credit(g.tin)) * g.share / 1e18;
        if (g.kind == 9) {
            if (held || g.out != 0) revert Bad();
            return _v4(g, x);
        }
        if (g.out == 0) M.sync(g.tout);
        if (g.kind == 2 || g.kind == 3) y = _v2(g, held, x, to);
        else if (g.kind == 4) y = _v3(g, held, x, to);
        else y = _other(g, held, x, to);
        if (g.out == 0) M.settle();
    }

    function _v4(Leg memory g, uint256 x) private returns (uint256) {
        bool up = g.tin < g.tout;
        uint160 k = uint160(g.pool);
        PoolKey memory key = PoolKey(up ? g.tin : g.tout, up ? g.tout : g.tin, uint24(k >> 32), int24(uint24(k >> 8)), address(0));
        int256 d = M.swap(key, SwapParams(up, -int256(x), up ? 4295128740 : 1461446703485210103287273052203988822378723970341), "");
        // 途中で値段の端に当たって全部は売れなかったとき、残りは貸しのまま残り、最後に全体が取り消される
        return uint256(uint128(up ? int128(d) : int128(d >> 128)));
    }

    function _v2(Leg memory g, bool held, uint256 x, address to) private returns (uint256 y) {
        IPool p = IPool(g.pool);
        bool up = g.tin < g.tout;
        if (g.kind == 2) {
            p.executeVirtualOrders(block.timestamp);      // Fraxswap は時間で準備金が動く。先に今の時刻まで進めてから量を計算する
            y = p.getAmountOut(x, g.tin);
        } else {
            (uint256 a, uint256 b,) = p.getReserves();
            if (!up) (a, b) = (b, a);
            y = x * 997 * b / (a * 1000 + x * 997);
        }
        if (!held) M.take(g.tin, g.pool, x);
        p.swap(up ? 0 : y, up ? y : 0, to, "");
    }

    function _v3(Leg memory g, bool held, uint256 x, address to) private returns (uint256) {
        if (held || g.pool != V3_POOL) revert Bad();
        bool up = g.tin < g.tout;
        uint160 lim = up ? 4295128740 : 1461446703485210103287273052203988822378723970341;
        (int256 d0, int256 d1) = IPool(V3_POOL).swap(to, up, int256(x), lim, abi.encode(g.tin));
        return uint256(-(up ? d1 : d0));
    }

    function _other(Leg memory g, bool held, uint256 x, address to) private returns (uint256 y) {
        IPool p = IPool(g.pool);
        if (!held) M.take(g.tin, address(this), x);
        _allow(g.tin, g.pool, x);
        if (g.kind == 1) return p.redeem(x, to, address(this));
        if (g.kind == 0) return p.deposit(x, to);
        if (g.kind != 5 && g.kind != 6) revert Bad();
        y = p.exchange(g.kind == 5 ? int128(0) : int128(1), g.kind == 5 ? int128(1) : int128(0), x, 0);
        if (to != address(this) && !IERC20(g.tout).transfer(to, y)) revert Bad();
    }

    function uniswapV3SwapCallback(int256 d0, int256 d1, bytes calldata data) external {
        if (msg.sender != V3_POOL) revert Bad();
        M.take(abi.decode(data, (address)), msg.sender, uint256(d0 > 0 ? d0 : d1));
    }

    // 手違いで届いたものを owner に戻す（ふだんは何も残らない）
    function rescue(address token) external onlyOwner {
        if (!IERC20(token).transfer(owner, IERC20(token).balanceOf(address(this)))) revert Bad();
    }

    // PoolManager から見た、この契約の貸し（正）・借り（負）
    function _credit(address c) private view returns (int256) {
        return int256(uint256(M.exttload(keccak256(abi.encode(address(this), c)))));
    }

    // 契約に残高を置かないので、番地が決まっている相手への承認は残したままでよい（2 回目からのガスが減る）
    function _allow(address t, address to, uint256 x) private {
        if (IERC20(t).allowance(address(this), to) < x) IERC20(t).approve(to, type(uint256).max);
    }
}
