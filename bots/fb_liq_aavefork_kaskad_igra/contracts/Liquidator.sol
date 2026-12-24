// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// fb_liq_aavefork_kaskad_igra の清算の契約（paper の試算用。まだ本番には置いていない＝ live/ に入れていない）。
// まねた相手：Igra の 0xe40e7404df8eccc84a83fe0efb6a0c107c9b9500（取引 0x8c232f6c…。debug_traceTransaction で読んだ呼び出しの順）：
//   売り場（ZealousSwap の組）の swap(uint256,uint256,address,bytes,address) で借金の通貨を先に受け取る
//   → 呼び返し zealousSwapCall(address,uint256,uint256,bytes) の中で approve → Pool.liquidationCall → 担保を売り場に払う → 残った担保が利益。
// Kaskad の Pool はフラッシュローンが止まっている（flashLoanSimple は "91"）ので、借りる先は売り場だけ。
// 共有の実行契約（live/shared/Executor.sol）には zealousSwapCall が無いので、この形は自分の契約が要る。
// 守り：
//  1. run を呼べるのは owner だけ。
//  2. 終わりに担保の通貨の残高が minProfit（1 以上）増えていなければ全部取り消し。失うのはガス代だけ。
//  3. 呼び返しは、その run で名指しした売り場からだけ受ける（sender も自分であること）。
//  4. 利益（担保の通貨）と、借金の通貨の端数は、その取引の中で全部 owner に送る。契約にお金を残さない。
//  5. ETH は受け取らない・送らない。
interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IZealousPair {
    function token0() external view returns (address);
    function swap(uint256 amount0Out, uint256 amount1Out, address to, bytes calldata data, address ref) external;
}

interface IAavePool {
    function liquidationCall(address collateral, address debt, address user, uint256 debtToCover, bool receiveAToken) external;
}

contract KaskadIgraLiquidator {
    address public immutable owner;
    address private expect = address(1);      // 今、呼び返してよい売り場。address(1) は「誰もいない」

    error NotOwner();
    error BadCaller();
    error NoProfit(uint256 got, uint256 need);
    error TokenFailed(address token);

    constructor(address owner_) {
        owner = owner_;
    }

    // pool：Aave v3 型の Pool。pair：担保と借金の通貨の売り場。repay：返す借金の量（売り場から先に受け取る量）。payIn：売り場に払う担保の量。
    function run(address pool, address pair, address coll, address debt, address user, uint256 repay, uint256 payIn, uint256 minProfit, address ref) external {
        if (msg.sender != owner) revert NotOwner();
        if (minProfit == 0) revert NoProfit(0, 1);
        uint256 b0 = IERC20(coll).balanceOf(address(this));
        bool debtIs0 = IZealousPair(pair).token0() == debt;
        expect = pair;
        IZealousPair(pair).swap(debtIs0 ? repay : 0, debtIs0 ? 0 : repay, address(this), abi.encode(pool, coll, debt, user, repay, payIn), ref);
        expect = address(1);
        uint256 b1 = IERC20(coll).balanceOf(address(this));
        if (b1 < b0 + minProfit) revert NoProfit(b1 > b0 ? b1 - b0 : 0, minProfit);
        _call(coll, abi.encodeWithSignature("transfer(address,uint256)", owner, b1));
        uint256 d = IERC20(debt).balanceOf(address(this));      // 清算が返す額を切り詰めたときの端数
        if (d > 0) _call(debt, abi.encodeWithSignature("transfer(address,uint256)", owner, d));
    }

    function zealousSwapCall(address sender, uint256, uint256, bytes calldata data) external {
        if (msg.sender != expect || sender != address(this)) revert BadCaller();
        (address pool, address coll, address debt, address user, uint256 repay, uint256 payIn) = abi.decode(data, (address, address, address, address, uint256, uint256));
        _call(debt, abi.encodeWithSignature("approve(address,uint256)", pool, repay));
        IAavePool(pool).liquidationCall(coll, debt, user, repay, false);
        _call(debt, abi.encodeWithSignature("approve(address,uint256)", pool, 0));
        _call(coll, abi.encodeWithSignature("transfer(address,uint256)", msg.sender, payIn));
    }

    // 間違って残ったトークンを owner に戻す
    function rescue(address token) external {
        if (msg.sender != owner) revert NotOwner();
        _call(token, abi.encodeWithSignature("transfer(address,uint256)", owner, IERC20(token).balanceOf(address(this))));
    }

    function _call(address token, bytes memory data) private {
        (bool ok, bytes memory ret) = token.call(data);
        if (!ok || (ret.length > 0 && !abi.decode(ret, (bool)))) revert TokenFailed(token);
    }
}
