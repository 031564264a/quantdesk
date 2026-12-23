// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// QiDao（MAI の借金）の清算を、元手なしの 1 取引で取る契約・Avalanche（bots/fb_liq_qidao_avax、2026-12-23 稼ぎ手 earner-pc）。
/// 骨組みは bots/fb_liq_qidao_op/live/Contract.sol（QiDaoLiquidator）。変えたのは次だけ：
///   1. 借り先を Morpho から Balancer v2 の Vault に（手数料は Vault が言う額を返す）
///   2. MAI は WAVAX から直接買う（v3 型のプール・途中の通貨・leave・Curve・native の受け取りを消した）
/// まねた相手（1 取引で Balancer → MAI を買う → 清算 → Beefy の持ち分をほどく → 返す）：
///   0x3bab7d89d4265d2c6fa73faf221858fd03e871d23a7b4ae03bd3554624c95272・0xd1bdf7c12ff7d3a2fd76c9dd3f5f188b5598ebaaa5d32b4b5bbe46274aa52515・
///   0x6244c6a15d0782b7c508f87a9d7ecf8350e6f35cf41121ba10dbc3e85b4b9576
/// 1 回の最大損失の保証（guarantor: atomic_revert）：利益不足・清算の失敗・MAI や担保の余りは、どれもリバート。失うのはガス代だけ。
/// 呼べるのは owner だけ。コールバックは、自分が始めた取引の中で、貸し手の Vault からだけ受け付ける。
/// owner・lender・weth（WAVAX）はストレージ（slot 0〜2）。デプロイ前に state override で仮の番地に置いて試算できる。
interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IBalancerVault {
    function flashLoan(address recipient, address[] calldata tokens, uint256[] calldata amounts, bytes calldata userData) external;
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

interface IUnwrap {
    function withdraw(uint256 shares) external;
}

/// 担保を WAVAX に戻す 1 段：target.withdraw（Beefy の持ち分をほどく）。
struct Step {
    address target;
    address tokenOut;
}

struct Job {
    address vault;
    uint256 id;
    bool two; // liquidateVault(uint256,uint256) の版
    address maiPool; // Uniswap v2 型のプール（MAI と WAVAX）
    uint256 maiFee; // その手数料（1 万分のいくつ）
    uint256 flashAmt;
    Step[] routeOut;
}

contract QiDaoLiquidator {
    address public owner; // slot 0
    address public lender; // slot 1
    address public weth; // slot 2
    uint256 private active; // slot 3：take の実行中だけ 1

    address private constant DEAD = 0x000000000000000000000000000000000000dEaD;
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

    constructor(address owner_, address lender_, address weth_) {
        owner = owner_;
        lender = lender_;
        weth = weth_;
    }

    /// 1 つの金庫を清算する。利益（WAVAX の増分）が minProfit 未満ならリバート。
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
        address[] memory toks = new address[](1);
        uint256[] memory amts = new uint256[](1);
        (toks[0], amts[0]) = (w, job.flashAmt);
        IBalancerVault(lender).flashLoan(address(this), toks, amts, abi.encode(job));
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

    /// Balancer の Vault のフラッシュローンのコールバック。返済は Vault へ送る。
    function receiveFlashLoan(address[] calldata tokens, uint256[] calldata amounts, uint256[] calldata fees, bytes calldata data) external {
        if (msg.sender != lender || active != 1) revert BadCallback();
        if (tokens.length != 1 || tokens[0] != weth) revert BadCallback();
        uint256 due = amounts[0] + fees[0];
        Job memory job = abi.decode(data, (Job));
        address tok = IQiVault(job.vault).collateral();
        uint256 amt = _liquidate(job, tok);
        for (uint256 k = 0; k < job.routeOut.length; k++) {
            amt = _step(job.routeOut[k], tok, amt);
            tok = job.routeOut[k].tokenOut;
        }
        if (tok != weth) revert BadRoute();
        uint256 have = _bal(tok);
        if (have < due) revert SwapShort(have, due);
        _transfer(tok, lender, due);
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
        if (pay != weth) revert BadRoute();
        _transfer(pay, address(p), need);
        p.swap(maiIs0 ? out : 0, maiIs0 ? 0 : out, address(this), "");
    }

    function _step(Step memory s, address tokenIn, uint256 amountIn) private returns (uint256) {
        if (amountIn == 0 || s.tokenOut == tokenIn) revert BadRoute();
        uint256 b0 = _bal(s.tokenOut);
        IUnwrap(s.target).withdraw(amountIn);
        return _bal(s.tokenOut) - b0;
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
