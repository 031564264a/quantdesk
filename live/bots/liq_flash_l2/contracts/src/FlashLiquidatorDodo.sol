// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// 12-23 オーナー指示（利益が出る方に入れ替える）。notes/2026-12-23-1250-polygon-dodo-route.md。まねた相手：0x5f6ff18d4bd6b4b8a72566de92993d7197a91dfa。
/// FlashLiquidatorSplit.sol との違いは、道の 1 つとして DODO V2 のプールでも売れることだけ。liquidate の引数の形は同じで、path に
///   - ふつうの経路（最初の 20 バイトが担保）を渡せば 1 本で売る
///   - abi.encode(uint16[] 割合（1 万分率）, bytes[] 経路) を渡せば、分けて売る（最後の道は残り全部）
/// DODO の道の形：担保(20) ffffff(3) プール(20) 受け取る通貨(20) [手数料(3) 通貨(20)]…　（受け取った後に Uniswap v3 を続けてもよい）
/// どの道も最初は担保・最後は借入の資産でなければ断り、全部売った後の残高が「ローン＋手数料」に届かなければ取り消す。
/// Aave v3 の清算を 1 つのトランザクションで完結させる契約（live/bots/liq_flash_l2）。
/// 流れ：Aave のフラッシュローンで返済額を借りる → liquidationCall で担保を受け取る →
///       Uniswap v3（SwapRouter02）で担保を借りた資産に替える → ローン＋手数料を返す → 残りを owner に送る。
/// 1 回の最大損失の保証（guarantor: flashloan_revert）：
///   - 利益が minProfit に届かなければ NotEnoughProfit で全体がリバートし、失うのはガス代だけ。
///   - 全部売った後の残高が「ローン＋手数料」に届かなければ SwapShort でリバートする。
///   - 呼べるのは owner（KMS の署名鍵のアドレス）だけ。フラッシュローンのコールバックは自分が始めたときだけ受け付ける。
/// owner・pool・router をストレージ（slot 0・1・2）に置くのは、デプロイ前に eth_call の state override で
/// この契約を仮のアドレスに置いて試算するため（試し打ちモード）。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IPool {
    function flashLoanSimple(address receiver, address asset, uint256 amount, bytes calldata params, uint16 referralCode)
        external;
    function liquidationCall(address collateralAsset, address debtAsset, address user, uint256 debtToCover, bool receiveAToken)
        external;
}

interface ISwapRouter02 {
    struct ExactInputSingleParams {
        address tokenIn;
        address tokenOut;
        uint24 fee;
        address recipient;
        uint256 amountIn;
        uint256 amountOutMinimum;
        uint160 sqrtPriceLimitX96;
    }

    function exactInputSingle(ExactInputSingleParams calldata params) external payable returns (uint256 amountOut);

    struct ExactInputParams {
        bytes path;
        address recipient;
        uint256 amountIn;
        uint256 amountOutMinimum;
    }

    function exactInput(ExactInputParams calldata params) external payable returns (uint256 amountOut);
}

interface IDodo {
    function _BASE_TOKEN_() external view returns (address);
    function _QUOTE_TOKEN_() external view returns (address);
    function sellBase(address to) external returns (uint256);
    function sellQuote(address to) external returns (uint256);
}

contract FlashLiquidatorDodo {
    address public owner; // slot 0
    address public pool; // slot 1
    address public router; // slot 2
    uint256 private active; // slot 3：liquidate の実行中だけ 1

    event Liquidated(address indexed user, address collateral, address debt, uint256 debtToCover, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error NotEnoughProfit(uint256 got, uint256 need);
    error TokenCallFailed();
    error BadPath();
    error SwapShort(uint256 got, uint256 need);

    constructor(address owner_, address pool_, address router_) {
        owner = owner_;
        pool = pool_;
        router = router_;
    }

    /// 清算を 1 回行う。利益（debt 資産の増分）が minProfit 未満ならリバート。利益は全額 owner に送る。
    function liquidate(
        address collateral,
        address debt,
        address user,
        uint256 debtToCover,
        bytes calldata path,
        uint256 minProfit
    ) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        active = 1;
        uint256 before = IERC20(debt).balanceOf(address(this));
        IPool(pool).flashLoanSimple(address(this), debt, debtToCover, abi.encode(collateral, user, path), 0);
        uint256 afterBal = IERC20(debt).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        active = 0;
        if (afterBal > 0) _transfer(debt, owner, afterBal);
        emit Liquidated(user, collateral, debt, debtToCover, profit);
    }

    /// Aave のフラッシュローンのコールバック。自分が liquidate の中で始めたものだけ受け付ける。
    function executeOperation(address asset, uint256 amount, uint256 premium, address initiator, bytes calldata params)
        external
        returns (bool)
    {
        if (msg.sender != pool || initiator != address(this) || active != 1) revert BadCallback();
        (address collateral, address user, bytes memory path) = abi.decode(params, (address, address, bytes));
        _approve(asset, pool, amount);
        IPool(pool).liquidationCall(collateral, asset, user, amount, false);
        if (collateral != asset) {
            uint256 got = IERC20(collateral).balanceOf(address(this));
            _approve(collateral, router, got);
            _sellAll(collateral, asset, path, got);
            uint256 have = IERC20(asset).balanceOf(address(this));
            if (have < amount + premium) revert SwapShort(have, amount + premium);
            _approve(collateral, router, 0);
        }
        // ローン＋手数料をプールが引き取れるように承認する（足りなければプール側でリバート）
        _approve(asset, pool, amount + premium);
        return true;
    }

    function _sellAll(address collateral, address asset, bytes memory path, uint256 got) private {
        if (path.length >= 43 && _first(path) == collateral) {
            _sell(collateral, asset, path, got);
        } else {
            (uint16[] memory bps, bytes[] memory paths) = abi.decode(path, (uint16[], bytes[]));
            uint256 n = paths.length;
            if (n == 0 || n > 4 || bps.length != n) revert BadPath();
            uint256 left = got;
            for (uint256 i = 0; i < n; i++) {
                uint256 part = i + 1 == n ? left : got * bps[i] / 10_000;
                if (part == 0 || part > left) revert BadPath();
                left -= part;
                _sell(collateral, asset, paths[i], part);
            }
        }
    }

    function _sell(address collateral, address asset, bytes memory path, uint256 amountIn) private {
        if (path.length < 43 || _first(path) != collateral || _last(path) != asset) revert BadPath();
        if (_fee(path) == 0xffffff) {
            _sellDodo(collateral, path, amountIn);
        } else {
            _uni(path, amountIn);
        }
    }

    function _uni(bytes memory path, uint256 amountIn) private {
        ISwapRouter02(router).exactInput(
            ISwapRouter02.ExactInputParams({path: path, recipient: address(this), amountIn: amountIn, amountOutMinimum: 0})
        );
    }

    /// DODO V2：担保をプールに送ってから売る関数を呼ぶ。受け取った分だけを、続きがあれば Uniswap v3 に渡す。
    function _sellDodo(address collateral, bytes memory path, uint256 amountIn) private {
        uint256 n = path.length;
        if (n != 63 && n < 86) revert BadPath();
        address dodo = _at(path, 23);
        address mid = _at(path, 43);
        if (mid == collateral) revert BadPath();
        bool base = IDodo(dodo)._BASE_TOKEN_() == collateral;
        if ((base ? IDodo(dodo)._QUOTE_TOKEN_() : IDodo(dodo)._BASE_TOKEN_()) != mid) revert BadPath();
        if (!base && IDodo(dodo)._QUOTE_TOKEN_() != collateral) revert BadPath();
        uint256 before = IERC20(mid).balanceOf(address(this));
        _transfer(collateral, dodo, amountIn);
        if (base) IDodo(dodo).sellBase(address(this));
        else IDodo(dodo).sellQuote(address(this));
        if (n == 63) return;
        uint256 got = IERC20(mid).balanceOf(address(this)) - before;
        bytes memory rest = new bytes(n - 43);
        for (uint256 i = 0; i < rest.length; i++) rest[i] = path[43 + i];
        _approve(mid, router, got);
        _uni(rest, got);
        _approve(mid, router, 0);
    }

    function _at(bytes memory p, uint256 i) private pure returns (address a) {
        assembly { a := shr(96, mload(add(add(p, 32), i))) }
    }

    function _fee(bytes memory p) private pure returns (uint24 f) {
        assembly { f := shr(232, mload(add(p, 52))) }
    }

    function _first(bytes memory p) private pure returns (address a) {
        assembly { a := shr(96, mload(add(p, 32))) }
    }

    function _last(bytes memory p) private pure returns (address a) {
        uint256 n = p.length;
        assembly { a := shr(96, mload(add(add(p, 32), sub(n, 20)))) }
    }

    /// 契約に残ったトークンを owner に戻す（owner だけ）。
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
