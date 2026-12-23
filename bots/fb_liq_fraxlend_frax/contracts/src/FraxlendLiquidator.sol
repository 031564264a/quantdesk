// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Fraxtal の Fraxlend（借入 frxUSD）の清算を、元手なしの 1 取引で取る契約（bots/fb_liq_fraxlend_frax、2026-12-24 builder-pc）。paper の試算用で、未デプロイ。
/// まねた相手：0x26774a716eb5f0948dbd2f605aa52c3954f0d376 の 0xda49377881e9905334ffc988f556574019d53d6ccfab0db8e04d071b19ee59e7
///   （Balancer Vault から frxUSD を手数料 0 で借りる → liquidate → 担保 WFRAX を Curve で frxUSD に売る → 返す。塵の 1 件：残り 0.00000157 frxUSD）
/// 相手と違う所：残った frxUSD を同じ取引で payoutToken（USDC）へ替えて owner に渡す（frxUSD は送る係の「換金できるお金」の一覧に無い）。
/// 1 回の最大損失の保証（atomic_revert）：清算の失敗・換金不足・利益不足・売れ残りは、どれも取り消し。失うのはガス代だけ。
/// 呼べるのは owner だけ。Vault のコールバックは誰でも起こせるので、自分が始めた取引の中でだけ受け付ける。
/// owner・vault・payoutToken はストレージ（slot 0〜2）。デプロイ前に state override で仮の番地に置いて試算できる。
interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IVault {
    function flashLoan(address recipient, address[] calldata tokens, uint256[] calldata amounts, bytes calldata userData) external;
}

interface IFraxlendPair {
    function asset() external view returns (address);
    function collateralContract() external view returns (address);
    function liquidate(uint128 sharesToLiquidate, uint256 deadline, address borrower) external returns (uint256);
}

interface ICurveInt {
    function exchange(int128 i, int128 j, uint256 dx, uint256 minDy) external returns (uint256);
}

interface ICurveUint {
    function exchange(uint256 i, uint256 j, uint256 dx, uint256 minDy) external returns (uint256);
}

/// Curve の 1 段の売り。kind 0 は番号が int128、1 は uint256。
struct Hop {
    address pool;
    uint8 kind;
    uint8 i;
    uint8 j;
    address tokenOut;
}

struct Job {
    address pair;
    address borrower;
    uint128 shares; // 返す借金の持ち分
    uint256 flashAmt; // 借りる額（返す額より少し多く。余りはそのまま返す）
    Hop[] route; // 担保 → 借入の通貨
    Hop payout; // 残った借入の通貨 → payoutToken
}

contract FraxlendLiquidator {
    address public owner; // slot 0
    address public vault; // slot 1
    address public payoutToken; // slot 2
    uint256 private active; // slot 3：take の実行中だけ 1

    event Taken(address indexed pair, address indexed borrower, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadRoute();
    error NotEnoughProfit(uint256 got, uint256 need);
    error SwapShort(uint256 got, uint256 need);
    error Leftover(address token, uint256 amount);
    error TokenCallFailed();

    constructor(address owner_, address vault_, address payoutToken_) {
        owner = owner_;
        vault = vault_;
        payoutToken = payoutToken_;
    }

    /// 1 人の借り手を清算する。利益（payoutToken の増分）が minProfit 未満なら取り消し。
    function take(Job calldata job, uint256 minProfit) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        active = 1;
        address out = payoutToken;
        address loan = IFraxlendPair(job.pair).asset();
        address col = IFraxlendPair(job.pair).collateralContract();
        if (loan == out || col == out || col == loan || job.payout.tokenOut != out) revert BadRoute();
        uint256 out0 = _bal(out);
        uint256 loan0 = _bal(loan);
        uint256 col0 = _bal(col);
        address[] memory tokens = new address[](1);
        uint256[] memory amounts = new uint256[](1);
        (tokens[0], amounts[0]) = (loan, job.flashAmt);
        IVault(vault).flashLoan(address(this), tokens, amounts, abi.encode(job));
        uint256 loan1 = _bal(loan);
        if (loan1 <= loan0) revert SwapShort(loan1, loan0);
        _hop(job.payout, loan, loan1 - loan0);
        uint256 out1 = _bal(out);
        profit = out1 > out0 ? out1 - out0 : 0;
        if (profit < minProfit || profit == 0) revert NotEnoughProfit(profit, minProfit);
        if (_bal(loan) > loan0) revert Leftover(loan, _bal(loan) - loan0);
        if (_bal(col) > col0) revert Leftover(col, _bal(col) - col0);
        active = 0;
        _call(out, abi.encodeWithSelector(0xa9059cbb, owner, profit));
        emit Taken(job.pair, job.borrower, profit);
    }

    /// Balancer Vault のフラッシュローンのコールバック。借りた額と手数料をここで返す。
    function receiveFlashLoan(address[] calldata tokens, uint256[] calldata amounts, uint256[] calldata fees, bytes calldata data) external {
        if (msg.sender != vault || active != 1 || tokens.length != 1) revert BadCallback();
        active = 2; // 1 回の取引で 1 度だけ
        Job memory job = abi.decode(data, (Job));
        address loan = tokens[0];
        address col = IFraxlendPair(job.pair).collateralContract();
        uint256 before = _bal(loan) - amounts[0];
        uint256 col0 = _bal(col);
        _approve(loan, job.pair, amounts[0]);
        IFraxlendPair(job.pair).liquidate(job.shares, block.timestamp, job.borrower);
        _approve(loan, job.pair, 0);
        uint256 amt = _bal(col) - col0;
        address tok = col;
        for (uint256 k = 0; k < job.route.length; k++) {
            amt = _hop(job.route[k], tok, amt);
            tok = job.route[k].tokenOut;
        }
        if (tok != loan) revert BadRoute();
        uint256 due = amounts[0] + fees[0];
        uint256 have = _bal(loan) - before; // 前からあった残高は返済に使わない
        if (have < due) revert SwapShort(have, due);
        _call(loan, abi.encodeWithSelector(0xa9059cbb, vault, due));
    }

    function _hop(Hop memory h, address tokenIn, uint256 amountIn) private returns (uint256) {
        if (amountIn == 0 || h.tokenOut == tokenIn || h.kind > 1) revert BadRoute();
        uint256 in0 = _bal(tokenIn);
        uint256 b0 = _bal(h.tokenOut);
        _approve(tokenIn, h.pool, amountIn);
        if (h.kind == 0) ICurveInt(h.pool).exchange(int128(uint128(h.i)), int128(uint128(h.j)), amountIn, 0);
        else ICurveUint(h.pool).exchange(h.i, h.j, amountIn, 0);
        _approve(tokenIn, h.pool, 0);
        if (in0 - _bal(tokenIn) != amountIn) revert Leftover(tokenIn, _bal(tokenIn));
        return _bal(h.tokenOut) - b0;
    }

    /// 契約に残った通貨を owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        _call(token, abi.encodeWithSelector(0xa9059cbb, owner, amount));
    }

    function _bal(address token) private view returns (uint256) {
        return IERC20(token).balanceOf(address(this));
    }

    function _approve(address token, address spender, uint256 amount) private {
        _call(token, abi.encodeWithSelector(0x095ea7b3, spender, amount));
    }

    function _call(address token, bytes memory data) private {
        (bool ok, bytes memory ret) = token.call(data);
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }
}
