// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// FolioBidder：Reserve の指数トークン（Folio）の入れ替えの競売を、元手なしの 1 取引で落札する。
//   Folio.bid（呼び戻しつき）→ 売り物が先に届く → 売り物を WETH に替える → 代金のトークンを必要な量だけ買う → Folio に払う → 残った WETH を owner へ。
//   WETH の増分が minProfit に届かない・売り物や代金のトークンが残る・途中のどれかが失敗するときは、取引ごと取り消し（失うのはガス代だけ）。
//   売り場は Uniswap v3 の形（Slipstream・Pancake v3 を含む）と、フックの無い Uniswap v4。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IWETH {
    function deposit() external payable;
    function withdraw(uint256) external;
}

interface IFolio {
    function bid(uint256 auctionId, address sellToken, address buyToken, uint256 sellAmount, uint256 maxBuyAmount, bool withCallback, bytes calldata data) external returns (uint256);
}

interface IV3Pool {
    function swap(address to, bool zeroForOne, int256 amount, uint160 limit, bytes calldata data) external returns (int256, int256);
}

struct PoolKey { address currency0; address currency1; uint24 fee; int24 tickSpacing; address hooks; }
struct SwapParams { bool zeroForOne; int256 amountSpecified; uint160 sqrtPriceLimitX96; }

interface IPoolManager {
    function unlock(bytes calldata data) external returns (bytes memory);
    function swap(PoolKey memory key, SwapParams memory p, bytes calldata hookData) external returns (int256);
    function sync(address currency) external;
    function settle() external payable returns (uint256);
    function take(address currency, address to, uint256 amount) external;
}

contract FolioBidder {
    // kind：0＝Uniswap v3 の形、1＝Uniswap v4（相手は native の ETH）、2＝Uniswap v4（相手は WETH）。bps：その売り場に回す割合（最後の 1 つは残り全部）
    struct Leg { uint8 kind; address pool; uint24 fee; int24 spacing; uint16 bps; }

    address public owner;
    address public weth;
    address public manager;
    address private folio_;     // いま落札している Folio（それ以外のときは 0）
    address private pool_;      // いま交換している v3 のプール（それ以外のときは 0）
    address private pay_;       // その交換で払うトークン

    uint160 private constant MIN_SQRT = 4295128740;
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341;

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadLegs();
    error Leftover(address token, uint256 amount);
    error BuyShort(uint256 have, uint256 need);
    error NotEnough(int256 got, uint256 min);
    error TokenCallFailed();

    constructor(address _owner, address _weth, address _manager) {
        owner = _owner;
        weth = _weth;
        manager = _manager;
    }

    receive() external payable {}

    modifier onlyOwner() {
        if (msg.sender != owner) revert NotOwner();
        _;
    }

    function take(address folio, uint256 auctionId, address[2] calldata pair, uint256[3] calldata amounts, Leg[] calldata sells, Leg[] calldata buys)
        external onlyOwner returns (uint256 profit)
    {
        // pair＝(売り物, 代金のトークン)、amounts＝(受け取る量, 払う量の上限, WETH の最低利益)
        if (folio_ != address(0)) revert Busy();
        address w = weth;
        if (pair[0] == pair[1] || (pair[0] == w) != (sells.length == 0) || (pair[1] == w) != (buys.length == 0)) revert BadLegs();
        uint256 w0 = _bal(w);
        uint256[2] memory b0 = [_bal(pair[0]), _bal(pair[1])];
        folio_ = folio;
        _bid(auctionId, pair, amounts, abi.encode(pair[0], b0, sells, buys));
        folio_ = address(0);
        for (uint256 i; i < 2; ++i) {
            if (pair[i] != w && _bal(pair[i]) != b0[i]) revert Leftover(pair[i], _bal(pair[i]));
        }
        int256 got = int256(_bal(w)) - int256(w0);
        if (got <= 0 || uint256(got) < amounts[2]) revert NotEnough(got, amounts[2]);
        profit = uint256(got);
        _send(w, owner, profit);
    }

    function _bid(uint256 auctionId, address[2] calldata pair, uint256[3] calldata amounts, bytes memory data) private {
        IFolio(folio_).bid(auctionId, pair[0], pair[1], amounts[0], amounts[1], true, data);
    }

    // Folio が売り物を渡した直後に呼ぶ。ここで buyAmount を払えば落札が成り立つ
    function bidCallback(address buyToken, uint256 buyAmount, bytes calldata data) external {
        if (msg.sender != folio_ || folio_ == address(0)) revert BadCallback();
        (address sell, uint256[2] memory b0, Leg[] memory sells, Leg[] memory buys) = abi.decode(data, (address, uint256[2], Leg[], Leg[]));
        uint256 n = sells.length;
        if (n > 0) {
            uint256 all = _bal(sell) - b0[0];
            for (uint256 i; i < n; ++i) {
                uint256 x = i == n - 1 ? _bal(sell) - b0[0] : all * sells[i].bps / 10000;
                if (x > 0) _swap(sells[i], sell, weth, -int256(x));
            }
        }
        n = buys.length;
        for (uint256 i; i < n; ++i) {
            uint256 have = _bal(buyToken) - b0[1];
            uint256 y = i == n - 1 ? (buyAmount > have ? buyAmount - have : 0) : buyAmount * buys[i].bps / 10000;
            if (y > 0) _swap(buys[i], weth, buyToken, int256(y));
        }
        if (n > 0 && _bal(buyToken) - b0[1] < buyAmount) revert BuyShort(_bal(buyToken) - b0[1], buyAmount);
        _send(buyToken, msg.sender, buyAmount);
    }

    // amount：マイナス＝渡す量が決まっている、プラス＝受け取る量が決まっている（v4 と同じ。v3 は逆なので符号を変える）
    function _swap(Leg memory g, address tin, address tout, int256 amount) private {
        if (g.kind == 0) {
            bool z = tin < tout;
            pool_ = g.pool;
            pay_ = tin;
            IV3Pool(g.pool).swap(address(this), z, -amount, z ? MIN_SQRT : MAX_SQRT, "");
            pool_ = address(0);
            pay_ = address(0);
        } else {
            IPoolManager(manager).unlock(abi.encode(g, tin, tout, amount));
        }
    }

    function uniswapV3SwapCallback(int256 d0, int256 d1, bytes calldata) external {
        if (msg.sender != pool_ || pool_ == address(0)) revert BadCallback();
        _send(pay_, msg.sender, uint256(d0 > 0 ? d0 : d1));
    }

    function pancakeV3SwapCallback(int256 d0, int256 d1, bytes calldata) external {
        if (msg.sender != pool_ || pool_ == address(0)) revert BadCallback();
        _send(pay_, msg.sender, uint256(d0 > 0 ? d0 : d1));
    }

    // PoolManager は unlock を呼んだ契約だけを呼び戻す。unlock を呼ぶのは落札の途中の _swap だけ
    function unlockCallback(bytes calldata data) external returns (bytes memory) {
        if (msg.sender != manager || folio_ == address(0)) revert BadCallback();
        (Leg memory g, address tin, address tout, int256 amount) = abi.decode(data, (Leg, address, address, int256));
        address w = weth;
        address cin = g.kind == 1 && tin == w ? address(0) : tin;
        address cout = g.kind == 1 && tout == w ? address(0) : tout;
        bool z = cin < cout;
        int256 d = IPoolManager(msg.sender).swap(PoolKey(z ? cin : cout, z ? cout : cin, g.fee, g.spacing, address(0)), SwapParams(z, amount, z ? MIN_SQRT : MAX_SQRT), "");
        int128 a0 = int128(d >> 128);
        int128 a1 = int128(d);
        uint256 owe = uint256(-int256(z ? a0 : a1));
        uint256 due = uint256(int256(z ? a1 : a0));
        if (cin == address(0)) {
            IWETH(w).withdraw(owe);
            IPoolManager(msg.sender).settle{value: owe}();
        } else {
            IPoolManager(msg.sender).sync(cin);
            _send(cin, msg.sender, owe);
            IPoolManager(msg.sender).settle();
        }
        IPoolManager(msg.sender).take(cout, address(this), due);
        if (cout == address(0)) IWETH(w).deposit{value: due}();
        return "";
    }

    // 手違いで届いたものを owner に戻す（ふだんは何も残らない）
    function rescue(address token, uint256 amount) external onlyOwner {
        _send(token, owner, amount);
    }

    function _bal(address t) private view returns (uint256) {
        return IERC20(t).balanceOf(address(this));
    }

    function _send(address t, address to, uint256 amount) private {
        (bool ok, bytes memory r) = t.call(abi.encodeWithSignature("transfer(address,uint256)", to, amount));
        if (!ok || (r.length > 0 && !abi.decode(r, (bool)))) revert TokenCallFailed();
    }
}
