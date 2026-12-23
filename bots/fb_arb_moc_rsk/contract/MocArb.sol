// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Rootstock の Money on Chain：定価で作れる・戻せる DOC と、Uniswap v3 での DOC の値段の差を 1 取引で取る契約（bots/fb_arb_moc_rsk）。
/// まねた相手：0x4412c7c8656db6e820bc8090f80721c09a733c37 の 0xe210c3e6051cdcd719c54fca1f92a798ebc126550065fb978e6de8cc3951ff71 ほか（unit.py の先頭）。
/// redeem 側（DOC が安い）：WRBTC で途中のトークンを受け取り → DOC を買い → 定価で rBTC に戻し → WRBTC を返す。
/// mint 側（DOC が高い）：WRBTC を受け取り → 返す分の途中のトークンを DOC で買い → その DOC を定価で作る。余りは rBTC のまま。
/// 1 回の最大損失の保証（atomic_revert）：元手なし。返せない・利益が minProfit 未満・DOC や途中のトークンが残るなら全体を取り消す。失うのはガス代だけ。
interface IERC20 {
    function balanceOf(address) external view returns (uint256);
    function transfer(address, uint256) external returns (bool);
}

interface IWrapped is IERC20 {
    function deposit() external payable;
    function withdraw(uint256) external;
}

interface IV3Pool {
    function swap(address, bool, int256, uint160, bytes calldata) external returns (int256, int256);
}

interface IMoC {
    function redeemFreeDocVendors(uint256 docAmount, address payable vendor) external;
    function mintDocVendors(uint256 btcToMint, address payable vendor) external payable;
}

interface IMoCState {
    function getBitcoinPrice() external view returns (uint256);
}

contract MocArb {
    IWrapped constant W = IWrapped(0x542fDA317318eBF1d3DEAf76E0b632741A7e677d);
    IERC20 constant DOC = IERC20(0xe700691dA7b9851F2F35f8b8182c69c53CcaD9Db);
    IMoC constant MOC = IMoC(0xf773B590aF754D597770937Fa8ea7AbDf2668370);
    IMoCState constant STATE = IMoCState(0xb9C42EFc8ec54490a37cA91c423F7285Fa01e257);
    uint160 constant LO = 4295128740;
    uint160 constant HI = 1461446703485210103287273052203988822378723970341;

    address public immutable owner;
    address private cur; // いま払いを受けてよいプール

    error NotOwner();
    error BadCallback();
    error PartialFill();
    error RepayShort(uint256 got, uint256 need);
    error TokenLeft();
    error NotEnoughProfit(uint256 got, uint256 need);
    error SendFailed();

    constructor(address o) {
        owner = o;
    }

    receive() external payable {}

    /// pw＝WRBTC と mid のプール、pd＝mid と DOC のプール。amount は WRBTC（redeem 側は渡す量、mint 側は受け取る量）。
    function take(bool redeem, address pw, address pd, address mid, uint256 amount, uint256 minProfit) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (cur != address(0)) revert BadCallback();
        uint256 d0 = DOC.balanceOf(address(this));
        uint256 m0 = IERC20(mid).balanceOf(address(this));
        uint256 w0 = W.balanceOf(address(this)) + address(this).balance;
        _start(redeem, pw, pd, mid, amount);
        cur = address(0);
        if (DOC.balanceOf(address(this)) != d0 || IERC20(mid).balanceOf(address(this)) != m0) revert TokenLeft();
        uint256 w1 = W.balanceOf(address(this)) + address(this).balance;
        profit = w1 > w0 ? w1 - w0 : 0;
        if (profit == 0 || profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        uint256 bal = address(this).balance;
        if (bal != 0) W.deposit{value: bal}();
        if (!W.transfer(owner, W.balanceOf(address(this)))) revert SendFailed();
    }

    /// redeem：WRBTC を amount 渡して mid を受け取る。mint：WRBTC をちょうど amount 受け取り、mid を借りる
    function _start(bool redeem, address pw, address pd, address mid, uint256 amount) private {
        cur = pw;
        bool zeroForOne = redeem == (address(W) < mid);
        bytes memory data = abi.encode(uint8(redeem ? 1 : 3), pd, mid, amount);
        IV3Pool(pw).swap(address(this), zeroForOne, redeem ? int256(amount) : -int256(amount), zeroForOne ? LO : HI, data);
    }

    function uniswapV3SwapCallback(int256 a0, int256 a1, bytes calldata data) external {
        if (msg.sender != cur) revert BadCallback();
        (uint8 step, address pd, address mid, uint256 amount) = abi.decode(data, (uint8, address, address, uint256));
        uint256 owe = uint256(a0 > 0 ? a0 : a1);
        uint256 got = uint256(-(a0 > 0 ? a1 : a0));
        bool midFirst = mid < address(DOC);
        if (step == 1) {
            // mid を got 持っている。WRBTC を owe 返す
            if (owe != amount) revert PartialFill();
            cur = pd;
            uint256 d0 = DOC.balanceOf(address(this));
            IV3Pool(pd).swap(address(this), midFirst, int256(got), midFirst ? LO : HI, abi.encode(uint8(2), pd, mid, got));
            MOC.redeemFreeDocVendors(DOC.balanceOf(address(this)) - d0, payable(address(0)));
            _wrapAndPay(owe);
        } else if (step == 2) {
            if (owe != amount) revert PartialFill();
            _pay(mid, owe);
        } else if (step == 3) {
            // WRBTC を got 持っている。mid を owe 返す
            if (got != amount) revert PartialFill();
            W.withdraw(got);
            cur = pd;
            IV3Pool(pd).swap(address(this), !midFirst, -int256(owe), !midFirst ? LO : HI, abi.encode(uint8(4), pd, mid, owe));
            _pay(mid, owe);
        } else {
            // DOC を owe だけ作って返す。入れすぎた rBTC は戻ってくる
            if (got != amount) revert PartialFill();
            uint256 d0 = DOC.balanceOf(address(this));
            uint256 price = STATE.getBitcoinPrice();
            uint256 btc = (owe * 1e18 + price - 1) / price;
            uint256 bal = address(this).balance;
            if (bal < btc) revert RepayShort(bal, btc);
            MOC.mintDocVendors{value: bal}(btc, payable(address(0)));
            uint256 made = DOC.balanceOf(address(this)) - d0;
            if (made < owe) revert RepayShort(made, owe);
            // 割り算の切り上げの端数（DOC で 10 万 wei 未満）もプールに渡す。手元に残すと閉じ込めの確認で断られ、定価で戻すと約 30 万ガスかかる
            _pay(address(DOC), made);
        }
    }

    function _wrapAndPay(uint256 owe) private {
        uint256 bal = address(this).balance;
        W.deposit{value: bal}();
        uint256 have = W.balanceOf(address(this));
        if (have < owe) revert RepayShort(have, owe);
        _pay(address(W), owe);
    }

    function _pay(address token, uint256 amount) private {
        if (!IERC20(token).transfer(msg.sender, amount)) revert SendFailed();
    }

    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        if (!IERC20(token).transfer(owner, amount)) revert SendFailed();
    }
}

/// 試算用（デプロイしない）。作成の eth_call で流し、上の契約をそのまま動かして (rBTC の利益, ガス, 断りの頭 4 バイト) を返す。
contract Probe {
    struct Try {
        bool redeem;
        address pw;
        address pd;
        address mid;
        uint256 amount;
    }

    constructor(Try[] memory t) {
        MocArb c = new MocArb(address(this));
        uint256[3][] memory out = new uint256[3][](t.length);
        for (uint256 i = 0; i < t.length; i++) {
            uint256 g = gasleft();
            // minProfit を最大にして必ず取り消させ、NotEnoughProfit の got から利益を読む（次の試しに影響しない）
            try c.take(t[i].redeem, t[i].pw, t[i].pd, t[i].mid, t[i].amount, type(uint256).max) {}
            catch (bytes memory e) {
                uint256 a;
                uint256 b;
                assembly {
                    a := mload(add(e, 32))
                    b := mload(add(e, 36))
                }
                bytes4 s = e.length < 4 ? bytes4(0) : bytes4(bytes32(a));
                out[i] = [s == MocArb.NotEnoughProfit.selector ? b : 0, g - gasleft(), uint256(uint32(s))];
            }
        }
        bytes memory r = abi.encode(out);
        assembly {
            return(add(r, 32), mload(r))
        }
    }
}
