// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// Ethereum の Yamato（CJPY）の償還を、Morpho のフラッシュローン（手数料なし）で 1 取引で行う契約（bots/fb_redeem_yamato_eth、2026-12-23 作り手）。
/// まねた相手：0xa0f1c3ad83e07d97b5e7030e177718be175275ea（ブロック 26559893、0x1e2d08fa1857c91bf2135acccba7ea7a5e179a7c43e7b620cf91ace6a22beacd）と
///   0x559cedf006cd7753bdc6fcc674611c458c92ce4a（ブロック 26559984、0x58e19cccdb06369432b2628bc46153a6af7afe35cb090962f6a44a05da9c3dfe）。
/// 流れ：
///   1. Morpho から WETH を direct + viaCrv だけ借りる（元手なし）
///   2. Curve で CJPY を買う。direct は WETH/CJPY のプール、viaCrv は WETH → crvUSD → CJPY（相手 2 者の経路を両方使える）
///   3. Yamato.redeem（だれでも呼べる公開の償還）→ 受け取った ETH を包む
///   4. 償還しきれずに残った CJPY は、同じ取引の中で WETH に売り戻す（1 wei でも残れば取り消し）
///   5. 借りた分を返し、残りが 0 か minProfit 未満なら全体を取り消す。届けば、その取引の中で owner へ
/// 1 回の最大損失の保証（guarantor: atomic_revert）：元手は使わない。失うのはガス代だけ。利益は WETH そのもので数える。
/// 呼べるのは owner だけ。コールバックは、この契約が借りている最中の Morpho からだけ。宛先は下の定数だけ（引数で変えられない）。

interface IERC20 {
    function balanceOf(address) external view returns (uint256);
    function approve(address, uint256) external returns (bool);
    function transfer(address, uint256) external returns (bool);
}

interface IWETH {
    function deposit() external payable;
}

interface IMorpho {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}

interface ICurve {
    function exchange(uint256 i, uint256 j, uint256 dx, uint256 minDy) external returns (uint256);
}

interface IYamato {
    function redeem(uint256 maxAmount, bool isCore) external;
}

contract YamatoRedeemArb {
    address public owner; // slot 0
    uint256 private running; // slot 1：借りている最中だけ 1

    address private constant MORPHO = 0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb;
    address private constant YAMATO = 0x02Fe72b2E9fF717EbF3049333B184E9Cd984f257;
    address private constant WETH = 0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2;
    address private constant CJPY = 0x1cfa5641c01406aB8AC350dEd7d735ec41298372;
    address private constant CRVUSD = 0xf939E0A03FB07F59A73314E73794Be0E57ac1b4E;
    address private constant POOL_DIRECT = 0x592878b920101946Fb5915aB97961bC546f211CC; // WETH(0) / CJPY(1)
    address private constant POOL_CRV = 0x656341Ef90b622c6634e0573772FfB7f3669b9f3; // crvUSD(0) / WETH(1)
    address private constant POOL_JPY = 0xca546aE6c3B2BB9Fba2b6e5EeB0881097CecE5B0; // crvUSD(0) / CJPY(1)

    event Redeemed(uint256 borrowed, uint256 soldBack, uint256 profit);

    error NotOwner();
    error BadCallback();
    error Busy();
    error BadSize();
    error CallFailed();
    error Leftover(uint256 left);
    error RepayShort(uint256 got, uint256 need);
    error NotEnoughProfit(uint256 got, uint256 need);

    constructor(address owner_) {
        owner = owner_;
    }

    /// 償還で受け取る ETH の受け口（中身は空。同じ取引の中で包む）。
    receive() external payable {}

    /// 償還の裁定を 1 回。→（WETH の利益、償還しきれず売り戻した CJPY）
    function arb(uint256 direct, uint256 viaCrv, uint256 minProfit) external returns (uint256 profit, uint256 soldBack) {
        if (msg.sender != owner) revert NotOwner();
        if (running != 0) revert Busy();
        uint256 loan = direct + viaCrv;
        if (loan == 0) revert BadSize();
        uint256 before = IERC20(WETH).balanceOf(address(this));
        uint256 cjpy0 = IERC20(CJPY).balanceOf(address(this));
        running = 1;
        IMorpho(MORPHO).flashLoan(WETH, loan, abi.encode(direct, viaCrv, before, cjpy0));
        soldBack = running - 1;
        running = 0;
        uint256 left = IERC20(CJPY).balanceOf(address(this));
        if (left > cjpy0) revert Leftover(left - cjpy0);
        uint256 afterBal = IERC20(WETH).balanceOf(address(this));
        profit = afterBal > before ? afterBal - before : 0;
        if (profit == 0 || profit < minProfit) revert NotEnoughProfit(profit, minProfit);
        if (!IERC20(WETH).transfer(owner, afterBal)) revert CallFailed();
        emit Redeemed(loan, soldBack, profit);
    }

    /// Morpho のコールバック。戻った後に Morpho が assets を引き取る。
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external {
        if (msg.sender != MORPHO || running != 1) revert BadCallback();
        (uint256 direct, uint256 viaCrv, uint256 before, uint256 cjpy0) = abi.decode(data, (uint256, uint256, uint256, uint256));
        if (direct > 0) _swap(POOL_DIRECT, WETH, 0, 1, direct);
        if (viaCrv > 0) {
            uint256 c0 = IERC20(CRVUSD).balanceOf(address(this));
            _swap(POOL_CRV, WETH, 1, 0, viaCrv);
            _swap(POOL_JPY, CRVUSD, 0, 1, IERC20(CRVUSD).balanceOf(address(this)) - c0);
        }
        IYamato(YAMATO).redeem(IERC20(CJPY).balanceOf(address(this)) - cjpy0, false);
        uint256 nat = address(this).balance;
        if (nat > 0) IWETH(WETH).deposit{value: nat}();
        uint256 left = IERC20(CJPY).balanceOf(address(this)) - cjpy0;
        if (left > 0) {
            _swap(POOL_DIRECT, CJPY, 1, 0, left);
            running = 1 + left;
        }
        uint256 got = IERC20(WETH).balanceOf(address(this));
        if (got < before + assets) revert RepayShort(got, before + assets);
        if (!IERC20(WETH).approve(MORPHO, assets)) revert CallFailed();
    }

    /// 契約に残ったトークンを owner に戻す（owner だけ）。
    function rescue(address token, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        if (!IERC20(token).transfer(owner, amount)) revert CallFailed();
    }

    /// 出る量の下限は付けない：取引全体の利益の下限（minProfit）が、途中の値段のずれも全部止める。
    function _swap(address pool, address tokenIn, uint256 i, uint256 j, uint256 dx) private {
        if (!IERC20(tokenIn).approve(pool, dx)) revert CallFailed();
        ICurve(pool).exchange(i, j, dx, 0);
    }
}
