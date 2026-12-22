// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Dolomite（Arbitrum）の清算を、元手なしの 1 取引で行う契約（bots/fb_liq_dolomite_arb、2026-12-23 稼ぎ手 earner-pc）。
/// まねた相手：0xd8f3307ed6c18af8fd8d9312de552afd630729c1（証拠の取引 0xfb6750c39b3b67e3ae7c2d28bf948e9506dd07a608c47c083dad9754cfd22efd と
///   0xdcbf7f32c52f6506884feeaab7057b1be893f9fa39778cc42726fbbefedbe57a。普通の口座から、プロトコルの代行の契約 0xcc24caa6… を呼んでいる）。
/// 流れ：
///   1. 代行を呼ぶ。代行が、割れた口座の借金を引き受け、担保を割引で受け取り、渡した売り方（data）で借金の通貨に替えて、自分の口座へ入れる
///   2. 自分の口座に残った分（＝利益）を全部引き出し、その取引の中で owner へ送る
/// 1 回の最大損失の保証（guarantor: atomic_revert）：利益が minProfit 未満・売った額が借金に足りない・清算の失敗は、どれもリバート。失うのはガス代だけ。
///   自分の口座は毎回 0 から始まり 0 で終わる（借金が残れば Dolomite が取り消し、担保の余りが残れば Leftover で取り消す）。
/// 呼べるのは owner だけ。owner・margin・proxy はストレージ（slot 0〜2）。デプロイ前に state override で試算できる。
interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

struct Info {
    address owner;
    uint256 number;
}

struct Wei {
    bool sign;
    uint256 value;
}

struct AssetAmount {
    bool sign;
    uint8 denomination;
    uint8 ref;
    uint256 value;
}

struct ActionArgs {
    uint8 actionType;
    uint256 accountId;
    AssetAmount amount;
    uint256 primaryMarketId;
    uint256 secondaryMarketId;
    address otherAddress;
    uint256 otherAccountId;
    bytes data;
}

interface IDolomite {
    function operate(Info[] calldata accounts, ActionArgs[] calldata actions) external;
    function getAccountWei(Info calldata account, uint256 marketId) external view returns (Wei memory);
    function getMarketTokenAddress(uint256 marketId) external view returns (address);
}

contract DolomiteLiquidator {
    address public owner; // slot 0
    address public margin; // slot 1：DolomiteMargin
    address public proxy; // slot 2：誰でも使える清算の代行

    event Liquidated(address indexed account, uint256 owedMarket, uint256 heldMarket, uint256 profit);

    error NotOwner();
    error NotEnoughProfit(uint256 got, uint256 need);
    error Leftover(uint256 market, bool sign, uint256 value);
    error TokenCallFailed();

    constructor(address owner_, address margin_, address proxy_) {
        owner = owner_;
        margin = margin_;
        proxy = proxy_;
    }

    /// 清算を 1 回。data は代行に渡す売り方。利益（借金の通貨の残り）が minProfit 未満ならリバート。
    function liquidate(Info calldata account, uint256 owedMarket, uint256 heldMarket, bytes calldata data, uint256 minProfit)
        external
        returns (uint256 profit)
    {
        if (msg.sender != owner) revert NotOwner();
        Info memory me = Info(address(this), 0);
        // 0x596e0346：(自分の口座, 割れた口座, 借金の市場, 担保の市場, 期限, 売り方)
        (bool ok, bytes memory ret) =
            proxy.call(abi.encodeWithSelector(0x596e0346, me, account, owedMarket, heldMarket, uint256(0), data));
        if (!ok) {
            assembly {
                revert(add(ret, 32), mload(ret))
            }
        }
        Wei memory left = IDolomite(margin).getAccountWei(me, heldMarket);
        if (left.value != 0) revert Leftover(heldMarket, left.sign, left.value);
        Wei memory got = IDolomite(margin).getAccountWei(me, owedMarket);
        if (!got.sign || got.value < minProfit || got.value == 0) revert NotEnoughProfit(got.sign ? got.value : 0, minProfit);
        profit = _withdraw(me, owedMarket);
        if (profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        emit Liquidated(account.owner, owedMarket, heldMarket, profit);
    }

    /// 自分の口座の残りを全部、owner へ直接引き出す。
    function _withdraw(Info memory me, uint256 market) private returns (uint256) {
        address token = IDolomite(margin).getMarketTokenAddress(market);
        uint256 before = IERC20(token).balanceOf(owner);
        Info[] memory accounts = new Info[](1);
        accounts[0] = me;
        ActionArgs[] memory actions = new ActionArgs[](1);
        actions[0].actionType = 1; // 引き出し
        actions[0].amount.ref = 1; // 残りが 0 になるまで
        actions[0].primaryMarketId = market;
        actions[0].otherAddress = owner;
        IDolomite(margin).operate(accounts, actions);
        return IERC20(token).balanceOf(owner) - before;
    }

    /// 契約に残った通貨を owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSelector(0xa9059cbb, owner, amount));
        if (!ok || (ret.length != 0 && !abi.decode(ret, (bool)))) revert TokenCallFailed();
    }
}
