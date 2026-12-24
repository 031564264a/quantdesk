// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Rootstock の LayerBank（Aave v3 型）の清算を、元手なしの 1 取引で取る契約（bots/fb_liq_layerbank_rsk）。担保は WRBTC だけ。
/// まねた相手：0x2840ddba8adfde19a137c3918235dca20ad219d1 の 0x5dc539db7521766bfd77329f66a1d52cf9b0db1a3d8b8ff94c846a0cdade7256 ほか（unit.py の先頭）。
/// USDT0 の借金：WRBTC/USDT0 のプールから USDT0 を先に受け取り → 清算して WRBTC を受け取り → その WRBTC でプールに払う。
/// USDRIF・DOC の借金：USDT0 とのプールから先に受け取り → 清算 → WRBTC を売って USDT0 を作り → プールに払う。利益は WRBTC で残る。
/// 1 回の最大損失の保証（atomic_revert）：元手なし。払えない・利益が minProfit 未満・USDT0 や借金の通貨が残るなら全体を取り消す。失うのはガス代だけ。
interface IERC20 {
    function balanceOf(address) external view returns (uint256);
    function transfer(address, uint256) external returns (bool);
    function approve(address, uint256) external returns (bool);
}

interface IV3Pool {
    function swap(address, bool, int256, uint160, bytes calldata) external returns (int256, int256);
}

interface ILend {
    function liquidationCall(address collateral, address debt, address user, uint256 debtToCover, bool receiveAToken) external;
}

/// pw＝WRBTC と USDT0 のプール。pd＝USDT0 と借金の通貨のプール（借金が USDT0 なら 0）。vdebt＝借金の残高のトークン。amount＝返す量（借金より多ければ借金の全部）。
struct Job {
    address pw;
    address pd;
    address debt;
    address vdebt;
    address user;
    uint256 amount;
}

contract LbLiq {
    IERC20 constant W = IERC20(0x542fDA317318eBF1d3DEAf76E0b632741A7e677d);
    IERC20 constant U = IERC20(0x779Ded0c9e1022225f8E0630b35a9b54bE713736);
    ILend constant LEND = ILend(0x526D06c65777eA6D56d7a1Dd47cD79230dDf72E9);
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

    /// minProfit は WRBTC（wei）。利益は全部 owner へ送る
    function liq(Job calldata j, uint256 minProfit) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (cur != address(0)) revert BadCallback();
        uint256 u0 = U.balanceOf(address(this));
        uint256 d0 = IERC20(j.debt).balanceOf(address(this));
        uint256 w0 = W.balanceOf(address(this));
        _start(j);
        cur = address(0);
        if (U.balanceOf(address(this)) != u0 || IERC20(j.debt).balanceOf(address(this)) != d0) revert TokenLeft();
        uint256 w1 = W.balanceOf(address(this));
        profit = w1 > w0 ? w1 - w0 : 0;
        if (profit == 0 || profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        if (!W.transfer(owner, w1)) revert SendFailed();
    }

    function _start(Job calldata j) private {
        uint256 amount = IERC20(j.vdebt).balanceOf(j.user);
        if (j.amount < amount) amount = j.amount;
        bool direct = j.pd == address(0);
        if (direct && j.debt != address(U)) revert PartialFill();
        _buy(direct ? j.pw : j.pd, address(direct ? W : U), j.debt, amount, abi.encode(uint8(direct ? 1 : 2), j.pw, j.debt, j.user, amount));
    }

    /// pool から out をちょうど amount 受け取る。払うのは callback の中
    function _buy(address pool, address pay, address out, uint256 amount, bytes memory data) private {
        cur = pool;
        bool z = pay < out;
        IV3Pool(pool).swap(address(this), z, -int256(amount), z ? LO : HI, data);
    }

    function uniswapV3SwapCallback(int256 a0, int256 a1, bytes calldata data) external {
        if (msg.sender != cur) revert BadCallback();
        (uint8 step, address pw, address debt, address user, uint256 amount) = abi.decode(data, (uint8, address, address, address, uint256));
        uint256 owe = uint256(a0 > 0 ? a0 : a1);
        if (uint256(-(a0 > 0 ? a1 : a0)) != amount) revert PartialFill();
        if (step != 3) {
            if (!IERC20(debt).approve(address(LEND), amount)) revert SendFailed();
            LEND.liquidationCall(address(W), debt, user, amount, false);
        }
        if (step == 2) {
            _buy(pw, address(W), address(U), owe, abi.encode(uint8(3), pw, debt, user, owe));
            if (!U.transfer(msg.sender, owe)) revert SendFailed();
        } else {
            uint256 have = W.balanceOf(address(this));
            if (have < owe) revert RepayShort(have, owe);
            if (!W.transfer(msg.sender, owe)) revert SendFailed();
        }
    }

    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        if (!IERC20(token).transfer(owner, amount)) revert SendFailed();
    }
}

/// 試算用（デプロイしない）。作成の eth_call で流し、上の契約をそのまま動かして (WRBTC の利益, ガス, 断りの頭 4 バイト) を返す。
/// 断りが文字（Error(string)）のときは、文字の頭 4 バイトに 1<<32 を足した値（LayerBank の断りは "45"＝まだ割れていない、のような番号）。
contract Probe {
    constructor(Job[] memory t) {
        LbLiq c = new LbLiq(address(this));
        uint256[3][] memory out = new uint256[3][](t.length);
        for (uint256 i = 0; i < t.length; i++) {
            uint256 g = gasleft();
            // minProfit を最大にして必ず取り消させ、NotEnoughProfit の got から利益を読む（次の試しに影響しない）
            try c.liq(t[i], type(uint256).max) {}
            catch (bytes memory e) {
                uint256 a;
                uint256 b;
                uint256 m;
                assembly {
                    a := mload(add(e, 32))
                    b := mload(add(e, 36))
                    m := mload(add(e, 100))
                }
                bytes4 s = e.length < 4 ? bytes4(0) : bytes4(bytes32(a));
                out[i] = [s == LbLiq.NotEnoughProfit.selector ? b : 0, g - gasleft(), s == 0x08c379a0 && e.length >= 100 ? (1 << 32) | (m >> 224) : uint256(uint32(s))];
            }
        }
        bytes memory r = abi.encode(out);
        assembly {
            return(add(r, 32), mload(r))
        }
    }
}
