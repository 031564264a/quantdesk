// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

// paper の試算専用（どこにも置かない・本番では使わない）。live/shared/Executor.sol の写しに、下の「足した分」だけを加えたもの。
// 足した理由：この単位のチェーンの池は、呼び返しの名前が uniswapV2Call と違う（glideCall・mojitoCall・vvsCall など）か、
// 借金・担保がガスの通貨そのものの市場（cETH 型）なので、今の共有の契約では動かせない。
// テストが「写しの部分が今の Executor.sol と 1 字も違わない」ことを確かめる。

// 共有の実行契約（12-24 オーナー指示「1 市場＝1 bot＝1 契約でなくてよい。複数掛け持つように」）。
// チェーンごとに 1 つだけ置き、bot は「手順（Step の並び）」だけを渡す。bot ごとのデプロイ代が要らなくなる。
// 守り：
//  1. run を呼べるのは owner（KMS のアドレス）だけ。
//  2. 終わりに profitToken の残高が minProfit（1 以上）増えていなければ全部取り消し。失うのはガス代だけ。
//  3. 呼び返し（フラッシュローン・スワップ）は、その手順で名指しした相手（cb）からだけ受ける。
//  4. 利益と、sweep に書いたトークンの残りは、その取引の中で全部 owner に送る。契約にお金を残さない。
//  5. ETH は受け取らない・送らない（手順の value は常に 0）。
interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IPool {
    function token0() external view returns (address);
    function token1() external view returns (address);
}

contract PaperExecutor {
    // to：呼ぶ先。cb：この手順の間に呼び返してよい相手（無ければ 0）。
    // balToken が 0 でなければ、data の pos バイト目からの 32 バイトを「この契約が今持つ balToken の残高」に書き換えてから呼ぶ。
    struct Step {
        address to;
        address cb;
        address balToken;
        uint256 pos;
        bytes data;
    }

    address public immutable owner;
    address private expect = address(1);      // 今、呼び返してよい相手。address(1) は「誰もいない」

    error NotOwner();
    error BadCaller();
    error BadPos();
    error StepFailed(uint256 i, bytes ret);
    error NoProfit(uint256 got, uint256 need);
    error TokenFailed(address token);

    constructor(address owner_) {
        owner = owner_;
    }

    modifier onlyOwner() {
        if (msg.sender != owner) revert NotOwner();
        _;
    }

    function run(Step[] calldata steps, address profitToken, uint256 minProfit, address[] calldata sweep) external onlyOwner {
        if (minProfit == 0) revert NoProfit(0, 1);
        uint256 b0 = IERC20(profitToken).balanceOf(address(this));
        _run(steps);
        expect = address(1);
        uint256 b1 = IERC20(profitToken).balanceOf(address(this));
        if (b1 < b0 + minProfit) revert NoProfit(b1 > b0 ? b1 - b0 : 0, minProfit);
        _pay(profitToken, owner, b1);
        for (uint256 i; i < sweep.length; ++i) {
            uint256 b = IERC20(sweep[i]).balanceOf(address(this));
            if (b > 0) _pay(sweep[i], owner, b);
        }
    }

    // 間違って残ったトークンを owner に戻す
    function rescue(address token) external onlyOwner {
        _pay(token, owner, IERC20(token).balanceOf(address(this)));
    }

    // ---------- 呼び返し。どれも「名指しした相手からか」を確かめ、中の手順を動かし、借りた分を返す ----------

    // Aave v3 の flashLoanSimple
    function executeOperation(address asset, uint256 amount, uint256 premium, address initiator, bytes calldata params) external returns (bool) {
        if (msg.sender != expect || initiator != address(this)) revert BadCaller();
        _run(abi.decode(params, (Step[])));
        _approve(asset, msg.sender, amount + premium);
        return true;
    }

    // Aave v2・v3 の flashLoan（複数の資産）
    function executeOperation(address[] calldata assets, uint256[] calldata amounts, uint256[] calldata premiums, address initiator, bytes calldata params) external returns (bool) {
        if (msg.sender != expect || initiator != address(this)) revert BadCaller();
        _run(abi.decode(params, (Step[])));
        for (uint256 i; i < assets.length; ++i) _approve(assets[i], msg.sender, amounts[i] + premiums[i]);
        return true;
    }

    // Morpho のフラッシュローン。data = abi.encode(借りたトークン, Step[])
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external {
        if (msg.sender != expect) revert BadCaller();
        (address token, Step[] memory s) = abi.decode(data, (address, Step[]));
        _run(s);
        _approve(token, msg.sender, assets);
    }

    // Morpho の清算の呼び返し。data = abi.encode(返すトークン, Step[])
    function onMorphoLiquidate(uint256 repaid, bytes calldata data) external {
        if (msg.sender != expect) revert BadCaller();
        (address token, Step[] memory s) = abi.decode(data, (address, Step[]));
        _run(s);
        _approve(token, msg.sender, repaid);
    }

    // Balancer v2 のフラッシュローン
    function receiveFlashLoan(address[] calldata tokens, uint256[] calldata amounts, uint256[] calldata fees, bytes calldata userData) external {
        if (msg.sender != expect) revert BadCaller();
        _run(abi.decode(userData, (Step[])));
        for (uint256 i; i < tokens.length; ++i) _pay(tokens[i], msg.sender, amounts[i] + fees[i]);
    }

    // ERC-3156 のフラッシュローン
    function onFlashLoan(address initiator, address token, uint256 amount, uint256 fee, bytes calldata data) external returns (bytes32) {
        if (msg.sender != expect || initiator != address(this)) revert BadCaller();
        _run(abi.decode(data, (Step[])));
        _approve(token, msg.sender, amount + fee);
        return keccak256("ERC3156FlashBorrower.onFlashLoan");
    }

    // Uniswap v3 型のスワップ（先に受け取り、中の手順の後で払う）
    function uniswapV3SwapCallback(int256 a0, int256 a1, bytes calldata data) external {
        if (msg.sender != expect) revert BadCaller();
        _swapBack(a0, a1, data);
    }

    function pancakeV3SwapCallback(int256 a0, int256 a1, bytes calldata data) external {
        if (msg.sender != expect) revert BadCaller();
        _swapBack(a0, a1, data);
    }

    function algebraSwapCallback(int256 a0, int256 a1, bytes calldata data) external {
        if (msg.sender != expect) revert BadCaller();
        _swapBack(a0, a1, data);
    }

    // Uniswap v3 型のプールの flash。data = abi.encode(借りた token0 の額, 借りた token1 の額, Step[])
    function uniswapV3FlashCallback(uint256 fee0, uint256 fee1, bytes calldata data) external {
        if (msg.sender != expect) revert BadCaller();
        _flashBack(fee0, fee1, data);
    }

    function pancakeV3FlashCallback(uint256 fee0, uint256 fee1, bytes calldata data) external {
        if (msg.sender != expect) revert BadCaller();
        _flashBack(fee0, fee1, data);
    }

    // Uniswap v2 型の flash swap。返すのは中の手順で行う
    function uniswapV2Call(address sender, uint256, uint256, bytes calldata data) external {
        if (msg.sender != expect || sender != address(this)) revert BadCaller();
        _run(abi.decode(data, (Step[])));
    }

    // ---------- 中身 ----------

    function _swapBack(int256 a0, int256 a1, bytes calldata data) private {
        address pool = msg.sender;
        if (data.length > 0) _run(abi.decode(data, (Step[])));
        if (a0 > 0) _pay(IPool(pool).token0(), pool, uint256(a0));
        if (a1 > 0) _pay(IPool(pool).token1(), pool, uint256(a1));
    }

    function _flashBack(uint256 fee0, uint256 fee1, bytes calldata data) private {
        address pool = msg.sender;
        (uint256 amt0, uint256 amt1, Step[] memory s) = abi.decode(data, (uint256, uint256, Step[]));
        _run(s);
        if (amt0 > 0) _pay(IPool(pool).token0(), pool, amt0 + fee0);
        if (amt1 > 0) _pay(IPool(pool).token1(), pool, amt1 + fee1);
    }

    function _run(Step[] memory s) private {
        for (uint256 i; i < s.length; ++i) {
            bytes memory d = s[i].data;
            if (s[i].balToken != address(0)) {
                uint256 bal = IERC20(s[i].balToken).balanceOf(address(this));
                uint256 p = s[i].pos;
                if (p + 32 > d.length) revert BadPos();
                for (uint256 k; k < 32; ++k) d[p + k] = bytes1(uint8(bal >> (8 * (31 - k))));
            }
            expect = s[i].cb == address(0) ? address(1) : s[i].cb;
            (bool ok, bytes memory ret) = s[i].to.call(d);
            if (!ok) revert StepFailed(i, ret);
        }
    }

    function _pay(address token, address to, uint256 amount) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSignature("transfer(address,uint256)", to, amount));
        if (!ok || (ret.length > 0 && !abi.decode(ret, (bool)))) revert TokenFailed(token);
    }

    function _approve(address token, address spender, uint256 amount) private {
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSignature("approve(address,uint256)", spender, amount));
        if (!ok || (ret.length > 0 && !abi.decode(ret, (bool)))) revert TokenFailed(token);
    }

    // ===== 足した分（paper だけ） =====

    // cETH 型の市場から引き出した ETH を受け取る
    receive() external payable {}

    modifier onlySelf() {
        if (msg.sender != address(this)) revert BadCaller();
        _;
    }

    // Uniswap v2 型の flash swap で、呼び返しの名前だけが違うもの。形は (address sender, uint256, uint256, bytes)
    fallback(bytes calldata cd) external returns (bytes memory) {
        if (msg.sender != expect) revert BadCaller();
        (address sender,,, bytes memory data) = abi.decode(cd[4:], (address, uint256, uint256, bytes));
        if (sender != address(this)) revert BadCaller();
        _run(abi.decode(data, (Step[])));
        return "";
    }

    function vvsV3SwapCallback(int256 a0, int256 a1, bytes calldata data) external {
        if (msg.sender != expect) revert BadCaller();
        _swapBack(a0, a1, data);
    }

    function vvsV3FlashCallback(uint256 fee0, uint256 fee1, bytes calldata data) external {
        if (msg.sender != expect) revert BadCaller();
        _flashBack(fee0, fee1, data);
    }

    // 手順から自分を呼ぶ：手元の ETH を全部ラップする
    function wrapAll(address wn) external onlySelf {
        (bool ok,) = wn.call{value: address(this).balance}(abi.encodeWithSignature("deposit()"));
        if (!ok) revert TokenFailed(wn);
    }

    // 手順から自分を呼ぶ：ラップした native をほどいて、cETH 型の市場の借金を返す
    function liquidateNative(address cNative, address borrower, uint256 amount, address cColl, address wn) external onlySelf {
        (bool ok,) = wn.call(abi.encodeWithSignature("withdraw(uint256)", amount));
        if (!ok) revert TokenFailed(wn);
        (ok,) = cNative.call{value: amount}(abi.encodeWithSignature("liquidateBorrow(address,address)", borrower, cColl));
        if (!ok) revert TokenFailed(cNative);
    }

    // 手順から自分を呼ぶ：持っている tokenIn を全部、v2 型の池で売る（ルーターを使わない）
    function swapV2(address pair, address tokenIn, uint256 feeBps) external onlySelf {
        _pay(tokenIn, pair, IERC20(tokenIn).balanceOf(address(this)));
        (, bytes memory ret) = pair.staticcall(abi.encodeWithSignature("getReserves()"));
        (uint256 r0, uint256 r1) = abi.decode(ret, (uint256, uint256));
        bool zero = IPool(pair).token0() == tokenIn;
        (uint256 rin, uint256 rout) = zero ? (r0, r1) : (r1, r0);
        uint256 x = (IERC20(tokenIn).balanceOf(pair) - rin) * (10000 - feeBps);
        uint256 out = x * rout / (rin * 10000 + x);
        (bool ok,) = pair.call(abi.encodeWithSignature("swap(uint256,uint256,address,bytes)", zero ? 0 : out, zero ? out : 0, address(this), ""));
        if (!ok) revert TokenFailed(pair);
    }

    // Multicall3 の無いチェーンで、まとめて読むため
    function tryAggregate(bool, Call[] calldata calls) external returns (Result[] memory out) {
        out = new Result[](calls.length);
        for (uint256 i; i < calls.length; ++i) (out[i].success, out[i].returnData) = calls[i].target.call(calls[i].callData);
    }

    struct Call {
        address target;
        bytes callData;
    }

    struct Result {
        bool success;
        bytes returnData;
    }
}
