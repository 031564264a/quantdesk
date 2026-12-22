// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// FrxPeg：frxUSD の発行・償還（USDC と 1:1）と市場の値段の差を、元手なしの 1 取引で取る。
//   Morpho（手数料なし）で USDC を借りる → 渡された順に発行・交換・償還 → USDC を返す → 残りを owner へ。
//   USDC の残りが minProfit に届かない・途中の通貨が残る・どこかが失敗するときは、取引ごと取り消し（失うのはガス代だけ）。
interface IERC20 {
    function balanceOf(address) external view returns (uint256);
    function allowance(address, address) external view returns (uint256);
    function approve(address, uint256) external returns (bool);
    function transfer(address, uint256) external returns (bool);
}

interface IMorpho {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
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
    function exchange(uint256, uint256, uint256, uint256) external returns (uint256);
}

contract FrxPeg {
    // kind：0 発行、1 償還、2 Fraxswap（getAmountOut あり）、3 v2（準備金から計算）、4 Uniswap v3、5 Curve（int128、0→1）、6 同（1→0）、7 Curve（uint256、0→1）、8 同（1→0）
    // share：いま持っている tin のうち使う割合（1e18＝全部）
    struct Leg { uint8 kind; address pool; address tin; address tout; uint256 share; }

    address public immutable owner;
    address private constant MORPHO = 0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb;
    address private constant USDC = 0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48;
    address private pool_ = address(1);      // いま交換している v3 のプール（それ以外のときは 1）
    bool private on_;                        // take の途中だけ true

    error Bad();
    error NotEnough(uint256 got, uint256 min);

    constructor(address _owner) {
        owner = _owner;
    }

    modifier onlyOwner() {
        if (msg.sender != owner) revert Bad();
        _;
    }

    function take(Leg[] calldata legs, uint256 amount, uint256 minProfit) external onlyOwner {
        on_ = true;
        IMorpho(MORPHO).flashLoan(USDC, amount, abi.encode(legs));
        on_ = false;
        uint256 got = _bal(USDC);
        if (got == 0 || got < minProfit) revert NotEnough(got, minProfit);
        IERC20(USDC).transfer(owner, got);
    }

    function onMorphoFlashLoan(uint256 amount, bytes calldata data) external {
        if (msg.sender != MORPHO || !on_) revert Bad();
        Leg[] memory legs = abi.decode(data, (Leg[]));
        for (uint256 i; i < legs.length; ++i) _leg(legs[i]);
        for (uint256 i; i < legs.length; ++i) {
            if (legs[i].tin != USDC && _bal(legs[i].tin) != 0) revert Bad();      // 途中の通貨を残さない
        }
        _allow(USDC, MORPHO, amount);
    }

    function _leg(Leg memory g) private {
        uint256 x = _bal(g.tin) * g.share / 1e18;
        IPool p = IPool(g.pool);
        bool up = g.tin < g.tout;
        if (g.kind == 2 || g.kind == 3) {
            uint256 y;
            if (g.kind == 2) {
                p.executeVirtualOrders(block.timestamp);      // Fraxswap は時間で準備金が動く。先に今の時刻まで進めないと、量が合わず取り消しになる
                y = p.getAmountOut(x, g.tin);
            } else {
                (uint256 a, uint256 b,) = p.getReserves();
                if (!up) (a, b) = (b, a);
                y = x * 997 * b / (a * 1000 + x * 997);
            }
            if (!IERC20(g.tin).transfer(g.pool, x)) revert Bad();
            p.swap(up ? 0 : y, up ? y : 0, address(this), "");
            return;
        }
        if (g.kind == 4) {
            pool_ = g.pool;
            p.swap(address(this), up, int256(x), up ? 4295128740 : 1461446703485210103287273052203988822378723970341, abi.encode(g.tin));
            pool_ = address(1);
            return;
        }
        _allow(g.tin, g.pool, x);
        if (g.kind == 0) p.deposit(x, address(this));
        else if (g.kind == 1) p.redeem(x, address(this), address(this));
        else if (g.kind < 7) p.exchange(g.kind == 5 ? int128(0) : int128(1), g.kind == 5 ? int128(1) : int128(0), x, 0);
        else if (g.kind < 9) p.exchange(uint256(g.kind) - 7, 8 - uint256(g.kind), x, uint256(0));
        else revert Bad();
    }

    function uniswapV3SwapCallback(int256 d0, int256 d1, bytes calldata data) external {
        if (msg.sender != pool_) revert Bad();
        if (!IERC20(abi.decode(data, (address))).transfer(msg.sender, uint256(d0 > 0 ? d0 : d1))) revert Bad();
    }

    // 手違いで届いたものを owner に戻す（ふだんは何も残らない）
    function rescue(address token) external onlyOwner {
        if (!IERC20(token).transfer(owner, _bal(token))) revert Bad();
    }

    function _bal(address t) private view returns (uint256) {
        return IERC20(t).balanceOf(address(this));
    }

    // 契約に残高を置かないので、番地が決まっている相手への承認は残したままでよい（2 回目からのガスが減る）
    function _allow(address t, address to, uint256 x) private {
        if (IERC20(t).allowance(address(this), to) < x) IERC20(t).approve(to, type(uint256).max);
    }
}
