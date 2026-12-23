// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// QiDao（MAI の借金）の清算を、元手なしの 1 取引で取る契約（bots/fb_liq_qidao_op、2026-12-23 作り手 builder-pc）。
/// まねた相手：Optimism の契約 0x04c9024b33b9e327bd0b7b3c4b1a31afc1b0a0c8（証拠の取引 0xddacfc026995ab09ef0cf7fc73f64cd065f4e9572dfa9a0692af7f3726f31776・
///   0xe3b088cf39040173520addcf833b40d044d9ac063b480aa1ea0666dd31d06066・0x787ba6d51737d818240bd0dbb95593079c8bc16284733b91a12457b34b3dbcc7）。
/// 流れ：
///   1. Morpho Blue のフラッシュローン（手数料なし）で WETH を借りる
///   2. 金庫が求める MAI（checkCost）をちょうど買う：WETH → USDC（v3 型、出る量を指定）→ MAI（Velodrome v2 の売り場、出る量を指定）
///   3. liquidateVault → getPaid。担保が届く
///   4. 担保を WETH に戻す（ほどく・売る）。借りた分を返す。残りの WETH が利益
/// 相手と違う所：MAI を多めに買わず、要る量だけ買う（相手の契約には MAI が 560 枚残っていた）。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：利益不足・清算の失敗・MAI や担保の余りは、どれもリバート。失うのはガス代だけ。
/// 呼べるのは owner だけ。コールバックは、自分が始めた取引の中で、いま呼んでいる相手からだけ受け付ける。
/// owner・morpho・weth はストレージ（slot 0〜2）。デプロイ前に state override で仮の番地に置いて試算できる。
interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IWETH {
    function deposit() external payable;
}

interface IMorphoFlash {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}

interface IQiVault {
    function mai() external view returns (address);
    function collateral() external view returns (address);
    function checkCost(uint256 id) external view returns (uint256);
    function liquidateVault(uint256 id) external;
    function liquidateVault(uint256 id, uint256 front) external;
    function getPaid() external;
}

interface IV2Pool {
    function token0() external view returns (address);
    function token1() external view returns (address);
    function getReserves() external view returns (uint256, uint256, uint256);
    function swap(uint256 amount0Out, uint256 amount1Out, address to, bytes calldata data) external;
}

interface ICLPool {
    function swap(address recipient, bool zeroForOne, int256 amountSpecified, uint160 sqrtPriceLimitX96, bytes calldata data)
        external
        returns (int256 amount0, int256 amount1);
}

interface IUnwrap {
    function leave(uint256 shares) external;
    function withdraw(uint256 shares) external;
    function remove_liquidity_one_coin(uint256 lp, int128 i, uint256 minOut) external returns (uint256);
}

/// 担保を WETH に戻す 1 段。kind 0 = v3 型のプールで売る、1 = target.leave、2 = target.withdraw、3 = Curve の target から 0 番目（ETH）で引き出す。
struct Step {
    uint8 kind;
    address target;
    address tokenOut;
}

struct Job {
    address vault;
    uint256 id;
    bool two; // liquidateVault(uint256,uint256) の版
    address maiPool; // Velodrome v2 の値動き型（stable でない）のプール
    uint256 maiFee; // その手数料（1 万分のいくつ）
    address midPool; // maiPool の相手が WETH でないとき、WETH → 相手 を買う v3 型のプール
    uint256 flashAmt;
    Step[] routeOut;
}

contract QiDaoLiquidator {
    address public owner; // slot 0
    address public morpho; // slot 1
    address public weth; // slot 2
    uint256 private active; // slot 3：take の実行中だけ 1
    address private curPool; // slot 4
    address private curTokenIn; // slot 5

    address private constant DEAD = 0x000000000000000000000000000000000000dEaD;
    uint160 private constant MIN_SQRT = 4295128740; // TickMath.MIN_SQRT_RATIO + 1
    uint160 private constant MAX_SQRT = 1461446703485210103287273052203988822378723970341; // MAX_SQRT_RATIO - 1
    uint256 private constant EXTRA = 1000; // 利息の丸めに備えて多めに買う MAI（1e-15 枚）

    event Taken(address indexed vault, uint256 indexed id, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadRoute();
    error NotLiquidatable();
    error NotEnoughProfit(uint256 got, uint256 need);
    error SwapShort(uint256 got, uint256 need);
    error Leftover(address token, uint256 amount);
    error TokenCallFailed();

    constructor(address owner_, address morpho_, address weth_) {
        owner = owner_;
        morpho = morpho_;
        weth = weth_;
    }

    receive() external payable {}

    /// 1 つの金庫を清算する。利益（WETH の増分）が minProfit 未満ならリバート。
    function take(Job calldata job, uint256 minProfit) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        active = 1;
        address w = weth;
        address mai = IQiVault(job.vault).mai();
        address col = IQiVault(job.vault).collateral();
        uint256 before = _bal(w);
        uint256 mai0 = _bal(mai);
        uint256 col0 = _bal(col);
        IMorphoFlash(morpho).flashLoan(w, job.flashAmt, abi.encode(job));
        uint256 afterBal = _bal(w);
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit || profit == 0) revert NotEnoughProfit(profit, minProfit);
        // 換金できない通貨を手元に残さない
        if (_bal(mai) > mai0) revert Leftover(mai, _bal(mai) - mai0);
        if (col != w && _bal(col) > col0) revert Leftover(col, _bal(col) - col0);
        active = 0;
        _transfer(w, owner, afterBal);
        emit Taken(job.vault, job.id, profit);
    }

    /// Morpho Blue のフラッシュローンのコールバック。返済は Morpho が引き取る（承認する）。
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external {
        if (msg.sender != morpho || active != 1) revert BadCallback();
        Job memory job = abi.decode(data, (Job));
        address tok = IQiVault(job.vault).collateral();
        uint256 amt = _liquidate(job, tok);
        for (uint256 k = 0; k < job.routeOut.length; k++) {
            amt = _step(job.routeOut[k], tok, amt);
            tok = job.routeOut[k].tokenOut;
        }
        if (tok != weth) revert BadRoute();
        uint256 have = _bal(tok);
        if (have < assets) revert SwapShort(have, assets);
        _approve(tok, morpho, assets);
    }

    /// 要る MAI を買い、清算し、担保を引き出す。届いた担保の量を返す。
    function _liquidate(Job memory job, address col) private returns (uint256) {
        IQiVault v = IQiVault(job.vault);
        address mai = v.mai();
        uint256 mai0 = _bal(mai);
        uint256 cost = v.checkCost(job.id);
        if (cost == 0) revert NotLiquidatable(); // 健全な金庫は 0 が返る
        _buyMai(job, mai, cost + EXTRA);
        uint256 c0 = _bal(col);
        _approve(mai, job.vault, cost + EXTRA);
        if (job.two) v.liquidateVault(job.id, 0);
        else v.liquidateVault(job.id);
        _approve(mai, job.vault, 0);
        v.getPaid();
        uint256 dust = _bal(mai) - mai0;
        if (dust > 0 && dust <= EXTRA) _transfer(mai, DEAD, dust);
        return _bal(col) - c0;
    }

    /// MAI をちょうど out だけ買う。払う量は、プールの手元の量と手数料から計算する（x*y=k）。
    function _buyMai(Job memory job, address mai, uint256 out) private {
        IV2Pool p = IV2Pool(job.maiPool);
        bool maiIs0 = p.token0() == mai;
        address pay = maiIs0 ? p.token1() : p.token0();
        (uint256 r0, uint256 r1,) = p.getReserves();
        (uint256 rIn, uint256 rOut) = maiIs0 ? (r1, r0) : (r0, r1);
        if (out >= rOut || job.maiFee >= 10000) revert BadRoute();
        uint256 net = out * rIn / (rOut - out) + 1;
        uint256 need = net * 10000 / (10000 - job.maiFee) + 2;
        if (pay == weth) {
            _transfer(pay, address(p), need);
        } else {
            uint256 b0 = _bal(pay);
            _v3(job.midPool, weth, pay, -int256(need));
            if (_bal(pay) - b0 != need) revert SwapShort(_bal(pay) - b0, need);
            _transfer(pay, address(p), need);
        }
        p.swap(maiIs0 ? out : 0, maiIs0 ? 0 : out, address(this), "");
    }

    function _step(Step memory s, address tokenIn, uint256 amountIn) private returns (uint256) {
        if (amountIn == 0 || s.tokenOut == tokenIn) revert BadRoute();
        uint256 b0 = _bal(s.tokenOut);
        if (s.kind == 0) {
            _v3(s.target, tokenIn, s.tokenOut, int256(amountIn));
        } else if (s.kind == 1) {
            IUnwrap(s.target).leave(amountIn);
        } else if (s.kind == 2) {
            IUnwrap(s.target).withdraw(amountIn);
        } else if (s.kind == 3) {
            IUnwrap(s.target).remove_liquidity_one_coin(amountIn, 0, 0);
        } else {
            revert BadRoute();
        }
        if (address(this).balance > 0) IWETH(weth).deposit{value: address(this).balance}(); // ETH で届いた分
        return _bal(s.tokenOut) - b0;
    }

    /// amount が正なら渡す量、負なら受け取る量。
    function _v3(address pool, address tokenIn, address tokenOut, int256 amount) private {
        bool zeroForOne = tokenIn < tokenOut; // token0 は番地の小さい方
        curPool = pool;
        curTokenIn = tokenIn;
        ICLPool(pool).swap(address(this), zeroForOne, amount, zeroForOne ? MIN_SQRT : MAX_SQRT, "");
        curPool = address(0);
        curTokenIn = address(0);
    }

    /// いま呼んでいるプールにだけ、渡すと決めた通貨を、求められた量だけ払う。
    function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {
        if (msg.sender != curPool || curPool == address(0) || active != 1) revert BadCallback();
        _transfer(curTokenIn, msg.sender, amount0Delta > 0 ? uint256(amount0Delta) : uint256(amount1Delta));
    }

    /// 契約に残った通貨を owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        _transfer(token, owner, amount);
    }

    function _bal(address token) private view returns (uint256) {
        return IERC20(token).balanceOf(address(this));
    }

    function _transfer(address token, address to, uint256 amount) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(0xa9059cbb, to, amount));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }

    function _approve(address token, address spender, uint256 amount) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(0x095ea7b3, spender, amount));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }
}
