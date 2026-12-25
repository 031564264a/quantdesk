// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// fb_liq_impermax_tokdebt_op の本番用の契約（Optimism の Tarot。借金が現金でない側の清算）。手順は fb_liq_impermax_tokdebt_base（Base）の契約と同じ。
// まねた相手：Base の 0x7ea9cc581bd721335c7c51a47bec4f561aa57832（0x38c271c8b6cabcead7ec5c287848f2b4c2a5161b67e98e41c203026f0e2f6aa0、ブロック 74840817）。
// 1 取引：同じ通貨の別の貸し出し口から借りる（呼び返し tarotBorrow、手数料 0.01%）→ 返済して清算 → 担保 → 持ち分 → LP → 2 通貨
//   → 足りない分だけ現金で買う → 借りた先に返す → 余った通貨を現金に替える → 現金が minProfit 以上増えていなければ全部取り消し → 現金は全部 owner へ。
// owner だけが呼べる。呼び返しは、自分が始めた borrow の相手からだけ受ける。ETH は受け取らない。

interface IERC20 {
    function balanceOf(address a) external view returns (uint256);
}

interface IBorrowable {
    function borrow(address borrower, address receiver, uint256 amount, bytes calldata data) external;
    function liquidate(address borrower, address liquidator) external returns (uint256);
    function accrueInterest() external;
}

interface IRedeem {
    function redeem(address to) external returns (uint256);
}

interface IPair {
    function token0() external view returns (address);
    function getAmountOut(uint256 amountIn, address tokenIn) external view returns (uint256);
    function swap(uint256 amount0Out, uint256 amount1Out, address to, bytes calldata data) external;
    function burn(address to) external returns (uint256, uint256);
}

contract TarotTokenDebtLiquidator {
    address public owner;
    address private active;          // 今、自分が borrow を呼んでいる貸し出し口（呼び返しを受ける相手）

    struct Job {
        address source;              // 借りる先（同じ通貨の、別の池の貸し出し口）
        address debtBorrowable;      // 清算する借金の貸し出し口
        address otherBorrowable;     // 同じ池のもう片方（利息を帳簿に載せる）
        address collateral;
        address vault;               // 持ち分（VaultToken）。無ければ 0
        address pair;                // LP の組（担保の中身。売り買いもここ）
        address token;               // 借金の通貨
        address cash;                // 利益を数える通貨（組のもう片方）
        address borrower;
        uint256 repay;               // 借りて返済する額
        uint256 fee;                 // 借りた先に上乗せして返す額
        uint256 cashIn;              // 足りない通貨を買うのに使う現金（0 か多すぎれば、手元の現金を全部）
    }

    error NotOwner();
    error BadCallback();
    error NoProfit(uint256 got, uint256 want);
    error TransferFailed(address token);

    modifier onlyOwner() {
        if (msg.sender != owner) revert NotOwner();
        _;
    }

    constructor(address owner_) {
        owner = owner_;
    }

    function liquidate(Job calldata j, uint256 minProfit) external onlyOwner returns (uint256 profit) {
        if (minProfit == 0) revert NoProfit(0, 1);
        uint256 before = IERC20(j.cash).balanceOf(address(this));
        active = j.source;
        IBorrowable(j.source).borrow(address(this), address(this), j.repay, abi.encode(j));
        active = address(0);
        _swap(j.pair, j.token, IERC20(j.token).balanceOf(address(this)));        // 余った通貨は全部、現金に替える
        uint256 got = IERC20(j.cash).balanceOf(address(this));
        profit = got > before ? got - before : 0;
        if (profit < minProfit) revert NoProfit(profit, minProfit);
        _send(j.cash, owner, got);
    }

    // Tarot の Borrowable.borrow が、貸した直後に受け取り手へ呼び返す。返すのは、この関数の最後。
    function tarotBorrow(address sender, address, uint256 amount, bytes calldata data) external {
        if (msg.sender != active || sender != address(this)) revert BadCallback();
        Job memory j = abi.decode(data, (Job));
        if (j.otherBorrowable != address(0)) IBorrowable(j.otherBorrowable).accrueInterest();
        _send(j.token, j.debtBorrowable, j.repay);
        IBorrowable(j.debtBorrowable).liquidate(j.borrower, address(this));
        _send(j.collateral, j.collateral, IERC20(j.collateral).balanceOf(address(this)));
        IRedeem(j.collateral).redeem(address(this));
        if (j.vault != address(0)) {
            _send(j.vault, j.vault, IERC20(j.vault).balanceOf(address(this)));
            IRedeem(j.vault).redeem(address(this));
        }
        _send(j.pair, j.pair, IERC20(j.pair).balanceOf(address(this)));
        IPair(j.pair).burn(address(this));
        uint256 owe = amount + j.fee;
        if (IERC20(j.token).balanceOf(address(this)) < owe) {
            uint256 c = IERC20(j.cash).balanceOf(address(this));
            _swap(j.pair, j.cash, j.cashIn == 0 || j.cashIn > c ? c : j.cashIn);
        }
        _send(j.token, msg.sender, owe);          // 足りなければここで取り消し
    }

    // 何かが残った時に owner が引き取る
    function sweep(address token) external onlyOwner {
        _send(token, owner, IERC20(token).balanceOf(address(this)));
    }

    // 組に直接送って替える（手数料は組が取る）。替えても 1 wei にもならない端数は、組に置いて終わる（手元に残さない）
    function _swap(address pair, address tokenIn, uint256 amountIn) private {
        if (amountIn == 0) return;
        uint256 out = IPair(pair).getAmountOut(amountIn, tokenIn);
        _send(tokenIn, pair, amountIn);
        if (out == 0) return;
        bool zero = IPair(pair).token0() == tokenIn;
        IPair(pair).swap(zero ? 0 : out, zero ? out : 0, address(this), "");
    }

    function _send(address token, address to, uint256 amount) private {
        if (amount == 0) return;
        (bool ok, bytes memory r) = token.call(abi.encodeWithSelector(0xa9059cbb, to, amount));
        if (!ok || (r.length > 0 && !abi.decode(r, (bool)))) revert TransferFailed(token);
    }
}
