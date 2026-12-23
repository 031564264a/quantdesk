// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Morpho Blue（Unichain 0x8f5ae9cd…140a）の清算を 1 つの取引で行う契約（12-23 builder-fable-pc。まだ誰も中身を確かめていない）。
/// まねた相手：契約 0xa8fcef0f8959befccd10060df57e51fad3fb44cc の 0x7c0b5014…5434（担保 WBTC → native ETH → USDC を Uniswap v4 の PoolManager で 2 段に売り、+30.572497 USDC）。
/// 流れ：Morpho.liquidate → 担保がこの契約に届き onMorphoLiquidate → PoolManager.unlock → unlockCallback の中で担保を最大 3 段で借入の通貨に替える
///       → Morpho が返済額を引き取る → 残り（利益）を owner へ。元手は要らない（Morpho は先に担保を渡し、返済は呼び返しの後に引き取る。手数料なし）。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：
///   - 利益（借入の通貨の増分）が minProfit に届かなければ NotEnoughProfit で全体が取り消し。失うのはガス代だけ。
///   - 売った額が返済額に届かなければ SwapShort で取り消し。途中の通貨が PoolManager に残れば PoolManager が取り消す。
///   - 呼べるのは owner だけ。Morpho の呼び返しは自分が始めた清算の中だけ、PoolManager の呼び返しは自分が unlock を呼んでいる間だけ受け付ける。
///   - 使うプールは hooks なし（address(0)）だけ。知らない hook の契約を呼ばない。
/// owner・morpho・manager・weth はストレージ（slot 0〜3）。デプロイ前に state override で仮のアドレスに置いて試算できる。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IWETH {
    function withdraw(uint256) external;
}

struct MarketParams {
    address loanToken;
    address collateralToken;
    address oracle;
    address irm;
    uint256 lltv;
}

/// 道の 1 段：いまの通貨を、(fee, tickSpacing, hooks なし) の v4 のプールで currencyOut に替える。address(0) は native ETH。
/// fee == 0xffffff は「WETH を native にほどく」（最初の段だけ。currencyOut は address(0)）。
struct Hop {
    address currencyOut;
    uint24 fee;
    int24 tickSpacing;
}

struct PoolKey {
    address currency0;
    address currency1;
    uint24 fee;
    int24 tickSpacing;
    address hooks;
}

struct SwapParams {
    bool zeroForOne;
    int256 amountSpecified;
    uint160 sqrtPriceLimitX96;
}

interface IMorpho {
    function liquidate(MarketParams memory marketParams, address borrower, uint256 seizedAssets, uint256 repaidShares, bytes memory data)
        external
        returns (uint256, uint256);
}

interface IPoolManager {
    function unlock(bytes calldata data) external returns (bytes memory);
    function swap(PoolKey memory key, SwapParams memory params, bytes calldata hookData) external returns (int256);
    function sync(address currency) external;
    function settle() external payable returns (uint256);
    function take(address currency, address to, uint256 amount) external;
}

contract MorphoV4Liquidator {
    address public owner; // slot 0
    address public morpho; // slot 1
    address public manager; // slot 2：Uniswap v4 の PoolManager
    address public weth; // slot 3
    uint256 private active; // slot 4：0 = 何もしていない、1 = liquidate の中、2 = unlock の中

    uint24 private constant UNWRAP = 0xffffff;
    uint160 private constant MIN_SQRT = 4295128740;
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341;

    event Liquidated(address indexed borrower, address loan, address collateral, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error NotEnoughProfit(uint256 got, uint256 need);
    error SwapShort(uint256 got, uint256 need);
    error BadRoute();
    error TokenCallFailed();

    constructor(address owner_, address morpho_, address manager_, address weth_) {
        owner = owner_;
        morpho = morpho_;
        manager = manager_;
        weth = weth_;
    }

    /// WETH をほどいたときの native を受け取る（同じ取引の中で PoolManager に払う。残れば rescue で owner へ）。
    receive() external payable {}

    /// 清算を 1 回。seizedAssets か repaidShares のどちらか一方だけを 0 でなくする（Morpho の決まり）。
    /// route は担保 → 借入の通貨（1〜3 段）。最後の段の currencyOut は借入の通貨。利益が minProfit 未満なら取り消し。利益は owner に送る。
    function liquidate(MarketParams calldata mp, address borrower, uint256 seizedAssets, uint256 repaidShares, Hop[] calldata route, uint256 minProfit)
        external
        returns (uint256 profit)
    {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (route.length == 0 || route.length > 3 || route[route.length - 1].currencyOut != mp.loanToken || mp.loanToken == address(0)) revert BadRoute();
        active = 1;
        uint256 before = IERC20(mp.loanToken).balanceOf(address(this));
        IMorpho(morpho).liquidate(mp, borrower, seizedAssets, repaidShares, abi.encode(mp.collateralToken, mp.loanToken, route));
        uint256 afterBal = IERC20(mp.loanToken).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        active = 0;
        if (afterBal > 0) _transfer(mp.loanToken, owner, afterBal);
        emit Liquidated(borrower, mp.loanToken, mp.collateralToken, profit);
    }

    /// Morpho の呼び返し：担保は受け取り済み。v4 で借入の通貨に替え、返済額 repaidAssets を承認する。
    function onMorphoLiquidate(uint256 repaidAssets, bytes calldata data) external {
        if (msg.sender != morpho || active != 1) revert BadCallback();
        (address cur, address loan, Hop[] memory route) = abi.decode(data, (address, address, Hop[]));
        uint256 amount = IERC20(cur).balanceOf(address(this));
        uint256 start = 0;
        if (route[0].fee == UNWRAP) {
            if (cur != weth || route[0].currencyOut != address(0) || route.length < 2) revert BadRoute();
            IWETH(weth).withdraw(amount);
            cur = address(0);
            start = 1;
        }
        if (amount == 0) revert BadRoute();
        active = 2;
        IPoolManager(manager).unlock(abi.encode(cur, amount, start, route));
        active = 1;
        uint256 have = IERC20(loan).balanceOf(address(this));
        if (have < repaidAssets) revert SwapShort(have, repaidAssets);
        _approve(loan, morpho, repaidAssets);
    }

    /// PoolManager の呼び返し：段ごとに全量を売り（途中の通貨は PoolManager の帳簿の上で相殺される）、最初の通貨を払い、最後の通貨を受け取る。
    function unlockCallback(bytes calldata data) external returns (bytes memory) {
        if (msg.sender != manager || active != 2) revert BadCallback();
        (address cIn, uint256 amountIn, uint256 start, Hop[] memory route) = abi.decode(data, (address, uint256, uint256, Hop[]));
        address cur = cIn;
        uint256 amount = amountIn;
        for (uint256 i = start; i < route.length; i++) {
            Hop memory h = route[i];
            if (h.fee == UNWRAP || h.currencyOut == cur) revert BadRoute();
            bool up = cur < h.currencyOut; // currency0 は番地の小さい方（native = 0 がいちばん小さい）
            int256 d = IPoolManager(msg.sender).swap(
                PoolKey(up ? cur : h.currencyOut, up ? h.currencyOut : cur, h.fee, h.tickSpacing, address(0)),
                SwapParams(up, -int256(amount), up ? MIN_SQRT : MAX_SQRT),
                ""
            );
            (int128 dIn, int128 dOut) = up ? (int128(d >> 128), int128(d)) : (int128(d), int128(d >> 128));
            // 売り切れなかった（値段の端に当たった）・受け取りが無いときは取り消し
            if (dIn >= 0 || uint256(uint128(-dIn)) != amount || dOut <= 0) revert BadRoute();
            amount = uint256(uint128(dOut));
            cur = h.currencyOut;
        }
        if (cIn == address(0)) {
            IPoolManager(msg.sender).settle{value: amountIn}();
        } else {
            IPoolManager(msg.sender).sync(cIn);
            _transfer(cIn, msg.sender, amountIn);
            IPoolManager(msg.sender).settle();
        }
        IPoolManager(msg.sender).take(cur, address(this), amount);
        return "";
    }

    /// 契約に残ったトークン・native を owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        if (token == address(0)) {
            (bool ok,) = owner.call{value: amount}("");
            if (!ok) revert TokenCallFailed();
        } else {
            _transfer(token, owner, amount);
        }
    }

    function _transfer(address token, address to, uint256 amount) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(0xa9059cbb, to, amount));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }

    function _approve(address token, address spender, uint256 amount) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(0x095ea7b3, spender, 0));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
        if (amount == 0) return;
        (ok, ret) = token.call(abi.encodeWithSelector(0x095ea7b3, spender, amount));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }
}
