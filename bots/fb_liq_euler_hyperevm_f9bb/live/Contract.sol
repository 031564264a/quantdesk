// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Euler v2（EVK の vault ＋ EVC）の清算を 1 つのトランザクションで行う契約（bots/fb_liq_euler_hyperevm_f9bb、2026-12-18 Fable。
/// 中身は bots/fb_liq_euler_arb_0a1e の EulerFlashLiquidator と同じ。変えたのはこの説明だけ）。
/// まねた相手：HyperEVM の清算人の契約 0x57685c9d77cb356fdb3c1c26e89301d8545ac393（送り主 0xe40f7de154c04c774b207289b5fed1c3a77984b6、関数 0x88118e0f）。
///   プール 0x6c9a33e3b592c0d65b3ba59355d5be0d38259285 から USDC を先に受け取る → Euler の借入 vault 0xf9bb65e113418292d1a3555515fbd64637a0be18 の清算 →
///   担保 vault 0x23bf20b4d6e280eaca58826a541c9ee5401bd357 の持分を引き出す → プール 0xd727866efc12da4b80ab3c3f9aef90eb80026364 で WHYPE に替える → 払って閉じる。
///   証拠の取引 0x4d482ef52967a16648d62b920d711fa9b152a51a561e40934b54403ad9c594a4（ブロック 54159430、USDC 7.060951 が残る）。
///   こちらは同じ清算を Morpho（HyperEVM）のフラッシュローンで借りて行う。
/// スワップと安全の作りは AaveForkLiquidator（fb_liq_aavefork_arb）を写した。Euler の手順は公式の清算 bot と同じ
/// （controller を有効にする → liquidate → repay → controller を外す → 担保 vault の持分を redeem）。
/// 流れ：
///   1. 借入の資産を Morpho Blue の flashLoan で借りる（手数料なし）
///   2. EVC.enableController → EVC.batch［借入 vault.liquidate（借金と担保の持分を引き受ける）→ repay（引き受けた借金を全部返す）→
///      disableController］。batch の終わりに借金が残っていればここでリバート
///   3. 担保 vault の持分を全部 redeem して中身（担保の資産）を受け取る（vault に現金が無ければリバート）
///   4. ルート（最大 3 段、プール直）で借入の資産に替える
///   5. 借りた分を返す → 残りが利益。利益が 0 か minProfit 未満なら全体がリバート。利益はその取引の中で owner へ
/// 1 回の最大損失の保証（guarantor: flashloan_revert）：清算の失敗・引き出せない・換金不足・利益不足はどれもリバートし、失うのはガス代だけ。
/// 利益は借りた通貨そのもの（借入の資産の残高の増分）で数える。オラクルの評価額は使わない。担保も持分も持ち続けない。
/// 呼べるのは owner だけ。Morpho・プールのコールバックは、自分が始めた清算の中で、いま呼んでいる相手からだけ受け付ける。
/// owner・morpho・evc はストレージ（slot 0〜2）。デプロイ前に state override で仮のアドレスに置いて試算できる。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IMorphoFlash {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}

interface IEVC {
    struct BatchItem {
        address targetContract;
        address onBehalfOfAccount;
        uint256 value;
        bytes data;
    }

    function enableController(address account, address vault) external;
    function batch(BatchItem[] calldata items) external;
}

interface IEVault {
    function asset() external view returns (address);
    function liquidate(address violator, address collateral, uint256 repayAssets, uint256 minYieldBalance) external;
    function repay(uint256 amount, address receiver) external returns (uint256);
    function disableController() external;
    function redeem(uint256 shares, address receiver, address owner_) external returns (uint256);
}

/// ルートの 1 段：pool に tokenIn を渡して tokenOut を受け取る。
/// kind は quantdesk のほかの契約と同じ番号（0 = 集中流動性（Uniswap v3 型）、3 = Uniswap v2 型のペア（手数料 0.3%）、
/// 5 = Curve の stableswap（exchange(int128,int128,uint256,uint256)。まねた相手が使った型））。
struct Hop {
    address pool;
    uint8 kind;
    address tokenOut;
}

interface ICLPool {
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1);
}

interface IUniV2Pair {
    function getReserves() external view returns (uint112, uint112, uint32);
    function swap(uint256 amount0Out, uint256 amount1Out, address to, bytes calldata data) external;
}

interface ICurvePool {
    function coins(uint256 i) external view returns (address);
    function exchange(int128 i, int128 j, uint256 dx, uint256 minDy) external;
}

contract EulerFlashLiquidator {
    address public owner; // slot 0
    address public morpho; // slot 1：Morpho Blue（フラッシュローンの貸し手）
    address public evc; // slot 2：Euler の Ethereum Vault Connector
    uint256 private active; // slot 3：flashLiquidate の実行中だけ 1
    address private curPool; // slot 4：いま swap を呼んでいる集中流動性プール
    address private curTokenIn; // slot 5：そのプールに払うトークン

    uint160 private constant MIN_SQRT = 4295128740; // TickMath.MIN_SQRT_RATIO + 1
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341; // MAX_SQRT_RATIO - 1

    event Liquidated(address indexed violator, address debtVault, address collVault, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error NotEnoughProfit(uint256 got, uint256 need);
    error SwapShort(uint256 got, uint256 need);
    error NoYield();
    error BadRoute();
    error TokenCallFailed();

    constructor(address owner_, address morpho_, address evc_) {
        owner = owner_;
        morpho = morpho_;
        evc = evc_;
    }

    /// 清算を 1 回。repay は引き受ける借金の量（借入 vault の checkLiquidation の maxRepay 以下）。
    /// route は担保の資産 → 借入の資産（同じ資産なら空）。利益（借入の資産の増分）が 0 か minProfit 未満ならリバート。
    /// 名前は vault の liquidate と分けてある（送る係がソースから関数のセレクタを作るとき、取り違えないように）。
    function flashLiquidate(
        address debtVault,
        address collVault,
        address violator,
        uint256 repay,
        Hop[] calldata route,
        uint256 minProfit
    )
        external
        returns (uint256 profit)
    {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        address debt = IEVault(debtVault).asset();
        address coll = IEVault(collVault).asset();
        if (route.length > 3) revert BadRoute();
        if (route.length == 0 ? coll != debt : route[route.length - 1].tokenOut != debt) revert BadRoute();
        active = 1;
        uint256 before = IERC20(debt).balanceOf(address(this));
        IMorphoFlash(morpho).flashLoan(debt, repay, abi.encode(debtVault, collVault, violator, debt, coll, route));
        uint256 afterBal = IERC20(debt).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit == 0 || profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        active = 0;
        _transfer(debt, owner, afterBal);
        emit Liquidated(violator, debtVault, collVault, profit);
    }

    /// Morpho Blue のフラッシュローンのコールバック。返済は Morpho が引き取る（承認する）。
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external {
        if (msg.sender != morpho || active != 1) revert BadCallback();
        (address debtVault, address collVault, address violator, address debt, address coll, Hop[] memory route) =
            abi.decode(data, (address, address, address, address, address, Hop[]));
        _seize(debtVault, collVault, violator, debt, assets);
        // 担保 vault の持分を全部、中身に替える（controller を外したあとなので口座の検査は無い）
        uint256 shares = IERC20(collVault).balanceOf(address(this));
        if (shares == 0) revert NoYield();
        IEVault(collVault).redeem(shares, address(this), address(this));
        if (route.length > 0) {
            address tokenIn = coll;
            uint256 amt = IERC20(coll).balanceOf(address(this));
            for (uint256 i = 0; i < route.length; i++) {
                amt = _swap(route[i], tokenIn, amt);
                tokenIn = route[i].tokenOut;
            }
        }
        uint256 have = IERC20(debt).balanceOf(address(this));
        if (have < assets) revert SwapShort(have, assets);
        _approve(debt, morpho, assets);
    }

    /// EVC の batch で「清算 → 引き受けた借金を全部返す → controller を外す」。借金が残れば disableController がリバートする。
    function _seize(address debtVault, address collVault, address violator, address debt, uint256 assets) private {
        IEVC(evc).enableController(address(this), debtVault);
        _approve(debt, debtVault, assets);
        IEVC.BatchItem[] memory items = new IEVC.BatchItem[](3);
        items[0] = IEVC.BatchItem(debtVault, address(this), 0, abi.encodeCall(IEVault.liquidate, (violator, collVault, assets, 0)));
        items[1] = IEVC.BatchItem(debtVault, address(this), 0, abi.encodeCall(IEVault.repay, (type(uint256).max, address(this))));
        items[2] = IEVC.BatchItem(debtVault, address(this), 0, abi.encodeCall(IEVault.disableController, ()));
        IEVC(evc).batch(items);
        _approve(debt, debtVault, 0);
    }

    function _swap(Hop memory h, address tokenIn, uint256 amountIn) private returns (uint256 out) {
        if (amountIn == 0 || h.tokenOut == tokenIn) revert BadRoute();
        uint256 b0 = IERC20(h.tokenOut).balanceOf(address(this));
        bool zeroForOne = tokenIn < h.tokenOut; // token0 はアドレスの小さい方
        if (h.kind == 0) {
            curPool = h.pool;
            curTokenIn = tokenIn;
            ICLPool(h.pool).swap(address(this), zeroForOne, int256(amountIn), zeroForOne ? MIN_SQRT : MAX_SQRT, "");
            curPool = address(0);
            curTokenIn = address(0);
        } else if (h.kind == 3) {
            (uint112 r0, uint112 r1,) = IUniV2Pair(h.pool).getReserves();
            (uint256 rIn, uint256 rOut) = zeroForOne ? (uint256(r0), uint256(r1)) : (uint256(r1), uint256(r0));
            uint256 x = amountIn * 997;
            out = x * rOut / (rIn * 1000 + x);
            _transfer(tokenIn, h.pool, amountIn);
            (uint256 o0, uint256 o1) = zeroForOne ? (uint256(0), out) : (out, uint256(0));
            IUniV2Pair(h.pool).swap(o0, o1, address(this), "");
        } else if (h.kind == 5) {
            (int128 i, int128 j) = _curveIndex(h.pool, tokenIn, h.tokenOut);
            _approve(tokenIn, h.pool, amountIn);
            ICurvePool(h.pool).exchange(i, j, amountIn, 0); // 下限は最後の SwapShort・NotEnoughProfit が守る
            _approve(tokenIn, h.pool, 0);
        } else {
            revert BadRoute();
        }
        out = IERC20(h.tokenOut).balanceOf(address(this)) - b0;
    }

    /// Curve のプールの中で tokenIn・tokenOut が何番目か（最大 4 通貨）。どちらかが無ければリバート。
    function _curveIndex(address pool, address tokenIn, address tokenOut) private view returns (int128 i, int128 j) {
        i = -1;
        j = -1;
        for (uint256 k = 0; k < 4; k++) {
            try ICurvePool(pool).coins(k) returns (address c) {
                if (c == tokenIn) i = int128(int256(k));
                if (c == tokenOut) j = int128(int256(k));
            } catch {
                break;
            }
        }
        if (i < 0 || j < 0) revert BadRoute();
    }

    /// 集中流動性プールのコールバック：いま呼んでいるプールにだけ、渡すと決めたトークンを、求められた量だけ払う。
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();
        uint256 pay = amount0Delta > 0 ? uint256(amount0Delta) : uint256(amount1Delta);
        _transfer(curTokenIn, msg.sender, pay);
    }

    /// 契約に残ったトークン（担保 vault の持分を含む）を owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        _transfer(token, owner, amount);
    }

    // USDT のように bool を返さないトークンにも対応する
    function _transfer(address token, address to, uint256 amount) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(0xa9059cbb, to, amount));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }

    // USDT は 0 でない承認を直接変えられないので、いったん 0 にしてから設定する
    function _approve(address token, address spender, uint256 amount) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(0x095ea7b3, spender, 0));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
        if (amount == 0) return;
        (ok, ret) = token.call(abi.encodeWithSelector(0x095ea7b3, spender, amount));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }
}
