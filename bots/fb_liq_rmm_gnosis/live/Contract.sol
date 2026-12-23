// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// RealT RMM v3（Gnosis、Aave v3 型）の清算を、元手なしの 1 取引で取る契約（bots/fb_liq_rmm_gnosis、2026-12-23 稼ぎ手 earner-pc）。
/// まねた相手（どれも 1 取引で同じ順番）：
///   0x169a3592c50a0f3c3ca3f203dfb2dc537631df71e0f6fcb9ddd4ad6a9eb4aa3a・0x837c3c1c07d0f639270ba8d65f523ccf9eafd2df05bf6a955938075c5e94ed81・
///   0x23a649545c9978aeec50dbfe5a046608c1118babc143bee637d22cd4d130200c・0x947ba72e31e882eac1b93d794ba624f0836b4dcb9d90354954f02c3b1cd89bfe
/// 順番：Balancer で WXDAI を借りる → Curve で USDC に替える → YAM の売り注文から割り引きの預かり証（armmXDAI・armmUSDC）を買う →
///   清算の係（だれでも呼べる）で借り手の借金を返し、不動産トークンの預かり証を受け取る → 係の withdraw でトークンを DEX のプールへ直接送り、USDC で受け取る →
///   返済で戻った流動性から、預かり証を額面で引き出す → 全部 WXDAI に戻して返す。
/// 不動産トークンそのものは、この契約も owner も 1 度も受け取らない（係 → プールの直送）。
/// 1 回の最大損失の保証（guarantor: atomic_revert）：利益不足・清算の失敗・預かり証や USDC の余りは、どれもリバート。失うのはガス代だけ。
/// 呼べるのは owner だけ。コールバックは、自分が始めた取引の中で、貸し手の Vault からだけ受け付ける。
/// 番地はストレージ（slot 0〜8）。デプロイ前に state override で仮の番地に置いて試算できる。
interface IERC20 {
    function balanceOf(address) external view returns (uint256);
}

interface IBalancerVault {
    function flashLoan(address recipient, address[] calldata tokens, uint256[] calldata amounts, bytes calldata userData) external;
}

interface ICurve {
    function exchange(int128 i, int128 j, uint256 dx, uint256 minDy) external;
}

interface IYam {
    function buy(uint256 offerId, uint256 price, uint256 amount) external;
}

interface IHelper {
    function withdraw(address token, uint256 amount, address to) external returns (uint256);
}

interface IAavePool {
    function getReserveNormalizedIncome(address asset) external view returns (uint256);
    function withdraw(address asset, uint256 amount, address to) external returns (uint256);
}

interface IV2Pool {
    function getReserves() external view returns (uint256, uint256, uint256);
    function swap(uint256 amount0Out, uint256 amount1Out, address to, bytes calldata data) external;
}

struct Offer {
    uint256 id;
    uint256 price;
    uint256 amount; // 買う預かり証の量
}

struct Leg {
    address token; // 不動産トークン
    uint256 amount;
    address pool; // その USDC のプール（Uniswap v2 型）
}

struct Job {
    address debt; // 返す通貨（WXDAI か USDC）
    address aToken; // その預かり証
    address user;
    uint256 cover;
    uint256 flashAmt; // 借りる WXDAI
    uint256 toUsdc; // そのうち USDC に替える量
    Offer[] offers;
    Leg[] legs; // 番地の昇順（係の決まり）
}

contract RmmLiquidator {
    address public owner; // slot 0
    address public vault; // slot 1：Balancer v2
    address public helper; // slot 2：清算の係
    address public lending; // slot 3：RMM の Pool
    address public yam; // slot 4
    address public curve; // slot 5：0 番 WXDAI・1 番 USDC
    address public wxdai; // slot 6
    address public usdc; // slot 7
    address public aRtw; // slot 8：不動産トークンの束の預かり証
    uint256 private active; // slot 9：take の実行中だけ 1

    uint256 private constant V2_FEE = 30;
    uint256 private constant RAY = 1e27;
    bytes4 private constant HELPER_LIQUIDATE = 0x1dfca0e8;
    bytes4 private constant HELPER_PRICE = 0xc59670d7;

    event Taken(address indexed user, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadRoute();
    error NotEnoughProfit(uint256 got, uint256 need);
    error Leftover(address token, uint256 amount);
    error SwapShort(uint256 got, uint256 need);
    error TokenCallFailed();
    error HelperFailed(bytes reason);

    constructor(address owner_, address vault_, address helper_, address lending_, address yam_, address curve_, address wxdai_, address usdc_, address aRtw_) {
        owner = owner_;
        vault = vault_;
        helper = helper_;
        lending = lending_;
        yam = yam_;
        curve = curve_;
        wxdai = wxdai_;
        usdc = usdc_;
        aRtw = aRtw_;
    }

    /// 借り手 1 人を清算する。利益（WXDAI の増分）が minProfit 未満ならリバート。
    function take(Job calldata job, uint256 minProfit) external returns (uint256 profit) {
        if (msg.sender != owner) revert NotOwner();
        if (active != 0) revert Busy();
        if (job.debt != wxdai && job.debt != usdc) revert BadRoute();
        active = 1;
        uint256 before = _bal(wxdai);
        address[] memory toks = new address[](1);
        uint256[] memory amts = new uint256[](1);
        (toks[0], amts[0]) = (wxdai, job.flashAmt);
        IBalancerVault(vault).flashLoan(address(this), toks, amts, abi.encode(job));
        uint256 afterBal = _bal(wxdai);
        profit = afterBal > before ? afterBal - before : 0;
        if (profit < minProfit || profit == 0) revert NotEnoughProfit(profit, minProfit);
        // 換金できない通貨を手元に残さない
        _none(aRtw);
        _none(job.aToken);
        _none(usdc);
        active = 0;
        _transfer(wxdai, owner, afterBal);
        emit Taken(job.user, profit);
    }

    function receiveFlashLoan(address[] calldata tokens, uint256[] calldata amounts, uint256[] calldata fees, bytes calldata data) external {
        if (msg.sender != vault || active != 1) revert BadCallback();
        if (tokens.length != 1 || tokens[0] != wxdai) revert BadCallback();
        uint256 due = amounts[0] + fees[0];
        Job memory job = abi.decode(data, (Job));
        _swapCurve(wxdai, 0, 1, job.toUsdc);
        _buy(job.offers, IAavePool(lending).getReserveNormalizedIncome(job.debt));
        _seize(job);
        uint256 last = job.legs.length - 1;
        for (uint256 k = 0; k <= last; k++) {
            if (k == last) job.legs[k].amount = _rest(job.legs[k].token);
            _sell(job.legs[k]);
        }
        _approve(aRtw, helper, 0);
        IAavePool(lending).withdraw(job.debt, type(uint256).max, address(this));
        _swapCurve(usdc, 1, 0, _bal(usdc));
        uint256 have = _bal(wxdai);
        if (have < due) revert SwapShort(have, due);
        _transfer(wxdai, vault, due);
    }

    /// YAM の売り注文を順に買う。価格が変わっていれば YAM が取り消す。
    /// 預かり証の残高は利息の指数で丸められ、買った量より 1 粒少なくなることがある。すると記録の上で「1 粒残った」と見え、
    /// 送る係（閉じ込めの確認）が止める。丸めた後の残高が買った量以上になるまで、量を 1 粒ずつ増やす（最大 8 粒）。
    function _buy(Offer[] memory offers, uint256 index) private {
        _approve(usdc, yam, type(uint256).max);
        for (uint256 k = 0; k < offers.length; k++) {
            uint256 a = offers[k].amount;
            for (uint256 n = 0; n < 8 && (((a * RAY + index / 2) / index) * index + RAY / 2) / RAY < a; n++) a++;
            IYam(yam).buy(offers[k].id, offers[k].price, a);
        }
        _approve(usdc, yam, 0);
    }

    /// 清算。受け取る不動産トークンの種類と量は legs と同じ（預かり証のまま受け取る）。
    function _seize(Job memory job) private {
        uint256 n = job.legs.length;
        address[] memory toks = new address[](n);
        uint256[] memory amts = new uint256[](n);
        for (uint256 k = 0; k < n; k++) (toks[k], amts[k]) = (job.legs[k].token, job.legs[k].amount);
        // 量の合計が受け取る帳簿の額に届かないと係が断る。最後の 1 種類を 2% 多く書く（余りは係が切る。相手も最後だけ多く書いていた）
        amts[n - 1] += amts[n - 1] / 50;
        _approve(job.debt, helper, job.cover);
        // 係の清算の関数は名前が分からないので、相手の取引と同じ番号で呼ぶ：
        // (トークン[], 量[], 返す通貨, 借り手, 返す額, 不動産トークンのまま受け取るか＝false は預かり証)
        (bool ok, bytes memory ret) = helper.call(abi.encodeWithSelector(HELPER_LIQUIDATE, toks, amts, job.debt, job.user, job.cover, false));
        if (!ok) revert HelperFailed(ret);
        _approve(job.debt, helper, 0);
        _approve(aRtw, helper, type(uint256).max);
    }

    /// 残っている預かり証をちょうど使い切る枚数（切り上げ。切り捨てると 1 粒単位で残り、係は端数の送金を断る）。
    function _rest(address token) private view returns (uint256) {
        (bool ok, bytes memory ret) = helper.staticcall(abi.encodeWithSelector(HELPER_PRICE, token));
        if (!ok || ret.length != 32) revert BadRoute();
        uint256 price = abi.decode(ret, (uint256)); // 帳簿の値段（8 桁）
        if (price == 0) revert BadRoute();
        return (_bal(aRtw) * 1e8 + price - 1) / price;
    }

    /// 係からプールへ直接送り、届いた量から USDC の受け取りを計算して交換する。
    function _sell(Leg memory leg) private {
        IV2Pool p = IV2Pool(leg.pool);
        (uint256 r0, uint256 r1,) = p.getReserves();
        bool usdc0 = usdc < leg.token;
        (uint256 rIn, uint256 rOut) = usdc0 ? (r1, r0) : (r0, r1);
        IHelper(helper).withdraw(leg.token, leg.amount, leg.pool);
        uint256 net = (IERC20(leg.token).balanceOf(leg.pool) - rIn) * (10000 - V2_FEE);
        uint256 out = net * rOut / (rIn * 10000 + net);
        if (out == 0) revert BadRoute();
        p.swap(usdc0 ? out : 0, usdc0 ? 0 : out, address(this), "");
    }

    function _swapCurve(address tokenIn, int128 i, int128 j, uint256 amount) private {
        if (amount == 0) return;
        _approve(tokenIn, curve, amount);
        ICurve(curve).exchange(i, j, amount, 0); // 悪い値段で替えても、最後の minProfit で全部取り消す
        _approve(tokenIn, curve, 0);
    }

    /// 契約に残った通貨を owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        _transfer(token, owner, amount);
    }

    function _none(address token) private view {
        uint256 b = _bal(token);
        if (b != 0) revert Leftover(token, b);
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
