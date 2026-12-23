// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Dolomite（Berachain）の清算を、元手なしの 1 取引で行う契約（bots/fb_liq_dolomite_bera、2026-12-23 稼ぎ手 earner-pc）。
/// まねた相手：0x8defac3f807375bc078748f0c2d18d580e333b89（証拠の取引 0x9d7986f9ce30a21bbc3a8d30e38333e4890dd7f7053f1daf2e80a14166de80a6、
///   5,076.32 BUSD を受け取り 4,886.53 を返して +189.8）。普通の口座から、プロトコルの代行 0x8564f36e… を呼び、担保を外の売り場で売っている。
/// 違うのは売り方だけ：相手は外の経路計算の API を使う。この契約は自分が「売り手」の役もして、渡された v3 のプールで直接売る。
/// 流れ：代行を呼ぶ → 代行が割れた口座の担保を割引で受け取り、この契約に渡す（exchange）→ プールで売って借金の通貨にして返す
///   → 自分の口座の残り（＝利益）を引き出し、要れば換金できる通貨に替えて、同じ取引の中で owner へ送る。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：売った額が借金に足りない・担保が残る・利益が minProfit 未満は、どれもリバート。失うのはガス代だけ。
/// 呼べるのは owner だけ。owner・margin・proxy はストレージ（slot 0〜2）。デプロイ前に state override で試算できる。
interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IPool {
    function token0() external view returns (address);
    function token1() external view returns (address);
    function swap(address to, bool zeroForOne, int256 amount, uint160 limit, bytes calldata data) external returns (int256, int256);
}

struct Info {
    address owner;
    uint256 number;
}

struct Wei {
    bool sign;
    uint256 value;
}

struct AssetAmount {
    bool sign;
    uint8 denomination;
    uint8 ref;
    uint256 value;
}

struct ActionArgs {
    uint8 actionType;
    uint256 accountId;
    AssetAmount amount;
    uint256 primaryMarketId;
    uint256 secondaryMarketId;
    address otherAddress;
    uint256 otherAccountId;
    bytes data;
}

struct Trader {
    uint8 traderType;
    uint256 makerAccountIndex;
    address trader;
    bytes tradeData;
}

struct Maker {
    address owner;
    uint256 number;
    uint8 from;
    uint8 to;
}

struct Params {
    Info solid;
    Info liquid;
    uint256[] path;
    uint256 input;
    uint256 minOutput;
    Trader[] traders;
    Maker[] makers;
    uint256 expiry;
    bool withdrawAll;
}

/// 売り方の 1 本：share は 1 万分率（最後の 1 本は残り全部）。pools は順に通る v3 のプール。
struct Leg {
    uint256 share;
    address[] pools;
}

interface IDolomite {
    function operate(Info[] calldata accounts, ActionArgs[] calldata actions) external;
    function getAccountWei(Info calldata account, uint256 marketId) external view returns (Wei memory);
    function getMarketTokenAddress(uint256 marketId) external view returns (address);
}

contract DolomiteSelfTrader {
    address public owner; // slot 0
    address public margin; // slot 1：DolomiteMargin
    address public proxy; // slot 2：清算の代行
    address private pool; // slot 3：いま呼び戻しを待っているプール
    bool private busy; // slot 3：清算の途中だけ真

    event Liquidated(address indexed account, uint256 owedMarket, uint256 heldMarket, uint256 profit);

    error NotOwner();
    error NotAllowed();
    error NotEnoughProfit(uint256 got, uint256 need);
    error Leftover(uint256 market, bool sign, uint256 value);
    error TokenCallFailed();

    constructor(address owner_, address margin_, address proxy_) {
        owner = owner_;
        margin = margin_;
        proxy = proxy_;
    }

    /// 清算を 1 回。input は受け取る担保の量（最大値なら代行が決める）、minOut は売って得る下限。
    /// exitPool が 0 でなければ、利益を最後にそのプールで別の通貨へ替える。owner に届く量が minProfit 未満ならリバート。
    function liquidate(
        Info calldata account,
        uint256 owedMarket,
        uint256 heldMarket,
        uint256 input,
        uint256 minOut,
        Leg[] calldata legs,
        address exitPool,
        uint256 minProfit
    ) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        busy = true;
        _callProxy(account, owedMarket, heldMarket, input, minOut, abi.encode(legs));
        busy = false;
        Info memory me = Info(address(this), 0);
        Wei memory left = IDolomite(margin).getAccountWei(me, heldMarket);
        if (left.value != 0) revert Leftover(heldMarket, left.sign, left.value);
        address token = _withdraw(me, owedMarket);
        profit = IERC20(token).balanceOf(address(this));
        if (exitPool != address(0)) {
            (token, profit) = _swap(exitPool, token, profit);
        }
        if (profit < minProfit || profit == 0) revert NotEnoughProfit(profit, minProfit);
        _send(token, owner, profit);
        emit Liquidated(account.owner, owedMarket, heldMarket, profit);
    }

    function _callProxy(Info calldata account, uint256 owed, uint256 held, uint256 input, uint256 minOut, bytes memory legs) private {
        Params memory p;
        p.solid = Info(address(this), 0);
        p.liquid = account;
        p.path = new uint256[](2);
        p.path[0] = held;
        p.path[1] = owed;
        p.input = input;
        p.minOutput = minOut;
        p.traders = new Trader[](1);
        p.traders[0].trader = address(this); // traderType 0：外の売り手
        p.traders[0].tradeData = legs;
        // 0x507a5249：代行の清算の関数（並びは証拠の取引から読んだ）
        (bool ok, bytes memory ret) = proxy.call(abi.encodeWithSelector(0x507a5249, p));
        if (!ok) {
            assembly {
                revert(add(ret, 32), mload(ret))
            }
        }
    }

    /// DolomiteMargin から呼ばれる売り手の役。担保（taker）はもう届いている。売って得た通貨（maker）を margin が引き取れるようにする。
    function exchange(address, address, address maker, address taker, uint256 amount, bytes calldata order)
        external
        returns (uint256 got)
    {
        if (msg.sender != margin || !busy) revert NotAllowed();
        (uint256 minOut, bytes memory inner) = abi.decode(order, (uint256, bytes));
        Leg[] memory legs = abi.decode(inner, (Leg[]));
        uint256 rest = amount;
        for (uint256 i; i < legs.length; i++) {
            uint256 x = i + 1 == legs.length ? rest : amount * legs[i].share / 10_000;
            rest -= x;
            address t = taker;
            for (uint256 j; j < legs[i].pools.length; j++) (t, x) = _swap(legs[i].pools[j], t, x);
            if (t != maker) revert NotAllowed();
            got += x;
        }
        if (got < minOut) revert NotEnoughProfit(got, minOut);
        _call(maker, abi.encodeWithSelector(0x095ea7b3, margin, got));
    }

    function _swap(address p, address tokenIn, uint256 amount) private returns (address out, uint256 got) {
        address t0 = IPool(p).token0();
        bool zero = tokenIn == t0;
        out = zero ? IPool(p).token1() : t0;
        pool = p;
        (int256 a, int256 b) =
            IPool(p).swap(address(this), zero, int256(amount), zero ? 4295128740 : 1461446703485210103287273052203988822378723970341, abi.encode(tokenIn));
        pool = address(0);
        // 売り切れなかった（プールの端に当たった）ときは取り消す
        if (uint256(zero ? a : b) != amount) revert TokenCallFailed();
        got = uint256(-(zero ? b : a));
    }

    function uniswapV3SwapCallback(int256 a, int256 b, bytes calldata data) external {
        if (msg.sender != pool) revert NotAllowed();
        _send(abi.decode(data, (address)), msg.sender, uint256(a > 0 ? a : b));
    }

    /// 自分の口座の残りを全部、この契約へ引き出す。
    function _withdraw(Info memory me, uint256 market) private returns (address token) {
        token = IDolomite(margin).getMarketTokenAddress(market);
        Info[] memory accounts = new Info[](1);
        accounts[0] = me;
        ActionArgs[] memory actions = new ActionArgs[](1);
        actions[0].actionType = 1; // 引き出し
        actions[0].amount.ref = 1; // 残りが 0 になるまで
        actions[0].primaryMarketId = market;
        actions[0].otherAddress = address(this);
        IDolomite(margin).operate(accounts, actions);
    }

    function _send(address token, address to, uint256 amount) private {
        _call(token, abi.encodeWithSelector(0xa9059cbb, to, amount));
    }

    function _call(address token, bytes memory data) private {
        (bool ok, bytes memory ret) = token.call(data);
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }

    /// 契約に残った通貨を owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        _send(token, owner, amount);
    }
}
