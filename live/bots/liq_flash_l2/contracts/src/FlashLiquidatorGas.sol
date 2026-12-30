// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// 12-30：FlashLiquidatorDodo.sol との違いは 1 つだけ。清算で勝ったとき、owner のガス（POL）が LOW 未満なら、利益の一部で ADD だけ買い足す（_addGas・addGas）。
/// 急落の日は 1 場面で 15〜40 POL を使い、残高が切れると後の清算を 1 本も送れないため。notes/2026-12-30-0800-polygon-crash-day.md
///   - 使うのは利益の半分まで、かつ Aave の値段の元で見た ADD の値段の 1.05 倍まで。
///   - minProfit の確認は買い足す前の利益で済ませる。買い足すところで何が起きても（売り場が無い・高い・ガスが少ない）、そこだけ取り消して清算は通す。
///   - POL は全部 owner に送る。契約には残さない。
/// 以下は FlashLiquidatorDodo.sol のまま。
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
    function decimals() external view returns (uint8);
}

interface IWrapped {
    function withdraw(uint256 amount) external;
}

interface IProvider {
    function getPriceOracle() external view returns (address);
}

interface IOracle {
    function getAssetPrice(address asset) external view returns (uint256);
}

interface IPool {
    function flashLoanSimple(address receiver, address asset, uint256 amount, bytes calldata params, uint16 referralCode)
        external;
    function liquidationCall(address collateralAsset, address debtAsset, address user, uint256 debtToCover, bool receiveAToken)
        external;
    function ADDRESSES_PROVIDER() external view returns (address);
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

    struct ExactOutputSingleParams {
        address tokenIn;
        address tokenOut;
        uint24 fee;
        address recipient;
        uint256 amountOut;
        uint256 amountInMaximum;
        uint160 sqrtPriceLimitX96;
    }

    function exactOutputSingle(ExactOutputSingleParams calldata params) external payable returns (uint256 amountIn);
}

interface IDodo {
    function _BASE_TOKEN_() external view returns (address);
    function _QUOTE_TOKEN_() external view returns (address);
    function sellBase(address to) external returns (uint256);
    function sellQuote(address to) external returns (uint256);
}

contract FlashLiquidatorGas {
    address private constant WPOL = 0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270;
    address private constant DAI = 0x8f3Cf7ad23Cd3CaDbD9735AFf958023239c6A063;
    address private constant WBTC = 0x1BFD67037B42Cf73acF2047067bd4F2C47D9BfD6;
    uint256 private constant LOW = 50 ether; // owner の POL がこれ未満なら足す
    uint256 private constant ADD = 25 ether; // 1 回に足す量
    uint256 private constant FILL_GAS = 300_000; // 買い足すところで使ってよいガス
    uint256 private constant KEEP_GAS = 100_000; // そのあとの送金に残すガス

    address public owner; // slot 0
    address public pool; // slot 1
    address public router; // slot 2
    uint256 private active; // slot 3：liquidate の実行中だけ 1

    event Liquidated(address indexed user, address collateral, address debt, uint256 debtToCover, uint256 profit);
    event GasAdded(uint256 amount);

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
        if (owner.balance < LOW && gasleft() > (FILL_GAS + KEEP_GAS) * 64 / 63) {
            try this.addGas{gas: FILL_GAS}(debt, profit / 2) {
                afterBal = IERC20(debt).balanceOf(address(this));
            } catch {} // 足せなくても、清算はそのまま通す
        }
        active = 0;
        if (afterBal > 0) _transfer(debt, owner, afterBal);
        emit Liquidated(user, collateral, debt, debtToCover, profit);
    }

    /// 利益のうち most（debt 資産）までで ADD だけ POL を買い、owner に送る。自分の liquidate からだけ呼べる（失敗したら丸ごと取り消すため、外からの呼び出しの形にしてある）。
    function addGas(address debt, uint256 most) external {
        if (msg.sender != address(this)) revert NotOwner();
        if (debt == WPOL) {
            if (most < ADD) revert NotEnoughProfit(most, ADD);
        } else {
            IOracle oracle = IOracle(IProvider(IPool(pool).ADDRESSES_PROVIDER()).getPriceOracle());
            // ADD の値段（debt 資産）の 1.05 倍。売り場の値段がこれより高ければ買わない
            uint256 fair = ADD * oracle.getAssetPrice(WPOL) * 10 ** IERC20(debt).decimals() / oracle.getAssetPrice(debt) / 1 ether;
            uint256 cap = fair * 105 / 100;
            if (cap > most) cap = most;
            _approve(debt, router, cap);
            ISwapRouter02(router).exactOutputSingle(
                ISwapRouter02.ExactOutputSingleParams({
                    tokenIn: debt,
                    tokenOut: WPOL,
                    fee: debt == DAI || debt == WBTC ? 3000 : 500, // 12-30 に見た、いちばん厚い売り場
                    recipient: address(this),
                    amountOut: ADD,
                    amountInMaximum: cap,
                    sqrtPriceLimitX96: 0
                })
            );
            _approve(debt, router, 0);
        }
        IWrapped(WPOL).withdraw(ADD);
        (bool ok,) = owner.call{value: ADD}("");
        if (!ok) revert TokenCallFailed();
        emit GasAdded(ADD);
    }

    /// WPOL を POL に戻すときだけ受け取る。
    receive() external payable {
        if (msg.sender != WPOL) revert NotOwner();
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
